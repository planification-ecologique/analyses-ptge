# -*- coding: utf-8 -*-
"""
Report des registres de l'application dans le référentiel Grist (décision D2, 28/12/2026)
=========================================================================================
Les séances, propositions et contestations saisies dans l'espace Animation sont écrites dans les tables
``Seances``, ``Propositions`` et ``Contestations`` du référentiel « TERRITEAU – PTGE », rattachées au PTGE.
Chaque action est aussi ajoutée au ``Journal`` du référentiel (origine « AGORA »).

Règles :

* idempotent : une ligne est retrouvée par sa clé (``Code_seance`` = ``APP-<territoire>-<n>``,
  ``Id_application`` = ``<territoire>-<n>``) ; elle est modifiée, jamais dupliquée ;
* rien n'est supprimé dans Grist : une ligne retirée de l'application reste dans le référentiel ;
* aucune donnée personnelle copiée : ni le nom de l'utilisateur connecté, ni l'auteur saisi d'une contestation
  (le collège est conservé). Le registre JSON de l'application les garde ;
* une erreur Grist ne bloque jamais l'enregistrement local : la fonction renvoie un compte rendu.
"""
from __future__ import annotations

import calendar
import datetime as dt
from typing import Any, Dict, List, Optional

AUTEUR_JOURNAL = "TERRITEAU (animateur)"


def _date(x: Optional[str]) -> Optional[int]:
    """Date de l'application (AAAA-MM-JJ…) en secondes depuis 1970 (UTC, minuit), format natif des colonnes Date de Grist."""
    try:
        return calendar.timegm(dt.datetime.strptime((x or "").strip()[:10], "%Y-%m-%d").timetuple())
    except ValueError:
        return None


def _date_heure(x: str) -> Optional[int]:
    """« AAAA-MM-JJ HH:MM » (heure locale de l'application) en secondes, pour la colonne DateTime du Journal."""
    try:
        return int(dt.datetime.strptime(x.strip()[:16], "%Y-%m-%d %H:%M").timestamp())
    except ValueError:
        return None


def _num(x) -> Optional[float]:
    try:
        return None if x in (None, "") else float(x)
    except (TypeError, ValueError):
        return None


def lignes_seances(e: Dict[str, Any]) -> List[Dict[str, Any]]:
    t = e.get("territoire") or "gabarit"
    out = []
    for se in e.get("seances", []):
        notes = "\n".join(x for x in (se.get("notes"), se.get("accords") and "Accords : " + se["accords"],
                                      se.get("desaccords") and "Désaccords : " + se["desaccords"]) if x)
        out.append({"Code_seance": f"APP-{t}-{se['id']}", "Date": _date(se.get("date")), "Type_atelier": se.get("type") or "",
                    "Objectif": se.get("objectif") or se.get("titre") or "",
                    "Participants": ", ".join(se.get("participants") or []),   # collèges, pas des personnes
                    "Notes": notes, "CR_valide": bool(se.get("compte_rendu_valide"))})
    return out


def lignes_propositions(e: Dict[str, Any], seances_grist: Dict[int, int]) -> List[Dict[str, Any]]:
    t = e.get("territoire") or "gabarit"
    out = []
    for p in e.get("propositions", []):
        st = p.get("statut") or "proposition"
        out.append({"Id_application": f"{t}-{p['id']}", "Titre": p.get("titre") or "", "Porteur": p.get("porteur") or "",
                    "Echeance": _date(p.get("echeance")), "Conditions": p.get("conditions") or "",
                    "Statut": st if st in ("proposition", "engagement", "réalisé", "abandonné") else "proposition",
                    "Date_creation": _date(p.get("date")), "Seance": seances_grist.get(p.get("seance") or 0) or 0,
                    "Description": f"Saisie dans TERRIT'EAU{' (scénario ' + p['scenario'] + ')' if p.get('scenario') else ''}."})
    return out


def lignes_contestations(e: Dict[str, Any]) -> List[Dict[str, Any]]:
    t = e.get("territoire") or "gabarit"
    out = []
    for c in e.get("contestations", []):
        st = c.get("statut") or "ouverte"
        out.append({"Id_application": f"{t}-{c['id']}", "Hypothese": c.get("cle") or "", "College": c.get("college") or "",
                    "Argument": c.get("argument") or "", "Valeur_proposee": _num(c.get("valeur_proposee")),
                    "Source": c.get("source") or "", "Statut": st if st in ("ouverte", "close", "rejetée") else "ouverte",
                    "Resolution": c.get("resolution") or "", "Date": _date(c.get("date"))})
    return out


def _upsert(cl, table: str, cle: str, pid: int, lignes: List[Dict[str, Any]], existantes: List[Dict[str, Any]]) -> Dict[str, int]:
    """Ajoute les lignes absentes et modifie celles qui ont changé. Renvoie {clé: id Grist}."""
    par_cle = {r.get(cle): r for r in existantes if r.get(cle)}
    nouv, modif = [], []
    for l in lignes:
        r = par_cle.get(l[cle])
        if r is None:
            nouv.append(dict(l, PTGE=pid))
        elif any((r.get(k) or None) != (v or None) and not (isinstance(v, (int, float)) and isinstance(r.get(k), (int, float))
                                                          and abs(r[k] - v) < 1e-6) for k, v in l.items()):
            modif.append(dict(l, id=r["id"]))
    if modif:
        cl.modifier(table, modif)
    ids = {k: r["id"] for k, r in par_cle.items()}
    if nouv:
        for l, i in zip(nouv, cl.ajouter(table, nouv)):
            ids[l[cle]] = i
    return ids


def synchroniser(cl, pid: int, e: Dict[str, Any], entree: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Écrit séances, propositions et contestations du registre ``e`` dans le référentiel, pour le PTGE ``pid``,
    puis ajoute ``entree`` (date, action) au Journal. ``cl`` : client ``referentiel_grist.client.Grist``."""
    t = e.get("territoire") or "gabarit"
    cr = {"seances": 0, "propositions": 0, "contestations": 0, "journal": False}
    ids_se = _upsert(cl, "Seances", "Code_seance", pid, lignes_seances(e), cl.lire("Seances", {"PTGE": [pid]}))
    seances_grist = {int(k.rsplit("-", 1)[1]): v for k, v in ids_se.items() if k.startswith(f"APP-{t}-")}
    cr["seances"] = len(seances_grist)
    cr["propositions"] = len(_upsert(cl, "Propositions", "Id_application", pid, lignes_propositions(e, seances_grist),
                                     cl.lire("Propositions", {"PTGE": [pid]})))
    cr["contestations"] = len(_upsert(cl, "Contestations", "Id_application", pid, lignes_contestations(e),
                                      cl.lire("Contestations", {"PTGE": [pid]})))
    if entree:
        cl.ajouter("Journal", [{"PTGE": pid, "Date": _date_heure(entree["date"]), "Auteur": AUTEUR_JOURNAL,
                                "Action": entree["action"], "Origine": "AGORA"}])
        cr["journal"] = True
    return cr
