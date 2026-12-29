# -*- coding: utf-8 -*-
"""Économie d'appels à l'API Grist (29/12/2026) : cache des lectures, identifiant du PTGE retenu, pause après une panne ou
un refus pour quota. Aucun accès réseau : la méthode ``requete`` du client est remplacée par un compteur."""
import os
import sys
import tempfile
import time

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RACINE)
os.environ["TERRITEAU_TERRITOIRE"] = "loire_rhone_alpes"
os.environ["GRIST_API_KEY"] = "test"
os.environ["GRIST_REF_DOC_ID"] = "DOCTEST"
os.environ.pop("GRIST_DOC_ID", None)

from moteur import etat as E  # noqa: E402
E.DOSSIER = tempfile.mkdtemp()
import app as A  # noqa: E402
from referentiel_grist.client import Grist, GristIndisponible  # noqa: E402

N = 0
appels = []
PANNE = {"on": False}


def faux_requete(self, methode, chemin, corps=None, essais=3):
    appels.append((methode, chemin))
    if PANNE["on"]:
        raise GristIndisponible("GET -> 429 Exceeded monthly API limit")
    if "/tables/PTGE/records" in chemin:
        return {"records": [{"id": 35, "fields": {"Code": "PTGE04011"}}]}
    return {"records": []}


Grist.requete = faux_requete
ETAT = {}


def faux_etat(methode, chemin, corps=None):     # registre de l'application (table Etat_application)
    appels.append((methode, "etat:" + chemin))
    if PANNE["on"]:
        raise OSError("429 Exceeded monthly API limit")
    if methode == "GET":
        return {"records": [{"id": 1, "fields": {"Contenu": ETAT["c"]}}]} if "c" in ETAT else {"records": []}
    if methode == "POST":
        ETAT["c"] = corps["records"][0]["fields"]["Contenu"]
        return {"records": [{"id": 1}]}
    ETAT["c"] = corps["records"][0]["fields"]["Contenu"]
    return {}


E._grist = faux_etat


def verifie(c, m):
    global N
    assert c, m
    N += 1


A._code_ptge = lambda: "PTGE04011"     # PTGE ouvert depuis Grist (en production : fiche Grist chargée à l'ouverture)
A.acces_ok = lambda code: True         # accès au PTGE déjà ouvert (mot de passe vérifié à part, plus bas)
c = A.app.test_client()

pages = ["/", "/analyse/guide/1", "/analyse/guide/3", "/analyse/guide/5", "/analyse/guide/6"]
for p in pages:
    c.get(p)
n1 = len(appels)
verifie(n1 > 0, "premières lectures faites dans Grist")
verifie(sum(1 for _, ch in appels if "/tables/PTGE/records" in ch) <= 2, "identifiant Grist du PTGE demandé une seule fois")

for p in pages:
    c.get(p)
verifie(len(appels) == n1, f"second passage servi par le cache, aucun appel ({appels[n1:]})")

# expiration du cache puis panne : un seul appel, puis plus aucun pendant la pause
for k in list(A._LIGNES_GRIST):
    A._LIGNES_GRIST[k] = (0, A._LIGNES_GRIST[k][1])
PANNE["on"] = True
avant = len(appels)
for p in pages:
    c.get(p)
verifie(len(appels) - avant == 1, f"panne : un seul appel avant la pause ({len(appels) - avant})")
verifie(A._PANNE_GRIST["jusqua"] > time.time() or E._PANNE["jusqua"] > time.time(), "pause après la panne")
verifie(c.get("/analyse/guide/3").status_code == 200, "les pages restent servies pendant la pause")

# registre expiré pendant la panne : la page reste servie avec la dernière copie
for k in E._CACHE:
    E._CACHE[k]["t"] = 0
E._PANNE["jusqua"] = 0
avant = len(appels)
verifie(c.get("/analyse/guide/1").status_code == 200, "registre illisible (quota) : page servie avec la copie en mémoire")
verifie(len(appels) - avant <= 2, "registre : pas de nouvel essai en boucle")

# fin de pause : Grist de nouveau interrogé
PANNE["on"] = False
A._PANNE_GRIST["jusqua"] = 0
E._PANNE["jusqua"] = 0
avant = len(appels)
c.get("/analyse/guide/3")
verifie(len(appels) > avant, "après la pause, Grist est de nouveau lu")

# mot de passe du PTGE : relu au plus toutes les 10 min ; Grist en panne : dernier mot de passe connu, sinon accès fermé
A._MDP_PTGE.clear()
A.GC.mot_de_passe_acces = lambda g, code: (appels.append(("GET", "mdp")) or "PTGE04011")
A.mdp_ptge("PTGE04011"); A.mdp_ptge("PTGE04011")
verifie(sum(1 for _, ch in appels if ch == "mdp") == 1, "mot de passe lu une seule fois")
def _refus(g, code):
    raise GristIndisponible("429 Exceeded monthly API limit")
A.GC.mot_de_passe_acces = _refus
A._MDP_PTGE["PTGE04011"] = (0, "PTGE04011")
verifie(A.mdp_ptge("PTGE04011") == "PTGE04011", "Grist refusé : dernier mot de passe connu utilisé")
A._PANNE_GRIST["jusqua"] = 0
try:
    A.mdp_ptge("AUTRE"); ferme = False
except A.ErreurGrist:
    ferme = True
verifie(ferme, "mot de passe jamais lu et Grist refusé : accès fermé")

print(f"{N} contrôles d'économie d'appels Grist réussis ({n1} appels pour {len(pages)} pages, puis 0 au second passage)")
