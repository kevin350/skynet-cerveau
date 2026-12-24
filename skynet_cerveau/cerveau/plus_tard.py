"""0.36.0 — un ordre pour plus tard (« éteins la télé dans 30 minutes », « ferme les volets à 22 h », « allume le sapin à la tombée de la nuit »).

Ici, seulement la lecture : l'heure est retirée de la phrase, et ce qui reste doit être un ordre que la maison connaît (à l'appelant de le vérifier).
Rien n'est lancé, rien n'est gardé dans ce fichier."""
import datetime as dt
import re

NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20,
           "vingt-cinq": 25, "trente": 30, "quarante": 40, "quarante-cinq": 45, "cinquante": 50}
_N = r"(?:\d{1,3}|" + "|".join(sorted(NOMBRES, key=len, reverse=True)) + r")"
# ces demandes-là ont déjà leur propre idée de l'heure, ou ne partent pas « plus tard »
SAUF = re.compile(r"r[ée]veil|minuteur|timer|chrono|alarme|rappel|pr[ée]viens|note|jusqu['’ ]|pendant|agenda|rendez|\?\s*$|^(?:est-ce|combien|quand|quel|qui|où|ou )", re.I)
_DANS = re.compile(r"[\s,]*\b(?:dans|d'ici)\s+(?:(?P<demi>une demi[- ]heure|la demi[- ]heure)|(?P<quart>un quart d'heure|un petit quart d'heure)|(?P<troisq>trois quarts d'heure)|"
                   r"(?P<n>" + _N + r")\s*(?P<u>secondes?|s\b|minutes?|mins?\b|mn\b|m\b|heures?|h(?=\d|\b))(?:\s*(?:et\s+)?(?P<plus>demie?|quart|" + _N + r")\b(?:\s*(?:minutes?|mins?|mn))?)?)", re.I)
_JOUR = r"(?P<jour>aujourd'hui|demain|apr[èe]s[- ]demain|ce soir|cette nuit|ce midi|cet apr[èe]s[- ]midi|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)?(?:\s+(?P<part>matin|midi|apr[èe]s[- ]midi|soir))?"
_HEURE = (r"(?:à|a|vers|pour|dès|des|sur les|autour de)\s+(?:(?P<mot>midi|minuit)|(?P<h>\d{1,2})\s*(?:h(?:eures?)?\b|h(?=\d)|:(?=\d{2})))(?:\s*(?P<m>\d{1,2}\b|et demie?|et quart|moins (?:le )?quart|moins \d{1,2}))?"
          r"(?:\s*(?:du |le |de l')?(?P<fin>matin|soir|apr[èe]s[- ]midi)\b)?")
_A = re.compile(r"[\s,]*(?:\b" + _JOUR + r"[\s,]+)?\b" + _HEURE + r"(?:[\s,]+(?P<jour2>aujourd'hui|demain|apr[èe]s[- ]demain|ce soir|cette nuit|cet apr[èe]s[- ]midi|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?:\s+(?P<part2>matin|midi|apr[èe]s[- ]midi|soir))?)?", re.I)
_VAGUE = re.compile(r"[\s,]*\b(?:pour )?(?:(?P<jour>demain|apr[èe]s[- ]demain|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?:\s+(?P<part>matin|midi|apr[èe]s[- ]midi|soir))?|(?P<bientot>ce soir|cette nuit|cet apr[èe]s[- ]midi|dans la soir[ée]e|dans la journ[ée]e|tout à l'heure|toute à l'heure|plus tard|tant[ôo]t))\b", re.I)
_NUIT = re.compile(r"[\s,]*\b(?:(?:au|à partir du) coucher (?:du|de) soleil|à la (?:tomb[ée]e de la )?nuit(?: tomb[ée]e)?|(?:quand|d[èe]s que) (?:la nuit tombe(?:ra)?|il fe?ra nuit|il fait nuit|le soleil (?:se )?couche(?:ra)?))\b", re.I)
_EVENEMENT = re.compile(r"\b(?:quand|d[èe]s que|une fois que|lorsque)\s+(?:j|je|on|tu|il|elle|ils|elles|le|la|les|l'|[A-ZÀ-Þ]\w+)\b", re.I)
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def _nb(x):
    return int(x) if str(x).isdigit() else NOMBRES.get(str(x).lower(), 0)


def _reste(texte, m):
    """La phrase sans le morceau qui dit l'heure."""
    t = (texte[:m.start()] + " " + texte[m.end():]).strip(" ,.")
    return re.sub(r"\s+", " ", re.sub(r"^(?:et|alors|,)\s+", "", t)).strip()


def _jour(mot, n):
    """La date dite (« demain », « jeudi »), ou None."""
    m = (mot or "").lower().replace("è", "e").replace("-", " ")
    if m.startswith("apres"):
        return n.date() + dt.timedelta(days=2)
    if m.startswith("demain"):
        return n.date() + dt.timedelta(days=1)
    if m in JOURS:
        return n.date() + dt.timedelta(days=(JOURS.index(m) - n.weekday()) % 7 or 7)
    return n.date() if m else None


def lire(texte, n, coucher=None):
    """None : pas d'heure dans la phrase. Sinon {"phrase": l'ordre sans l'heure, "quand": datetime} ou, à la place de « quand » :
    "flou" : (jour, moment) dit sans l'heure ; "deux" : deux heures possibles ; "evenement" : attendre quelque chose, qu'il ne sait pas faire."""
    t = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip()
    if SAUF.search(t) or len(t) > 160:
        return None
    m = _DANS.search(t)
    if m:
        if m["demi"]:
            s = 1800
        elif m["quart"]:
            s = 900
        elif m["troisq"]:
            s = 2700
        else:
            k, u = _nb(m["n"]), m["u"].lower()
            s = k * (1 if u.startswith("s") else 3600 if u.startswith("h") else 60)
            if m["plus"] and u.startswith("h"):
                s += {"demi": 1800, "demie": 1800, "quart": 900}.get(m["plus"].lower(), _nb(m["plus"]) * 60)
        return {"phrase": _reste(t, m), "quand": n + dt.timedelta(seconds=s)} if s else None
    m = _NUIT.search(t)
    if m:
        c = coucher if coucher and coucher > n else None
        return {"phrase": _reste(t, m), "quand": c + dt.timedelta(minutes=10)} if c else {"phrase": _reste(t, m), "flou": ("", "ce soir")}
    m = _A.search(t)
    if m:
        jour = m["jour"] or m["jour2"] or ""
        part = " ".join(x for x in (m["part"], m["part2"], m["fin"], jour if jour.lower().startswith(("ce", "cet")) else "") if x).lower()
        h = {"midi": 12, "minuit": 0}.get((m["mot"] or "").lower())
        h = int(m["h"]) if h is None else h
        x = (m["m"] or "").lower()
        mn = 30 if "demi" in x else 15 if x == "et quart" else -15 if x.startswith("moins") and "quart" in x else -int(re.sub(r"\D", "", x)) if x.startswith("moins") else int(x or 0)
        if h > 23 or mn > 59:
            return None
        if h < 12 and re.search(r"soir|apr[èe]s|nuit", part) and not (h < 6 and "nuit" in part) and m["mot"] is None:
            h += 12
        d = _jour("" if jour.lower().startswith(("ce", "cet")) else jour, n)
        q = dt.datetime.combine(d or n.date(), dt.time(h), n.tzinfo) + dt.timedelta(minutes=mn)
        if (m["mot"] or "").lower() == "minuit" and (d is None or jour.lower().startswith("ce")):
            q += dt.timedelta(days=1)
        elif d is None and q <= n + dt.timedelta(seconds=30):  # l'heure est passée : ce soir (12 h de plus), ou demain
            soir = q + dt.timedelta(hours=12)
            if h < 12 and soir > n and not re.search("matin|nuit", part):
                return {"phrase": _reste(t, m), "deux": [soir, q + dt.timedelta(days=1)]}
            q += dt.timedelta(days=1)
        return {"phrase": _reste(t, m), "quand": q}
    m = _VAGUE.search(t)
    if m:
        return {"phrase": _reste(t, m), "flou": ((m["jour"] or "").lower(), (m["part"] or m["bientot"] or "").lower())}
    m = _EVENEMENT.search(t)
    if m:
        return {"phrase": t[:m.start()].strip(" ,") or t[m.end():].strip(" ,"), "evenement": True}
    return None


_PENDANT = re.compile(r"[\s,]+(?:(?:pendant|durant|pour)\s+(?P<d>(?:" + _N + r"|une?|la|le|toute|un quart|trois quarts)\b.{0,30}?)|jusqu['’ ]\s?(?:à|a|au)\s+(?P<j>.{2,30}?)|(?P<nuit>cette nuit|toute la nuit))\s*$", re.I)


def pendant(texte, n):
    """« allume le sapin pendant 2 heures », « coupe la musique jusqu'à 22 h » → {"phrase": l'ordre nu, "fin": datetime ou None (pas comprise), "nuit": vrai si « toute la nuit »}. None : pas de durée dans la phrase."""
    t = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip(" .!")
    t = re.sub(r"[\s,]+((?:pendant|durant|jusqu['’ ]\s?(?:à|a|au))\s+[^,]{1,25}?)\s+((?:dans|sur)\s+(?:le|la|l'|les|toute)\b.{2,20}|au salon|partout|en bas|en haut|à l'étage)$", r" \2 \1", t, flags=re.I)  # « du jazz jusqu'à 22 h dans le bureau »
    m = _PENDANT.search(t)
    if not m or re.search(r"r[ée]veil|minuteur|timer|rappel|automatique|auto\b|absent|alerte|cam[ée]ra|note|\?\s*$", t, re.I):
        return None
    ph = t[:m.start()].strip(" ,")
    if m["nuit"]:
        return {"phrase": ph, "fin": None, "nuit": True}
    if m["d"]:
        d = re.sub(r"^une?\s+(?=heure)", "1 ", m["d"].strip(), flags=re.I)
        x = None if re.match(r"(?:la|le|toute)\b", d, re.I) else lire("ORDRE dans " + d, n)
        return {"phrase": ph, "fin": x["quand"] if x and x["phrase"] == "ORDRE" and x.get("quand") else None, "nuit": bool(re.match(r"(?:toute )?la nuit", d, re.I))}
    j = m["j"].strip()
    if re.match(r"\d+\s*(?:%|pour ?cents?|degr|°|$)", j, re.I) or re.search(r"nouvel ordre|ce que\b", j, re.I):  # « charge la voiture jusqu'à 80 % »
        return None
    j = {"demain": "demain à 8h", "demain matin": "demain à 8h", "demain midi": "demain à midi", "demain soir": "demain à 20h", "ce soir": "à 20h", "midi": "à midi", "minuit": "à minuit"}.get(j.lower(), j)
    if re.match(r"\d{1,2}\s*(?:h|:)", j):
        j = "à " + j
    x = lire("ORDRE " + j, n)
    q = (x.get("quand") or (x.get("deux") or [None])[0]) if x and x["phrase"] == "ORDRE" else None
    return {"phrase": ph, "fin": q, "nuit": False}


def heures(flou, n):
    """Trois heures à proposer quand il n'a dit que le moment (« ce soir », « demain matin »)."""
    jour, part = flou
    d = _jour(jour, n) or n.date()
    l = {"matin": (8, 9, 10), "midi": (12, 13, 14), "soir": (19, 20, 21)}.get(part.split(" ")[-1], (14, 15, 16) if "midi" in part else (19, 20, 21) if part in ("ce soir", "dans la soirée") else (22, 23, 0) if "nuit" in part else (9, 14, 18) if jour else ())
    q = [dt.datetime.combine(d + dt.timedelta(days=1 if h == 0 else 0), dt.time(h), n.tzinfo) for h in l]
    q = [x for x in q if x > n + dt.timedelta(minutes=5)]
    if not q or not jour and len(q) < 2:  # « plus tard », ou la soirée est déjà bien entamée
        r = n.replace(second=0, microsecond=0)
        q = [r + dt.timedelta(minutes=30), r + dt.timedelta(hours=1), r + dt.timedelta(hours=2)]
    return q[:3]


def dire(q, n, seul=False):
    """« À 22:00 », « Demain à 07:00 », « Samedi à 08:00 »."""
    h = q.strftime("%H:%M")
    k = (q.date() - n.date()).days
    j = "" if k == 0 else "cette nuit " if k == 1 and q.hour < 5 <= n.hour else "demain " if k == 1 else JOURS[q.weekday()] + " "
    return (j + "à " + h) if not seul else (j.strip().capitalize() + " " if j else "") + h
