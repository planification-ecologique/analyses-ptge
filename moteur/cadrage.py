# -*- coding: utf-8 -*-
"""
Étape 1 de l'Agora : cadrage du territoire (29/12/2026)
=======================================================
Périmètre géographique, acteurs concernés, objectifs du PTGE et enjeux prioritaires, puis la fiche de cadrage.

Lieu d'enregistrement : le référentiel Grist du PTGE quand il y est relié (tables ``Acteurs_locaux``, ``Objectifs_PTGE``,
``Enjeux``), sinon l'état local de l'application (clé ``cadrage``). Les lignes Grist ne sont jamais supprimées : un acteur
se désactive (``Actif``), un objectif ou un enjeu passe « obsolète ». Aucune personne n'est nommée : organismes, rôles et
coordonnées fonctionnelles seulement.

Les six objectifs proposés par défaut sont des intitulés génériques de démarche PTGE (instruction du 7 mai 2019, guide
INRAE 2019) : ils ne sont pas enregistrés tant que l'animateur ne les a pas retenus, et leurs valeurs (initiale, cible,
échéance) restent à renseigner : TERRITEAU n'en propose aucune.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

CATEGORIES_ACTEUR = ["usager", "bénéficiaire", "financeur", "gestionnaire", "acteur institutionnel"]
HORS_VIGUEUR = ("obsolète", "rejeté", "non utilisée")

OBJECTIFS_DEFAUT = [
    ("Réduire les prélèvements", "Volume prélevé en période d'étiage (Mm³)"),
    ("Améliorer l'équilibre quantitatif", "Écart entre prélèvements et volume prélevable (Mm³)"),
    ("Sécuriser les usages prioritaires", "Années de restriction de l'eau potable sur 10 ans"),
    ("Préserver les milieux aquatiques", "Respect du débit objectif d'étiage (années sur 5)"),
    ("Accompagner l'adaptation des activités agricoles", "Surface conduite avec des pratiques économes en eau (ha)"),
    ("Maintenir la viabilité économique des exploitations", "Excédent brut d'exploitation par type (€/exploitation)"),
]

# familles de l'annuaire national (boite_outils.ANNUAIRE) → catégorie proposée, que l'animateur corrige au besoin
CATEGORIE_FAMILLE = {"État et établissements publics": "acteur institutionnel", "Recherche et appui méthodologique": "acteur institutionnel",
                     "Collectivités et gestionnaires": "gestionnaire", "Usagers": "usager"}


def _txt(v) -> str:
    return "" if v is None else str(v).strip()


def _roles(r: Dict[str, Any]) -> List[str]:
    x = r.get("Roles") or []
    return [str(v) for v in (x[1:] if x and x[0] == "L" else x) if v]


# ------------------------------------------------------------------------------------------------- acteurs
def acteurs(grist: Optional[List[Dict[str, Any]]], etat: Dict[str, Any]) -> Dict[str, Any]:
    """Acteurs du PTGE : {lieu, actifs, inactifs}. Grist s'il est joignable (même vide), sinon l'état local."""
    if grist is not None:
        out = []
        for r in grist:
            if r.get("Statut_validation") in HORS_VIGUEUR:
                continue
            roles = _roles(r)
            cat = r.get("Categorie_acteur") or ("financeur" if any(v.startswith("financeur") for v in roles) else "")
            out.append({"rid": f"g{r['id']}", "organisme": r.get("Organisme") or "", "service": r.get("Service") or "",
                        "categorie": cat, "categorie_saisie": bool(r.get("Categorie_acteur")), "usage": r.get("Usage_eau") or "",
                        "territoire": r.get("Territoire_intervention") or "", "role": r.get("Role_PTGE") or ", ".join(roles),
                        "actif": r.get("Actif", True) is not False, "source": r.get("Source_detail") or "",
                        "statut": r.get("Statut_validation") or "", "origine": "Grist"})
        lieu = "grist"
    else:
        out = [dict(a, rid=str(i), origine="saisi") for i, a in enumerate((etat.get("cadrage") or {}).get("acteurs") or [])]
        lieu = "local"
    out.sort(key=lambda a: (CATEGORIES_ACTEUR.index(a["categorie"]) if a["categorie"] in CATEGORIES_ACTEUR else 9, a["organisme"].lower()))
    return {"lieu": lieu, "actifs": [a for a in out if a.get("actif", True)], "inactifs": [a for a in out if not a.get("actif", True)]}


def acteur_depuis_formulaire(f) -> Dict[str, Any]:
    cat = f.get("categorie", "")
    return {"organisme": _txt(f.get("organisme"))[:160], "categorie": cat if cat in CATEGORIES_ACTEUR else "",
            "usage": _txt(f.get("usage"))[:120], "territoire": _txt(f.get("territoire"))[:160], "role": _txt(f.get("role"))[:240],
            "source": _txt(f.get("source"))[:200], "actif": True}


def acteur_vers_grist(a: Dict[str, Any]) -> Dict[str, Any]:
    return {"Organisme": a["organisme"], "Categorie_acteur": a["categorie"], "Usage_eau": a["usage"], "Territoire_intervention": a["territoire"],
            "Role_PTGE": a["role"], "Source_detail": a.get("source") or "Saisie TERRITEAU (Agora, cadrage)", "Statut_donnee": "locale",
            "Actif": a.get("actif", True)}


def annuaire_proposable(annuaire: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Familles d'organismes de l'annuaire national, à importer comme acteurs (intitulé générique, à préciser)."""
    return [{"cle": f"{i}-{j}", "famille": fam["famille"], "organisme": o[0], "role": o[1], "categorie": CATEGORIE_FAMILLE.get(fam["famille"], "")}
            for i, fam in enumerate(annuaire) for j, o in enumerate(fam["organismes"])]


# ------------------------------------------------------------------------------------------------- objectifs
def _f(v) -> Optional[float]:
    try:
        return float(str(v).replace(" ", "").replace(",", ".")) if _txt(v) else None
    except ValueError:
        return None


def objectifs(grist: Optional[List[Dict[str, Any]]], etat: Dict[str, Any]) -> Dict[str, Any]:
    """Objectifs : ceux enregistrés (Grist ou état local) puis les objectifs par défaut non encore retenus."""
    if grist is not None:
        enr = [{"rid": f"g{r['id']}", "intitule": r.get("Intitule") or "", "description": r.get("Description") or "",
                "indicateur": r.get("Indicateur") or "", "unite": r.get("Unite") or "", "valeur_initiale": r.get("Valeur_initiale"),
                "cible": r.get("Cible"), "echeance": r.get("Echeance"), "retenu": bool(r.get("Retenu")), "statut": r.get("Statut_validation") or "",
                "ordre": r.get("Ordre") or 99, "origine": "Grist"}
               for r in grist if r.get("Statut_validation") not in HORS_VIGUEUR]
        lieu = "grist"
    else:
        enr = [dict(o, rid=str(i), origine="saisi") for i, o in enumerate((etat.get("cadrage") or {}).get("objectifs") or [])
               if o.get("statut") not in HORS_VIGUEUR]
        lieu = "local"
    enr.sort(key=lambda o: (o.get("ordre") or 99, o["intitule"].lower()))
    deja = {o["intitule"].strip().lower() for o in enr}
    defauts = [{"rid": f"d{i}", "intitule": t, "indicateur": ind, "defaut": True} for i, (t, ind) in enumerate(OBJECTIFS_DEFAUT)
               if t.lower() not in deja]
    return {"lieu": lieu, "enregistres": enr, "defauts": defauts}


def objectif_depuis_formulaire(f) -> Dict[str, Any]:
    ech = _txt(f.get("echeance"))
    return {"intitule": _txt(f.get("intitule"))[:200], "description": _txt(f.get("description"))[:1000],
            "indicateur": _txt(f.get("indicateur"))[:200], "unite": _txt(f.get("unite"))[:40],
            "valeur_initiale": _f(f.get("valeur_initiale")), "cible": _f(f.get("cible")),
            "echeance": int(ech) if ech.isdigit() and 2020 <= int(ech) <= 2100 else None, "retenu": True}


def objectif_vers_grist(o: Dict[str, Any]) -> Dict[str, Any]:
    return {"Intitule": o["intitule"], "Description": o.get("description", ""), "Indicateur": o.get("indicateur", ""), "Unite": o.get("unite", ""),
            "Valeur_initiale": o.get("valeur_initiale"), "Cible": o.get("cible"), "Echeance": o.get("echeance"), "Retenu": o.get("retenu", True)}


# ------------------------------------------------------------------------------------------------- enjeux
def enjeux(grist: Optional[List[Dict[str, Any]]], etat: Dict[str, Any]) -> Dict[str, Any]:
    """Enjeux du territoire : Grist s'il en contient pour ce PTGE, sinon le registre local (issu des études du territoire)."""
    g = [r for r in (grist or []) if r.get("Statut_validation") not in HORS_VIGUEUR]
    if g:
        out = [{"rid": f"g{r['id']}", "code": r.get("Code") or "", "libelle": r.get("Libelle") or "", "description": r.get("Description") or "",
                "retenu": bool(r.get("Retenu")), "priorite": r.get("Priorite"), "justification": r.get("Justification") or "",
                "statut": r.get("Statut_validation") or "", "origine": "Grist"} for r in g]
        lieu = "grist"
    else:
        out = [{"rid": str(i), "code": x.get("id", ""), "libelle": x.get("libelle", ""), "description": x.get("source", ""),
                "retenu": bool(x.get("retenu")), "priorite": x.get("priorite"), "justification": x.get("justification", ""),
                "statut": x.get("statut", ""), "origine": "registre local", "source": x.get("source", "")}
               for i, x in enumerate(etat.get("enjeux") or [])]
        lieu = "grist_vide" if grist is not None else "local"
    out.sort(key=lambda x: (not x["retenu"], x["priorite"] or 99, x["code"]))
    return {"lieu": lieu, "liste": out, "retenus": [x for x in out if x["retenu"]]}


def lire_priorites(f, liste: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Valeurs saisies dans le formulaire des enjeux : [{rid, retenu, priorite, justification}] (lignes modifiées seulement)."""
    out = []
    for x in liste:
        r = x["rid"]
        pr = _txt(f.get(f"priorite_{r}"))
        y = {"rid": r, "retenu": f.get(f"retenu_{r}") == "1", "priorite": int(pr) if pr.isdigit() and 0 < int(pr) < 100 else None,
             "justification": _txt(f.get(f"justification_{r}"))[:1000]}
        if (y["retenu"], y["priorite"], y["justification"]) != (x["retenu"], x["priorite"], x["justification"]):
            out.append(dict(x, **y))
    return out


# ------------------------------------------------------------------------------------------------- périmètre et fiche
def perimetre(ref: Dict[str, Any], sources: List[str]) -> Dict[str, Any]:
    """Bandeau « Périmètre géographique » : surface, communes, sous-bassins ; valeur absente = non disponible."""
    src = " ; ".join(sources) if sources else "Configuration du périmètre TERRITEAU"
    com = ref.get("communes") or {}
    return {
        "texte": ref.get("perimetre") or "",
        "surface": ref.get("surface_km2"), "surface_src": f"Surface calculée sur le périmètre élargi ({src}).",
        "communes": ref.get("n_communes"), "communes_src": (f"Communes dont au moins 1 % de la surface est dans le périmètre ({src}) ; "
                                                             f"{com.get('strict')} pour le périmètre strict.") if com else
                                                            "Liste des communes non disponible pour ce périmètre.",
        "sous_bassins": [s.get("nom") for s in ref.get("sous_bassins") or [] if s.get("nom")],
        "sous_bassins_src": "Sous-bassins de gestion retenus par TERRITEAU pour ce PTGE (données du territoire, à vérifier).",
        "departements": ref.get("departements") or [],
        "structure": ref.get("structure_porteuse") or "",
    }
