# -*- coding: utf-8 -*-
"""Agora, étape 2 « État initial » (29/12/2026) : anneau des prélèvements, chiffres agricoles (non disponible plutôt
qu'inventé), types « non utilisés » retirés du calcul puis réutilisés, intitulé d'un type, filières chiffrées et saisies,
explication de l'écart simulé / déclaré. Enregistrement local (sans Grist)."""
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
from moteur import etat_initial as EI  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


c = A.app.test_client()
p = c.get("/analyse/guide/1").get_data(as_text=True)
for t in ("Approfondir le diagnostic", "À définir avec les animateurs", "Prélèvements par usage", "Chiffres clés agricoles",
          "Modifier les exploitations types", "Vérifier la méthode de typologie", "Méthode en cinq temps", "Explication de l'écart"):
    verifie(t in p, f"bloc {t}")
verifie("ce ne sont pas des volumes prélevables" in p, "prélèvements jamais présentés comme prélevables")


def calcul():
    with A.app.test_request_context("/analyse/guide/1"):
        A.app.preprocess_request()
        e = A.etat()
        return A.D(), e, A.service.calculer(A.D(), e)


d0, e0, c0 = calcul()
tid = d0["types"][0]["id"]
c.post(f"/analyse/types/{tid}/statut", data={"action": "non_utilise"})
d1, e1, c1 = calcul()
verifie(tid not in [t["id"] for t in d1["types"]] and len(d1["types"]) == len(d0["types"]) - 1, "type retiré du calcul")
verifie(tid in e1["types_non_utilises"] and [t["id"] for t in d1["_types_non_utilises"]] == [tid], "type conservé, marqué non utilisé")
verifie(tid not in c1["actuel"]["annees"]["mediane"]["types"] and c1["actuel"]["esp"]["va"] != c0["actuel"]["esp"]["va"], "les résultats sont recalculés sans le type")
p = c.get("/analyse/guide/1").get_data(as_text=True)
verifie("Non utilisés dans le calcul" in p and "Réutiliser" in p, "type non utilisé affiché avec « Réutiliser »")
c.post(f"/analyse/types/{tid}/statut", data={"action": "reutiliser"})
d2, _, c2 = calcul()
verifie(len(d2["types"]) == len(d0["types"]) and abs(c2["actuel"]["esp"]["preleve_agri"] - c0["actuel"]["esp"]["preleve_agri"]) < 1e-6, "réutilisé : résultats identiques")
c.post(f"/analyse/types/{tid}/libelle", data={"nom": "Type renommé (test)", "recit": "description test"})
d3, _, c3 = calcul()
verifie(d3["types"][0]["nom"] == "Type renommé (test)" and abs(c3["actuel"]["esp"]["va"] - c0["actuel"]["esp"]["va"]) < 1e-6, "renommer ne change pas le calcul")
c.post("/analyse/filieres", data={"libelle": "Filière test", "surface": "1 200", "surface_irr": "300", "n_expl": "12", "lien_eau": "forte", "source": "atelier"})
with A.app.test_request_context("/analyse/guide/1"):
    A.app.preprocess_request()
    e = A.etat()
    act = c3["actuel"]["annees"]["mediane"]
    fil = EI.filieres(A.GI.filieres_ptge(A.D(), e), act, A.D(), None)
ft = next(f for f in fil if f["libelle"] == "Filière test")
verifie(ft["surface"] == 1200 and ft["part"] == 0.25 and ft["dependance"] == "forte" and ft["volume"] is None, "filière saisie : chiffres lus, volume non inventé")
ch = [f for f in fil if f.get("calcule")]
verifie(ch and all(f["surface"] is not None and f["n_expl"] for f in ch), "filières chiffrées calculées depuis les types")
c.post("/analyse/filieres", data={"modifier": "0", "libelle": "Filière test", "surface": "1500", "lien_eau": "moyenne"})
verifie(A.E.charger(A.donnees_brutes("loire_rhone_alpes"))["filieres_saisies"][0]["chiffres"]["Surface_totale_ha"] == 1500, "filière modifiée")
c.post("/analyse/etat-initial/ecart", data={"explication": "surfaces irriguées surestimées (test)"})
verifie("surfaces irriguées surestimées (test)" in c.get("/analyse/guide/1").get_data(as_text=True), "explication de l'écart enregistrée")
agri = EI.chiffres_agricoles(act, {"parts": []}, None)
verifie([x["valeur"] for x in agri if x["libelle"] == "Cheptel"] == [None], "UGB non disponible sans recensement")
verifie(EI.prelevements_par_usage(None, {"territoire": {}}, {})["total"] is None, "aucune valeur inventée sans source")
print(f"{n} contrôles de l'état initial réussis")
