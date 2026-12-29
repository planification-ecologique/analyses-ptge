# -*- coding: utf-8 -*-
"""
Connecteur TERRITEAU ↔ référentiel Grist « TERRITEAU – PTGE » (côté serveur uniquement)
====================================================================================
L'application lit et écrit le référentiel avec le **compte technique** (clé ``GRIST_API_KEY`` dans l'environnement,
jamais dans le navigateur). Ce compte a tous les droits dans Grist : c'est donc **ce module** qui applique les droits de
la personne connectée, lus dans ``Utilisateurs`` et ``Droits_PTGE`` — les mêmes que ceux des règles d'accès Grist.

1. ``identifier``  : contrôle du code personnel (empreinte PBKDF2 dans ``Utilisateurs.Empreinte_code``) ;
2. ``droits``      : lecture / modification / validation par PTGE ;
3. ``charger``     : fiche, sous-bassins, volumes, types, assolements, filières, hypothèses, leviers, scénarios ;
4. ``preremplir``  : jeu de données du moteur + valeurs de Grist, avec la provenance de chaque valeur et la liste des
                     données manquantes (références par défaut clairement signalées, jamais substituées en silence) ;
5. ``ecrire_hypothese`` / ``ecrire_levier`` : écriture avec historique (une valeur validée n'est jamais modifiée :
                     nouvelle version qui la remplace), journal (avant/après, auteur, date, source, statut) et
                     **détection des conflits** (la valeur lue à l'ouverture doit être encore celle de Grist).
"""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import hmac
import json
import os
import secrets
import sys
from typing import Any, Dict, List, Optional, Tuple

from .client import ErreurGrist

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ICI not in sys.path:
    sys.path.insert(0, ICI)

ROLES_ADMIN = ("SGPE", "Technique")
EN_VIGUEUR_EXCLUS = ("obsolète", "rejeté", "non utilisée")
ITERATIONS = 200_000
STATUT_MOTEUR = {"observée": "observee", "locale": "locale", "régionale": "regionale", "nationale": "nationale",
                 "estimation": "estimation", "manquante": "manquante"}


class Refus(PermissionError):
    pass


def maintenant() -> float:
    return dt.datetime.now(dt.timezone.utc).timestamp()


def aujourdhui() -> int:
    """Date du jour au format des colonnes Date de Grist (secondes depuis 1970, minuit UTC)."""
    return int(dt.datetime.combine(dt.date.today(), dt.time(), dt.timezone.utc).timestamp())


# ---------------------------------------------------------------------------------------------
# 1. Identification : code personnel (seule son empreinte est conservée)
# ---------------------------------------------------------------------------------------------
def empreinte(code: str, sel: Optional[str] = None) -> str:
    sel = sel or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), bytes.fromhex(sel), ITERATIONS).hex()
    return f"pbkdf2${ITERATIONS}${sel}${h}"


def code_valide(code: str, emp: str) -> bool:
    try:
        _, it, sel, h = (emp or "").split("$")
        calc = hashlib.pbkdf2_hmac("sha256", code.encode("utf-8"), bytes.fromhex(sel), int(it)).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc, h)


def nouveau_code() -> str:
    """Code personnel lisible (4 groupes de 4 caractères, sans caractères ambigus)."""
    alpha = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return "-".join("".join(secrets.choice(alpha) for _ in range(4)) for _ in range(4))


def utilisateur(g, email: str) -> Optional[Dict[str, Any]]:
    email = (email or "").strip().lower()
    for u in g.lire("Utilisateurs"):
        if (u.get("Email") or "").strip().lower() == email:
            return u
    return None


def chiffrer_mots_de_passe(g) -> int:
    """Mots de passe personnels saisis par le SGPE dans Utilisateurs.Nouveau_mot_de_passe (28/12/2026) : remplacés par leur
    empreinte (Empreinte_code) et effacés, pour qu'aucun ne reste en clair. Renvoie le nombre de comptes traités."""
    maj = [{"id": u["id"], "Empreinte_code": empreinte(u["Nouveau_mot_de_passe"].strip()), "Nouveau_mot_de_passe": ""}
           for u in g.lire("Utilisateurs") if (u.get("Nouveau_mot_de_passe") or "").strip()]
    if maj:
        g.modifier("Utilisateurs", maj)
    return len(maj)


def identifier(g, email: str, code: str) -> Dict[str, Any]:
    """Renvoie l'utilisateur si l'e-mail est connu, le compte actif et le mot de passe exact ; sinon Refus (message neutre).
    Le mot de passe saisi par le SGPE respecte la casse ; les anciens codes générés (XXXX-XXXX…) restent acceptés en majuscules."""
    chiffrer_mots_de_passe(g)
    u = utilisateur(g, email)
    code = (code or "").strip()
    emp = (u or {}).get("Empreinte_code") or ""
    if not u or not u.get("Actif") or not (code_valide(code, emp) or code_valide(code.upper(), emp)):
        raise Refus("E-mail ou mot de passe incorrect, ou compte inactif.")
    return u


def chantiers(g, ptge_id: int) -> List[Dict[str, Any]]:
    """Prochaines étapes du PTGE (table Chantiers), par échéance."""
    return sorted(g.lire("Chantiers", {"PTGE": [ptge_id]}), key=lambda r: (r.get("Statut") in ("fait", "abandonné"), r.get("Echeance") or 9e12))


def enregistrer_chantier(g, ptge_id: int, rec: Dict[str, Any], ident: Optional[int] = None, auteur: str = "") -> int:
    """Ajoute ou modifie une prochaine étape (journalisée) ; une ligne d'un autre PTGE n'est jamais modifiée."""
    champs = {k: rec.get(k) for k in ("Etape", "Libelle", "Responsable", "Echeance", "Statut", "Commentaire")}
    avant = None
    if ident:
        r = g.lire("Chantiers", {"id": [ident]})
        if not r or r[0].get("PTGE") != ptge_id:
            raise Refus("Étape d'un autre PTGE.")
        avant = r[0].get("Libelle")
        g.modifier("Chantiers", [dict(champs, id=ident)])
    else:
        ident = g.ajouter("Chantiers", [dict(champs, PTGE=ptge_id)])[0]
    _journaliser(g, ptge_id, "Chantiers", str(ident), avant, champs["Libelle"], auteur, "Saisie TERRITEAU (Diagnostic, prochaines étapes)",
                 "", champs["Statut"], "modification" if avant is not None else "création")
    return ident


def mot_de_passe_acces(g, code: str) -> str:
    """Mot de passe commun d'accès au site TERRITEAU du PTGE (colonne lisible du seul SGPE) ; vide s'il n'est pas défini."""
    return (fiche(g, code).get("Mot_de_passe_acces") or "").strip()


# ---------------------------------------------------------------------------------------------
# 2. Droits
# ---------------------------------------------------------------------------------------------
def droits(g, u: Dict[str, Any], ptge_id: int) -> Dict[str, bool]:
    if u.get("Role_global") in ROLES_ADMIN:
        return {"lire": True, "modifier": True, "valider": True, "admin": True}
    d = {"lire": False, "modifier": False, "valider": False, "admin": False}
    if not u.get("Actif"):
        return d
    for r in g.lire("Droits_PTGE", {"Utilisateur": [u["id"]], "PTGE": [ptge_id]}):
        if r.get("Statut") != "actif":
            continue
        d["lire"] |= bool(r.get("Peut_lire"))
        d["modifier"] |= bool(r.get("Peut_modifier"))
        d["valider"] |= bool(r.get("Peut_valider"))
    d["lire"] |= d["modifier"] or d["valider"]
    return d


def fiche(g, code: str) -> Dict[str, Any]:
    """Fiche PTGE par son code national stable (jamais par son nom)."""
    r = g.lire("PTGE", {"Code": [code]})
    if not r:
        raise LookupError(f"PTGE {code} inconnu du référentiel.")
    return r[0]


# ---------------------------------------------------------------------------------------------
# 3. Chargement
# ---------------------------------------------------------------------------------------------
def en_vigueur(lignes: List[Dict[str, Any]], cle) -> Dict[Any, Dict[str, Any]]:
    """Par clé métier, la version la plus récente qui n'est ni obsolète ni rejetée."""
    out: Dict[Any, Dict[str, Any]] = {}
    for r in lignes:
        if r.get("Statut_validation") in EN_VIGUEUR_EXCLUS:
            continue
        k = cle(r)
        if k not in out or (r.get("Version") or 0, r["id"]) > (out[k].get("Version") or 0, out[k]["id"]):
            out[k] = r
    return out


def charger(g, code: str) -> Dict[str, Any]:
    p = fiche(g, code)
    P = p["id"]
    f = {"PTGE": [P]}
    lev = {r["id"]: r for r in g.lire("Leviers")}
    return {
        "fiche": p,
        "sous_bassins": g.lire("Sous_bassins", f),
        "volumes": g.lire("Volumes", f),
        "types": g.lire("Types_exploitation", f),
        "filieres": g.lire("Filieres", f),
        "hypotheses": g.lire("Hypotheses", f),
        "hypotheses_ref": g.lire("Hypotheses_ref"),
        "leviers_valeurs": [dict(r, _levier=lev.get(r.get("Levier"), {}).get("Code")) for r in g.lire("Leviers_valeurs", f)],
        "scenarios": g.lire("Scenarios", f),
        **_programme(g, f, lev),
        "referentiel_irrigation": _lire_facultatif(g, "Referentiel_irrigation"),
        "livrables": _lire_facultatif(g, "Livrables", f),
    }


def _lire_facultatif(g, table: str, filtre: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Table ajoutée par une version récente du schéma : vide si le document ne l'a pas encore."""
    try:
        return g.lire(table, filtre) if filtre else g.lire(table)
    except (ErreurGrist, KeyError):
        return []


def _programme(g, f, lev) -> Dict[str, Any]:
    """Programme d'actions, financements et point nodal (schéma 1.1.0) ; vide si le document n'a pas encore ces tables."""
    try:
        return {"programme": {"actions": g.lire("Programme_actions", f), "financements": g.lire("Financements", f),
                              "points": g.lire("Points_nodaux", f), "bilans": g.lire("Bilans_hydrologiques", f),
                              "leviers": {i: r.get("Code") for i, r in lev.items()},
                              "livrables": {r["id"]: r.get("Titre") or "" for r in g.lire("Livrables", f)}}}
    except (ErreurGrist, KeyError):
        return {"programme": None}


def jeton(r: Optional[Dict[str, Any]], champ: str = "Valeur_numerique") -> str:
    """Empreinte de l'état d'une ligne au moment de la lecture : sert à détecter une modification concurrente."""
    if not r:
        return "absente"
    base = [r.get("id"), r.get(champ), r.get("Statut_validation"), r.get("Version")]
    return hashlib.sha256(json.dumps(base, default=str).encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------
# 4. Préremplissage
# ---------------------------------------------------------------------------------------------
def gabarit(fiche_ptge: Dict[str, Any]) -> Tuple[Dict[str, Any], str]:
    """Jeu de données du moteur : celui du PTGE s'il existe, sinon le gabarit fictif (signalé comme tel)."""
    from moteur import scenario as S
    jeu = fiche_ptge.get("Jeu_donnees_TERRITEAU") or ""
    if jeu in S.TERRITOIRES and jeu != "gabarit":
        return S.charger_donnees(jeu, croiser=False), jeu
    return S.charger_donnees("gabarit", croiser=False), "gabarit"


def preremplir(dossier: Dict[str, Any]) -> Dict[str, Any]:
    """Données du moteur pour ce PTGE. Ajoute ``_grist`` : provenance, jetons de conflit, données manquantes."""
    p = dossier["fiche"]
    base, jeu = gabarit(p)
    d = copy.deepcopy(base)
    gabarit_fictif = jeu == "gabarit"
    d["id"] = jeu if not gabarit_fictif else p["Code"]
    t = d["territoire"]
    prov: Dict[str, Dict[str, Any]] = {}
    manques: List[str] = []

    # Fiche
    if gabarit_fictif:
        # Champs descriptifs du territoire fictif : jamais affichés pour un PTGE réel (absents tant que Grist ne les donne pas)
        t["surface_km2"] = None
        t["structure_porteuse"] = ""
    t["nom"] = p.get("Nom") or t["nom"]
    if p.get("Structure_porteuse"):
        t["structure_porteuse"] = p["Structure_porteuse"]
    if p.get("Etape"):
        t["etape_ptge"] = int(p["Etape"])
    if p.get("Surface_km2"):
        t["surface_km2"] = p["Surface_km2"]

    # Volume prélevable (irrigation, étiage) : valeur en vigueur dans Grist
    vols = en_vigueur([v for v in dossier["volumes"] if v.get("Usage") == "irrigation" and v.get("Nature") == "prélevable"
                       and v.get("Periode") == "étiage" and v.get("Volume_m3") is not None],
                      lambda r: (r.get("Sous_bassin") or 0, r.get("Annee") or 0))
    if vols:
        dern = max(vols.values(), key=lambda r: (r.get("Annee") or 0))
        total = sum(v["Volume_m3"] for v in vols.values() if (v.get("Annee") or 0) == (dern.get("Annee") or 0))
        t["volume_prelevable_actuel_mm3"] = round(total / 1e6, 4)
        prov["volume_prelevable"] = {"origine": "Grist", "statut": dern.get("Statut_validation"), "donnee": dern.get("Statut_donnee"),
                                     "annee": dern.get("Annee"), "source": dern.get("Source_detail") or ""}
    else:
        # Territoire sans volume prélevable notifié (ex. Loire) : le jeu de données prend comme volume de référence les
        # prélèvements BNPE d'une année donnée. On lit alors ces prélèvements dans Grist (Nature « prélevé », jamais
        # « prélevable ») et la provenance le dit.
        prel = {}
        if t.get("volume_prelevable_nature") == "prelevements_bnpe" and t.get("volume_prelevable_annee"):
            prel = en_vigueur([v for v in dossier["volumes"] if v.get("Usage") == "irrigation" and v.get("Nature") == "prélevé"
                               and v.get("Periode") == "annuel" and v.get("Annee") == t["volume_prelevable_annee"]
                               and v.get("Volume_m3") is not None],
                              lambda r: r.get("Sous_bassin") or 0)
        if prel:
            dern = next(iter(prel.values()))
            t["volume_prelevable_actuel_mm3"] = round(sum(v["Volume_m3"] for v in prel.values()) / 1e6, 4)
            prov["volume_prelevable"] = {"origine": f"Grist (prélèvements BNPE {t['volume_prelevable_annee']} : pas un volume prélevable)",
                                         "statut": dern.get("Statut_validation"), "donnee": dern.get("Statut_donnee"),
                                         "annee": dern.get("Annee"), "source": dern.get("Source_detail") or ""}
        else:
            manques.append("Volume prélevable (irrigation, étiage) : absent de Grist – valeur du jeu de données utilisée")

    # Typologie : paramètres complets du moteur conservés dans Grist ; le nombre d'exploitations et l'efficience saisis
    # dans Grist priment
    types = en_vigueur(dossier["types"], lambda r: r.get("Code"))
    # 29/12/2026 : un type dont la dernière version est « non utilisée » sort du calcul (la ligne reste dans Grist)
    derniere: Dict[Any, Dict[str, Any]] = {}
    for r in dossier["types"]:
        k = r.get("Code")
        if k not in derniere or (r.get("Version") or 0, r["id"]) > (derniere[k].get("Version") or 0, derniere[k]["id"]):
            derniere[k] = r
    d["_types_non_utilises_grist"] = sorted(k for k, r in derniere.items() if k and r.get("Statut_validation") == "non utilisée")
    if types and not gabarit_fictif:
        par_code = {x["id"]: x for x in d["types"]}
        for code, r in types.items():
            ty = par_code.get(code)
            if ty is None and r.get("Parametres_TERRITEAU"):
                try:
                    ty = json.loads(r["Parametres_TERRITEAU"])
                    d["types"].append(ty)
                except ValueError:
                    continue
            if ty is None:
                continue
            for champ, cle in (("Nombre_exploitations", "nombre"), ("Efficience", "efficience"), ("Nom", "nom")):
                if r.get(champ) not in (None, ""):
                    ty[cle] = r[champ]
            ty["statut"] = r.get("Statut_validation") or ty.get("statut")
        prov["typologie"] = {"origine": "Grist", "statut": "validé" if all(r.get("Statut_validation") == "validé" for r in types.values()) else "proposé",
                             "n": len(types)}
    elif not types:
        manques.append("Typologie des exploitations : absente de Grist" + (" – gabarit FICTIF utilisé" if gabarit_fictif else " – jeu de données utilisé"))
    if gabarit_fictif:
        manques.insert(0, "Aucun jeu de données TERRITEAU pour ce PTGE : typologie, assolements, cultures et filières viennent du "
                          "territoire FICTIF de démonstration. Les résultats ne décrivent pas ce territoire.")
        if dossier["sous_bassins"]:
            manques.append(f"Sous-bassins dans Grist ({len(dossier['sous_bassins'])}) non utilisés pour le calcul : pas de typologie associée")

    # Hypothèses : valeur locale de Grist > valeur nationale du catalogue > valeur du jeu de données
    # La valeur locale n'écrase pas la valeur par défaut dans les données : elle va dans ``_grist.valeurs``, que
    # l'application reporte dans le registre (valeurs saisies) ; l'écran montre ainsi la valeur locale ET la référence.
    loc = en_vigueur(dossier["hypotheses"], lambda r: r.get("Cle"))
    nat = {r.get("Code"): r for r in dossier["hypotheses_ref"]}
    jetons: Dict[str, str] = {}
    valeurs: Dict[str, Dict[str, Any]] = {}
    for h in d["hypotheses"]:
        k = h["cle"]
        r = loc.get(k)
        jetons["hyp:" + k] = jeton(r)
        if r and r.get("Valeur_numerique") is not None and isinstance(h.get("valeur"), (int, float)):
            valeurs[k] = {"valeur": r["Valeur_numerique"], "statut": STATUT_MOTEUR.get(r.get("Statut_donnee") or "", "locale"),
                          "source": r.get("Source_detail") or ""}
            prov["hyp:" + k] = {"origine": "Grist (valeur locale)", "statut": r.get("Statut_validation"), "version": r.get("Version"),
                                "auteur": r.get("Auteur") or ""}
        elif r and r.get("Valeur_texte") and not isinstance(h.get("valeur"), (int, float)):
            try:
                h["valeur"] = json.loads(r["Valeur_texte"])
                prov["hyp:" + k] = {"origine": "Grist (valeur locale)", "statut": r.get("Statut_validation"), "version": r.get("Version")}
            except ValueError:
                pass
        elif nat.get(k, {}).get("Valeur_defaut") is not None and isinstance(h.get("valeur"), (int, float)):
            h["valeur"] = nat[k]["Valeur_defaut"]
            prov["hyp:" + k] = {"origine": "Grist (référence nationale)", "statut": "référence par défaut"}
        else:
            prov["hyp:" + k] = {"origine": "jeu de données TERRITEAU" if not gabarit_fictif else "gabarit FICTIF",
                                "statut": "référence par défaut"}
            if isinstance(h.get("valeur"), (int, float)):
                manques.append(f"Hypothèse « {h.get('libelle', k)} » : pas de valeur locale – référence par défaut")

    # Leviers : valeurs locales (coûts, effets, paramètres)
    lv = en_vigueur(dossier["leviers_valeurs"], lambda r: (r.get("_levier"), r.get("Bloc"), r.get("Cle_parametre")))
    par_id = {l["id"]: l for l in d["leviers"]}
    leviers_locaux: Dict[str, Dict[str, Any]] = {}
    for (lid, bloc, k), r in lv.items():
        jetons[f"lev:{lid}.{bloc}.{k}"] = jeton(r)
        if lid not in par_id or bloc not in ("couts", "effet", "parametres") or r.get("Valeur_numerique") is None:
            continue
        x = leviers_locaux.setdefault(lid, {})
        x.setdefault(bloc, {})[k] = r["Valeur_numerique"]
        x["statut"] = STATUT_MOTEUR.get(r.get("Statut_donnee") or "", "locale")
        x["source"] = r.get("Source_detail") or ""
        prov[f"lev:{lid}.{bloc}.{k}"] = {"origine": "Grist (valeur locale)", "statut": r.get("Statut_validation"), "version": r.get("Version")}

    # Scénarios : définition complète enregistrée dans Grist (la référence S0 n'est jamais remplacée par une variante)
    for r in dossier["scenarios"]:
        if not r.get("Definition_complete"):
            continue
        try:
            sc = json.loads(r["Definition_complete"])
        except ValueError:
            continue
        sc["id"] = r.get("Code") or sc.get("id")
        sc["statut_grist"] = r.get("Statut_validation")
        i = next((n for n, x in enumerate(d["scenarios"]) if x["id"] == sc["id"]), None)
        if i is None:
            d["scenarios"].append(sc)
        elif sc["id"] != "S0" or r.get("Statut_validation") == "validé":
            d["scenarios"][i] = sc

    # Programme d'actions adopté et point nodal : Grist fait foi s'il en a un ; sinon le fichier de lecture du jeu de données
    pg = dossier.get("programme") or {}
    prog = None
    if pg.get("actions"):
        from moteur import programme as PR
        prog = PR.depuis_grist(pg["actions"], pg["financements"], pg["points"], pg["bilans"], pg["leviers"], pg["livrables"])
    if prog:
        PR.appliquer(d, prog)
        prov["programme"] = {"origine": "Grist", "statut": prog["statut"], "n": len(prog["actions"]), "nom": prog["programme"]}
        if not prog["point_nodal"]["bilans"]:
            manques.append("Point nodal : aucun déficit dans Bilans_hydrologiques – indicateur hydrologique non calculé")
    elif d.get("point_nodal"):
        prov["programme"] = {"origine": "fichier de lecture du livrable (pas encore dans Grist)", "statut": "à vérifier"}
    else:
        manques.append("Programme d'actions et déficit au point nodal : absents de Grist – pas de scénario « PTGE adopté »")

    # Référentiel de coûts de l'irrigation (v3) : Grist fait foi (valeurs nationales, hors lignes obsolètes ou rejetées)
    ri = [r for r in dossier.get("referentiel_irrigation") or [] if r.get("Statut_validation") not in EN_VIGUEUR_EXCLUS]
    if ri:
        from moteur import financier as FI
        n = FI.appliquer_grist(ri)
        prov["referentiel_irrigation"] = {"origine": "Grist", "n": n,
                                          "valides": sum(1 for r in ri if r.get("Statut_validation") == "validé")}
    else:
        manques.append("Référentiel de coûts de l'irrigation absent de Grist : valeurs du fichier de l'application (v3)")
    d.setdefault("abaques", jeu)
    d["_grist"] = {"code": p["Code"], "ptge_id": p["id"], "nom": p.get("Nom"), "jeu": jeu, "gabarit_fictif": gabarit_fictif,
                   "provenance": prov, "manques": manques, "jetons": jetons, "valeurs": valeurs, "leviers_locaux": leviers_locaux,
                   "charge_le": maintenant()}
    # Livrables du PTGE (cadrage) : le lien public sert au téléchargement ; une pièce jointe Grist n'est jamais exposée
    # directement au navigateur (la clé reste côté serveur)
    d["livrables"] = [{"id": r["id"], "type": r.get("Type") or "", "titre": r.get("Titre") or "", "date": r.get("Date"),
                       "auteur": r.get("Auteur_ou_bureau_etudes") or "", "url": r.get("URL") or r.get("URL_stockage") or "",
                       "fichier": bool(r.get("Fichier")), "statut": r.get("Statut") or ""}
                      for r in dossier.get("livrables") or []]
    from moteur import scenario as S
    S.croiser_sols(d)   # typologie croisée avec les sols, après application des nombres d'exploitations lus dans Grist
    return d


def aligner(e: Dict[str, Any], d: Dict[str, Any]) -> Dict[str, Any]:
    """Reporte dans le registre les valeurs locales de Grist (Grist fait foi pour ce PTGE)."""
    gr = d.get("_grist")
    if not gr:
        return e
    for k, v in gr.get("valeurs", {}).items():
        e.setdefault("valeurs", {})[k] = v["valeur"]
        e.setdefault("statuts_valeurs", {})[k] = v["statut"]
        e.setdefault("sources_valeurs", {})[k] = v["source"]
    for lid, x in gr.get("leviers_locaux", {}).items():
        y = e.setdefault("leviers_locaux", {}).setdefault(lid, {})
        for bloc in ("couts", "effet", "parametres"):
            if x.get(bloc):
                y.setdefault(bloc, {}).update(x[bloc])
        y["statut"], y["source"] = x.get("statut", "locale"), x.get("source", "")
    return e


# ---------------------------------------------------------------------------------------------
# 5. Écriture avec historique et contrôle des conflits
# ---------------------------------------------------------------------------------------------
def _journaliser(g, ptge_id, table, ident, avant, apres, auteur, source, st_avant, st_apres, action, origine="ANALYSE"):
    g.ajouter("Journal", [{"PTGE": ptge_id, "Date": maintenant(), "Auteur": auteur, "Action": action, "Table_concernee": table,
                           "Identifiant_enregistrement": ident, "Ancienne_valeur": "" if avant is None else str(avant),
                           "Nouvelle_valeur": "" if apres is None else str(apres), "Source": source or "",
                           "Statut_avant": st_avant or "", "Statut_apres": st_apres or "", "Origine": origine}])


def _synchro(g, ptge_id, objet, ident, statut, erreur=""):
    try:
        g.ajouter("Synchronisations", [{"PTGE": ptge_id, "Date": maintenant(), "Sens": "TERRITEAU vers Grist", "Type_objet": objet,
                                        "Identifiant_objet": ident, "Statut": statut, "Erreur": erreur, "Nombre_enregistrements": 1}])
    except Exception:   # le journal des synchronisations ne doit pas faire échouer l'enregistrement lui-même
        pass


def _ecrire(g, table: str, ptge_id: int, cle_ligne: Dict[str, Any], ident: str, valeur: float, statut_donnee: str,
            source: str, auteur: str, jeton_attendu: Optional[str], d: Dict[str, bool], extra: Optional[Dict[str, Any]] = None,
            unite: str = "") -> Dict[str, Any]:
    if not d.get("modifier"):
        raise Refus("Vous n'avez pas le droit de modifier les données de ce PTGE.")
    lignes = g.lire(table, {"PTGE": [ptge_id], **{k: [v] for k, v in cle_ligne.items()}})
    act = en_vigueur(lignes, lambda r: 0).get(0)
    if jeton_attendu is not None and jeton(act) != jeton_attendu:
        _synchro(g, ptge_id, table, ident, "conflit", "valeur modifiée par ailleurs depuis l'ouverture")
        return {"statut": "conflit", "actuelle": act.get("Valeur_numerique") if act else None,
                "auteur": (act or {}).get("Auteur") or "", "statut_validation": (act or {}).get("Statut_validation"),
                "jeton": jeton(act)}
    champs = {"Valeur_numerique": float(valeur), "Statut_donnee": statut_donnee or "locale", "Source_detail": source or "",
              "Auteur": auteur, "Date_maj": maintenant(), **(extra or {})}
    if unite:
        champs["Unite"] = unite
    avant = act.get("Valeur_numerique") if act else None
    st_avant = act.get("Statut_validation") if act else None
    if act is None:
        nouvelle = {"PTGE": ptge_id, **cle_ligne, **champs, "Version": 1, "Statut_validation": "proposé", "Date_collecte": aujourdhui()}
        rid = g.ajouter(table, [nouvelle])[0]
        action, version, st_apres = "Création d'une valeur locale", 1, "proposé"
    elif st_avant == "validé":
        # une valeur validée n'est jamais modifiée : nouvelle version qui la remplace, l'ancienne reste dans l'historique
        version = (act.get("Version") or 1) + 1
        nouvelle = {"PTGE": ptge_id, **cle_ligne, **champs, "Version": version, "Remplace": act["id"], "Statut_validation": "proposé",
                    "Date_collecte": aujourdhui()}
        rid = g.ajouter(table, [nouvelle])[0]
        action, st_apres = f"Nouvelle version {version} proposée (remplace la version validée {act.get('Version') or 1})", "proposé"
    else:
        rid, version = act["id"], (act.get("Version") or 1)
        st_apres = st_avant if st_avant in ("proposé", "en cours") else "proposé"
        g.modifier(table, [{"id": rid, **champs, "Statut_validation": st_apres}])
        action = "Modification d'une valeur non validée"
    _journaliser(g, ptge_id, table, ident, avant, valeur, auteur, source, st_avant, st_apres, action)
    _synchro(g, ptge_id, table, ident, "ok")
    nouv = {"id": rid, "Valeur_numerique": float(valeur), "Statut_validation": st_apres, "Version": version}
    return {"statut": "ok", "id": rid, "version": version, "statut_validation": st_apres, "jeton": jeton(nouv), "action": action}


def ecrire_hypothese(g, ptge_id: int, cle: str, valeur: float, statut_donnee: str, source: str, auteur: str,
                     jeton_attendu: Optional[str], d: Dict[str, bool], unite: str = "") -> Dict[str, Any]:
    ref = g.lire("Hypotheses_ref", {"Code": [cle]})
    extra = {"Hypothese_ref": ref[0]["id"]} if ref else {}
    return _ecrire(g, "Hypotheses", ptge_id, {"Cle": cle}, cle, valeur, statut_donnee, source, auteur, jeton_attendu, d, extra, unite)


def ecrire_levier(g, ptge_id: int, levier: str, bloc: str, cle: str, valeur: float, statut_donnee: str, source: str, auteur: str,
                  jeton_attendu: Optional[str], d: Dict[str, bool]) -> Dict[str, Any]:
    lev = g.lire("Leviers", {"Code": [levier]})
    if not lev:
        raise LookupError(f"Levier {levier} absent du catalogue national.")
    return _ecrire(g, "Leviers_valeurs", ptge_id, {"Levier": lev[0]["id"], "Bloc": bloc, "Cle_parametre": cle},
                   f"{levier}.{bloc}.{cle}", valeur, statut_donnee, source, auteur, jeton_attendu, d)


STATUT_SCENARIO = {"exploratoire": "exploratoire", "propose": "proposé", "verifie": "vérifié", "valide": "validé",
                   "abandonne": "abandonné"}
ORIGINE_SCENARIO = {"agora": "séance AGORA", "boussole": "ANALYSE", "programme": "import", "reference": "ANALYSE"}


def ecrire_scenario(g, ptge_id: int, sc: Dict[str, Any], auteur: str, d: Dict[str, bool],
                    version_reference: str = "") -> Dict[str, Any]:
    """Crée ou met à jour un scénario dans Grist (table Scenarios, clé Code) et ses leviers (Scenario_leviers).

    La référence S0 et le programme adopté (importé des livrables) ne s'écrivent jamais d'ici. Un scénario validé dans Grist
    n'est pas modifié : l'écriture est refusée, il faut créer un nouveau scénario."""
    if not d.get("modifier"):
        raise Refus("Vous n'avez pas le droit de modifier les données de ce PTGE.")
    if sc["id"] == "S0" or sc.get("origine") == "programme":
        raise Refus("La référence et le programme adopté ne s'écrivent pas depuis TERRITEAU.")
    act = g.lire("Scenarios", {"PTGE": [ptge_id], "Code": [sc["id"]]})
    act = act[0] if act else None
    if act and act.get("Statut_validation") == "validé":
        raise Refus(f"Le scénario {sc['id']} est validé dans Grist : il ne se modifie plus. Enregistrez-le sous un autre nom.")
    parent = None
    if sc.get("parent"):
        p = g.lire("Scenarios", {"PTGE": [ptge_id], "Code": [sc["parent"]]})
        parent = p[0]["id"] if p else None
    definition = {k: v for k, v in sc.items() if not k.startswith("_") and k not in ("statut_grist",)}
    statut = STATUT_SCENARIO.get(sc.get("statut") or "", "proposé")
    champs = {"Nom": sc.get("nom") or sc["id"], "Description": sc.get("description") or "",
              "Origine": ORIGINE_SCENARIO.get(sc.get("origine") or "", "ANALYSE"), "Statut_validation": statut,
              "Ajustement_VP_pct": float(sc.get("ajustement_vp_pct") or 0), "Auteur": auteur, "Date_modification": maintenant(),
              "Version_reference": version_reference, "Definition_complete": json.dumps(definition, ensure_ascii=False, default=str)}
    if parent:
        champs["Scenario_parent"] = parent
    # Agora, futurs possibles (29/12/2026) : trajectoire (ligne Grist « g<id> ») et hypothèses particulières
    if (sc.get("trajectoire") or "").startswith("g") and sc["trajectoire"][1:].isdigit():
        champs["Trajectoire"] = int(sc["trajectoire"][1:])
    if sc.get("hypotheses_particulieres"):
        champs["Hypotheses_particulieres"] = sc["hypotheses_particulieres"]
    if act is None:
        rid = g.ajouter("Scenarios", [{"PTGE": ptge_id, "Code": sc["id"], "Date_creation": maintenant(), **champs}])[0]
        action = "Création d'un scénario"
    else:
        rid = act["id"]
        g.modifier("Scenarios", [{"id": rid, **champs}])
        action = "Modification d'un scénario"
    # leviers : remplacés en bloc (la définition complète fait foi ; ces lignes servent à la lecture dans Grist)
    anciens = g.lire("Scenario_leviers", {"Scenario": [rid]})
    if anciens:
        g.actions([["BulkRemoveRecord", "Scenario_leviers", [r["id"] for r in anciens]]])
    codes = {r.get("Code"): r["id"] for r in g.lire("Leviers")}
    lignes = []
    for lid, p in (sc.get("leviers") or {}).items():
        if lid not in codes:
            continue
        p = p or {}
        autres = {k: v for k, v in p.items() if k not in ("adoption", "aide", "deploiement", "debut")}
        ligne = {"Scenario": rid, "Levier": codes[lid], "Adoption": p.get("adoption"), "Aide": p.get("aide"),
                 "Deploiement": p.get("deploiement"), "Date_debut": p.get("debut"),
                 "Parametres_complementaires": json.dumps(autres, ensure_ascii=False) if autres else ""}
        c = (sc.get("composition") or {}).get(lid) or {}   # composition du programme (descriptive)
        for k, col in (("conditions", "Conditions"), ("debut", "Annee_debut"), ("fin", "Annee_fin"), ("dependances", "Dependances")):
            if c.get(k) not in (None, ""):
                ligne[col] = c[k]
        lignes.append(ligne)
    if lignes:
        g.ajouter("Scenario_leviers", lignes)
    _journaliser(g, ptge_id, "Scenarios", sc["id"], act.get("Statut_validation") if act else None, sc.get("nom"), auteur, "",
                 act.get("Statut_validation") if act else None, statut, action,
                 origine="séance AGORA" if sc.get("origine") == "agora" else "ANALYSE")
    _synchro(g, ptge_id, "Scenarios", sc["id"], "ok")
    return {"statut": "ok", "id": rid, "action": action, "statut_validation": statut, "n_leviers": len(lignes)}


def ecrire_resultats(g, ptge_id: int, code_scenario: str, valeurs: List[Tuple[str, float, str, str]], horizon: str,
                     auteur: str, d: Dict[str, bool], ident_simulation: str = "", version_moteur: str = "",
                     version_donnees: str = "") -> Dict[str, Any]:
    """Écrit les résultats d'un scénario (table Resultats) : valeurs = [(code indicateur, valeur, unité, zone)].
    Chaque enregistrement est une nouvelle version : les calculs précédents ne sont plus effacés (28/12/2026, consigne « une
    nouvelle simulation crée une nouvelle version, sans écraser silencieusement les résultats précédents »). La colonne
    calculée ``En_vigueur`` de Grist marque le dernier calcul de chaque scénario et horizon. Si le dernier calcul enregistré
    porte déjà le même identifiant de simulation et les mêmes valeurs, rien n'est ajouté (pas de doublon).
    Chaque ligne porte le PTGE : la colonne est obligatoire et les règles d'accès s'appuient dessus."""
    if not d.get("modifier"):
        raise Refus("Vous n'avez pas le droit de modifier les données de ce PTGE.")
    sc = g.lire("Scenarios", {"PTGE": [ptge_id], "Code": [code_scenario]})
    if not sc:
        raise LookupError(f"Scénario {code_scenario} absent de Grist : enregistrez-le d'abord.")
    rid = sc[0]["id"]
    ind = {r.get("Code"): r["id"] for r in g.lire("Indicateurs")}
    anciens = [r for r in g.lire("Resultats", {"Scenario": [rid]}) if (r.get("Horizon") or "") == horizon]
    dates = sorted({r.get("Date_calcul") for r in anciens if r.get("Date_calcul")})
    precedent = [r for r in anciens if dates and r.get("Date_calcul") == dates[-1]]
    lignes, ignores = [], []
    for code, v, unite, zone in valeurs:
        if code not in ind:
            ignores.append(code)
            continue
        if v is None:
            continue
        lignes.append({"PTGE": ptge_id, "Scenario": rid, "Indicateur": ind[code], "Zone": zone or "bassin", "Horizon": horizon,
                       "Annee_type": "moyenne", "Valeur": float(v), "Unite": unite, "Date_calcul": maintenant(),
                       "Identifiant_simulation": ident_simulation, "Version_moteur": version_moteur, "Version_donnees": version_donnees})
    cle = lambda r: (r.get("Indicateur"), r.get("Zone") or "", round(float(r.get("Valeur") or 0), 6))
    if precedent and ident_simulation and all(r.get("Identifiant_simulation") == ident_simulation for r in precedent) \
            and sorted(map(cle, precedent)) == sorted(map(cle, lignes)):
        return {"statut": "ok", "n": 0, "ignores": ignores, "deja": True, "version": len(dates)}
    if lignes:
        g.ajouter("Resultats", lignes)
    g.modifier("Scenarios", [{"id": rid, "Identifiant_simulation": ident_simulation, "Version_moteur": version_moteur}])
    _journaliser(g, ptge_id, "Resultats", code_scenario, None, f"{len(lignes)} résultats ({horizon})", auteur, "", None, None,
                 "Enregistrement des résultats d'un scénario")
    _synchro(g, ptge_id, "Resultats", code_scenario, "ok")
    return {"statut": "ok", "n": len(lignes), "ignores": ignores, "deja": False, "version": len(dates) + (1 if lignes else 0)}


def tracer_ouverture(g, ptge_id: int, auteur: str, n_manques: int) -> None:
    try:
        g.ajouter("Synchronisations", [{"PTGE": ptge_id, "Date": maintenant(), "Sens": "Grist vers TERRITEAU", "Type_objet": "ouverture du PTGE",
                                        "Statut": "ok", "Erreur": f"{n_manques} données manquantes signalées" if n_manques else "",
                                        "Identifiant_objet": auteur}])
        g.modifier("PTGE", [{"id": ptge_id, "Date_derniere_synchronisation": maintenant(), "Statut_synchronisation": "ok"}])
    except Exception:
        pass
