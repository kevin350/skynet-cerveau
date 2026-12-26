"""0.45.0 — la maison dans le brief du matin (a-faire n° 27) : sept lignes, tous les matins, même si tout est normal. Calculées ici, gratuites ; l'écran les dessine.

Une ligne : {"k": sujet, "t": l'essentiel, "s": le détail, "l": la page à ouvrir, "or": 1 si c'est à regarder}. Un capteur muet = sa ligne manque, jamais un chiffre inventé."""
import datetime as dt
import re

import seul
from savoir import liste, maj, nb, pl

DEBUT, FIN = 5, 13  # les heures du brief du matin
J = dt.timedelta(days=1)


def _temperatures(S):
    L = S.t.get("lieux") or []
    r = [(S.f(x[2]), x[0]) for x in L[:-1] if not re.search("garage|cave", x[1])]
    r = sorted(x for x in r if x[0] is not None)
    if not r:
        return None
    d = S.f(L[-1][2])
    nom = lambda x: re.sub(r"^(?:dans (?:la )?|à la |au )", "", x)
    t = maj(f"{nom(r[0][1])} {nb(r[0][0])}°") + (f", {nom(r[-1][1])} {nb(r[-1][0])}°" if len(r) > 1 else "")
    return {"t": t, "s": f"{nb(d)}° dehors".replace("-", "−") if d is not None else "", "l": "#clim", **({"or": 1} if r[0][0] < 16.5 else {})}


def _voiture(S):
    x = S.r_voiture({"texte": "voiture", "marques": set(), "moment": "", "moments": [], "lieux": []})
    if not x or S.f("auto_batterie") is None and S.f("auto_batterie2") is None:
        return None
    b = S.f("auto_batterie")
    b = b if b is not None else S.f("auto_batterie2")
    p = [y for y in x.get("sous", "").split(". ") if y]
    km = [y for y in p if y.endswith("autonomie")]
    f = S.q(S.s("auto_fin"))
    if f and f < S.n:
        p = [re.sub(r",? ?fin (?:vers|à) .*$", "", y, flags=re.I) for y in p]
    p = km + [y[:1].lower() + y[1:] if km else y for y in p if y not in km]
    return {"t": x["ess"].replace(" est à ", " à "), "s": ", ".join(p).replace(" d'autonomie", ""), "l": "#bmw", **({"or": 1} if b < 20 else {})}


def _robots(S, a, b):
    R = {"rdc": "en bas", "1er": "à l'étage"}
    faits = [(d or f, re.sub(r"^[^·]*· *", "", x).split(" · ")[0]) for ty, nom, d, f, x in S.journal("R") if (d or f) >= a and nom.lower() in R]
    P = [p for p in seul.prevus(S, S.n, b, ("robots",)) if not p["non"]]
    L = [f"{maj(p.lower()) if i == 0 else p.lower()} fait à {q:%H:%M}" for i, (q, p) in enumerate(faits[:2])]
    L += [f"{p['c']} {p['q']:%H:%M}" for p in P]
    if not L:
        return {"t": "Pas de robot prévu aujourd'hui", "s": "", "l": "#robots"}
    return {"t": f"{pl(len(P), 'passage')} de robot prévu{'s' if len(P) > 1 else ''}" if P else "Les robots ont fini pour aujourd'hui", "s": maj(", ".join(L)), "l": "#robots"}


def _chauffage(S, b):
    P = [p for p in seul.prevus(S, S.n, b, ("chauffage",))]
    o = S.s("chauffage")
    if S.s("chauffage_auto") == "off" or P and all(p["non"] for p in P):
        return {"t": "Chauffage automatique arrêté", "s": "En marche, réglé à la main" if o in S.ORDRES and o != "off" else "", "l": "#clim", "or": 1}
    P = [p for p in P if not p["non"]]
    if not P:
        return None
    ici = {"off": "Chauffage coupé"}.get(o) or (f"Chauffage à {str(S.ORDRES[o]).rstrip('°')}°" if o in S.ORDRES else "Chauffage")
    Q, saute = [], False  # une montée ou une coupure se dit avec sa fin : « coupé de 08:00 à 13:00 », « 22° de 16:00 à 18:00 s'il fait froid »
    for i, p in enumerate(P):
        n = P[i + 1] if i + 1 < len(P) else None
        m22 = re.match(r"(\d+°)(.*)$", p["c"])
        if saute:
            saute = False
            continue
        if m22 and n:
            p = dict(p, dit22=f"{m22[1]} de {p['q']:%H:%M} à {n['q']:%H:%M}{m22[2]}")
        elif p["c"].startswith("coupé") and n and n["c"].startswith("reprend"):
            p, saute = dict(p, dit22=f"coupé de {p['q']:%H:%M} à {n['q']:%H:%M}", fin=n), True
        Q.append(p)
    if o == "off" and Q and Q[0]["c"].startswith("coupé") and Q[0].get("fin") and (Q[0]["q"] - S.n).total_seconds() < 3 * 3600:
        Q[0] = dict(Q[0]["fin"], dit22="")
    P = Q
    if o == "off" and P[0]["c"].startswith("coupé"):
        P = P[1:]
    if not P:
        return {"t": ici, "s": "", "l": "#clim"}
    m = {"coupé": "coupé à", "reprend": "reprise à"}
    d = lambda p: p.get("dit22") or f"{m.get(p['c'], p['c'] + ' à')} {p['q']:%H:%M}"
    if o not in ("off", None) and P[0].get("dit22", "").startswith("coupé"):  # il tourne : la coupure à venir tient sur une ligne
        return {"t": "Chauffage " + P[0]["dit22"], "s": ", ".join([ici.replace("Chauffage à", "À") + " d'ici là"] + [d(p) for p in P[1:]]), "l": "#clim"}
    t = f"{ici}, reprise à {P[0]['q']:%H:%M}" if o == "off" and P[0]["c"] == "reprend" else f"{ici}, {d(P[0])}"
    return {"t": t, "s": maj(", ".join(d(p) for p in P[1:])), "l": "#clim"}


def _nuit(S):
    if not S.script_passages:
        return None
    r = S.ha.lire("script", S.script_passages, {"texte": "qui est passé cette nuit ?"}) or {}
    if not r.get("dit"):
        return None
    P = [x for x in r.get("passages") or [] if x.get("p")]
    V = [x for x in r.get("passages") or [] if not x.get("p")]
    if not P:
        return {"t": "Personne n'est passé cette nuit", "s": f"{pl(len(V), 'véhicule')} vu{'s' if len(V) > 1 else ''}" if V else "", "l": "#cameras"}
    return {"t": f"{pl(len(P), 'passage')} cette nuit", "s": ", ".join(f"{x['h']} {str(x.get('c') or '').lower()}".strip() for x in P[:4]) + (f" et {len(P) - 4} autres" if len(P) > 4 else ""), "l": "#cameras"}


def _conso(S):
    c = S.conso("hier")
    if not c:
        return None
    d = (S._lire_json("jours.json", {}) if S._lire_json else {}) or {}
    auj = S.n.date()
    r = sorted(v for i in range(2, 9) for v in [(d.get((auj - i * J).isoformat()) or {}).get("kwh")] if v)
    x = S.comparer(c[1], r[len(r) // 2]) if len(r) >= 4 else ""
    return {"t": f"{nb(c[1], 0)} kWh hier" + (f", {c[2]:.2f} €".replace(".", ",") if c[2] else ""), "s": x, "l": "#indicateurs"}


def _manque(S):
    L = list(S.soucis())
    bas = [f"{n} à {nb(S.f(e), 0)} %" for n, e in S.t.get("piles") or [] if S.f(e) is not None and 10 < S.f(e) <= 20]
    L += bas[:2]
    L += [f"presque plus {m} au lave-linge" for r, m in (("linge_lessive", "de lessive"), ("linge_adoucissant", "d'adoucissant")) if S.s(r) == "on"]
    x = S.d_muets("", None)
    L += [f"{str(y)[:1].lower() + str(y)[1:]} ne répond pas" for y in (x.get("infos") or []) if x["ess"] != "Tout répond"]
    if not L:
        return {"t": "Rien ne manque, tout répond", "s": "", "l": "#systeme"}
    return {"t": maj(re.sub(r"^l'", "", L[0])), "s": maj(", ".join(L[1:4])), "l": "#systeme", "or": 1}


def lignes(S, journal=print):
    """Les sept lignes du matin ; ce qui est à regarder passe devant."""
    a = S.n.replace(hour=0, minute=0, second=0, microsecond=0)
    out = []
    for k, f in (("temp", lambda: _temperatures(S)), ("auto", lambda: _voiture(S)), ("robots", lambda: _robots(S, a, a + J)), ("chauffage", lambda: _chauffage(S, a + J)),
                 ("nuit", lambda: _nuit(S)), ("conso", lambda: _conso(S)), ("manque", lambda: _manque(S))):
        try:
            x = f()
        except Exception as ex:  # une ligne en moins, jamais un brief en moins
            journal(f"brief du matin : « {k} » illisible :", ex)
            x = None
        if x:
            out.append(dict(x, k=k))
    return sorted(out, key=lambda x: 0 if x.get("or") else 1)
