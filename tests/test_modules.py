# -*- coding: utf-8 -*-
"""Modules Diagnostic, Agora, Boîte à outils (28/12/2026) : pages, accès, règles de présentation des données.
Lancer : python tests/test_modules.py"""
import os
import sys
import tempfile

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, ".."))
for k in ("GRIST_API_KEY", "GRIST_DOC_ID", "GRIST_REF_DOC_ID", "MOT_DE_PASSE"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from moteur import diagnostic as DG  # noqa: E402
from referentiel_grist import connecteur as GC  # noqa: E402

A.E.DOSSIER = tempfile.mkdtemp()
A.app.config["TESTING"] = True
n = 0


def ok(cond, msg):
    global n
    assert cond, msg
    n += 1


# 1. Pages des trois modules, pour chaque territoire
for t in ("loire_rhone_alpes", "garonne_amont", "isle", "gabarit"):
    c = A.app.test_client()
    c.get(f"/?ptge={t}")
    for u in ("/", "/diagnostic", "/diagnostic/ressource", "/diagnostic/usages", "/diagnostic/vulnerabilites",
              "/outils", "/outils/annuaire", "/outils/methode", "/outils/lancement", "/outils/hmuc", "/outils/socioeco",
              "/outils/concertation", "/outils/prospective", "/outils/programme", "/analyse/guide/1"):
        r = c.get(u, follow_redirects=True)
        ok(r.status_code == 200, f"{t} {u} : {r.status_code}")
        h = r.get_data(as_text=True)
        ok("nature nature-" not in h, f"{t} {u} : étiquette de nature encore affichée")
    ok(c.get("/outils/inexistant").status_code == 404, "rubrique inconnue")
    # 29/12 : les cartes de la Boîte à outils mènent à leur thème (le filtre des mentions techniques ne touche pas les liens)
    import re as _re
    liens = _re.findall(r'class="rubrique-carte" href="([^"]*)"', c.get("/outils").get_data(as_text=True))
    ok(len(liens) == 7 and all(x.startswith("/outils/") for x in liens), f"{t} liens des thèmes : {liens}")
    ok(c.get("/outils/methode").status_code == 302, "ancienne page du schéma redirigée vers le thème socio-économie")
    hs = c.get("/outils/socioeco").get_data(as_text=True)
    ok("schema-phase" in hs and "Un exemple" in hs and "Pour comprendre" in hs, f"{t} thème : schéma, exemple, vulgarisation")
    hp = c.get("/outils/programme").get_data(as_text=True)
    ok("cat-carte" in hp and "Adapter au PTGE" not in hp and "Actions du programme du PTGE" not in hp, f"{t} catalogue public sans donnée locale")
    hu = c.get("/diagnostic/usages").get_data(as_text=True)
    ok("prélèvements déclarés</strong> (BNPE), pas des volumes" not in hu, f"{t} bandeau BNPE retiré")
    ok("Périmètre strict (bassin versant)" not in hu and 'name="indicateur"' in hu or t == "gabarit", f"{t} carte Irrigation à boutons radio")
    ok("unités gros bétail" in hu and "goutte-manquante" in hu, f"{t} UGB affiché non disponible, pas estimé")
    ok(c.get("/diagnostic/couche/..%2Fapp.geojson").status_code == 404, "couche hors liste")

# 2. Pages publiques : ouvertes sans mot de passe de PTGE
for e in ("presentation", "outils", "outils_rubrique", "outils_annuaire"):
    ok(e in A.OUVERT_SANS_ACCES, f"{e} doit être public")
for e in ("accueil", "diagnostic_onglet", "diagnostic_couche", "maj_etapes"):
    ok(e not in A.OUVERT_SANS_ACCES, f"{e} doit exiger l'accès au PTGE")

# 3. Prélèvements : eau turbinée et canaux hors totaux, jamais présentés comme volumes prélevables
p = {"meta": {"source": "BNPE", "extraction": "2026-12-28"}, "usages": {"AEP": "Eau potable", "BAR": "Eau turbinée", "CAN": "Canaux"},
     "annees": ["2022", "2023"],
     "par_usage": {"2022": {"AEP": 10, "BAR": 1000, "CAN": 50}, "2023": {"AEP": 12, "BAR": 900, "CAN": 40}},
     "par_milieu": {"2022": {"AEP|souterrain": 10, "BAR|superficiel": 1000}, "2023": {"AEP|souterrain": 12, "BAR|superficiel": 900}},
     "par_sous_bassin": {"2023": {"A|AEP": 12, "A|BAR": 900}}}
u = DG.usages({"prelevements": p})
ok(u["total"] == 12 and u["codes"] == ["AEP"], "eau turbinée et canaux exclus du total")
ok(u["par_milieu"]["2023"] == {"souterrain": 12}, "répartition par ressource hors eau turbinée")
ok(u["hors"] == {"BAR": 900, "CAN": 40}, "volumes non additionnés affichés à part")
p["par_usage"]["2023"] = {"AEP": 2}      # année incomplète : on retient la précédente
ok(DG.annee_consolidee(p) == "2022", "année incomplète écartée")
h = A.app.test_client().get("/diagnostic/usages").get_data(as_text=True)
ok("volume prélevable" not in h.lower() or "pas des volumes prélevables" in h, "BNPE jamais présentée comme volume prélevable")


# 4. Prochaines étapes : écriture limitée au PTGE consulté, journalisée
class Faux:
    def __init__(self):
        self.t = {"Chantiers": [{"id": 7, "PTGE": 2, "Libelle": "autre PTGE"}], "Journal": []}

    def lire(self, table, filtre=None):
        return [r for r in self.t[table] if all(r.get(k) in v for k, v in (filtre or {}).items())]

    def ajouter(self, table, lignes):
        ids = []
        for l_ in lignes:
            l_ = dict(l_, id=len(self.t[table]) + 100)
            self.t[table].append(l_)
            ids.append(l_["id"])
        return ids

    def modifier(self, table, lignes):
        for l_ in lignes:
            next(r for r in self.t[table] if r["id"] == l_["id"]).update(l_)


g = Faux()
i = GC.enregistrer_chantier(g, 1, {"Libelle": "Lancer les ateliers", "Statut": "à faire"}, auteur="animation")
ok(any(r["id"] == i and r["PTGE"] == 1 for r in g.t["Chantiers"]), "étape créée sur le PTGE consulté")
ok(len(g.t["Journal"]) == 1 and g.t["Journal"][0]["Table_concernee"] == "Chantiers", "création journalisée")
try:
    GC.enregistrer_chantier(g, 1, {"Libelle": "x"}, ident=7)
    ok(False, "modification d'un autre PTGE acceptée")
except GC.Refus:
    ok(True, "")
ok(GC.chantiers(g, 1)[0]["Libelle"] == "Lancer les ateliers", "lecture filtrée par PTGE")

# --- Où saisir dans Grist (28/12/2026) ---
cl_ = A.app.test_client()
hu_ = cl_.get("/diagnostic/usages").get_data(as_text=True)
ok("ou-saisir" in hu_ and "Ressource et volumes" in hu_, "usages : renvoi vers la page Grist des volumes")
h6_ = cl_.get("/analyse/guide/6").get_data(as_text=True)
ok("Conserver les scénarios dans Grist" in h6_, "restitution : tableau d'enregistrement des scénarios dans Grist")
ok("Résultats dans Grist" in h6_, "restitution : état des résultats affiché")
_doc = os.environ.get("GRIST_REF_DOC_ID")
os.environ["GRIST_REF_DOC_ID"] = "DOCTEST"
pg_ = A.page_grist_ecran("phase", None, 4)
ok(pg_["url"].endswith("/doc/DOCTEST/p/54") and pg_["titre"].startswith("📈 Scénarios"), "phase 4 : lien vers « 📈 Scénarios, résultats et comparaison »")
ok(A.page_grist_ecran("presentation") is None, "page de présentation : pas de renvoi")
if _doc is None:
    del os.environ["GRIST_REF_DOC_ID"]
else:
    os.environ["GRIST_REF_DOC_ID"] = _doc

print(f"test_modules : {n} vérifications OK")
