"""0.46.0 (a-faire n° 4) — ce qui manquait aux demandes à la maison : régler le réveil (son, enceinte, jours), ajouter ou enlever une enceinte,
« mes playlists », « ouvre les robots », pause de la télé, et un ordre qui se répète (« tous les jours à 22 h »).

Ici, seulement la lecture des phrases : rien n'est lancé, aucun nom ni entité de la maison (la table privée les donne)."""
import re

import oral
from savoir import JOURS, plat

_POLI = re.compile(r"^(?:(?:ok|bon|alors|et|dis|skynet|tu peux|peux tu|est ce que tu peux|vas y|stp|s il te plait|je veux|je voudrais|j aimerais) )+|(?: (?:stp|s il te plait|svp|merci|maintenant))+$")
nu = lambda t: _POLI.sub("", plat(t)).strip()
_J = "|".join(JOURS)

# ---------------------------------------------------------------- les jours dits

def jours(t):
    """« du lundi au vendredi », « tous les jours », « le lundi et le jeudi » → [0-6] ; None si aucun jour n'est dit."""
    if re.search(r"\btous les jours\b|\bchaque jour\b|\btous les (?:matins|soirs|midis)\b|\bchaque (?:matin|soir|midi|nuit)\b|\btoutes les nuits\b|\b(?:7|sept) jours sur (?:7|sept)\b", t):
        return list(range(7))
    m = re.search(rf"\b(?:du |de )?({_J}) (?:au|a) ({_J})\b", t)
    if m:
        a, b = JOURS.index(m[1]), JOURS.index(m[2])
        return sorted({(a + k) % 7 for k in range((b - a) % 7 + 1)})
    if re.search(r"\b(?:en|la) semaine\b|\bles jours (?:d ecole|ouvres|de semaine)\b", t):
        return [0, 1, 2, 3, 4]
    L = {JOURS.index(x) for x in re.findall(rf"\b({_J})s?\b", t)}
    if re.search(r"\bweek ?ends?\b", t):
        L |= {5, 6}
    return sorted(L) or None


def dire_jours(J):
    J = sorted(J)
    if len(J) == 7:
        return "tous les jours"
    if J == [0, 1, 2, 3, 4]:
        return "du lundi au vendredi"
    if J == [5, 6]:
        return "le week-end"
    n = [JOURS[j] for j in J]
    return "le " + n[0] if len(n) == 1 else ", ".join(n[:-1]) + " et " + n[-1]


def dire_repete(J):
    """« chaque lundi », « tous les jours »."""
    return "chaque " + JOURS[J[0]] if len(J) == 1 else dire_jours(J)

# ---------------------------------------------------------------- un ordre qui se répète

REPETE = re.compile(rf"[\s,]*\b(?:tous les (?:jours|matins|soirs|midis|week[- ]?ends?|(?:{_J})s?(?:(?:,| et)(?: les| le)? (?:{_J})s?)*)|toutes les (?:nuits|semaines)|chaque (?:jour|matin|soir|midi|nuit|week[- ]?end|{_J})|du (?:{_J}) au (?:{_J})|en semaine|le week[- ]?end|les week[- ]?ends|les (?:{_J})s)\b", re.I)
SANS_REPETE = re.compile(r"\b(?:reveil|reveille|minuteur|rappel|rappelle|previens|previens|pense|note|mail|recette|poubelle|drive|courses?|rendez|agenda|absent|combien|quand|quel|quelle|est ce|pourquoi|hier|consomm\w*|a tourne|liste)\b")


def repete(texte):
    """« éteins la télé tous les jours à 22 h » → {"phrase": la phrase sans la répétition, "j": les jours, "part": "soir"…}. None sinon."""
    net = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip(" .!")
    m = REPETE.search(net)
    if not m or oral.question(net) or SANS_REPETE.search(plat(net)) or len(net) > 140:
        return None
    J = jours(plat(m[0]))
    ph = re.sub(r"\s+", " ", (net[:m.start()] + " " + net[m.end():])).strip(" ,.")
    ph = re.sub(r"^(?:et|alors|,)\s+", "", ph, flags=re.I)
    k = plat(m[0])
    return {"phrase": ph, "j": J, "part": next((x for x in ("matin", "soir", "midi", "nuit") if x in k), "")} if J and ph else None

# ---------------------------------------------------------------- le réveil

_SONS = (("oiseaux?", "oiseaux"), ("jour de pluie", "jour de pluie"), ("pluie", "pluie"), ("vagues?|mer|ocean", "vagues"), ("nature", "nature"), ("jardin(?: zen)?|zen", "jardin zen"), ("vent", "vent"), ("forets?", "foret"),
         ("rivieres?|ruisseau", "riviere"), ("feu(?: de cheminee)?|cheminee", "feu de cheminee"), ("orages?|tonnerre", "orage"), ("piano(?: calme)?", "piano calme"))
_HEURE = re.compile(r"\b(?:a|pour) (\d{1,2}) ?(?:h|heures?)(?: ?(\d{2}|et demie?|et quart|moins le quart))?\b")


def son(t, options):
    """Le rang, dans la liste de la maison, du son nommé ; None s'il n'y en a pas."""
    for r, cle in _SONS:
        if re.search(rf"\b(?:{r})\b", t):
            i = next((i for i, o in enumerate(options) if plat(o) == cle or cle in plat(o)), None)
            if i is not None:
                return i
    return None


def reveil(texte, options=()):
    """→ {"quoi": "son"|"sons"|"enceinte"|"jours"|"jour", …} ; None si la phrase ne règle pas le réveil."""
    t = nu(texte)
    if not re.search(r"\breveil\b|\breveille[rsz]? ?(?:moi|nous)\b|\bme reveille[rsz]?\b", t) or re.search(r"\brappel|\bminuteur\b|\bvolets?\b", t):
        return None
    ask = oral.question(texte) or bool(re.match(r"(?:quel|c est quoi|liste|montre)", t))
    if ask:
        if re.search(r"\b(?:sons?|musiques?|sonneries?|bruits?)\b", t):
            return {"quoi": "sons"}
        return {"quoi": "sons"} if re.search(r"\benceinte\b", t) else None
    regle = re.match(r"(?:mets|met|mettre|regle|regler|change|changer|passe|choisis|prends|je prefere|programme|active)\b", t)
    if re.search(r"\b(?:avec|sur|pour|par|en|son|sonnerie|bruit|musique|du|de|des|un|une)\b", t):
        i = son(t, options)
        if i is not None and not jours(t):
            return {"quoi": "son", "i": i}
    if regle and re.search(r"\b(?:son|sonnerie|bruit|musique) (?:du|de mon|pour le|de) reveil\b|\breveil avec\b", t):
        return {"quoi": "sons", "inconnu": True}
    m = re.search(r"\b(?:sur|dans|au|a|depuis) (?:l |la |le |les )?(?:(?:enceinte|sonos) (?:du |de la |de l )?)?(bureau|salon|etage)\b", t)
    if m and not jours(t) and not _HEURE.search(t) and (regle or re.match(r"(?:le |mon )?reveil\b|reveille", t)):
        return {"quoi": "enceinte", "e": "salon" if m[1] == "salon" else "bureau"}
    J = jours(t)
    if not J:
        return None
    aj = re.match(r"(?:ajoute|rajoute|mets aussi|remets|coche|active aussi)\b", t)
    re_ = re.match(r"(?:enleve|retire|supprime|decoche|coupe|desactive|arrete)\b|(?:plus|pas) (?:de |le )?reveil\b", t)
    if re_ and (re.search(r"\b(?:tous les|les|chaque)\b", t) or re.search(r"\b(?:du|de mon) reveil\b", t)):
        return {"quoi": "jour", "j": J, "on": False}  # « pas de réveil demain » ou « … mercredi » reste une seule fois (pauses.py)
    if re_:
        return None
    if aj:
        return {"quoi": "jour", "j": J, "on": True}
    if len(J) == 1 and not re.search(r"\b(?:tous les|chaque|seulement|uniquement|que)\b", t):
        return None  # « réveil à 7 h samedi » : la maison sait déjà faire
    h = _HEURE.search(t)
    x = None
    if h:
        a, b = int(h[1]), {"et demi": 30, "et demie": 30, "et quart": 15, "moins le quart": -15}.get(h[2] or "", None)
        k = a * 60 + (b if b is not None else int(h[2] or 0))
        if a > 23 or not 0 <= k < 1440:
            return None
        x = f"{k // 60:02d}{k % 60:02d}"
    return {"quoi": "jours", "j": J, "h": x}

# ---------------------------------------------------------------- la musique

_OU = (("salon", r"salon|sejour"), ("bureau", r"bureau|etage"), ("sonos_2", r"sonos (?:2|deux)|roam|portable"))
_PRE = r"(?:(?:l )?enceinte |la sonos |(?:la )?musique )?(?:(?:dans|sur|au|a|du|de) )?(?:(?:le|la|les|l) )?(?:(?:enceinte|sonos) (?!2|deux)(?:du |de la |de l )?)?"


def enceinte(texte):
    """« ajoute le salon », « mets aussi la musique dans le bureau », « enlève la Sonos 2 » → (ajouter ou enlever, laquelle) ; None."""
    t = nu(texte)
    if oral.question(texte):
        return None
    for k, r in _OU:
        if re.fullmatch(rf"(?:ajoute|rajoute|mets aussi|met aussi|joue aussi|lance aussi|etends|etend) {_PRE}(?:{r})(?: (?:a la musique|aussi|en plus|avec))?", t) or re.fullmatch(rf"(?:mets|met|joue) (?:la musique )?(?:dans|sur|au|a) (?:le |la |l )?(?:sonos (?!2|deux)(?:du ))?(?:{r}) (?:aussi|en plus)", t):
            return "ajouter", k
        if re.fullmatch(rf"(?:enleve|retire|sors) {_PRE}(?:{r})(?: (?:de la musique|du groupe))?", t):
            return "enlever", k
    return None


PLAYLISTS = re.compile(r"^(?:(?:montre|affiche|liste|donne|dis|ouvre|voir|c est quoi|quelles sont|quelles|quoi comme|j ai quoi comme|tu as quoi comme|t as quoi comme|il y a quoi comme|on a quoi comme)(?: moi)? )?(?:(?:toutes )?(?:mes|les|nos) |j ai (?:comme )?)?playlists?(?: (?:j ai|on a|que j ai|disponibles?|favorites?|preferees?))?$")
TELE = ((re.compile(r"^(?:mets|met|mettre) (?:la |le )?(?:tele|tv|film|serie|episode|netflix|video) (?:en |sur )?pause$|^(?:mets|met|fais)(?: une| en)? pause (?:sur |a |de |du |pour )?(?:la |le )?(?:tele|tv|film|serie|episode|video)$|^pause (?:sur |de )?(?:la |le )?(?:tele|tv|film|serie|video)$|^(?:stoppe|arrete) (?:le film|la serie|la video|l episode)$"), "tele::pause", "La télé se met en pause", "La télé est en pause"),
        (re.compile(r"^(?:reprends|reprend|relance|remets|continue|redemarre) (?:la lecture (?:de |sur )?)?(?:la |le |l )?(?:tele|tv|film|serie|episode|video)$|^(?:enleve|retire) la pause (?:de |sur |du )(?:la |le )?(?:tele|tv|film|serie|video)$"), "tele::lecture", "La télé reprend", "La télé a repris"))


def tele(texte):
    t = nu(texte)
    return next(((l, d, f) for r, l, d, f in TELE if r.match(t)), None) if not oral.question(texte) else None

# ---------------------------------------------------------------- ouvrir un onglet

ONGLETS = (("les robots", r"robots?|aspirateurs?"), ("la musique", r"musique|sonos|enceintes"), ("le chauffage", r"chauffage|clim"), ("les caméras", r"cameras?"), ("la voiture", r"bmw|voiture|recharge"),
           ("les courses", r"(?:liste )?(?:(?:de )?courses|drive|biocoop)|liste"), ("les indicateurs", r"indicateurs?|energie|consommation"), ("tes mails", r"mails?"), ("les volets", r"volets?"), ("l'accueil maison", r"(?:ancien |vieil |vieux )?accueil(?: (?:maison|standard|classique|normal|habituel|avant))+|ancien accueil"), ("tes sujets", r"sujets?|suivis?"))
_ECRAN = r"(?:pop ?ups?|onglets?|pages?|ecrans?|fenetres?|feuilles?|menus?|tuiles?|cartes?)"


def onglet(texte):
    """« ouvre les robots », « montre le pop-up Volets » → son nom. « Ouvre les volets » reste un ordre."""
    m = re.fullmatch(rf"(?:(?:non|ok|et|stp|skynet|tu peux|je (?:veux|voudrais|voulais)) )*(?:ouvre|ouvres|ouvrir|montre|affiche|afficher|voir|va (?:sur|dans)|aller (?:sur|dans|a))(?: moi| nous)? (?P<r>.+?)(?: stp| merci)*", nu(texte)) or re.fullmatch(r"(?P<r>(?:ancien )?accueil (?:standard|classique|maison|d avant))(?: stp| merci)*", nu(texte))
    if not m:
        return None
    ecran = bool(re.search(rf"\b{_ECRAN}\b", m["r"]))
    n = re.sub(r"\s+", " ", re.sub(rf"\b{_ECRAN}\b|\b(?:le|la|les|l|de|du|des|d|mon|ma|mes|sur|a|au|aux|correspondante?|concernant|s appelle|nommee?|avec|pour|qui|parle|app|application|skynet|stp|merci)\b", " ", m["r"].replace("liste de courses", "courses"))).strip()
    if ecran and len(n.split()) <= 5:  # 0.57.2 : « le pop-up correspondant aux courses » : un seul écran nommé, c'est lui
        L = [nom for nom, r in ONGLETS if re.search(rf"\b(?:{r})\b", n)]
        if len(L) == 1 and not re.search(r"\b(?:recettes?|rappels?|agenda|colis|missions?|affaires?)\b", n):
            return L[0]
    return next((nom for nom, r in ONGLETS if re.fullmatch(rf"(?:(?:{r})(?: |$))+", n) and (ecran or nom != "les volets")), None)  # 0.57.0 : « pop-up voiture BMW », « la tuile BMW »

# ---------------------------------------------------------------- « détaille »

DETAILLE = re.compile(r"^(?:detaille[rz]?(?: moi| nous)?(?: (?:ca|ta reponse|un peu|tout|plus))*|(?:donne|dis)(?: m en| moi)? (?:plus|plus de details?|les details?|le detail)|(?:et )?(?:en|plus en) details?|plus de details?|le detail|c est tout|tu peux detailler|sois plus precis)$")
