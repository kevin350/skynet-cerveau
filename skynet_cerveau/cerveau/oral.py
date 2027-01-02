"""0.43.0 — à l'oral, le point d'interrogation ne se dit pas : la dictée met un point, ou rien. Une question se reconnaît donc à sa
tournure. Un seul endroit pour cette règle ; les fichiers qui lisent un ordre l'appellent avant de croire qu'on leur demande d'agir.
Rien n'est lancé ici, et dans le doute la phrase n'est pas un ordre. Aucun nom ni entité."""

import re

from savoir import plat

_MOTS = re.compile(r"\b(?:quoi|combien|pourquoi|comment|quand est ce|c est quand|jusqu a quand|depuis quand|quel(?:le)?s?|lequel|laquelle|lesquel(?:le)?s|est ce qu(?:e|il|elle|on)|qu est ce)\b|^(?:qui|quand)\b|\bquand$")
_OU = re.compile(r"(?:^|\bc'est |\best |\bsont )où\b|\boù$", re.I)


def question(texte):
    """Vrai si la phrase interroge, avec ou sans « ? » : « il manque quoi », « c'est quand », « jusqu'à quand »."""
    t = str(texte or "").replace("’", "'").strip()
    return t.endswith("?") or bool(_MOTS.search(plat(t))) or bool(_OU.search(t.rstrip(" .!")))


# « il faut sortir la poubelle » : une chose à faire, pas un article. Un nom qui finit comme un verbe reste un article.
_A_FAIRE = re.compile(r"^(?:il (?:nous |me )?(?:faut|faudrait)|note) (?:(?:qu(?:e|on|il|elle)?|pas|aussi|penser a|se|s|me|m|le|la|les|l|y|en) )*(?!(?:beurre|sucre|poivre|gingembre|concombre|papier|dessert|cidre|vinaigre|camembert|biere|bieres|cahier|poire|fer|litre|cire)\b)\w{2,}(?:er|ir|re)\b")
_VAGUE = re.compile(r"\b(?:quelque chose|quelqu un|des choses|des trucs|un truc|rien|tout)\b")


def a_faire(texte):
    """Vrai pour « il faut appeler le garage », « il manque quelque chose » : rien à mettre dans une liste de courses."""
    t = plat(texte)
    if re.match(r"^il (?:nous |me )?(?:faut|faudrait) qu\b", t):
        return True
    m = _A_FAIRE.match(t)
    return bool(_VAGUE.search(t)) or bool(m) and not re.match(r"^(?:il (?:nous |me )?(?:faut|faudrait)|note) (?:la|le|les|l) \w+$", t)


# « rappels de demain », « programme de la semaine », « rappelle-moi ce que j'ai demain » : il veut lire, pas créer
_JOUR = r"(?:aujourd hui|demain|apres demain|ce (?:matin|soir|week ?end|mois)|cet apres midi|cette semaine|(?:de |pour )?la (?:semaine|journee|soiree|matinee)|(?:du |de |pour )?(?:jour|week ?end|mois|matin|soir)|la semaine prochaine|(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?: prochain)?)"
_LISTE = re.compile(r"^(?:rappels?|programme)(?: (?:de|du|d|en|pour|prevus?|a venir|qui restent|restants?|a faire))* ?(?:" + _JOUR + r"|en retard|retard)(?: (?:matin|soir|apres midi))?(?: (?:c est quoi|il y a quoi|lesquels))?$")
_FIN = re.compile(r"^(?:rappel|programme)\b(?! moi\b).*\b(?:c est (?:quoi|quand|a quelle heure)|a quelle heure|quand)$")
_REDIS = re.compile(r"^(?:rappell?e?s?[ -]?moi|rappeler) (?:un peu |juste |vite |encore )?(?:ce qu(?:e|i|il|elle|on)?\b|a quelle heure\b|quelle heure\b|quel(?:le)?s?\b|combien\b|comment\b|pourquoi\b|qui (?:est|a|vient|passe|doit)\b|ou (?:est|sont|se|c est|j ai|je|on)\b|quand (?:est|c est|sont|passe|passent|arrive|arrivent|a lieu|ont lieu|commence|finit|tombe)\b"
                    r"|si (?:j ai|je dois|on a|on doit|il y a|c est)\b|(?:le |mon |l )(?:code|numero|adresse|horaire|heure|nom|prix|montant)\b|la (?:date|taille|reference)\b)")
_A_POSER = re.compile(r"\b(?:de|d|a) (?:ne pas |lui |leur |le |la |les |l |m |me |y |en )*(?:\w+(?:er|ir)|faire|refaire|mettre|remettre|prendre|reprendre|rendre|repondre|vendre|ecrire|lire|relire|dire|inscrire|descendre|attendre|eteindre|peindre|suivre|conduire|boire|resoudre)\b|\b(?:dans|d ici) (?:\d+|une?|deux|trois|cinq|dix|quinze) (?:min\w*|heures?|h|jours?|semaines?)\b|\ba \d{1,2}(?: ?h\b| heures?\b| \d{2}\b)|\ba (?:midi|minuit)\b")


def _sans_nom(texte):
    return re.sub(r"^(?:(?:dis|hey|ok|et|alors|bon|euh|tu peux|peux tu|est ce que tu peux) )*(?:skynet )?(?:(?:tu peux|peux tu|est ce que tu peux) )?(?:me )?", "", plat(texte))


def rappel_a_lire(texte):
    """Vrai si la phrase commence comme un rappel mais demande une information. « Rappel demain 9h dentiste » n'en est pas une."""
    t = _sans_nom(texte)
    if _LISTE.match(t):
        return True
    if _A_POSER.search(re.sub(r"\ba (?:quelle|faire|prevoir)\b", " ", t)):
        return False  # une heure, un délai ou « de … » : un vrai rappel (« rappelle-moi ce soir de voir combien ça coûte »)
    return bool(_FIN.match(t) or _REDIS.match(t))


def coeur(texte):
    """« rappelle-moi à quelle heure est le Drive » → « à quelle heure est le Drive » : la question seule, que la suite connaît."""
    if not rappel_a_lire(texte):
        return texte
    t = re.sub(r"^\W*(?:(?:dis|hey|ok|et|alors|bon|euh)[\s,]+)*(?:(?:skynet|sk[yi] ?os)[\s,.:]*)?(?:(?:tu peux|peux-tu|est-ce que tu peux) )?(?:me )?(?:rappell?e?s?[- ]?moi|rappeler)\s+(?:(?:un peu|juste|vite|encore)\s+)?", "", str(texte or "").strip(), flags=re.I)
    m = re.match(r"^ce qu(?:e |')(?:j'ai à faire|j'ai de prévu|j'ai|je dois faire|on a)\s+(?:(?:à faire|de prévu|pour)\s+)*(demain|aujourd'hui|ce soir|cette semaine)\b\W*$", t.replace("’", "'"), re.I)
    if m:  # 0.43.1 : « programme de … » n'est jamais pris pour la suite de la question d'avant, « j'ai quoi demain » peut l'être
        j = m[1].lower()
        return "programme de la semaine" if j == "cette semaine" else "programme d'aujourd'hui" if j == "aujourd'hui" else f"programme de {j}"
    return t or texte
