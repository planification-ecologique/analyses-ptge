# Description détaillée du Grist « TERRITEAU – PTGE »

*Document destiné à une IA chargée d'examiner ce Grist et de l'aligner sur des objectifs qui lui seront donnés. État relevé en direct le 27/12/2026 via l'API Grist (structure, volumes de lignes, règles d'accès). Les contenus de cellules ne sont pas reproduits, sauf les listes de choix et les paramètres d'alerte.*

## 0. Identification et contexte

- Document : **TERRITEAU – PTGE**, id `da1hqrvJy5XTjocWtfqtYR` (urlId `6Ypt3xJqxxfe`), espace personnel docs.getgrist.com, créé le 06/12/2026, dernière modification 24/12/2026.
- Porteur : SGPE (Secrétariat général à la planification écologique), en lien avec la DGPE/DEB. Statut : prototype de travail, données de test et données publiques ; pas encore ouvert aux PTGE.
- PTGE = Projet de territoire pour la gestion de l'eau (instruction gouvernementale du 7 mai 2019 : 4 étapes, gestion quantitative, concertation tous usages).
- Rôle du Grist : **référentiel commun** des PTGE (recensement national, données, avancement, programme d'actions, financements, concertation, réseau d'animateurs) et **source de données de l'application web TERRIT'EAU** (Flask, dossier `10. Eau/app_ptge`), outil d'analyse économique et de scénarios (modules ANALYSE et AGORA). Le Grist n'est pas un moteur de calcul scientifique : les calculs lourds sont dans l'application ou dans les études (HMUC, OPTIRRIG, MAELIA...).
- Code associé (local) : `app_ptge/referentiel_grist/` (`schema.py` = schéma déclaratif 1.1.0, `acces.py` = règles d'accès, `construire.py`, `sync.py`, `documenter.py`...). **Attention : `schema.py`, `acces.py` et `docs/grist_dictionnaire.md` datent du 06–07/12 et ne reflètent pas la refonte du 23/12** (nouvelles tables et pages). Le présent document décrit l'état réel.
- Autres docs existants : `docs/grist_architecture.md`, `grist_dictionnaire.md`, `grist_guide_animateur.md`, `grist_guide_sgpe.md`, `grist_formulaires.md`, `grist_connexion_territeau.md`.

## 1. Consignes impératives de la propriétaire (à respecter par toute IA)

- Le document existant est la base de travail : ne pas le reconstruire arbitrairement, travailler sur l'original (l'historique Grist sert de sauvegarde).
- Ne pas créer de doublons (tables, colonnes ou pages faisant la même chose qu'un objet existant).
- Conserver données, formules, identifiants, relations et fonctionnalités existantes. Ne supprimer aucune table, colonne ou page sans avoir vérifié ses dépendances (formules, références, widgets, règles d'accès, code `referentiel_grist`, application TERRIT'EAU) et obtenu une validation explicite.
- Ne jamais remplacer des données existantes par des exemples fictifs ; ne jamais inventer une donnée ; toute donnée préremplie depuis le web ou un document est marquée « à vérifier ».
- La visibilité d'une page ou d'un widget n'est pas une règle de sécurité : la confidentialité repose uniquement sur les règles d'accès (ACL).
- Widget Creator / widgets personnalisés : niveau d'accès le moins permissif possible (lecture de la table sélectionnée).
- Aucun nom de personne dans l'annuaire local : organismes, rôles, coordonnées fonctionnelles uniquement.
- Les alertes sont des points d'attention, pas des notes de performance.
- Ne jamais masquer une limite ni sacrifier la sécurité pour l'ergonomie.
- Ne pas dupliquer les outils existants (Gest'eau, BNPE, Hydroportail, OPTIRRIG...) : le Grist les référence ou en importe des extraits sourcés.

## 2. Conventions de modélisation

- **Tables territoriales** : colonne `PTGE` (référence vers `PTGE`) ; filtrées par les règles d'accès selon les droits de l'utilisateur.
- **Tables nationales / référentiels** : pas de colonne PTGE (ou PTGE vide = valeur nationale) ; lecture pour tout compte actif, écriture SGPE.
- **Deux statuts distincts** sur la plupart des tables de données : `Statut_donnee` (d'où vient la valeur : observée, locale, régionale, nationale, estimation, manquante) et `Statut_validation` (ce qu'en a décidé l'instance : proposé, en cours, validé, contesté, à vérifier, obsolète, rejeté).
- **Versionnement** : une valeur « validé » ne se modifie pas ; on crée une nouvelle ligne (colonnes `Remplace`, `Version`). Un habilité peut seulement la passer en « obsolète » ou « contesté ».
- **Traçabilité** : colonnes source / année / lien sur les données ; tables `Journal`, `Imports`, `Synchronisations`.
- Unités : volumes en m³ ; coûts en € ; dates normalisées (colonnes de dates ajoutées le 23/12 à côté des textes Gest'eau, ceux-ci n'étant pas modifiés ; `PTGE.Qualite_dates` indique si les dates sont lisibles).
- Données préremplies (Adour-Garonne, Garonne Amont, Chéran, imports Gest'eau) : statut « à vérifier ».

## 3. Modèle de droits (règles d'accès Grist)

- Attribut utilisateur **`user.Moi`** = ligne de `Utilisateurs` dont `Email` = e-mail du compte connecté. Colonnes utilisées : `Role_global`, `Actif`, `Bassins`, `PTGE_lecture`, `PTGE_ecriture`, `PTGE_validation` (listes de PTGE calculées depuis `Droits_PTGE`).
- Rôles globaux (`Utilisateurs.Role_global`) : SGPE, Technique (tous droits), national (lecture), administration, autre. Rôles par PTGE (`Droits_PTGE.Role`) : animateur, bureau d'études, lecteur, administration ; statut actif/révoqué.
- Règle générale : propriétaire du document ou rôle SGPE/Technique → tous droits. Structure (tables/colonnes) modifiable uniquement par le propriétaire (`-S` si non OWNER).
- Table `PTGE` : tout compte actif lit toutes les fiches (annuaire national) ; écriture de sa fiche si PTGE ∈ PTGE_ecriture ; `Code` non modifiable hors SGPE ; `Animateur` lisible seulement par les personnes rattachées au PTGE (champ pouvant contenir un nom de personne : point à examiner).
- `Utilisateurs` : chacun ne voit que sa propre ligne ; `Empreinte_code` réservée SGPE. `Droits_PTGE` : chacun voit ses propres droits.
- `Fil_infeau` : diffusion « mon PTGE » (lecteurs du PTGE), « mon bassin » (comptes actifs dont `Bassins` contient le bassin), « tout le réseau » (tout compte actif), « services de l'État uniquement » (rôles national (lecture)/administration) ; un auteur modifie/supprime ses propres messages ; épinglage réservé SGPE.
- `Tableau_bord_PTGE` : lecture seule pour les PTGE rattachés.
- Formulaires Grist partagés (`user.ShareRef`) : création autorisée sur quelques tables (Livrables, Volumes, Types_exploitation, Economie_types, Infrastructures, Masses_eau...).
- Bilan technique : 471 règles sur 60 ressources-tables ; l'API ne signale aucun problème (`problems` vide, pas de `ruleError`).
- Comptes de test (23/12) : une adresse « animatrice » rattachée au PTGE Garonne Amont (id 11 ; lire/modifier/valider) et une adresse « national (lecture) ». 8 lignes dans `Utilisateurs`, 5 dans `Droits_PTGE`. Les tests « Voir en tant que » restent à faire.

## 4. Pages (navigation, dans l'ordre affiché)

> **Mise à jour du 29/12/2026 (ergonomie)** : navigation à icônes, identifiants inchangés. Espace territorial : 🏠 Accueil – Mon PTGE (71) ; 🗺️ Diagnostic territorial (49) avec Territoire (50), 💧 Ressource et volumes (51), Bilans (63), 🌾 Agriculture (52), 📇 Annuaire (73) ; 🎯 Prospective et objectifs (78, nouvelle) avec ➕ Questionnaire prospectif (77) ; 🧩 Construction des scénarios (53) ; 📈 Scénarios, résultats et comparaison (54) avec ⚖️ Analyse multicritère (79, nouvelle) ; 🤝 Concertation (55) ; ✅ Programme (64) ; 📚 Références (76). Espace national : 📊 tableau de bord (74), 🔎 Comparaison (75), 🇫🇷 Recensement (48), 🔬 Diagnostics et analyses (81), 💶 Programmes et financements (80), 🧪 Contrôle qualité (82), 🛡️ Administration (57), archives. Sur les pages territoriales, le premier widget « Mon PTGE » est une grille `Tableau_bord_PTGE` (une ligne par PTGE lisible) qui filtre la page. Rôle « recherche (lecture) » ajouté (même lecture que « national (lecture) »). Détail : `docs/AUDIT_GRIST_UX_2026-12-29.md` § 8.

> **Mise à jour du 28/12/2026** : les noms ci-dessous sont antérieurs. Navigation actuelle (identifiants de pages inchangés) : 1. Accueil – Mes PTGE (71) ; 2. Mon PTGE – diagnostic et territoire (49) avec Territoire (50), Volumes d'eau (51), Bilans hydrologiques (63), Économie agricole (52), Hypothèses et leviers locaux (53), Annuaire des organismes (73) et les pages « + Ajouter… » / « + Déposer un livrable » ; 3. Scénarios et résultats (54) avec Séances, décisions et engagements (55) ; 4. Programme d'actions et suivi (64) ; 5. Références nationales et ressources (76) ; Pilotage national (réservé SGPE) (74). L'application renvoie vers ces pages par leur numéro (`app.py`, `PAGES_GRIST`).

Légende des widgets : *table* = grille, *fiche* = carte (card), *fiches* = liste de cartes, *perso* = widget personnalisé Widget Creator (HTML/JS stocké dans le document, accès lecture de table), *formulaire* = formulaire Grist. « ← lié à » = widget filtré par la sélection d'un autre widget de la page. Indentation 1 = sous-page.

1. **Accueil**
    - [fiches] `Tableau_bord_PTGE` — Mes PTGE
    - [perso] `Tableau_bord_PTGE` — Tableau de bord (cartes : avancement, alertes, programme, financements) ← Mes PTGE
2. **Mon PTGE**
    - [table] `PTGE` — Mes PTGE
    - [fiche] `PTGE` — Fiche du PTGE (27 champs) ← Mes PTGE
    - [table] `Etapes` — Étapes ← Mes PTGE
    - [table] `Chantiers` — Chantiers ← Mes PTGE
    - [table] `Livrables` — Livrables ← Mes PTGE
    - [table] `PTGE_OUGC` — OUGC associés ← Mes PTGE
3.     ↳ **Territoire**
    - [table] `PTGE` — PTGE
    - [table] `Sous_bassins` — Sous-bassins ← PTGE
    - [table] `Sous_bassin_Unites_hydro` — Unités hydrographiques ← Sous-bassins
    - [table] `Communes` — Communes ← PTGE
    - [table] `Masses_eau` — Masses d'eau ← PTGE
    - [table] `Points_nodaux` — Points nodaux et stations ← PTGE
4. **Données d'analyse – volumes**
    - [table] `PTGE` — PTGE
    - [table] `Volumes_summary_…` — Synthèse des volumes en vigueur par nature, usage, période, année ← PTGE
    - [table] `Volumes` — Volumes (détail, source, statuts) ← PTGE
5.     ↳ **Bilans hydrologiques (point nodal)**
    - [table] `Bilans_hydrologiques` — (23 champs)
6.     ↳ **Économie agricole**
    - [table] `PTGE` — PTGE
    - [table] `Types_exploitation` — Exploitations types ← PTGE
    - [table] `Assolements` — Assolement du type ← Types
    - [table] `Economie_types` — Résultats économiques du type ← Types
    - [table] `Filieres` — Filières ← PTGE
    - [table] `Infrastructures` — Infrastructures ← PTGE
    - [table] `RICA` — Références RICA (nationales)
    - [table] `Cultures_ref` — Références par culture (nationales)
7.     ↳ **Leviers, coûts et hypothèses**
    - [table] `PTGE` — PTGE
    - [table] `Leviers` — Catalogue national des leviers
    - [table] `Leviers_valeurs` — Valeurs locales du PTGE ← PTGE
    - [table] `Hypotheses` — Hypothèses locales ← PTGE
    - [table] `Hypotheses_ref` — Hypothèses de référence nationales
8. **Scénarios et résultats**
    - [table] `PTGE` — PTGE
    - [table] `Scenarios` — Scénarios enregistrés ← PTGE
    - [table] `Scenario_leviers` — Leviers du scénario ← Scénarios
    - [table] `Parametres_scenario` — Paramètres ← Scénarios
    - [table] `Resultats` — Résultats ← Scénarios
9. **Concertation et engagements**
    - [table] `PTGE` — PTGE
    - [table] `Seances` — Séances ← PTGE
    - [table] `Enjeux` — Enjeux ← PTGE
    - [table] `Propositions` — Propositions et engagements ← PTGE
    - [table] `Contestations` — Contestations ← PTGE
    - [table] `Decisions` — Décisions des instances ← PTGE
10. **Programme, financements et suivi**
    - [table] `Programme_actions` — Programme d'actions (27 champs)
    - [table] `Financements` — Plan de financement de l'action sélectionnée ← Programme
    - [table] `Suivi_indicateurs` — Suivi des indicateurs (réalisation, résultats, impacts)
11. **Fil d'inf'eau**
    - [fiches] `Fil_infeau` — Toutes les fiches (ancienne vue)
    - [perso] `Fil_infeau` — Fil d'inf'eau – lecture (fil de messages mis en forme)
    - [fiche] `Fil_infeau` — Écrire ou modifier un message ← lecture
    - [table] `Fil_infeau` — Export public – messages diffusables hors du Grist
12. **Annuaire**
    - [table] `PTGE` — PTGE (5 champs)
    - [table] `Acteurs_locaux` — Acteurs du territoire (organismes, sans nom de personne) ← PTGE
    - [table] `Financeurs_PTGE` — Financeurs ← PTGE
13. **Vue nationale – synthèse**
    - [perso] `Tableau_bord_PTGE` — Synthèse nationale (agrégats par bassin/état, alertes)
14.     ↳ **Vue nationale – fiches PTGE**
    - [table] `Tableau_bord_PTGE` — PTGE (filtrer par bassin, état, région)
    - [perso] `Tableau_bord_PTGE` — Fiche ← PTGE
    - [table] `Programme_actions` — Programme d'actions ← PTGE
    - [table] `Livrables` — Livrables ← PTGE
15.     ↳ **Vue nationale – ancienne synthèse**
    - [table] `PTGE_summary_Bassin` — PTGE par bassin
    - [table] `PTGE_summary_Etat` — PTGE par état d'avancement
    - [table] `Livrables_summary_Type` — Livrables par type
    - [table] `Indicateurs` — Catalogue national des indicateurs
16.     ↳ **Recensement national (Gest'eau)**
    - [table] `PTGE` — Annuaire national des PTGE (18 champs)
    - [table] `Livrables` — Livrables du PTGE sélectionné ← PTGE
17. **Saisir – dépôt d'un livrable**
    - [formulaire] `Livrables` — 9 champs
18.     ↳ **Saisir – volumes d'eau**
    - [formulaire] `Volumes` — 11 champs
19.     ↳ **Saisir – données agricoles**
    - [formulaire] `Types_exploitation` — 15 champs
20.     ↳ **Saisir – références économiques**
    - [formulaire] `Economie_types` — 16 champs
21.     ↳ **Saisir – infrastructures**
    - [formulaire] `Infrastructures` — 18 champs
22.     ↳ **Saisir – masses d'eau**
    - [formulaire] `Masses_eau` — 7 champs
23. **Administration (SGPE)**
    - [table] `Utilisateurs` — Utilisateurs
    - [table] `Droits_PTGE` — Droits par PTGE ← Utilisateurs
    - [table] `Soumissions` — Soumissions à vérifier
    - [table] `Journal` — Journal des modifications
    - [table] `Synchronisations` — Synchronisations avec TERRITEAU
    - [table] `Imports` — Imports
    - [table] `Fichiers_sources` — Fichiers sources
    - [table] `Sources` — Catalogue des sources
    - [table] `OUGC` — OUGC (national)
    - [table] `AUP` — AUP (historique)
    - [table] `Parametres_alertes` — Paramètres des alertes (seuils à valider)
    - [table] `PTGE` — Contrôle : PTGE absents du tableau de bord (doit rester vide)
    - [table] `Tableau_bord_PTGE` — Tableau de bord – lignes
24.     ↳ **Grilles d'aide des financeurs**
    - [table] `Grilles_aides` —
25.     ↳ **Référentiel irrigation**
    - [table] `Referentiel_irrigation` —
26.     ↳ **Catalogue des actions**
    - [table] `Catalogue_actions` —
27.     ↳ **Financeurs (toutes les lignes)**
    - [table] `Financeurs_PTGE` —

Remarques : les pages « Saisir – … » sont des formulaires Grist (utilisables en partage public via `ShareRef`). Les pages ajoutées le 23/12 sont Accueil, Fil d'inf'eau, Annuaire, Vue nationale – synthèse, Vue nationale – fiches PTGE ; l'ancienne synthèse nationale est conservée et regroupée. Aucune page n'a été supprimée.

## 5. Tables : rôle, volumétrie, droits et colonnes

Format des colonnes : `Id` (Type) — libellé ; *formule* si colonne calculée (formule tronquée à 160 caractères). Les colonnes techniques `manualSort`/`gristHelper_*` sont omises. Nb lignes au 27/12/2026.

### A. Recensement, pilotage et avancement des PTGE

#### PTGE

- Rôle : Registre national : une ligne par démarche PTGE (import Gest'eau + compléments). Table pivot : presque toutes les tables territoriales y font référence par une colonne PTGE.
- Lignes : 139
- Droits : SPÉCIFIQUE (voir section 3) : tout compte actif lit toutes les fiches ; modification de sa fiche si PTGE ∈ PTGE_ecriture ; Code non modifiable hors SGPE ; Animateur lisible par les seuls rattachés ; pas de création/suppression hors SGPE
- Colonnes (37) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Bassin` (Choice)
  - `Regions` (ChoiceList)
  - `Departements` (ChoiceList)
  - `Departement_pilote` (Text)
  - `Structure_porteuse` (Text)
  - `Animateur` (Text)
  - `Prefet_referent` (Text)
  - `SAGE` (Text)
  - `Etape` (Choice)
  - `Etat` (Choice)
  - `Date_emergence` (Text)
  - `Date_lancement` (Date)
  - `Date_adoption` (Text)
  - `Date_validation` (Date)
  - `Revision` (Text)
  - `Composante_agricole` (Bool)
  - `Surface_km2` (Numeric)
  - `Nb_communes` (Int)
  - `Lien_fiche` (Text)
  - `Site` (Text)
  - `Calculable_TERRITEAU` (Bool)
  - `Jeu_donnees_TERRITEAU` (Text)
  - `Document_Grist_ID` (Text)
  - `Date_derniere_synchronisation` (DateTime)
  - `Statut_synchronisation` (Choice)
  - `Source_recensement` (Text)
  - `URL_TERRITEAU` (Text) — *formule* : `"https://territeau.planification.dev/ptge/" + ($Code or "")`
  - `Nb_livrables` (Int) — *formule* : `len(Livrables.lookupRecords(PTGE=$id))`
  - `Renseignement_pct` (Numeric) — *formule* : `blocs = [Sous_bassins, Volumes, Types_exploitation, Hypotheses, Leviers_valeurs] return round(100.0 * sum(1 for t in blocs if t.lookupOne(PTGE=$id)) / len(blocs…`
  - `Annee_emergence` (Int) — Année d'émergence — *formule* : `import re m = re.search(r"(19|20)\d\d", $Date_emergence or "") return int(m.group(0)) if m else None`
  - `Annee_adoption` (Int) — Année d'adoption — *formule* : `import re t = $Date_adoption or "" m = re.search(r"(19|20)\d\d", t) if m: return int(m.group(0)) if $Date_validation: return $Date_validation.year return None`
  - `Annee_revision_prevue` (Int) — Année de révision prévue
  - `Qualite_dates` (Choice) — Qualité des dates — *formule* : `e = bool($Annee_emergence) a = bool($Annee_adoption) adopte = $Etat in ("validé", "mise en œuvre", "révision", "achevé") if e and (a or not adopte): return "dat…`
  - `Source_perimetre` (Text) — Source des données de périmètre
  - `Dans_tableau_bord` (Bool) — Présent dans le tableau de bord — *formule* : `bool(Tableau_bord_PTGE.lookupOne(PTGE=$id))`

#### Etapes

- Rôle : Avancement par étape de l'instruction 2019 (1 à 4) pour un PTGE.
- Lignes : 4
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE
- Colonnes (7) :
  - `Numero` (Choice)
  - `Statut` (Choice)
  - `Date_debut` (Date)
  - `Date_fin` (Date)
  - `Instance` (Text)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)

#### Chantiers

- Rôle : Tâches de travail par étape (vide aujourd'hui).
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE
- Colonnes (7) :
  - `Etape` (Choice)
  - `Libelle` (Text)
  - `Responsable` (Text)
  - `Echeance` (Date)
  - `Statut` (Choice)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)

#### Livrables

- Rôle : Documents produits par les PTGE (liens, type, étape, statut). Majoritairement issus du recensement Gest'eau.
- Lignes : 392
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Source→Sources
- Colonnes (15) :
  - `Etape` (Choice)
  - `Type` (Choice)
  - `Titre` (Text)
  - `Date` (Date)
  - `Auteur_ou_bureau_etudes` (Text)
  - `URL` (Text)
  - `Fichier` (Attachments)
  - `URL_stockage` (Text)
  - `Statut` (Choice)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Source` (Ref:Sources)

#### Tableau_bord_PTGE *(ajoutée le 23/12)*

- Rôle : Une ligne par PTGE, entièrement calculée (formules) à partir des autres tables : compteurs, alertes, part de financement. Lecture seule hors SGPE. Alimente les widgets Accueil et Vue nationale. Une ligne doit être ajoutée à chaque nouveau PTGE (contrôle en page Administration).
- Lignes : 139
- Droits : lecture seule pour les PTGE rattachés
- Références : PTGE→PTGE
- Colonnes (37) :
  - `PTGE` (Ref:PTGE)
  - `Code` (Text) — *formule* : `$PTGE.Code`
  - `Nom` (Text) — *formule* : `$PTGE.Nom`
  - `Bassin` (Text) — *formule* : `$PTGE.Bassin`
  - `Regions` (Text) — Régions — *formule* : `", ".join($PTGE.Regions or [])`
  - `Departement_pilote` (Text) — Département pilote — *formule* : `$PTGE.Departement_pilote`
  - `Structure_porteuse` (Text) — *formule* : `$PTGE.Structure_porteuse`
  - `Etat` (Text) — État (Gest'eau) — *formule* : `$PTGE.Etat`
  - `Annee_emergence` (Int) — Année d'émergence — *formule* : `$PTGE.Annee_emergence`
  - `Annee_adoption` (Int) — Année d'adoption — *formule* : `$PTGE.Annee_adoption`
  - `Lien_fiche` (Text) — Fiche Gest'eau — *formule* : `$PTGE.Lien_fiche`
  - `Prochaine_seance` (Text) — Prochaine séance — *formule* : `s = sorted([x for x in Seances.lookupRecords(PTGE=$PTGE.id) if x.Date and x.Date >= TODAY()], key=lambda x: x.Date) if not s: return "" x = s[0] return x.Date.s…`
  - `Derniere_decision` (Text) — Dernière décision — *formule* : `d = sorted([x for x in Decisions.lookupRecords(PTGE=$PTGE.id) if x.Date_decision], key=lambda x: x.Date_decision) if not d: return "" x = d[-1] return x.Date_de…`
  - `Nb_actions` (Int) — Actions — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté")])`
  - `Nb_realisees` (Int) — Réalisées — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement == "réalisé"])`
  - `Nb_engagees` (Int) — Engagées — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement == "engagé"])`
  - `Nb_prevues` (Int) — Prévues ou à instruire — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement in ("prévu", "piste à instr…`
  - `Cout_programme` (Numeric) — Coût programmé (€) — *formule* : `sum(a.Cout_moyen or 0 for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté", ) and a.Avancement != "abando…`
  - `Part_acquise` (Numeric) — *formule* : `acts = [a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement != "abandonné" and a.Cou…`
  - `Part_demandee` (Numeric) — Part demandée — *formule* : `acts = [a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement != "abandonné" and a.Cou…`
  - `Nb_etat_fin_a_renseigner` (Int) — Actions dont l'état du financement est à renseigner — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Etat_financement == "état à renseigner…`
  - `Nb_alertes_financement` (Int) — Actions sans financement — *formule* : `len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Alerte_financement])`
  - `Part_cout_sans_financement` (Numeric) — Part du coût sans financement — *formule* : `if not $Cout_programme: return None return sum(a.Cout_moyen or 0 for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolèt…`
  - `Nb_engagements_echus` (Int) — Engagements échus — *formule* : `len([p for p in Propositions.lookupRecords(PTGE=$PTGE.id) if p.Statut == "engagement" and p.Echeance and p.Echeance < TODAY()])`
  - `Nb_engagements_ouverts` (Int) — Engagements en cours — *formule* : `len(Propositions.lookupRecords(PTGE=$PTGE.id, Statut="engagement"))`
  - `Nb_contestations` (Int) — Contestations ouvertes — *formule* : `len(Contestations.lookupRecords(PTGE=$PTGE.id, Statut="ouverte"))`
  - `Nb_donnees_a_verifier` (Int) — Données à vérifier — *formule* : `tables = [Volumes, Types_exploitation, Economie_types, Infrastructures, Filieres, Leviers_valeurs, Suivi_indicateurs] return sum(len(t.lookupRecords(PTGE=$PTGE.…`
  - `Renseignement_pct` (Numeric) — Blocs de données renseignés (%) — *formule* : `$PTGE.Renseignement_pct`
  - `Nb_livrables` (Int) — Livrables — *formule* : `$PTGE.Nb_livrables`
  - `Nb_acteurs` (Int) — Acteurs dans l'annuaire — *formule* : `len(Acteurs_locaux.lookupRecords(PTGE=$PTGE.id, Actif=True)) + len(Financeurs_PTGE.lookupRecords(PTGE=$PTGE.id))`
  - `Dernier_resultat` (Text) — Dernier indicateur de résultat — *formule* : `r = sorted([x for x in Suivi_indicateurs.lookupRecords(PTGE=$PTGE.id) if x.Niveau == "résultats" and x.Annee and x.Valeur is not None], key=lambda x: x.Annee) i…`
  - `Dernier_impact` (Text) — Dernier indicateur d'impact — *formule* : `r = sorted([x for x in Suivi_indicateurs.lookupRecords(PTGE=$PTGE.id) if x.Niveau == "impacts" and x.Annee and x.Valeur is not None], key=lambda x: x.Annee) if …`
  - `Derniere_mise_a_jour` (Date) — Dernière mise à jour — *formule* : `d = [] for t in [Volumes, Programme_actions, Financements, Suivi_indicateurs, Acteurs_locaux, Livrables, Hypotheses, Types_exploitation, Financeurs_PTGE]: d += …`
  - `Alertes` (Text) — Points d'attention — *formule* : `def P(code): p = Parametres_alertes.lookupOne(Code=code) return p if p and p.Actif else None l = [] an = TODAY().year p = P("FIN") if p and $Nb_alertes_financem…`
  - `Nb_alertes` (Int) — Nombre de points d'attention — *formule* : `len([x for x in ($Alertes or "").split("\n") if x])`
  - `Nb_messages_fil` (Int) — Messages publiés dans le fil — *formule* : `len([m for m in Fil_infeau.lookupRecords(PTGE=$PTGE) if m.Diffusion != "services de l'État uniquement"])`
  - `Derniere_actualite` (Text) — Dernière actualité du fil — *formule* : `ms = sorted([m for m in Fil_infeau.lookupRecords(PTGE=$PTGE) if m.Diffusion != "services de l'État uniquement" and m.Titre], key=lambda m: m.Date or 0, reverse=…`

#### Parametres_alertes *(ajoutée le 23/12)*

- Rôle : Seuils des alertes (points d'attention, pas des notes de performance). Tous les seuils sont « à valider ».
- Lignes : 8
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Colonnes (9) :
  - `Code` (Text)
  - `Libelle` (Text) — Libellé
  - `Portee` (Choice) — Portée
  - `Seuil` (Numeric)
  - `Unite` (Text) — Unité
  - `Donnee_declenchante` (Text) — Donnée déclenchante
  - `Action_a_examiner` (Text) — Action à examiner
  - `Limites` (Text)
  - `Actif` (Bool) — Active

### B. Territoire et ressource

#### Sous_bassins

- Lignes : 6
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE
- Colonnes (7) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Description` (Text)
  - `Surface_km2` (Numeric)
  - `Geometrie_URL` (Text)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)

#### Sous_bassin_Unites_hydro

- Lignes : 11
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Sous_bassin→Sous_bassins
- Colonnes (6) :
  - `Code_unite` (Text)
  - `Nom_unite` (Text)
  - `Surface_km2` (Numeric)
  - `Referentiel` (Text)
  - `PTGE` (Ref:PTGE)
  - `Sous_bassin` (Ref:Sous_bassins)

#### Communes

- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE
- Colonnes (7) :
  - `Code_INSEE` (Text)
  - `Nom` (Text)
  - `Departement` (Text)
  - `Part_perimetre` (Numeric)
  - `Millesime_COG` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)

#### Commune_Sous_bassin

- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Commune→Communes, Sous_bassin→Sous_bassins
- Colonnes (4) :
  - `Part` (Numeric)
  - `PTGE` (Ref:PTGE)
  - `Commune` (Ref:Communes)
  - `Sous_bassin` (Ref:Sous_bassins)

#### Masses_eau

- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Source→Sources
- Colonnes (10) :
  - `Code_UE` (Text)
  - `Nom` (Text)
  - `Type` (Choice)
  - `Etat_quantitatif` (Choice)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Source` (Ref:Sources)

#### Masse_eau_Sous_bassin

- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Masse_eau→Masses_eau, Sous_bassin→Sous_bassins
- Colonnes (4) :
  - `Part` (Numeric)
  - `PTGE` (Ref:PTGE)
  - `Masse_eau` (Ref:Masses_eau)
  - `Sous_bassin` (Ref:Sous_bassins)

#### Points_nodaux

- Rôle : Points nodaux / stations de référence (DOE, DCR).
- Lignes : 1
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Sous_bassin→Sous_bassins, Source→Sources
- Colonnes (15) :
  - `Code_station` (Text)
  - `Nom_station` (Text)
  - `Cours_eau` (Text)
  - `DOE_m3s` (Numeric)
  - `DCR_m3s` (Numeric)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Sous_bassin` (Ref:Sous_bassins)
  - `Source` (Ref:Sources)
  - `Indicateur_reference` (Text)
  - `Defaillance_toleree` (Text)
  - `Est_reference_PTGE` (Bool)

#### Observations_hydrologiques

- Rôle : Observations annuelles aux points nodaux (jours sous DOE/DCR, VCN10, QMNA5...). Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Station→Points_nodaux, Source→Sources, Remplace→Observations_hydrologiques
- Colonnes (17) :
  - `Indicateur` (Choice)
  - `Date` (Date)
  - `Valeur` (Numeric)
  - `Unite` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Station` (Ref:Points_nodaux)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Observations_hydrologiques)

#### Bilans_hydrologiques

- Rôle : Résultats de bilans aux points nodaux (déficits, défaillances, soutien d'étiage) par situation (historique, sans/avec PTGE) et climat.
- Lignes : 7
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Station→Points_nodaux, Livrable→Livrables, Source→Sources, Remplace→Bilans_hydrologiques
- Colonnes (23) :
  - `Indicateur` (Choice)
  - `Situation` (Choice)
  - `Climat` (Choice)
  - `Horizon` (Text)
  - `Valeur` (Numeric)
  - `Methode` (Text)
  - `Page` (Text)
  - `Unite` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Station` (Ref:Points_nodaux)
  - `Valeur_Mm3` (Numeric) — *formule* : `round($Valeur / 1e6, 2) if $Valeur and "m³" in ($Indicateur or "") else None`
  - `Livrable` (Ref:Livrables)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Bilans_hydrologiques)

#### OUGC

- Rôle : Organismes uniques de gestion collective (référentiel national). Vide.
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Colonnes (6) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Structure` (Text)
  - `Bassin` (Choice)
  - `Lien_site` (Text)
  - `Statut` (Choice)

#### AUP

- Rôle : Autorisations uniques de prélèvement (historique). Vide.
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : OUGC→OUGC, Source→Sources
- Colonnes (14) :
  - `Numero_arrete` (Text)
  - `Date_signature` (Date)
  - `Date_debut_validite` (Date)
  - `Date_fin_validite` (Date)
  - `Document` (Text)
  - `Volume_annuel_m3` (Numeric)
  - `Volume_etiage_m3` (Numeric)
  - `Trajectoire` (Text)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `OUGC` (Ref:OUGC)
  - `Source` (Ref:Sources)

#### PTGE_OUGC

- Rôle : Liaison PTGE ↔ OUGC. Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, OUGC→OUGC
- Colonnes (5) :
  - `Date_debut` (Date)
  - `Date_fin` (Date)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `OUGC` (Ref:OUGC)

#### Volumes

- Rôle : Volumes d'eau par PTGE, nature (prélevable, autorisé, prélevé, consommé, restitué...), usage, période, origine, avec source, statut de donnée et statut de validation. Unité canonique m³.
- Lignes : 13
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, OUGC→OUGC, Sous_bassin→Sous_bassins, Masse_eau→Masses_eau, Source→Sources, Remplace→Volumes
- Colonnes (24) :
  - `Usage` (Choice)
  - `Nature` (Choice)
  - `Origine_ressource` (Choice)
  - `Periode` (Choice)
  - `Date_debut` (Date)
  - `Date_fin` (Date)
  - `Annee` (Int)
  - `Volume_m3` (Numeric)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `OUGC` (Ref:OUGC)
  - `Sous_bassin` (Ref:Sous_bassins)
  - `Masse_eau` (Ref:Masses_eau)
  - `Volume_Mm3` (Numeric) — *formule* : `round($Volume_m3 / 1e6, 3) if $Volume_m3 else None`
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Volumes)

### C. Économie agricole et références

#### Types_exploitation

- Rôle : Exploitations types du territoire (typologie) pour l'analyse économique.
- Lignes : 6
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Sous_bassins→Sous_bassins, Source→Sources, Remplace→Types_exploitation
- Colonnes (28) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Nombre_exploitations` (Int)
  - `SAU` (Numeric)
  - `Surface_irriguee` (Numeric)
  - `UTA` (Numeric)
  - `UTA_familiale` (Numeric)
  - `Sols` (Text)
  - `Acces_eau` (Text)
  - `Materiel` (Text)
  - `Efficience` (Numeric)
  - `Ateliers_elevage` (Text)
  - `Version_typologie` (Text)
  - `Date_validation` (Date)
  - `Parametres_TERRITEAU` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Sous_bassins` (RefList:Sous_bassins)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Types_exploitation)

#### Assolements

- Rôle : Assolement de chaque exploitation type.
- Lignes : 27
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Type_exploitation→Types_exploitation, Source→Sources
- Colonnes (13) :
  - `Culture` (Text)
  - `Annee` (Int)
  - `Surface_totale_ha` (Numeric)
  - `Surface_irriguee_ha` (Numeric)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Type_exploitation` (Ref:Types_exploitation)
  - `Surface_non_irriguee_ha` (Numeric) — *formule* : `($Surface_totale_ha or 0) - ($Surface_irriguee_ha or 0)`
  - `Part_irriguee` (Numeric) — *formule* : `($Surface_irriguee_ha / $Surface_totale_ha) if $Surface_totale_ha else None`
  - `Source` (Ref:Sources)

#### Economie_types

- Rôle : Résultats économiques par exploitation type. Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Type_exploitation→Types_exploitation, Source→Sources, Remplace→Economie_types
- Colonnes (24) :
  - `OTEX` (Text)
  - `Annee` (Int)
  - `Produit` (Numeric)
  - `Charges` (Numeric)
  - `Marge_brute` (Numeric)
  - `EBE` (Numeric)
  - `Revenu_disponible` (Numeric)
  - `VA` (Numeric)
  - `Aides` (Numeric)
  - `Annuites` (Numeric)
  - `UTA` (Numeric)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Type_exploitation` (Ref:Types_exploitation)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Economie_types)

#### Filieres

- Rôle : Filières aval et lien à l'eau (chiffrée par le modèle / décrite).
- Lignes : 7
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Source→Sources, Remplace→Filieres
- Colonnes (24) :
  - `Code` (Text)
  - `Libelle` (Text)
  - `Unite` (Text)
  - `Volume_collecte` (Numeric)
  - `Capacite_transformation` (Numeric)
  - `VA_par_unite` (Numeric)
  - `Emplois_par_1000` (Numeric)
  - `Seuil_viabilite` (Numeric)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Filieres)
  - `Niveau` (Choice)
  - `Productions` (Text)
  - `Operateurs` (Text)
  - `Lien_eau` (Choice)

#### Infrastructures

- Rôle : Ouvrages (retenues, réseaux, REUT...). Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Source→Sources, Remplace→Infrastructures
- Colonnes (26) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Type` (Choice)
  - `Gestionnaire` (Text)
  - `Capacite_m3` (Numeric)
  - `Volume_mobilisable_m3` (Numeric)
  - `Investissement_initial` (Numeric)
  - `Annee_investissement` (Int)
  - `Duree_vie` (Int)
  - `Cout_fonctionnement_annuel` (Numeric)
  - `Cout_energie` (Numeric)
  - `Cout_renouvellement` (Numeric)
  - `Financement_public` (Numeric)
  - `Contribution_usagers` (Numeric)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Infrastructures)

#### RICA

- Rôle : Références économiques RICA (nationales/régionales). Vide.
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Fichier_source→Fichiers_sources, Import→Imports, Source→Sources, Remplace→RICA
- Colonnes (22) :
  - `Region` (Text)
  - `Annee` (Int)
  - `OTEX` (Text)
  - `Dimension_economique` (Text)
  - `Variable` (Choice)
  - `Valeur` (Numeric)
  - `Effectif` (Int)
  - `Methode_agregation` (Text)
  - `Unite` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `Fichier_source` (Ref:Fichiers_sources)
  - `Import` (Ref:Imports)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:RICA)

#### Cultures_ref

- Rôle : Références par culture (nationales). Vide.
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources, Remplace→Cultures_ref
- Colonnes (20) :
  - `Code_culture` (Text)
  - `Culture` (Text)
  - `Region` (Text)
  - `Annee` (Int)
  - `Rdt_sec` (Numeric)
  - `Rdt_irrigue` (Numeric)
  - `Prix` (Numeric)
  - `Charges_op` (Numeric)
  - `Besoin_eau_m3ha` (Numeric)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Cultures_ref)

#### Abaques_OPTIRRIG

- Rôle : Abaques besoins en eau OPTIRRIG par culture, année type, stratégie. Vide (chantier OPTIRRIG en attente).
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources
- Colonnes (16) :
  - `Culture` (Text)
  - `PRA` (Text)
  - `Sol` (Text)
  - `RU_mm` (Numeric)
  - `Climat` (Text)
  - `Annee_type` (Choice)
  - `Calendrier_restriction` (Text)
  - `Strategie` (Choice)
  - `Volume_mm` (Numeric)
  - `Rendement` (Numeric)
  - `Lot` (Text)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime)
  - `Commentaire` (Text)
  - `Source` (Ref:Sources)

#### Referentiel_irrigation

- Rôle : Référentiel national de coûts et paramètres d'irrigation (matériel, accès ressource, redevance, énergie, culture).
- Lignes : 212
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources
- Colonnes (13) :
  - `Code` (Text)
  - `Bloc` (Choice)
  - `Objet` (Text)
  - `Parametre` (Text)
  - `Libelle` (Text)
  - `Valeur` (Numeric)
  - `Unite` (Text)
  - `Source` (Ref:Sources)
  - `Code_source` (Text)
  - `Precision` (Text)
  - `Usage_TERRITEAU` (Text)
  - `Statut_validation` (Choice)
  - `Date_maj` (DateTime:UTC)

### D. Leviers, hypothèses, scénarios (lien avec l'outil TERRIT'EAU)

#### Leviers

- Rôle : Catalogue national des leviers de l'outil TERRIT'EAU.
- Lignes : 10
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources
- Colonnes (13) :
  - `Code` (Text)
  - `Famille` (Text)
  - `Libelle` (Text)
  - `Description` (Text)
  - `Effet_eau` (Text)
  - `Effet_agronomique` (Text)
  - `Effet_economique` (Text)
  - `Financeurs` (Text)
  - `Conditions` (Text)
  - `Parametres_defaut` (Text)
  - `Source_detail` (Text)
  - `Actif` (Bool)
  - `Source` (Ref:Sources)

#### Leviers_valeurs

- Rôle : Valeurs locales des leviers (coûts, effets, paramètres) par PTGE. Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Levier→Leviers, Source→Sources, Remplace→Leviers_valeurs
- Colonnes (17) :
  - `Bloc` (Choice)
  - `Cle_parametre` (Text)
  - `Valeur_numerique` (Numeric)
  - `Unite` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Levier` (Ref:Leviers)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Leviers_valeurs)

#### Hypotheses_ref

- Rôle : Hypothèses de référence nationales (prix, coûts, climat...) avec niveau de confiance.
- Lignes : 23
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources
- Colonnes (14) :
  - `Code` (Text)
  - `Libelle` (Text)
  - `Categorie` (Text)
  - `Definition` (Text)
  - `Valeur_defaut` (Numeric)
  - `Unite` (Text)
  - `Valeur_min` (Numeric)
  - `Valeur_max` (Numeric)
  - `Source_detail` (Text)
  - `Methode` (Text)
  - `Statut_donnee` (Choice)
  - `Niveau_confiance` (Choice)
  - `Horizon_application` (Text)
  - `Source` (Ref:Sources)

#### Hypotheses

- Rôle : Hypothèses locales d'un PTGE.
- Lignes : 10
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE, Hypothese_ref→Hypotheses_ref, Source→Sources, Remplace→Hypotheses
- Colonnes (19) :
  - `Cle` (Text)
  - `Valeur_numerique` (Numeric)
  - `Valeur_texte` (Text)
  - `Instance` (Text)
  - `Date` (Date)
  - `Unite` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Hypothese_ref` (Ref:Hypotheses_ref)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Hypotheses)

#### Scenarios

- Rôle : Scénarios enregistrés (origine : module ANALYSE de TERRIT'EAU, séance AGORA, import) et modèles/méthodes utilisés.
- Lignes : 4
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Scenario_parent→Scenarios, Seance→Seances, Version_diagnostic→Livrables, Sources_donnees→Sources
- Colonnes (26) :
  - `Code` (Text)
  - `Nom` (Text)
  - `Description` (Text)
  - `Origine` (Choice)
  - `Statut_validation` (Choice)
  - `Ajustement_VP_pct` (Numeric)
  - `Auteur` (Text)
  - `Date_creation` (DateTime)
  - `Date_modification` (DateTime)
  - `Version_moteur` (Text)
  - `Version_reference` (Text)
  - `Identifiant_simulation` (Text)
  - `Definition_complete` (Text)
  - `PTGE` (Ref:PTGE)
  - `Scenario_parent` (Ref:Scenarios)
  - `Seance` (Ref:Seances)
  - `Lien_TERRITEAU` (Text) — *formule* : `"https://territeau.planification.dev/ptge/" + ($PTGE.Code or "") + "?scenario=" + ($Code or "")`
  - `Version_diagnostic` (Ref:Livrables) — Version du diagnostic
  - `Sources_donnees` (RefList:Sources) — Sources des données
  - `Hypotheses_climat` (Text) — Hypothèses climatiques
  - `Hypotheses_socioeco` (Text) — Hypothèses socio-économiques
  - `Modeles_methodes` (ChoiceList) — Modèles et méthodes
  - `Incertitudes` (Text) — Incertitudes et limites
  - `Instance_validation` (Text) — Instance de validation
  - `Date_validation` (Date) — Date de validation
  - `Fiche_tracabilite` (Text) — Fiche de traçabilité — *formule* : `manque = "non renseigné" l = [] l.append("Diagnostic : " + ($Version_diagnostic.Titre if $Version_diagnostic else manque)) l.append("Sources : " + (", ".join(s.…`

#### Scenario_leviers

- Rôle : Leviers mobilisés par scénario.
- Lignes : 10
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Scenario→Scenarios, Levier→Leviers
- Colonnes (8) :
  - `Adoption` (Numeric)
  - `Aide` (Numeric)
  - `Deploiement` (Numeric)
  - `Date_debut` (Int)
  - `Parametres_complementaires` (Text)
  - `PTGE` (Ref:PTGE)
  - `Scenario` (Ref:Scenarios)
  - `Levier` (Ref:Leviers)

#### Parametres_scenario

- Rôle : Paramètres d'un scénario. Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Scenario→Scenarios, Source→Sources
- Colonnes (7) :
  - `Cle_parametre` (Text)
  - `Valeur` (Numeric)
  - `Unite` (Text)
  - `Statut_validation` (Choice)
  - `PTGE` (Ref:PTGE)
  - `Scenario` (Ref:Scenarios)
  - `Source` (Ref:Sources)

#### Resultats

- Rôle : Résultats chiffrés d'un scénario par indicateur et année type. Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Scenario→Scenarios, Indicateur→Indicateurs
- Colonnes (15) :
  - `Zone` (Text)
  - `Horizon` (Text)
  - `Annee_type` (Choice)
  - `Valeur` (Numeric)
  - `Unite` (Text)
  - `Date_calcul` (DateTime)
  - `Identifiant_simulation` (Text)
  - `Version_moteur` (Text)
  - `Version_donnees` (Text)
  - `Version_hypotheses` (Text)
  - `PTGE` (Ref:PTGE)
  - `Scenario` (Ref:Scenarios)
  - `Indicateur` (Ref:Indicateurs)
  - `Valeur_basse` (Numeric)
  - `Valeur_haute` (Numeric)

#### Indicateurs

- Rôle : Catalogue national des indicateurs (réalisation, résultats, impacts, résultat de scénario), sens, nature, confidentialité.
- Lignes : 26
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Colonnes (16) :
  - `Code` (Text)
  - `Libelle` (Text)
  - `Definition` (Text)
  - `Unite` (Text)
  - `Sens` (Choice)
  - `Formule` (Text)
  - `Thematique` (Text)
  - `Sous_thematique` (Text)
  - `Echelle` (Text)
  - `Frequence` (Text)
  - `Nature` (Choice)
  - `Source_prioritaire` (Text)
  - `Methode_agregation` (Text)
  - `Niveau_confidentialite` (Choice)
  - `Actif` (Bool)
  - `Niveau` (Choice)

### E. Programme d'actions, financement, suivi

#### Catalogue_actions

- Rôle : Catalogue national de types d'actions (domaine, nature, usage).
- Lignes : 24
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Levier→Leviers, Source→Sources
- Colonnes (17) :
  - `Code` (Text)
  - `Domaine` (Choice)
  - `Libelle` (Text)
  - `Description` (Text)
  - `Nature` (Choice)
  - `Usage` (Choice)
  - `Levier` (Ref:Leviers)
  - `Effet_eau` (Text)
  - `Effet_economique` (Text)
  - `Benefices_non_marchands` (Text)
  - `Financeurs` (Text)
  - `Dispositifs` (Text)
  - `Conditions` (Text)
  - `Source` (Ref:Sources)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice)
  - `Actif` (Bool)

#### Programme_actions

- Rôle : Actions des programmes PTGE : nature, usage, coût, calendrier, avancement, état de financement calculé.
- Lignes : 62
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Levier→Leviers, Point_nodal→Points_nodaux, Livrable→Livrables, Source→Sources, Remplace→Programme_actions, Type_catalogue→Catalogue_actions
- Colonnes (41) :
  - `Programme` (Text)
  - `Code` (Text)
  - `Intitule` (Text)
  - `Axe` (Text)
  - `Sous_axe` (Text)
  - `Nature` (Choice)
  - `Usage` (Choice)
  - `Maitre_ouvrage` (Text)
  - `Annee_debut` (Int)
  - `Annee_fin` (Int)
  - `Cout_bas` (Numeric)
  - `Cout_haut` (Numeric)
  - `Cout_fonctionnement_annuel` (Numeric)
  - `Economie_annuelle_m3` (Numeric)
  - `Economie_etiage_m3` (Numeric)
  - `Mobilisation_stock_m3` (Numeric)
  - `Reduction_deficit_m3` (Numeric)
  - `Avancement` (Choice)
  - `Page` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Levier` (Ref:Leviers)
  - `Point_nodal` (Ref:Points_nodaux)
  - `Livrable` (Ref:Livrables)
  - `Cout_moyen` (Numeric) — *formule* : `(($Cout_bas or 0) + ($Cout_haut or $Cout_bas or 0)) / 2 if ($Cout_bas or $Cout_haut) else None`
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Programme_actions)
  - `Type_catalogue` (Ref:Catalogue_actions)
  - `Porteur` (Text)
  - `Part_acquise` (Numeric) — *formule* : `c = $Cout_moyen if not c: return None m = 0 for f in Financements.lookupRecords(Action=$id, Etat="acquis"): m += f.Montant if f.Montant else (f.Taux or 0) * c r…`
  - `Part_demandee` (Numeric) — Part demandée — *formule* : `c = $Cout_moyen if not c: return None m = 0 for f in Financements.lookupRecords(Action=$id, Etat="demandé"): m += f.Montant if f.Montant else (f.Taux or 0) * c …`
  - `Etat_financement` (Choice) — État du financement — *formule* : `f = [x for x in Financements.lookupRecords(Action=$id) if x.Etat != "refusé"] if not f: return "aucun financeur identifié" etats = [x.Etat for x in f] if any(no…`
  - `Alerte_financement` (Bool) — *formule* : `$Avancement not in ("réalisé", "abandonné") and $Etat_financement in ("sans financement mobilisable", "aucun financeur identifié")`

#### Financements

- Rôle : Plan de financement par action et par financeur (taux potentiel/retenu, montant, état demandé/acquis...).
- Lignes : 54
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Action→Programme_actions, Grille→Grilles_aides, Source→Sources, Remplace→Financements
- Colonnes (21) :
  - `Financeur` (Choice)
  - `Nom_financeur` (Text)
  - `Taux` (Numeric)
  - `Montant` (Numeric)
  - `Nature_taux` (Choice)
  - `Dispositif` (Text)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)
  - `Action` (Ref:Programme_actions)
  - `Grille` (Ref:Grilles_aides)
  - `Source` (Ref:Sources)
  - `Remplace` (Ref:Financements)
  - `Etat` (Choice) — État du financement

#### Financeurs_PTGE

- Rôle : Financeurs identifiés par PTGE (organismes).
- Lignes : 32
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Source→Sources
- Colonnes (17) :
  - `PTGE` (Ref:PTGE)
  - `Nom` (Text)
  - `Categorie` (Choice)
  - `Dispositif` (Text)
  - `Role` (Text)
  - `Source` (Ref:Sources)
  - `Source_detail` (Text)
  - `Statut_donnee` (Choice)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Annee_reference` (Int)
  - `Date_collecte` (Date)
  - `Date_maj` (DateTime:UTC)
  - `Auteur` (Text)
  - `Version` (Int)
  - `Commentaire` (Text)
  - `Site` (Text)
  - `Contact_fonctionnel` (Text)

#### Grilles_aides

- Rôle : Grilles d'aide des financeurs par bassin et nature d'action. Vide.
- Lignes : 0
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Références : Source→Sources
- Colonnes (16) :
  - `Financeur` (Choice)
  - `Nom_financeur` (Text)
  - `Programme` (Text)
  - `Bassin` (Choice)
  - `Thematique` (Text)
  - `Type_action` (Text)
  - `Nature_action` (ChoiceList)
  - `Beneficiaires` (Text)
  - `Taux_max` (Numeric)
  - `Plafond` (Text)
  - `Conditions` (Text)
  - `Annee_debut` (Int)
  - `Annee_fin` (Int)
  - `Source_detail` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Source` (Ref:Sources)

#### Suivi_indicateurs *(ajoutée le 23/12)*

- Rôle : Valeurs de suivi des indicateurs par PTGE et année, avec contexte hydrologique de l'année (humide → très sèche).
- Lignes : 2
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Indicateur→Indicateurs, Action→Programme_actions, Point_nodal→Points_nodaux, Source→Sources
- Colonnes (20) :
  - `PTGE` (Ref:PTGE)
  - `Indicateur` (Ref:Indicateurs)
  - `Niveau` (Text) — *formule* : `$Indicateur.Niveau`
  - `Action` (Ref:Programme_actions)
  - `Point_nodal` (Ref:Points_nodaux)
  - `Annee` (Int) — Année
  - `Valeur` (Numeric)
  - `Unite` (Text) — Unité — *formule* : `$Indicateur.Unite`
  - `Nature_valeur` (Choice) — Nature de la valeur
  - `Valeur_initiale` (Numeric)
  - `Annee_initiale` (Int) — Année initiale
  - `Cible` (Numeric)
  - `Annee_cible` (Int) — Année cible
  - `Contexte_annee` (Choice) — Contexte de l'année
  - `Commentaire` (Text)
  - `Source` (Ref:Sources)
  - `Source_detail` (Text) — Source détail
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime:UTC) — *formule d'initialisation* : `NOW()`
  - `Auteur` (Text)

### F. Concertation et gouvernance locale

#### Seances

- Rôle : Séances de concertation (comités, CLE, ateliers).
- Lignes : 13
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE
- Colonnes (10) :
  - `Code_seance` (Text)
  - `Date` (Date)
  - `Type_atelier` (Text)
  - `Objectif` (Text)
  - `Animateur` (Text)
  - `Participants` (Text)
  - `Notes` (Text)
  - `CR_valide` (Bool)
  - `Date_validation` (Date)
  - `PTGE` (Ref:PTGE)

#### Seance_scenarios

- Rôle : Scénarios présentés en séance. Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Seance→Seances, Scenario→Scenarios
- Colonnes (5) :
  - `Ordre_affichage` (Int)
  - `Scenario_reference` (Bool)
  - `PTGE` (Ref:PTGE)
  - `Seance` (Ref:Seances)
  - `Scenario` (Ref:Scenarios)

#### Enjeux

- Rôle : Enjeux identifiés par le PTGE.
- Lignes : 6
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE
- Colonnes (7) :
  - `Code` (Text)
  - `Libelle` (Text)
  - `Description` (Text)
  - `Statut_validation` (Choice)
  - `Instance` (Text)
  - `Date_validation` (Date)
  - `PTGE` (Ref:PTGE)

#### Propositions

- Rôle : Propositions et engagements des acteurs (statut proposition → engagement → réalisé). Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture
- Références : PTGE→PTGE, Scenario→Scenarios, Seance→Seances
- Colonnes (10) :
  - `Titre` (Text)
  - `Description` (Text)
  - `Porteur` (Text)
  - `Echeance` (Text)
  - `Conditions` (Text)
  - `Statut` (Choice)
  - `Date_creation` (Date)
  - `PTGE` (Ref:PTGE)
  - `Scenario` (Ref:Scenarios)
  - `Seance` (Ref:Seances)

#### Contestations

- Rôle : Contestations de données ou de décisions. Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture ; création autorisée via formulaire partagé (ShareRef)
- Références : PTGE→PTGE, Seance→Seances
- Colonnes (11) :
  - `Hypothese` (Text)
  - `Auteur` (Text)
  - `College` (Text)
  - `Argument` (Text)
  - `Valeur_proposee` (Numeric)
  - `Source` (Text)
  - `Statut` (Choice)
  - `Resolution` (Text)
  - `Date` (Date)
  - `PTGE` (Ref:PTGE)
  - `Seance` (Ref:Seances)

#### Decisions

- Rôle : Décisions des instances.
- Lignes : 9
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE, Scenario_concerne→Scenarios, Document_justificatif→Livrables
- Colonnes (8) :
  - `Objet` (Text)
  - `Instance` (Text)
  - `Date_decision` (Date)
  - `Decision` (Text)
  - `Statut_validation` (Choice)
  - `PTGE` (Ref:PTGE)
  - `Scenario_concerne` (Ref:Scenarios)
  - `Document_justificatif` (Ref:Livrables)

#### Acteurs_locaux *(ajoutée le 23/12)*

- Rôle : Annuaire local : organismes, collège, rôles, coordonnées FONCTIONNELLES. Aucun nom de personne (consigne).
- Lignes : 96
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé »
- Références : PTGE→PTGE
- Colonnes (12) :
  - `PTGE` (Ref:PTGE)
  - `Organisme` (Text)
  - `Service` (Text)
  - `College` (Choice) — Collège
  - `Roles` (ChoiceList) — Rôles dans le PTGE
  - `Contact_fonctionnel` (Text)
  - `Site` (Text)
  - `Actif` (Bool) — *formule d'initialisation* : `True`
  - `Source_detail` (Text) — Source
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Date_maj` (DateTime:UTC) — *formule d'initialisation* : `NOW()`
  - `Commentaire` (Text)

#### Tables ajoutées le 29/12/2026 (Agora pas à pas)

Six tables territoriales créées pour l'accompagnement pas à pas de l'Agora. Toutes portent la colonne `PTGE` ; droits : TERRITORIALE avec validation (règles d'accès par PTGE, 67 règles écrites le 29/12/2026). Lignes : 0 au 29/12/2026.

#### Objectifs_PTGE *(ajoutée le 29/12)*

- Rôle : Objectifs retenus pour le PTGE (cadrage) : grille de lecture des scénarios.
- Colonnes (14) :
  - `PTGE` (Ref:PTGE)
  - `Intitule` (Text) — Intitulé
  - `Description` (Text)
  - `Indicateur` (Text) — Indicateur associé
  - `Unite` (Text) — Unité
  - `Valeur_initiale` (Numeric)
  - `Cible` (Numeric)
  - `Echeance` (Int) — Échéance
  - `Retenu` (Bool)
  - `Ordre` (Int)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Auteur` (Text)
  - `Date_maj` (DateTime:Europe/Paris)
  - `Commentaire` (Text)

#### Trajectoires *(ajoutée le 29/12)*

- Rôle : Futurs possibles du territoire (prospective) : visions qui alimentent les programmes d'actions.
- Colonnes (13) :
  - `PTGE` (Ref:PTGE)
  - `Code` (Text)
  - `Nom` (Text)
  - `Description` (Text)
  - `Hypotheses` (Text) — Hypothèses principales
  - `Objectifs_vises` (Text) — Objectifs visés
  - `Facteurs` (Text) — Facteurs déterminants
  - `Consequences_eau` (Text) — Conséquences sur l'eau
  - `Trajectoire_parent` (Ref:Trajectoires) — Copie de
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Auteur` (Text)
  - `Date_maj` (DateTime:Europe/Paris)
  - `Commentaire` (Text)

#### Reponses_prospective *(ajoutée le 29/12)*

- Rôle : Réponses au questionnaire prospectif envoyé aux acteurs (formulaire publié ; organismes, sans nom de personne).
- Saisie : formulaire Grist « Questionnaire prospectif » à publier aux acteurs (règle d'accès : création seule par un lien de partage) ; organisme et catégorie, jamais de nom de personne. La vue Formulaire se crée à la main dans Grist.
- Colonnes (11) :
  - `PTGE` (Ref:PTGE)
  - `Organisme` (Text)
  - `Categorie` (Choice) — Catégorie
  - `Q_territoire` (Text) — Le territoire dans 20 ou 30 ans
  - `Q_agriculture` (Text) — Activités agricoles à maintenir ou développer
  - `Q_irrigation` (Text) — Place de l'irrigation
  - `Q_usages` (Text) — Usages à sécuriser
  - `Q_milieux` (Text) — Préservation des milieux
  - `Q_transformations` (Text) — Transformations acceptables
  - `Date` (DateTime:Europe/Paris) — *formule d'initialisation* : `NOW()`
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`

#### Indicateurs_AMC *(ajoutée le 29/12)*

- Rôle : Indicateurs de l'analyse multicritère propres au PTGE (les indicateurs proposés par défaut sont dans l'application).
- Colonnes (11) :
  - `PTGE` (Ref:PTGE)
  - `Code` (Text)
  - `Nom` (Text)
  - `Categorie` (Choice) — Catégorie
  - `Description` (Text)
  - `Unite` (Text) — Unité
  - `Actif` (Bool)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Auteur` (Text)
  - `Date_maj` (DateTime:Europe/Paris)
  - `Commentaire` (Text)

#### Effets_AMC *(ajoutée le 29/12)*

- Rôle : Effet de chaque action (levier) sur chaque indicateur multicritère : note de −2 (très défavorable) à +2 (très favorable).
- Colonnes (9) :
  - `PTGE` (Ref:PTGE)
  - `Indicateur_code` (Text) — Indicateur
  - `Levier` (Ref:Leviers)
  - `Note` (Numeric)
  - `Justification` (Text)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Auteur` (Text)
  - `Date_maj` (DateTime:Europe/Paris)
  - `Commentaire` (Text)

#### Ponderations_AMC *(ajoutée le 29/12)*

- Rôle : Pondération facultative des indicateurs multicritères par un groupe d'acteurs (collège, COPIL).
- Colonnes (8) :
  - `PTGE` (Ref:PTGE)
  - `Indicateur_code` (Text) — Indicateur
  - `Groupe` (Text)
  - `Poids` (Numeric)
  - `Statut_validation` (Choice) — *formule d'initialisation* : `"à vérifier"`
  - `Auteur` (Text)
  - `Date_maj` (DateTime:Europe/Paris)
  - `Commentaire` (Text)

#### Colonnes ajoutées le 29/12/2026 à des tables existantes

- `Acteurs_locaux` : `Categorie_acteur` (usager, bénéficiaire, financeur, gestionnaire, acteur institutionnel), `Usage_eau`, `Territoire_intervention`, `Role_PTGE`.
- `Enjeux` : `Retenu`, `Priorite`, `Justification`.
- `Scenarios` : `Trajectoire` (Ref:Trajectoires), `Hypotheses_particulieres`.
- `Scenario_leviers` : `Conditions`, `Annee_debut`, `Annee_fin`, `Dependances` (composition du programme, descriptive : sans effet sur le calcul).
- `Filieres` : `Surface_totale_ha`, `Surface_irriguee_ha`, `Nb_exploitations`, `Volume_m3`, `Valeur_economique`.
- `Types_exploitation` et `Filieres` : valeur « non utilisée » ajoutée à `Statut_validation` (la ligne est conservée et sort du calcul).
- `Hypotheses` : clés textuelles `explication_ecart_prelevements` et `lien_formulaire_prospective` écrites par l'application.

### G. Réseau et communication

#### Fil_infeau *(ajoutée le 23/12)*

- Rôle : Fil d'actualité du réseau (messages typés, thèmes, niveau de diffusion, épinglage SGPE, export public).
- Lignes : 4
- Droits : SPÉCIFIQUE (voir section 3) : lecture selon Diffusion (mon PTGE / mon bassin / tout le réseau / services de l'État) ; création si PTGE émetteur ∈ PTGE_ecriture ; modification et suppression par l'auteur seulement ; épinglage SGPE
- Références : PTGE→PTGE, En_reponse_a→Fil_infeau
- Colonnes (15) :
  - `Date` (DateTime:UTC) — *formule d'initialisation* : `NOW()`
  - `PTGE` (Ref:PTGE) — PTGE émetteur
  - `Emetteur` (Text) — Émetteur
  - `Type` (Choice)
  - `Titre` (Text)
  - `Texte` (Text)
  - `Lien` (Text)
  - `Pieces_jointes` (Attachments) — Pièces jointes
  - `Themes` (ChoiceList) — Thèmes
  - `Diffusion` (Choice) — *formule d'initialisation* : `"tout le réseau"`
  - `Bassin` (Choice) — *formule d'initialisation* : `$PTGE.Bassin if $PTGE else value`
  - `En_reponse_a` (Ref:Fil_infeau) — En réponse à
  - `Email_auteur` (Text) — Compte auteur — *formule d'initialisation* : `user.Email`
  - `Epingle` (Bool) — Épinglé
  - `Diffusable_public` (Bool) — Diffusable hors du Grist

### H. Administration, droits, traçabilité

#### Utilisateurs

- Rôle : Comptes (e-mail), rôle global, bassins, et colonnes calculées PTGE_lecture / PTGE_ecriture / PTGE_validation utilisées par les règles d'accès (attribut utilisateur « Moi »).
- Lignes : 8
- Droits : réservé SGPE/Technique ; chacun lit sa propre ligne ; Empreinte_code réservée SGPE
- Références : PTGE_lecture→PTGE, PTGE_ecriture→PTGE, PTGE_validation→PTGE
- Colonnes (10) :
  - `Email` (Text)
  - `Nom` (Text)
  - `Organisme` (Text)
  - `Role_global` (Choice)
  - `Actif` (Bool)
  - `PTGE_lecture` (RefList:PTGE) — *formule* : `if $Role_global == "national (lecture)" and $Actif: return [p.id for p in PTGE.all] return [d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut…`
  - `PTGE_ecriture` (RefList:PTGE) — *formule* : `[d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut="actif") if d.Peut_modifier]`
  - `PTGE_validation` (RefList:PTGE) — *formule* : `[d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut="actif") if d.Peut_valider]`
  - `Empreinte_code` (Text)
  - `Bassins` (ChoiceList) — *formule* : `ids = set(getattr(x, "id", x) for x in ($PTGE_lecture or [])) return sorted(set(p.Bassin for p in PTGE.lookupRecords() if p.id in ids and p.Bassin))`

#### Droits_PTGE

- Rôle : Droits d'un utilisateur sur un PTGE (rôle animateur, bureau d'études, lecteur, administration ; actif/révoqué).
- Lignes : 5
- Droits : réservé SGPE/Technique ; chacun lit ses propres droits
- Références : PTGE→PTGE, Utilisateur→Utilisateurs
- Colonnes (9) :
  - `Role` (Choice)
  - `Peut_lire` (Bool)
  - `Peut_modifier` (Bool)
  - `Peut_valider` (Bool)
  - `Date_debut` (Date)
  - `Date_fin` (Date)
  - `Statut` (Choice)
  - `PTGE` (Ref:PTGE)
  - `Utilisateur` (Ref:Utilisateurs)

#### Journal

- Rôle : Journal des modifications (origine Grist, ANALYSE, AGORA, import, synchronisation).
- Lignes : 5
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE
- Colonnes (13) :
  - `Date` (DateTime)
  - `Auteur` (Text)
  - `Action` (Text)
  - `Table_concernee` (Text)
  - `Identifiant_enregistrement` (Text)
  - `Ancienne_valeur` (Text)
  - `Nouvelle_valeur` (Text)
  - `Source` (Text)
  - `Motif` (Text)
  - `Statut_avant` (Text)
  - `Statut_apres` (Text)
  - `Origine` (Choice)
  - `PTGE` (Ref:PTGE)

#### Soumissions

- Rôle : Soumissions externes à vérifier (formulaires). Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE
- Colonnes (9) :
  - `Formulaire` (Text)
  - `Table_cible` (Text)
  - `Contenu` (Text)
  - `Auteur` (Text)
  - `Email` (Text)
  - `Date` (DateTime)
  - `Statut` (Choice)
  - `Controle` (Text)
  - `PTGE` (Ref:PTGE)

#### Imports

- Rôle : Suivi des imports de fichiers. Vide.
- Lignes : 0
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE, Fichier_source→Fichiers_sources
- Colonnes (11) :
  - `Type_import` (Choice)
  - `Date_import` (DateTime)
  - `Utilisateur` (Text)
  - `Statut` (Choice)
  - `Nombre_lignes` (Int)
  - `Nombre_erreurs` (Int)
  - `Rapport_controle` (Text)
  - `Version_script` (Text)
  - `Date_validation` (DateTime)
  - `PTGE` (Ref:PTGE)
  - `Fichier_source` (Ref:Fichiers_sources)

#### Fichiers_sources

- Rôle : Fichiers sources rattachés. Vide.
- Lignes : 0
- Droits : TERRITORIALE avec validation : lecture si PTGE ∈ PTGE_lecture ; création/modification/suppression si PTGE ∈ PTGE_ecriture ; une ligne « validé » n'est plus modifiable (nouvelle version via Remplace) ; seul un habilité PTGE_validation pose « validé » ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE
- Colonnes (14) :
  - `Titre` (Text)
  - `Categorie` (Choice)
  - `Organisme_source` (Text)
  - `Annee` (Int)
  - `URL_stockage` (Text)
  - `Fichier` (Attachments)
  - `Format` (Text)
  - `Date_import` (DateTime)
  - `Responsable` (Text)
  - `Statut_validation` (Choice)
  - `Donnees_extraites` (Bool)
  - `Empreinte` (Text)
  - `Commentaire` (Text)
  - `PTGE` (Ref:PTGE)

#### Synchronisations

- Rôle : Journal des synchronisations Grist ↔ application TERRIT'EAU.
- Lignes : 1
- Droits : TERRITORIALE : lecture si PTGE ∈ PTGE_lecture ; écriture si PTGE ∈ PTGE_ecriture ; lignes sans PTGE (valeurs nationales) lisibles par tout compte actif, non modifiables
- Références : PTGE→PTGE
- Colonnes (9) :
  - `Date` (DateTime)
  - `Sens` (Choice)
  - `Type_objet` (Text)
  - `Identifiant_objet` (Text)
  - `Statut` (Choice)
  - `Erreur` (Text)
  - `Nombre_enregistrements` (Int)
  - `Version_donnees` (Text)
  - `PTGE` (Ref:PTGE)

#### Sources

- Rôle : Catalogue des sources de données (organisme, lien, période, échelle, conditions d'accès).
- Lignes : 47
- Droits : RÉFÉRENTIEL NATIONAL : lecture pour tout compte actif, écriture SGPE/Technique
- Colonnes (11) :
  - `Code_source` (Text)
  - `Nom` (Text)
  - `Organisme` (Text)
  - `Type_donnees` (Text)
  - `Lien` (Text)
  - `Periode_couverte` (Text)
  - `Echelle_geographique` (Text)
  - `Frequence_maj` (Text)
  - `Format` (Text)
  - `Conditions_acces` (Text)
  - `Date_derniere_maj` (Date)

### I. Tables de synthèse automatiques (summary tables Grist)

#### Volumes_summary_Annee_Nature_PTGE_Periode_Usage

- Lignes : 11
- Références : PTGE→PTGE, group→Volumes
- Colonnes (13) :
  - `Usage` (Choice)
  - `Nature` (Choice)
  - `Periode` (Choice)
  - `Annee` (Int)
  - `PTGE` (Ref:PTGE)
  - `group` (RefList:Volumes) — *formule* : `table.getSummarySourceGroup(rec)`
  - `count` (Int) — *formule* : `len($group)`
  - `Volume_m3` (Numeric) — *formule* : `SUM($group.Volume_m3)`
  - `Annee_reference` (Int) — *formule* : `SUM($group.Annee_reference)`
  - `Version` (Int) — *formule* : `SUM($group.Version)`
  - `Volume_Mm3` (Numeric) — *formule* : `SUM($group.Volume_Mm3)`
  - `Volume_en_vigueur_Mm3` (Numeric) — Volume en vigueur (Mm³) — *formule* : `round(SUM(r.Volume_m3 or 0 for r in $group if r.Statut_validation not in ("obsolète", "rejeté")) / 1e6, 3)`
  - `Statuts` (Text) — Statuts de validation — *formule* : `", ".join(sorted(set(r.Statut_validation or "?" for r in $group if r.Statut_validation not in ("obsolète", "rejeté"))))`

#### PTGE_summary_Bassin

- Lignes : table de synthèse (calculée)
- Références : group→PTGE
- Colonnes (10) :
  - `Bassin` (Choice)
  - `group` (RefList:PTGE) — *formule* : `table.getSummarySourceGroup(rec)`
  - `count` (Int) — *formule* : `len($group)`
  - `Surface_km2` (Numeric) — *formule* : `SUM($group.Surface_km2)`
  - `Nb_communes` (Int) — *formule* : `SUM($group.Nb_communes)`
  - `Nb_livrables` (Int) — *formule* : `SUM($group.Nb_livrables)`
  - `Renseignement_pct` (Numeric) — *formule* : `SUM($group.Renseignement_pct)`
  - `En_mise_en_oeuvre` (Int) — En mise en œuvre — *formule* : `len([r for r in $group if r.Etat == "mise en œuvre"])`
  - `Calculables` (Int) — Calculables TERRITEAU — *formule* : `len([r for r in $group if r.Calculable_TERRITEAU])`
  - `Renseignement_moyen` (Numeric) — Renseignement moyen (%) — *formule* : `round(AVERAGE(r.Renseignement_pct or 0 for r in $group), 0)`

#### PTGE_summary_Etat

- Lignes : table de synthèse (calculée)
- Références : group→PTGE
- Colonnes (7) :
  - `Etat` (Choice)
  - `group` (RefList:PTGE) — *formule* : `table.getSummarySourceGroup(rec)`
  - `count` (Int) — *formule* : `len($group)`
  - `Surface_km2` (Numeric) — *formule* : `SUM($group.Surface_km2)`
  - `Nb_communes` (Int) — *formule* : `SUM($group.Nb_communes)`
  - `Nb_livrables` (Int) — *formule* : `SUM($group.Nb_livrables)`
  - `Renseignement_pct` (Numeric) — *formule* : `SUM($group.Renseignement_pct)`

#### Livrables_summary_Type

- Lignes : table de synthèse (calculée)
- Références : group→Livrables
- Colonnes (3) :
  - `Type` (Choice)
  - `group` (RefList:Livrables) — *formule* : `table.getSummarySourceGroup(rec)`
  - `count` (Int) — *formule* : `len($group)`

## 6. Listes de choix (valeurs contrôlées principales)

- `Statut_validation` (tables de données) : proposé, en cours, validé, contesté, à vérifier, obsolète, rejeté. Exception `Scenarios` : exploratoire, proposé, vérifié, validé, abandonné.
- `Statut_donnee` : observée, locale, régionale, nationale, estimation, manquante.
- `PTGE.Bassin` (et `Utilisateurs.Bassins`, `Fil_infeau.Bassin`, `OUGC.Bassin`, `Grilles_aides.Bassin`) : Adour-Garonne, Loire-Bretagne, Rhin-Meuse, Rhône-Méditerranée, Corse, Seine-Normandie, Artois-Picardie, Outre-mer.
- `PTGE.Etat` : non démarré, émergence, état des lieux et diagnostic, élaboration, validé, mise en œuvre, révision, achevé, abandonné. `PTGE.Etape` : 1–4. `PTGE.Qualite_dates` : dates lisibles / partielles / absentes. `PTGE.Statut_synchronisation` : ok, erreur, jamais.
- `Livrables.Type` : site du PTGE, état des lieux, diagnostic, analyse économique et financière, scénarios, programme d'actions, compte rendu, arrêté ou validation, charte de gouvernance, document du PTGE, autre. `Livrables.Statut` : prévu, à trier, déposé, validé.
- `Volumes.Nature` : prélevable, autorisé, alloué, prélevé, apporté, consommé, restitué, substitué. `Volumes.Usage` : irrigation, eau potable, industrie, énergie, autre. `Volumes.Periode` : étiage, hors étiage, annuel, mensuel. `Volumes.Origine_ressource` : eau superficielle, nappe d'accompagnement, nappe profonde, retenue, REUT, autre. *(Pas de valeur « évaporé ».)*
- `Bilans_hydrologiques.Indicateur` : déficit quinquennal/moyen/décennal (m³), années de défaillance sur 10, volume de soutien d'étiage (m³), jours sous DOE ; `Situation` : historique, sans PTGE, avec PTGE, effet du PTGE, autre ; `Climat` : observé, actuel, changement climatique.
- `Observations_hydrologiques.Indicateur` : jours sous DOE, jours sous DCR, déficit (m³), VCN10, QMNA5, débit moyen.
- `Programme_actions.Nature` (= `Catalogue_actions.Nature` = `Grilles_aides.Nature_action`) : économie d'eau, mobilisation de stock existant, nouveau stockage, substitution, solution fondée sur la nature, restauration des milieux, connaissance et suivi, gouvernance et animation, autre. `Usage` : irrigation, eau potable, industrie, hydroélectricité, milieux, tous usages. `Avancement` : prévu, engagé, réalisé, abandonné, piste à instruire. `Etat_financement` (calculé, coloré) : financé, partiellement financé, en attente de décision, sans financement mobilisable, état à renseigner, aucun financeur identifié.
- `Financements.Financeur` (= `Financeurs_PTGE.Categorie`) : Agence de l'eau, Région, Département, État, FEADER, autre fonds européen, intercommunalité, maître d'ouvrage, usagers, autre. `Nature_taux` : taux maximum potentiel, taux retenu, montant acquis. `Etat` : à rechercher, demandé, acquis, refusé.
- `Suivi_indicateurs.Nature_valeur` : prévision, mesurée, estimée ; `Contexte_annee` : humide, normale, sèche, très sèche, non qualifiée. `Indicateurs.Niveau` : réalisation, résultats, impacts, résultat de scénario ; `Nature` : observé, simulé, calculé ; `Niveau_confidentialite` : public, restreint, confidentiel.
- `Scenarios.Origine` : ANALYSE, séance AGORA, import ; `Modeles_methodes` : bilan TERRIT'EAU, MAELIA, OPTIRRIG, étude HMUC, étude volumes prélevables, modèle hydrogéologique, analyse coûts-bénéfices, analyse multicritère, autre.
- `Abaques_OPTIRRIG.Annee_type` : médiane, sèche 1/5, sèche 1/10, humide ; `Strategie` : pluviale, résilience, optimisée, confort. `Resultats.Annee_type` : moyenne, médiane, sèche 1/5, sèche 1/10.
- `Acteurs_locaux.College` : État et établissements publics, collectivités et syndicats, profession agricole, autres usagers, associations, financeurs, bureaux d'études et experts. `Roles` : structure porteuse, animation, comité de pilotage, CLE, maître d'ouvrage, financeur, service instructeur, OUGC, gestionnaire d'ouvrage, appui technique, bureau d'études.
- `Fil_infeau.Type` : actualité, question au réseau, retour d'expérience, événement ou webinaire, appel à projets, document ou outil, réglementation. `Themes` : données, concertation, économie, financement, agronomie, stockage et substitution, REUT, suivi, réglementation, climat. `Diffusion` : mon PTGE, mon bassin, tout le réseau, services de l'État uniquement.
- `Propositions.Statut` : proposition, engagement, réalisé, abandonné. `Contestations.Statut` : ouverte, close, rejetée. `Etapes.Statut` : à venir, en cours, validé. `Chantiers.Statut` : à faire, en cours, fait, abandonné.
- `Utilisateurs.Role_global` : SGPE, Technique, national (lecture), administration, autre. `Droits_PTGE.Role` : animateur, bureau d'études, lecteur, administration ; `Statut` : actif, révoqué.
- Administration : `Journal.Origine` (Grist, ANALYSE, AGORA, import, synchronisation) ; `Imports.Type_import` (RICA, volumes, hypothèses, leviers, recensement, autre), `Imports.Statut` (aperçu, validé, intégré, rejeté) ; `Synchronisations.Sens` (Grist vers TERRITEAU / TERRITEAU vers Grist), `Statut` (ok, erreur, conflit, reprise) ; `Soumissions.Statut` (à vérifier, intégrée, rejetée).

## 7. Alertes (table Parametres_alertes, 8 lignes, toutes actives, seuils « à valider »)

| Code | Portée | Libellé | Seuil | Donnée déclenchante | Limite affichée |
|---|---|---|---|---|---|
| FIN | PTGE | Actions sans financement mobilisable | 1 action | Programme_actions.Alerte_financement (depuis Financements.Etat) | une action autofinancée sans ligne de financement apparaît |
| ENG | PTGE | Engagements arrivés à échéance | 1 | Propositions (engagement, échéance passée) | un engagement réalisé non mis à jour apparaît |
| VERIF | PTGE | Données à vérifier | 1 valeur | Statut_validation « à vérifier » dans 7 tables | les imports sont « à vérifier » par défaut |
| CONTEST | PTGE | Contestations ouvertes | 1 | Contestations ouvertes | ne mesure pas la gravité |
| REVISION | national | Révision prévue non engagée | année | PTGE.Annee_revision_prevue ≤ année en cours et Etat ≠ révision | renseignée seulement si un document la mentionne |
| DUREE | national | Démarche longue sans programme adopté | 4 ans depuis l'émergence | PTGE.Annee_emergence + Etat | dates Gest'eau en texte libre ; « longue ≠ en échec » ; aucune durée de référence dans l'instruction 2019 |
| PARTFIN | national | Part du coût programmé sans financement | 30 % | Tableau_bord_PTGE.Part_cout_sans_financement | seulement actions chiffrées |
| MAJ | national | Données non actualisées | 365 jours | Tableau_bord_PTGE.Derniere_mise_a_jour | « une donnée ancienne n'est pas fausse » |

Les alertes sont calculées dans `Tableau_bord_PTGE.Alertes` (texte multi-lignes) et `Nb_alertes`.

## 8. État de remplissage (27/12/2026)

- **139 PTGE** recensés (import Gest'eau) : Rhône-Méditerranée 87 (dont 60 en mise en œuvre), Loire-Bretagne 16, Corse 14 (13 non démarrés), Adour-Garonne 13, Seine-Normandie 6, Artois-Picardie 1, Rhin-Meuse 1, Outre-mer 1. 392 livrables (liens Gest'eau).
- **Données détaillées concentrées sur 2 PTGE**, toutes « à vérifier » :
  - *Garonne Amont* (id 11, Adour-Garonne) : 32 actions, 54 lignes de financement, 67 acteurs, 11 volumes, 8 séances, 4 financeurs, 6 exploitations types (27 lignes d'assolement), 7 bilans hydrologiques, étapes, décisions, enjeux, suivi. Sources : PDF du PTGE lus le 23/12.
  - *Chéran* (id 118, Rhône-Méditerranée) : 30 actions (fiches action), 1 volume.
  - Autres PTGE Adour-Garonne (ids 1–13) : 2–3 acteurs et 2–3 financeurs génériques chacun (structure porteuse, agence de l'eau, DDT...) ; *Douze* 2 séances ; *Doux* (RM) 3 séances.
- Référentiels nationaux remplis : Sources 47, Indicateurs 26, Hypotheses_ref 23, Leviers 10, Catalogue_actions 24, Referentiel_irrigation 212, Parametres_alertes 8.
- **Tables vides** : Chantiers, Communes, Commune_Sous_bassin, Masses_eau, Masse_eau_Sous_bassin, OUGC, AUP, PTGE_OUGC, Observations_hydrologiques, RICA, Cultures_ref, Abaques_OPTIRRIG, Economie_types, Infrastructures, Leviers_valeurs, Parametres_scenario, Resultats, Seance_scenarios, Contestations, Propositions, Fichiers_sources, Imports, Soumissions, Grilles_aides.
- Fil_infeau : 4 messages (dont 1 message de test). Suivi_indicateurs : 2 lignes. Scenarios : 4 ; Journal : 5 ; Synchronisations : 1.

## 9. Points faibles et questions ouvertes connus (à examiner, pas à corriger sans validation)

1. **Code de référence désynchronisé** : `referentiel_grist/schema.py`, `acces.py` et `docs/grist_dictionnaire.md` ne contiennent pas les 5 tables ni les pages du 23/12. Toute reconstruction depuis `construire.py` risquerait d'écraser la refonte.
2. **Vues en double assumées** (conservées par consigne « ne rien supprimer ») : « Fil d'inf'eau – toutes les fiches (ancienne vue) » à côté du nouveau widget de lecture ; « Vue nationale – ancienne synthèse » à côté de la nouvelle ; « Financeurs (toutes les lignes) » à côté de l'Annuaire ; `PTGE` affiché dans de nombreuses pages comme sélecteur. À décider : masquer, regrouper ou supprimer après validation.
3. **Recouvrements fonctionnels** : `Etapes` / `Chantiers` / `Livrables` / `PTGE.Etape` / `PTGE.Etat` décrivent tous l'avancement ; `Programme_actions` vs `Propositions` (engagements) ; `Financeurs_PTGE` vs `Acteurs_locaux` (collège financeurs) vs `Financements.Financeur`.
4. **Tableau_bord_PTGE** : une ligne doit être créée manuellement (ou par script) pour chaque nouveau PTGE ; contrôle visuel en page Administration.
5. **PTGE.Animateur** peut contenir un nom de personne (antérieur à la refonte ; colonne protégée en lecture aux seuls rattachés) — contradiction possible avec la consigne « pas de noms de personnes ».
6. **Volumes** : la nomenclature distingue prélevé / consommé / restitué mais pas l'évaporation ; pas de dimension mensuelle détaillée (Periode = « mensuel » sans colonne mois) ; pas de lien direct vers BNPE.
7. **Indicateurs et suivi** : catalogue de 26 indicateurs, mais très peu de valeurs (2) et aucun lien automatique avec Bilans_hydrologiques ou Observations_hydrologiques.
8. **Liens avec TERRIT'EAU** : tables Leviers_valeurs / Parametres_scenario / Resultats vides ; synchronisation (`sync.py`) non testée depuis la refonte ; 1 seule ligne dans Synchronisations.
9. **Droits** : tests « Voir en tant que » non faits ; le rôle « national (lecture) » lit les tables via `PTGE_lecture` — vérifier qu'il couvre bien tous les PTGE ; les widgets personnalisés doivent rester en accès « lecture de la table ».
10. **Alertes** : tous les seuils sont « à valider » (aucune référence officielle pour DUREE, PARTFIN, MAJ).
11. **Qualité des données importées** : dates Gest'eau en texte libre ; homonymies et rattachements à vérifier (ex. une synthèse « Midour » relevant en réalité de l'Adour amont) ; Atlas Garonne Amont (PDF image) non lu.
12. **Dépendance Gest'eau** : le recensement est une copie ; pas de mécanisme de mise à jour automatique documenté.

## 10. Grille d'examen proposée à l'IA (à adapter aux objectifs donnés)

Pour chaque objectif fourni par la propriétaire :
1. Identifier les tables, colonnes, pages et règles d'accès concernées (sections 3 à 5).
2. Dire ce qui existe déjà et couvre l'objectif (éviter les doublons), ce qui est partiellement couvert, ce qui manque.
3. Pour chaque modification proposée : objet visé, type (ajout / modification / masquage / suppression), dépendances (formules qui le lisent, widgets, ACL, code `referentiel_grist`, application TERRIT'EAU), risque, et besoin de validation explicite.
4. Distinguer ce qui relève de la structure Grist, de l'ergonomie (pages, widgets), de la sécurité (ACL) et des données (remplissage, sources).
5. Ne proposer aucune donnée sans source ; marquer « à vérifier » tout préremplissage.
6. Signaler toute contradiction entre un objectif et les consignes de la section 1.

*Méthode de production de ce document : requêtes en lecture seule sur l'API Grist (métadonnées `_grist_Tables`, `_grist_Tables_column`, `_grist_Views_section`, comptages, règles d'accès) le 27/12/2026. Aucune modification du Grist. Les formules sont tronquées ; pour une analyse fine d'une formule, lire la colonne dans Grist.*
