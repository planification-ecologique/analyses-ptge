# -*- coding: utf-8 -*-
"""Agora, étape 5 « Analyse économique et financière » (29/12/2026) : trois onglets ; analyse financière des acteurs
agricoles (reste à charge = investissement − subventions, besoin d'accompagnement) ; variante enregistrée à part, sans
toucher aux hypothèses du PTGE ni aux résultats initiaux ; retour aux hypothèses initiales ; bornes respectées."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for k in ("GRIST_API_KEY", "GRIST_DOC_ID", "GRIST_REF_DOC_ID", "MOT_DE_PASSE"):
    os.environ.pop(k, None)
os.environ["TERRITEAU_TERRITOIRE"] = "loire_rhone_alpes"
from moteur import etat as E  # noqa: E402
E.DOSSIER = tempfile.mkdtemp()
import app as A  # noqa: E402
from moteur import economie_agora as EA  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


def etat():
    return A.E.charger(A.donnees_brutes("loire_rhone_alpes"))


def calc():
    with A.app.test_request_context("/analyse/guide/4"):
        A.app.preprocess_request()
        return A.service.calculer(A.D(), A.etat())


c = A.app.test_client()
p = c.get("/analyse/guide/4").get_data(as_text=True)
verifie(all(t in p for t in ("Analyse économique", "Analyse financière", "Tests de sensibilité")), "trois onglets")
verifie("Pour la société" in p and "Pour les irrigants" not in p, "onglet économique sans l'encadré financier")
p = c.get("/analyse/guide/4?bloc=irrigants").get_data(as_text=True)
verifie("Analyse financière : le point de vue des acteurs agricoles" in p, "ancien lien « irrigants » → onglet financier")
for t in ("Investissement", "Subventions", "Reste à charge", "VAN financière (FNTA)", "TRI", "Délai de récupération", "Besoin d'accompagnement"):
    verifie(t in p, f"colonne {t}")

c0 = calc()
fin = EA.financier(c0, ["S1", "S3"], {})
verifie(all(abs(f["reste"] - (f["investissement"] - f["subventions"])) < 1e-6 for f in fin), "reste à charge = investissement − subventions")
verifie(not any(EA.agricole(x) for x in ("Collectivités (eau potable)", "État")) and EA.agricole("Exploitants") and EA.agricole("Gestionnaire (ASA, SPL…)"),
        "seuls les exploitants et leurs structures collectives")
s3 = fin[1]
verifie(s3["aide_equilibre"] is not None and "85 %" in s3["besoin"] and s3["niveau"] == "forte", "besoin d'accompagnement : aide d'équilibre comparée à l'aide prévue")

e0 = etat()
val0, ref0 = dict(e0.get("valeurs") or {}), dict(e0["reference"])
c.post("/analyse/economie/variante", data={"marche": "defavorable", "taux_actualisation_collectif": "4,5", "reduction_reglementaire_pct": "500", "action": "tester"})
e1 = etat()
verifie(e1["variante_eco"] == {"reference": {"marche": "defavorable"}, "valeurs": {"taux_actualisation_collectif": 0.045}}, "variante enregistrée, valeur hors bornes ignorée")
verifie((e1.get("valeurs") or {}) == val0 and e1["reference"] == ref0, "hypothèses du PTGE inchangées")
c1 = calc()
verifie(c1["ev"]["S1"]["van_eco"] == c0["ev"]["S1"]["van_eco"], "résultats initiaux inchangés")
p = c.get("/analyse/guide/4?onglet=sens").get_data(as_text=True)
verifie("Comparer les résultats" in p and "Revenir aux hypothèses initiales" in p and "Prix agricoles" in p, "comparaison affichée")
with A.app.test_request_context("/analyse/guide/4?onglet=sens"):
    A.app.preprocess_request()
    v = A._variante_eco(A.etat(), c0, ["S1", "S3"], {})
verifie(v["VAR"]["comparaison"][0]["van_eco"][1] != v["VAR"]["comparaison"][0]["van_eco"][0], "la variante change la VAN")
c.post("/analyse/economie/variante", data={"action": "revenir"})
verifie("variante_eco" not in etat(), "retour aux hypothèses initiales")
c.post("/analyse/economie/variante", data={"marche": ref0["marche"], "action": "tester"})
verifie("variante_eco" not in etat(), "pas de variante identique aux hypothèses initiales")
print(f"{n} contrôles de l'analyse économique et financière réussis")
