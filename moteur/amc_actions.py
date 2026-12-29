# -*- coding: utf-8 -*-
"""Agora, étape 6 « Analyse multicritère » (29/12/2026).

Indicateurs en quatre catégories (16 proposés par défaut, rédigés par TERRITEAU à partir des critères du guide INRAE
2019 : libellés à faire relire), indicateurs propres au PTGE (table Indicateurs_AMC), note de chaque action sur chaque
indicateur (−2 à +2, table Effets_AMC), pondération facultative par des groupes d'acteurs (table Ponderations_AMC).

Aucune note n'est proposée par défaut : une case vide reste « non évaluée » et n'entre dans aucune moyenne.
Le profil d'un scénario sur un indicateur est la moyenne des notes de ses actions évaluées.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

CATEGORIES = ["économique et territorial", "environnemental", "social", "territorial"]
HORS_VIGUEUR = ("obsolète", "rejeté", "non utilisée")

# (code, nom, catégorie, description, unité ou nature)
INDICATEURS_DEFAUT = [
    ("E1", "Valeur ajoutée agricole", "économique et territorial", "Valeur ajoutée des exploitations du territoire.", "€/an"),
    ("E2", "Valeur ajoutée des filières", "économique et territorial", "Activité des filières amont et aval liées à l'irrigation.", "€/an"),
    ("E3", "Revenu des exploitations irrigantes", "économique et territorial", "Revenu courant avant impôt des irrigants.", "€/exploitation"),
    ("E4", "Coût pour les finances publiques", "économique et territorial", "Aides publiques mobilisées (note favorable = coût faible).", "€"),
    ("N1", "Prélèvements évités à l'étiage", "environnemental", "Baisse des prélèvements dans le milieu en période d'étiage.", "m³"),
    ("N2", "Débits et milieux aquatiques", "environnemental", "Effet sur les débits d'étiage et le bon état des cours d'eau.", "qualitatif"),
    ("N3", "Qualité de l'eau", "environnemental", "Pression des intrants (azote, phytosanitaires) sur les eaux.", "qualitatif"),
    ("N4", "Biodiversité et zones humides", "environnemental", "Habitats, zones humides, continuité écologique.", "qualitatif"),
    ("S1", "Emplois agricoles et des filières", "social", "Emplois directs et indirects maintenus ou créés.", "ETP"),
    ("S2", "Équité entre exploitations", "social", "Répartition des gains et des pertes entre types d'exploitations.", "qualitatif"),
    ("S3", "Acceptabilité par les acteurs", "social", "Adhésion des usagers et des riverains, conflits d'usage.", "qualitatif"),
    ("S4", "Charge de travail des exploitants", "social", "Temps de travail et pénibilité.", "qualitatif"),
    ("T1", "Maintien des exploitations", "territorial", "Nombre d'exploitations et transmission.", "exploitations"),
    ("T2", "Sécurisation de l'eau potable", "territorial", "Sécurité de l'alimentation en eau potable.", "qualitatif"),
    ("T3", "Paysage et occupation des sols", "territorial", "Effet sur les paysages et l'usage des terres.", "qualitatif"),
    ("T4", "Résilience au changement climatique", "territorial", "Capacité du territoire à faire face aux sécheresses futures.", "qualitatif"),
]
NOTES = [(-2, "très défavorable"), (-1, "défavorable"), (0, "neutre"), (1, "favorable"), (2, "très favorable")]


def _txt(v) -> str:
    return str(v).strip() if v not in (None, "") else ""


def _num(v) -> Optional[float]:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------------------------- indicateurs
def indicateurs(grist: Optional[list], etat: dict) -> Dict[str, Any]:
    """Indicateurs par défaut, puis ceux du PTGE. Une ligne Grist portant le code d'un indicateur par défaut règle son état
    actif ; localement, la liste etat["amc"]["inactifs"] fait de même."""
    amc = etat.get("amc") or {}
    lignes = {c: {"code": c, "nom": n, "categorie": cat, "description": d, "unite": u, "actif": c not in (amc.get("inactifs") or []),
                  "origine": "défaut", "rid": ""} for c, n, cat, d, u in INDICATEURS_DEFAUT}
    if grist is not None:
        for r in sorted(grist, key=lambda x: x["id"]):
            if r.get("Statut_validation") in HORS_VIGUEUR:
                continue
            c = _txt(r.get("Code"))
            if not c:
                continue
            base = lignes.get(c, {"origine": "PTGE"})
            lignes[c] = dict(base, code=c, nom=_txt(r.get("Nom")) or base.get("nom", c), categorie=r.get("Categorie") or base.get("categorie") or CATEGORIES[0],
                             description=_txt(r.get("Description")) or base.get("description", ""), unite=_txt(r.get("Unite")) or base.get("unite", ""),
                             actif=bool(r.get("Actif")), rid=f"g{r['id']}")
        lieu = "grist"
    else:
        for i, x in enumerate(amc.get("indicateurs") or []):
            if x.get("statut") in HORS_VIGUEUR:
                continue
            lignes[x["code"]] = dict(x, origine="PTGE", rid=f"l{i}", actif=x.get("actif", True))
        lieu = "local"
    tous = list(lignes.values())
    return {"lieu": lieu, "tous": tous, "actifs": [x for x in tous if x["actif"]],
            "par_categorie": [(c, [x for x in tous if x["categorie"] == c]) for c in CATEGORIES]}


def prochain_code(tous: List[dict], categorie: str) -> str:
    p = {"économique et territorial": "E", "environnemental": "N", "social": "S", "territorial": "T"}.get(categorie, "X")
    n = [int(x["code"][len(p):]) for x in tous if x["code"].startswith(p) and x["code"][len(p):].isdigit()]
    return f"{p}{max(n, default=0) + 1}"


def indicateur_depuis_formulaire(f) -> Dict[str, Any]:
    cat = f.get("categorie") if f.get("categorie") in CATEGORIES else CATEGORIES[0]
    return {"nom": _txt(f.get("nom"))[:150], "categorie": cat, "description": _txt(f.get("description"))[:1000], "unite": _txt(f.get("unite"))[:50]}


# ---------------------------------------------------------------------------------------------- notes
def notes(grist: Optional[list], etat: dict, codes_leviers: Dict[int, str]) -> Dict[str, Dict[str, Any]]:
    """{levier: {indicateur: {"note", "justification"}}}. Grist : dernière ligne en vigueur pour chaque couple."""
    out: Dict[str, Dict[str, Any]] = {}
    if grist is not None:
        for r in sorted(grist, key=lambda x: x["id"]):
            if r.get("Statut_validation") in HORS_VIGUEUR:
                continue
            lid = codes_leviers.get(r.get("Levier"))
            n = _num(r.get("Note"))
            if lid and n is not None:
                out.setdefault(lid, {})[_txt(r.get("Indicateur_code"))] = {"note": max(-2.0, min(2.0, n)), "justification": _txt(r.get("Justification")), "rid": r["id"]}
        return out
    for cle, v in ((etat.get("amc") or {}).get("notes") or {}).items():
        lid, ind = cle.split("|", 1)
        out.setdefault(lid, {})[ind] = dict(v)
    return out


def notes_depuis_formulaire(f, lid: str, codes: List[str]) -> Dict[str, Optional[float]]:
    out = {}
    for c in codes:
        raw = (f.get(f"n_{c}") or "").strip()
        if raw == "":
            out[c] = None
            continue
        try:
            x = int(float(raw))
        except ValueError:
            continue
        if -2 <= x <= 2:
            out[c] = float(x)
    return out


# ---------------------------------------------------------------------------------------------- pondérations
def ponderations(grist: Optional[list], etat: dict) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    if grist is not None:
        for r in sorted(grist, key=lambda x: x["id"]):
            if r.get("Statut_validation") in HORS_VIGUEUR:
                continue
            p = _num(r.get("Poids"))
            if p is not None and _txt(r.get("Groupe")):
                out.setdefault(_txt(r["Groupe"]), {})[_txt(r.get("Indicateur_code"))] = max(0.0, min(5.0, p))
        return out
    return {g: dict(v) for g, v in ((etat.get("amc") or {}).get("ponderations") or {}).items()}


# ---------------------------------------------------------------------------------------------- synthèse
def profils(scenarios: List[dict], nts: Dict[str, Dict[str, Any]], inds: List[dict]) -> Dict[str, Dict[str, Optional[float]]]:
    """Profil de chaque scénario : moyenne des notes de ses actions évaluées, par indicateur (None si aucune)."""
    out = {}
    for s in scenarios:
        lev = list((s.get("leviers") or {}).keys())
        p = {}
        for i in inds:
            v = [nts[l][i["code"]]["note"] for l in lev if i["code"] in nts.get(l, {}) and nts[l][i["code"]].get("note") is not None]
            p[i["code"]] = sum(v) / len(v) if v else None
        out[s["id"]] = p
    return out


def par_categorie(profil: Dict[str, Optional[float]], inds: List[dict]) -> Dict[str, Optional[float]]:
    out = {}
    for c in CATEGORIES:
        v = [profil[i["code"]] for i in inds if i["categorie"] == c and profil.get(i["code"]) is not None]
        out[c] = sum(v) / len(v) if v else None
    return out


def effets_et_arbitrages(scenarios: List[dict], prof: Dict[str, Dict[str, Optional[float]]], inds: List[dict]) -> List[Dict[str, Any]]:
    nom = {i["code"]: i["nom"] for i in inds}
    out = []
    for s in scenarios:
        p = prof.get(s["id"]) or {}
        pos = sorted([(c, v) for c, v in p.items() if v is not None and v > 0], key=lambda x: -x[1])
        neg = sorted([(c, v) for c, v in p.items() if v is not None and v < 0], key=lambda x: x[1])
        cats = {i["categorie"] for i in inds if (p.get(i["code"]) or 0) > 0}
        cats_neg = {i["categorie"] for i in inds if (p.get(i["code"]) or 0) < 0}
        arb = [f"gain en {a} contre perte en {b}" for a in sorted(cats) for b in sorted(cats_neg) if a != b]
        out.append({"id": s["id"], "nom": s.get("nom") or s["id"], "positifs": [(nom[c], v) for c, v in pos], "negatifs": [(nom[c], v) for c, v in neg],
                    "arbitrages": arb, "evalues": sum(1 for v in p.values() if v is not None)})
    return out


def classement(prof: Dict[str, Dict[str, Optional[float]]], poids: Dict[str, float], inds: List[dict]) -> List[tuple]:
    """Score pondéré (indicateurs évalués seulement ; poids 1 par défaut) ; (sid, score, part des poids évalués)."""
    out = []
    for sid, p in prof.items():
        num = den = tot = 0.0
        for i in inds:
            w = poids.get(i["code"], 1.0)
            tot += w
            if p.get(i["code"]) is not None:
                num += w * p[i["code"]]
                den += w
        out.append((sid, num / den if den else None, den / tot if tot else 0.0))
    return sorted(out, key=lambda x: (x[1] is None, -(x[1] or 0)))
