# TERRITEAU – prototype

Outil d'aide à la décision et la concertation des projets de territoire pour la gestion de l'eau (PTGE).

Une page d'accueil publique présente l'outil et ses trois modules ; le PTGE se choisit dans la barre de navigation.

- **Diagnostic** (loupe) : quatre onglets. *Synthèse* : portage, avancement du PTGE, carte, le territoire en un coup d'œil, prochaines étapes (table Grist `Chantiers`, saisies par l'animateur identifié). *La ressource*, *Les usages*, *Les vulnérabilités* : cartes à couches cochables, graphiques et chiffres extraits des bases nationales par `outils/diagnostic_extraire.py`, exportables en image (PNG) ou en PDF (impression de l'onglet). Détail : `docs/MODULES_diagnostic_outils.md`.
- **Agora** (marteau), ex-« Construire et comparer les scénarios » : espace calqué sur le guide INRAE 2019. Sept parties : 0 Cadrage, 1 Année zéro, 2 Sans projet, 3 Caractérisation des scénarios, 4 Analyse économique et financière, 5 Autres effets, 6 Restitution. La page **Méthode** et **Données à expertiser** restent accessibles à part.
- **Boîte à outils**, en accès libre : centre de ressources par rubrique (lancement, HMUC, socio-économie, concertation, prospective, programme d'actions avec le catalogue des types d'actions), bibliothèque, schéma interactif de la méthode INRAE, annuaire des organismes.
- **Animation** (espace participatif, rattaché à l'Agora) : suivi de la démarche, préparation d'ateliers (8 types), construction de scénarios, séance, répartition de l'eau, propositions et engagements, compte rendu.

> **Territoires calculables** : **Garonne Amont** (PTGE05009, chargé par défaut), **Isle** (PTGE05012) et **Loire en Rhône-Alpes** (PTGE04011). Le sélecteur liste aussi le recensement national des PTGE (`donnees/ptge/catalogue.json`, export Gest'eau du 07/12/2026) : les autres PTGE y figurent comme « données à compléter » et ne sont pas calculables tant qu'un jeu de données n'existe pas. Un gabarit fictif (`donnees/territoire_gabarit.json`) sert de schéma pour ouvrir un PTGE depuis Grist et pour les tests ; il n'est pas proposé dans le sélecteur. Ouvert depuis Grist, un PTGE sans jeu de données s'affiche avec ce gabarit, signalé comme fictif.

Pour assembler un autre territoire : `docs/OUVRIR_UN_PTGE.md`.

## Lancer en local

```
pip install -r requirements.txt
python app.py              # puis ouvrir http://127.0.0.1:5050
python tests/test_moteur.py
python tests/test_guide_annexe6.py
```

`requirements.txt` suffit pour l'application. Les scripts de `outils/` (périmètres, RPG, CropWat, etc.) demandent d'autres dépendances (pandas, geopandas, R, …), non listées ici.

Sans référentiel Grist ni `MOT_DE_PASSE`, la consultation et la modification restent ouvertes. En local, le registre du projet (séances, contestations, propositions, journal) est écrit dans `etat/projet_<territoire>.json` (non versionné).

La variable `TERRITEAU_TERRITOIRE` (`garonne_amont`, `isle`, `loire_rhone_alpes` ou `gabarit`) fixe le territoire chargé au démarrage.

## Déployer sur Coolify

1. Coolify › nouvelle ressource › ce dépôt, branche `main`, type **Docker Compose**, fichier `docker-compose.coolify.yml`.
2. Domaine sur le service `web`, avec le port du conteneur : `https://<domaine>:8000` (le site répond ensuite sur `https://<domaine>`).
3. Saisir les variables obligatoires : `MOT_DE_PASSE` et `SECRET_KEY` (valeur aléatoire fixe, par exemple `openssl rand -hex 32`). Le déploiement échoue si l'une manque.
4. Choisir où est enregistré le registre :
   - **essai à côté de Render** : laisser `GRIST_API_KEY` et `GRIST_REF_DOC_ID` vides. Le registre est un fichier dans le volume `etat`, conservé d'un déploiement à l'autre, et Grist n'est ni lu ni modifié ; la consultation est libre et `MOT_DE_PASSE` protège l'écriture ;
   - **remplacement de Render** : reprendre `GRIST_API_KEY`, `GRIST_REF_DOC_ID` et `GRIST_FORMULAIRES` de Render, puis arrêter Render. Deux instances ouvertes à la saisie sur le même Grist s'écrasent : chacune réécrit le registre entier. Les liens « Ouvrir dans TERRITEAU » du Grist (`referentiel_grist/schema.py`) sont à passer à la nouvelle adresse.

## Déployer sur Render

1. Render › New › Blueprint › ce dépôt (`render.yaml`).
2. Saisir dans Render les variables secrètes : `GRIST_API_KEY` (Grist › Profil › API, clé d'un compte **propriétaire** du référentiel : elle seule lit les mots de passe d'accès des PTGE), `GRIST_REF_DOC_ID` (référentiel national « TERRITEAU – PTGE » : registre des projets et ouverture `/ptge/<code>`) et `GRIST_FORMULAIRES` (liens de partage des formulaires Grist, JSON).
3. Le registre est alors enregistré dans la table `Etat_application` du référentiel : il survit aux redémarrages de Render. Pour un PTGE du référentiel, les séances, propositions, contestations et le journal sont aussi reportés dans les tables `Seances`, `Propositions`, `Contestations` et `Journal`.

`GRIST_DOC_ID` désigne l'ancien document « registres des projets ». Il ne sert plus que si `GRIST_REF_DOC_ID` est absent, ou pour un retour arrière avec `TERRITEAU_REGISTRES_ANCIEN=1`.

Accès quand le référentiel Grist est configuré (28/12/2026) :
- **consulter** un PTGE, territoires de démonstration compris, demande son mot de passe d'accès commun, saisi par le SGPE dans la fiche Grist du PTGE (colonne `Mot_de_passe_acces`, lisible du seul SGPE). Fiche sans mot de passe : seules les personnes identifiées ayant le droit de lecture l'ouvrent ;
- **enregistrer** demande l'identification personnelle : e-mail et mot de passe, saisi par le SGPE dans `Utilisateurs.Nouveau_mot_de_passe` (l'application le remplace par son empreinte et vide la case à la première identification) ; les droits sont ceux de `Droits_PTGE` (tout pour le rôle SGPE) ;
- `MOT_DE_PASSE` est alors ignoré. Sans référentiel (poste de développement, essai Coolify), la consultation est libre et `MOT_DE_PASSE` protège les modifications.

Les pages HTML portent `<meta name="robots" content="noindex, nofollow">`. `/robots.txt` répond `User-agent: *` et `Disallow: /`. Sur Coolify (`NON_INDEXE=1`, fixé dans `docker-compose.coolify.yml`), toutes les réponses portent aussi l'en-tête `X-Robots-Tag: noindex, nofollow`, et `/robots.txt` laisse passer les robots pour qu'ils puissent lire cette consigne.

Aucune clé ni mot de passe ne doit être écrit dans le dépôt. Les parcelles RPG (`donnees/rpg/*.gpkg`) et certains caches de calcul ne sont pas versionnés : ils se régénèrent avec `outils/`. Les livrables Word/PDF ont été retirés le 09/12/2026.

Guides Grist : `docs/grist_guide_sgpe.md`, `docs/grist_guide_animateur.md`, `docs/grist_connexion_territeau.md`.

## Organisation

| Dossier ou fichier | Rôle |
|---|---|
| `app.py` | Application Flask : routes Accueil, Analyse et Animation, API de recalcul, export |
| `moteur/guide_inrae.py` | Parties 0 à 6 de l'Agora |
| `moteur/diagnostic.py`, `outils/diagnostic_extraire.py` | Diagnostic : lecture et extraction des données nationales (`donnees/diagnostic/<territoire>/`) |
| `moteur/boite_outils.py` | Boîte à outils : rubriques, documents de référence, annuaire des organismes |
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
| `donnees/territoire_garonne_amont.json`, `donnees/territoire_isle.json`, `donnees/territoire_loire_rhone_alpes.json` | Jeux de données des PTGE calculables |
| `donnees/territoire_gabarit.json` | Gabarit fictif complet (schéma, tests) |
| `donnees/configurations/` | Paramètres propres à chaque territoire (`garonne_amont.json`, `isle.json`, `loire_rhone_alpes.json`) |
| `donnees/abaques/` | Abaques au format table longue. Garonne Amont, Isle et Loire en Rhône-Alpes : fichiers CropWat provisoires. Gabarit : abaque fictif (`donnees/generer_abaque_demo.py`) |
| `donnees/ptge/catalogue.json` | Recensement national des PTGE |
| `docs/` | Notes de méthode, ouverture d'un PTGE, guides Grist, journal de suivi (`AMELIORATIONS.md`) |
| `docs/captures/` | Captures d'écran du prototype |

## Limites du prototype

- Les résultats sont calculés en régime établi, à l'horizon choisi.
- L'hydrologie est un bilan de volumes. MAELIA n'est pas appelé : ses résultats peuvent seulement être importés.
- La règle « stades critiques » est décrite mais pas calculée.
- Les abaques rendement-volume actuels viennent de CropWat, en attendant OPTIRRIG (`docs/OPTIRRIG.md`).
- Le PDF passe par la fonction d'impression du navigateur.
- Les typologies et référentiels économiques sont ceux de l'Occitanie par défaut, y compris pour l'Isle. La Loire en Rhône-Alpes utilise des références d'Auvergne-Rhône-Alpes (`docs/OUVRIR_UN_PTGE.md`).
