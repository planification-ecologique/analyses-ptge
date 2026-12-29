# -*- coding: utf-8 -*-
"""Agora, étape 6 « Analyse multicritère » (29/12/2026) : 16 indicateurs par défaut en 4 catégories, ajout et
désactivation (jamais de suppression), notes −2 à +2 (case vide = non évaluée, aucune note proposée par défaut),
profils des scénarios, arbitrages, pondération facultative par groupe. Enregistrement local (sans Grist)."""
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
from moteur import amc_actions as AM  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


def etat():
    return A.E.charger(A.donnees_brutes("loire_rhone_alpes"))


def ctx_amc():
    with A.app.test_request_context("/analyse/guide/5"):
        A.app.preprocess_request()
        e = A.etat()
        return A.contexte_amc(e, A.service.calculer(A.D(), e))["AMC"]


verifie(len(AM.INDICATEURS_DEFAUT) == 16 and {c for _, _, c, _, _ in AM.INDICATEURS_DEFAUT} == set(AM.CATEGORIES)
        and all(sum(1 for x in AM.INDICATEURS_DEFAUT if x[2] == c) == 4 for c in AM.CATEGORIES), "16 indicateurs, 4 par catégorie")
c = A.app.test_client()
p = c.get("/analyse/guide/5").get_data(as_text=True)
for t in ("Indicateurs de l'analyse multicritère", "Effet de chaque action sur chaque indicateur", "Matrice des scénarios",
          "Pondération par les acteurs", "Critères calculés par TERRITEAU", "Ajouter un indicateur"):
    verifie(t in p, f"bloc {t}")
a0 = ctx_amc()
verifie(a0["n_notes"] == 0 and all(v is None for pr in a0["profils"].values() for v in pr.values()), "aucune note par défaut")

c.post("/analyse/amc/indicateur", data={"action": "ajouter", "nom": "Fréquence des arrêtés sécheresse", "categorie": "environnemental", "unite": "jours"})
c.post("/analyse/amc/indicateur", data={"action": "desactiver", "code": "S4"})
a1 = ctx_amc()
verifie(any(i["code"] == "N5" and i["origine"] == "PTGE" for i in a1["actifs"]), "indicateur ajouté (N5)")
verifie(not any(i["code"] == "S4" for i in a1["actifs"]) and any(i["code"] == "S4" for i in a1["inds"]["tous"]), "S4 désactivé, conservé")
c.post("/analyse/amc/indicateur", data={"action": "activer", "code": "S4"})
verifie(any(i["code"] == "S4" for i in ctx_amc()["actifs"]), "S4 réactivé")

e = etat()
s1 = next(s for s in e["scenarios"] if s["id"] == "S1")
l1, l2 = list(s1["leviers"])[:2]
c.post(f"/analyse/amc/notes/{l1}", data={"n_N1": "2", "n_E1": "-1", "n_S2": "7", "justification": "atelier du 12/01"})
c.post(f"/analyse/amc/notes/{l2}", data={"n_N1": "1"})
a2 = ctx_amc()
verifie(a2["notes"][l1] == {"N1": {"note": 2.0, "justification": "atelier du 12/01"}, "E1": {"note": -1.0, "justification": "atelier du 12/01"}},
        "notes enregistrées, note hors échelle ignorée")
verifie(a2["profils"]["S1"]["N1"] == 1.5 and a2["profils"]["S1"]["E1"] == -1.0 and a2["profils"]["S1"]["T1"] is None, "profil = moyenne des actions évaluées")
x = next(z for z in a2["effets"] if z["id"] == "S1")
verifie(x["positifs"][0][0] == "Prélèvements évités à l'étiage" and x["negatifs"][0][0] == "Valeur ajoutée agricole"
        and "gain en environnemental contre perte en économique et territorial" in x["arbitrages"], "effets et arbitrages")
c.post(f"/analyse/amc/notes/{l1}", data={"n_N1": "2", "n_E1": ""})
verifie("E1" not in ctx_amc()["notes"][l1], "case vidée = non évaluée")

c.post("/analyse/amc/ponderation", data={"groupe": "Collège environnement", "w_N1": "5", "w_E1": "9"})
a3 = ctx_amc()
verifie(a3["ponderations"]["Collège environnement"]["N1"] == 5 and a3["ponderations"]["Collège environnement"]["E1"] == 5, "poids bornés à 5")
verifie([g for g, _ in a3["classements"]] == ["Poids égaux", "Collège environnement"], "classement par groupe")
cl = dict((sid, (sc, part)) for sid, _, sc, part in a3["classements"][1][1])
verifie(cl["S1"][0] == 1.5 and 0 < cl["S1"][1] < 1 and cl["S2"][0] is None, "score pondéré sur les seuls indicateurs évalués")
p = c.get("/analyse/guide/5").get_data(as_text=True)
verifie("Collège environnement" in p and "amc-pos" in p, "matrice et classement affichés")
print(f"{n} contrôles de l'analyse multicritère réussis")
