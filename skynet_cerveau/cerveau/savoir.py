"""0.36.0 — ce que la maison sait, répondu sans Claude.

Le cerveau ne connaît ici ni entité, ni prénom, ni pièce : il lit une table rendue par un script de Home Assistant (option
`script_savoir`) : rôles → entités, lieux, volets, robots… Ce fichier ne contient que la façon de comprendre et de répondre.

Règle d'or : la maison ne répond que si TOUS les mots de la phrase sont expliqués (sujet, sorte de question, moment, lieu, petits
mots). Un seul mot inconnu, et la question suit le chemin d'avant (phrases de la maison, puis Claude), avec les faits de la maison en plus.
Tout est en lecture seule.
"""

import datetime as dt
import json
import re
import time
import unicodedata

import seul

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
VIDE = ("unknown", "unavailable", "none", "", None)
LONG = re.compile(r"d\d+")  # un moment « d30 » : les 30 derniers jours
LONG_OK = {"electricite", "tele", "chauffage", "sapin", "four", "voiture", "robots"}
HISTO_JOURS = 9  # la maison garde 10 jours d'historique ; au-delà, la mémoire des jours (jours.json)


# ---------------------------------------------------------------- écrire en français court
def plat(t):
    t = unicodedata.normalize("NFD", str(t or "").lower().replace("œ", "oe"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn").replace("%", " pourcent ")
    return re.sub(r"\bsk[yi] ?os\b", "skynet", re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip())  # 0.78.0 : son nouveau nom, comme l'ancien


def nb(x, d=1):
    s = f"{x:.{d}f}".rstrip("0").rstrip(".") if d else f"{x:.0f}"
    e, _, v = s.partition(".")
    e = re.sub(r"(?<=\d)(?=(?:\d{3})+$)", "\u202f", e)
    return e + ("," + v if v else "")


def duree(s):
    m = int(round(s / 60))
    if m < 1:
        return "moins d'une minute"
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def liste(l, et="et"):
    l = [x for x in l if x]
    return l[0] if len(l) == 1 else (", ".join(l[:-1]) + f" {et} " + l[-1]) if l else ""


def maj(t):
    return t[:1].upper() + t[1:]


def pl(k, mot, fin="s"):
    return f"{k} {mot}{fin if k > 1 else ''}"


# ---------------------------------------------------------------- comprendre
# Les marques : ce que la phrase demande. L'ordre compte (« depuis combien de temps » avant « combien de temps »).
MARQUES = [(m, re.compile(r"\b(?:" + r + r")\b")) for m, r in (
    ("depuis", r"depuis (?:combien de temps|quand|quelle heure)|(?:ca|cela) fait combien de temps(?: que)?"),
    ("reste", r"(?:il )?(?:lui |en )?reste (?:t il )?(?:encore )?combien(?: de temps| de minutes)?|combien de (?:temps|minutes) (?:il )?(?:lui )?reste(?: t il)?(?: encore)?|(?:le )?temps restant"),
    ("quand", r"dans combien de (?:temps|minutes|jours)|(?:a |vers |pour |c est |jusqu a )?quelle heure|quand (?:est ce qu[e ]?|c est)|(?:c est |jusqu a |jusque )?quand"),
    ("duree", r"(?:pendant )?combien (?:de temps|d heures?|de minutes?)|quelle duree|la duree|(?:le |mon )?temps (?:total|passe)|nombre d heures?|en temps"),
    ("dernier", r"(?:la |les )?(?:derniere?s? fois|derniers? passages?)|en dernier"),
    ("moyenne", r"(?:en |la )?moyenne|par jour"),
    ("total", r"(?:au |le |un |en |mon )?total(?:e)?(?: general)?|en tout|(?:le )?cumul(?:ee?)?|(?:la )?somme"),
    ("max", r"(?:la |le |les )?plus (?:chaude?|haute?|eleve?e?)s?|maxi(?:mum|male?)?|max"),
    ("min", r"(?:la |le |les )?plus (?:froide?|fraiche?|frais|basse?)s?|mini(?:mum|male?)?"),
    ("ou", r"ou (?:en )?(?:est|sont|se trouvent?)(?: elle| il)?|(?:dans |c est )?quelle piece"),
    ("combien", r"(?:a |c est |de )?combien|quel(?:le)?s? (?:est |sont |a )?(?:le |la |les |mon |ma )?(?:pourcentage|niveau|valeur|quantite|nombre)s?|(?:le |la )?(?:pourcentage|niveau)"),
    ("tout", r"(?:toutes?|tous) (?:les|mes|nos)|chaque|partout|l ensemble"),
    ("probleme", r"qu est ce qu (?:il|elle|ils|elles) (?:a|ont)|(?:un |des |quel |le )?(?:problemes?|soucis?|pannes?|erreurs?|bugs?)|(?:est |il est |sont )?(?:bloques?|coinces?|en panne|en erreur)"),
)]
MOMENTS = [(m, re.compile(r"\b(?:" + r + r")\b")) for m, r in (
    ("avanthier", r"avant hier"),
    ("semder", r"(?:(?:de |sur |pendant )?la )?semaine (?:derniere|passee|d avant|precedente)"),
    ("moisder", r"(?:(?:le |du |au |sur le |de )+)?mois (?:dernier|passe|d avant|precedent)"),
    ("anneeder", r"(?:(?:l |de l )?annee (?:derniere|passee|d avant)|(?:l |de l )?an (?:dernier|passe))"),
    ("nuit", r"(?:cette|la|de la|pendant la) nuit(?: derniere| passee)?"),
    ("hier", r"(?:la journee |de la journee )?(?:d |de )?hier(?: soir| matin| apres midi)?|la veille"),
    ("apresdemain", r"apres demain"),
    ("demain", r"(?:de |pour )?demain(?: matin| soir| apres midi)?"),
    ("matin", r"(?:de )?ce matin"),
    ("soir", r"(?:de |pour )?ce soir"),
    ("weekend", r"(?:ce |le )?week end"),
    ("semaine", r"(?:cette|la|de la|sur la|pour la|en une|depuis une|dans la) semaine(?: derniere| passee)?|(?:les |ces |des |sur |en |depuis |les )*(?:7|sept) (?:derniers |prochains )?jours|(?:les |ces )(?:prochains|derniers) jours"),
    ("mois", r"(?:ce|du|le|de ce|sur le|dans le) mois(?: ci| en cours)?"),
    ("annee", r"(?:cette|de l|l|depuis le debut de l) annee"),
    ("auj", r"(?:d |pour |de )?aujourd ?hui|(?:de |dans |pour |sur )*(?:la |toute la |cette |l ensemble de la )?journee(?: d aujourd ?hui| en cours)?|(?:du|ce) jour|depuis ce matin|depuis minuit"),
)] + [(f"j{i}", re.compile(r"\b(?:de |le |ce )?" + j + r"(?: dernier| passe| prochain)?\b")) for i, j in enumerate(JOURS)] + [
    (f"mm{i + 1}", re.compile(r"(?<!\d )\b(?:en |au mois de |au mois d |du mois de |du mois d |le mois de |mois de |de |d |pour )?" + plat_ + r"(?: dernier| passe)?\b(?! prochain)")) for i, plat_ in enumerate(
        ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"))]

PETITS = set("""je j tu t il elle on nous vous ils elles moi toi lui me m te se s y en ne n pas the le la les l un une des de du d a au aux dans sur pour par
avec chez ce cet cette ces c ca cela celui celle ceux qu que qui quoi quel quelle quels quelles est es et ou donc car mais oui non ok bon bien alors voila stp
svp merci plait hein euh ah oh eh dis dit dire donne donner redonne montre montrer affiche afficher sais savoir connais veux voudrais voulais aimerais peux
pourrais as ai avons ont avait etait ete etre sont suis sera soit fait faire fais encore toujours deja actuellement maintenant moment instant tout toute
exactement precisement environ juste petit petite chercher cherche recherche va vas aller regarde regarder verifie verifier controle controler vois voir lis
lire skynet assistant home ha maison chez nous reel vrai voila super parfait cool top sinon coup tiens ci la mon ma mes ton ta tes notre nos nom t il
virgule comme cote avoir mis mise y niveau info infos information informations question savoir etat situation resume point bilan quoi neuf rapidement vite combien si possible
tu sais moi besoin direct ici bas dure dures durer duree dure t derniers dernieres dernier derniere fois""".split())

def _paques(a):
    """Le dimanche de Pâques de l'année a (calendrier grégorien)."""
    b, c, d = a % 19, a // 100, a % 100
    e = (19 * b + c - c // 4 - (c - (c + 8) // 25 + 1) // 3 + 15) % 30
    f = (32 + 2 * (c % 4) + 2 * (d // 4) - e - d % 4) % 7
    g = e + f - 7 * ((b + 11 * e + 22 * f) // 451) + 114
    return dt.date(a, g // 31, g % 31 + 1)


def _fetes(a):
    """Les dates qu'on demande dans l'année a."""
    p = _paques(a)
    dimanche = lambda m, k: (lambda d: d + dt.timedelta(days=(6 - d.weekday()) % 7 + 7 * (k - 1)))(dt.date(a, m, 1))
    dernier = lambda m: (lambda d: d - dt.timedelta(days=(d.weekday() + 1) % 7))(dt.date(a, m, 31))
    j = dt.timedelta
    meres = dernier(5) if dernier(5) != p + j(days=49) else dimanche(6, 1)
    return {"noel": dt.date(a, 12, 25), "reveillon": dt.date(a, 12, 24), "nouvel an": dt.date(a, 1, 1), "jour de l an": dt.date(a, 1, 1), "saint valentin": dt.date(a, 2, 14), "paques": p, "lundi de paques": p + j(days=1), "ascension": p + j(days=39),
            "pentecote": p + j(days=49), "fete des meres": meres, "fete des peres": dimanche(6, 3), "fete du travail": dt.date(a, 5, 1), "14 juillet": dt.date(a, 7, 14), "fete nationale": dt.date(a, 7, 14), "15 aout": dt.date(a, 8, 15), "toussaint": dt.date(a, 11, 1),
            "halloween": dt.date(a, 10, 31), "11 novembre": dt.date(a, 11, 11), "chandeleur": dt.date(a, 2, 2), "heure d ete": dernier(3), "heure d hiver": dernier(10)}


MOIS_ = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
_FETE = re.compile(r"^(?:(?:c est|ca tombe|on fete|tombe|dans) )?(?:quand|quel jour|combien de (?:jours|temps)|dans combien de (?:jours|temps))(?: est| avant| c est| ca tombe| tombe| jusqu a)* (?:le |la |les |l )?(" + "|".join(sorted((re.escape(k) for k in _fetes(2026)), key=len, reverse=True)) + r")(?: (?:cette annee|prochaine?|\d{4}))?$|^(?:le |la |l )?(" + "|".join(sorted((re.escape(k) for k in _fetes(2026)), key=len, reverse=True)) + r") (?:c est|tombe|ca tombe|est) (?:quand|quel jour|dans combien de (?:jours|temps))$")


def petite(texte, n):
    """Les petites questions qui n'ont besoin de rien : l'heure, la date, une fête, « tu m'entends ? » → (essentiel, détail) ou None."""
    t = re.sub(r"^(?:(?:dis|dis moi|hey|he|ok|eh|et|skynet) )+", "", plat(texte))
    if re.fullmatch(r"(?:(?:il est )?quelle heure(?: est il| il est)?|il est quelle heure|(?:c est )?quoi l heure|(?:donne moi )?l heure(?: qu il est)?)(?: (?:la|maintenant|stp|s il te plait))?", t):
        return f"Il est {n:%H:%M}", ""
    if re.fullmatch(r"(?:on est|nous sommes|c est|aujourd hui on est)? ?(?:le combien|quel jour|quelle date)(?: (?:on est|sommes nous|est on|aujourd hui|du mois|est ce))*|(?:quelle est )?la date(?: d aujourd hui| du jour)?|(?:c est )?quoi la date", t):
        return f"{maj(JOURS[n.weekday()])} {n.day if n.day > 1 else '1er'} {MOIS_[n.month - 1]}", f"Semaine {n.isocalendar()[1]}"
    m = _FETE.match(t)
    if m:
        k = m[1] or m[2]
        d = next(x for x in (_fetes(n.year)[k], _fetes(n.year + 1)[k]) if x >= n.date())
        j = (d - n.date()).days
        return ("C'est aujourd'hui" if not j else f"{maj(JOURS[d.weekday()])} {d.day if d.day > 1 else '1er'} {MOIS_[d.month - 1]}" + (f" {d.year}" if d.year != n.year else "")), ("" if not j else "Demain" if j == 1 else f"Dans {j} jours")
    if re.fullmatch(r"(?:tu m entends|tu es la|t es la|tu m ecoutes|allo|y a quelqu un|tu marches|tu fonctionnes)", t):
        return "Oui, je t'écoute", ""
    if re.fullmatch(r"(?:salut|coucou|bonjour|hello|bonsoir|yo|hey)", t):
        return ("Bonsoir" if n.hour >= 18 or n.hour < 4 else "Bonjour") + ", je t'écoute", ""
    if re.fullmatch(r"(?:(?:comment )?ca va(?: bien)?|(?:comment )?tu vas(?: bien)?|comment vas tu|la forme)", t):
        return "Tout tourne, merci", ""
    if re.fullmatch(r"(?:t es qui|tu es qui|qui es tu|qui t es|tu es quoi|c est quoi skynet)", t):
        return "SkyOS, l'assistant de ta maison", "Je réponds d'abord avec ce que la maison sait, Claude seulement quand il faut"
    return None


# sujet → (mots qui le désignent, vocabulaire qui va avec). Les confusions de la dictée sont dans le vocabulaire (« attendez » pour « a tourné »).
SUJETS = {
    "capacites": (r"(?:tu|skynet) (?:sais|peux|es capable de) (?:faire|repondre|comprendre|commander)|que (?:sais|peux) tu(?: faire)?|qu est ce que (?:tu (?:sais|peux)|je peux te demander|je peux (?:te )?dire|je peux faire)|je peux te demander|(?:les |tes |mes |quelles )*(?:commandes|capacites|possibilites)(?: possibles| disponibles| manuelles)?|a quoi tu sers|aide(?: moi)?",
                  "faire demander repondre disponibles possibles avec exemples exemple liste capable phrases phrase commandes commande manuelles"),
    "tele": (r"teles?|televisions?|televiseurs?|tv|netflix|android tv",
             "allumee allume eteinte eteint marche marchee tourne tournee tourner regardee regarde fonctionne fonctionnee reste restee attendez attendu attendue attend atourne route salon"),
    "sapin": (r"(?:lumieres? (?:du |de )?)?sapins?(?: de noel)?|guirlandes?", "allume allumee allumees eteint eteinte eteintes marche reste noel tourne"),
    "chauffage": (r"chauffages?|clim(?:atisation|atiseur)?|pac|pompe a chaleur|radiateurs?|chauffe(?! eau)",
                  "allume allumee eteint eteinte coupe coupee marche tourne tournee tourner fonctionne regle reglee temperature degres automatique auto manuel route chauffer reste attendez heures"),
    "humidite": (r"humidites?|humides?|hygrometrie", "taux air temperature"),
    "temperature": (r"temperatures?|thermometres?|degres?|(?:il |on )?fait (?:t il )?(?:trop |tres |super |assez |un peu |bien |vraiment )?(?:chaud|froid|frais|bon)|(?:il |y )fait(?: t il)?(?= @combien)|(?:j ai|on a) (?:trop |tres |super |un peu )?(?:chaud|froid)|(?:chaud|froid|frais)",
                    "pieces piece chambres maison interieure exterieure interieur trop tres un peu fait chaud froid"),
    "soleil": (r"(?:le )?(?:coucher|lever)(?: du| de)?(?: soleil)?|(?:le )?soleil (?:se )?(?:couche|leve)|(?:la )?nuit tombe|(?:il )?fait (?:nuit|jour)|(?:le )?jour se leve", "soleil prochain"),
    "vigilance": (r"vigilances?|alertes? meteo", "meteo jaune orange rouge en cours departement"),
    "meteo": (r"meteos?|previsions?|quel temps|temps (?:qu )?(?:il )?(?:fait|fera)|pluies?|pleut|pleuvoir|pleuvra|averses?|neiges?|neiger|neigera|gelees?|gelera|geler|gele|gel|verglas|vent|orages?|parapluie|brouillard|soleil",
              "prends prend prendre sortir fait fera faire prevu prevue prevoit prevus annonce annoncee risque va aura prendre faut gros beaucoup dehors week temps il bientot prochaine heures heure"),
    "edf": (r"(?:jours? )?(?:edf|zen flex|sobriete|tempo)|jours? (?:eco|rouges?|bleus?|chers?|bonus)|(?:la |quelle )?couleur(?: du jour| edf)?|heures? (?:creuses?|pleines?)|(?:prix|tarif)s?(?: du| de l| de)?(?: kwh| electricite| courant)?",
            "jour jours reste restants restant couleur creuses pleines kwh electricite type sobriete eco cher chere"),
    "electricite": (r"electricite|electriques?|consos?|consommations?|consomm(?:e|es|er|ee?s?)|kwh|kilowatts?(?: heures?)?|watts?|linky|courant|(?:facture|note)(?: d)?(?: electricite| edf| du mois)?|depense(?:e?s?)? (?:en |d )?electricite",
                    "couter va facture mois maison tire tirer puissance compteur prevue estimee estime cout coute euros actuelle paye payer fin cher"),
    "voiture": (r"km|kilometres?|(?:re)?charges|voitures?|bmw|vehicule|bagnole|(?:la |ma )?(?:recharge|charge)(?: de)?(?: la)?(?: voiture| bmw)?|autonomie|kilometrages?|pneus?",
                "chargee charge charger chargera chargement batterie pourcent pourcentage finie fini finit termine terminee branchee branche debranchee cable autonomie kilometres km compteur pression pneus verrouillee verrouille fermee ferme ouverte cle garage bientot complete pleine rechargee recharge combien roule parcouru rester attendez borne prise route coute couter cout prix payer paye euros derniere cette"),
    "robots": (r"robots?|aspirateurs?|aspis?|(?:l |le )?menage|nettoyages?",
               "tourne tournent tournee tourner nettoie nettoye nettoyer passe passes passage passages fini finit finissent termine terminera fin avance route pause base station travaille marche filtre filtres brosse brosses usure entretien sac eau plein pleine vide vider rempli serpilliere serpillieres batterie nettoyee aspire aspiree lavee lave faite fait marchent bosse attendez pourcent pourcentage changer nettoyage"),
    "volets": (r"volets?|stores?|persiennes?", "ouvert ouverts ouverte ferme fermes fermee baisse baisses leve leves position moitie automatiques auto se ferment ouvrent ouvre combien monte descendu descendus"),
    "four": (r"(?:le )?four", "tourne tournee fois allume eteint chaud prechauffe chauffe marche temperature degres fini finit termine cuisson route reste"),
    "linge": (r"lave linge|machine a laver|(?:la |une |des |ma |nos )?(?:lessives?|machines?)|(?:le )?linge",
              "reste manque assez adoucissant produit lessive il fini finie finit termine terminee tourne lave cycle cycles programme tambour nettoyage nettoyer marche essorage faites fait vider combien route laver"),
    "lave_vaisselle": (r"lave vaisselle", "tourne fini finie termine marche route lance vaisselle"),
    "plaques": (r"plaques?(?: de cuisson| de la cuisine)?|table de cuisson|taques?", "allumees allumee allume eteintes eteinte eteint laisse laissees oubliees cuisson"),
    "seche_serviettes": (r"seche serviettes?", "allume eteint chauffe marche tourne"),
    "chauffe_eau": (r"chauffe eau|ballon(?: d eau chaude)?|cumulus|eau chaude", "tourne marche chauffe allume eteint consomme consommation route heures creuses fini assez reste kwh watts"),
    "passages": (r"(?:qui|quelqu un|personne|du monde|(?:un |le |mon )?(?:livreur|facteur|factrice)) (?:est |a |n est |etait )?(?:deja |bien |pas )?(?:passee?s?|venue?s?|sonne)|(?:y a t il|il y a|y a) (?:eu )?(?:quelqu un|du monde|du passage|un livreur|des passages)(?: devant)?|passages?(?: aux cameras| devant la maison)|cameras? (?:ont |a )?(?:vu|filme|detecte|repere)s?(?: quoi)?|(?:ont |a )?(?:vu|filme|detecte)s? (?:quoi )?(?:les |la |aux |sur les )?cameras?",
                 "cameras camera porte maison devant passe venu quoi quelque chose personne entree"),
    "fermeture": (r"maison (?:est )?(?:bien |toute )?(?:fermee?|verrouillee)|tout (?:est )?(?:bien )?(?:ferme|verrouille)", "bien fermee ferme verrouillee maison tout"),
    "reveil": (r"(?:mon |le |un )?reveil(?:le)?(?: matin)?|alarme (?:du|de demain|pour demain|demain) ?matin|(?:je me )?reveille", "mis regle active actif sonne sonner programme prevu heure coupe pour jours allume est"),
    "minuteur": (r"minuteurs?|timers?|compte a rebours|chrono", "reste tourne cours lance fini"),
    "musique": (r"musiques?|chansons?|morceaux?|titres?|(?:qu est ce qui|qui) (?:passe|joue|chante)|son|volume|sonos|enceintes?|playlists?",
                "passe joue jouent ecoute cours actuelle chante artiste volume fort tourne marche appelle album salon bureau"),
    "cameras": (r"cameras?|alarme(?! (?:du|de|pour|demain)\b)|(?:alertes?|notifs?|notifications?|detections?) (?:des |de |aux )?cameras?|surveillance|reolink", "disque stockage plein pleine enregistre silence mise mis armee enclenchee alertes actives active actif coupees coupe coupees notifications detections detection marchent enregistrent mode scene jusqu vu repere rien signaler"),
    "detecteurs": (r"detecteurs?(?: de)?(?: fumee| co| monoxyde| gaz)?|monoxyde(?: de carbone)?|fumees?|co2?", "ok vont marchent fonctionnent bien piles pile fumee co etat"),
    "colis": (r"colis|livraisons?|paquets?|commandes? amazon|amazon", "attends quoi comme arrive arrivent arriver prevu prevus prevue livre livres attend attente route recevoir recuperer retirer prochain prochaine cours combien livraison"),
    "drive": (r"(?:le |mon |la )?(?:recup(?:eration)? (?:du )?)?drive|retrait(?: du drive)?|creneau(?: du drive)?", "recuperer recupere recuperes recup chercher creneau heure prevu commande prochain retrait courses"),
    "courses": (r"(?:la |ma |notre )?liste(?: de| des)?(?: courses| commissions)?|courses|commissions|bring|biocoop", "liste reste article articles y a dedans drive biocoop acheter prendre contient manque dans prevu"),
    "imprimante": (r"pages?(?: imprimees?)?|imprimantes?|encres?|cartouches?|(?:feuilles?|papier)", "papier encre reste marche noir noire couleur niveau vide feuilles pages imprime imprimees cartouche dans plein assez il y a"),
    "piles": (r"piles?|batteries?", "faible faibles changer remplacer telephone montre capteurs capteur sondes sonde niveau basse basses vides vide appareils pourcent pourcentage charge reste combien"),
    "internet": (r"internet|wifi|wi fi|reseau|connexion|deco|box", "marche fonctionne coupure coupures coupe coupee tombe panne etat bien derniere dernieres ok lent"),
    "systeme": (r"(?:home assistant|raspberry(?: pi)?(?: [45])?|(?:le |du |mon )?pi ?[45]|skyshield|sky shield|serveur|systeme|le pi|memoire|disque|sauvegardes?|processeur|swap)", "derniere dernieres faite etat plein pleine reste utilise utilisee temperature espace place version sante va marche backup bien libre sauvegarde memoire disque chauffe chaud chaude tourne actif active veille fonctionne skyshield pi raspberry 4 5"),
    "anniversaires": (r"anniv(?:ersaire)?s?", "prochain prochains prochaine fete bientot arrive arrivent noter prevus"),
    "vacances": (r"vacances?(?: scolaires)?|ecole", "prochaines prochaine scolaires commencent commence finissent finit fin debut reprennent reprend reprise rentree ecole enfants filles jusqu bientot"),
    "tondeuse": (r"tondeuse|tonte|pelouse|gazon", "tond tondu tourne derniere robot hiver rangee ressort sort ressortir printemps"),
    "invite": (r"(?:mode )?invites?", "mode actif active allume coupe quelqu un maison jusqu"),
    "pauses": (r"(?:les |mes )?automatismes?|automatisations?|en pause", "pause pauses coupe coupes actifs desactives desactive arretes quels lesquels"),
    "presence": (r"(?:je|on) (?:suis|est) (?:rentree?s?|partie?s?|arrivee?s?|sortie?s?)|(?:qui est|y a t il|il y a|on est) (?=.*\b(?:quelqu un|monde|personne|a la maison|la)\b)|quelqu un|du monde|(?:a la )?maison (?:est )?vide",
                 "present presents presente absents absente rentre rentree parti partie arrive arrivee sorti sortie maison la quelqu un du monde personne travail vide"),
    "journee": (r"(?:il )?s est (?:t il )?passe(?: quoi)?|qu est ce qui s est passe|(?:raconte|resume)(?: moi)?(?: la)?(?: journee)?|(?:le )?journal(?: de la maison| du jour)?|(?:quoi de neuf|du nouveau) a la maison",
                "passe journee maison quoi fait tourne aujourd hui journal"),
}
SUJETS = {k: (re.compile(r"\b(?:" + a + r")\b"), set(b.split())) for k, (a, b) in SUJETS.items()}
AVEC_LIEU = {"temperature", "humidite", "musique", "chauffage", "tele"}
# ces questions-là, la maison y répond déjà elle-même (phrases vocales) : elle passe d'abord, le savoir ne sert que si elle ne reconnaît pas la phrase
MAISON_DABORD = {("linge", "quand"), ("linge", "reste"), ("four", "quand"), ("four", "reste"), ("minuteur", "*"), ("presence", "arrivee"), ("journee", "nuit")}
# un mot de cette liste, et la question n'est plus pour la maison seule
POUR_CLAUDE = re.compile(r"\b(?:fais (?:moi )?(?:une|la|des) listes?|(?:quoi|qu est ce qu il (?:y a|passe)|il y a quoi|ca passe quoi) (?:a|sur) la tele|programmes? (?:de la )?tele|regarder quoi|rappell?e|rappels?|mails?|courriels?|achete[rz]?|achat|commander|trouve moi|prevois|prepare|compare[rz]?|conseill\w*|conseils?|expliqu\w*|pourquoi|comment|devrais|"
                         r"vaut|mieux|dossiers?|missions?|affaires?|recettes?|note|notes?|ecris|redige|envoie|prix d[eu] (?!kwh|l electricite|courant)|vend\w*|marque|modele|idees?|propose[rz]?)\b")


PAS_ARTICLE = re.compile(r"\b(?:depens\w*|cout\w*|prix|total|livr\w*|command\w*|recuper\w*|creneau|promos?|budget|payer?|payee?|valide\w*|fini\w*|pret\w*|combien d|ajout\w*|met[st]?|mettre|retir\w*|enlev\w*|supprim\w*|vide[rz]?)\b")
ORDRE = re.compile(r"^(?:(?:ok|et|bon|alors|vas y|allez|est ce que|tu peux|peux tu|tu pourrais|pourrais tu|tu veux bien|il faut|il faudrait|faut|que tu|je veux que tu|je voudrais que tu|j aimerais que tu|j aimerais bien que tu|merci de|pense a|n oublie pas de) )*(?:fais (?:un peu |moi )?(?:le |un |du )?(?:menage|nettoyage)|(?:fais|donne) un (?:petit )?coup|fais (?:partir|tourner)|fermes|ouvres|allumes|eteignes|mettes|baisses|montes|coupes|lances|aspires|nettoies|ouvre|ouvrir|ferme|fermer|allume|allumer|eteins|eteint|eteindre|mets?|mettre|lance|lancer|demarre|demarrer|arretes?|arreter|"
                   r"stoppe?|coupe|couper|baisse|baisser|monte|monter|augmente|diminue|regle|regler|active|activer|desactive|desactiver|reactive|relance|relancer|remets?|remettre|passe|passer|aspire|aspirer|nettoie|nettoyer|lave|laver|"
                   r"charge|charger|recharge|recharger|branche|debranche|joue|jouer|descends?|descendre|leve|lever|programme|programmer|envoie|renvoie|reprends?|reprendre|verrouille|deverrouille|sors|rentre|vide|entrouvre|bloque)\b")


# une question sur ces sujets-là, sans un mot de PERSO, ne regarde que la maison : Claude n'a pas besoin des mails ni des rappels
DE_LA_MAISON = {"tele", "sapin", "chauffage", "humidite", "temperature", "soleil", "vigilance", "meteo", "edf", "electricite", "voiture", "robots", "volets", "four", "linge", "reveil", "minuteur", "musique",
                "cameras", "passages", "chauffe_eau", "fermeture", "detecteurs", "imprimante", "piles", "internet", "systeme", "tondeuse", "invite", "pauses", "presence", "journee"}
PERSO = re.compile(r"\b(?:mails?|courriels?|rappell?e?s?|rappels?|dossiers?|affaires?|missions?|litige|devis|contrats?|factures?(?! d? ?(?:electricite|edf))|garage|rendez|rdv|controle technique|achet\w*|achat\w*|"
                   r"command\w*|trouve\w*|cherche moi|note|notes?|carnet|recettes?|courses|liste|assurance|banque|payer?|payee?|vend\w*|annonce|leboncoin|cadeau\w*|reunion|agenda|semaine prochaine)\b")


def _trouver_lieux(t, table):
    """Les lieux de la table dits dans la phrase : (indices, texte sans eux). Le plus long nom d'abord."""
    vus = []
    for i, l in enumerate(table.get("lieux") or []):
        for m in re.finditer(r"\b(?:(?:au|a la|a l|dans (?:la|le|l)|en|de la|de l|du|la|le|l|de|ma|notre) )?(?:" + l[1] + r")\b", t):
            vus.append((m.end() - m.start(), m.start(), m.end(), i))
    pris, out = [], []
    for _, a, b, i in sorted(vus, key=lambda v: (-v[0], v[1])):
        if any(a < y and x < b for x, y in pris):
            continue
        pris.append((a, b))
        out.append((a, i))
    for a, b in sorted(pris, reverse=True):
        t = t[:a] + " " + t[b:]
    return [i for _, i in sorted(out)], re.sub(r"\s+", " ", t).strip()


def _trouver(t, entrees, k):
    """Les entrées (volets, robots, personnes) dont les mots (colonne k) sont dans la phrase, et le texte sans eux."""
    vus = []
    for i, x in enumerate(entrees or []):
        for m in re.finditer(r"\b(?:(?:au|a la|a l|dans la|dans le|de la|de l|du|la|le|l|de|d) )?(?:" + x[k] + r")\b", t):
            vus.append((m.end() - m.start(), m.start(), m.end(), i))
    pris, out = [], []
    for _, a, b, i in sorted(vus, key=lambda v: (-v[0], v[1])):
        if not any(a < y and x < b for x, y in pris):
            pris.append((a, b))
            out.append((a, i))
    for a, b in sorted(pris, reverse=True):
        t = t[:a] + " " + t[b:]
    return list(dict.fromkeys(i for _, i in sorted(out))), re.sub(r"\s+", " ", t).strip()


NOMBRES = {"un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "soixante": 60, "quatre vingt dix": 90, "cent": 100}
DUREE_JOURS = re.compile(r"\b(?:(?:les|ces|des|sur|en|pour|pendant|depuis|au cours|dans) )+(?:des |les |ces )?(\d{1,3}|" + "|".join(sorted(NOMBRES, key=len, reverse=True)) + r") (?:derniers? |dernieres? )?(jours?|semaines?|mois)(?: derniers| dernieres| passes)?\b")


def _en_jours(n, u):
    k = int(n) if n.isdigit() else NOMBRES.get(n, 0)
    return k * (7 if u.startswith("semaine") else 30 if u == "mois" else 1)


def comprendre(texte, table, avant=None):
    """Ce que demande la phrase : {"sujets", "marques", "moment", "lieux", "volets", "robots", "gens", "reste", "suite"} ; None si ce n'est pas pour la maison.
    « reste » : les mots pas expliqués ; vide = la maison peut répondre seule. « ordre » : la phrase commande (« ferme les volets »), elle ne demande rien. `avant` : ce qui avait été compris de la demande précédente (10 min)."""
    t0 = plat(texte)
    if not t0 or len(t0) > 200:
        return None
    t = t0
    q = {"marques": set(), "moment": "", "moments": [], "lieux": [], "volets": [], "robots": [], "pieces": [], "gens": [], "sujets": [], "suite": False, "texte": t0, "ordre": bool(ORDRE.match(t0))}
    qui, sans = _trouver(t, table.get("personnes"), 2)
    parle_gens = [i for i in qui if i > 0]  # la première personne est celle qui parle : « je », « moi » restent des petits mots
    if parle_gens:
        q["gens"], t = parle_gens, sans
    ou = {}  # l'ordre dans la phrase : « hier, sur 7 jours, sur 30 jours »
    for x in [] if q["ordre"] or re.match(r"(?:ne|n|pas|plus|sans|mets?|laisse|garde|coupe|arrete|rappell?e)\b", t0) else list(DUREE_JOURS.finditer(t)):
        k = _en_jours(x[1], x[2])
        if k and k != 7 and k <= 400:
            ou[f"d{k}"] = x.start()
            t = t[:x.start()] + " " * (x.end() - x.start()) + t[x.end():]
    for nom, r in MOMENTS:
        x = r.search(t)
        if x:
            ou[nom] = x.start()
            t = r.sub(lambda y: " " * len(y[0]), t)
    q["moments"] = [m for m in ou if not LONG.fullmatch(m)] + [m for m in ou if LONG.fullmatch(m)]
    q["moment"] = q["moments"][0] if q["moments"] else ""
    t = re.sub(r"\s+", " ", t).strip()
    for nom, r in MARQUES:
        if r.search(t):
            q["marques"].add(nom)
            t = r.sub(" @" + nom + " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    trouves, voc = [], set()
    for nom, (r, v) in SUJETS.items():
        if r.search(t):
            trouves.append(nom)
    # un sujet précis efface le sujet vague qui partage ses mots
    pour = lambda a, *b: [trouves.remove(x) for x in b if a in trouves and x in trouves]
    if "passages" in trouves and re.search(r"\ba la maison\b|\bchez (?:nous|moi)\b", t0) and not re.search(r"\bdevant\b|\bcameras?\b|\bpass|\bvenu|\bsonne|\blivreur|\bfacteur", t0):
        trouves[trouves.index("passages")] = "presence"
        trouves = list(dict.fromkeys(trouves))
    pour("cameras", "systeme")
    pour("vigilance", "meteo"), pour("soleil", "meteo")
    pour("four", "temperature"), pour("chauffage", "temperature"), pour("systeme", "temperature", "piles"), pour("humidite", "temperature"), pour("detecteurs", "piles")
    if "chauffe_eau" in trouves and "electricite" in trouves:
        q["marques"].add("conso")
    pour("chauffe_eau", "electricite", "chauffage"), pour("passages", "cameras", "presence", "journee", "colis"), pour("fermeture", "volets")
    if "temperature" in trouves and re.search(r"\bfera\b|\bva faire\b|\bprevue?s?\b", t0):  # « il fera froid cette nuit ? » : la météo, pas les sondes
        trouves[trouves.index("temperature")] = "meteo"
        trouves = list(dict.fromkeys(trouves))
        voc |= SUJETS["temperature"][1] | {"froid", "chaud", "frais", "temperature", "degres"}
    pour("tondeuse", "robots"), pour("cameras", "invite", "colis"), pour("drive", "courses"), pour("edf", "meteo"), pour("imprimante", "piles"), pour("minuteur", "musique")
    if "voiture" in trouves and re.search(r"\bcharge[rsz]? (?:le|les|un|une|ce|cet|cette|ces|mon|mes|des|du) ", t0) and not re.search(r"\b(?:voitures?|bmw|vehicule|bagnole|autonomie)\b", t0):
        trouves.remove("voiture")  # « charge le document »
    if "voiture" in trouves and ("piles" in trouves or "courses" in trouves):
        pour("voiture", "piles", "courses")
    if "piles" in trouves and "musique" in trouves:  # « la batterie de la Sonos » : la maison sait répondre
        return None
    if "robots" in trouves and "piles" in trouves:
        trouves.remove("piles")
    if "lave_vaisselle" in trouves and "linge" in trouves:
        trouves.remove("linge")
    if "drive" in trouves and "courses" not in trouves and (re.search(r"\bliste\b|\bbiocoop\b", t0) or not q["marques"] & {"quand"} and re.search(r"\b(?:quoi|articles?|qu est ce qu\w*|dans le drive)\b", t0)):
        trouves[trouves.index("drive")] = "courses"
    if len(trouves) > 1 and "electricite" in trouves:  # « la conso de la télé » : c'est la télé
        autres = [x for x in trouves if x in ("tele", "sapin", "chauffage", "voiture", "four", "linge", "edf", "chauffe_eau", "lave_vaisselle", "plaques", "seche_serviettes")]
        if autres:
            trouves = autres
            q["marques"].add("conso")
            voc |= SUJETS["electricite"][1] | {"consomme", "consommation", "conso", "kwh", "electricite", "kilowatts", "watts", "courant", "consommer"}
    if "presence" in trouves and len(trouves) > 1:
        trouves = [x for x in trouves if x != "presence"]
    if "journee" in trouves and len(trouves) > 1:
        trouves = [x for x in trouves if x != "journee"]
    if q["gens"] and not trouves:
        trouves = ["presence"]
    if "edf" in trouves and "electricite" in trouves:
        trouves.remove("electricite")
    if set(trouves) & {"chauffage", "voiture", "four", "linge", "tele", "sapin", "chauffe_eau", "lave_vaisselle", "plaques", "seche_serviettes"}:
        voc |= {"cout", "coute", "coutent", "coutes", "euros", "euro", "paye", "payer", "prix", "revient", "revenu"}
    u = t
    for nom in trouves:
        r, v = SUJETS[nom]
        u = r.sub(" ", u)
        voc |= v
    if not trouves and re.search(r"\b(?:nettoyee?|aspiree?|lavee?|faite?|propre|passe|passee)\b", t0) and not re.search(r"\bfait combien\b|\bcombien .*\bfait\b|\bfait .*\b(?:chaud|froid)\b", t0):
        P, sans = _trouver(t, table.get("pieces"), 1)  # « la cuisine a été faite quand ? »
        if P:
            trouves, voc, u, q["pieces"] = ["robots"], voc | SUJETS["robots"][1] | {"propre"}, sans, P
    elif "robots" in trouves:
        q["pieces"], u = _trouver(u, table.get("pieces"), 1)
    if "volets" in trouves:
        q["volets"], u = _trouver(u, table.get("volets"), 2)
        q["etages"] = [e for e, r in (("rdc", r"\b(?:du |d en |en )?(?:bas|rez de chaussee|rdc)\b"), ("etage", r"\b(?:de l |a l |du |d en |en )?(?:etage|haut|premier)\b")) if re.search(r, u)]
        u = re.sub(r"\b(?:(?:du|de l|d en|en|a l) )?(?:bas|rez de chaussee|rdc|etage|haut|premier)\b", " ", u)
    elif "robots" in trouves:
        q["robots"], u = _trouver(u, table.get("robots"), 2)
    elif not trouves or AVEC_LIEU & set(trouves):
        for mots_g, idx in table.get("groupes") or []:  # « chez les filles », « à l'étage » : plusieurs sondes d'un coup
            x = re.search(r"\b(?:(?:chez|dans|pour|a|au|en|de|du|des|les|la|le|l) )*(?:" + mots_g + r")\b", u)
            if x and (not trouves or set(trouves) & {"temperature", "humidite"}):
                q["lieux"], u = list(idx), (u[:x.start()] + " " + u[x.end():]).strip()
                break
        else:
            q["lieux"], u = _trouver_lieux(u, table)
    if not trouves and (q["lieux"] and "combien" in q["marques"] and (re.search(r"\bfait\b", t0) or not [m for m in re.sub(r"@\w+", " ", u).split() if m not in PETITS]) or q["marques"] & {"max", "min"} and re.search(r"\b(?:pieces?|chambres?|endroits?|maison)\b", t0)):
        trouves, voc = ["temperature"], voc | SUJETS["temperature"][1] | {"endroit", "endroits", "chambre"}
    mots = [m for m in re.sub(r"@\w+", " ", u).split() if m not in PETITS and m not in voc and not (m.isdigit() and q["moments"])]
    if not trouves:
        # pas de sujet : la suite de ce dont on parlait, si tout le reste est expliqué (« et hier ? », « le total de la journée »)
        if avant:
            va = {m for x in avant.get("sujets") or [] for m in SUJETS[x][1]}
            mots = [m for m in mots if m not in va]
            r2, v2, e2 = [], [], []
            if "robots" in avant["sujets"]:
                r2, _ = _trouver(t, table.get("robots"), 2)
            if "volets" in avant["sujets"]:
                v2, _ = _trouver(t, table.get("volets"), 2)
                e2 = [] if v2 else ["etage"] if re.search(r"\b(?:etage|haut)\b", t) else ["rdc"] if re.search(r"\b(?:bas|rez de chaussee)\b", t) else []
            if r2 or v2 or e2:
                mots = [m for m in mots if m not in ("etage", "haut", "bas", "rez", "chaussee", "garage", "premier", "1er", "rdc", "salle", "jeux", "manger", "repas", "chambre", "parentale")]
        if avant and avant.get("sujets") and not mots and not q["ordre"] and (q["marques"] or q["moments"] or q["lieux"] or r2 or v2 or e2) and not POUR_CLAUDE.search(t0):
            s = dict(avant, suite=True, texte=t0, reste=[], ordre=False, article="")
            if q["marques"] - {"tout"}:
                s["marques"] = set(q["marques"]) | ({"duree"} if "total" in q["marques"] and "duree" in avant["marques"] else set())
            if q["moments"]:
                s["moment"], s["moments"] = q["moment"], q["moments"]
            if q["lieux"]:
                s["lieux"] = q["lieux"]
            if v2 or e2:
                s["volets"], s["etages"] = v2, e2
            s["robots"], s["pieces"] = r2 or s["robots"], [] if r2 else s.get("pieces") or []
            return s
        return None
    if trouves == ["drive"] and mots and re.search(r"\b(?:est|sont|mis|y a|reste|bien)\b", t0) and not q["marques"] & {"quand"}:
        trouves = ["courses"]  # « la purée est bien au Drive ? »
    q["sujets"] = trouves
    if trouves == ["electricite"] and len(ou) > 1:  # une réponse par période, dans l'ordre où il les dit
        q["moments"] = sorted(ou, key=ou.get)
        q["moment"] = q["moments"][0]
    if any(LONG.fullmatch(m) for m in q["moments"]) and not set(trouves) <= LONG_OK:
        mots = mots + ["jours"]  # une durée que ce sujet ne sait pas compter : ne pas répondre à côté
    if trouves == ["courses"] and mots and len(mots) <= 5 and re.search(r"\b(?:liste|drive|biocoop|bring)\b", t0) and not PAS_ARTICLE.search(t0):
        # « contrôle d'avoir sac poubelle à la liste du Drive » : les mots qui restent sont l'article, repris tel qu'il l'a dit
        M = re.findall(r"[^\W_]+(?:-[^\W_]+)*", str(texte))
        ou = [i for i, m in enumerate(M) if any(x in mots for x in plat(m).split())]
        q["article"], mots = " ".join(M[ou[0]:ou[-1] + 1]) if ou else "", []
    if avant and avant.get("sujets") and re.match(r"et\b", t0) and not q["marques"] and not q["moments"] and not mots:  # « et la télé ? » après « le chauffage hier »
        q["marques"], q["moment"], q["moments"] = set(avant["marques"]) - {"tout", "conso"}, avant["moment"], avant["moments"]
    q["reste"] = mots
    if POUR_CLAUDE.search(t0):
        q["reste"] = mots + ["(pour Claude)"]
    return q


def maison_dabord(q):
    """Vrai : la maison a déjà sa phrase pour ça, elle répond d'abord."""
    s = q["sujets"][0]
    if s == "presence":
        return bool(q["gens"]) and bool(q["marques"] & {"quand", "ou"}) and not q["moments"]
    return any((s, k) in MAISON_DABORD for k in list(q["marques"]) + ["*", q["moment"]])


# ---------------------------------------------------------------- répondre
class Savoir:
    """Les réponses, sujet par sujet. Chaque sujet rend {"ess", "sous", "lignes", "l"} ; « l » = la ligne de boutons du module à proposer au besoin."""

    def __init__(self, ha, tz, lire_table, demander=None, lire_json=None, journal=print):
        self.ha, self.tz, self._lire_table, self._demander, self._lire_json, self.log = ha, tz, lire_table, demander, lire_json, journal
        self.t, self.t_le, self.E, self.n = {}, 0.0, {}, None
        self._regles, self._vu = {}, {}
        self._retours = lambda: {}
        self.habituel = None  # 0.83.0 : le magasin habituel d'un article, su par la base ; une seule règle pour tout SkyOS

    # -- la table et les états
    def table(self, frais=False):
        if frais or not self.t or time.time() - self.t_le > 600:
            try:
                t = self._lire_table() or {}
                if isinstance(t.get("e"), dict):
                    self.t = t
                self.t_le = time.time()
            except Exception as ex:  # sans la table, le chemin d'avant : les phrases de la maison, puis Claude
                self.log("savoir : table illisible :", ex)
                self.t_le = time.time() - 540  # nouvel essai dans une minute
        return self.t

    def lire(self, n, etats=None):
        self.n, self._vu = n, {}
        self.E = etats if etats is not None else {s["entity_id"]: s for s in self.ha.etats()}
        return self

    def id(self, r):
        return (self.t.get("e") or {}).get(r, r)

    def s(self, r):
        v = (self.E.get(self.id(r)) or {}).get("state")
        return None if v in VIDE else v

    def f(self, r):
        try:
            return float(self.s(r))
        except (TypeError, ValueError):
            return None

    def a(self, r, cle):
        return ((self.E.get(self.id(r)) or {}).get("attributes") or {}).get(cle)

    def q(self, v):
        """Une date écrite par la maison → heure locale, ou None."""
        try:
            d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            return d.replace(tzinfo=self.tz) if d.tzinfo is None else d.astimezone(self.tz)
        except (TypeError, ValueError):
            return None

    def dep(self, r):
        """Depuis quand l'entité est dans cet état. Un redémarrage de Home Assistant remet les compteurs à zéro : l'historique dit la vraie heure."""
        e = self.id(r)
        x = self.E.get(e) or {}
        d = self.q(x.get("last_changed"))
        if not d or (self.n - d).total_seconds() < 60 or x.get("state") in VIDE:
            return d
        if (e, "dep") in self._vu:
            return self._vu[(e, "dep")]
        try:
            deb = self.n - dt.timedelta(days=3)
            h = (self.ha.historique([e], deb.isoformat(), self.n.isoformat()) or [[]])[0]
            vrai = None
            for y in reversed([y for y in h if y.get("state") not in VIDE]):
                if y["state"] != x["state"]:
                    break
                vrai = self.q(y.get("last_changed"))
            if vrai and vrai < d:
                d = vrai if (vrai - deb).total_seconds() > 60 else min(d, vrai)
        except Exception as ex:  # l'heure connue suffit
            self.log("savoir : depuis quand, historique illisible :", ex)
        self._vu[(e, "dep")] = d
        return d

    # -- dire une heure, un jour
    def jour(self, d):
        e = (d.date() - self.n.date()).days
        if e in (0, 1, -1, -2, 2):
            return {0: "aujourd'hui", 1: "demain", -1: "hier", -2: "avant-hier", 2: "après-demain"}[e]
        return JOURS[d.weekday()] + (f" {'1er' if d.day == 1 else d.day}" + (f" {MOIS[d.month - 1]}" if d.month != self.n.month else "") if abs(e) > 6 or e > 0 else "")

    def h(self, d, jour=True):
        j = self.jour(d)
        return (f"{d:%H:%M}" if j == "aujourd'hui" or not jour else f"{j} à {d:%H:%M}")

    def le(self, d):
        return ("à " if d.date() == self.n.date() else "") + self.h(d)

    def depuis(self, d):
        if not d or (self.n - d).total_seconds() < 0:
            return ""
        j = self.jour(d)
        return "depuis " + (f"{d:%H:%M}" if j == "aujourd'hui" else f"{j} {d:%H:%M}" if (self.n - d).days < 6 else f"le {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}")

    def vers(self, d):
        j = self.jour(d)
        return "vers " + (f"{d:%H:%M}" if j == "aujourd'hui" or (j == "demain" and d.hour < 6 and self.n.hour > 11) else f"{d:%H:%M} {j}")

    # -- le passé
    def fenetre(self, m):
        """(début, fin, comment le dire) d'un moment passé ; None si la maison ne l'a plus."""
        j0 = self.n.replace(hour=0, minute=0, second=0, microsecond=0)
        J = dt.timedelta(days=1)
        if m in ("", "auj"):
            return j0, self.n, "aujourd'hui"
        if m in ("hier", "avanthier"):
            k = 1 if m == "hier" else 2
            return j0 - k * J, j0 - (k - 1) * J, "hier" if k == 1 else "avant-hier"
        if m == "nuit":
            return j0 - dt.timedelta(hours=2), min(self.n, j0 + dt.timedelta(hours=7)), "cette nuit"
        if m == "matin":
            return j0 + dt.timedelta(hours=5), min(self.n, j0 + dt.timedelta(hours=12)), "ce matin"
        if m == "soir":
            return (j0 + dt.timedelta(hours=18), self.n, "ce soir") if self.n.hour >= 18 else None
        if m == "semaine":
            return j0 - 6 * J, self.n, "en 7 jours"
        x = self.calendrier(m)
        if x:
            return x
        if re.fullmatch(r"j\d", m):
            e = (self.n.weekday() - int(m[1])) % 7
            return (j0 - e * J, j0 - (e - 1) * J, JOURS[int(m[1])]) if e else (j0, self.n, "aujourd'hui")
        return None

    def calendrier(self, m):
        """0.40.0 : les périodes du calendrier → (début, fin, comment le dire), ou None."""
        j0 = self.n.replace(hour=0, minute=0, second=0, microsecond=0)
        mois1 = lambda a, b: dt.datetime(a + (b - 1) // 12, (b - 1) % 12 + 1, 1, tzinfo=self.tz)
        dit = lambda d: "en " + MOIS[d.month - 1] + (f" {d.year}" if d.year != self.n.year else "")
        if m == "semder":
            a = j0 - dt.timedelta(days=self.n.weekday() + 7)
            return a, a + dt.timedelta(days=7), "la semaine dernière"
        if m == "mois":
            return mois1(self.n.year, self.n.month), self.n, "ce mois-ci"
        if m == "moisder":
            a = mois1(self.n.year, self.n.month - 1)
            return a, mois1(self.n.year, self.n.month), dit(a)
        if m == "annee":
            return mois1(self.n.year, 1), self.n, "cette année"
        if m == "anneeder":
            return mois1(self.n.year - 1, 1), mois1(self.n.year, 1), f"en {self.n.year - 1}"
        x = re.fullmatch(r"mm(\d+)", m)
        if x:
            k = int(x[1])
            a = mois1(self.n.year - (1 if k > self.n.month else 0), k)
            return a, min(self.n, mois1(a.year, k + 1)), dit(a) if k != self.n.month else "ce mois-ci"
        if LONG.fullmatch(m):
            return j0 - dt.timedelta(days=int(m[1:])), j0, f"sur {int(m[1:])} jours"
        return None

    def segs(self, eid, etats, debut, fin, trou=180):
        """Les plages [début, fin, état] où l'entité était dans un de ces états ; deux plages séparées d'un petit trou n'en font qu'une."""
        r = self.ha.historique([self.id(eid)], debut.isoformat(), fin.isoformat())
        h = [x for x in (r[0] if r else []) if x.get("last_changed")]
        out = []
        for i, x in enumerate(h):
            a = max(self.q(x["last_changed"]) or debut, debut)
            b = min(self.q(h[i + 1]["last_changed"]) if i + 1 < len(h) else fin, fin)
            if x.get("state") in etats and b > a:
                if out and (a - out[-1][1]).total_seconds() <= trou and (out[-1][2] == x["state"] or len(etats) == 1):
                    out[-1][1] = b
                else:
                    out.append([a, b, x["state"]])
        return out

    @staticmethod
    def somme(l):
        return sum((b - a).total_seconds() for a, b, _ in l)

    def jours_gardes(self, cle, m):
        """La mémoire des jours pour « ce mois », « cette année » : [(jour, valeur)]."""
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        if LONG.fullmatch(m):  # les N derniers jours finis
            deb, auj = (self.n.date() - dt.timedelta(days=int(m[1:]))).isoformat(), self.n.date().isoformat()
            return sorted((j, v[cle]) for j, v in d.items() if deb <= j < auj and v.get(cle) is not None)
        if m in ("semder", "moisder", "anneeder") or m.startswith("mm"):
            f = self.calendrier(m)
            a, b = f[0].date().isoformat(), min(f[1], self.n).date().isoformat()
            return sorted((j, v[cle]) for j, v in d.items() if a <= j < b and v.get(cle) is not None)
        pref = f"{self.n:%Y-%m}" if m == "mois" else f"{self.n:%Y}"
        return sorted((j, v[cle]) for j, v in d.items() if j.startswith(pref) and v.get(cle) is not None)

    @staticmethod
    def duree_voulue(q):
        """Une durée est demandée : dite, ou parce que le moment est passé (« la télé hier », « les robots cette semaine »)."""
        return bool(q["marques"] & {"duree", "total", "moyenne"}) or q["moment"] in ("hier", "avanthier", "semaine", "mois", "annee", "nuit", "matin", "semder", "moisder", "anneeder") or q["moment"].startswith("mm") or bool(LONG.fullmatch(q["moment"])) or bool(re.fullmatch(r"j\d", q["moment"])) and not q["marques"] & {"quand"}

    def temps(self, eid, etats, m, cle, nom, trou=180):
        """La durée d'un appareil sur un moment → (secondes, plages, dit) ou une réponse toute prête quand la maison ne l'a pas."""
        if m in ("semder", "moisder", "anneeder") or m.startswith("mm"):
            g, f = self.jours_gardes(cle, m), self.calendrier(m)
            if not g:
                return None
            prem = dt.date.fromisoformat(g[0][0])
            t = sum(v if isinstance(v, (int, float)) else sum(v.values()) for _, v in g)
            return t, [], f[2] + (f", compté depuis le {'1er' if prem.day == 1 else prem.day} {MOIS[prem.month - 1]}" if prem > f[0].date() else "")
        if m in ("mois", "annee") or LONG.fullmatch(m):
            g = self.jours_gardes(cle, m)
            f = self.fenetre("auj")
            auj = self.somme(self.segs(eid, etats, f[0], f[1], trou))
            if not g:
                return None
            t = sum(v if isinstance(v, (int, float)) else sum(v.values()) for _, v in g) + auj
            prem = dt.date.fromisoformat(g[0][0])
            return t, [], f"depuis le {'1er' if prem.day == 1 else prem.day} {MOIS[prem.month - 1]}"
        f = self.fenetre(m)
        if not f:
            return None
        s = self.segs(eid, etats, f[0], f[1], trou)
        return self.somme(s), s, f[2]

    def plages(self, s, fin_ouverte):
        """« De 10:51 à 12:19, puis de 13:21 à 14:24 »."""
        if not s:
            return ""
        d = lambda x: f"de {x[0]:%H:%M} à {x[1]:%H:%M}"
        en = fin_ouverte and abs((self.n - s[-1][1]).total_seconds()) < 90
        f = s[:-1] if en else s
        if len(s) > 3:
            return maj(f"en {len(s)} fois, " + ("la dernière tourne encore, " + self.depuis(s[-1][0]) if en else "la dernière " + d(s[-1])))
        t = ", puis ".join(d(x) for x in f)
        return maj(t + ((", et " if t else "") + self.depuis(s[-1][0]) if en else ""))

    def semaine(self, s, nom):
        """Le jour le plus chargé et la moyenne, pour une semaine."""
        J = {}
        for a, b, _ in s:
            while a < b:
                m = min(b, a.replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(days=1))
                J[a.date()] = J.get(a.date(), 0) + (m - a).total_seconds()
                a = m
        if not J:
            return ""
        k = max(J, key=J.get)
        x = dt.datetime.combine(k, dt.time(12), self.tz)
        return f"{maj(duree(sum(J.values()) / 7))} par jour en moyenne, le plus {self.jour(x)} avec {duree(J[k])}"

    def journal(self, types="RLTBCVASH"):
        """Le journal que la maison tient déjà : [(type, nom, début, fin ou None, détail)], du plus ancien au plus récent."""
        out = []
        for per in ("nuit", "jour"):
            for e in (self.t.get("journaux") or {}).get(per) or []:
                m = re.match(r"^(\d\d)/(\d\d)([JN])\|[^|]*\|(.*)$", self.s(e) or "")
                if not m:
                    continue
                an = self.n.year - (1 if int(m[2]) > self.n.month else 0)
                j = dt.datetime(an, int(m[2]), int(m[1]), tzinfo=self.tz)

                def heure(x):
                    if not re.fullmatch(r"\d{4}", x or ""):
                        return None
                    return j.replace(hour=int(x[:2]), minute=int(x[2:])) + dt.timedelta(days=1 if m[3] == "N" and int(x[:2]) < 14 else 0)
                for x in m[4].split(";"):
                    p = x.split(":", 4)
                    if len(p) >= 4 and p[0] in types and len(p[0]) == 1:
                        a, b = heure(p[2]), heure(p[3])
                        if a or b:
                            out.append((p[0], p[1], a, b, p[4] if len(p) > 4 else ""))
        out.sort(key=lambda x: x[2] or x[3])
        return out

    # -- les sujets
    def r_tele(self, q):
        on, d = self.s("tele") == "on", self.dep("tele")
        if self.s("tele") is None:
            return {"ess": "La télé ne répond pas"}
        l = "tele::on" if on else ""
        if "conso" in q["marques"]:
            k = self.f("tele_conso")
            return {"ess": f"{nb(k / 1000, 2)} kWh pour la télé aujourd'hui" if k is not None else "La prise de la télé ne répond pas", "l": l}
        if self.duree_voulue(q) or "combien" in q["marques"]:
            r = self.temps("tele", ("on",), q["moment"], "tele", "télé")
            if r is None:
                return None
            t, s, dit = r
            if not t:
                return {"ess": f"Pas de télé {dit}", "l": l}
            sous = self.semaine(s, "télé") if q["moment"] == "semaine" else self.plages(s, on) if s else ""
            return {"ess": f"{duree(t)} de télé {dit}", "sous": sous, "l": l}
        f = self.fenetre("auj")
        s = self.segs("tele", ("on",), f[0], f[1])
        t = self.somme(s)
        if on:
            return {"ess": f"La télé est allumée {self.depuis(d)}", "sous": f"{maj(duree(t))} en tout aujourd'hui" if len(s) > 1 else "", "l": l}
        return {"ess": "La télé est éteinte" + (f" {self.depuis(d)}" if s or q["marques"] & {"depuis", "quand"} else ""), "sous": f"{maj(duree(t))} aujourd'hui" if t else "Pas allumée aujourd'hui"}

    def r_sapin(self, q):
        on = self.s("sapin") == "on"
        if self.s("sapin") is None:
            return {"ess": "La prise du sapin ne répond pas"}
        if self.duree_voulue(q):
            r = self.temps("sapin", ("on",), q["moment"], "sapin", "sapin")
            return r and {"ess": f"{duree(r[0])} de sapin {r[2]}" if r[0] else f"Sapin éteint {r[2]}", "sous": self.plages(r[1], on) if q["moment"] != "semaine" else "", "l": f"sapin::{'on' if on else 'off'}"}
        return {"ess": f"Le sapin est {'allumé' if on else 'éteint'} {self.depuis(self.dep('sapin'))}", "l": f"sapin::{'on' if on else 'off'}"}

    ORDRES = {"chaud19": "19", "chaud21": "21", "chaud22": "22", "froid25": "25"}

    def _dedans(self):
        l = self.t.get("lieux") or []
        a, b = self.f(l[0][2]) if l else None, self.f("dehors")
        return ", ".join(x for x in (f"{nb(a)}° {l[0][0]}" if a is not None else "", f"{nb(b)}° dehors" if b is not None else "") if x)

    def r_chauffage(self, q):
        o = self.s("chauffage")
        deg, froid = self.ORDRES.get(o), o == "froid25"
        if self.duree_voulue(q):
            r = self.temps("chauffage", ("chaud19", "chaud21", "chaud22"), q["moment"], "chauffage", "chauffage")
            if r is None:
                return None
            t, s, dit = r
            if not t:
                return {"ess": f"Pas de chauffage {dit}", "sous": self._dedans(), "l": "chauffage::"}
            par = {}
            for a, b, e in s:
                par[self.ORDRES[e]] = par.get(self.ORDRES[e], 0) + (b - a).total_seconds()
            sous = self.semaine(s, "") if q["moment"] == "semaine" else (", ".join(f"{duree(v)} à {k}" for k, v in sorted(par.items())) if len(par) > 1 else f"À {next(iter(par))} degrés" if par else "")
            return {"ess": f"{duree(t)} de chauffage {dit}", "sous": maj(sous), "l": "chauffage::"}
        if "conso" in q["marques"]:
            w = self.f("chauffage_watts")
            return {"ess": f"Environ {nb(w, 0)} W en ce moment" if w else "Le chauffage ne consomme rien en ce moment", "sous": "C'est une estimation", "l": "chauffage::"}
        qui = "Réglé à la main, l'automatique reprend au prochain horaire" if self.s("chauffage_main") == "on" else "En automatique" if self.s("chauffage_auto") == "on" else "L'automatique est coupé"
        d = self.depuis(self.dep("chauffage"))
        ess = (f"Clim en froid à 25 degrés {d}" if froid else f"Chauffage à {deg} degrés {d}" if deg else f"Chauffage coupé {d}")
        return {"ess": ess, "sous": ". ".join(x for x in (qui, self._dedans()) if x), "l": "chauffage::" + ("25" if froid else "")}

    def r_temperature(self, q):
        L = self.t.get("lieux") or []
        val = lambda i: self.f(L[i][2])
        mm = {}
        for x in (self.s("minmax") or "").split(";"):
            p = x.split("|")
            if len(p) == 3:
                mm[p[0]] = (p[1], p[2])
        dehors = len(L) - 1
        conf = lambda i: i == dehors or not (19.5 <= (val(i) or 21) <= 22.9)
        if "tout" in q["marques"] or re.search(r"\bpieces\b|\btemperatures\b", q["texte"]) and not q["lieux"]:
            r = sorted(((val(i), i) for i in range(len(L)) if val(i) is not None), key=lambda x: -x[0])
            return {"ess": f"De {nb(r[-1][0])} à {nb(r[0][0])}° à la maison" if r else "Les sondes ne répondent pas",
                    "lignes": [{"quand": f"{nb(v)}°", "quoi": maj(re.sub(r"^(?:au|à la|dans la|dans)\s+", "", L[i][0]))} for v, i in r]}
        if q["marques"] & {"max", "min"} and not q["lieux"]:
            r = [(val(i), i) for i in range(len(L)) if val(i) is not None and i != dehors and "garage" not in L[i][1] and "cave" not in L[i][1]]
            if not r:
                return None
            chaud = "max" in q["marques"]
            v, i = (max if chaud else min)(r)
            w, k = (min if chaud else max)(r)
            return {"ess": f"Le plus {'chaud' if chaud else 'frais'}, c'est {L[i][0]} : {nb(v)}°", "sous": f"Le plus {'frais' if chaud else 'chaud'} : {nb(w)}° {L[k][0]}"}
        lieux = q["lieux"] or [0, dehors]
        if q["moment"] in ("hier", "avanthier", "nuit", "matin", "semaine") or re.fullmatch(r"j\d", q["moment"]):
            f = self.fenetre(q["moment"])
            out = []
            for i in lieux[:3]:
                T = []
                for x in next(iter(self.ha.historique([L[i][2]], f[0].isoformat(), f[1].isoformat()) or []), []):
                    try:
                        T.append(float(x["state"]))
                    except (TypeError, ValueError, KeyError):
                        pass
                if T:
                    out.append(f"de {nb(min(T))} à {nb(max(T))}° {L[i][0]}")
            return {"ess": maj(f"{f[2]} : " + ", ".join(out))} if out else None
        r = [(i, val(i)) for i in lieux]
        if all(v is None for _, v in r):
            return {"ess": f"La sonde {L[lieux[0]][0]} ne répond pas"}
        ess = ", ".join(f"{nb(v)}° {L[i][0]}" for i, v in r if v is not None)
        sous = []
        if len(r) == 1:
            i, v = r[0]
            if L[i][4] in mm:
                sous.append(f"De {nb(min(v, float(mm[L[i][4]][0])))} à {nb(max(v, float(mm[L[i][4]][1])))}° en 24 h")
        dedans = any(i != dehors and "garage" not in L[i][1] and "cave" not in L[i][1] for i, _ in r)
        propose = dedans and (any(conf(i) for i, _ in r if i != dehors) or re.search(r"\b(?:trop|froid|chaud)\b", q["texte"]))
        if propose:
            o = self.s("chauffage")
            sous.append(f"Chauffage à {self.ORDRES[o]}" if o in self.ORDRES and o != "froid25" else "Chauffage coupé" if o == "off" else "")
        elif len(r) == 1 and self.f(L[r[0][0]][3]) is not None:
            sous.append(f"{nb(self.f(L[r[0][0]][3]), 0)} % d'humidité")
        return {"ess": ess, "sous": ". ".join(x for x in sous if x), "l": "chauffage::" if propose else ""}

    def r_humidite(self, q):
        L = self.t.get("lieux") or []
        lieux = q["lieux"]
        if not lieux:
            r = sorted(((self.f(l[3]), l[0]) for l in L if self.f(l[3]) is not None), key=lambda x: -x[0])
            return {"ess": f"De {nb(r[-1][0], 0)} à {nb(r[0][0], 0)} % d'humidité", "lignes": [{"quand": f"{nb(v, 0)} %", "quoi": maj(re.sub(r'^(?:au|à la|dans la|dans)\s+', '', n))} for v, n in r]} if r else None
        r = [(self.f(L[i][3]), L[i][0]) for i in lieux]
        return {"ess": ", ".join(f"{nb(v, 0)} % d'humidité {n}" if v is not None else f"la sonde {n} ne répond pas" for v, n in r)}

    def r_soleil(self, q):
        lever, coucher = self.q(self.a("soleil", "next_rising")), self.q(self.a("soleil", "next_setting"))
        if not lever or not coucher:
            return None
        a, b = ("Lever", lever), ("Coucher", coucher)
        if re.search(r"\blev|jour se leve", q["texte"]):
            p, s = a, b
        elif re.search(r"\bcouch|nuit", q["texte"]):
            p, s = b, a
        else:
            p, s = sorted((a, b), key=lambda x: x[1])
        return {"ess": f"{p[0]} du soleil {self.le(p[1])}", "sous": f"{s[0]} {self.le(s[1])}"}

    COULEURS = {"green": "Vert", "yellow": "Jaune", "orange": "Orange", "red": "Rouge"}

    def r_vigilance(self, q):
        v = self.s("vigilance")
        if not v:
            return None
        a = (self.E.get(self.id("vigilance")) or {}).get("attributes") or {}
        k = [(x, y) for x, y in a.items() if y in ("Jaune", "Orange", "Rouge")]
        if not k:
            return {"ess": "Aucune vigilance météo"}
        pire = max((y for _, y in k), key=("Jaune", "Orange", "Rouge").index)
        return {"ess": f"Vigilance {pire.lower()} : {liste([x.lower() for x, y in k if y == pire])}", "sous": "Rien d'autre à signaler" if len(k) == 1 else liste([f"{x.lower()} {y.lower()}" for x, y in k if y != pire])}

    TEMPS = {"clear-night": "ciel clair", "sunny": "soleil", "partlycloudy": "éclaircies", "cloudy": "nuageux", "fog": "brouillard", "rainy": "pluie", "pouring": "forte pluie", "snowy": "neige",
             "snowy-rainy": "pluie et neige", "lightning": "orages", "lightning-rainy": "orages et pluie", "hail": "grêle", "windy": "vent", "windy-variant": "vent et nuages", "exceptional": "temps exceptionnel"}

    def _prevision(self, genre):
        m = self._meteo or next((e for e in self.E if e.startswith("weather.")), "")
        r = self.ha.lire("weather", "get_forecasts", {"entity_id": m, "type": genre}) if m else {}
        return ((r or {}).get(m) or {}).get("forecast") or []

    def _vent(self, x, jour):
        """0.54.1 : le vent d'un jour ; une prévision sans vent par jour (Météo-France) = le plus fort de ses heures ; None si personne ne le donne."""
        if x.get("wind_speed") is not None:
            return x["wind_speed"]
        if "vent" not in self._vu:  # une seule lecture par demande
            self._vu["vent"] = [(d.date(), y["wind_speed"]) for d, y in ((self.q(y.get("datetime")), y) for y in self._prevision("hourly")) if d and y.get("wind_speed") is not None]
        return max((v for d, v in self._vu["vent"] if d == jour), default=None)

    _meteo = ""

    def r_meteo(self, q):
        t = q["texte"]
        jours = {}
        for x in self._prevision("daily"):
            d = self.q(x.get("datetime"))
            if d:
                jours[d.date()] = x
        auj = self.n.date()
        dit = lambda x: self.TEMPS.get(x.get("condition"), x.get("condition") or "")
        def ligne(d):
            x = jours[d]
            p = x.get("precipitation") or 0
            return f"{maj(dit(x))}, de {nb(x.get('templow') or 0, 0)} à {nb(x.get('temperature') or 0, 0)}°" + (f", {nb(p)} mm" if p >= 0.3 else "")
        mot = next((m for m, r in (("neige", r"\bneig|\bneige"), ("gel", r"\bgel|verglas"), ("pluie", r"\bplu|\bpleu|averse|parapluie|\bpleuv"), ("orage", r"orage"), ("vent", r"\bvent\b")) if re.search(r, t)), "")
        cible = {"demain": 1, "apresdemain": 2}.get(q["moment"])
        if cible is None and re.fullmatch(r"j\d", q["moment"]):
            cible = (int(q["moment"][1]) - self.n.weekday()) % 7
        if q["moment"] == "weekend":
            e = (5 - self.n.weekday()) % 7
            ds = [auj + dt.timedelta(days=e), auj + dt.timedelta(days=e + 1)]
            ds = [d for d in ds if d in jours]
            return {"ess": "Ce week-end : " + " ; ".join(f"{JOURS[d.weekday()]} {ligne(d)[:1].lower() + ligne(d)[1:]}" for d in ds)} if ds else None
        if q["moment"] == "nuit" and mot in ("", "gel"):
            H = [(self.q(x.get("datetime")), x.get("temperature")) for x in self._prevision("hourly")]
            fin = dt.datetime.combine(auj + dt.timedelta(days=1 if self.n.hour >= 9 else 0), dt.time(9), self.tz)
            H = [(d, v) for d, v in H if d and v is not None and self.n - dt.timedelta(minutes=50) <= d <= fin and (d.hour >= 20 or d.hour <= 9)]
            if not H:
                return None
            d, v = min(H, key=lambda x: x[1])
            return {"ess": f"Cette nuit : {nb(v)}° au plus froid, {self.vers(d)}", "sous": "Il gèlera" if v <= 0 else "Pas de gel prévu" if mot == "gel" else ""}
        if q["moment"] == "semaine" or re.search(r"previsions?", t) and not mot and cible is None:
            ds = sorted(d for d in jours if d >= auj)[:7]
            return {"ess": f"De {nb(min(jours[d].get('templow') or 0 for d in ds), 0)} à {nb(max(jours[d].get('temperature') or 0 for d in ds), 0)}° d'ici {JOURS[ds[-1].weekday()]}",
                    "lignes": [{"quand": "auj." if d == auj else JOURS[d.weekday()][:3] + "." + f" {d.day}", "quoi": ligne(d)} for d in ds]} if ds else None
        if mot in ("pluie", "neige", "orage"):
            H = [(self.q(x.get("datetime")), x) for x in self._prevision("hourly")]
            H = [(d, x) for d, x in H if d and d >= self.n - dt.timedelta(minutes=50)]
            if cible is not None:
                H = [(d, x) for d, x in H if (d.date() - auj).days == cible]
            elif q["moment"] in ("auj", "soir"):
                H = [(d, x) for d, x in H if d.date() == auj]
            vrai = lambda x: (("snow" in (x.get("condition") or "")) if mot == "neige" else ("lightning" in (x.get("condition") or "")) if mot == "orage"
                              else (x.get("precipitation") or 0) >= 0.2 or x.get("condition") in ("rainy", "pouring", "lightning-rainy", "snowy-rainy"))
            p = next(((d, x) for d, x in H if vrai(x)), None)
            nom = {"pluie": "pluie", "neige": "neige", "orage": "orage"}[mot]
            if p:
                return {"ess": f"{maj(nom)} {self.vers(p[0])}", "sous": f"{nb(p[1].get('precipitation') or 0)} mm à ce moment-là" if p[1].get("precipitation") else ""}
            loin = next((d for d in sorted(jours) if d > (H[-1][0].date() if H else auj) and (jours[d].get("precipitation") or 0) >= 1 and mot == "pluie"), None) if cible is None and q["moment"] == "" else None
            sec = all((x.get("precipitation") or 0) < 1 for x in jours.values()) and mot == "pluie"
            fin = max(jours) if sec and jours else (H[-1][0] if H else self.n).date()
            nomme = lambda d: "demain" if (d - auj).days == 1 else JOURS[d.weekday()] if (d - auj).days > 1 else "ce soir"
            quand = {"auj": "aujourd'hui", "soir": "ce soir"}.get(q["moment"]) or (nomme(auj + dt.timedelta(days=cible)) if cible is not None else f"d'ici {nomme(fin)}")
            return {"ess": f"Pas de {nom} prévue {quand}" if nom != "orage" else f"Pas d'orage prévu {quand}", "sous": f"La prochaine : {JOURS[loin.weekday()]}, {nb(jours[loin]['precipitation'])} mm" if loin else ""}
        d = auj + dt.timedelta(days=cible or 0)
        if d not in jours:
            return None
        x = jours[d]
        if mot == "gel":
            g = [k for k in sorted(jours) if k >= auj and (jours[k].get("templow") or 9) <= 0]
            return {"ess": f"Gel prévu {self.jour(dt.datetime.combine(g[0], dt.time(6), self.tz))}, {nb(jours[g[0]]['templow'])}°" if g else "Pas de gel prévu cette semaine", "sous": "" if g else f"Au plus froid : {nb(min((jours[k].get('templow') or 9) for k in jours if k >= auj))}°"}
        vent = self._vent(x, d) if mot == "vent" or cible else None
        if mot == "vent":
            return None if vent is None else {"ess": f"Vent à {nb(vent, 0)} km/h {self.jour(dt.datetime.combine(d, dt.time(12), self.tz))}"}
        if cible:
            return {"ess": f"{maj(JOURS[d.weekday()] if q['moment'][:1] == 'j' else self.jour(dt.datetime.combine(d, dt.time(12), self.tz)))} : {ligne(d)[:1].lower() + ligne(d)[1:]}", "sous": f"Vent {nb(vent, 0)} km/h" if (vent or 0) >= 30 else ""}
        ici = self.f("dehors")
        w = self.E.get(self._meteo or next((e for e in self.E if e.startswith("weather.")), "")) or {}
        return {"ess": f"{maj(self.TEMPS.get(w.get('state'), '') or dit(x))}" + (f", {nb(ici)}° dehors" if ici is not None else ""), "sous": f"Aujourd'hui de {nb(x.get('templow') or 0, 0)} à {nb(x.get('temperature') or 0, 0)}°" + (f", {nb(x['precipitation'])} mm de pluie" if (x.get("precipitation") or 0) >= 0.3 else ", pas de pluie")}

    JOUR_EDF = {"eco": "jour Éco", "sobriete": "jour Sobriété", "bonus": "jour Bonus"}

    def r_edf(self, q):
        a, d, r = self.s("edf_auj"), self.s("edf_demain"), self.f("edf_restants")
        t = q["texte"]
        if "conso" in q["marques"] and not re.search(r"prix|tarif|creuse|pleine", t):
            return None
        reste = f"{pl(int(r), 'jour')} Sobriété restant{'s' if r > 1 else ''}" if r is not None else ""
        if re.search(r"\b(?:creuses?|pleines?|prix|tarifs?|kwh)\b", t):
            p, hc = self.f("prix"), self.s("periode")
            if p is None:
                return None
            return {"ess": f"{'Heures creuses' if hc == 'hc' else 'Heures pleines'} en ce moment, {nb(p, 4)} € le kWh", "sous": "Heures pleines de 8:00 à 13:00 et de 18:00 à 20:00"}
        dd = self.JOUR_EDF.get(d)
        if q["moment"] == "demain":
            return {"ess": f"Demain : {dd}" if dd else "La couleur de demain n'est pas encore connue", "sous": reste if dd else "EDF la donne vers 16:00"}
        if re.search(r"\breste|restant", t) and reste:
            return {"ess": reste, "sous": f"Aujourd'hui : {self.JOUR_EDF.get(a, 'jour inconnu')}"}
        return {"ess": maj(self.JOUR_EDF.get(a, "couleur du jour inconnue")) + (" aujourd'hui" if a in self.JOUR_EDF else ""), "sous": ". ".join(x for x in (f"Demain : {dd}" if dd else "Demain pas encore connu, EDF le donne vers 16:00", reste) if x)}

    def _gros(self):
        """Ce qui tire le plus en ce moment."""
        g = []
        try:
            for k, v in json.loads(self.s("repartition") or "{}").items():
                n = (self.t.get("repartition") or {}).get(k)
                if n and k != "au" and v >= 100:
                    g.append((v, n))
        except ValueError:
            pass
        w = self.f("auto_watts")
        if w and w >= 0.3:
            v = (self.t.get("noms") or {}).get("voiture", "la voiture")
            g.append((w * 1000, v[:1].lower() + v[1:]))
        c = self.f("chauffage_watts")
        if c and c >= 100:
            g.append((c, "le chauffage"))
        return sorted(g, reverse=True)

    def conso(self, m):
        """Une période → (comment la dire, kWh, euros ou None, jours comptés, « premier jour » si la mémoire ne va pas assez loin) ; None si inconnue."""
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        auj = self.n.date()
        if m == "auj":
            k = self.f("kwh_jour")
            return ("aujourd'hui", k, None, 1, "") if k is not None else None
        if m in ("hier", "avanthier"):
            v = d.get((auj - dt.timedelta(days=1 if m == "hier" else 2)).isoformat()) or {}
            return ("hier" if m == "hier" else "avant-hier", v["kwh"], v.get("eur"), 1, "") if v.get("kwh") else None
        k = 7 if m == "semaine" else int(m[1:]) if LONG.fullmatch(m) else (auj - (auj.replace(day=1) if m == "mois" else auj.replace(month=1, day=1))).days
        G = [(j, d[j]) for i in range(k, 0, -1) for j in [(auj - dt.timedelta(days=i)).isoformat()] if (d.get(j) or {}).get("kwh")]
        if not G:
            return None
        nom = {"mois": "ce mois-ci", "annee": "cette année"}.get(m) or f"sur {k} jours"
        p = dt.date.fromisoformat(G[0][0])
        court = len(G) < k  # des jours manquent : le dire, jamais les inventer
        eur = sum(v["eur"] for _, v in G) if all(v.get("eur") for _, v in G) else None
        return nom, sum(v["kwh"] for _, v in G), eur, len(G), f"{'1er' if p.day == 1 else p.day} {MOIS[p.month - 1]}" + (f", {len(G)} jours connus" if court else "") if court else ""

    def r_electricite(self, q):
        t = q["texte"]
        f, m = self.f("facture"), self.f("facture_fin")
        euros = bool(re.search(r"\bfacture\b|\bnote\b|\bpayer?\b" + (r"|\bcout\w*|\beuros\b" if q["moments"] == ["mois"] else ""), t))
        M = [x for x in q["moments"] or [q["moment"]] if x in ("auj", "hier", "avanthier", "semaine", "mois", "annee") or LONG.fullmatch(x)]
        if not euros and (len(M) > 1 or len(M) == 1 and (M[0] in ("semaine", "mois", "annee") or LONG.fullmatch(M[0]))):
            L = [x for x in map(self.conso, M) if x]
            if len(L) < len(M):
                return None
            if len(L) == 1:
                nom, k, e, n, prem = L[0]
                return {"ess": f"{nb(k, 0)} kWh {nom}" + (f", {nb(e, 0)} €" if e else ""), "sous": f"{nb(k / n)} kWh par jour en moyenne" + (f", {nb(e / n, 2)} €, hors abonnement" if e else "") + (f". Compté depuis le {prem}" if prem else "") if n else ""}
            pr = next((x[4] for x in L if x[4]), "")
            return {"ess": liste([f"{nb(k, 1 if k < 100 else 0)} kWh {nom}" for nom, k, *_ in L]), "sous": "Hors abonnement" + (f". Compté depuis le {pr}" if pr else ""),
                    "lignes": [{"quand": re.sub(r"^(?:sur|en|depuis le début de) ", "", nom), "quoi": f"{nb(k, 1 if k < 100 else 0)} kWh" + (f", {nb(e, 2 if e < 100 else 0)} €" if e else "") + (f", soit {nb(k / n)} par jour" if n > 1 else "")} for nom, k, e, n, _ in L]}
        if q["moment"] in ("mois",) or re.search(r"\bfacture\b|\bnote\b|\bcout|\bcoute|\beuros\b|\bpayer?\b", t) and q["moment"] not in ("hier", "avanthier"):
            return {"ess": f"{nb(f, 0)} € ce mois-ci à ce jour", "sous": f"Environ {nb(m, 0)} € à la fin du mois, abonnement compris" if m else ""} if f is not None else None
        if q["moment"] in ("hier", "avanthier") or re.fullmatch(r"j\d", q["moment"]):
            f = self.fenetre(q["moment"])
            g = ((self._lire_json("jours.json", {}) if self._lire_json else {}) or {}).get(f[0].date().isoformat()) or {}
            if g.get("kwh"):
                return {"ess": f"{nb(g['kwh'])} kWh {f[2]}" + (f", {nb(g['eur'], 2)} €" if g.get("eur") else ""), "sous": f"{nb(g.get('hp', 0) / g['kwh'] * 100, 0)} % en heures pleines" + (", jour Sobriété" if g.get("edf") == "sobriete" else "")}
            if q["moment"][:1] == "j":
                return None
            p = (self.s("hier") or "").split("|")
            if len(p) < 5:
                return None
            d = dt.datetime.combine(dt.date.fromisoformat(p[0]), dt.time(12), self.tz)
            hc, hp = float(p[1]), float(p[2])
            nom = self.jour(d)
            veut = (self.n - dt.timedelta(days=1 if q["moment"] == "hier" else 2)).date()
            return {"ess": f"{maj(nom)} : {nb(hc + hp)} kWh, {nb(float(p[3]), 2)} €", "sous": (f"Le compteur n'a pas encore donné {'hier' if q['moment'] == 'hier' else 'avant-hier'}. " if d.date() != veut else "") + f"{nb(hp / (hc + hp) * 100, 0)} % en heures pleines" + (", jour Sobriété" if p[4] == "sobriete" else "")}
        if q["moment"] in ("semaine", "annee"):
            g = self.jours_gardes("kwh", "annee")
            if q["moment"] == "semaine" and len(g) >= 3:
                g = g[-7:]
                return {"ess": f"{nb(sum(v for _, v in g))} kWh sur {len(g)} jours", "sous": f"{nb(sum(v for _, v in g) / len(g))} kWh par jour en moyenne"}
            return None
        k, w = self.f("kwh_jour"), self.f("watts")
        gros = self._gros()
        ici = f"{nb(w / 1000)} kW en ce moment" if w is not None else ""
        qui = ("surtout " + liste([f"{n} ({nb(v / 1000)} kW)" for v, n in gros[:2]])) if gros else ""
        if re.search(r"\bwatts?\b|\bkilowatts?\b|\bpuissance\b|\btire", t) or "combien" not in q["marques"] and re.search(r"en ce moment|maintenant|actuel", t):
            return {"ess": ici or "Le compteur ne répond pas", "sous": maj(qui)}
        return {"ess": f"{nb(k)} kWh depuis minuit" if k is not None else "Le compteur ne répond pas", "sous": ici + (", " + qui if qui else "")}

    SITU = {"en_charge": "en charge", "chargee": "chargée", "attente": "branchée, en attente", "debranchee": "pas branchée", "deplacement": "en déplacement", "borne_hors_ligne": "borne hors ligne"}

    def r_chauffe_eau(self, q):
        w = self.f("chauffe_eau_watts")
        if w is None:
            return None
        return {"ess": f"Le chauffe-eau chauffe, environ {nb(w, 0)} W" if w > 50 else "Le chauffe-eau ne chauffe pas en ce moment", "sous": "Estimation" + (f", {self.depuis(self.dep('chauffe_eau_watts'))}" if self.dep("chauffe_eau_watts") else "")}

    script_passages = ""
    QUAND_DIT = {"auj": "aujourd'hui", "hier": "hier", "avanthier": "avant-hier", "matin": "ce matin", "soir": "ce soir", "nuit": "cette nuit"}

    def r_passages(self, q):
        """Le journal des passages aux caméras, lu par le script de la maison (gratuit, sans nouvelle analyse)."""
        if not self.script_passages:
            return None
        quand = self.QUAND_DIT.get(q["moment"]) or (JOURS[int(q["moment"][1])] if re.fullmatch(r"j\d", q["moment"]) else "")
        r = self.ha.lire("script", self.script_passages, {"texte": ("un livreur est venu" if re.search(r"livreur|facteur|factrice", q["texte"]) else "qui est passé") + (f" {quand}" if quand else "") + " ?"}) or {}
        p = [x.strip() for x in re.split(r"(?<=[.!?])\s+", str(r.get("dit") or "").strip()) if x.strip()]
        return {"ess": p[0].rstrip("."), "sous": " ".join(p[1:])} if p else None

    def r_fermeture(self, q):
        o = self._ouverts() if self.t.get("volets") else []
        p = self.s("auto_portes")
        nom = (self.t.get("noms") or {}).get("voiture", "La voiture")
        return {"ess": f"{pl(len(o), 'volet')} ouvert{'s' if len(o) > 1 else ''}" if o else "Tous les volets sont fermés", "sous": ". ".join(x for x in (f"{nom} est verrouillée" if p in ("secured", "locked", "selective_locked") else f"{nom} n'est pas verrouillée" if p else "", "Je n'ai pas de capteur sur les portes") if x), "l": "volet:tout:" if o else "volet:tout:fermer"}

    def r_voiture(self, q):
        t, nom = q["texte"], (self.t.get("noms") or {}).get("voiture", "La voiture")
        b = self.f("auto_batterie")
        b = b if b is not None else self.f("auto_batterie2")
        si, o, fin = self.s("auto_situation"), self.f("auto_objectif"), self.q(self.s("auto_fin"))
        km = self.f("auto_autonomie")
        l = "recharge::reprendre" if si == "en_charge" else "recharge::pause" if si == "attente" else ""
        aut = f"{nb(km, 0)} km d'autonomie" if km is not None else ""
        if re.search(r"\bkilometrage|\bcompteur\b|\broule|\bparcouru", t):
            k = self.f("auto_km")
            return {"ess": f"{nb(k, 0)} km au compteur" if k is not None else f"{nom} ne donne pas son kilométrage"}
        if re.search(r"\bpneus?\b|\bpression\b", t):
            P = [(n, self.f(a), self.f(c)) for n, a, c in self.t.get("pneus") or []]
            P = [(n, a, c) for n, a, c in P if a]
            if not P:
                return {"ess": f"{nom} ne donne pas la pression des pneus"}
            bas = [n for n, a, c in P if c and a < c - 10]
            return {"ess": f"Pneu {liste(bas)} à regonfler" if bas else "Les 4 pneus sont bons", "lignes": [{"quand": f"{nb(a / 100, 1)}", "quoi": f"{maj(n)}, conseillé {nb(c / 100, 1)}"} for n, a, c in P]}
        if "ou" in q["marques"]:
            p = self.s("auto_lieu")
            if p is None:
                return {"ess": f"{nom} ne donne pas sa position"}
            return {"ess": f"{nom} est à la maison" if p == "home" else f"{nom} est " + ("sur la route" if self.s("auto_trajet") == "on" else "sortie" if p == "not_home" else f"à {p}"), "sous": (f"{nb(b, 0)} % de batterie" if b is not None else "") + (f", {aut}" if aut else "")}
        if re.search(r"\bbranche|\bcable\b|\bprise\b", t) and self.s("auto_cable") is not None:
            on = self.s("auto_cable") == "on"
            return {"ess": f"Oui, {nom[:1].lower() + nom[1:]} est branchée" if on else f"Non, {nom[:1].lower() + nom[1:]} n'est pas branchée", "sous": ", ".join(x for x in (f"{nb(b, 0)} %" if b is not None else "", "en charge" if si == "en_charge" else "", f"fin {self.vers(fin)}" if si == "en_charge" and fin else "") if x), "l": l}
        if re.search(r"\bcout|\bprix\b|\bpaye|\beuros?\b", t):
            a, z, p = self.f("auto_compteur"), self.f("auto_compteur_debut"), self.f("prix")
            k = a - z if si == "en_charge" and a is not None and z is not None and a >= z else self.f("auto_derniere_kwh")
            if k is None:
                return None
            ici = si == "en_charge" and a is not None and z is not None
            return {"ess": ("Cette recharge" if ici else "La dernière recharge") + f" : {nb(k)} kWh" + (f", environ {nb(k * p, 2)} €" if p else ""), "sous": ("En cours, " if ici else "") + (f"au prix du moment, {nb(p, 4)} € le kWh" if p else ""), "l": l}
        if "depuis" in q["marques"] and si == "en_charge":
            d = self.q(self.s("auto_debut")) or self.dep("auto_situation")
            return {"ess": f"{nom} charge {self.depuis(d)}", "sous": ", ".join(x for x in (f"{nb(b, 0)} %" if b is not None else "", f"fin {self.vers(fin)}" if fin else "") if x), "l": l}
        if re.search(r"\bverrouille|\bferme|\bouverte\b|\ba cle\b", t):
            p = self.s("auto_portes")
            return {"ess": {"secured": f"{nom} est verrouillée", "locked": f"{nom} est verrouillée", "selective_locked": f"{nom} est verrouillée, sauf la porte conducteur"}.get(p, f"{nom} n'est pas verrouillée" if p else f"{nom} ne le dit pas")}
        if "autonomie" in t or re.search(r"\bkm\b|kilometres", t):
            return {"ess": aut or f"{nom} ne donne pas son autonomie", "sous": f"Batterie à {nb(b, 0)} %" if b is not None else "", "l": l}
        if self.duree_voulue(q) or "conso" in q["marques"]:
            r = self.temps("auto_situation", ("en_charge",), q["moment"], "charge", "charge", 900)
            if r is None:
                return None
            return {"ess": f"{duree(r[0])} de recharge {r[2]}" if r[0] else f"Pas de recharge {r[2]}", "sous": self.plages(r[1], si == "en_charge") if q["moment"] != "semaine" else self.semaine(r[1], ""), "l": l}
        if q["marques"] & {"quand", "reste"} or re.search(r"\bfin", t):
            if si == "en_charge" and fin:
                r = (fin - self.n).total_seconds()
                return {"ess": f"Recharge finie {self.vers(fin)}", "sous": ", ".join(x for x in (f"{nb(b, 0)} % sur {nb(o, 0)}" if b is not None and o else "", f"encore {duree(r)}" if r > 0 else "") if x), "l": l}
            if si == "chargee":
                return {"ess": f"{nom} est chargée {self.depuis(self.dep('auto_situation'))}", "sous": ", ".join(x for x in (f"{nb(b, 0)} %" if b is not None else "", aut) if x), "l": l}
        ess = f"{nom} est à {nb(b, 0)} %" if b is not None else nom
        dit = self.SITU.get(si, "")
        if b is None:
            return {"ess": f"{nom} est {dit}" if dit else f"{nom} ne répond pas", "l": l}
        sous = (f"En charge jusqu'à {nb(o, 0)} %" + (f", fin {self.vers(fin)}" if fin else "")) if si == "en_charge" and o else maj(dit)
        return {"ess": ess, "sous": ". ".join(x for x in (sous, aut) if x), "l": l}

    FAUTE = "ne répond pas"

    def _robot(self, i):
        """(ce qu'il fait en une phrase, détail, en route)"""
        k, nom, _, vac, pre, est, _ = self.t["robots"][i]
        st, e = self.s(vac), (self.s(est) or "") if est else ""
        p = e.split("|")
        pct, fin = (int(float(p[0])), dt.datetime.fromtimestamp(float(p[1]), self.tz)) if len(p) >= 2 and p[1].strip() else (None, None)
        piece = self.s(pre + "current_room") or ""
        err = self.s(pre + "error")
        if err not in (None, "no_error"):
            return f"Le {nom} a un souci", str(self.a(pre + "error", "description") or "").strip() or f"Message : {err}", True
        if st == "cleaning" or pct is not None and st not in ("paused", "returning"):
            d = [f"{pct} %" if pct else "", f"fin {self.vers(fin)}" if fin and fin > self.n else ""]
            return f"Le {nom} nettoie" + (f", {piece[:1].lower() + piece[1:]}" if piece else ""), ", ".join(x for x in d if x), True
        if st == "returning":
            return f"Le {nom} rentre à sa base", "", True
        if st == "paused":
            return f"Le {nom} est en pause", (f"À {pct} %" if pct else ""), True
        if st is None:
            return f"Le {nom} ne répond pas", "", False
        return f"Le {nom} est à sa base", "", False

    def _passages(self, i=None):
        noms = {"rdc": ("rdc",), "1er": ("1er",), "m1": ("m1", "garage")}
        R = self.t.get("robots") or []
        return [(a, b, x, n) for ty, n, a, b, x in self.journal("R") if i is None or n.lower() in noms.get(R[i][0], (R[i][0],))]

    @staticmethod
    def mode(x):
        """« Aspi+serp. · Cuisine · 2 passages » → « Aspiration et serpillière, 2 passages »."""
        p = [y.strip() for y in x.split("·")]
        m = {"aspi": "Aspiration", "aspi+serp.": "Aspiration et serpillière", "approf.": "Nettoyage intense", "serp.": "Serpillière"}.get(p[0].lower(), p[0])
        return m + "".join(", " + y for y in p[1:] if "passage" in y)

    @staticmethod
    def piece(x):
        p = [y.strip() for y in x.split("·")]
        return ", " + p[1][:1].lower() + p[1][1:] if len(p) > 1 and "passage" not in p[1] else ""

    def r_robots(self, q):
        R = self.t.get("robots") or []
        t = q["texte"]
        idx = q["robots"] or [i for i in range(len(R)) if R[i][0] != "m1"]
        vus = {i: self._robot(i) for i in idx}
        actifs = [i for i in idx if vus[i][2]]
        un = lambda L: f"robot:{R[L[0]][0]}:" if len(L) == 1 else "robot:maison:" if L else ""
        l = un([i for i in actifs if self.s(R[i][3]) in ("cleaning", "paused")])
        if q.get("pieces") and not actifs or q.get("pieces") and q["marques"] & {"quand", "dernier"}:  # une pièce : quand a-t-elle été faite ?
            out = []
            for nom, _, j, _ in (self.t["pieces"][k] for k in q["pieces"][:3]):
                P = [p for p in self._passages() if re.search(r"(?:^|[·,+] ?|\b)" + re.escape(plat(j)) + r"\b", plat(re.sub(r"^[^·]*·", "", p[2])))]
                out.append((nom, P[-1] if P else None))
            nom, p = out[0]
            ess = f"{nom} : pas de passage depuis hier soir" if not p else f"{nom} : en cours, {self.depuis(p[0])}" if not p[1] else f"{nom} : dernier passage {self.le(p[1])}"
            court = len(t.split()) <= 5 and not q["marques"] and not re.search(r"\bfaite?\b|\bpass|\bnettoyee?\b|\baspiree?\b|\blavee?\b|\bpropre\b", t)  # « aspirateur cuisine »
            art = lambda n: re.sub(r"^(?:Ta chambre)$", "notre chambre", n) if n == "Ta chambre" else ("l'" if n[0] in "EÉ" else "le " if n in ("Salon", "Couloir", "Bureau") else "les " if n.endswith("ttes") else "la ") + n[:1].lower() + n[1:]
            if court and len(out) == 1 and not actifs:
                return {"ess": ess, "sous": self.mode(p[2]) if p else "", "choix": [f"Aspire {art(nom)}", f"Nettoie {art(nom)}"]}
            return {"ess": ess, "sous": ". ".join([self.mode(p[2])] if p and len(out) == 1 else [f"{n} : " + (self.le(x[1] or x[0]) if x else "rien depuis hier soir") for n, x in out[1:]]), "l": l}
        if re.search(r"\bsacs?\b", t):
            P = [i for i in (q["robots"] or range(len(R))) if self.s(R[i][4] + "dust_bag_status") not in (None, "installed", "unavailable", "normal", "ok") or "sac" in str(self.a(R[i][4] + "error", "description") or "").lower()]
            return {"ess": f"Sac à changer : {liste([R[i][1] for i in P])}" if P else "Aucun sac signalé plein"}
        if re.search(r"\b(?:quoi|quelles? pieces?|qu est ce qu)\b", t) and re.search(r"\b(?:nettoye|aspire|lave|fait|passe)", t) and q["moment"] in ("", "auj", "matin", "nuit"):
            P = [p for p in self._passages(idx[0] if len(q["robots"]) == 1 else None) if (p[0] or p[1]).date() == self.n.date()]
            L = [{"quand": f"{(p[0] or p[1]):%H:%M}", "quoi": maj((self.piece(p[2]).strip(", ") or "Tout")) + ", " + self.mode(p[2])[:1].lower() + self.mode(p[2])[1:]} for p in P]
            return {"ess": f"{pl(len(L), 'passage')} aujourd'hui" if L else "Aucun robot n'est passé aujourd'hui", "lignes": L[-8:], "l": l}
        if re.search(r"\b(?:filtres?|brosses?|usure|entretien|serpillieres?|changer|eau)\b", t):
            L, bas = [], []
            for i in idx if q["robots"] else range(len(R)):
                pre = R[i][4]
                for c, n in (("filter_left", "filtre"), ("main_brush_left", "brosse principale"), ("side_brush_left", "brosse latérale"), ("sensor_dirty_left", "capteurs"), ("wheel_dirty_left", "roues")):
                    v = self.f(pre + c)
                    if v is not None:
                        L.append((v, f"{maj(n)}, {R[i][1]}"))
                        if v <= 20:
                            bas.append(f"{n} du {R[i][1]}".replace("du robot du ", "du robot du "))
                for c, n in (("dust_bag_status", "sac à poussière"), ("clean_water_tank_status", "eau propre"), ("dirty_water_tank_status", "eau sale")):
                    v = self.s(pre + c)
                    if v and v not in ("installed", "unavailable", "normal", "ok"):
                        bas.append(f"{n} du {R[i][1]}")
            L.sort()
            return {"ess": f"À faire : {liste(bas)}" if bas else "Aucun entretien urgent", "lignes": [{"quand": f"{nb(v, 0)} %", "quoi": n} for v, n in L[:5]]} if L else None
        if "batterie" in t:
            return {"ess": ", ".join(f"{R[i][1]} : {nb(self.f(R[i][4] + 'battery_level') or 0, 0)} %" for i in idx).replace("robot", "Robot", 1)}
        if q["moment"] in ("mois", "annee") or LONG.fullmatch(q["moment"]):
            g = self.jours_gardes("robots", q["moment"])
            return {"ess": f"{duree(sum(sum(v.values()) for _, v in g))} de ménage en {pl(len(g), 'jour')}", "l": l} if g else None
        if self.duree_voulue(q) or "combien" in q["marques"] and re.search(r"passages?|tourne", t):
            f = self.fenetre(q["moment"])
            if not f:
                return None
            D = []
            for i in q["robots"] or range(len(R)):  # la durée = le temps à nettoyer ; un passage = tout ce qui se suit à moins de 20 min (lavages compris)
                s = self.segs(R[i][3], ("cleaning",), f[0], f[1], 0)
                pas = []
                for a, b, _ in s:
                    if pas and (a - pas[-1][1]).total_seconds() < 1200:
                        pas[-1][1] = b
                    else:
                        pas.append([a, b, ""])
                if self.somme(s) >= 60:
                    D.append((i, self.somme(s), pas))
            if not D:
                return {"ess": f"Pas de robot {f[2]}", "l": l}
            dit = lambda i, s, p: f"{re.sub("^robot (?:du |de l')", '', R[i][1])} : {duree(s)} en {pl(len(p), 'fois', '')}"
            return {"ess": f"{duree(sum(x[1] for x in D))} de ménage {f[2]}", "sous": maj(", ".join(dit(*x) for x in D)) if len(D) > 1 else maj(f"{R[D[0][0]][1]}, en {pl(len(D[0][2]), 'fois', '')}"), "l": l}
        if actifs:
            i = actifs[0]
            ess, d, _ = vus[i]
            if q["marques"] & {"quand", "reste"} and "fin " in d:
                ess, d = maj(d.split(", ")[-1]), ess + (", " + d.split(", ")[0] if len(d.split(", ")) > 1 else "")
            sous = [maj(d)] + [vus[j][0] for j in idx if j != i and (vus[j][2] or q["robots"])]
            return {"ess": ess, "sous": ". ".join(x for x in sous if x), "l": l}
        P = self._passages(idx[0] if len(idx) == 1 else None)
        der = f"Dernier passage {self.le(P[-1][1] or P[-1][0])}{self.piece(P[-1][2])}" if P else ""
        if "probleme" in q["marques"]:
            return {"ess": "Aucun souci avec les robots" if len(idx) > 1 else f"Aucun souci avec le {R[idx[0]][1]}", "sous": der}
        if q["marques"] & {"quand", "reste"} and re.search(r"\bfini|\btermin|@reste", t) or "reste" in q["marques"]:
            return {"ess": "Aucun robot en route", "sous": der}
        if q["marques"] & {"dernier", "quand"} and P:
            return {"ess": der, "sous": self.mode(P[-1][2])}
        muets = [i for i in idx if self.s(R[i][3]) is None]
        ess = vus[idx[0]][0] if len(idx) == 1 else (f"{maj(liste(['le ' + R[i][1] for i in muets]))} ne répond{'ent' if len(muets) > 1 else ''} pas" if muets else "Les robots sont à leur base")
        return {"ess": ess, "sous": der}

    def r_volets(self, q):
        V = self.t.get("volets") or []
        idx = q["volets"] or [i for i, v in enumerate(V) if not q.get("etages") or v[4] in q["etages"]]
        S = {i: (self.s(V[i][3]), self.a(V[i][3], "current_position")) for i in idx}
        if len(idx) == 1:
            i = idx[0]
            s, p = S[i]
            nom = f"Le volet {self.du(V[i][1])}"
            dit = {"closed": "est fermé", "opening": "s'ouvre", "closing": "se ferme", "open": "est ouvert"}.get(s)
            return {"ess": f"{nom} {dit or 'ne répond pas'}" + (f" à {p} %" if s == "open" and p is not None and p < 100 else ""), "sous": maj(self.depuis(self.dep(V[i][3]))) if dit else "", "l": f"volet:{V[i][0]}:"}
        ou = [i for i in idx if S[i][0] in ("open", "opening")]
        fe = [i for i in idx if S[i][0] in ("closed", "closing")]
        mu = [i for i in idx if S[i][0] is None]
        base = "tout" if not q.get("etages") or len(q["etages"]) > 1 else q["etages"][0]
        ens = {"tout": "Tous les volets", "rdc": "Les volets du bas", "etage": "Les volets de l'étage"}[base]
        noms = lambda L: liste([V[i][1] for i in L])
        if not fe and not mu:
            ess, sous = f"{ens} sont ouverts", ""
            part = [i for i in ou if S[i][1] is not None and S[i][1] < 95]
            if part:
                sous = "Pas en grand : " + liste([f"{V[i][1]} ({S[i][1]} %)" for i in part])
        elif not ou and not mu:
            ess, sous = f"{ens} sont fermés", ""
        else:
            ess = f"{pl(len(ou), 'volet')} ouvert{'s' if len(ou) > 1 else ''}, {len(fe)} fermé{'s' if len(fe) > 1 else ''}"
            sous = (f"Fermé{'s' if len(fe) > 1 else ''} : {noms(fe)}" if fe and len(fe) <= len(ou) else f"Ouvert{'s' if len(ou) > 1 else ''} : {noms(ou)}" if ou else "") + (f". Ne répond pas : {noms(mu)}" if mu else "")
        p = (self.a("pauses", "paused") or {}).get(((self.t.get("retenir") or {}).get("volets") or ["", [""]])[1][0])
        if self.s("volets_auto") == "off":
            sous = (sous + ". " if sous else "") + "Les volets automatiques sont coupés"
        elif p and self.q(p.get("resume_at")):
            sous = (sous + ". " if sous else "") + "Les volets automatiques sont en pause jusqu'à " + self.moment(self.q(p.get("resume_at")))
        return {"ess": ess, "sous": sous, "l": f"volet:{base}:"}

    def r_four(self, q):
        on = self.s("four") == "on"
        if self.duree_voulue(q):
            r = self.temps("four", ("on",), q["moment"], "four", "four")
            return r and {"ess": f"{duree(r[0])} de four {r[2]}" if r[0] else f"Pas de four {r[2]}", "sous": self.plages(r[1], on)}
        if not on:
            return {"ess": "Le four est éteint", "sous": f"{maj(self.depuis(self.dep('four')))}" if self.dep("four") else ""}
        c, r = self.f("four_consigne"), self.f("four_reste")
        return {"ess": f"Le four est allumé {self.depuis(self.dep('four'))}", "sous": ". ".join(x for x in (f"Réglé à {nb(c, 0)}°" if c else "", f"encore {duree(r * 60)}" if r else "") if x)}

    def r_linge(self, q):
        st, fin = self.s("linge"), self.q(self.s("linge_fin"))
        t = q["texte"]
        if "tambour" in t:
            k = self.f("linge_tambour")
            return {"ess": f"Nettoyage du tambour dans {pl(int(k), 'cycle')}"} if k is not None else None
        if q["marques"] & {"combien", "total"} and not q["marques"] & {"reste"} or q["moment"] in ("hier", "semaine"):
            f = self.fenetre(q["moment"])
            if not f:
                return None
            s = self.segs("linge", ("run",), f[0], f[1], 1800)
            return {"ess": f"{pl(len(s), 'lessive')} {f[2]}" if s else f"Pas de lessive {f[2]}", "sous": self.plages(s, st == "run") if len(s) <= 3 and q["moment"] != "semaine" else ""}
        if st == "run":
            return {"ess": f"Le lave-linge tourne, fini {self.vers(fin)}" if fin else "Le lave-linge tourne", "sous": f"Encore {duree((fin - self.n).total_seconds())}" if fin and fin > self.n else ""}
        d = self.q(self.a("linge_fini", "last_triggered"))
        return {"ess": "Le lave-linge est en pause" if st == "pause" else "Le lave-linge est arrêté", "sous": f"Dernière machine finie {self.le(d)}" if d else ""}

    def r_reveil(self, q):
        on, h = self.s("reveil") == "on", (self.s("reveil_heure") or "")[:5]
        J = [j for j, e in zip(JOURS, self.t.get("reveil_jours") or []) if self.s(e) == "on"]
        quand = "tous les jours" if len(J) == 7 else "du lundi au vendredi" if J == list(JOURS[:5]) else liste(J)
        if not on:
            f = self.revient("reveil")
            return {"ess": "Le réveil est coupé" + (" cette fois" if f else ""), "sous": f"Il se remet seul {self.jour(f)} à {f:%H:%M}, réglé à {h}" if f else f"Il était réglé à {h}" + (f", {quand}" if J else "") if h else ""}
        if not J:
            return {"ess": f"Réveil à {h}, mais aucun jour n'est coché"}
        p = next(d for d in (self.n + dt.timedelta(days=k) for k in range(8)) if JOURS[d.weekday()] in J and (d.date() > self.n.date() or f"{self.n:%H:%M}" < h))
        return {"ess": f"Prochain réveil {self.jour(p)} à {h}", "sous": maj(quand)}

    def revient(self, quoi):
        """Quand ce qui a été coupé « cette fois » se remet seul, si c'est encore à venir."""
        try:
            f = self.q((self._retours() or {}).get(quoi))
        except Exception:
            f = None
        return f if f and f > self.n else None

    def r_minuteur(self, q):
        L = []
        for t, i in self.t.get("minuteurs") or []:
            f = self.q(self.a(t, "finishes_at")) if self.s(t) == "active" else None
            if f:
                L.append((f, (self.s(i) or "").split("|")[0].strip()))
        L.sort()
        return {"ess": f"Minuteur{' ' + L[0][1] if L[0][1] else ''} : encore {duree((L[0][0] - self.n).total_seconds())}, jusqu'à {L[0][0]:%H:%M}", "sous": f"{len(L)} minuteurs en tout" if len(L) > 1 else ""} if L else {"ess": "Aucun minuteur en cours"}

    PLUS = re.compile(r"^(?:tu peux )?(?:ajoute[rz]?|rajoute[rz]?|mets?|donne[rz]?|rallonge[rz]?|prolonge[rz]?)\b.*\b(?:minutes?|mins?|temps|encore|un peu)\b.*\b(?:minuteur|timer)|^(?:rallonge|prolonge|augmente)[rz]?\b.*\b(?:minuteur|timer)")

    def minuteur_plus(self, texte):
        """« ajoute 5 minutes au minuteur » : la carte du minuteur en cours, avec son bouton « +5 min »."""
        if not self.PLUS.search(plat(texte)):
            return None
        L = []
        for k, (t, i) in enumerate(self.t.get("minuteurs") or [], 1):
            f = self.q(self.a(t, "finishes_at")) if self.s(t) == "active" else None
            if f:
                L.append((f, k, (self.s(i) or "").split("|")[0].strip(), self.dep(t)))
        if not L:
            return self.forme({"ess": "Aucun minuteur en cours"}, {})
        f, k, nom, d = min(L, key=lambda x: x[0])
        rep = self.forme({"ess": f"Minuteur{' ' + nom if nom else ''} jusqu'à {f:%H:%M}", "sous": "Touche « +5 min »"}, {})
        rep["maison"] = {"genre": "minuteur", "n": f"m{k}", "nom": nom, "fin": f.isoformat(), **({"depuis": d.isoformat()} if d else {})}
        return rep

    def r_musique(self, q):
        P = [(k, dit, ma) for k, dit, ma, _ in self.t.get("lecteurs") or [] if self.s(ma) == "playing" and self.a(ma, "app_id") == "music_assistant"]
        t = q["texte"]
        if re.search(r"\b(?:son|volume|fort)\b", t):
            V = [(dit, self.a(e, "volume_level")) for _, dit, ma, e in self.t.get("lecteurs") or [] for e in [e if self.s(e) is not None else ma]]
            V = [(d, v) for d, v in V if isinstance(v, (int, float))]
            return {"ess": ", ".join(f"{nb(v * 100, 0)} % {d}" for d, v in V)} if V else None
        if self.duree_voulue(q):
            f = self.fenetre(q["moment"])
            if not f:
                return None
            if f[0].hour == 0 and (q["moment"] in ("", "auj", "hier", "avanthier") or q["moment"][:1] == "j"):
                tot = self.jour_compte(f[0], f[1], False)["musique"]
            else:
                tot = sum(v for d, v in self.jours_gardes("musique", "annee")[-6:]) + self.jour_compte(self.n.replace(hour=0, minute=0, second=0, microsecond=0), self.n, False)["musique"]
            return {"ess": f"{duree(tot)} de musique {f[2]}" if tot else f"Pas de musique {f[2]}"}
        if not P:
            der = next((x for x in sorted(((self.dep(ma), ma) for _, _, ma, _ in self.t.get("lecteurs") or [] if self.a(ma, "media_title")), key=lambda x: x[0] or self.n, reverse=True)), None)
            ou = next((d for i, d in ((i, d) for i in q["lieux"] for d in [str((self.t.get("lieux") or [[""]])[i][0])]) if d in [x[1] for x in self.t.get("lecteurs") or []]), "") if q.get("lieux") else ""
            return dict({"ess": "Pas de musique en ce moment", "sous": f"La dernière : {self.a(der[1], 'media_artist')}, {self.a(der[1], 'media_title')}" if der and self.a(der[1], "media_artist") else ""},
                        **({"choix": ["Joue mes coups de cœur" + {"au bureau": " dans le bureau"}.get(ou, " " + ou if ou else "")]} if len(t.split()) <= 3 and not q["marques"] else {}))
        ma = P[0][2]
        art, tit = self.a(ma, "media_artist"), self.a(ma, "media_title")
        ou = "partout" if len(P) == len(self.t.get("lecteurs") or []) else liste([d for _, d, _ in P])
        v = self.a(ma, "volume_level")
        return {"ess": ", ".join(x for x in (art, tit) if x) or "La musique joue", "sous": maj(ou) + (f", à {nb(v * 100, 0)} %" if isinstance(v, (int, float)) else ""), "musique": P[0][0] if len(P) == 1 else "partout"}

    def r_cameras(self, q):
        j = self.q(self.s("cameras_silence"))
        if j and j > self.n:
            return {"ess": f"Alertes des caméras en silence jusqu'à {self.h(j)}", "l": "cameras::1h"}
        c = self.s("cameras") or ""
        return {"ess": "Alertes des caméras actives", "sous": c if c else "", "l": "cameras::reactiver"}

    def r_detecteurs(self, q):
        D = [(n, (self.E.get(e) or {}).get("state")) for n, e in self.t.get("detecteurs") or []]
        on, mu = [n for n, s in D if s == "on"], [n for n, s in D if s not in ("on", "off")]
        return {"ess": f"ALERTE : {liste(on)}" if on else f"{maj(liste(mu))} : pas de réponse" if mu else f"Les {len(D)} détecteurs veillent, rien à signaler", "sous": maj(liste([n for n, _ in D])) if not on and not mu else ""} if D else None

    def r_colis(self, q):
        e = self.id("colis")
        r = self.ha.lire("todo", "get_items", {"entity_id": e, "status": ["needs_action"]}) or {}
        L = []
        for i in (r.get(e) or {}).get("items") or []:
            try:
                d = json.loads(i.get("description") or "{}")
            except ValueError:
                d = {}
            L.append(d)
        if not L:
            k, p = self.f("colis_attendus"), self.q(self.s("colis_prochain"))
            if k:  # annoncés par les marchands, pas encore en route
                return {"ess": f"{pl(int(k), 'colis', '')} en préparation", "sous": f"Prochaine livraison prévue {self.jour(p)}" if p and p > self.n else ""}
            return {"ess": "Aucun colis attendu"}
        ET = {"route": "en route", "tournee": "en livraison aujourd'hui", "livre": "livré, à récupérer", "locker": "à retirer", "rate": "livraison ratée"}
        L.sort(key=lambda d: ("rate", "tournee", "livre", "locker", "route").index(d.get("etat")) if d.get("etat") in ("rate", "tournee", "livre", "locker", "route") else 9)
        def quand(d):
            x = self.q(d.get("j")) if re.match(r"\d{4}-", str(d.get("j") or "")) else None
            return self.jour(x) if x else ""
        return {"ess": pl(len(L), "colis", "") + (" en route" if all(d.get("etat") == "route" for d in L) else ""),
                "lignes": [{"quand": "", "quoi": ", ".join(x for x in (str(d.get("exp") or d.get("de") or "Colis"), ET.get(d.get("etat"), ""), quand(d)) if x)} for d in L[:8]]}

    # -- la liste de courses : Drive ou Biocoop comme sur la carte Courses (« pour cette fois », sinon le magasin habituel du mot)
    @staticmethod
    def _cles(nom):
        t = unicodedata.normalize("NFD", str(nom or "").lower().replace("œ", "oe"))
        t = re.sub(r"\([^)]*\)", " ", "".join(c for c in t if unicodedata.category(c) != "Mn"))
        return [re.sub(r"[sx]$", "", m) if len(m) > 3 else m for m in re.split(r"[^a-z0-9]+", t) if m]

    @staticmethod
    def _contient(mots, cle):
        return bool(cle) and any(mots[i:i + len(cle)] == cle for i in range(len(mots) - len(cle) + 1))

    def _carte(self):
        """Les mots Biocoop et Drive de la carte Courses, lus dans le tableau de la maison (gardés une heure) : rien n'est recopié ici."""
        if time.time() - self._regles.get("carte_le", 0) > 3600 and self._demander and self.t.get("carte_courses"):
            chemin, genre = self.t["carte_courses"]

            def cherche(o):
                if isinstance(o, dict):
                    if genre in str(o.get("type") or ""):
                        return o
                    o = list(o.values())
                for v in o if isinstance(o, list) else []:
                    x = cherche(v) if isinstance(v, (dict, list)) else None
                    if x:
                        return x
                return None
            try:
                c = cherche(self._demander([{"type": "lovelace/config", "url_path": chemin}])[0] or {}) or {}
                self._regles["carte"] = [[self._cles(m) for b in c.get(k) or [] for m in (b if isinstance(b, list) else b.get("m") or [])] for k in ("biocoop", "ub")]
                self._regles["carte_le"] = time.time()
            except Exception as ex:
                self.log("savoir : carte Courses illisible :", ex)
        return self._regles.get("carte") or [[], []]

    def magasin(self, nom, precision=""):
        for x in str(precision or "").split("·"):  # 0.83.0 : ce qui est écrit sur l'article passe avant tout
            if re.fullmatch(r"biocoop|drive", x.strip(), re.I):
                return x.strip()[0].upper()
        try:
            h = self.habituel(nom) if self.habituel else ""
        except Exception as ex:
            self.log("savoir : magasin habituel illisible :", ex)
            h = ""
        if h in ("B", "D"):
            return h
        t = self._cles(nom)
        lb, ld = (max((len(k) for k in L if self._contient(t, k)), default=0) for L in self._carte())
        return "B" if lb and lb >= ld else "D"

    def r_courses(self, q):
        e = self.id("courses")
        L = ((self.ha.lire("todo", "get_items", {"entity_id": e, "status": ["needs_action"]}) or {}).get(e) or {}).get("items") or []
        L = [((i.get("summary") or "").strip(), i.get("description") or "") for i in L if (i.get("summary") or "").strip()]
        ou = {"D": "au Drive", "B": "à Biocoop"}
        deux = "biocoop" in q["texte"] and "drive" in q["texte"]  # 0.44.0 : les deux magasins nommés : un bloc chacun
        veut = "" if deux else "B" if "biocoop" in q["texte"] else "D" if "drive" in q["texte"] else ""
        art = q.get("article")
        if art:
            art = re.sub(r"^(?:des?|du|la|les?|l'|d')\s+", "", art.replace("-", " "), flags=re.I).strip()
            k = self._cles(art)
            T = [(n, d) for n, d in L if self._contient(self._cles(n), k) or self._contient(k, self._cles(n))]
            if T:
                n, d = T[0]
                m = self.magasin(n, d)
                det = [x.strip() for x in d.split("·") if x.strip() and not re.match(r"(?:choix|pour) ", x.strip()) and x.strip().lower() not in ("biocoop", "drive")]
                return {"ess": f"Oui, {n[:1].lower() + n[1:]} : dans ta liste, {ou[m]}", "sous": (f"Pas {ou[veut]} : range-le dans Courses si tu veux" if veut and veut != m else "") or ", ".join(det[:2])}
            return {"ess": f"Non, pas de {art.lower()} dans ta liste", "bouton": f"Ajouter {art.lower()}", "action": {"type": "courses_ajouter", "titre": maj(art), "quand": "", "cible": {"B": "Biocoop", "D": "Drive"}.get(veut, "Maison")}}
        P = {"D": [], "B": []}
        for n, d in L:
            P[self.magasin(n, d)].append(n)
        if veut:
            return {"ess": f"{pl(len(P[veut]), 'article')} {ou[veut]}" if P[veut] else f"Rien {ou[veut]}", "sous": ", ".join(P[veut])}
        if deux and L:
            return {"ess": f"{pl(len(P['D']), 'article')} {ou['D']}, {len(P['B'])} {ou['B']}", "rappels": {"type": "listes"},
                    "lignes": [{"quand": a, "quoi": ", ".join(P[k]) or "Rien"} for k, a in (("D", "Drive"), ("B", "Biocoop"))]}
        return {"ess": f"{pl(len(L), 'article')} dans ta liste : {len(P['D'])} au Drive, {len(P['B'])} à Biocoop" if L else "Ta liste de courses est vide",
                "lignes": [{"quand": "", "quoi": f"{a} : {', '.join(P[k])}"} for k, a in (("D", "Drive"), ("B", "Biocoop")) if P[k]]}

    def r_drive(self, q):
        e = self.id("rappels")
        L = ((self.ha.lire("todo", "get_items", {"entity_id": e, "status": ["needs_action"]}) or {}).get(e) or {}).get("items") or []
        D = sorted(d for d in (self.q(i.get("due")) for i in L if "drive" in plat(i.get("summary")) and re.search(r"\brecup|\bretrait|\bchercher", plat(i.get("summary")))) if d and d > self.n - dt.timedelta(hours=3))
        if not D:
            return {"ess": "Pas de retrait de Drive prévu"}
        c = self.s("drive_creneau")
        return {"ess": f"Drive {self.jour(D[0])} à {D[0]:%H:%M}", "sous": f"Créneau de {c}" if c else ""}

    def r_imprimante(self, q):
        s, n, c = self.s("imprimante"), self.f("imprimante_noir"), self.f("imprimante_couleur")
        encre = f"Encre : noir {nb(n, 0)} %, couleur {nb(c, 0)} %" if n is not None and c is not None else ""
        if re.search(r"\bpages\b|\bimprimees\b", q["texte"]):
            p = self.f("imprimante_pages")
            return {"ess": f"{nb(p, 0)} pages imprimées en tout"} if p is not None else None
        if re.search(r"\bencres?\b|\bcartouches?\b|\bcouleur\b|\bnoir", q["texte"]) and encre:
            return {"ess": encre, "sous": ""}
        return {"ess": {"tray_empty": "L'imprimante est prête", "idle": "L'imprimante est prête", "printing": "L'imprimante imprime"}.get(s, "L'imprimante est éteinte ou ne répond pas" if not s else f"Imprimante : {s}"), "sous": encre}

    def r_piles(self, q):
        L = sorted((self.f(e), n) for n, e in self.t.get("piles") or [] if self.f(e) is not None)
        if not L:
            return None
        for mot in ("montre", "telephone", "dehors", "garage", "cave"):
            if re.search(r"\b" + mot, q["texte"]):
                x = next((x for x in L if mot in plat(x[1])), None)
                return {"ess": f"{maj(x[1])} : {nb(x[0], 0)} %"} if x else None
        bas = [x for x in L if x[0] <= 20]
        return {"ess": f"À changer ou recharger : {liste([n for _, n in bas])}" if bas else "Toutes les piles vont bien", "lignes": [{"quand": f"{nb(v, 0)} %", "quoi": maj(n)} for v, n in L[:5]]}

    def r_internet(self, q):
        ok = (self.E.get(self.id("internet")) or {}).get("state")
        m = re.match(r"^(\d\d/\d\d) · (\d\d:\d\d) → (\d\d:\d\d)(?: · (.+))?$", self.s("internet_coupure") or "")
        return {"ess": "Internet marche" if ok == "on" else "Internet est coupé" if ok == "off" else "La box ne répond pas", "sous": f"Dernière coupure le {m[1]}, de {m[2]} à {m[3]}" if m else ""}

    def pi4(self, t):
        """0.81.0 : le Pi 4, celui de SkyShield : sa température et son état, que la maison reçoit de lui. Sans nouvelles, il le dit, jamais « tout va bien »."""
        if not re.search(r"\bpi ?4\b|\braspberry(?: pi)? 4\b|\bsky ?shield\b", t):
            return None
        d, e, ph = self.f("pi4"), self.s("skyshield"), self.a("skyshield", "phrase")
        deg = f"{nb(d, 0)}°" if d is not None else ""
        if re.search(r"\btemperature\b|\bchau(?:ffe|de?)\b|\bdegres\b|\bcombien\b", t):
            return {"ess": f"Le Pi 4 est à {deg}", "infos": ["C'est trop chaud, il lui faut de l'air" if d >= 65 else "C'est normal"]} if deg else {"ess": "Le Pi 4 ne donne pas sa température en ce moment"}
        if e is None:
            return {"ess": "Je n'ai pas de nouvelles de SkyShield"}
        return {"ess": ph or {"actif": "SkyShield veille", "muet": "Le Pi 4 ne répond pas"}.get(e, "SkyShield demande ton attention"), "infos": [f"Le Pi 4 est à {deg}"] if deg and e != "muet" else []}

    def r_systeme(self, q):
        if x := self.pi4(q["texte"]):
            return x
        m, d, l, p, sv = self.f("memoire"), self.f("disque"), self.f("disque_libre"), self.f("processeur"), self.q(self.s("sauvegarde"))
        t = q["texte"]
        s = f"Dernière sauvegarde réussie {self.le(sv)}" if sv else ""
        if "sauvegarde" in t:
            return {"ess": s} if s else None
        bouts = [f"mémoire {nb(m, 0)} %" if m is not None else "", f"disque {nb(d, 0)} %" + (f" ({nb(l, 0)} Go libres)" if l and re.search(r"disque|place|espace", t) else "") if d is not None else "", f"processeur {nb(p, 0)}°" if p is not None else ""]
        souci = [x for x, k in ((m, 85), (d, 85), (p, 75)) if x is not None and x > k]
        return {"ess": "La maison est chargée" if souci else "Tout va bien côté système", "sous": maj(", ".join(x for x in bouts if x)) + (". " + s if s else "")}

    def _evenements(self, role, jours):
        e = self.id(role)
        r = (self.ha.lire("calendar", "get_events", {"entity_id": e, "duration": {"days": jours}}) or {}).get(e) or {}
        return [(self.q(x.get("start") if "T" in str(x.get("start")) else str(x.get("start")) + "T00:00:00"), self.q(x.get("end") if "T" in str(x.get("end")) else str(x.get("end")) + "T00:00:00"), x.get("summary") or "", x.get("description") or "") for x in r.get("events") or []]

    def r_anniversaires(self, q):
        L = [(a, re.sub(r"^\s*anniv(?:ersaire)?\s+(?:de |d')?", "", s, flags=re.I)) for a, _, s, _ in self._evenements("anniversaires", 60) if a and a.date() >= self.n.date()]
        if q["moment"] == "mois":
            L = [x for x in L if x[0].month == self.n.month]
        if not L:
            return {"ess": "Aucun anniversaire dans les 2 mois"}
        a, s = L[0]
        return {"ess": f"Prochain anniversaire : {s}, " + (self.jour(a) if (a.date() - self.n.date()).days < 2 else f"{JOURS[a.weekday()]} {'1er' if a.day == 1 else a.day} {MOIS[a.month - 1]}"), "lignes": [{"quand": f"{JOURS[a.weekday()][:3]}. {a.day}/{a.month:02d}", "quoi": maj(s)} for a, s in L[1:5]]}

    def r_vacances(self, q):
        L = [x for x in self._evenements("vacances", 200) if x[1] and x[1] > self.n]
        if not L:
            return None
        L.sort()
        a, b, s, _ = L[0]
        fin = b - dt.timedelta(days=1)
        d = lambda x: f"{JOURS[x.weekday()]} {'1er' if x.day == 1 else x.day} {MOIS[x.month - 1]}"
        ecole = re.search(r"\becole\b|\breprend|\brentree|\breprise", q["texte"])
        if a <= self.n:
            suite = f"Puis {L[1][2][:1].lower() + L[1][2][1:]}, le {d(L[1][0])}" if len(L) > 1 else ""
            return {"ess": f"L'école reprend {d(b)}" if ecole else f"{s} jusqu'au {d(fin)}", "sous": suite if not ecole else f"{s} jusqu'au {d(fin)}"}
        return {"ess": f"{s} : du {d(a)} au {d(fin)}", "sous": f"Dans {pl((a.date() - self.n.date()).days, 'jour')}"}

    def r_tondeuse(self, q):
        if self.s("tondeuse_hiver") == "on" or not any(e.startswith("lawn_mower.") for e in self.E):
            return {"ess": "La tondeuse est rangée pour l'hiver", "sous": "Elle revient au printemps"}
        e = next(e for e in self.E if e.startswith("lawn_mower."))
        return {"ess": {"mowing": "La tondeuse tond", "docked": "La tondeuse est à sa base", "returning": "La tondeuse rentre", "paused": "La tondeuse est en pause"}.get(self.s(e), "La tondeuse ne répond pas"), "sous": maj(self.depuis(self.dep(e)))}

    def r_invite(self, q):
        on, f = self.s("invite") == "on", self.q(self.s("invite_fin"))
        return {"ess": "Le mode invité est allumé" + (f", jusqu'à {self.h(f)}" if on and f and f > self.n else "") if on else "Le mode invité est éteint", "sous": "" if on else "Il s'allume dans l'accueil de la maison"}

    def moment(self, d):
        """« 23:00 », « demain 12:00 »."""
        j = self.jour(d)
        return ("" if j == "aujourd'hui" else j + " ") + f"{d:%H:%M}"

    def r_pauses(self, q):
        p, c = dict(self.a("pauses", "paused") or {}), dict(self.a("pauses", "scheduled") or {})
        L = []
        for k, (nom, ents) in sorted((self.t.get("retenir") or {}).items(), key=lambda x: -len(x[1][1])):  # un groupe entier d'abord (« les robots »)
            for D, avant in ((p, False), (c, True)):
                x = [D[e] for e in ents if e in D and self.s(e) != "zz"]
                if x and len(x) == len([e for e in ents if e in D or self.s(e) == "on"]) and (len(x) == len(ents) or len(ents) == 1 or len(x) > 1):
                    f, d = self.q(x[0].get("resume_at")), self.q(x[0].get("disable_at"))
                    L.append(f"{nom}" + (f" de {self.moment(d)}" if avant and d else "") + ((" à " if avant else " jusqu'à ") + self.moment(f) if f else ""))
                    for e in ents:
                        D.pop(e, None)
        L += [str(x.get("friendly_name") or e) for D in (p, c) for e, x in D.items()]
        f = self.revient("reveil") if self.s("reveil") != "on" else None
        if f and not any("éveil" in x for x in L):
            L.append("le réveil jusqu'à " + self.moment(f))
        if self.s("volets_auto") == "off":
            L.append("les volets automatiques, jusqu'à ce que tu les remettes")
        return {"ess": "En pause : " + (L[0] if len(L) == 1 else pl(len(L), "automatisme")) if L else "Aucun automatisme en pause", "sous": "", "lignes": [{"quand": "", "quoi": maj(x), "geste": ""} for x in L] if len(L) > 1 else []}

    def r_presence(self, q):
        G = self.t.get("personnes") or []
        etat = lambda i: (self.E.get(G[i][0]) or {}).get("state")
        def dit(i):
            e, nom, fem = etat(i), G[i][1], G[i][3] == "f"
            if e == "home":
                return f"{nom} est à la maison"
            return f"{nom} est " + ("au travail" if e == "Travail" else ("absente" if fem else "absent")) if e not in VIDE else f"{nom} : position inconnue"
        if q["gens"] or q["marques"] & {"quand"} and not q["gens"]:
            i = q["gens"][0] if q["gens"] else 0
            if q["marques"] & {"quand", "depuis", "duree"} or q["moments"]:
                f = self.fenetre(q["moment"])
                if not f:
                    return None
                h = self.segs(G[i][0], ("home",), f[0], f[1], 60)
                bouts = []
                for k, (a, b, _) in enumerate(h):
                    if a > f[0]:
                        bouts.append((a, "arrivée"))
                    if b < f[1]:
                        bouts.append((b, "départ"))
                sous = ", ".join(f"{n} à {x:%H:%M}" for x, n in bouts[-4:])
                qui = dit(i) if i else ("Tu es à la maison" if etat(0) == "home" else "Tu n'es pas à la maison")
                return {"ess": f"{qui} {self.depuis(self.dep(G[i][0])) if q['moment'] in ('', 'auj') else ''}".strip(), "sous": (f"{maj(f[2])} : " if bouts else "") + (sous or "")}
            return {"ess": f"{dit(i)} {self.depuis(self.dep(G[i][0]))}".strip()}
        if q["moment"] in ("hier", "avanthier", "nuit") or re.fullmatch(r"j\d", q["moment"]):
            f = self.fenetre(q["moment"])
            out = []
            for i, g in enumerate(G):
                h = self.segs(g[0], ("home",), f[0], f[1], 60)
                trous, p = [], f[0]
                for a, b, _ in h:
                    if (a - p).total_seconds() > 600:
                        trous.append(f"{p:%H:%M} à {a:%H:%M}")
                    p = b
                if (f[1] - p).total_seconds() > 600:
                    trous.append(f"{p:%H:%M} à {f[1]:%H:%M}")
                out.append(f"{g[1]} : " + ("à la maison" if not trous else "absent" + ("e" if g[3] == "f" else "") + " de " + ", puis de ".join(trous[-3:])))
            return {"ess": f"{maj(f[2])}, {out[0][:1].lower() + out[0][1:]}", "sous": ". ".join(out[1:])}
        la = [i for i in range(len(G)) if etat(i) == "home"]
        if len(la) == len(G) and len(G) == 2:
            return {"ess": f"Toi et {G[1][1]}", "sous": f"{G[1][1]} est là {self.depuis(self.dep(G[1][0]))}"}
        if not la:
            return {"ess": "Personne à la maison", "sous": f"{maj(self.depuis(max(self.dep(g[0]) for g in G)))}"}
        abs_ = [dit(i) for i in range(len(G)) if i not in la]
        return {"ess": "Toi seulement" if la == [0] else f"{G[la[0]][1]} seulement", "sous": ". ".join(x for x in abs_ if not x.startswith("Toi")) or "Tu n'es pas à la maison"}

    NOMS_J = {"T": ("Télé", ""), "S": ("Sapin", ""), "B": ("Recharge de la voiture", ""), "L": ("Lave-linge", "")}

    def r_journee(self, q):
        hier = q["moment"] in ("hier",)
        if hier:
            return None
        L = []
        R = {"rdc": "Robot du bas", "1er": "Robot de l'étage", "m1": "Robot du garage"}
        for ty, nom, a, b, x in self.journal("RLTBCA"):
            d = a or b
            if d.date() != self.n.date():
                continue
            if ty == "R":
                quoi = f"{R.get(nom.lower(), 'Robot')}" + (f", {re.sub(r'^[^·]*· *', '', x).lower()}" if "·" in x else "")
            elif ty == "C":
                quoi = {"off": "Chauffage coupé", "froid25": "Clim à 25"}.get(nom, "Chauffage à " + nom.replace("chaud", ""))
            elif ty == "A":
                quoi = f"{maj(nom)} : " + (f"absence" if a else "retour") if nom != "home" else "Maison vide"
            else:
                quoi = self.NOMS_J[ty][0]
            if a and b:
                quoi += f", {duree((b - a).total_seconds())}"
            L.append({"quand": f"{d:%H:%M}", "quoi": quoi.replace(" · ", ", "), "_d": d})
        L.sort(key=lambda x: x.pop("_d"))
        return {"ess": f"{pl(len(L), 'chose')} aujourd'hui à la maison" if L else "Rien de spécial aujourd'hui à la maison", "lignes": L[-10:]}

    # -- « éteins-la », « ferme-le » : l'ordre porte sur ce dont on parlait
    def ordre_suite(self, texte, avant):
        """La phrase entière (« éteins la télé »), ou "" si on ne sait pas de quoi il parle."""
        m = re.match(r"^(?:(?:ok|bon|alors|et|vas[- ]y|du coup)[\s,]+)*([a-zà-ÿ]+)[- ](?:la|le|les|l'|ça)(?: (?:maintenant|tout de suite|stp|s'il te pla[iî]t|alors))?[\s.!?]*$", str(texte or "").strip().lower().replace("’", "'"))
        if not m or not avant or not avant.get("sujets") or not ORDRE.match(plat(m[1])):
            return ""
        s = avant["sujets"][0]
        V, R = self.t.get("volets") or [], self.t.get("robots") or []
        if s == "volets":
            un = avant.get("volets") or []
            nom = "les volets" + ({"rdc": " du bas", "etage": " de l'étage"}.get((avant.get("etages") or [""])[0], "") if not un else "") if len(un) != 1 else f"le volet {self.du(V[un[0]][1])}"
        elif s == "robots":
            un = avant.get("robots") or []
            nom = f"le {R[un[0]][1]}" if len(un) == 1 else "les robots"
        else:
            nom = {"tele": "la télé", "chauffage": "le chauffage", "temperature": "le chauffage", "sapin": "le sapin", "voiture": "la recharge", "musique": "la musique", "cameras": "les alertes des caméras",
                   "minuteur": "le minuteur", "reveil": "le réveil"}.get(s, "")
        return f"{m[1]} {nom}" if nom else ""

    @staticmethod
    def du(nom):
        return ("de la " if nom in ("cuisine", "salle à manger", "salle de jeux", "chambre parentale") else "du " if nom in ("salon", "bureau") else "de ") + nom

    # -- ce qu'il peut demander, et les commandes proches d'une phrase pas comprise
    def r_capacites(self, q):
        G = self.t.get("gestes") or {}
        s = next((x for x in q["sujets"] if x != "capacites" and (G.get(x) or ["", "", []])[2]), None)
        if s:
            return {"ess": f"{G[s][0]} : {G[s][1]}", "choix": G[s][2]}
        return {"ess": "Dis-le comme tu veux, écrit ou dicté", "sous": "Pour un sujet : « tu sais faire quoi avec les volets ? »", "lignes": [{"quand": "", "quoi": f"{a} : {b}"} for a, b, _ in G.values()]} if G else None

    GESTES = (r"\b(?:ouvr\w*|mont\w*|lev\w*|remont\w*|augment\w*|plus)\b", r"\b(?:ferm\w*|baiss\w*|descend\w*|diminu\w*|moins)\b", r"\b(?:arret\w*|stop\w*|coup\w*|etein\w*|pause|desactiv\w*|annul\w*)\b",
              r"\b(?:allum\w*|lanc\w*|demarr\w*|activ\w*|charge\w*|recharg\w*|joue\w*|repren\w*|relanc\w*)\b", r"\b(?:aspir\w*|nettoi\w*|nettoy\w*|lav\w*)\b", r"\b(?:met[st]?|regl\w*|pass\w*|programm\w*)\b")

    def proches(self, texte, q=None):
        """Un ordre à la maison que personne n'a compris → les commandes du même sujet, ou None."""
        t = plat(texte)
        if not ORDRE.match(t) or POUR_CLAUDE.search(t) or re.search(r"\b(?:courses|liste|drive|biocoop)\b", t):
            return None
        G = self.t.get("gestes") or {}
        s = next((x for x in (q or {}).get("sujets") or [] if (G.get(x) or ["", "", []])[2]), None)
        if not s or len((q or {}).get("reste") or []) > 4:
            return None
        mots, geste = set(t.split()) - PETITS, lambda x: next((k for k, r in enumerate(self.GESTES) if re.search(r, x)), -1)
        L = sorted(G[s][2], key=lambda p: (0 if geste(plat(p)) == geste(t) >= 0 else 1, -len(mots & set(plat(p).split()))))
        return {"essentiel": "Je ne sais pas faire ça", "sous": "Je peux faire", "sait": False, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""},
                "texte": "Je ne sais pas faire ça. Je peux faire : " + ", ".join(L[:3]) + ".", "texte_court": "Je ne sais pas faire ça. Je peux faire : " + ", ".join(L[:3]) + ".",
                "sources": [{"quoi": "La maison", "detail": "Sans appel à Claude"}], "maison": {"genre": "preciser", "choix": [{"nom": p, "phrase": p} for p in L[:3]]}}

    # -- ce qu'il ressent ou ce qu'il va faire (« j'ai froid », « bonne nuit », « on part ») : les commandes utiles en ce moment, c'est lui qui choisit
    BESOINS = tuple((n, re.compile(r)) for n, r in (
        ("dormir", r"\bbonne nuit\b|\b(?:je|on) (?:vais?|va|file|monte) (?:(?:me|se|nous) )?(?:coucher|au lit|dormir|au dodo)\b|\bau (?:lit|dodo)$|\b(?:l heure|temps) (?:de|d) (?:dormir|aller (?:dormir|au lit|se coucher)|se coucher)\b|\b(?:je me|on se) couche\b|\b(?:prepare|mets) la maison (?:pour|en mode|en) (?:la )?nuit\b|^mode nuit$"),
        ("retour", r"^(?:(?:bon|ca y est|ok|hop) )*(?:je|on|nous) (?:suis|est|sommes) (?:rentree?s?|de retour|arrivee?s?|la|a la maison)$|^(?:c est )?moi je rentre$"),
        ("partir", r"^(?:(?:bon|allez|ok|hop) )*(?:je|on|nous) (?:pars|part|partons|s en va|m en vais|y va|decolle|file)(?: .*)?$|^(?:(?:bon|allez|ok) )*(?:je|on) (?:vais|va) (?:au travail|bosser|au boulot|faire (?:les|des) courses)\b|\bon (?:est|sort) (?:partis?|de la maison)\b|^(?:(?:bon|allez|ok|hop) )*(?:je (?:sors|m absente|quitte la maison)|on (?:sort|quitte la maison))(?: .*)?$"),
        ("film", r"\bon (?:se )?(?:regarde|mate|fait|va regarder) (?:un film|la tele|une serie|un dessin anime|quelque chose)\b|\bsoiree (?:film|tele|cine|serie)\b|\b(?:prepare|mets) (?:tout |la maison |le salon )?(?:en route |en place )?(?:pour )?(?:le|un) film\b|\bmode (?:cine|cinema|film)\b"),
        ("froid", r"\b(?:j ai|on a|t as|elles ont|les filles ont|ma femme a) (?:un peu |trop |tres |super |vraiment |assez )*froid\b|\bil fait (?:un peu |trop |tres |super |vraiment |assez )*(?:froid|frais|frisquet)\b|\b(?:on|je) (?:se |me |s )?(?:les )?(?:caille|gele|pele)\b|\bca caille\b|\bpas (?:tres |assez )?chaud\b|\b(?:maison|salon|sejour|chambre|cuisine|bureau|salle de bain) (?:est |il fait )?(?:trop |un peu |bien |super |tres )*froide?$"),
        ("chaud", r"\b(?:j ai|on a|elles ont|les filles ont) (?:un peu |trop |tres |super |vraiment )*chaud\b|\bil fait (?:un peu |trop |tres |super |vraiment )*chaud\b|\bon (?:etouffe|creve de chaud|cuit)\b"),
        ("sombre", r"\b(?:il fait|c est) (?:un peu |trop |tres |tout |super )*(?:sombre|noir)\b|\bon (?:n )?y voi[ts] (?:rien|plus rien|pas)\b"),
        ("soleil", r"\btrop de soleil\b|\ble soleil (?:tape|gene|m eblouit|est dans)\b|\breflets?\b|\beblouit?\b"),
        ("bruit", r"\b(?:c est|la (?:tele|musique) est|ca fait) (?:beaucoup |vraiment |bien )?trop forte?\b|\b(?:trop de|y a du) bruit\b|\bon (?:ne )?s (?:entend|entends) (?:plus|pas)\b|\bca crie\b"),
        ("faible", r"\b(?:on|j) (?:n )?entends? (?:rien|pas|plus rien|pas bien)\b|\bpas assez fort\b"),
        ("sale", r"\b(?:c est|le sol est|le salon est|le couloir est|le bureau est|la \w+(?: de \w+| a \w+)? est|l entree est) (?:un peu |trop |super |vraiment |tout |toute )*(?:sales?|degueu\w*|crade|cracra|collante?)(?: (?:dans|a|au|en|ici|partout|par|chez|la|le)\b.*)?$|\b(?:y a|il y a|c est) (?:plein |rempli )?(?:des|de|d) (?:miettes?|poils?|poussiere|saletes?|cochonneries?|terre)\b|\bca colle\b")))

    def parle_besoin(self, texte):
        """Le genre de besoin dit par la phrase (« froid », « dormir »…), sans rien lire de la maison."""
        t = plat(re.sub(r"^\W*(?:(?:dis|hey|ok) )?(?:skynet|sk[yi] ?os)\b[\s,:.]*", "", str(texte), flags=re.I))
        if not t or len(t.split()) > 9 or str(texte).strip().endswith("?") or re.search(r"\bdehors\b|\bdemain\b|\bhier\b|\b(?:vacances|semaine|quand|combien|rappelle\w*|\d+)\b", t):
            return None
        nom = next((k for k, r in self.BESOINS if r.search(t)), None)
        return (nom, t) if nom else None

    def besoin(self, texte):
        """« J'ai froid » → « Je monte le chauffage ? » avec les commandes à lancer ; None si la phrase n'est pas de ce genre. Rien ne part sans son appui (ou son « oui »)."""
        d = self.parle_besoin(texte)
        x = getattr(self, "b_" + d[0])(d[1]) if d and self.t else None
        if not x:
            return None
        ess, sous, ch = x
        rep = self.forme({"ess": ess, "sous": sous}, {})
        ch = [c if isinstance(c, dict) else {"nom": c, "phrase": c} for c in ch][:3]
        rep["maison"] = dict({"genre": "preciser", "choix": ch}, **({"defaut": 0} if ess.endswith("?") else {})) if ch else {"genre": "dit"}  # « oui » = la première
        if ch:
            rep["texte"] += " Je peux : " + ", ".join(c["nom"] for c in ch) + "."
        return rep

    def _ouverts(self, etage=None):
        return [v for v in self.t.get("volets") or [] if self.s(v[3]) in ("open", "opening") and (not etage or v[4] == etage)]

    def _nuit(self):
        return self.s("soleil") == "below_horizon"

    def _allumes(self):
        """Ce qui est encore allumé ou en route : [(comment le dire, la commande, un ordre qui se regroupe)]."""
        return [x for x, ok in (
            (("la télé", "Éteins la télé", True), self.s("tele") == "on"),
            (("le sapin", "Éteins le sapin", True), self.s("sapin") == "on"),
            (("la musique", "Coupe la musique", False), any(self.s(ma) == "playing" and self.a(ma, "app_id") == "music_assistant" for _, _, ma, _ in self.t.get("lecteurs") or []) and self.s("tele") != "on")) if ok]

    def b_retour(self, t):
        o = self.ORDRES.get(self.s("chauffage"))
        return "Bon retour", maj(self._dedans() + (f", chauffage à {o}" if o and o != "25" else ", chauffage coupé")), []

    def b_froid(self, t):
        o = self.ORDRES.get(self.s("chauffage"))
        lieux, _ = _trouver_lieux(t, self.t)
        L = (self.t.get("lieux") or [])
        ici = [L[i] for i in lieux if i]
        deg = (f"{nb(self.f(ici[0][2]))}° {ici[0][0]}, " if ici and self.f(ici[0][2]) is not None else "") + self._dedans()
        etat = f"chauffage à {o}" if o and o != "25" else "chauffage coupé"
        ts = self.f(L[0][2]) if L else None
        if o == "22" or ts is not None and ts >= 22:  # au-dessus de 22, aucun réglage ne chauffe plus
            return ("Le chauffage est déjà au plus haut, 22" if o == "22" else f"Il fait déjà {nb(ts)}° {L[0][0]}"), maj(", ".join(x for x in ((deg if o == "22" or ici else ""), "" if o == "22" else "le chauffage s'arrête à 22") if x)), []
        return "Je monte le chauffage ?", maj(", ".join(x for x in (deg, etat) if x)), (["Chauffage à 22"] if o == "21" or ts is not None and ts >= 21 else ["Chauffage à 21", "Chauffage à 22"])

    def b_chaud(self, t):
        o, deg = self.ORDRES.get(self.s("chauffage")), self._dedans()
        if o in ("19", "21", "22"):
            return "Je baisse le chauffage ?", maj(f"{deg}, chauffage à {o}"), [f"Chauffage à {x}" for x in ("21", "19") if x < o] + ["Coupe le chauffage"]
        if (self.f("dehors") or 0) >= 22 and o != "25":
            return "Je mets la clim ?", deg, ["Mets la clim à 25"]
        return "Le chauffage est déjà coupé" if not o else "La clim est déjà en route", deg, []

    def b_sombre(self, t):
        f = [v for v in self.t.get("volets") or [] if self.s(v[3]) in ("closed", "closing")]
        if not self._nuit() and f:
            return "J'ouvre les volets ?", f"{pl(len(f), 'volet')} fermé{'s' if len(f) > 1 else ''}", (["Ouvre les volets du bas"] if any(v[4] == "rdc" for v in f) else []) + ["Ouvre tous les volets"]
        if self.s("sapin") == "off":
            return "J'allume le sapin ?", "Je ne pilote pas les lampes", ["Allume le sapin"]
        return None

    def b_soleil(self, t):
        o = self._ouverts("rdc")
        return ("Je baisse les volets ?", f"{pl(len(o), 'volet')} ouvert{'s' if len(o) > 1 else ''} en bas", ["Mets les volets du bas à 30 %", "Mets le volet du salon à 30 %", "Ferme les volets du bas"]) if o else None

    def b_bruit(self, t):
        if self.s("tele") == "on":
            return "Je baisse la télé ?", "", ["Baisse le son de la télé", "Coupe le son de la télé"]
        return ("Je baisse la musique ?", "", ["Moins fort", "Beaucoup moins fort", "Coupe la musique"]) if any(n == "la musique" for n, _, _ in self._allumes()) else ("Rien ne joue en ce moment", "Ni télé, ni musique", [])

    def b_faible(self, t):
        if self.s("tele") == "on":
            return "Je monte la télé ?", "", ["Monte le son de la télé"]
        return ("Je monte la musique ?", "", ["Plus fort", "Beaucoup plus fort"]) if any(n == "la musique" for n, _, _ in self._allumes()) else ("Rien ne joue en ce moment", "Ni télé, ni musique", [])

    def b_sale(self, t):
        P, _ = _trouver(t, self.t.get("pieces"), 1)
        P = [self.t["pieces"][i] for i in P][:1]
        if not P:
            return "J'envoie un robot ?", "Dis la pièce, ou :", ["Aspire en bas", "Nettoie en bas", "Aspire en haut"]
        n = P[0][0]
        art = "l'" + n.lower() if n == "Entrée" else "les " + n.lower() if n == "Toilettes" else ("le " if n in ("Salon", "Couloir", "Bureau") else "la ") + n[:1].lower() + n[1:] if n != "Ta chambre" else "ta chambre"
        return "J'envoie le robot ?", "", [{"nom": f"Aspire {art}", "phrase": f"aspire {P[0][2]}"}, {"nom": f"Nettoie {art}", "phrase": f"nettoie {P[0][2]}"}]

    def b_film(self, t):
        ch = (["Allume la télé"] if self.s("tele") != "on" else []) + (["Ferme les volets du bas"] if self._ouverts("rdc") else [])
        if len(ch) == 2:
            ch = [{"nom": "Les deux", "phrase": "Allume la télé et ferme les volets du bas"}] + ch
        return ("Bon film", "", ch) if ch else ("Bon film", "", [])

    def b_dormir(self, t):
        A, o = self._allumes(), self._ouverts() if self._nuit() else []
        dit = ("Encore allumé : " + liste([n for n, _, _ in A]) if A else "") + ((". " if A else "") + f"{pl(len(o), 'volet')} ouvert{'s' if len(o) > 1 else ''}" if o else "")
        ordres = [c for _, c, g in A if g] + (["Ferme tous les volets"] if o else [])
        ch = [c for _, c, _ in A] + (["Ferme tous les volets"] if o else [])
        if len(ordres) > 1:
            ch = [{"nom": "Tout éteindre et fermer" if o else "Tout éteindre", "phrase": " et ".join(x[:1].lower() + x[1:] for x in ordres[:3])}] + ch
        rev = f"Réveil à {(self.s('reveil_heure') or '')[:5]}" if self.s("reveil") == "on" and self.s("reveil_heure") else ""
        d = self.n.date() + dt.timedelta(days=0 if self.n.hour < 5 else 1)
        if (d.weekday() > 4 or d in seul.feries(d.year)) and (self.n.hour >= 19 or self.n.hour < 5) and len(ch) < 3 and any(not x["non"] for x in seul.prevus(self, self.n, self.n + dt.timedelta(hours=14), ("volets", "robots"))):
            ch.append("Laisse-nous dormir demain")  # demain, personne ne travaille : les volets, le robot du matin et le réveil peuvent attendre midi
        return "Bonne nuit", ". ".join(x for x in (dit or ("Tout est éteint et fermé" if self._nuit() else "Tout est éteint"), rev) if x), ch

    def b_partir(self, t):
        A = self._allumes()
        ch = [c for _, c, _ in A]
        ordres = [c for _, c, g in A if g]
        if len(ordres) > 1:
            ch = [{"nom": "Tout éteindre", "phrase": " et ".join(x[:1].lower() + x[1:] for x in ordres)}] + ch
        if len(ch) < 3 and 6 <= self.n.hour < 21 and all(self.s(r[3]) == "docked" for r in (self.t.get("robots") or [])[:2]):
            ch.append("Aspire toute la maison")
        return "Bonne route", "Encore allumé : " + liste([n for n, _, _ in A]) if A else "Tout est éteint", ch

    # -- ce que la maison fera seule (seul.py)
    def tout_seul(self, texte):
        """« les volets se ferment à quelle heure ? », « pourquoi le chauffage est coupé ? », « qu'est-ce qui se passe tout seul demain ? » : la réponse, ou None."""
        x = seul.repondre(self, plat(texte))
        if not x or not x.get("ess"):
            return None
        rep = self.forme(x, {})
        if x.get("choix") and not x.get("l"):
            rep["maison"] = {"genre": "preciser", "vu": True, "choix": [{"nom": c, "phrase": c, "mot": "Vas-y"} for c in x["choix"]]}
        return rep

    # -- la réponse entière
    def repondre(self, q):
        """La réponse prête pour l'échange, ou None (elle suit le chemin d'avant)."""
        if "capacites" in q["sujets"]:
            x = self.r_capacites(q)
            if x and x.get("choix"):
                r = self.forme(x, q)
                r["maison"] = {"genre": "preciser", "choix": [{"nom": p, "phrase": p} for p in x["choix"]]}
                return r
            return self.forme(x, q) if x else None
        r = []
        for s in q["sujets"][:3]:
            f = getattr(self, "r_" + s, None)
            x = f(q) if f else None
            if not x or not x.get("ess"):
                return None
            r.append(x)
        x = dict(r[0])
        if len(r) > 1:  # deux sujets : une ligne chacun, sans boutons (lesquels ?)
            x = {"ess": r[0]["ess"], "sous": ". ".join(y["ess"] for y in r[1:])}
        rep = self.forme(x, q)
        if x.get("choix"):  # l'état, et ce qu'il voulait peut-être lancer
            rep["maison"] = {"genre": "preciser", "vu": True, "choix": [{"nom": c, "phrase": c} for c in x["choix"]]}
        return rep

    @staticmethod
    def forme(x, q):
        infos = [str(i).strip() for i in x.get("infos") or [] if i and str(i).strip()]
        ess, sous = x["ess"].strip(), "\n".join(infos) or (x.get("sous") or "").strip()
        lignes = [l for l in x.get("lignes") or [] if l.get("quoi")]
        p = lambda t: t + ("" if t[-1:] in "?!.…" else ".")
        clair = " ".join(p(t) for t in [ess] + (infos or [sous]) if t)
        court = (" ".join(p(t) for t in [ess] + infos[:1]) if infos else clair) + (" " + p(", ".join(f"{l['quoi']} {l['quand']}".strip() for l in lignes[:4])) if lignes and not sous else "")
        rep = {"essentiel": ess, "sous": sous, "sait": True, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""},
               "texte": clair + "".join(f"\n· {l['quand']} {l['quoi']}".replace("  ", " ") for l in lignes), "texte_court": court,
               "sources": [{"quoi": "La maison", "detail": "Sans appel à Claude"}]}
        if lignes:
            rep["lignes"] = lignes
        if x.get("rappels"):  # 0.44.0 : dessiné par l'écran (un bloc par magasin)
            rep["rappels"] = x["rappels"]
        if x.get("action"):
            rep.update(bouton=x["bouton"], action=x["action"])
        if x.get("l"):
            rep["maison"] = {"genre": "ligne", "l": x["l"]}
        elif x.get("musique"):
            rep["maison"] = {"genre": "musique", "piece": x["musique"]}
        elif not lignes and not x.get("action"):
            rep["maison"] = {"genre": "question"}
        return rep

    # -- tout ce que la maison sait, en clair, pour Claude quand il faut réfléchir (« pourquoi », « est-ce que je devrais »)
    CONTEXTE = (("presence", "Présence"), ("temperature", "Températures"), ("chauffage", "Chauffage"), ("tele", "Télé"), ("robots", "Robots"), ("volets", "Volets"), ("voiture", "Voiture"), ("chauffe_eau", "Chauffe-eau"),
                ("electricite", "Électricité"), ("edf", "Jour EDF"), ("vigilance", "Vigilance"), ("soleil", "Soleil"), ("four", "Four"), ("linge", "Lave-linge"), ("sapin", "Sapin"), ("reveil", "Réveil"),
                ("musique", "Musique"), ("cameras", "Caméras"), ("detecteurs", "Détecteurs"), ("drive", "Drive"), ("imprimante", "Imprimante"), ("piles", "Piles"), ("internet", "Internet"),
                ("systeme", "Système"), ("vacances", "Vacances"), ("pauses", "Automatismes"), ("invite", "Invité"), ("tondeuse", "Tondeuse"))

    def precharger(self, eids, jours=3):
        """« Depuis quand » de plusieurs entités en une seule lecture de l'historique."""
        ids = [self.id(e) for e in eids if self.E.get(self.id(e))]
        deb = self.n - dt.timedelta(days=jours)
        for h in self.ha.historique(ids, deb.isoformat(), self.n.isoformat()) or []:
            e = (h[0] or {}).get("entity_id") if h else None
            x = self.E.get(e) or {}
            d, vrai = self.q(x.get("last_changed")), None
            for y in reversed([y for y in h if y.get("state") not in VIDE]):
                if y["state"] != x.get("state"):
                    break
                vrai = self.q(y.get("last_changed"))
            if d:
                self._vu[(e, "dep")] = min(d, vrai) if vrai else d

    def contexte(self):
        """{sujet: une phrase} : le grand contexte, environ 30 lignes, sans aucun appel payant."""
        out = {}
        try:
            self.precharger(["tele", "chauffage", "four", "sapin", "auto_situation"] + [p[0] for p in self.t.get("personnes") or []])
        except Exception as ex:
            self.log("savoir : historique illisible :", ex)
        for s, nom in self.CONTEXTE:
            q = {"sujets": [s], "marques": {"tout"} if s == "temperature" else set(), "moment": "", "moments": [], "lieux": [], "volets": [], "robots": [], "pieces": [], "gens": [], "texte": "", "reste": [], "suite": False}
            try:
                x = getattr(self, "r_" + s)(q)
            except Exception as ex:
                self.log(f"savoir : {s} illisible :", ex)
                continue
            if x and x.get("ess"):
                out[nom] = ". ".join([x["ess"]] + ([x["sous"]] if x.get("sous") else [])) + (" : " + ", ".join(f"{l['quoi']} {l['quand']}".strip() for l in x["lignes"]) if x.get("lignes") else "")
        try:
            L = [x for x in seul.prevus(self, self.n, self.n + dt.timedelta(hours=24)) if not x["non"]]
            out["Ce que la maison fera seule, 24 h"] = " ; ".join(f"{self.h(x['q'])} {x['dit']}" for x in L)
        except Exception as ex:
            self.log("savoir : horaires des automatismes illisibles :", ex)
        try:
            out["Règles du chauffage automatique"] = seul.regles_chauffage(self)
        except Exception as ex:
            self.log("savoir : règles du chauffage illisibles :", ex)
        if self.s("nuit"):
            out["Nuit dernière"] = self.s("nuit")[:300]
        try:
            j = self.jour_compte(self.n.replace(hour=0, minute=0, second=0, microsecond=0), self.n, False)
            out["Durées d'aujourd'hui"] = self.dit_jour(j)
            g = sorted(((self._lire_json("jours.json", {}) if self._lire_json else {}) or {}).items())[-8:]
            tot = [x for x in map(self.conso, ("semaine", "d30", "mois", "annee")) if x]
            if tot:
                out["Électricité, totaux (jours finis, hors abonnement)"] = " ; ".join(f"{nb(k, 0)} kWh {nom}" + (f", {nb(e, 0)} €" if e else "") + (f" (compté depuis le {p})" if p else "") for nom, k, e, _, p in tot)
            out["Jours d'avant"] = " | ".join(f"{JOURS[dt.date.fromisoformat(d).weekday()][:3]} {d[8:10]}/{d[5:7]} : {self.dit_jour(v)}" for d, v in reversed(g))
        except Exception as ex:
            self.log("savoir : durées illisibles :", ex)
        return {k: v for k, v in out.items() if v}

    def dit_jour(self, j):
        ch = j.get("chauffage") or {}
        ro = j.get("robots") or {}
        b = [(j.get("tele"), "télé"), (sum(ch.values()), "chauffage"), (sum(ro.values()), "ménage"), (j.get("charge"), "recharge"), (j.get("four"), "four"), (j.get("musique"), "musique")]
        l = [f"{n} {duree(v)}" for v, n in b if v and v >= 60]
        if j.get("linge"):
            l.append(pl(j["linge"], "lessive"))
        if j.get("kwh"):
            l.append(f"{nb(j['kwh'])} kWh" + (f", {nb(j['eur'], 2)} €" if j.get("eur") else ""))
        if j.get("dehors"):
            l.append(f"dehors {nb(j['dehors'][0], 0)} à {nb(j['dehors'][1], 0)}°")
        return ", ".join(l) or "rien"

    def regles(self, sujets):
        """Comment les automatismes de ces sujets se comportent : la description que la maison tient elle-même (gardée une heure)."""
        ids = [a for s in sujets for a in (self.t.get("regles") or {}).get(s) or []][:5]
        manque = [a for a in ids if time.time() - self._regles.get(a, (0, ""))[0] > 3600]
        if manque and self._demander:
            for a, r in zip(manque, self._demander([{"type": "automation/config", "entity_id": a} for a in manque])):
                c = (r or {}).get("config") or {}
                self._regles[a] = (time.time(), f"{c.get('alias') or a} : {' '.join(str(c.get('description') or '').split())[:900]}")
        out = []
        for a in ids:
            t = self._regles.get(a, (0, ""))[1]
            if t:
                e = self.E.get(a) or {}
                d = self.q((e.get("attributes") or {}).get("last_triggered"))
                out.append(t + (" (éteint)" if e.get("state") == "off" else "") + (f" (dernier passage {self.le(d)})" if d else ""))
        return out

    # -- la mémoire des jours : ce que la maison oublie au bout de 10 jours
    def jour_compte(self, a, b, compteur=True):
        """Les durées d'un jour : {"tele": s, "chauffage": {"21": s}, "robots": {"rdc": s}, "charge", "four", "sapin", "musique", "linge": n, "dehors": [min, max], "kwh", "hp", "eur"}."""
        R, L = self.t.get("robots") or [], self.t.get("lecteurs") or []
        roles = ["tele", "chauffage", "auto_situation", "four", "sapin", "linge", "dehors"]
        ids = [self.id(r) for r in roles] + [r[3] for r in R] + [l[2] for l in L]
        H = {}
        for h in self.ha.historique(ids, a.isoformat(), b.isoformat()) or []:
            if h and h[0].get("entity_id"):
                H[h[0]["entity_id"]] = [x for x in h if x.get("last_changed")]

        def segs(e, etats, trou=0):
            h, out = H.get(e) or [], []
            for i, x in enumerate(h):
                u, v = max(self.q(x["last_changed"]) or a, a), min(self.q(h[i + 1]["last_changed"]) if i + 1 < len(h) else b, b)
                if x.get("state") in etats and v > u:
                    if out and (u - out[-1][1]).total_seconds() <= trou:
                        out[-1][1] = v
                    else:
                        out.append([u, v, x["state"]])
            return out
        s = lambda e, et: int(self.somme(segs(self.id(e), et)))
        j = {"tele": s("tele", ("on",)), "chauffage": {}, "robots": {}, "charge": s("auto_situation", ("en_charge",)), "four": s("four", ("on",)), "sapin": s("sapin", ("on",)),
             "linge": len(segs(self.id("linge"), ("run",), 1800))}
        # l'enceinte du salon « joue » aussi quand la télé passe par elle : ce temps-là n'est pas de la musique
        sal = segs(L[0][2], ("playing",)) if L else []
        tv = segs(self.id("tele"), ("on",))
        com = sum(max(0, (min(b1, b2) - max(a1, a2)).total_seconds()) for a1, b1, _ in sal for a2, b2, _ in tv)
        j["musique"] = int(max([self.somme(sal) - com] + [s(l[2], ("playing",)) for l in L[1:]] or [0]))
        for u, v, e in segs(self.id("chauffage"), tuple(self.ORDRES)):
            k = self.ORDRES[e]
            j["chauffage"][k] = int(j["chauffage"].get(k, 0) + (v - u).total_seconds())
        for r in R:
            v = s(r[3], ("cleaning",))
            if v:
                j["robots"][r[0]] = v
        T = []
        for x in H.get(self.id("dehors")) or []:
            try:
                T.append(float(x["state"]))
            except (TypeError, ValueError):
                pass
        if T:
            j["dehors"] = [min(T), max(T)]
        if compteur:
            h = [x for x in next(iter(self.ha.historique([self.id("kwh_jour")], a.isoformat(), b.isoformat()) or []), []) if x.get("last_changed")]
            P = []
            for x in h:
                try:
                    P.append((self.q(x["last_changed"]), float(x["state"])))
                except (TypeError, ValueError):
                    pass
            # le compteur du jour repart à zéro à minuit : la première valeur peut être celle de la veille
            while P and P[0][0] <= a + dt.timedelta(minutes=5) and len(P) > 1 and P[0][1] > P[1][1]:
                P.pop(0)
            if P:
                a_h = lambda hh: max([v for d, v in P if d <= a + dt.timedelta(hours=hh)] or [0])
                j["kwh"] = round(max(v for _, v in P), 2)
                j["hp"] = round(a_h(13) - a_h(8) + a_h(20) - a_h(18), 2)
                t = next(iter(self.ha.historique([self.id("edf_auj")], (a + dt.timedelta(hours=12)).isoformat(), (a + dt.timedelta(hours=13)).isoformat()) or []), [])
                j["edf"] = next((x.get("state") for x in t if x.get("state") in self.JOUR_EDF), "")
                k = "sobriete" if j["edf"] == "sobriete" else "eco"
                hc, hp = self.f(f"tarif_{k}_hc"), self.f(f"tarif_{k}_hp")
                if hc and hp:
                    j["eur"] = round((j["kwh"] - j["hp"]) * hc + j["hp"] * hp, 2)
        return j

    def reprendre(self, ecrire, jours=400):
        """0.37.0 : les jours d'avant la mémoire. Home Assistant garde le compteur heure par heure sans limite de temps (statistiques) : kWh, heures pleines, euros, et le froid et le chaud de dehors."""
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        j0 = self.n.replace(hour=0, minute=0, second=0, microsecond=0)
        lu = lambda role, genre, types: ((self.ha.lire("recorder", "get_statistics", {"statistic_ids": [self.id(role)], "start_time": (j0 - dt.timedelta(days=jours)).isoformat(), "end_time": j0.isoformat(), "period": genre, "types": types}) or {}).get("statistics") or {}).get(self.id(role)) or []
        H, neuf = {}, 0
        for x in lu("kwh_jour", "hour", ["change"]):
            a = self.q(x.get("start"))
            if a and x.get("change") is not None and x["change"] >= 0:
                H.setdefault(a.date().isoformat(), {})[a.hour] = x["change"]
        T = {self.q(x.get("start")).date().isoformat(): x for x in lu("dehors", "day", ["min", "max"]) if self.q(x.get("start"))}
        C = self.a("edf_histo", "history") or {}
        self.sans_edf = "edf_histo" in (self.t.get("e") or {}) and not C  # 0.37.1 : EDF en panne à ce moment-là, l'app refera ce passage
        deb = str(self.s("edf_tarifs_du") or "")[:10]
        for j, h in H.items():
            v, edf = d.setdefault(j, {}), (C.get(j) or {}).get("status") or ""
            juste = not edf or v.get("edf") == edf  # 22/12/2026 : jour Sobriété gardé sans couleur (EDF en panne ce jour-là), donc compté trop peu cher
            if v.get("kwh") and juste or len(h) < 23 or sum(h.values()) <= 0:  # un jour entamé ne compte pas ; ce qui est déjà connu ne bouge pas
                if not v:
                    d.pop(j)
                continue
            v["kwh"], v["hp"] = round(sum(h.values()), 2), round(sum(h.get(i, 0) for i in (8, 9, 10, 11, 12, 18, 19)), 2)
            v["edf"] = edf
            k = "sobriete" if v["edf"] == "sobriete" else "eco"
            hc, hp = self.f(f"tarif_{k}_hc"), self.f(f"tarif_{k}_hp")
            if hc and hp and v["edf"] in self.JOUR_EDF and v["edf"] != "bonus" and deb and j >= deb:
                v["eur"] = round((v["kwh"] - v["hp"]) * hc + v["hp"] * hp, 2)
            if j in T and T[j].get("min") is not None and not v.get("dehors"):
                v["dehors"] = [T[j]["min"], T[j]["max"]]
            neuf += 1
        if neuf:
            ecrire("jours.json", dict(sorted(d.items())[-400:]))
        return neuf

    def memoriser(self, ecrire):
        """Une fois par jour (et au premier démarrage) : les jours finis que la mémoire n'a pas encore, 400 jours gardés."""
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        j0, neuf = self.n.replace(hour=0, minute=0, second=0, microsecond=0), 0
        for k in range(HISTO_JOURS, 0, -1):
            a = j0 - dt.timedelta(days=k)
            if a.date().isoformat() not in d:
                d[a.date().isoformat()] = self.jour_compte(a, a + dt.timedelta(days=1))
                neuf += 1
        if neuf:
            ecrire("jours.json", dict(sorted(d.items())[-400:]))
        return neuf


# Des questions que la maison sait répondre seule, proposées pendant qu'il écrit. Chacune est contrôlée au banc d'essai.
EXEMPLES = ("La télé a tourné combien de temps aujourd'hui ?", "La télé hier", "Le chauffage a tourné combien de temps aujourd'hui ?", "Le chauffage cette semaine", "Toutes les températures", "La pièce la plus froide",
            "Il fait combien dehors ?", "Humidité de la salle de bain", "Quel temps demain ?", "Il pleut quand ?", "La météo de la semaine", "Le soleil se couche à quelle heure ?", "Une vigilance météo ?",
            "Où en sont les robots ?", "Les robots ont tourné combien de temps aujourd'hui ?", "L'entretien des robots", "Quels volets sont ouverts ?", "La voiture est à combien ?", "La voiture finit de charger quand ?",
            "Autonomie de la voiture", "La voiture est verrouillée ?", "Pression des pneus", "Combien on a consommé aujourd'hui ?", "Combien on a consommé hier ?", "La consommation hier, sur 7 jours, sur 30 jours", "La facture d'électricité du mois", "Qu'est-ce qui consomme en ce moment ?",
            "On est quel jour EDF ?", "Demain c'est un jour Sobriété ?", "On est en heures creuses ?", "Qui est à la maison ?", "Il s'est passé quoi aujourd'hui à la maison ?", "Le four est allumé ?", "Combien de lessives cette semaine ?",
            "Le sapin est allumé ?", "Le réveil est à quelle heure ?", "Quelle musique passe ?", "Le son est à combien ?", "Les caméras sont en silence ?", "Mes colis arrivent quand ?", "Le Drive est à quelle heure ?",
            "Il y a quoi dans la liste de courses ?", "Il y a quoi à Biocoop ?", "L'imprimante a encore de l'encre ?", "Les piles à changer", "Internet marche ?", "La dernière sauvegarde", "Les prochains anniversaires",
            "Les vacances finissent quand ?", "Les détecteurs vont bien ?", "J'ai froid", "Il fait trop chaud", "Bonne nuit", "On part", "On regarde un film", "Éteins la télé dans 30 minutes", "Ferme les volets à 22 h", "Allume le sapin à la tombée de la nuit", "Quels ordres sont programmés ?", "Éteins tout",
            "Mets de la musique", "Mets du jazz", "Qui est passé aujourd'hui ?", "Mes rappels en retard", "C'est quoi le prochain rappel ?", "Il fait combien à l'étage ?", "Il fera froid cette nuit ?", "La voiture charge depuis quand ?",
            "Le robot a nettoyé quoi aujourd'hui ?", "Le chauffe-eau tourne ?", "La maison est bien fermée ?", "Tu sais faire quoi ?",
            "Les volets se ferment à quelle heure ?", "Les volets s'ouvrent à quelle heure demain ?", "Le robot passe quand ?", "Pourquoi le chauffage est coupé ?", "Qu'est-ce qui se passe tout seul ce soir ?", "Qu'est-ce qui est en pause ?",
            "N'ouvre pas les volets demain matin", "Ne ferme pas les volets ce soir", "Pas d'aspirateur ce soir", "Pas de réveil demain", "Laisse-nous dormir demain", "Laisse le sapin allumé ce soir",
            "Tout va bien à la maison ?", "Qu'est-ce qui est allumé ?", "Je peux lancer une machine ?", "Combien a consommé le chauffage hier ?", "Combien a coûté la voiture ce mois-ci ?", "La facture d'électricité le mois dernier",
            "Il a fait combien au maximum hier au salon ?", "Les volets se sont fermés à quelle heure hier ?", "Combien de km j'ai fait ce mois-ci ?", "Demain c'est férié ?", "Le lave-vaisselle a fini ?",
            "Préviens-moi quand la voiture est à 80 %", "Préviens-moi quand le lave-linge a fini", "Préviens-moi quand le salon passe sous 19", "Qu'est-ce que tu guettes ?",
            "Annonce que le repas est prêt", "Mode invité ce soir", "Allume la lumière dehors", "Vide le bac du robot du bas", "Ajoute du lait")
