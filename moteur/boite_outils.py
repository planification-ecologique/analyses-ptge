# -*- coding: utf-8 -*-
"""Boîte à outils / Centre de ressources (28/12/2026), en accès libre.

Contenu tiré de sources vérifiées :
- base documentaire SGPE « 01. docu » (index du 22/12/2026) : les résumés sont des analyses SGPE, les citations sont entre guillemets ;
- rubrique PTGE et guides méthodologiques de Gest'eau (moteur/ressources_ptge.py, consultés le 07/12/2026) ;
- guide INRAE 2019 (moteur/guide_inrae.py) pour le schéma de la méthode.
Un document sans lien public vérifié est indiqué « lien à compléter », jamais avec une adresse supposée.
"""
from __future__ import annotations

from typing import Any, Dict, List

from moteur import ressources_ptge as RP

GESTEAU = "https://www.gesteau.fr/ptge"


def doc(titre, auteur, annee, url, resume, statut="lu par le SGPE"):
    return {"titre": titre, "auteur": auteur, "annee": annee, "url": url, "resume": resume, "statut": statut}


# --- documents de référence (résumés : base documentaire SGPE, index du 22/12/2026) ---
INSTRUCTION = doc("Instruction du Gouvernement du 7 mai 2019 relative au projet de territoire pour la gestion de l'eau", "MTES, MAA", 2019,
                  "https://www.legifrance.gouv.fr/circulaire/id/44640",
                  "Cadre de référence des étapes et du contenu d'un PTGE. Un additif du 17 janvier 2023 la complète (gouvernance, programme d'actions).")
ADDITIF = doc("Instruction du 17 janvier 2023 portant additif à l'instruction du 7 mai 2019", "MTECT, MASA", 2023,
              "https://aida.ineris.fr/reglementation/instruction-170123-portant-additif-a-linstruction-gouvernement-7-mai-2019-relative",
              "Reprend les points jugés essentiels pour réussir la démarche, de la gouvernance au programme d'actions. Texte non relu par le SGPE.",
              statut="à vérifier : texte non relu")
GUIDE_2023 = doc("Guide d'élaboration et de mise en œuvre des projets de territoire pour la gestion de l'eau", "Ministères de la transition écologique et de l'agriculture", 2023,
                 "https://www.gesteau.fr/document/guide-delaboration-et-de-mise-en-oeuvre-des-projets-de-territoire-pour-la-gestion-de-leau",
                 "Guide national de la démarche : étapes, gouvernance, contenu attendu du diagnostic, des scénarios et du programme d'actions.")
CGAAER_2022 = doc("Appui à l'aboutissement des PTGE : examen de quinze PTGE et voies de progrès", "CGEDD, CGAAER", 2022, "https://agriculture.gouv.fr/telecharger/132020",
                  "Diagnostic de 15 PTGE : « déficit de méthode, de dialogue et d'écoute mutuelle » (p. 5) ; scénario « sans projet » mal compris ; "
                  "analyse coût-bénéfice « parent pauvre ». Propose un centre de ressources et un groupe national d'appui.")
TESCOU = doc("Appui à l'aboutissement du PTGE du Tescou", "IGEDD, CGAAER", 2023, "https://agriculture.gouv.fr/telecharger/149233",
             "Les études existent mais leur appropriation est le point dur : un état des lieux qui valorise les études, plusieurs programmes d'actions dont un « sans projet », la récupération des coûts.")
CDC_2023 = doc("La gestion quantitative de l'eau en période de changement climatique", "Cour des comptes", 2023, "https://www.vie-publique.fr/files/rapport/pdf/290365.pdf",
               "« Les intérêts divergents des parties prenantes et la connaissance insuffisante de l'état de la ressource retardent la conclusion » (p. 62). Recommande de fiabiliser la BNPE.")
INFOGRAPHIE = doc("Les PTGE, édition 2026 (infographie)", "OiEau, Gest'eau", 2026,
                  "https://www.gesteau.fr/sites/default/files/gesteau/content_files/document/infographie_ptge_2026_vf.pdf",
                  "136 PTGE recensés au 1er janvier 2026, dont 71 en mise en œuvre ; 21 % du territoire. Les PGRE y sont comptés comme PTGE.")
DOUX = doc("Feuille de route du PTGE du Doux", "SMBV du Doux, TIP Conseil", 2025, "https://www.tipconseil.com/wp-content/uploads/2026/04/FEUILLE-DE-ROUTE-PTGE-Doux.pdf",
           "Exemple réel de feuille de route validée par la préfète (13/02/2025). La prospective n'est lancée que si les prélèvements sont mieux connus (p. 17).")
HMUC_LB = doc("Analyses Hydrologie, Milieux, Usages, Climat (HMUC) : guide et recommandations méthodologiques (version révisée)",
              "Agence de l'eau Loire-Bretagne, DREAL de bassin, OFB", 2024,
              "https://www.gesteau.fr/sites/default/files/gesteau/content_files/document/Analyses_HMUC_Guide_et_recommandations_m%C3%A9thodologiques_LB.pdf",
              "Méthode des analyses HMUC définies par le SDAGE Loire-Bretagne 2022-2027 : ce sont les études d'évaluation des volumes prélevables (art. R. 213-14 du code de l'environnement).",
              statut="date de la version révisée à vérifier")
HMUC_WEBINAIRE = doc("Webinaire HMUC (21 novembre 2023)", "ADGCF, EODD", 2023, "https://www.adgcf.fr/upload/agenda/0005/484-webinaire-21-novembre.pdf",
                     "Les HMUC sont le « socle technique » du PTGE ; exemple de l'étude HMUC de la Dore, conduite avec des ateliers d'acteurs.")
LOUBIER = doc("Analyse économique et financière des PTGE à composante agricole : principes méthodologiques", "Loubier, Garin, Hassenforder, Lejars (INRAE, Cirad)", 2019,
              "https://www.g-eau.fr/index.php/fr/productions/methodes-et-outils/item/1315-l-analyse-economique-des-projets-de-territoire-pour-la-gestion-de-l-eau-ptge-a-composante-agricole",
              "La méthode suivie par TERRITEAU : cadrage, année zéro, sans projet, scénarios, analyse économique et financière, autres effets, restitution.")
IREEDD = doc("Récupération des coûts des services liés à l'utilisation de l'eau : synthèse nationale", "IREEDD, ACTeon pour la DEB et l'OFB", 2025, "",
             "Période 2017-2021 : coût total des services 33,8 Md€ ; irrigation 354 M€ par an ; coûts environnementaux 3,8 Md€.", statut="lien à compléter")
ENQUETE = doc("Enquête nationale sur les PTGE", "Dagron, Loubier (INRAE), revue Sciences Eaux & Territoires n° 52", 2026, "https://doi.org/10.20870/Revue-SET.2026.52.10298",
              "126 répondants, 106 PTGE. Difficultés : données (60 %), injonctions contradictoires (38 %), faible portage politique (36 %). "
              "Thèmes prioritaires : analyse économique et financière, puis prospective et concertation.")
LISODE_NOTE = doc("Note de positionnement sur les PTGE", "Lisode", 2025, "https://www.lisode.com/wp-content/uploads/2025/04/2025.03.25-note-positionnement-Lisode-PTGE.pdf",
                  "Tableau des écueils et recommandations : données segmentées entre études, modélisations déconnectées des acteurs, manque de transparence sur l'intégration des propositions.")
LISODE_ADOUR = doc("Bilan de la concertation du PTGE Adour amont", "Lisode", 2025, "https://www.lisode.com/wp-content/uploads/2025/04/2025.04.07-bilan-concertation-PTGE-Adour-Amont-Lisode.pdf",
                   "« Difficultés à tracer tous les échanges et leurs conséquences » (p. 14) ; faible participation des usagers et des élus.")
GARONAMONT_CIT = doc("Élaborer un PTGE avec les citoyens : Garon'Amont", "Gest'eau", 2024,
                     "https://www.gesteau.fr/sites/default/files/gesteau/content_files/vie_des_territoires/F-2024-Elaborer-PTGE-avec-les-citoyens-GaronAmont.pdf",
                     "Panel tiré au sort (3 000 courriers, 22 à 27 participants) ; atlas de 196 pages comme base commune.")
DROME = doc("Drôme 2050 (plaquette)", "SMRD, ACTeon", None, "https://www.acteon-environment.eu/wp-content/uploads/2026/10/plaquette-drome-2050-H-v4.pdf",
            "Prospective fondée sur ALADIN (Météo-France), RCP 4.5 et le modèle COGERE : une autre chaîne climatique que TRACC et Explore2.")
SOLAGRO = doc("Fiche de référence : économies d'eau en irrigation (Adour-Garonne)", "Solagro pour l'agence de l'eau Adour-Garonne", 2018, "https://solagro.org/fiche-pdf-reference-89",
              "Références technico-économiques et dix actions « clés » d'économie d'eau en irrigation.")
GUIDE_RMC = doc("Anticiper le changement climatique : prospective appliquée aux PGRE et PTGE", "Agence de l'eau Rhône-Méditerranée-Corse", 2020,
                "https://www.rhone-mediterranee.eaufrance.fr/sites/sierm/files/content/2021-06/202011_STB_RMed_Note_prospective_gestionquanti_2020-VF2.pdf",
                "Note de méthode pour intégrer la prospective climatique dans les plans de gestion quantitative.", statut="présentation Gest'eau, document non relu")


def _gesteau(theme: str) -> List[Dict[str, Any]]:
    """Documents de la rubrique Gest'eau correspondante (titre, auteur et lien seulement : non relus)."""
    for t, lst in RP.RESSOURCES:
        if t == theme:
            return [doc(x[0], x[1].rsplit(",", 1)[0], x[1].rsplit(",", 1)[-1].strip(), x[2], "", statut="présentation Gest'eau, document non relu") for x in lst]
    return []


RUBRIQUES: List[Dict[str, Any]] = [
    {"id": "lancement", "titre": "Lancement et cadrage", "icone": "fr-icon-flag-line",
     "accroche": "Les grandes étapes de la démarche, la gouvernance, la feuille de route.",
     "etapes": RP.ETAPES, "texte": RP.GOUVERNANCE,
     "exemple": ("PTGE du Doux : une feuille de route validée", DOUX["resume"], DOUX),
     "vulgarisation": [("Un PTGE, c'est quoi ?", "Un accord entre les acteurs d'un bassin (collectivités, agriculteurs, industriels, associations, État) pour partager "
                        "l'eau disponible aujourd'hui et demain, avec un programme d'actions. Ce n'est pas un document réglementaire : il engage par la concertation."),
                       ("Pourquoi une feuille de route ?", "Elle fixe dès le départ le périmètre, la gouvernance (qui décide, qui anime), le calendrier et les études à mener, "
                        "pour que chacun sache où l'on va et comment les décisions seront prises.")],
     "docs": [INSTRUCTION, ADDITIF, GUIDE_2023, CGAAER_2022, DOUX, INFOGRAPHIE]},
    {"id": "hmuc", "titre": "Étude HMUC et volumes prélevables", "icone": "fr-icon-drop-line",
     "accroche": "Hydrologie, milieux, usages, climat : la méthode, les documents de référence, un exemple.",
     "texte": "L'analyse HMUC établit le bilan entre la ressource, les besoins des milieux et les usages, aujourd'hui et sous climat futur. "
              "Dans le bassin Loire-Bretagne, elle sert d'étude d'évaluation des volumes prélevables. Ses résultats (points nodaux, débits "
              "objectifs, volumes prélevables) alimentent le diagnostic et le scénario « sans projet ».",
     "exemple": ("PTGE Loire en Rhône-Alpes", "Étude HMUC dont les points nodaux sont repris dans le Diagnostic de TERRITEAU (onglet « La ressource »).", None),
     "vulgarisation": [("H, M, U, C", "Hydrologie : combien d'eau coule, et quand. Milieux : combien il faut en laisser aux rivières et aux nappes pour la vie aquatique. "
                        "Usages : combien on en prélève, pour quoi. Climat : comment tout cela évolue avec le réchauffement."),
                       ("Volume prélevable", "Ce que l'on peut prélever sans dégrader les milieux, la plupart des années. À ne pas confondre avec les prélèvements "
                        "déclarés, qui disent ce qui a été prélevé, ni avec les besoins.")],
     "docs": [HMUC_LB, HMUC_WEBINAIRE, CDC_2023]},
    {"id": "socioeco", "titre": "Analyse socio-économique", "icone": "fr-icon-money-euro-circle-line",
     "accroche": "L'analyse économique et financière d'un PTGE, pas à pas.",
     "texte": "La méthode INRAE de 2019 compare chaque scénario au scénario « sans projet » : valeur créée pour la société (analyse économique), "
              "rentabilité pour chaque acteur (analyse financière), puis effets non monétarisés.",
     "liens": [("methode", {}, "L'analyse socio-économique d'un PTGE, pas à pas")],
     "schema": True,
     "exemple": ("PTGE Garonne Amont : le programme d'actions 2020 analysé dans l'Agora", "Démonstration de TERRITEAU : les actions du programme adopté "
                 "sont rattachées aux types d'actions et comparées au scénario « sans projet » (accès avec le mot de passe du PTGE).", None),
     "vulgarisation": [("Comparer à « sans projet », pas à aujourd'hui", "Sans PTGE, la situation ne resterait pas figée : le climat change, des restrictions "
                        "s'appliquent. Chaque scénario est donc comparé à cet avenir sans projet, pas à la situation actuelle."),
                       ("Pour la société, et pour chacun", "L'analyse économique se demande si le projet crée de la valeur pour la collectivité ; "
                        "l'analyse financière, si chaque acteur (agriculteur, collectivité, financeur) s'y retrouve."),
                       ("Ce qui ne se chiffre pas", "Paysage, biodiversité, lien social : ces effets sont décrits à côté des chiffres, jamais oubliés.")],
     "docs": [LOUBIER, IREEDD, ENQUETE, TESCOU]},
    {"id": "concertation", "titre": "Concertation et animation des ateliers", "icone": "fr-icon-team-line",
     "accroche": "Mobiliser les acteurs, animer les ateliers, tracer les échanges.",
     "texte": "Un PTGE n'étant pas un objet juridique, le code de l'environnement n'impose pas de modalité de participation : elle se construit "
              "avec les acteurs et doit être tracée (propositions, réponses, décisions).",
     "exemple": ("Garon'Amont : élaborer un PTGE avec les citoyens", GARONAMONT_CIT["resume"], GARONAMONT_CIT),
     "vulgarisation": [("Concerter, ce n'est pas informer", "Les acteurs contribuent aux choix : diagnostic partagé, scénarios co-construits, programme discuté. "
                        "Les propositions reçoivent une réponse, et l'on garde la trace de ce qu'elles sont devenues."),
                       ("Qui inviter ?", "Tous les usagers de l'eau, les élus, les associations, les services de l'État et, de plus en plus, des citoyens "
                        "tirés au sort.")],
     "docs": [LISODE_NOTE, LISODE_ADOUR, GARONAMONT_CIT] + _gesteau("Concerter et faciliter") + _gesteau("Comprendre les acteurs et les enjeux")},
    {"id": "prospective", "titre": "Scénarios et prospective", "icone": "fr-icon-road-map-line",
     "accroche": "Construire le scénario tendanciel et les scénarios co-construits, intégrer le climat futur.",
     "texte": "Le scénario « sans projet » intègre le changement climatique et les évolutions réglementaires ; les scénarios avec projet vont du "
              "changement minimal au futur souhaité. Les chaînes climatiques diffèrent d'un PTGE à l'autre : les expliciter.",
     "exemple": ("Drôme 2050", DROME["resume"], DROME),
     "vulgarisation": [("Un scénario n'est pas une prévision", "C'est une histoire cohérente de l'avenir qui sert à tester des choix. On en compare plusieurs "
                        "pour voir ce qui résiste à différents futurs."),
                       ("Le climat futur", "Les projections climatiques (par exemple la trajectoire de réchauffement de référence, TRACC) donnent la ressource "
                        "de demain. Il faut dire lesquelles on utilise, car elles diffèrent d'un PTGE à l'autre.")],
     "docs": [GUIDE_RMC, DROME, ENQUETE]},
    {"id": "programme", "titre": "Programme d'actions", "icone": "fr-icon-list-check",
     "accroche": "Le catalogue des types d'actions, leurs effets, leurs financeurs.",
     "texte": "Chaque type d'action indique son effet sur l'eau en clair (économie, substitution, stockage, mobilisation… jamais additionnés), "
              "ses effets économiques et ses financeurs habituels. Les chiffres viennent du programme local ou du référentiel.",
     "catalogue": True,
     "exemple": ("PTGE Garonne Amont : programme d'actions 2020", "Les fiches-actions du programme adopté sont importées dans le référentiel et rattachées "
                 "aux types d'actions du catalogue ci-dessous (accès avec le mot de passe du PTGE).", None),
     "vulgarisation": [("Des effets sur l'eau qui ne s'additionnent pas", "Économiser, substituer une ressource, stocker, mobiliser : ces effets "
                        "sont de nature différente et ne s'additionnent pas en un total d'« eau gagnée »."),
                       ("Un coût se lit avec son dénominateur", "Un coût par mètre cube n'a de sens que si l'on dit de quel volume il s'agit : capacité, "
                        "volume stocké ou volume réellement mobilisé.")],
     "docs": [SOLAGRO, CGAAER_2022] + _gesteau("Conduire la démarche PTGE")[1:3]},
]

DOMAINES = {"eau_potable": "Eau potable", "industrie": "Industrie et énergie", "irrigation": "Irrigation", "agronomie": "Agronomie et filières",
            "stockage": "Stockage et transferts", "milieux": "Milieux aquatiques", "gouvernance": "Gouvernance et connaissance"}

# --- Annuaire : organismes et rôles (aucun nom de personne), coordonnées fonctionnelles = sites officiels ---
ANNUAIRE: List[Dict[str, Any]] = [
    {"famille": "État et établissements publics", "organismes": [
        ("Préfet coordonnateur et préfet de département", "Lance et valide la démarche ; arrête les volumes prélevables et les restrictions.", ""),
        ("DREAL (direction régionale de l'environnement)", "Appui méthodologique, études de bassin, porter à connaissance de l'État.", ""),
        ("DDT(M) (direction départementale des territoires)", "Police de l'eau, autorisations de prélèvement, accompagnement local du PTGE.", ""),
        ("Agences de l'eau", "Financement des études, de l'animation et des actions selon leur programme d'intervention.", "https://www.lesagencesdeleau.fr/"),
        ("OFB (Office français de la biodiversité)", "Connaissance des milieux (ONDE, ROE), police de l'environnement, appui technique.", "https://www.ofb.gouv.fr/"),
        ("BRGM", "Connaissance des nappes (ADES, SIGES), modélisation hydrogéologique.", "https://www.brgm.fr/"),
        ("Météo-France", "Données et projections climatiques (DRIAS).", "https://meteofrance.com/")]},
    {"famille": "Recherche et appui méthodologique", "organismes": [
        ("INRAE (notamment UMR G-EAU)", "Méthode d'analyse économique et financière des PTGE, co-animation du centre de ressources national.", "https://www.inrae.fr/"),
        ("OiEau – Gest'eau", "Centre de ressources national des PTGE, recensement des démarches.", "https://www.gesteau.fr/"),
        ("Bureaux d'études (hydrologie, économie, concertation)", "Études HMUC, prospective, analyse socio-économique, animation de la concertation.", "")]},
    {"famille": "Collectivités et gestionnaires", "organismes": [
        ("Structure porteuse du PTGE (EPTB, syndicat de bassin, département…)", "Anime la démarche, porte les études et le programme d'actions.", ""),
        ("Syndicats de rivière et EPAGE", "Gestion des milieux aquatiques, actions de restauration.", ""),
        ("CLE du SAGE", "Instance de concertation de l'eau ; peut servir de comité de pilotage élargi.", ""),
        ("Collectivités compétentes en eau potable", "Prélèvements AEP, rendement des réseaux, sécurisation de l'approvisionnement.", ""),
        ("Région et Département", "Financements, concessions d'ouvrages, schémas d'eau potable.", "")]},
    {"famille": "Usagers", "organismes": [
        ("Chambres d'agriculture", "Connaissance des exploitations, conseil, projet agricole du PTGE.", "https://chambres-agriculture.fr/"),
        ("OUGC (organisme unique de gestion collective)", "Répartit le volume d'irrigation entre irrigants ; données de prélèvement agricole.", ""),
        ("Associations d'irrigants, ASA", "Gestion des réseaux collectifs et des retenues.", ""),
        ("Industriels, hydroélectriciens", "Prélèvements, restitutions, gestion des stocks.", ""),
        ("Associations de protection de la nature, pêche, consommateurs", "Défense des milieux et des usages non agricoles dans la concertation.", "")]},
]
