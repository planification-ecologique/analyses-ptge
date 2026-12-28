# -*- coding: utf-8 -*-
"""Module Diagnostic (28/12/2026) : lecture des données extraites par outils/diagnostic_extraire.py et mise en forme.

Aucune valeur n'est complétée ou extrapolée ici : un bloc absent ou en erreur est affiché « Analyse à approfondir ».
Les prélèvements BNPE sont des volumes déclarés prélevés, jamais des volumes prélevables.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIER = os.path.join(ICI, "donnees", "diagnostic")

ONGLETS = [("synthese", "Synthèse", "fr-icon-file-text-line"), ("ressource", "La ressource", "fr-icon-drop-line"),
           ("usages", "Les usages", "fr-icon-pie-chart-2-line"), ("vulnerabilites", "Les vulnérabilités", "fr-icon-alert-line")]

COULEURS_USAGES = {"AEP": "#000091", "IRR": "#18753C", "IND": "#C3992A", "CAN": "#7F7F7F", "ENE": "#CE614A", "LOI": "#A558A0",
                   "TER": "#009081", "ECR": "#6A6AF4"}
COULEURS_ONDE = {"Ecoulement visible acceptable": "#18753C", "Ecoulement visible": "#68A532", "Ecoulement visible faible": "#C3992A",
                 "Ecoulement non visible": "#E4794A", "Assec": "#CE0500"}
COULEURS_VIGIEAU = {"aucune": "#E5E5E5", "vigilance": "#FFE552", "alerte": "#FCC63A", "alerte renforcée": "#FC5D00", "crise": "#CE0500"}
COULEURS_OTEX = ["#18753C", "#68A532", "#C3992A", "#E4794A", "#CE614A", "#A558A0", "#6A6AF4", "#000091", "#009081", "#7F7F7F",
                 "#B34000", "#3A55D1"]
COUCHES = {"prelevements", "stations_hydro", "onde", "piezometres", "cours_eau", "masses_eau_riviere", "masses_eau_souterraines",
           "obstacles", "plans_eau", "steu", "climat", "communes_agri"}


def charger(tid: str) -> Optional[Dict[str, Any]]:
    f = os.path.join(DOSSIER, tid or "", "diagnostic.json")
    if not tid or not os.path.isfile(f):
        return None
    with open(f, encoding="utf-8") as h:
        d = json.load(h)
    dates = [v["meta"]["extraction"] for v in d.values() if isinstance(v, dict) and "meta" in v]
    d.setdefault("extraction", max(dates) if dates else "")
    d.setdefault("perimetre", {"surface_km2": None})
    return d


def chemin_couche(tid: str, nom: str) -> Optional[str]:
    if nom not in COUCHES:
        return None
    f = os.path.join(DOSSIER, tid, "couches", f"{nom}.geojson")
    return f if os.path.isfile(f) else None


def source(m: Optional[Dict[str, Any]]) -> str:
    """Texte de la goutte d'information : source, extraction, limites."""
    if not m:
        return ""
    t = f"{m['source']}."
    if m.get("extraction"):
        t += f" Extraction du {m['extraction'][8:10]}/{m['extraction'][5:7]}/{m['extraction'][:4]}."
    if m.get("limites"):
        t += " " + m["limites"]
    return t


def nature(m: Optional[Dict[str, Any]]) -> str:
    return {"observée": "observee", "estimée": "estimee", "simulée": "simulee"}.get((m or {}).get("nature"), "observee")


# Usages BNPE non additionnés aux prélèvements : l'eau turbinée est restituée au cours d'eau, les canaux sont des dérivations
# (comme sur la Synthèse, « hors canaux »). Ils sont affichés à part.
HORS_TOTAL = {"BAR": "eau turbinée par les barrages, restituée au cours d'eau", "CAN": "dérivations des canaux"}


def annee_consolidee(p: Dict[str, Any]) -> Optional[str]:
    """Dernière année BNPE dont le total atteint au moins 80 % de la médiane des cinq années précédentes (déclarations
    incomplètes les dernières années)."""
    tot = {a: sum(x for u, x in v.items() if u not in HORS_TOTAL) for a, v in p.get("par_usage", {}).items()}
    ans = sorted(tot)
    for a in reversed(ans):
        prev = sorted(tot[x] for x in ans if x < a)[-5:]
        if not prev:
            return a
        med = sorted(prev)[len(prev) // 2]
        if tot[a] >= 0.8 * med:
            return a
    return None


def usages(d: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    p = (d or {}).get("prelevements")
    if not p or not p.get("annees"):
        return None
    a = annee_consolidee(p)
    ans = p["annees"]
    dix = [x for x in ans if a and x <= a][-10:]
    pu = {x: {u: v for u, v in p["par_usage"][x].items() if u not in HORS_TOTAL} for x in ans}
    tot = sum(pu[a].values())
    moy = sum(sum(pu[x].values()) for x in dix) / len(dix)
    codes = sorted({u for x in dix for u in pu[x]}, key=lambda u: -sum(pu[x].get(u, 0) for x in dix))
    sb: Dict[str, Dict[str, float]] = {}
    for k, v in p["par_sous_bassin"].get(a, {}).items():
        s, u = k.split("|")
        if u not in HORS_TOTAL:
            sb.setdefault(s, {})[u] = v
    milieu = None                      # répartition par ressource, hors usages non additionnés (extractions postérieures au 28/12/2026)
    if any("|" in k for k in p["par_milieu"].get(a, {})):
        milieu = {}
        for x in ans:
            m = milieu.setdefault(x, {})
            for k, v in p["par_milieu"][x].items():
                u, mi = k.split("|")
                if u not in HORS_TOTAL:
                    m[mi] = m.get(mi, 0) + v
    hors = {u: p["par_usage"][a].get(u, 0) for u in HORS_TOTAL if p["par_usage"][a].get(u)}
    return {"annee": a, "annees": dix, "total": tot, "moyenne": moy, "codes": codes, "libelles": p["usages"],
            "derniere": ans[-1], "par_usage": pu, "par_milieu": milieu, "sous_bassins": sb, "meta": p["meta"], "hors": hors,
            "aep": pu[a].get("AEP", 0), "industrie": [(x, pu[x].get("IND", 0)) for x in dix]}


def debits(d: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    h = (d or {}).get("hydrometrie")
    if not h or not h.get("qmj"):
        return None
    serie = h["qmj"]
    # moyenne glissante de 7 jours pour la lecture ; minimum annuel (VCN7 approché) pour repérer les étiages
    vcn = {}
    for i in range(6, len(serie)):
        an = serie[i][0][:4]
        m = sum(x[1] for x in serie[i - 6:i + 1]) / 7
        vcn[an] = min(vcn.get(an, m), m)
    return {"serie": serie, "vcn7": vcn, "reference": h["reference"], "meta": h["meta"]}


def bas(d: Dict[str, Any], cle: str) -> Optional[str]:
    """Erreur d'extraction d'un bloc (affichée comme limite)."""
    return ((d or {}).get("erreurs") or {}).get(cle)
