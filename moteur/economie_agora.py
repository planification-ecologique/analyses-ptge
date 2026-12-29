# -*- coding: utf-8 -*-
"""Agora, étape 5 « Analyse économique et financière » (29/12/2026).

- Analyse financière du point de vue des acteurs agricoles : investissement porté par les exploitants et leurs
  structures collectives, subventions, reste à charge, variation d'EBE des irrigants (économies de charges et gains
  de production), VAN financière (FNTA), TRI, délai de récupération, besoin d'accompagnement (aide qui équilibre la FNTA
  comparée à l'aide prévue).
- Tests de sensibilité : une variante est un jeu d'hypothèses modifiées, enregistré à part (« variante_eco ») ; il ne
  remplace jamais les hypothèses du PTGE. « Revenir aux hypothèses initiales » efface la variante, pas les résultats.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

# Porteurs comptés comme acteurs agricoles (exploitants et structures collectives d'irrigation)
def agricole(porteur: str) -> bool:
    p = (porteur or "").lower()
    return p.startswith("exploit") or "asa" in p or "irrig" in p or "gestionnaire" in p or "cuma" in p


def financier(calc: dict, ids: List[str], noms: Dict[str, str]) -> List[Dict[str, Any]]:
    out = []
    for sid in ids:
        ev = calc["ev"].get(sid) or {}
        par = ((calc["res"].get(sid) or {}).get("couts") or {}).get("par_levier") or {}
        inv = sum(v.get("capex") or 0 for v in par.values() if agricole(v.get("porteur")))
        aide = sum(v.get("aide_capex") or 0 for v in par.values() if agricole(v.get("porteur")))
        taux = aide / inv if inv else None
        eq = ev.get("aide_equilibre_irrigants")
        if ev.get("van_privee") is None:
            besoin, niveau = "non calculé (programme lu dans un livrable)", "a-qualifier"
        elif ev["van_privee"] >= 0:
            besoin, niveau = "FNTA positive avec les aides prévues", "faible"
        elif eq is None:
            besoin, niveau = "aide d'équilibre non calculable : l'action ne couvre pas ses charges courantes", "forte"
        else:
            besoin = f"aide de {eq * 100:.0f} % pour équilibrer la FNTA" + (f" (prévue : {taux * 100:.0f} %)" if taux is not None else "")
            niveau = "forte" if taux is not None and eq - taux > 0.2 else "moyenne"
        out.append({"id": sid, "nom": noms.get(sid, sid), "investissement": inv or None, "subventions": aide if inv else None,
                    "reste": (inv - aide) if inv else None, "taux_aide": taux, "delta_ebe": ev.get("delta_ebe_irrigants"),
                    "van_privee": ev.get("van_privee"), "tri_prive": ev.get("tri_prive"), "retour_prive": ev.get("retour_prive"),
                    "aide_equilibre": eq, "besoin": besoin, "niveau": niveau})
    return out


# ------------------------------------------------------------------------------------------------ variante
# (clé, libellé, nature, bornes ou options) ; les valeurs numériques en % sont saisies en %
PARAMS_VARIANTE = [
    ("marche", "Prix agricoles", "reference", None),
    ("intrants", "Énergie et intrants", "reference", None),
    ("climat", "Climat", "reference", None),
    ("adaptation", "Adaptation spontanée des assolements", "reference", None),
    ("taux_actualisation_collectif", "Taux d'actualisation, société (%)", "pct", (0.0, 10.0)),
    ("taux_actualisation_prive", "Taux d'actualisation, irrigants (%)", "pct", (0.0, 15.0)),
    ("reduction_reglementaire_pct", "Baisse réglementaire du volume prélevable (%)", "nombre", (0.0, 80.0)),
    ("baisse_disponibilite_2050", "Baisse de la ressource naturelle en 2050 (%)", "pct", (0.0, 80.0)),
    ("majoration_erc_pct", "Majoration ERC des infrastructures (%)", "nombre", (0.0, 50.0)),
    ("multiplicateur_filieres", "Coefficient d'entraînement des filières", "nombre", (0.0, 2.0)),
]


def valeurs_initiales(ctx: dict, hyp: dict, reference: dict) -> Dict[str, Any]:
    out = {}
    for k, _, nat, _ in PARAMS_VARIANTE:
        if nat == "reference":
            out[k] = reference.get(k)
        else:
            v = ctx.get(k, hyp.get(k))
            out[k] = None if v is None else float(v) * (100 if nat == "pct" else 1)
    return out


def variante_depuis_formulaire(f, initiales: Dict[str, Any], options: Dict[str, list]) -> Dict[str, Dict[str, Any]]:
    """Ne garde que ce qui diffère des valeurs initiales, dans les bornes."""
    ref, val = {}, {}
    for k, _, nat, bornes in PARAMS_VARIANTE:
        raw = (f.get(k) or "").strip()
        if not raw:
            continue
        if nat == "reference":
            if raw in options.get(k, []) and raw != initiales.get(k):
                ref[k] = raw
            continue
        try:
            x = float(raw.replace(",", ".").replace(" ", ""))
        except ValueError:
            continue
        if not (bornes[0] <= x <= bornes[1]) or (initiales.get(k) is not None and abs(x - initiales[k]) < 1e-9):
            continue
        val[k] = x / 100 if nat == "pct" else x
    return {"reference": ref, "valeurs": val}


def etat_variante(etat: dict, variante: dict) -> dict:
    e = copy.deepcopy(etat)
    e["valeurs"] = dict(e.get("valeurs") or {}, **(variante.get("valeurs") or {}))
    e["reference"] = dict(e.get("reference") or {}, **(variante.get("reference") or {}))
    return e


def comparer(calc0: dict, calc1: dict, ids: List[str], noms: Dict[str, str]) -> List[Dict[str, Any]]:
    out = []
    for sid in ids:
        a, b = calc0["ev"].get(sid) or {}, calc1["ev"].get(sid) or {}
        lig = {"id": sid, "nom": noms.get(sid, sid)}
        for k in ("van_eco", "van_privee"):
            lig[k] = (a.get(k), b.get(k), (b[k] - a[k]) if a.get(k) is not None and b.get(k) is not None else None)
        pa = ((a.get("effets_eau") or {}).get("prelevements") or {}).get("valeur")
        pb = ((b.get("effets_eau") or {}).get("prelevements") or {}).get("valeur")
        lig["prel"] = (pa, pb)
        lig["signe_change"] = lig["van_eco"][0] is not None and lig["van_eco"][1] is not None and (lig["van_eco"][0] >= 0) != (lig["van_eco"][1] >= 0)
        out.append(lig)
    return out


def resume(variante: dict, initiales: dict, libelles: Dict[str, Dict[str, str]]) -> List[str]:
    lib = {k: l for k, l, _, _ in PARAMS_VARIANTE}
    nat = {k: n for k, _, n, _ in PARAMS_VARIANTE}
    out = []
    for k, v in (variante.get("reference") or {}).items():
        out.append(f"{lib[k]} : {libelles.get(k, {}).get(initiales.get(k), initiales.get(k))} → {libelles.get(k, {}).get(v, v)}")
    for k, v in (variante.get("valeurs") or {}).items():
        x = v * 100 if nat[k] == "pct" else v
        out.append(f"{lib[k]} : {initiales.get(k):g} → {x:g}".replace(".", ","))
    return out
