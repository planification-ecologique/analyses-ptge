# Refonte Grist TERRITEAU – PTGE et application TERRIT'EAU

## Phase 1 : diagnostic de l'existant. Phase 2 : architecture cible

*SGPE, document de travail du 27/12/2026. Aucune modification n'a été faite dans le Grist ni dans le code : ce document sert à préparer la validation.*

**Statut des affirmations.** Chaque constat a l'une de ces trois mentions :
- **[vérifié]** : constaté dans le Grist réel, dans le code ou par un test exécuté ;
- **[à vérifier]** : déduit de la lecture, non testé ;
- **[proposition]** : choix de conception soumis à validation.

---

## 0. Synthèse

### Dix constats

1. **Le Grist est riche, mais inutilisable tel quel par un animateur.** Il compte 63 tables, dont 4 de synthèse, et 27 pages. Huit pages sont des formulaires ou des référentiels isolés, et trois vues sont en double. Une seule démarche est réellement renseignée : Garonne Amont. Le Chéran n'a que son programme d'actions. **[vérifié]**
2. **24 tables sont vides.** Plusieurs d'entre elles sont pourtant lues ou écrites par l'application : `Leviers_valeurs`, `Parametres_scenario`, `Resultats`. **[vérifié]**
3. **L'avancement d'un PTGE se saisit à quatre endroits** : `PTGE.Etat` (Gest'eau), `PTGE.Etape`, `Etapes` et `Chantiers`, sans règle de cohérence. **[vérifié]**
4. **Les organismes sont décrits deux fois**, dans `Acteurs_locaux` (96 lignes) et dans `Financeurs_PTGE` (32 lignes). Les deux tables ont presque les mêmes colonnes. Un financeur potentiel n'y est pas distingué d'un financement demandé ou acquis, qui relève de la table `Financements`. **[vérifié]**
5. **L'application ne lit pas réellement le Grist pour calculer.**
   - Le moteur calcule à partir de fichiers JSON locaux (`donnees/territoire_garonne_amont.json`, `territoire_isle.json`).
   - Le Grist sert à identifier l'utilisateur, à préremplir certaines valeurs et à recevoir des écritures (hypothèses, leviers, scénarios, résultats).
   - Un PTGE sans jeu de données local ouvre le **gabarit fictif**.

   **[vérifié]** : `connecteur.gabarit()`, `scenario.TERRITOIRES`.
6. **Deux documents Grist coexistent.**
   - Le référentiel « TERRITEAU – PTGE » (variable `GRIST_REF_DOC_ID`).
   - Un document « TERRITEAU – registres des projets » (variable `GRIST_DOC_ID`, table `Registres`). Celui-ci stocke **sous forme d'un bloc JSON** les séances, contestations, propositions et le journal de l'espace Animation (AGORA).

   Ces objets doublonnent les tables `Seances`, `Contestations`, `Propositions` et `Journal` du référentiel. **[vérifié]** : `moteur/etat.py`, `render.yaml`.
7. **L'indicateur central « eau gagnée » additionne des grandeurs non comparables.** `vol_gagne = vol_economise + vol_mobilise`. Le volume économisé mélange lui-même une baisse de *besoin* agricole (V95) et une baisse de *prélèvement* pour l'eau potable (fuites). C'est l'indicateur ambigu que la mission demande d'abandonner. Il apparaît sur l'accueil, dans l'Analyse, dans la séance AGORA et dans le coût par m³. **[vérifié]** : `scenario.py` l. 1080-1084, `accueil.html`, `analyse_phase.html`, `agora_seance.html`.
8. **Les autres usages ne sont représentés que par des constantes.**
   - Eau potable : BNPE 2018, augmentée de +4 % « démographie » (hypothèse codée en dur).
   - Industrie : `INDUSTRIE_MM3 = 0.9`, **valeur par défaut** utilisée si le territoire ne fournit rien. **[vérifié]**
   - Énergie, tourisme et milieux sont absents du calcul. Les milieux n'interviennent que par le DOE au point nodal et le déficit importé des études.
9. **La séparation des grandeurs existe déjà en partie dans le moteur agricole.** Il distingue prélevé, apporté, consommé, pertes, retours, retours à l'étiage et impact net à l'étiage (`scenario.py` l. 697-710). Ce bilan est une bonne base pour le cadre multi-usages. Il n'est pas encore exposé de façon homogène. **[vérifié]**
10. **Le code est sain et testé, mais il a pris du retard sur le Grist.**
    - Les 8 scripts de tests passent, soit environ 800 contrôles, dont 132 sur les droits et 62 sur la connexion.
    - Mais `schema.py` (v1.1.0, 54 tables) ignore les 5 tables et les 5 pages ajoutées le 23/12. Les tests portent donc sur un Grist simulé qui n'est plus le Grist réel.

    **[vérifié]** : tests exécutés le 27/12, sortie « 54 tables ».

### Cinq décisions à prendre avant toute modification structurelle

| # | Décision | Options |
|---|---|---|
| D1 | Source de calcul de l'application | (a) le Grist devient la source des données territoriales et les fichiers JSON deviennent un cache ; (b) les fichiers JSON restent la source pour les territoires « calculables » et le Grist sert au diagnostic et au suivi |
| D2 | Document « registres des projets » | Migrer ses données dans les tables du référentiel, puis l'abandonner (recommandé) ; ou le conserver pour l'espace Animation seulement |
| D3 | Annuaire unique | Fusionner `Financeurs_PTGE` dans `Acteurs_locaux`, avec le rôle « financeur » et le dispositif ; ou conserver les deux tables, en reliant `Financements` à l'organisme |
| D4 | Fil d'inf'eau | Le réduire à « Demandes d'appui et difficultés » (État ↔ PTGE) et renvoyer vers Gest'eau pour le reste ; ou le masquer |
| D5 | Indicateur « eau gagnée » | Le remplacer par 7 grandeurs distinctes : prélèvements évités, consommation nette évitée, restitutions, substitution, stock existant mobilisé, nouveau stockage, REUT. Le coût par m³ serait alors calculé par grandeur. Ce changement modifie l'affichage des résultats du modèle : validation requise |

---

## 1. Méthode et périmètre de l'audit

**Ce qui a été examiné :**
- **Le Grist réel**, lu par l'API le 27/12 :
  - métadonnées des tables, colonnes, formules et widgets ;
  - règles d'accès : 437 règles, sans problème signalé ;
  - comptage des lignes de chaque table ;
  - remplissage par PTGE.
- **`docs/grist_description_pour_IA.md`**, produit le même jour à partir de ces lectures.
- **Le code de l'application** :
  - `app.py` (2 272 lignes, 37 routes) ;
  - `moteur/` (27 modules, environ 6 000 lignes) ;
  - `referentiel_grist/` (11 modules) ;
  - 29 gabarits ;
  - `render.yaml`, le README et `docs/AMELIORATIONS.md`.
- **Les tests** : les 8 scripts de `tests/`, tous exécutés et réussis :
  - test_moteur : 15 tests ;
  - test_guide_annexe6 : 5 tests ;
  - test_annexe5_v3 : 51 tests ;
  - test_cadres_climat : 29 contrôles ;
  - test_acces_grist : 132 contrôles ;
  - test_connecteur_grist : 62 contrôles ;
  - test_programme_grist : 29 contrôles ;
  - test_referentiel_grist : contrôle de structure.

  Deux scripts échouent seulement à l'affichage dans la console Windows (caractères ≤ et ↔). Ils passent avec `PYTHONIOENCODING=utf-8`.

**Ce qui n'a pas été examiné :**
- L'application déployée sur Render (https://app-ptge.onrender.com/). Elle n'a pas été ouverte : les constats portent sur le code local, dont la version déployée peut différer.
- Les tests « Voir en tant que » dans Grist, qui restent à faire par la propriétaire.
- **Odeliane et les outils des agences de l'eau** : ni leur contenu ni leurs possibilités d'export n'ont été examinés. Toute reprise de leurs données est à instruire.
- Le contenu des widgets personnalisés (HTML et JavaScript) : seule leur fonction a été décrite.

---

## 2. Diagnostic du Grist

### 2.1 Navigation

Il y a 27 pages à plat. Le menu ne fait pas apparaître de parcours.

| Constat | Pages concernées | Effet pour l'animateur |
|---|---|---|
| Trois vues en double, conservées par prudence le 23/12 | « Fil d'inf'eau – ancienne vue » ; « Vue nationale – ancienne synthèse » ; « Financeurs (toutes les lignes) » à côté de l'Annuaire | Il ne sait pas quelle vue fait foi |
| Six pages de formulaire séparées (« Saisir – … ») | livrable, volumes, données agricoles, références économiques, infrastructures, masses d'eau | La saisie est séparée de la consultation ; les formulaires ne sont utiles qu'en lien partagé |
| Quatre pages de référentiel isolées | Grilles d'aide (vide), Référentiel irrigation, Catalogue des actions, Financeurs | Mélange du national et du local dans le menu |
| La table `PTGE` sert de sélecteur sur 9 pages | Territoire, Volumes, Économie, Leviers, Scénarios, Concertation, Annuaire, etc. | Il faut resélectionner son PTGE à chaque page |
| Administration : une page avec 13 widgets | Utilisateurs, droits, journaux, imports, sources, OUGC, AUP, alertes, contrôles | Correct pour le SGPE, mais le catalogue des sources (référentiel national) y est caché |
| Le diagnostic territorial est réparti sur 4 pages | Territoire, Volumes, Bilans hydrologiques, Économie agricole | Il n'existe pas de vue « mon territoire » |

### 2.2 Modèle de données : recouvrements par thème

**Avancement.**
- `PTGE.Etat` est importé de Gest'eau, avec 9 valeurs. `PTGE.Etape` (1 à 4) est saisi.
- `Etapes` (4 lignes) donne le détail par étape : statut, dates, instance.
- `Chantiers` (vide) contient des tâches par étape.
- `Livrables` (392 lignes) liste les documents rattachés à une étape.
- **Recouvrements :** `PTGE.Etape` et `Etapes.Statut` peuvent se contredire. `Chantiers` recouvre en partie `Programme_actions` et les engagements (`Propositions`). **[vérifié]**

**Organismes.**
- `Acteurs_locaux` et `Financeurs_PTGE` partagent : organisme ou nom, catégorie, rôle, site, contact fonctionnel, source et statut.
- `Financements.Financeur` est un Choice et `Nom_financeur` du texte libre : il n'y a aucune référence vers un organisme. Un même financeur est donc saisi trois fois sous des formes différentes. **[vérifié]**

**Leviers et actions.**
- `Leviers` (10) contient les variables du moteur : `Code` et `Parametres_defaut`, lus par l'application.
- `Catalogue_actions` (24) contient des types d'actions opérationnelles, avec domaine, nature, usage, financeurs et dispositifs.
- Le lien existe déjà : `Catalogue_actions.Levier → Leviers` et `Programme_actions.Levier` / `Type_catalogue`. **Les deux concepts sont différents et doivent rester séparés** : un levier est simulable, une action est un type opérationnel. Il faut rendre ce lien visible et obligatoire quand il existe. **[vérifié]**

**Hypothèses et paramètres.**
- Quatre niveaux existent : `Hypotheses_ref` (23, nationales), `Hypotheses` (10, locales, avec `Hypothese_ref`), `Leviers_valeurs` (vide), `Parametres_scenario` (vide).
- Le scénario stocke **sa définition complète en JSON** (`Scenarios.Definition_complete`). `Parametres_scenario` doublonne donc ce contenu et n'est pas alimenté.
- Il manque le chaînage « valeur nationale → adaptation locale → valeur du scénario » sur `Leviers_valeurs` : il n'y a pas de lien vers `Leviers.Parametres_defaut`, qui est du texte. **[vérifié]**

**Scénarios et concertation.**
- La partie technique (`Scenarios`, `Scenario_leviers`, `Resultats`) est bien conçue :
  - versions et scénario parent ;
  - identifiant de simulation, version du moteur et version des données ;
  - fiche de traçabilité calculée ;
  - lien vers TERRIT'EAU.
- La concertation compte 5 tables : `Seances`, `Enjeux`, `Propositions`, `Contestations`, `Decisions`. Propositions et Contestations sont vides, et leur contenu réel est dans le document « registres » (voir constat 6).
- **Anomalie :** `Propositions.Echeance` est du **texte**, mais la formule `Tableau_bord_PTGE.Nb_engagements_echus` la compare à une date. L'erreur ne se voit pas parce que la table est vide. **[à vérifier]** dans Grist.

**Fil d'inf'eau.**
- Il contient 4 messages, avec types, thèmes, réponses, pièces jointes et épinglage : c'est en pratique un petit forum, ce que la mission exclut.
- Ses règles d'accès sont soignées ; il faut les conserver si la table est réduite.

**Volumes.**
- **Points positifs :** `Nature` distingue prélevable, autorisé, alloué, prélevé, apporté, consommé, restitué et substitué. La table a un usage, une origine de la ressource, une source, deux statuts et des versions.
- **Manques :**
  - pas de valeur « évaporé » ;
  - pas de valeur pour la mobilisation de stock existant ou le nouveau stockage (seulement « substitué ») ;
  - `Periode = mensuel` sans colonne mois ;
  - pas de type d'année (humide, normale, sèche, très sèche) ;
  - pas de méthode de production (mesure, calcul, modèle, déclaration BNPE) ;
  - pas de champ limites.
- `Statut_donnee` mélange l'**échelle** (locale, régionale, nationale) et la **nature** (observée, estimation, manquante). La mission demande la nature : observée, estimée, modélisée ou manquante. **[vérifié]**
- **Risque :** dans le fichier JSON de Garonne Amont, le volume prélevable est reconstitué : BNPE 2018 (19,5 Mm³) − 20,4 %. C'est une **estimation**, à étiqueter comme telle partout. Elle ne doit jamais apparaître comme le volume prélevable notifié. **[vérifié]** : `AMELIORATIONS.md`, 06/12.

**Programme d'actions.**
- **Points positifs :** la table distingue déjà `Economie_annuelle_m3`, `Economie_etiage_m3`, `Mobilisation_stock_m3` et `Reduction_deficit_m3`. Le coût est donné en fourchette basse et haute, avec le fonctionnement annuel. L'état du financement est calculé.
- **Manques :**
  - pas de champ « objectif » ;
  - pas de distinction entre économie de prélèvement et économie de consommation nette ;
  - le porteur et le maître d'ouvrage sont du texte, sans lien vers l'annuaire ;
  - pas de lien vers le scénario d'origine ;
  - pas de statut « bloqué ».
- `Suivi_indicateurs` est bien relié à l'action, à l'indicateur et au point nodal, et qualifie le contexte de l'année. **[vérifié]**

### 2.3 Qualité, traçabilité, indicateurs du tableau de bord

- Le dispositif « statut de la donnée + statut de validation + `Remplace` / `Version` » est cohérent et appliqué par les règles d'accès : une valeur validée ne se modifie pas. Mais il est **lourd** (environ 9 colonnes de métadonnées par table), et appliqué même là où il n'apporte rien (`Assolements`, `Enjeux`).
- **`Renseignement_pct`** compte combien des 5 tables (Sous_bassins, Volumes, Types_exploitation, Hypotheses, Leviers_valeurs) ont au moins une ligne. Ce n'est **pas un taux de complétude**, et le libellé « Blocs de données renseignés (%) » peut le faire croire. Proposition : le remplacer par une liste « présent / absent » par bloc, sans pourcentage. **[vérifié]**
- **Alertes :** les 8 seuils sont « à valider » et chaque alerte affiche sa limite, ce qui est bien. Restent deux risques :
  - l'affichage en nombre (« 3 points d'attention ») peut être lu comme une note ;
  - l'alerte DUREE (4 ans depuis l'émergence) ne repose sur aucune référence.

### 2.4 Droits

- Les règles d'accès sont complètes et testées : 437 règles, 132 contrôles en Grist simulé.
- Restent à faire :
  - les tests réels « Voir en tant que » avec quatre profils (SGPE, animateur, bureau d'études, lecteur national) ;
  - vérifier que le rôle « national (lecture) » couvre bien tous les PTGE (`PTGE_lecture`) ;
  - examiner la colonne `PTGE.Animateur`, qui peut contenir un nom de personne.
- La table `Registres` du second document n'a pas d'autre protection que la clé d'API du compte technique. **[à vérifier]**

### 2.5 Écarts entre le code et le Grist réel

| Objet | Grist réel | `schema.py` / `acces.py` / dictionnaire |
|---|---|---|
| Tables | 59 + 4 synthèses | 54 |
| Ajouts du 23/12 : Suivi_indicateurs, Fil_infeau, Acteurs_locaux, Parametres_alertes, Tableau_bord_PTGE | présents, avec leurs règles d'accès | absents |
| Colonnes ajoutées le 23/12 (dates normalisées, `Qualite_dates`, `Etat_financement`, `Alerte_financement`, `Part_acquise`, `Fiche_tracabilite`, etc.) | présentes | absentes, en partie **[à vérifier]** colonne par colonne |
| Pages | 27 (renommées le 23/12) | anciens noms |

**Conséquence :** relancer `construire.py` sur le document réel est **dangereux** tant que `schema.py` n'a pas été réaligné. Le lot 2 commence donc par une rétro-documentation du Grist réel vers `schema.py`.

---

## 3. Diagnostic de TERRIT'EAU

### 3.1 Structure actuelle

| Espace | Routes | Contenu |
|---|---|---|
| Accueil | `/` | « Le territoire en quatre repères » (territoire, ressource, usages, scénarios), carte Leaflet, frise Gest'eau, encadré « sans nouveau programme », données à compléter |
| Analyse | `/analyse/guide/<n>` (phases 0 à 6), `/analyse/donnees`, `/diagnostic`, `/carte`, `/typologie`, `/hypotheses`, `/leviers`, `/scenarios`, `/analyses`, `/rapport`, `/expertise`, `/methode`, `/export/excel` | Parcours du guide INRAE en 7 phases : cadrage, année zéro, sans projet, caractérisation, économie et finances, autres effets, restitution. S'y ajoutent les pages « boussole » plus anciennes |
| Animation (AGORA) | `/animation`, `/animation/atelier-gestion`, `/animation/scenario`, `/agora/preparer`, `/animer`, `/seance`, `/repartition`, `/registre`, `/synthese`, `/compte-rendu` | 8 types d'ateliers, séance en direct, répartition de l'eau, registre, comptes rendus |
| Identification | `/identification`, `/connexion`, `/ptge/<code>` | Compte du référentiel Grist (e-mail + code), ouverture d'un PTGE |

Il y a deux générations de pages d’analyse : les gabarits `boussole_*.html` (9, toujours servis par les routes `/analyse/…`) et `analyse_phase.html` (phases du guide). **[vérifié]**

### 3.2 Moteur : ce qui a de la valeur et doit être conservé

- **Exploitations types** (`exploitation.py`, `scenario.preparer_type`) : allocation de l'eau par tranches de 10 mm, courbes rendement-volume (abaques au format OPTIRRIG, produits provisoirement par CropWat), comptes (marge, EBE, revenu, VA), seuil de revenu par UTA.
- **Bilan de l'eau agricole** : prélevé, depuis le stockage, apporté, ET d'irrigation, pertes, retours, retours à l'étiage, impact net à l'étiage.
- **Économie et finances** (`acb.py`, `financier.py`, `scenario.evaluer`, `chronique`, `tri`) : VAN économique et financière, FNTA, analyse sur 40 ans, cadres de 5 et 10 ans, valeur résiduelle, subvention d'équilibre, sensibilité. Le calcul est testé sur l'annexe 6 du guide INRAE.
- **Répartition** (`repartition.py`) : règles, plancher, réallocation, équité. **Multicritère** (`amc.py`) : pas de score global, scénarios non dominés.
- **Climat** : années types (C0 / C2 / C3), DRIAS H2 / H3, TRACC, croisement avec et sans changement climatique.
- **Programme réel** : import des fiches-actions et des bilans au point nodal depuis le Grist (Garonne Amont).

### 3.3 Limites constatées

1. **Mono-territoire de fait.** Deux jeux de données JSON seulement (Garonne Amont, Isle). Les autres PTGE ouvrent le gabarit fictif. Ce comportement est signalé dans l'application **[vérifié]**, mais il limite l'outil à un démonstrateur.
2. **L'agriculture est le seul usage modélisé** ; les autres sont des constantes (constat 8). Le texte « Autres usages » de l'accueil vient de la BNPE 2018.
3. **« Eau gagnée »** (constat 7) et **coût par m³ gagné** sont calculés sur une somme de grandeurs hétérogènes.
4. **Libellés prescriptifs.** « À dissuader » et « Non réalisable » (`acb.quadrant`, `methodologie.py`) reprennent la grille du guide INRAE (p. 31). Ils s'affichent par action, ce qui se lit comme une recommandation. Proposition : garder la grille et ses numéros de cas, mais employer des libellés descriptifs, par exemple « cas 3 : rentable pour l'exploitant, coût net pour la collectivité ».
5. **L'espace Animation recouvre le Grist** (registre, séances, contestations, propositions) et passe par un second document. La mission demande de le retirer de la navigation principale. Il faut conserver deux choses : enregistrer un scénario construit avec les acteurs, et rattacher des résultats à une décision.
6. **Le parcours d'analyse est lourd** : 7 phases et plus de 10 pages. L'ancien « mode expert » a été remplacé le 07/12 par des détails dépliables, et il n'y a plus de vrai mode standard.
7. **Pas de dimension mensuelle ni par usage dans les résultats** : les résultats sont annuels ou en « année type », par sous-bassin pour l'agriculture seulement.
8. **Variable `MOT_DE_PASSE` globale** en plus des comptes du référentiel : deux mécanismes d'identification coexistent. *Traité le 28/12/2026 : avec le référentiel, mot de passe d'accès par PTGE + identification personnelle pour enregistrer ; `MOT_DE_PASSE` ne sert plus que sans référentiel.*

---

## 4. Interconnexion actuelle Grist ↔ TERRIT'EAU

| Flux | Sens | Mécanisme | État |
|---|---|---|---|
| Identification, droits | Grist → application | `connecteur.identifier` / `droits` (Utilisateurs, Droits_PTGE) | fonctionne, testé |
| Fiche PTGE, sous-bassins, volumes, types, filières, hypothèses, leviers, programme, bilans, livrables | Grist → application | `connecteur.charger` → `preremplir` → alignement sur le JSON du territoire | lecture, **sans** remplacement du jeu de calcul s'il n'existe pas en local |
| Hypothèses locales, valeurs de leviers | application → Grist | `ecrire_hypothese`, `ecrire_levier` : nouvelle version, jeton anti-conflit, journal | fonctionne, testé ; tables vides dans le Grist réel |
| Scénario | application → Grist | `ecrire_scenario` : définition JSON complète + `Scenario_leviers` ; S0 et programme adopté interdits ; scénario validé non modifiable | fonctionne ; **les leviers sont remplacés en bloc** |
| Résultats | application → Grist | `ecrire_resultats` : **remplace** les résultats précédents (même scénario, même horizon) | contraire à l'exigence « nouvelle version sans écraser » |
| Registre AGORA | application → second Grist | `etat.py`, un bloc JSON par territoire | hors référentiel |
| Journal, synchronisations | application → Grist | `_journaliser`, `_synchro`, `tracer_ouverture` | fonctionne (1 ligne dans le réel) |

**Points robustes, à garder :** identifiants stables (code national du PTGE, code du scénario), jetons de détection de conflit, journal, refus d'écrire sur une valeur validée.

**Points à corriger :**
- l'écrasement des résultats ;
- l'absence de copie identifiée des données utilisées par une simulation (il n'existe qu'une « version des données ») ;
- le second document ;
- l'absence de lecture des volumes et des points nodaux du Grist pour le calcul.

---

## 5. Architecture cible du Grist [proposition]

### 5.1 Navigation (6 entrées, dont une réservée)

| # | Page cible | Contenu (widgets) | Remplace |
|---|---|---|---|
| 1 | **Accueil – Mes PTGE** | Mes PTGE (cartes), tableau de bord (widget existant), points d'attention expliqués, lien « Ouvrir dans TERRIT'EAU » | Accueil |
| 2 | **Mon PTGE – Diagnostic et territoire** | Fiche PTGE ; avancement (`Etapes` seulement) ; sous-bassins et points nodaux ; volumes (synthèse + détail) ; bilans hydrologiques ; exploitations types, assolements, filières ; infrastructures ; hypothèses locales ; livrables et études ; annuaire du PTGE. Bouton vers le formulaire de saisie correspondant | Mon PTGE, Territoire, Données d'analyse – volumes, Bilans hydrologiques, Économie agricole, Annuaire, « Leviers, coûts et hypothèses » (partie locale) |
| 3 | **Scénarios et décisions** | Scénarios (avec fiche de traçabilité et lien vers l'application), leviers du scénario, résultats, décisions des instances, propositions et engagements | Scénarios et résultats, Concertation et engagements |
| 4 | **Programme d'actions et suivi** | Actions → financements de l'action → indicateurs de suivi ; vue « actions bloquées / sans financement » | Programme, financements et suivi |
| 5 | **Références nationales et ressources** | Sources ; catalogue des leviers ; catalogue des actions ; hypothèses de référence ; référentiel irrigation ; références RICA et cultures ; grilles d'aide ; indicateurs ; liens vers Gest'eau | Catalogue des actions, Référentiel irrigation, Grilles d'aide, partie nationale de « Leviers… » et d'« Économie agricole », catalogue des sources |
| 6 | **Pilotage national et administration** (réservé) | Synthèse nationale, fiches PTGE, recensement Gest'eau, utilisateurs et droits, journaux, imports, synchronisations, OUGC et AUP, paramètres d'alertes, contrôles de qualité | Vue nationale (×2), Recensement national, Administration, anciennes vues |

**Principes :**
- **Le choix du PTGE se fait une seule fois.** Sur les pages 2 à 4, le premier widget « Mes PTGE » (une ligne pour un animateur, grâce aux règles d'accès) pilote tous les autres.
- **Les formulaires ne sont pas supprimés** : leurs pages deviennent des sous-pages masquées du menu, appelées par des liens depuis les pages 2 et 4. **Masquer une page n'est pas une mesure de sécurité** : les règles d'accès restent la protection.
- Les anciennes vues sont regroupées dans une sous-page « Archives des vues », réservée, pendant une période de transition. Elles ne seront supprimées qu'après validation.

### 5.2 Organisation des tables : trois ensembles et un moteur

```
RÉFÉRENTIEL NATIONAL (lecture pour tous, écriture SGPE)
  Sources · Indicateurs · Hypotheses_ref · Leviers · Catalogue_actions (→ Leviers)
  Referentiel_irrigation · RICA · Cultures_ref · Abaques_OPTIRRIG · Grilles_aides · Parametres_alertes
  PTGE (recensement) · OUGC · AUP

DONNÉES TERRITORIALES (par PTGE)
  Territoire : Sous_bassins · Unités hydro · Communes · Masses_eau · Points_nodaux
  Ressource et usages : Volumes · Observations_hydrologiques · Bilans_hydrologiques · Infrastructures
  Économie : Types_exploitation · Assolements · Economie_types · Filieres
  Hypothèses locales : Hypotheses (→ Hypotheses_ref) · Leviers_valeurs (→ Leviers)
  Démarche : Etapes · Livrables · Acteurs_locaux (annuaire unique) · Seances · Enjeux · Decisions

SCÉNARIOS (écrits par TERRIT'EAU, lus dans Grist)
  Scenarios (version, parent, sources, hypothèses, fiche de traçabilité) · Scenario_leviers · Resultats (versionnés)
  Propositions (engagements issus d'un scénario ou d'une séance)

PROGRAMME ET SUIVI
  Programme_actions (→ Catalogue_actions, Leviers, Scenarios, organismes) · Financements (→ organisme) · Suivi_indicateurs

TECHNIQUE (hors navigation)
  Utilisateurs · Droits_PTGE · Journal · Synchronisations · Imports · Fichiers_sources · Soumissions · Tableau_bord_PTGE
```

### 5.3 Hiérarchie des valeurs (hypothèses et paramètres)

`Hypotheses_ref` (valeur nationale, source) → `Hypotheses` (adaptation locale ; référence obligatoire vers la valeur nationale si elle existe ; motif) → valeur dans le scénario (JSON `Definition_complete`, avec pour chaque paramètre son origine : « référence nationale », « hypothèse locale » ou « modifiée dans le scénario »).

Même chaîne pour les leviers : `Leviers.Parametres_defaut` → `Leviers_valeurs` → `Scenario_leviers`.

**`Parametres_scenario` est mis en attente** : il est vide, non lu et redondant avec la définition JSON. Il ne serait réactivé que si l'on veut interroger les paramètres d'un scénario dans Grist, par exemple pour une comparaison nationale.

### 5.4 Volumes : une nomenclature commune à tous les usages

Ajouts **non destructifs** à `Volumes` :
- `Nature` : ajouter « évaporé », « mobilisé – stock existant », « mobilisé – nouveau stockage » et « ressource alternative (REUT, dessalement) ». Les 8 valeurs existantes sont conservées.
- Colonne `Mois` (1 à 12, facultative), obligatoire si `Periode = mensuel` (contrôle par formule d'alerte, pas de blocage).
- Colonne `Type_annee` : moyenne, humide, normale, sèche, très sèche, quinquennale sèche, non qualifiée.
- Colonne `Methode` : mesure, déclaration (BNPE ou redevance), calcul, modèle, étude, estimation.
- Colonne `Limites` : texte court.
- Colonne `Statut_donnee` : la valeur est conservée. On ajoute une colonne calculée « nature de la donnée » (observée, estimée, modélisée, manquante), déduite de `Methode`, sans modifier les données existantes.
- Usages : ajouter « tourisme et loisirs » et « milieux (débit réservé, soutien d'étiage) » à `Usage`.

**Garde-fou :** la synthèse des volumes ne totalise jamais toutes natures confondues. Elle regroupe toujours par nature, période et type d'année. C'est déjà le cas de la table de synthèse actuelle **[vérifié]**, et c'est à conserver.

### 5.5 Annuaire unique et financements

- `Acteurs_locaux` devient l'annuaire des organismes du PTGE. Rôles complétés : « financeur potentiel » et « partenaire ». Colonne « dispositif » ajoutée pour les financeurs.
- `Financeurs_PTGE` (32 lignes) est migré vers `Acteurs_locaux`, sans doublon : rapprochement sur le nom de l'organisme et le PTGE. La table est **conservée en lecture** pendant la transition, puis masquée. **Validation requise (D3).**
- `Financements` reçoit une référence `Organisme → Acteurs_locaux`. Les colonnes `Financeur` (catégorie) et `Nom_financeur` sont conservées. Le financement effectif reste distinct du financeur potentiel.
- `Programme_actions` reçoit les références `Porteur_org` et `Maitre_ouvrage_org` (vers l'annuaire). Les champs texte actuels sont conservés.

### 5.6 Avancement

- `PTGE.Etat` reste la donnée Gest'eau, en lecture.
- `Etapes` devient la seule saisie d'avancement local. `PTGE.Etape` devient une **formule** : dernière étape « en cours » ou « validé » dans `Etapes`, avec repli sur la valeur saisie actuelle. Migration : la valeur actuelle est copiée dans une colonne d'archive avant le passage en formule.
- `Chantiers` (vide) est **masqué** et mis en attente. Le suivi opérationnel passe par `Programme_actions` (statut « bloqué » à ajouter à `Avancement`) et par les engagements (`Propositions`).

### 5.7 Fil d'inf'eau [option D4]

Il serait renommé « Demandes d'appui ».
- Types réduits à : difficulté, demande d'appui, question à l'État, signalement de donnée.
- Diffusion restreinte à « services de l'État » et « mon PTGE ».
- Les 4 messages existants sont conservés.
- Les ressources et retours d'expérience renvoient vers Gest'eau (champ `Lien`).
- Les colonnes et règles d'accès actuelles restent ; on réduit seulement les listes de choix et la vue.

### 5.8 Tableau de bord

- `Renseignement_pct` est remplacé à l'affichage par « Données présentes : sous-bassins ✓, volumes ✓, typologie ✗ … ». La colonne est conservée.
- Les alertes sont affichées en texte explicatif (« pourquoi », « limite », « que faire »), sans compteur mis en avant. Le libellé devient « Points à examiner » et chaque seuil porte la mention « non validé ».
- La formule `Nb_engagements_echus` est corrigée : soit `Propositions.Echeance` passe en Date (après conversion du texte existant ; la table est vide), soit la formule convertit le texte.

---

## 6. Architecture cible de TERRIT'EAU [proposition]

### 6.1 Deux entrées

```
TERRIT'EAU
├── 1. Comprendre le territoire
│     Niveau 1 : quatre chiffres clés (territoire, ressource, usages, tension) + carte
│     Niveau 2 : ressource et périodes critiques · usages (4 grandeurs) · milieux · économie et socio-économie
│     Niveau 3 : sources, méthodes, hypothèses, limites, données manquantes (fiche par indicateur)
├── 2. Construire et comparer des scénarios
│     Étape 1 : situation de référence (périmètre, année, horizon, climat, socio-économie, « sans nouveau programme »)
│     Étape 2 : scénarios alternatifs (leviers et actions, usages, adoption, calendrier, coûts) · variantes
│     Étape 3 : comparaison (eau, économie, répartition, milieux et résilience)
│     [Mode avancé] les 7 phases du guide INRAE, paramètres, formules, sensibilité, VAN, exports
└── (menu secondaire) Méthode · Données à expertiser · Rapport · Export · Ouvrir dans Grist
```

- L'espace **Animation sort du menu principal.** Ce qui est conservé :
  - « Enregistrer ce scénario comme proposé en séance » : `Scenarios.Origine = séance` et lien vers `Seances` ;
  - le rattachement d'un résultat à une décision (`Decisions.Scenario_concerne` existe déjà).
- La préparation d'ateliers, l'animation en direct et le registre AGORA seraient masqués, puis retirés après validation (D2).
- Les routes restent actives, avec redirection, pendant une période de transition.

### 6.2 Mode standard et mode avancé

| | Mode standard | Mode avancé |
|---|---|---|
| Saisie | 5 à 8 paramètres par étape, préremplis et sourcés | tous les paramètres, hypothèses par type et par culture, import CSV |
| Hypothèses | visibles en résumé (« 12 hypothèses, dont 3 modifiées ») avec lien | tableau complet, origine de chaque valeur, historique |
| Résultats | tableau comparatif et 4 graphiques | chroniques, VAN, FNTA, TRI, sensibilité, détail par type et par sous-bassin, export Excel avec formules |
| Méthode | phrase d'explication et lien | les 7 phases du guide INRAE, grille de conformité |

**Règle : le mode standard simplifie la saisie, pas la transparence.** Chaque résultat garde son bouton « d'où vient ce chiffre ».

### 6.3 Cadre multi-usages commun

Un même **bilan de ressource** s'applique à tous les usages : il décrit chaque usage, et les milieux portent la contrainte.

- **Dimensions :** usage × sous-bassin (ou point nodal) × période (année, étiage, mois) × type d'année × horizon.
- **Grandeurs, jamais additionnées entre elles :** prélèvement brut ; consommation nette ; restitution (lieu, délai) ; évaporation.
- **Contrainte « milieux » :** DOE / DCR au point nodal, débits biologiques, déficit (quinquennal, décennal), jours sous DOE.
- **Effets des leviers, classés en 7 catégories :** prélèvements évités ; consommation nette évitée ; restitutions modifiées ; substitution ; stock existant mobilisé ; nouveau stockage ; ressource alternative.

Pour chaque usage, l'application indique son **niveau de modélisation** :

| Usage | Niveau initial | Source des chiffres | Ce qui est affiché quand les données manquent |
|---|---|---|---|
| Agriculture | **modèle détaillé** (moteur actuel) | typologie, abaques, RICA, RPG, RA 2020 | — |
| Eau potable | **bilan paramétré** : population (Insee), consommation par habitant, rendement de réseau, part touristique | BNPE, RPQS / SISPEA, Insee | prélèvements BNPE seuls, mention « pas de projection » |
| Industrie | **données déclarées + hypothèses explicites** | BNPE, redevances, études locales | prélèvements déclarés ; aucune valeur par défaut (suppression de `INDUSTRIE_MM3 = 0.9`, **validation requise** car le résultat change) |
| Énergie | **données d'installation** : refroidissement (circuit ouvert ou fermé), hydroélectricité (soutien d'étiage, coût d'opportunité déjà prévu en Q6) | EDF / RTE, conventions de soutien d'étiage | « non renseigné » |
| Tourisme et loisirs | **données saisonnières** si une étude existe (neige, golfs, thermalisme, part touristique de l'eau potable) | études locales | « non renseigné » |
| Milieux | **contrainte** : DOE, DCR, débits biologiques HMUC, effets des scénarios sur le déficit au point nodal | SDAGE, HMUC, PGE | « non renseigné » |

**Interdit :** créer une projection pour un usage sans source. Un usage sans donnée apparaît « non renseigné » dans les tableaux, il n'est pas mis à zéro.

### 6.4 Comparaison des scénarios

Quatre blocs, par scénario, comparés à la référence, avec un filtre par usage et par sous-bassin :

1. **Eau et hydrologie** :
   - prélèvements et consommations nettes par usage et par période ;
   - les 7 catégories d'effets des leviers, chacune dans sa colonne ;
   - déficit au point nodal et jours sous DOE ;
   - robustesse en année sèche et très sèche.
2. **Économie et activités** : coûts d'investissement et de fonctionnement, VA, revenus, emploi, filières. Les autres usages sont chiffrés quand une donnée existe, sinon « non chiffré ».
3. **Répartition** : qui paie (investissement, fonctionnement), qui bénéficie, efforts par usage, viabilité des exploitations. Le module répartition existe et serait étendu.
4. **Milieux et résilience** : effet sur le déficit et sur la fréquence de défaillance, sensibilité aux hypothèses déterminantes.

**Pas de verdict automatique.** Les cas du guide INRAE sont affichés avec des libellés descriptifs. Le coût par m³ est calculé **par catégorie** (par exemple « € par m³ de prélèvement d'étiage évité »), jamais sur un total « eau gagnée ».

---

## 7. Échanges cibles Grist ↔ TERRIT'EAU [proposition]

| Objet | Source de référence | Sens | Règle |
|---|---|---|---|
| Fiche PTGE, périmètre, sous-bassins, points nodaux | Grist | → application | lecture à l'ouverture du PTGE |
| Volumes, bilans, typologie, filières, hypothèses locales | Grist | → application | seules les valeurs « en vigueur » sont lues (dernière version non obsolète ni rejetée) ; les valeurs « à vérifier » sont affichées comme telles |
| Données de calcul volumineuses (abaques, RPG, climat) | application (fichiers) | — | référencées dans `Sources` / `Fichiers_sources`, pas copiées dans Grist |
| Instantané des données d'une simulation | application | → Grist (lien) | empreinte + liste des identifiants et versions lus, stockées dans `Scenarios` ; copie complète conservée par l'application |
| Scénario (définition, leviers) | application | → Grist | nouvelle version à chaque modification (code + version) ; jamais d'écrasement d'un scénario validé |
| Résultats synthétiques | application | → Grist | **ajout** (version de simulation), plus de suppression des anciens ; vue « dernière simulation » par formule |
| Hypothèse ou levier modifié par l'utilisateur | application | → Grist | nouvelle ligne `à vérifier` ; jamais de modification d'une donnée validée du diagnostic |
| Décision, engagement, programme, financements | Grist | → application (lecture) | l'application ne les écrit pas, sauf « proposer un engagement » à partir d'un scénario (ligne `Propositions` à vérifier) |
| Journal, synchronisations, conflits | les deux | → Grist | conservés tels quels ; ajout d'un statut « conflit » visible dans l'administration |

---

## 8. Tableaux de correspondance existant → cible

### 8.1 Pages

| Page actuelle | Recommandation | Cible |
|---|---|---|
| Accueil | **conserver**, simplifier | 1 |
| Mon PTGE | **fusionner** | 2 |
| Territoire | **fusionner** | 2 |
| Données d'analyse – volumes | **fusionner** | 2 |
| Bilans hydrologiques (point nodal) | **fusionner** | 2 |
| Économie agricole | **déplacer** (local → 2, RICA et cultures → 5) | 2 / 5 |
| Leviers, coûts et hypothèses | **déplacer** (local → 2, national → 5) | 2 / 5 |
| Scénarios et résultats | **fusionner** avec Concertation | 3 |
| Concertation et engagements | **fusionner** | 3 |
| Programme, financements et suivi | **conserver**, simplifier | 4 |
| Fil d'inf'eau | **simplifier** (D4) ou **masquer** | 2 (onglet) ou 6 |
| Annuaire | **fusionner** | 2 |
| Vue nationale – synthèse | **déplacer** | 6 |
| Vue nationale – fiches PTGE | **déplacer** | 6 |
| Vue nationale – ancienne synthèse | **masquer** (archive) | 6 |
| Recensement national (Gest'eau) | **déplacer** | 6 |
| Saisir – … (6 pages) | **masquer** du menu, appel par lien | sous-pages de 2 et 4 |
| Administration (SGPE) | **conserver**, découper en sous-pages | 6 |
| Grilles d'aide des financeurs | **déplacer** | 5 |
| Référentiel irrigation | **déplacer** | 5 |
| Catalogue des actions | **déplacer** | 5 |
| Financeurs (toutes les lignes) | **masquer**, puis supprimer après D3 | — |

### 8.2 Tables

| Table | Lignes | Recommandation | Condition, dépendances |
|---|---|---|---|
| PTGE | 139 | conserver ; `Etape` en formule (§ 5.6) | lue par l'application, les règles d'accès et 9 pages |
| Etapes | 4 | conserver, seule saisie d'avancement | — |
| Chantiers | 0 | **mettre en attente**, masquer | `schema.py`, une règle d'accès |
| Livrables | 392 | conserver | application (livrables, programme) |
| Tableau_bord_PTGE | 139 | conserver ; affichage revu (§ 5.8) ; ajout automatique d'une ligne par nouveau PTGE (script ou bouton d'administration) | widgets ×3 |
| Parametres_alertes | 8 | conserver ; seuils « non validé » | formule `Alertes` |
| Sous_bassins, unités hydro, Communes, Masses_eau, liaisons | 6 / 11 / 0 | conserver | application (sous_bassins) |
| Points_nodaux, Observations, Bilans | 1 / 0 / 7 | conserver ; lier les observations au suivi | application (programme, bilans) |
| Volumes | 13 | **simplifier et étendre** (§ 5.4) | application ; formulaire ; table de synthèse |
| OUGC, AUP, PTGE_OUGC | 0 | conserver (référentiel), page 6 | — |
| Types_exploitation, Assolements, Filieres | 6 / 27 / 7 | conserver ; métadonnées allégées sur Assolements | application |
| Economie_types, Infrastructures | 0 | conserver | formulaires |
| RICA, Cultures_ref, Abaques_OPTIRRIG, Referentiel_irrigation | 0 / 0 / 0 / 212 | conserver, page 5 | application (référentiel irrigation) |
| Leviers | 10 | conserver | application (codes) |
| Catalogue_actions | 24 | conserver ; lien `Levier` mis en avant | — |
| Hypotheses_ref, Hypotheses, Leviers_valeurs | 23 / 10 / 0 | conserver ; chaîne d'origine (§ 5.3) | application (lecture et écriture) |
| Scenarios, Scenario_leviers | 4 / 10 | conserver ; versionner | application |
| Parametres_scenario | 0 | **mettre en attente** | `schema.py` seulement |
| Resultats | 0 | conserver ; **ajout** au lieu du remplacement | application (`ecrire_resultats` à modifier) |
| Indicateurs | 26 | conserver ; ajouter les indicateurs des 7 catégories d'effets et par usage | application |
| Seances, Enjeux, Decisions | 13 / 6 / 9 | conserver | — |
| Propositions, Contestations | 0 | conserver ; recevoir les données du document « registres » (D2) ; corriger le type de `Echeance` | tableau de bord |
| Seance_scenarios | 0 | **mettre en attente** (`Scenarios.Seance` suffit) | — |
| Programme_actions | 62 | **étendre** : objectif, Avancement « bloqué », liens vers organisme et scénario, économie de prélèvement ou de consommation | tableau de bord, alertes, application |
| Financements | 54 | conserver ; ajouter `Organisme` | formules du programme |
| Financeurs_PTGE | 32 | **fusionner** dans Acteurs_locaux (D3) | Annuaire, `Tableau_bord.Nb_acteurs`, `guide_inrae.py` (lecture) |
| Acteurs_locaux | 96 | conserver, annuaire unique | tableau de bord |
| Grilles_aides | 0 | conserver, page 5 | — |
| Suivi_indicateurs | 2 | conserver | tableau de bord |
| Fil_infeau | 4 | **simplifier** (D4) | tableau de bord (2 colonnes), règles d'accès |
| Utilisateurs, Droits_PTGE | 8 / 5 | conserver | règles d'accès, application |
| Journal, Synchronisations, Imports, Fichiers_sources, Soumissions | 5 / 1 / 0 / 0 / 0 | conserver, hors navigation | application |
| Sources | 47 | conserver, page 5 | toutes les références `Source` |
| Tables de synthèse (4) | — | conserver celle des volumes ; les 3 anciennes avec l'archive | — |
| *Document « registres des projets »* | ? | **migrer puis abandonner** (D2) | `moteur/etat.py`, `render.yaml` |

Aucune suppression n'est proposée à ce stade : seulement des masquages, des mises en attente et une fusion soumise à validation.

---

## 9. Plan d'implémentation (phase 3)

Les lots sont classés par bénéfice rapide et par dépendance. Pour chacun : nature (sans risque, ou soumis à validation), dépendances, test de sortie.

| Lot | Contenu | Nature | Dépend de | Test de sortie |
|---|---|---|---|---|
| **0. Remise à niveau du code de référence** | rétro-documenter le Grist réel dans `schema.py`, `acces.py` et le dictionnaire ; mettre à jour `faux_grist` et les tests ; corriger l'encodage de la console | sans risque (pas d'écriture dans Grist) | — | tests verts sur un schéma de 59 tables ; aucun écart entre schéma et Grist |
| **1. Navigation Grist** | 6 entrées, formulaires en sous-pages, archive des anciennes vues, sélection unique du PTGE | sans risque (pages et widgets) | 0 | parcours animateur testé avec « Voir en tant que » |
| **2. Modèle de données Grist** | Volumes (§ 5.4), Programme_actions (objectif, bloqué, liens), Etape en formule, tableau de bord et alertes, correction `Echeance` ; **puis** D3 (annuaire), D2 (registres), D4 (fil) | ajouts sans risque ; fusions **soumises à validation** | 0, 1 | aucun doublon, aucune ligne perdue (comptages avant et après), règles d'accès testées sur 4 profils |
| **3. Application : comprendre le territoire** | accueil à 3 niveaux, fiche par indicateur (définition, unité, année, échelle, source), carte, étiquetage BNPE / estimation | sans risque | 0 | aucun indicateur sans source ; volume prélevable estimé étiqueté comme tel |
| **4. Application : parcours standard et mode avancé** | 3 étapes, Animation retirée du menu (redirections), libellés descriptifs des cas INRAE | change l'affichage, pas les calculs | 3 | tests du moteur inchangés ; parcours complet sur Garonne Amont |
| **5. Grandeurs de l'eau et multi-usages** | remplacement de « eau gagnée » par 7 grandeurs ; bilan par usage (eau potable, industrie, énergie, tourisme, milieux), niveau de modélisation affiché ; suppression des valeurs par défaut | **change les résultats : validation requise** (D5) | 2, 4 | aucune somme de natures différentes (test automatique) ; usage sans donnée affiché « non renseigné » |
| **6. Comparaison multi-usages** | 4 blocs, filtres par usage et sous-bassin, saisonnalité quand les données existent, années sèches | change l'affichage | 5 | comparaison sur 2 PTGE |
| **7. Synchronisation** | lecture des données de calcul depuis Grist (selon D1), versionnement des résultats, instantané des données, statut de conflit, migration du document « registres » | **soumis à validation** (D1, D2) | 2, 5 | tests de conflit, de reprise et d'absence de doublon ; aucune donnée validée modifiée |
| **8. Tests et expérimentation** | 2 PTGE contrastés (proposition : Garonne Amont, agricole et riche en données ; Chéran, programme seul et peu de données), 4 profils de droits, guides mis à jour, 2 ou 3 animateurs testeurs | — | tous | grille de la § 7 de la mission |

**Bénéfices rapides :** les lots 0, 1 et 3 se font sans toucher aux calculs ni aux données. La fusion des tables et le changement d'indicateur (lots 2 et 5) n'interviennent qu'après validation.

---

## 10. Questions et validations attendues

1. **D1 à D5** (§ 0).
2. **Choix du second PTGE de test.** Le Chéran dispose de peu de données hydrologiques. Proposition : le garder justement pour tester le fonctionnement « données partielles ». Faut-il en ajouter un troisième d'un autre bassin, et lequel ?
3. **Odeliane et les outils des agences** : qui contacter pour connaître les possibilités d'export ? Ce point est à instruire avant de concevoir tout import du suivi des actions.
4. **Suppression de la valeur par défaut industrie (0,9 Mm³)** : accord pour afficher « non renseigné » sur les territoires sans donnée ? Les résultats de Garonne Amont ne changent pas, car son fichier fournit ses propres valeurs (industrie 37,8 Mm³, eau potable 99,9 Mm³). **[vérifié]**
5. **Libellés des cas INRAE** : accord pour remplacer « À dissuader » et « Non réalisable » par des libellés descriptifs, tout en gardant la référence à la grille du guide (p. 31) ?

*Document établi par lecture du Grist réel (API, lecture seule), du code et des tests le 27/12/2026. Il complète `grist_description_pour_IA.md`.*
