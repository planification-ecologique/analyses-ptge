# Audit ergonomique du Grist « TERRITEAU – PTGE » et propositions (29/12/2026)

Audit réalisé **sans aucune modification du Grist** (lecture seule par l'API : pages, widgets, tables, règles d'accès).
Document de travail : chaque proposition est à valider avant mise en œuvre ; aucune table, colonne, donnée ou règle
d'accès n'est supprimée dans ce qui suit.

## 0. Ce qui a été relevé

| Élément | État relevé le 29/12/2026 |
|---|---|
| Tables | 66 tables de données (+ tables de synthèse Grist), 6 créées le 29/12 pour l'Agora pas à pas |
| Pages | 28 pages, dont 6 formulaires « + Ajouter… » et 3 archives ; rubriques numérotées 1 à 5 (renommage du 28/12) |
| Widgets personnalisés | 5 (Accueil 248, Synthèse nationale 253, Fiche nationale 255, Tableau de bord du programme 274, Comparaison des scénarios 275) |
| Règles d'accès | 542 règles ; attribut `user.Moi` (table `Utilisateurs`), listes `PTGE_lecture` / `PTGE_ecriture` / `PTGE_validation` calculées depuis `Droits_PTGE` |
| Rôle « national (lecture) » | lit **tous** les PTGE (formule de `Utilisateurs.PTGE_lecture`), n'écrit rien |
| Comptes | 8 lignes dans `Utilisateurs` (1 SGPE, 1 administration, 2 national (lecture), 4 « autre » dont 1 inactif) |

### Constats principaux (par ordre d'importance)

1. **11 tables n'ont aucune page** : `Objectifs_PTGE`, `Trajectoires`, `Indicateurs_AMC`, `Effets_AMC`, `Ponderations_AMC`
   (créées le 29/12), `Seance_scenarios`, `Observations_hydrologiques`, `Abaques_OPTIRRIG`, `Etat_application`,
   `Commune_Sous_bassin`, `Masse_eau_Sous_bassin`. Pour l'animateur, objectifs, prospective et analyse multicritère
   n'existent pas dans Grist (seulement dans l'application).
2. **La page 77 « New page »** contient le formulaire du questionnaire prospectif (widget 294, table `Reponses_prospective`) :
   à renommer et à ranger ; les réponses reçues n'ont pas de page de lecture.
3. **Chaque page territoriale commence par une grille `PTGE`** qu'il faut cliquer pour filtrer le reste (pages 49, 50, 51, 52,
   53, 54, 55…). Or la table `PTGE` est lisible par tout compte actif (annuaire national) : l'animatrice de la Loire voit
   **139 lignes** et doit retrouver la sienne sur chaque page. C'est la principale source de manipulations inutiles.
4. **Les pages sont des empilements de grilles brutes** : noms de colonnes techniques (`Statut_donnee`, `Source_detail`,
   `Remplace`, `Definition_complete`…), références affichées comme identifiants, pas de fiche de saisie guidée hors des
   6 formulaires publics.
5. **Pas de file « à vérifier » par PTGE** : les lignes préremplies sont toutes « à vérifier », mais rien ne les rassemble
   pour que l'animateur les relise et les valide en séance.
6. **Concertation éclatée** : séances, enjeux, propositions, décisions sont sur une page, mais sans lien avec les scénarios
   présentés (`Seance_scenarios` sans page), les objectifs, les trajectoires ni les réponses des acteurs.
7. **Vue nationale partielle** : synthèse et fiches existent, mais pas de comparaison des programmes (coûts, financements,
   reste à financer) ni de tableau de qualité des données par PTGE ; pas de vue d'export préparée.
8. **Données personnelles et secrets dans `Utilisateurs`** : colonnes `Nom`, `Email`, `Nouveau_mot_de_passe` (texte en clair).
   Les règles réservent la table à chacun pour sa ligne et au SGPE : à vérifier par « Voir en tant que » avant d'ouvrir le
   document à des personnes extérieures (point bloquant, voir § 5).
9. **Lettres et numéros** pour repérer les rubriques (blocs A à I du schéma, pages 1 à 5) : peu parlants ; des icônes
   aideraient (§ 4.3).

## 1. Parcours A : chargé de mission en service déconcentré (animateur du PTGE)

Hypothèse : un seul PTGE (Loire), droits lire / modifier sur ce PTGE. « Étapes » = pages ouvertes + clics + saisies
avec la navigation actuelle ; estimation par inspection des pages, à confirmer par le test utilisateur.

| # | Tâche | Où aujourd'hui (pages, tables) | Étapes | Ce qui est compris | Difficultés, manques | Propositions |
|---|---|---|---|---|---|---|
| A1 | Ouvrir son PTGE, comprendre l'avancement | 1. Accueil (71) : `Tableau_bord_PTGE` + widget 248 | 2 | Cartes avancement, alertes, « À faire maintenant » | Grille « Mes PTGE » au-dessus du tableau de bord ; pas de dernières modifications ni de données « à vérifier » comptées | Accueil en une seule fiche (widget 248 en pleine page, sélection automatique si un seul PTGE) ; ajouter : lignes à vérifier, dernières modifications (`Journal`), prochaine séance (`Seances`) |
| A2 | Consulter / compléter le diagnostic | 2. Mon PTGE (49) puis Territoire (50), Volumes (51), Bilans (63) | 6 à 10 | Sous-pages nommées clairement | Re-sélection du PTGE sur chaque page parmi 139 lignes ; `Volumes` mêle prélevé, prélevable, consommé : risque de confusion | Sélecteur unique « Mon PTGE » (§ 4.1) ; vue `Volumes` filtrée par nature avec un titre explicite « Prélevé (BNPE) – n'est pas un volume prélevable » ; renvoi vers le Diagnostic de l'application |
| A3 | Données agricoles, types, filières | Économie agricole (52) : 6 grilles liées | 4 à 6 | Liens type → assolement → économie | 6 grilles sur un écran ; statut « non utilisée » non expliqué ; colonnes ajoutées le 29/12 (surfaces, volume, valeur) à placer | Fiche « Exploitation type » (carte) avec assolement et économie dessous ; filtre « en vigueur » masquant obsolète / non utilisée ; filières en fiches |
| A4 | Hypothèses locales | Hypothèses et leviers locaux (53) | 3 à 5 | Valeur, source, statut visibles | `Hypotheses` et `Leviers_valeurs` côte à côte sans regroupement par thème ; on ne voit pas la valeur nationale de référence à côté | Colonne formule `Valeur_nationale` (lookup `Hypotheses_ref` par `Cle`, lecture seule) ; regroupement par thème ; formulaire « Proposer une hypothèse » |
| A5 | Prospective, scénario sans projet | Rien dans Grist (tables sans page) ; application, étapes 3 et 4 | – | – | Objectifs, trajectoires, réponses invisibles | Nouvelle page « Prospective et objectifs » (§ 3) réutilisant les tables du 29/12 |
| A6 | Construire plusieurs scénarios | 3. Scénarios et résultats (54) | 5 à 8 | Scénario → leviers → paramètres → résultats | Saisie directe dans `Scenario_leviers` / `Parametres_scenario` = connaître les codes de leviers et des paramètres ; `Definition_complete` (JSON) visible | Construction dans l'application (déjà guidée) ; dans Grist, consultation : fiche scénario (trajectoire, hypothèses particulières, composition) ; masquer `Definition_complete`, `Version_reference` |
| A7 | Modifier les hypothèses, comparer des variantes | Application (étape 5, variantes) ; Grist : `Resultats` | – | Widget 275 compare les derniers calculs | Les variantes de l'application ne sont pas enregistrées dans Grist (choix : brouillon de travail) | Conserver ce choix ; permettre d'enregistrer une variante retenue comme scénario (application) |
| A8 | Résultats des simulations | 54 : `Resultats` + widget 275 | 2 | Comparaison lisible | Résultats sous forme de lignes indicateur / valeur | Garder 275 ; ajouter un filtre « en vigueur » par défaut (colonne `En_vigueur` existe) |
| A9 | Analyse économique et financière | Application uniquement | – | – | Rien dans Grist hors `Resultats` | Pas de duplication : renvoi « Ouvrir l'analyse dans TERRITEAU » ; `Resultats` porte les indicateurs clés |
| A10 | Analyse multicritère | Application ; tables `Indicateurs_AMC`, `Effets_AMC`, `Ponderations_AMC` sans page | – | – | Invisible dans Grist | Sous-page « Analyse multicritère » : indicateurs du PTGE (fiches), notes (grille action × indicateur en lecture), pondérations par groupe |
| A11 | Préparer une séance, enregistrer les arbitrages | Séances, décisions et engagements (55) | 4 à 6 | Séance, propositions, décisions visibles | Pas d'ordre du jour, pas de lien séance ↔ scénarios présentés ; arbitrages = texte libre dans `Decisions` | Fiche séance avec scénarios présentés (`Seance_scenarios`), propositions et décisions liées ; formulaire « Enregistrer une décision » (instance, date, scénario concerné, justificatif) |
| A12 | Construire et suivre le programme | 4. Programme d'actions et suivi (64) | 3 à 5 | Tableau de bord 274, financement lié | 42 colonnes dans `Programme_actions` ; suivi des indicateurs non lié à l'action | Vue « Actions » réduite (intitulé, maître d'ouvrage, coût, financé, échéance, avancement) + fiche action complète au clic ; `Suivi_indicateurs` lié à l'action sélectionnée |

**Manipulations qui exigent de connaître Grist** (à remplacer par un formulaire ou une vue guidée) :
choisir sa ligne dans la grille `PTGE` sur chaque page ; saisir une référence (`Levier`, `Scenario`, `Types_exploitation`) par
son code ; créer une nouvelle version d'une ligne validée (`Remplace`, `Version`) ; passer une ligne en « obsolète » au lieu
de la supprimer ; retrouver les lignes « à vérifier ».

## 2. Parcours B : chargé de mission en administration centrale (DGPE / SGPE)

| # | Tâche | Où aujourd'hui | Étapes | Difficultés, manques | Propositions |
|---|---|---|---|---|---|
| B1 | Retrouver les PTGE suivis | Recensement national (48), Vue nationale – fiches (75) | 2 | Deux listes de PTGE (`PTGE`, `Tableau_bord_PTGE`) | Une seule liste nationale (75) avec filtres enregistrés : bassin, région, état, « suivi par moi » |
| B2 | Comparer l'avancement | Pilotage national (74) : widget 253 | 1 | Agrégats par bassin et état ; pas de comparaison d'étapes PTGE par PTGE | Ajouter une frise des étapes (`Etapes`) par PTGE (diagnostic, scénarios, programme, signature) |
| B3 | Données territoriales consolidées | Aucune vue nationale des volumes, types, hypothèses | 5+ | Il faut parcourir les pages territoriales | Vues nationales en lecture : volumes par nature et PTGE, hypothèses locales vs nationales (écarts), types par PTGE |
| B4 | Diagnostics et analyses réalisés | `Livrables` (75) | 2 | Type de livrable connu, pas le contenu (analyse économique faite ? HMUC ?) | Colonne formule « Analyses disponibles » par PTGE (présence de livrables par type, de résultats enregistrés) |
| B5 | Comparer programmes et coûts | 75 : `Programme_actions` du PTGE sélectionné | 3 par PTGE | Pas de vue multi-PTGE | Tableau de synthèse `Programme_actions` groupé par PTGE et type d'action (coût total, nombre d'actions) |
| B6 | Financements, besoins | `Financements`, `Financeurs_PTGE` (archive 70) | 4+ | Pas de « reste à financer » consolidé | Synthèse par PTGE et financeur : montant acquis, sollicité, reste à financer (formule sur `Programme_actions` et `Financements`) |
| B7 | Données manquantes ou peu fiables | Paramètres d'alertes, `Soumissions` (Administration) | 4+ | Pas de tableau « qualité des données » | Page « Contrôle qualité » : par PTGE, nombre de lignes à vérifier, données manquantes clés, dernière mise à jour |
| B8 | Arbitrages et résultats | `Decisions`, `Resultats` par PTGE | 3 par PTGE | Pas de vue nationale | Vue nationale `Decisions` (instance, date, scénario retenu) et derniers résultats en vigueur |
| B9 | Exporter | Téléchargement de table par table | variable | Pas d'exports préparés | Vues « Export – … » à colonnes stables (une par besoin national) ; export CSV / Excel natif |
| B10 | Référentiels et droits | Administration (57) et Références (76) | 3 à 6 | Tables brutes, droits en deux tables | Page Administration organisée : comptes (fiche), droits du compte, soumissions, journal ; référentiels nationaux groupés par usage |

**Navigation propre à ce profil** : un espace « Pilotage national » distinct (§ 3.2) ; les pages territoriales restent
accessibles en lecture (via le sélecteur de PTGE) mais ne sont pas son point d'entrée.

## 3. Organisation des pages proposée

Principe : **réutiliser les pages existantes** (identifiants conservés, renommage et réorganisation des widgets) et ajouter
seulement les pages manquantes. Grist n'a pas de page par profil : chacun voit toutes les pages, et les règles d'accès
vident celles qui ne le concernent pas. Les espaces sont donc séparés par leur nom et leur icône.

### 3.1 Espace territorial (animateur)

| Rubrique proposée | Page existante réutilisée | Changement |
|---|---|---|
| 🏠 Accueil – Mon PTGE | 71 | Widget 248 agrandi ; ajouts § A1 |
| 🗺️ Diagnostic territorial | 49 (+ 50, 51, 63, 52) | 49 devient la fiche du PTGE ; sous-pages Territoire, Ressource et volumes, Bilans hydrologiques, Agriculture (types, filières, infrastructures) |
| 🎯 Prospective et objectifs | **nouvelle** (tables existantes) | Enjeux (déplacés de 55), Objectifs, Réponses au questionnaire, Trajectoires, formulaire (page 77 renommée) |
| 🧩 Construction des scénarios | 53 + 54 | Hypothèses et leviers locaux, scénarios (fiche), composition (`Scenario_leviers`), catalogue des actions (lien) |
| 📈 Analyses et comparaison | 54 (widget 275) + **sous-page AMC** | Résultats en vigueur, comparaison, analyse multicritère ; renvoi vers l'application pour l'économie |
| 🤝 Concertation | 55 | Fiche séance, scénarios présentés, propositions, décisions, contestations |
| ✅ Programme d'actions et suivi | 64 | Vue réduite + fiche action, financement, suivi lié à l'action |
| ➕ Saisir | 58 à 62, 68, 77 | Formulaires regroupés, libellés en verbes |
| 📚 Références nationales | 76 | Inchangé, icône |

### 3.2 Espace national (DGPE / SGPE)

| Rubrique | Page existante | Changement |
|---|---|---|
| 🇫🇷 Recensement national | 48 | Inchangé (source Gest'eau) |
| 📊 Tableau de bord national | 74 | Ajout frise des étapes |
| ⚖️ Comparaison entre PTGE | 75 | Filtres enregistrés ; programmes et livrables du PTGE choisi |
| 🔬 Diagnostics et analyses | **nouvelle** (synthèses) | Livrables par type et PTGE, résultats en vigueur, décisions |
| 💶 Programmes et financements | **nouvelle** (synthèses) | Coûts, financements acquis / sollicités, reste à financer |
| 📚 Référentiels nationaux | 76, 66, 67, 69 | Regroupées sous une rubrique |
| 🛡️ Administration et qualité | 57 | Comptes, droits, soumissions, journal, contrôle qualité |
| 🗄️ Archives | 56, 70, 72 | Inchangées, en fin de liste |

## 4. Détail des pages (contenu, fonctions, tables, ergonomie)

### 4.1 Sélecteur « Mon PTGE » (toutes les pages territoriales)

- **Constat** : la grille `PTGE` affiche les 139 PTGE (lecture nationale).
- **Proposition** : remplacer, en tête de chaque page territoriale, la grille `PTGE` par une grille `Tableau_bord_PTGE`
  (lisible seulement pour les PTGE rattachés) **réduite à une ligne** (nom, bassin, état), qui pilote les autres widgets par
  sa colonne de référence au PTGE. Pour l'animatrice : une seule ligne, déjà sélectionnée. Pour le national : 139 lignes,
  filtrables.
- **À vérifier avant** : que la liaison Grist « sélectionné par » accepte `Tableau_bord_PTGE.PTGE → table.PTGE` sur chaque
  page (sinon, garder `PTGE` avec un filtre enregistré par compte, moins robuste).
- **Aucune règle d'accès modifiée.**

### 4.2 Pages territoriales

**🏠 Accueil – Mon PTGE (71)**
- A. Contenu : avancement par étape INRAE (7 étapes), chiffres clés (surface, nb de types, scénarios, coût du programme,
  financé), alertes, « À faire maintenant », lignes à vérifier par table, 5 dernières modifications, prochaine séance.
- B. Fonctions : boutons vers les formulaires ; lien « Ouvrir dans TERRITEAU » ; sélection automatique du PTGE.
- C. Tables : `Tableau_bord_PTGE` (colonnes formules à ajouter : `Nb_a_verifier`, `Derniere_modif`, `Prochaine_seance`,
  calculées par lookup sur les tables territoriales et `Journal`, `Seances`), widget 248 (code à étendre).
- D. Ergonomie : une seule colonne de cartes ; masquer la grille de sélection quand il n'y a qu'un PTGE.

**🗺️ Diagnostic territorial (49 + sous-pages)**
- A. Fiche du PTGE (champs regroupés : identité, périmètre, gouvernance, dates) ; sous-bassins, communes, masses d'eau ;
  volumes par nature (prélevé, prélevable, consommé, restitué) en **vues séparées** ; bilans au point nodal ; types,
  assolements, économie, filières, infrastructures.
- B. Formulaires existants (volume, donnée agricole, référence économique, infrastructure, masse d'eau) ; filtre « en
  vigueur » ; fiche type au clic.
- C. `PTGE`, `Sous_bassins`, `Communes`, `Masses_eau`, `Points_nodaux`, `Volumes` (+ synthèse), `Bilans_hydrologiques`,
  `Types_exploitation`, `Assolements`, `Economie_types`, `Filieres`, `Infrastructures`. Tables de liaison
  (`Commune_Sous_bassin`, `Masse_eau_Sous_bassin`) : pas de page (techniques), à documenter.
- D. Colonnes visibles limitées à 6–8 par grille ; source et statut à droite ; colonnes techniques masquées (`Remplace`,
  `Version`, `Empreinte`…), accessibles dans la fiche.

**🎯 Prospective et objectifs (nouvelle page, tables existantes)**
- A. Enjeux retenus et priorités ; objectifs (indicateur, valeur initiale, cible, échéance) ; réponses au questionnaire
  rangées par question ; trajectoires (fiches).
- B. Formulaire prospectif (page 77 renommée « ➕ Questionnaire prospectif ») ; ajout d'objectif et de trajectoire.
- C. `Enjeux`, `Objectifs_PTGE`, `Reponses_prospective`, `Trajectoires` (+ `Trajectoire_parent`).
- D. Réponses en fiches (une par organisme) ; pas de nom de personne (consigne rappelée dans la description du widget).

**🧩 Construction des scénarios (53 + 54)**
- A. Hypothèses locales avec valeur nationale en regard ; scénarios (fiche : trajectoire, hypothèses particulières,
  statut) ; composition (action, adoption, aide, début, fin, conditions, dépendances).
- B. Construction dans l'application ; dans Grist : consultation, statut, commentaire.
- C. `Hypotheses`, `Hypotheses_ref`, `Leviers_valeurs`, `Leviers`, `Scenarios`, `Scenario_leviers`, `Parametres_scenario`.
  Formule proposée : `Hypotheses.Valeur_nationale` (lookup sur `Hypotheses_ref.Cle`, lecture seule).
- D. Masquer `Definition_complete`, `Parametres_complementaires` (JSON) en consultation.

**📈 Analyses et comparaison (54 + sous-page AMC)**
- A. Résultats en vigueur par scénario (widget 275) ; analyse multicritère : indicateurs, notes, pondérations.
- B. Filtre « en vigueur » ; lien vers l'analyse économique de l'application.
- C. `Resultats` (`En_vigueur`), `Indicateurs_AMC`, `Effets_AMC`, `Ponderations_AMC`.
- D. Les « prélèvements évités » ne sont jamais additionnés entre usages ni avec les autres effets (règle D5, rappelée en
  description de widget).

**🤝 Concertation (55)**
- A. Séances (fiche), scénarios présentés, propositions, décisions, contestations.
- B. Formulaire « Enregistrer une décision » ; tri par date.
- C. `Seances`, `Seance_scenarios` (enfin affichée), `Propositions`, `Decisions`, `Contestations`.
- D. Les enjeux partent vers « Prospective et objectifs » (une seule place).

**✅ Programme d'actions et suivi (64)**
- A. Avancement, coût, financé, reste à financer, échéances dépassées (widget 274) ; liste réduite ; fiche action.
- B. Formulaire « Ajouter une action » (à créer sur `Programme_actions`, 10 champs) ; financement lié ; indicateurs liés.
- C. `Programme_actions`, `Financements`, `Financeurs_PTGE`, `Suivi_indicateurs` (liaison à l'action à vérifier :
  colonne de référence existante ou à ajouter).
- D. 8 colonnes en liste, 42 dans la fiche.

### 4.3 Icônes

Grist accepte les émojis dans les noms de pages et de widgets. Proposition : une icône par rubrique (tableaux ci-dessus)
à la place des numéros 1 à 5 et des lettres de blocs ; mêmes icônes dans les titres de widgets et dans l'application
pour la continuité. Les choix de valeurs (statuts) gardent leurs couleurs actuelles.

## 5. Quatre profils de test

| Profil | Partage du document Grist | `Utilisateurs.Role_global` | `Droits_PTGE` | Voit | Modifie |
|---|---|---|---|---|---|
| 1. Propriétaire (SGPE) | Propriétaire | SGPE | – | Tout | Tout |
| 2. Animatrice du PTGE Loire | Éditeur | autre | PTGE Loire (id 35) : animateur, lire oui, modifier oui, valider **à décider** | Son PTGE, annuaire national des PTGE, référentiels | Les lignes de son PTGE ; jamais une ligne validée |
| 3. Chargée eau DGPE | **Lecteur** | national (lecture) | – | Tous les PTGE, référentiels, pages nationales | Rien |
| 4. Chercheurs INRAE | **Lecteur** | national (lecture), ou un rôle « recherche (lecture) » identique, pour les distinguer dans le journal | – | Comme la DGPE | Rien |

- Le partage **Lecteur** garantit côté Grist qu'aucune modification n'est possible, quelles que soient les règles d'accès.
- « Même visibilité que moi » pour l'INRAE : toutes les **données métier** oui, mais **pas** les tables d'administration qui
  contiennent des données personnelles (`Utilisateurs`, `Droits_PTGE`) ni les mots de passe. Les règles actuelles
  donnent déjà ce résultat au rôle national (lecture). **Décision à prendre** si vous voulez davantage.
- Les adresses fournies seront saisies dans `Utilisateurs` au moment de la mise en œuvre (elles ne figurent pas dans ce
  document). Les comptes de test existants seront passés `Actif = faux`, pas supprimés.
- **Préalable bloquant** avant d'envoyer le lien : tester chaque profil avec « Voir en tant que » (lecture de
  `Utilisateurs.Nouveau_mot_de_passe`, de `PTGE.Animateur`, des tables d'administration, des 6 tables du 29/12).

## 6. Mise en œuvre proposée (lots, chacun soumis à validation)

| Lot | Contenu | Risque | Réversible |
|---|---|---|---|
| G1 | Comptes et droits des 4 profils ; tests « Voir en tant que » | Modification des droits (validation explicite requise) | Oui (Actif, Statut) |
| G2 | Renommage des pages avec icônes, page 77 renommée, ordre de la navigation | Faible | Oui |
| G3 | Sélecteur « Mon PTGE » sur les pages territoriales | Liaisons de widgets | Oui |
| G4 | Pages « Prospective et objectifs » et « Analyse multicritère » (tables existantes) | Faible | Oui |
| G5 | Grilles réduites, colonnes techniques masquées, fiches détaillées | Faible (affichage) | Oui |
| G6 | Colonnes formules (`Nb_a_verifier`, `Valeur_nationale`, reste à financer…) et extension des widgets 248 / 274 | Formules nouvelles, aucune formule existante modifiée | Oui |
| G7 | Espace national : synthèses programmes / financements, contrôle qualité, vues d'export | Tables de synthèse Grist | Oui |

Ordre conseillé : G1 et G2 avant l'envoi à l'animatrice de la Loire (droits sûrs, navigation lisible), puis G3 à G5 ;
G6 et G7 après ses retours.

## 7. Limites de cet audit

- Nombre d'étapes estimé en lisant les pages, pas mesuré avec un utilisateur.
- Les liaisons de widgets proposées (§ 4.1) et l'affichage des références dans un formulaire public sont à vérifier sur le
  document.
- Les règles d'accès ont été lues pour les tables de référence et deux tables territoriales ; le test « Voir en tant que »
  de chaque profil reste à faire.

## 8. Mise en œuvre réalisée le 29/12/2026 (lots G1 à G7, validés par la propriétaire)

Aucune table, colonne, donnée, formule existante ni règle d'accès n'a été supprimée. Seuls des widgets « liste des PTGE »
(affichage) ont été retirés, remplacés par le sélecteur « Mon PTGE ».

| Lot | Réalisé |
|---|---|
| G1 Comptes | 2 comptes ajoutés dans `Utilisateurs` (animatrice Loire, rôle « autre », droits animateur lire / modifier / **valider** sur le PTGE Loire en Rhône-Alpes, id 35 ; chargée eau DGPE, « national (lecture) »). Nouveau rôle **« recherche (lecture) »** pour l'INRAE, même lecture que national (formule `PTGE_lecture` étendue) ; comptes INRAE à ajouter quand les adresses seront connues. Anciens comptes de test fictifs (ids 2, 3, 4, 6) passés `Actif = faux` et leurs droits « révoqué » (date de fin 29/12/2026) ; comptes de test SGPE 7 et 8 conservés. Adresses saisies seulement dans Grist. |
| G2 Navigation | 34 pages renommées avec icônes et réordonnées : espace territorial (🏠 🗺️ 💧 🌾 🎯 🧩 📈 ⚖️ 🤝 ✅ 📚), espace national (📊 🔎 🇫🇷 🔬 💶 🧪 🛡️), archives 🗄️ ; page 77 « New page » → « ➕ Questionnaire prospectif (formulaire) ». |
| G3 Sélecteur | Pages 49, 50, 51, 52, 53, 54, 55 : la grille `PTGE` (139 lignes) remplacée par une grille `Tableau_bord_PTGE` (seulement les PTGE lisibles) qui filtre la page par la colonne PTGE. |
| G4 Pages nouvelles | 78 « 🎯 Prospective et objectifs » (Enjeux, Objectifs_PTGE, Reponses_prospective en fiches, Trajectoires + fiche) ; 79 « ⚖️ Analyse multicritère » (Indicateurs_AMC, Effets_AMC filtré hors « obsolète », Ponderations_AMC) ; `Seance_scenarios` affichée sur la page Concertation (scénarios présentés à la séance sélectionnée). |
| G5 Grilles | Programme d'actions réduit à 12 colonnes + fiche complète de l'action ; scénarios réduits à 9 colonnes + fiche de traçabilité ; hypothèses : colonnes techniques masquées, valeur nationale en regard ; résultats filtrés « en vigueur » (filtre épinglé) ; suivi des indicateurs avec l'action liée. |
| G6 Formules | `Tableau_bord_PTGE` : `Reste_a_financer`, `Analyses_disponibles`, `Nb_objectifs`, `Nb_trajectoires`, `Nb_reponses_prospective` ; `Hypotheses.Valeur_nationale`. Widget d'accueil 248 : icônes, carte Prospective, reste à financer, liens vers les nouvelles pages. |
| G7 National | 80 « 💶 Programmes et financements », 81 « 🔬 Diagnostics, analyses et décisions », 82 « 🧪 Contrôle qualité des données » (synthèses par PTGE triées, détail du PTGE sélectionné, export par le menu ⋮ du tableau). |

**Reste à faire à la main** (non faisable par l'API) : formulaire « Ajouter une action » sur `Programme_actions` ; formulaire prospectif
publié le 29/12 (lien intégré par défaut dans TERRITEAU, étape 4, pour tous les PTGE) ; ajouter les comptes INRAE ; partager le document
(Éditeur pour l'animatrice, Lecteur pour la DGPE et l'INRAE) ; contrôler chaque profil avec « Voir en tant que ».

**Contrôles faits** : formules recalculées (ex. reste à financer Garonne Amont 16,47 M€, part acquise renseignée à 0) ;
`PTGE_lecture` des nouveaux comptes (1 PTGE pour l'animatrice, 139 pour la DGPE) ; tables `Utilisateurs` / `Droits_PTGE` /
mots de passe non lisibles hors SGPE (règles relues) ; `Seances.Animateur` et `Journal.Auteur` ne contiennent que des
organismes ou des scripts.
