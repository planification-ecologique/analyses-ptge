# -*- coding: utf-8 -*-
"""
Écran « Comprendre le territoire » (lot 3, 27/12/2026) : qualification des indicateurs.

    python tests/test_accueil_qualification.py      (ou : python -m pytest tests -q)

Vérifie : chaque indicateur a une nature (observée, estimée, simulation, manquante) ; une valeur absente est
« manquante », jamais 0 ; un prélèvement BNPE n'est jamais intitulé « volume prélevable » ; un PTGE sans jeu de données
n'affiche aucun chiffre du territoire fictif ni aucune simulation ; « Eau gagnée » a disparu de l'accueil.
"""
import copy
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MOT_DE_PASSE", "")

from moteur import accueil as A, referentiel as R, scenario as S, service  # noqa: E402
from moteur import etat as E  # noqa: E402

NATURES = {"observee", "estimee", "simulee", "manquante"}


def _blocs(pid, modifier=None):
    d = S.charger_donnees(pid)
    if modifier:
        modifier(d)
    e = E.charger(d)
    calc = service.calculer(d, e)
    return d, A.reperes(d, R.construire(d, e), calc)


def _tous(blocs):
    return [x for b in blocs for x in b["indicateurs"]]


def test_chaque_indicateur_est_qualifie():
    for pid in ("garonne_amont", "isle", "gabarit"):
        _, blocs = _blocs(pid)
        for x in _tous(blocs):
            assert x["nature"] in NATURES, (pid, x["lib"])
            assert x["definition"], (pid, x["lib"], "définition manquante")
            if x["v"] is None:
                assert x["nature"] == "manquante", (pid, x["lib"])
            if x["nature"] == "manquante":
                assert x["v"] is None


def test_bnpe_jamais_intitule_volume_prelevable():
    for pid in ("garonne_amont", "isle"):
        d, blocs = _blocs(pid)
        vr = A.volume_reference(d)
        assert not vr["notifie"] and "BNPE" in vr["lib"] and "prélevable" not in vr["lib"].lower()
        vp = next(x for x in _tous(blocs) if x["lib"].startswith("Volume prélevable notifié"))
        assert vp["v"] is None and vp["nature"] == "manquante", pid      # pas de volume notifié à l'échelle du PTGE
        irr = next(x for x in _tous(blocs) if x["lib"] == "Irrigation")
        assert irr["nature"] == "observee" and irr["annee"] == 2018
        assert abs(irr["v"] - d["territoire"]["volume_prelevable_actuel_mm3"]) < 1e-9


def test_volume_notifie_grist_reconnu():
    d = S.charger_donnees("garonne_amont")
    d["_grist"] = {"provenance": {"volume_prelevable": {"origine": "Grist", "donnee": "observée", "annee": 2024, "statut": "validé"}}}
    vr = A.volume_reference(d)
    assert vr["notifie"] and vr["nature"] == "observee" and vr["annee"] == 2024


def test_somme_seulement_si_complete():
    _, blocs = _blocs("garonne_amont")
    tot = next(x for x in _tous(blocs) if x["lib"].startswith("Prélèvements déclarés, tous usages"))
    assert tot["nature"] == "observee" and abs(tot["v"] - (99.9 + 37.8 + 19.47)) < 1e-6

    def sans_industrie(d):
        d["territoire"]["industrie_mm3"] = None
    _, blocs = _blocs("garonne_amont", sans_industrie)
    tot = next(x for x in _tous(blocs) if x["lib"].startswith("Prélèvements déclarés, tous usages"))
    ind = next(x for x in _tous(blocs) if x["lib"] == "Industrie")
    assert tot["v"] is None and ind["nature"] == "manquante"     # ni total partiel, ni valeur par défaut (0,9 Mm³ du moteur)
    usages = next(b for b in blocs if b["id"] == "usages")
    assert usages["repartition"] == []


def test_hypothese_provisoire_isle_pas_affichee_comme_donnee():
    _, blocs = _blocs("isle")
    red = next(x for x in _tous(blocs) if x["lib"].startswith("Baisse prévue"))
    assert red["v"] is None and red["nature"] == "manquante" and "provisoirement" in red["src"]


def test_ptge_sans_jeu_de_donnees_aucun_chiffre_fictif():
    def fictif(d):
        d["_grist"] = {"gabarit_fictif": True, "code": "TEST", "provenance": {}, "manques": []}
        d["territoire"]["surface_km2"] = None
    d, blocs = _blocs("gabarit", fictif)
    for x in _tous(blocs):
        assert x["nature"] != "simulee" or x["v"] is None, x["lib"]
    valeurs = {x["lib"]: x["v"] for x in _tous(blocs)}
    for lib in ("Eau potable", "Exploitations agricoles", "Types d'exploitation", "Sous-bassins d'analyse",
                "Valeur ajoutée agricole", "Baisse prévue des volumes autorisés", "Surface"):
        assert valeurs[lib] is None, lib
    manques = A.a_completer(d, R.construire(d, E.charger(d)))
    assert any("eau potable" in m.lower() for m in manques)


def test_scenarios_sans_eau_gagnee():
    d = S.charger_donnees("garonne_amont")
    e = E.charger(d)
    calc = service.calculer(d, e)
    for s in A.scenarios_analyses(calc, e, {"code": "calculable"}):
        assert "vol_gagne" not in s
    sans = A.sans_programme(calc, {"code": "calculable"}, e["reference"]["horizon"])
    for k in sans["indicateurs"]:
        assert k["nature_ref"][0] == "simulee"


def test_page_accueil_rendue():
    import app as appli
    cl = appli.app.test_client()
    for pid in ("garonne_amont", "isle"):
        h = cl.get("/?ptge=" + pid, follow_redirects=True).get_data(as_text=True)   # / renvoie vers Diagnostic › Synthèse
        assert "Le territoire du PTGE en un coup d'œil" in h and "Eau gagnée" not in h, pid
        assert "goutte-observee" in h and "goutte-manquante" in h and "nature nature-" not in h, pid   # gouttes colorées, sans étiquette
        assert "Prélèvements déclarés, tous usages" in h and "ce n&#39;est pas un volume prélevable" in h, pid
        assert "Volume prélevable (irrigation)" not in h, pid


if __name__ == "__main__":
    n = 0
    for nom, f in sorted(globals().items()):
        if nom.startswith("test_") and callable(f):
            f()
            n += 1
    print(f"{n} tests OK")
