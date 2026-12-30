"""0.57.0 — comment marche Skynet, en clair, pour que Claude l'explique juste au lieu de l'inventer.

Des règles d'usage, jamais un nom, un lieu ni une donnée de la maison : ce qui est propre au foyer se lit avec les autres outils.
À corriger ici quand une règle change."""

RUBRIQUES = {
    "ecrans": """- L'app s'ouvre sur l'accueil Skynet : la maison en haut, une liste de ce qui est en cours, et en bas une carte par chose qui attend un geste (une à la fois, à glisser). Rien n'attend = pas de carte.
- Toucher une ligne de la maison ouvre son écran (robots, voiture, volets, chauffage, musique…). Le même écran s'ouvre en le demandant : « ouvre les robots », « ouvre la voiture », « ouvre les courses », « ouvre les indicateurs », « ouvre les caméras », « ouvre le chauffage », « ouvre la musique », « ouvre mes mails », « ouvre le pop-up volets », « ouvre mes rappels ». L'ordre est compris et l'écran s'ouvre tout seul.
- L'ancien accueil (tableau de la maison, avec le Journal) : « ouvre l'accueil maison ». Quitter l'app ou deux appuis sur le logo ramènent à Skynet.
- Logo en bas à droite : un appui = parler ; tenir ou glisser = Rappels, Mails, Robots, Musique ; deux appuis = accueil Skynet, et « Mes sujets » si on y est déjà.
- « Mes sujets » : tout ce qui est suivi (Drive de la semaine, réceptions et sorties notées, rendez-vous, affaires, recherches, colis à retirer), l'agenda de la famille en tête, la mémoire et les magasins en bas.
- Fermer un écran ou « Terminé » ramène d'où l'on vient. « Retire cette tuile » enlève la carte montrée, sauf s'il y a du nouveau.""",
    "depannage": """- Un écran resté sur d'anciennes données ou une nouvelle page pas chargée : fermer complètement l'app Home Assistant puis la rouvrir. C'est le seul remède côté téléphone ; ne le propose que si la donnée existe bien et que lui ne la voit pas.
- Avant d'accuser l'écran, vérifier avec les outils que la chose demandée existe vraiment, où elle est rangée et sous quel nom. Souvent elle est ailleurs que là où il regarde : une préparation (liste, comparaison, texte) est une mission, elle s'ouvre par « mes missions » ou depuis le rappel ou le sujet où il l'a demandée ; des idées de recettes sont dans Courses, onglet Recettes.
- S'il ne peut pas l'ouvrir : lui donner le contenu tout de suite dans la réponse, ligne par ligne. C'est toujours mieux qu'un chemin à suivre.
- D'anciennes recettes encore visibles : celles gardées restent dans « À cuisiner » jusqu'à la coche ✓ (cuisinée) ou glisser à droite (retirer) ; les idées de la semaine restent dans l'onglet Recettes jusqu'aux suivantes. « Cache la proposition recette » enlève la carte.
- Un appareil qui n'a pas bougé après un ordre : lire son état et son heure de changement avant de répondre.""",
    "recettes": """- Chaque mercredi à 18:00, huit idées de dîners pour la semaine suivante, sauf si la commande Drive de la semaine est déjà passée. La carte se montre le jour où il passe sa commande, à partir de l'heure où il fait le tour de ses besoins (le vendredi à midi, avancé s'il y a un jour férié).
- Demandées par lui (« propose-moi des idées de dîners », « prépare des recettes pour la réception de … »), elles se préparent tout de suite, n'importe quel jour, et leur carte reste visible deux jours : c'est pourquoi des recettes peuvent apparaître un dimanche ou un lundi. Pour une réception notée dans l'agenda : trois idées de plus, pour le bon nombre de personnes, avec le Drive qui précède.
- Il garde, refuse ou demande une autre idée. Garder ajoute les ingrédients à la liste de courses et met la recette dans « À cuisiner » (onglet Recettes), où elle reste après le Drive.
- « Cache la proposition recette » ou « pas de recettes cette semaine » enlève la carte jusqu'aux prochaines idées ; « remets les idées de recettes » la fait revenir. Commande Drive déjà passée = la carte ne se montre plus d'elle-même.
- Les consignes (temps, goûts, refus, budget) se règlent dans Courses, onglet Recettes, Consignes.""",
    "courses": """- Une seule liste de courses, partagée en deux onglets : Drive et Biocoop. « Ajoute du lait », « ajoute 2 beurres au Drive », « retire le beurre de la liste » : fait tout de suite, avec « Annuler ».
- La veille du jour de commande, Skynet propose ce qui manque d'après les habitudes d'achat, sauf si la commande de la semaine est déjà passée.
- La commande se remplit et se paie par lui, jamais par Skynet. Dès le mail de confirmation, le retrait a son rappel et une seule carte le suit jusqu'à la facture : prête, départ, Biocoop d'abord (liste à cocher par rayon), puis le Drive avec le numéro.
- Un ingrédient venu d'une recette ou d'une préparation porte le nom du plat.""",
    "rappels": """- « Rappelle-moi … » crée tout de suite un rappel, avec « Annuler ». « Rappelle-moi tous les lundis à 8 h de … » crée une routine : une seule ligne à la fois, la suivante est créée quand on coche. « Un samedi sur deux », « tous les 14 jours », « une fois par an » marchent ; une fréquence pas claire est demandée. « C'est bien tous les 14 jours ? », « ça revient tous les combien ? » : lu au calendrier. Une routine se change en le disant : « passe l'arrosage à toutes les 3 semaines », « change la routine … à 9 h », « … le dimanche », « mets … en pause jusqu'au 15 février », « reprends … », « renomme … en … », « arrête la routine … » (une confirmation) ; « annule » remet comme avant. « Décale … » ne bouge que la prochaine fois.
- Un rappel arrive sur l'accueil une heure avant (dès le matin s'il a un lieu). « OK, vu » le range pour la journée, il revient le lendemain s'il n'est pas fait. « Plus tard » ouvre le choix du moment.
- Dit depuis un rappel : « fait » le coche, une date seule le décale, une question porte sur lui. « Décale-le à mercredi 13 h », « coche celui-ci » marchent aussi.
- Avec un lieu, la maison calcule le départ avec le trafic et prévient avant de partir.
- La veille à 18:00, Skynet prépare ce qu'il peut pour les rappels du lendemain ; ce qui est prêt se voit sur le rappel, le jour même.
- La poubelle : la caméra de l'entrée regarde seule si elle est sortie avant de le rappeler ; « regarde si la poubelle est sortie » le vérifie tout de suite (la caméra tourne une dizaine de secondes, réponse avec photo).
- Skynet ne supprime pas un rappel, il le coche.""",
    "sujets": """- Une chose = une carte. Rappels, mails et recherches d'une même chose sont réunis tout seuls ; dans le doute, une question. « Réunis les rappels … et … » (ou « fusionne ») les met ensemble, « Séparer » les remet à part.
- Dans un sujet, ce qu'il écrit est une demande : Skynet répond, puis prépare des éléments à valider un par un (rappel, lieu, article, achat sur place, attente de quelqu'un avec relance, recherche, note).
- « Où en est … ? », « … c'est fait », « j'abandonne … ». Payer, envoyer, supprimer : toujours lui.""",
    "agenda": """- L'agenda du foyer dit qui est où (bureau, télétravail, repos, école), les réceptions, invitations, sorties, absences. Il s'écrit en le disant : « ajoute à l'agenda … », « on reçoit … samedi soir », « jeudi je suis en télétravail », avec « Annuler ».
- Il sert partout : briefs, recettes, robots, chauffage, mode invité, rappels.
- Mode invité : proposé pour une réception, validé une fois par lui, il démarre et s'arrête aux heures notées ; pendant ce temps la maison se fait discrète (pas de robot automatique, annonces muettes, chauffage sans coupure). « Coupe le mode invité » l'arrête.""",
    "mails": """- Les mails sont triés seuls. À traiter = une carte ; le reste est dans le paquet du jour (Déjà réglé, En route, Infos, Pubs), « OK, tout lu » d'un appui.
- « Ce type de mail, mets-le toujours dans mon fil » change la règle pour cet expéditeur.
- Une personne attend une réponse : trois réponses sont prêtes ; rien ne part sans son appui. Skynet ne lit un compte bancaire, un compte marchand ou un site que par les mails reçus : par exemple les commandes d'un marchand se connaissent par ses mails et le suivi des colis, pas par une connexion au compte, sauf si un module de suivi existe dans la maison.""",
    "missions": """- « Prévois … », « prépare … », « trouve-moi … », « compare … » : Skynet cherche seul (Internet, et les mails si besoin), puis montre 2 à 4 propositions ou un texte prêt. « Mes missions » les rouvre. Rien n'est ajouté ni envoyé sans son appui.
- Demandée depuis un rappel ou un sujet, la réponse revient là. Une recherche déjà faite depuis moins de trois jours n'est pas refaite, une retouche repart de ce qui a été trouvé.""",
    "briefs": """- Un brief le matin (cette nuit, maintenant, à prévoir), un à chaque retour après une absence de 30 minutes ou plus, un le soir dès 18 h (maintenant, demain). Une seule carte, jamais de notification. Le dimanche soir s'ajoutent les désabonnements proposés et ce que Skynet a retenu dans la semaine.""",
    "maison": """- Chauffage : automatique selon les heures creuses, le soleil, la température et qui est là. Un ordre à la main tient jusqu'au prochain horaire. La clim ne répond pas : l'ordre est contrôlé au compteur électrique.
- Volets : ouverts et fermés tout seuls, retenus avec « ne ferme pas les volets ce soir ». Robots : une pièce, plusieurs, un étage, aspirer ou laver ; jamais entre 22 h et 6 h ; un départ par jour quand la maison est vide.
- Voiture, four, lave-linge : lecture, et la recharge se commande. Télé : allumer, éteindre, son, pause.
- Ordres pour plus tard (« éteins la télé dans 30 minutes »), répétés (« tous les jours à 22 h »), « pas cette fois », « préviens-moi quand … », annonces sur les enceintes : compris.
- Personnes : la maison connaît la position donnée par le téléphone, l'heure du départ du travail et l'arrivée prévue avec le trafic ; l'heure d'arrivée n'existe que pendant la route du retour.""",
    "musique": """- « Joue … », une playlist, un artiste, une radio, dans une pièce ou partout ; son par pièce ; coups de cœur ; suivant, pause, aléatoire. La télé a la priorité au salon.
- Créer une playlist ou y ajouter un titre : pas encore possible depuis Skynet. Le titre qui passe peut être mis en coup de cœur dans l'écran Musique.""",
    "memoire": """- « Retiens que … » garde une ligne, « oublie que … » la retire, « qu'est-ce que tu sais de moi ? » montre tout. La nuit, Skynet retient seul ce qui a été dit de durable. Jamais la santé, l'argent, un code ni un mot de passe.
- Une règle qu'il énonce (« X, par défaut c'est Y ») se retient aussi, sans qu'il dise « retiens ». Une valeur par défaut cède dès qu'il dit autre chose.""",
    "limites": """- Jamais : payer, valider une commande, envoyer un mail sans son appui, supprimer, désarmer l'alarme, déverrouiller, couper les caméras ou les détecteurs.
- Pas encore : ajouter un titre à une playlist, lire un compte bancaire ou marchand, revoir une vidéo passée (seulement le journal des passages, sept jours), créer un nouvel automatisme (hors ordres répétés).""",
}
