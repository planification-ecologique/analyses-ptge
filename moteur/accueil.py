# -*- coding: utf-8 -*-
"""Accueil de TERRITEAU : « le territoire en quatre repères », démarche Gest'eau, aperçu « sans nouveau programme ».

Règle d'affichage : une donnée absente vaut None et s'affiche « à renseigner », jamais 0. Les chiffres simulés
(« sans nouveau programme ») ne sont montrés que pour un PTGE calculable.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from .programme import deficit_reference

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Statuts d'avancement publiés par Gest'eau, dans l'ordre de la démarche
PHASES_GESTEAU = [
    ("Non démarré", ("non démarré",)),
    ("Émergence", ("emergence", "émergence")),
    ("État des lieux et diagnostic", ("etat des lieux", "état des lieux")),
    ("Élaboration des scénarios et du programme", ("elaboration", "élaboration")),
    ("Mise en œuvre", ("mise en œuvre", "mise en oeuvre")),
    ("Révision", ("révision", "revision")),
    ("Achevé", ("achevé", "acheve")),
]

STATUTS_CALCUL = {
    # Libellés affichés (codes inchangés) : « Calculable » n'était pas compris ; l'explication s'affiche dans la goutte d'information
    "calculable": ("Simulations disponibles", "success", "Les données minimales du PTGE sont réunies (exploitations types, volumes "
                   "d'eau, bilan au point nodal) : TERRITEAU peut simuler le territoire sans programme d'actions et les scénarios. "
                   "Les chiffres restent des propositions à valider en comité."),
    "reserves": ("Simulations avec réserves", "warning", "Une partie des données minimales manque : les simulations sont "
                 "exploratoires et reposent sur des hypothèses par défaut, signalées comme telles."),
    "diagnostic": ("Diagnostic seulement", "info", "Les données sont trop incomplètes pour simuler : TERRITEAU affiche la fiche "
                   "du PTGE et les données disponibles, sans calcul de scénarios."),
}


def catalogue_complet() -> Dict[str, Any]:
    f = os.path.join(ICI, "donnees", "ptge", "catalogue.json")
    if not os.path.isfile(f):
        return {"ptge": []}
    with open(f, encoding="utf-8") as h:
        return json.load(h)


def statut_calcul(data: Dict[str, Any]) -> Dict[str, str]:
    """Statut de calculabilité (version provisoire de l'étape 1 ; la règle complète viendra à l'étape 2)."""
    if (data.get("_grist") or {}).get("gabarit_fictif"):
        code = "diagnostic"
    else:
        code = "calculable"
    lib, ton, expl = STATUTS_CALCUL[code]
    return {"code": code, "libelle": lib, "ton": ton, "explication": expl}


def fiche_gesteau(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Entrée du recensement Gest'eau du PTGE consulté, et position dans la démarche."""
    cat = catalogue_complet()
    code = (data.get("_grist") or {}).get("code")
    p = next((x for x in cat["ptge"] if (code and x.get("code") == code) or (not code and x.get("donnees") == data.get("id"))), None)
    if not p or not p.get("code"):
        return None
    etat = (p.get("etat") or "").lower()
    rang = next((i for i, (_, cles) in enumerate(PHASES_GESTEAU) if any(etat.startswith(c) for c in cles)), None)
    return {"code": p["code"], "etat": p.get("etat"), "rang": rang, "phases": [x[0] for x in PHASES_GESTEAU],
            "lien": p.get("lien_gesteau"), "date": cat.get("date_extraction"), "date_txt": date_fr(cat.get("date_extraction")), "adoption": p.get("date_adoption"),
            "validation": p.get("date_validation"), "porteur": p.get("porteur"), "site": p.get("site"),
            "date_court": date_court(cat.get("date_extraction"))}


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


def date_court(iso: Optional[str]) -> str:
    """« 2026-12-07 » -> « 07/12/26 »."""
    try:
        a, m, j = (iso or "")[:10].split("-")
        return f"{j}/{m}/{a[2:]}"
    except ValueError:
        return iso or ""


def date_fr(iso: Optional[str]) -> str:
    """« 2026-12-07 » -> « 7 décembre 2026 »."""
    try:
        a, mo, j = (int(x) for x in (iso or "").split("-"))
        return f"{j} {MOIS[mo - 1]} {a}"
    except ValueError:
        return iso or "date inconnue"


def _m(v: Optional[float]) -> Optional[float]:
    return None if v is None else v / 1e6


def _point_nodal(data: Dict[str, Any]) -> Dict[str, Any]:
    """Point nodal du territoire ; à défaut, celui lu dans le livrable du programme d'actions (scénario « PTGE adopté »)."""
    pn = data.get("point_nodal") or {}
    if pn:
        return dict(pn, _source="Données du territoire (bilan hydrologique saisi dans Grist)")
    for s in data.get("scenarios", []):
        p = (s.get("programme") or {}).get("point_nodal")
        if p:
            return dict(p, _source="Livrable « " + s["programme"].get("source", "programme d'actions") + f" » (statut : "
                                   f"{s['programme'].get('statut', 'à vérifier')})")
    return {}


# ---------------------------------------------------------------------------------------------
# Qualification des indicateurs (lot 3, 27/12/2026)
# Chaque chiffre de l'écran « Comprendre le territoire » porte sa nature. Une donnée absente reste « manquante » : aucune
# valeur par défaut, aucun chiffre du territoire fictif de démonstration n'est affiché à sa place.
# ---------------------------------------------------------------------------------------------
NATURES = {
    "observee": ("Observée", "Valeur mesurée, déclarée ou publiée par un organisme (BNPE, recensement agricole, SDAGE, arrêté)."),
    "estimee": ("Estimée", "Valeur calculée hors du modèle TERRITEAU à partir d'autres données ou d'une hypothèse "
                           "(reconstitution, moyenne pondérée, résultat d'une étude, typologie proposée)."),
    "simulee": ("Simulation", "Résultat du moteur TERRITEAU : dépend des hypothèses retenues et reste à valider en comité."),
    "manquante": ("Manquante", "Donnée non disponible : aucune valeur par défaut n'est affichée à sa place."),
}


def _ind(lib, v, unite, dec, nature, definition="", src="", annee="", echelle="", form="", niveau=1):
    """Indicateur qualifié. ``nature`` : observee, estimee, simulee (forcée à « manquante » si la valeur est absente).
    ``niveau`` 1 = chiffre clé, toujours visible ; 2 = détail, sous « Tous les indicateurs »."""
    manque = v is None or v == ""
    nat = "manquante" if manque else nature
    return {"lib": lib, "v": None if manque else v, "unite": unite, "dec": dec, "nature": nat, "nature_lib": NATURES[nat][0],
            "definition": definition, "src": src, "annee": annee, "echelle": echelle, "form": form, "niveau": niveau}


def gabarit_fictif(data: Dict[str, Any]) -> bool:
    """PTGE ouvert depuis Grist sans jeu de données TERRITEAU : le moteur a chargé le territoire fictif (gabarit)."""
    return bool((data.get("_grist") or {}).get("gabarit_fictif"))


def volume_reference(data: Dict[str, Any]) -> Dict[str, Any]:
    """Nature du volume que le moteur utilise comme plafond actuel de l'irrigation (``volume_prelevable_actuel_mm3``).

    Trois cas : volume prélevable notifié lu dans Grist ; prélèvements déclarés (BNPE) utilisés faute de volume
    notifié à l'échelle du PTGE (Garonne Amont, Isle) ; valeur absente. Un prélèvement BNPE n'est jamais présenté comme
    un volume prélevable."""
    t = data["territoire"]
    prov = ((data.get("_grist") or {}).get("provenance") or {}).get("volume_prelevable")
    v = t.get("volume_prelevable_actuel_mm3")
    if prov:
        nat = "estimee" if (prov.get("donnee") or "").lower().startswith(("estim", "hypoth")) else "observee"
        return {"notifie": True, "valeur": v, "nature": nat, "annee": prov.get("annee") or "",
                "lib": "Volume prélevable notifié (irrigation, étiage)",
                "note": "Volume prélevable lu dans le référentiel Grist (table Volumes_eau, nature « prélevable »). "
                        + (prov.get("source") or "") + (f" Statut : {prov['statut']}." if prov.get("statut") else "")}
    if gabarit_fictif(data) or v is None:
        return {"notifie": False, "valeur": None, "nature": "manquante", "annee": "", "lib": "Volume prélevable notifié (irrigation)",
                "note": "Aucun volume prélevable dans le référentiel Grist pour ce PTGE."}
    if t.get("volume_prelevable_nature") == "prelevements_bnpe":
        an = t.get("volume_prelevable_annee") or 2018
        return {"notifie": False, "valeur": v, "nature": "observee", "annee": an,
                "lib": f"Prélèvements d'irrigation déclarés ({an}, BNPE)",
                "note": (t.get("volume_prelevable_note") or "") + " TERRITEAU utilise ce volume comme référence actuelle de "
                        "l'irrigation dans ses calculs ; ce n'est pas un volume prélevable."}
    return {"notifie": False, "valeur": v, "nature": "estimee", "annee": "", "lib": "Volume de référence de l'irrigation (nature à préciser)",
            "note": (t.get("volume_prelevable_note") or "") + " Nature de la valeur non documentée : à préciser dans Grist."}


def reperes(data: Dict[str, Any], ref: Dict[str, Any], calc: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les quatre blocs de « Comprendre le territoire ». Chaque indicateur est qualifié (observée, estimée, simulation,
    manquante) et documenté (définition, unité, année, échelle, source).

    PTGE sans jeu de données (gabarit fictif) : seules les valeurs lues dans Grist ou dans le périmètre du PTGE sont
    affichées ; tout ce qui viendrait du territoire fictif est « manquant » et aucune simulation n'est montrée."""
    fictif = gabarit_fictif(data)
    if fictif:
        calc = None
    t = data["territoire"]
    prov = (data.get("_grist") or {}).get("provenance") or {}
    pn = _point_nodal(data)
    if fictif and (prov.get("programme") or {}).get("origine") != "Grist":
        pn = {}
    act = calc["actuel"]["esp"] if calc else {}
    hist = deficit_reference(pn, 0.0, data.get("horizons", {})) if pn.get("bilans") else None
    sim = "Simulation TERRITEAU de la situation actuelle (moyenne des années types pondérées)"
    perim = "Périmètre du PTGE"
    perim_el = "Périmètre élargi du PTGE (zones hydrographiques et périmètre de l'OUGC)"

    def _f(cle):          # valeur du jeu de données : absente pour un PTGE sans jeu de données
        return None if fictif else t.get(cle)

    surface_grist = bool(t.get("surface_km2"))
    territoire = {"id": "territoire", "titre": "Le territoire", "icone": "fr-icon-map-pin-2-line",
                  "indicateurs": [
                      _ind("Surface", ref.get("surface_km2"), "km²", 0, "observee" if surface_grist else "estimee",
                           "Surface du périmètre du PTGE.",
                           "Saisie dans le référentiel Grist du PTGE." if surface_grist else
                           "Calculée sur la carte du périmètre élargi : zones hydrographiques BD Carthage et périmètre de "
                           "gestion collective de l'OUGC (Sandre).", "", perim if surface_grist else perim_el, "territoire"),
                      _ind("Communes", ref.get("n_communes"), "", 0, "estimee",
                           "Nombre de communes qui recoupent le périmètre élargi.",
                           "Communes 2025 (Sandre, d'après l'IGN) croisées avec le périmètre reconstitué.", 2025, perim_el),
                      _ind("Sous-bassins d'analyse", None if fictif else (ref.get("n_sous_bassins") or None), "", 0, "estimee",
                           "Regroupements de zones hydrographiques proposés pour l'analyse.",
                           "Proposition TERRITEAU, à valider en comité.", "", perim, niveau=2),
                      _ind("Masses d'eau", None if fictif else ref.get("n_masses_eau"), "", 0, "observee",
                           "Masses d'eau du SDAGE comprises dans le périmètre.", "SDAGE ; à saisir dans le référentiel Grist.",
                           "", perim, "territoire", niveau=2),
                      _ind("Point nodal de référence", pn.get("nom") or pn.get("point"), "", None, "observee",
                           "Station où le SDAGE fixe le débit d'objectif d'étiage (DOE) du territoire.",
                           pn.get("_source") or "Point nodal du SDAGE : à saisir dans Grist (bilan hydrologique).", "",
                           "Point nodal", "volumes"),
                  ]}

    vr = volume_reference(data)
    red = _f("reduction_reglementaire_pct")
    red_nat = t.get("reduction_nature") or "estimee"
    ressource = {"id": "ressource", "titre": "La ressource et les milieux", "icone": "fr-icon-drop-line",
                 "indicateurs": [
                     _ind("Débit d'objectif d'étiage (DOE)", pn.get("doe_m3s"), "m³/s", 1, "observee",
                          "Débit au point nodal au-dessus duquel sont assurés la coexistence des usages et le bon "
                          "fonctionnement du milieu aquatique (SDAGE).",
                          f"SDAGE, point nodal {pn.get('nom') or pn.get('point') or ''}. {pn.get('_source', '')}", "",
                          "Point nodal", "volumes"),
                      _ind("Déficit à l'étiage, année sèche 1 sur 5", _m(hist["valeur"]) if hist else None, "Mm³", 1, "estimee",
                          "Volume qui manque à la rivière pour tenir le DOE une année sèche sur cinq (situation historique).",
                          (f"Étude du territoire (PGE, HMUC). {hist.get('note', '')}. {pn.get('_source', '')}" if hist else
                           "Bilan hydrologique au point nodal (PGE, étude HMUC) : à saisir dans Grist."), "", "Point nodal", "volumes"),
                     _ind("Volume prélevable notifié pour l'irrigation", vr["valeur"] if vr["notifie"] else None, "Mm³", 1,
                          vr["nature"], "Volume que l'irrigation peut prélever chaque année à l'étiage, fixé par l'État "
                          "(autorisation unique de prélèvement de l'OUGC, à l'échelle du PTGE).",
                          vr["note"] if vr["notifie"] else ("Non disponible à l'échelle du PTGE. " + vr["note"]),
                          vr["annee"] if vr["notifie"] else "", perim, "volumes"),
                     _ind("Baisse prévue des volumes autorisés", red if red_nat != "hypothese_provisoire" else None, "%", 1, "estimee",
                          "Réduction des volumes autorisés de l'irrigation prévue par les AUP révisées.",
                          (t.get("reduction_note") or "") + (" Les simulations utilisent provisoirement "
                          f"{red:g} %, hypothèse à remplacer." if red_nat == "hypothese_provisoire" and red is not None else ""),
                          "", perim, "volumes", niveau=2),
                 ]}

    # Usages : prélèvements déclarés (BNPE) d'une même année, puis résultats simulés, jamais additionnés entre eux
    aep, ind_ = _f("aep_total_mm3"), _f("industrie_mm3")
    irr_decl = vr["valeur"] if (vr["nature"] == "observee" and not vr["notifie"]) else None
    au = {u.get("usage"): u for u in (t.get("autres_usages") or [])} if not fictif else {}
    total = (aep + ind_ + irr_decl) if None not in (aep, ind_, irr_decl) else None
    bnpe = "Banque nationale des prélèvements quantitatifs en eau (BNPE, OFB), 2018."
    prel_sim, besoin = _m(act.get("preleve_agri")), _m(act.get("besoin_v95"))
    usages = {"id": "usages", "titre": "Les usages de l'eau", "icone": "fr-icon-community-line",
              "indicateurs": [
                  _ind("Prélèvements déclarés, tous usages (hors canaux)", total, "Mm³/an", 1, "observee",
                       "Somme des prélèvements déclarés pour l'eau potable, l'industrie et l'irrigation la même année. "
                       "Non calculée si l'un des trois manque.", bnpe, 2018, perim),
                  _ind("Eau potable", aep, "Mm³/an", 1, "observee", "Prélèvements déclarés pour l'alimentation en eau potable.",
                       bnpe + " " + ((au.get("Eau potable") or {}).get("valeur") or ""), 2018, perim, "volumes"),
                  _ind("Industrie", ind_, "Mm³/an", 1, "observee", "Prélèvements déclarés par les activités industrielles.",
                       bnpe, 2018, perim, "volumes"),
                  _ind("Irrigation", irr_decl, "Mm³/an", 1, "observee", "Prélèvements déclarés pour l'irrigation agricole.",
                       bnpe if irr_decl is not None else "Prélèvements déclarés (BNPE) : à saisir dans Grist.", 2018, perim, "volumes"),
                  _ind("Part de l'irrigation", (irr_decl / total * 100) if (irr_decl and total) else None, "%", 0, "observee",
                       "Prélèvements d'irrigation ÷ prélèvements tous usages (hors canaux), la même année.", bnpe, 2018, perim),
                  _ind("Prises des canaux (en grande partie restituées)", (au.get("Canaux") or {}).get("volume_mm3"), "Mm³/an", 1,
                       "observee", "Eau dérivée par les canaux ; l'essentiel revient au milieu : ce n'est pas une consommation.",
                       (au.get("Canaux") or {}).get("valeur") or bnpe, 2018, perim, niveau=2),
                  _ind("Surface irriguée", _surface_irriguee(calc), "ha", 0, "estimee",
                       "Surface irriguée des exploitations types du territoire.",
                       "Recensement agricole 2020 (Agreste) et assolement du RPG 2024, répartis par type d'exploitation.",
                       "2020-2024", perim, niveau=2),
                  _ind("Irrigation : prélèvements simulés, situation actuelle", prel_sim, "Mm³/an", 1, "simulee",
                       "Eau prélevée pour l'irrigation par les exploitations types dans la simulation de la situation actuelle. "
                       "À comparer aux prélèvements déclarés pour juger du calage.", sim + ".", "actuel", perim, niveau=2),
                  _ind("Irrigation : besoin des cultures, année sèche 1 sur 5", besoin, "Mm³", 1, "simulee",
                       "Eau qu'il faudrait apporter aux cultures irriguées une année sèche sur cinq pour un rendement non limité "
                       "par l'eau. Ce n'est ni un prélèvement ni un volume autorisé.",
                       "Calcul TERRITEAU avec des abaques CropWat provisoires (en attendant OPTIRRIG, INRAE).", "actuel", perim, niveau=2),
              ],
              "repartition": [(n, v) for n, v in (("Eau potable", aep), ("Industrie", ind_), ("Irrigation", irr_decl)) if v]
              if total else []}

    economie = {"id": "economie", "titre": "L'économie agricole", "icone": "fr-icon-plant-line",
                "indicateurs": [
                    _ind("Exploitations agricoles", None if fictif else (ref.get("n_exploitations") or None), "", 0, "estimee",
                         "Exploitations du périmètre, classées en types (orientation, accès à l'eau, sol).",
                         "Recensement agricole 2020 ; communes sous secret statistique imputées.", 2020, perim, "agricoles"),
                    _ind("Types d'exploitation", None if fictif else (ref.get("n_types") or None), "", 0, "estimee",
                         "Typologie proposée par TERRITEAU (guide INRAE, phase 1).", "Proposition à valider en comité.", "", perim,
                         "agricoles", niveau=2),
                    _ind("Valeur ajoutée agricole", _m(act.get("va")), "M€/an", 1, "simulee",
                         "Ventes moins consommations intermédiaires (semences, engrais, énergie, eau…) des exploitations.",
                         f"{sim}, modèle de l'annexe 5 du guide INRAE ; références économiques RICA Occitanie.", "actuel", perim, "economie"),
                    _ind("Valeur ajoutée des filières liées", _m(act.get("va_filieres")), "M€/an", 1, "simulee",
                         "Valeur ajoutée des filières d'aval (collecte, transformation) liée à la production du territoire.",
                         "Production simulée × valeur ajoutée par unité (tableaux entrées-sorties) : hypothèse à valider avec "
                         "les opérateurs.", "actuel", perim, "economie", niveau=2),
                    _ind("Emplois agricoles et des filières", ((act.get("emplois_agri", 0) + act.get("emplois_filieres", 0)) or None)
                         if act else None, "emplois", 0, "simulee", "Emplois des exploitations et des filières liées.",
                         "Unités de travail des exploitations types (RICA) et emplois des filières par 1 000 t produites.", "actuel",
                         perim, niveau=2),
                ]}
    return [territoire, ressource, usages, economie]


def _surface_irriguee(calc) -> Optional[float]:
    """Surface irriguée de la situation actuelle (année médiane), sommée sur les types d'exploitation."""
    if not calc:
        return None
    s = 0.0
    for t in calc["actuel"]["annees"]["mediane"]["types"].values():
        s += t["n"] * sum(l.get("ha", 0) for l in t["lignes"] if l.get("irrigue"))
    return s or None


def sans_programme(calc: Optional[Dict[str, Any]], statut: Dict[str, str], horizon: str) -> Optional[Dict[str, Any]]:
    """Aperçu du scénario de référence : seulement pour un PTGE calculable (ou la démonstration, signalée fictive)."""
    if not calc or statut["code"] not in ("calculable",):
        return None
    a, r = calc["actuel"]["esp"], calc["res"]["S0"]["esp"]
    pr = calc["res"]["S0"].get("point_nodal")
    hist = deficit_reference(calc["ctx"]["data"].get("point_nodal") or {}, 0.0, {}) if pr else None
    pa = {"deficit": hist["valeur"]} if hist else None   # aujourd'hui : déficit historique du livrable
    va_a, va_r = (a["va"] + a["va_filieres"]) / 1e6, (r["va"] + r["va_filieres"]) / 1e6
    out = [{"libelle": "Valeur ajoutée agriculture et filières", "actuel": va_a, "ref": va_r, "unite": "M€/an", "dec": 1, "sens": 1, "expl": "va",
            "src": "Richesse créée chaque année par les exploitations et les filières d'aval (ventes moins achats de biens et services). "
                   f"Aujourd'hui : simulation de la situation actuelle. En {horizon} : même calcul avec le climat de {horizon}, les volumes "
                   "prélevables réduits et l'adaptation spontanée des assolements (scénario sans nouveau programme)."},
           {"libelle": "Exploitations sous le seuil de revenu", "actuel": a["nb_sous_seuil"], "ref": r["nb_sous_seuil"], "unite": "", "dec": 0, "sens": -1, "expl": "sous_seuil",
            "src": "Nombre d'exploitations dont le revenu moyen par actif familial passe sous le seuil retenu (hypothèse « seuil de "
                   "revenu », à valider en comité). Revenu simulé pour chaque exploitation type, puis multiplié par le nombre d'exploitations du type."}]
    if pa and pr:
        out.append({"libelle": "Déficit à l'étiage au point nodal (1 année sur 5)", "actuel": pa["deficit"] / 1e6, "ref": pr["deficit"] / 1e6,
                    "unite": "Mm³", "dec": 1, "sens": -1, "expl": "deficit",
                    "src": "Volume qui manque à la rivière pour tenir le débit d'objectif d'étiage une année sèche sur cinq. Aujourd'hui : "
                           "déficit historique lu dans le livrable du PTGE. En " + horizon + " : " + (pr.get("note_reference") or
                           "déficit projeté") + " Moins la part des prélèvements agricoles qui baisse avec la réduction des volumes."})
    out.append({"libelle": "Prélèvements d'irrigation", "actuel": a["preleve_agri"] / 1e6, "ref": r["preleve_agri"] / 1e6,
                "unite": "Mm³/an", "dec": 1, "sens": -1, "expl": "preleve",
                "src": "Eau prélevée pour l'irrigation par les exploitations types, simulée aujourd'hui et à l'horizon. Plafond : "
                       "le volume de référence actuel (prélèvements déclarés ou volume notifié, voir « La ressource »), réduit "
                       "du pourcentage de baisse prévue des volumes autorisés."})
    for k in out:   # nature des deux colonnes : tout est simulé, sauf le déficit actuel lu dans l'étude du territoire
        na = "estimee" if k["expl"] == "deficit" else "simulee"
        k["nature_actuel"], k["nature_ref"] = (na, NATURES[na][0]), ("simulee", NATURES["simulee"][0])
    return {"horizon": horizon, "indicateurs": out}


def perimetre_gesteau(gesteau: Optional[Dict[str, Any]]) -> Optional[str]:
    """Nom du fichier du périmètre Gest'eau du PTGE (donnees/perimetres/gesteau/<code>.geojson), s'il existe."""
    if not gesteau:
        return None
    f = os.path.join(ICI, "donnees", "perimetres", "gesteau", gesteau["code"] + ".geojson")
    return gesteau["code"] + ".geojson" if os.path.isfile(f) else None


def scenarios_analyses(calc: Optional[Dict[str, Any]], etat: Dict[str, Any], statut: Dict[str, str]) -> List[Dict[str, Any]]:
    """Synthèse des scénarios examinés dans l'Analyse : déficit au point nodal (effet hydrologique) et VAN économique.

    L'ancien indicateur « eau gagnée » (somme d'économies et de volumes mobilisés) n'est plus affiché (arbitrage D5) : les
    effets sur l'eau seront présentés par catégorie, sans addition, dans l'Analyse."""
    if not calc or statut["code"] not in ("calculable",):
        return []
    out = []
    for s in etat["scenarios"]:
        sid = s["id"]
        if sid == "S0" or sid not in calc["res"]:
            continue
        ev = calc["ev"].get(sid) or {}
        pn = calc["res"][sid].get("point_nodal")
        out.append({"id": sid, "nom": s["nom"], "description": s.get("description", ""), "statut": s.get("statut"),
                    "van_eco": _m(ev.get("van_eco")),
                    "deficit": _m(pn["deficit"]) if pn else None})
    return out


def prochaines_etapes(gesteau: Optional[Dict[str, Any]], manques: List[str], etat: Dict[str, Any]) -> List[Dict[str, str]]:
    """Prochaines étapes du PTGE : étape suivante de la démarche, scénarios à examiner, principales données à compléter."""
    out = []
    if gesteau and gesteau.get("rang") is not None and gesteau["rang"] + 1 < len(gesteau["phases"]):
        out.append({"quoi": f"Démarche : préparer l'étape « {gesteau['phases'][gesteau['rang'] + 1]} »", "ou": "animation"})
    a_examiner = [s["nom"] for s in etat["scenarios"] if s.get("statut") in ("propose", "a_examiner", "en_cours")]
    if a_examiner:
        out.append({"quoi": "Examiner puis faire valider en comité les scénarios : " + ", ".join(a_examiner), "ou": "analyse"})
    for x in manques[:5]:
        out.append({"quoi": "Compléter : " + x, "ou": "donnees"})
    return out


def a_completer(data: Dict[str, Any], ref: Dict[str, Any]) -> List[str]:
    """Principales données à compléter : manques signalés par le référentiel Grist, puis trous du référentiel local."""
    out = list((data.get("_grist") or {}).get("manques") or [])
    t = data["territoire"]
    if not ref.get("surface_km2"):
        out.append("Surface du périmètre")
    if not ref.get("n_masses_eau"):
        out.append("Masses d'eau du périmètre")
    if not _point_nodal(data):
        out.append("Point nodal, DOE et bilan hydrologique (PGE, étude HMUC)")
    fictif = gabarit_fictif(data)
    if not volume_reference(data)["notifie"]:
        out.append("Volume prélevable notifié pour l'irrigation, à l'échelle du PTGE")
    if fictif or not t.get("aep_total_mm3"):
        out.append("Prélèvements pour l'eau potable (BNPE)")
    if fictif or t.get("industrie_mm3") is None:
        out.append("Prélèvements industriels (BNPE)")
    if t.get("reduction_nature") == "hypothese_provisoire":
        out.append("Baisse prévue des volumes autorisés (AUP révisée) : hypothèse provisoire utilisée")
    if ref.get("statut_typologie") != "valide":
        out.append("Validation de la typologie des exploitations en comité")
    if "à préciser" in (ref.get("structure_porteuse") or "") or not ref.get("structure_porteuse"):
        out.append("Structure porteuse")
    vus, res = set(), []
    for x in out:
        lib = x if isinstance(x, str) else (x.get("libelle") or x.get("donnee") or str(x))
        if lib not in vus:
            vus.add(lib)
            res.append(lib)
    return res
