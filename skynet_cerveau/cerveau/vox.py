"""0.80.0 — SkyVox : une conversation audio. La page écoute, et chaque phrase arrive ici comme s'il l'avait écrite, avec un réglage : « Maison seule » ou « avec Claude ».

Maison seule : la maison répond, ou elle dit non. Jamais Claude pour répondre (seuls un rappel dicté et « retiens que… » sont lus par le petit modèle, moins d'un centime).
La phrase pas comprise est gardée telle qu'il l'a dite : elle sert la nuit (appris.py), et il peut l'expliquer tout de suite : « je voulais dire … », « quand je dis … ça veut dire … ».
Rien de personnel dans ce fichier."""
import json
import re
import threading

from savoir import plat

PREFIXE = "§vox "
PERMIS = ("rappels_voix", "memoire")  # lus par le petit modèle : sans eux, ni rappel dicté ni « retiens que… »
ETAT = threading.local()
MEMOIRE = 300  # secondes pendant lesquelles « je voulais dire … » parle encore de la phrase refusée
NON = "Non, la maison ne sait pas répondre à ça"
GARDE = "Ta phrase est gardée pour lui apprendre"


class MaisonSeule(Exception):
    """La maison n'a pas la réponse, et il n'a pas voulu de Claude."""


def seule():
    return bool(getattr(ETAT, "on", False))


def verifier(tache=""):
    """Le filet : aucun appel à Claude ne part tant que la demande en cours est « Maison seule »."""
    if seule() and tache not in PERMIS:
        raise MaisonSeule(tache)


class Seule:
    def __init__(self, oui):
        self.oui = oui

    def __enter__(self):
        self.avant, ETAT.on = seule(), self.oui

    def __exit__(self, *a):
        ETAT.on = self.avant


def lire(texte):
    """« §vox {"t": la phrase, "c": 1 si Claude a le droit} » → (phrase, Claude permis) ; None si ce n'en est pas une."""
    if not str(texte).startswith(PREFIXE):
        return None
    try:
        d = json.loads(texte[len(PREFIXE):])
        t = re.sub(r"\s+", " ", str(d.get("t") or "")).strip()
        return (t, bool(d.get("c"))) if t else None
    except (ValueError, AttributeError):
        return None


A_CLAUDE = re.compile(r"^(?:(?:ok|oui|bon|alors|et|vas y|non) )*(?:demande|passe|envoie|pose)(?: la question| le| la| lui| ca)?(?: la)? a claude(?: (?:stp|merci|s il te plait))*$")
VOULAIS = re.compile(r"^\s*(?:(?:non|ah|euh|mais|en fait|pardon)[\s,]+)*(?:je (?:voulais|veux) dire|je voulais demander|c['’]est[ -]à[ -]dire)\s*[:,]?\s*[«\"]?\s*(.+?)\s*[»\"]?\s*[.!]*$", re.I)
QUAND = re.compile(r"^\s*(?:(?:retiens|note)[\s,]+(?:que )?)?quand je (?:te |vous )?dis\s*[:,]?\s*[«\"]?\s*(.+?)\s*[»\"]?\s*,?\s*(?:ça|ca|cela)\s+(?:veut|voulait)\s+dire\s*[:,]?\s*[«\"]?\s*(.+?)\s*[»\"]?\s*[.!]*$", re.I)
PAS_COMPRISES = re.compile(r"^(?:(?:et|dis|montre|affiche|quelles sont|c est quoi|liste) )*(?:(?:les|mes) phrases (?:que )?(?:tu n as |n a |la maison n a |vous n avez )?pas (?:comprises?|compris)|(?:quelles |tu n as pas compris quelles )phrases(?: (?:est ce que )?(?:tu|la maison) n (?:as|a) pas comprises?)?|(?:tu|la maison) n (?:as|a) pas compris quoi)$")


def a_claude(texte):
    return bool(A_CLAUDE.match(plat(texte)))


def voulait(texte):
    m = VOULAIS.match(texte)
    return m[1] if m else None


def quand(texte):
    m = QUAND.match(texte)
    return (m[1].strip(" ,"), m[2].strip(" ,")) if m else None


def pas_comprises(texte):
    return bool(PAS_COMPRISES.match(re.sub(r"\s*\?$", "", plat(texte)).strip()))


def refus(phrase, sous=GARDE):
    """Ce qu'il voit et entend. Le bouton envoie la même phrase à Claude, pour cette fois."""
    return {"essentiel": NON, "sous": sous, "suite": "", "sait": False, "refus": 1, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""}, "sources": [],
            "maison": {"genre": "preciser", "vu": True, "claude": 1, "choix": [{"nom": "Demander à Claude", "phrase": phrase, "mot": "Demander"}]},
            "texte": f"{NON}. {sous}.", "texte_court": f"{NON}.", "ecrit_par": "la maison · gratuit", "cout_eur": 0}
