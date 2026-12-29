# -*- coding: utf-8 -*-
"""
Étape 2 de l'Agora : état initial (29/12/2026)
==============================================
Prélèvements par usage (anneau), chiffres clés agricoles, liste des exploitations types, filières construites selon la
méthode en cinq temps, écart entre prélèvements simulés et déclarés.

Règles : une valeur sans source reste « non disponible » (jamais estimée pour combler un vide) ; une valeur calculée par
TERRITEAU est marquée comme telle (goutte violette « simulée » ou bleue « calculée ») ; les prélèvements déclarés à la BNPE
sont des prélèvements, jamais des volumes prélevables.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

SEUIL_ECART = 0.25   # au-delà de 25 % d'écart au déclaré médian, l'écart est signalé et doit être expliqué

METHODE_TYPOLOGIE = [
    ("Orientation technico-économique (OTEX)", "grandes cultures, élevage, maraîchage, arboriculture, viticulture, polyculture-élevage"),
    ("Taille", "surface agricole utile (SAU) et main-d'œuvre (UTA)"),
    ("Part irriguée", "surface irriguée rapportée à la SAU"),
    ("Cultures à forte valeur", "semences, légumes, fruits : la qualité exige souvent l'irrigation"),
    ("Techniques d'irrigation", "enrouleur, pivot, goutte-à-goutte : elles fixent l'efficience"),
    ("Accès à l'eau", "individuel ou collectif (ASA), ressource (cours d'eau, nappe, retenue)"),
    ("Croisement avec le sol et le climat", "réserve utile, petite région agricole : le besoin en eau en dépend"),
    ("Peu de types", "assez pour représenter la diversité, assez peu pour être discutés en atelier (le guide INRAE en retient de 5 à 15)"),
]

METHODE_FILIERES = [
    ("Inventorier les productions", "toutes les cultures et productions animales du territoire (registre parcellaire, recensement agricole)."),
    ("Repérer les productions irriguées", "celles dont une part de la surface est irriguée, et celles qui dépendent d'un fourrage irrigué."),
    ("Croiser surfaces, exploitations et volumes", "pour chaque production : surface totale et irriguée, nombre d'exploitations, volume d'eau mobilisé."),
    ("Estimer la valeur économique et la sensibilité à l'eau", "chiffre d'affaires ou valeur ajoutée, perte de rendement ou de qualité sans irrigation, contrats."),
    ("Regrouper et classer", "regrouper les productions en filières (opérateurs aval communs) et classer leur dépendance à l'eau : faible, moyenne, forte, à qualifier."),
]
DEPENDANCES = ["faible", "moyenne", "forte", "à qualifier"]


def _m3(l: Dict[str, Any], eff: float) -> float:
    return (l.get("apport_mm") or 0) * l["ha"] * 10 / (eff or 1) if l.get("irrigue") else 0.0


# ------------------------------------------------------------------------------------------------- prélèvements par usage
def prelevements_par_usage(u: Optional[Dict[str, Any]], data: Dict[str, Any], couleurs: Dict[str, str]) -> Dict[str, Any]:
    """Prélèvements déclarés par usage pour l'anneau : BNPE extraite pour le Diagnostic si disponible, sinon les volumes du
    jeu de données (avec leur source). Les dérivations de canaux et l'eau turbinée ne sont jamais additionnées."""
    if u and u.get("par_usage"):
        a = u["annee"]
        parts = [{"code": c, "libelle": u["libelles"].get(c, c).split(" (")[0], "m3": u["par_usage"][a].get(c, 0),
                  "couleur": couleurs.get(c, "#929292")} for c in u["codes"] if u["par_usage"][a].get(c, 0) > 0]
        src = (u.get("meta") or {}).get("source") or "BNPE (Hub'Eau, prélèvements en eau)"
        hors = [{"libelle": u["libelles"].get(k, k).split(" (")[0], "m3": v} for k, v in (u.get("hors") or {}).items()]
        return {"annee": a, "parts": parts, "total": sum(p["m3"] for p in parts), "source": f"{src} ; année {a}, dernière année consolidée.",
                "hors": hors, "nature": "observee"}
    t = data.get("territoire") or {}
    parts = []
    if t.get("volume_prelevable_nature") == "prelevements_bnpe" and t.get("volume_prelevable_actuel_mm3"):
        parts.append({"code": "IRR", "libelle": "Irrigation", "m3": t["volume_prelevable_actuel_mm3"] * 1e6, "couleur": couleurs.get("IRR", "#18753C")})
    if t.get("aep_total_mm3"):
        parts.append({"code": "AEP", "libelle": "Eau potable", "m3": t["aep_total_mm3"] * 1e6, "couleur": couleurs.get("AEP", "#000091")})
    if t.get("industrie_mm3"):
        parts.append({"code": "IND", "libelle": "Industrie", "m3": t["industrie_mm3"] * 1e6, "couleur": couleurs.get("IND", "#C3992A")})
    if not parts:
        return {"parts": [], "total": None, "source": "Non disponible : ni extraction BNPE ni volumes par usage pour ce territoire.", "hors": [], "nature": "manquante"}
    an = t.get("volume_prelevable_annee") or ""
    return {"annee": an, "parts": parts, "total": sum(p["m3"] for p in parts), "hors": [], "nature": "observee",
            "source": f"Volumes du jeu de données du territoire ({an}), prélèvements déclarés (BNPE) : à vérifier."}


# ------------------------------------------------------------------------------------------------- chiffres agricoles
def chiffres_agricoles(act: Dict[str, Any], prel: Dict[str, Any], elevage: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Chiffres clés : exploitations, SAU, surface irriguée, volume d'irrigation, UGB, abreuvement. Les quatre premiers
    décrivent les exploitations types de TERRITEAU (calculés), le volume d'irrigation est déclaré (BNPE)."""
    ty = list(act["types"].values())
    n = sum(t["n"] for t in ty)
    sau = sum(t["n"] * sum(l["ha"] for l in t["lignes"]) for t in ty)
    si = sum(t["n"] * sum(l["ha"] for l in t["lignes"] if l["irrigue"]) for t in ty)
    src_types = "Somme des exploitations types de TERRITEAU (nombre × surface par type), année médiane : représentation du territoire à valider en atelier."
    irr = next((p["m3"] for p in prel.get("parts") or [] if p["code"] == "IRR"), None)
    out = [{"libelle": "Exploitations agricoles", "valeur": n, "unite": "", "dec": 0, "nature": "estimee", "source": src_types},
           {"libelle": "Surface agricole utile", "valeur": sau, "unite": "ha", "dec": 0, "nature": "estimee", "source": src_types},
           {"libelle": "Surface irriguée", "valeur": si, "unite": "ha", "dec": 0, "nature": "estimee", "source": src_types,
            "detail": f"{si / sau * 100:.0f} % de la SAU".replace(".", ",") if sau else ""},
           {"libelle": "Volume prélevé pour l'irrigation", "valeur": irr / 1e6 if irr else None, "unite": "Mm³", "dec": 1, "nature": "observee" if irr else "manquante",
            "source": ("Prélèvements déclarés (BNPE) : " + prel.get("source", "")) if irr else "Non disponible."}]
    ra = (elevage or {}).get("ra") if elevage else None
    out.append({"libelle": "Cheptel", "valeur": ra.get("ugb") if ra else None, "unite": "UGB", "dec": 0, "nature": "observee" if ra else "manquante",
                "source": (ra.get("source") or "Recensement agricole 2020") if ra else
                "Non disponible : le cheptel du recensement agricole 2020 n'est pas extrait pour ce périmètre (secret statistique communal)."})
    ab = (ra or {}).get("total_m3") if ra else None
    out.append({"libelle": "Eau d'abreuvement", "valeur": ab / 1e6 if ab else None, "unite": "Mm³/an", "dec": 2, "nature": "estimee" if ab else "manquante",
                "source": ("Estimation TERRITEAU : cheptel du recensement × consommation par UGB (hypothèses « Élevage »).") if ab else
                "Non disponible sans cheptel du recensement ; une estimation à partir des seuls types figure plus bas (à titre indicatif)."})
    return out


# ------------------------------------------------------------------------------------------------- exploitations types
def liste_types(types: List[Dict[str, Any]], act_types: Dict[str, Any], cultures: Dict[str, Any],
                non_utilises: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for t in types:
        r = act_types.get(t["id"])
        if not r:
            continue
        sau = sum(l["ha"] for l in r["lignes"])
        si = sum(l["ha"] for l in r["lignes"] if l["irrigue"])
        par_cu: Dict[str, float] = {}
        for l in r["lignes"]:
            par_cu[l["culture"]] = par_cu.get(l["culture"], 0) + l["ha"]
        princ = [cultures.get(c, {}).get("libelle", c) for c, _ in sorted(par_cu.items(), key=lambda x: -x[1])[:3]]
        out.append({"id": t["id"], "nom": t["nom"], "court": t.get("court", ""), "recit": t.get("recit", ""), "n": t["nombre"], "sau": sau, "si": si,
                    "part": si / sau if sau else None, "cultures": princ, "otex": t.get("otex") or t.get("modele_regional") or "",
                    "acces": t.get("acces", ""), "source_eau": t.get("source_eau", ""), "statut": t.get("statut", ""), "utilise": True})
    out += [{"id": t["id"], "nom": t["nom"], "n": t["nombre"], "utilise": False, "statut": "non utilisée"} for t in non_utilises]
    return out


# ------------------------------------------------------------------------------------------------- filières
def filieres(fil: List[Dict[str, Any]], act: Dict[str, Any], data: Dict[str, Any], grist: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Filières du PTGE avec surfaces, exploitations et volumes : calculés par TERRITEAU pour les filières chiffrées (cultures
    des exploitations types), lus dans Grist pour les autres ; sinon « à renseigner »."""
    g = {(r.get("Libelle") or r.get("Code")): r for r in (grist or []) if r.get("Statut_validation") not in ("obsolète", "rejeté")}
    out = []
    for f in fil:
        x = dict(f)
        fid = f.get("id")
        if fid and f.get("niveau") == "chiffrée":
            tot = irr = vol = 0.0
            n = 0
            for t in act["types"].values():
                lg = [l for l in t["lignes"] if l.get("filiere") == fid]
                if lg:
                    n += t["n"]
                    tot += t["n"] * sum(l["ha"] for l in lg)
                    irr += t["n"] * sum(l["ha"] for l in lg if l["irrigue"])
                    vol += t["n"] * sum(_m3(l, t.get("efficience") or 1) for l in lg)
            fr = (act.get("filieres") or {}).get(fid) or {}
            x.update(surface=tot, surface_irr=irr, part=irr / tot if tot else None, n_expl=n, volume=vol, valeur=fr.get("va"),
                     valeur_lib="valeur ajoutée de la filière", calcule=True,
                     source="Calcul TERRITEAU : cultures des exploitations types rattachées à la filière, année médiane ; valeur ajoutée = production × VA par unité (jeu de données).")
        else:
            r = g.get(f.get("libelle")) or dict(f.get("chiffres") or {})
            x.update(surface=r.get("Surface_totale_ha"), surface_irr=r.get("Surface_irriguee_ha"), n_expl=r.get("Nb_exploitations"),
                     volume=r.get("Volume_m3"), valeur=r.get("Valeur_economique"), valeur_lib="chiffre d'affaires ou valeur ajoutée", calcule=False,
                     source=(r.get("Source_detail") or f.get("source") or "Saisie de l'animateur"))
            x["part"] = (x["surface_irr"] / x["surface"]) if x.get("surface") and x.get("surface_irr") is not None else None
        dep = (f.get("lien_eau") or "").split(" ")[0] if f.get("lien_eau") else ""
        x["dependance"] = {"forte": "forte", "moyenne": "moyenne", "faible": "faible"}.get(dep, "à qualifier")
        out.append(x)
    return out


# ------------------------------------------------------------------------------------------------- écart simulé / déclaré
def ecart(reconc: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Écart global entre le prélèvement simulé (année médiane) et le déclaré médian : m³, %, alerte au-delà de 25 %."""
    if not reconc:
        return None
    t = reconc["total"]
    dcl = (t.get("declare") or {}).get("moyenne")
    sim = t.get("simule_median")
    if not dcl or sim is None:
        return None
    return {"declare": dcl, "simule": sim, "ecart_m3": sim - dcl, "ecart_pct": (sim - dcl) / dcl, "alerte": abs(sim - dcl) / dcl > SEUIL_ECART,
            "sous_bassins": [l for l in reconc["lignes"] if l.get("alerte")]}
