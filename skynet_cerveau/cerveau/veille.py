"""0.40.0 — « préviens-moi quand … » : une chose à guetter, une seule fois, 24 h au plus.

Le cerveau regarde, note l'alerte dans son capteur ; une automatisation de la maison envoie la notification, et l'écran
montre un bandeau jusqu'à « OK, vu ». Aucune entité ici : les rôles viennent de la table privée."""

import datetime as dt
import re

import savoir
from savoir import duree, maj, nb, plat

DEMANDE = re.compile(r"^(?:(?:ok|et|tu peux|peux tu|est ce que tu peux|skynet|dis) )*(?:previens|prevenir|avertis|alerte|dis|notifie|fais|envoie)(?: |-)?(?:moi|nous|me)? ?(?:signe|savoir|une (?:alerte|notif(?:ication)?))? ?(?:des que |quand |lorsque |si |s |une fois que |au moment ou )(.+)$")
NB = r"(\d{1,3}(?: \d)?|" + "|".join(sorted(savoir.NOMBRES, key=len, reverse=True)) + r")"


def _n(x):
    x = x.strip()
    return float(x.replace(" ", ".")) if re.fullmatch(r"\d+(?: \d)?", x) else float(savoir.NOMBRES.get(x, 0))


def lire(texte, S):
    """→ {"c": condition, "dit": ce qu'on guette, "t": titre de l'alerte, "l": module} ; {"non": …} si c'est demandé mais pas compris ; None sinon."""
    t = plat(texte)
    m = DEMANDE.match(t)
    if not m:
        return None
    x = re.sub(r" (?:stp|s il te plait|svp|merci)$", "", m[1]).strip()
    T = S.t
    lieux = T.get("lieux") or []
    # une température
    g = re.search(r"\b(?:moins de|sous(?: les)?|en dessous de|en dessous des|inferieure? a|descend(?:ra)? (?:a|sous)|tombe (?:a|sous)|passe(?:ra)? sous(?: les)?) " + NB, x)
    h = re.search(r"\b(?:plus de|au dessus de|au dessus des|superieure? a|depasse(?:ra)?(?: les)?|monte (?:a|au dessus de)|passe(?:ra)? (?:au dessus de|les)|atteint(?: les)?|arrive a|(?:est|sera|soit) a) " + NB, x)
    if re.search(r"\b(?:voiture|bmw|batterie)\b", x) and (h or re.search(r"\ba " + NB, x)):
        k = _n((h or re.search(r"\ba " + NB, x))[1])
        return {"c": ["num", "auto_batterie", ">=", k], "dit": f"la voiture à {nb(k, 0)} %", "t": f"La voiture est à {nb(k, 0)} %", "l": "bmw"} if 5 <= k <= 100 else {"non": x}
    if (g or h) and re.search(r"\b(?:kw|kilowatts?|kva|watts?)\b", x):
        k = _n((g or h)[1])
        k = k if re.search(r"\bwatts?\b", x) else k * 1000
        return {"c": ["num", "watts", "<" if g else ">", k], "dit": f"la conso {'sous' if g else 'au-dessus de'} {nb(k / 1000)} kW", "t": f"La maison {'passe sous' if g else 'dépasse'} {nb(k / 1000)} kW", "l": "energie"}
    if g or h:
        L, _ = savoir._trouver_lieux(x, T)
        i = L[0] if L else (len(lieux) - 1 if re.search(r"\bdehors\b|\bexterieur", x) else 0)
        k = _n((g or h)[1])
        if not lieux or not -20 <= k <= 40 or not (L or re.search(r"\b(?:il fait|il fera|degres?|temperature|dehors)\b", x)):
            return {"non": x}
        ou = lieux[i][0]
        nom = maj(re.sub(r"^(?:au|à la|dans la|dans ta|dans)\s+", "", ou)) if ou != "dehors" else "Dehors"
        return {"c": ["num", lieux[i][2], "<" if g else ">=", k], "dit": f"{nb(k)}° {ou}, {'en dessous' if g else 'au-dessus'}", "t": f"{nom} {'sous' if g else 'à plus de' if not h or 'plus' in x else 'à'} {nb(k)}°", "l": "chauffage", "u": "°"}
    R = T.get("robots") or []
    un, _ = savoir._trouver(x, R, 2)
    fini = re.search(r"\bfini\w*|\btermin\w*|\brentr\w*|\barret\w*", x)
    if re.search(r"\b(?:robots?|aspirateurs?|menage)\b", x) and fini:
        i = un or [k for k, r in enumerate(R) if r[0] != "m1"]
        return {"c": ["fin", [R[k][3] for k in i], ["cleaning"], ["docked", "returning", "idle"]], "dit": "la fin du ménage" if len(i) > 1 else f"la fin du {R[i[0]][1]}", "t": "Le ménage est fini" if len(i) > 1 else f"Le {R[i[0]][1]} a fini", "l": "robots"}
    if re.search(r"\b(?:lave linge|machine|lessive|linge)\b", x) and fini:
        return {"c": ["fin", ["linge"], ["run", "pause"], ["stop"]], "dit": "la fin du lave-linge", "t": "Le lave-linge a fini", "l": "linge"}
    if re.search(r"\bfour\b", x):
        if re.search(r"\b(?:chaud|pret|prechauff\w*|temperature)\b", x):
            return {"c": ["four"], "dit": "le four chaud", "t": "Le four est chaud", "l": "four"}
        return {"c": ["fin", ["four"], ["on"], ["off"]], "dit": "la fin du four", "t": "Le four s'est éteint", "l": "four"} if fini or re.search(r"\beteint", x) else {"non": x}
    if re.search(r"\blave vaisselle\b", x) and fini:
        return {"c": ["bas", "lave_vaisselle_watts", 30, 600], "dit": "la fin du lave-vaisselle", "t": "Le lave-vaisselle a sans doute fini", "l": ""}
    if re.search(r"\b(?:voiture|bmw|recharge|charge)\b", x):
        if re.search(r"\b(?:chargee?|pleine|complete)\b", x) or fini:
            return {"c": ["etat", "auto_situation", ["chargee"]], "dit": "la voiture chargée", "t": "La voiture est chargée", "l": "bmw"}
        if re.search(r"\b(?:commence|demarre|se met a charger|charge)\b", x):
            return {"c": ["etat", "auto_situation", ["en_charge"]], "dit": "le début de la recharge", "t": "La voiture charge", "l": "bmw"}
        if re.search(r"\b(?:rentre\w*|arrive\w*|a la maison|la)\b", x):
            return {"c": ["etat", "auto_lieu", ["home"]], "dit": "le retour de la voiture", "t": "La voiture est à la maison", "l": "bmw"}
    G = T.get("personnes") or []
    qui, _ = savoir._trouver(x, G, 2)
    qui = [i for i in qui if i]
    if qui:
        e, nom, _, f = G[qui[0]][:4]
        fem = f == "f"
        if re.search(r"\b(?:part|partie?|partira|quitte|s en va)\b", x):
            du = bool(re.search(r"\b(?:travail|boulot|bureau)\b", x))
            z = (S.E.get(e) or {}).get("state")
            if du:  # il faut d'abord l'avoir vue au travail (une zone qui n'est ni la maison, ni la route)
                return {"c": ["travail", e], "dit": f"le départ {'d’' if nom[0] in 'AEIOU' else 'de '}{nom}".replace("’", "'") + " du travail", "t": f"{nom} est parti{'e' if fem else ''} du travail", "l": ""}
            return {"c": ["quitte", e, [z] if du or z not in ("home", "not_home") else ["home"]], "dit": f"le départ {'d’' if nom[0] in 'AEIOU' else 'de '}{nom}".replace("’", "'") + (" du travail" if du or z not in ("home", "not_home") else ""), "t": f"{nom} est parti{'e' if fem else ''}" + (" du travail" if du or z not in ("home", "not_home") else ""), "l": ""}
        if re.search(r"\b(?:arrive\w*|rentre\w*|la|revient|a la maison|retour)\b", x):
            return {"c": ["etat", e, ["home"]], "dit": f"l'arrivée {'d’' if nom[0] in 'AEIOU' else 'de '}{nom}".replace("’", "'"), "t": f"{nom} est arrivé{'e' if fem else ''}", "l": ""}
    if re.search(r"\b(?:pleut|pleuvoir|pleuvra|pluie|il va pleuvoir)\b", x):
        return {"c": ["pluie"], "dit": "la pluie", "t": "Il va pleuvoir", "l": ""}
    if re.search(r"\b(?:neige|neiger|neigera)\b", x):
        return {"c": ["meteo", ["snowy", "snowy-rainy"]], "dit": "la neige", "t": "Il neige", "l": ""}
    if re.search(r"\bheures? creuses?\b", x):
        return {"c": ["etat", "periode", ["hc"]], "dit": "les heures creuses", "t": "Heures creuses", "l": "energie"}
    if re.search(r"\binternet|wifi\b", x):
        return {"c": ["etat", "internet", ["on"]], "dit": "le retour d'internet", "t": "Internet est revenu", "l": ""} if re.search(r"\brevien|\bremarche|\bretabli", x) else {"c": ["etat", "internet", ["off"]], "dit": "une coupure d'internet", "t": "Internet est coupé", "l": ""}
    if re.search(r"\b(?:tele|tv)\b", x) and re.search(r"\b(?:allum\w*|etein\w*)", x):
        on = "allum" in x
        return {"c": ["etat", "tele", ["on" if on else "off"]], "dit": f"la télé {'allumée' if on else 'éteinte'}", "t": f"La télé s'est {'allumée' if on else 'éteinte'}", "l": ""}
    if re.search(r"\bchauffage\b|\bclim\b", x) and re.search(r"\b(?:allum\w*|demarr\w*|coup\w*|arret\w*|etein\w*|repart|reprend)", x):
        on = bool(re.search(r"allum|demarr|repart|reprend", x))
        return {"c": ["etat", "chauffage", ["chaud19", "chaud21", "chaud22"] if on else ["off"]], "dit": f"le chauffage {'allumé' if on else 'coupé'}", "t": f"Le chauffage {'démarre' if on else 'est coupé'}", "l": "chauffage"}
    if re.search(r"\bvolets?\b", x) and re.search(r"\bferm\w*|\bouver\w*|\bouvr\w*", x):
        f = "ferm" in x
        V = [v[3] for v in T.get("volets") or []]
        return {"c": ["tous", V, ["closed"] if f else ["open"]], "dit": f"les volets {'fermés' if f else 'ouverts'}", "t": f"Les volets sont tous {'fermés' if f else 'ouverts'}", "l": "volets"}
    if re.search(r"\b(?:quelqu un|du monde|une personne|un livreur|le livreur|le facteur)\b", x) and T.get("cameras_personne"):
        return {"c": ["un", [e for _, e in T["cameras_personne"]], ["on"]], "dit": "quelqu'un devant la maison", "t": "Quelqu'un est devant la maison", "l": "cameras"}
    return {"non": x}


def vrai(c, S):
    """La condition est-elle remplie en ce moment ? None : la maison ne le dit pas."""
    k = c[0]
    if k == "num":
        v = S.f(c[1]) if c[1] != "auto_batterie" or S.f("auto_batterie") is not None else S.f("auto_batterie2")
        return None if v is None else {"<": v < c[3], ">": v > c[3], ">=": v >= c[3]}[c[2]]
    if k == "etat":
        v = S.s(c[1])
        return None if v is None else v in c[2]
    if k == "quitte":
        v = S.s(c[1])
        return None if v is None else v not in c[2]
    if k == "travail":
        v = S.s(c[1])
        return None if v in (None, "unknown", "unavailable") else v in ("home", "not_home")
    if k == "fin":  # fini = plus aucun en route
        V = [S.s(e) for e in c[1]]
        return None if all(v is None for v in V) else not any(v in c[2] for v in V if v)
    if k == "tous":
        V = [S.s(e) for e in c[1]]
        return None if any(v is None for v in V) else all(v in c[2] for v in V)
    if k == "un":
        return any(S.s(e) in c[2] for e in c[1])
    if k == "bas":
        v = S.f(c[1])
        return None if v is None else v < c[2]
    if k == "four":
        a, b = S.f("four_temp"), S.f("four_consigne")
        return None if S.s("four") is None else S.s("four") == "on" and a is not None and b is not None and b > 30 and a >= b - 5
    if k in ("pluie", "meteo"):
        w = next((x.get("state") for e, x in S.E.items() if e.startswith("weather.")), None)
        if k == "meteo":
            return None if w is None else w in c[1]
        p = S.q(S.s("pluie"))
        return w in ("rainy", "pouring", "lightning-rainy", "snowy-rainy") or bool(p and dt.timedelta(0) <= p - S.n <= dt.timedelta(minutes=45))
    return None


def detail(v, S):
    """La ligne sous le titre : la mesure, et l'heure."""
    c, h = v["c"], f"{S.n:%H:%M}"
    if c[0] == "num":
        x = S.f(c[1])
        if x is not None and v.get("u") == "°":
            return f"{nb(x)}° à {h}"
    if c[0] == "pluie":
        p = S.q(S.s("pluie"))
        return f"Vers {p:%H:%M}" if p and p > S.n else f"Depuis {h}"
    return f"À {h}"


def sens_deja(v, S):
    """Déjà vrai au moment où il demande : ce qu'on lui répond, ou "" si on guette la prochaine fois."""
    c = v["c"]
    if c[0] in ("fin", "travail", "bas", "un"):
        return "attend"  # rien ne tourne : la fin du prochain passage
    return "deja"
