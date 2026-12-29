# -*- coding: utf-8 -*-
"""Agora, étape 7 « Comparaison et restitution » (29/12/2026).

Tableau côte à côte de deux scénarios ou plus, face au scénario sans projet, à l'horizon, année médiane :
coûts, VAN, prélèvements évités par usage (irrigation, eau potable, industrie : jamais additionnés entre eux ni aux
autres effets sur l'eau, décision D5), surface irriguée, filières, effets environnementaux et sociaux ; matrice du
guide INRAE (intérêt général × rentabilité privée).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def _surface_irriguee(types: Dict[str, Any]) -> float:
    return sum(t["n"] * sum(l["ha"] for l in t.get("lignes") or [] if l.get("irrigue")) for t in types.values())


def _d(a, b):
    return (a - b) if a is not None and b is not None else None


def lignes(calc: dict, ids: List[str], noms: Dict[str, str], amc_cat: Optional[Dict[str, Dict[str, Optional[float]]]] = None) -> Dict[str, Any]:
    r0 = calc["res"]["S0"]
    m0 = r0["annees"]["mediane"]
    h0 = m0["hydro"]
    si0 = _surface_irriguee(m0["types"])
    col = []
    for sid in ids:
        r, ev = calc["res"][sid], calc["ev"].get(sid) or {}
        m = r["annees"]["mediane"]
        h = m["hydro"]
        si = _surface_irriguee(m["types"])
        ee = ev.get("effets_eau") or {}
        col.append({
            "id": sid, "nom": noms.get(sid, sid),
            "investissement": ev.get("capex"), "fonctionnement": ev.get("om"), "cout_public": ev.get("cout_public"),
            "van_eco": ev.get("van_eco"), "van_privee": ev.get("van_privee"),
            "evite_irrigation": _d(h0.get("preleve_milieu_agri"), h.get("preleve_milieu_agri")),
            "evite_aep": _d(h0.get("aep"), h.get("aep")), "evite_industrie": _d(h0.get("industrie"), h.get("industrie")),
            "surface_irriguee": si, "delta_surface": round(si - si0) or 0,
            "va_filieres": _d(r["esp"].get("va_filieres"), r0["esp"].get("va_filieres")),
            "emplois_filieres": _d(r["esp"].get("emplois_filieres"), r0["esp"].get("emplois_filieres")),
            "etiage": _d(h0.get("impact_etiage_agri"), h.get("impact_etiage_agri")),
            "consommation": (ee.get("consommation") or {}).get("valeur"),
            "emplois_agri": _d(r["esp"].get("emplois_agri"), r0["esp"].get("emplois_agri")),
            "sous_seuil": _d(r["esp"].get("nb_sous_seuil"), r0["esp"].get("nb_sous_seuil")),
            "amc": (amc_cat or {}).get(sid) or {},
            "quadrant": ev.get("quadrant"),
        })
    return {"colonnes": col, "surface_ref": si0}


# (clé, libellé, unité, diviseur, décimales, signe, groupe, définition)
LIGNES = [
    ("investissement", "Investissement total", "M€", 1e6, 2, False, "Coûts", "Investissements de toutes les actions, aides comprises."),
    ("fonctionnement", "Fonctionnement", "M€/an", 1e6, 2, False, "Coûts", "Charges annuelles d'entretien et de fonctionnement des actions."),
    ("cout_public", "Coût public actualisé", "M€", 1e6, 1, False, "Coûts", "Aides publiques actualisées sur la durée d'analyse."),
    ("van_eco", "VAN économique (intérêt général)", "M€", 1e6, 1, True, "Rentabilité", "Valeur ajoutée créée pour le territoire, nette des coûts, actualisée."),
    ("van_privee", "VAN financière des irrigants (FNTA)", "M€", 1e6, 1, True, "Rentabilité", "Flux de trésorerie des exploitations irrigantes, aides comprises, actualisés."),
    ("evite_irrigation", "Prélèvements évités : irrigation", "Mm³/an", 1e6, 2, True, "Prélèvements évités (non additionnés)", "Prélèvement agricole dans le milieu (cours d'eau et nappes, hors eau prise dans une retenue) du scénario sans projet moins celui du scénario, année médiane."),
    ("evite_aep", "Prélèvements évités : eau potable", "Mm³/an", 1e6, 2, True, "Prélèvements évités (non additionnés)", "Prélèvement pour l'eau potable du scénario sans projet moins celui du scénario, année médiane."),
    ("evite_industrie", "Prélèvements évités : industrie", "Mm³/an", 1e6, 2, True, "Prélèvements évités (non additionnés)", "Prélèvement industriel du scénario sans projet moins celui du scénario, année médiane."),
    ("surface_irriguee", "Surface irriguée", "ha", 1, 0, False, "Agriculture et filières", "Surface irriguée des exploitations types × nombre d'exploitations, année médiane."),
    ("va_filieres", "Valeur ajoutée des filières (écart)", "M€/an", 1e6, 2, True, "Agriculture et filières", "Écart au scénario sans projet, moyenne des années."),
    ("emplois_filieres", "Emplois des filières (écart)", "ETP", 1, 0, True, "Agriculture et filières", "Écart au scénario sans projet."),
    ("etiage", "Baisse de l'impact agricole à l'étiage", "Mm³", 1e6, 2, True, "Effets environnementaux", "Prélèvement dans le milieu moins retours, à l'étiage ; positif = moins d'impact."),
    ("consommation", "Réduction de la consommation nette", "Mm³/an", 1e6, 2, True, "Effets environnementaux", "Eau évaporée par les cultures et non restituée ; effet distinct des prélèvements évités."),
    ("emplois_agri", "Emplois agricoles (écart)", "ETP", 1, 0, True, "Effets sociaux", "Écart au scénario sans projet."),
    ("sous_seuil", "Exploitations sous le seuil de revenu (écart)", "exploitations", 1, 0, True, "Effets sociaux", "Négatif = moins d'exploitations en difficulté."),
]
