"""0.79.0 : l'agenda et les rappels qui se croisent.

Une seule règle : tout ce qui a une heure et un lieu est un endroit où il doit être, d'où que ça vienne (un rappel avec un lieu, un rendez-vous, un retrait, une sortie).
Avec les réceptions, ce sont les moments où il est « pris ». Deux choses en sortent :
- un rappel qui tombe pendant qu'il est pris : dit dans les briefs, tant que c'est encore le cas. Lui seul décide : il le fait avant, il le bouge, ou il le laisse ;
- deux endroits en même temps : une vraie alerte, dès que le deuxième est noté, seulement s'il n'a pas le temps d'aller de l'un à l'autre.
Ici rien n'est écrit ni déplacé : on lit, on compare, on dit. Les durées de route sont estimées à vol d'oiseau, jamais présentées comme exactes."""
import datetime as dt
import hashlib
import json
import math
import re

import agenda

AVANT = dt.timedelta(minutes=15)  # un rappel qui tombe juste avant le départ gêne aussi
SOUPLE, SORTIE, RDV = dt.timedelta(minutes=30), dt.timedelta(hours=2), dt.timedelta(minutes=45)  # durées supposées sans heure de fin
LIEU = re.compile(r"\[lieu\] (\{[^\n]*\})")
PRES, VOISIN = 1.5, 3.0  # km : même endroit ; même coin, pour deux courses


def _objet(t):
    try:
        o = json.loads(t or "")
        return o if isinstance(o, dict) else {}
    except ValueError:
        return {}


def _date(v, tz):
    try:
        d = dt.datetime.fromisoformat(str(v))
    except ValueError:
        return None
    return d.replace(tzinfo=tz) if d.tzinfo is None else d.astimezone(tz)


def _nb(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def lieu(desc):
    """Le lieu que porte un rappel : {n, la, lo, m, g, ag} ou None."""
    m = LIEU.search(desc or "")
    o = _objet(m.group(1)) if m else {}
    return o if o.get("la") and o.get("lo") else None


def km(a, b):
    (x, y), (u, v) = a, b
    p = math.pi / 180
    h = math.sin((u - x) * p / 2) ** 2 + math.cos(x * p) * math.cos(u * p) * math.sin((v - y) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def route(a, b):
    """Minutes en voiture, à la louche ; 0 si un des deux endroits est inconnu."""
    return round(km(a, b) * 1.35 / 48 * 60) if a and b else 0


def hm(d):
    return f"{d:%H:%M}"


def _chez(p):
    return f"chez {'le ' if re.match(r'Dr\b', p) else ''}{p}" if p else "à ton rendez-vous"


def titre_lieu(t, n):
    """« Passer à la Jardinerie » → « Jardinerie » quand c'est le nom du lieu ; sinon le titre du rappel."""
    t = re.sub(r"^!\s*", "", str(t or "")).strip()
    r = re.sub(r"^(?:passer|aller|filer|repasser) (?:à |a |au |aux |chez )?(?:la |le |les |l['’])?", "", t, flags=re.I)
    return n if n and agenda.plat(r) == agenda.plat(n) else t


def endroits(rappels, suivis, ag, tz, maison=None):
    """Tous les moments où il est pris, dehors ou à recevoir. rappels, suivis : les lignes ouvertes des deux listes."""
    E, deja, routes = [], set(), {}
    R = []
    for i in rappels or []:
        d, l = _date(i.get("due"), tz), lieu(i.get("description"))
        if i.get("status") == "completed" or not d or not l:
            continue
        if l.get("ag"):  # le départ d'une sortie déjà dans l'agenda
            routes[str(l["ag"])] = l
        else:
            R.append((i, d, l))
    parrap = {i.get("uid"): (d, l) for i, d, l in R}
    for i in suivis or []:
        o = _objet(i.get("description"))
        if i.get("status") == "completed" or o.get("k") not in ("rdv", "drive") or o.get("an") or o.get("fa"):
            continue
        deb = _date(o.get("deb"), tz)
        if not deb:
            continue
        deja.add(o.get("ra"))
        if o["k"] == "rdv" and o.get("am"):  # l'autre adulte y va : affiché dans l'agenda, mais il n'est pas pris
            continue
        ll = [_nb(x) for x in str(o.get("ll") or "").split(",")]
        pos = tuple(ll) if len(ll) == 2 and all(ll) else None
        if o["k"] == "rdv":
            fin = _date(o.get("fin"), tz)
            E.append({"id": f"r{o.get('n') or i.get('uid')}", "k": "rdv", "t": "Rdv " + (o.get("p") or "") if o.get("p") else "Rendez-vous", "c": o.get("p") or "", "v": o.get("v") or "", "deb": deb, "fin": fin or deb + RDV, "sur": bool(fin), "m": int(_nb(o.get("m"))), "g": int(_nb(o.get("g"))), "pos": pos, "raide": True, "u": i.get("uid"), "chez": False})
        else:
            f = re.fullmatch(r"(\d\d):(\d\d)", o.get("fin") or "")
            fin = deb.replace(hour=int(f.group(1)), minute=int(f.group(2))) if f else deb + SOUPLE
            E.append({"id": f"d{o.get('n') or i.get('uid')}", "k": "drive", "t": "Récupération du Drive", "c": "", "v": o.get("d") or "", "deb": deb, "fin": fin, "sur": False, "m": int(_nb(o.get("m"))), "g": 0, "pos": pos, "raide": False, "u": o.get("ra") or "", "chez": False})
    for i, d, l in R:
        if i.get("uid") in deja:
            continue
        rd = bool(re.match(r"\[rdv\]", i.get("description") or "") or re.match(r"(?:rdv|rendez vous)\b", agenda.plat(i.get("summary"))))
        E.append({"id": f"l{i.get('uid')}", "k": "lieu", "t": titre_lieu(i.get("summary"), l.get("n")), "c": "", "v": l.get("n") or "", "deb": d, "fin": d + (RDV if rd else SOUPLE), "sur": False, "m": int(_nb(l.get("m"))), "g": int(_nb(l.get("g"))), "pos": (_nb(l["la"]), _nb(l["lo"])), "raide": rd, "u": i.get("uid"), "chez": False})
    for e in (ag.ev if ag else []):
        if e["t"] in "vs":
            if not e.get("h"):
                continue
            h, m = map(int, agenda.heure(e, "12:00").split(":"))
            deb = dt.datetime.combine(agenda.lit(e["j"]), dt.time(h, m), tz)
            f = re.fullmatch(r"(\d\d):(\d\d)", e.get("fi") or "")
            fin = deb.replace(hour=int(f.group(1)), minute=int(f.group(2))) if f else deb + SORTIE
            fin = fin if fin > deb else fin + dt.timedelta(days=1)
            l = routes.get(str(e["id"])) or {}
            E.append({"id": f"e{e['id']}", "k": "ev", "t": (e.get("q") or agenda.EV[e["t"]]), "c": "", "v": e.get("l") or "", "deb": deb, "fin": fin, "sur": bool(f), "m": int(_nb(l.get("m"))), "g": int(_nb(l.get("g"))), "pos": (_nb(l["la"]), _nb(l["lo"])) if l else None, "raide": e["t"] == "v", "u": e["id"], "chez": False})
        elif e["t"] == "r" and recoit(e):
            a, b = ag.periode(e, tz)
            minuit = dt.datetime.combine(a.date() + dt.timedelta(days=1), dt.time(0), tz)
            E.append({"id": f"e{e['id']}", "k": "ev", "t": ag.dire(e), "c": "", "v": "à la maison", "deb": a, "fin": min(b, minuit) if e.get("do") else b, "sur": bool(e.get("fi")) and not e.get("do"), "m": 0, "g": 0, "pos": maison, "raide": True, "u": e["id"], "chez": True})
    for x in E:
        x["dep"], x["ret"] = x["deb"] - dt.timedelta(minutes=x["m"] + x["g"]), x["fin"] + dt.timedelta(minutes=x["m"])
    return sorted(E, key=lambda x: (x["deb"], x["id"]))


def recoit(e):
    """Vraiment pris : du monde, ou une soirée. Quelqu'un qui passe la journée à la maison (garder les enfants) n'occupe pas."""
    if e.get("inv") == 0:
        return False
    return (e.get("a") or 0) + (e.get("e") or 0) != 1 or agenda.heure(e, "10:00") >= "17:00"


def recu(t):
    """« On reçoit les voisins » → « Tu reçois les voisins » ; « On reçoit Goûter de … » → « Goûter de … »."""
    q = re.sub(r"^On reçoit ", "", t)
    return q if re.match(r"(?:go[uû]ter|anniversaire|ap[ée]ro|d[iî]ner|d[ée]jeuner|repas|f[eê]te|soir[ée]e|brunch|r[ée]veillon|raclette|barbecue|noël|noel)\b", q, re.I) else f"Tu reçois {q}"


def _pourquoi(x):
    if x["chez"]:
        return recu(x["t"]) + (f", de {hm(x['deb'])} à {'minuit' if hm(x['fin']) == '00:00' else hm(x['fin'])}" if x["sur"] else f" à partir de {hm(x['deb'])}")
    ou = _chez(x["c"]) if x["k"] == "rdv" else "pour le Drive" if x["k"] == "drive" else f"pour {x['t'][:1].lower() + x['t'][1:] if re.match(r'(?:Les?|La|Un|Une|D[ée]jeuner|D[îi]ner|Go[ûu]ter)', x['t']) else x['t']}"
    if not x["m"]:
        return f"Tu es pris dès {hm(x['deb'])} : {x['t']}"
    return f"Tu pars vers {hm(x['dep'])} {ou}" + (f", retour vers {hm(x['ret'])}" if x["sur"] else "")


def _moment(h):
    return "du matin" if h < "12:00" else "du soir" if h >= "18:00" else f"de {h}"


def tombe(E, rappels, tz, n, jours=2, routines=()):
    """Les rappels sans lieu qui tombent pendant qu'il est pris, aujourd'hui et demain, tant qu'il ne l'est pas encore.
    routines : (titre, date) des passages de demain au calendrier. Leur rappel n'existe qu'une fois celui d'avant coché : la ligne est dite, sans geste (« u » vide)."""
    L, fin = [], n.date() + dt.timedelta(days=jours - 1)
    lieux = {x["u"] for x in E}
    for i in rappels or []:
        d, s = _date(i.get("due"), tz), i.get("description") or ""
        if i.get("status") == "completed" or not d or "T" not in str(i.get("due")) and " " not in str(i.get("due")) or not n < d or d.date() > fin or LIEU.search(s) or re.match(r"\[(?:rdv|drive)\]", s) or "[anniv]" in s or i.get("uid") in lieux:
            continue
        x = next((x for x in E if x["dep"] > n and x["dep"] - AVANT <= d < x["ret"]), None)
        if x:
            L.append((d, i, x, s.startswith("[routine]")))
    la = set()  # les passages qui ont déjà leur rappel, même déplacé à une autre heure
    for i in rappels or []:
        m = re.match(r"\[routine\] (\d{4}-\d\d-\d\dT\d\d:\d\d)", i.get("description") or "")
        la |= {(agenda.plat(i.get("summary")), x) for x in (_date(m.group(1), tz) if m else None, _date(i.get("due"), tz)) if x}
    for t, d in routines or ():
        x = next((x for x in E if x["dep"] > n and x["dep"] - AVANT <= d < x["ret"]), None) if n < d and d.date() <= fin else None
        if x and (agenda.plat(t), d) not in la:
            L.append((d, {"summary": t}, x, True))
    out, G = [], {}
    for d, i, x, r in sorted(L, key=lambda z: (z[0], str(z[1].get("summary")))):
        t = re.sub(r"[\s:!]+$", "", re.sub(r"^!\s*", "", str(i.get("summary") or "")))
        if r:
            G.setdefault((d, x["id"]), []).append((i, x, t))
        else:
            out.append({"u": [i.get("uid")], "q": d.isoformat(timespec="minutes"), "t": t, "s": _pourquoi(x), "x": x})
    for (d, _), Z in G.items():
        x = Z[0][1]
        if len(Z) > 1:
            out.append({"u": [i["uid"] for i, _, _ in Z] if all(i.get("uid") for i, _, _ in Z) else [], "q": d.isoformat(timespec="minutes"), "t": f"Tes {len(Z)} routines {_moment(hm(d))}", "s": ", ".join(t for _, _, t in Z), "x": x, "r": 1})
        else:
            out.append({"u": [Z[0][0]["uid"]] if Z[0][0].get("uid") else [], "q": d.isoformat(timespec="minutes"), "t": Z[0][2], "s": _pourquoi(x), "x": x, "r": 1})
    out.sort(key=lambda z: (z["q"], z.get("r", 0), z["t"]))
    return [dict({k: v for k, v in z.items() if k != "x"}, dep=z["x"]["dep"].isoformat(timespec="minutes"), ret=z["x"]["ret"].isoformat(timespec="minutes")) for z in out[:14]]


def heurte(a, b):
    """a commence avant b. Vrai s'il ne peut pas être aux deux."""
    if a["chez"] and b["chez"]:
        return False
    d = km(a["pos"], b["pos"]) if a["pos"] and b["pos"] else None
    if not a["raide"] and not b["raide"]:
        return d is not None and d > VOISIN and b["deb"] < a["fin"]
    if not (a["chez"] or b["chez"]) and d is not None and d <= (PRES if a["raide"] and b["raide"] else VOISIN):
        return a["raide"] and b["raide"] and b["deb"] < a["fin"]
    marge = dt.timedelta(minutes=max(0, route(a["pos"], b["pos"]) - 5)) if a["sur"] else dt.timedelta(0)
    return b["deb"] < a["fin"] + marge


def court(x):
    return {"rdv": x["c"] or "Rendez-vous", "drive": "Drive"}.get(x["k"]) or (recu(x["t"]) if x["chez"] else x["t"])


def deux_endroits(E, n, jours=120):
    out, fin = [], n + dt.timedelta(days=jours)
    V = [x for x in E if x["fin"] > n and x["deb"] < fin]
    for i, a in enumerate(V):
        for b in V[i + 1:]:
            if b["deb"] > a["fin"] + dt.timedelta(hours=3):
                break
            if not heurte(a, b):
                continue
            q = max(a["deb"], b["deb"])
            c = "|".join(sorted(f"{x['id']}@{x['deb']:%Y%m%d%H%M}" for x in (a, b)))
            dire = lambda x: {"t": x["t"], "c": court(x), "v": x["v"], "h": hm(x["deb"]) + (f" à {'minuit' if hm(x['fin']) == '00:00' else hm(x['fin'])}" if x["sur"] else ""), "k": x["k"], "u": x["u"]}
            out.append({"id": hashlib.sha1(c.encode()).hexdigest()[:10], "q": q.isoformat(timespec="minutes"), "a": dire(a), "b": dire(b), "suite": 0 if q < a["fin"] else 1})
    return out[:6]


def tout(rappels, suivis, ag, n, tz, maison=None, routines=()):
    E = endroits(rappels, suivis, ag, tz, maison)
    return {"lignes": tombe(E, rappels, tz, n, routines=routines), "deux": deux_endroits(E, n)}


JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def alerte(x):
    """La notification d'une paire : le titre, puis une phrase."""
    q = dt.datetime.fromisoformat(x["q"])
    return {"t": "Deux endroits à la fois", "s": f"{JOURS[q.weekday()].capitalize()} {q.day} à {hm(q)} : {x['a']['c']}" + (f" à {x['a']['h']}" if x["suite"] else "") + f", et {x['b']['c']} à {x['b']['h'][:5]}." + (" Pas le temps d'aller de l'un à l'autre." if x["suite"] else "")}


def neuves(deux, dits, n):
    """Ce qui n'a pas encore été dit. Rend (alertes, mémoire) ; un conflit réglé est oublié, un conflit déplacé est nouveau."""
    vus = {x["id"]: dits[x["id"]] for x in deux if x["id"] in dits}
    return [x for x in deux if x["id"] not in vus], dict(vus, **{x["id"]: n.isoformat(timespec="seconds") for x in deux if x["id"] not in vus})
