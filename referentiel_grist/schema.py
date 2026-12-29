# -*- coding: utf-8 -*-
"""
Schéma du document Grist national « TERRITEAU – PTGE »
=====================================================
Source unique de la structure : la création des tables (construire.py), les règles d'accès (acces.py), le dictionnaire des
données (docs/grist_dictionnaire.md) et le connecteur de l'application (moteur/grist_ref.py) lisent ce fichier.

Conventions
* Chaque table territoriale porte une colonne ``PTGE`` (référence directe vers la table PTGE), même si elle référence aussi
  un scénario, une séance ou un type : c'est elle que filtrent les règles d'accès et la synchronisation.
* Les tables nationales (``national=True``) n'ont pas de PTGE obligatoire et sont en lecture seule hors SGPE.
* Codes métier stables (``Code``) pour les échanges avec TERRITEAU ; identifiants internes Grist pour les références.
* Unité canonique des volumes : m³ (``Volume_m3``) ; l'affichage en Mm³ est une colonne formule.
* Statut de la donnée (d'où vient-elle) ≠ statut de validation (qu'en a décidé l'instance).
* Versionnement : une donnée validée n'est jamais modifiée ; on crée une nouvelle ligne qui la « remplace » (colonne
  ``Remplace``) et l'ancienne passe à « obsolète » (règle d'accès + journal). Chaque ligne garde ``Version``.
"""
from __future__ import annotations

import json
from typing import Dict, List, Optional

SCHEMA_VERSION = "1.9.0"   # 1.9.0 (29/12/2026) : Agora pas à pas (objectifs, trajectoires, questionnaire prospectif, analyse multicritère ; colonnes d'acteurs, d'enjeux, de scénarios, de leviers et de filières ; statut « non utilisée ») ; 1.8.0 (28/12/2026) : mot de passe d'accès par PTGE (PTGE.Mot_de_passe_acces), mot de passe personnel saisi par le SGPE (Utilisateurs.Nouveau_mot_de_passe) ; 1.7.0 (28/12/2026) : D2, table Etat_application (état JSON de l'application, repris du document « registres ») ; 1.6.0 (28/12/2026) : D2, Id_application sur Propositions et Contestations (synchronisation de l'application) ; 1.5.0 (27/12/2026) : fusion D3 Financeurs_PTGE → Acteurs_locaux, Propositions.Echeance en date ; 1.4.0 (27/12/2026) : rétro-documentation des ajouts du 23/12 (5 tables, 30 colonnes) depuis le Grist réel ; 1.3.0 (09/12/2026) : catalogue national des actions, financeurs du PTGE, filières décrites ; 1.2.0 (07/12/2026) : référentiel de coûts de l'irrigation (v3) ; 1.1.0 (07/12/2026) : programme d'actions, financements, grilles d'aide, bilans hydrologiques

STATUT_DONNEE = ["observée", "locale", "régionale", "nationale", "estimation", "manquante"]
STATUT_VALIDATION = ["proposé", "en cours", "validé", "contesté", "à vérifier", "obsolète", "rejeté"]
BASSINS = ["Adour-Garonne", "Loire-Bretagne", "Rhin-Meuse", "Rhône-Méditerranée", "Corse", "Seine-Normandie",
           "Artois-Picardie", "Outre-mer"]
ETATS_PTGE = ["non démarré", "émergence", "état des lieux et diagnostic", "élaboration", "validé", "mise en œuvre",
              "révision", "achevé", "abandonné"]
ETAPES = ["1", "2", "3", "4"]
STATUT_ETAPE = ["à venir", "en cours", "validé"]


class Col:
    """Une colonne : identifiant, type Grist (Text, Numeric, Int, Bool, Date, DateTime, Choice, ChoiceList, Ref, RefList,
    Attachments), libellé, description (dictionnaire), choix, table cible, formule."""

    def __init__(self, id: str, type: str = "Text", desc: str = "", label: Optional[str] = None, choices=None,
                 ref: Optional[str] = None, formula: Optional[str] = None, required: bool = False, show: str = "",
                 trigger: Optional[str] = None, lien: bool = False, options: Optional[Dict] = None):
        self.id, self.type, self.desc, self.label = id, type, desc, label or id.replace("_", " ")
        self.choices, self.ref, self.formula, self.required, self.show = choices, ref, formula, required, show
        self.trigger, self.lien, self.options = trigger, lien, dict(options or {})   # trigger : valeur par défaut calculée à la création de la ligne

    def champs_grist(self) -> Dict:
        t = f"{self.type}:{self.ref}" if self.type in ("Ref", "RefList") else self.type
        f = {"type": t, "label": self.label, "description": self.desc, "untieColIdFromLabel": True}
        opts = {}
        if self.choices:
            opts["choices"] = list(self.choices)
        if self.lien:
            opts["widget"] = "HyperLink"
        opts.update(self.options)   # format d'affichage (pourcentage, date, couleurs des choix, retour à la ligne…)
        if opts:
            f["widgetOptions"] = json.dumps(opts, ensure_ascii=False)
        if self.formula:
            f["isFormula"], f["formula"] = True, self.formula
        elif self.trigger:
            f["isFormula"], f["formula"], f["recalcWhen"] = False, self.trigger, 0   # formule de déclenchement (nouvelles lignes)
        else:
            f["isFormula"] = False   # sinon Grist crée une colonne « vide » (formule sans contenu)
        return f


class Table:
    def __init__(self, id: str, bloc: str, desc: str, cols: List[Col], national: bool = False, ptge: bool = True,
                 cle: str = "", formulaire: str = "", soumissions: bool = False):
        self.id, self.bloc, self.desc, self.national, self.cle, self.formulaire = id, bloc, desc, national, cle, formulaire
        self.soumissions = soumissions
        head = [] if (national or not ptge) else [Col("PTGE", "Ref", "PTGE auquel la ligne est rattachée (obligatoire).", ref="PTGE", required=True)]
        self.cols = head + cols

    @property
    def refs(self):
        return [c for c in self.cols if c.type in ("Ref", "RefList")]


# ---------------------------------------------------------------------------------------------
# Métadonnées communes
# ---------------------------------------------------------------------------------------------
def meta_donnee(table: str, unite: bool = False) -> List[Col]:
    """Métadonnées de toute donnée chiffrée : provenance, statuts, dates, version."""
    m = [Col("Source", "Ref", "Source de référence (table Sources).", ref="Sources"),
         Col("Source_detail", "Text", "Précision sur la source (page, tableau, contact)."),
         Col("Statut_donnee", "Choice", "Nature de la donnée : observée, locale, régionale, nationale, estimation, manquante.", choices=STATUT_DONNEE),
         Col("Statut_validation", "Choice", "Décision de l'instance : proposé, en cours, validé, contesté, à vérifier, obsolète, rejeté. « à vérifier » par défaut à la création.", choices=STATUT_VALIDATION, trigger='"à vérifier"'),
         Col("Annee_reference", "Int", "Année à laquelle se rapporte la valeur."),
         Col("Date_collecte", "Date", "Date de collecte ou de saisie."),
         Col("Date_maj", "DateTime", "Dernière modification (mise à jour par l'application ou la formule de déclenchement)."),
         Col("Auteur", "Text", "Personne ou organisme qui a saisi la valeur."),
         Col("Version", "Int", "Numéro de version de la valeur (1, 2, …)."),
         Col("Remplace", "Ref", "Ligne (version précédente) que cette ligne remplace.", ref=table),
         Col("Commentaire", "Text", "Commentaire libre.")]
    if unite:
        m.insert(0, Col("Unite", "Text", "Unité, si elle n'est pas fixée par le catalogue de l'indicateur."))
    return m


def meta_simple() -> List[Col]:
    return [Col("Source", "Ref", "Source (table Sources).", ref="Sources"), Col("Source_detail", "Text", "Précision sur la source."),
            Col("Statut_validation", "Choice", "Statut de validation (« à vérifier » par défaut à la création).", choices=STATUT_VALIDATION, trigger='"à vérifier"'),
            Col("Date_maj", "DateTime", "Dernière modification."), Col("Commentaire", "Text", "Commentaire libre.")]


T: List[Table] = []

# =============================================================================================
# A. Recensement et suivi
# =============================================================================================
T.append(Table("PTGE", "A. Recensement et suivi", "Registre national des PTGE (une ligne par démarche).", national=True, cle="Code", cols=[
    Col("Code", "Text", "Code national stable (code Gest'eau, ex. PTGE05009). Unique, non modifiable hors SGPE.", required=True),
    Col("Nom", "Text", "Nom du PTGE.", required=True),
    Col("Bassin", "Choice", "Bassin hydrographique.", choices=BASSINS),
    Col("Regions", "ChoiceList", "Régions concernées.", choices=["Auvergne-Rhône-Alpes", "Bourgogne-Franche-Comté", "Bretagne", "Centre-Val de Loire", "Corse",
        "Grand Est", "Hauts-de-France", "Île-de-France", "Normandie", "Nouvelle-Aquitaine", "Occitanie", "Pays de la Loire",
        "Provence-Alpes-Côte d'Azur", "Guadeloupe", "Martinique", "Guyane", "La Réunion", "Mayotte"]),
    Col("Departements", "ChoiceList", "Départements concernés (numéros)."),
    Col("Departement_pilote", "Text", "Département pilote (Gest'eau)."),
    Col("Structure_porteuse", "Text", "Structure(s) porteuse(s)."),
    Col("Animateur", "Text", "Fonction et organisme de l'animation, jamais un nom de personne. Visible des seuls utilisateurs habilités."),
    Col("Prefet_referent", "Text", "Préfet référent."),
    Col("SAGE", "Text", "SAGE sur le territoire."),
    Col("Etape", "Choice", "Étape TERRITEAU : 1 périmètre/état des lieux, 2 diagnostic/référence, 3 scénarios/programme, 4 mise en œuvre.", choices=ETAPES),
    Col("Etat", "Choice", "État d'avancement (nomenclature Gest'eau).", choices=ETATS_PTGE),
    Col("Date_emergence", "Text", "Année ou date d'émergence (texte : formats hétérogènes à la source)."),
    Col("Date_lancement", "Date", "Date de lancement."),
    Col("Date_adoption", "Text", "Adoption par le comité de pilotage ou la CLE (texte source)."),
    Col("Date_validation", "Date", "Approbation par le préfet coordonnateur de bassin."),
    Col("Revision", "Text", "Révision : décision, adoption, approbation."),
    Col("Composante_agricole", "Bool", "Le PTGE comporte un volet agricole (irrigation)."),
    Col("Surface_km2", "Numeric", "Surface du périmètre (km²)."),
    Col("Nb_communes", "Int", "Nombre de communes du périmètre."),
    Col("Lien_fiche", "Text", "URL de la fiche (Gest'eau ou agence de l'eau).", lien=True),
    Col("Site", "Text", "Site internet du PTGE.", lien=True),
    Col("Calculable_TERRITEAU", "Bool", "Un jeu de données suffisant existe pour lancer les calculs."),
    Col("Jeu_donnees_TERRITEAU", "Text", "Identifiant du jeu de données de l'application (ex. garonne_amont)."),
    Col("Document_Grist_ID", "Text", "Document Grist dédié, si l'option « un document par PTGE » est retenue."),
    Col("URL_TERRITEAU", "Text", "Lien d'ouverture dans l'application.", lien=True, formula='"https://territeau.planification.dev/ptge/" + ($Code or "")'),
    Col("Date_derniere_synchronisation", "DateTime", "Dernière synchronisation avec TERRITEAU."),
    Col("Statut_synchronisation", "Choice", "Résultat de la dernière synchronisation.", choices=["ok", "erreur", "jamais"]),
    Col("Nb_livrables", "Int", "Nombre de livrables recensés.", formula="len(Livrables.lookupRecords(PTGE=$id))"),
    Col("Renseignement_pct", "Numeric", "Part des blocs de données renseignés (territoire, volumes, typologie, hypothèses, leviers).",
        formula="blocs = [Sous_bassins, Volumes, Types_exploitation, Hypotheses, Leviers_valeurs]\n"
                "return round(100.0 * sum(1 for t in blocs if t.lookupOne(PTGE=$id)) / len(blocs))"),
    Col("Source_recensement", "Text", "Origine de la fiche (ex. export Gest'eau du 6 mars 2026)."),
    Col("Mot_de_passe_acces", "Text", "Mot de passe commun d'accès au site TERRITEAU de ce PTGE (à communiquer aux participants). "
        "Lisible du seul SGPE (règle d'accès). Vide : le PTGE ne s'ouvre qu'aux personnes identifiées ayant le droit de lecture."),
]))
T.append(Table("Livrables", "A. Recensement et suivi", "Documents produits par chaque PTGE.", formulaire="Dépôt d'un livrable", cols=[
    Col("Etape", "Choice", "Étape de la démarche.", choices=ETAPES),
    Col("Type", "Choice", "Type de livrable.", choices=["site du PTGE", "état des lieux", "diagnostic", "analyse économique et financière", "scénarios",
        "programme d'actions", "compte rendu", "arrêté ou validation", "charte de gouvernance", "document du PTGE", "autre"]),
    Col("Titre", "Text", "Titre du document.", required=True),
    Col("Date", "Date", "Date du document."),
    Col("Auteur_ou_bureau_etudes", "Text", "Auteur ou bureau d'études."),
    Col("URL", "Text", "Adresse publique du document.", lien=True),
    Col("Fichier", "Attachments", "Pièce jointe (si compatible avec la politique de stockage ; sinon URL_stockage)."),
    Col("URL_stockage", "Text", "Emplacement dans le stockage documentaire (fichiers lourds)."),
    Col("Statut", "Choice", "Prévu, à trier (repéré automatiquement), déposé, validé.", choices=["prévu", "à trier", "déposé", "validé"]),
] + meta_simple()))
T.append(Table("Etapes", "A. Recensement et suivi", "Avancement par étape (alimenté par le tableau de bord AGORA).", cols=[
    Col("Numero", "Choice", "Étape 1 à 4.", choices=ETAPES), Col("Statut", "Choice", "À venir, en cours, validé.", choices=STATUT_ETAPE),
    Col("Date_debut", "Date", "Début."), Col("Date_fin", "Date", "Fin ou validation."), Col("Instance", "Text", "Instance qui a validé."),
    Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Chantiers", "A. Recensement et suivi", "Chantiers à conduire et livrables attendus par étape.", cols=[
    Col("Etape", "Choice", "Étape.", choices=ETAPES), Col("Libelle", "Text", "Chantier.", required=True), Col("Responsable", "Text", "Responsable."),
    Col("Echeance", "Date", "Échéance."), Col("Statut", "Choice", "À faire, en cours, fait.", choices=["à faire", "en cours", "fait", "abandonné"]),
    Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Utilisateurs", "A. Recensement et suivi", "Personnes habilitées. Table d'attributs des règles d'accès (recherche par e-mail).",
               national=True, cle="Email", cols=[
    Col("Email", "Text", "E-mail de connexion (identique au compte Grist et à TERRITEAU).", required=True),
    Col("Nom", "Text", "Nom."), Col("Organisme", "Text", "Organisme."),
    Col("Role_global", "Choice", "SGPE (administration nationale), Technique (compte de service de l'application), national (lecture : tous les PTGE, sans écriture), administration, autre.",
        choices=["SGPE", "Technique", "national (lecture)", "recherche (lecture)", "administration", "autre"]),
    Col("Actif", "Bool", "Compte actif."),
    Col("PTGE_lecture", "RefList", "PTGE consultables : tous les PTGE pour un compte « national (lecture) » actif, sinon calculé depuis Droits_PTGE.", ref="PTGE",
        formula='if $Role_global in ("national (lecture)", "recherche (lecture)") and $Actif:\n  return [p.id for p in PTGE.all]\n'
                'return [d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut="actif") if d.Peut_lire]'),
    Col("PTGE_ecriture", "RefList", "PTGE modifiables (calculé depuis Droits_PTGE).", ref="PTGE",
        formula="[d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut=\"actif\") if d.Peut_modifier]"),
    Col("PTGE_validation", "RefList", "PTGE où l'utilisateur peut valider (calculé).", ref="PTGE",
        formula="[d.PTGE.id for d in Droits_PTGE.lookupRecords(Utilisateur=$id, Statut=\"actif\") if d.Peut_valider]"),
    Col("Empreinte_code", "Text", "Empreinte (PBKDF2) du code personnel de connexion à TERRITEAU. Jamais le code lui-même ; "
        "lisible du seul SGPE. Générée par : python -m referentiel_grist.codes."),
    Col("Nouveau_mot_de_passe", "Text", "Saisir ici le mot de passe personnel à attribuer (8 caractères au moins) : TERRITEAU le remplace "
        "par son empreinte (Empreinte_code) et vide la case dès sa lecture. Lisible du seul SGPE (règle d'accès)."),
]))
T.append(Table("Droits_PTGE", "A. Recensement et suivi", "Droits d'un utilisateur sur un PTGE (plusieurs lignes pour un utilisateur multi-PTGE).", cols=[
    Col("Utilisateur", "Ref", "Utilisateur.", ref="Utilisateurs", required=True),
    Col("Role", "Choice", "Rôle sur ce PTGE.", choices=["animateur", "bureau d'études", "lecteur", "administration"]),
    Col("Peut_lire", "Bool", "Lecture."), Col("Peut_modifier", "Bool", "Modification."), Col("Peut_valider", "Bool", "Validation des données."),
    Col("Date_debut", "Date", "Début."), Col("Date_fin", "Date", "Fin."),
    Col("Statut", "Choice", "Actif ou révoqué.", choices=["actif", "révoqué"])]))

# =============================================================================================
# B. Territoire et ressource
# =============================================================================================
T.append(Table("Sous_bassins", "B. Territoire et ressource", "Sous-bassins de calcul du PTGE.", cle="Code", cols=[
    Col("Code", "Text", "Code du sous-bassin (stable dans le PTGE).", required=True), Col("Nom", "Text", "Nom."),
    Col("Description", "Text", "Description (milieux, usages)."),
    Col("Surface_km2", "Numeric", "Surface."), Col("Geometrie_URL", "Text", "Adresse de la géométrie (GeoJSON, PostGIS)."),
    Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Sous_bassin_Unites_hydro", "B. Territoire et ressource", "Unités hydrographiques (BD TOPAGE/Carthage) d'un sous-bassin.", cols=[
    Col("Sous_bassin", "Ref", "Sous-bassin.", ref="Sous_bassins"), Col("Code_unite", "Text", "Code de l'unité (zone ou sous-secteur hydrographique)."),
    Col("Nom_unite", "Text", "Nom."), Col("Surface_km2", "Numeric", "Surface."), Col("Referentiel", "Text", "BD TOPAGE, BD Carthage 2017, PGC…")]))
T.append(Table("Communes", "B. Territoire et ressource", "Communes du périmètre.", cle="Code_INSEE", cols=[
    Col("Code_INSEE", "Text", "Code officiel géographique.", required=True), Col("Nom", "Text", "Nom."), Col("Departement", "Text", "Département."),
    Col("Part_perimetre", "Numeric", "Part de la surface communale dans le périmètre (0-1)."), Col("Millesime_COG", "Int", "Millésime du COG."),
    Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Commune_Sous_bassin", "B. Territoire et ressource", "Répartition d'une commune entre sous-bassins.", cols=[
    Col("Commune", "Ref", "Commune.", ref="Communes"), Col("Sous_bassin", "Ref", "Sous-bassin.", ref="Sous_bassins"),
    Col("Part", "Numeric", "Part de la commune dans le sous-bassin (0-1).")]))
T.append(Table("Masses_eau", "B. Territoire et ressource", "Masses d'eau du périmètre.", cle="Code_UE", cols=[
    Col("Code_UE", "Text", "Code européen.", required=True), Col("Nom", "Text", "Nom."),
    Col("Type", "Choice", "Superficielle ou souterraine.", choices=["superficielle", "souterraine"]),
    Col("Etat_quantitatif", "Choice", "État quantitatif.", choices=["bon", "médiocre", "inconnu"])] + meta_simple()))
T.append(Table("Masse_eau_Sous_bassin", "B. Territoire et ressource", "Intersections masses d'eau × sous-bassins.", cols=[
    Col("Masse_eau", "Ref", "Masse d'eau.", ref="Masses_eau"), Col("Sous_bassin", "Ref", "Sous-bassin.", ref="Sous_bassins"),
    Col("Part", "Numeric", "Part de la masse d'eau dans le sous-bassin.")]))
T.append(Table("OUGC", "B. Territoire et ressource", "Organismes uniques de gestion collective (référentiel national).", national=True, cle="Code", cols=[
    Col("Code", "Text", "Code (périmètre de gestion collective Sandre).", required=True), Col("Nom", "Text", "Nom."),
    Col("Structure", "Text", "Structure désignée."), Col("Bassin", "Choice", "Bassin.", choices=BASSINS), Col("Lien_site", "Text", "Site."),
    Col("Statut", "Choice", "Actif ou dissous.", choices=["actif", "dissous"])]))
T.append(Table("AUP", "B. Territoire et ressource", "Autorisations uniques pluriannuelles (historisées).", national=True, cols=[
    Col("OUGC", "Ref", "OUGC.", ref="OUGC"), Col("Numero_arrete", "Text", "Numéro de l'arrêté."), Col("Date_signature", "Date", "Signature."),
    Col("Date_debut_validite", "Date", "Début de validité."), Col("Date_fin_validite", "Date", "Fin de validité."),
    Col("Document", "Text", "Lien vers l'arrêté."), Col("Volume_annuel_m3", "Numeric", "Volume annuel autorisé (m³)."),
    Col("Volume_etiage_m3", "Numeric", "Volume d'étiage autorisé (m³)."), Col("Trajectoire", "Text", "Trajectoire de réduction prévue.")] + meta_simple()))
T.append(Table("PTGE_OUGC", "B. Territoire et ressource", "OUGC concernés par chaque PTGE.", cols=[
    Col("OUGC", "Ref", "OUGC.", ref="OUGC"), Col("Date_debut", "Date", "Début."), Col("Date_fin", "Date", "Fin."), Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Volumes", "B. Territoire et ressource", "Volumes d'eau (unité canonique m³). Ne jamais confondre prélevable, autorisé, alloué, prélevé, consommé.",
               formulaire="Volumes d'eau", cols=[
    Col("OUGC", "Ref", "OUGC (facultatif).", ref="OUGC"), Col("Sous_bassin", "Ref", "Sous-bassin (facultatif).", ref="Sous_bassins"),
    Col("Masse_eau", "Ref", "Masse d'eau (facultatif).", ref="Masses_eau"),
    Col("Usage", "Choice", "Usage.", choices=["irrigation", "eau potable", "industrie", "énergie", "autre"]),
    Col("Nature", "Choice", "Nature du volume.", choices=["prélevable", "autorisé", "alloué", "prélevé", "apporté", "consommé", "restitué", "substitué"]),
    Col("Origine_ressource", "Choice", "Origine.", choices=["eau superficielle", "nappe d'accompagnement", "nappe profonde", "retenue", "REUT", "autre"]),
    Col("Periode", "Choice", "Période.", choices=["étiage", "hors étiage", "annuel", "mensuel"]),
    Col("Date_debut", "Date", "Début de la période."), Col("Date_fin", "Date", "Fin de la période."), Col("Annee", "Int", "Année."),
    Col("Volume_m3", "Numeric", "Volume en m³ (unité canonique des calculs et des échanges).", required=True),
    Col("Volume_Mm3", "Numeric", "Volume en millions de m³ (affichage).", formula="round($Volume_m3 / 1e6, 3) if $Volume_m3 else None"),
] + meta_donnee("Volumes")))
T.append(Table("Points_nodaux", "B. Territoire et ressource", "Points nodaux et stations de référence.", cle="Code_station", cols=[
    Col("Code_station", "Text", "Code Hydro.", required=True), Col("Nom_station", "Text", "Nom."), Col("Cours_eau", "Text", "Cours d'eau."),
    Col("Sous_bassin", "Ref", "Sous-bassin.", ref="Sous_bassins"), Col("DOE_m3s", "Numeric", "Débit objectif d'étiage."),
    Col("DCR_m3s", "Numeric", "Débit de crise."),
    Col("Indicateur_reference", "Text", "Indicateur de gestion retenu par le PTGE (ex. déficit quinquennal par rapport au DOE)."),
    Col("Defaillance_toleree", "Text", "Règle de défaillance du SDAGE (ex. DOE respecté 4 années sur 5)."),
    Col("Est_reference_PTGE", "Bool", "Point nodal qui sert d'indicateur hydrologique au PTGE (lu par TERRITEAU).")] + meta_simple()))
T.append(Table("Bilans_hydrologiques", "B. Territoire et ressource",
               "Déficits et bilans au point nodal lus dans les études (PGE, HMUC, PTGE) : historique, sans PTGE, avec PTGE, avec et sans "
               "changement climatique. Valeurs d'étude, distinctes des observations brutes.", cols=[
    Col("Station", "Ref", "Point nodal.", ref="Points_nodaux", required=True),
    Col("Indicateur", "Choice", "Indicateur.", choices=["déficit quinquennal (m³)", "déficit moyen (m³)", "déficit décennal (m³)",
        "années de défaillance sur 10", "volume de soutien d'étiage (m³)", "jours sous DOE"]),
    Col("Situation", "Choice", "Situation décrite.", choices=["historique", "sans PTGE", "avec PTGE", "effet du PTGE", "autre"]),
    Col("Climat", "Choice", "Climat de la simulation.", choices=["observé", "actuel", "changement climatique"]),
    Col("Horizon", "Text", "Période ou horizon (ex. 1970-2016, 2030)."),
    Col("Valeur", "Numeric", "Valeur (m³ pour les déficits, unité canonique)."),
    Col("Valeur_Mm3", "Numeric", "Valeur en Mm³ (affichage).", formula='round($Valeur / 1e6, 2) if $Valeur and "m³" in ($Indicateur or "") else None'),
    Col("Methode", "Text", "Modèle ou méthode (ex. modèle du PGE Garonne-Ariège, chronique glissante de 30 ans)."),
    Col("Livrable", "Ref", "Livrable d'où la valeur est tirée.", ref="Livrables"), Col("Page", "Text", "Page, tableau ou figure.")]
    + meta_donnee("Bilans_hydrologiques", unite=True)))
T.append(Table("Observations_hydrologiques", "B. Territoire et ressource", "Séries d'observations (jours sous DOE, déficit, débits) ; jamais écrasées.", cols=[
    Col("Station", "Ref", "Station.", ref="Points_nodaux"),
    Col("Indicateur", "Choice", "Indicateur observé.", choices=["jours sous DOE", "jours sous DCR", "déficit (m³)", "VCN10 (m³/s)", "QMNA5 (m³/s)", "débit moyen (m³/s)"]),
    Col("Date", "Date", "Date ou année (1er janvier)."), Col("Valeur", "Numeric", "Valeur.")] + meta_donnee("Observations_hydrologiques", unite=True)))

# =============================================================================================
# C. Économie agricole
# =============================================================================================
T.append(Table("RICA", "C. Économie agricole", "Références RICA agrégées (format long). Jamais de microdonnées individuelles.", national=True, cols=[
    Col("Region", "Text", "Région."), Col("Annee", "Int", "Exercice."), Col("OTEX", "Text", "Orientation technico-économique."),
    Col("Dimension_economique", "Text", "Classe de dimension économique."),
    Col("Variable", "Choice", "Variable (dictionnaire national).", choices=["produit brut", "chiffre d'affaires", "charges opérationnelles", "charges de structure",
        "EBE", "valeur ajoutée", "revenu disponible", "résultat courant", "aides", "annuités", "endettement", "UTA totale", "UTA familiale", "SAU", "surface irriguée"]),
    Col("Valeur", "Numeric", "Valeur moyenne."), Col("Effectif", "Int", "Nombre d'exploitations de l'échantillon (secret si < seuil)."),
    Col("Methode_agregation", "Text", "Moyenne pondérée, médiane…"), Col("Fichier_source", "Ref", "Fichier importé.", ref="Fichiers_sources"),
    Col("Import", "Ref", "Lot d'import.", ref="Imports")] + meta_donnee("RICA", unite=True)))
T.append(Table("Cultures_ref", "C. Économie agricole", "Références par culture (nationales ou régionales).", national=True, cols=[
    Col("Code_culture", "Text", "Code culture (nomenclature TERRITEAU / RPG).", required=True), Col("Culture", "Text", "Libellé."), Col("Region", "Text", "Région (vide = France)."),
    Col("Annee", "Int", "Année."), Col("Rdt_sec", "Numeric", "Rendement en sec (t/ha)."), Col("Rdt_irrigue", "Numeric", "Rendement irrigué (t/ha)."),
    Col("Prix", "Numeric", "Prix (€/t)."), Col("Charges_op", "Numeric", "Charges opérationnelles (€/ha)."),
    Col("Besoin_eau_m3ha", "Numeric", "Besoin d'irrigation (m³/ha).")] + meta_donnee("Cultures_ref")))
T.append(Table("Abaques_OPTIRRIG", "C. Économie agricole", "Couples volume-rendement (abaques INRAE), réutilisés par le moteur.", national=True, cols=[
    Col("Culture", "Text", "Culture."), Col("PRA", "Text", "Petite région agricole."), Col("Sol", "Text", "Type de sol."), Col("RU_mm", "Numeric", "Réserve utile."),
    Col("Climat", "Text", "Climat ou trajectoire."), Col("Annee_type", "Choice", "Année type.", choices=["médiane", "sèche 1/5", "sèche 1/10", "humide"]),
    Col("Calendrier_restriction", "Text", "Calendrier de restriction."),
    Col("Strategie", "Choice", "Stratégie d'irrigation.", choices=["pluviale", "résilience", "optimisée", "confort"]),
    Col("Volume_mm", "Numeric", "Volume apporté (mm)."), Col("Rendement", "Numeric", "Rendement (t/ha)."), Col("Lot", "Text", "Lot d'abaques (version).")]
    + meta_simple()))
T.append(Table("Types_exploitation", "C. Économie agricole", "Exploitations types (typologie versionnée).", cle="Code", formulaire="Données agricoles", cols=[
    Col("Code", "Text", "Code du type (T1…).", required=True), Col("Nom", "Text", "Nom."), Col("Nombre_exploitations", "Int", "Nombre d'exploitations représentées."),
    Col("SAU", "Numeric", "SAU moyenne (ha)."), Col("Surface_irriguee", "Numeric", "Surface irriguée moyenne (ha)."), Col("UTA", "Numeric", "UTA totales."),
    Col("UTA_familiale", "Numeric", "UTA familiales."), Col("Sous_bassins", "RefList", "Sous-bassins où le type est présent.", ref="Sous_bassins"),
    Col("Sols", "Text", "Sols dominants."), Col("Acces_eau", "Text", "Accès à l'eau (rivière, nappe, retenue, réseau collectif)."),
    Col("Materiel", "Text", "Matériel d'irrigation."), Col("Efficience", "Numeric", "Efficience de l'irrigation (0-1)."),
    Col("Ateliers_elevage", "Text", "Ateliers d'élevage."), Col("Version_typologie", "Text", "Version de la typologie."),
    Col("Date_validation", "Date", "Date de validation."), Col("Parametres_TERRITEAU", "Text", "Paramètres complets du moteur (JSON, lecture seule).")]
    + meta_donnee("Types_exploitation")))
T.append(Table("Assolements", "C. Économie agricole", "Assolement de chaque type.", cols=[
    Col("Type_exploitation", "Ref", "Type.", ref="Types_exploitation"), Col("Culture", "Text", "Code culture."), Col("Annee", "Int", "Année."),
    Col("Surface_totale_ha", "Numeric", "Surface totale (ha)."), Col("Surface_irriguee_ha", "Numeric", "Surface irriguée (ha)."),
    Col("Surface_non_irriguee_ha", "Numeric", "Surface non irriguée.", formula="($Surface_totale_ha or 0) - ($Surface_irriguee_ha or 0)"),
    Col("Part_irriguee", "Numeric", "Part irriguée.", formula="($Surface_irriguee_ha / $Surface_totale_ha) if $Surface_totale_ha else None")]
    + meta_simple()))
T.append(Table("Filieres", "C. Économie agricole", "Filières aval du territoire.", cle="Code", formulaire="Filières", cols=[
    Col("Code", "Text", "Code.", required=True), Col("Libelle", "Text", "Libellé."), Col("Unite", "Text", "Unité de collecte (t, hl…)."),
    Col("Volume_collecte", "Numeric", "Volume collecté (unité)."), Col("Capacite_transformation", "Numeric", "Capacité de transformation."),
    Col("VA_par_unite", "Numeric", "Valeur ajoutée par unité (€)."), Col("Emplois_par_1000", "Numeric", "Emplois pour 1000 unités."),
    Col("Seuil_viabilite", "Numeric", "Seuil de viabilité (part de la collecte actuelle)."),
    Col("Niveau", "Choice", "Filière chiffrée par le modèle ou seulement décrite par l'animateur (partie 1 de l'analyse).",
        choices=["chiffrée par le modèle", "décrite"]),
    Col("Productions", "Text", "Productions concernées (cultures, ateliers d'élevage)."),
    Col("Operateurs", "Text", "Opérateurs aval (coopératives, négoces, transformateurs) : organismes, sans nom de personne."),
    Col("Lien_eau", "Choice", "Dépendance à l'irrigation.", choices=["forte", "moyenne", "faible", "à préciser"])] + meta_donnee("Filieres")))
T.append(Table("Economie_types", "C. Économie agricole", "Résultats économiques observés ou de référence par type.", formulaire="Références économiques", cols=[
    Col("Type_exploitation", "Ref", "Type.", ref="Types_exploitation"), Col("OTEX", "Text", "OTEX de référence."), Col("Annee", "Int", "Année."),
    Col("Produit", "Numeric", "Produit brut (€)."), Col("Charges", "Numeric", "Charges totales (€)."), Col("Marge_brute", "Numeric", "Marge brute (€)."),
    Col("EBE", "Numeric", "EBE (€)."), Col("Revenu_disponible", "Numeric", "Revenu disponible (€)."), Col("VA", "Numeric", "Valeur ajoutée (€)."),
    Col("Aides", "Numeric", "Aides (€)."), Col("Annuites", "Numeric", "Annuités (€)."), Col("UTA", "Numeric", "UTA.")] + meta_donnee("Economie_types")))
T.append(Table("Infrastructures", "C. Économie agricole", "Ouvrages et réseaux (retenues, réseaux collectifs, stations).", cle="Code", formulaire="Infrastructures", cols=[
    Col("Code", "Text", "Code.", required=True), Col("Nom", "Text", "Nom."),
    Col("Type", "Choice", "Type.", choices=["retenue de substitution", "retenue collinaire", "réseau collectif", "canal", "station de pompage", "REUT", "réalimentation", "autre"]),
    Col("Gestionnaire", "Text", "Gestionnaire."), Col("Capacite_m3", "Numeric", "Capacité (m³)."), Col("Volume_mobilisable_m3", "Numeric", "Volume mobilisable (m³)."),
    Col("Investissement_initial", "Numeric", "Investissement (€)."), Col("Annee_investissement", "Int", "Année."), Col("Duree_vie", "Int", "Durée de vie (ans)."),
    Col("Cout_fonctionnement_annuel", "Numeric", "€/an."), Col("Cout_energie", "Numeric", "€/an."), Col("Cout_renouvellement", "Numeric", "€/an."),
    Col("Financement_public", "Numeric", "Part financée par les aides (0-1)."), Col("Contribution_usagers", "Numeric", "Tarif ou contribution (€/m³).")]
    + meta_donnee("Infrastructures")))

# =============================================================================================
# D. Analyse
# =============================================================================================
T.append(Table("Sources", "D. Analyse", "Catalogue des sources de données.", national=True, cle="Code_source", cols=[
    Col("Code_source", "Text", "Code.", required=True), Col("Nom", "Text", "Nom."), Col("Organisme", "Text", "Producteur."),
    Col("Type_donnees", "Text", "Type de données."), Col("Lien", "Text", "Adresse."), Col("Periode_couverte", "Text", "Période."),
    Col("Echelle_geographique", "Text", "Échelle."), Col("Frequence_maj", "Text", "Fréquence."), Col("Format", "Text", "Format."),
    Col("Conditions_acces", "Text", "Licence, secret statistique."), Col("Date_derniere_maj", "Date", "Dernière mise à jour.")]))
T.append(Table("Indicateurs", "D. Analyse", "Catalogue national des indicateurs (résultats comparables entre PTGE).", national=True, cle="Code", cols=[
    Col("Code", "Text", "Code (identique au moteur TERRITEAU).", required=True), Col("Libelle", "Text", "Libellé."), Col("Definition", "Text", "Définition."),
    Col("Unite", "Text", "Unité."), Col("Sens", "Choice", "Plus = mieux ou moins = mieux.", choices=["plus", "moins"]), Col("Formule", "Text", "Formule ou renvoi au code."),
    Col("Thematique", "Text", "Thème."), Col("Sous_thematique", "Text", "Sous-thème."), Col("Echelle", "Text", "Bassin, sous-bassin, type, filière."),
    Col("Frequence", "Text", "Fréquence."), Col("Nature", "Choice", "Observé, simulé, calculé.", choices=["observé", "simulé", "calculé"]),
    Col("Source_prioritaire", "Text", "Source prioritaire."), Col("Methode_agregation", "Text", "Agrégation."),
    Col("Niveau_confidentialite", "Choice", "Public, restreint, confidentiel.", choices=["public", "restreint", "confidentiel"]), Col("Actif", "Bool", "Actif.")]))
T.append(Table("Hypotheses_ref", "D. Analyse", "Catalogue des hypothèses et valeurs nationales par défaut.", national=True, cle="Code", cols=[
    Col("Code", "Text", "Clé du moteur (ex. prix.mais_grain).", required=True), Col("Libelle", "Text", "Libellé."), Col("Categorie", "Text", "Catégorie."),
    Col("Definition", "Text", "Définition."), Col("Valeur_defaut", "Numeric", "Valeur par défaut."), Col("Unite", "Text", "Unité."),
    Col("Valeur_min", "Numeric", "Borne basse (sensibilité)."), Col("Valeur_max", "Numeric", "Borne haute."), Col("Source", "Ref", "Source.", ref="Sources"),
    Col("Source_detail", "Text", "Précision."), Col("Methode", "Text", "Méthode."),
    Col("Statut_donnee", "Choice", "Nature de la valeur par défaut.", choices=STATUT_DONNEE),
    Col("Niveau_confiance", "Choice", "Confiance.", choices=["élevée", "moyenne", "faible"]), Col("Horizon_application", "Text", "Horizon.")]))
T.append(Table("Referentiel_irrigation", "C. Économie agricole",
               "Référentiel de coûts de l'irrigation de la méthode app_cout_irrigation_v3 (SGPE) : matériel, accès à la ressource, "
               "redevances, énergie, références par culture. Une ligne par paramètre, avec sa source bibliographique. "
               "TERRITEAU lit ces valeurs à l'ouverture d'un PTGE (elles remplacent celles du fichier de l'application).",
               national=True, cle="Code", cols=[
    Col("Code", "Text", "Code stable : bloc.objet.paramètre (ex. equipement.Pivot.capex_ha).", required=True),
    Col("Bloc", "Choice", "Famille de paramètres.", choices=["matériel d'irrigation", "accès à la ressource", "redevance", "énergie", "culture"]),
    Col("Objet", "Text", "Équipement, type d'accès, agence, culture."), Col("Parametre", "Text", "Paramètre (clé du moteur)."),
    Col("Libelle", "Text", "Libellé."), Col("Valeur", "Numeric", "Valeur retenue."), Col("Unite", "Text", "Unité."),
    Col("Source", "Ref", "Source (catalogue Sources).", ref="Sources"), Col("Code_source", "Text", "Code de la source (copie stable)."),
    Col("Precision", "Text", "Détail du calcul, valeurs alternatives, anciennes valeurs."),
    Col("Usage_TERRITEAU", "Text", "Où la valeur intervient dans les calculs de TERRITEAU."),
    Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION), Col("Date_maj", "DateTime", "Dernière mise à jour.")]))
T.append(Table("Hypotheses", "D. Analyse", "Valeurs locales (PTGE renseigné) ou nationales retenues (PTGE vide). Les valeurs locales priment sans effacer les nationales.",
               ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE (vide = valeur nationale).", ref="PTGE"),
    Col("Hypothese_ref", "Ref", "Hypothèse du catalogue.", ref="Hypotheses_ref"), Col("Cle", "Text", "Clé du moteur (copie stable).", required=True),
    Col("Valeur_numerique", "Numeric", "Valeur."), Col("Valeur_texte", "Text", "Valeur non numérique."),
    Col("Instance", "Text", "Instance qui a validé."), Col("Date", "Date", "Date de la décision.")] + meta_donnee("Hypotheses", unite=True)))
T.append(Table("Leviers", "D. Analyse", "Catalogue national des leviers.", national=True, cle="Code", cols=[
    Col("Code", "Text", "Code (identique au moteur).", required=True), Col("Famille", "Text", "Famille."), Col("Libelle", "Text", "Libellé."),
    Col("Description", "Text", "Description."), Col("Effet_eau", "Text", "Effet sur l'eau."), Col("Effet_agronomique", "Text", "Effet agronomique."),
    Col("Effet_economique", "Text", "Effet économique."), Col("Financeurs", "Text", "Financeurs."), Col("Conditions", "Text", "Conditions."),
    Col("Parametres_defaut", "Text", "Paramètres, effets et coûts par défaut du moteur (JSON)."), Col("Source", "Ref", "Source.", ref="Sources"),
    Col("Source_detail", "Text", "Précision."), Col("Actif", "Bool", "Actif.")]))
T.append(Table("Leviers_valeurs", "D. Analyse", "Valeurs locales d'un levier (coût, effet, paramètre).", formulaire="Paramétrage d'un levier", cols=[
    Col("Levier", "Ref", "Levier.", ref="Leviers", required=True),
    Col("Bloc", "Choice", "Coût, effet ou paramètre.", choices=["couts", "effet", "parametres"]),
    Col("Cle_parametre", "Text", "Clé (ex. capex_m3).", required=True), Col("Valeur_numerique", "Numeric", "Valeur.")]
    + meta_donnee("Leviers_valeurs", unite=True)))
T.append(Table("Scenarios", "D. Analyse", "Scénarios enregistrés (référence, scénarios d'ANALYSE, variantes de séance). La référence n'est jamais écrasée.", cle="Code", cols=[
    Col("Code", "Text", "Code (S0 = référence, S1…, V1… variantes).", required=True), Col("Nom", "Text", "Nom."), Col("Description", "Text", "Description."),
    Col("Scenario_parent", "Ref", "Scénario dont il dérive.", ref="Scenarios"),
    Col("Origine", "Choice", "Origine.", choices=["ANALYSE", "séance AGORA", "import"]),
    Col("Statut_validation", "Choice", "Cycle de vie.", choices=["exploratoire", "proposé", "vérifié", "validé", "abandonné"]),
    Col("Ajustement_VP_pct", "Numeric", "Ajustement du volume prélevable (%)."), Col("Seance", "Ref", "Séance de création.", ref="Seances"),
    Col("Auteur", "Text", "Auteur."), Col("Date_creation", "DateTime", "Création."), Col("Date_modification", "DateTime", "Modification."),
    Col("Version_moteur", "Text", "Version du moteur TERRITEAU."), Col("Version_reference", "Text", "Empreinte des données et hypothèses utilisées."),
    Col("Identifiant_simulation", "Text", "Identifiant de la dernière simulation enregistrée."),
    Col("Definition_complete", "Text", "Définition complète au format du moteur (JSON) pour rejouer le scénario."),
    Col("Lien_TERRITEAU", "Text", "Ouvre le scénario dans l'application (droits vérifiés par l'application).", lien=True,
        formula='"https://territeau.planification.dev/ptge/" + ($PTGE.Code or "") + "?scenario=" + ($Code or "")')]))
NATURES_ACTION = ["économie d'eau", "mobilisation de stock existant", "nouveau stockage", "substitution", "solution fondée sur la nature",
                  "restauration des milieux", "connaissance et suivi", "gouvernance et animation", "autre"]
FINANCEURS = ["Agence de l'eau", "Région", "Département", "État", "FEADER", "autre fonds européen", "intercommunalité",
              "maître d'ouvrage", "usagers", "autre"]
T.append(Table("Programme_actions", "D. Analyse",
               "Programme d'actions adopté, lu dans les livrables (fiches-actions) : coûts, maîtres d'ouvrage, effets annoncés. "
               "Source du scénario « PTGE adopté » de TERRITEAU. Saisi « à vérifier ».", cle="Code", cols=[
    Col("Programme", "Text", "Programme (ex. PTGA Garonne Amont 2020-2025) : distingue un programme initial de sa révision.", required=True),
    Col("Code", "Text", "Numéro de la fiche-action (ex. C.1.3).", required=True), Col("Intitule", "Text", "Intitulé de l'action."),
    Col("Axe", "Text", "Axe ou volet du programme."), Col("Sous_axe", "Text", "Sous-axe."),
    Col("Nature", "Choice", "Nature de l'action (sert à la traduire dans le moteur).", choices=NATURES_ACTION),
    Col("Usage", "Choice", "Usage principalement concerné.", choices=["irrigation", "eau potable", "industrie", "hydroélectricité", "milieux", "tous usages"]),
    Col("Levier", "Ref", "Levier du moteur TERRITEAU correspondant (vide si aucun).", ref="Leviers"),
    Col("Type_catalogue", "Ref", "Type d'action du catalogue national.", ref="Catalogue_actions"),
    Col("Maitre_ouvrage", "Text", "Maître(s) d'ouvrage."), Col("Annee_debut", "Int", "Début."), Col("Annee_fin", "Int", "Fin."),
    Col("Cout_bas", "Numeric", "Coût, hypothèse basse (€ HT, sur la durée du programme)."),
    Col("Cout_haut", "Numeric", "Coût, hypothèse haute (€ HT)."),
    Col("Cout_fonctionnement_annuel", "Numeric", "Coût de fonctionnement annuel après le programme (€/an), s'il est connu."),
    Col("Economie_annuelle_m3", "Numeric", "Économie d'eau annuelle annoncée (m³ prélevés en moins)."),
    Col("Economie_etiage_m3", "Numeric", "Dont économie pendant l'étiage (m³)."),
    Col("Mobilisation_stock_m3", "Numeric", "Volume mobilisé sur la ressource (stocks, soutien d'étiage, substitution) (m³)."),
    Col("Reduction_deficit_m3", "Numeric", "Effet annoncé sur le déficit au point nodal (m³)."),
    Col("Point_nodal", "Ref", "Point nodal de l'effet annoncé.", ref="Points_nodaux"),
    Col("Avancement", "Choice", "Avancement.", choices=["prévu", "engagé", "réalisé", "abandonné", "piste à instruire"]),
    Col("Livrable", "Ref", "Livrable d'où l'action est tirée.", ref="Livrables"), Col("Page", "Text", "Page ou tableau."),
    Col("Cout_moyen", "Numeric", "Coût moyen (€ HT).", formula="(($Cout_bas or 0) + ($Cout_haut or $Cout_bas or 0)) / 2 if ($Cout_bas or $Cout_haut) else None")]
    + meta_donnee("Programme_actions")))
T.append(Table("Financements", "D. Analyse", "Plan de financement d'une action : un financeur par ligne (taux potentiel ou acquis).", cols=[
    Col("Action", "Ref", "Action du programme.", ref="Programme_actions", required=True),
    Col("Financeur", "Choice", "Financeur.", choices=FINANCEURS), Col("Nom_financeur", "Text", "Nom (ex. Département de la Haute-Garonne)."),
    Col("Taux", "Numeric", "Taux d'aide (0-1)."), Col("Montant", "Numeric", "Montant (€), s'il est connu."),
    Col("Nature_taux", "Choice", "Nature.", choices=["taux maximum potentiel", "taux retenu", "montant acquis"]),
    Col("Dispositif", "Text", "Dispositif d'aide (ex. AEAG 11e programme, PDR Midi-Pyrénées)."),
    Col("Grille", "Ref", "Ligne de la grille d'aide nationale utilisée.", ref="Grilles_aides")] + meta_donnee("Financements")))
T.append(Table("Financeurs_PTGE", "D. Analyse", "ARCHIVE (fusion D3 du 27/12/2026) : lignes reprises dans Acteurs_locaux (colonne Origine_financeur). Conservée en lecture jusqu'à validation ; l'application ne l'écrit plus.",
               cle="Nom", cols=[
    Col("Nom", "Text", "Organisme (ex. Agence de l'eau Adour-Garonne).", required=True),
    Col("Categorie", "Choice", "Catégorie de financeur.", choices=FINANCEURS),
    Col("Dispositif", "Text", "Dispositifs ou programmes mobilisables (ex. 12e programme, appel à projets)."),
    Col("Role", "Text", "Ce qu'il finance dans la démarche (étude, animation, investissements…).")] + meta_donnee("Financeurs_PTGE")))
DOMAINES_ACTION = ["irrigation", "agronomie", "stockage", "eau_potable", "industrie", "milieux", "gouvernance"]
T.append(Table("Catalogue_actions", "D. Analyse",
               "Catalogue national des types d'actions d'un PTGE, par domaine. Les leviers simulés par TERRITEAU y renvoient (colonne Levier) ; "
               "les actions d'un programme local s'y rattachent (Programme_actions.Type_catalogue).", national=True, cle="Code", cols=[
    Col("Code", "Text", "Code stable (ex. AEP_FUITES).", required=True), Col("Domaine", "Choice", "Domaine du catalogue.", choices=DOMAINES_ACTION),
    Col("Libelle", "Text", "Libellé court."), Col("Description", "Text", "Ce que recouvre l'action."),
    Col("Nature", "Choice", "Nature de l'action.", choices=NATURES_ACTION),
    Col("Usage", "Choice", "Usage concerné.", choices=["irrigation", "eau potable", "industrie", "hydroélectricité", "milieux", "tous usages"]),
    Col("Levier", "Ref", "Levier simulé par TERRITEAU (vide si l'action n'est pas encore simulée).", ref="Leviers"),
    Col("Effet_eau", "Text", "Effet attendu sur l'eau (qualitatif ; les valeurs chiffrées sont dans le levier ou l'action locale)."),
    Col("Effet_economique", "Text", "Effet économique attendu."),
    Col("Benefices_non_marchands", "Text", "Bénéfices non monétarisés (carbone, biodiversité, qualité de l'eau…), à noter dans l'analyse multicritère."),
    Col("Financeurs", "Text", "Financeurs habituels."), Col("Dispositifs", "Text", "Dispositifs d'aide habituels."),
    Col("Conditions", "Text", "Conditions de réussite ou d'éligibilité."),
    Col("Source", "Ref", "Source.", ref="Sources"), Col("Source_detail", "Text", "Précision sur la source."),
    Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION), Col("Actif", "Bool", "Proposé dans l'application.")]))
T.append(Table("Grilles_aides", "D. Analyse", "Grilles d'aide des financeurs (taux maximum par type d'action), pour bâtir les plans de financement.",
               national=True, cols=[
    Col("Financeur", "Choice", "Financeur.", choices=FINANCEURS), Col("Nom_financeur", "Text", "Nom (ex. Agence de l'eau Adour-Garonne)."),
    Col("Programme", "Text", "Programme ou règlement (ex. 12e programme 2025-2030).", required=True),
    Col("Bassin", "Choice", "Bassin (agences de l'eau).", choices=BASSINS), Col("Thematique", "Text", "Thématique ou ligne."),
    Col("Type_action", "Text", "Type d'action aidée."), Col("Nature_action", "ChoiceList", "Natures d'action concernées.", choices=NATURES_ACTION),
    Col("Beneficiaires", "Text", "Bénéficiaires éligibles."), Col("Taux_max", "Numeric", "Taux maximum (0-1)."),
    Col("Plafond", "Text", "Plafond ou assiette."), Col("Conditions", "Text", "Conditions d'éligibilité (zone, économie effective…)."),
    Col("Annee_debut", "Int", "Début de validité."), Col("Annee_fin", "Int", "Fin de validité."),
    Col("Source", "Ref", "Source.", ref="Sources"), Col("Source_detail", "Text", "Page, article de la délibération."),
    Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION, trigger='"à vérifier"')]))
T.append(Table("Scenario_leviers", "D. Analyse", "Leviers mobilisés par un scénario.", cols=[
    Col("Scenario", "Ref", "Scénario.", ref="Scenarios", required=True), Col("Levier", "Ref", "Levier.", ref="Leviers", required=True),
    Col("Adoption", "Numeric", "Taux d'adoption (0-1)."), Col("Aide", "Numeric", "Taux d'aide (0-1)."), Col("Deploiement", "Numeric", "Durée de déploiement (ans)."),
    Col("Date_debut", "Int", "Année de début."), Col("Parametres_complementaires", "Text", "Autres paramètres (JSON, non structurants).")]))
T.append(Table("Parametres_scenario", "D. Analyse", "Paramètres structurants d'un scénario (une ligne par paramètre).", cols=[
    Col("Scenario", "Ref", "Scénario.", ref="Scenarios", required=True), Col("Cle_parametre", "Text", "Clé (levier.paramètre ou paramètre global)."),
    Col("Valeur", "Numeric", "Valeur."), Col("Unite", "Text", "Unité."), Col("Source", "Ref", "Source.", ref="Sources"),
    Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION)]))
T.append(Table("Resultats", "D. Analyse", "Résultats des scénarios enregistrés (écrits par TERRITEAU).", cols=[
    Col("Scenario", "Ref", "Scénario.", ref="Scenarios", required=True), Col("Indicateur", "Ref", "Indicateur.", ref="Indicateurs", required=True),
    Col("Zone", "Text", "Bassin, code du sous-bassin, du type ou de la filière."), Col("Horizon", "Text", "Horizon (2050…)."),
    Col("Annee_type", "Choice", "Année type.", choices=["moyenne", "médiane", "sèche 1/5", "sèche 1/10"]), Col("Valeur", "Numeric", "Valeur."),
    Col("Unite", "Text", "Unité."), Col("Date_calcul", "DateTime", "Date du calcul."), Col("Identifiant_simulation", "Text", "Simulation."),
    Col("Version_moteur", "Text", "Version du moteur."), Col("Version_donnees", "Text", "Empreinte des données."), Col("Version_hypotheses", "Text", "Empreinte des hypothèses.")]))

# =============================================================================================
# E. Concertation
# =============================================================================================
T.append(Table("Seances", "E. Concertation", "Séances et ateliers AGORA.", cle="Code_seance", cols=[
    Col("Code_seance", "Text", "Code.", required=True), Col("Date", "Date", "Date."), Col("Type_atelier", "Text", "Type d'atelier."),
    Col("Objectif", "Text", "Objectif."), Col("Animateur", "Text", "Animateur."), Col("Participants", "Text", "Participants (organismes)."),
    Col("Notes", "Text", "Notes."), Col("CR_valide", "Bool", "Compte rendu validé."), Col("Date_validation", "Date", "Date de validation.")]))
T.append(Table("Seance_scenarios", "E. Concertation", "Scénarios présentés en séance.", cols=[
    Col("Seance", "Ref", "Séance.", ref="Seances"), Col("Scenario", "Ref", "Scénario.", ref="Scenarios"), Col("Ordre_affichage", "Int", "Ordre."),
    Col("Scenario_reference", "Bool", "Sert de référence à la comparaison.")]))
T.append(Table("Enjeux", "E. Concertation", "Enjeux du territoire.", cols=[
    Col("Code", "Text", "Code."), Col("Libelle", "Text", "Libellé.", required=True), Col("Description", "Text", "Description."),
    Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION), Col("Instance", "Text", "Instance."), Col("Date_validation", "Date", "Date.")]))
T.append(Table("Contestations", "E. Concertation", "Contestations d'hypothèses ou de scénarios.", formulaire="Proposition ou contestation", soumissions=True, cols=[
    Col("Seance", "Ref", "Séance.", ref="Seances"), Col("Hypothese", "Text", "Clé de l'hypothèse ou code du scénario contesté."), Col("Auteur", "Text", "Auteur."),
    Col("College", "Text", "Collège."), Col("Argument", "Text", "Argument."), Col("Valeur_proposee", "Numeric", "Valeur proposée."),
    Col("Source", "Text", "Source de la valeur proposée."), Col("Statut", "Choice", "Statut.", choices=["ouverte", "close", "rejetée"]),
    Col("Resolution", "Text", "Résolution."), Col("Date", "Date", "Date."),
    Col("Id_application", "Text", "Identifiant de la contestation dans TERRIT'EAU (territoire-numéro), pour la synchronisation sans doublon (D2).")]))
T.append(Table("Propositions", "E. Concertation", "Propositions et engagements.", cols=[
    Col("Titre", "Text", "Titre.", required=True), Col("Description", "Text", "Description."), Col("Porteur", "Text", "Porteur."), Col("Echeance", "Date", "Échéance."),
    Col("Conditions", "Text", "Conditions."), Col("Statut", "Choice", "Statut.", choices=["proposition", "engagement", "réalisé", "abandonné"]),
    Col("Scenario", "Ref", "Scénario.", ref="Scenarios"), Col("Seance", "Ref", "Séance.", ref="Seances"), Col("Date_creation", "Date", "Date."),
    Col("Id_application", "Text", "Identifiant de la proposition dans TERRIT'EAU (territoire-numéro), pour la synchronisation sans doublon (D2).")]))
T.append(Table("Decisions", "E. Concertation", "Décisions des instances.", cols=[
    Col("Objet", "Text", "Objet.", required=True), Col("Instance", "Text", "Instance."), Col("Date_decision", "Date", "Date."), Col("Decision", "Text", "Décision."),
    Col("Scenario_concerne", "Ref", "Scénario.", ref="Scenarios"), Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION),
    Col("Document_justificatif", "Ref", "Livrable justificatif.", ref="Livrables")]))
T.append(Table("Journal", "E. Concertation", "Historique des modifications (valeur avant/après), toutes origines.", ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE concerné (vide = national).", ref="PTGE"), Col("Date", "DateTime", "Date."), Col("Auteur", "Text", "Auteur."),
    Col("Action", "Text", "Action."), Col("Table_concernee", "Text", "Table."), Col("Identifiant_enregistrement", "Text", "Code ou identifiant de la ligne."),
    Col("Ancienne_valeur", "Text", "Valeur avant."), Col("Nouvelle_valeur", "Text", "Valeur après."), Col("Source", "Text", "Source de la nouvelle valeur."),
    Col("Motif", "Text", "Motif."), Col("Statut_avant", "Text", "Statut de validation avant."), Col("Statut_apres", "Text", "Statut de validation après."),
    Col("Origine", "Choice", "Origine.", choices=["Grist", "ANALYSE", "AGORA", "import", "synchronisation"])]))

# =============================================================================================
# F. Documents, imports, synchronisation
# =============================================================================================
T.append(Table("Fichiers_sources", "F. Documents et imports", "Fichiers sources (Excel RICA, études, pièces justificatives).", ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE (vide = fichier national).", ref="PTGE"), Col("Titre", "Text", "Titre.", required=True),
    Col("Categorie", "Choice", "Catégorie.", choices=["RICA", "étude", "arrêté", "données hydrologiques", "données agricoles", "autre"]),
    Col("Organisme_source", "Text", "Organisme."), Col("Annee", "Int", "Année."), Col("URL_stockage", "Text", "Emplacement dans le stockage sécurisé."),
    Col("Fichier", "Attachments", "Pièce jointe (fichiers légers)."), Col("Format", "Text", "Format."), Col("Date_import", "DateTime", "Date."),
    Col("Responsable", "Text", "Responsable."), Col("Statut_validation", "Choice", "Statut.", choices=STATUT_VALIDATION),
    Col("Donnees_extraites", "Bool", "Des données ont été extraites."), Col("Empreinte", "Text", "Empreinte SHA-256 du fichier."), Col("Commentaire", "Text", "Commentaire.")]))
T.append(Table("Imports", "F. Documents et imports", "Lots d'import contrôlés (aperçu puis validation).", ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE (vide = national).", ref="PTGE"), Col("Type_import", "Choice", "Type.", choices=["RICA", "volumes", "hypothèses", "leviers", "recensement", "autre"]),
    Col("Fichier_source", "Ref", "Fichier.", ref="Fichiers_sources"), Col("Date_import", "DateTime", "Date."), Col("Utilisateur", "Text", "Utilisateur."),
    Col("Statut", "Choice", "Statut.", choices=["aperçu", "validé", "intégré", "rejeté"]), Col("Nombre_lignes", "Int", "Lignes."),
    Col("Nombre_erreurs", "Int", "Erreurs."), Col("Rapport_controle", "Text", "Rapport de contrôle."), Col("Version_script", "Text", "Version du traitement."),
    Col("Date_validation", "DateTime", "Validation.")]))
T.append(Table("Synchronisations", "F. Documents et imports", "Journal des échanges entre Grist et TERRITEAU.", ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE.", ref="PTGE"), Col("Date", "DateTime", "Date."),
    Col("Sens", "Choice", "Sens.", choices=["Grist vers TERRITEAU", "TERRITEAU vers Grist"]), Col("Type_objet", "Text", "Objet."),
    Col("Identifiant_objet", "Text", "Identifiant."), Col("Statut", "Choice", "Statut.", choices=["ok", "erreur", "conflit", "reprise"]),
    Col("Erreur", "Text", "Erreur."), Col("Nombre_enregistrements", "Int", "Enregistrements."), Col("Version_donnees", "Text", "Version.")]))
T.append(Table("Etat_application", "F. Documents et imports", "État interne de TERRIT'EAU par territoire (valeurs saisies, variantes, statuts des hypothèses), en JSON ; repris du document « registres des projets » (D2, 28/12/2026). Réservé au SGPE et au compte technique.",
               ptge=False, cols=[
    Col("Territoire", "Text", "Identifiant du jeu de données TERRIT'EAU (garonne_amont, isle, loire_rhone_alpes…)."),
    Col("Contenu", "Text", "Registre de l'application (JSON) : ne pas modifier à la main."),
    Col("Mis_a_jour", "Text", "Date de la dernière écriture (AAAA-MM-JJ HH:MM)."), Col("Version", "Int", "Nombre d'entrées du journal du registre."),
    Col("Origine", "Text", "Provenance de la ligne (application, ou copie du document « registres »).")]))
T.append(Table("Soumissions", "F. Documents et imports", "Saisies des formulaires publics, à vérifier avant intégration (jamais de modification directe des données validées).",
               ptge=False, cols=[
    Col("PTGE", "Ref", "PTGE déclaré (à contrôler).", ref="PTGE"), Col("Formulaire", "Text", "Formulaire d'origine."),
    Col("Table_cible", "Text", "Table à alimenter."), Col("Contenu", "Text", "Contenu saisi (JSON)."), Col("Auteur", "Text", "Auteur déclaré."),
    Col("Email", "Text", "E-mail déclaré."), Col("Date", "DateTime", "Date."),
    Col("Statut", "Choice", "Statut.", choices=["à vérifier", "intégrée", "rejetée"]), Col("Controle", "Text", "Résultat du contrôle.")]))

# =============================================================================================
# G. Ajouts du 23/12/2026 (refonte de l'ergonomie), rétro-documentés depuis le Grist réel le 27/12/2026
#    (instantané : referentiel_grist/instantanes/grist_reel_colonnes.json). Ne pas modifier sans mettre à jour le Grist.
# =============================================================================================
T.append(Table('Suivi_indicateurs', 'G. Suivi et animation', "Valeurs de suivi des indicateurs (réalisation, résultats, impacts) par PTGE et par année, avec le contexte hydrologique de l'année.", cols=[
    Col('Indicateur', 'Ref', 'Indicateur du catalogue national (niveau réalisation, résultats ou impacts).', ref='Indicateurs'),
    Col('Niveau', 'Text', "Niveau de l'indicateur (repris du catalogue).", formula='$Indicateur.Niveau'),
    Col('Action', 'Ref', "Action du programme suivie. Vide pour un indicateur de résultat ou d'impact à l'échelle du PTGE.", ref='Programme_actions'),
    Col('Point_nodal', 'Ref', "Station de mesure pour un indicateur d'impact (débit, jours sous DOE).", ref='Points_nodaux'),
    Col('Annee', 'Int', "Année (ou campagne d'étiage) à laquelle se rapporte la valeur.", label='Année'),
    Col('Valeur', 'Numeric', "Valeur mesurée ou estimée pour l'année."),
    Col('Unite', 'Text', 'Unité (reprise du catalogue).', label='Unité', formula='$Indicateur.Unite'),
    Col('Nature_valeur', 'Choice', "Distinguer prévision, valeur mesurée et estimation (ex. économie d'eau estimée ou mesurée).", label='Nature de la valeur', choices=['prévision', 'mesurée', 'estimée']),
    Col('Valeur_initiale', 'Numeric', 'Valeur de référence avant le programme (à renseigner une fois, sur la première ligne).'),
    Col('Annee_initiale', 'Int', 'Année ou période de la valeur initiale.', label='Année initiale'),
    Col('Cible', 'Numeric', 'Valeur cible fixée par le programme, si elle existe.'),
    Col('Annee_cible', 'Int', 'Échéance de la cible.', label='Année cible'),
    Col('Contexte_annee', 'Choice', "Hydrologie de l'année : une année sèche peut masquer des progrès, une année humide donner l'illusion d'un retour à l'équilibre.", label="Contexte de l'année", choices=['humide', 'normale', 'sèche', 'très sèche', 'non qualifiée'], options={'choiceOptions': {'humide': {'textColor': '#0B3B6E', 'fillColor': '#DCEBFB'}, 'normale': {'textColor': '#3F3F46', 'fillColor': '#ECECEF'}, 'sèche': {'textColor': '#6B4E00', 'fillColor': '#FFF1C2'}, 'très sèche': {'textColor': '#7A1F1F', 'fillColor': '#FBE3E3'}, 'non qualifiée': {'textColor': '#3F3F46', 'fillColor': '#FFFFFF'}}}),
    Col('Commentaire', 'Text', 'Interprétation, temps de réponse attendu (ex. nappe : 5 à 10 ans).', options={'wrap': True}),
    Col('Source', 'Ref', 'Source de référence (table Sources).', ref='Sources'),
    Col('Source_detail', 'Text', 'Précision sur la source (page, tableau, contact).', label='Source détail'),
    Col('Statut_validation', 'Choice', "Décision de l'instance. « à vérifier » par défaut à la création.", choices=['proposé', 'en cours', 'validé', 'contesté', 'à vérifier', 'obsolète', 'rejeté'], trigger='"à vérifier"'),
    Col('Date_maj', 'DateTime:UTC', 'Dernière modification.', trigger='NOW()'),
    Col('Auteur', 'Text', 'Organisme qui a saisi la valeur.'),
]))
T.append(Table('Fil_infeau', 'G. Suivi et animation', "Fil d'information du réseau (masqué de la navigation principale depuis le 27/12/2026 : Gest'eau reste le lieu des échanges).", ptge=False, cols=[
    Col('Date', 'DateTime:UTC', 'Date de publication (automatique).', trigger='NOW()'),
    Col('PTGE', 'Ref', "PTGE qui publie. Vide = message national (SGPE, services de l'État, Gest'eau).", label='PTGE émetteur', ref='PTGE'),
    Col('Emetteur', 'Text', 'Organisme émetteur (ex. EPTB, SGPE). Pas de nom de personne.', label='Émetteur'),
    Col('Type', 'Choice', 'Type de message.', choices=['actualité', 'question au réseau', "retour d'expérience", 'événement ou webinaire', 'appel à projets', 'document ou outil', 'réglementation']),
    Col('Titre', 'Text', 'Titre court.'),
    Col('Texte', 'Text', 'Message (quelques lignes).', options={'wrap': True}),
    Col('Lien', 'Text', "Lien vers la source (Gest'eau, agence de l'eau, document).", lien=True),
    Col('Pieces_jointes', 'Attachments', 'Document joint.', label='Pièces jointes'),
    Col('Themes', 'ChoiceList', 'Thèmes, pour filtrer.', label='Thèmes', choices=['données', 'concertation', 'économie', 'financement', 'agronomie', 'stockage et substitution', 'REUT', 'suivi', 'réglementation', 'climat']),
    Col('Diffusion', 'Choice', "Qui voit le message : tout le réseau ; les PTGE du même bassin ; les membres du PTGE ; ou seulement les services de l'État (DGPE, SGPE, DDT, DREAL, agences ayant accès au PTGE). L'auteur voit toujours ses messages.", choices=['mon PTGE', 'mon bassin', 'tout le réseau', "services de l'État uniquement"], trigger='"tout le réseau"'),
    Col('Bassin', 'Choice', 'Bassin concerné (pour la diffusion « mon bassin »). Renseigné automatiquement si un PTGE émetteur est choisi.', choices=['Adour-Garonne', 'Loire-Bretagne', 'Rhin-Meuse', 'Rhône-Méditerranée', 'Corse', 'Seine-Normandie', 'Artois-Picardie', 'Outre-mer'], trigger='$PTGE.Bassin if $PTGE else value'),
    Col('En_reponse_a', 'Ref', 'Message auquel celui-ci répond.', label='En réponse à', ref='Fil_infeau'),
    Col('Email_auteur', 'Text', 'Compte qui a créé le message (automatique) : sert aux droits de modification. Non affiché dans les vues.', label='Compte auteur', trigger='user.Email'),
    Col('Epingle', 'Bool', 'Message épinglé en tête (SGPE).', label='Épinglé'),
    Col('Diffusable_public', 'Bool', "À cocher par l'auteur si le message peut être repris hors du Grist (lettre d'information, site Gest'eau, élus, participants). Les messages cochés figurent dans la vue « Export public ». Jamais pour un message « services de l'État uniquement ».", label='Diffusable hors du Grist', options={'widget': 'Switch'}),
]))
T.append(Table('Acteurs_locaux', 'G. Suivi et animation', "Annuaire des organismes du PTGE (aucun nom de personne : organismes, rôles, coordonnées fonctionnelles).", cols=[
    Col('Organisme', 'Text', 'Organisme (ex. DDT de la Haute-Garonne). Aucun nom de personne.'),
    Col('Service', 'Text', 'Service ou fonction (ex. service eau et risques). Aucun nom de personne.'),
    Col('College', 'Choice', 'Collège de concertation.', label='Collège', choices=['État et établissements publics', 'collectivités et syndicats', 'profession agricole', 'autres usagers', 'associations', 'financeurs', "bureaux d'études et experts"]),
    Col('Roles', 'ChoiceList', 'Rôles dans la démarche.', label='Rôles dans le PTGE', choices=['structure porteuse', 'animation', 'comité de pilotage', 'CLE', "maître d'ouvrage", 'financeur', 'financeur potentiel', 'service instructeur', 'OUGC', "gestionnaire d'ouvrage", 'appui technique', "bureau d'études"]),
    Col('Contact_fonctionnel', 'Text', 'Boîte générique, standard ou formulaire de contact. Jamais une adresse nominative.'),
    Col('Site', 'Text', "Site internet de l'organisme.", lien=True),
    Col('Actif', 'Bool', "Décocher quand l'organisme ne participe plus (on ne supprime pas).", trigger='True'),
    Col('Source_detail', 'Text', "D'où vient l'information (page web, fiche Gest'eau, arrêté).", label='Source'),
    Col('Statut_validation', 'Choice', "« à vérifier » par défaut ; l'animateur confirme.", choices=['proposé', 'en cours', 'validé', 'contesté', 'à vérifier', 'obsolète', 'rejeté'], trigger='"à vérifier"'),
    Col('Date_maj', 'DateTime:UTC', 'Dernière modification.', trigger='NOW()'),
    Col('Commentaire', 'Text', 'Commentaire libre (sans donnée personnelle).', options={'wrap': True}),
    # Fusion D3 du 27/12/2026 : les financeurs (ex-Financeurs_PTGE) sont des organismes de l'annuaire à rôle « financeur »
    # (participation confirmée) ou « financeur potentiel ». Un financeur n'est pas un financement (table Financements).
    Col('Categorie_financeur', 'Choice', "Pour un organisme à rôle « financeur » ou « financeur potentiel ».", label='Catégorie de financeur', choices=FINANCEURS),
    Col('Dispositifs_financement', 'Text', "Programmes ou dispositifs d'aide mobilisables.", label='Dispositifs de financement', options={'wrap': True}),
    Col('Statut_donnee', 'Choice', 'Nature de l’information.', label='Statut de la donnée', choices=STATUT_DONNEE),
    Col('Annee_reference', 'Int', "Année de l'information.", label='Année de référence'),
    Col('Origine_financeur', 'Int', "Identifiant de la ligne d'origine dans Financeurs_PTGE (traçabilité de la fusion D3).", label='Ancienne ligne Financeurs_PTGE'),
]))
T.append(Table('Parametres_alertes', 'G. Suivi et animation', "Paramètres des points d'attention (seuils non validés ; ce ne sont pas des notes de performance).", national=True, cols=[
    Col('Code', 'Text', "Code stable de l'alerte (utilisé par les formules)."),
    Col('Libelle', 'Text', "Ce que signale l'alerte.", label='Libellé'),
    Col('Portee', 'Choice', "Affichée à l'animateur (PTGE) ou dans la vue nationale.", label='Portée', choices=['PTGE', 'national']),
    Col('Seuil', 'Numeric', 'Valeur de déclenchement (paramétrable).'),
    Col('Unite', 'Text', 'Unité du seuil.', label='Unité'),
    Col('Donnee_declenchante', 'Text', "Table et colonne qui déclenchent l'alerte.", label='Donnée déclenchante', options={'wrap': True}),
    Col('Action_a_examiner', 'Text', "Ce qu'il est suggéré de regarder. Une alerte est un point d'attention, pas une note.", label='Action à examiner', options={'wrap': True}),
    Col('Limites', 'Text', "Ce que l'alerte ne dit pas (fiabilité des données sources).", options={'wrap': True}),
    Col('Actif', 'Bool', "Décocher pour désactiver l'alerte.", label='Active'),
]))
T.append(Table('Tableau_bord_PTGE', 'G. Suivi et animation', "Une ligne par PTGE, entièrement calculée (lecture seule hors SGPE) ; alimente l'Accueil et la vue nationale.", ptge=False, cols=[
    Col('PTGE', 'Ref', 'Une ligne par PTGE. Seule colonne saisie ; tout le reste est calculé. À ajouter quand un PTGE est créé.', ref='PTGE'),
    Col('Code', 'Text', '', formula='$PTGE.Code'),
    Col('Nom', 'Text', '', formula='$PTGE.Nom'),
    Col('Bassin', 'Text', '', formula='$PTGE.Bassin'),
    Col('Regions', 'Text', '', label='Régions', formula='", ".join($PTGE.Regions or [])'),
    Col('Departement_pilote', 'Text', '', label='Département pilote', formula='$PTGE.Departement_pilote'),
    Col('Structure_porteuse', 'Text', '', formula='$PTGE.Structure_porteuse'),
    Col('Etat', 'Text', '', label="État (Gest'eau)", formula='$PTGE.Etat'),
    Col('Annee_emergence', 'Int', '', label="Année d'émergence", formula='$PTGE.Annee_emergence'),
    Col('Annee_adoption', 'Int', '', label="Année d'adoption", formula='$PTGE.Annee_adoption'),
    Col('Lien_fiche', 'Text', '', label="Fiche Gest'eau", lien=True, formula='$PTGE.Lien_fiche'),
    Col('Prochaine_seance', 'Text', 'Prochaine séance enregistrée dans Seances (date future).', label='Prochaine séance', formula='s = sorted([x for x in Seances.lookupRecords(PTGE=$PTGE.id) if x.Date and x.Date >= TODAY()], key=lambda x: x.Date)\nif not s:\n  return ""\nx = s[0]\nreturn x.Date.strftime("%d/%m/%Y") + " – " + (x.Type_atelier or x.Objectif or "séance")'),
    Col('Derniere_decision', 'Text', '', label='Dernière décision', formula='d = sorted([x for x in Decisions.lookupRecords(PTGE=$PTGE.id) if x.Date_decision], key=lambda x: x.Date_decision)\nif not d:\n  return ""\nx = d[-1]\nreturn x.Date_decision.strftime("%d/%m/%Y") + " – " + (x.Objet or "") + ((" (" + x.Instance + ")") if x.Instance else "")'),
    Col('Nb_actions', 'Int', 'Actions du programme (hors versions obsolètes ou rejetées).', label='Actions', formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté")])'),
    Col('Nb_realisees', 'Int', '', label='Réalisées', formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement == "réalisé"])'),
    Col('Nb_engagees', 'Int', '', label='Engagées', formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement == "engagé"])'),
    Col('Nb_prevues', 'Int', '', label='Prévues ou à instruire', formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement in ("prévu", "piste à instruire", None, "")])'),
    Col('Cout_programme', 'Numeric', 'Somme des coûts moyens (hors actions abandonnées). Montant programmé, à distinguer des montants demandés et acquis.', label='Coût programmé (€)', options={'numMode': 'decimal', 'maxDecimals': 0}, formula='sum(a.Cout_moyen or 0 for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté", ) and a.Avancement != "abandonné")'),
    Col('Part_acquise', 'Numeric', 'Part du coût programmé couverte par des financements acquis.', options={'numMode': 'percent', 'maxDecimals': 0}, formula='acts = [a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement != "abandonné" and a.Cout_moyen]\nc = sum(a.Cout_moyen for a in acts)\nif not c:\n  return None\nreturn sum(a.Cout_moyen * (a.Part_acquise or 0) for a in acts) / c'),
    Col('Part_demandee', 'Numeric', '', label='Part demandée', options={'numMode': 'percent', 'maxDecimals': 0}, formula='acts = [a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement != "abandonné" and a.Cout_moyen]\nc = sum(a.Cout_moyen for a in acts)\nif not c:\n  return None\nreturn sum(a.Cout_moyen * (a.Part_demandee or 0) for a in acts) / c'),
    Col('Nb_etat_fin_a_renseigner', 'Int', '', label="Actions dont l'état du financement est à renseigner", formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Etat_financement == "état à renseigner"])'),
    Col('Nb_alertes_financement', 'Int', 'Actions non réalisées sans financement mobilisable ou sans financeur identifié.', label='Actions sans financement', formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Alerte_financement])'),
    Col('Part_cout_sans_financement', 'Numeric', '', label='Part du coût sans financement', options={'numMode': 'percent', 'maxDecimals': 0}, formula='if not $Cout_programme:\n  return None\nreturn sum(a.Cout_moyen or 0 for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Alerte_financement) / $Cout_programme'),
    Col('Nb_engagements_echus', 'Int', "Engagements dont l'échéance est passée et qui ne sont pas marqués réalisés.", label='Engagements échus', formula='len([p for p in Propositions.lookupRecords(PTGE=$PTGE.id) if p.Statut == "engagement" and p.Echeance and p.Echeance < TODAY()])'),
    Col('Nb_engagements_ouverts', 'Int', '', label='Engagements en cours', formula='len(Propositions.lookupRecords(PTGE=$PTGE.id, Statut="engagement"))'),
    Col('Nb_contestations', 'Int', '', label='Contestations ouvertes', formula='len(Contestations.lookupRecords(PTGE=$PTGE.id, Statut="ouverte"))'),
    Col('Nb_donnees_a_verifier', 'Int', 'Valeurs saisies (formulaires, imports) encore « à vérifier » dans les tables de données du PTGE.', label='Données à vérifier', formula='tables = [Volumes, Types_exploitation, Economie_types, Infrastructures, Filieres, Leviers_valeurs, Suivi_indicateurs]\nreturn sum(len(t.lookupRecords(PTGE=$PTGE.id, Statut_validation="à vérifier")) for t in tables)'),
    Col('Renseignement_pct', 'Numeric', '', label='Blocs de données renseignés (%)', formula='$PTGE.Renseignement_pct'),
    Col('Nb_livrables', 'Int', '', label='Livrables', formula='$PTGE.Nb_livrables'),
    Col('Nb_acteurs', 'Int', '', label="Acteurs dans l'annuaire", formula='len(Acteurs_locaux.lookupRecords(PTGE=$PTGE.id, Actif=True))'),
    Col('Dernier_resultat', 'Text', '', label='Dernier indicateur de résultat', formula='r = sorted([x for x in Suivi_indicateurs.lookupRecords(PTGE=$PTGE.id) if x.Niveau == "résultats" and x.Annee and x.Valeur is not None], key=lambda x: x.Annee)\nif not r:\n  return ""\nx = r[-1]\nt = "%s : %s %s (%s%s)" % (x.Indicateur.Libelle, round(x.Valeur, 2), x.Unite or "", x.Annee, (", année " + x.Contexte_annee) if x.Contexte_annee else "")\nif x.Cible is not None:\n  t += " – cible %s" % round(x.Cible, 2)\nreturn t'),
    Col('Dernier_impact', 'Text', '', label="Dernier indicateur d'impact", formula='r = sorted([x for x in Suivi_indicateurs.lookupRecords(PTGE=$PTGE.id) if x.Niveau == "impacts" and x.Annee and x.Valeur is not None], key=lambda x: x.Annee)\nif not r:\n  return ""\nx = r[-1]\nt = "%s : %s %s (%s%s)" % (x.Indicateur.Libelle, round(x.Valeur, 2), x.Unite or "", x.Annee, (", année " + x.Contexte_annee) if x.Contexte_annee else "")\nif x.Cible is not None:\n  t += " – cible %s" % round(x.Cible, 2)\nreturn t'),
    Col('Derniere_mise_a_jour', 'Date', "Date de modification la plus récente parmi les données du PTGE. Une donnée ancienne n'est pas fausse : cette date sert à situer l'actualisation.", label='Dernière mise à jour', options={'dateFormat': 'DD-MM-YYYY', 'isCustomDateFormat': False}, formula='d = []\nfor t in [Volumes, Programme_actions, Financements, Suivi_indicateurs, Acteurs_locaux, Livrables, Hypotheses, Types_exploitation, Financeurs_PTGE]:\n  d += [r.Date_maj for r in t.lookupRecords(PTGE=$PTGE.id) if r.Date_maj]\nif $PTGE.Date_derniere_synchronisation:\n  d.append($PTGE.Date_derniere_synchronisation)\nreturn max(d).date() if d else None'),
    Col('Alertes', 'Text', "Points d'attention calculés à partir de Parametres_alertes (code|texte, une ligne par alerte). Ce ne sont pas des notes de performance.", label="Points d'attention", options={'wrap': True}, formula='def P(code):\n  p = Parametres_alertes.lookupOne(Code=code)\n  return p if p and p.Actif else None\nl = []\nan = TODAY().year\np = P("FIN")\nif p and $Nb_alertes_financement >= (p.Seuil or 1):\n  l.append("FIN|%d action(s) sans financement mobilisable" % $Nb_alertes_financement)\np = P("ENG")\nif p and $Nb_engagements_echus >= (p.Seuil or 1):\n  l.append("ENG|%d engagement(s) arrivé(s) à échéance sans être réalisé(s)" % $Nb_engagements_echus)\np = P("VERIF")\nif p and $Nb_donnees_a_verifier >= (p.Seuil or 1):\n  l.append("VERIF|%d donnée(s) « à vérifier »" % $Nb_donnees_a_verifier)\np = P("CONTEST")\nif p and $Nb_contestations >= (p.Seuil or 1):\n  l.append("CONTEST|%d contestation(s) ouverte(s)" % $Nb_contestations)\np = P("REVISION")\nif p and $PTGE.Annee_revision_prevue and $PTGE.Annee_revision_prevue <= an and $Etat != "révision":\n  l.append("REVISION|Révision prévue en %d, non engagée dans Gest\'eau" % $PTGE.Annee_revision_prevue)\np = P("DUREE")\nif p and $Etat in ("émergence", "état des lieux et diagnostic", "élaboration") and $Annee_emergence and an - $Annee_emergence > (p.Seuil or 4):\n  l.append("DUREE|Démarche engagée en %d, programme non adopté (%d ans)" % ($Annee_emergence, an - $Annee_emergence))\np = P("PARTFIN")\nif p and $Part_cout_sans_financement is not None and $Part_cout_sans_financement > (p.Seuil or 0.3):\n  l.append("PARTFIN|%d %% du coût programmé sans financement identifié" % round(100 * $Part_cout_sans_financement))\np = P("MAJ")\nif p and $Derniere_mise_a_jour and (TODAY() - $Derniere_mise_a_jour).days > (p.Seuil or 365):\n  l.append("MAJ|Aucune mise à jour depuis le %s" % $Derniere_mise_a_jour.strftime("%d/%m/%Y"))\nreturn "\\n".join(l)'),
    Col('Nb_alertes', 'Int', '', label="Nombre de points d'attention", formula='len([x for x in ($Alertes or "").split("\\n") if x])'),
    Col('Nb_messages_fil', 'Int', "Nombre de messages publiés par ce PTGE dans le fil d'inf'eau (hors messages réservés aux services de l'État).", label='Messages publiés dans le fil', formula='len([m for m in Fil_infeau.lookupRecords(PTGE=$PTGE) if m.Diffusion != "services de l\'État uniquement"])'),
    Col('Derniere_actualite', 'Text', "Date et titre du dernier message publié par ce PTGE (hors messages réservés aux services de l'État, consultables dans le fil).", label='Dernière actualité du fil', options={'wrap': True}, formula='ms = sorted([m for m in Fil_infeau.lookupRecords(PTGE=$PTGE) if m.Diffusion != "services de l\'État uniquement" and m.Titre], key=lambda m: m.Date or 0, reverse=True)\nif not ms:\n  return ""\nm = ms[0]\nreturn (m.Date.strftime("%d/%m/%Y") + " – " if m.Date else "") + m.Titre'),
]))

# colonnes ajoutées le 23/12/2026 à des tables existantes
_AJOUTS_2312 = {
    'PTGE': [
        Col('Annee_emergence', 'Int', "Calculée : première année lue dans Date_emergence (texte Gest'eau, inchangé). Vide si aucune année lisible.", label="Année d'émergence", formula='import re\nm = re.search(r"(19|20)\\d\\d", $Date_emergence or "")\nreturn int(m.group(0)) if m else None'),
        Col('Annee_adoption', 'Int', "Calculée : première année à 4 chiffres lue dans Date_adoption (texte Gest'eau), à défaut année de Date_validation. Vide si aucune n'est lisible.", label="Année d'adoption", formula='import re\nt = $Date_adoption or ""\nm = re.search(r"(19|20)\\d\\d", t)\nif m:\n  return int(m.group(0))\nif $Date_validation:\n  return $Date_validation.year\nreturn None'),
        Col('Annee_revision_prevue', 'Int', "Année de révision prévue du programme (saisie par l'animateur ou reprise d'un document source).", label='Année de révision prévue'),
        Col('Qualite_dates', 'Choice', "Calculée : indique si les dates d'émergence et d'adoption sont lisibles. Les alertes de durée ne portent que sur les dates lisibles.", label='Qualité des dates', choices=['dates lisibles', 'dates partielles', 'dates absentes'], formula='e = bool($Annee_emergence)\na = bool($Annee_adoption)\nadopte = $Etat in ("validé", "mise en œuvre", "révision", "achevé")\nif e and (a or not adopte):\n  return "dates lisibles"\nif e or a:\n  return "dates partielles"\nreturn "dates absentes"'),
        Col('Source_perimetre', 'Text', 'Origine et méthode des valeurs Régions, Départements, Surface et Nombre de communes, quand elles ont été calculées et non saisies par le PTGE.', label='Source des données de périmètre', options={'wrap': True}),
        Col('Dans_tableau_bord', 'Bool', "Calculé : faux si le PTGE n'a pas encore sa ligne dans Tableau_bord_PTGE (il n'apparaît alors ni à l'Accueil ni dans la vue nationale). La ligne est ajoutée par l'import Gest'eau (construire.py) ou à la main depuis la page Administration.", label='Présent dans le tableau de bord', formula='bool(Tableau_bord_PTGE.lookupOne(PTGE=$id))'),
    ],
    'Utilisateurs': [
        Col('Bassins', 'ChoiceList', "Calculé : bassins des PTGE que la personne peut lire. Sert à la diffusion « mon bassin » du fil d'inf'eau.", choices=['Adour-Garonne', 'Loire-Bretagne', 'Rhin-Meuse', 'Rhône-Méditerranée', 'Corse', 'Seine-Normandie', 'Artois-Picardie', 'Outre-mer'], formula='ids = set(getattr(x, "id", x) for x in ($PTGE_lecture or []))\nreturn sorted(set(p.Bassin for p in PTGE.lookupRecords() if p.id in ids and p.Bassin))'),
    ],
    'Indicateurs': [
        Col('Niveau', 'Choice', "réalisation : les actions sont-elles engagées ou terminées ? résultats : usages, prélèvements ou pratiques ont-ils évolué ? impacts : état quantitatif de la ressource et des milieux. résultat de scénario : valeur calculée par TERRIT'EAU sur un scénario, non mesurée.", choices=['réalisation', 'résultats', 'impacts', 'résultat de scénario']),
    ],
    'Scenarios': [
        Col('Version_diagnostic', 'Ref', 'Livrable de diagnostic (version validée) sur lequel repose le scénario.', label='Version du diagnostic', ref='Livrables'),
        Col('Sources_donnees', 'RefList', 'Sources des données utilisées (table Sources).', label='Sources des données', ref='Sources'),
        Col('Hypotheses_climat', 'Text', 'Référence climatique et horizon (ex. TRACC +2,7 °C, horizon 2050).', label='Hypothèses climatiques', options={'wrap': True}),
        Col('Hypotheses_socioeco', 'Text', 'Prix, charges, assolements, démographie, évolution des usages retenus.', label='Hypothèses socio-économiques', options={'wrap': True}),
        Col('Modeles_methodes', 'ChoiceList', 'Modèles et méthodes ayant produit les résultats.', label='Modèles et méthodes', choices=["bilan TERRIT'EAU", 'MAELIA', 'OPTIRRIG', 'étude HMUC', 'étude volumes prélevables', 'modèle hydrogéologique', 'analyse coûts-bénéfices', 'analyse multicritère', 'autre']),
        Col('Incertitudes', 'Text', 'Principales incertitudes et limites à rappeler en séance.', label='Incertitudes et limites', options={'wrap': True}),
        Col('Instance_validation', 'Text', 'Instance ayant validé le scénario (comité de pilotage, CLE…).', label='Instance de validation'),
        Col('Date_validation', 'Date', "Date de la validation par l'instance.", label='Date de validation', options={'dateFormat': 'DD-MM-YYYY', 'isCustomDateFormat': False}),
        Col('Fiche_tracabilite', 'Text', 'Synthèse lisible (calculée) : diagnostic, sources, hypothèses, modèles, résultats, incertitudes, statut. Les éléments absents sont signalés « non renseigné ».', label='Fiche de traçabilité', options={'wrap': True}, formula='manque = "non renseigné"\nl = []\nl.append("Diagnostic : " + ($Version_diagnostic.Titre if $Version_diagnostic else manque))\nl.append("Sources : " + (", ".join(s.Code_source for s in $Sources_donnees) if $Sources_donnees else manque))\nl.append("Climat : " + ($Hypotheses_climat or manque))\nl.append("Socio-économie : " + ($Hypotheses_socioeco or manque))\nl.append("Modèles : " + (", ".join($Modeles_methodes) if $Modeles_methodes else manque))\nnres = len(Resultats.lookupRecords(Scenario=$id))\nl.append("Résultats enregistrés : " + str(nres))\nl.append("Incertitudes : " + ($Incertitudes or manque))\nd = $Date_validation.strftime("%d/%m/%Y") if $Date_validation else ""\nl.append("Statut : " + ($Statut_validation or manque) + ((" (" + ($Instance_validation or "instance ?") + ", " + d + ")") if $Statut_validation == "validé" else ""))\nreturn "\\n".join(l)'),
    ],
    'Programme_actions': [
        Col('Porteur', 'Text', "Structure qui pilote l'action et en rend compte au PTGE (peut différer du maître d'ouvrage qui la réalise)."),
        Col('Part_acquise', 'Numeric', "Part du coût moyen couverte par des financements « acquis » (montant, ou taux × coût moyen si le montant est vide). Vide si le coût n'est pas connu.", options={'numMode': 'percent', 'maxDecimals': 0}, formula='c = $Cout_moyen\nif not c:\n  return None\nm = 0\nfor f in Financements.lookupRecords(Action=$id, Etat="acquis"):\n  m += f.Montant if f.Montant else (f.Taux or 0) * c\nreturn min(m / c, 1.0)'),
        Col('Part_demandee', 'Numeric', 'Part du coût moyen couverte par des financements « demandé » (en attente de décision).', label='Part demandée', options={'numMode': 'percent', 'maxDecimals': 0}, formula='c = $Cout_moyen\nif not c:\n  return None\nm = 0\nfor f in Financements.lookupRecords(Action=$id, Etat="demandé"):\n  m += f.Montant if f.Montant else (f.Taux or 0) * c\nreturn min(m / c, 1.0)'),
        Col('Etat_financement', 'Choice', 'Calculé depuis Financements (hors refus) : aucun financeur identifié ; état à renseigner (une ligne sans état) ; sans financement mobilisable (tout « à rechercher ») ; financé (part acquise ≥ 99 %) ; partiellement financé ; en attente de décision.', label='État du financement', choices=['financé', 'partiellement financé', 'en attente de décision', 'sans financement mobilisable', 'état à renseigner', 'aucun financeur identifié'], options={'choiceOptions': {'financé': {'textColor': '#14532D', 'fillColor': '#DCF2E3'}, 'partiellement financé': {'textColor': '#6B4E00', 'fillColor': '#FFF1C2'}, 'en attente de décision': {'textColor': '#6B4E00', 'fillColor': '#FFF1C2'}, 'sans financement mobilisable': {'textColor': '#7A1F1F', 'fillColor': '#FBE3E3'}, 'état à renseigner': {'textColor': '#3F3F46', 'fillColor': '#ECECEF'}, 'aucun financeur identifié': {'textColor': '#7A1F1F', 'fillColor': '#FBE3E3'}}}, formula='f = [x for x in Financements.lookupRecords(Action=$id) if x.Etat != "refusé"]\nif not f:\n  return "aucun financeur identifié"\netats = [x.Etat for x in f]\nif any(not e for e in etats):\n  return "état à renseigner"\nif all(e == "à rechercher" for e in etats):\n  return "sans financement mobilisable"\nif ($Part_acquise or 0) >= 0.99:\n  return "financé"\nif "acquis" in etats:\n  return "partiellement financé"\nreturn "en attente de décision"'),
        Col('Alerte_financement', 'Bool', "Point d'attention (pas une note) : action non réalisée ni abandonnée, sans financement mobilisable ou sans financeur identifié.", formula='$Avancement not in ("réalisé", "abandonné") and $Etat_financement in ("sans financement mobilisable", "aucun financeur identifié")'),
    ],
    'Financements': [
        Col('Etat', 'Choice', "Sécurisation du financement : à rechercher (financeur potentiel identifié, rien de demandé), demandé (dossier déposé), acquis (décision d'attribution), refusé. Distinct de Nature_taux, qui décrit le taux.", label='État du financement', choices=['à rechercher', 'demandé', 'acquis', 'refusé'], options={'choiceOptions': {'à rechercher': {'textColor': '#7A1F1F', 'fillColor': '#FBE3E3'}, 'demandé': {'textColor': '#6B4E00', 'fillColor': '#FFF1C2'}, 'acquis': {'textColor': '#14532D', 'fillColor': '#DCF2E3'}, 'refusé': {'textColor': '#FFFFFF', 'fillColor': '#8A8A8A'}}}),
    ],
    'Financeurs_PTGE': [
        Col('Site', 'Text', 'Page web du financeur ou du dispositif.', lien=True),
        Col('Contact_fonctionnel', 'Text', 'Service ou boîte générique. Jamais une adresse nominative.'),
    ],
    'Resultats': [
        Col('Valeur_basse', 'Numeric', 'Borne basse de la fourchette (sensibilité ou incertitude). Vide si non calculée.'),
        Col('Valeur_haute', 'Numeric', 'Borne haute de la fourchette. Vide si non calculée.'),
    ],
}
for _t in T:
    _t.cols += _AJOUTS_2312.get(_t.id, [])

# colonnes calculées ajoutées le 28/12/2026 (tableaux de bord, versions des résultats)
_AJOUTS_2812 = {
    'Resultats': [
        Col('En_vigueur', 'Bool', 'Vrai pour le dernier calcul enregistré du scénario à cet horizon ; les calculs précédents sont conservés (28/12/2026).', label='En vigueur', formula='if not $Date_calcul:\n  return False\nd = [r.Date_calcul for r in Resultats.lookupRecords(Scenario=$Scenario, Horizon=$Horizon) if r.Date_calcul]\nreturn $Date_calcul == max(d)'),
        Col('Libelle_indicateur', 'Text', "Libellé de l'indicateur (calculé, pour les tableaux de bord).", label="Libellé de l'indicateur", formula='$Indicateur.Libelle or $Indicateur.Code'),
        Col('Nom_scenario', 'Text', 'Code et nom du scénario (calculé, pour les tableaux de bord).', label='Scénario (nom)', formula='(($Scenario.Code or "") + " – " + ($Scenario.Nom or "")).strip(" –")'),
    ],
    'Programme_actions': [
        Col('Nom_PTGE', 'Text', 'Nom du PTGE (calculé, pour le tableau de bord du programme).', label='PTGE (nom)', formula='$PTGE.Nom'),
    ],
    'Tableau_bord_PTGE': [
        Col('Nb_scenarios', 'Int', 'Scénarios enregistrés (hors abandonnés).', label='Scénarios enregistrés', formula='len([s for s in Scenarios.lookupRecords(PTGE=$PTGE.id) if s.Statut_validation != "abandonné"])'),
        Col('Nb_scenarios_resultats', 'Int', 'Scénarios dont les résultats calculés par TERRITEAU sont enregistrés dans Grist.', label='Scénarios avec résultats', formula='len([s for s in Scenarios.lookupRecords(PTGE=$PTGE.id) if s.Statut_validation != "abandonné" and Resultats.lookupRecords(Scenario=s.id)])'),
        Col('Dernier_calcul', 'Text', 'Date et scénario du dernier calcul enregistré depuis TERRITEAU.', label='Dernier calcul enregistré', formula='r = [x for x in Resultats.lookupRecords(PTGE=$PTGE.id) if x.Date_calcul] + [x for s in Scenarios.lookupRecords(PTGE=$PTGE.id) for x in Resultats.lookupRecords(Scenario=s.id) if x.Date_calcul]\nif not r:\n  return ""\nx = max(r, key=lambda x: x.Date_calcul)\nreturn x.Date_calcul.strftime("%d/%m/%Y") + " – " + (x.Scenario.Code or "") + " " + (x.Scenario.Nom or "")'),
        Col('Nb_actions_en_retard', 'Int', "Actions encore prévues ou à instruire alors que leur année de début est passée : point d'attention, pas un jugement.", label="Actions prévues dont l'année de début est passée", formula='len([a for a in Programme_actions.lookupRecords(PTGE=$PTGE.id) if a.Statut_validation not in ("obsolète", "rejeté") and a.Avancement in ("prévu", "piste à instruire") and a.Annee_debut and a.Annee_debut < TODAY().year])'),
    ],
}
for _t in T:
    _t.cols += _AJOUTS_2812.get(_t.id, [])

# Agora pas à pas (29/12/2026) : nouvelles tables territoriales (règles d'accès par PTGE générées par acces.py) et colonnes
CATEGORIES_ACTEUR = ["usager", "bénéficiaire", "financeur", "gestionnaire", "acteur institutionnel"]
CATEGORIES_AMC = ["économique et territorial", "environnemental", "social", "territorial"]


def _suivi() -> List[Col]:
    # tables créées par l'outil Grist le 29/12/2026 : Date_maj typée DateTime:Europe/Paris (fuseau explicite)
    return [Col("Statut_validation", "Choice", "Statut de validation (« à vérifier » par défaut à la création).", choices=STATUT_VALIDATION, trigger='"à vérifier"'),
            Col("Auteur", "Text", "Organisme ou fonction qui a saisi la ligne (pas de nom de personne)."),
            Col("Date_maj", "DateTime:Europe/Paris", "Dernière modification."), Col("Commentaire", "Text", "Commentaire libre.")]


T.append(Table("Objectifs_PTGE", "E. Concertation", "Objectifs retenus pour le PTGE (cadrage) : grille de lecture des scénarios.", cols=[
    Col("Intitule", "Text", "Intitulé de l'objectif.", label="Intitulé", required=True), Col("Description", "Text", "Description."),
    Col("Indicateur", "Text", "Indicateur associé.", label="Indicateur associé"), Col("Unite", "Text", "Unité de l'indicateur.", label="Unité"),
    Col("Valeur_initiale", "Numeric", "Valeur de l'indicateur au départ (année zéro).", label="Valeur initiale"),
    Col("Cible", "Numeric", "Valeur visée."), Col("Echeance", "Int", "Année d'échéance.", label="Échéance"),
    Col("Retenu", "Bool", "Objectif retenu pour le PTGE."), Col("Ordre", "Int", "Ordre d'affichage.")] + _suivi()))
T.append(Table("Trajectoires", "E. Concertation", "Futurs possibles du territoire (prospective) : visions qui alimentent les programmes d'actions.", cols=[
    Col("Code", "Text", "Code court (T1, T2…)."), Col("Nom", "Text", "Nom de la trajectoire.", required=True),
    Col("Description", "Text", "Description narrative."), Col("Hypotheses", "Text", "Hypothèses principales.", label="Hypothèses principales"),
    Col("Objectifs_vises", "Text", "Objectifs visés.", label="Objectifs visés"), Col("Facteurs", "Text", "Facteurs déterminants.", label="Facteurs déterminants"),
    Col("Consequences_eau", "Text", "Conséquences attendues sur les usages et les besoins en eau.", label="Conséquences sur l'eau"),
    Col("Trajectoire_parent", "Ref", "Trajectoire dont celle-ci est une copie (duplication).", ref="Trajectoires", label="Copie de")] + _suivi()))
T.append(Table("Reponses_prospective", "E. Concertation", "Réponses au questionnaire prospectif envoyé aux acteurs (formulaire publié ; organismes, sans nom de personne).",
               formulaire="Questionnaire prospectif", soumissions=True, cols=[
    Col("Organisme", "Text", "Organisme qui répond (pas de nom de personne)."),
    Col("Categorie", "Choice", "Catégorie d'acteur.", label="Catégorie", choices=CATEGORIES_ACTEUR + ["autre"]),
    Col("Q_territoire", "Text", "À quoi ressemble le territoire dans 20 ou 30 ans ?", label="Le territoire dans 20 ou 30 ans"),
    Col("Q_agriculture", "Text", "Quelles activités agricoles souhaite-t-on maintenir ou développer ?", label="Activités agricoles à maintenir ou développer"),
    Col("Q_irrigation", "Text", "Quelle place souhaite-t-on donner à l'irrigation ?", label="Place de l'irrigation"),
    Col("Q_usages", "Text", "Quels usages souhaite-t-on sécuriser ?", label="Usages à sécuriser"),
    Col("Q_milieux", "Text", "Quel niveau de préservation des milieux souhaite-t-on atteindre ?", label="Préservation des milieux"),
    Col("Q_transformations", "Text", "Quelles transformations du territoire sont acceptables ?", label="Transformations acceptables"),
    Col("Date", "DateTime:Europe/Paris", "Date de la réponse.", trigger="NOW()"),
    Col("Statut_validation", "Choice", "Statut (« à vérifier » à l'arrivée).", choices=STATUT_VALIDATION, trigger='"à vérifier"')]))
T.append(Table("Indicateurs_AMC", "F. Analyse", "Indicateurs de l'analyse multicritère propres au PTGE (les indicateurs proposés par défaut sont dans l'application).", cols=[
    Col("Code", "Text", "Code de l'indicateur.", required=True), Col("Nom", "Text", "Nom.", required=True),
    Col("Categorie", "Choice", "Catégorie.", label="Catégorie", choices=CATEGORIES_AMC), Col("Description", "Text", "Description."),
    Col("Unite", "Text", "Unité.", label="Unité"), Col("Actif", "Bool", "Utilisé dans l'analyse.")] + _suivi()))
T.append(Table("Effets_AMC", "F. Analyse", "Effet de chaque action (levier) sur chaque indicateur multicritère : note de −2 (très défavorable) à +2 (très favorable).", cols=[
    Col("Indicateur_code", "Text", "Code de l'indicateur (par défaut ou table Indicateurs_AMC).", label="Indicateur", required=True),
    Col("Levier", "Ref", "Action (levier).", ref="Leviers", required=True),
    Col("Note", "Numeric", "Note de −2 à +2."), Col("Justification", "Text", "Justification de la note.")] + _suivi()))
T.append(Table("Ponderations_AMC", "F. Analyse", "Pondération facultative des indicateurs multicritères par un groupe d'acteurs (collège, COPIL).", cols=[
    Col("Indicateur_code", "Text", "Code de l'indicateur.", label="Indicateur", required=True),
    Col("Groupe", "Text", "Groupe qui pondère (collège, COPIL…).", required=True), Col("Poids", "Numeric", "Poids (0 à 5).")] + _suivi()))

_AJOUTS_2912 = {
    "Acteurs_locaux": [
        Col("Categorie_acteur", "Choice", "Catégorie d'acteur dans le PTGE.", label="Catégorie", choices=CATEGORIES_ACTEUR),
        Col("Usage_eau", "Text", "Usage de l'eau représenté.", label="Usage de l'eau"),
        Col("Territoire_intervention", "Text", "Territoire d'intervention.", label="Territoire d'intervention"),
        Col("Role_PTGE", "Text", "Rôle dans le PTGE (texte libre, en plus des rôles listés).", label="Rôle dans le PTGE")],
    "Enjeux": [
        Col("Retenu", "Bool", "Enjeu retenu pour les scénarios."), Col("Priorite", "Int", "Rang de priorité (facultatif, 1 = plus prioritaire).", label="Priorité"),
        Col("Justification", "Text", "Commentaires et justification de la priorité.")],
    "Scenarios": [
        Col("Trajectoire", "Ref", "Trajectoire prospective associée.", ref="Trajectoires"),
        Col("Hypotheses_particulieres", "Text", "Hypothèses particulières du scénario.", label="Hypothèses particulières")],
    "Scenario_leviers": [
        Col("Conditions", "Text", "Conditions de réalisation."), Col("Annee_debut", "Int", "Année de début.", label="Début"),
        Col("Annee_fin", "Int", "Année de fin.", label="Fin"), Col("Dependances", "Text", "Actions dont celle-ci dépend.", label="Dépendances")],
    "Filieres": [
        Col("Surface_totale_ha", "Numeric", "Surface totale de la production (ha).", label="Surface totale (ha)"),
        Col("Surface_irriguee_ha", "Numeric", "Surface irriguée (ha).", label="Surface irriguée (ha)"),
        Col("Nb_exploitations", "Int", "Nombre d'exploitations concernées.", label="Exploitations concernées"),
        Col("Volume_m3", "Numeric", "Volume d'eau mobilisé (m³/an), si disponible.", label="Volume d'eau (m³/an)"),
        Col("Valeur_economique", "Numeric", "Chiffre d'affaires ou valeur ajoutée (€/an), si disponible.", label="Valeur économique (€/an)")],
}
for _t in T:
    _t.cols += _AJOUTS_2912.get(_t.id, [])
    # « non utilisée » : une exploitation type ou une filière retirée du calcul sans effacer la ligne (29/12/2026)
    if _t.id in ("Types_exploitation", "Filieres"):
        for _c in _t.cols:
            if _c.id == "Statut_validation":
                _c.choices = list(_c.choices) + ["non utilisée"]

# Financeurs_PTGE : la colonne Remplace (versionnement générique) n'a jamais été créée dans le Grist réel. Le schéma suit le
# Grist (la table doit être fusionnée dans Acteurs_locaux, arbitrage D3 du 27/12/2026).
for _t in T:
    if _t.id == "Financeurs_PTGE":
        _t.cols = [c for c in _t.cols if c.id != "Remplace"]
    # tables créées en décembre (schémas 1.2 et 1.3) : Grist a typé Date_maj en DateTime:UTC (fuseau explicite)
    if _t.id in ("Financeurs_PTGE", "Referentiel_irrigation"):
        for _c in _t.cols:
            if _c.id == "Date_maj":
                _c.type = "DateTime:UTC"

# Ergonomie du Grist (29/12/2026, audit docs/AUDIT_GRIST_UX_2026-12-29.md) : colonnes formules en lecture seule, aucune
# formule existante modifiée.
_AJOUTS_2912_UX = {
    "Tableau_bord_PTGE": [
        Col("Reste_a_financer", "Numeric", "Coût du programme en vigueur non couvert par des financements acquis : coût × (1 − part acquise). Vide si le coût ou la part acquise manque.", label="Reste à financer (€)", formula='if not $Cout_programme or $Part_acquise is None:\n  return None\nreturn $Cout_programme * (1 - $Part_acquise)'),
        Col("Analyses_disponibles", "Text", "Types de livrables en vigueur déposés pour le PTGE et présence de résultats TERRITEAU enregistrés (repérage national, pas une évaluation de qualité).", label="Analyses disponibles", formula='types = sorted(set(l.Type for l in Livrables.lookupRecords(PTGE=$PTGE.id) if l.Type and l.Statut_validation not in ("obsolète", "rejeté")))\nif $Nb_scenarios_resultats:\n  types.append("résultats TERRITEAU (%d scénarios)" % $Nb_scenarios_resultats)\nreturn " · ".join(types)'),
        Col("Nb_objectifs", "Int", "Objectifs du PTGE en vigueur (table Objectifs_PTGE).", label="Objectifs", formula='len([o for o in Objectifs_PTGE.lookupRecords(PTGE=$PTGE.id) if o.Statut_validation not in ("obsolète", "rejeté")])'),
        Col("Nb_trajectoires", "Int", "Trajectoires prospectives en vigueur (table Trajectoires).", label="Trajectoires", formula='len([t for t in Trajectoires.lookupRecords(PTGE=$PTGE.id) if t.Statut_validation not in ("obsolète", "rejeté")])'),
        Col("Nb_reponses_prospective", "Int", "Réponses au questionnaire prospectif en vigueur (table Reponses_prospective).", label="Réponses au questionnaire", formula='len([r for r in Reponses_prospective.lookupRecords(PTGE=$PTGE.id) if r.Statut_validation not in ("obsolète", "rejeté")])'),
    ],
    "Hypotheses": [
        Col("Valeur_nationale", "Numeric", "Valeur par défaut de l'hypothèse de référence nationale liée (Hypotheses_ref), pour comparaison ; lecture seule.", label="Valeur nationale de référence", formula='$Hypothese_ref.Valeur_defaut if $Hypothese_ref else None'),
    ],
}
for _t in T:
    _t.cols += _AJOUTS_2912_UX.get(_t.id, [])

TABLES: Dict[str, Table] = {t.id: t for t in T}
TABLES_PTGE = [t.id for t in T if any(c.id == "PTGE" for c in t.cols) and t.id != "PTGE"]
TABLES_NATIONALES = [t.id for t in T if t.national]


def ordre_creation() -> List[str]:
    """Toutes les tables sont créées sans leurs références, puis les références sont ajoutées : l'ordre importe peu."""
    return [t.id for t in T]
