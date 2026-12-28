# -*- coding: utf-8 -*-
"""
Instantané de la structure du Grist réel (colonnes et règles d'accès), en lecture seule
======================================================================================
Le Grist réel fait foi. Ce module enregistre sa structure dans ``referentiel_grist/instantanes/`` et la compare au code
(``schema.py``, ``acces.py``) : ``tests/test_ecarts_grist.py`` échoue dès qu'un écart apparaît.

Usage :
    python -m referentiel_grist.instantane            # rafraîchit les deux instantanés depuis le Grist (clé dans l'environnement)
    python -m referentiel_grist.instantane --ecarts   # affiche les écarts code ↔ instantané, sans connexion

N'écrit jamais dans le Grist. Les instantanés ne contiennent que la structure (pas de données, pas d'adresses).
Ne jamais lancer ``construire.py`` ni ``acces.appliquer`` sur le document réel si ``--ecarts`` signale un écart.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Dict, List, Tuple

DOSSIER = os.path.join(os.path.dirname(__file__), "instantanes")
COLONNES = os.path.join(DOSSIER, "grist_reel_colonnes.json")
ACCES = os.path.join(DOSSIER, "grist_reel_acces.json")


def rafraichir(g) -> Tuple[int, int]:
    """Lit la structure du document (métadonnées Grist) et l'enregistre. Renvoie (colonnes, règles)."""
    tables = {r["id"]: r["tableId"] for r in g.lire("_grist_Tables")}
    cols = []
    for c in sorted(g.lire("_grist_Tables_column"), key=lambda c: (c["parentId"], c.get("parentPos") or 0)):
        t = tables.get(c["parentId"], "")
        if not t or "summary" in t or c["colId"].startswith("gristHelper") or c["colId"] == "manualSort":
            continue
        cols.append({k: c.get(k) for k in ("colId", "type", "isFormula", "formula", "label", "description", "widgetOptions",
                                           "parentPos")} | {"tableId": t})
    res = [{"id": r["id"], "tableId": r["tableId"], "colIds": r["colIds"]} for r in g.lire("_grist_ACLResources")]
    rules = [{k: r.get(k) for k in ("id", "resource", "aclFormula", "permissionsText", "rulePos", "memo", "userAttributes")}
             for r in g.lire("_grist_ACLRules")]
    os.makedirs(DOSSIER, exist_ok=True)
    json.dump(cols, open(COLONNES, "w", encoding="utf-8"), ensure_ascii=False)
    json.dump({"resources": res, "rules": rules}, open(ACCES, "w", encoding="utf-8"), ensure_ascii=False)
    return len(cols), len(rules)


def ecarts() -> List[str]:
    """Écarts entre le code (schema.py, acces.py) et les instantanés : tables, colonnes, types, formules, choix, règles."""
    from . import acces as A
    from . import schema as SC
    out: List[str] = []
    snap = json.load(open(COLONNES, encoding="utf-8"))
    L: Dict[Tuple[str, str], dict] = {(c["tableId"], c["colId"]): c for c in snap}
    tables_reel = {t for t, _ in L}
    for t in sorted(tables_reel - set(SC.TABLES)):
        out.append(f"table absente du schéma : {t}")
    for t in SC.T:
        if t.id not in tables_reel:
            out.append(f"table absente du Grist : {t.id}")
            continue
        ids = {c.id for c in t.cols}
        for (tt, cid) in L:
            if tt == t.id and cid not in ids:
                out.append(f"colonne absente du schéma : {t.id}.{cid}")
        for c in t.cols:
            g = L.get((t.id, c.id))
            if g is None:
                out.append(f"colonne absente du Grist : {t.id}.{c.id}")
                continue
            ts = f"{c.type}:{c.ref}" if c.type in ("Ref", "RefList") else c.type
            if ts != g["type"]:
                out.append(f"type différent : {t.id}.{c.id} (code {ts}, Grist {g['type']})")
            f_code, f_reel = (c.formula or c.trigger or "").strip(), (g["formula"] or "").strip()
            k_code = "formule" if c.formula else ("déclenchement" if c.trigger else "donnée")
            k_reel = "formule" if (g["isFormula"] and f_reel) else ("déclenchement" if f_reel else "donnée")
            if f_code != f_reel or k_code != k_reel:
                out.append(f"formule différente : {t.id}.{c.id} ({k_code} / {k_reel})")
            wo = json.loads(g["widgetOptions"]) if g["widgetOptions"] else {}
            if list(c.choices or []) != list(wo.get("choices") or []):
                out.append(f"choix différents : {t.id}.{c.id}")
    acl = json.load(open(ACCES, encoding="utf-8"))
    res = {r["id"]: (r["tableId"], r["colIds"]) for r in acl["resources"]}
    R: Dict[Tuple[str, str], list] = {}
    for r in sorted(acl["rules"], key=lambda r: r["rulePos"]):
        if r.get("userAttributes"):
            continue
        R.setdefault(res[r["resource"]], []).append((r["aclFormula"], r["permissionsText"], r.get("memo") or ""))
    C = A.regles()
    for k in R:
        if k not in C:
            out.append(f"règles absentes du code : {k}")
    for k, v in C.items():
        if k not in R:
            out.append(f"règles absentes du Grist : {k}")
        elif v != R[k]:
            out.append(f"règles différentes : {k}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--ecarts" in sys.argv:
        e = ecarts()
        print("\n".join(e) if e else "aucun écart entre le code et le Grist réel (instantanés)")
    else:
        from .client import Grist
        n, m = rafraichir(Grist())
        print(f"instantané enregistré : {n} colonnes, {m} règles d'accès")
