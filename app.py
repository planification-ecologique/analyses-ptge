# -*- coding: utf-8 -*-
"""
TERRITEAU – prototype d'outil d'aide à la décision pour les PTGE
======================================================================
AGORA (concertation) est le point d'entrée de l'animateur ; ANALYSE (analyse) est l'espace des
bureaux d'études et des experts. Les deux espaces utilisent le même moteur (moteur/), les mêmes
données et les mêmes hypothèses.

Lancement :  python app.py   puis   http://127.0.0.1:5050
Gabarit fictif (donnees/territoire_gabarit.json) : schéma de données pour ouvrir un PTGE depuis Grist et pour les tests.
"""
from __future__ import annotations

import csv
import hmac
import io
import json
from urllib.parse import quote, urlparse
import os
import re
import time
import secrets
import urllib.request

from flask import Flask, abort, g, jsonify, redirect, render_template, request, send_file, send_from_directory, session, url_for

from moteur import diagnostic as DG
from moteur import accueil as accueil_mod, etat as E, expertise as X, export_excel, financier, guide_inrae as GI, programme as P, referentiel as R, scenario as S, service, textes
from moteur.financier import MATERIELS_CIBLES
from moteur.amc import CRITERES
from referentiel_grist import connecteur as GC
from referentiel_grist.client import ErreurGrist, Grist, GristIndisponible

VERSION = "TERRITEAU 0.9 (moteur à chronique annuelle, 07/12/2026)"

ICI = os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__)
app.jinja_env.add_extension("jinja2.ext.loopcontrols")
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(32)

# Accès en écriture : si MOT_DE_PASSE est défini (déploiement), toute modification du registre exige une connexion ;
# la consultation et les recalculs sans enregistrement restent libres.
MOT_DE_PASSE = os.environ.get("MOT_DE_PASSE", "")
LECTURE_LIBRE = {"api_variante", "connexion", "identification", "static", "acces_ptge"}
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  SESSION_COOKIE_SECURE=bool(os.environ.get("RENDER") or os.environ.get("SESSION_SECURISEE")))

# Déploiement Coolify : en-tête X-Robots-Tag « noindex » sur toutes les réponses (voir ne_pas_indexer et robots)
NON_INDEXE = os.environ.get("NON_INDEXE") == "1"


_BRUT: dict = {}


def donnees_brutes(pid: str) -> dict:
    if pid not in _BRUT:
        _BRUT[pid] = S.charger_donnees(pid)
    return _BRUT[pid]


# ---------------------------------------------------------------------------------------------
# Référentiel national Grist (côté serveur : la clé du compte technique ne quitte jamais le serveur)
# ---------------------------------------------------------------------------------------------
_GRIST_PTGE: dict = {}          # code national -> données préremplies (cache mémoire, rechargé à chaque ouverture)
_ECHECS: dict = {}              # e-mail -> (nombre d'échecs, heure du premier) : limite les essais de code
MAX_ECHECS, DUREE_BLOCAGE = 5, 900


def referentiel_grist():
    return Grist() if Grist.disponible() else None


# ---------------------------------------------------------------------------------------------
# Où saisir dans Grist (28/12/2026) : chaque écran de l'application renvoie vers la page du référentiel où se saisissent ses
# données. Identifiants de pages stables (renommer une page dans Grist ne change pas son numéro).
# ---------------------------------------------------------------------------------------------
PAGES_GRIST = {
    "accueil": (71, "🏠 Accueil – Mon PTGE", "tableau de bord du PTGE et liste des choses à faire"),
    "ptge": (49, "🗺️ Diagnostic territorial – fiche du PTGE", "fiche du PTGE, étapes, livrables"),
    "territoire": (50, "Territoire", "sous-bassins, communes, masses d'eau, points nodaux"),
    "volumes": (51, "💧 Ressource et volumes", "volumes prélevés, consommés, restitués, prélevables, avec leur source"),
    "bilans": (63, "Bilans hydrologiques", "bilans aux points nodaux"),
    "economie": (52, "🌾 Agriculture", "exploitations types, assolements, filières, infrastructures"),
    "hypotheses": (53, "🧩 Construction des scénarios – hypothèses et leviers locaux", "hypothèses locales et valeurs des leviers"),
    "annuaire": (73, "📇 Annuaire des organismes", "organismes du territoire et financeurs"),
    "scenarios": (54, "📈 Scénarios, résultats et comparaison", "scénarios enregistrés et comparaison de leurs résultats"),
    "seances": (55, "🤝 Concertation – séances, propositions, décisions", "séances, propositions, engagements, décisions des instances"),
    "programme": (64, "✅ Programme d'actions et suivi", "actions, plans de financement, indicateurs de suivi"),
    "prospective": (78, "🎯 Prospective et objectifs", "enjeux, objectifs, réponses au questionnaire, trajectoires"),
    "amc": (79, "⚖️ Analyse multicritère (AMC)", "indicateurs, notes des actions et pondérations"),
    "references": (76, "📚 Références nationales et ressources", "sources, leviers, hypothèses et références nationales"),
}
_PAGE_ECRAN = {"diagnostic:ressource": "bilans", "diagnostic:usages": "volumes", "diagnostic:territoire": "territoire",
               "diagnostic": "ptge", "accueil": "accueil", "phase:0": "annuaire", "phase:1": "economie", "phase:2": "hypotheses",
               "phase:3": "prospective", "phase:4": "scenarios", "phase:5": "amc", "phase:6": "seances", "phase:7": "hypotheses",
               "examen_scenario": "scenarios", "construire_scenario": "scenarios", "scenarios": "scenarios", "leviers": "hypotheses",
               "seance": "seances", "registre": "seances", "preparer": "seances", "animation": "seances", "atelier_gestion": "seances",
               "donnees": "volumes", "expertise": "volumes", "repartition": "hypotheses", "outils": "references",
               "outils_rubrique": "references", "outils_annuaire": "annuaire"}


def page_grist(cle: str):
    """{titre, quoi, url} de la page Grist ``cle`` ; url None si le document n'est pas configuré (poste de développement)."""
    if cle not in PAGES_GRIST:
        return None
    num, titre, quoi = PAGES_GRIST[cle]
    doc = os.environ.get("GRIST_REF_DOC_ID")
    serveur = (os.environ.get("GRIST_SERVEUR") or "https://grist.numerique.gouv.fr").rstrip("/")
    return {"titre": titre, "quoi": quoi, "url": f"{serveur}/doc/{doc}/p/{num}" if doc else None}


def page_grist_ecran(page, onglet=None, phase_num=None):
    if page == "phase" and phase_num is not None:
        cle = _PAGE_ECRAN.get(f"phase:{phase_num}")
    else:
        cle = _PAGE_ECRAN.get(f"{page}:{onglet}") or _PAGE_ECRAN.get(page or "")
    return page_grist(cle) if cle else None


def lien_grist():
    """PTGE ouvert depuis le référentiel national : {code, ptge_id, droits} (droits relus pour la personne identifiée)."""
    lien = session.get("grist")
    return dict(lien, droits=droits_courants()) if lien else None


# ---------------------------------------------------------------------------------------------
# Accès par PTGE (28/12/2026) : un mot de passe commun par PTGE pour consulter (PTGE.Mot_de_passe_acces, défini par le SGPE
# dans Grist) ; une identification personnelle (e-mail + mot de passe) pour enregistrer, avec les droits de Droits_PTGE.
# Sans référentiel Grist configuré (poste de développement), l'accès reste libre et MOT_DE_PASSE protège l'écriture.
# ---------------------------------------------------------------------------------------------
_MDP_PTGE: dict = {}            # code national -> (heure de lecture, mot de passe) : relu dans Grist toutes les 2 minutes
_ECHECS_ACCES: dict = {}        # (code, adresse IP) -> (nombre d'échecs, heure du premier)
OUVERT_SANS_ACCES = {"static", "robots", "acces_ptge", "identification", "deconnexion_referentiel", "deconnexion", "connexion",
                     "ouvrir_ptge", "quitter_ptge", "presentation", "outils", "outils_rubrique", "outils_annuaire"}   # pages sans données d'un PTGE


def code_courant():
    """Code national du PTGE consulté : celui ouvert depuis Grist, sinon celui du catalogue (territoires de démonstration)."""
    lien = session.get("grist")
    if lien:
        return lien["code"]
    did = D().get("id") if "data" in g else None
    pid = session.get("ptge")
    for p in ptges():
        if (pid and p["id"] == pid) or (not pid and p.get("donnees") == did):
            return p.get("code") or None
    return None


def mdp_ptge(code: str) -> str:
    """Mot de passe d'accès du PTGE, relu dans Grist au plus toutes les 10 min (un changement par le SGPE s'applique dans ce
    délai). Si Grist ne répond pas, le dernier mot de passe connu reste utilisé ; jamais connu : l'accès reste fermé (erreur)."""
    t, v = _MDP_PTGE.get(code, (0, None))
    if v is not None and (time.time() - t <= 600 or not grist_actif()):
        return v
    try:
        v = GC.mot_de_passe_acces(referentiel_grist(), code)
    except (ErreurGrist, OSError) as x:
        signaler_panne_grist(x)
        if v is not None:
            return v
        raise ErreurGrist(str(x)) from None
    _MDP_PTGE[code] = (time.time(), v)
    return v


def _jeton_acces(code: str, mdp: str) -> str:
    """Trace de l'accès gardée dans la session (signée, non chiffrée) : jamais le mot de passe ni son empreinte simple.
    Elle change quand le SGPE change le mot de passe, ce qui ferme les accès ouverts avec l'ancien."""
    cle = app.secret_key if isinstance(app.secret_key, bytes) else str(app.secret_key).encode()
    return hmac.new(cle, f"{code}\x00{mdp}".encode(), "sha256").hexdigest()[:24]


def droits_courants() -> dict:
    """Droits de la personne identifiée sur le PTGE consulté (Droits_PTGE ; tout pour le SGPE), gardés en session."""
    aucun = {"lire": False, "modifier": False, "valider": False, "admin": False}
    u, code = session.get("utilisateur"), code_courant()
    if not u or not code or referentiel_grist() is None:
        return aucun
    cache = session.setdefault("droits", {})
    if code not in cache:
        try:
            cl = referentiel_grist()
            uu = GC.utilisateur(cl, u["email"])
            cache[code] = GC.droits(cl, uu, GC.fiche(cl, code)["id"]) if uu else aucun
        except (ErreurGrist, LookupError):
            return aucun
        session.modified = True
    return cache[code]


def acces_ok(code) -> bool:
    if referentiel_grist() is None:
        return True
    if session.get("utilisateur") and droits_courants().get("lire"):
        return True
    if not code:
        return False
    jeton = (session.get("acces") or {}).get(code)
    if not jeton:
        return False
    mdp = mdp_ptge(code)
    return bool(mdp) and hmac.compare_digest(jeton, _jeton_acces(code, mdp))


def charger_ptge_grist(code: str) -> dict:
    cl = referentiel_grist()
    data = GC.preremplir(GC.charger(cl, code))
    _GRIST_PTGE[code] = data
    return data


FORMULAIRES_DEF = [("territoire", "Description du territoire", "surface, masses d'eau, point nodal, structure porteuse"),
                   ("volumes", "Volumes d'eau", "prélevable, autorisé, prélevé… en m³, avec sa source"),
                   ("agricoles", "Données agricoles", "exploitations types : SAU, irrigation, matériel, efficience"),
                   ("economie", "Références économiques", "produit, charges, EBE, revenu par type"),
                   ("infrastructures", "Infrastructures", "retenues, réseaux collectifs, coûts"),
                   ("livrables", "Dépôt d'un livrable", "études, comptes rendus, arrêtés"),
                   ("actions", "Action du programme", "intitulé, maître d'ouvrage, coûts, source (statut « à vérifier »)")]


def formulaires() -> list:
    """Liens de partage des formulaires Grist, lus dans la variable GRIST_FORMULAIRES (JSON {clé: adresse}) : jamais dans
    le dépôt public, pour ne pas les exposer à des envois indésirables. Seules les adresses https sont retenues."""
    try:
        liens = json.loads(os.environ.get("GRIST_FORMULAIRES") or "{}")
    except ValueError:
        return []
    return [{"cle": k, "titre": t, "objet": o, "url": liens[k]} for k, t, o in FORMULAIRES_DEF
            if isinstance(liens.get(k), str) and liens[k].startswith("https://")]


def lien_formulaire(cle: str) -> str:
    """Lien de partage d'un formulaire Grist (clé de GRIST_FORMULAIRES, par ex. « prospective ») ; vide s'il n'est pas défini."""
    try:
        v = json.loads(os.environ.get("GRIST_FORMULAIRES") or "{}").get(cle)
    except (ValueError, AttributeError):
        return ""
    return v if isinstance(v, str) and v.startswith("https://") else ""


def auteur() -> str:
    u = session.get("utilisateur") or {}
    return u.get("nom") or u.get("email") or "utilisateur"


def ptges():
    """PTGE proposés dans le sélecteur : le catalogue, chaque entrée marquée calculable ou non."""
    cat = R.catalogue() or [{"id": t, "nom": t, "donnees": t} for t in S.TERRITOIRES]
    return [dict(p, calculable=p.get("donnees") in S.TERRITOIRES) for p in cat]


@app.before_request
def choisir_ptge():
    """Le PTGE consulté est choisi dans l'en-tête (?ptge=…) et gardé dans la session ; défaut : TERRITEAU_TERRITOIRE."""
    if request.endpoint in ("static", "robots"):
        return
    demande = request.args.get("ptge")
    cat = {p["id"]: p for p in ptges()}
    if demande in cat and cat[demande]["calculable"]:
        session["ptge"] = demande
        session.pop("grist", None)          # retour au sélecteur : on quitte le PTGE ouvert depuis Grist
    brut = None
    lien = lien_grist()
    if lien:
        brut = _GRIST_PTGE.get(lien["code"])
        if brut is None:                    # redémarrage du serveur : on relit Grist
            try:
                brut = charger_ptge_grist(lien["code"])
            except (ErreurGrist, LookupError) as x:
                session.pop("grist", None)
                g.alerte_grist = f"Le référentiel Grist est momentanément inaccessible ({x}) : données locales affichées."
    if brut is None:
        pid = session.get("ptge")
        pid = cat[pid]["donnees"] if pid in cat and cat[pid]["calculable"] else S.territoire_actif()
        brut = donnees_brutes(pid)
    g.e = GC.aligner(E.charger(brut), brut)
    g.data = R.donnees_effectives(brut, g.e)
    g.ref = R.construire(g.data, g.e)


def D() -> dict:
    return g.data


def connecte() -> bool:
    """Droit d'enregistrer. Référentiel configuré : identification personnelle et droit de modification sur le PTGE consulté
    (démonstrations comprises). Sinon (poste de développement) : MOT_DE_PASSE, s'il est défini."""
    if referentiel_grist() is not None:
        return bool(session.get("utilisateur")) and bool(droits_courants().get("modifier"))
    return not MOT_DE_PASSE or session.get("connecte") is True


# Refonte lot 4 (28/12/2026) : l'espace Animation sort de la navigation. Ses pages redirigent vers la partie 3 « Scénarios »,
# où l'on enregistre un scénario construit avec les acteurs (case « construit en séance ») ; les décisions se consignent dans
# Grist (table Decisions, liée au scénario). Le code et les registres sont conservés (aucune donnée supprimée).
PAGES_ANIMATION = {"animation", "atelier_gestion", "preparer", "animer", "compte_rendu", "seance", "repartition", "registre",
                   "synthese", "construire_scenario"}


@app.before_request
def exiger_acces_ptge():
    """Chaque PTGE, démonstrations comprises, ne s'ouvre qu'avec son mot de passe d'accès (ou une identification avec droit de lecture)."""
    if request.endpoint in OUVERT_SANS_ACCES or request.endpoint is None:
        return
    try:
        if acces_ok(code_courant()):
            return
    except ErreurGrist:
        return render_template("base.html", page="", espace="", erreur="Le référentiel est momentanément inaccessible. Réessayez dans un instant."), 503
    if request.path.startswith("/api/"):
        return jsonify({"erreur": "mot de passe d'accès au PTGE requis"}), 401
    return redirect(url_for("acces_ptge", suite=request.full_path.rstrip("?")))


@app.route("/acces", methods=["GET", "POST"])
def acces_ptge():
    """Saisie du mot de passe commun d'un PTGE. ?code= : PTGE demandé depuis Grist (/ptge/<code>), sinon le PTGE consulté."""
    suite = _suite_sure(request.values.get("suite") or url_for("accueil"))
    code = request.values.get("code") or code_courant()
    if code and not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", code):
        abort(404)
    cl = referentiel_grist()
    if cl is None:
        return redirect(suite)
    nom, erreur = code or "", ""
    try:
        if code:
            nom = GC.fiche(cl, code).get("Nom") or code
    except LookupError:
        abort(404)
    except ErreurGrist:
        return render_template("base.html", page="", espace="", erreur="Le référentiel est momentanément inaccessible. Réessayez dans un instant."), 503
    if request.method == "POST" and code:
        cle = (code, request.remote_addr)
        n, t0 = _ECHECS_ACCES.get(cle, (0, time.time()))
        if time.time() - t0 >= DUREE_BLOCAGE:
            n, t0 = 0, time.time()
        if n >= MAX_ECHECS:
            erreur = "Trop d'essais : réessayez dans quelques minutes."
        else:
            _MDP_PTGE.pop(code, None)            # relire le mot de passe tout juste défini dans Grist
            mdp = mdp_ptge(code)
            if mdp and hmac.compare_digest(request.form.get("mot_de_passe", "").strip(), mdp):
                _ECHECS_ACCES.pop(cle, None)
                session.setdefault("acces", {})[code] = _jeton_acces(code, mdp)
                session.modified = True
                return redirect(suite)
            _ECHECS_ACCES[cle] = (n + 1, t0)
            erreur = ("Ce PTGE n'a pas encore de mot de passe d'accès : demandez-le au SGPE, ou identifiez-vous si vous avez un compte."
                      if not mdp else "Mot de passe incorrect.")
    return render_template("acces.html", page="", espace="", suite=suite, code=code, nom_ptge=nom, erreur_connexion=erreur)


@app.before_request
def rediriger_animation():
    if request.method == "GET" and request.endpoint in PAGES_ANIMATION:
        if request.endpoint == "construire_scenario":
            return redirect(url_for("scenarios", edit=request.args.get("ouvert")) if request.args.get("ouvert") else url_for("scenarios"))
        return redirect(url_for("phase", n=3) + "#t-scen")


@app.before_request
def proteger_ecriture():
    if request.method == "POST" and request.endpoint not in LECTURE_LIBRE and not connecte():
        if request.path.startswith("/api/"):
            return jsonify({"erreur": "connexion requise"}), 401
        if referentiel_grist() is not None:
            if not session.get("utilisateur"):
                return redirect(url_for("identification", suite=_suite_sure(urlparse(request.referrer or "").path or url_for("accueil"))))
            return render_template("base.html", page="", espace="", erreur="Vous consultez ce PTGE en lecture seule : "
                                   "vos droits dans le référentiel ne permettent pas de le modifier."), 403
        return redirect(url_for("connexion", suite=request.referrer or url_for("accueil")))


# =============================================================================================
# Ouverture d'un PTGE depuis sa fiche Grist (« Ouvrir dans TERRITEAU »)
# =============================================================================================
def _suite_sure(suite: str) -> str:
    return suite if suite.startswith("/") and not suite.startswith("//") else url_for("accueil")


@app.route("/identification", methods=["GET", "POST"])
def identification():
    """Identification des personnes habilitées dans le référentiel : e-mail + code personnel (remis par le SGPE)."""
    suite = _suite_sure(request.values.get("suite") or url_for("accueil"))
    cl = referentiel_grist()
    if cl is None:
        return render_template("base.html", page="", espace="", erreur="Le référentiel national n'est pas configuré sur ce serveur."), 503
    erreur = ""
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        n, t0 = _ECHECS.get(email, (0, time.time()))
        if n >= MAX_ECHECS and time.time() - t0 < DUREE_BLOCAGE:
            erreur = "Trop d'essais : réessayez dans quelques minutes."
        else:
            try:
                u = GC.identifier(cl, email, request.form.get("code", ""))
                _ECHECS.pop(email, None)
                garder = {k: session[k] for k in ("acces", "ptge", "grist") if k in session}
                session.clear()
                session.update(garder)
                session["utilisateur"] = {"id": u["id"], "email": email, "nom": u.get("Nom") or email, "role": u.get("Role_global")}
                return redirect(suite)
            except GC.Refus as x:
                _ECHECS[email] = (n + 1 if time.time() - t0 < DUREE_BLOCAGE else 1, t0 if time.time() - t0 < DUREE_BLOCAGE else time.time())
                erreur = str(x)
            except ErreurGrist:
                erreur = "Le référentiel est momentanément inaccessible. Réessayez dans un instant."
    return render_template("identification.html", page="", espace="", suite=suite, erreur_connexion=erreur)


@app.route("/ptge/<code>")
def ouvrir_ptge(code):
    """Le code national est un identifiant, jamais une preuve d'autorisation : les droits sont relus dans Grist."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,40}", code):
        abort(404)
    cl = referentiel_grist()
    if cl is None:
        return render_template("base.html", page="", espace="", erreur="Le référentiel national n'est pas configuré sur ce serveur."), 503
    try:
        p = GC.fiche(cl, code)
        precedent = session.get("grist")
        session["grist"] = {"code": code, "ptge_id": p["id"]}      # le PTGE demandé devient le PTGE consulté…
        if not acces_ok(code):                                       # … s'il est ouvert par son mot de passe ou des droits
            if precedent:
                session["grist"] = precedent
            else:
                session.pop("grist", None)
            return redirect(url_for("acces_ptge", code=code, suite=request.full_path.rstrip("?")))
        data = charger_ptge_grist(code)
    except LookupError:
        abort(404)
    except ErreurGrist:
        return render_template("base.html", page="", espace="", erreur="Le référentiel est momentanément inaccessible. Réessayez dans un instant."), 503
    session.pop("ptge", None)
    GC.tracer_ouverture(cl, p["id"], auteur(), len(data["_grist"]["manques"]))
    scen = request.args.get("scenario")
    if scen and any(s["id"] == scen for s in data["scenarios"]):
        return redirect(url_for("scenarios", edit=scen))
    return redirect(url_for("donnees") if data["_grist"]["manques"] else url_for("accueil"))


@app.route("/ptge/quitter")
def quitter_ptge():
    session.pop("grist", None)
    return redirect(url_for("accueil"))


@app.route("/deconnexion-referentiel")
def deconnexion_referentiel():
    """Fin de l'identification personnelle : l'accès aux PTGE ouverts par leur mot de passe commun est conservé."""
    session.pop("utilisateur", None)
    session.pop("droits", None)
    return redirect(url_for("accueil"))


@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    suite = request.values.get("suite") or url_for("accueil")
    if not suite.startswith("/") or suite.startswith("//"):
        suite = url_for("accueil")
    erreur = ""
    if request.method == "POST":
        if MOT_DE_PASSE and hmac.compare_digest(request.form.get("mot_de_passe", ""), MOT_DE_PASSE):
            session["connecte"] = True
            return redirect(suite)
        erreur = "Mot de passe incorrect."
    return render_template("connexion.html", page="", espace="", suite=suite, erreur_connexion=erreur)


@app.route("/deconnexion")
def deconnexion():
    session.pop("connecte", None)
    return redirect(url_for("accueil"))

COULEURS = {"S0": "#666666", "S1": "#000091", "S2": "#18753C", "S3": "#C3992A", "VAR": "#CE614A"}
PALETTE = ["#000091", "#18753C", "#C3992A", "#CE614A", "#6A6AF4", "#009081", "#A558A0", "#7F7F7F"]


def etat():
    return GC.aligner(E.charger(D()), D())


def couleur(sid, i=0):
    return COULEURS.get(sid, PALETTE[i % len(PALETTE)])


# filtres des graphiques : couleur d'un scénario d'après son numéro ; euros → M€ arrondis
app.jinja_env.filters["couleur_sid"] = lambda sid: couleur(sid, int(sid[1:]) if str(sid)[1:].isdigit() else 0)
app.jinja_env.filters["mega"] = lambda v: round(v / 1e6, 2) if isinstance(v, (int, float)) else None


# ---------------------------------------------------------------------------------------------
# Filtres d'affichage
# ---------------------------------------------------------------------------------------------
def nombre(v, dec=0, signe=False):
    if v is None:
        return "–"
    try:
        s = f"{v:+,.{dec}f}" if signe else f"{v:,.{dec}f}"
    except (TypeError, ValueError):
        return str(v)
    return s.replace(",", " ").replace(".", ",").replace("-", "−")


app.jinja_env.filters["n"] = nombre
app.jinja_env.filters["mill"] = lambda v, d=2, s=False: nombre(None if v is None else v / 1e6, d, s)
app.jinja_env.filters["pct"] = lambda v, d=0, s=False: (nombre(v * 100, d, s) + " %") if v is not None else "–"
app.jinja_env.filters["fleche"] = lambda v: "" if v is None or abs(v) < 1e-9 else ("▲ " if v > 0 else "▼ ")
app.jinja_env.filters["tojs"] = lambda v: json.dumps(v, ensure_ascii=False)


def date_grist(v):
    """Date d'une cellule Grist (secondes depuis 1970) ou texte ISO -> « novembre 2020 » ou date lisible."""
    import datetime as _dt
    if isinstance(v, (int, float)):
        d = _dt.datetime.utcfromtimestamp(v)
        return f"{accueil_mod.MOIS[d.month - 1]} {d.year}"
    return accueil_mod.date_fr(v) if isinstance(v, str) and v.count("-") == 2 else (v or "")


app.jinja_env.filters["date_grist"] = date_grist


def reference_apa(l) -> str:
    """Référence bibliographique d'un livrable au format APA (7e éd.) : Auteur. (Année, mois). *Titre*. Commanditaire.
    L'auteur « X pour Y » donne l'auteur X et le commanditaire Y. Renvoie du HTML (titre en italique)."""
    from markupsafe import Markup, escape
    aut = (l.get("auteur") or "").strip()
    auteur, _, comm = aut.partition(" pour ")
    d = l.get("date")
    if isinstance(d, (int, float)):
        import datetime as _dt
        d = _dt.datetime.utcfromtimestamp(d).strftime("%Y-%m")
    d = str(d or "")
    annee = d[:4] if d[:4].isdigit() else "s.d."
    mois = accueil_mod.MOIS[int(d[5:7]) - 1] if len(d) >= 7 and d[5:7].isdigit() else ""
    date = f"{annee}, {mois}" if mois else annee
    ref = f"{escape(auteur or 'Auteur inconnu')}. ({date}). <em>{escape(l.get('titre') or '')}</em> [Rapport]."
    if comm:
        ref += f" {escape(comm[0].upper() + comm[1:])}."
    return Markup(ref)


app.jinja_env.filters["apa"] = reference_apa


def catalogue_actions() -> list:
    """Actions du programme adopté rangées par axe, pour le catalogue et les formulaires de scénario."""
    prog = P.programme_du_territoire(D())
    if not prog:
        return []
    axes = {}
    brut = {}
    try:
        import json as _j
        f = os.path.join(S.DONNEES, "programmes", D().get("programme_fichier") or "")
        brut = {a["Code"]: a for a in _j.load(open(f, encoding="utf-8"))["actions"]} if os.path.isfile(f) else {}
    except Exception:   # noqa: BLE001
        brut = {}
    for a in prog["actions"]:
        b = brut.get(a["code"], {})
        x = dict(a, axe=b.get("Axe") or "Autres actions", sous_axe=b.get("Sous_axe", ""), financements=b.get("financements", []))
        axes.setdefault(x["axe"], []).append(x)
    return [(k, v) for k, v in axes.items()]


# Paramètres des leviers en clair : libellé, unité, format (part = affichée en %)
PARAMS_LEVIER = {
    "reduction_v95": ("Baisse du besoin en eau des cultures", "%", "part"),
    "efficience_cible": ("Efficience du matériel visée", "%", "part"),
    "baisse_ymax": ("Baisse du rendement maximal", "%", "part"),
    "hausse_y0": ("Hausse du rendement sans irrigation", "%", "part"),
    "capex_expl": ("Investissement par exploitation", "€", 0),
    "capex_ha": ("Investissement par hectare équipé", "€/ha", 0),
    "capex_m3": ("Investissement par m³ stocké", "€/m³", 2),
    "capex_total": ("Investissement total", "€", 0),
    "om_ha": ("Fonctionnement et entretien par hectare", "€/ha/an", 0),
    "om_m3": ("Fonctionnement par m³", "€/m³", 2),
    "om_an": ("Fonctionnement annuel", "€/an", 0),
    "duree": ("Durée de vie", "ans", 0),
    "adoption": ("Part des exploitations concernées qui adoptent", "%", "part"),
    "aide": ("Taux d'aide publique", "%", "part"),
    "deploiement": ("Durée du déploiement", "ans", 0),
    "volume_mm3": ("Volume", "Mm³", 1),
    "tarif_m3": ("Tarif payé par l'irrigant", "€/m³", 2),
    "substitution": ("Part du volume en substitution de prélèvements", "%", "part"),
    "surcout_m3": ("Surcoût de l'eau", "€/m³", 2),
    "debouche_garanti": ("Débouché garanti", "", "oui"),
    "gel_surfaces": ("Surfaces irriguées gelées", "", "oui"),
    "materiel_cible": ("Matériel visé", "", "texte"),
    "types_raccordes": ("Types d'exploitation raccordés", "", "liste"),
}


def param_levier(k, v):
    """(libellé, valeur formatée avec son unité) d'un paramètre de levier."""
    lib, unite, fmt = PARAMS_LEVIER.get(k, (k.replace("_", " ").capitalize(), "", 2))
    if fmt == "part":
        txt = nombre(v * 100, 0) + " %" if isinstance(v, (int, float)) else str(v)
    elif fmt == "oui":
        txt = "oui" if v else "non"
    elif fmt == "liste":
        txt = ", ".join(v) if isinstance(v, (list, tuple)) else str(v)
    elif fmt == "texte" or not isinstance(v, (int, float)):
        txt = str(v)
    else:
        txt = nombre(v, fmt) + (" " + unite if unite else "")
    return lib, txt


app.jinja_env.filters["param_levier"] = lambda v, k: param_levier(k, v)
app.jinja_env.globals["param_levier"] = param_levier


def libelle_levier(lid):
    """Libellé d'un levier du moteur à partir de son code (fuites_aep -> « Réduction des fuites… »)."""
    try:
        return next((l["libelle"] for l in D()["leviers"] if l["id"] == lid), lid)
    except Exception:
        return lid


app.jinja_env.globals["libelle_levier"] = libelle_levier

# Refonte lot 4 (28/12/2026) : les textes de sources et de méthode viennent des jeux de données et gardent des références
# techniques (scripts, noms de tables, codes). Elles sont réécrites à l'affichage, hors champs de saisie, sans toucher aux données.
_TECH = [
    (re.compile(r"Repris du (?:gabarit|démonstrateur) \(valeur générique\) ?: ?à valider pour "), "Valeur générique, à valider pour "),
    (re.compile(r"[;,]?\s*voir docs/[\w./-]+"), ""),
    (re.compile(r"\s*\((?:outils|docs)/[\w./-]+\)"), ""),
    (re.compile(r"\s*:?\s*(?<![/\w\"'=])(?:outils|docs)/[\w./-]+"), ""),     # jamais une adresse de lien (/outils/…)
    (re.compile(r"(?:référentiel|méthode) app_cout_irrigation_v3"), "référentiel national des coûts de l'irrigation"),
    (re.compile(r"app_cout_irrigation_v3"), "référentiel national des coûts de l'irrigation"),
    (re.compile(r"table Grist Referentiel_irrigation"), "référentiel des coûts de l'irrigation, dans Grist"),
    (re.compile(r"\(table Referentiel_irrigation\)"), "(référentiel des coûts de l'irrigation)"),
    (re.compile(r"\s*\(Hypotheses_ref\)"), ""),
    (re.compile(r"sa:\w+,?\s*"), ""),
    (re.compile(r"\s*\(\s*\)"), ""),
    (re.compile(r" \((?:[a-z]+_)+[a-z0-9]+\)"), ""),
    (re.compile(r"« ((?:[a-z]+_)+[a-z0-9]+) »"), lambda x: "« " + x.group(1).replace("_", " ") + " »"),
]
_HORS_TEXTE = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>|<textarea\b.*?</textarea>|<input\b[^>]*>|<select\b.*?</select>)", re.S | re.I)


def nettoyer_mentions(html: str) -> str:
    morceaux = _HORS_TEXTE.split(html)
    for i in range(0, len(morceaux), 2):
        t = morceaux[i]
        for rx, r in _TECH:
            t = rx.sub(r, t)
        morceaux[i] = t
    return "".join(morceaux)


@app.after_request
def mentions_lisibles(rep):
    if rep.mimetype == "text/html" and not rep.direct_passthrough:
        rep.set_data(nettoyer_mentions(rep.get_data(as_text=True)))
    return rep
from moteur.acb import CAS as _CAS_INRAE  # noqa: E402
app.jinja_env.globals["CAS_INRAE"] = _CAS_INRAE
IRRIGATION = os.path.normpath(os.path.join(ICI, ".."))


_LIVRABLES_GRIST: dict = {}     # code PTGE -> (heure, livrables lus dans Grist)


def _code_ptge() -> str:
    """Code national du PTGE affiché : ouvert depuis Grist, sinon celui du catalogue pour le jeu de données courant."""
    if D().get("_grist"):
        return D()["_grist"].get("code") or ""
    pid = D().get("id")
    return next((p.get("code") or "" for p in R.catalogue() if p.get("donnees") == pid), "")


def livrables_courants() -> list:
    """Livrables du PTGE : Grist fait foi (lu à chaque consultation, cache 5 min), sinon la copie locale du jeu de données.
    Avant le 09/12/2026, la copie locale était seule lue hors ouverture depuis Grist : un lien ou un fichier ajouté dans Grist
    n'apparaissait donc pas (bouton « Télécharger l'analyse » en erreur sur le serveur, où la copie locale n'existe pas)."""
    locaux = D().get("livrables") or []
    code = _code_ptge()
    if not code:
        return locaux
    h, lv = _LIVRABLES_GRIST.get(code, (0, None))
    if (lv is None or time.time() - h > CACHE_GRIST_S) and grist_actif():
        try:
            cl = Grist()
            pid = _id_ptge_grist(cl, code)
            lv = []
            if pid:
                for r in cl.lire("Livrables", {"PTGE": [pid]}):
                    pj = r.get("Fichier") or []
                    pj = [x for x in pj if isinstance(x, int)] if isinstance(pj, list) else []
                    lv.append({"id": f"g{r['id']}", "type": r.get("Type") or "", "titre": r.get("Titre") or "", "date": r.get("Date"),
                               "auteur": r.get("Auteur_ou_bureau_etudes") or "", "url": r.get("URL") or "",
                               "pieces": pj, "fichier": bool(pj), "statut": r.get("Statut") or ""})
            _LIVRABLES_GRIST[code] = (time.time(), lv)
        except (ErreurGrist, LookupError, OSError) as x:
            signaler_panne_grist(x)
            lv = _LIVRABLES_GRIST.get(code, (0, None))[1]
    if not lv:
        return locaux
    # une analyse économique locale sans équivalent dans Grist reste proposée
    types_g = {x["type"] for x in lv}
    return lv + [x for x in locaux if x.get("type") not in types_g]


_LIGNES_GRIST: dict = {}   # (table, code PTGE) -> (heure, lignes)


# Économie d'appels à l'API Grist (29/12/2026) : lectures gardées CACHE_GRIST_S secondes (30 min par défaut ; les écritures de
# l'application vident le cache de la table concernée), identifiant Grist du PTGE retenu, et pause de PAUSE_PANNE_S secondes
# sans aucun appel quand Grist ne répond pas ou refuse pour quota (les pages utilisent alors les données locales).
CACHE_GRIST_S = int(os.environ.get("GRIST_CACHE_S") or 1800)
PAUSE_PANNE_S = 300
_PANNE_GRIST = {"jusqua": 0.0, "motif": ""}
_ID_PTGE: dict = {}


def grist_actif() -> bool:
    return Grist.disponible() and time.time() >= _PANNE_GRIST["jusqua"]


def signaler_panne_grist(x: Exception) -> None:
    if isinstance(x, (GristIndisponible, OSError)):
        _PANNE_GRIST.update(jusqua=time.time() + PAUSE_PANNE_S, motif=str(x)[:200])


def _id_ptge_grist(cl, code: str):
    if code not in _ID_PTGE:
        p = cl.lire("PTGE", {"Code": [code]})
        if not p:
            return None
        _ID_PTGE[code] = p[0]["id"]
    return _ID_PTGE[code]


def lignes_grist_ptge(table: str):
    """Lignes d'une table territoriale Grist pour le PTGE courant (cache CACHE_GRIST_S) ; None si Grist n'a jamais répondu."""
    code = _code_ptge()
    h, rows = _LIGNES_GRIST.get((table, code), (0, None)) if code else (0, None)
    if rows is not None and time.time() - h <= CACHE_GRIST_S:
        return rows
    if not (code and grist_actif()):
        return rows                      # Grist en pause : dernière lecture connue (ou None)
    try:
        cl = Grist()
        pid = _id_ptge_grist(cl, code)
        rows = cl.lire(table, {"PTGE": [pid]}) if pid else []
    except (ErreurGrist, LookupError, OSError, KeyError) as x:
        signaler_panne_grist(x)
        return rows
    _LIGNES_GRIST[(table, code)] = (time.time(), rows)
    return rows


TABLES_SANS_META = {"Acteurs_locaux"}   # tables sans colonnes Auteur / Version / Date_collecte


def ecrire_grist_ptge(table: str, ajout: dict = None, retirer: int = None) -> bool:
    """Ajoute une ligne (rattachée au PTGE courant, « à vérifier ») ou passe une ligne en « obsolète » (jamais supprimée).
    Renvoie False si Grist n'est pas joignable : l'appelant enregistre alors dans l'état local."""
    code = _code_ptge()
    if not (code and grist_actif()):
        return False
    try:
        cl = Grist()
        if ajout is not None:
            pid = _id_ptge_grist(cl, code)
            if not pid:
                return False
            meta = {} if table in TABLES_SANS_META else {"Auteur": "TERRITEAU (animateur)", "Version": 1,
                                                          "Date_collecte": time.strftime("%Y-%m-%d")}
            cl.ajouter(table, [dict(ajout, PTGE=pid, Statut_validation="à vérifier", **meta)])
        if retirer is not None:
            cl.modifier(table, [{"id": retirer, "Statut_validation": "obsolète"}])
    except (ErreurGrist, LookupError, OSError, KeyError) as x:
        signaler_panne_grist(x)
        return False
    _LIGNES_GRIST.pop((table, code), None)
    return True


GI.LECTEUR_GRIST = lignes_grist_ptge


def grist_ptge(table: str, ajout: dict = None, modifier: tuple = None):
    """Écriture d'une ligne territoriale (29/12/2026) : ajout (rattaché au PTGE courant, « à vérifier ») ou modification
    (id, champs) d'une ligne de ce PTGE. None : PTGE non relié ou Grist injoignable (l'appelant enregistre en local) ;
    False : Grist a refusé (règle d'accès, ligne validée…), rien n'est enregistré ailleurs ; True : enregistré."""
    from referentiel_grist import schema as SCH
    code = _code_ptge()
    if not (code and grist_actif()):
        return None
    try:
        cl = Grist()
        pid = _id_ptge_grist(cl, code)
        if not pid:
            return None
        cols = {c.id for c in SCH.TABLES[table].cols} if table in SCH.TABLES else set()
        meta = {k: v for k, v in (("Auteur", "TERRITEAU (animateur)"), ("Date_maj", time.time())) if k in cols}
        if ajout is not None:
            cl.ajouter(table, [dict(ajout, PTGE=pid, Statut_validation="à vérifier", **meta)])
        if modifier is not None:
            ident, champs = modifier
            r = cl.lire(table, {"id": [ident]})
            if not r or r[0].get("PTGE") != pid:
                return False
            cl.modifier(table, [dict(champs, id=ident, **meta)])
    except GristIndisponible as x:
        signaler_panne_grist(x)
        return None
    except ErreurGrist:
        return False
    except (LookupError, OSError, KeyError) as x:
        signaler_panne_grist(x)
        return None
    _LIGNES_GRIST.pop((table, code), None)
    return True


def reporter_registres_grist(e: dict, entree: dict) -> None:
    """D2 (28/12/2026) : séances, propositions, contestations et journal de l'Animation écrits dans le référentiel Grist
    (tables Seances, Propositions, Contestations, Journal), pour le PTGE courant. Sans code PTGE (gabarit fictif) ou
    sans Grist : rien. Les erreurs sont mémorisées dans REPORT_GRIST, l'enregistrement local n'est jamais bloqué."""
    from moteur import registres_grist as RG
    code = _code_ptge()
    if not (code and grist_actif()):
        return
    try:
        cl = Grist()
        pid = _id_ptge_grist(cl, code)
        if pid:
            REPORT_GRIST.update(RG.synchroniser(cl, pid, e, entree), erreur="")
    except (ErreurGrist, LookupError, OSError, KeyError, ValueError) as x:
        signaler_panne_grist(x)
        REPORT_GRIST["erreur"] = str(x)[:200]


REPORT_GRIST: dict = {}
E.APRES_ENREGISTRER = reporter_registres_grist
_CATALOGUE_GRIST: dict = {}


def catalogue_national():
    """Types d'actions du catalogue national (table Grist Catalogue_actions, cache 5 min ; copie locale hors connexion)
    et rattachement des fiches-actions du programme local (Programme_actions.Type_catalogue, sinon copie locale)."""
    from moteur import catalogue_national as CN
    types, ratt = CN.TYPES, (CN.RATTACHEMENT if _code_ptge() == "PTGE05009" else {})
    if not Grist.disponible():
        return types, ratt
    h, x = _CATALOGUE_GRIST.get("t", (0, None))
    if (x is None or time.time() - h > CACHE_GRIST_S) and grist_actif():
        try:
            cl = Grist()
            lev = {r["id"]: r.get("Code") for r in cl.lire("Leviers")}
            x = [dict(r, Levier=lev.get(r.get("Levier"))) for r in cl.lire("Catalogue_actions")]
            _CATALOGUE_GRIST["t"] = (time.time(), x)
        except (ErreurGrist, LookupError, OSError, KeyError) as e_:
            signaler_panne_grist(e_)
            x = _CATALOGUE_GRIST.get("t", (0, None))[1]
    if x:
        types = x
        pa = lignes_grist_ptge("Programme_actions")
        if pa:
            code_type = {r["id"]: r.get("Code") for r in x}
            ratt = {r.get("Code"): code_type.get(r.get("Type_catalogue")) for r in pa if r.get("Type_catalogue")}
    return types, ratt


@app.route("/livrable/<lid>/telecharger")
def telecharger_livrable(lid):
    """Fichier d'un livrable : lien public, sinon pièce jointe Grist relayée par le serveur (la clé ne quitte jamais le serveur),
    sinon copie locale (dossier Irrigation/ptge, hors dépôt)."""
    l = next((x for x in livrables_courants() if str(x.get("id")) == lid), None)
    if not l:
        abort(404)
    if l.get("url", "").startswith(("https://", "http://")):
        return redirect(l["url"])
    if l.get("pieces") and Grist.disponible():
        cl = Grist()
        try:
            piece = l["pieces"][0]
            meta = cl.requete("GET", cl.d(f"attachments/{piece}"))
            req = urllib.request.Request(f"{cl.serveur}/api/{cl.d(f'attachments/{piece}/download')}",
                                         headers={"Authorization": f"Bearer {cl.cle}"})
            with urllib.request.urlopen(req, timeout=120) as r:
                contenu = r.read()
            nom = meta.get("fileName") or f"{l.get('titre') or 'livrable'}.pdf"
            return send_file(io.BytesIO(contenu), as_attachment=True, download_name=nom)
        except (ErreurGrist, OSError):
            abort(502)
    rel = l.get("fichier_local") or ""
    chemin = os.path.normpath(os.path.join(IRRIGATION, rel))
    if not rel or not chemin.startswith(os.path.join(IRRIGATION, "ptge") + os.sep) or not os.path.isfile(chemin):
        abort(404)
    return send_file(chemin, as_attachment=True, download_name=os.path.basename(chemin))


@app.context_processor
def contexte_global():
    if "data" not in g:          # pages d'erreur rendues hors cycle normal
        choisir_ptge()
    e = etat()
    return {"MATERIELS_CIBLES": MATERIELS_CIBLES, "PARAMS_LEVIER": PARAMS_LEVIER, "ACTIONS_PROGRAMME": catalogue_actions(), "TYPES_IRRIGANTS": [t for t in D()["types"] if sum(float(v) for v in t["irrigue"].values()) > 0],
            "TERRITOIRE": D()["territoire"], "TERRITOIRE_ID": D().get("id", "gabarit"), "PROTEGE": bool(MOT_DE_PASSE) and not Grist.disponible(),
            "REF": g.ref, "PTGES": ptges(), "GRIST": E.grist_actif(), "VALIDATION": R.VALIDATION, "statut_norm": R.statut,
            "CONNECTE": connecte(), "STATUTS": textes.STATUTS, "CONFIANCE": textes.CONFIANCE,
            "ETATS_HYP": textes.ETATS_HYPOTHESE, "EXPL": textes.EXPLICATIONS, "STATUT_CALCUL": accueil_mod.statut_calcul(D()), "NATURES_DONNEES": accueil_mod.NATURES,
            "couleur": couleur, "ANNEES": service.ANNEES, "LIEN_GRIST": lien_grist(), "PAGE_GRIST": page_grist_ecran, "GRIST_PTGE": D().get("_grist"),
            "UTILISATEUR": session.get("utilisateur"), "ALERTE_GRIST": g.get("alerte_grist"), "GUIDE": GI,
            "REFERENTIEL": Grist.disponible(), "FORMULAIRES": {x["cle"]: x["url"] for x in formulaires()},
            "PEUT_MODIFIER": connecte(), "CHAMPS_TYPE": lambda t: R.champs_type(t, D()["cultures"]),
            "NOM_SB": lambda k: next((x["nom"] for x in D()["territoire"]["sous_bassins"] if x["id"] == k), k), "LIRE_CHAMP": R.lire_champ,
            "FINANCEURS": lambda e_: GI.financeurs_ptge(D(), e_), "FINANCEURS_TYPES": GI.FINANCEURS_TYPES, "LIENS_EAU": GI.LIENS_EAU,
            "FILIERES": lambda e_: GI.filieres_ptge(D(), e_), "NON_MARCHANDS": __import__("moteur.catalogue", fromlist=["x"]).NON_MARCHANDS}


def graphique(type_, labels, datasets, horizontal=False, empile=False, titre_y="", legende=True, ratio=2.2, extra=None, zero=False):
    """Configuration Chart.js sérialisée (lue par static/js/app.js)."""
    cfg = {"type": type_, "data": {"labels": labels, "datasets": datasets},
           "options": {"responsive": True, "maintainAspectRatio": True, "aspectRatio": ratio,
                       "indexAxis": "y" if horizontal else "x",
                       "plugins": {"legend": {"display": legende, "position": "bottom"}},
                       "scales": {} if type_ in ("pie", "doughnut", "radar") else {
                           "x": {"stacked": empile, "grid": {"display": not horizontal}},
                           "y": {"stacked": empile, "title": {"display": bool(titre_y), "text": titre_y}}}}}
    if zero and cfg["options"]["scales"]:   # barres : l'axe des valeurs part de zéro
        cfg["options"]["scales"]["x" if horizontal else "y"]["beginAtZero"] = True
    if extra:
        cfg["options"].update(extra)
    return json.dumps(cfg, ensure_ascii=False)


def etape_demarche(e):
    """Où en est la démarche : ce qui est validé, à discuter, disponible, à faire."""
    reg = e["hypotheses_registre"]
    valides = [k for k, v in reg.items() if v["etat"] == "validee"]
    a_discuter = [k for k, v in reg.items() if v["etat"] in ("a_examiner", "contestee")]
    enjeux_val = [x for x in e["enjeux"] if x["statut"] == "valide"]
    enjeux_deb = [x for x in e["enjeux"] if x["statut"] != "valide"]
    ref_validee = next((s for s in e["scenarios"] if s["id"] == "S0"), {}).get("statut") == "valide"
    return {"valides": valides, "a_discuter": a_discuter, "enjeux_val": enjeux_val, "enjeux_deb": enjeux_deb,
            "ref_validee": ref_validee, "controverses": [c for c in e["contestations"] if c["statut"] == "ouverte"],
            "engagements": [p for p in e["propositions"] if p["statut"] == "engagement"],
            "propositions": [p for p in e["propositions"] if p["statut"] == "proposition"]}


def libelle_hyp(cle):
    h = next((x for x in D()["hypotheses"] if x["cle"] == cle), None)
    return h["libelle"] if h else cle


app.jinja_env.globals["libelle_hyp"] = libelle_hyp


# =============================================================================================
# AGORA
# =============================================================================================
# =============================================================================================
# ACCUEIL
# =============================================================================================
@app.route("/")
def presentation():
    """Page d'accueil publique : présentation de TERRITEAU et de ses trois modules ; le PTGE se choisit dans l'en-tête."""
    if request.args.get("ptge"):
        return redirect(url_for("accueil"))
    return render_template("presentation.html", page="presentation", espace="presentation")


def _ptge_id_courant():
    """Identifiant Grist du PTGE consulté (None sans référentiel)."""
    cl = referentiel_grist()
    if cl is None:
        return None
    lien = session.get("grist")
    if lien:
        return lien["ptge_id"]
    code = code_courant()
    return GC.fiche(cl, code)["id"] if code else None


def prochaines_etapes() -> list:
    """Table Chantiers du référentiel (PTGE consulté) ; sans référentiel, registre local."""
    pid = None
    try:
        pid = _ptge_id_courant()
    except (ErreurGrist, LookupError):
        g.alerte_grist = "Le référentiel Grist est momentanément inaccessible : prochaines étapes non affichées."
        return []
    if pid is None:
        return list(etat().get("chantiers") or [])
    out = []
    for r in GC.chantiers(referentiel_grist(), pid):
        ech = r.get("Echeance")
        out.append(dict(r, echeance_iso=time.strftime("%Y-%m-%d", time.gmtime(ech)) if isinstance(ech, (int, float)) else ""))
    return out


@app.post("/diagnostic/etapes")
def maj_etapes():
    """L'animateur ajoute ou met à jour une prochaine étape (enregistrée dans Grist, table Chantiers)."""
    f = request.form
    rec = {"Etape": f.get("etape") or None, "Libelle": f.get("libelle", "").strip()[:300], "Responsable": f.get("responsable", "").strip()[:150],
           "Statut": f.get("statut") or "à faire", "Commentaire": f.get("commentaire", "").strip()[:600]}
    if not rec["Libelle"]:
        return redirect(url_for("accueil") + "#t-suite")
    ech = f.get("echeance", "")
    try:
        pid = _ptge_id_courant()
        if pid is None:
            e = etat()
            lst = e.setdefault("chantiers", [])
            rec["echeance_iso"] = ech
            if f.get("id") and f["id"].isdigit() and int(f["id"]) < len(lst):
                lst[int(f["id"])] = dict(rec, id=int(f["id"]))
            else:
                lst.append(dict(rec, id=len(lst)))
            E.enregistrer(e, f"Prochaine étape : {rec['Libelle']}", auteur())
        else:
            rec["Echeance"] = int(time.mktime(time.strptime(ech, "%Y-%m-%d"))) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", ech) else None
            GC.enregistrer_chantier(referentiel_grist(), pid, rec, int(f["id"]) if (f.get("id") or "").isdigit() else None, auteur())
    except (ErreurGrist, GC.Refus) as x:
        return render_template("base.html", page="", espace="", erreur=f"Étape non enregistrée : {x}"), 400
    return redirect(url_for("accueil") + "#t-suite")


# =============================================================================================
# BOÎTE À OUTILS (accès libre, sans données d'un PTGE)
# =============================================================================================
@app.route("/outils")
def outils():
    from moteur import boite_outils as BO
    return render_template("outils.html", page="outils", espace="outils", BO=BO)


@app.route("/outils/annuaire")
def outils_annuaire():
    """Annuaire : familles d'organismes (national) ; organismes locaux du PTGE consulté seulement si son accès est ouvert."""
    from moteur import boite_outils as BO
    locaux = None
    code = code_courant() if session.get("ptge") or session.get("grist") else None
    if code and acces_ok(code):
        lignes = lignes_grist_ptge("Acteurs_locaux")
        if lignes:
            locaux = [{k: r.get(k) for k in ("Organisme", "Service", "College", "Roles", "Contact_fonctionnel", "Site")} for r in lignes
                      if r.get("Actif", True) is not False]
            for x in locaux:
                if isinstance(x["Roles"], list):
                    x["Roles"] = ", ".join(str(v) for v in x["Roles"][1:] if v)
            locaux.sort(key=lambda x: (x.get("College") or "~", x.get("Organisme") or ""))
    return render_template("outils_annuaire.html", page="outils_annuaire", espace="outils", BO=BO, locaux=locaux)


@app.route("/outils/<r>")
def outils_rubrique(r):
    from moteur import boite_outils as BO
    if r in ("methode", "bibliotheque"):        # anciennes pages : le schéma et les documents sont dans chaque thème
        return redirect(url_for("outils_rubrique", r="socioeco") + ("#schema" if r == "methode" else ""))
    rub = next((x for x in BO.RUBRIQUES if x["id"] == r), None)
    if not rub:
        abort(404)
    cat = None
    if rub.get("catalogue"):
        # Valeurs nationales seulement (page publique) : ni action du programme local, ni adaptation locale, ni marge simulée
        from moteur import catalogue as CAT
        types, _ = catalogue_national()
        cat = CAT.construire(D()["leviers"], [], GI.litterature_leviers(), D()["cultures"], {"annees": {"mediane": {"types": {}}}},
                             {}, param_levier, types=types, rattachement={})
    return render_template("outils_rubrique.html", page="outils_" + r, espace="outils", BO=BO, rub=rub, cat=cat)


@app.route("/diagnostic")
def accueil():
    """Titre, démarche (Gest'eau puis Grist), carte du périmètre Gest'eau, synthèse du territoire (sources en gouttes
    d'information), statu quo et scénarios analysés (PTGE calculable seulement), prochaines étapes."""
    e = etat()
    statut = accueil_mod.statut_calcul(D())
    calc = service.calculer(D(), e)
    pid = D().get("id", "gabarit")
    gest = accueil_mod.fiche_gesteau(D())
    carte = accueil_mod.perimetre_gesteau(gest)
    carte_source = (f"Gest'eau – Sandre, extraction le {gest['date_court'] if gest else ''}. "
                    "Périmètre descriptif, sans valeur réglementaire.")
    if not carte and os.path.isfile(os.path.join(PERIMETRES, pid + ".geojson")):
        carte = pid + ".geojson"
        carte_source = ("Contour reconstitué faute de contour Gest'eau : zones hydrographiques BD Carthage et périmètre de gestion "
                        "collective de l'OUGC (Sandre). Périmètre descriptif, sans valeur réglementaire.")
    rep = accueil_mod.reperes(D(), g.ref, calc)
    usages = next(b for b in rep if b["id"] == "usages")["repartition"]
    g_usages = graphique("doughnut", [u[0] for u in usages], [{"data": [round(u[1], 1) for u in usages],
                         "backgroundColor": ["#000091", "#7F7F7F", "#18753C", "#C3992A"][:len(usages)]}], ratio=1.9,
                         extra={"plugins": {"legend": {"display": True, "position": "right"}}}) if usages else None
    manques = accueil_mod.a_completer(D(), g.ref)
    return render_template("accueil.html", page="accueil", espace="diagnostic", onglet="synthese", ONGLETS=DG.ONGLETS, e=e, statut=statut,
                           reperes=rep, g_usages=g_usages, gesteau=gest, manques=manques, carte=carte, carte_source=carte_source,
                           etapes=prochaines_etapes(), ETAPES_PTGE=GC_ETAPES)


GC_ETAPES = [("1", "1. Émergence"), ("2", "2. État des lieux et diagnostic"), ("3", "3. Élaboration du programme d'actions"),
             ("4", "4. Mise en œuvre")]


SANDRE_WMS = "https://services.sandre.eaufrance.fr/geo/"
GEOPF_WMS = "https://data.geopf.fr/wms-r"


def _carte(couches, wms=(), titre="", source=""):
    """Configuration d'une carte du Diagnostic (static/js/diagnostic.js) : périmètre, couches GeoJSON et WMS à cocher."""
    tid = D().get("id", "")
    for c in couches:
        c["url"] = url_for("diagnostic_couche", nom=c.pop("nom"))
    return json.dumps({"perimetre": url_for("perimetre_geojson", fichier=tid + ".geojson"), "couches": list(couches),
                       "wms": list(wms), "titre": titre, "source": source}, ensure_ascii=False)


def _pts_nodaux(d):
    pts = list(((d or {}).get("hydrometrie") or {}).get("points_nodaux") or [])
    return pts


def _chiffres_agri(d, u, carte):
    """Chiffres clés du focus agriculture : cheptel, surface déclarée à la PAC, part irriguée estimée, prélèvements d'irrigation.
    Un chiffre sans source nationale ouverte reste affiché « – » (goutte grise), jamais estimé."""
    ext = d.get("extraction") or ""
    nb = lambda x, dec=0: f"{x:,.{dec}f}".replace(",", "\u202f").replace(".", ",")
    out = [{"valeur": "–", "libelle": "unités gros bétail (UGB)", "nature": "manquante",
            "meta": {"source": "Non disponible : le cheptel communal du recensement agricole 2020 est en grande partie sous secret statistique, "
                               "et aucun jeu national ouvert ne le donne à l'échelle du périmètre (voir l'encadré « Cheptel » ci-dessous)",
                     "extraction": ""}}]
    sau = None
    if carte and carte.get("rpg_sb"):
        sau = sum(v.get("sau_rpg_ha") or 0 for v in carte["rpg_sb"]["donnees"].values())
        out.append({"valeur": nb(sau) + " ha", "libelle": f"de surface agricole déclarée à la PAC (RPG {carte['rpg_sb']['meta']['annee']})",
                    "nature": "observee", "meta": {"source": carte["rpg_sb"]["meta"]["source"] + ". Parcelles déclarées, rattachées aux sous-bassins du périmètre ; "
                                                   "diffère de la SAU du recensement agricole (exploitations non déclarantes, rattachement au siège)", "extraction": ext}})
    if carte and carte.get("irr") and sau:
        irr = sum(v.get("irr_ha_est") or 0 for v in carte["irr"]["sous_bassins"].values())
        out.append({"valeur": nb(100 * irr / sau, 1) + " %", "libelle": f"de cette surface irriguée, soit {nb(irr)} ha",
                    "nature": "estimee", "meta": {"source": "Estimation : part de la SAU irriguée au recensement agricole 2020 (Agreste, jeu TACCT) appliquée aux surfaces PAC "
                                                  "des communes ; communes sous secret statistique imputées. " + carte["irr"]["meta"].get("avertissement", ""), "extraction": ext}})
    if u and u.get("par_usage"):
        v = u["par_usage"][u["annee"]].get("IRR", 0)
        out.append({"valeur": nb(v / 1e6, 1) + " Mm³", "libelle": f"prélevés pour l'irrigation en {u['annee']} (déclarés)", "nature": "observee", "meta": u["meta"]})
    return out


def _diagnostic_ctx(onglet, d):
    """Cartes, graphiques et chiffres d'un onglet du Diagnostic, à partir des données extraites (jamais complétées)."""
    ctx = {}
    if onglet == "ressource":
        hg = d.get("hydrographie")
        ctx["carte_hydro"] = _carte([
            {"nom": "cours_eau", "lib": "Cours d'eau principaux (plus de 30 km dans le périmètre)", "type": "lignes", "cat": "rang",
             "couleurs": {"principal": "#0063CB", "secondaire": "#6A9FE0"}, "epaisseurs": {"principal": 3, "secondaire": 1.6},
             "info": [["nom", ""], ["km", "km dans le périmètre"]], "visible": True},
            {"nom": "stations_hydro", "lib": "Stations hydrométriques", "type": "points", "couleur": "#000091", "rayon": 5,
             "info": [["nom", ""], ["code", "code"]], "visible": True},
            {"nom": "onde", "lib": "Stations ONDE (observation des étiages)", "type": "points", "couleur": "#C3992A", "rayon": 4,
             "info": [["nom", ""], ["assecs", "observations d'assec (mai-sept.)"]], "visible": False},
            {"nom": "piezometres", "lib": "Piézomètres (nappes)", "type": "points", "couleur": "#A558A0", "rayon": 4,
             "info": [["nom", ""], ["code", "code BSS"]], "visible": False}],
            wms=[{"id": "topage", "lib": "Réseau hydrographique complet (BD TOPAGE)", "url": SANDRE_WMS + "topage2019",
                  "layers": "CoursEau_FXX_Topage2019", "visible": True, "opacite": 0.55}],
            titre="Réseau hydrographique et points de suivi", source=DG.source((hg or {}).get("meta")))
        ctx["points_nodaux"] = _pts_nodaux(d)
        ctx["carte_nappes"] = _carte([
            {"nom": "masses_eau_souterraines", "lib": "Masses d'eau souterraines affleurantes, par type", "type": "polygones", "cat": "type",
             "couleurs": {"alluvial": "#6A9FE0", "dominante sédimentaire": "#C3992A", "socle": "#A0522D", "volcanisme": "#7F7F7F",
                          "intensément plissé": "#A558A0", "imperméable localement aquifère": "#E4794A", "système complexe": "#009081",
                          "édifice volcanique": "#3A3A3A"}, "info": [["nom", ""], ["type", "type"], ["km2", "km² dans le périmètre"]], "visible": True}],
            wms=[{"id": "geol", "lib": "Carte géologique au 1/1 000 000 (BRGM)", "url": "https://geoservices.brgm.fr/geologie",
                  "layers": "GEOLOGIE", "visible": False, "opacite": 0.55}],
            titre="Nappes : masses d'eau souterraines", source=DG.source((d.get("masses_eau") or {}).get("meta")))
        ctx["carte_dce"] = _carte([
            {"nom": "masses_eau_riviere", "lib": "Masses d'eau cours d'eau (DCE, état des lieux 2019)", "type": "lignes", "couleur": "#0063CB",
             "info": [["nom", ""], ["code", "code"]], "visible": True}],
            wms=[{"id": "zh", "lib": "Zones humides probables (OFB)", "url": GEOPF_WMS, "layers": "OFB_ZONES-HUMIDES-PROBABLES", "visible": True, "opacite": 0.6},
                 {"id": "tourb", "lib": "Tourbières et zones humides protégées (BCAE)", "url": GEOPF_WMS, "layers": "TOURBIERES_ZONES-HUMIDES.BCAE",
                  "visible": False, "opacite": 0.7}],
            titre="Masses d'eau et zones humides", source=DG.source((d.get("masses_eau") or {}).get("meta")) +
            " Zones humides probables : OFB, Géoplateforme (IGN).")
        natures_pe = {"PE - retenue - barrage": "#000091", "PE - retenue - collinaire": "#18753C", "PE - retenue - bassin portuaire": "#7F7F7F",
                      "PE - retenue - digue": "#3A55D1", "PE - réservoir - piscicole": "#009081", "PE - gravière": "#C3992A",
                      "PE - naturel": "#6A9FE0", "PE - réservoir - bassin d'orage": "#A558A0", "PE - réservoir - écrêteur de crues": "#E4794A"}
        ctx["carte_infra"] = _carte([
            {"nom": "obstacles", "lib": "Barrages et seuils (ROE)", "type": "points", "cat": "barrage", "couleurs": {"true": "#CE0500", "false": "#E4794A"},
             "rayon": 4, "info": [["nom", ""], ["type", "type"], ["usages", "usages"], ["hauteur_m", "hauteur de chute (m)"]], "visible": True},
            {"nom": "plans_eau", "lib": "Plans d'eau et retenues (BD TOPAGE)", "type": "points", "cat": "nature", "couleurs": natures_pe,
             "couleur": "#6A9FE0", "taille": "ha", "rayon": 3, "info": [["nom", ""], ["nature", "nature"], ["ha", "ha"]], "visible": True},
            {"nom": "prelevements", "lib": "Points de prélèvement déclarés (BNPE) : eau potable, irrigation, industrie", "type": "points", "cat": "usage",
             "couleurs": {k: v for k, v in DG.COULEURS_USAGES.items() if k not in DG.HORS_TOTAL}, "filtre_exclu": list(DG.HORS_TOTAL),
             "libelles_cat": {"AEP": "eau potable", "IRR": "irrigation", "IND": "industrie"}, "taille": "m3_moyen", "rayon": 3,
             "info": [["nom", ""], ["usage_lib", "usage"], ["milieu", "ressource"], ["m3_moyen", "m³/an (moyenne 3 ans)"]], "visible": False},
            {"nom": "steu", "lib": "Stations de traitement des eaux usées", "type": "points", "couleur": "#7F4F24", "rayon": 4,
             "info": [["nom", ""], ["capacite_eh", "capacité (équivalents-habitants)"]], "visible": False}],
            titre="Infrastructures hydrauliques", source=DG.source((d.get("infrastructures") or {}).get("meta")))
        pe = ((d.get("infrastructures") or {}).get("plans_eau") or {})
        ret = [v for k, v in pe.items() if "retenue" in k]
        ctx["retenues"] = {"nombre": sum(v["nombre"] for v in ret), "ha": sum(v["ha"] for v in ret)}
        cl = d.get("climat")
        if cl:
            if cl.get("cellules"):
                bleus, oranges = ["#F6F6FE", "#C6D3F5", "#7F9CEB", "#3D5FD6", "#000091"], ["#FEF7DA", "#FCE08A", "#F5B84A", "#E4794A", "#B34000"]
                ctx["carte_climat"] = _carte([
                    {"nom": "climat", "lib": lib, "type": "polygones", "groupe": "climat", "num": {"prop": p_, "unite": "mm", "couleurs": cols},
                     "info": [[p_, "mm"]], "visible": i == 0}
                    for i, (p_, lib, cols) in enumerate([
                        ("p_ete", f"Pluie d'été, juin-août (moyenne {cl['periode_cartes']})", bleus),
                        ("etp_ete", f"Évapotranspiration de référence d'été (moyenne {cl['periode_cartes']})", oranges),
                        ("deficit_ete", f"Déficit climatique d'été, ETP − pluie (moyenne {cl['periode_cartes']})", oranges)])],
                    titre="Climat d'été du territoire", source=DG.source(cl["meta"]))
            ans = sorted(cl["p_annuelle_mm"])
            ecarts = [round(cl["p_annuelle_mm"][a] - cl["normale_p_mm"]) for a in ans]
            ctx["g_pluie"] = graphique("bar", ans, [{"label": "Écart à la normale 1991-2020 (mm)", "data": ecarts,
                                                     "backgroundColor": ["#0063CB" if x >= 0 else "#CE614A" for x in ecarts]}],
                                       titre_y="mm", legende=False, ratio=2.6)
    elif onglet == "usages":
        u = DG.usages(d)
        ctx["u"] = u
        if u:
            lib = lambda c: u["libelles"].get(c, c).split(" (")[0]      # libellés courts dans les graphiques
            a = u["annee"]
            ctx["g_repartition"] = graphique("doughnut", [lib(c) for c in u["codes"]], [{"data": [round(u["par_usage"][a].get(c, 0) / 1e6, 2) for c in u["codes"]],
                                             "backgroundColor": [DG.COULEURS_USAGES.get(c, "#929292") for c in u["codes"]]}], ratio=1.25,
                                             extra={"plugins": {"legend": {"display": True, "position": "bottom"}}})
            ctx["g_evolution"] = graphique("bar", u["annees"], [{"label": lib(c), "data": [round(u["par_usage"][x].get(c, 0) / 1e6, 2) for x in u["annees"]],
                                           "backgroundColor": DG.COULEURS_USAGES.get(c, "#929292")} for c in u["codes"]], empile=True, titre_y="Mm³", ratio=1.25)
            mil = ["superficiel", "souterrain", "non renseigné"]
            ctx["g_milieu"] = None if not u["par_milieu"] else graphique("bar", u["annees"], [{"label": m_.capitalize(), "data": [round(u["par_milieu"][x].get(m_, 0) / 1e6, 2) for x in u["annees"]],
                                        "backgroundColor": c_} for m_, c_ in zip(mil, ["#0063CB", "#A558A0", "#CECECE"])], empile=True, titre_y="Mm³", ratio=1.25)
            noms_sb = (d.get("perimetre") or {}).get("sous_bassins") or {}
            ctx["treemap_sb"] = [{"nom": ("hors sous-bassins" if s_ == "hors" else f"{s_} · {noms_sb.get(s_, '')}".strip(" ·")),
                                  "parts": [{"lib": lib(c), "v": round(v_.get(c, 0)), "couleur": DG.COULEURS_USAGES.get(c, "#929292")}
                                            for c in u["codes"] if v_.get(c, 0) > 0]}
                                 for s_, v_ in sorted(u["sous_bassins"].items(), key=lambda x: -sum(x[1].values())) if sum(v_.values()) > 0]
            ctx["g_industrie"] = graphique("bar", [x for x, _ in u["industrie"]], [{"label": "Industrie et activités économiques", "data":
                                           [round(v / 1e6, 3) for _, v in u["industrie"]], "backgroundColor": "#C3992A"}], titre_y="Mm³", legende=False, ratio=2.8)
            ctx["carte_prel"] = _carte([{"nom": "prelevements", "lib": "Points de prélèvement déclarés, par usage", "type": "points", "cat": "usage",
                                         "couleurs": {k: v for k, v in DG.COULEURS_USAGES.items() if k not in DG.HORS_TOTAL},
                                         "libelles_cat": u["libelles"], "filtre_exclu": list(DG.HORS_TOTAL), "taille": "m3_moyen", "rayon": 3,
                                         "info": [["nom", ""], ["commune", "commune"], ["usage_lib", "usage"], ["milieu", "ressource"],
                                                  ["m3_moyen", "m³/an (moyenne 3 ans)"]], "visible": True}],
                                       titre="Points de prélèvement déclarés (BNPE)", source=DG.source(u["meta"]))
            pop = (d.get("population") or {}).get("habitants")
            ctx["aep_l_hab_j"] = round(u["aep"] * 1000 / pop / 365) if pop and u["aep"] else None
        if d.get("agriculture"):
            otex = list(d["agriculture"]["otex_km2"])
            ctx["carte_otex"] = _carte([{"nom": "communes_agri", "lib": "Orientation technico-économique dominante (OTEX 2020)", "type": "polygones",
                                         "cat": "otex", "couleurs": {o: DG.COULEURS_OTEX[i % len(DG.COULEURS_OTEX)] for i, o in enumerate(otex)},
                                         "info": [["nom", ""], ["otex", "OTEX"]], "visible": True},
                                        {"nom": "communes_agri", "lib": "Part irriguée de la SAU (RA 2020)", "type": "polygones",
                                         "num": {"prop": "part_irr_sau", "unite": "%", "couleurs": ["#F5FDF7", "#B8E6C4", "#68A532", "#18753C", "#0B4F24"]},
                                         "info": [["nom", ""], ["part_irr_sau", "% de la SAU irriguée"]], "visible": False, "groupe": "agri"}],
                                       titre="Orientations agricoles des communes", source=DG.source(d["agriculture"]["meta"]))
        ctx["carte"] = contexte_carte()
        ctx["chiffres_agri"] = _chiffres_agri(d, u, ctx["carte"])
        ctx["types"] = D()["types"] if not accueil_mod.gabarit_fictif(D()) else []
        rep_ = accueil_mod.reperes(D(), g.ref, service.calculer(D(), etat()))
        ctx["bloc_agri"] = next((b for b in rep_ if b["id"] == "agriculture"), None)
    elif onglet == "vulnerabilites":
        q = DG.debits(d)
        ctx["q"] = q
        if q:
            pn = accueil_mod._point_nodal(D())
            doe = pn.get("doe_m3s") if q["reference"]["code"] == "O0800010" else None
            ds = [{"label": "Débit moyen journalier (m³/s)", "data": [x[1] for x in q["serie"]], "borderColor": "#0063CB", "borderWidth": 1,
                   "pointRadius": 0, "fill": False}]
            if doe:
                ds.append({"label": f"Débit objectif d'étiage (DOE) : {doe} m³/s", "data": [doe] * len(q["serie"]), "borderColor": "#CE0500",
                           "borderDash": [6, 4], "borderWidth": 1.5, "pointRadius": 0, "fill": False})
            ctx["g_debits"] = graphique("line", [x[0] for x in q["serie"]], ds, titre_y="m³/s", ratio=2.6,
                                        extra={"scales": {"x": {"ticks": {"maxTicksLimit": 11}}, "y": {"type": "logarithmic", "title": {"display": True, "text": "m³/s (échelle logarithmique)"}}}})
            ctx["doe"] = doe
        on = d.get("onde")
        if on and on.get("par_annee"):
            ans = sorted(on["par_annee"])
            cats = [c for c in DG.COULEURS_ONDE if any(c in on["par_annee"][a] for a in ans)]
            tot = {a: sum(v for k, v in on["par_annee"][a].items() if k in cats) or 1 for a in ans}
            ctx["g_onde"] = graphique("bar", ans, [{"label": c, "data": [round(100 * on["par_annee"][a].get(c, 0) / tot[a], 1) for a in ans],
                                      "backgroundColor": DG.COULEURS_ONDE[c]} for c in cats], empile=True, titre_y="% des observations", ratio=2.6,
                                      extra={"scales": {"y": {"stacked": True, "max": 100, "title": {"display": True, "text": "% des observations"}}, "x": {"stacked": True}}})
        vg = d.get("vigieau")
        if vg and vg.get("par_annee_pct"):
            ans = [a for a in sorted(vg["par_annee_pct"]) if a >= "2012"]
            niv = ["vigilance", "alerte", "alerte renforcée", "crise"]
            ctx["g_vigieau"] = graphique("bar", ans, [{"label": n_.capitalize(), "data": [vg["par_annee_pct"][a].get(n_, 0) for a in ans],
                                         "backgroundColor": DG.COULEURS_VIGIEAU[n_]} for n_ in niv], empile=True, titre_y="% de la surface du périmètre", ratio=2.6,
                                         extra={"scales": {"y": {"stacked": True, "max": 100, "title": {"display": True, "text": "% de la surface du périmètre"}}, "x": {"stacked": True}}})
    return ctx


@app.route("/diagnostic/couche/<nom>.geojson")
def diagnostic_couche(nom):
    """Couches cartographiques du Diagnostic, pour le PTGE consulté seulement (accès contrôlé comme ses pages)."""
    f = DG.chemin_couche(D().get("id", ""), nom)
    if not f:
        abort(404)
    return send_file(f, mimetype="application/geo+json", max_age=3600)


@app.route("/diagnostic/<onglet>")
def diagnostic_onglet(onglet):
    if onglet == "synthese":
        return redirect(url_for("accueil"))
    if onglet not in {o for o, _, _ in DG.ONGLETS}:
        abort(404)
    d = DG.charger(D().get("id"))
    extrait = d is not None
    d = d or {"erreurs": {}, "extraction": "", "perimetre": {}}
    ctx = _diagnostic_ctx(onglet, d)
    return render_template("diagnostic.html", page="diagnostic", espace="diagnostic", onglet=onglet, ONGLETS=DG.ONGLETS, d=d, DG=DG,
                           extrait=extrait, **ctx)

# =============================================================================================
# ANIMATION (espace participatif, ex-AGORA)
# =============================================================================================
@app.route("/animation")
def animation():
    """Animation : cinq séances types, séances préparées ou tenues, registre unique des suites."""
    e = etat()
    from moteur import animation as AN, ressources_ptge as RP
    return render_template("animation.html", page="animation", espace="agora", e=e, AN=AN, RP=RP, resume=AN.resume(e),
                           avance=R.avancement(g.ref, e, e["scenarios"], libelle_hyp))


@app.post("/agora/etape")
def maj_etape():
    """Statut d'une étape, d'un chantier ou d'un livrable (enregistré dans le registre, donc dans Grist)."""
    e = etat()
    n = request.form["etape"]
    s = e.setdefault("etapes", {}).setdefault(n, {})
    if request.form.get("statut"):
        s["statut"] = request.form["statut"]
        if request.form["statut"] == "en_cours":
            e.setdefault("referentiel", {})["etape"] = int(n)
    if request.form.get("chantier"):
        s.setdefault("chantiers", {})[request.form["chantier"]] = request.form.get("etat", "fait")
    if request.form.get("nouveau_chantier"):
        s.setdefault("chantiers_ajoutes", []).append(request.form["nouveau_chantier"])
    if request.form.get("livrable"):
        s.setdefault("livrables", {})[request.form["livrable"]] = {"statut": request.form.get("etat", "fait"),
                                                                     "lien": request.form.get("lien", "")}
    E.enregistrer(e, f"Avancement de l'étape {n} mis à jour")
    return redirect(url_for("animation") + f"#etape-{n}")


# ---------------------------------------------------------------------------------------------
# Atelier « Construire la future gestion de l'eau » (parcours en cinq étapes)
# ---------------------------------------------------------------------------------------------
@app.route("/animation/atelier-gestion")
def atelier_gestion():
    from moteur import atelier_gestion as AG
    e = etat()
    reg = AG.registre(e)
    etape = request.args.get("etape") or next((x["id"] for x in AG.ETAPES if AG.avancement(e)[x["id"]] != "valide"), "etat_lieux")
    if etape not in {x["id"] for x in AG.ETAPES}:
        etape = "etat_lieux"
    calc = service.calculer(D(), e)
    ctx = {"page": "atelier_gestion", "espace": "agora", "e": e, "AG": AG, "etape": etape, "statuts": AG.avancement(e),
           "reg": reg, "calc": calc, "mode": request.args.get("mode")}
    if etape == "etat_lieux":
        sl = AG.slides(e, D(), g.ref, calc, tout=connecte())
        ctx["slides"] = sl
        visibles = [x for x in sl if not x["masquee"]]
        k = request.args.get("slide", type=int) or 1
        ctx["k"] = max(1, min(k, len(visibles))) if visibles else 0
        ctx["visibles"] = visibles
    elif etape == "types":
        ctx["types"] = D()["types"]
        ctx["act_types"] = calc["actuel"]["annees"]["mediane"]["types"]
    elif etape == "tendanciel":
        opts = {cle: [x["id"] for x in D()[bloc]] for cle, bloc, _, _ in AG.HYP_VARIABLES}
        regl = {cle: request.args[cle] for cle, *_ in AG.HYP_VARIABLES if request.args.get(cle) in opts[cle]}
        base = service.tendanciel_variante(D(), e, {})
        ctx["base"] = AG.indicateurs_tendanciel(base["actuel"], base["S0"])
        ctx["regl"] = regl
        if regl and any(regl[k] != e["reference"].get(k) for k in regl):
            v = service.tendanciel_variante(D(), e, regl)
            ctx["variante"] = AG.indicateurs_tendanciel(v["actuel"], v["S0"])
        ctx["hyp_ref"] = [(cle, lib, expl, D()[bloc], e["reference"].get(cle)) for cle, bloc, lib, expl in AG.HYP_VARIABLES]
        ctx["climat"] = next((x["libelle"] for x in D()["trajectoires_climat"] if x["id"] == e["reference"]["climat"]), "")
    elif etape in ("scenarios", "comparer"):
        ctx["scen"] = [s for s in service.scenarios_ordonnes(e) if s["id"] in calc["res"]]
        ctx["cartes"] = service.cartes(calc, e)
    return render_template("animation_atelier_gestion.html", **ctx)


@app.post("/animation/atelier-gestion/action")
def atelier_gestion_action():
    """Écritures de l'atelier : réaction, diapositive (ajout, modification, masquage), validation d'un type, statut d'étape,
    application d'une variante du tendanciel à la référence. Réservé à l'animateur connecté."""
    from moteur import atelier_gestion as AG
    if not connecte():
        abort(403)
    e = etat()
    reg = AG.registre(e)
    f = request.form
    quoi, etape = f.get("quoi"), f.get("etape", "etat_lieux")
    retour = {"etape": etape}
    if quoi == "commenter" and f.get("texte", "").strip():
        reg["commentaires"].setdefault(f["cible"], []).append({"texte": f["texte"].strip(), "nature": f.get("nature", "remarque"),
                                                              "qui": f.get("qui", "").strip(), "date": E.maintenant(), "auteur": auteur()})
        msg = "Réaction notée"
    elif quoi == "slide_ajouter" and f.get("titre", "").strip():
        sid = "aj-" + str(len(reg["slides_ajoutees"]) + 1)
        reg["slides_ajoutees"].append({"id": sid, "bloc": f.get("bloc") or "Synthèse HMUC", "titre": f["titre"].strip(), "chiffre": f.get("chiffre", "").strip(),
                                       "unite": f.get("unite", "").strip(), "texte": f.get("texte", "").strip(), "source": f.get("source", "").strip(), "auto": False})
        msg = "Diapositive ajoutée"
    elif quoi == "slide_modifier":
        reg["slides_modif"][f["id"]] = {k: f.get(k, "").strip() for k in ("titre", "chiffre", "unite", "texte", "source")}
        msg = "Diapositive modifiée"
    elif quoi in ("slide_masquer", "slide_afficher"):
        m_ = reg["slides_masquees"]
        if quoi == "slide_masquer" and f["id"] not in m_:
            m_.append(f["id"])
        elif quoi == "slide_afficher" and f["id"] in m_:
            m_.remove(f["id"])
        msg = "Diapositive " + ("masquée" if quoi == "slide_masquer" else "affichée")
    elif quoi == "type":
        t = reg["types"].setdefault(f["type"], {})
        t["statut"] = f.get("statut", "a_revoir")
        t["date"] = E.maintenant()
        if f.get("texte", "").strip():
            reg["commentaires"].setdefault("type:" + f["type"], []).append({"texte": f["texte"].strip(), "nature": "remarque",
                                                                            "qui": f.get("qui", "").strip(), "date": E.maintenant(), "auteur": auteur()})
        msg = f"Type {f['type']} : {'validé' if t['statut'] == 'valide' else 'à revoir'}"
    elif quoi == "statut_etape":
        reg["statuts"][etape] = f.get("statut", "en_cours")
        msg = "Statut de l'étape mis à jour"
    elif quoi == "appliquer_variante":
        regl = {cle: f[cle] for cle, *_ in AG.HYP_VARIABLES if f.get(cle)}
        reg["variantes"].append({"reglages": regl, "avant": {k: e["reference"].get(k) for k in regl}, "date": E.maintenant(), "auteur": auteur(),
                                 "motif": f.get("motif", "").strip()})
        e["reference"].update(regl)
        msg = "Hypothèses du tendanciel modifiées pour tous les scénarios"
    else:
        msg = "Rien à enregistrer"
    E.enregistrer(e, f"Atelier gestion de l'eau : {msg}", auteur())
    for k in ("slide",):
        if f.get(k):
            retour[k] = f[k]
    return redirect(url_for("atelier_gestion", **retour) + (f.get("ancre") or ""))


@app.route("/agora/preparer")
def preparer():
    """Préparation d'une séance : titre, date, objectif, participants, scénarios, indicateurs, sujets à arbitrer."""
    e = etat()
    from moteur import animation as AN
    sid = request.args.get("seance", type=int)
    se = next((s for s in e["seances"] if s["id"] == sid), None) if sid else None
    st = AN.seance_type(se["type"] if se else request.args.get("type", "scenarios"))
    ouverts = [x for x in AN.registre(e) if x["type"] in ("question", "hypothese", "proposition") and x["statut"] in AN.OUVERTS]
    return render_template("agora_preparer.html", page="preparer", espace="agora", e=e, AN=AN, st=st, se=se, ouverts=ouverts,
                           colleges=D()["colleges"], scenarios=service.scenarios_ordonnes(e))


@app.post("/agora/seance")
def creer_seance():
    e = etat()
    from moteur import animation as AN
    st = AN.seance_type(request.form.get("type"))
    sid = request.form.get("seance", type=int)
    se = next((s for s in e["seances"] if s["id"] == sid), None) if sid else None
    champs = {"type": st["id"], "titre": (request.form.get("titre") or st["titre"]).strip()[:160],
              "date": request.form.get("date") or E.maintenant()[:10], "objectif": request.form.get("objectif", "").strip()[:600],
              "participants": request.form.getlist("participants"), "participants_libre": request.form.get("participants_libre", "").strip()[:400],
              "scenarios": request.form.getlist("scenarios") or ["S0"], "indicateurs": request.form.getlist("indicateurs") or st["indicateurs"],
              "sujets": [l.strip() for l in request.form.get("sujets", "").splitlines() if l.strip()][:15]}
    if se:
        se.update(champs)
        E.enregistrer(e, f"Séance {se['id']} modifiée", auteur())
    else:
        se = dict(champs, id=E.prochain_id(e["seances"]), statut="preparee", notes="", accords="", desaccords="", compte_rendu_valide=False)
        e["seances"].append(se)
        E.enregistrer(e, f"Séance {se['id']} préparée ({st['titre']})", auteur())
    return redirect(url_for("animation", _anchor="seances"))


@app.route("/agora/animer/<int:sid>")
def animer(sid):
    """Interface de séance, pensée pour être projetée : six étapes."""
    e = etat()
    from moteur import animation as AN, qualitatif as QL
    se = next((s for s in e["seances"] if s["id"] == sid), None)
    if not se:
        abort(404)
    etape = request.args.get("etape", 1, type=int)
    etape = etape if 1 <= etape <= 6 else 1
    calc = service.calculer(D(), e)
    noms = {s["id"]: s["nom"] for s in e["scenarios"]}
    variantes = [s for s in e["scenarios"] if s.get("origine") == "agora" and s.get("seance") == sid]
    ids = [x for x in se.get("scenarios") or [] if x in calc["res"]] + [v["id"] for v in variantes if v["id"] in calc["res"]]
    ind = se.get("indicateurs") or AN.seance_type(se["type"])["indicateurs"]
    ctx = {"page": "seance", "espace": "agora", "e": e, "se": se, "AN": AN, "etape": etape, "calc": calc, "noms": noms, "ids": ids,
           "ind": ind, "st": AN.seance_type(se["type"]), "variantes": variantes, "plein_ecran": True,
           "participants": [c["libelle"] for c in D()["colleges"] if c["id"] in (se.get("participants") or [])]}
    if se.get("statut") == "preparee":
        se["statut"] = "en_cours"
        E.enregistrer(e, f"Séance {sid} ouverte", auteur())
    if etape == 1:
        ctx["territoire"] = next((x for x in GI.chiffres(0, D(), e, calc, g.ref) if x.get("id") == "territoire"), None)
    elif etape == 2:
        a = calc["actuel"]["esp"]
        ctx["chiffres"] = [("fr-icon-drop-line", "Eau prélevée par l'irrigation", a["preleve_agri"] / 1e6, "Mm³/an", 1),
                           ("fr-icon-money-euro-circle-line", "Valeur ajoutée agricole et des filières", (a["va"] + a["va_filieres"]) / 1e6, "M€/an", 1),
                           ("fr-icon-team-line", "Emplois agricoles et des filières", a["emplois_agri"] + a["emplois_filieres"], "emplois", 0),
                           ("fr-icon-error-warning-line", "Exploitations sous le seuil de revenu", a["nb_sous_seuil"], "", 0)]
        comp = next((x for x in GI.chiffres(2, D(), e, calc, g.ref) if x.get("id") == "comparaison"), None)
        ctx["comparaison"] = comp
        ref = e["reference"]
        lib = lambda liste, k: next((x["libelle"] for x in D()[liste] if x["id"] == ref.get(k)), ref.get(k))  # noqa: E731
        ctx["hypotheses"] = [("Climat", "TRACC, horizon 2050 (+2,7 °C en France)"), ("Prix agricoles", lib("marches", "marche")),
                             ("Énergie et intrants", lib("intrants", "intrants")), ("Adaptation spontanée des exploitations", lib("adaptations", "adaptation")),
                             ("Évolution du nombre d'exploitations", lib("structures", "structures")),
                             ("Taux d'actualisation", f"{calc['ctx']['taux_actualisation_collectif'] * 100:.1f} % (société), {calc['ctx']['taux_actualisation_prive'] * 100:.0f} % (exploitants)".replace(".", ","))]
        ctx["enjeux"] = e.get("enjeux") or []
    elif etape == 3:
        lab = [noms.get(i, i) for i in ids if i != "S0"]
        cartes = service.cartes(calc, e, "esp", ids)
        ctx["cartes"] = [c for c in cartes if c["id"] != "S0"]
        g_ = []
        for cle, lib_ in AN.INDICATEURS:
            if cle not in ind or cle == "milieux":
                continue
            vals = [next((l["delta"] for l in c["lignes"] if l["cle"] == cle), None) for c in ctx["cartes"]]
            if all(v is None for v in vals):
                continue
            unite = next((l["unite"] for c in ctx["cartes"] for l in c["lignes"] if l["cle"] == cle), "")
            g_.append({"titre": f"{lib_} ({unite})" if unite else lib_, "cfg": graphique("bar", lab, [{"label": lib_, "data": [round(v or 0, 2) for v in vals],
                       "backgroundColor": [couleur(c["id"], i) for i, c in enumerate(ctx["cartes"])]}], legende=False, ratio=1.5)})
        ctx["graphes"] = g_
        if "milieux" in ind:
            ctx["qualitatif"] = QL.grille(e, [c["id"] for c in ctx["cartes"]])
            ctx["QL"] = QL
    elif etape == 4:
        sc = request.args.get("scenario") or next((i for i in ids if i != "S0"), "S0")
        niveau = request.args.get("niveau", "type")
        ctx.update({"sc": sc, "niveau": niveau})
        if niveau == "sous_bassin":
            ctx["sbs"] = service.zoom_sous_bassins(calc, sc)
        elif niveau == "filiere":
            a_, b_ = calc["res"][sc]["annees"]["mediane"]["filieres"], calc["res"]["S0"]["annees"]["mediane"]["filieres"]
            ctx["filieres"] = [dict(a_[k], id=k, d_va=a_[k]["va"] - b_[k]["va"], d_volume=a_[k]["volume"] - b_[k]["volume"]) for k in a_]
        else:
            ctx["types"] = service.zoom_types(calc, sc)
            ctx["g_types"] = graphique("bar", [t["court"] for t in ctx["types"]],
                                       [{"label": "Écart de revenu par exploitation (€/an)", "data": [round(t["d_revenu"]) for t in ctx["types"]],
                                         "backgroundColor": ["#18753C" if t["d_revenu"] >= 0 else "#CE0500" for t in ctx["types"]]}],
                                       horizontal=True, legende=False, ratio=2.2)
    elif etape == 6:
        ctx["items"] = [x for x in AN.registre(e) if x.get("seance") == sid]
    return render_template("agora_animer.html", **ctx)


@app.post("/agora/animer/<int:sid>/note")
def animer_note(sid):
    """Enregistre en séance : une correction ou un désaccord sur le diagnostic, un élément du registre, les accords et désaccords."""
    e = etat()
    from moteur import animation as AN
    se = next((s for s in e["seances"] if s["id"] == sid), None)
    if not se:
        abort(404)
    etape = request.form.get("etape", 6, type=int)
    if "accords" in request.form or "desaccords" in request.form:
        se["accords"] = request.form.get("accords", "")[:3000]
        se["desaccords"] = request.form.get("desaccords", "")[:3000]
        E.enregistrer(e, f"Séance {sid} : accords et désaccords enregistrés", auteur())
    if request.form.get("description", "").strip():
        AN.ajouter(e, request.form.get("type", "question"), request.form["description"], origine=se["titre"],
                   argument=request.form.get("argument", ""), responsable=request.form.get("responsable", ""),
                   echeance=request.form.get("echeance", ""), seance=sid, date=se.get("date", ""))
        E.enregistrer(e, f"Séance {sid} : élément ajouté au registre", auteur())
    if request.form.get("terminer"):
        se["statut"] = "terminee"
        E.enregistrer(e, f"Séance {sid} terminée", auteur())
        return redirect(url_for("compte_rendu", sid=sid))
    return redirect(url_for("animer", sid=sid, etape=etape, _anchor="saisie"))


@app.route("/agora/seance/<int:sid>/compte-rendu", methods=["GET", "POST"])
def compte_rendu(sid):
    e = etat()
    from moteur import animation as AN
    se = next((s for s in e["seances"] if s["id"] == sid), None)
    if not se:
        abort(404)
    if request.method == "POST":
        se["compte_rendu_valide"] = bool(request.form.get("valider"))
        se["statut"] = "terminee"
        E.enregistrer(e, f"Compte rendu de la séance {sid} {'validé' if se['compte_rendu_valide'] else 'rouvert'}", auteur())
        return redirect(url_for("compte_rendu", sid=sid))
    noms = {s["id"]: s["nom"] for s in e["scenarios"]}
    variantes = [s for s in e["scenarios"] if s.get("origine") == "agora" and s.get("seance") == sid]
    cr = AN.compte_rendu(e, se, variantes, noms)
    lib_col = {c["id"]: c["libelle"] for c in D()["colleges"]}
    return render_template("agora_compte_rendu.html", page="seance", espace="agora", e=e, se=se, cr=cr, AN=AN, lib_col=lib_col,
                           st=AN.seance_type(se["type"]))


@app.route("/agora/seance")
@app.route("/agora/seance/<int:sid>")
def seance(sid=None):
    e = etat()
    if sid is None:
        en_cours = [s for s in e["seances"] if s["statut"] == "en_cours"]
        if not (en_cours or e["seances"]):
            return redirect(url_for("preparer"))
        sid = (en_cours or e["seances"])[-1]["id"]
        return redirect(url_for("seance", sid=sid, **request.args.to_dict()))
    se = next((s for s in e["seances"] if s["id"] == sid), None)
    if not se:
        abort(404)
    calc = service.calculer(D(), e)
    onglet = request.args.get("onglet", "comparer")
    annee = request.args.get("annee", "esp")
    ids = [x for x in se["scenarios"] if x in calc["res"]] or list(calc["res"])
    variantes = [s["id"] for s in e["scenarios"] if s.get("origine") == "agora" and s.get("seance") == sid]
    ids_aff = ids + [v for v in variantes if v not in ids]
    cartes = service.cartes(calc, e, annee, ids_aff)
    ctx = {"page": "seance", "espace": "agora", "e": e, "se": se, "onglet": onglet, "annee": annee, "cartes": cartes,
           "calc": calc, "ids": ids_aff}
    if onglet == "comparer":
        lab = [c["nom"] for c in cartes]
        g = []
        for cle, titre in (("va_tot", "Valeur ajoutée (écart à la référence, M€/an)"), ("prelev", "Prélèvements à l'étiage (écart, Mm³)"),
                           ("sous_seuil", "Exploitations sous le seuil (écart)")):
            vals = [next(l["delta"] for l in c["lignes"] if l["cle"] == cle) for c in cartes]
            g.append({"titre": titre, "cfg": graphique("bar", lab, [{"label": titre, "data": [round(v, 2) for v in vals],
                                                                     "backgroundColor": [couleur(c["id"], i) for i, c in enumerate(cartes)]}],
                                                       legende=False, ratio=1.6)})
        ctx["graphes"] = g
    elif onglet == "comprendre":
        sc = request.args.get("scenario") or next((i for i in ids_aff if i != "S0"), "S0")
        niveau = request.args.get("niveau", "bassin")
        an = annee if annee != "esp" else "mediane"
        ctx.update({"sc": sc, "niveau": niveau, "an": an, "sb": request.args.get("sb"), "tid": request.args.get("type")})
        if niveau == "bassin":
            etapes = service.decomposition_va(calc, sc, an) if sc != "S0" else []
            ctx["decomp"] = etapes
            if etapes:
                cumul, barres, col = 0.0, [], []
                for x in etapes:  # barres flottantes [début, fin] : cascade exacte, positifs et négatifs
                    barres.append([round(cumul, 3), round(cumul + x["valeur"], 3)])
                    col.append("#18753C" if x["valeur"] >= 0 else "#CE0500")
                    cumul += x["valeur"]
                labels = [x["libelle"] for x in etapes] + ["Écart total de VA agricole"]
                barres.append([0, round(cumul, 3)]); col.append("#000091")
                ctx["g_cascade"] = graphique("bar", labels, [{"label": "M€/an", "data": barres, "backgroundColor": col}],
                                             horizontal=True, legende=False, ratio=1.3)
                ctx["ecart_total"] = cumul
            ctx["acteurs"] = service.acteurs(calc, sc) if sc != "S0" else []
        elif niveau == "sous_bassin":
            ctx["sbs"] = service.zoom_sous_bassins(calc, sc, an)
            ctx["types"] = service.zoom_types(calc, sc, an, ctx["sb"]) if ctx["sb"] else None
        elif niveau == "filiere":
            a, b = calc["res"][sc]["annees"][an]["filieres"], calc["res"]["S0"]["annees"][an]["filieres"]
            ctx["filieres"] = [dict(a[k], id=k, d_va=a[k]["va"] - b[k]["va"], d_volume=a[k]["volume"] - b[k]["volume"]) for k in a]
        elif niveau == "type":
            types = service.zoom_types(calc, sc, an)
            ctx["types"] = types
            ctx["g_types"] = graphique("bar", [t["court"] for t in types],
                                       [{"label": "Écart de revenu par exploitation (€)", "data": [round(t["d_revenu"]) for t in types],
                                         "backgroundColor": ["#18753C" if t["d_revenu"] >= 0 else "#CE0500" for t in types]}],
                                       horizontal=True, legende=False, ratio=1.8)
            if ctx["tid"]:
                ctx["detail"] = service.detail_type(calc, sc, ctx["tid"], an)
                fiche = next((t for t in D()["types"] if t["id"] == ctx["tid"]), {})
                ctx["detail"]["recit"] = fiche.get("recit", "")
                ctx["detail"]["compte"] = financier.compte_type(ctx["detail"]["a"], fiche)
    elif onglet == "sujets":
        ctx["demarche"] = etape_demarche(e)
        ctx["hyps"] = {h["cle"]: h for h in D()["hypotheses"]}
    return render_template("agora_seance.html", **ctx)


@app.post("/api/variante")
def api_variante():
    e = etat()
    corps = request.get_json(force=True)
    sc = service.variante(D(), e, corps.get("base", "S1"), corps.get("reglages", {}))
    return jsonify(service.evaluer_variante(D(), e, sc))


@app.post("/agora/variante")
def enregistrer_variante():
    e = etat()
    reglages = json.loads(request.form.get("reglages") or "{}")
    base = request.form.get("base", "S1")
    sc = service.variante(D(), e, base, reglages)
    n = sum(1 for s in e["scenarios"] if s.get("origine") == "agora") + 1
    sc["id"] = f"V{n}"
    sc["nom"] = request.form.get("nom") or f"Variante {n} (de {base})"
    sc["description"] = request.form.get("description") or "Variante construite en séance, exploratoire tant que le bureau d'études ne l'a pas vérifiée."
    sc["origine"], sc["statut"], sc["parent"] = "agora", "exploratoire", base
    sc["seance"] = int(request.form.get("seance") or 0)
    e["scenarios"].append(sc)
    if lien_grist():
        _scenario_vers_grist(sc)
    E.enregistrer(e, f"Variante {sc['id']} enregistrée en séance")
    if request.form.get("retour"):
        return redirect(_suite_sure(request.form["retour"]))
    return redirect(url_for("seance", sid=sc["seance"], onglet="comparer") if sc["seance"] else url_for("scenarios"))


# ---------------------------------------------------------------------------------------------
# Circuit des scénarios : Animation construit, Grist enregistre, Analyse examine (décision du 07/12/2026)
# ---------------------------------------------------------------------------------------------
NATURES_SCENARIO = [("minimal", "Changement minimal", "ajustements à système constant (pilotage, matériel)"),
                    ("intermediaire", "Changement intermédiaire", "combinaison d'économies, d'évolution des cultures et d'un peu de stockage"),
                    ("maximal", "Changement maximal", "transformation profonde des systèmes ou des ressources")]


def _scenario_vers_grist(sc: dict) -> str:
    """Écrit un scénario dans Grist si le PTGE est ouvert depuis le référentiel. Renvoie un message pour l'écran."""
    lien = lien_grist()
    if not lien:
        return "Enregistré dans le registre de l'application (PTGE non ouvert depuis le référentiel Grist)."
    try:
        res = GC.ecrire_scenario(referentiel_grist(), lien["ptge_id"], sc, auteur(), lien["droits"],
                                 service._cle(D().get("hypotheses"), etat().get("valeurs")))
    except (GC.Refus, ErreurGrist, LookupError) as x:
        return f"Non enregistré dans Grist : {x}"
    sc["statut_grist"] = res["statut_validation"]
    return f"Enregistré dans Grist ({res['action'].lower()}, statut « {res['statut_validation']} », {res['n_leviers']} leviers)."


def _leviers_du_formulaire(f) -> dict:
    lev = {}
    for l in D()["leviers"]:
        if f.get(f"on_{l['id']}"):
            p = {}
            for k, v0 in l["parametres"].items():
                raw = f.get(f"{l['id']}__{k}")
                if isinstance(v0, list):   # cases à cocher (types raccordés à la retenue)
                    p[k] = f.getlist(f"{l['id']}__{k}")
                elif isinstance(v0, bool):
                    p[k] = bool(raw)
                elif isinstance(v0, str):   # choix dans une liste (matériel cible du levier efficience)
                    p[k] = raw or v0
                elif raw not in (None, ""):
                    x = float(raw.replace(",", ".").replace(" ", ""))
                    p[k] = x / 100.0 if k in ("adoption", "aide", "substitution") else x
            lev[l["id"]] = p
    return lev


def _familles_scenarios(e) -> list:
    """Scénarios rangés par provenance : référence, construits automatiquement, programme du PTGE (Grist), créés en atelier."""
    sc = service.scenarios_ordonnes(e)
    return [("Référence (statu quo)", "ce qui se passe sans PTGE : climat, volume prélevable réduit, adaptation spontanée",
             [s for s in sc if s["id"] == "S0"]),
            ("Construits automatiquement", "trois scénarios contrastés proposés par TERRITEAU",
             [s for s in sc if s["id"] != "S0" and s.get("origine") == "boussole" and not s.get("cree_atelier") and not s.get("cree_ptge")]),
            ("Plan d'actions du PTGE", "programme adopté, lu dans les livrables puis dans Grist",
             [s for s in sc if s.get("origine") == "programme"]),
            ("Créés par le PTGE", "construits en atelier ou dans l'Agora, enregistrés dans Grist",
             [s for s in sc if s.get("origine") == "agora" or s.get("cree_atelier") or s.get("cree_ptge")])]


@app.route("/animation/scenario", methods=["GET", "POST"])
def construire_scenario():
    e = etat()
    if request.method == "POST":
        ids = [int(s["id"][1:]) for s in e["scenarios"] if s["id"][:1] == "S" and s["id"][1:].isdigit()]
        sid = request.form.get("id") or f"S{max(ids, default=0) + 1}"
        sc = next((s for s in e["scenarios"] if s["id"] == sid), None)
        if sc is not None and (sc["id"] == "S0" or sc.get("origine") == "programme"):
            return redirect(url_for("construire_scenario", message="La référence et le programme adopté ne se modifient pas ici."))
        base = request.form.get("base") or ""
        if sc is None:
            parent = next((s for s in e["scenarios"] if s["id"] == base), None)
            sc = {"id": sid, "origine": "agora", "cree_atelier": True, "leviers": {}}
            if parent and parent["id"] != "S0":
                sc["leviers"] = json.loads(json.dumps(parent.get("leviers") or {}))
                sc["parent"] = parent["id"]
            e["scenarios"].append(sc)
        sc["nom"] = request.form.get("nom") or sid
        sc["description"] = request.form.get("description", "")
        sc["nature"] = request.form.get("nature") or "intermediaire"
        sc["ajustement_vp_pct"] = float(request.form.get("ajustement_vp_pct") or 0)
        sc["statut"] = "propose"
        sc["seance"] = int(request.form.get("seance") or 0) or sc.get("seance")
        # modification : les leviers du formulaire font foi ; création : seulement si des leviers ont été cochés
        if request.form.get("leviers_saisis") and (request.form.get("id") or any(k.startswith("on_") for k in request.form)):
            sc["leviers"] = _leviers_du_formulaire(request.form)
        if request.form.get("leviers_saisis"):
            sc["actions_programme"] = request.form.getlist("actions_programme")
        msg = _scenario_vers_grist(sc)
        E.enregistrer(e, f"Scénario {sid} construit en Animation : {sc['nom']}", auteur())
        return redirect(url_for("construire_scenario", ouvert=sid, message=f"Scénario {sid} « {sc['nom']} » enregistré. {msg} "
                                "Il est maintenant disponible dans Analyse, partie 3 « Avec projet », pour examen."))
    calc = service.calculer(D(), e)
    return render_template("animation_scenario.html", page="construire_scenario", espace="agora", e=e, calc=calc,
                           familles=_familles_scenarios(e), leviers=D()["leviers"], natures=NATURES_SCENARIO,
                           ouvert=request.args.get("ouvert"), message=request.args.get("message"), grist=bool(lien_grist()),
                           seances=e.get("seances") or [])


def _decisions_du_scenario(sid: str):
    """Décisions du PTGE (table Grist Decisions) qui portent sur ce scénario : None si le PTGE n'est pas ouvert depuis Grist."""
    lien = lien_grist()
    if not lien:
        return None
    try:
        cl = referentiel_grist()
        sc = cl.lire("Scenarios", {"PTGE": [lien["ptge_id"]], "Code": [sid]})
        if not sc:
            return []
        return [{"objet": d.get("Objet"), "instance": d.get("Instance"), "date": d.get("Date_decision"), "decision": d.get("Decision"),
                 "statut": d.get("Statut_validation")} for d in cl.lire("Decisions", {"PTGE": [lien["ptge_id"]], "Scenario_concerne": [sc[0]["id"]]})]
    except Exception:   # Grist indisponible : la fiche reste lisible
        return None


@app.route("/analyse/scenario/<sid>")
def examen_scenario(sid):
    """Fiche d'examen d'un scénario : coûts et bénéfices, VAN, TRI, cas du guide, récupération des coûts."""
    e = etat()
    calc = service.calculer(D(), e)
    sc = next((s for s in e["scenarios"] if s["id"] == sid), None)
    if sc is None or sid not in calc["res"]:
        return redirect(url_for("phase", n=3))
    ctx = {"page": "examen_scenario", "espace": "boussole", "e": e, "calc": calc, "s": sc, "sid": sid,
           "message": request.args.get("message"), "grist": bool(lien_grist()), "examen": GI.examen(sid, D(), e, calc)}
    if sid != "S0":
        ctx["acteurs"] = service.acteurs(calc, sid)
        ctx["leviers_ce"] = S.cout_efficacite_leviers(calc["ctx"], sc, calc["res"]["S0"],
                                                      next(s for s in e["scenarios"] if s["id"] == "S0"))
        if request.args.get("risques"):
            ctx["risques"] = service.risques(D(), e, sid, monte_carlo=request.args.get("risques") == "mc")
        ctx["comptes"] = [(t["court"], financier.compte_resultat(calc["res"][sid]["annees"]["mediane"]["types"][tid],
                                                                 next(x for x in D()["types"] if x["id"] == tid), calc["ctx"]["part_ci_structure"]),
                           financier.compte_resultat(calc["res"]["S0"]["annees"]["mediane"]["types"][tid],
                                                     next(x for x in D()["types"] if x["id"] == tid), calc["ctx"]["part_ci_structure"]))
                          for tid, t in calc["res"][sid]["annees"]["mediane"]["types"].items()]
        ctx["g_chron"] = _graphique_chronique(ctx["examen"], calc["ctx"]) if ctx["examen"].get("chronique") else None
    ctx["decisions"] = _decisions_du_scenario(sid)
    return render_template("analyse_scenario.html", **ctx)


def _graphique_chronique(ex, c):
    ch = ex["chronique"]
    ev = ex["ev"]
    cum, s = [], 0.0
    for t, f in enumerate(ev["flux_net_eco"]):
        s += f / (1 + c["taux_actualisation_collectif"]) ** t
        cum.append(round(s / 1e6, 2))
    an = [ex["annee_zero"]] + ch["annees"][:len(ev["flux_net_eco"]) - 1]
    return graphique("bar", an, [
        {"type": "bar", "label": "Flux net économique de l'année (M€)", "data": [round(f / 1e6, 2) for f in ev["flux_net_eco"]],
         "backgroundColor": "#6a6af4"},
        {"type": "line", "label": "VAN cumulée (M€)", "data": cum, "borderColor": "#e1000f", "pointRadius": 0, "yAxisID": "y"}],
        titre_y="M€", ratio=2.8)


@app.post("/analyse/scenario/<sid>")
def examiner_scenario(sid):
    e = etat()
    sc = next((s for s in e["scenarios"] if s["id"] == sid), None)
    if sc is None:
        return redirect(url_for("phase", n=3))
    msgs = []
    if request.form.get("verifier") and sc.get("origine") != "programme" and sid != "S0":
        sc["statut"] = "verifie"
        msgs.append("Scénario marqué « vérifié ».")
        msgs.append(_scenario_vers_grist(sc))
        E.enregistrer(e, f"Scénario {sid} vérifié en Analyse", auteur())
    if request.form.get("resultats"):
        lien = lien_grist()
        if not lien:
            msgs.append("Résultats non enregistrés : le PTGE n'est pas ouvert depuis le référentiel Grist.")
        else:
            calc = service.calculer(D(), e)
            try:
                if sc.get("origine") != "programme" and sid != "S0":
                    _scenario_vers_grist(sc)
                res = GC.ecrire_resultats(referentiel_grist(), lien["ptge_id"], sid, GI.resultats_grist(sid, calc),
                                          calc["res"][sid]["horizon"], auteur(), lien["droits"],
                                          ident_simulation=service._cle(D().get("hypotheses"), e.get("valeurs"), e.get("reference"), sc),
                                          version_moteur=VERSION, version_donnees=service._cle(D().get("types")))
                if res.get("deja"):
                    msgs.append("Ces résultats sont déjà enregistrés dans Grist (même calcul) : rien n'a été ajouté.")
                else:
                    msgs.append(f"{res['n']} résultats enregistrés dans Grist, version {res.get('version', 1)} de ce scénario ; "
                                "les calculs précédents sont conservés.")
                if res["ignores"]:
                    msgs.append(f"Indicateurs absents du catalogue national, non enregistrés : {', '.join(res['ignores'])}.")
                sc["resultats_grist"] = {"date": time.strftime("%d/%m/%Y %H:%M"), "version": res.get("version", 1)}
                E.enregistrer(e, f"Résultats du scénario {sid} enregistrés dans Grist", auteur())
            except (GC.Refus, ErreurGrist, LookupError) as x:
                msgs.append(f"Résultats non enregistrés dans Grist : {x}")
    return redirect(url_for("examen_scenario", sid=sid, message=" ".join(msgs) or None))


@app.post("/agora/contester")
def contester():
    e = etat()
    cle = request.form["cle"]
    e["contestations"].append({"id": E.prochain_id(e["contestations"]), "cle": cle, "auteur": request.form.get("auteur", ""),
                               "college": request.form.get("college", ""), "argument": request.form.get("argument", ""),
                               "valeur_proposee": request.form.get("valeur") or None, "source": request.form.get("source", ""),
                               "date": E.maintenant()[:10], "statut": "ouverte", "resolution": ""})
    e["hypotheses_registre"].setdefault(cle, {"etat": "contestee", "instance": "", "date": ""})["etat"] = "contestee"
    E.enregistrer(e, f"Hypothèse contestée : {cle}")
    return redirect(request.form.get("retour") or url_for("animation"))


@app.post("/agora/hypothese")
def statut_hypothese():
    e = etat()
    cle, etat_ = request.form["cle"], request.form["etat"]
    e["hypotheses_registre"][cle] = {"etat": etat_, "instance": request.form.get("instance", ""), "date": E.maintenant()[:10]}
    if etat_ == "validee":
        for c in e["contestations"]:
            if c["cle"] == cle and c["statut"] == "ouverte":
                c["statut"], c["resolution"] = "close", request.form.get("resolution") or "Hypothèse validée par l'instance"
    E.enregistrer(e, f"Hypothèse {cle} : {etat_}")
    return redirect(request.form.get("retour") or url_for("animation"))


@app.route("/api/controverse/<int:cid>")
def effet_controverse(cid):
    """Effet de la valeur contestée sur les résultats : les conclusions changent-elles ?"""
    e = etat()
    c = next((x for x in e["contestations"] if x["id"] == cid), None)
    if not c or c.get("valeur_proposee") in (None, ""):
        return jsonify({"disponible": False})
    calc = service.calculer(D(), e)
    e2 = json.loads(json.dumps(e))
    e2["valeurs"][c["cle"]] = float(c["valeur_proposee"])
    calc2 = service.calculer(D(), e2)
    lignes = []
    for sid in calc["res"]:
        if sid == "S0":
            continue
        a, b = calc["ev"][sid], calc2["ev"][sid]
        lignes.append({"id": sid, "van": a["van_eco"] / 1e6, "van_alt": b["van_eco"] / 1e6,
                       "prelev": calc["amc"]["valeurs"][sid]["prelevements"], "prelev_alt": calc2["amc"]["valeurs"][sid]["prelevements"]})
    ordre = sorted(lignes, key=lambda x: -x["van"])
    ordre2 = sorted(lignes, key=lambda x: -x["van_alt"])
    return jsonify({"disponible": True, "lignes": lignes, "classement_change": [x["id"] for x in ordre] != [x["id"] for x in ordre2]})


@app.route("/agora/repartition")
def repartition():
    e = etat()
    sid = request.args.get("scenario", "S0")
    annee = request.args.get("annee", "seche5")
    vol = request.args.get("volume", type=float)
    choix = request.args.getlist("regle") or ["historique", "besoins", "uniforme"]
    plancher = request.args.get("plancher", type=float)
    realloc = request.args.get("reallocation") == "1"
    base_comb = request.args.get("base_comb", "uniforme")
    regles = [{"base": b} for b in choix]
    if plancher:
        regles.append({"base": base_comb, "plancher": plancher / 100.0})
    if realloc:
        regles.append({"base": base_comb, "reallocation": True})
    rep = service.comparer_regles(D(), e, sid, annee, vol, regles)
    pts = [{"label": r["nom"], "data": [{"x": round(r["perte_totale"] / 1e6, 3), "y": round(r["equite"]["perte_max_pct"], 2)}],
            "backgroundColor": PALETTE[i % len(PALETTE)], "pointRadius": 9} for i, r in enumerate(rep["regles"])]
    g_arb = graphique("scatter", [], pts, ratio=1.15, extra={"scales": {
        "x": {"title": {"display": True, "text": "Perte totale de revenu (M€) – efficacité : plus c'est à gauche, mieux c'est"}},
        "y": {"title": {"display": True, "text": "Perte du type le plus touché (% du produit)"}}}})
    types = [t["court"] for t in rep["regles"][0]["types"]] if rep["regles"] else []
    g_types = graphique("bar", types, [{"label": r["nom"], "data": [round(t["perte_pct"], 1) for t in r["types"]],
                                        "backgroundColor": PALETTE[i % len(PALETTE)]} for i, r in enumerate(rep["regles"])],
                        titre_y="Perte de revenu (% du produit brut)", ratio=2.4)
    return render_template("agora_repartition.html", page="repartition", espace="agora", e=e, rep=rep, regles_def=D()["regles_repartition"],
                           choix=choix, plancher=plancher, realloc=realloc, base_comb=base_comb, sid=sid, annee=annee,
                           g_arb=g_arb, g_types=g_types, scenarios=service.scenarios_ordonnes(e))


@app.route("/agora/registre")
def registre():
    """Registre unique : questions ouvertes, hypothèses contestées, propositions, décisions, actions."""
    e = etat()
    from moteur import animation as AN
    filtre = request.args.get("type")
    items = [x for x in AN.registre(e) if not filtre or x["type"] == filtre]
    return render_template("agora_registre.html", page="registre", espace="agora", e=e, AN=AN, items=list(reversed(items)), filtre=filtre,
                           seances={s["id"]: s["titre"] for s in e["seances"]})


@app.post("/agora/registre")
def registre_ajout():
    e = etat()
    from moteur import animation as AN
    if request.form.get("type") == "decision":      # une décision ne se saisit pas directement : validation d'une proposition
        return redirect(url_for("registre", message="decision"))
    if request.form.get("description", "").strip():
        AN.ajouter(e, request.form.get("type", "question"), request.form["description"], origine=request.form.get("origine", ""),
                   argument=request.form.get("argument", ""), responsable=request.form.get("responsable", ""),
                   echeance=request.form.get("echeance", ""), date=E.maintenant()[:10])
        E.enregistrer(e, "Registre : élément ajouté", auteur())
    return redirect(url_for("registre"))


@app.post("/agora/registre/<int:rid>")
def registre_maj(rid):
    e = etat()
    from moteur import animation as AN
    x = next((r for r in AN.registre(e) if r["id"] == rid), None)
    if not x:
        abort(404)
    if request.form.get("valider_instance"):
        d = AN.valider_en_instance(e, rid, request.form.get("instance", ""), request.form.get("date") or E.maintenant()[:10],
                                   request.form.get("libelle_decision", ""))
        if d:
            E.enregistrer(e, f"Registre : élément {rid} validé par {d['origine']} (décision {d['id']})", auteur())
        return redirect(url_for("registre", _anchor=f"r-{rid}"))
    statut = request.form.get("statut")
    if statut in AN.TYPES_REGISTRE[x["type"]][1] and statut != "Retenue par l'instance":
        x["statut"] = statut
    for k in ("responsable", "echeance"):
        if k in request.form:
            x[k] = request.form[k].strip()[:120]
    E.enregistrer(e, f"Registre : élément {rid} mis à jour", auteur())
    return redirect(url_for("registre", _anchor=f"r-{rid}"))


@app.post("/agora/proposition")
def proposition():
    e = etat()
    e["propositions"].append({"id": E.prochain_id(e["propositions"]), "titre": request.form["titre"],
                              "porteur": request.form.get("porteur", ""), "echeance": request.form.get("echeance", ""),
                              "conditions": request.form.get("conditions", ""), "statut": request.form.get("statut", "proposition"),
                              "scenario": request.form.get("scenario", ""), "seance": int(request.form.get("seance") or 0),
                              "date": E.maintenant()[:10]})
    E.enregistrer(e, f"Proposition ajoutée : {request.form['titre']}")
    return redirect(request.form.get("retour") or url_for("registre"))


@app.post("/agora/proposition/<int:pid>")
def maj_proposition(pid):
    e = etat()
    p = next((x for x in e["propositions"] if x["id"] == pid), None)
    if p:
        p["statut"] = request.form.get("statut", p["statut"])
        E.enregistrer(e, f"Proposition {pid} : {p['statut']}")
    return redirect(url_for("registre"))


@app.post("/agora/enjeu")
def enjeu():
    e = etat()
    if request.form.get("id"):
        x = next((x for x in e["enjeux"] if x["id"] == request.form["id"]), None)
        if x:
            x["statut"] = request.form.get("statut", x["statut"])
            x["instance"] = request.form.get("instance", x.get("instance", ""))
    else:
        e["enjeux"].append({"id": f"E{len(e['enjeux']) + 1}", "libelle": request.form["libelle"], "statut": "propose", "instance": ""})
    E.enregistrer(e, "Registre des enjeux mis à jour")
    return redirect(request.form.get("retour") or url_for("registre"))


@app.route("/agora/seance/<int:sid>/synthese", methods=["GET", "POST"])
def synthese(sid):
    e = etat()
    se = next((s for s in e["seances"] if s["id"] == sid), None)
    if not se:
        abort(404)
    if request.method == "POST":
        se["notes"] = request.form.get("notes", "")
        if request.form.get("valider"):
            se["compte_rendu_valide"], se["statut"] = True, "terminee"
        E.enregistrer(e, f"Compte rendu de la séance {sid} {'validé' if se['compte_rendu_valide'] else 'modifié'}")
        return redirect(url_for("synthese", sid=sid))
    calc = service.calculer(D(), e)
    atelier = next((a for a in textes.ATELIERS if a["id"] == se["type"]), None)
    cartes = service.cartes(calc, e, "esp", se["scenarios"] + [s["id"] for s in e["scenarios"] if s.get("seance") == sid])
    return render_template("agora_synthese.html", page="seance", espace="agora", e=e, se=se, atelier=atelier, cartes=cartes,
                           demarche=etape_demarche(e), variantes=[s for s in e["scenarios"] if s.get("seance") == sid],
                           props=[p for p in e["propositions"] if p.get("seance") == sid],
                           contest=[c for c in e["contestations"] if c["date"] >= se["date"]])


# =============================================================================================
# ANALYSE
# =============================================================================================
@app.route("/analyse")
def projet():
    """Ancienne entrée de l'Analyse : redirige vers 0. Cadrage (page en double supprimée le 28/12/2026)."""
    return redirect(url_for("phase", n=0))


LIBELLES_DONNEES = {"capex_expl": "investissement par exploitation (€)", "capex_ha": "investissement (€/ha)", "capex_m3": "investissement (€/m³)",
                    "capex_total": "investissement total (€)", "om_ha": "entretien (€/ha/an)", "om_m3": "fonctionnement (€/m³)",
                    "duree": "durée de vie (ans)", "reduction_v95": "réduction du besoin (part)", "efficience_cible": "efficience cible",
                    "baisse_ymax": "baisse du rendement maximal (part)", "hausse_y0": "hausse du rendement en sec (part)",
                    "adoption": "adoption (part)", "aide": "taux d'aide (part)", "deploiement": "déploiement (ans)", "volume_mm3": "volume (Mm³)",
                    "tarif_m3": "tarif (€/m³)", "substitution": "part substituée", "surcout_m3": "surcoût (€/m³)"}


def _nombre(txt):
    return float(str(txt).replace(" ", "").replace(" ", "").replace(",", "."))


@app.route("/analyse/donnees")
def donnees():
    return render_template("boussole_donnees.html", page="donnees", espace="boussole", e=etat(), formulaires=formulaires(),
                           message=request.args.get("message"), erreurs=request.args.getlist("erreur"))


@app.post("/analyse/referentiel")
def maj_referentiel():
    e = etat()
    r = e.setdefault("referentiel", {})
    for k in ("structure_porteuse", "date_typologie", "statut_typologie"):
        if k in request.form:
            r[k] = request.form[k].strip()
    for k in ("ougc", "masses_eau"):
        if k in request.form:
            r[k] = [x.strip() for x in request.form[k].split(";") if x.strip()]
    E.enregistrer(e, "Référentiel du PTGE modifié")
    return redirect(url_for("donnees", message="Référentiel enregistré."))


def _appliquer_ligne(e, cle, valeur, statut, source):
    """Une donnée importée ou saisie : hypothèse (clé du registre des hypothèses) ou levier (levier.<id>.<bloc>.<clé>)."""
    if cle.startswith("levier."):
        _, lid, bloc, k = cle.split(".", 3)
        lev = next((l for l in D()["leviers"] if l["id"] == lid), None)
        if lev is None or bloc not in ("couts", "effet", "parametres") or k not in (lev.get(bloc) or {}):
            raise ValueError(f"levier ou donnée inconnue : {cle}")
        x = e.setdefault("leviers_locaux", {}).setdefault(lid, {})
        x.setdefault(bloc, {})[k] = _nombre(valeur)
        x["statut"], x["source"] = statut or "locale", source
    else:
        if not any(h["cle"] == cle for h in D()["hypotheses"]):
            raise ValueError(f"hypothèse inconnue : {cle}")
        e["valeurs"][cle] = _nombre(valeur)
        e.setdefault("statuts_valeurs", {})[cle] = statut or "locale"
        e.setdefault("sources_valeurs", {})[cle] = source


@app.post("/analyse/importer")
def importer():
    e = etat()
    f = request.files.get("fichier")
    if not f:
        return redirect(url_for("donnees", message="Aucun fichier."))
    texte = f.read().decode("utf-8-sig", errors="replace")
    ok, erreurs = 0, []
    for i, l in enumerate(csv.DictReader(io.StringIO(texte), delimiter=";"), start=2):
        try:
            if not (l.get("cle") or "").strip() or (l.get("valeur") or "").strip() == "":
                continue
            _appliquer_ligne(e, l["cle"].strip(), l["valeur"], (l.get("statut") or "").strip(), (l.get("source") or "").strip())
            ok += 1
        except (ValueError, KeyError) as x:
            erreurs.append(f"ligne {i} : {x}")
    if ok:
        E.enregistrer(e, f"Import de {ok} données ({f.filename})")
    return redirect(url_for("donnees", message=f"{ok} données importées, {len(erreurs)} lignes refusées.", erreur=erreurs[:20]))


@app.route("/analyse/modele_import.csv")
def modele_import():
    """Modèle d'import prérempli avec les valeurs en vigueur (hypothèses et leviers)."""
    e = etat()
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(["cle", "valeur", "statut", "source", "libelle"])
    for h in D()["hypotheses"]:
        if isinstance(h.get("valeur"), (int, float)):
            w.writerow([h["cle"], e["valeurs"].get(h["cle"], h["valeur"]), e.get("statuts_valeurs", {}).get(h["cle"], h["statut"]),
                        e.get("sources_valeurs", {}).get(h["cle"], h.get("source", "")), h["libelle"]])
    for l in D()["leviers"]:
        for bloc in ("couts", "effet", "parametres"):
            for k, v in (l.get(bloc) or {}).items():
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    w.writerow([f"levier.{l['id']}.{bloc}.{k}", v, l.get("statut", ""), l.get("source", ""),
                                f"{l['libelle']} – {LIBELLES_DONNEES.get(k, k)}"])
    return send_file(io.BytesIO(out.getvalue().encode("utf-8-sig")), as_attachment=True, mimetype="text/csv",
                     download_name=f"territeau_{D().get('id')}_donnees.csv")


@app.route("/analyse/leviers")
def leviers():
    e = etat()
    brut = donnees_brutes((D().get("_grist") or {}).get("jeu") or D().get("id"))
    origine = {l["id"]: {b: l.get(b) or {} for b in ("couts", "effet", "parametres")} for l in brut["leviers"]}
    return render_template("boussole_leviers.html", page="leviers", espace="boussole", e=e, leviers=D()["leviers"],
                           locaux=e.get("leviers_locaux", {}), origine=origine, LIBELLES=LIBELLES_DONNEES,
                           ouvert=request.args.get("ouvert"), message=request.args.get("message"))


@app.post("/analyse/levier")
def maj_levier():
    e = etat()
    lid = request.form["id"]
    lien = lien_grist()
    if lien:
        if request.form.get("retablir"):
            return redirect(url_for("leviers", ouvert=lid, message="Dans le référentiel, une valeur locale ne s'efface pas : "
                                    "la personne habilitée à valider la passe à « obsolète » dans Grist."))
        st, src = request.form.get("statut", "locale"), request.form.get("source", "")
        lev = next(l for l in D()["leviers"] if l["id"] == lid)
        try:
            jetons_form = json.loads(request.form.get("jetons") or "{}")
        except ValueError:
            jetons_form = {}
        faits, conflits = [], []
        for cle, val in request.form.items():
            if "__" not in cle or not val.strip():
                continue
            bloc, k = cle.split("__", 1)
            v = _nombre(val)
            if (lev.get(bloc) or {}).get(k) == v:
                continue                 # inchangée : rien à écrire
            cj = f"lev:{lid}.{bloc}.{k}"
            try:
                res = GC.ecrire_levier(referentiel_grist(), lien["ptge_id"], lid, bloc, k, v, STATUT_GRIST.get(st, "locale"), src, auteur(),
                                       # jeton de la page affichée (ligne absente si elle n'existait pas à l'affichage)
                                       jetons_form.get(cj, "absente") if "jetons" in request.form
                                       else D()["_grist"]["jetons"].get(cj, "absente"), lien["droits"])
            except (GC.Refus, ErreurGrist, LookupError) as x:
                return redirect(url_for("leviers", ouvert=lid, message=f"Non enregistré dans Grist : {x}"))
            if res["statut"] == "conflit":
                conflits.append(f"{LIBELLES_DONNEES.get(k, k)} (valeur actuelle dans Grist : {res['actuelle']}, par {res['auteur'] or 'inconnu'})")
                continue
            _apres_ecriture_grist(cj, res, levier=(lid, bloc, k, v), statut=st, source=src)
            x = e.setdefault("leviers_locaux", {}).setdefault(lid, {})
            x.setdefault(bloc, {})[k] = v
            x["statut"], x["source"] = st, src
            faits.append(f"{LIBELLES_DONNEES.get(k, k)} = {v}")
        if faits:
            E.enregistrer(e, f"Levier {lid} enregistré dans Grist : " + ", ".join(faits), auteur())
        msg = (f"Enregistré dans Grist : {', '.join(faits)}." if faits else "Aucune valeur modifiée.")
        if conflits:
            msg += " Conflit, non enregistré (valeur modifiée par ailleurs depuis l'ouverture) : " + " ; ".join(conflits) + ". Rechargez la page."
        return redirect(url_for("leviers", ouvert=lid, message=msg))
    if request.form.get("retablir"):
        e.get("leviers_locaux", {}).pop(lid, None)
        E.enregistrer(e, f"Levier {lid} : valeurs d'origine rétablies")
        return redirect(url_for("leviers", ouvert=lid))
    x = {"statut": request.form.get("statut", "locale"), "source": request.form.get("source", "")}
    for cle, val in request.form.items():
        if "__" in cle and val.strip():
            bloc, k = cle.split("__", 1)
            x.setdefault(bloc, {})[k] = _nombre(val)
    if any(b in x for b in ("couts", "effet", "parametres")):
        e.setdefault("leviers_locaux", {})[lid] = x
    else:
        e.get("leviers_locaux", {}).pop(lid, None)
    E.enregistrer(e, f"Données locales du levier {lid}")
    return redirect(url_for("leviers", ouvert=lid))


@app.route("/analyse/diagnostic")
def diagnostic():
    e = etat()
    calc = service.calculer(D(), e)
    act = calc["actuel"]["annees"]["mediane"]
    types = list(act["types"].values())
    tot_va = sum(t["va"] * t["n"] for t in types) or 1
    dep = []
    for t in types:
        irr = sum(l["produit"] for l in t["lignes"] if l["irrigue"])
        dep.append({"court": t["court"], "nom": t["nom"], "n": t["n"], "part_va": t["va"] * t["n"] / tot_va * 100,
                    "part_irrigue": irr / t["produit"] * 100 if t["produit"] else 0, "revenu": t["revenu"],
                    "seuil": t["seuil_revenu"], "vm": t["valeur_marginale"],
                    "revenu_sec10": calc["actuel"]["annees"]["seche10"]["types"][[k for k, v in act["types"].items() if v is t][0]]["revenu"]})
    critiques = []
    for k, t in act["types"].items():
        s10 = calc["actuel"]["annees"]["seche10"]["types"][k]
        ref = calc["res"]["S0"]["annees"]["mediane"]["types"][k]
        motifs = []
        irr = sum(l["produit"] for l in t["lignes"] if l["irrigue"])
        if t["produit"] and irr / t["produit"] > 0.5:
            motifs.append("plus de la moitié du produit vient des cultures irriguées")
        if s10["sous_seuil"]:
            motifs.append("sous le seuil de revenu une année sèche sur dix")
        if ref["sous_seuil"] and not t["sous_seuil"]:
            motifs.append("passe sous le seuil dans la référence sans PTGE")
        if t["valeur_marginale"] > 0.2:
            motifs.append(f"forte valeur du m³ ({t['valeur_marginale']:.2f} €/m³)")
        if (next(x for x in D()["types"] if x["id"] == k)["annuites"] / max(t["ebe"], 1)) > 0.45:
            motifs.append("capacité financière limitée (annuités > 45 % de l'EBE)")
        if motifs:
            critiques.append({"court": t["court"], "n": t["n"], "motifs": motifs})
    g_dep = graphique("bar", [d["court"] for d in dep], [
        {"label": "Part du produit issue de l'irrigation (%)", "data": [round(d["part_irrigue"], 1) for d in dep], "backgroundColor": "#000091"},
        {"label": "Part de la VA agricole du territoire (%)", "data": [round(d["part_va"], 1) for d in dep], "backgroundColor": "#C3992A"}], ratio=2.4)
    fil = calc["actuel"]["annees"]["mediane"]["filieres"]
    h = calc["actuel"]["annees"]["mediane"]["hydro"]
    return render_template("boussole_diagnostic.html", page="diagnostic", espace="boussole", e=e, dep=dep, critiques=critiques,
                           g_dep=g_dep, fil=fil, h=h, calc=calc, sbs=service.zoom_sous_bassins(calc, "S0", "mediane"),
                           act_sbs=calc["actuel"]["annees"]["mediane"]["sous_bassins"])


PERIMETRES = os.path.join(ICI, "donnees", "perimetres")
RPG = os.path.join(ICI, "donnees", "rpg")
RA2020 = os.path.join(ICI, "donnees", "ra2020")
CROPWAT = os.path.join(ICI, "donnees", "cropwat")


def perimetre_conf(ident="garonne_amont"):
    with open(os.path.join(PERIMETRES, ident + ".json"), encoding="utf-8") as f:
        return json.load(f)


@app.route("/analyse/carte")
def carte():
    """Ancienne page carte : la carte est dans 1. Année zéro (page en double supprimée le 28/12/2026)."""
    return redirect(url_for("phase", n=1) + "#t-carte")


def contexte_carte():
    """Données de la carte du territoire (périmètre Sandre, communes, RPG, RA 2020, besoins) ; None sans cartographie."""
    if not os.path.isfile(os.path.join(PERIMETRES, D().get("id", "gabarit") + ".geojson")):
        return None
    conf = perimetre_conf(D().get("id"))
    with open(os.path.join(PERIMETRES, conf["id"] + ".geojson"), encoding="utf-8") as f:
        geo = json.load(f)
    sbs = [x["properties"] for x in geo["features"] if x["properties"]["nature"] == "sous_bassin"]
    per = {x["properties"]["code"]: x["properties"] for x in geo["features"] if x["properties"]["nature"] == "perimetre"}
    with open(os.path.join(PERIMETRES, conf["id"] + "_communes.csv"), encoding="utf-8") as f:
        com = list(csv.DictReader(f, delimiter=";"))
    nb = {"elargi": len(com), "strict": sum(1 for c in com if float(c["part_strict"]) >= 0.01),
          "strict50": sum(1 for c in com if float(c["part_strict"]) >= 0.5)}
    rpg = sorted(f for f in os.listdir(RPG) if f.startswith(conf["id"] + "_") and f.endswith("_communes.json")) if os.path.isdir(RPG) else []
    rpg_fichier = rpg[-1] if rpg else None          # année la plus récente disponible
    rpg_sb = None
    if rpg_fichier:
        with open(os.path.join(RPG, rpg_fichier.replace("_communes", "_sous_bassins")), encoding="utf-8") as f:
            rpg_sb = json.load(f)
    irr_fichier = conf["id"] + "_irrigation.json"
    irr = None
    if os.path.isfile(os.path.join(RA2020, irr_fichier)):
        with open(os.path.join(RA2020, irr_fichier), encoding="utf-8") as f:
            irr = json.load(f)
    bes_fichier = conf["id"] + "_besoins.json"
    bes = None
    if os.path.isfile(os.path.join(CROPWAT, bes_fichier)):
        with open(os.path.join(CROPWAT, bes_fichier), encoding="utf-8") as f:
            bes = json.load(f)
        bes.pop("communes", None)                   # le détail communal est chargé par la carte, pas par le gabarit
    return dict(conf=conf, sbs=sbs, per=per, nb=nb, rpg_fichier=rpg_fichier, rpg_sb=rpg_sb, irr=irr,
                irr_fichier=irr_fichier if irr else None, bes=bes, bes_fichier=bes_fichier if bes else None)


@app.route("/donnees/perimetre/<fichier>")
def perimetre_geojson(fichier):
    """Fichiers cartographiques servis à la page carte (périmètres, agrégats RPG)."""
    if os.path.basename(fichier) != fichier:
        abort(404)
    if fichier.startswith("PTGE") and fichier.endswith(".geojson"):   # contours Gest'eau (outils/perimetres_gesteau.py)
        dossier, mime = os.path.join(PERIMETRES, "gesteau"), "application/geo+json"
    elif fichier.endswith(".geojson"):
        dossier, mime = PERIMETRES, "application/geo+json"
    elif fichier.endswith(("_communes.json", "_sous_bassins.json")):
        dossier, mime = RPG, "application/json"
    elif fichier.endswith("_irrigation.json"):
        dossier, mime = RA2020, "application/json"
    elif fichier.endswith("_besoins.json"):
        dossier, mime = CROPWAT, "application/json"
    else:
        abort(404)
    chemin = os.path.join(dossier, fichier)
    if not os.path.isfile(chemin):
        abort(404)
    return send_file(chemin, mimetype=mime, max_age=3600)


@app.route("/analyse/typologie")
def typologie():
    """Ancienne page typologie : les fiches des types sont dans 1. Année zéro (page en double supprimée le 28/12/2026)."""
    return redirect(url_for("phase", n=1) + "#t-types")


@app.route("/analyse/hypotheses")
def hypotheses():
    """Ancienne page hypothèses : elles sont dans l'espace « Données et hypothèses » de l'Agora (29/12/2026)."""
    m = request.args.get("message")
    return redirect(url_for("phase", n=7, message=m) if m else url_for("phase", n=7))


_TRAJ_SP: dict = {}


def trajectoire_sans_projet(e: dict) -> dict:
    """Agora, étape 3 (29/12/2026) : le scénario sans projet de l'année zéro à l'horizon (2025, 2030, 2040, 2050), avec les
    hypothèses de la référence. Graphiques : besoin des cultures, prélèvement d'irrigation, VA agricole, VA des filières ;
    prélèvements par usage et prélèvement agricole par sous-bassin, aujourd'hui et à l'horizon. Tout est simulé par TERRITEAU."""
    yrs = [2025, 2030, 2040, 2050]
    cle = json.dumps([D().get("id"), e.get("reference"), e.get("valeurs"), [(t["id"], t["nombre"]) for t in D()["types"]]], sort_keys=True, default=str)
    if cle not in _TRAJ_SP:
        ctx = S.contexte(D(), e.get("valeurs"), e["reference"])
        pts = []
        for y in yrs:
            r = S.simuler(ctx, {"id": "S0", "leviers": {}}, horizon=str(y))
            hy = r["annees"]["mediane"]["hydro"]
            pts.append({"besoin": r["esp"]["besoin_v95"], "preleve": r["esp"]["preleve_agri"], "va": r["esp"]["va"], "va_fil": r["esp"]["va_filieres"],
                        "aep": hy.get("aep") or 0, "ind": hy.get("industrie") or 0, "irr_med": hy.get("preleve_agri") or 0,
                        "sb": {k: (v["nom"], v["preleve"]) for k, v in r["annees"]["mediane"]["sous_bassins"].items()}})
        if len(_TRAJ_SP) > 30:
            _TRAJ_SP.clear()
        _TRAJ_SP[cle] = pts
    pts = _TRAJ_SP[cle]
    lab = [str(y) for y in yrs]
    hz = e["reference"].get("horizon", "2050")
    fin = pts[yrs.index(int(hz))] if int(hz) in yrs else pts[-1]

    def ligne(k, titre, coul, div=1e6):
        return graphique("line", lab, [{"label": titre, "data": [round(p[k] / div, 2) for p in pts], "borderColor": coul, "backgroundColor": coul, "tension": 0.2}],
                         titre_y=titre, legende=False, ratio=1.5)
    sbs = list(pts[0]["sb"])
    return {
        "besoin": ligne("besoin", "Mm³/an", "#18753C"), "preleve": ligne("preleve", "Mm³/an", "#000091"),
        "va": ligne("va", "M€/an", "#C3992A"), "va_fil": ligne("va_fil", "M€/an", "#A558A0"),
        "usages": graphique("bar", ["Aujourd'hui (2025)", f"Sans projet {hz}"], [
            {"label": "Irrigation", "data": [round(pts[0]["irr_med"] / 1e6, 2), round(fin["irr_med"] / 1e6, 2)], "backgroundColor": "#18753C"},
            {"label": "Eau potable", "data": [round(pts[0]["aep"] / 1e6, 2), round(fin["aep"] / 1e6, 2)], "backgroundColor": "#000091"},
            {"label": "Industrie", "data": [round(pts[0]["ind"] / 1e6, 2), round(fin["ind"] / 1e6, 2)], "backgroundColor": "#C3992A"}],
            empile=True, titre_y="Mm³ prélevés (année médiane)", ratio=1.3, zero=True),
        "sous_bassins": graphique("bar", [pts[0]["sb"][k][0].split(" (")[0] for k in sbs], [
            {"label": "Aujourd'hui (2025)", "data": [round(pts[0]["sb"][k][1] / 1e6, 2) for k in sbs], "backgroundColor": "#929292"},
            {"label": f"Sans projet {hz}", "data": [round(fin["sb"].get(k, ("", 0))[1] / 1e6, 2) for k in sbs], "backgroundColor": "#000091"}],
            titre_y="Mm³ prélevés pour l'irrigation", ratio=1.3, zero=True),
        "horizon": hz,
    }


def graphe_trajectoires(e):
    """Valeur ajoutée de la référence sans projet selon les trois trajectoires climatiques (2025 à 2050)."""
    yrs = [2025, 2030, 2040, 2050]
    traj = []
    for i, (cid, lib) in enumerate((("limite", "Réchauffement limité"), ("central", "Trajectoire centrale"), ("stress", "Stress climatique"))):
        vals = []
        for y in yrs:
            ctx = S.contexte(D(), e.get("valeurs"), dict(e["reference"], climat=cid))
            r = S.simuler(ctx, {"id": "S0", "leviers": {}}, horizon=str(y))
            vals.append(round((r["esp"]["va"] + r["esp"]["va_filieres"]) / 1e6, 2))
        traj.append({"label": lib, "data": vals, "borderColor": PALETTE[i], "backgroundColor": PALETTE[i], "tension": 0.2,
                     "borderDash": [] if cid == e["reference"]["climat"] else [6, 4]})
    return graphique("line", [str(y) for y in yrs], traj, titre_y="VA agriculture + filières (M€/an)", ratio=1.7)


STATUT_GRIST = {"observee": "observée", "locale": "locale", "regionale": "régionale", "nationale": "nationale",
                "estimation": "estimation", "manquante": "manquante"}


def _apres_ecriture_grist(cle_jeton: str, res: dict, valeurs: dict = None, levier: tuple = None, statut="locale", source=""):
    """Met à jour le cache du PTGE ouvert après une écriture réussie (sans relire tout Grist)."""
    gr = D()["_grist"]
    gr["jetons"][cle_jeton] = res["jeton"]
    gr["provenance"][cle_jeton] = {"origine": "Grist (valeur locale)", "statut": res["statut_validation"], "version": res["version"],
                                   "auteur": auteur()}
    if valeurs is not None:
        gr["valeurs"][cle_jeton[4:]] = valeurs
    if levier:
        lid, bloc, k, v = levier
        x = gr["leviers_locaux"].setdefault(lid, {})
        x.setdefault(bloc, {})[k] = v
        x["statut"], x["source"] = statut, source


@app.post("/analyse/hypotheses")
def maj_hypothese():
    e = etat()
    suite = request.form.get("suite")
    page = (lambda **kw: _suite_sure(suite) + ("?message=" + quote(kw["message"]) if kw.get("message") else "")) if suite else (lambda **kw: url_for("phase", n=7, **kw))
    cle = request.form["cle"]
    lien = lien_grist()
    if lien:
        retour = page() + "#h-" + cle.replace(".", "-")
        if request.form.get("retablir"):
            return redirect(page(message="Dans le référentiel, une valeur locale ne s'efface pas : la personne "
                                    "habilitée à valider la passe à « obsolète » dans Grist, et la référence s'applique de nouveau.") + "#h-" + cle.replace(".", "-"))
        v = float(request.form["valeur"].replace(",", ".").replace(" ", ""))
        st, src = request.form.get("statut", "locale"), request.form.get("source", "")
        h = next((x for x in D()["hypotheses"] if x["cle"] == cle), {})
        try:
            res = GC.ecrire_hypothese(referentiel_grist(), lien["ptge_id"], cle, v, STATUT_GRIST.get(st, "locale"), src, auteur(),
                                      request.form.get("jeton") or D()["_grist"]["jetons"].get("hyp:" + cle), lien["droits"], h.get("unite", ""))
        except (GC.Refus, ErreurGrist) as x:
            return redirect(page(message=f"Non enregistré dans Grist : {x}") + "#h-" + cle.replace(".", "-"))
        if res["statut"] == "conflit":
            return redirect(page(message=(
                f"Conflit : cette valeur a été modifiée par ailleurs depuis l'ouverture de la page (valeur actuelle dans Grist : "
                f"{res['actuelle']}, par {res['auteur'] or 'inconnu'}, statut {res['statut_validation'] or '–'}). Votre saisie ({v}) "
                "n'a pas été enregistrée : rechargez la page, vérifiez, puis saisissez de nouveau si besoin.")) + "#h-" + cle.replace(".", "-"))
        _apres_ecriture_grist("hyp:" + cle, res, {"valeur": v, "statut": st, "source": src})
        e["valeurs"][cle] = v
        e.setdefault("statuts_valeurs", {})[cle] = st
        e.setdefault("sources_valeurs", {})[cle] = src
        E.enregistrer(e, f"Valeur locale enregistrée dans Grist : {cle} = {v} ({res['action']})", auteur())
        return redirect(page(message=f"Enregistré dans Grist : {res['action']}, statut « {res['statut_validation']} ».") + "#h-" + cle.replace(".", "-"))
    if request.form.get("retablir"):
        e["valeurs"].pop(cle, None)
        e.setdefault("statuts_valeurs", {}).pop(cle, None)
        E.enregistrer(e, f"Valeur par défaut rétablie : {cle}")
    else:
        v = float(request.form["valeur"].replace(",", "."))
        e["valeurs"][cle] = v
        e.setdefault("statuts_valeurs", {})[cle] = request.form.get("statut", "locale")
        e.setdefault("sources_valeurs", {})[cle] = request.form.get("source", "")
        E.enregistrer(e, f"Valeur locale saisie : {cle} = {v}")
    return redirect(page() + "#h-" + cle.replace(".", "-"))


@app.post("/analyse/reference")
def maj_reference():
    e = etat()
    for k in ("climat", "marche", "intrants", "adaptation", "structures", "horizon", "regle", "cadre", "allocation"):
        if request.form.get(k):
            e["reference"][k] = request.form[k]
    az = request.form.get("annee_zero", "").strip()   # 29/12/2026 : l'année zéro se règle aussi à l'étape 3
    if az.isdigit() and 2020 <= int(az) <= 2045:
        e["reference"]["annee_zero"] = int(az)
    E.enregistrer(e, "Paramètres de la référence modifiés")
    return redirect(_suite_sure(request.form["suite"]) if request.form.get("suite") else url_for("phase", n=2))


@app.route("/analyse/scenarios")
def scenarios():
    e = etat()
    calc = service.calculer(D(), e)
    return render_template("boussole_scenarios.html", page="scenarios", espace="boussole", e=e, leviers=D()["leviers"],
                           scenarios=service.scenarios_ordonnes(e), calc=calc, edit=request.args.get("edit"), seances=e.get("seances") or [])


@app.post("/analyse/scenario")
def maj_scenario():
    e = etat()
    sid = request.form.get("id") or f"S{E.prochain_id([{'id': int(s['id'][1:])} for s in e['scenarios'] if s['id'][1:].isdigit()])}"
    sc = next((s for s in e["scenarios"] if s["id"] == sid), None)
    if sc and sc.get("origine") == "programme":   # donnée du PTGE (livrable → Grist) : se corrige dans Grist
        return redirect(url_for("scenarios"))
    if request.form.get("supprimer") and sc and sid != "S0":
        e["scenarios"].remove(sc)
        E.enregistrer(e, f"Scénario {sid} supprimé")
        return redirect(url_for("scenarios"))
    if not sc:
        sc = {"id": sid, "origine": "boussole", "statut": "propose", "leviers": {}, "cree_ptge": True}
        e["scenarios"].append(sc)
    sc["nom"] = request.form.get("nom") or sid
    sc["description"] = request.form.get("description", "")
    sc["ajustement_vp_pct"] = float(request.form.get("ajustement_vp_pct") or 0)
    if sid != "S0" and "nom" in request.form and request.form.get("description") is not None:   # formulaire de paramétrage
        if request.form.get("en_seance"):
            sc["origine"], sc["cree_atelier"] = "agora", True
            sc["seance"] = int(request.form.get("seance") or 0) or sc.get("seance")
        elif sc.get("origine") == "agora":
            sc["origine"] = "boussole"
    if sc.get("origine") == "agora" and request.form.get("verifier"):
        sc["statut"] = "verifie"
    lev = {}
    for l in D()["leviers"]:
        if request.form.get(f"on_{l['id']}"):
            p = {}
            for k, v0 in l["parametres"].items():
                raw = request.form.get(f"{l['id']}__{k}")
                if isinstance(v0, list):
                    p[k] = request.form.getlist(f"{l['id']}__{k}")
                elif isinstance(v0, bool):
                    p[k] = bool(raw)
                elif isinstance(v0, str):
                    p[k] = raw or v0
                elif raw not in (None, ""):
                    x = float(raw.replace(",", "."))
                    p[k] = x / 100.0 if k in ("adoption", "aide", "substitution") else x
            lev[l["id"]] = p
    if sid != "S0":
        sc["leviers"] = lev
        sc["actions_programme"] = request.form.getlist("actions_programme")
        if lien_grist():
            _scenario_vers_grist(sc)
    E.enregistrer(e, f"Scénario {sid} enregistré")
    return redirect(url_for("scenarios"))


@app.route("/analyse/analyses")
def analyses():
    """Ancienne page « Résultats et comparaison » (supprimée le 28/12/2026) : son contenu est dans 4. Analyse économique et
    financière (blocs eau, acteurs, coût public, sensibilité) et 5. Autres effets (multicritère)."""
    onglet = request.args.get("onglet", "hydrologie")
    if onglet == "amc":
        return redirect(url_for("phase", n=5) + "#t-matrice")
    bloc = {"hydrologie": "eau", "exploitations": "acteurs", "territoire": "acteurs", "financier": "public",
            "sensibilite": "sensibilite"}.get(onglet, "eau")
    sc = request.args.get("scenario")
    return redirect(url_for("phase", n=4, bloc=bloc, focus=sc) if sc else url_for("phase", n=4, bloc=bloc))


@app.post("/analyse/cadrage")
def maj_cadrage():
    """Année zéro (paramétrable par PTGE) et coût de l'étude économique (proportionnalité, guide p. 40-41)."""
    e = etat()
    az = request.form.get("annee_zero", "").strip()
    if az.isdigit() and 2020 <= int(az) <= 2045:
        e["reference"]["annee_zero"] = int(az)
    if "cout_etude" in request.form:
        ce = request.form.get("cout_etude", "").replace(" ", "").replace(",", ".")
        e["cout_etude"] = float(ce) if ce else None
    E.enregistrer(e, f"Cadrage : année zéro {e['reference'].get('annee_zero', S.ANNEE_DEBUT_ANALYSE)}, coût de l'étude {e['cout_etude'] or 'non renseigné'}", auteur())
    return redirect(url_for("phase", n=0))


# ------------------------------------------------------------------------------------------- Agora, étape 1 : cadrage (29/12/2026)
def _cadrage_local(e: dict, cle: str) -> list:
    e.setdefault("cadrage", {})
    return e["cadrage"].setdefault(cle, [])


def _retour_cadrage(ancre: str, message: str = ""):
    return redirect(url_for("phase", n=0, message=message or None, _anchor=ancre))


REFUS_GRIST = "Grist a refusé l'enregistrement (droits du compte ou ligne validée, qui se remplace par une nouvelle version) : rien n'a été modifié."


@app.post("/analyse/cadrage/acteur")
def maj_acteur():
    """Acteurs concernés : ajouter, modifier, désactiver ou réactiver, importer une famille de l'annuaire national."""
    from moteur import cadrage as CA, boite_outils as BO
    act, rid = request.form.get("action", "ajouter"), request.form.get("rid", "")
    if act == "importer":
        x = next((y for y in CA.annuaire_proposable(BO.ANNUAIRE) if y["cle"] == request.form.get("cle")), None)
        if not x:
            return _retour_cadrage("t-acteurs")
        a = {"organisme": x["organisme"], "categorie": x["categorie"], "usage": "", "territoire": "", "role": x["role"],
             "source": "Annuaire national TERRITEAU (famille d'organismes) : nom exact de la structure à préciser", "actif": True}
    elif act in ("desactiver", "reactiver"):
        a = {"actif": act == "reactiver"}
    else:
        a = CA.acteur_depuis_formulaire(request.form)
        if not a["organisme"]:
            return _retour_cadrage("t-acteurs", "Indiquez le nom de la structure.")
    if rid.startswith("g") and rid[1:].isdigit():
        champs = {"Actif": a["actif"]} if act in ("desactiver", "reactiver") else CA.acteur_vers_grist(a)
        ok = grist_ptge("Acteurs_locaux", modifier=(int(rid[1:]), champs))
    elif act in ("ajouter", "importer"):
        ok = grist_ptge("Acteurs_locaux", ajout=CA.acteur_vers_grist(a))
    else:
        ok = None
    if ok is False:
        return _retour_cadrage("t-acteurs", REFUS_GRIST)
    if ok is None:
        e = etat()
        loc = _cadrage_local(e, "acteurs")
        if rid.isdigit() and int(rid) < len(loc):
            loc[int(rid)].update(a)
        elif act in ("ajouter", "importer"):
            loc.append(a)
        E.enregistrer(e, f"Cadrage : acteur {a.get('organisme') or rid} ({act})", auteur())
    return _retour_cadrage("t-acteurs")


@app.post("/analyse/cadrage/objectif")
def maj_objectif():
    """Objectifs du PTGE : retenir un objectif proposé, ajouter, modifier ou retirer (« obsolète », jamais supprimé)."""
    from moteur import cadrage as CA
    act, rid = request.form.get("action", "ajouter"), request.form.get("rid", "")
    if act == "retenir" and rid.startswith("d") and rid[1:].isdigit() and int(rid[1:]) < len(CA.OBJECTIFS_DEFAUT):
        t, ind = CA.OBJECTIFS_DEFAUT[int(rid[1:])]
        o = {"intitule": t, "description": "", "indicateur": ind, "unite": "", "valeur_initiale": None, "cible": None, "echeance": None,
             "retenu": True, "ordre": int(rid[1:]) + 1}
        rid = ""
        act = "ajouter"
    elif act == "retirer":
        o = {"statut": "obsolète"}
    else:
        o = CA.objectif_depuis_formulaire(request.form)
        if not o["intitule"]:
            return _retour_cadrage("t-objectifs", "Indiquez l'intitulé de l'objectif.")
    if rid.startswith("g") and rid[1:].isdigit():
        champs = {"Statut_validation": "obsolète"} if act == "retirer" else CA.objectif_vers_grist(o)
        ok = grist_ptge("Objectifs_PTGE", modifier=(int(rid[1:]), champs))
    elif act == "ajouter":
        ok = grist_ptge("Objectifs_PTGE", ajout=dict(CA.objectif_vers_grist(o), Ordre=o.get("ordre") or 50))
    else:
        ok = None
    if ok is False:
        return _retour_cadrage("t-objectifs", REFUS_GRIST)
    if ok is None:
        e = etat()
        loc = _cadrage_local(e, "objectifs")
        if rid.isdigit() and int(rid) < len(loc):
            loc[int(rid)].update(o)
        elif act == "ajouter":
            loc.append(dict(o, statut="à vérifier"))
        E.enregistrer(e, f"Cadrage : objectif {o.get('intitule') or rid} ({act})", auteur())
    return _retour_cadrage("t-objectifs")


@app.post("/analyse/cadrage/enjeux")
def maj_enjeux():
    """Enjeux prioritaires : retenus, rang facultatif, justification. Le registre local est recopié dans Grist à la première
    saisie si le PTGE y est relié (lignes « à vérifier », source reprise)."""
    from moteur import cadrage as CA
    e = etat()
    en = CA.enjeux(lignes_grist_ptge("Enjeux"), e)
    modifs = CA.lire_priorites(request.form, en["liste"])
    refus = 0
    for x in modifs:
        champs = {"Retenu": x["retenu"], "Priorite": x["priorite"], "Justification": x["justification"]}
        if en["lieu"] == "grist":
            ok = grist_ptge("Enjeux", modifier=(int(x["rid"][1:]), champs))
        else:
            ok = grist_ptge("Enjeux", ajout=dict(champs, Code=x["code"], Libelle=x["libelle"], Description=x.get("source") or x["description"]))
        if ok is False:
            refus += 1
        if ok is None or (ok and en["lieu"] != "grist"):
            loc = e.get("enjeux") or []
            if x["rid"].isdigit() and int(x["rid"]) < len(loc):
                loc[int(x["rid"])].update(retenu=x["retenu"], priorite=x["priorite"], justification=x["justification"])
    if modifs:
        E.enregistrer(e, f"Cadrage : {len(modifs)} enjeu(x) prioritaire(s) mis à jour", auteur())
    return _retour_cadrage("t-enjeux", REFUS_GRIST if refus else "")


@app.route("/analyse/cadrage/fiche")
def fiche_cadrage():
    """Livrable de l'étape 1 : fiche de cadrage imprimable (périmètre, acteurs, objectifs, enjeux prioritaires)."""
    return render_template("fiche_cadrage.html", page="phase", espace="boussole", **contexte_cadrage(etat()))


def contexte_cadrage(e: dict) -> dict:
    from moteur import cadrage as CA, boite_outils as BO
    conf = R._lire_perimetre(D().get("id", "")).get("conf") or {}
    return {"CAD": {"perimetre": CA.perimetre(g.ref, conf.get("sources") or []),
                    "acteurs": CA.acteurs(lignes_grist_ptge("Acteurs_locaux"), e),
                    "objectifs": CA.objectifs(lignes_grist_ptge("Objectifs_PTGE"), e),
                    "enjeux": CA.enjeux(lignes_grist_ptge("Enjeux"), e),
                    "annuaire": CA.annuaire_proposable(BO.ANNUAIRE), "categories": CA.CATEGORIES_ACTEUR,
                    "date": time.strftime("%d/%m/%Y")}}


# ------------------------------------------------------------------------------------------- Agora, étape 2 : état initial (29/12/2026)
def _ligne_type_grist(tid: str):
    lg = [r for r in (lignes_grist_ptge("Types_exploitation") or []) if r.get("Code") == tid]
    return max(lg, key=lambda r: (r.get("Version") or 0, r["id"])) if lg else None


@app.post("/analyse/types/<tid>/statut")
def maj_type_statut(tid):
    """« Supprimer » un type : statut « non utilisée », la ligne est conservée et le type sort du calcul (arbitrage du
    29/12/2026). « Réutiliser » le remet « à vérifier ». Grist si le type y est, sinon l'état local."""
    hors = request.form.get("action") == "non_utilise"
    r = _ligne_type_grist(tid)
    ok = grist_ptge("Types_exploitation", modifier=(r["id"], {"Statut_validation": "non utilisée" if hors else "à vérifier"})) if r else None
    if ok is False:
        return redirect(url_for("phase", n=1, message=REFUS_GRIST, _anchor="t-liste-types"))
    e = etat()
    nu = [x for x in (e.get("types_non_utilises") or []) if x != tid]
    if hors and ok is None:
        nu.append(tid)
    e["types_non_utilises"] = nu
    E.enregistrer(e, f"Exploitation type {tid} : {'non utilisée (retirée du calcul)' if hors else 'réutilisée'}", auteur())
    return redirect(url_for("phase", n=1, message=f"Type {tid} {'retiré du calcul (statut « non utilisée », ligne conservée)' if hors else 'remis dans le calcul'} : les résultats sont recalculés.",
                            _anchor="t-liste-types"))


@app.post("/analyse/types/<tid>/libelle")
def maj_type_libelle(tid):
    """Intitulé et description d'un type (sans effet sur le calcul)."""
    nom, recit = request.form.get("nom", "").strip()[:160], request.form.get("recit", "").strip()[:2000]
    r = _ligne_type_grist(tid)
    if r and nom and grist_ptge("Types_exploitation", modifier=(r["id"], {"Nom": nom})) is False:
        return redirect(url_for("phase", n=1, message=REFUS_GRIST, _anchor="t-liste-types"))
    e = etat()
    lib = dict(e.get("types_libelles") or {})
    lib[tid] = {k: v for k, v in (("nom", nom), ("recit", recit)) if v}
    e["types_libelles"] = lib
    E.enregistrer(e, f"Exploitation type {tid} : intitulé ou description modifié", auteur())
    return redirect(url_for("phase", n=1, _anchor="t-liste-types"))


@app.post("/analyse/etat-initial/ecart")
def maj_explication_ecart():
    """Explication de l'écart entre prélèvements simulés et déclarés : hypothèse textuelle du PTGE (Grist) ou état local."""
    txt = request.form.get("explication", "").strip()[:2000]
    ok = grist_ptge("Hypotheses", ajout={"Cle": "explication_ecart_prelevements", "Valeur_texte": txt, "Statut_donnee": "locale",
                                         "Source_detail": "Saisie TERRITEAU (Agora, état initial)", "Version": 1}) if txt else None
    if ok is False:
        return redirect(url_for("phase", n=1, message=REFUS_GRIST, _anchor="t-ecart"))
    e = etat()
    e["explication_ecart"] = txt
    E.enregistrer(e, "État initial : explication de l'écart simulé / déclaré", auteur())
    return redirect(url_for("phase", n=1, _anchor="t-ecart"))


# ------------------------------------------------------------------------------------------- Agora, étape 4 : futurs possibles (29/12/2026)
def _futurs_local(e: dict, cle: str) -> list:
    return e.setdefault("futurs", {}).setdefault(cle, [])


def _retour_futurs(ancre: str, message: str = ""):
    return redirect(url_for("phase", n=3, message=message or None, _anchor=ancre))


def _hypothese_texte(cle: str, defaut: str = "") -> str:
    hg = [r for r in (lignes_grist_ptge("Hypotheses") or []) if r.get("Cle") == cle and r.get("Statut_validation") not in ("obsolète", "rejeté")]
    return (max(hg, key=lambda r: r["id"]).get("Valeur_texte") or defaut) if hg else defaut


@app.post("/analyse/futurs/trajectoire")
def maj_trajectoire():
    """Trajectoires : ajouter, modifier, dupliquer (la copie garde le lien vers l'original), désactiver (« obsolète »)."""
    from moteur import futurs as FU
    act, rid = request.form.get("action", "ajouter"), request.form.get("rid", "")
    traj = FU.trajectoires(lignes_grist_ptge("Trajectoires"), etat())
    src = next((t for t in traj["lignes"] if t["rid"] == rid), None)
    if act == "dupliquer":
        if not src:
            return _retour_futurs("t-trajectoires", "Trajectoire introuvable.")
        t = {k: src.get(k, "") for k, _, _ in FU.CHAMPS_TRAJ}
        t["nom"] = f"{src['nom']} (copie)"
    elif act == "retirer":
        t = {}
    else:
        t = FU.trajectoire_depuis_formulaire(request.form)
        if not t["nom"]:
            return _retour_futurs("t-trajectoires", "Indiquez le nom de la trajectoire.")
    if act in ("ajouter", "dupliquer") and traj["lieu"] == "grist":
        champs = dict(FU.trajectoire_vers_grist(t), Code=FU.prochain_code(traj["lignes"]))
        if act == "dupliquer" and rid.startswith("g"):
            champs["Trajectoire_parent"] = int(rid[1:])
        ok = grist_ptge("Trajectoires", ajout=champs)
    elif rid.startswith("g") and rid[1:].isdigit():
        ok = grist_ptge("Trajectoires", modifier=(int(rid[1:]), {"Statut_validation": "obsolète"} if act == "retirer" else FU.trajectoire_vers_grist(t)))
    else:
        ok = None
    if ok is False:
        return _retour_futurs("t-trajectoires", REFUS_GRIST)
    if ok is None:
        e = etat()
        loc = _futurs_local(e, "trajectoires")
        i = int(rid[1:]) if rid.startswith("l") and rid[1:].isdigit() and int(rid[1:]) < len(loc) else None
        if act == "retirer" and i is not None:
            loc[i]["statut"] = "obsolète"
        elif act == "modifier" and i is not None:
            loc[i].update(t)
        elif act in ("ajouter", "dupliquer"):
            loc.append(dict(t, code=FU.prochain_code(traj["lignes"] if traj["lieu"] == "local" else []), statut="à vérifier",
                            parent=src["nom"] if act == "dupliquer" and src else ""))
        E.enregistrer(e, f"Futurs possibles : trajectoire {t.get('nom') or rid} ({act})", auteur())
    return _retour_futurs("t-trajectoires")


@app.post("/analyse/futurs/reponse")
def maj_reponse_prospective():
    """Réponse au questionnaire prospectif saisie par l'animateur (organisme, sans nom de personne), « à vérifier »."""
    from moteur import futurs as FU
    r = FU.reponse_depuis_formulaire(request.form)
    if not any(r[c] for c, _ in FU.QUESTIONS):
        return _retour_futurs("t-prospective", "Répondez au moins à une question.")
    if r["Categorie"] not in FU_CATEGORIES():
        r["Categorie"] = "autre"
    ok = grist_ptge("Reponses_prospective", ajout=r)
    if ok is False:
        return _retour_futurs("t-prospective", REFUS_GRIST)
    if ok is None:
        e = etat()
        _futurs_local(e, "reponses").append(dict(r, Statut_validation="à vérifier", Date=time.strftime("%d/%m/%Y")))
        E.enregistrer(e, f"Futurs possibles : réponse prospective ({r['Organisme'] or 'organisme non précisé'})", auteur())
    return _retour_futurs("t-prospective")


def FU_CATEGORIES():
    from moteur import cadrage as CA
    return list(CA.CATEGORIES_ACTEUR) + ["autre"]


@app.post("/analyse/futurs/lien-formulaire")
def maj_lien_formulaire():
    """Lien de partage du formulaire Grist publié (copié par l'animateur depuis Grist). Seuls les liens https sont acceptés."""
    lien = request.form.get("lien", "").strip()[:500]
    if lien and not lien.startswith("https://"):
        return _retour_futurs("t-prospective", "Le lien doit commencer par https://")
    ok = grist_ptge("Hypotheses", ajout={"Cle": "lien_formulaire_prospective", "Valeur_texte": lien, "Statut_donnee": "locale",
                                         "Source_detail": "Saisie TERRITEAU (Agora, futurs possibles)", "Version": 1}) if lien else None
    if ok is False:
        return _retour_futurs("t-prospective", REFUS_GRIST)
    e = etat()
    e.setdefault("futurs", {})["lien_formulaire"] = lien
    E.enregistrer(e, "Futurs possibles : lien du questionnaire prospectif", auteur())
    return _retour_futurs("t-prospective")


@app.post("/analyse/futurs/composition/<sid>")
def maj_composition(sid):
    """Composition du programme d'un scénario : conditions, calendrier, dépendances (descriptifs, sans effet sur le calcul)."""
    from moteur import futurs as FU
    e = etat()
    sc = next((s for s in e["scenarios"] if s["id"] == sid), None)
    if sc is None or sid == "S0" or sc.get("origine") == "programme":
        return _retour_futurs("t-composition", "Ce scénario ne se compose pas ici.")
    sc["composition"] = FU.composition_depuis_formulaire(request.form, list((sc.get("leviers") or {}).keys()))
    msg = _scenario_vers_grist(sc) if lien_grist() else ""
    E.enregistrer(e, f"Futurs possibles : composition du programme {sid}", auteur())
    return _retour_futurs(f"comp-{sid}", msg if msg.startswith("Non") else "")


@app.post("/analyse/futurs/scenario")
def creer_scenario_futurs():
    """Créer un scénario : nom, description, trajectoire, actions (paramètres par défaut, à régler ensuite), hypothèses particulières."""
    from moteur import futurs as FU
    nom = request.form.get("nom", "").strip()[:150]
    if not nom:
        return _retour_futurs("t-creer", "Indiquez le nom du scénario.")
    e = etat()
    sid = f"S{E.prochain_id([{'id': int(s['id'][1:])} for s in e['scenarios'] if s['id'][1:].isdigit()])}"
    lev = {l["id"]: {k: v for k, v in l["parametres"].items()} for l in D()["leviers"] if request.form.get(f"on_{l['id']}")}
    traj = request.form.get("trajectoire", "")
    sc = {"id": sid, "nom": nom, "description": request.form.get("description", "").strip()[:2000], "origine": "boussole", "cree_ptge": True,
          "statut": "propose", "leviers": lev, "ajustement_vp_pct": 0.0, "trajectoire": traj,
          "trajectoire_libelle": FU.libelle_trajectoire(traj, FU.trajectoires(lignes_grist_ptge("Trajectoires"), e)),
          "hypotheses_particulieres": request.form.get("hypotheses_particulieres", "").strip()[:2000]}
    e["scenarios"].append(sc)
    if lien_grist():
        _scenario_vers_grist(sc)
    E.enregistrer(e, f"Scénario {sid} créé (futurs possibles)", auteur())
    return redirect(url_for("scenarios", edit=sid))


def contexte_futurs(e: dict, calc: dict) -> dict:
    from moteur import futurs as FU, cadrage as CA
    traj = FU.trajectoires(lignes_grist_ptge("Trajectoires"), e)
    a0 = calc.get("ctx", {}).get("annee_zero") or 2025
    scen = service.scenarios_ordonnes(e)
    comp = [{"sc": s, "lignes": FU.composition(s, calc["res"].get(s["id"]), D()["leviers"], a0)}
            for s in scen if s["id"] != "S0" and s.get("origine") != "programme" and s.get("leviers")]
    lien = _hypothese_texte("lien_formulaire_prospective", (e.get("futurs") or {}).get("lien_formulaire") or lien_formulaire("prospective"))
    return {"FU": {"traj": traj, "rep": FU.reponses(lignes_grist_ptge("Reponses_prospective"), e), "questions": FU.QUESTIONS,
                   "champs": FU.CHAMPS_TRAJ, "lien": lien, "composition": comp, "familles": FU.familles(scen),
                   "categories": list(CA.CATEGORIES_ACTEUR) + ["autre"], "annee_zero": a0}}


# ------------------------------------------------------------------------------------------- Agora, étape 6 : analyse multicritère (29/12/2026)
_LEVIERS_GRIST: dict = {}
_LEVIERS_LU = [0.0]


def _ids_leviers_grist() -> dict:
    """{id Grist: code} de la table nationale Leviers (cache) ; vide sans Grist."""
    if not Grist.disponible():
        return {}
    if time.time() - _LEVIERS_LU[0] > CACHE_GRIST_S and grist_actif():
        try:
            lev = {r["id"]: r.get("Code") for r in Grist().lire("Leviers")}
            _LEVIERS_GRIST.clear()
            _LEVIERS_GRIST.update(lev)
            _LEVIERS_LU[0] = time.time()
        except (ErreurGrist, LookupError, OSError, KeyError) as x:
            signaler_panne_grist(x)
    return _LEVIERS_GRIST


def _retour_amc(ancre: str, message: str = ""):
    return redirect(url_for("phase", n=5, message=message or None, _anchor=ancre))


@app.post("/analyse/amc/indicateur")
def maj_indicateur_amc():
    """Ajouter un indicateur propre au PTGE, activer ou désactiver un indicateur (jamais supprimé)."""
    from moteur import amc_actions as AM
    act, code = request.form.get("action", "ajouter"), request.form.get("code", "")
    e = etat()
    inds = AM.indicateurs(lignes_grist_ptge("Indicateurs_AMC"), e)
    x = next((i for i in inds["tous"] if i["code"] == code), None)
    if act == "ajouter":
        i = AM.indicateur_depuis_formulaire(request.form)
        if not i["nom"]:
            return _retour_amc("t-indicateurs", "Indiquez le nom de l'indicateur.")
        i["code"] = AM.prochain_code(inds["tous"], i["categorie"])
        ok = grist_ptge("Indicateurs_AMC", ajout={"Code": i["code"], "Nom": i["nom"], "Categorie": i["categorie"], "Description": i["description"],
                                                  "Unite": i["unite"], "Actif": True}) if inds["lieu"] == "grist" else None
        if ok is None:
            e.setdefault("amc", {}).setdefault("indicateurs", []).append(dict(i, actif=True, statut="à vérifier"))
    elif x and act in ("activer", "desactiver"):
        actif = act == "activer"
        if inds["lieu"] == "grist":
            ok = (grist_ptge("Indicateurs_AMC", modifier=(int(x["rid"][1:]), {"Actif": actif})) if x["rid"].startswith("g")
                  else grist_ptge("Indicateurs_AMC", ajout={"Code": x["code"], "Nom": x["nom"], "Categorie": x["categorie"], "Actif": actif}))
        else:
            ok = None
            amc = e.setdefault("amc", {})
            if x["origine"] == "défaut":
                ina = [c for c in amc.get("inactifs") or [] if c != code]
                amc["inactifs"] = ina + ([] if actif else [code])
            elif x["rid"].startswith("l"):
                amc["indicateurs"][int(x["rid"][1:])]["actif"] = actif
    else:
        return _retour_amc("t-indicateurs")
    if ok is False:
        return _retour_amc("t-indicateurs", REFUS_GRIST)
    if ok is None:
        E.enregistrer(e, f"Analyse multicritère : indicateur {code or 'nouveau'} ({act})", auteur())
    return _retour_amc("t-indicateurs")


@app.post("/analyse/amc/notes/<lid>")
def maj_notes_amc(lid):
    """Notes d'une action (levier) sur les indicateurs actifs, de −2 à +2 ; case vide = non évaluée."""
    from moteur import amc_actions as AM
    if lid not in {l["id"] for l in D()["leviers"]}:
        return _retour_amc("t-notes", "Action inconnue.")
    e = etat()
    inds = AM.indicateurs(lignes_grist_ptge("Indicateurs_AMC"), e)
    nv = AM.notes_depuis_formulaire(request.form, lid, [i["code"] for i in inds["actifs"]])
    just = request.form.get("justification", "").strip()[:1000]
    rows = lignes_grist_ptge("Effets_AMC")
    ok = None
    if rows is not None:
        ids = {v: k for k, v in _ids_leviers_grist().items()}
        if lid in ids:
            act = AM.notes(rows, e, _ids_leviers_grist()).get(lid, {})
            ok = True
            for c, v in nv.items():
                anc = act.get(c)
                if anc and anc.get("note") == v:
                    continue
                if anc:   # nouvelle version : l'ancienne note passe « obsolète », jamais effacée
                    r = grist_ptge("Effets_AMC", modifier=(anc["rid"], {"Statut_validation": "obsolète"}))
                    ok = ok and r is not False
                if v is not None:
                    r = grist_ptge("Effets_AMC", ajout={"Indicateur_code": c, "Levier": ids[lid], "Note": v, "Justification": just})
                    ok = ok and r is not False
    if ok is False:
        return _retour_amc("t-notes", REFUS_GRIST)
    if ok is None:
        notes = e.setdefault("amc", {}).setdefault("notes", {})
        for c, v in nv.items():
            if v is None:
                notes.pop(f"{lid}|{c}", None)
            else:
                notes[f"{lid}|{c}"] = {"note": v, "justification": just}
        E.enregistrer(e, f"Analyse multicritère : notes de l'action {lid}", auteur())
    return _retour_amc(f"notes-{lid}")


@app.post("/analyse/amc/ponderation")
def maj_ponderation_amc():
    """Pondération facultative par un groupe d'acteurs (collège, COPIL…) : poids de 0 à 5 par indicateur."""
    from moteur import amc_actions as AM
    groupe = request.form.get("groupe", "").strip()[:80]
    if not groupe:
        return _retour_amc("t-ponderation", "Indiquez le groupe qui pondère (collège, COPIL…).")
    e = etat()
    inds = AM.indicateurs(lignes_grist_ptge("Indicateurs_AMC"), e)
    poids = {}
    for i in inds["actifs"]:
        try:
            w = float((request.form.get(f"w_{i['code']}") or "1").replace(",", "."))
        except ValueError:
            continue
        poids[i["code"]] = max(0.0, min(5.0, w))
    rows = lignes_grist_ptge("Ponderations_AMC")
    ok = None
    if rows is not None:
        ok = True
        for r in rows:   # l'ancienne pondération du groupe passe « obsolète »
            if (r.get("Groupe") or "").strip() == groupe and r.get("Statut_validation") not in AM.HORS_VIGUEUR:
                ok = ok and grist_ptge("Ponderations_AMC", modifier=(r["id"], {"Statut_validation": "obsolète"})) is not False
        for c, w in poids.items():
            ok = ok and grist_ptge("Ponderations_AMC", ajout={"Indicateur_code": c, "Groupe": groupe, "Poids": w}) is not False
    if ok is False:
        return _retour_amc("t-ponderation", REFUS_GRIST)
    if ok is None:
        e.setdefault("amc", {}).setdefault("ponderations", {})[groupe] = poids
        E.enregistrer(e, f"Analyse multicritère : pondération du groupe {groupe}", auteur())
    return _retour_amc("t-ponderation")


def contexte_amc(e: dict, calc: dict) -> dict:
    from moteur import amc_actions as AM
    inds = AM.indicateurs(lignes_grist_ptge("Indicateurs_AMC"), e)
    rows = lignes_grist_ptge("Effets_AMC")
    nts = AM.notes(rows, e, _ids_leviers_grist())
    scen = [s for s in service.scenarios_ordonnes(e) if s["id"] != "S0" and s.get("leviers")]
    utilises = []
    for s in scen:
        for l in s["leviers"]:
            if l not in utilises:
                utilises.append(l)
    lib = {l["id"]: l["libelle"] for l in D()["leviers"]}
    act = inds["actifs"]
    prof = AM.profils(scen, nts, act)
    cats = {s["id"]: AM.par_categorie(prof[s["id"]], act) for s in scen}
    radar = graphique("radar", AM.CATEGORIES, [{"label": s["nom"], "data": [round(cats[s["id"]][c], 2) if cats[s["id"]][c] is not None else None for c in AM.CATEGORIES],
                                                "borderColor": couleur(s["id"], k), "backgroundColor": "rgba(0,0,0,0)", "pointBackgroundColor": couleur(s["id"], k)}
                                               for k, s in enumerate(scen)], ratio=1.4,
                      extra={"scales": {"r": {"min": -2, "max": 2, "ticks": {"stepSize": 1}}}}) if scen else None
    pond = AM.ponderations(lignes_grist_ptge("Ponderations_AMC"), e)
    nom_sc = {s["id"]: s["nom"] for s in scen}
    classements = [("Poids égaux", [(sid, nom_sc[sid], sc, part) for sid, sc, part in AM.classement(prof, {}, act)])]
    classements += [(g, [(sid, nom_sc[sid], sc, part) for sid, sc, part in AM.classement(prof, w, act)]) for g, w in pond.items()]
    return {"AMC": {"inds": inds, "actifs": act, "notes": nts, "leviers": [(l, lib.get(l, l)) for l in utilises], "scen": scen, "profils": prof,
                    "radar": radar, "effets": AM.effets_et_arbitrages(scen, prof, act), "ponderations": pond, "classements": classements,
                    "categories": AM.CATEGORIES, "echelle": AM.NOTES,
                    "n_notes": sum(len(v) for v in nts.values()), "n_cases": len(utilises) * len(act)}}


def contexte_etat_initial(e: dict, calc: dict, ctx: dict) -> dict:
    from moteur import etat_initial as EI
    d = DG.charger(D().get("id", "")) or {}
    u = DG.usages(d)
    prel = EI.prelevements_par_usage(u, D(), DG.COULEURS_USAGES)
    act = calc["actuel"]["annees"]["mediane"]
    g_prel = graphique("doughnut", [p["libelle"] for p in prel["parts"]], [{"data": [round(p["m3"] / 1e6, 2) for p in prel["parts"]],
                       "backgroundColor": [p["couleur"] for p in prel["parts"]], "borderColor": "#fff", "borderWidth": 2}], ratio=1,
                       legende=False, extra={"cutout": "62%"}) if prel["parts"] else None
    expl = e.get("explication_ecart") or ""
    hg = [r for r in (lignes_grist_ptge("Hypotheses") or []) if r.get("Cle") == "explication_ecart_prelevements"
          and r.get("Statut_validation") not in ("obsolète", "rejeté")]
    if hg:
        expl = max(hg, key=lambda r: r["id"]).get("Valeur_texte") or expl
    return {"EI": {"prel": prel, "g_prel": g_prel, "agri": EI.chiffres_agricoles(act, prel, (ctx.get("elevage") or {}).get("2025")),
                   "types": EI.liste_types(D()["types"], act["types"], D()["cultures"], D().get("_types_non_utilises") or []),
                   "filieres": EI.filieres(GI.filieres_ptge(D(), e), act, D(), lignes_grist_ptge("Filieres")),
                   "ecart": EI.ecart(ctx.get("reconc")), "explication": expl, "methode_typo": EI.METHODE_TYPOLOGIE,
                   "methode_fil": EI.METHODE_FILIERES, "dependances": EI.DEPENDANCES, "grist_eco": page_grist("economie"),
                   "referentiel_typo": D().get("referentiel_typologie") or (D().get("territoire") or {}).get("referentiel_typologie")}}


@app.post("/analyse/financeurs")
def maj_financeurs():
    """Financeurs associés à la démarche (cadrage), saisis par l'animateur : dans Grist si le PTGE y est relié, sinon dans l'état."""
    rid = request.form.get("retirer", "")
    nom = request.form.get("nom", "").strip()[:120]
    role = request.form.get("role", "financeur potentiel")
    role = role if role in GI.ROLES_FINANCEUR else "financeur potentiel"
    x = {"nom": nom, "type": request.form.get("type", "")[:80], "dispositif": request.form.get("dispositif", "").strip()[:160],
         "source": request.form.get("source", "").strip()[:200], "role": role}
    if rid.startswith("g") and rid[1:].isdigit():
        ecrire_grist_ptge("Acteurs_locaux", retirer=int(rid[1:]))
    elif nom and ecrire_grist_ptge("Acteurs_locaux", ajout={"Organisme": x["nom"], "Roles": ["L", role], "Categorie_financeur": x["type"],
                                                              "Dispositifs_financement": x["dispositif"], "Source_detail": x["source"],
                                                              "Statut_donnee": "locale", "Actif": True}):
        pass
    else:
        e = etat()
        fin = list(e.get("financeurs") or [])
        if not fin:   # première saisie : on part de la liste affichée (préremplissage)
            fin = [{k: f.get(k) for k in ("nom", "type", "dispositif", "source")} for f in GI.financeurs_ptge(D(), e, grist=[])
                   if f.get("origine") == "analyse économique"]
        if rid.isdigit() and int(rid) < len(fin):
            y = fin.pop(int(rid))
            e["financeurs"] = fin
            E.enregistrer(e, f"Financeur retiré : {y.get('nom')}", auteur())
        elif nom:
            fin.append(dict(x, origine="saisi"))
            e["financeurs"] = fin
            E.enregistrer(e, f"Financeur ajouté : {nom}", auteur())
    return redirect(url_for("phase", n=0, _anchor="d-financeurs"))


@app.post("/analyse/filieres")
def maj_filieres():
    """Filières décrites (partie 1, année zéro), saisies par l'animateur : dans Grist si le PTGE y est relié, sinon dans l'état."""
    rid = request.form.get("retirer", "")
    lib = request.form.get("libelle", "").strip()[:120]
    x = {"libelle": lib, "cultures": request.form.get("cultures", "").strip()[:160], "operateurs": request.form.get("operateurs", "").strip()[:200],
         "lien_eau": request.form.get("lien_eau", ""), "source": request.form.get("source", "").strip()[:200]}

    def _nb(k):
        v = request.form.get(k, "").replace(" ", "").replace("\u202f", "").replace(",", ".")
        try:
            return float(v) if v else None
        except ValueError:
            return None
    chiffres = {"Surface_totale_ha": _nb("surface"), "Surface_irriguee_ha": _nb("surface_irr"), "Nb_exploitations": _nb("n_expl"),
                "Volume_m3": _nb("volume"), "Valeur_economique": _nb("valeur")}
    if chiffres["Nb_exploitations"] is not None:
        chiffres["Nb_exploitations"] = int(chiffres["Nb_exploitations"])
    mod = request.form.get("modifier", "")
    if mod:   # 29/12/2026 : modification d'une filière décrite (Grist ou état local), chiffres compris
        champs = dict({"Libelle": lib, "Productions": x["cultures"], "Operateurs": x["operateurs"], "Lien_eau": x["lien_eau"],
                       "Source_detail": x["source"]}, **chiffres)
        if mod.startswith("g") and mod[1:].isdigit():
            if grist_ptge("Filieres", modifier=(int(mod[1:]), champs)) is False:
                return redirect(url_for("phase", n=1, message=REFUS_GRIST, _anchor="filieres"))
        elif mod.isdigit():
            e = etat()
            fil = list(e.get("filieres_saisies") or [])
            if int(mod) < len(fil):
                fil[int(mod)].update(x, chiffres={k: v for k, v in chiffres.items() if v is not None})
                e["filieres_saisies"] = fil
                E.enregistrer(e, f"Filière modifiée : {lib}", auteur())
        return redirect(url_for("phase", n=1, _anchor="filieres"))
    if rid.startswith("g") and rid[1:].isdigit():
        ecrire_grist_ptge("Filieres", retirer=int(rid[1:]))
    elif lib and ecrire_grist_ptge("Filieres", ajout={"Code": "d_" + secrets.token_hex(3), "Libelle": lib, "Niveau": "décrite",
                                                        "Productions": x["cultures"], "Operateurs": x["operateurs"], "Lien_eau": x["lien_eau"],
                                                        "Source_detail": x["source"], "Statut_donnee": "locale",
                                                        **{k: v for k, v in chiffres.items() if v is not None}}):
        pass
    else:
        e = etat()
        fil = list(e.get("filieres_saisies") or [])
        if not fil:   # première saisie : on part des filières préremplies
            fil = [{k: f.get(k) for k in ("libelle", "cultures", "operateurs", "lien_eau", "source")}
                   for f in GI.filieres_ptge(D(), e, grist=[]) if f.get("origine") == "analyse économique"]
        if rid.isdigit() and int(rid) < len(fil):
            y = fil.pop(int(rid))
            e["filieres_saisies"] = fil
            E.enregistrer(e, f"Filière retirée : {y.get('libelle')}", auteur())
        elif lib:
            fil.append(dict(x, chiffres={k: v for k, v in chiffres.items() if v is not None}))
            e["filieres_saisies"] = fil
            E.enregistrer(e, f"Filière ajoutée : {lib}", auteur())
    return redirect(url_for("phase", n=1, _anchor="filieres"))


@app.post("/analyse/poids-copil")
def maj_poids_copil():
    e = etat()
    if request.form.get("effacer"):
        e.pop("poids_copil", None)
    else:
        p = {}
        for cid, *_ in CRITERES:
            v = request.form.get(cid, "").replace(",", ".").strip()
            if v:
                p[cid] = float(v)
        e["poids_copil"] = p or None
    E.enregistrer(e, "Pondération multicritère du COPIL enregistrée", auteur())
    return redirect(url_for("phase", n=5))


@app.post("/analyse/effets-qualitatifs")
def maj_effets_qualitatifs():
    """Appréciation qualitative d'un scénario sur un enjeu non marchand (−2 à +2) et sa justification."""
    if not connecte():
        abort(403)
    e = etat()
    if request.form.get("matrice"):   # toute la matrice en une fois (refonte lot 4) : seules les cases changées sont enregistrées
        n = 0
        for k, v in request.form.items():
            if not k.startswith("note:"):
                continue
            _, sid, eid = k.split(":", 2)
            d = e.setdefault("effets_qualitatifs", {}).setdefault(sid, {})
            if request.form.get(f"retablir:{sid}:{eid}"):
                if d.pop(eid, None) is not None:
                    n += 1
                continue
            try:
                note = max(-2, min(2, int(v)))
            except ValueError:
                continue
            justif = request.form.get(f"justif:{sid}:{eid}", "").strip()
            avant = d.get(eid)
            if note != int(request.form.get(f"init:{sid}:{eid}", note)) or (justif and justif != (avant or {}).get("justif", "")):
                d[eid] = {"note": note, "justif": justif, "auteur": auteur(), "date": E.maintenant()[:10]}
                n += 1
        if n:
            E.enregistrer(e, f"Effets qualitatifs mis à jour ({n} cases)", auteur())
        return redirect(url_for("phase", n=5) + "#t-qualitatif")
    sid, eid = request.form.get("scenario", ""), request.form.get("enjeu", "")
    d = e.setdefault("effets_qualitatifs", {}).setdefault(sid, {})
    if request.form.get("effacer"):
        d.pop(eid, None)
    else:
        try:
            note = max(-2, min(2, int(request.form.get("note", "0"))))
        except ValueError:
            note = 0
        d[eid] = {"note": note, "justif": request.form.get("justif", "").strip(), "auteur": auteur(), "date": E.maintenant()[:10]}
    E.enregistrer(e, f"Effet qualitatif {sid} / {eid} mis à jour", auteur())
    return redirect(url_for("phase", n=5) + "#t-qualitatif")


@app.post("/analyse/actions-ecartees")
def action_ecartee():
    e = etat()
    e.setdefault("actions_ecartees", []).append({"action": request.form.get("action", "").strip(), "motif": request.form.get("motif", "").strip(),
                                                 "date": E.maintenant()[:10], "auteur": auteur()})
    E.enregistrer(e, f"Action écartée : {request.form.get('action', '')}", auteur())
    return redirect(url_for("phase", n=6))


@app.route("/analyse/guide/<int:n>")
def phase(n):
    """Sous-onglet de l'analyse calqué sur une partie du guide INRAE 2019 : ce que demande le guide, chiffres du PTGE, à compléter."""
    if n not in range(len(GI.PHASES) + 1):
        return redirect(url_for("phase", n=0))
    e = etat()
    calc = service.calculer(D(), e)
    if n == 7:   # Données et hypothèses : espace transversal (hypothèses, cultures, comptes de l'annexe 5)
        gr = [x for x in GI.chiffres(1, D(), e, calc, g.ref) if x.get("id") == "annexe5"]
        return render_template("analyse_phase.html", page="phase", espace="boussole", e=e, calc=calc, phase_num=7, ph=GI.DONNEES,
                               groupes=gr, manques=[], CRITERES=CRITERES, hyp=D()["hypotheses"], cultures=D()["cultures"], data=D(),
                               message=request.args.get("message"))
    ctx = {"page": "phase", "espace": "boussole", "e": e, "calc": calc, "phase_num": n, "ph": GI.PHASES[n],
           "groupes": GI.chiffres(n, D(), e, calc, g.ref), "manques": GI.a_completer(n, D(), e, calc, g.ref), "CRITERES": CRITERES,
        "message": request.args.get("message")}
    if n == 0:
        ctx["livrables"] = sorted(livrables_courants(), key=lambda x: x.get("type") != "analyse économique et financière")
        ctx.update(contexte_cadrage(e))
    if n == 1:
        ctx["carte"] = contexte_carte()
        ctx["types"] = D()["types"]
        ctx["act_types"] = calc["actuel"]["annees"]["mediane"]["types"]
        ctx["cultures"] = D()["cultures"]
        ctx["SRC_TYPE"] = GI.SOURCES_TYPE
        vb = next((x for x in ctx["groupes"] if x.get("id") == "volumes_bnpe"), {})
        ch = vb.get("chronique")
        from moteur import reconciliation as RC
        ctx["reconc"] = RC.tableau(D(), calc)
        ctx["g_reconc"] = []
        if ctx["reconc"]:
            r6 = lambda v: round(v / 1e6, 2) if v is not None else None  # noqa: E731
            for l in ctx["reconc"]["lignes"] + [dict(ctx["reconc"]["total"], nom="Périmètre du PTGE")]:
                dcl = l.get("declare") or {}
                ctx["g_reconc"].append((l["nom"], graphique("bar", ["Basse", "Médiane", "Haute"], [
                    {"label": "Déclaré (BNPE)", "data": [r6(dcl.get("basse")), r6(dcl.get("moyenne")), r6(dcl.get("haute"))], "backgroundColor": "#9A9AFF"},
                    {"label": "Simulé (TERRITEAU)", "data": [None, r6(l["simule_median"]), r6(l["simule_sec10"])], "backgroundColor": "#000091"}],
                    titre_y="Mm³/an", ratio=1.6)))
        from moteur import elevage as EL
        ctx["elevage"] = {h: EL.eau_elevage(D(), calc["ctx"]["hyp"], h) for h in ("2025", e["reference"]["horizon"])}
        ctx.update(contexte_etat_initial(e, calc, ctx))
        ctx["g_bnpe"] = graphique("bar", ch["annees"], [{"label": "Déclaré (BNPE)", "data": [round(v, 1) for v in ch["valeurs"]],
                                  "backgroundColor": "#000091"}], titre_y="Mm³ prélevés pour l'irrigation", legende=False, ratio=2.6) if ch else None
    if n == 2:
        ctx["data"] = D()
        ctx["cadres"] = S.CADRES
        ctx["hyp"] = D()["hypotheses"]
        ctx["cultures"] = D()["cultures"]
        comp = next((x for x in ctx["groupes"] if x.get("id") == "comparaison"), None)
        ctx["barres"] = GI.barres_sans_projet(comp, e["reference"]["horizon"]) if comp else []
        ctx["g_traj"] = graphe_trajectoires(e)
        ctx["TSP"] = trajectoire_sans_projet(e)
    if n == 3:
        ctx["leviers"] = D()["leviers"]
        ctx["litterature"] = GI.litterature_leviers()
        ctx["locaux"] = e.get("leviers_locaux") or {}
        ctx["scen"] = GI.synthese_scenarios(D(), e, calc)
        ctx.update(contexte_futurs(e, calc))
        from moteur import catalogue as CAT
        types, ratt = catalogue_national()
        ctx["catalogue"] = CAT.construire(D()["leviers"], catalogue_actions(), ctx["litterature"], D()["cultures"], calc["res"]["S0"],
                                          ctx["locaux"], param_levier, types=types, rattachement=ratt)
    noms = {s["id"]: s["nom"] for s in e["scenarios"]}
    ids = [s["id"] for s in e["scenarios"] if s["id"] != "S0" and s["id"] in calc["res"]]
    if n in (4, 5, 6):
        ctx["EXPL_ECO"] = GI.EXPL_ECO
    if n == 4:
        ctx.update(_page_economie(e, calc, noms, ids))
    if n == 5:
        from moteur import qualitatif as QL
        ctx["criteres"] = GI.barres_criteres(calc, ids, noms)
        ctx.update(contexte_amc(e, calc))
        ctx["ids_amc"] = ["S0"] + ids
        ctx["noms"] = noms
        ctx["colleges"] = D()["colleges"]
        ctx["QL"] = QL
        ctx["qualitatif"] = QL.grille(e, ids)
    if n == 6:
        ctx.update(contexte_restitution(e, calc, noms, ids))
        ctx["fnta"] = [{"id": sid, "nom": noms[sid], "v": (calc["ev"][sid] or {}).get("van_privee")} for sid in ids]
        from moteur import methodologie as MT
        ctx["bilan"] = MT.bilan_grille(e.get("grille_methode") or {})
        reg = [v.get("etat") for v in (e.get("hypotheses_registre") or {}).values()]
        ctx["n_hyp"] = [(textes.ETATS_HYPOTHESE[k][0], textes.ETATS_HYPOTHESE[k][1], reg.count(k)) for k in textes.ETATS_HYPOTHESE]
    return render_template("analyse_phase.html", **ctx)


def contexte_restitution(e: dict, calc: dict, noms: dict, ids: list) -> dict:
    """Agora, étape 7 : comparaison côte à côte (deux scénarios ou plus) et matrice du guide INRAE."""
    from moteur import restitution as RS, amc_actions as AM
    choix = [x for x in request.args.getlist("cmp") if x in ids] or ids
    amc = contexte_amc(e, calc)["AMC"]
    amc_cat = {sid: AM.par_categorie(amc["profils"][sid], amc["actifs"]) for sid in amc["profils"]} if amc["n_notes"] else {}
    comp = RS.lignes(calc, choix, noms, amc_cat) if choix else {"colonnes": [], "surface_ref": None}
    pts = [x for x in comp["colonnes"] if x["van_eco"] is not None and x["van_privee"] is not None]
    g = graphique("scatter", [], [{"label": f"{x['id']} {x['nom']}", "data": [{"x": round(x["van_eco"] / 1e6, 2), "y": round(x["van_privee"] / 1e6, 2)}],
                                   "backgroundColor": couleur(x["id"], k), "pointRadius": 8} for k, x in enumerate(pts)], ratio=1.5,
                  extra={"scales": {"x": {"title": {"display": True, "text": "Intérêt général : VAN économique (M€)"}},
                                    "y": {"title": {"display": True, "text": "Rentabilité privée : VAN des irrigants (M€)"}}}}) if pts else None
    return {"RST": {"ids": ids, "choix": choix, "comp": comp, "lignes": RS.LIGNES, "g_matrice": g, "amc_cats": AM.CATEGORIES if amc_cat else [],
                    "trop_peu": len(choix) < 2}}


BLOCS_ECO = [("societe", "Pour la société", "VAN économique"), ("irrigants", "Pour les irrigants", "VAN financière"),
             ("acteurs", "Pour chaque acteur et exploitation type", "gains et pertes"),
             ("public", "Coût public et coût-efficacité", "aides, coût par action"),
             ("eau", "Impact sur la ressource en eau", "eau gagnée par action"),
             ("sensibilite", "Sensibilité et robustesse", "hypothèses testées")]


def _cascade(etiquettes, valeurs, total_lib, couleurs=("#18753C", "#CE0500"), titre_y=""):
    """Graphique en cascade (barres flottantes Chart.js) : chaque action, puis le total."""
    barres, col, cumul = [], [], 0.0
    for v in valeurs:
        barres.append([round(cumul, 3), round(cumul + v, 3)])
        col.append(couleurs[0] if v >= 0 else couleurs[1])
        cumul += v
    barres.append([0, round(cumul, 3)])
    col.append("#000091")
    return graphique("bar", list(etiquettes) + [total_lib], [{"label": titre_y, "data": barres, "backgroundColor": col}],
                     legende=False, titre_y=titre_y, ratio=2.2)


def _page_economie(e, calc, noms, ids):
    """Partie 4 : scénarios à comparer, encadrés de synthèse (société, irrigants, acteurs, coût public, eau, sensibilité) et
    détail d'un encadré sur la même page (?bloc=…)."""
    choix = [x for x in request.args.getlist("sc") if x in ids] or ids
    focus = request.args.get("focus") if request.args.get("focus") in choix else (choix[0] if choix else None)
    bloc = request.args.get("bloc") if request.args.get("bloc") in {b[0] for b in BLOCS_ECO} else None
    # Agora, étape 5 (29/12/2026) : trois onglets ; les anciens détails « irrigants » et « sensibilité » y sont repris
    onglet = {"irrigants": "fin", "sensibilite": "sens"}.get(bloc) or request.args.get("onglet")
    onglet = onglet if onglet in ("eco", "fin", "sens") else "eco"
    if bloc in ("irrigants", "sensibilite"):
        bloc = None
    out = {"choix": choix, "focus": focus, "bloc": bloc, "BLOCS_ECO": [b for b in BLOCS_ECO if b[0] not in ("irrigants", "sensibilite")],
           "ids_eco": ids, "onglet": onglet,
           "lien_onglet": lambda o: url_for("phase", n=4, sc=choix, focus=focus, onglet=o),
           "lien_eco": lambda **kw: url_for("phase", n=4, sc=choix, focus=focus, **kw)}
    if not choix:
        return out
    col = lambda sid: couleur(sid, ids.index(sid) if sid in ids else 0)  # noqa: E731
    ev = {sid: calc["ev"][sid] or {} for sid in choix}
    m6 = lambda v: round((v or 0) / 1e6, 2)  # noqa: E731
    out["g_van"] = graphique("bar", [noms.get(s, s) for s in choix], [{"label": "VAN économique (M€)", "data": [m6(ev[s].get("van_eco")) for s in choix],
                                     "backgroundColor": [col(s) for s in choix]}], legende=False, titre_y="M€", ratio=2.0)
    out["g_fnta"] = graphique("bar", [noms.get(s, s) for s in choix], [{"label": "VAN financière des irrigants (M€)", "data": [m6(ev[s].get("van_privee")) for s in choix],
                                      "backgroundColor": [col(s) for s in choix]}], legende=False, titre_y="M€", ratio=2.0)
    # revenu par exploitation type : écart à la référence (€ par exploitation et par an, moyenne des années)
    tids = list(calc["res"]["S0"]["types_esp"])
    t0 = calc["res"]["S0"]["annees"]["mediane"]["types"]
    out["types_eco"] = [{"id": t, "court": t0[t]["court"], "n": t0[t]["n"],
                         "d": {s: calc["res"][s]["types_esp"][t]["revenu"] - calc["res"]["S0"]["types_esp"][t]["revenu"] for s in choix}} for t in tids]
    out["g_types"] = graphique("bar", [x["court"] for x in out["types_eco"]],
                               [{"label": noms.get(s, s), "data": [round(x["d"][s]) for x in out["types_eco"]], "backgroundColor": col(s)} for s in choix],
                               titre_y="€ par exploitation et par an", ratio=2.2)
    # cascades du scénario mis en avant : coût public et eau gagnée par action
    if focus:
        el = service.effets_leviers(D(), e, calc, focus)
        out["effets"] = el
        L = el["leviers"]
        if L:
            et = [x["libelle"] for x in L] + (["Interactions"] if abs(el["interaction_prel"]) > 1e3 else [])
            vv = [x["prel_evite"] / 1e6 for x in L] + ([el["interaction_prel"] / 1e6] if abs(el["interaction_prel"]) > 1e3 else [])
            out["g_eau"] = _cascade(et, vv, "Scénario", titre_y="Prélèvement évité, Mm³ par an (année médiane)")
            et = [x["libelle"] for x in L] + (["Interactions"] if abs(el["interaction_cout"]) > 1e3 else [])
            cc = [x["cout_public"] / 1e6 for x in L] + ([el["interaction_cout"] / 1e6] if abs(el["interaction_cout"]) > 1e3 else [])
            out["g_cout"] = _cascade(et, cc, "Scénario", couleurs=("#B34000", "#18753C"), titre_y="Coût public actualisé (M€)")
        hm, hr = calc["res"][focus]["annees"]["seche5"]["hydro"], calc["res"]["S0"]["annees"]["seche5"]["hydro"]
        out["eau_focus"] = {"preleve": (hm["preleve_agri"] - hr["preleve_agri"]) / 1e6,
                            "milieu": (hm["preleve_milieu_total"] - hr["preleve_milieu_total"]) / 1e6,
                            "etiage": (hm["impact_etiage_agri"] - hr["impact_etiage_agri"]) / 1e6,
                            "stock": hm["depuis_stockage"] / 1e6}
        rt = calc["res"][focus]["couts"].get("retenue")
        if rt:   # coût de la retenue, lisible : qui paie, combien
            med = calc["res"][focus]["annees"]["mediane"]["types"]
            out["retenue_focus"] = {"global": rt, "types": [{"court": x["court"], "n": x["n"], "att": x.get("retenue_attribuee", 0.0),
                                                             "livre": x.get("retenue_livree", 0.0), "cout": x.get("cout_retenue", 0.0)}
                                                            for x in med.values() if x.get("retenue_attribuee")]}
    if bloc == "acteurs":
        out["acteurs_eco"] = {s: service.acteurs(calc, s) for s in choix}
    if onglet == "fin":
        from moteur import economie_agora as EA
        out["FIN"] = EA.financier(calc, choix, noms)
    if onglet == "sens":
        out.update(_variante_eco(e, calc, choix, noms))
    if onglet == "sens" and focus:
        sens = service.sensibilite_memo(D(), e, focus)
        out["sens"] = sens
        out["g_sens"] = graphique("bar", [x["parametre"] for x in sens], [
            {"label": "Hypothèse basse", "data": [round((x["bas"] - x["centre"]) / 1e6, 2) for x in sens], "backgroundColor": "#CE614A"},
            {"label": "Hypothèse haute", "data": [round((x["haut"] - x["centre"]) / 1e6, 2) for x in sens], "backgroundColor": "#000091"}],
            horizontal=True, ratio=2.0)
    if bloc == "societe" and focus:
        ex = GI.examen(focus, D(), e, calc)
        out["g_chron"] = _graphique_chronique(ex, calc["ctx"]) if ex.get("chronique") else None
    # détails repris de l'ancienne page « Résultats et comparaison » (supprimée le 28/12/2026)
    tous = ["S0"] + [s for s in choix if s != "S0"]
    if bloc == "eau":
        out["effets_eau"] = {s: calc["ev"][s]["effets_eau"] for s in choix if (calc["ev"].get(s) or {}).get("effets_eau")}
        out["hydro"] = service.tableau_hydrologie(calc, tous)
        pn = [h for h in out["hydro"] if h["deficit"] is not None]
        if pn:
            out["g_deficit"] = graphique("bar", [h["id"] for h in pn], [{"label": "Déficit à l'étiage (Mm³, 1 année sur 5)",
                                         "data": [round(h["deficit"], 1) for h in pn],
                                         "backgroundColor": [couleur(h["id"], i) for i, h in enumerate(pn)]}], legende=False, ratio=2.6)
    if bloc == "acteurs":
        an = request.args.get("annee") if request.args.get("annee") in calc["res"]["S0"]["annees"] else "mediane"
        out["an"] = an
        out["tab"] = {s: calc["res"][s]["annees"][an]["types"] for s in tous}
        out["tids"] = list(calc["res"]["S0"]["annees"][an]["types"])
        out["fil"] = {s: calc["res"][s]["annees"]["mediane"]["filieres"] for s in tous}
        out["ids_detail"] = tous
    if onglet == "sens":
        if focus:
            out["prix"] = service.sensibilite_prix(D(), e, focus)
        out["croise"] = service.croisement_climat(D(), e)
    return out


def _options_variante() -> dict:
    d = D()
    return {"marche": [(o["id"], o["libelle"]) for o in d["marches"]], "intrants": [(o["id"], o["libelle"]) for o in d["intrants"]],
            "climat": [(o["id"], o["libelle"]) for o in d["trajectoires_climat"]], "adaptation": [(o["id"], o["libelle"]) for o in d["adaptations"]]}


def _variante_eco(e: dict, calc: dict, choix: list, noms: dict) -> dict:
    """Tests de sensibilité : variante enregistrée à part (e["variante_eco"]), jamais à la place des hypothèses du PTGE."""
    from moteur import economie_agora as EA
    opts = _options_variante()
    ini = EA.valeurs_initiales(calc["ctx"], calc["ctx"]["hyp"], e["reference"])
    var = e.get("variante_eco") or {}
    out = {"VAR": {"params": EA.PARAMS_VARIANTE, "initiales": ini, "options": opts, "variante": var, "comparaison": None, "resume": []}}
    if var.get("valeurs") or var.get("reference"):
        e1 = EA.etat_variante(e, var)
        c1 = service.calculer(D(), e1)
        out["VAR"]["comparaison"] = EA.comparer(calc, c1, choix, noms)
        out["VAR"]["resume"] = EA.resume(var, ini, {k: dict(v) for k, v in opts.items()})
        comp = out["VAR"]["comparaison"]
        out["VAR"]["graphe"] = graphique("bar", [x["nom"] for x in comp], [
            {"label": "Hypothèses initiales", "data": [round((x["van_eco"][0] or 0) / 1e6, 2) for x in comp], "backgroundColor": "#929292"},
            {"label": "Variante", "data": [round((x["van_eco"][1] or 0) / 1e6, 2) for x in comp], "backgroundColor": "#000091"}],
            titre_y="VAN économique (M€)", ratio=2.4, zero=True)
    return out


@app.post("/analyse/economie/variante")
def maj_variante_eco():
    """« Tester une variante » : enregistre les hypothèses modifiées à part ; « Revenir aux hypothèses initiales » l'efface.
    Les hypothèses du PTGE et les résultats des scénarios ne sont jamais remplacés."""
    from moteur import economie_agora as EA
    e = etat()
    sc = [x for x in request.form.getlist("sc") if x]
    if request.form.get("action") == "revenir":
        e.pop("variante_eco", None)
        E.enregistrer(e, "Analyse économique : retour aux hypothèses initiales (variante effacée)", auteur())
    else:
        calc = service.calculer(D(), e)
        ini = EA.valeurs_initiales(calc["ctx"], calc["ctx"]["hyp"], e["reference"])
        opts = {k: [x[0] for x in v] for k, v in _options_variante().items()}
        var = EA.variante_depuis_formulaire(request.form, ini, opts)
        if var["reference"] or var["valeurs"]:
            e["variante_eco"] = var
            E.enregistrer(e, "Analyse économique : variante testée " + "; ".join(EA.resume(var, ini, {})), auteur())
    return redirect(url_for("phase", n=4, sc=sc or None, onglet="sens", _anchor="t-variante"))


@app.route("/methode")
def methode():
    """Onglet Méthode : comment se monte l'analyse socio-économique d'un PTGE (guide INRAE 2019, guide SAGE 2008)."""
    from moteur import methodologie as MT
    e = etat()
    coches = e.get("grille_methode") or {}
    return render_template("methode.html", page="methode", espace="boussole", e=e, MT=MT, coches=coches,
                           bilan=MT.bilan_grille(coches),
                           onglet={"inrae": "parcours", "comparatif": "parcours"}.get(request.args.get("onglet"), request.args.get("onglet", "parcours")))


@app.post("/methode/grille")
def maj_grille_methode():
    from moteur import methodologie as MT
    e = etat()
    ids = [x[0] for _, items in MT.GRILLE for x in items]
    e["grille_methode"] = {i: bool(request.form.get(i)) for i in ids}
    E.enregistrer(e, "Grille méthodologique mise à jour")
    return redirect(url_for("methode", onglet="grille"))

@app.route("/analyse/rapport")
def rapport():
    e = etat()
    calc = service.calculer(D(), e)
    niveau = request.args.get("niveau", "synthese")
    ids = [s["id"] for s in service.scenarios_ordonnes(e) if s["id"] in calc["res"]]
    return render_template("rapport.html", page="rapport", espace="boussole", e=e, calc=calc, niveau=niveau, ids=ids,
                           cartes=service.cartes(calc, e), noms={s["id"]: s["nom"] for s in e["scenarios"]},
                           acteurs={sid: service.acteurs(calc, sid) for sid in ids if sid != "S0"},
                           hyp=D()["hypotheses"], data=D(), criteres=CRITERES, demarche=etape_demarche(e),
                           rep=service.comparer_regles(D(), e, "S0", "seche5", None,
                                                       [{"base": b} for b in ("historique", "besoins", "uniforme")]))


@app.route("/export/excel")
def export():
    e = etat()
    calc = service.calculer(D(), e)
    flux = export_excel.classeur(D(), e, calc)
    return send_file(io.BytesIO(flux), as_attachment=True, download_name=f"territeau_{D().get('id', 'gabarit')}.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/analyse/expertise")
def expertise():
    """Données à expertiser : tableau des estimations, organismes à contacter, saisie qui va dans Grist (via maj_hypothese)."""
    e = etat()
    return render_template("expertise.html", page="expertise", espace="boussole", e=e, lignes=X.lignes(D(), e),
                           nationales=X.referentiel_estimations(), lien=lien_grist(), message=request.args.get("message"))


@app.post("/analyse/type/<tid>")
def maj_type(tid):
    """Modifie les paramètres d'une fiche de type ; garde l'historique des valeurs (avant, après, qui, quand, source)."""
    e = etat()
    t = next((x for x in D()["types"] if x["id"] == tid), None)
    if t is None:
        abort(404)
    modifs = e.setdefault("types_modifs", {}).setdefault(tid, {})
    hist = e.setdefault("historique_types", [])
    src = request.form.get("source", "")
    if request.form.get("retablir"):
        champ = request.form["retablir"]
        avant = modifs.pop(champ, None)
        hist.append({"date": E.maintenant(), "auteur": auteur(), "type": tid, "champ": champ, "avant": avant, "apres": "référence",
                     "source": "Valeur de référence rétablie"})
        E.enregistrer(e, f"Fiche {tid} : {champ} rétabli à la valeur de référence", auteur())
        return redirect(url_for("phase", n=1) + "#type-" + tid)
    changes = []
    for champ, lib, _ in R.champs_type(t):
        brut = (request.form.get("c:" + champ) or "").strip()
        if not brut:
            continue
        try:
            v = float(brut.replace(",", ".").replace(" ", ""))
        except ValueError:
            continue
        avant = R.lire_champ(t, champ)
        if avant is not None and abs(float(avant) - v) < 1e-9:
            continue
        modifs[champ] = v
        hist.append({"date": E.maintenant(), "auteur": auteur(), "type": tid, "champ": champ, "avant": avant, "apres": v, "source": src})
        changes.append(f"{lib} {avant} → {v}")
    if changes:
        E.enregistrer(e, f"Fiche {tid} modifiée : " + " ; ".join(changes) + (f" (source : {src})" if src else ""), auteur())
    return redirect(url_for("phase", n=1) + "#type-" + tid)


@app.post("/reinitialiser")
def reinitialiser():
    E.reinitialiser(D())
    return redirect(url_for("accueil"))


@app.route("/robots.txt")
def robots():
    """Les pages publiques ne doivent pas être indexées (prototype)."""
    if NON_INDEXE:   # un robot bloqué ici ne lirait jamais l'en-tête noindex : on le laisse passer
        return app.response_class("User-agent: *\nAllow: /\n", mimetype="text/plain")
    return send_from_directory(app.static_folder, "robots.txt", mimetype="text/plain")


@app.after_request
def ne_pas_indexer(reponse):
    """Consigne pour toutes les réponses, exports, fichiers et erreurs compris (la balise meta ne couvre que les pages)."""
    if NON_INDEXE:
        reponse.headers["X-Robots-Tag"] = "noindex, nofollow"
    return reponse


@app.errorhandler(404)
def introuvable(_):
    return render_template("base.html", page="", espace="", erreur="Page introuvable."), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5050)), debug=False)
