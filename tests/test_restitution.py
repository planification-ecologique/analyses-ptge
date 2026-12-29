# -*- coding: utf-8 -*-
"""Agora, étape 7 « Comparaison et restitution » (29/12/2026) : deux scénarios ou plus, prélèvements évités par usage
jamais additionnés (pas de ligne « total »), matrice du guide INRAE cohérente avec les signes des VAN."""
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
from moteur import restitution as RS  # noqa: E402

n = 0


def verifie(cond, msg):
    global n
    assert cond, msg
    n += 1


c = A.app.test_client()
p = c.get("/analyse/guide/6").get_data(as_text=True)
for t in ("Comparer les scénarios", "Investissement total", "VAN économique (intérêt général)", "Prélèvements évités : irrigation",
          "Prélèvements évités : eau potable", "Prélèvements évités : industrie", "Surface irriguée", "Effets environnementaux",
          "Effets sociaux", "Intérêt général et rentabilité privée", "additionnent pas"):
    verifie(t in p, f"bloc {t}")
verifie("total" not in " ".join(l[1].lower() for l in RS.LIGNES if l[6].startswith("Prélèvements")), "aucun total des prélèvements évités")
verifie("eau gagnée" not in p.lower(), "pas d'« eau gagnée »")
p = c.get("/analyse/guide/6?cmp=S1").get_data(as_text=True)
verifie("au moins deux scénarios" in p, "avertissement sous deux scénarios")
with A.app.test_request_context("/analyse/guide/6"):
    A.app.preprocess_request()
    e = A.etat()
    calc = A.service.calculer(A.D(), e)
r = RS.lignes(calc, ["S1", "S3"], {})
h0, h3 = calc["res"]["S0"]["annees"]["mediane"]["hydro"], calc["res"]["S3"]["annees"]["mediane"]["hydro"]
s3 = r["colonnes"][1]
verifie(abs(s3["evite_irrigation"] - (h0["preleve_milieu_agri"] - h3["preleve_milieu_agri"])) < 1e-6, "irrigation : prélèvement dans le milieu, hors retenue")
for x in r["colonnes"]:
    q = x["quadrant"]["cas"]
    attendu = {(True, True): "1", (True, False): "2", (False, True): "3", (False, False): "4"}[(x["van_eco"] >= 0, x["van_privee"] >= 0)]
    verifie(q == attendu, f"matrice INRAE cohérente ({x['id']})")
print(f"{n} contrôles de la restitution réussis")
