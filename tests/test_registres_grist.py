# -*- coding: utf-8 -*-
"""D2 : report des registres de l'application dans le référentiel Grist (client simulé, aucun appel réseau)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from moteur import registres_grist as RG  # noqa: E402


class FauxGrist:
    def __init__(self):
        self.t = {"Seances": [{"id": 14, "Code_seance": "S-2025-01", "PTGE": 35}], "Propositions": [], "Contestations": [], "Journal": []}
        self.n = 100

    def lire(self, table, filtre=None):
        rows = self.t[table]
        if filtre:
            rows = [r for r in rows if all(r.get(k) in v for k, v in filtre.items())]
        return [dict(r) for r in rows]

    def ajouter(self, table, lignes):
        ids = []
        for l in lignes:
            self.n += 1
            self.t[table].append(dict(l, id=self.n))
            ids.append(self.n)
        return ids

    def modifier(self, table, lignes):
        for l in lignes:
            r = next(r for r in self.t[table] if r["id"] == l["id"])
            r.update(l)


e = {"territoire": "loire_rhone_alpes",
     "seances": [{"id": 1, "date": "2026-12-28", "type": "diagnostic", "titre": "Partager le diagnostic", "participants": ["agri", "etat"],
                  "notes": "", "accords": "Constat partagé", "desaccords": "", "compte_rendu_valide": False}],
     "propositions": [{"id": 1, "titre": "Substituer les prélèvements estivaux", "porteur": "ASA", "echeance": "", "conditions": "",
                       "statut": "proposition", "scenario": "S1", "seance": 1, "date": "2026-12-28"}],
     "contestations": [{"id": 1, "cle": "part_retours_etiage", "auteur": "Personne X", "college": "agri", "argument": "trop élevé",
                        "valeur_proposee": "0.3", "source": "", "date": "2026-12-28", "statut": "ouverte", "resolution": ""}]}
ok = 0
cl = FauxGrist()
cr = RG.synchroniser(cl, 35, e, {"date": "2026-12-28 10:00", "auteur": "Personne X", "action": "Séance 1 préparée"})
assert len(cl.t["Seances"]) == 2 and cl.t["Seances"][0]["Code_seance"] == "S-2025-01"; ok += 1        # ligne existante gardée
se = cl.t["Seances"][1]
assert se["Code_seance"] == "APP-loire_rhone_alpes-1" and se["PTGE"] == 35 and "Accords" in se["Notes"]; ok += 1
p = cl.t["Propositions"][0]
assert p["Seance"] == se["id"] and p["Echeance"] is None and p["Date_creation"] == 1798416000; ok += 1  # 2026-12-28 UTC
c = cl.t["Contestations"][0]
assert c["Valeur_proposee"] == 0.3 and "Auteur" not in c; ok += 1                                       # pas de nom copié
j = cl.t["Journal"][0]
assert j["Auteur"] == RG.AUTEUR_JOURNAL and j["Origine"] == "AGORA" and "Personne" not in str(j); ok += 1
# second passage : aucun doublon ; une modification est reportée
e["propositions"][0]["statut"] = "engagement"
RG.synchroniser(cl, 35, e)
assert len(cl.t["Seances"]) == 2 and len(cl.t["Propositions"]) == 1 and len(cl.t["Contestations"]) == 1; ok += 1
assert cl.t["Propositions"][0]["Statut"] == "engagement" and len(cl.t["Journal"]) == 1; ok += 1
# statut inconnu ramené au vocabulaire Grist
e["contestations"][0]["statut"] = "bizarre"
RG.synchroniser(cl, 35, e)
assert cl.t["Contestations"][0]["Statut"] == "ouverte"; ok += 1
print(f"{ok} contrôles : registres reportés dans le référentiel Grist sans doublon ni donnée personnelle")

# Lieu d'enregistrement du registre (D2) : référentiel en priorité, ancien document sur demande, sinon fichier local
import os as _os  # noqa: E402
from moteur import etat as E  # noqa: E402
_sauve = {k: _os.environ.pop(k, None) for k in ("GRIST_API_KEY", "GRIST_REF_DOC_ID", "GRIST_DOC_ID", "TERRITEAU_REGISTRES_ANCIEN")}
_os.environ.update({"GRIST_API_KEY": "k", "GRIST_REF_DOC_ID": "ref", "GRIST_DOC_ID": "ancien"})
assert E._cible() == ("ref", "Etat_application") and E.grist_actif(); ok += 1
_os.environ["TERRITEAU_REGISTRES_ANCIEN"] = "1"
assert E._cible() == ("ancien", "Registres"); ok += 1
_os.environ.pop("GRIST_DOC_ID")
assert E._cible() == (None, None) and not E.grist_actif(); ok += 1
for k, v in _sauve.items():
    _os.environ.pop(k, None)
    if v is not None:
        _os.environ[k] = v
print(f"{ok} contrôles au total, lieu d'enregistrement compris")
