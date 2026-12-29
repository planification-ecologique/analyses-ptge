# -*- coding: utf-8 -*-
"""Agora, étape 4 « Futurs possibles » (29/12/2026) : questionnaire prospectif (six questions, organisme sans nom de
personne), lien https seulement, trajectoires (ajout, modification, duplication, désactivation sans suppression),
scénario créé avec trajectoire et hypothèses particulières, composition du programme descriptive (sans effet sur le
calcul). Enregistrement local (sans Grist)."""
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
from moteur import futurs as FU  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


def etat():
    return A.E.charger(A.donnees_brutes("loire_rhone_alpes"))


c = A.app.test_client()
p = c.get("/analyse/guide/3").get_data(as_text=True)
for t in ("Questionnaire prospectif", "Catalogue des actions", "Trajectoires", "Proposés automatiquement", "Créer un scénario",
          "Composition du programme", "Adapter les leviers au territoire"):
    verifie(t in p, f"bloc {t}")
from markupsafe import escape as H_esc
verifie(len(FU.QUESTIONS) == 6 and all(str(H_esc(q)) in p for _, q in FU.QUESTIONS), "six questions affichées")
verifie("/outils/programme#catalogue" in p, "bandeau vers le catalogue de la Boîte à outils")

# questionnaire
os.environ["GRIST_FORMULAIRES"] = '{"prospective": "https://grist.example/forms/national/294"}'
verifie("https://grist.example/forms/national/294" in c.get("/analyse/guide/3").get_data(as_text=True),
        "lien commun du questionnaire (GRIST_FORMULAIRES, clé prospective) proposé par défaut")
os.environ.pop("GRIST_FORMULAIRES")
c.post("/analyse/futurs/lien-formulaire", data={"lien": "javascript:alert(1)"})
verifie(not (etat().get("futurs") or {}).get("lien_formulaire"), "lien non https refusé")
c.post("/analyse/futurs/lien-formulaire", data={"lien": "https://grist.example/forms/abc"})
verifie(etat()["futurs"]["lien_formulaire"] == "https://grist.example/forms/abc", "lien https enregistré")
c.post("/analyse/futurs/reponse", data={"Organisme": "Chambre d'agriculture", "Categorie": "usager", "Q_irrigation": "maintenir l'irrigation des cultures à forte valeur"})
c.post("/analyse/futurs/reponse", data={"Organisme": "x", "Categorie": "usager"})
rep = etat()["futurs"]["reponses"]
verifie(len(rep) == 1 and rep[0]["Statut_validation"] == "à vérifier", "réponse enregistrée « à vérifier », réponse vide refusée")
verifie(not any(k.lower() in ("nom", "prenom", "email") for k in rep[0]), "aucun champ de nom de personne")
p = c.get("/analyse/guide/3").get_data(as_text=True)
verifie("Réponses reçues : 1" in p and "maintenir l&#39;irrigation" in p, "réponse affichée sous sa question")

# trajectoires
c.post("/analyse/futurs/trajectoire", data={"action": "ajouter", "nom": "Agriculture diversifiée", "consequences": "besoins en baisse"})
c.post("/analyse/futurs/trajectoire", data={"action": "ajouter", "nom": ""})
tr = etat()["futurs"]["trajectoires"]
verifie(len(tr) == 1 and tr[0]["code"] == "T1", "trajectoire ajoutée (T1), nom obligatoire")
c.post("/analyse/futurs/trajectoire", data={"action": "dupliquer", "rid": "l0"})
tr = etat()["futurs"]["trajectoires"]
verifie(len(tr) == 2 and tr[1]["code"] == "T2" and tr[1]["parent"] == "Agriculture diversifiée" and tr[1]["consequences"] == "besoins en baisse", "duplication avec lien vers l'original")
c.post("/analyse/futurs/trajectoire", data={"action": "modifier", "rid": "l1", "nom": "Agriculture diversifiée et stockage"})
c.post("/analyse/futurs/trajectoire", data={"action": "retirer", "rid": "l0"})
tr = etat()["futurs"]["trajectoires"]
verifie(tr[1]["nom"] == "Agriculture diversifiée et stockage" and tr[0]["statut"] == "obsolète" and len(tr) == 2, "modifiée ; désactivée sans suppression")
verifie([t["rid"] for t in FU.trajectoires(None, etat())["lignes"]] == ["l1"], "trajectoire désactivée masquée")

# scénario créé
with A.app.test_request_context("/analyse/guide/3"):
    A.app.preprocess_request()
    c0 = A.service.calculer(A.D(), A.etat())
lev = A.donnees_brutes("loire_rhone_alpes")["leviers"]
r = c.post("/analyse/futurs/scenario", data={"nom": "Diversification", "trajectoire": "l1", "on_" + lev[0]["id"]: "1", "hypotheses_particulieres": "prix du maïs bas"})
e = etat()
sc = e["scenarios"][-1]
verifie(r.status_code == 302 and "edit=" + sc["id"] in r.headers["Location"], "redirigé vers le réglage des paramètres")
verifie(sc["cree_ptge"] and sc["trajectoire"] == "l1" and "T2" in sc["trajectoire_libelle"] and list(sc["leviers"]) == [lev[0]["id"]], "trajectoire et actions du scénario")
verifie(sc["leviers"][lev[0]["id"]] == lev[0]["parametres"], "paramètres par défaut de l'action")
verifie(any(s["id"] == sc["id"] for s in FU.familles(e["scenarios"])[2][2]), "rangé dans « Créés par le PTGE »")

# composition : descriptive
s1 = next(s for s in e["scenarios"] if s["id"] == "S1")
l1 = list(s1["leviers"])[0]
c.post("/analyse/futurs/composition/S1", data={f"{l1}__conditions": "accord de l'ASA", f"{l1}__debut": "2027", f"{l1}__fin": "2032", f"{l1}__dependances": "étude préalable"})
e = etat()
s1 = next(s for s in e["scenarios"] if s["id"] == "S1")
verifie(s1["composition"][l1] == {"conditions": "accord de l'ASA", "dependances": "étude préalable", "debut": 2027, "fin": 2032}, "composition enregistrée")
with A.app.test_request_context("/analyse/guide/3"):
    A.app.preprocess_request()
    c1 = A.service.calculer(A.D(), A.etat())
verifie(c1["ev"]["S1"]["van_eco"] == c0["ev"]["S1"]["van_eco"] and c1["res"]["S1"]["esp"] == c0["res"]["S1"]["esp"], "la composition ne change pas le calcul")
comp = FU.composition(s1, c1["res"]["S1"], A.donnees_brutes("loire_rhone_alpes")["leviers"], 2025)
x = next(z for z in comp if z["id"] == l1)
verifie(x["capex"] is not None and abs(x["reste"] - (x["capex"] - x["aide"])) < 1e-6 and x["debut"] == 2027, "répartition de l'investissement")
c.post("/analyse/futurs/composition/S0", data={})
verifie("composition" not in next(s for s in etat()["scenarios"] if s["id"] == "S0"), "pas de composition pour la référence")
print(f"{n} contrôles des futurs possibles réussis")
