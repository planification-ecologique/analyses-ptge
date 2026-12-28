# -*- coding: utf-8 -*-
"""
Fusion D3 (27/12/2026) : les financeurs sont lus dans l'annuaire unique (Acteurs_locaux, rôle « financeur » ou
« financeur potentiel »), sans confondre financeur potentiel et participation confirmée.

    python tests/test_annuaire_financeurs.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from moteur import guide_inrae as GI  # noqa: E402

LIGNES = [
    {"id": 1, "Organisme": "Agence de l'eau", "Roles": ["L", "comité de pilotage", "financeur"], "Categorie_financeur": "Agence de l'eau",
     "Dispositifs_financement": "12e programme", "Statut_validation": "à vérifier", "Actif": True},
    {"id": 2, "Organisme": "Région", "Roles": ["L", "financeur potentiel"], "Categorie_financeur": "Région",
     "Statut_validation": "à vérifier", "Actif": True},
    {"id": 3, "Organisme": "DDT", "Roles": ["L", "service instructeur"], "Statut_validation": "validé", "Actif": True},
    {"id": 4, "Organisme": "Ancien financeur", "Roles": ["L", "financeur"], "Statut_validation": "obsolète", "Actif": True},
    {"id": 5, "Organisme": "Inactif", "Roles": ["L", "financeur"], "Statut_validation": "validé", "Actif": False},
]


def test_financeurs_depuis_annuaire():
    f = GI.financeurs_ptge({}, {}, grist=LIGNES)
    assert [x["nom"] for x in f] == ["Agence de l'eau", "Région"]
    assert f[0]["role"] == "financeur" and f[1]["role"] == "financeur potentiel"
    assert f[0]["rid"] == "g1" and f[0]["dispositif"] == "12e programme"


def test_sans_financeur_dans_annuaire_repli():
    f = GI.financeurs_ptge({"financeurs": [{"nom": "X", "type": "autre"}]}, {}, grist=[LIGNES[2]])
    assert f and f[0]["origine"] == "analyse économique"


if __name__ == "__main__":
    test_financeurs_depuis_annuaire()
    test_sans_financeur_dans_annuaire_repli()
    print("2 tests OK")
