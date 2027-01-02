"""La maison et SkyOS dans les briefs du matin, du retour et du soir (0.53.0) : ce qui s'est passé, l'état à date, puis ce que SkyOS a reçu ou fait. Calculé ici, gratuit ; l'écran le dessine.

Une ligne : {"m": "retour" ou "soir" (absent = matin), "b": bloc, "k": sujet, "t": l'essentiel, "s": le détail, "l": la page à ouvrir, "o": ce qu'elle ouvre dans SkyOS, "or": 1 si c'est à regarder, "r": sa version courte pour la carte}.
Un capteur muet = sa ligne manque, jamais un chiffre inventé."""
import datetime as dt
import json
import re

import seul
from savoir import liste, maj, nb, pl

METEO = "input_text.skynet_meteo_jours"
POUBELLE = "script.poubelle_regarder"
SKYSHIELD, PI4, CHAUD = "sensor.skynet_skyshield", "sensor.skyshield_temperature_du_pi_4", 65  # 0.82.0 ; au-delà de 65°, le Pi 4 prévient aussi lui-même
SOIR = 18  # dès cette heure, le brief du soir (préparé dix minutes avant)
DEBUT, FIN = 5, 12  # les heures du brief du matin ; de midi à 18 h, celui de la mi-journée (0.74.0)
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
            L.append({"t": t, "s": s, "l": "#robots", "r": f"{S.t['robots'][i][1]} en route"})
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


def _previsions(S):
    """{jour: temps, maxi, mini, pluie}."""
    F = {}
    try:  # 0.52.1 : la prévision de l'écran d'accueil, pour dire partout les mêmes chiffres
        for x in json.loads(re.sub(r"^[^\[]*", "", str((S.E.get(METEO) or {}).get("state") or "")) or "[]"):
            F[dt.date.fromisoformat(x["d"])] = {"condition": x.get("c"), "temperature": x.get("x"), "precipitation": x.get("p"), "bas": x.get("n")}
    except (KeyError, TypeError, ValueError):
        F = {}
    if S.n.date() not in F:
        for x in S._prevision("daily"):
            d = S.q(x.get("datetime"))
            if d:
                F.setdefault(d.astimezone(S.tz).date(), dict(x, bas=x.get("templow")))
    return F


def _temps_dit(x):
    c = x.get("condition") or ""
    n = "Pluie" if c in ("cloudy", "partlycloudy", "sunny") and (x.get("precipitation") or 0) >= 1 else CIEL.get(c, "")
    return f"{n}, {nb(x['temperature'], 0)}° au plus".replace("-", "−") if n and x.get("temperature") is not None else ""


def _meteo(S):
    F = _previsions(S)
    a, d = (_temps_dit(F.get(S.n.date() + k * J) or {}) for k in (0, 1))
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


def _vigilance(S):
    """0.82.0 : laquelle, sur une ligne à elle. Aucune page ne la montre, elle n'ouvre donc rien."""
    V = [(x, y) for x, y in ((S.E.get(S.id("vigilance")) or {}).get("attributes") or {}).items() if y in ("Orange", "Rouge")]
    if not V:
        return None
    pire = "Rouge" if any(y == "Rouge" for _, y in V) else "Orange"
    V.sort(key=lambda v: (v[1] != pire, v[0] == "Avalanches"))  # le pire d'abord ; les avalanches ne concernent que la montagne
    ici = [x for x, y in V[1:] if y == pire]
    bas = [x for x, y in V[1:] if y != pire]
    s = [f"{liste([ici[0]] + [x.lower() for x in ici[1:]])} aussi en {pire.lower()}"] if ici else []
    s += [f"{liste([x.lower() for x in bas])} en orange"] if bas else []
    return {"t": f"Vigilance {pire.lower()} : {V[0][0].lower()}", "s": maj(", ".join(s)), "or": 1}


def _skyshield(S):
    """0.82.0 : le Pi 4, dit par lui-même. Affichage seulement. Pas de capteur = pas de ligne."""
    e = S.E.get(SKYSHIELD)
    if not e:
        return None
    try:
        d = float((S.E.get(PI4) or {}).get("state"))
    except (TypeError, ValueError):
        d = None
    q, p = e.get("state"), str((e.get("attributes") or {}).get("phrase") or "")
    if q == "attention":
        return {"t": "SkyShield à regarder", "s": p or "Ouvre SkyShield.", "l": "#systeme", "or": 1}
    if q != "actif":
        return {"t": "SkyShield ne répond plus", "s": maj(S.depuis(S.q(e.get("last_changed")))), "l": "#systeme", "or": 1}
    if d is not None and d >= CHAUD:
        return {"t": f"Pi 4 trop chaud, {nb(d, 0)}°", "s": "SkyShield veille", "l": "#systeme", "or": 1}
    return {"t": "SkyShield veille", "s": "Tout est en place" + (f", Pi 4 à {nb(d, 0)}°" if d is not None else ""), "l": "#systeme"}


def _manque(S):
    L = [x for x in S.soucis() if x != "une vigilance météo"]  # dite par _vigilance, avec son nom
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


def _recus(S, liste_, a, b):
    """Les mails reçus entre deux moments : [(fiche, ligne, encore ouvert)]."""
    for i, d in _fiches(S, liste_, ["needs_action", "completed"]):
        m = re.fullmatch(r"(\d\d)/(\d\d) (\d\d):(\d\d)", str(d.get("recu") or ""))
        if not m:
            continue
        try:
            q = dt.datetime(b.year - (1 if int(m[2]) > b.month else 0), int(m[2]), int(m[1]), int(m[3]), int(m[4]), tzinfo=S.tz)
        except ValueError:
            continue
        if a <= q < b:
            yield i, d, i.get("status") != "completed" and not d.get("fait")


def _mails(S, liste_, a, b, quand=" cette nuit", sauf=None):
    """Les mails arrivés entre deux moments, et ce qu'il reste à en faire."""
    M = [(i, d, o) for i, d, o in _recus(S, liste_, a, b) if not (sauf and re.search(sauf, f"{d.get('de')} {i.get('summary')}", re.I))]
    if not M:
        return None
    n, T = len(M), [str(d.get("de") or "") for _, d, o in M if o and d.get("tas") == "traiter"]
    k = len(T)
    lus = "" if quand or any(o for _, _, o in M) else ", tu les as déjà lus" if n > 1 else ", tu l'as déjà lu"
    return {"t": f"{pl(n, 'mail')} arrivé{'s' if n > 1 else ''}{quand}", "s": f"{k} à traiter : {', '.join(dict.fromkeys(x for x in T if x))}"[:90].rstrip(" :") if k else ("Aucun à traiter" if n > 1 else "Rien à traiter") + lus, "o": "mails", "r": f"{pl(k, 'mail')} à traiter" if k else "aucun mail à traiter"}


def _produit(d):
    p = [y.strip() for y in str((d.get("art") or [""])[0]).split(" - ") if y.strip()] or [""]
    x = re.split(r"[,(|]", p[1] if len(p) > 1 and len(p[0].split()) < 3 else p[0])[0].strip()  # « Marque - Produit - Détail » : le produit
    return (x if len(x) <= 44 else x[:44].rsplit(" ", 1)[0]) or str(d.get("exp") or d.get("de") or "")


def _colis(S):
    """Les colis attendus aujourd'hui."""
    C = [d for _, d in _fiches(S, S.id("colis"), ["needs_action"]) if d.get("etat") == "tournee" or d.get("etat") == "route" and str(d.get("j") or "")[:10] == S.n.date().isoformat()]
    if not C:
        return None
    return {"t": "Un colis arrive aujourd'hui" if len(C) == 1 else f"{len(C)} colis arrivent aujourd'hui", "s": ", ".join(x for x in map(_produit, C[:3]) if x), "o": "colis"}


def _livres(S, a, b):
    """Les colis livrés pendant l'absence."""
    C = []
    for _, d in _fiches(S, S.id("colis"), ["needs_action", "completed"]):
        q = next((S.q(x[0]) for x in d.get("h") or [] if len(x) > 1 and x[1] == "livre"), None)
        if q:
            q = q if q.tzinfo else q.replace(tzinfo=S.tz)
            if a <= q <= b:
                C.append((q, d))
    if not C:
        return None
    C.sort(key=lambda x: x[0])
    t = "Un colis livré" if len(C) == 1 else f"{len(C)} colis livrés"
    return {"t": f"{t} à {C[-1][0]:%H:%M}" if len(C) == 1 else t, "s": ", ".join(x for x in (_produit(d) for _, d in C[:3]) if x), "o": "colis", "r": t[:1].lower() + t[1:]}


def _faits(S, suivis, rappels, a, b):
    """Ce que SkyOS a fini tout seul entre deux moments : le Drive à sa facture, la poubelle vue à la caméra."""
    L, R = [], None

    def coches():
        nonlocal R
        if R is None:
            r = S.ha.lire("todo", "get_items", {"entity_id": rappels, "status": ["completed"]}) or {}
            R = (r.get(rappels) or {}).get("items") or []
        return R
    for _, d in _fiches(S, suivis, ["needs_action", "completed"]):
        q = S.q(d.get("fa")) if d.get("k") == "drive" and d.get("fa") else None
        if q and a <= q <= b:
            c = next((str(i.get("summary") or "").split(" · ")[0].strip() for i in coches() if d.get("ra") and i.get("uid") == d["ra"]), "")
            L.append({"k": "drive", "t": "Le Drive est terminé", "s": f"Facture reçue {S.le(q)}" + (f", « {c} » coché" if c else ""), "r": "Drive terminé"})
    v = S.q(((S.E.get(POUBELLE) or {}).get("attributes") or {}).get("last_triggered"))
    if v and a <= v <= b:  # le rappel coché dans la minute qui suit le regard : c'est elle qui l'a coché, pas lui
        for i in coches():
            q = S.q(i.get("completed"))
            if q and "poubelle" in str(i.get("summary") or "").lower() and 0 <= (q - v).total_seconds() <= 240:
                L.append({"k": "poubelle", "t": "La poubelle est en place", "s": f"Vue à la caméra {S.le(v)}, rappel coché", "r": "poubelle en place"})
                break
    return L


def _proche(S, repos=None):
    """0.55.0 : où est l'autre adulte du foyer, et l'heure utile. Position inconnue = pas de ligne. « repos » : l'agenda dit qu'il ou elle ne travaille pas aujourd'hui."""
    G = S.t.get("personnes") or []
    if len(G) < 2:
        return None
    eid, nom, ee = G[1][0], G[1][1], "e" if G[1][3] == "f" else ""
    e, z = (S.E.get(eid) or {}).get("state"), S.n.replace(hour=0, minute=0, second=0, microsecond=0)
    if e in (None, "", "unknown", "unavailable"):
        return None
    M = S.segs(eid, ("home",), z - J, S.n, 60)
    if e == "home":
        a = M[-1][0] if M else None
        venu = a and a > z - 4 * H and a > z - J  # rentré aujourd'hui, ou hier soir après 20 h
        return {"t": f"{nom} est à la maison", "s": f"Rentré{ee} {S.le(a)}" if venu else "En vacances" if repos == "vacances" else "Repos aujourd'hui" if repos else ""}
    part = M[-1][1] if M else None
    parti = f"Parti{ee} {S.le(part)}" if part else ""
    if e != "not_home":
        au = e.lower().startswith("travail")
        T = [a for a, _, _ in S.segs(eid, (e,), part or z - J, S.n, 60)]
        arr = f"arrivé{ee} {S.le(T[0])}" if T and part else ""
        return {"t": f"{nom} est " + ("au travail" if au else f"à {e}"), "s": maj(", ".join(x for x in (parti, arr) if x))}
    p, d = S.q(S.s("arrivee_prevue")), S.q(S.s("depart_travail"))
    if p and d and d.date() == S.n.date() and p > S.n - dt.timedelta(minutes=5) and 0 <= (S.n - d).total_seconds() < 7200:  # même règle que « elle rentre quand ? »
        return {"t": f"{nom} est en route", "s": f"Arrivée vers {p:%H:%M}, parti{ee} du travail à {d:%H:%M}"}
    return {"t": f"{nom} est sorti{ee}", "s": parti}


def _auto(S):
    """La voiture en ce moment, si elle est là."""
    b = S.f("auto_batterie")
    b = b if b is not None else S.f("auto_batterie2")
    if b is None or S.s("auto_lieu") not in (None, "home"):
        return None
    km, nom, si = S.f("auto_autonomie"), (S.t.get("noms") or {}).get("voiture", "La voiture"), S.s("auto_situation")
    if si == "deplacement":
        return None
    court, p = re.sub(r"^La ", "", nom), nb(b, 0)
    if si == "en_charge":
        return {"t": f"{nom} charge, {p} %", "s": f"{nb(km, 0)} km d'autonomie" if km is not None else "", "l": "#bmw", "r": f"{court} en charge"}
    L = [f"{nb(km, 0)} km" if km is not None else ""]
    if S.s("auto_cable") in ("on", "off"):
        L.append("branchée" if S.s("auto_cable") == "on" else "pas branchée")
    if si == "attente":
        f = next((z for a, z in S.t.get("heures_pleines") or [] if a <= S.n.hour + S.n.minute / 60 < z), None)
        L.append(f"reprise à {int(f):02d}:{int(f % 1 * 60):02d}" if f is not None else "recharge en attente")
    return {"t": f"{nom} est à {p} %", "s": ", ".join(x for x in L if x), "l": "#bmw", "r": f"{court} à {p} %", **({"or": 1} if b < 20 else {})}


def _volets(S):
    """Le soir : tous fermés et depuis quand, ou ceux qui restent ouverts une fois la nuit tombée."""
    V = [(v, (S.E.get(v[3]) or {}).get("state")) for v in S.t.get("volets") or []]
    O = [v[1] for v, e in V if e in ("open", "opening")]
    if not V or any(e in (None, "unknown", "unavailable") for _, e in V):
        return None
    if O:
        if not S._nuit():
            return None
        return {"t": f"{pl(len(O), 'volet')} encore ouvert{'s' if len(O) > 1 else ''}", "s": maj(", ".join(O[:4])) + (f" et {len(O) - 4} autres" if len(O) > 4 else ""), "l": "#volets", "or": 1}
    d = max((S.q((S.E.get(v[3]) or {}).get("last_changed")), v[3]) for v, _ in V)[1]
    q = S.dep(d)
    return {"t": "Tous les volets sont fermés", "s": maj(S.le(q)) if q else "", "l": "#volets", "r": "volets fermés"}


def _demain(S):
    F = _previsions(S)
    x = F.get(S.n.date() + J) or {}
    t = _temps_dit(x)
    if not t:
        return None
    return {"t": t, "s": f"{nb(x['bas'], 0)}° au plus bas".replace("-", "−") if x.get("bas") is not None else "", "dm": 1, "r": t.split(",")[0].lower() + " demain"}


def _retenu(S, appris, mem, a):
    """Ce que SkyOS a appris tout seul dans la nuit : une façon de parler, ou une ligne de plus sur toi."""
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


def _blocs(out, journal, m=""):
    def bloc(b, k, f):
        try:
            x = f()
        except Exception as ex:  # une ligne en moins, jamais un brief en moins
            journal(f"brief {m or 'matin'} : « {k} » illisible :", ex)
            x = None
        for y in x if isinstance(x, list) else [x] if x else []:
            out.append(dict({"k": k}, **y, b=b, **({"m": m} if m else {})))
        return bool(x)
    return bloc


def _garde(S, bloc):
    """SkyShield : un souci se dit tout de suite, avec ce qui ne va pas ; sinon sa ligne vient après les températures (ce que rend cette fonction)."""
    def un(souci):
        x = _skyshield(S)
        return x if x and bool(x.get("or")) == souci else None
    bloc("la", "skyshield", lambda: un(True))
    return lambda: bloc("la", "skyshield", lambda: un(False))


def absence(serie, n, tz, mini=30):
    """(départ, retour) de la dernière absence d'au moins 30 min finie, d'après l'historique de la personne ; None s'il n'est pas là."""
    E = []
    for s in serie or []:
        e, q = s.get("state"), s.get("last_changed") or s.get("last_updated")
        if e in (None, "unknown", "unavailable") or not q:
            continue
        ici = e == "home"
        if not E or E[-1][1] != ici:
            E.append((dt.datetime.fromisoformat(str(q)).astimezone(tz), ici))
    if not E or not E[-1][1]:
        return None
    for i in range(len(E) - 1, 1, -1):  # E[0] est l'état au début de la période lue : son heure n'est pas un vrai départ
        if E[i][1] and (E[i][0] - E[i - 1][0]).total_seconds() >= mini * 60:
            return E[i - 1][0], E[i][0]
    return None


def lignes_retour(S, dep, ret, journal=print, mails="", suivis="", rappels="", repos=None):
    """En rentrant : l'état à date, puis ce que SkyOS a reçu ou fait pendant l'absence. Ce qui a tourné et qui est passé : l'écran le lit dans le journal de la maison."""
    out = []
    bloc = _blocs(out, journal, "retour")
    bloc("la", "proche", lambda: _proche(S, repos))
    garde = _garde(S, bloc)
    bloc("la", "chauffage", lambda: _chauffage(S, S.n.replace(hour=0, minute=0, second=0, microsecond=0) + J))
    bloc("la", "tourne", lambda: _tourne(S))
    bloc("la", "auto", lambda: _auto(S))
    bloc("la", "temp", lambda: _temperatures(S))
    garde()
    bloc("sky", "colis", lambda: _livres(S, dep, ret))
    bloc("sky", "faits", lambda: _faits(S, suivis, rappels, dep, ret))
    drive = any(x["k"] == "drive" for x in out)
    bloc("sky", "mails", lambda: _mails(S, mails, dep, ret, "", r"intermarch.*facture" if drive else None))
    return out


def lignes_soir(S, journal=print, suivis="", rappels="", repos=None):
    """Le soir : l'état à date, le temps de demain, puis ce que SkyOS a fait seul dans la journée."""
    z, out = S.n.replace(hour=0, minute=0, second=0, microsecond=0), []
    bloc = _blocs(out, journal, "soir")
    bloc("la", "proche", lambda: _proche(S, repos))
    garde = _garde(S, bloc)
    bloc("la", "chauffage", lambda: _chauffage(S, z + J))
    bloc("la", "tourne", lambda: _tourne(S))
    bloc("la", "auto", lambda: _auto(S))
    bloc("la", "volets", lambda: _volets(S))
    bloc("la", "temp", lambda: _temperatures(S))
    garde()
    bloc("dem", "meteo", lambda: _demain(S))
    bloc("sky", "faits", lambda: _faits(S, suivis, rappels, z, S.n))
    return out


def lignes_midi(S, journal=print, repos=None):
    """0.74.0, à la mi-journée : l'état à date, et les colis attendus. Tous les jours, même s'il n'est pas chez lui (son choix)."""
    z, out = S.n.replace(hour=0, minute=0, second=0, microsecond=0), []
    bloc = _blocs(out, journal, "midi")
    bloc("la", "proche", lambda: _proche(S, repos))
    bloc("la", "vigilance", lambda: _vigilance(S))
    garde = _garde(S, bloc)
    bloc("la", "manque", lambda: _manque(S))
    bloc("la", "chauffage", lambda: _chauffage(S, z + J))
    bloc("la", "tourne", lambda: _tourne(S))
    bloc("la", "auto", lambda: _auto(S))
    bloc("la", "temp", lambda: _temperatures(S))
    garde()
    bloc("sky", "colis", lambda: _colis(S))
    return out


def lignes(S, journal=print, mails="", appris="", mem=None, repos=None):
    """Les lignes du matin, par bloc (b) : « nuit » = ce qui s'est passé, « la » = l'état à date, « sky » = ce que SkyOS a reçu ou fait. Une chose est dite une seule fois."""
    z = S.n.replace(hour=0, minute=0, second=0, microsecond=0)
    soir, nuit, matin_ = z - 4 * H, z - 2 * H, z + 7 * H
    out = []
    bloc = _blocs(out, journal)
    bloc("nuit", "nuit", lambda: _nuit(S))
    dite = bloc("nuit", "auto", lambda: _recharge(S, soir))
    bloc("nuit", "coupures", lambda: _coupures(S, soir))
    bloc("la", "proche", lambda: _proche(S, repos))
    bloc("la", "vigilance", lambda: _vigilance(S))
    garde = _garde(S, bloc)
    bloc("la", "manque", lambda: _manque(S))
    bloc("la", "chauffage", lambda: _chauffage(S, z + J))
    bloc("la", "tourne", lambda: _tourne(S))
    if not dite:
        bloc("la", "auto", lambda: _voiture(S))
    bloc("la", "temp", lambda: _temperatures(S))
    garde()
    bloc("la", "meteo", lambda: _meteo(S))
    bloc("la", "conso", lambda: _conso(S))
    bloc("sky", "mails", lambda: _mails(S, mails, nuit, matin_))
    bloc("sky", "colis", lambda: _colis(S))
    bloc("sky", "retenu", lambda: _retenu(S, appris, mem, nuit))
    return out
