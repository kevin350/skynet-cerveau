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

