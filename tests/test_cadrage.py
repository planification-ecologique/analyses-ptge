# -*- coding: utf-8 -*-
"""Agora, étape 1 « Cadrage » (29/12/2026) : périmètre, acteurs (ajout, import de l'annuaire, désactivation), objectifs
(retenir un objectif proposé, ajouter, retirer), enjeux prioritaires et fiche de cadrage, en enregistrement local (sans Grist)."""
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
from moteur import cadrage as CA  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


c = A.app.test_client()
p = c.get("/analyse/guide/0").get_data(as_text=True)
for t in ("Périmètre géographique", "Acteurs concernés", "Objectifs du PTGE", "Enjeux prioritaires", "fiche de cadrage"):
    verifie(t in p, f"section {t}")
verifie(p.count("Retenir</button>") == len(CA.OBJECTIFS_DEFAUT), "six objectifs proposés, aucun enregistré")
c.post("/analyse/cadrage/acteur", data={"action": "ajouter", "organisme": "Structure A", "categorie": "usager", "usage": "irrigation"})
c.post("/analyse/cadrage/acteur", data={"action": "ajouter", "organisme": ""})
c.post("/analyse/cadrage/acteur", data={"action": "importer", "cle": "0-2"})
ctx = A.app.test_request_context("/analyse/guide/0"); ctx.push(); A.app.preprocess_request()
e = A.etat()
verifie(len(e["cadrage"]["acteurs"]) == 2, "acteur sans nom refusé, import de l'annuaire ajouté")
verifie("à préciser" in e["cadrage"]["acteurs"][1]["source"], "l'import signale le nom exact à préciser")
c.post("/analyse/cadrage/acteur", data={"action": "desactiver", "rid": "0"})
a = CA.acteurs(None, A.etat())
verifie(len(a["actifs"]) == 1 and len(a["inactifs"]) == 1 and len(A.etat()["cadrage"]["acteurs"]) == 2, "désactiver conserve la ligne")
c.post("/analyse/cadrage/objectif", data={"action": "retenir", "rid": "d1"})
c.post("/analyse/cadrage/objectif", data={"action": "ajouter", "intitule": "Objectif local", "cible": "12,5", "echeance": "2035"})
o = CA.objectifs(None, A.etat())
verifie(len(o["enregistres"]) == 2 and len(o["defauts"]) == 5, "objectif retenu retiré des propositions")
verifie(next(x for x in o["enregistres"] if x["intitule"] == "Objectif local")["cible"] == 12.5, "virgule décimale lue")
verifie(all(x["valeur_initiale"] is None for x in o["enregistres"]), "aucune valeur inventée")
c.post("/analyse/cadrage/objectif", data={"action": "retirer", "rid": "0"})
verifie(len(CA.objectifs(None, A.etat())["enregistres"]) == 1 and len(A.etat()["cadrage"]["objectifs"]) == 2, "retirer = obsolète, ligne conservée")
c.post("/analyse/cadrage/enjeux", data={"retenu_1": "1", "priorite_1": "1", "justification_1": "déficit estival"})
en = CA.enjeux(None, A.etat())
verifie(en["retenus"] and en["retenus"][0]["priorite"] == 1 and en["retenus"][0]["justification"] == "déficit estival", "enjeu retenu et classé")
f = c.get("/analyse/cadrage/fiche").get_data(as_text=True)
verifie("Fiche de cadrage" in f and "Objectif local" in f and "déficit estival" in f and "Structure A" not in f, "fiche : actifs seulement")
verifie(CA.enjeux([], {"enjeux": [{"id": "E1", "libelle": "x"}]})["lieu"] == "grist_vide", "Grist vide : registre local proposé")
print(f"{n} contrôles du cadrage réussis")
