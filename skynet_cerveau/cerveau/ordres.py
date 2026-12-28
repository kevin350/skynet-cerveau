"""0.40.0 — les ordres que les phrases vocales de la maison ne connaissent pas : annonces sur les enceintes, mode invité,
lumière dehors, station des robots, musique (aléatoire, répéter), son de la télé. Rien n'est lancé ici : ce fichier dit
seulement quelle ligne de la liste fermée du guichet il faut. Aucun nom ni entité : la table privée de la maison les donne."""

import datetime as dt
import re

import oral
import savoir
from savoir import JOURS, maj, plat


def _nu(t):
    return re.sub(r"^(?:(?:ok|bon|alors|et|dis|skynet|tu peux|peux tu|est ce que tu peux|vas y|stp|s il te plait) )+|(?: (?:stp|s il te plait|svp|merci|maintenant))+$", "", plat(t))


ANNONCE = re.compile(r"^\W*(?:(?:tu peux|peux[- ]tu|vas[- ]y|ok|skynet)[\s,]+)*(?:annonce[rz]?|fais une annonce|passe une annonce|pr[ée]viens|dis|avertis)\b[\s,:]*(.*)$", re.I)
QUI = re.compile(r"^(?:(?:à|a|aux|au|que|les|le|la|sur|dans|pour)\s+)*(tout le monde|toute la maison|la maison|les enceintes|enceintes|filles|enfants|petites|{noms})\b[\s,:]*(.*)$", re.I)


def annonce(texte, noms=(), prenom=""):
    """« dis aux filles de descendre » → (« Les filles, il faut descendre. », pour qui) ; ("", …) s'il manque le message ; None sinon."""
    net = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip().rstrip(".!")
    m = ANNONCE.match(net)
    if not m or re.match(r"^\W*(?:dis|pr[ée]viens)[- ](?:moi|nous)\b", net, re.I) or net.endswith("?"):  # ici, « annonce que … quand … » est un vrai message : seul le « ? » écrit compte
        return None
    verbe, reste = plat(net[: m.start(1)]), m[1].strip()
    q = re.match(QUI.pattern.replace("{noms}", "|".join(re.escape(n) for n in noms) or "zzzz"), reste, re.I)
    qui, suite = (q[1], q[2].strip()) if q else ("", reste)
    if re.search(r"\bdis\b|\bpreviens\b|\bavertis\b", verbe) and not q:
        return None  # « dis bonjour », « préviens le garage » : ce n'est pas pour les enceintes
    suite = re.sub(r"^(?:dans (?:la maison|le bureau|le salon|toute la maison)|partout|sur (?:les|toutes les) enceintes)\b[\s,:]*", "", suite, flags=re.I)
    if not suite:
        return "", qui
    a = re.match(r"^(?:que\s+|qu')(.*)$", suite, re.I)
    b = re.match(r"^(?:de\s+|d')(ne pas )?(\w+(?:er|ir|re|oir)\b.*)$", suite, re.I)
    corps = a[1] if a else f"il {'ne faut pas' if b[1] else 'faut'} {b[2]}" if b else suite
    corps = re.sub(r"^c'est l'heure", "C'est l'heure", corps)
    moi = bool(re.match(r"^(?:je|j'|on)\b", corps, re.I)) and prenom
    p = plat(qui)
    nom = {"filles": "Les filles", "petites": "Les filles", "enfants": "Les enfants"}.get(p, "" if p in ("", "tout le monde", "toute la maison", "la maison", "les enceintes", "enceintes") else maj(qui))
    if moi:
        corps = f"message de {prenom} : {corps}"
    return (f"{nom}, {corps}" if nom else maj(corps)).strip()[:200] + ".", qui


INVITE_ON = re.compile(r"^(?:(?:active|allume|mets|lance|passe en|mets la maison en|demarre) )?(?:le )?mode invites?\b(.*)$|^on a (?:des|un|de l) invites?\b(.*)$|^(?:il y a|on a) (?:du monde|quelqu un) qui dort(?: a la maison)?\b(.*)$")
INVITE_ETAT = re.compile(r"^(?:le )?mode invites? (?:(?:est|c est|il est) )?(?:toujours |encore |bien )?(?:actif|active|allume|en cours|en marche|lance|mis|eteint|coupe|desactive|fini|termine)\b")
INVITE_OFF = re.compile(r"^(?:(?:il )?faut (?:que tu )?|tu (?:me )?|me )?(?:coupe[rs]?|arrete[rs]?|eteins?|eteindre|eteignes|desactive[rs]?|enleve[rs]?|retire[rs]?|stoppe[rs]?|annule[rs]?) (?:moi )?(?:le )?mode invites?(?: (?:pour )?(?:aujourd hui|ce matin|cet apres midi|ce soir|la journee|le moment|l instant|tout de suite|stp|svp|s il te plait|merci))*$|^(?:les |l )?invites? (?:sont|est) partis?$|^fin du mode invites?$")


def invite(texte, n):
    """→ (ligne, comment le dire) ; None si la phrase n'en parle pas."""
    t = _nu(texte)
    if oral.question(texte) or INVITE_ETAT.search(t):  # 0.43.0 : « le mode invité est activé », « jusqu'à quand », dits sans « ? »
        return None
    if INVITE_OFF.match(t):
        return "invite::off", "Le mode invité est coupé"
    m = INVITE_ON.match(t)
    if not m:
        return None
    r = next((x for x in m.groups() if x), "").strip()
    if re.fullmatch(r"|(?:pour |jusqu a )?ce soir|aujourd hui|cette nuit", r):
        return "invite::ce_soir", "Mode invité jusqu'à ce soir 23:59"
    if re.fullmatch(r"(?:jusqu a |pour )?(?:demain(?: soir)?)|(?:ce soir et demain)", r):
        return "invite::demain_soir", "Mode invité jusqu'à demain 23:59"
    j = re.fullmatch(r"(?:jusqu a |pour )?(?:ce |le )?(" + "|".join(JOURS) + r"|week end)(?: soir)?", r)
    k = re.fullmatch(r"pour (\d|deux|trois|quatre|cinq) (?:jours|nuits)", r)
    if j:
        e = (6 if j[1] == "week end" else JOURS.index(j[1])) - n.weekday()
        d = n.date() + dt.timedelta(days=e % 7)
    elif k:
        d = n.date() + dt.timedelta(days=int(savoir.NOMBRES.get(k[1], 0) or k[1]))
    else:
        return "", r  # une durée pas comprise : on demande
    return f"invite::j{d:%Y%m%d}2359", f"Mode invité jusqu'à {JOURS[d.weekday()]} {d.day} à 23:59"


LUMIERE = re.compile(r"^(allume|eteins?|coupe|mets) (?:moi )?(?:la |les |le )?(?:lumieres?|projecteurs?|spots?|lampes?) ?(.*)$")
OU_DEHORS = (("entree", r"\b(?:entree|devant)\b"), ("cote", r"\bcote\b"), ("arriere", r"\b(?:jardin|derriere|arriere|terrasse)\b"), ("tout", r"\b(?:dehors|exterieure?s?|partout)\b"))


def lumiere(texte):
    t = _nu(texte)
    m = LUMIERE.match(t)
    if not m or oral.question(texte):
        return None
    ou = next((k for k, r in OU_DEHORS if re.search(r, m[2])), "" if m[2].strip() or "projecteur" not in t else "tout")
    if not ou or re.search(r"\b(?:salon|cuisine|chambre|bureau|salle|sapin)\b", m[2]):
        return None
    nom = {"tout": "La lumière dehors", "entree": "Le projecteur de l'entrée", "cote": "Le projecteur du côté", "arriere": "Le projecteur du jardin"}[ou]
    on = m[1] in ("allume", "mets")
    fem = ou == "tout"
    return f"lumiere:{ou}:{'on' if on else 'off'}", f"{nom} {'s’allume' if on else 's’éteint'}".replace("’", "'"), f"{nom} est {('allumée' if fem else 'allumé') if on else ('éteinte' if fem else 'éteint')}"


def robot(texte, robots):
    """« vide le bac du robot du bas », « lave la serpillière » → (ligne ou "", dit, fait, choix)."""
    t = _nu(texte)
    x = next(((o, d) for o, r, d in (
        ("vider", r"^(?:vide|vider|fais vider) (?:le |la |les )?(?:bacs?|poussiere|reservoirs?|collecteurs?)\b", "vide son bac"),
        ("laver", r"^(?:lave|laver|rince|nettoie) (?:la |les )?serpill?i?eres?\b", "lave sa serpillière"),
        ("secher", r"^(?:seche|secher|fais secher) (?:la |les )?serpill?i?eres?\b", "sèche sa serpillière")) if re.search(r, t)), None)
    if not x:
        return None
    if re.search(r"\b(?:dans|cuisine|salon|entree|couloir|toilettes)\b", t):
        return None
    R = [r for r in robots or [] if r[0] != "m1"]
    V = [r for r in R if re.search(r"\b(?:" + r[2] + r")\b", re.sub(r"^\w+ (?:le |la |les )?\w+ ?", "", t))]
    if len(V) != 1:
        return "", "Lequel ?", "", [f"{re.sub(r' (?:du|de la|des) robots?.*$', '', texte.strip().rstrip('.!'))} du {r[1]}" for r in R]
    r = V[0]
    return f"robot:{r[0]}:{x[0]}", f"Le {r[1]} {x[1]}", f"Le {r[1]} {x[1]}", []


AUTRES = [(re.compile(r"^(?:" + a + r")$"), l, d) for a, l, d in (
    (r"(?:mets|active|passe|lance) (?:la musique |la lecture |les titres )?(?:en )?(?:mode )?(?:aleatoire|shuffle|melange)|melange (?:la musique|les titres)", "musique::aleatoire_on", "Lecture aléatoire"),
    (r"(?:arrete|enleve|coupe|desactive) (?:le mode |l |la lecture )?(?:aleatoire|shuffle)", "musique::aleatoire_off", "Lecture dans l'ordre"),
    (r"(?:repete|remets en boucle|mets en boucle|repeter) (?:ce |le )?(?:morceau|titre|chanson|cette chanson)?|mets (?:ce morceau|cette chanson|ce titre|la musique) en boucle", "musique::repeter_on", "Ce titre tourne en boucle"),
    (r"(?:arrete|enleve|coupe|desactive) (?:de repeter|la boucle|la repetition|le mode repeter)", "musique::repeter_off", "Plus de boucle"),
    (r"(?:active|mets|allume) (?:le )?(?:mode nuit|son de nuit)(?: (?:de la tele|du salon|sur la tele|du son))", "tele::nuit_on", "Son de nuit activé, moins de basses"),
    (r"(?:coupe|enleve|arrete|desactive) (?:le )?(?:mode nuit|son de nuit) (?:de la tele|du salon|sur la tele|du son)", "tele::nuit_off", "Son de nuit coupé"),
    (r"(?:active|mets|ameliore|allume) (?:l )?(?:amelioration des |les )?(?:dialogues?|voix)(?: plus claires?)?(?: (?:de la tele|du salon|sur la tele))?", "tele::voix_on", "Dialogues plus clairs"),
    (r"(?:coupe|enleve|arrete|desactive) (?:l )?(?:amelioration des |les )?(?:dialogues?|voix)(?: plus claires?)?(?: (?:de la tele|du salon|sur la tele))?", "tele::voix_off", "Dialogues normaux"))]


def autres(texte):
    t = _nu(texte)
    return next(((l, d) for r, l, d in AUTRES if r.match(t)), None) if not oral.question(texte) else None


# « ajoute du lait », sans dire « à la liste »
AJOUT = re.compile(r"^(?:rajoute|ajoute|il (?:nous |me )?faut|il (?:nous |me )?faudrait|on (?:n'a|a) plus (?:de|d')|il n'y a plus (?:de|d')|il manque|rach[eè]te|note)\s+(?:du |de la |de l'|des |de |d'|les? |la |l'|\d+ |deux |trois |quatre )?[\wà-ÿ' -]{3,40}$", re.I)
PAS_COURSE = re.compile(r"\b(?:chez|dans|textes?|messages?|sujets?|carnet|dedans|adresse|minutes?|heures?|h|rappels?|minuteurs?|playlists?|musiques?|morceaux?|titres?|chansons?|favoris|coeurs?|son|volume|degres?|note|calendrier|agenda|mail|temps|jours?|que|robot|volets?|chauffage|tele|nettoyer|branche\w*|faire|partir|aller|appeler|penser|dormir|batterie|papier|internet|courant|place|crochet|contact)\b")


def article(texte):
    """« ajoute du lait » → la phrase entière que les courses connaissent ; "" sinon."""
    net = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip().rstrip(".!")
    net = re.sub(r"^(il (?:nous |me )?(?:faut|faudrait)) (?:r?acheter|prendre|reprendre) (?=(?:du|de la|de l'|des|d'|\d+|deux|trois)\b)", r"\1 ", net, flags=re.I)  # « il faut acheter du lait »
    if oral.question(net) or oral.a_faire(net) or not AJOUT.match(net) or PAS_COURSE.search(plat(net)) or re.search(r"\b(?:liste|courses|drive|biocoop|bring)\b", plat(net)) or len(net.split()) > 6:
        return ""
    reste = re.sub(r"^(?:rajoute|ajoute|il (?:nous |me )?faut|il (?:nous |me )?faudrait|on (?:n'a|a) plus (?=de |d')|il n'y a plus (?=de |d')|il manque|rach[eè]te|note)\s*", "", net, flags=re.I)
    reste = re.sub(r"^de (?=\w)", "", reste) if not re.match(r"^de (?:la|l')", reste) else reste
    reste = re.sub(r"^d'(?=\w)", "", reste)
    return f"ajoute {reste} à la liste de courses" if len(plat(reste)) >= 3 and not re.search(r"(?:er|ir)$", plat(reste).split()[0] if len(plat(reste).split()) == 1 and False else "") else ""
