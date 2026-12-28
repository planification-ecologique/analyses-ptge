# -*- coding: utf-8 -*-
"""
Remplacer la typologie d'un territoire sans reconstruire tout son jeu de données (28/12/2026)
=============================================================================================
Le jeu ``donnees/territoire_<id>.json`` a été complété après sa construction (calage des rendements du maïs, financeurs,
filières décrites, hypothèses ajoutées) : ``construire_territoire.py`` ne le reproduit plus à l'identique. Ce script
recalcule la typologie (``construire_typologie.py``, 12 types quand les données le permettent), assemble les types comme
``construire_territoire.py`` (noms, RICA, atelier d'élevage, maïs semence) et remplace **seulement** le bloc ``types`` et
l'hypothèse « typologie » du jeu existant. L'ancienne typologie est conservée dans ``donnees/typologie/archives/``.

    python outils/appliquer_typologie.py <id>
"""
from __future__ import annotations

import json
import os
import shutil
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ICI)
DON = os.path.join(os.path.dirname(ICI), "donnees")

import complements_territoire as CX  # noqa: E402
import construire_territoire as CT  # noqa: E402
import construire_typologie as TY  # noqa: E402


def appliquer(ident: str) -> dict:
    typo_f = os.path.join(DON, "typologie", f"{ident}_typologie.json")
    terr_f = os.path.join(DON, f"territoire_{ident}.json")
    arch = os.path.join(DON, "typologie", "archives")
    os.makedirs(arch, exist_ok=True)
    for f in (typo_f, terr_f):
        dest = os.path.join(arch, os.path.basename(f).replace(".json", "_6types_20261228.json"))
        if not os.path.exists(dest):
            shutil.copyfile(f, dest)
    types, ctl = TY.construire(ident)
    types = TY.scinder(types, ctl)
    ctl = {k: v for k, v in ctl.items() if not k.startswith("_")}
    with open(typo_f, "w", encoding="utf-8") as h:
        json.dump({"types": types, "controle": ctl}, h, ensure_ascii=False, indent=1)
    neuf = CT.construire(ident)
    cfg = CT.configuration(ident)
    if cfg.get("part_mais_semence"):
        CX.PART_SEMENCE = cfg["part_mais_semence"]
        neuf = CX.ajouter_mais_semence(neuf)
    with open(terr_f, encoding="utf-8") as h:
        d = json.load(h)
    d["types"] = neuf["types"]
    h_neuf = next((x for x in neuf["hypotheses"] if x["cle"] == "typologie"), None)
    if h_neuf:
        for i, x in enumerate(d["hypotheses"]):
            if x["cle"] == "typologie":
                d["hypotheses"][i] = dict(x, libelle=h_neuf["libelle"], valeur=h_neuf["valeur"],
                                          methode=h_neuf.get("methode", "") + " ; chaque type découpé commune par commune à la médiane "
                                          "(rotation, part irriguée des communes, sol, part des prairies permanentes), 12 types au plus "
                                          "(décision du 28/12/2026)")
    with open(terr_f, "w", encoding="utf-8") as h:
        json.dump(d, h, ensure_ascii=False, indent=1)
    return d


if __name__ == "__main__":
    for ident in sys.argv[1:] or ["garonne_amont"]:
        d = appliquer(ident)
        print(ident, len(d["types"]), "types,", sum(t["nombre"] for t in d["types"]), "exploitations")
        for t in d["types"]:
            print(" ", t["id"], t["nombre"], t["sol"], t["court"])
