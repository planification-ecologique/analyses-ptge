# Modules Diagnostic, Agora et Boîte à outils (28/12/2026)

## Navigation et accès

| Page | Adresse | Accès |
|---|---|---|
| Accueil : présentation, trois modules | `/` | libre |
| Diagnostic › Synthèse | `/diagnostic` | mot de passe d'accès du PTGE (ou droits Grist) |
| Diagnostic › La ressource, Les usages, Les vulnérabilités | `/diagnostic/<onglet>` | idem |
| Couches cartographiques du Diagnostic | `/diagnostic/couche/<nom>.geojson` | idem (liste fermée de noms) |
| Agora (ex-« Construire et comparer les scénarios ») | `/analyse/guide/<n>` | idem |
| Boîte à outils, rubriques, schéma INRAE, annuaire | `/outils`, `/outils/<rubrique>`, `/outils/annuaire` | libre ; l'annuaire n'affiche les organismes d'un PTGE qu'avec son accès ouvert |

Les pages libres sont listées dans `OUVERT_SANS_ACCES` (app.py). Enregistrer une prochaine étape exige l'identification et le droit
« modifier » sur le PTGE (contrôle `proteger_ecriture`), puis l'écriture vérifie que la ligne appartient au PTGE consulté
(`connecteur.enregistrer_chantier`). Chaque écriture est journalisée (table `Journal`).

## Gouttes colorées

Les étiquettes « observée / estimée / simulation / manquante » ne sont plus affichées. La couleur de la goutte d'information dit la
nature de la donnée ; l'infobulle donne la source, l'année, la méthode.

| Couleur | Nature |
|---|---|
| vert | mesurée ou publiée |
| bleu | calculée à partir d'autres données |
| violet | simulée par TERRITEAU |
| gris | non disponible (valeur affichée « – », jamais remplacée par une valeur par défaut) |

## Données du Diagnostic

`python outils/diagnostic_extraire.py <territoire> [blocs]` écrit `donnees/diagnostic/<territoire>/diagnostic.json` et
`couches/*.geojson`. Avec la variable `TACCT` (dossier des jeux TACCT), le bloc `agriculture` est inclus.
`python outils/diagnostic_extraire.py vigieau <zip> <territoires…>` lit l'historique VigiEau (fichier de 600 Mo, lecture en flux).

| Bloc | Source | Points d'attention |
|---|---|---|
| prelevements | BNPE, Hub'Eau | Prélèvements déclarés, jamais des volumes prélevables. L'eau turbinée (BAR) et les canaux (CAN) sont affichés à part, hors totaux. L'année de référence est la dernière année consolidée (au moins 80 % de la médiane des cinq précédentes). |
| hydrometrie | Hub'Eau hydrométrie v2 | Station de référence : point nodal (Garonne Amont), sinon station en service au plus grand bassin versant qui publie des débits journaliers. Débits influencés par les ouvrages. |
| onde | ONDE (OFB), Hub'Eau | Observations de mai à septembre. |
| piezometrie | ADES, Hub'Eau | Localisation des piézomètres. |
| hydrographie | BD TOPAGE 2019, WFS Sandre | Linéaire total ; cours d'eau de plus de 8 km. Le linéaire permanent n'est pas affiché : la signification des codes `PersistanceTH` (valeurs 3 et 4 rencontrées) reste à vérifier dans la nomenclature Sandre. |
| masses_eau | Référentiel DCE 2019, WFS Sandre | Libellé des types de masses d'eau souterraines déduit du code : **à vérifier** sur la fiche Sandre. |
| infrastructures | ROE, plans d'eau BD TOPAGE, STEU 2023 | Les retenues de substitution, canaux, captages et usines d'eau potable n'ont pas de couche nationale homogène : « Analyse à approfondir ». |
| climat | Open-Meteo (ERA5, ERA5-Land) | Normales 1991-2020 et série annuelle sur deux points du périmètre (le quota de l'API interdit une grille sur 35 ans). Cartes : mailles de TERRITEAU, été 2003-2022. Pluie d'hiver par maille et humidité des sols : SIM2 à mobiliser. |
| population | INSEE, geo.api.gouv.fr | Population pondérée par la surface : pas la population desservie. |
| agriculture | RA 2020, jeux TACCT | OTEX dominante et part irriguée de la SAU par commune. |
| vigieau | VigiEau, data.gouv.fr | Niveau maximal annuel, surface pondérée. |

Sujets sans source nationale fiable, affichés « Analyse à approfondir » avec la source à mobiliser : évolution future des débits
(Explore2, DRIAS-Eau), population desservie et consommation (SISPEA), communes en difficulté d'approvisionnement (ARS, DDT(M)),
cheptel (secret statistique du RA 2020), industrie (DREAL, CCI).

## Export

Chaque carte et graphique porte un bouton « Exporter en image » (PNG avec titre et source). « Exporter l'onglet (PDF) » ouvre
l'impression du navigateur, sans menus. Une couche WMS qui n'autorise pas la copie de ses images bloque l'export de la carte : le
message invite à la décocher.

## Prochaines étapes

Table Grist `Chantiers` (Etape, Libelle, Responsable, Echeance, Statut, Commentaire). Le responsable est un organisme, jamais une
personne. Pour la Loire, trois étapes ont été proposées le 28/12/2026 à partir de la page PTGE du Département de la Loire
(CLE du 12 juin 2025, méthode en cinq étapes) : statut « à faire », mention « à vérifier » dans le commentaire. Garonne Amont et
Isle : aucune proposition (pas de source consultée).

## Boîte à outils

`moteur/boite_outils.py`. Les résumés « lu par le SGPE » viennent de l'index de la base documentaire (`ptge/01. docu`, 22/12/2026) ;
les documents Gest'eau reprennent leur présentation (non relus). Un document sans lien public vérifié est marqué « lien à
compléter ». L'annuaire national décrit des familles d'organismes et leurs rôles, sans aucun nom de personne.

## Typologie en 12 types (28/12/2026)

Les cartes « Grands types d'exploitations » du diagnostic Usages affichent les 12 types de chaque PTGE (2 lignes). Méthode,
critères et limites : `outils/construire_typologie.py` (`scinder`) et `docs/AMELIORATIONS.md` (28/12/2026). Chaque sous-type
garde l'économie du type de départ ; ses noms indiquent le critère de découpage (« maïs dominant », « communes très
irriguées », « sols plus profonds »…). Statut : à vérifier, à valider en atelier.
