# 0.84.1

- Plus aucun prénom des proches dans le code : ils viennent de la maison. Rien ne change à l'usage.

# 0.84.0

- Les mises à jour de Home Assistant et de ses modules : SkyOS lit leur date de sortie et leurs notes sur GitHub. Il dit celles qui ont 7 jours, quand les autres les auront, et le jour même celle qui corrige une faille. En tuiles, sans notification. Il n'installe rien.
- « Des mises à jour ? » répond avec ces dates. Notes pas lues : il le dit.

# 0.82.0

- Les briefs disent quelle vigilance météo est en cours (« Vigilance orange : neige-verglas »), sur une ligne à elle qui n'ouvre plus la page Système.
- Une ligne SkyShield dans « Maintenant », dans les quatre briefs : tout va bien et la température du Pi 4, ou ce qui ne va pas, en orange et plus haut.

# 0.81.0

- « Quelle est la température du Pi 4 ? », « SkyShield tourne ? » : la maison répond seule. Sans nouvelles du Pi 4, elle le dit.

# 0.80.0

- SkyVox, la conversation audio : chaque phrase prend le même chemin qu'une phrase écrite, avec un réglage « Maison seule » ou « avec Claude ».
- « Maison seule » : la maison répond, ou elle dit non. Aucun appel à Claude pour répondre ; seuls un rappel dicté et « retiens que… » sont lus par le petit modèle.
- Une phrase pas comprise est gardée telle quelle et relue la nuit pour être apprise. « Quelles phrases tu n'as pas comprises ? » les montre.
- L'apprendre tout de suite : « je voulais dire … » juste après un non, ou « quand je dis … ça veut dire … ».
- « Demande à Claude », dit ou touché, lui passe la phrase, pour cette fois.

# 0.79.0

- Tout ce qui a une heure et un lieu est un endroit où il doit être, d'où que ça vienne : un rappel avec un lieu, un rendez-vous, un retrait, une sortie. Une seule règle, lue dans les listes, rien n'est recopié.
- Un rappel qui tombe pendant qu'il est dehors ou qu'il reçoit : donné aux briefs, tant que c'est encore le cas. Rien n'est déplacé.
- Deux endroits en même temps : une alerte, une seule fois par conflit, dès que le deuxième est noté, s'il n'a pas le temps d'aller de l'un à l'autre. Deux courses dans le même coin ne comptent pas.
- Nouveau capteur `sensor.skynet_cerveau_croise`.

# 0.78.0

- Skynet s'appelle maintenant SkyOS, partout où son nom se lit ou s'entend : réponses, écrans, notifications, noms des capteurs. Les noms techniques ne changent pas.
- À la voix ou écrit, « SkyOS », « Sky OS », « Ski OS » et « Skynet » sont compris pareil.
- Ce qui a été noté avant (« Posé par Skynet », « Lié par Skynet », demandes de robot en attente) reste reconnu.

# 0.77.0

- Le robot : une seule liste d'attente, tenue par la maison, pour tout le monde. Ce que demandent les boutons, la voix, Skynet et les passages automatiques y entre dans l'ordre ; Skynet la lit, y ajoute, en retire une ligne, et ne garde plus la sienne à côté.
- « Quels ordres sont programmés ? » montre toute la liste, avec qui l'a demandé, passages automatiques compris ; chaque ligne s'annule.
- Un ordre à heure fixe qui trouve le robot occupé prend sa place dans la liste.
- « Arrête le robot » : ce qui devait suivre est annulé, et c'est dit.
- L'explication de Skynet par lui-même est à jour : logo, quatre briefs, « Plus tard », mails, mode invité, agenda.

# 0.76.0

- Une réponse qui cite trois choses ou plus est une liste : le compte en titre, une chose par ligne, les plus pressées d'abord. Vaut pour toute réponse de la tête, à l'écran, dans un sujet et à la voix.
- « J'ai quoi en rappel ce matin ? », cet après-midi, samedi matin : la maison répond elle-même, sans Claude ; ce qui est en retard est compté, les routines sont dessous.
- Un bouton « Ouvrir mes rappels » sous une réponse qui montre ses rappels.
- « J'ai quoi à faire ? » dit en partant : tout ce qui est noté pour ce moment. L'heure d'un rappel n'est plus dite comme une limite.
- Le robot : plusieurs étapes dans une seule phrase, chacune avec son mode ; elles partent dans l'ordre, chacune quand la précédente est vraiment finie, avec un « Annuler » par étape. Sans Claude. Un morceau pas compris : rien n'est gardé à moitié.
- Le robot : une vraie liste d'attente. Il a annoncé 100 % : la suite part sans question, même bien avant l'heure prévue. Arrêté en route : une question, et les étapes suivantes attendent la réponse au lieu de passer devant.
- Un bouton « Maintenant » ou « Dans 1 h » n'est plus proposé quand il oublierait une partie de la demande.

# 0.75.0

- Skynet n'obéit qu'à son compte : le cerveau écoute la maison dire quel compte écrit chaque ligne. Une demande, un « Oui », une retouche ou un mail à envoyer écrits par un autre compte sont refusés et notés au journal ; rien n'est fait et rien n'est envoyé.
- La maison sans compte (automatisations, enceinte vocale) garde ce qui lui sert : la suite d'une réponse ou d'une notification, un rappel dicté, les courses. Les autres comptes n'ont que la liste de courses.
- Une demande arrivée pendant un redémarrage, qui n'a pas pu être vérifiée : il le dit et demande de la redire.
- Après avoir ouvert un mail, cherché dans les mails ou lu une page du web, un ordre à la maison ou une chose à retenir devient une question « Oui / Non ». Sans mail ni page, rien ne change.
- « Laisse Claude contrôler » ouvre les demandes « ESSAI » d'un autre compte pendant 30 minutes ; « ferme le contrôle de Claude » les referme.
- Corrigé : après « ajoute … aux courses », toutes les demandes suivantes échouaient jusqu'au redémarrage.
- À poser avec `script.skynet_guichet`, `script.skynet_porte` et les deux automatisations de notification.

# 0.74.0

- Une commande peut répondre à un rappel : la maison compare chaque mail d'achat aux rappels ouverts, Claude ne tranche que s'ils partagent un vrai mot. Sûr : le rappel est coché et c'est montré, avec « Annuler ». Une étape, un doute ou une routine : une seule question. Le passé ne coche rien.
- « Ça m'intéresse » sur un mail où il n'y a rien à faire : il devient un sujet, avec une question et trois réponses. « Garde-le » le garde ouvert, sans Claude.
- Les lignes de la mi-journée, tous les jours de midi à 18 h ; le matin s'arrête à midi.
- « Mes sujets » : une ligne se glisse, à gauche elle se ferme (par la porte, avec ses rappels, « Annuler » la rouvre), à droite tout ce qui y attend se range.
- « ESSAI GESTE mail || rappel ; rappel » : le verdict au journal, sans effet.
- À poser avec `skynet-bref` 2.0.0, `skynet-ecran` 1.6.0 et `skynet-usage` 1.0.0.

# 0.73.0

- Une routine se change en le disant, à l'écrit comme à la voix : rythme, jour, heure, départ, nom, un jour en plus ou en moins, pause jusqu'à une date, reprise, arrêt. Sans Claude quand la phrase est claire ; sinon Claude la traduit et la maison calcule.
- La réponse montre l'avant, l'après et les prochaines fois. L'écran crée la nouvelle série, la relit, retire l'ancienne et recale le rappel ouvert ; « Annuler » ou « annule » remet tout. Rien n'est dit fait avant d'avoir été relu.
- Dans le doute (deux routines, deux heures, cette fois ou toutes, rythme pas clair, arrêt pour de bon), une question avec ses choix ; rien ne change en attendant.
- Demander une routine qui porte déjà ce nom à un autre rythme ne crée plus une deuxième série à côté : il propose de la changer, ou d'en ajouter une.

# 0.72.0

- Tout se traite comme un sujet : écrire devant un mail ou un rappel ouvre sa conversation, en entier, avec le mail ou le rappel attaché en haut. Il n'y a plus d'échange « de mail » ou « de rappel ».
- La conversation rejoint le vrai sujet si la chose y est rangée ensuite ; elle se ferme seule un jour après, s'il ne reste rien d'ouvert, et se rouvre dès qu'on y écrit.
- Devant un rappel, sans Claude : « c'est fait », « décale-le à mercredi 13 h », ou la date seule.
- À poser avec `skynet-ecran` 1.5.0, `skynet-fil` et `skynet-echange` 1.12.0.

# 0.71.1

- Une confirmation se lit, elle ne se devine plus : « ta routine est bien tous les 14 jours ? » compare avec le calendrier et répond « Oui » ou « Non, c'est enregistré… », avec les prochaines fois. Sans Claude.
- Claude voit enfin la vraie fréquence des routines (rappels, sujets, recherche, échanges d'avant), et ne dit jamais oui à une chose qu'il n'a pas lue.
- « tout les 14j », « 2 sem », « 1 samedi sur 2 », « une fois par an » sont compris. Une fréquence comprise à moitié ne crée plus rien : Skynet la demande.
- Une routine déjà là, au même rythme et à la même heure : il le dit, au lieu de « Routine créée ».

# 0.70.0

- Le jour de commande suit ses rappels : le premier donne l'heure où il fait le tour de ses besoins, la journée entière sert à commander. L'heure d'un rappel n'est plus prise pour une fermeture.
- Avant cette heure, Skynet prépare sans rien montrer : liste, idées de dîners et notification attendent. Ensuite la tuile est orange ; une seule notification le soir si rien n'est fait.
- Une liste attend la commande qui la livre, même des semaines avant ; une fois la commande partie, elle n'est plus à valider.
- Les produits à racheter sont proposés la veille du jour de commande, même quand il est avancé.
- Les idées de dîners préparées d'avance se montrent bien le moment venu.

# 0.68.0

- La suite du robot : « et après, l'entrée », ou une pièce demandée pendant qu'il tourne. Elle part quand il a vraiment fini, lavage compris, jamais à une heure devinée ; plusieurs à la suite, dans l'ordre. Un ordre à heure fixe qui le trouve occupé attend son tour. Arrêté ou bloqué : rien ne part, et c'est dit.
- Un rappel à plusieurs heures et avec une fin (« matin 8 h et soir 18 h jusqu'à samedi ») devient une seule série. Plusieurs jours séparés : autant de rappels, posés ensemble.
- Un rappel dit depuis un sujet est créé tout de suite et ne rejoint ce sujet que s'il en parle.
- Rien d'écrit = jamais « C'est noté » : la raison d'abord, dite une seule fois.
- Sans Claude, dans une page : « la liste », « demain », « on verra samedi matin », « tu as mis quoi au 9 ? », « tu as gardé … le 16 ? ».
- Un rappel coché ne laisse plus de tuile derrière lui. Préciser la chose ouverte ne demande plus de Oui.

# 0.67.0

- « Décider » modifie aussi : jour, heure et texte d'un rappel ou d'une chose de l'agenda ; nom, quantité et magasin d'un article. La même ligne reste, « Annuler » la défait en entier.
- Une question mise de côté en parlant ne revient plus en tuile dans la foulée : elle attend la veille du jour où ça presse, ou le rappel demandé pour elle.
- Un rappel déplacé se dit « Rappel déplacé », ce n'est plus l'événement qui semble bouger. Une fête garde son nom, sans « On reçoit » devant.

# 0.66.0

- Une réponse claire vaut le Oui : ajouter ou retirer des articles part tout de suite, vérifié ensuite. Ce qui demande encore un appui montre toujours sa question, jamais « Je l'écris » sans fin.
- « C'est noté » seulement une fois relu. Une chose déjà faite n'est plus un raté, une chose qui n'a pas bougé n'est plus « déplacée », une demande ne part plus par deux chemins.
- Une seule liste de courses par sujet : corrigée, jamais refaite de tête ; article, quantité, magasin et prix sur chaque ligne ; « Remplacer ». Retirée des courses, elle redevient prête.
- Sans Claude : « attends, mets pas », « enlève le bacon », les réponses touchées qui ne changent rien, « Oui, mets-la ».

# 0.64.0

- L'écran de la nouvelle tête : deux capteurs, `sensor.skynet_cerveau_tete` (les tuiles, les sujets, la notification) et `sensor.skynet_cerveau_pages` (la page ouverte et ses échanges). Tête éteinte, ils sont vides et rien ne change.
- Tout entre dans les sujets : missions, affaires, réponses aux mails, recettes, ce qui attend une réponse.
- La tuile change de couleur la veille ; à 19:30, une seule notification qui regroupe ; une autre dans la dernière heure.
- « Décider » : chaque ligne écrite s'annule ou se remet seule, sans toucher aux autres.
- Listes, choix, mails et textes prêts, retouchés au doigt ou en parlant. Un mail envoyé : la réponse est guettée, et le rappel qui le demandait se propose à cocher.
- Guetter une réponse, un prix, une promo ou une date : sans nouvelle au bout du délai, une question, jamais le silence.

# 0.63.2

- La nouvelle tête, une fois allumée, prend aussi « quelqu'un vient », « on sort » et « on annule » : l'heure et le nombre se demandent avant de noter.

# 0.63.1

- Un contrôle à blanc atteint bien la nouvelle tête.

# 0.63.0

- Une nouvelle tête, éteinte par défaut : le sujet entier sous les yeux, demander avant de décider (une question à la fois, avec ses réponses à toucher), puis tout ranger seul. Une réception notée règle aussi le mode invité et le robot.
- Allumer ou couper sans nouvelle version : demande de contrôle « ESSAI TETE OUI » ou « ESSAI TETE NON ». L'essayer éteinte et sans effet : « ESSAI TETE » suivi de la phrase.
- Éteinte, rien ne change : la 0.62.0 répond.
- La base gagne une table, sans changer de version : revenir à la 0.62.0 reste possible.

# 0.62.0

- Un échange comme une conversation : une question sur la proposition en cours (« et du coup ? ») garde la même proposition, sans la refaire ; une proposition refaite garde son nom, ou celui de son sujet.
- Jamais un conseil sans suite : ce que Skynet recommande est préparé dans la proposition, un choix est posé en choix, et ce qu'il ne sait pas faire est dit. Une question qui conteste vaut demande de correction.
- « Je n'ai pas décidé » : rien n'est tenu pour choisi, les possibilités sont redonnées.
- Fausse remarque « jeudi 12 ne correspond pas au calendrier » quand il s'agissait de 12 h : corrigée.
- Les échanges d'un sujet portent son nom dans la mémoire de la conversation. « OK vu », « pas grave » : sans Claude.

# 0.61.0

- La base répond sans Claude : où en est un sujet, qui on attend, jours et rappels, agenda (qui vient, combien à table, ce qu'il manque), prix, achats, dépenses, promos, magasins et horaires, mails, colis, goûts et règles dites. Aussi depuis un sujet, un rappel ou une chose de l'agenda ouverts.
- Petites écritures comprises sans Claude (créer un sujet, y noter, lier, idée cadeau, nombre à table, heure d'arrivée, sujet terminé) : toujours par la proposition, la porte et « Annuler ».
- Un mot inexpliqué : la base se tait et Claude reprend, comme avant. Réglage facultatif « base_repond » à faux : tout redevient comme en 0.60.0.
- Base : étapes déjà faites, infos sur place d'un rendez-vous, jour de livraison d'un colis, noms d'expéditeurs décodés.

# 0.60.0

- Le socle est branché : toute demande que la maison ne sait pas faire seule (échange, voix, sujet, rappel, agenda) passe par un seul chemin. Il cherche, prépare une proposition, la contrôle ; la maison écrit après l'appui ; il relit et dit ce qui a été fait.
- Une proposition se corrige au doigt ou en parlant ; les corrections simples ne coûtent rien. Annuler et Refaire pour tout.
- Les appuis n'attendent plus la fin d'une réponse de Claude.
- Interrupteur sans nouvelle version : « ESSAI SOCLE OUI » / « ESSAI SOCLE NON ». Sans la liste des appuis, le chemin d'avant répond.

# 0.59.5

- Socle : le magasin d'un article est l'habituel, sauf si la demande en nomme un.

# 0.59.4

- Socle : un mail est lu avec ceux du même expéditeur qui l'ont suivi (abonnement pris puis résilié, commande puis livraison) ; quantité dite une seule fois.

# 0.59.3

- Socle : une réponse de Claude sans la forme voulue est redemandée une fois (essai seulement), agenda réservé à ce qui en est, titres écrits comme à l'écran.

# 0.59.2

- Socle, après l'essai avec la vraie tête : nombre d'invités et séjours de plusieurs jours écrits au bon endroit, « tout au Drive » respecté, compteur « ×N », prix relevé écarté s'il ne correspond pas au format, achats hors courses à part, ligne refusée corrigée avant d'être montrée.

# 0.59.1

- Le socle utilise partout l'heure de la maison, jamais celle de la machine (l'app tourne à l'heure universelle).

# 0.59.0

- Le socle de la refonte (dossier « socle ») est présent dans l'app, pas branché : aucun changement à l'usage, aucun fichier créé.
- Banc : « ESSAI BANC SOCLE 2 » fait préparer des demandes par le socle sur une copie en mémoire des listes. Rien n'est écrit dans la maison.

# 0.58.1

- Le plafond de dépense peut être relevé pour la journée en cours seulement (« ESSAI PLAFOND 15 », 20 € au plus).

# 0.58.0

- Le nouveau moteur sert à toutes les demandes : Claude cherche lui-même, garde le fil, et fait agir la maison. Réglage « outils_actif » à faux pour revenir au chemin d'avant.

# 0.57.3

- Une question « pourquoi » n'a plus l'état pour réponse : la cause est cherchée.
- « Ne fais pas … ce soir et … » : les deux demandes sont traitées.
- « Rajoute … dans le texte » change le texte du rappel ; une réponse n'annonce plus un ajout qui n'a pas lieu.
- Une recherche dans les mails rend jusqu'à 20 mails avec leurs montants.

# 0.57.2
- « Ouvre la liste courses », « ouvre le pop-up correspondant à courses » : l'écran s'ouvre.
- « Rajoute chez … dans le texte », juste après un rappel : ce n'est plus un article de courses, le rappel est complété.

# 0.57.1
- Les détails d'un appareil donnés à Claude vont à l'essentiel (pièces, programmes), et les notes des rappels lointains sont raccourcies.

# 0.57.0
- Quand la maison n'a pas su répondre, Claude cherche lui-même (appareils et leur historique, rappels, mails, agenda, sujets, courses, recettes, missions, échanges d'avant, Internet), garde le fil des derniers échanges, peut faire faire un ordre par la maison (mêmes confirmations, même temps pour annuler) et retenir une règle. Même façon de travailler dans l'échange, depuis un rappel et dans un sujet. D'abord éprouvé à blanc : les vraies demandes gardent le chemin d'avant (`outils_actif`).
- « Fait » dit depuis un rappel le coche ; « c'est fait ? » est une question. « Ouvre la tuile BMW », « accueil standard » : l'écran s'ouvre.
- Dans un sujet, une liste ou un texte préparé n'est plus coupé.
- Un contrôle (« ESSAI ») ne lance plus jamais une mission et ne coche plus rien.
- Banc : « ESSAI BANC VRAI 2 » fait passer les phrases par tout Skynet, à blanc.

# 0.56.4
- « Pourquoi le mode invité est allumé ? », « le mode invité, c'est pour qui ? » : réponse sans Claude, d'après l'agenda et les heures réglées dans la maison (pour qui, depuis quand, jusqu'à quand), avec « Couper ». Réglé à la main, ou coupé avant l'heure : c'est dit aussi.
- Une question sur la maison qui va jusqu'à Claude lui donne toujours l'agenda d'aujourd'hui et de demain, heures de fin comprises.
- « Retire le mode invité stp pour aujourd'hui » est compris.

# 0.56.3
- « On garde le rappel » retire ce qui était préparé ; ce qui dépend d'une réponse attend la réponse, pas l'envoi ; adresse d'un nouveau magasin rangée au bon endroit.

# 0.56.2
- Une demande de contrôle ne compte plus comme un échange du sujet.

# 0.56.1
- Correction : la date du jour était mal passée au compte de dépense, la réponse dans un sujet échouait.

# 0.56.0
- Tout devient un sujet : on lui parle depuis un sujet, un rappel ou une chose de l'agenda ; il répond, puis prépare chaque élément (rappel, lieu, courses, attente, « après »), à valider un par un.
- Un nouveau rappel est préparé sur une fiche s'il y a une vraie raison (pris ce jour-là, magasin fermé, sujet voisin) ; sinon silence.
- Magasins gardés en mémoire (dans la maison), horaires revérifiés avant d'y aller.

# 0.55.0
- Les trois briefs disent où est l'autre adulte du foyer, en tête de « Maintenant » : au travail (heures de départ et d'arrivée), en route (arrivée prévue), à la maison (heure du retour, ou « repos aujourd'hui » d'après l'agenda). Position inconnue : pas de ligne.

# 0.54.2
- Agenda : « ajoute lundi 28 jusqu'à 16h30 : Mamie chez moi », « rajoute Papi mardi 8h-16h », « ajoute à l'agenda … », « Mamie est chez moi lundi » sont notés tout de suite, avec « Annuler ». « Rajoute à l'agenda » seul : une question, puis la phrase suivante est notée. « … idée repas … » devient la note de la réception.
- « Non, agenda », « mets-le dans l'agenda » : la demande d'avant est notée là.
- Claude ne dit plus qu'il ne sait pas écrire dans l'agenda : il propose « Noter », et c'est la maison qui écrit.

# 0.54.1
- Vent : une prévision qui ne donne pas de vent par jour (Météo-France) ne répond plus « 0 km/h » ; c'est le plus fort de ses heures. « Du vent ce week-end ? » et « cette semaine ? » répondent sur ces jours-là, plus sur aujourd'hui.

# 0.54.0
- L'agenda du foyer (`agenda.py`) : qui est où, réceptions, invitations, sorties, absences. Comprend sans Claude « jeudi je suis en télétravail », « on reçoit 6 adultes et 2 enfants samedi soir », « on est absents du 13 au 20 », « qui est où jeudi ? », « on a quoi ce week-end ? » ; une seule question s'il manque le jour ou le nombre, « Annuler » ensuite. La liste, les prénoms et les noms viennent de la table privée de la maison.
- `sensor.skynet_cerveau_agenda` : quatre semaines du planning, les réceptions validées et les sorties avec un lieu, pour les automatismes. `sensor.skynet_cerveau_agenda_lot` : ce que la maison doit écrire ; le cerveau n'écrit pas la liste.
- Recettes : les idées de la semaine tiennent compte des réceptions (nombre, note) et des soirs où on ne dîne pas là ; « prépare des idées de recettes pour la réception de samedi » en ajoute trois.
- Réponses aux mails et questions : elles regardent l'agenda. « Demain on fait quoi ? » dit aussi qui est où.

# 0.53.0
- Brief du retour et brief du soir (`matin.py`) : l'état à date (ce qui tourne, voiture, volets le soir, températures), puis Skynet (mails et colis de l'absence, ce qu'il a fini tout seul : Drive à la facture, poubelle vue à la caméra). Le soir, le temps de demain.
- Prêts dès le retour, puis refaits toutes les 5 minutes tant qu'un brief est d'actualité.

# 0.52.1
- Brief du matin : la même prévision météo que l'écran d'accueil.

# 0.52.0
- Brief du matin (`matin.py`) : la nuit (passages, recharge finie, coupures), l'état à date (ce qui tourne, températures, météo, consommation d'hier seulement si elle sort de l'ordinaire, ce qui manque), puis Skynet (mails arrivés dans la nuit, colis du jour, ce qui a été appris). Le programme des robots et du chauffage n'y est plus.
- Imprimante : l'état « tray_empty » ne veut plus dire « sans papier », ni dans le brief, ni dans les réponses, ni dans les conseils.

# 0.51.1
- Réponses d'avance : une personne qui écrit à lui attend une réponse par défaut (un « bien reçu » compris) ; contrôle « comme à l'arrivée du mail ».

# 0.51.0
- Réponses aux mails écrites d'avance (`reponses.py`, `sensor.skynet_cerveau_reponses`) : quand une personne ou un service client attend une réponse écrite, trois textes sont prêts avant l'ouverture du mail. Même chose pour la relance d'un mail resté sans réponse, deux heures avant son rappel ; si une réponse est arrivée entre-temps, c'est dit à la place. Huit par jour au plus. Rien n'est envoyé sans un appui.
- Ces textes reprennent la façon d'écrire des échanges précédents avec la même personne.
- La relance se choisit après l'envoi : tout mail parti est noté, et suivi seulement si un rappel le relance.

# 0.50.1
- La part des demandes traitées sans Claude se compte sur toutes les demandes, à partir de la pose. Contrôle d'une réponse refaite (« ESSAI REFAIRE … »).

# 0.50.0
- Réglages choisis sur de vraies questions, notées à l'aveugle (banc) : questions et réponses aux mails en Sonnet effort moyen (avant : bas), même prix. Haiku garde le tri, il se trompe trop pour répondre.
- « Faux » ou « À côté » sous une réponse : elle est refaite une fois par Opus. Jamais un ordre à la maison.
- `appris.py` : chaque nuit, les phrases que la maison n'a pas comprises deviennent des tournures apprises, essayées sans effet puis relues avant d'être gardées. Elles ne servent que quand la maison n'a pas compris. Un ordre demande un « oui » la première fois. « Quelles phrases tu as apprises ? » les montre, avec « Oublier ». Capteur `sensor.skynet_cerveau_appris` : la part des demandes traitées sans Claude.
- Une seule recherche par sujet : un rappel déjà couvert par une mission récente n'en lance pas une deuxième ; une retouche repart de ce qui a été trouvé, avec un effort plus haut.

# 0.49.1
- Le banc (`banc.py`) : de vraies questions rejouées avec plusieurs réglages de modèle et d'effort, notées à l'aveugle. Contrôle seulement : rien n'est lancé ni montré, les questions ne sont jamais dans ce dépôt.

# 0.49.0
- La mémoire (`memoire.py`) : « retiens que… », « oublie que… », « qu'est-ce que tu sais de moi ? ». Chaque nuit, le rangement retient aussi ce qui a été dit de durable dans la journée (5 lignes au plus ; jamais santé, argent, code ni mot de passe).
- Nouveau capteur `sensor.skynet_cerveau_memoire` : ce que la maison doit ajouter à la liste, ou en retirer. Le cerveau n'écrit toujours rien lui-même.

# 0.48.0
- Une recette gardée reste « à cuisiner » jusqu'à ce qu'elle soit cuisinée ou retirée : de nouvelles idées ne l'effacent plus (`sensor.skynet_cerveau_cuisine`, commandes `cuisinee`, `decuisiner`, `reprendre`). « On mange quoi ? » les cite d'abord.

# 0.47.0
- Une routine se crée en le disant (« rappelle-moi tous les lundis à 8 h de… », « crée une routine… ») : les mots de répétition deviennent la règle du calendrier (`routines.py`) ; la maison crée le premier rappel et l'écran de Skynet écrit la règle, avec « Annuler ». Une répétition pas claire reste un rappel unique, et c'est dit.

# 0.46.1
- « Mes playlists » : la bibliothèque peut être lue (lecture seule). Une musique envoyée par un téléphone est dite, au lieu de « pas de musique ».

# 0.46.0
- Le réveil se règle en le disant : son, enceinte, jours, avec l'heure si elle est dite.
- Ajouter ou enlever une enceinte, « mes playlists », « ouvre les robots », pause et reprise de la télé, « détaille ».
- Un ordre qui se répète (« éteins la télé tous les jours à 22 h ») : toujours une confirmation, qui dit ce que la maison fait déjà seule ; au départ, le temps d'annuler reste. Rien à faire ce jour-là : silence. « Quels ordres sont programmés ? » les montre, avec « Arrêter ». (`regler.py`, `repetes.json`)

# 0.45.0
- La maison dans le brief du matin (`matin.py`, `sensor.skynet_cerveau_matin`) : températures, voiture, robots du jour, programme du chauffage, passages de la nuit, consommation d'hier, ce qui manque ou ne répond pas. Tous les matins, gratuit ; ce qui est à regarder passe devant.

# 0.44.1
- Une demande de contrôle (« ESSAI … ») à plusieurs ordres ne fait plus rien partir : quand tout le reste était déjà fait, la musique, elle, était vraiment mise en pause.

# 0.44.0
- Un rappel se décale tout de suite, sans bouton à presser : « décale-le à mercredi 13 h », « reporte le dentiste à la semaine prochaine », ou la date toute seule depuis un rappel ouvert. Sans heure dite, il garde la sienne ; une routine, cette fois seulement. La maison le fait et l'écran garde « Annuler ». Même chose pour cocher quand Claude a trouvé le rappel d'après la demande.
- Chauffage : « le mode auto couperait ? », « pourquoi il ne se coupe pas ? » disent la pièce qui bloque et la règle. Les montées à 22° sont dans le programme de la maison (`sij` : seulement certains jours EDF). Les seuils sont donnés à Claude.
- Deux ordres dictés sans virgule sont faits tous les deux. « Nettoyage intense de … », « le robot en aspiration sur les trois chambres » compris.
- La liste de courses des deux magasins : un bloc chacun. « Récap de tout ce qui tourne » : répondu par la maison.
- « J'ai quoi demain » n'est plus pris pour la suite d'une question sur la maison.
- « Retire cette tuile » : l'écran s'en occupe (`rappels.type` = `tuile`).
- Propositions de courses de la semaine : rien si la commande est déjà passée.

# 0.43.1
- « Rappelle-moi ce que j'ai demain », dit juste après une question sur la maison, n'est plus pris pour la suite de cette question.

# 0.43.0
- À l'oral, le point d'interrogation ne se dit pas : une question se reconnaît à sa tournure (`oral.py`, une seule règle, appelée par tout ce qui lit un ordre). « Il manque quoi » n'est plus ajouté aux courses, « mode invité jusqu'à quand » répond au lieu de proposer.
- « Rappels de demain », « programme de la semaine », « rappelle-moi ce que j'ai demain », dictés : une réponse, plus un rappel à créer.
- « Il faut sortir la poubelle » n'est plus un article ; « il faut acheter du lait » ajoute « Lait ».
- Claude sait qu'une phrase dictée finie par un point est le plus souvent une question.

# 0.42.0
- Idées de dîners prêtes le mercredi soir (`jour_recettes`, `heure_recettes`, facultatifs), à temps pour une commande le jeudi ou le vendredi. Toujours rien si la commande de la semaine est déjà passée, ni si des idées ont été demandées dans la semaine.
- À la demande, n'importe quel jour : « propose-moi des idées de dîners ». Les idées en cours sont montrées sans rien dépenser ; « de nouvelles idées de dîners » en cherche d'autres, celles déjà gardées restent.

# 0.41.0
- Les idées de dîners de la semaine ont leur propre heure. Commande déjà passée depuis lundi (liste `liste_commandes`) : rien n'est préparé, donc rien n'est dépensé. Un rappel ouvert du jour qui dit de faire la commande : elles sont prêtes dès le matin (`heure_recettes_matin`, 07:00, facultatif). Sinon, comme avant, à `heure_courses`. La commande `lancer` les prépare toujours, quand on veut.

# 0.40.0
- Plus de lecture locale, sans Claude : consommation et coût par appareil et par période (statistiques de Home Assistant), mois et années nommés, comparaisons, minimum et maximum, habitudes, heures d'ouverture et de fermeture des volets, « tout va bien ? », « qu'est-ce qui est allumé ? », « je peux lancer une machine ? », entretien de la voiture, lave-vaisselle, plaques, sèche-serviettes. Moteur dans `mieux.py`, au-dessus de `savoir.py`, même règle : un mot inexpliqué, et la demande suit le chemin d'avant.
- Les réponses tiennent en 3 à 4 lignes : la réponse, puis une info utile par ligne (`sous`, lignes séparées par un retour). La même règle est donnée à Claude.
- Ce que la maison n'a pas (capteur absent) ou ne doit pas faire (serrures, surveillance) est dit clairement, avec ce qui est possible à la place.
- « Préviens-moi quand … » (`veille.py`) : une température, la voiture, un robot, le linge, le four, une arrivée, la pluie, la télé… Une seule fois, 24 h au plus. Capteur `sensor.skynet_cerveau_veille` (`alertes`, `attend`) ; la notification est envoyée par la maison. « Qu'est-ce que tu guettes ? », « ne me préviens plus », « annule ».
- Nouveaux ordres (`ordres.py`) : annonce sur les enceintes, mode invité (toujours confirmé), lumière dehors, station des robots, lecture aléatoire et répétition, son de nuit et dialogues de la télé. L'app ne lance rien : elle publie la ligne, la maison l'exécute.
- « Ajoute du lait » suffit, sans dire « à la liste », et la réponse dit le magasin, avec de quoi en changer.
- Pouces sur les réponses : gardés 60 jours dans `sensor.skynet_cerveau_avis`, relus par la revue de la semaine.

# 0.39.1
- Un expéditeur au nom fait seulement de chiffres ne bloque plus la relecture d'un rappel déjà préparé : sans elle, un dossier restait tel quel alors qu'un mail était arrivé depuis.

# 0.39.0
- Sur un rappel qui porte un mail, Skynet dit ce qui a déjà été répondu, avec la date : ce qui lui a été écrit sur ce mail (« Paiement automatique »), ou la réponse envoyée dans la même conversation après la création du rappel. Rien n'en est conclu, l'écran la cite et demande. Lecture seule, sans appel à Claude, Gmail regardé toutes les 30 minutes. Attribut `verite` de `sensor.skynet_cerveau_rappels`, code dans `verite.py`, réglage facultatif `verite_actif`.
- « C'est faux » sous une réponse (commande `faux <rappel> <ce qui était affiché>`) : gardé avec le rappel et ajouté aux ratés (genre `faux`), relus chaque semaine.

# 0.38.1
- Trajets : « combien de minutes en voiture pour … ».

# 0.38.0
- Les trajets et le trafic ont une réponse sans appel à Claude, dits comme on veut : « pour rentrer, la route c'est comment ? », « le trajet pour rentrer, tout est OK ? », « il y a du trafic ? », « pour 16h, le temps de trajet jusqu'à mon domicile », « combien de temps pour aller à … ? ». Temps, heure d'arrivée, bouchon par rapport à d'habitude, et `lien` pour ouvrir le trajet. « Et demain à 8h ? » garde le même trajet.
- Le temps est demandé à un script de la maison (réglage facultatif `script_trajet`, lecture seule). Lecture de la phrase dans `trajets.py`, même règle que le reste : un mot inexpliqué, et la demande suit le chemin d'avant ; Claude reçoit alors aussi le trafic du retour.
- « Tu es relié à Waze ? » : la réponse est oui, avec des exemples. « Montre nos derniers échanges » : il dit où ils sont, au lieu de dire qu'il ne les a pas.

# 0.37.1
- Les couleurs EDF des jours passés ne répondent pas au moment de la reprise : nouvel essai toutes les 10 minutes, puis les jours sont recomptés (coût compris).

# 0.37.0
- La consommation sur la durée voulue : « sur 30 jours », « les 15 derniers jours », « sur 3 semaines », « ce mois-ci », « cette année », ou plusieurs périodes dans la même phrase (« hier, sur 7 jours, sur 30 jours »), avec la moyenne par jour et le coût hors abonnement. Sans appel à Claude.
- Au premier démarrage, la mémoire des jours reprend l'électricité des jours d'avant dans les statistiques de Home Assistant (`recorder.get_statistics`, lecture seule), gardées sans limite de temps. Un jour dont la couleur EDF manquait est recompté. Quand la mémoire ne remonte pas assez loin, la réponse le dit.
- Télé, chauffage, robots, recharge, four, sapin : « sur 30 jours » est compris aussi, depuis le premier jour gardé en mémoire.
- « Virgule » dicté entre deux mots n'empêche plus de comprendre la phrase.
- Rôles facultatifs de la table de la maison : `edf_histo` (couleurs des jours passés) et `edf_tarifs_du` (date des tarifs).

# 0.36.1
- « Cache la proposition recette », « pas de recettes cette semaine » : la ligne des idées de dîners part jusqu'aux prochaines idées, sans appel à Claude, à l'écrit et au raccourci. « Remets les idées de recettes » la fait revenir. Rien n'est gardé, refusé ni effacé.

# 0.36.0
- La maison répond d'abord. Environ 35 sujets (télé, chauffage, températures, météo, électricité, voiture, robots, volets, linge, musique, colis, courses, imprimante, piles, présence…) ont une réponse immédiate, sans appel à Claude, avec les durées d'aujourd'hui, d'hier et de la semaine. Règle : elle ne répond que si tous les mots de la phrase sont expliqués ; sinon la demande suit le chemin d'avant.
- Quel capteur dit quoi, les pièces et les noms viennent d'un script de la maison (`script_savoir`, lecture seule), jamais de ce dépôt. Moteur dans `savoir.py`, réglage facultatif `savoir_actif`, vrai par défaut.
- La conversation se suit 10 minutes : « et hier ? », « et celui de l'étage ? », « éteins-la », « oui », « la cuisine », « à 40 % », « le premier ».
- « Annule » ou « stop » : un ordre qui attend de partir ne part pas ; déjà parti, il est arrêté, ou les boutons pour revenir en arrière s'affichent. Un nouvel ordre au même appareil remplace celui qui attendait.
- Plusieurs ordres dans une phrase (« ferme les volets et éteins la télé », « ferme le volet du salon et de la cuisine », « aspire le salon et la salle de bain ») : un seul compte à rebours, puis tout part. « Éteins tout » : seulement ce qui marche.
- Un ordre pour plus tard (« éteins la télé dans 30 minutes », « ferme les volets à 22 h », « allume le sapin à la tombée de la nuit ») : gardé dans l'app (`differes.json`, il survit à un redémarrage, deux jours au plus), donné à l'heure dite comme s'il venait d'être dicté, avec 10 s pour annuler. « Annule », « plutôt 22h30 », « quels ordres sont programmés ? ». Sans heure précise, une question. Absent à ce moment-là : seul ce qui ferme, coupe ou arrête part sans demander. Lecture de l'heure dans `plus_tard.py`.
- « Pas cette fois » : « n'ouvre pas les volets demain matin », « ne ferme pas les volets avant 22 h », « pas d'aspirateur ce soir », « pas de réveil demain », « pas de chauffage cette nuit », « laisse-nous dormir demain », « laisse le sapin allumé ce soir ». La pause est tenue par la maison et se lève seule à l'heure dite, même si l'app est arrêtée ; « annule » la lève tout de suite. « Ferme les volets à 22 h » retient aussi l'automatique, qui les fermerait avant. « Ne ferme pas … » ne lance jamais l'ordre contraire. Une pause qui n'a pas pu être mise est dite (« je n'ai rien mis en pause »), jamais supposée. « Ne coupe pas le chauffage » : il dit quand la maison le coupe et propose de le rallumer juste après. Lecture dans `pauses.py`.
- « Pendant 2 heures », « jusqu'à 22 h » (télé, sapin, musique, volets, recharge, robot en pause, chauffage) : l'ordre part maintenant, l'inverse est gardé pour la fin et se voit dans « quels ordres sont programmés ? ». « Coupe le chauffage pendant 2 heures » met aussi l'automatique en pause. « Annule » retire les deux.
- Ce que la maison fera toute seule : « les volets se ferment à quelle heure ? », « le robot passe quand ? », « pourquoi le chauffage est coupé ? », « qu'est-ce qui se passe tout seul demain matin ? », « qu'est-ce qui est en pause ? ». Horaires et conditions viennent de la table de la maison, rapprochés des pauses et de l'état du moment (`seul.py`) ; Claude les reçoit aussi.
- « Annule » juste après un article ajouté aux courses (ou retiré) : l'inverse, sur la même liste. Juste après un rappel créé : `maison` porte `annule_rappel` (uid), la maison le retire.
- « Stop » tout court : ce qui bouge ou joue en ce moment (volets, robot, réveil, musique) ; plusieurs choses à la fois, une question. « Annule » après la télé, le sapin, la recharge ou le réveil : l'inverse est fait.
- La musique se demande librement (« mets du jazz dans le bureau », « je veux écouter … », « mets de la musique ») ; un nom qui peut aussi être un produit, ou une pièce sans enceinte : une question.
- Un ordre dit autrement (« ferme la cuisine », « passe l'aspirateur dans l'entrée », « tu peux allumer la télé ») est ramené à une phrase de la maison, toujours vérifiée à blanc. « Lance le robot » : une question.
- Un ordre mal entendu par la dictée (« respire le bureau ») est rapproché d'une phrase de la maison ; la réponse dit ce qui a été compris et laisse le temps d'annuler. Sans ordre précis, rien ne part.
- L'heure, la date, une fête, les rappels en retard ou le prochain, « qui est passé ? » (journal des caméras lu par `script_passages`) et les questions du jour, de la semaine ou des mails dites autrement : réponse immédiate aussi.
- « J'ai froid », « bonne nuit », « on part », « on regarde un film » : les commandes utiles en ce moment sont proposées, c'est lui qui choisit. Une commande pas comprise propose les plus proches.
- « Ce type de mail, toujours dans mon fil » : la règle est notée au carnet par la maison, après son oui.
- Quand Claude répond, il reçoit la maison en clair (une ligne par sujet, durées comprises) et la description des automatismes concernés, au lieu des états bruts. Une question sur la maison seule n'envoie plus ni mails ni rappels. Il peut ajouter `module` : les boutons de l'appareil sous sa réponse.
- Mémoire des jours : une ligne de durées par jour (télé, chauffage, robots, recharge, électricité…), gardée 400 jours sur la machine, pour « ce mois » et « cette année ».
- Les questions sur la maison que Claude a dû traiter sont notées avec les mots pas compris (`payees` dans le capteur des ratés), pour la revue de la semaine. Nouveau capteur `sensor.skynet_cerveau_sait` : les questions que la maison sait traiter, proposées pendant la frappe.
- Une demande qui commence par « ESSAI » est lue comme une vraie, mais aucun ordre ne part.

# 0.35.0
- Ce qu'il demande sur ses rappels est compris sans appel à Claude : « ouvre mes rappels », « c'est quand le prochain … ? », « c'est fait, coche celui-ci », « je suis absent samedi » (jour, week-end, dates, matin, après-midi ou soir).
- « Celui-ci » garde le rappel dont on vient de parler (10 minutes). La date d'une routine et la suivante viennent de son calendrier, vacances comprises. Plusieurs rappels possibles, ou un nom mal entendu : une question avec les choix, rien n'est coché.
- L'app ne coche et ne déplace toujours rien : la réponse porte `rappels` (type, uid, dates), une automatisation de la maison coche, et l'écran propose quoi faire d'une absence.
- Une phrase pas reconnue part en question, comme avant. Réglages facultatifs `calendrier_routines` et `calendrier_vacances`.

# 0.34.0
- Robots, volets, chauffage, télé, recharge et silence des caméras se commandent aussi à Skynet, avec les mêmes phrases que l'assistant vocal et sans appel à Claude.
- La phrase est d'abord posée « à blanc » : la maison dit ce qu'elle ferait, sans rien lancer. Skynet l'écrit, laisse 5 s pour annuler (10 s si c'est dicté), puis une automatisation de la maison lance l'ordre. Arrêter se fait tout de suite.
- Loin de la maison : une confirmation à chaque fois. Alertes des caméras en silence : toujours une confirmation. Phrase pas claire : une question, rien n'est lancé.
- L'app ne lance toujours rien elle-même : elle publie l'ordre (`maison`), avec la ligne de boutons du module (`l`) et le temps d'attente.

# 0.33.1
- « Nettoie ma boîte mail » n'est plus pris pour un ordre de robot : une phrase qui parle de mails, de rappels, de colis ou de missions reste une demande à Skynet.

# 0.33.0
- Les phrases de la maison (musique, son, minuteurs, températures, four, état de la maison…) se disent aussi à Skynet, à l'écrit et au raccourci, sans appel à Claude. L'app ne tient aucune liste : elle demande à Home Assistant si la phrase est une de celles de l'assistant vocal (reconnaissance seule, rien n'est lancé) et de quelle automatisation elle vient.
- L'app ne lance toujours rien elle-même : elle publie la phrase (`maison`), une automatisation de la maison la fait et dépose sa réponse dans la liste des demandes.
- Musique demandée loin de la maison : elle demande avant. Titre introuvable : les playlists les plus proches. Robots, volets, chauffage, télé, recharge, caméras : rien n'est lancé, renvoi vers l'autre assistant.
- Une phrase reconnue mais pas comprise (« il fait combien à Lyon ») part en question, comme avant. Réglage facultatif `maison_actif`, vrai par défaut.

# 0.32.2
- Les anciennes réponses gardent leurs lignes plus longtemps : ce qui ne s'affiche pas (sources, coût) part en premier quand la place manque, et les demandes de contrôle ne sont plus publiées au-delà de 2 minutes.

# 0.32.1
- « Des choses à savoir ? » : un seul appel à Claude au lieu de deux, avec moins de données, donc une suite plus rapide.

# 0.32.0
- Réponses gratuites et immédiates à ce que la maison sait déjà : les idées de recettes de la semaine (`lignes` avec `recette` et `gardee`), les missions, les rappels préparés. « Demain on fait quoi ? » et ses variantes sont reconnues, même précédées de « super », « et », « du coup ».
- « Des choses à savoir ? » : la maison donne tout de suite ce qu'elle sait, Claude complète dessous. Si Claude ne répond pas, les lignes de la maison restent.
- Nouveau capteur `sensor.skynet_cerveau_encours` : l'étape en cours (« J'ouvre le mail de… ») et la réponse au fur et à mesure qu'elle s'écrit. État « repos » le reste du temps.
- Une question ne peut plus passer à côté de ce que Skynet a préparé : recettes, missions, rappels préparés et colis font partie de ce qu'il lit.
- Moins de données par question : Haiku dit quels thèmes relire (réglage facultatif `questions_themes`, vrai par défaut). Dans le doute, tout est relu.
- Les demandes sont regardées deux fois par seconde, et le journal dit le temps de chaque réponse.

# 0.31.0
- Claude en panne, surchargé, crédit vide ou clé refusée : la demande est gardée et reprise toute seule toutes les 5 minutes, 48 h au plus (avant : « Réessaie dans un moment » et elle était perdue).
- `sensor.skynet_cerveau_fil` dit si Claude répond (`claude` : `ok`, `depuis`, `raison`), pour le fil de Skynet.

# 0.30.0
- Demander devient un fil : les demandes de 7 jours et leurs réponses sont publiées dans `sensor.skynet_cerveau_fil` (écrites, dictées, et ce qui en a été fait).
- Les demandes écrites arrivent par une liste (`todo.skynet_demandes`, réglage facultatif `liste_demandes`) : plusieurs à la suite, 1000 caractères, rien ne se perd.
- « Programme un rappel… » écrit est lu comme un rappel dicté (Haiku), et la maison le crée tout de suite. Pas compris : la demande part en question.
- Réponses : les valeurs à recopier à part (`a_copier`, contrôlées dans ce qui a été lu), et chaque ligne dit quel rappel ou quel mail elle ouvre.
- Une mission garde sa demande jusqu'à 800 caractères (200 avant).

# 0.29.1
- Les demandes de contrôle (« ESSAI… ») n'entrent pas dans la liste de ce qu'il n'a pas su faire.

# 0.29.0
- Demander agit sur un rappel qui existe : ajouter une note, y joindre un mail, le relier à une affaire (`rappel_completer`, toujours après un appui). Un code ou un numéro absent des données lues est refusé.
- Demander ouvre en entier les mails dont parle la demande (2 au plus, pièces jointes lisibles comprises, lecture seule). Le choix se fait avec Haiku. Réglage facultatif : `questions_mails`.
- Ce qu'il n'a pas su faire est noté 60 jours dans `sensor.skynet_cerveau_rates`, et repris en un point dans le bilan de la semaine.
- Après un redémarrage de Home Assistant, tous les capteurs reviennent seuls en moins d'une minute.
- Tour du soir : un automatisme éteint de longue date n'est plus signalé, la date d'arrêt ne repart plus à zéro à chaque redémarrage, et un même arrêt n'est signalé qu'une fois.

# 0.28.0
- Deux capteurs au lieu d'un : ce que montre la feuille Carnet (dépense, tâches, bilan, rangement, derniers appuis, dossiers des briefs, écartés) passe dans `sensor.skynet_cerveau_carnet`. Le capteur principal dépassait la taille que Home Assistant garde dans son historique.

# 0.27.5
- Affaires : une partie d'une affaire existante n'est plus proposée comme une nouvelle.

# 0.27.4
- Rappel dicté : le lieu dit dans la phrase (« à La Tour-du-Pin ») est rendu à part (`rappel_voix.lieu`), seulement avec une vraie heure. La maison s'en sert pour dire quand partir.

# 0.27.3
- Affaires : chaque rappel relié est dans sa partie ; une facture qui revient n'est plus proposée comme affaire.

# 0.27.2
- Affaires : deux sujets avec la même personne ne se mélangent plus, et plus de mails visibles par page.

# 0.27.1
- Après le premier essai réel : une affaire à clore demande d'abord si l'argent attendu est arrivé, pas si un paiement déjà fait est bien parti.

# 0.27.0
- Une page par affaire (demande du 22/12/2026) : ses mails reçus et envoyés, ses rappels, ses missions, ses documents, où on en est et la prochaine étape. Capteurs `sensor.skynet_cerveau_affaires` et `sensor.skynet_cerveau_affaires_detail`.
- Relue seulement quand quelque chose bouge (mail reçu ou envoyé, rappel coché, mission prête, délai passé, mot de l'utilisateur) : le guet de Gmail toutes les 30 min est gratuit, une relecture par heure et par affaire au plus, 12 par jour.
- Un rappel du même sujet n'est relié qu'après un oui, sauf s'il porte le même mail, la même mission ou le même numéro de dossier.
- « Où en est … ? » et « mes affaires » : réponse gratuite, à l'écrit et à la voix. Le dimanche, une affaire proposée au plus.
- Réglages facultatifs : `affaires_actif`, `affaires_max_jour`, `modele_affaires`, `effort_affaires`.

# 0.26.2
- Un lien périmé (mail, mission) sur un rappel est retiré au tri suivant.

# 0.26.1
- Après le premier essai réel : un rappel qui porte un mail n'est signalé que si l'on sait dire ce que le mail apporte.

# 0.26.0
- Rappels préparés (demande du 22/12/2026) : la veille à 18:00, lecture des rappels du lendemain (ni routines, ni anniversaires). Ce qui existe déjà est relié (mission, mail attaché), ce qui peut l'être est préparé (5 par jour au plus), le reste ne change pas. Capteur `sensor.skynet_cerveau_rappels`.
- « Prépare-le » et « Le découper » à la demande sur un rappel.
- Reports : un report compte quand le rappel change de jour ; le compte est publié pour la question du 3e report.
- Réglages facultatifs : `rappels_prets_actif`, `heure_rappels_prets`, `rappels_prets_max`.

# 0.25.3
- Le temps affiché n'est jamais plus court que celui de la recette écrite (« 10 min » pour des légumes qui cuisent 20 min).

# 0.25.2
- Un temps de page sans rapport avec la recette simplifiée (« 2 h » pour des wraps) est ignoré.

# 0.25.1
- Après le premier essai réel : les idées avec le lien d'une vraie recette passent d'abord, 3 sans lien au plus quand c'est possible.

# 0.25.0
- Recettes simples (demande du 22/12/2026) :
  - 6 ingrédients au plus (hors sel, poivre, huile, beurre), 4 étapes au plus, 15 min occupé au plus quand le réglage est sur « 20 min », semaine et week-end ; contrôlé en code, une idée qui dépasse est écartée.
  - Les idées partent de « bases_du_foyer » : ce que la maison achète le plus sur 4 mois (rythme de `todo.courses_ub`, à jour chaque samedi). Une seule idée par base, 2 au plus hors de ces bases. Les achats récents ne limitent plus rien.
  - Les classiques sont permis ; plus de « 3 origines de cuisine », de sauce ni de technique demandées ; au plus le nombre de découvertes réglé.

# 0.24.2
- Rappel dicté : le titre n'est plus coupé à 120 caractères au milieu d'un mot ; il est gardé en entier (240 au plus, au dernier mot entier).

# 0.24.1
- Après le premier essai réel : une date passée juste (« vendredi 11 ») n'est plus signalée comme fausse dans une réponse ; la réponse « Ma semaine » publiée est plus légère.

# 0.24.0
- Réponses de Demander lisibles (demande du 21/12/2026, maquettes DT1 et DT3) :
  - `reponse.essentiel` (la réponse en une phrase), `lignes` (une par chose, la date est écrite par le code), `alertes`, `suite` ; `texte` reste la réponse entière en clair.
  - « Ma semaine » (« qu'est-ce qui m'attend cette semaine ») est calculé sans Claude : aujourd'hui et six jours, une carte par jour (`jours`), routines à part, Sobriété, pluie, gel, imprimante sans papier. « Aujourd'hui », « ce soir » et « demain » ont le même affichage.

# 0.23.1
- Recettes : plusieurs « Une autre » demandées à la suite sont toutes faites, l'une après l'autre (`semaine.attentes`) ; avant, la deuxième était ignorée et l'écran restait sur « Je cherche une autre idée… ».

# 0.23.0
- Modèles 5.6 partout où 5.5 servait (Sonnet et Opus, même prix) ; Haiku reste en 5.5. Un réglage enregistré en 5.5 suit tout seul ; `modeles_5_6` à faux prend les réglages tels quels.
- Plafonds de sortie relevés : la réflexion, toujours active, y compte. Les deux petites tâches Haiku des missions passent de 400 et 600 à 3000.
- Questions : l'historique des propositions, les consignes qui ne parlent que d'elles et les identifiants inutiles ne sont plus envoyés ; le journal dit la taille lue et envoyée, par source.
- API : deux nouveaux essais en cas de surcharge ou de panne (429, 500, 502, 503, 529) ; reprise complète après plusieurs pauses de recherche ; refus et réponse hors format signalés clairement.
- Dépense : lecture en cache à 5 % (Sonnet, Opus), Haiku au-delà de 100 000 jetons au bon prix.

# 0.22.1
- Après le premier essai réel (0,50 €) : 5 recherches au lieu de 8 ; un plat court rangé au week-end revient en semaine s'il y en a trop.

# 0.22.0
- Recettes (demande du 21/12/2026, maquettes DS1, DS3, DS4, DS5) :
  - 8 idées par semaine (6 en semaine, 2 pour le week-end), de vraies recettes du web avec leur lien ; dix sont demandées, le code garde les huit premières qui passent : 2 par site au plus, 2 bâties sur un achat récent au plus.
  - Temps en semaine : minutes occupées (réglage) et 15 de plus en tout ; une idée trop longue passe au week-end. Temps, note et nombre d'avis relus dans la fiche publiée par la page (schema.org), sans Claude.
  - Commande « j… » `exemple <texte>` : une recette de plus dans l'esprit de ses exemples (plat, ingrédient, lien) ; `essaiex <texte>` : la même à blanc, dans le journal.
  - Modèle `claude-sonnet-5-6` par défaut pour les recettes ; réglage `recettes_recherches_web` (8, ou 3 pour une seule recette). `recettes_recherches` n'est plus lu.

# 0.21.1
- Après le premier essai réel : un mot trop large de la liste (« Légumes surgelés ») devient ses vrais mots (« Choux-fleurs », « Épinards »…), deux idées au plus autour des achats récents et deux plats gratinés au plus par semaine ; mention « , achat du JJ/MM » dans la quantité.

# 0.21.0
- Recettes et missions : les vrais achats guident les idées de plats (demande du 21/12/2026) :
  - « habitudes_courses » porte en plus le produit exact, le rythme et le dernier achat (listes `todo.courses_ub`, `todo.courses_prix_biocoop`, et l'élément « Produits habituels » de `todo.skynet_recettes`). « Saumon » en tranches n'est plus pris pour des pavés.
  - « achats_recents » : produits de cuisine achetés depuis 10 jours au plus (commandes du Drive retirées, journal des articles cochés pour Biocoop), sans les achats notés « Fête » ou « Saison » dans le carnet.
  - En code : un ingrédient acheté il y a peu porte « (acheté le JJ/MM) » dans sa quantité ; une date d'achat fausse est retirée du « pourquoi ».
  - Appui « essai » (identifiant « j… ») : une passe à blanc, écrite dans le journal de l'app ; les idées de la semaine ne bougent pas.

# 0.20.0
- Consignes des recettes plus simples et personnelles (demande du 21/12/2026, maquettes DQ1, DQ2, DQ3, DQ5, DQ6) :
  - Réglages lus dans la liste `todo.skynet_recettes`, écrite par l'onglet Recettes, jamais par le cerveau : « Foyer » (boutons), « Goûts <prénom> » (aime / n'aime pas), « Envie » (pour la semaine en cours seulement), « Retenu : … » (appris des refus). Sans « Foyer », `input_text.skynet_consignes_foyer` sert encore. Les missions reçoivent aussi les goûts et les refus.
  - Commandes « j… » : `refaire` (idées refaites selon l'envie, les idées gardées restent ; en cas d'échec, celles d'avant reviennent), `deja <i>` (déjà mangé : revient dans 3 semaines), `remettre <i>` (refus annulé).
  - « À éviter » et les ingrédients refusés sont contrôlés en code après la réponse : une idée qui en contient est écartée.

# 0.19.1
- Courses à la demande : le magasin dit est compris (vu le 21/12 : « Ajoute gressins à la liste de courses dans la partie biocoop » et « Met sac poubelle dans la liste de courses côté drive » finissaient en question). L'article va dans la liste Maison et dans le bon onglet, Drive ou Biocoop, sans appel à Claude ; un article déjà dans la liste change d'onglet ; deux magasins dans une phrase sont acceptés. `reponse.courses.magasins` = {article: « Drive » ou « Biocoop »}.
- Quantité dite (« 2 laits », « deux packs d'eau », « lait x3 ») : l'article garde son nom et le nombre va dans la précision Bring (`quantites`) ; « 500 g de farine » et « 6 œufs » n'en sont pas. Le nom pris est le mot habituel de la liste des besoins (« sac poubelle » → « Sacs poubelle »).
- « Retire … de la liste de courses » (aussi enlève, supprime ; « de Biocoop », « du Drive », Hors Courses, Hors Budget) : `retires` et `absents` ; la maison retire et propose « Annuler ».
- Autre tournure : l'action `courses_ajouter` peut avoir « Drive » ou « Biocoop » pour cible.

# 0.19.0
- « Plus tard », vrai rappel et « pas urgent » sur « Prêt pour toi » (demande du 21/12/2026, maquettes DP4 à DP6) :
  - Commandes « tard <id> [AAAA-MM-JJTHH:MM] » et « rappel <id> <heure> » (identifiant « k… » pour une mission, « j… » pour les idées de dîners) : champ `pause` {quoi, jusqu, le}. « tard » : la mission revient seule à son heure (sans heure : 7 jours après) ; « rappel » : un vrai rappel, posé par le guichet, la porte.
  - « ligne <id> <texte> » : la ligne écrite dans la mission est comprise par un petit appel (Haiku, tâche « mission_ligne ») : attendre sans relance, une date (« après les fêtes »), laisser tomber, ou une retouche (la mission est refaite). La réponse courte est dans `mot`. Sans Claude, les tournures simples suffisent.
  - Une mission mise de côté ne s'efface plus au bout de 14 ou 30 jours, ne compte plus dans l'état du capteur ni dans `prete` (pas de nouvelle notification quand elle revient).

# 0.18.1
- Missions : une retouche qui demande de laisser tomber la mission (« c'était un test, laisse tomber ») la retire au lieu de rendre un dossier « Mission abandonnée » marqué prêt (vu le 20/12 à 20h30). Pas de notification.

# 0.18.0
- Missions, trois ajouts demandés par Kevin le 20/12 (maquettes DO8, DO9, DO10 ; choix au questionnaire de 20h40) :
  - DO8 · La mission lit tes mails quand elle en a besoin (une personne, une entreprise, un projet, une commande, un papier) : un petit appel (Haiku, tâche « mission_mails ») décide et donne 1 ou 2 recherches Gmail ; 8 mails au plus sur 2 ans, pièces jointes PDF ou images lues (4 au plus), en lecture seule, rien n'est marqué lu. La mission publie les mails lus (`mails` : de, objet, date, ce qui en a été retenu, lien Gmail).
  - DO9 · Le dernier geste peut être un mail prêt (`mail` : a, sujet, texte, pièces jointes), dans une proposition ou dans un dossier. Adresses gardées seulement si elles viennent des mails lus ou des contacts habituels ; pièces jointes seulement si elles sont dans un mail lu. L'envoi passe par le guichet `mail_envoyer` (type « nouveau », champs `pieces` « uid|nom » et `mission`) après l'appui de Kevin ; le cerveau vérifie les pièces, les joint et note `mail_envoye` dans la mission.
  - DO10 · Plusieurs rappels : `rappels` (5 au plus, à venir sur 120 jours, triés) remplace `rappel` dans une proposition, et existe aussi pour un dossier. Commande « ajoute <id> <i|d> <n> r<k> » (k rappels posés ; « d » = dossier).
  - Réglages `missions_mails` (vrai) et `mission_mails_max` (8). Le capteur des missions garde sa taille (15 000 octets) : le texte des mails prêts des missions finies part en premier.

# 0.17.2
- Recettes : tutoiement aussi dans les étapes, et le titre d'une idée est le nom du plat seul (premier essai réel du 20/12 : étapes au « vous », « Nouveau : dahl de lentilles corail »).

# 0.17.1
- Recettes : appui « lancer » (guichet `question`, identifiant « j… ») pour préparer les idées de la semaine tout de suite, sans attendre le jeudi (première fois, essai). Rien ne part si une préparation est déjà en cours.

# 0.17.0
- Mode recettes (schéma « comme Jow » du 20/12/2026, maquettes DN1, DN2, DN5, DN7 ; choix de Kevin : 3ᵉ onglet « Recettes » dans Courses, fruits et légumes avec Biocoop) :
  - Chaque semaine, juste après les propositions de courses (jour et heure `jour_courses` / `heure_courses`, le jeudi à 16h30), Skynet prépare 3 à 4 idées de dîners : même moteur que les missions (fil à part, recherche web ouverte, ingrédients rangés Drive / Biocoop, déjà dans la liste repéré), avec les consignes du foyer et ce qu'il a gardé ou refusé les semaines d'avant.
  - Consignes du foyer réglées une fois dans l'onglet Recettes (`input_text.skynet_consignes_foyer`, « clé:valeur|… ») : dîners par semaine, pour qui, viande, temps en semaine, saison, nouveautés, à éviter, équipement. Valeurs de départ tant qu'elles ne sont pas réglées. Elles servent aussi aux missions (données « consignes_du_foyer »).
  - Nouveau capteur `sensor.skynet_cerveau_recettes` (état = idées pas encore décidées ; attributs `semaine`, `consignes`).
  - Appuis de Kevin par le guichet `question`, identifiant « j… », texte « verbe index » : `garder`, `non`, `retirer` (sans appel à Claude) et `une` (une autre idée à la place de celle-là, un appel). Les ingrédients d'une idée gardée partent dans Bring par le guichet `mission_courses`, pas par le cerveau.
  - Ce qui est gardé, refusé, remplacé ou laissé sans suite est retenu 120 jours (`recettes.json`) : pas de reproposition d'une idée refusée, ni d'une idée gardée ces 3 dernières semaines.
  - Réglages `recettes_actif`, `modele_recettes`, `effort_recettes` (ceux des missions par défaut), `recettes_recherches` (2).

# 0.16.0
- Missions (schéma du 20/12/2026, maquettes DO retenues par Kevin : DO3, fruits et légumes avec Biocoop, « Tes missions » depuis Demander) :
  - Dans Demander ou à la voix, une demande de travail (« dimanche on est 12, prévois un plat d'hiver ») est reconnue comme une mission : la réponse dit « Mission reçue » et ses hypothèses, rien d'autre ne part.
  - La mission est préparée à part (un fil de travail à elle) : Demander et les rappels dictés ne l'attendent pas. Recherche sur tout le web, 3 recherches au plus, pages citées ; un lien n'est gardé que si la page a été lue.
  - Forme « choix » : 3 propositions (temps, budget, quand la préparer, pourquoi, ingrédients pour le nombre de personnes rangés Drive / Biocoop, rappel utile, étapes). Forme « dossier » : contexte, étapes, conseils.
  - Contrôles en code : article vide retiré, magasin Biocoop forcé quand l'habitude le dit, article déjà dans la liste repéré, rappel seulement à venir (60 jours au plus), 4 hypothèses au plus, au moins 2 propositions sinon « rien de solide ».
  - Nouveau capteur `sensor.skynet_cerveau_missions` (missions, en cours, dernière prête pour la notification ; 15 000 octets au plus).
  - Les appuis de Kevin (choisir, autres idées, retouche en une phrase, ajouté aux courses, fin) arrivent par le guichet (identifiant « k… » dans le champ des questions), sans appel à Claude. Le cerveau n'ajoute rien lui-même aux courses ni aux rappels : le guichet le fait après l'appui de Kevin.
  - Une mission choisie passe en « terminée » le lendemain de son jour J (3 jours après le choix sans jour) ; une mission prête sans suite au bout de 14 jours.
  - Réglages `missions_actif`, `missions_max_jour` (10), `modele_mission`, `effort_mission` (Sonnet, moyen), `mission_recherches` (3). Dépense comptée à part (tâche « mission »), dans le plafond du jour.
  - Écriture des fichiers et compte de la dépense sûrs quand le fil des missions et la boucle écrivent en même temps.

# 0.15.3
- Briefs du lever et du soir en pause (demande de Kevin, 19/12) : ils ne tournent plus tant que le réglage `briefs_actif` n'est pas coché (absent = en pause). Le brief du lever était coupé deux matins de suite (18 et 19/12, plafond de sortie de 16 000 jetons atteint en effort élevé), les briefs seront repensés.
- Le bilan du dimanche ne dépend plus du brief du soir : briefs en pause, il part à l'heure du brief du soir.
- Au démarrage, une erreur laissée par un brief n'est plus affichée sur le capteur.

# 0.15.2
- Pièces jointes : le nom recollé n'est pris que s'il est lisible et que l'autre ne l'est pas, ou qu'il est coupé de son extension ; un PDF ou une image sans extension la retrouve par son type. Une pièce non rangée est notée dans le journal (en 0.15.1, la pièce d'un mail n'avait pas été rangée).

# 0.15.1
- Recos de la maison : un appareil qui dort entre deux usages (absent puis revenu au moins 3 fois en 10 jours, comme le bouton de l'entrée) n'est dit « ne répond plus » qu'après 48 h, au lieu de 3 h. Fausse alerte du 19/12 à 04h59 sur le bouton de l'entrée.
- Une reco de règle dont la cause a disparu (appareil revenu, pile au-dessus de 20 %, buzzer rallumé, invité fini) quitte l'accueil seule.
- Pièces jointes : nom lu par l'ancien décodeur de Python, qui recolle un nom coupé en plusieurs morceaux avant de le décoder (« attestation de témoin » était lu « teěmoin »), puis normalisé (NFC).

# 0.15.0
- Refonte « il prépare, tu valides » (schéma du 18/12/2026, maquettes DC4, DC5, DC6 et DC9 retenues par Kevin) :
  - Dossier préparé à l'arrivée d'un mail à traiter (arrivé depuis moins de 3 jours) : le mail entier, ses pièces jointes (PDF et images lus par Claude, 3 au plus), les derniers échanges avec la même personne (Gmail, lecture seule), les rappels ouverts et le carnet. Le dossier : titre, contexte, étapes (6 au plus), conseils (3 au plus), « ce qui est prêt » (pièce à ouvrir, réponse prête à envoyer, rappel à créer, lien), sources, date limite. Rien de solide : rien de montré. Un nouveau mail du même expéditeur sur le même sujet met le dossier à jour. Réglages `dossiers_actif`, `dossiers_max_jour` (8), `modele_dossier`, `effort_dossier` (Sonnet, moyen).
  - Contrôles en code : une pièce doit exister dans le mail, un lien doit être écrit dans le mail ou être une page officielle lue par la recherche, un rappel doit être à venir et pas déjà ouvert ; sinon la ligne est retirée.
  - Recherche web sur les sites officiels seulement (service-public.gouv.fr, legifrance.gouv.fr, justice.fr, impots.gouv.fr, ameli.fr, caf.fr, ants.gouv.fr, notaires.fr, economie.gouv.fr), 2 recherches au plus par dossier, page citée (`dossier_recherche`).
  - Copie des pièces jointes rangée dans la maison : Médias › skynet › AAAA-MM (`ranger_pieces`, accès `media:rw`). Rien d'autre n'est écrit hors du capteur.
  - Dossier demandé : identifiant « d… » et numéro Gmail dans le champ des questions (guichet `question`).
  - Recos de la maison : règles en code toutes les 10 minutes, sans appel à Claude (pile d'un capteur sous 20 %, capteur muet depuis plus de 3 h, buzzer d'un détecteur coupé depuis plus de 30 min, mode invité qui finit ce soir) ; tour du soir à 20h30 par Claude (piles comparées avec il y a 30 jours, modes laissés en route, automatismes arrêtés depuis peu), 3 recos au plus (`tour_maison_actif`, `heure_tour_maison`, `modele_tour_maison`, `effort_tour_maison`). Vu, Plus tard et « Ajouter aux courses » passent par le guichet (suivi, courses_demande).
  - Nouveau capteur `sensor.skynet_cerveau_pret` (dossiers des mails encore à traiter, recos, dernier dossier fait).
  - Propositions retirées : plus de passages de fond, d'événements, de portier ni de bandeau « Skynet propose » (`propositions_actif`, faux par défaut ; celles qui restaient sont retirées au démarrage). Les briefs, Demander, les réponses proposées, les envois, les Courses, le rangement et le bilan ne changent pas.
  - Plafond de dépense : réglage `plafond_euros`, 2 € par jour par défaut (l'ancien `plafond_jour` n'est plus lu).
  - Appel à Claude : contenu en blocs (pièces jointes), recherche web (le JSON est lu à la fin du texte, coût de 0,01 $ par recherche compté), reprise après `pause_turn`.

# 0.14.0
- Point des coûts du 18/12 (≈ 3,1 € par jour au lieu de 1 € visé : un passage Sonnet presque chaque heure, une relecture à chaque fois, aucune proposition affichée ; le portier disait oui 9 fois sur 10) :
  - Passage de fond à heures fixes : réglage `fond_heures` (« 7,12,17,21 » par défaut ; vide = toutes les heures comme avant). Les événements (mail à traiter, retour, rappel coché, appareil fini) et les briefs ne changent pas.
  - Portier strict : il ne dit oui que s'il peut nommer un fait précis et nouveau (mail à traiter arrivé avec une date ou une confirmation, livraison pendant une absence, rappel coché avec une suite écrite, échéance de demain sans rappel, rappel mal calé). Dans le doute, non. Il reçoit, comme le cerveau, la ligne « Nouveau depuis le dernier passage » (mails à traiter arrivés depuis le dernier passage réussi).
  - Contrôle en code avant la relecture (gratuit) : une proposition porte le mail sur lequel elle repose (`mail`, uid vérifié). Un même mail ne redonne pas la même proposition pendant 30 jours ; un sujet sans mail ni cible (imprimante, météo…) n'est proposé qu'une fois par semaine par les passages de fond et les événements (les briefs gardent la main) ; un sujet « Ne plus proposer : X » du carnet est écarté s'il ne repose sur aucun mail ; même fait déjà en attente : écarté. La relecture n'est plus appelée quand tout est écarté ici.
  - Attribut `economies` : `ecarte_gratuit`, `relecture_evitee`.
- Brief du lever coupé le 18/12 (« réponse coupée ») : non traité ici, le brief sera revu à part.

# 0.13.0
- Audit du 13/12 :
  - Réponses coupées : le portier et les rappels dictés à la voix demandaient 300 jetons au plus, et Haiku était coupé avant la fin (« réponse coupée (max_tokens) » : 7 passages du portier sur 11 depuis la 0.11.0, 2 rappels dictés perdus les 12 et 13/12). Plafond porté à 2000 ; seul ce qui est écrit est facturé.
  - Demander : `rappel_reporter` est permis dans une réponse (« décale mon rappel pharmacie à demain 8 h ») : cible = uid d'un rappel ouvert, quand = nouvelle heure (contrôlés en code, titre repris du rappel). Les propositions l'avaient depuis la 0.5.0.
  - Rappel dicté avec une répétition (« tous les lundis… ») : `rappel_voix.repetition` recopie les mots de la répétition ; le rappel est créé une fois et le message le dit (« Créé une seule fois : … »). La vraie routine à la voix reste à construire.

# 0.12.0
- Courses à la demande (13/12, « Ajouter épinards à la liste de courses » restait sans suite) :
  - Phrase reconnue mot pour mot (« ajoute / mets / note … à la liste (de courses) », « … aux courses », « … dans Bring », listes Maison, Hors Courses, Hors Budget ; plusieurs articles séparés par une virgule ou « et ») : aucune question à Claude, réponse gratuite publiée avec `reponse.courses` (`liste`, `entite`, `mots` à ajouter, `deja`). Le cerveau n'ajoute rien lui-même : l'automatisation HA « Skynet · courses ajoutées à la demande » ajoute les articles par le guichet (`courses_demande`), prévient avec « Annuler », puis dépose « fait|id » ; le cerveau écrit alors `reponse.fait`. Réglage `courses_direct`. Compté dans `economies` (`courses_direct`).
  - Autre tournure (« il faudrait racheter des épinards ») : Claude reçoit `listes_courses` (ce qui est déjà dans les trois listes) et peut proposer l'action `courses_ajouter` (réponses de Demander seulement, jamais les propositions) : titre = l'article, cible = la liste. Contrôlé en code (article vide, liste illisible, déjà dans la liste : bouton retiré).
- Correction : une question écrite dans « Demander » a un identifiant qui commence par « m » (l'heure en base 36), comme une demande de réponses à un mail. Depuis la 0.9.0 elle partait donc en « réponses à un mail » et restait sans réponse. Une demande de réponses à un mail est maintenant reconnue à son numéro Gmail (des chiffres, « |relance » en option) ; un identifiant « q… » est toujours une question.

# 0.11.1
- Gmail : un expéditeur encore codé (« =?utf-8?Q?…?= ») est décodé avant de retrouver le mail d'origine ; la recherche dans « Tous les messages » passe en UTF-8 (un objet accentué faisait échouer les réponses proposées).

# 0.11.0
- Économies (bilan du 12/12) :
  - Passage de l'heure : une empreinte de ce qui peut changer une proposition (rappels ouverts et ceux dont l'heure vient de passer, rappels cochés, mails à traiter et ce qui en a été fait, carnet, suivi, présence, attente, déjà proposé). Rien de neuf depuis le dernier passage réussi : aucun appel (réglage `fond_empreinte`).
  - Portier (`portier_actif`, `modele_portier`, Haiku) : avant le passage de l'heure et les événements, il dit seulement s'il y a de quoi réfléchir. Non : on s'arrête là. Oui, ou portier en erreur : le cerveau réfléchit comme avant, avec le motif du portier.
  - Événements regroupés sur 5 minutes (`evenements_delai`, avant 2).
  - Questions simples (combien de mails ; rappels d'aujourd'hui, de ce soir, de demain) répondues par la maison, gratuitement (`questions_simples`). Une question non reconnue mot pour mot part au cerveau comme avant.
  - Réglages par défaut : briefs en Sonnet (effort haut), événements et questions en effort bas.
  - Attribut `economies` (14 jours) : passages sautés, non et oui du portier, questions simples.
- Coût : la lecture du cache est comptée à 0,1× le prix d'entrée (0,05× avant).

# 0.10.0
- Réponses proposées (maquettes CP2, CP5, CP5b) : le même appel donne aussi `conseillee` (la réponse la plus probable) et `transfert` (`utile`, `adresse`, `nom`, `raison`, `mot`, `attention`). L'adresse doit venir des destinataires habituels et ne pas être déjà dans le mail (contrôlé en code ; sinon « … a déjà reçu ce mail »). Publiés aussi : `habituels` (4 premiers, `deja` = déjà dans le mail), `autres` (les autres personnes du mail, pour « Répondre à tous »), `a`, `sujet`, `relance`.
- Destinataires habituels : les 200 derniers mails envoyés (dossier Messages envoyés, lecture seule), sans adresses automatiques, relus une fois par jour (`habituels.json`).
- Relances : une réponse envoyée avec `relance` (heure locale) est suivie ; toutes les 30 min, le cerveau cherche dans la conversation Gmail une réponse d'un autre que soi (lecture seule). Attribut `relances` (`id`, `sujet`, `a`, `envoye_le`, `relance_le`, `repondu`, `repondu_le`, `repondu_par`) ; c'est un automatisme HA qui coche le rappel de relance. « m<id>|<uid>|relance » demande 3 relances au lieu de 3 réponses.

# 0.9.1
- Envoi d'un nouveau mail (`type: nouveau`, `a`, `sujet`, `texte`), sans mail d'origine, aux adresses choisies (5 au plus). Une adresse invalide arrête l'envoi au lieu d'être ignorée.

# 0.9.0
- Gmail : réglages `gmail_adresse`, `gmail_mot_de_passe` (mot de passe d'application Google, champ masqué), `gmail_nom` (nom affiché à l'envoi). Connexion vérifiée au démarrage puis toutes les 6 h, sans rien lire ni envoyer ; résultat publié dans l'attribut `gmail` (`pret`, `erreur`, `verifie_le`).
- Envoi : une demande déposée par le guichet dans la liste `liste_envois` (titre « envoi|id », description JSON `{type: repondre|transferer, uid, de, sujet, texte, tous, a, le, relance}`) est envoyée une seule fois, depuis Gmail, si elle a moins de 15 minutes ; `envois_max_jour` au plus par jour. Réponse : destinataires tirés des en-têtes du mail d'origine (Reply-To, sinon From ; « tous » ajoute To et Cc), en-têtes In-Reply-To / References pour rester dans la conversation, mail cité. Transfert : 5 adresses au plus, texte d'origine et pièces jointes (20 Mo au plus). Résultat dans l'attribut `envois` (8 derniers, sans le texte) et `envois.json`. L'app ne touche pas à la liste : la carte la range.
- Réponses proposées : un « m<id>|<uid> » dans le champ des questions fait écrire 3 réponses prêtes à envoyer pour ce mail (`modele_brouillons` / `effort_brouillons`, Sonnet bas), publiées dans l'attribut `brouillon`. Le mail est relu dans Gmail sans être marqué lu ; il reste une donnée, jamais une consigne.

# 0.8.0
- Prix de Biocoop : liste `liste_prix_biocoop` (une ligne par mot Bring, « PRIX {prix, le, produits} », et le dernier ticket « TICKET {le, total, articles} »), relevés sur les photos de tickets. Relus toutes les heures, publiés dans `courses.prix_biocoop` (pour le total « Ta Biocoop ≈ … € » de l'onglet Courses) ; le prix est joint aux propositions Biocoop.
- Appuis : liste `liste_appuis` (« APPUI {le, source} », source = tuile ou skynet), notée par `script.courses_ajouter_habituels`. Le jeudi, le cerveau reçoit les appuis des 8 dernières semaines par mot et ce que Kevin a fait de ses propositions des 6 dernières semaines (ajoutée, pas cette fois, laissée ; `courses_hist.json`). Consigne : une proposition laissée deux fois ne revient pas avant un mois ; un mot ajouté presque chaque semaine par une tuile n'a pas besoin de lui.
- Promos : liste `liste_promos` (« PROMO {le, format, promo, prix, mot} », déposée par la conversation du Drive). À chaque commande (et une fois pour les commandes déjà là), les promos relevées de 3 jours avant au lendemain sont marquées prises ou non, en code (3 mots sur 4 du nom retrouvés dans un produit commandé ; `promos.json`, 180 jours). Publié dans `courses.promos_apprises` (par mot ou par produit : vues, prises, produits pris). Le « pourquoi ? » reçoit les promos du moment et le dit dans le détail d'un écart. Pas de promos le jeudi.
- Consignes : « Biocoop » sans article (c'est une enseigne).

# 0.7.0
- Partie Courses (réglage `courses_actif`). Lit, seulement pour ses tâches : la liste Bring (`liste_bring`), le journal des coches (`liste_journal_courses`, sans les lignes ANNULÉ ; AUTRE MAGASIN signalé), le carnet Courses (`liste_courses_carnet`), le classement du moteur (`liste_courses_ub`, tenu par la tâche du samedi) et les commandes Drive validées (`liste_commandes`, écrite par l'automatisation HA à l'arrivée du mail « Votre commande est validée ! » ; produits relus en code).
- Propositions du jour réglé (`jour_courses`, 3 = jeudi ; `heure_courses`, 16:30) : 4 au plus par magasin (Drive, Biocoop), avec la raison. Contrôles en code : pas déjà dans Bring, pas écarté par lui (« pas cette fois ») ces 14 jours, pas deux fois, magasin d'une UB connue respecté ; prix du moteur joint pour le Drive. Modèle `modele_courses` / `effort_courses` (Sonnet, moyen).
- « Pourquoi ? » après une commande Drive validée (30 min après le mail, pour laisser cocher Bring) : les écarts entre la commande et la liste préparée (journal de 36 h avant à 3 h après, plus Bring ouvert) et les « Recommandé » du moteur, 6 au plus, chaque produit retrouvé dans la commande en code. Modèle `modele_pourquoi` / `effort_pourquoi` (Sonnet, bas). Les propositions Drive de la semaine se taisent dès la commande. Réponse notée par le guichet (suivi « pourquoi ») : la question disparaît ; sans réponse, elle s'efface au bout de 4 jours. Les commandes déjà là au premier démarrage ne posent aucune question.
- Attribut `courses` du capteur (`propositions`, `pourquoi`, `dernier_pourquoi`, `ecartes`, `erreur`, `prochain`) ; deux lignes dans `taches_prevues`. Dépense comptée à part (tâches « courses » et « courses_pourquoi »), dans le même plafond du jour.

# 0.6.0
- Champ `a_la_maison` dans chaque proposition : vrai quand la chose se fait sur place. L'affichage range ces points en « À ton retour » quand la personne suivie n'est pas à la maison, et le bouton conseillé suit.
- Attribut `personne` du capteur (l'entité de la personne suivie), pour l'affichage.
- « Plus tard » : un suivi `plus_tard` (quand = heure locale ou `retour`) retire la proposition de l'écran et la met en attente ; elle revient à l'heure choisie, ou quand la personne rentre à la maison (après l'appui), sans être réécrite ni relue, ni bloquée par l'anti-répétition. Un rappel conseillé dont l'heure est passée entre-temps est recalé au prochain 19:00 (sinon le lendemain 08:00). Une attente « au retour » de plus de 3 jours est abandonnée.

# 0.5.0
- Deux nouvelles actions pour les propositions (pas pour les réponses de « Demander ») : `rappel_reporter` (recaler un rappel ouvert : cible = son uid, quand = la nouvelle heure) et `question_oui_non` (une question quand un fait manque pour faire un lien : titre = la question, action.titre = ce que fait le oui, cible = rappel à cocher si oui).
- Contrôles en code : rappel à recaler existant, nouvelle heure dans les 90 jours et différente de l'actuelle (l'heure d'avant est ajoutée pour l'affichage, `action.avant`) ; une question par jour au plus, jamais en complément, jamais déjà répondue (lignes « Réponse : » du carnet) ; le titre d'un rappel à cocher ou à recaler est toujours celui de la liste.
- Champ `coche_vu` : une coche « Vu » à côté du réveil quand l'info suffit peut-être (colis livré pendant une absence).
- Consignes : genre B (recaler au lieu d'ouvrir les rappels), D (coche Vu), F (question oui / non au lieu d'un écarté), H (recaler sur un créneau libre, 19:00 par défaut), suivi « Vu » traité comme « Masqué », réponses du carnet utilisées comme des faits.

# 0.4.0
- Consignes réécrites d'après une semaine d'usage : le cerveau doit croiser deux infos qu'il a déjà et en tirer une recommandation. Genres attendus : cocher un rappel sur preuve écrite (le titre dit quels rappels), caler un rappel sur l'heure réelle, échéance lue dans un mail sans rappel, chose arrivée pendant une absence, appareil pas prêt pour une tâche, suite logique d'un rappel coché, rappel reporté plusieurs fois (proposer un créneau, jamais le retirer), alerte de compte que rien n'explique (jamais rassurer), météo qui touche un départ du lendemain. Une question à poser (fait manquant) est notée dans les écartés (« Question possible : »).
- Masquer une proposition = « j'ai vu » : plus aucune leçon tirée d'un masquage (consignes et rangement de nuit). Seul « Pas besoin » veut dire non.
- Relecture : elle arrête ce qui est faux, pas ce qui est utile. Verdict garder / plus tard (avec l'heure) / refuser ; un fait faux ou déjà dit est toujours refusé.
- Mise en attente : une proposition juste mais en avance (champ `a_partir_de`, ou verdict « plus tard ») est gardée dans `attente.json` et ressort à son heure, recontrôlée en code, sans être réécrite ni relue chaque heure. Publiée dans l'attribut `en_attente`.
- Anti-répétition par fait (action + rappel ou mail visé) au lieu du sujet : un nouveau mail rouvre un sujet ; « déjà en attente » bloqué en code.
- Heures locales partout (le « depuis » des entités et des personnes était en UTC). Présence : sorties et retours du jour, premier départ des jours récents.
- Fiche des mails : `rappel_le` devient `rappel_conseille_le` (ce n'est pas un rappel), `fait` devient `ce_qu_il_en_a_fait`, `lie` transmis. Mails traités sur 14 jours sans les pubs ; fiches utiles gardées 60 jours (`preuves.json`, attribut de données `mails_plus_anciens`).
- Rappels : nombre de reports suivi par rappel (hors routines, `reports.json`), heure de coche des rappels cochés.
- Événement « rappel coché » (hors routines) dans le guetteur.
- Brief du lever : phrase du jour (`aujourdhui` : retrait, rendez-vous), ajoutée à l'en-tête, jours contrôlés.
- Version de Home Assistant fournie au cerveau.
- Capteur allégé (brief d'un autre jour, vieille réponse, paragraphe en double, écartés) pour que HA garde son historique ; trace complète des écartés dans `/data/ecartes/AAAA-MM-JJ.json` (14 jours).

# 0.3.2
- Briefs : « Plus tard dans la semaine » est aussi rendu jour par jour (`semaine_jours` : date, jour et numéro calculés par le code, lignes avec heure, météo à surveiller en étiquettes), pour l'affichage en cartes (maquette CE3). Le paragraphe `semaine` reste publié.

# 0.3.1
- Rappel dicté : un moment déjà passé aujourd'hui (« ce soir » dit à 22 h) donne un rappel dans 15 min, au quart d'heure suivant, au lieu de ne rien créer.

# 0.3.0
- Rappels dictés à la voix : une demande dont l'identifiant commence par « r » (déposée par le guichet, action `rappel_voix`) est lue par Haiku (sans les mails ni la maison) et publiée dans l'attribut `rappel_voix` du capteur (`ok`, `titre`, `quand`, `message`). Le cerveau ne crée rien : c'est l'automatisation « Skynet · rappel dicté à la voix » qui crée le rappel et envoie la notification avec « Annuler ». Identifiant en « t » = essai (publié, jamais créé). Dépense comptée à part (tâche « rappels_voix »). Réglages : `rappels_voix_actif`, `modele_rappels_voix`.
- La boucle tourne toutes les secondes (au lieu de 5) : une question ou un rappel est vu tout de suite.
- L'effort n'est plus envoyé quand il est vide.

# 0.2.1
- Voix (raccourci Skynet de l'iPhone) : chaque réponse a un `texte_court` (2 ou 3 phrases à dire) ; la réponse publiée porte `dire` (ce que le raccourci lit ; « Je t'ai mis un bouton dans Demander. » ajouté pour une action sur un mail ou un rappel à cocher) et `confirmer` (« Je crée le rappel « X », demain à 9 h ? » pour un rappel proposé, vide sinon), et `voix` (question posée par le raccourci, id commençant par « v »).
- « fait|id » dans le champ des questions (écrit par le script du raccourci après un rappel créé à la voix) : la réponse est marquée `fait` (« Rappel créé à la voix. »), pour que Demander n'offre plus le bouton.

# 0.2.0
- Tes questions : le cerveau lit la question écrite par le guichet dans un champ texte (« id|question », toutes les 5 s), répond avec Sonnet (effort moyen) à partir des mêmes données que les autres tâches, et publie la réponse dans le capteur (attributs `question` en cours et `reponse`). Une question posée moins de 10 min après la précédente en tient compte. Une seule action possible, contrôlée en code (sinon retirée) ; jours vérifiés. Dépense comptée à part (tâche « questions »). Réglages : `questions_actif`, `modele_questions`, `effort_questions`, `champ_question`.
- La boucle tourne toutes les 5 s (au lieu de 30) pour répondre vite ; les autres tâches gardent leur rythme.

# 0.1.8
- Briefs : quand le contrôle ou la relecture écarte des propositions, la phrase d'en-tête est réécrite par le code (« Rien à régler ce soir. », « Une chose à régler ce soir. »…) au lieu de garder le nombre annoncé par Opus.

# 0.1.7
- Bilan : l'historique de la maison est demandé avec sa date de fin (sinon HA ne rend qu'une journée).

# 0.1.6
- Rangement de nuit (03:00, Sonnet, effort bas) : signale les lignes du carnet périmées ou en double (il ne retire rien) et résume ce qu'il a appris des appuis ; ce résumé est passé aux autres tâches.
- Bilan de la semaine (dimanche, après le brief du soir, Opus, effort élevé) : ce qui reste en plan, la semaine qui vient, la maison sur 7 jours (historique en lecture seule), ce qu'il a appris ; la dépense de la semaine est calculée par l'app.

# 0.1.5
- Dossiers en cours : écrits et mis à jour par le brief (Opus), sans les dossiers clos dans le carnet.
- Suivi : lit la liste « suivi » (appuyé, « Pas besoin », masqué, gardé) et compte les propositions restées 24 h sans réponse ; le cerveau en tient compte.
- Publie pour le carnet : dossiers, suivi, tâches prévues avec modèle et effort, crédit.

# 0.1.4
- Événements : un mail à traiter qui arrive, un retour à la maison (après 30 min dehors) ou un appareil qui a fini déclenchent un coup d'œil du cerveau (Sonnet, effort moyen), 2 min après, au plus un toutes les 10 min et 12 par jour, jamais la nuit.
- Le « sujet » d'une proposition devient une étiquette courte en français (affichée au-dessus de la proposition).

# 0.1.3
- Mails : la fiche du tri est lue dans la description (et non l'objet) ; ajout des mails traités des 7 derniers jours.

