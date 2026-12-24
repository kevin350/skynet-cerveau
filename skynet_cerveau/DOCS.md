# Skynet cerveau

Une app Home Assistant qui prépare tes dossiers et conseille sur la maison (« il prépare, tu valides », 0.15.0). **Elle ne commande, n'envoie et ne paie jamais rien d'elle-même.**

## Ce qu'elle prépare (0.15.0)
- **Une page par affaire** (0.27.0) : pour un sujet qui dure, elle réunit les mails reçus et envoyés, les rappels, les missions et les documents (copiés dans Médias › skynet › affaires), dit où on en est et la prochaine étape. Elle ne relit que quand quelque chose bouge. Rien n'est envoyé ni coché.
- **Un dossier à l'arrivée d'un mail à traiter** : elle lit le mail entier et ses pièces jointes, les derniers échanges avec la même personne, tes rappels et ton carnet, cherche si besoin sur quelques sites officiels, range une copie des pièces dans Médias › skynet, puis écrit le dossier (contexte, étapes, conseils, ce qui est prêt). S'il n'y a rien de solide, elle se tait.
- **Des recos de la maison** : tout de suite pour une pile très basse, un capteur muet, un buzzer coupé ou un mode invité qui finit ; un tour le soir (20h30) pour le reste. Une à trois recos, ou rien.
- Tout est publié dans `sensor.skynet_cerveau_pret`. Chaque geste (envoyer, créer un rappel, ajouter aux courses, Vu, Plus tard) part d'un appui et passe par le guichet de la maison.

## Ce qu'elle fait
- **Aux heures réglées** (`fond_heures`, par défaut 7 h, 12 h, 17 h et 21 h) et **sur événement** (mail à traiter, retour, rappel coché) : cherche une chose à proposer, ou se tait. Un portier (Haiku) décide d'abord s'il y a un fait nouveau ; dans le doute, non.
- **Brief du lever et brief du soir** aux heures réglées.
- **Se relit** avant de publier : contrôles en code (action dans la liste fermée, rappel ou mail qui existe, jour cité exact, pas de doublon, pas déjà proposé cette semaine), puis une relecture par un second appel.
- **Compte sa dépense** par tâche, avec le modèle et l'effort, et **s'arrête au plafond du jour**.

## Ce qu'elle lit (lecture seule)
États des entités, le script d'état réglé, la météo, les listes de rappels, de mails triés et le carnet.

## Ce qu'elle écrit
Uniquement ses capteurs `sensor.skynet_cerveau` (propositions, briefs, réponses, courses) et `sensor.skynet_cerveau_…` (depuis la 0.28.0, `sensor.skynet_cerveau_carnet` porte la dépense, le bilan, le rangement, le suivi et ce qu'elle a écarté). Tout autre appel à Home Assistant est refusé par le code.

Depuis la 0.29.0, `sensor.skynet_cerveau_rates` garde 60 jours ce qu'elle n'a pas su faire (la demande et ce qui manquait).

## Ce qu'elle envoie (0.9.0)
Un mail depuis le Gmail de l'utilisateur, **seulement** quand un appui de sa part a déposé la demande dans la liste des envois (guichet). Jamais de sa propre initiative. Une réponse va aux adresses du mail d'origine ; un transfert, aux adresses choisies (5 au plus).

## Réglages
- `cle_api` : la clé de l'API Claude (gardée sur la machine, jamais dans ce dépôt).
- `prenom` : le prénom de l'utilisateur.
- `plafond_euros` (0.15.0) : dépense maximale par jour, 2 € par défaut ; `eur_par_usd` : taux de conversion (1 = on compte les dollars comme des euros). `plafond_jour` n'est plus lu.
- `propositions_actif` (0.15.0) : faux par défaut. Vrai = les anciens passages de fond, événements, portier et propositions reviennent.
- `dossiers_actif`, `dossiers_max_jour`, `modele_dossier`, `effort_dossier`, `dossier_recherche`, `ranger_pieces` : les dossiers préparés sur les mails.
- `questions_mails` (0.29.0, vrai par défaut) : une question peut ouvrir en entier les mails dont elle parle (lecture seule).
- `tour_maison_actif`, `heure_tour_maison`, `modele_tour_maison`, `effort_tour_maison` : le tour de la maison du soir.
- `heure_brief_lever`, `heure_brief_soir`, `fond_actif`, `fond_debut`, `fond_fin`.
- `fond_heures` (0.14.0) : heures du passage de fond, séparées par des virgules (« 7,12,17,21 ») ; vide = toutes les heures entre `fond_debut` et `fond_fin`.
- `evenements_actif`, `modele_evenement`, `effort_evenement`, `evenements_max_jour` : coups d'œil sur événement (mail à traiter qui arrive, retour, appareil qui a fini), aux mêmes heures que le passage de fond.
- `rangement_actif`, `heure_rangement`, `modele_rangement`, `effort_rangement` : rangement de nuit du carnet (il signale, il ne retire rien).
- `bilan_actif`, `bilan_jour` (0 = lundi … 6 = dimanche), `modele_bilan`, `effort_bilan` : bilan de la semaine, juste après le brief du soir.
- `liste_suivi` : la liste où la carte note ce que tu fais des propositions ; `credit_eur` : le crédit de l'API, affiché dans le carnet (0 = masqué).
- `personne` : l'entité `person.…` dont le retour à la maison compte ; `appareils` : les entités dont la fin de marche compte (robots, lave-vaisselle…).
- `modele_*`, `effort_*` : le modèle et l'effort de chaque tâche.
- `liste_rappels`, `liste_mails`, `liste_carnet`, `script_etat`, `meteo`, `entites`.
- Courses : `courses_actif`, `jour_courses` (0 = lundi … 6 = dimanche), `heure_courses`, `modele_courses`, `effort_courses`, `modele_pourquoi`, `effort_pourquoi`, `liste_bring`, `liste_journal_courses`, `liste_courses_carnet`, `liste_courses_ub`, `liste_commandes`, `liste_prix_biocoop`, `liste_appuis`, `liste_promos`. Propositions Drive / Biocoop le jour réglé, « pourquoi ? » après une commande Drive validée ; tout passe par un appui (guichet).
- `maison_actif` (0.33.0, vrai par défaut) : les phrases de la maison (musique, son, minuteurs, questions) sont reconnues sans appel à Claude ; une automatisation de la maison les fait.
- `courses_direct` (0.12.0) : « ajoute … à la liste de courses » est reconnu sans appel à Claude ; l'app publie `reponse.courses` et c'est une automatisation de la maison qui ajoute les articles (l'app n'écrit toujours que son capteur).

- Missions (0.16.0) et recettes (0.17.0) : `missions_actif`, `missions_max_jour`, `modele_mission`, `effort_mission`, `mission_recherches` ; `recettes_actif`, `modele_recettes`, `effort_recettes`, `recettes_recherches_web`. Les idées de dîners partent le jour et à l'heure des propositions de courses ; les consignes du foyer se règlent dans l'onglet Recettes de la maison (`input_text.skynet_consignes_foyer`).

- Gmail : `gmail_adresse`, `gmail_mot_de_passe` (mot de passe d'application Google, 16 lettres, à coller ici et nulle part ailleurs), `gmail_nom`, `envois_actif`, `liste_envois`, `envois_max_jour`, `modele_brouillons`, `effort_brouillons`.

Les réglages sont lus au démarrage : redémarrer l'app après une modification.
