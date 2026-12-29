# -*- coding: utf-8 -*-
"""Le code de référence (schema.py, acces.py) doit décrire exactement le Grist réel (instantanés du dossier
referentiel_grist/instantanes). Échoue au moindre écart : tables, colonnes, types, formules, listes de choix, règles d'accès.
Rafraîchir les instantanés : python -m referentiel_grist.instantane (lecture seule du Grist).
Lancer : python tests/test_ecarts_grist.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.stdout.reconfigure(encoding="utf-8")
from referentiel_grist.instantane import ecarts  # noqa: E402
from referentiel_grist import schema as SC  # noqa: E402
from referentiel_grist.acces import regles  # noqa: E402


def test_aucun_ecart():
    e = ecarts()
    assert not e, "écarts entre le code et le Grist réel :\n" + "\n".join(e)


def test_volumetrie():
    assert len(SC.TABLES) == 66, len(SC.TABLES)   # 60 depuis le 28/12/2026 (Etat_application, D2), 66 le 29/12 (Agora pas à pas)
    assert sum(len(v) for v in regles().values()) == 541   # +67 règles des six tables Agora (29/12), +2 règles Etat_application (D2), +2 mot de passe d'accès PTGE (28/12)


if __name__ == "__main__":
    test_aucun_ecart()
    test_volumetrie()
    print(f"ok  {len(SC.TABLES)} tables, {sum(len(v) for v in regles().values())} règles : code identique au Grist réel")
