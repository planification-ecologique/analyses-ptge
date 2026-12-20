# TERRITEAU – prototype

Outil d'aide à l'analyse socio-économique et à la concertation des projets de territoire pour la gestion de l'eau (PTGE).

Trois espaces dans l'application :

- **Accueil** : fiche du PTGE choisi, avancement de la démarche (Gest'eau), carte du périmètre, synthèse du territoire.
- **Analyse** : espace du bureau d'études, calqué sur le guide INRAE 2019. Sept parties : 0 Cadrage, 1 Année zéro, 2 Sans projet, 3 Caractérisation des scénarios, 4 Analyse économique et financière, 5 Autres effets, 6 Restitution. La page **Méthode** et **Données à expertiser** restent accessibles à part.
- **Animation** (espace participatif, anciennement AGORA) : suivi de la démarche, préparation d'ateliers (8 types), construction de scénarios, séance, répartition de l'eau, propositions et engagements, compte rendu.

> **Territoires calculables** : **Garonne Amont** (PTGE05009, chargé par défaut) et **Isle** (PTGE05012). Le sélecteur liste aussi le recensement national des PTGE (`donnees/ptge/catalogue.json`, export Gest'eau du 07/12/2026) : les autres PTGE y figurent comme « données à compléter » et ne sont pas calculables tant qu'un jeu de données n'existe pas. Un gabarit fictif (`donnees/territoire_gabarit.json`) sert de schéma pour ouvrir un PTGE depuis Grist et pour les tests ; il n'est pas proposé dans le sélecteur. Ouvert depuis Grist, un PTGE sans jeu de données s'affiche avec ce gabarit, signalé comme fictif.

Pour assembler un autre territoire : `docs/OUVRIR_UN_PTGE.md`.

## Lancer en local

```
pip install -r requirements.txt
python app.py              # puis ouvrir http://127.0.0.1:5050
python tests/test_moteur.py
python tests/test_guide_annexe6.py
```

`requirements.txt` suffit pour l'application. Les scripts de `outils/` (périmètres, RPG, CropWat, etc.) demandent d'autres dépendances (pandas, geopandas, R, …), non listées ici.

Sans `MOT_DE_PASSE`, la consultation et la modification restent ouvertes. En local, le registre du projet (séances, contestations, propositions, journal) est écrit dans `etat/projet_<territoire>.json` (non versionné).

La variable `TERRITEAU_TERRITOIRE` (`garonne_amont`, `isle` ou `gabarit`) fixe le territoire chargé au démarrage.

## Déployer sur Render

1. Render › New › Blueprint › ce dépôt (`render.yaml`).
2. Saisir dans Render les variables secrètes : `MOT_DE_PASSE` (modification du projet ; la consultation reste libre), `GRIST_API_KEY` (Grist › Profil › API), `GRIST_DOC_ID` (document des registres, tables `Registres` et `Journal`), `GRIST_REF_DOC_ID` (référentiel national « TERRITEAU – PTGE », ouverture `/ptge/<code>`) et `GRIST_FORMULAIRES` (liens de partage des formulaires Grist, JSON).
3. Le registre est alors enregistré dans Grist : il survit aux redémarrages de Render, et le journal des actions se lit dans Grist.

Si le référentiel Grist est configuré, la connexion se fait par e-mail et code personnel (droits lus dans Grist). Sinon, `MOT_DE_PASSE` protège les modifications.

Les pages HTML portent `<meta name="robots" content="noindex, nofollow">`. `/robots.txt` répond `User-agent: *` et `Disallow: /`.

Aucune clé ni mot de passe ne doit être écrit dans le dépôt. Les parcelles RPG (`donnees/rpg/*.gpkg`) et certains caches de calcul ne sont pas versionnés : ils se régénèrent avec `outils/`. Les livrables Word/PDF ont été retirés le 09/12/2026.

Guides Grist : `docs/grist_guide_sgpe.md`, `docs/grist_guide_animateur.md`, `docs/grist_connexion_territeau.md`.

## Organisation

| Dossier ou fichier | Rôle |
|---|---|
| `app.py` | Application Flask : routes Accueil, Analyse et Animation, API de recalcul, export |
| `moteur/guide_inrae.py` | Parties 0 à 6 de l'espace Analyse |
| `moteur/courbes.py` | Courbes rendement-volume : abaques (CropWat en attendant OPTIRRIG), ou à défaut courbe à 3 points (Y0, Ymax, V95) |
| `moteur/exploitation.py` | Exploitation type : besoin par culture, réduction proportionnelle ou priorité, comptes (marge, EBE, revenu, VA) |
| `moteur/repartition.py` | Règles de répartition, plancher, réallocation, indicateurs d'équité |
| `moteur/scenario.py` | Territoires (`TERRITOIRES`), contexte, simulation par année type, coûts des actions, VAN, coût public, coût par m³, sensibilité |
| `moteur/amc.py` | Multicritère : critères séparés, classements par collège, scénarios non dominés (pas de score global) |
| `moteur/service.py` | Assemblage des résultats pour les écrans, avec cache |
| `moteur/etat.py` | Registre du projet (valeurs locales, contestations, propositions, séances, journal) dans `etat/projet_<territoire>.json` ou dans Grist |
| `moteur/textes.py` | Statuts des données, explications à trois niveaux, types d'ateliers |
| `moteur/export_excel.py` | Export Excel avec formules (marge, EBE, revenu, VAN) |
| `referentiel_grist/` | Schéma, construction et connexion au référentiel Grist |
| `outils/` | Chaîne de données d'un territoire (périmètre, BNPE, RPG, RA 2020, CropWat, typologie) |
| `donnees/territoire_garonne_amont.json`, `donnees/territoire_isle.json` | Jeux de données des PTGE calculables |
| `donnees/territoire_gabarit.json` | Gabarit fictif complet (schéma, tests) |
| `donnees/configurations/` | Paramètres propres à chaque territoire (`garonne_amont.json`, `isle.json`) |
| `donnees/abaques/` | Abaques au format table longue. Garonne Amont et Isle : fichiers CropWat provisoires. Gabarit : abaque fictif (`donnees/generer_abaque_demo.py`) |
| `donnees/ptge/catalogue.json` | Recensement national des PTGE |
| `docs/` | Notes de méthode, ouverture d'un PTGE, guides Grist, journal de suivi (`AMELIORATIONS.md`) |
| `docs/captures/` | Captures d'écran du prototype |

## Limites du prototype

- Les résultats sont calculés en régime établi, à l'horizon choisi.
- L'hydrologie est un bilan de volumes. MAELIA n'est pas appelé : ses résultats peuvent seulement être importés.
- La règle « stades critiques » est décrite mais pas calculée.
- Les abaques rendement-volume actuels viennent de CropWat, en attendant OPTIRRIG (`docs/OPTIRRIG.md`).
- Le PDF passe par la fonction d'impression du navigateur.
- Les typologies et référentiels économiques sont calés sur l'Occitanie ; un autre territoire (dont l'Isle) peut demander d'autres références (`docs/OUVRIR_UN_PTGE.md`).
