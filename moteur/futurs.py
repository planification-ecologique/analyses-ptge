# -*- coding: utf-8 -*-
"""Agora, étape 4 « Futurs possibles » (29/12/2026).

- Questionnaire prospectif : six questions posées aux acteurs (formulaire Grist publié, table Reponses_prospective).
  Les réponses sont rangées par question, avec l'organisme et sa catégorie, jamais un nom de personne.
- Trajectoires : visions du territoire qui alimentent les programmes d'actions (table Trajectoires) ; ajout,
  modification, duplication (la copie garde le lien vers l'original), désactivation (« obsolète », jamais supprimée).
- Composition du programme : pour chaque action (levier) d'un scénario, conditions, calendrier, répartition de
  l'investissement et dépendances. Le calendrier et les dépendances sont descriptifs : ils ne changent pas le calcul
  (le moteur applique un rythme de déploiement par levier, qui reste le paramètre « déploiement »).

Lecture : Grist d'abord (PTGE ouvert depuis le référentiel), sinon l'état local de l'application.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

HORS_VIGUEUR = ("obsolète", "rejeté", "non utilisée")

# Les six questions du questionnaire prospectif (colonnes de Reponses_prospective)
QUESTIONS = [
    ("Q_territoire", "À quoi ressemble le territoire dans 20 ou 30 ans ?"),
    ("Q_agriculture", "Quelles activités agricoles souhaite-t-on maintenir ou développer ?"),
    ("Q_irrigation", "Quelle place souhaite-t-on donner à l'irrigation ?"),
    ("Q_usages", "Quels usages souhaite-t-on sécuriser ?"),
    ("Q_milieux", "Quel niveau de préservation des milieux souhaite-t-on atteindre ?"),
    ("Q_transformations", "Quelles transformations du territoire sont acceptables ?"),
]

CHAMPS_TRAJ = [("nom", "Nom", "Nom"), ("description", "Description", "Description"), ("hypotheses", "Hypotheses", "Hypothèses principales"),
               ("objectifs", "Objectifs_vises", "Objectifs visés"), ("facteurs", "Facteurs", "Facteurs déterminants"),
               ("consequences", "Consequences_eau", "Conséquences sur les usages et les besoins en eau")]


def _txt(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


# ------------------------------------------------------------------------------------------------ trajectoires
def trajectoires(grist: Optional[list], etat: dict) -> Dict[str, Any]:
    """Trajectoires en vigueur. Identifiant : « g<id> » (ligne Grist) ou « l<rang> » (état local)."""
    if grist is not None:
        lignes = []
        par_id = {r["id"]: r for r in grist}
        for r in sorted(grist, key=lambda x: (_txt(x.get("Code")) or "~", x["id"])):
            if r.get("Statut_validation") in HORS_VIGUEUR:
                continue
            p = par_id.get(r.get("Trajectoire_parent") or 0)
            lignes.append({"rid": f"g{r['id']}", "code": _txt(r.get("Code")), **{k: _txt(r.get(c)) for k, c, _ in CHAMPS_TRAJ},
                           "statut": r.get("Statut_validation") or "à vérifier", "parent": _txt(p.get("Nom")) if p else ""})
        return {"lieu": "grist", "lignes": lignes}
    loc = (etat.get("futurs") or {}).get("trajectoires") or []
    lignes = []
    for i, t in enumerate(loc):
        if t.get("statut") in HORS_VIGUEUR:
            continue
        lignes.append(dict(t, rid=f"l{i}", statut=t.get("statut") or "à vérifier", parent=t.get("parent") or ""))
    return {"lieu": "local", "lignes": lignes}


def trajectoire_depuis_formulaire(f) -> Dict[str, str]:
    return {k: _txt(f.get(k)) for k, _, _ in CHAMPS_TRAJ}


def trajectoire_vers_grist(t: dict) -> Dict[str, str]:
    return {c: t.get(k) or "" for k, c, _ in CHAMPS_TRAJ}


def prochain_code(lignes: List[dict]) -> str:
    n = [int(t["code"][1:]) for t in lignes if (t.get("code") or "")[:1] == "T" and t["code"][1:].isdigit()]
    return f"T{max(n, default=0) + 1}"


def libelle_trajectoire(rid: str, traj: Dict[str, Any]) -> str:
    t = next((x for x in traj["lignes"] if x["rid"] == rid), None)
    return f"{t['code'] + ' · ' if t.get('code') else ''}{t['nom']}" if t else ""


# --------------------------------------------------------------------------------------- questionnaire prospectif
def reponses(grist: Optional[list], etat: dict) -> Dict[str, Any]:
    """Réponses rangées par question. Organisme et catégorie seulement (aucun nom de personne n'est demandé)."""
    if grist is not None:
        lignes = [r for r in grist if r.get("Statut_validation") not in HORS_VIGUEUR]
        lieu = "grist"
    else:
        lignes = [r for r in (etat.get("futurs") or {}).get("reponses") or [] if r.get("Statut_validation") not in HORS_VIGUEUR]
        lieu = "local"
    par_q = []
    for cle, q in QUESTIONS:
        rep = [{"organisme": _txt(r.get("Organisme")) or "organisme non précisé", "categorie": _txt(r.get("Categorie")), "texte": _txt(r.get(cle))}
               for r in lignes if _txt(r.get(cle))]
        par_q.append({"cle": cle, "question": q, "reponses": rep})
    cats: Dict[str, int] = {}
    for r in lignes:
        c = _txt(r.get("Categorie")) or "non précisée"
        cats[c] = cats.get(c, 0) + 1
    return {"lieu": lieu, "n": len(lignes), "par_question": par_q, "categories": sorted(cats.items(), key=lambda x: -x[1])}


def reponse_depuis_formulaire(f) -> Dict[str, str]:
    r = {"Organisme": _txt(f.get("Organisme"))[:200], "Categorie": _txt(f.get("Categorie"))}
    for cle, _ in QUESTIONS:
        r[cle] = _txt(f.get(cle))[:3000]
    return r


# ------------------------------------------------------------------------------------- composition du programme
def composition(sc: dict, res: Optional[dict], leviers: List[dict], annee_zero: int) -> List[Dict[str, Any]]:
    """Une ligne par action (levier) du scénario : conditions, calendrier, investissement (coût, aide publique, reste à charge,
    porteur, calculés par TERRITEAU) et dépendances (saisies)."""
    noms = {l["id"]: l.get("libelle") or l.get("nom") or l["id"] for l in leviers}
    comp = sc.get("composition") or {}
    couts = ((res or {}).get("couts") or {}).get("par_levier") or {}
    out = []
    for lid, p in (sc.get("leviers") or {}).items():
        c = comp.get(lid) or {}
        k = couts.get(lid) or {}
        dep = (p or {}).get("deploiement")
        debut = c.get("debut") or annee_zero
        capex, aide = k.get("capex"), k.get("aide_capex")
        out.append({"id": lid, "nom": noms.get(lid, lid), "conditions": c.get("conditions") or "", "dependances": c.get("dependances") or "",
                    "debut": debut, "fin": c.get("fin") or (int(debut) + int(dep) if dep else None), "deploiement": dep,
                    "capex": capex, "aide": aide, "reste": (capex - aide) if capex is not None and aide is not None else None,
                    "taux_aide": (aide / capex) if capex and aide is not None else None, "om": k.get("om"), "porteur": k.get("porteur") or ""})
    return out


def composition_depuis_formulaire(f, lids: List[str]) -> Dict[str, Dict[str, Any]]:
    out = {}
    for lid in lids:
        d = {"conditions": _txt(f.get(f"{lid}__conditions"))[:1000], "dependances": _txt(f.get(f"{lid}__dependances"))[:500]}
        for k in ("debut", "fin"):
            v = _txt(f.get(f"{lid}__{k}"))
            d[k] = int(v) if v.isdigit() and 2000 <= int(v) <= 2100 else None
        out[lid] = d
    return out


def familles(scenarios: List[dict]) -> List[tuple]:
    """Scénarios rangés : proposés automatiquement (types TERRITEAU), programme du PTGE, créés par le PTGE."""
    s = [x for x in scenarios if x["id"] != "S0"]
    return [("Proposés automatiquement", "scénarios types construits par TERRITEAU, à discuter et à modifier",
             [x for x in s if x.get("origine") == "boussole" and not x.get("cree_atelier") and not x.get("cree_ptge")]),
            ("Programme du PTGE", "programme d'actions adopté, importé du référentiel Grist", [x for x in s if x.get("origine") == "programme"]),
            ("Créés par le PTGE", "scénarios construits par l'animateur, le bureau d'études ou en séance",
             [x for x in s if x.get("origine") == "agora" or x.get("cree_atelier") or x.get("cree_ptge")])]
