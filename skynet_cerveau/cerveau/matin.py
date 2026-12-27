"""La maison et Skynet dans le brief du matin. 0.52.0 : la nuit, l'état à date, puis ce que Skynet a reçu ou fait. Calculé ici, gratuit ; l'écran le dessine.

Une ligne : {"b": bloc, "k": sujet, "t": l'essentiel, "s": le détail, "l": la page à ouvrir, "o": ce qu'elle ouvre dans Skynet, "or": 1 si c'est à regarder, "r": sa version courte pour la carte}.
Un capteur muet = sa ligne manque, jamais un chiffre inventé."""
import datetime as dt
import json
import re

import seul
from savoir import maj, nb, pl

METEO = "input_text.skynet_meteo_jours"
DEBUT, FIN = 5, 13  # les heures du brief du matin
J, H = dt.timedelta(days=1), dt.timedelta(hours=1)


def _temperatures(S):
    L = S.t.get("lieux") or []
    r = [(S.f(x[2]), x[0]) for x in L[:-1] if not re.search("garage|cave", x[1])]
    r = sorted(x for x in r if x[0] is not None)
    if not r:
        return None
    d = S.f(L[-1][2])
    nom = lambda x: re.sub(r"^(?:dans (?:la )?|à la |au )", "", x)
    t = maj(f"{nom(r[0][1])} {nb(r[0][0])}°") + (f", {nom(r[-1][1])} {nb(r[-1][0])}°" if len(r) > 1 else "")
    g = next((S.f(x[2]) for x in L if "garage" in x[1]), None)
    return {"t": t, "s": ", ".join(f"{nb(v)}° {n}" for v, n in ((d, "dehors"), (g, "au garage")) if v is not None).replace("-", "−"), "l": "#clim", **({"or": 1} if r[0][0] < 16.5 else {})}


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


def _chauffage(S, b):
    """Seulement s'il tourne, ou si l'automatique est arrêté : le programme de la journée n'est pas redit (choix du 27/12)."""
    P, o = seul.prevus(S, S.n, b, ("chauffage",)), S.s("chauffage")
    marche = o in S.ORDRES and o != "off"
    dep = f"En marche {S.depuis(S.dep('chauffage'))}".strip() if marche else ""
    if S.s("chauffage_auto") == "off" or P and all(p["non"] for p in P):
        return {"t": "Chauffage automatique arrêté", "s": dep, "l": "#clim", "or": 1}
    if not marche:
        return None
    return {"t": "Clim en froid à 25°" if o == "froid25" else f"Chauffage à {str(S.ORDRES[o]).rstrip('°')}°", "s": dep, "l": "#clim"}


def _nuit(S):
    if not S.script_passages:
        return None
    r = S.ha.lire("script", S.script_passages, {"texte": "qui est passé cette nuit ?"}) or {}
    if not r.get("dit"):
        return None
    P = [x for x in r.get("passages") or [] if x.get("p")]
    V = [x for x in r.get("passages") or [] if not x.get("p")]
    if not P:
        return {"t": "Personne n'est passé", "s": f"{pl(len(V), 'véhicule')} vu{'s' if len(V) > 1 else ''}" if V else "", "l": "#cameras", "r": "personne n'est passé cette nuit"}
    return {"t": pl(len(P), "passage"), "s": ", ".join(f"{x['h']} {str(x.get('c') or '').lower()}".strip() for x in P[:4]) + (f" et {len(P) - 4} autres" if len(P) > 4 else ""), "l": "#cameras", "r": f"{pl(len(P), 'passage')} cette nuit"}


def _recharge(S, a):
    """La recharge finie dans la nuit ; None si elle charge encore, ou si la voiture est repartie (son état se dit alors dans « Maintenant »)."""
    b = S.f("auto_batterie")
    b = b if b is not None else S.f("auto_batterie2")
    if b is None or S.s("auto_situation") == "en_charge" or S.s("auto_lieu") not in (None, "home"):
        return None
    J = S.journal("B")
    F = [f for _, _, _, f, _ in J if f and a <= f <= S.n]
    if not F or any(f is None for _, _, _, f, _ in J[-1:]):
        return None
    km, nom = S.f("auto_autonomie"), (S.t.get("noms") or {}).get("voiture", "La voiture")
    return {"t": f"{nom} est chargée à {nb(b, 0)} %", "s": f"Finie {S.le(max(F))}" + (f", {nb(km, 0)} km d'autonomie" if km is not None else ""), "l": "#bmw", "r": f"{nom} chargée"}


def _coupures(S, a):
    """Ce qui s'est coupé dans la nuit : en orange seulement si ce n'est pas revenu."""
    X = [(d, f, n) for _, n, d, f, _ in S.journal("X") if d and a <= d <= S.n]
    if not X:
        return None
    H = [x for x in X if x[2].endswith(" hors ligne")]
    L = [x for x in X if x not in H] or H
    fin = all(f for _, f, _ in L)
    h = f"{S.h(min(d for d, _, _ in L))} à {max(f for _, f, _ in L):%H:%M}" if fin else maj(S.depuis(min(d for d, _, _ in L)))
    t = maj(L[0][2]) if len(L) == 1 else f"{pl(len(L), 'appareil')} hors ligne" if L is H or L == H else f"{pl(len(L), 'coupure')}"
    return {"t": t, "s": maj(h) + (", revenu" if fin and len(L) == 1 else ", tous revenus" if fin else ""), "l": "#systeme", **({} if fin else {"or": 1})}


def _tourne(S):
    """Ce qui est en marche en ce moment, chauffage et voiture à part ; un appareil au repos n'a pas de ligne."""
    L = []
    for i in range(len(S.t.get("robots") or [])):
        t, s, on = S._robot(i)
        if on and "souci" not in t:
            L.append({"t": t, "s": s, "l": "#robots"})
    q = {"texte": "", "marques": set(), "moment": "", "moments": [], "lieux": []}
    if S.s("linge") == "run":
        x = S.r_linge(q)
        L.append({"t": x["ess"], "s": x.get("sous") or ""})
    if S.s("four") == "on":
        x = S.r_four(q)
        L.append({"t": x["ess"], "s": x.get("sous") or ""})
    if S.s("tele") == "on":
        L.append({"t": "La télé est allumée", "s": maj(S.depuis(S.dep("tele")))})
    return L


CIEL = {"clear-night": "Ciel clair", "sunny": "Soleil", "partlycloudy": "Éclaircies", "cloudy": "Nuages", "fog": "Brouillard", "rainy": "Pluie", "pouring": "Forte pluie", "snowy": "Neige", "snowy-rainy": "Pluie et neige",
        "lightning": "Orages", "lightning-rainy": "Orages et pluie", "hail": "Grêle", "windy": "Vent", "windy-variant": "Vent et nuages"}


def _meteo(S):
    F = {}
    try:  # 0.52.1 : la prévision de l'écran d'accueil, pour dire partout les mêmes chiffres
        for x in json.loads(re.sub(r"^[^\[]*", "", str((S.E.get(METEO) or {}).get("state") or "")) or "[]"):
            F[dt.date.fromisoformat(x["d"])] = {"condition": x.get("c"), "temperature": x.get("x"), "precipitation": x.get("p")}
    except (KeyError, TypeError, ValueError):
        F = {}
    if S.n.date() not in F:
        for x in S._prevision("daily"):
            d = S.q(x.get("datetime"))
            if d:
                F.setdefault(d.astimezone(S.tz).date(), x)

    def dit(x):
        c = x.get("condition") or ""
        n = "Pluie" if c in ("cloudy", "partlycloudy", "sunny") and (x.get("precipitation") or 0) >= 1 else CIEL.get(c, "")
        return f"{n}, {nb(x['temperature'], 0)}° au plus".replace("-", "−") if n and x.get("temperature") is not None else ""
    a, d = (dit(F.get(S.n.date() + k * J) or {}) for k in (0, 1))
    return {"t": f"{a} aujourd'hui", "s": f"Demain : {d[:1].lower() + d[1:]}" if d else ""} if a else None


def _conso(S):
    """La consommation d'hier, seulement si elle sort de l'ordinaire."""
    c = S.conso("hier")
    if not c:
        return None
    d = (S._lire_json("jours.json", {}) if S._lire_json else {}) or {}
    auj = S.n.date()
    r = sorted(v for i in range(2, 9) for v in [(d.get((auj - i * J).isoformat()) or {}).get("kwh")] if v)
    if len(r) < 4:
        return None
    ref = r[len(r) // 2]
    x = S.comparer(c[1], ref)
    if not x or x == "Comme d'habitude":
        return None
    return {"t": f"{nb(c[1], 0)} kWh hier" + (f", {c[2]:.2f} €".replace(".", ",") if c[2] else ""), "s": x, "l": "#indicateurs", "r": f"{nb(c[1], 0)} kWh hier", **({"or": 1} if c[1] > ref else {})}


def _manque(S):
    L = list(S.soucis())
    bas = [f"{n} à {nb(S.f(e), 0)} %" for n, e in S.t.get("piles") or [] if S.f(e) is not None and 10 < S.f(e) <= 20]
    L += bas[:2]
    L += [f"presque plus {m} au lave-linge" for r, m in (("linge_lessive", "de lessive"), ("linge_adoucissant", "d'adoucissant")) if S.s(r) == "on"]
    x = S.d_muets("", None)
    L += [f"{str(y)[:1].lower() + str(y)[1:]} ne répond pas" for y in (x.get("infos") or []) if x["ess"] != "Tout répond"]
    if not L:
        return None
    return {"t": maj(re.sub(r"^l'", "", L[0])), "s": maj(", ".join(L[1:4])), "l": "#systeme", "or": 1}


def _fiches(S, liste_, statuts):
    r = S.ha.lire("todo", "get_items", {"entity_id": liste_, "status": statuts}) if liste_ else {}
    for i in ((r or {}).get(liste_) or {}).get("items") or []:
        try:
            yield i, json.loads(i.get("description") or "{}")
        except ValueError:
            continue


def _mails(S, liste_, a, b):
    """Les mails arrivés dans la nuit, et ce qu'il reste à en faire."""
    n, T = 0, []
    for i, d in _fiches(S, liste_, ["needs_action", "completed"]):
        m = re.fullmatch(r"(\d\d)/(\d\d) (\d\d):(\d\d)", str(d.get("recu") or ""))
        if not m:
            continue
        try:
            q = dt.datetime(b.year - (1 if int(m[2]) > b.month else 0), int(m[2]), int(m[1]), int(m[3]), int(m[4]), tzinfo=S.tz)
        except ValueError:
            continue
        if a <= q < b:
            n += 1
            if d.get("tas") == "traiter" and i.get("status") != "completed" and not d.get("fait"):
                T.append(str(d.get("de") or ""))
    if not n:
        return None
    k = len(T)
    return {"t": f"{pl(n, 'mail')} arrivé{'s' if n > 1 else ''} cette nuit", "s": f"{k} à traiter : {', '.join(dict.fromkeys(x for x in T if x))}"[:90].rstrip(" :") if k else "Aucun à traiter" if n > 1 else "Rien à traiter", "o": "mails", "r": f"{pl(k, 'mail')} à traiter" if k else "aucun mail à traiter"}


def _colis(S):
    """Les colis attendus aujourd'hui."""
    C = [d for _, d in _fiches(S, S.id("colis"), ["needs_action"]) if d.get("etat") == "tournee" or d.get("etat") == "route" and str(d.get("j") or "")[:10] == S.n.date().isoformat()]
    if not C:
        return None

    def quoi(d):
        p = [y.strip() for y in str((d.get("art") or [""])[0]).split(" - ") if y.strip()] or [""]
        x = re.split(r"[,(|]", p[1] if len(p) > 1 and len(p[0].split()) < 3 else p[0])[0].strip()  # « Marque - Produit - Détail » : le produit
        return (x if len(x) <= 44 else x[:44].rsplit(" ", 1)[0]) or str(d.get("exp") or d.get("de") or "")
    return {"t": "Un colis arrive aujourd'hui" if len(C) == 1 else f"{len(C)} colis arrivent aujourd'hui", "s": ", ".join(x for x in map(quoi, C[:3]) if x), "o": "colis"}


def _retenu(S, appris, mem, a):
    """Ce que Skynet a appris tout seul dans la nuit : une façon de parler, ou une ligne de plus sur toi."""
    L = []
    at = (S.E.get(appris) or {}).get("attributes") or {}
    n = at.get("nuit") or {}
    q = S.q(n.get("le"))
    if q and q >= a and n.get("apprises"):
        T = [f"« {x['dit']} » veut dire « {x['veut']} »" for x in at.get("tournures") or [] if x.get("le") == q.astimezone(S.tz).date().isoformat() and x.get("dit") and x.get("veut")]
        if T:
            L.append({"t": f"{pl(len(T), 'façon')} de parler apprise{'s' if len(T) > 1 else ''}", "s": ", ".join(T[:2])})
    q, N = S.q((mem or {}).get("le")), [x if isinstance(x, str) else str((x or {}).get("t") or "") for x in (mem or {}).get("ajouter") or []]
    if q and a <= q < a + 9 * H and any(N):
        L.append({"t": f"{pl(len(N), 'chose')} retenue{'s' if len(N) > 1 else ''} sur toi", "s": ", ".join(x for x in N[:2] if x), "o": "memoire"})
    return L


def lignes(S, journal=print, mails="", appris="", mem=None):
    """Les lignes du matin, par bloc (b) : « nuit » = ce qui s'est passé, « la » = l'état à date, « sky » = ce que Skynet a reçu ou fait. Une chose est dite une seule fois."""
    z = S.n.replace(hour=0, minute=0, second=0, microsecond=0)
    soir, nuit, matin_ = z - 4 * H, z - 2 * H, z + 7 * H
    out = []

    def bloc(b, k, f):
        try:
            x = f()
        except Exception as ex:  # une ligne en moins, jamais un brief en moins
            journal(f"brief du matin : « {k} » illisible :", ex)
            x = None
        for y in x if isinstance(x, list) else [x] if x else []:
            out.append(dict(y, k=k, b=b))
        return bool(x)
    bloc("nuit", "nuit", lambda: _nuit(S))
    dite = bloc("nuit", "auto", lambda: _recharge(S, soir))
    bloc("nuit", "coupures", lambda: _coupures(S, soir))
    bloc("la", "manque", lambda: _manque(S))
    bloc("la", "chauffage", lambda: _chauffage(S, z + J))
    bloc("la", "tourne", lambda: _tourne(S))
    if not dite:
        bloc("la", "auto", lambda: _voiture(S))
    bloc("la", "temp", lambda: _temperatures(S))
    bloc("la", "meteo", lambda: _meteo(S))
    bloc("la", "conso", lambda: _conso(S))
    bloc("sky", "mails", lambda: _mails(S, mails, nuit, matin_))
    bloc("sky", "colis", lambda: _colis(S))
    bloc("sky", "retenu", lambda: _retenu(S, appris, mem, nuit))
    return out
