# -*- coding: utf-8 -*-
"""Agora, étape 3 « Scénario sans projet » (29/12/2026) : paramètres généraux (année zéro, horizon, climat, réglementation),
tableau des hypothèses d'évolution, trajectoires simulées ; le coût de l'étude n'est pas effacé quand on règle l'année zéro."""
import json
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

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


c = A.app.test_client()
p = c.get("/analyse/guide/2").get_data(as_text=True)
for t in ("Paramètres généraux", "Réglementation", "Hypothèses d'évolution", "Part des surfaces irriguées", "Trajectoire sans projet",
          "Besoin en eau des cultures irriguées", "Valeur ajoutée des filières", "Prélèvements par usage", "par sous-bassin"):
    verifie(t in p, f"bloc {t}")
verifie("ce n'est pas un volume prélevable" in p, "BNPE jamais présentée comme volume prélevable")
c.post("/analyse/cadrage", data={"cout_etude": "80000"})
c.post("/analyse/reference", data={"annee_zero": "2027", "suite": "/analyse/guide/2"})
c.post("/analyse/cadrage", data={"annee_zero": "2027"})
e = A.E.charger(A.donnees_brutes("loire_rhone_alpes"))
verifie(e["reference"]["annee_zero"] == 2027 and e["cout_etude"] == 80000, "année zéro réglée, coût de l'étude conservé")
c.post("/analyse/reference", data={"annee_zero": "1990"})
verifie(A.E.charger(A.donnees_brutes("loire_rhone_alpes"))["reference"]["annee_zero"] == 2027, "année zéro hors bornes refusée")
with A.app.test_request_context("/analyse/guide/2"):
    A.app.preprocess_request()
    t = A.trajectoire_sans_projet(A.etat())
cfg = json.loads(t["usages"])
verifie(cfg["options"]["scales"]["y"].get("beginAtZero") is True, "barres empilées : axe à zéro")
verifie(len(json.loads(t["preleve"])["data"]["labels"]) == 4, "quatre dates de la trajectoire")
print(f"{n} contrôles du scénario sans projet réussis")
