# Ouvrir un autre PTGE dans TERRITEAU

La chaîne de données est commune ; ce qui est propre au territoire est dans `donnees/configurations/<id>.json`.
`<id>` est un identifiant court (ex. `garonne_amont`, `isle`, `loire_rhone_alpes`). Code du PTGE : celui de Gest'eau (ex. PTGE05009, PTGE05012, PTGE04011).

Trois territoires sont déjà assemblés et calculables dans l'application : Garonne Amont, Isle et Loire en Rhône-Alpes (PTGE04011). Les autres PTGE du catalogue restent « données à compléter ».

## 0. Définition du périmètre

Écrire `donnees/perimetres/<id>.json` (sous-secteurs hydrographiques, zones ajoutées ou exclues, PGC ajoutés). Modèles : `donnees/perimetres/garonne_amont.json` et `donnees/perimetres/isle.json`.

## 1. Données publiques (scripts paramétrés par `<id>`)

Les sorties vont dans `donnees/`.

| Étape | Commande | Produit |
|---|---|---|
| Périmètre et communes (Sandre) | `python outils/construire_perimetre.py <id>` | `donnees/perimetres/<id>.geojson`, `<id>_communes.csv`, `<id>_communes.geojson` |
| Prélèvements 2018 (BNPE, OFB) | `python outils/recuperer_bnpe.py <id>` | `donnees/prelevements/<id>_bnpe_2018.json` |
| Prélèvements annuels (Hub'Eau) | `python outils/recuperer_bnpe_hubeau.py <id> 2012 2024` | `donnees/prelevements/<id>_bnpe_hubeau.json` |
| Assolement (RPG) | `python outils/recuperer_rpg.py <id> 2024` | `donnees/rpg/<id>_2024_communes.json` |
| Surfaces irriguées (RA 2020) | `python outils/integrer_ra2020.py <id> 2024` | `donnees/ra2020/<id>_irrigation.json` |
| Sols et mailles SAFRAN | `python outils/cropwat_preparer.py <id> <grille_safran.gpkg>` | `donnees/cropwat/<id>_mailles.csv` |
| Petites régions agricoles | `python outils/pra_preparer.py <id> <dossier_safran_grid_pra.shp_ou_csv>` | `donnees/cropwat/<id>_communes_pra.csv` |
| Climat journalier | `python outils/climat.py <id> openmeteo 2003 2022` | `donnees/climat/<id>_openmeteo.csv` |
| Bilan hydrique et abaque (CropWat, R) | `Rscript outils/cropwat_lancer.R <id> openmeteo`, `Rscript outils/cropwat_abaque.R …`, `python outils/abaque_construire.py <id> openmeteo` | `donnees/abaques/<id>/` |
| Calendrier d'irrigation | `Rscript outils/cropwat_calendrier.R <id> openmeteo` | `donnees/cropwat/<id>_calendrier_irrigation.csv` |
| Typologie | `python outils/construire_typologie.py <id>` (12 types, découpage `scinder`) | `donnees/typologie/<id>_typologie.json` |
| Remplacer la typologie d'un territoire déjà construit | `python outils/appliquer_typologie.py <id>` (remplace seulement `types` et l'hypothèse « typologie », archive l'ancien jeu) | `donnees/territoire_<id>.json` |

`python outils/construire_territoire.py <id>` liste les entrées manquantes avant de s'arrêter.

Ces scripts demandent des dépendances hors `requirements.txt` (pandas, geopandas, R et le package CropWat, etc.).

## 2. Configuration du territoire

Copier `donnees/configurations/garonne_amont.json` (ou `isle.json`) en `<id>.json` et adapter :

- `sous_bassins` : groupes de zones hydrographiques (codes BD Carthage) ou de périmètres de gestion collective ; part des retours d'irrigation à l'étiage ;
- `reduction.ougc` : chaque OUGC avec ses volumes prélevables actuel et cible (AUP) et les codes BNPE de son périmètre (`"reste"` pour le reste du territoire) ;
- `noms_types`, `enjeux`, `milieux` (DOE, jours sous le DOE), `programme_fichier` (programme d'actions dans `donnees/programmes/`), `part_mais_semence` ;
- hors Occitanie, les références régionales : `referentiel_rica`, `region_rica`, `referentiel_typologie` (fichiers de `donnees/referentiels/`) et `rica_types` (orientation RICA de chaque type). Modèle : `loire_rhone_alpes.json`.

## 3. Assemblage et compléments

```
python outils/construire_territoire.py <id>
python outils/complements_territoire.py <id>          # rendement maximal calé sur la SAA
python outils/efficience_point_nodal.py               # station et DOE du point nodal à adapter
```

Puis déclarer le territoire dans `moteur/scenario.py` (`TERRITOIRES`) et `outils/recenser_ptge.py` (`CALCULABLES`), et régénérer `donnees/ptge/catalogue.json` si besoin. L'application marque un PTGE calculable lorsque son champ `donnees` figure dans `TERRITOIRES`.

## Limites actuelles

- Sans références régionales dans la configuration, la typologie et le RICA sont ceux de l'Occitanie (typologie DRAAF des irrigants 2020, RICA Occitanie). C'est le cas de l'Isle.
- Les six types (T1 à T6) suivent la typologie DRAAF Occitanie : un autre territoire peut demander d'autres types (l'Isle n'a pas de T2).
- La station et le DOE du point nodal sont écrits dans `outils/efficience_point_nodal.py` (Marquefave, 25 m³/s).
- Les cibles de rendement de `complements_territoire.py` sont celles de l'Occitanie (SAA 2017-2021), y compris pour la Loire en Rhône-Alpes.
