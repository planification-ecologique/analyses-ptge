# -*- coding: utf-8 -*-
"""
Diagnostic du territoire d'un PTGE : extraction des données publiques (module Diagnostic, 28/12/2026)
=====================================================================================================
Chaque bloc enregistre sa source, son adresse, sa date d'extraction et sa nature (observée, estimée). Un bloc qui échoue
est noté « erreur » : l'application affiche alors « Analyse à approfondir », jamais une valeur inventée.

Sources : Hub'Eau (BNPE, hydrométrie, ONDE, piézométrie), Sandre (BD TOPAGE 2019, masses d'eau EDL 2019, ROE, STEU),
Open-Meteo (réanalyses ERA5 et ERA5-Land, Copernicus), geo.api.gouv.fr (populations INSEE), TACCT (OTEX 2020),
VigiEau (historique des restrictions par commune, data.gouv.fr).

    python outils/diagnostic_extraire.py loire_rhone_alpes [bloc ...]
    python outils/diagnostic_extraire.py vigieau <chemin historique-communes.zip> loire_rhone_alpes isle garonne_amont

Sortie : donnees/diagnostic/<territoire>/diagnostic.json et couches/*.geojson (géométries simplifiées, WGS84).
"""
from __future__ import annotations

import csv
import io
import json
import math
import os
import sys
import time
import zipfile
from collections import defaultdict

import requests
from shapely.geometry import Point, box, mapping, shape
from shapely.ops import transform  # noqa: F401
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
from pyproj import Transformer

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DON = os.path.join(RACINE, "donnees")
UA = {"User-Agent": "territeau-diagnostic"}
HUBEAU = "https://hubeau.eaufrance.fr/api"
SANDRE = "https://services.sandre.eaufrance.fr/geo"
AUJ = time.strftime("%Y-%m-%d")
L93 = Transformer.from_crs(4326, 2154, always_xy=True).transform
ANNEES = list(range(2013, int(AUJ[:4])))          # BNPE : dernières années souvent incomplètes, signalé dans les métadonnées


# ---------------------------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------------------------
def get(url, params=None, essais=4, brut=False):
    for i in range(essais):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=240)
            if r.status_code in (200, 206):
                return r.content if brut else r.json()
            if r.status_code == 404:
                return None
        except (requests.RequestException, ValueError):
            pass
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url} inaccessible")


def hubeau(chemin, params):
    """Toutes les pages d'une requête Hub'Eau."""
    out, url, p = [], f"{HUBEAU}/{chemin}", dict(params, size=params.get("size", 5000))
    while url:
        d = get(url, p) or {}
        out += d.get("data") or []
        url, p = d.get("next"), None
    return out


def wfs(service, couche, bbox, pas=5000):
    """Entités d'une couche WFS du Sandre dans une emprise (lon_min, lat_min, lon_max, lat_max), en GeoJSON."""
    out, debut = [], 0
    b = f"{bbox[1]},{bbox[0]},{bbox[3]},{bbox[2]},urn:ogc:def:crs:EPSG::4326"
    while True:
        d = get(f"{SANDRE}/{service}", {"SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": couche,
                                        "COUNT": pas, "STARTINDEX": debut, "OUTPUTFORMAT": "GEOJSON", "BBOX": b})
        f = (d or {}).get("features") or []
        out += f
        if len(f) < pas:
            return out
        debut += pas


def km(geom) -> float:
    return transform(L93, geom).length / 1000


def km2(geom) -> float:
    return transform(L93, geom).area / 1e6


def ecrire_couche(dossier, nom, features, tol=0.0008):
    fs = []
    for f in features:
        g = f["geometry"]
        if tol and g.geom_type not in ("Point", "MultiPoint"):
            g = g.simplify(tol, preserve_topology=True)
        gj = json.loads(json.dumps(mapping(g)), parse_float=lambda x: round(float(x), 5))
        fs.append({"type": "Feature", "properties": f["properties"], "geometry": gj})
    with open(os.path.join(dossier, "couches", f"{nom}.geojson"), "w", encoding="utf-8") as h:
        json.dump({"type": "FeatureCollection", "features": fs}, h, ensure_ascii=False, separators=(",", ":"))
    return len(fs)


def meta(source, url, nature="observée", **k):
    return dict({"source": source, "url": url, "extraction": AUJ, "nature": nature}, **k)


# ---------------------------------------------------------------------------------------------
# Territoire
# ---------------------------------------------------------------------------------------------
class Territoire:
    def __init__(self, ident):
        self.id = ident
        g = json.load(open(os.path.join(DON, "perimetres", f"{ident}.geojson"), encoding="utf-8"))
        self.perim = next(shape(f["geometry"]) for f in g["features"] if f["properties"].get("code") == "strict")
        self.sb = {f["properties"]["code"]: (f["properties"].get("nom"), shape(f["geometry"]))
                   for f in g["features"] if f["properties"].get("nature") == "sous_bassin"}
        self.bbox = self.perim.bounds
        self.dossier = os.path.join(DON, "diagnostic", ident)
        os.makedirs(os.path.join(self.dossier, "couches"), exist_ok=True)
        with open(os.path.join(DON, "perimetres", f"{ident}_communes.csv"), encoding="utf-8-sig") as h:
            self.communes = [r for r in csv.DictReader(h, delimiter=";")]
        for c in self.communes:
            c["code"] = c["code"].zfill(5)
        self.deps = sorted({c["codeDepartement"].zfill(2) for c in self.communes})
        self.ter = json.load(open(os.path.join(DON, f"territoire_{ident}.json"), encoding="utf-8"))
        f = os.path.join(self.dossier, "diagnostic.json")
        self.d = json.load(open(f, encoding="utf-8")) if os.path.isfile(f) else {}

    def dedans(self, lon, lat):
        return lon is not None and lat is not None and self.perim.contains(Point(lon, lat))

    def sous_bassin(self, lon, lat):
        p = Point(lon, lat)
        return next((k for k, (_, g) in self.sb.items() if g.contains(p)), None)

    def sauver(self):
        self.d["perimetre"] = {"surface_km2": round(km2(self.perim), 1), "bbox": [round(x, 4) for x in self.bbox],
                               "sous_bassins": {k: n for k, (n, _) in self.sb.items()}}
        with open(os.path.join(self.dossier, "diagnostic.json"), "w", encoding="utf-8") as h:
            json.dump(self.d, h, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------------------------
# Blocs
# ---------------------------------------------------------------------------------------------
def prelevements(T):
    """BNPE : volumes déclarés par année, usage et milieu ; ouvrages localisés dans le périmètre (point dans le polygone)."""
    milieu = {}
    for dep in T.deps:
        for o in hubeau("v1/prelevements/referentiel/ouvrages", {"code_departement": dep, "fields": "code_ouvrage,code_type_milieu"}):
            milieu[o["code_ouvrage"]] = o.get("code_type_milieu")
    par_usage, par_milieu, par_sb = defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float))
    ouvrages, libelles = {}, {}
    for an in ANNEES:
        for dep in T.deps:
            for l in hubeau("v1/prelevements/chroniques", {"code_departement": dep, "annee": an, "fields":
                            "code_ouvrage,nom_ouvrage,code_usage,libelle_usage,volume,longitude,latitude,nom_commune"}):
                v = l.get("volume") or 0
                if not v or not T.dedans(l.get("longitude"), l.get("latitude")):
                    continue
                u = l.get("code_usage") or "?"
                libelles[u] = (l.get("libelle_usage") or u).capitalize()
                par_usage[str(an)][u] += v
                par_milieu[str(an)][u + "|" + {"SOUT": "souterrain", "CONT": "superficiel"}.get(milieu.get(l["code_ouvrage"]), "non renseigné")] += v
                sb = T.sous_bassin(l["longitude"], l["latitude"])
                par_sb[str(an)][f"{sb or 'hors'}|{u}"] += v
                o = ouvrages.setdefault(l["code_ouvrage"], {"nom": l.get("nom_ouvrage"), "commune": l.get("nom_commune"), "usage": u,
                                                            "milieu": milieu.get(l["code_ouvrage"]), "lon": l["longitude"], "lat": l["latitude"], "v": {}})
                o["v"][str(an)] = o["v"].get(str(an), 0) + v
        print("  BNPE", an, round(sum(par_usage[str(an)].values()) / 1e6, 2), "Mm³")
    annees = [a for a in map(str, ANNEES) if par_usage.get(a)]
    recents = annees[-3:]
    feats = []
    for code, o in ouvrages.items():
        moy = sum(o["v"].get(a, 0) for a in recents) / max(1, len(recents))
        feats.append({"geometry": Point(o["lon"], o["lat"]), "properties": {
            "code": code, "nom": o["nom"], "commune": o["commune"], "usage": o["usage"], "usage_lib": libelles.get(o["usage"], o["usage"]),
            "milieu": {"SOUT": "souterrain", "CONT": "superficiel"}.get(o["milieu"], "non renseigné"), "m3_moyen": round(moy)}})
    n = ecrire_couche(T.dossier, "prelevements", feats, tol=0)
    T.d["prelevements"] = {
        "meta": meta("BNPE (OFB, agences de l'eau), API Hub'Eau « Prélèvements en eau »", "https://hubeau.eaufrance.fr/page/api-prelevements-eau",
                     limites="Volumes déclarés pour la redevance (au-dessus de 10 000 m³/an, 7 000 m³ en ZRE). Les dernières années peuvent "
                             "être incomplètes. Ouvrage rattaché au périmètre par ses coordonnées, parfois estimées au kilomètre près. "
                             "Ce sont des prélèvements, jamais des volumes prélevables."),
        "usages": libelles, "annees": annees,
        "par_usage": {a: {u: round(v) for u, v in par_usage[a].items()} for a in annees},
        "par_milieu": {a: {m: round(v) for m, v in par_milieu[a].items()} for a in annees},
        "par_sous_bassin": {a: {k: round(v) for k, v in par_sb[a].items()} for a in annees},
        "ouvrages": n}


def hydrometrie(T):
    """Stations hydrométriques du périmètre ; chronique journalière (10 ans) de la station de référence."""
    b = ",".join(str(round(x, 4)) for x in T.bbox)
    surf = {x["code_site"]: x.get("surface_bv") for x in hubeau("v2/hydrometrie/referentiel/sites", {"bbox": b, "size": 2000})}
    st = []
    for s in hubeau("v2/hydrometrie/referentiel/stations", {"bbox": b, "size": 2000}):
        lon, lat = float(s.get("longitude_station") or "nan"), float(s.get("latitude_station") or "nan")
        if math.isnan(lon) or not T.dedans(lon, lat):
            continue
        st.append(dict(s, longitude=lon, latitude=lat, en_service=str(s.get("en_service")) == "True", surface_bv=surf.get(s.get("code_site"))))
    feats = [{"geometry": Point(s["longitude"], s["latitude"]), "properties": {
        "code": s["code_station"], "nom": s.get("libelle_station"), "cours_eau": s.get("libelle_cours_eau"),
        "en_service": s["en_service"], "surface_bv": s.get("surface_bv")}} for s in st]
    ecrire_couche(T.dossier, "stations_hydro", feats, tol=0)
    # points nodaux connus (Grist ou étude HMUC du territoire)
    points = []
    hm = (T.ter["territoire"].get("hmuc") or {}).get("points") or []
    for p in hm:
        s = next((x for x in st if x["code_station"] == p.get("station") or x["code_station"][:8] == (p.get("station") or "")[:8]), None)
        if s:
            points.append({"nom": p["nom"], "station": p["station"], "lon": s["longitude"], "lat": s["latitude"], "source": "étude HMUC"})
    fixe = {"garonne_amont": "O0800010"}.get(T.id)
    cand = [fixe] if fixe else [s["code_site"] for s in sorted([s for s in st if s.get("en_service") and s.get("surface_bv")],
                                                                 key=lambda s: -float(s["surface_bv"]))]
    ref, serie, debut = None, [], f"{int(AUJ[:4]) - 10}-01-01"
    for code in list(dict.fromkeys(cand))[:8]:     # station de plus grand bassin qui publie des débits journaliers
        serie = [[l["date_obs_elab"], round(l["resultat_obs_elab"] / 1000, 3)] for l in hubeau("v2/hydrometrie/obs_elab", {
            "code_entite": code, "grandeur_hydro_elab": "QmnJ", "date_debut_obs_elab": debut,
            "fields": "date_obs_elab,resultat_obs_elab", "size": 20000}) if l.get("resultat_obs_elab") is not None]
        serie = sorted(dict((d_, v) for d_, v in sorted(serie)).items())   # une valeur par jour (plusieurs stations par site)
        serie = [list(x) for x in serie]
        if len(serie) > 2000:
            ref = code
            break
    nom_ref = next((s.get("libelle_station") for s in st if s["code_station"].startswith(ref or "#")), ref)
    T.d["hydrometrie"] = {"meta": meta("Hydrométrie (Hub'Eau, réseau des DREAL et de la CNR)", "https://hubeau.eaufrance.fr/page/api-hydrometrie"),
                          "stations": len(st), "en_service": sum(1 for s in st if s.get("en_service")), "points_nodaux": points,
                          "reference": {"code": ref, "nom": nom_ref, "choix": "point nodal du PTGE" if T.id == "garonne_amont" else
                                        "station en service drainant le plus grand bassin versant du périmètre"},
                          "qmj": serie}


def onde(T):
    """Réseau ONDE (OFB) : stations et observations des campagnes estivales (mai à septembre)."""
    b = ",".join(str(round(x, 4)) for x in T.bbox)
    st = [s for s in hubeau("v1/ecoulement/stations", {"bbox": b}) or [] if s and T.dedans(s.get("longitude"), s.get("latitude"))]
    codes = {s["code_station"] for s in st}
    obs = []
    for dep in T.deps:
        obs += [o for o in hubeau("v1/ecoulement/observations", {"code_departement": dep, "fields":
                "code_station,date_observation,code_ecoulement,libelle_ecoulement,libelle_type_campagne"}) or []
                if o and o.get("code_station") in codes and o.get("date_observation")]
    par_an = defaultdict(lambda: defaultdict(int))
    assec_station = defaultdict(int)
    for o in obs:
        mois = int(o["date_observation"][5:7])
        if not 5 <= mois <= 9:
            continue
        lib = o.get("libelle_ecoulement") or "?"
        par_an[o["date_observation"][:4]][lib] += 1
        if "assec" in lib.lower():
            assec_station[o["code_station"]] += 1
    feats = [{"geometry": Point(s["longitude"], s["latitude"]), "properties": {"code": s["code_station"], "nom": s.get("libelle_station"),
              "assecs": assec_station.get(s["code_station"], 0)}} for s in st]
    ecrire_couche(T.dossier, "onde", feats, tol=0)
    T.d["onde"] = {"meta": meta("Observatoire national des étiages ONDE (OFB), API Hub'Eau « Écoulement des cours d'eau »",
                                "https://hubeau.eaufrance.fr/page/api-ecoulement"),
                   "stations": len(st), "par_annee": {a: dict(v) for a, v in sorted(par_an.items())}}


def piezometrie(T):
    b = ",".join(str(round(x, 4)) for x in T.bbox)
    st = [s for s in hubeau("v1/niveaux_nappes/stations", {"bbox": b}) if T.dedans(s.get("x"), s.get("y"))]
    feats = [{"geometry": Point(s["x"], s["y"]), "properties": {"code": s.get("code_bss"), "nom": s.get("libelle_pe") or s.get("nom_commune"),
              "commune": s.get("nom_commune"), "fin": s.get("date_fin_mesure")}} for s in st]
    ecrire_couche(T.dossier, "piezometres", feats, tol=0)
    T.d["piezometrie"] = {"meta": meta("ADES (BRGM), API Hub'Eau « Piézométrie »", "https://hubeau.eaufrance.fr/page/api-piezometrie"),
                          "stations": len(st)}


def hydrographie(T):
    """BD TOPAGE 2019 : linéaire des tronçons dans le périmètre ; cours d'eau nommés principaux (couche simplifiée)."""
    tron = wfs("topage2019", "sa:TronconHydrographique_FXX_Topage2019", T.bbox)
    tot = perm = 0.0
    for f in tron:
        g = shape(f["geometry"]).intersection(T.perim)
        if g.is_empty:
            continue
        L = km(g)
        tot += L
        if str(f["properties"].get("PersistanceTH")) == "1":   # code « permanent » non vérifié (valeurs lues : 3, 4) : non affiché
            perm += L
    ce = wfs("topage2019", "sa:CoursEau_FXX_Topage2019", T.bbox)
    feats, noms = [], []
    for f in ce:
        nom = f["properties"].get("TopoOH")
        g = shape(f["geometry"]).intersection(T.perim)
        if not nom or g.is_empty:
            continue
        L = km(g)
        if L >= 8:
            feats.append({"geometry": g, "properties": {"nom": nom, "km": round(L, 1), "rang": "principal" if L >= 30 else "secondaire"}})
            noms.append((nom, round(L, 1)))
    ecrire_couche(T.dossier, "cours_eau", feats, tol=0.0005)
    T.d["hydrographie"] = {"meta": meta("BD TOPAGE 2019 (IGN, OFB), service WFS du Sandre", "https://www.sandre.eaufrance.fr/actualite/bd-topage"),
                           "lineaire_km": round(tot), "lineaire_permanent_km": round(perm), "troncons": len(tron),
                           "cours_eau_principaux": sorted(noms, key=lambda x: -x[1])[:15]}


TYPES_MESO = {"A": "alluvial", "DS": "dominante sédimentaire", "S": "socle", "V": "volcanisme", "I": "intensément plissé",
              "IL": "imperméable localement aquifère", "E": "édifice volcanique", "CF": "système complexe"}


def masses_eau(T):
    mesu = wfs("sandre", "sa:MasseDEauRiviere_VEDL2019_FXX", T.bbox)
    riv = []
    for f in mesu:
        g = shape(f["geometry"]).intersection(T.perim)
        if not g.is_empty and km(g) > 1:
            riv.append({"geometry": g, "properties": {"code": f["properties"]["CdEuMasseDEau"], "nom": f["properties"].get("NomMasseDEau")}})
    ecrire_couche(T.dossier, "masses_eau_riviere", riv, tol=0.0005)
    attr = {f["properties"]["CdEuMasseDEau"]: f["properties"] for f in wfs("sandre", "sa:MasseDEauSouterraine_VEDL2019_FXX", T.bbox)}
    poly = wfs("sandre", "sa:PolygMasseDEauSouterraine_VEDL2019_FXX", T.bbox)
    sout, liste = [], {}
    for f in poly:
        if str(f["properties"].get("Horizon")) not in ("1", "1.0"):
            continue                       # niveau affleurant seulement (horizon 1) pour la carte
        g = shape(f["geometry"]).intersection(T.perim)
        if g.is_empty or km2(g) < 5:
            continue
        a = attr.get(f["properties"]["CdEuMasseDEau"], {})
        t = a.get("TypeMasseDEauSouterraine")
        p = {"code": f["properties"]["CdEuMasseDEau"], "nom": a.get("NomMasseDEau"), "type_code": t, "type": TYPES_MESO.get(t, t),
             "karstique": a.get("Karstique") == "True", "km2": round(km2(g))}
        sout.append({"geometry": g, "properties": p})
        liste[p["code"]] = p
    ecrire_couche(T.dossier, "masses_eau_souterraines", sout, tol=0.001)
    T.d["masses_eau"] = {"meta": meta("Masses d'eau de l'état des lieux 2019 (référentiel DCE), service WFS du Sandre",
                                      "https://www.sandre.eaufrance.fr/atlas/srv/fre/catalog.search#/metadata/0da5ec44-4b0b-4c3e-a8a4-6a2a5b3c2b52"),
                         "rivieres": len(riv), "souterraines": sorted(liste.values(), key=lambda p: -p["km2"])}


def infrastructures(T):
    roe = []
    for f in wfs("obs", "sa:ObstEcoul_FXX", T.bbox):
        p, g = f["properties"], shape(f["geometry"])
        if p.get("LbEtOuvrage") != "Existant" or not T.perim.contains(g):
            continue
        usages = [p.get(f"LbUsageObstEcoul{i}") for i in range(1, 5) if p.get(f"LbUsageObstEcoul{i}")]
        roe.append({"geometry": g, "properties": {"nom": p.get("NomPrincipalObstEcoul"), "type": p.get("LbTypeOuvrage"),
                    "hauteur_m": p.get("HautChutEtObstEcoul"), "hydro": any("hydro" in (u or "").lower() for u in usages),
                    "barrage": (p.get("CdTypeOuvrage") or "").startswith("1.1"), "usages": ", ".join(usages)}})
    ecrire_couche(T.dossier, "obstacles", roe, tol=0)
    pe, natures = [], defaultdict(lambda: [0, 0.0])
    for f in wfs("topage2019", "sa:PlanEau_FXX_Topage2019", T.bbox):
        g = shape(f["geometry"])
        c = g.representative_point()
        if not T.perim.contains(c):
            continue
        n = f["properties"].get("NaturePE") or "non renseignée"
        s = km2(g) * 100
        natures[n][0] += 1
        natures[n][1] += s
        pe.append({"geometry": c, "properties": {"nom": f["properties"].get("TopoOH"), "nature": n, "ha": round(s, 2)}})
    ecrire_couche(T.dossier, "plans_eau", pe, tol=0)
    steu = []
    for f in wfs("odp", "sa:SysTraitementEauxUsees_2023", T.bbox):
        g, p = shape(f["geometry"]), f["properties"]
        if T.perim.contains(g):
            steu.append({"geometry": g, "properties": {"nom": p.get("NomOuvrageDepollution"), "capacite_eh": p.get("CapaciteNom")}})
    ecrire_couche(T.dossier, "steu", steu, tol=0)
    T.d["infrastructures"] = {
        "meta": meta("ROE (OFB), BD TOPAGE 2019 plans d'eau, stations de traitement des eaux usées 2023 : services WFS du Sandre",
                     "https://www.sandre.eaufrance.fr/"),
        "obstacles": len(roe), "barrages": sum(1 for x in roe if x["properties"]["barrage"]),
        "hydroelectriques": sum(1 for x in roe if x["properties"]["hydro"]),
        "plans_eau": {n: {"nombre": v[0], "ha": round(v[1])} for n, v in sorted(natures.items(), key=lambda x: -x[1][1])},
        "steu": len(steu)}


def _open_meteo_point(lat, lon, debut, fin, variables):
    """Une série journalière Open-Meteo pour un point, par tranches de 5 ans (le quota de l'API compte les jours demandés)."""
    out = {"time": []}
    for v in variables:
        out[v] = []
    a0, a1 = int(debut[:4]), int(fin[:4])
    for a in range(a0, a1 + 1, 5):
        d1, d2 = (debut if a == a0 else f"{a}-01-01"), min(fin, f"{a + 4}-12-31")
        for essai in range(6):
            try:
                r = requests.get("https://archive-api.open-meteo.com/v1/archive", headers=UA, timeout=240, params={
                    "latitude": lat, "longitude": lon, "start_date": d1, "end_date": d2, "timezone": "Europe/Paris", "daily": ",".join(variables)})
            except requests.RequestException:
                time.sleep(30)
                continue
            if r.status_code == 200:
                dd = r.json()["daily"]
                for k in out:
                    out[k] += dd[k]
                break
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(65)
                continue
            raise RuntimeError(f"Open-Meteo : {r.status_code} {r.text[:200]}")
        else:
            raise RuntimeError("Open-Meteo : quota dépassé")
        time.sleep(12)
    return out


def climat(T):
    """Climat du périmètre.
    - Série annuelle et normales 1991-2020 (pluie annuelle, d'été, d'hiver ; ETP) : moyenne de deux points représentatifs du
      périmètre, réanalyses ERA5 via Open-Meteo (le quota de l'API interdit une grille fine sur 35 ans).
    - Cartes par maille : données climatiques de TERRITEAU (donnees/climat/<id>_openmeteo.csv, ERA5-Land, mars à octobre
      2003-2022, déjà utilisées pour les besoins en eau des cultures) : pluie et ETP d'été, déficit climatique d'été."""
    # 1. deux points : point intérieur du périmètre, puis le point intérieur de la moitié la plus éloignée
    c = T.perim.representative_point()
    x0, y0, x1, y1 = T.bbox
    moitie = box(x0, (y0 + y1) / 2, x1, y1) if c.y < (y0 + y1) / 2 else box(x0, y0, x1, (y0 + y1) / 2)
    autre = T.perim.intersection(moitie)
    pts = [(c.y, c.x)] + ([(autre.representative_point().y, autre.representative_point().x)] if not autre.is_empty else [])
    fin = f"{int(AUJ[:4]) - 1}-12-31"
    series = []
    for la, lo in pts:
        dd = _open_meteo_point(round(la, 3), round(lo, 3), "1990-12-01", fin, ["precipitation_sum", "et0_fao_evapotranspiration"])
        P, E, Pjja, Pdjf = defaultdict(float), defaultdict(float), defaultdict(float), defaultdict(float)
        for t, p, e in zip(dd["time"], dd["precipitation_sum"], dd["et0_fao_evapotranspiration"]):
            an, m = int(t[:4]), int(t[5:7])
            if an >= 1991:
                P[an] += p or 0
                E[an] += e or 0
                if m in (6, 7, 8):
                    Pjja[an] += p or 0
            if m in (12, 1, 2):
                Pdjf[an + (1 if m == 12 else 0)] += p or 0
        series.append((P, E, Pjja, Pdjf))
    norm = range(1991, 2021)
    moy = lambda i: round(sum(sum(s[i][a] for a in norm) / 30 for s in series) / len(series))
    serie = {str(a): round(sum(s[0][a] for s in series) / len(series)) for a in sorted(series[0][0])}
    normale = moy(0)
    # 2. cartes par maille (données locales mars-octobre 2003-2022)
    cellules = []
    fm, fc = os.path.join(DON, "cropwat", f"{T.id}_mailles.csv"), os.path.join(DON, "climat", f"{T.id}_openmeteo.csv")
    fl = os.path.join(DON, "cropwat", f"{T.id}_openmeteo_mailles_climat.csv")
    periode = None
    if all(os.path.isfile(f) for f in (fm, fc, fl)):
        lien = {r["id_maille"]: r["id_climat"] for r in csv.DictReader(open(fl, encoding="utf-8"), delimiter=";")}
        acc = defaultdict(lambda: defaultdict(float))
        ans = set()
        for r in csv.DictReader(open(fc, encoding="utf-8"), delimiter=";"):
            m = int(r["date"][5:7])
            if m in (6, 7, 8):
                ans.add(r["date"][:4])
                acc[r["id_maille"]]["p"] += float(r["P_mm"] or 0)
                acc[r["id_maille"]]["e"] += float(r["ET0_mm"] or 0)
        n = len(ans) or 1
        periode = f"{min(ans)}-{max(ans)}" if ans else None
        for r in csv.DictReader(open(fm, encoding="utf-8"), delimiter=";"):
            v = acc.get(lien.get(r["id_maille"], ""), None)
            if not v:
                continue
            la, lo = float(r["lat"]), float(r["lon"])
            cellules.append({"geometry": box(lo - 0.051, la - 0.036, lo + 0.051, la + 0.036), "properties": {
                "p_ete": round(v["p"] / n), "etp_ete": round(v["e"] / n), "deficit_ete": round((v["e"] - v["p"]) / n)}})
        ecrire_couche(T.dossier, "climat", cellules, tol=0)
    T.d["climat"] = {"meta": meta("Open-Meteo, réanalyses ERA5 et ERA5-Land (Copernicus, ECMWF)", "https://open-meteo.com/en/docs/historical-weather-api",
                                  nature="estimée", limites=f"Réanalyse, pas une mesure de station Météo-France. Normales et série annuelle : moyenne de "
                                  f"{len(pts)} points du périmètre. Cartes : mailles d'environ 8 km, été (juin-août) {periode or ''}."),
                     "points": [[round(la, 3), round(lo, 3)] for la, lo in pts], "cellules": len(cellules), "periode_cartes": periode,
                     "normale_p_mm": normale, "p_annuelle_mm": serie,
                     "moyennes": {"p_an": normale, "p_ete": moy(2), "p_hiver": moy(3), "etp_an": moy(1)}}


def population(T):
    """Populations légales des communes (une requête par département), pondérées par la part de la commune dans le périmètre."""
    pop = {}
    for dep in T.deps:
        for r in get("https://geo.api.gouv.fr/communes", {"codeDepartement": dep, "fields": "code,population"}) or []:
            pop[r["code"]] = r.get("population")
    tot = sum((pop.get(c["code"]) or 0) * float(c.get("part_strict") or 0) for c in T.communes)
    manq = sum(1 for c in T.communes if pop.get(c["code"]) is None and float(c.get("part_strict") or 0) > 0)
    T.d["population"] = {"meta": meta("Populations légales INSEE, API Découpage administratif (geo.api.gouv.fr)", "https://geo.api.gouv.fr/",
                                      nature="estimée", limites="Population de chaque commune pondérée par la part de sa surface dans le périmètre : "
                                      "ce n'est pas la population desservie par les réseaux d'eau potable."),
                         "habitants": round(tot), "communes_sans_reponse": manq}


def agriculture(T, dossier_tacct):
    otex = {}
    with open(os.path.join(dossier_tacct, "otex.csv"), encoding="utf-8") as h:
        for r in csv.DictReader(h, delimiter=";"):
            otex[r["code_geographique"].zfill(5)] = r["otex_12_postes"]
    irr = {}
    with open(os.path.join(dossier_tacct, "irr.csv"), encoding="utf-8") as h:
        for r in csv.DictReader(h, delimiter=";"):
            try:
                irr[r["code_geographique"].zfill(5)] = float(r["part_irr_SAU_2020"])
            except ValueError:
                pass
    geo = json.load(open(os.path.join(DON, "perimetres", f"{T.id}_communes.geojson"), encoding="utf-8"))
    feats, compte = [], defaultdict(float)
    for f in geo["features"]:
        code = str(f["properties"].get("code") or f["properties"].get("codgeo") or "").zfill(5)
        o = otex.get(code)
        part = next((float(c.get("part_strict") or 0) for c in T.communes if c["code"] == code), 0)
        compte[o or "non diffusé"] += part * float(next((c.get("surface_km2") or 0 for c in T.communes if c["code"] == code), 0))
        feats.append({"geometry": shape(f["geometry"]), "properties": {"code": code, "nom": f["properties"].get("nom"), "otex": o or "non diffusé",
                                                                        "part_irr_sau": irr.get(code)}})
    ecrire_couche(T.dossier, "communes_agri", feats, tol=0.001)
    T.d["agriculture"] = {"meta": meta("Recensement agricole 2020 (Agreste), jeux TACCT sur data.gouv.fr : OTEX en 12 postes, part irriguée de la SAU",
                                       "https://www.data.gouv.fr/organizations/tacct/"),
                          "otex_km2": {k: round(v) for k, v in sorted(compte.items(), key=lambda x: -x[1])}}


def vigieau(zip_chemin, idents):
    """Historique VigiEau par commune (JSON de 12 Go, lu en flux) : par année, part de la surface du périmètre ayant connu
    chaque niveau maximal de restriction (eaux superficielles et souterraines)."""
    terrs = {i: Territoire(i) for i in idents}
    poids = defaultdict(dict)          # commune -> {territoire: km² dans le périmètre}
    for i, T in terrs.items():
        for c in T.communes:
            poids[c["code"]][i] = float(c.get("surface_km2") or 0) * float(c.get("part_strict") or 0)
    ordre = {None: 0, "vigilance": 1, "alerte": 2, "alerte_renforcee": 3, "crise": 4}
    res = {i: defaultdict(lambda: defaultdict(float)) for i in idents}
    z = zipfile.ZipFile(zip_chemin)
    flux = io.TextIOWrapper(z.open(z.infolist()[0].filename), encoding="utf-8")
    tampon, marque, lus = "", '{"commune":', 0
    while True:
        bloc = flux.read(1 << 24)
        tampon += bloc
        while True:
            a = tampon.find(marque)
            b = tampon.find(marque, a + 1) if a >= 0 else -1
            if a < 0 or (b < 0 and bloc):
                break
            morceau = tampon[a:b] if b >= 0 else tampon[a:]
            tampon = tampon[b:] if b >= 0 else ""
            code = morceau[20:25]          # {"commune":{"code":"01001",…
            if code in poids:
                txt = morceau.rstrip().rstrip(",").rstrip("]").rstrip()
                rec = json.loads(txt)
                maxi = defaultdict(int)
                for r in rec["restrictions"]:
                    niv = max(ordre.get(r.get("SUP"), 0), ordre.get(r.get("SOU"), 0))
                    an = r["date"][:4]
                    maxi[an] = max(maxi[an], niv)
                for i, w in poids[code].items():
                    for an, niv in maxi.items():
                        res[i][an][niv] += w
                lus += 1
            if b < 0:
                break
        if not bloc:
            break
    noms = {0: "aucune", 1: "vigilance", 2: "alerte", 3: "alerte renforcée", 4: "crise"}
    for i, T in terrs.items():
        tot = sum(poids[c["code"]].get(i, 0) for c in T.communes) or 1
        T.d["vigieau"] = {"meta": meta("VigiEau, historique des restrictions par commune (data.gouv.fr)",
                                       "https://www.data.gouv.fr/datasets/donnee-secheresse-vigieau", nature="observée",
                                       limites="Niveau maximal atteint dans l'année, eaux superficielles ou souterraines (hors AEP), surface des communes "
                                               "pondérée par leur part dans le périmètre."),
                          "par_annee_pct": {an: {noms[n]: round(100 * v / tot, 1) for n, v in sorted(d.items())} for an, d in sorted(res[i].items())}}
        T.sauver()
    print("communes lues :", lus)


BLOCS = {"prelevements": prelevements, "hydrometrie": hydrometrie, "onde": onde, "piezometrie": piezometrie, "hydrographie": hydrographie,
         "masses_eau": masses_eau, "infrastructures": infrastructures, "climat": climat, "population": population}

if __name__ == "__main__":
    if sys.argv[1] == "vigieau":
        vigieau(sys.argv[2], sys.argv[3:])
        sys.exit(0)
    T = Territoire(sys.argv[1])
    demandes = sys.argv[2:] or list(BLOCS) + ["agriculture"]
    for nom in demandes:
        t0 = time.time()
        try:
            if nom == "agriculture":
                agriculture(T, os.environ.get("TACCT", ""))
            else:
                BLOCS[nom](T)
            T.d.setdefault("erreurs", {}).pop(nom, None)
            print(f"{nom} : ok ({time.time() - t0:.0f} s)")
        except Exception as x:   # noqa: BLE001 - le bloc est signalé « à approfondir » dans l'application
            T.d.setdefault("erreurs", {})[nom] = f"{type(x).__name__}: {x}"[:300]
            print(f"{nom} : ERREUR {x}")
        T.sauver()
