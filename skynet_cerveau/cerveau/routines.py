"""0.47.0 (a-faire n° 5) — une routine dite : les mots qui la répètent (« tous les lundis », « le 5 de chaque mois ») deviennent la règle du calendrier.

Rien n'est écrit ici : la première fois est un rappel ordinaire, créé par la maison ; c'est l'écran de Skynet qui en fait une vraie routine."""
import datetime as dt
import re

from regler import _J, dire_repete, jours
from savoir import JOURS, plat

NB = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "dix": 10, "quinze": 15}
_N = r"(\d{1,2}|" + "|".join(NB) + r")"
JR = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")


def regle(mots, q):
    """(règle du calendrier, comment la dire, première fois) ; None si la répétition n'est pas claire. q : la première fois lue dans la phrase."""
    t = plat(mots)
    if not t or re.search(r"\b(?:sauf|jusqu|pendant|dernier|derniere|premier (?:" + _J + r")|avant|apres)\b", t):
        return None
    h = f" à {q:%H:%M}"
    k = lambda x: int(x) if x.isdigit() else NB[x]
    m = re.search(rf"\b(?:tous les|toutes les|chaque) {_N} (jours?|semaines?|mois|ans?|annees?)\b", t) or re.search(r"\b(?:une|1) (semaine|jour|mois) sur (deux|2)\b", t)
    un = re.search(rf"\bun ({_J}) sur (?:deux|2)\b", t)
    if un:
        q += dt.timedelta(days=(JOURS.index(un[1]) - q.weekday()) % 7)
        return "FREQ=WEEKLY;INTERVAL=2", f"un {un[1]} sur deux" + h, q
    if m:
        n, u = (2, m[1]) if m[2] in ("deux", "2") and " sur " in m[0] else (k(m[1]), m[2])
        if not 1 <= n <= 52:
            return None
        if u.startswith("jour") and n in (8, 15):  # « tous les quinze jours » : une semaine sur deux
            n, u = n // 7, "semaine"
        if u.startswith("jour"):
            return f"FREQ=DAILY;INTERVAL={n}", (f"tous les {n} jours" if n > 1 else "tous les jours") + h, q
        if u.startswith("semaine"):
            j = jours(re.sub(re.escape(m[0]), " ", t))
            if j and len(j) > 1:
                return None
            if j:
                q += dt.timedelta(days=(j[0] - q.weekday()) % 7)
            return f"FREQ=WEEKLY;INTERVAL={n}", (f"un {JOURS[q.weekday()]} toutes les {n} semaines" if n > 1 else f"chaque {JOURS[q.weekday()]}") + h, q
        if q.day > 28:
            return None
        return (f"FREQ=MONTHLY;INTERVAL={n}", (f"le {q.day} tous les {n} mois" if n > 1 else f"le {q.day} de chaque mois") + h, q) if u == "mois" else (("FREQ=YEARLY" if n == 1 else f"FREQ=YEARLY;INTERVAL={n}"), f"le {q.day} {MOIS[q.month - 1]} tous les {'' if n == 1 else str(n) + ' '}ans" + h, q)
    if re.search(r"\b(?:chaque mois|tous les mois|par mois|du mois)\b", t):
        d = re.search(r"\ble (\d{1,2}|premier|1er)\b", t)
        d = 1 if d and d[1] in ("premier", "1er") else int(d[1]) if d else q.day
        if not 1 <= d <= 28:
            return None  # le 31 n'existe pas tous les mois : à régler à la main
        if d != q.day:
            q = q.replace(day=d) if d > q.day else (q.replace(day=1) + dt.timedelta(days=32)).replace(day=d)
        return "FREQ=MONTHLY", ("le 1er" if d == 1 else f"le {d}") + " de chaque mois" + h, q
    if re.search(r"\b(?:tous les ans|chaque annee|toutes les annees|chaque an)\b", t):
        return "FREQ=YEARLY", f"le {'1er' if q.day == 1 else q.day} {MOIS[q.month - 1]} tous les ans" + h, q
    if re.search(r"\b(?:chaque semaine|toutes les semaines)\b", t):
        J = jours(re.sub(r"\b(?:chaque|toutes les) semaines?\b", " ", t)) or [q.weekday()]
    else:
        J = jours(t)
    if not J:
        return None
    for _ in range(7):
        if q.weekday() in J:
            break
        q += dt.timedelta(days=1)
    return ("FREQ=DAILY" if len(J) == 7 else "FREQ=WEEKLY;BYDAY=" + ",".join(JR[j] for j in J)), dire_repete(J) + h, q


def passages(rg, q, fin):
    """Les fois où tombe cette règle, de q à fin comprise, 400 au plus."""
    r = dict(x.split("=") for x in rg.split(";"))
    k, f, J = int(r.get("INTERVAL", 1)), r["FREQ"], [JR.index(j) for j in r["BYDAY"].split(",")] if "BYDAY" in r else [q.weekday()]
    L, d = [], q
    while d <= fin and len(L) < 400:
        e = (d.date() - q.date()).days
        lundi = ((d.date() - dt.timedelta(days=d.weekday())) - (q.date() - dt.timedelta(days=q.weekday()))).days // 7
        if {"DAILY": e % k == 0, "WEEKLY": d.weekday() in J and lundi % k == 0, "MONTHLY": d.day == q.day and ((d.year - q.year) * 12 + d.month - q.month) % k == 0, "YEARLY": (d.month, d.day) == (q.month, q.day) and (d.year - q.year) % k == 0}[f]:
            L.append(d)
        d += dt.timedelta(days=1)
    return L


def serie(Q, mots, fin, n):
    """0.68.0 — « matin 8 h et soir 18 h jusqu'à samedi » : une règle par heure, et une fin. Q : la première fois à chaque heure ; mots : la répétition dite ; fin : le dernier moment, ou None.
    → [(première fois, règle, combien de fois ou 0)], « tous les jours à 08:00 et 18:00 jusqu'au samedi 2 janvier » ; None si ce n'est pas clair, ([], "") si plus rien ne tombe avant la fin."""
    mots = re.split(r"\b(?:jusqu|pendant|durant)", str(mots or ""), maxsplit=1)[0].strip(" ,")
    L, D, base = [], {}, ""
    for q in sorted(Q):
        D.setdefault(q.strftime("%H:%M"), q)
    for q in D.values():
        while q <= n:
            q += dt.timedelta(days=1)
        r = regle(mots, q) if mots else ("FREQ=DAILY", f"tous les jours à {q:%H:%M}", q)
        if not r:
            return None
        base = r[1].rpartition(" à ")[0]
        k = len(passages(r[0], r[2], fin)) if fin else 0
        if k or not fin:
            L.append((r[2], r[0] + (f";COUNT={k}" if k else ""), k))
    H = sorted(x[0].strftime("%H:%M") for x in L)
    a = f" jusqu'au {JOURS[fin.weekday()]} {'1er' if fin.day == 1 else fin.day} {MOIS[fin.month - 1]}" if fin else ""
    return sorted(L, key=lambda x: x[0]), base + (" à " + (", ".join(H[:-1]) + " et " + H[-1] if len(H) > 1 else H[0]) if H else "") + a if L else ""
