"""0.35.0 — ce qu'il demande sur ses rappels, compris et répondu sans appel à Claude.

« ouvre mes rappels », « c'est quand le prochain … ? », « c'est fait, coche celui-ci », « je suis absent samedi ».
Aucune action ici : la réponse porte `rappels` (type, uid…). Cocher est fait par une automatisation de la maison, déplacer par Kevin.
Une phrase pas reconnue, ou un rappel introuvable, part en question comme avant.
"""

import datetime as dt
import re
import unicodedata

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
VIDES = set("le la les l un une de du des d a au aux et en pour mon ma mes son sa ses ce cet cette rappel rappels routine routines prochain prochaine prochains "
            "faire skynet stp s il te plait est quand que qui dans sur avec bien fait moi me".split())


def plat(t):
    t = unicodedata.normalize("NFD", str(t or "").lower().replace("’", "'"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9'/: -]+", " ", t)).strip()


def _mots(t):
    return [m for m in re.split(r"[^a-z0-9]+", plat(t)) if m and m not in VIDES and len(m) > 1]


def _colle(a, b):  # « panneau » et « panneaux », « pile » et « piles »
    return a == b or (min(len(a), len(b)) >= 4 and (a.startswith(b) or b.startswith(a)) and abs(len(a) - len(b)) <= 2)


def chercher(cite, lignes):
    """Les rappels dont le titre contient tous les mots cités. Le titre le plus proche d'abord."""
    q = _mots(cite)
    if not q:
        return []
    out = []
    for l in lignes:
        t = _mots(l["titre"])
        if all(any(_colle(m, x) for x in t) for m in q):
            out.append((len(t) - len(q), l["quand"], l))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def jour_dit(d, n):
    e = (d.date() - n.date()).days
    nom = f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day}"
    if e == 0:
        return "aujourd'hui"
    if e in (1, -1):
        return ("demain" if e == 1 else "hier") + f", {nom}"
    return nom + (f" {MOIS[d.month - 1]}" if d.month != n.month or e > 20 or e < 0 else "") + (f" {d.year}" if abs(e) > 300 else "")


def quand_dit(d, n):
    return f"{jour_dit(d, n)} à {d:%H:%M}"


def _nom(l):
    t = re.sub(r"^!\s*", "", str(l["titre"] or "")).strip(" :")
    return t[:1].upper() + t[1:]


# ---------------------------------------------------------------- reconnaître
_DEBUT = re.compile(r"^(?:(?:ok|bon|bien|super|parfait|alors|et|du coup|merci|skynet|stp|tu peux|peux-tu|peux tu|dis-moi|dis moi)[ ,]+)+")
_OUVRIR = re.compile(r"^(?:ouvre|ouvrir|montre|affiche|voir)(?:[- ]?moi)?(?: tous)? (?:mes|les) rappels$|^(?:mes |les )?rappels$")
_QUAND = [re.compile(x) for x in (
    r"^(?:le |mon |la |ma )?(?:prochain |prochaine )?(?:rappel |routine )?(?P<x>.+?),? (?:il |elle |c')?(?:etait|est|sera|c'est|tombe|revient)(?: prevue?)?(?: pour)? quand$",
    r"^(?:c'est|c'etait|est|il est|elle est|tombe|revient) quand (?:le |mon |la |ma |les )?(?:prochain |prochaine )?(?P<x>.+)$",
    r"^quand (?:est|c'est|tombe|revient|sera|est-ce)(?: que (?:tombe|revient))? (?:le |mon |la |ma |les )?(?:prochain |prochaine )?(?P<x>.+)$",
    r"^(?:donne(?:[- ]?moi)? |quelle est |c'est quoi |redonne(?:[- ]?moi)? )?(?:la |le )?(?:date|jour|heure) (?:du|de la|de mon|de ma|des|de l'|de) ?(?:prochain |prochaine )?(?P<x>.+)$",
    r"^(?:le |mon |la |ma )?(?:rappel|routine) (?P<x>.+?)(?: (?:de |d'|pour )(?:demain|aujourd'hui|ce soir))?$",
    r"^(?:le |mon |la |ma )?prochaine? (?:rappel |routine )?(?P<x>.+?)(?: c'est quand)?$",
)]
_VEUT = r"^(?:(?:quels? (?:sont|est)|c'est quoi|donne(?:[- ]?moi)?|montre(?:[- ]?moi)?|liste(?:[- ]?moi)?|j'ai|ai-je|est-ce que j'ai|il y a|y a|combien|quoi|comme|de|d'|des|du|les|le|mes|mon) ?)*"
_RETARD = re.compile(_VEUT + r"(?:(?:rappels?|choses?|trucs?|routines?) )?(?:qui (?:sont|est) )?(?:en retard|pas (?:encore )?(?:fait|faits|coches?))$")
_PROCHAIN = re.compile(_VEUT + r"(?:prochaine? (?:rappel|chose a faire|truc a faire))(?: c'est (?:quoi|quand))?$|^(?:et )?(?:apres|ensuite) j'ai quoi$|^j'ai quoi (?:apres|ensuite)$|^(?:c'est quand|quand est|quand c'est) (?:le |mon )?prochain rappel$")
_FAIT = r"(?:c'est (?:bon|fait|ok|regle)|je l'ai fait|(?:c'est )?deja fait)"
_FAIT_SEUL = r"(?:c'est (?:deja )?fait|je l'ai fait|deja fait)"  # « c'est bon » tout seul veut souvent dire « d'accord »
_COCHE = re.compile(r"^(?:" + _FAIT + r"[ ,:]*(?:tu peux |peux-tu |et |donc |alors )?)?(?:coche|cocher|valide|valider|marque)(?:[- ]?(?:le|la|les))?(?: comme)?(?: faite?)?(?: (?P<x>.+))?$")
_CESTFAIT = re.compile(r"^(?:" + _FAIT_SEUL + r")(?: (?:pour|le|la) (?P<x>.+))?$")
_CELUICI = re.compile(r"^(?:celui|celle)?[- ]?(?:ci|la)?$|^(?:ce|cette) (?:rappel|routine)(?:[- ]?(?:ci|la))?$|^(?:le |la )?(?:meme|dernier|derniere)$|^ca$|^le rappel$")
_SUITE = re.compile(r"\s+(?:et|puis) (?:assure|verifie|fais|cree|dis|donne|regarde|remets|que la|la routine|le prochain|le suivant).*$")
_ABSENT = re.compile(r"\b(?:je (?:suis|serai|serais|vais etre|pars)|on (?:est|sera|part)|nous (?:sommes|serons))\b.*\b(?:absente?s?|pas (?:la|chez (?:moi|nous)|a la maison|dispo(?:nible)?s?))\b"
                     r"|\bje (?:ne )?(?:suis|serai|serais) pas (?:la|chez (?:moi|nous)|a la maison)\b|\bje pars (?:en (?:week[- ]?end|vacances|voyage)|tout(?:e)? l[ea])\b|^absente? (?:demain|samedi|dimanche|lundi|mardi|mercredi|jeudi|vendredi|le |du |ce )")


def lire_jours(t, n):
    """(début, fin) d'une absence dite en toutes lettres, ou None."""
    j0 = n.replace(hour=0, minute=0, second=0, microsecond=0)
    m = re.search(r"\bdu (\d{1,2})(?:er)?(?: (" + "|".join(plat(x) for x in MOIS) + r"))? au (\d{1,2})(?:er)?(?: (" + "|".join(plat(x) for x in MOIS) + r"))?", t)
    pm = [plat(x) for x in MOIS]

    def date(j, mois):
        for k in range(0, 13):
            a, b = divmod(j0.month - 1 + k, 12)
            if mois and pm[b] != mois:
                continue
            try:
                d = j0.replace(year=j0.year + a, month=b + 1, day=j)
            except ValueError:
                continue
            if d >= j0:
                return d
        return None
    if m:
        fin = date(int(m[3]), m[4])
        deb = date(int(m[1]), m[2] or (m[4] if int(m[1]) <= int(m[3]) else None))
        return (deb, fin + dt.timedelta(days=1)) if deb and fin and dt.timedelta(0) <= fin - deb < dt.timedelta(days=40) else None
    d = None
    if re.search(r"\bapres[- ]demain\b", t):
        d = j0 + dt.timedelta(days=2)
    elif re.search(r"\bdemain\b", t):
        d = j0 + dt.timedelta(days=1)
    elif re.search(r"\b(?:ce |le )?week[- ]?end\b", t):
        e = (5 - n.weekday()) % 7 if n.weekday() != 6 else 6
        d = j0 + dt.timedelta(days=e)
        if "week" in t and not re.search(r"\b(?:samedi|dimanche)\b", t):
            return d, d + dt.timedelta(days=2)
    if d is None:
        m = re.search(r"\b(?:le )?(\d{1,2})(?:er)? (" + "|".join(pm) + r")\b", t) or re.search(r"\ble (?:(?:" + "|".join(JOURS) + r") )?(\d{1,2})(?:er)?\b(?! ?h)", t) \
            or re.search(r"\b(?:" + "|".join(JOURS) + r") (\d{1,2})(?:er)?\b(?! ?h)", t)
        if m:
            d = date(int(m[1]), m[2] if m.re.groups > 1 else None)
    if d is None:
        js = [i for i in range(7) if re.search(r"\b" + JOURS[i] + r"\b", t)]
        if js:
            L = sorted((j0 + dt.timedelta(days=(i - n.weekday()) % 7 or 7) for i in js))
            if len(L) > 2 or (len(L) == 2 and (L[1] - L[0]).days > 1):
                return None
            if len(L) == 2:
                return L[0], L[1] + dt.timedelta(days=1)
            d = L[0]
    if d is None and re.search(r"\b(?:aujourd'hui|ce soir|cet apres[- ]midi)\b", t):
        d = j0
    if d is None:
        return None
    H = dt.timedelta(hours=1)
    if re.search(r"\bapres[- ]midi\b", t):
        return d + 12 * H, d + 18 * H
    if re.search(r"\bsoir(?:ee)?\b", t):
        return d + 18 * H, d + 24 * H
    if re.search(r"\bmatin(?:ee)?\b", t):
        return d, d + 12 * H
    return d, d + 24 * H


def comprendre(texte, n):
    """{"type", ...} ou None. Ne lit rien, ne lance rien."""
    brut = str(texte or "")
    p = re.match(r"^À propos du rappel « (.{2,120}?) » : (.*)$", brut, re.S)  # écrit depuis un rappel ouvert : c'est celui-là
    if p:
        d = comprendre(p[2], n)
        return dict(d, cite=p[1], nu=False) if d and (d["type"] == "quand" or d["type"] == "cocher" and not d["cite"]) else None
    t = plat(re.sub(r"[?!.…]+", " ", brut))
    t = _DEBUT.sub("", t).strip(" ,")
    if not t or len(t) > 170:
        return None
    if _OUVRIR.match(t):
        return {"type": "ouvrir"}
    if _RETARD.match(t):
        return {"type": "retard"}
    if _PROCHAIN.match(t):
        return {"type": "prochain"}
    if _ABSENT.search(t) and not re.search(r"\b(?:quand|si|est-ce|rappelle|rappel|dis|mail|reponds|previens)\b", t):
        p = lire_jours(t, n)
        return {"type": "absence", "du": p[0], "au": p[1]} if p else None
    c = _SUITE.sub("", t)
    m = _COCHE.match(c) or _CESTFAIT.match(c)
    if m:
        x = (m["x"] or "").strip()
        x = re.sub(r"^(?:le |la |les |mon |ma |mes )?(?:rappel |routine )?(?:de |du |pour )?", "", x) if not _CELUICI.match(x) else ""
        if x and (not _mots(x) or re.search(r"\b(?:mails?|courses|colis|liste|drive|biocoop|recettes?)\b", x)):
            return None
        return {"type": "cocher", "cite": x, "nu": m.re is not _COCHE, "rappel": bool(re.search(r"\b(?:rappels?|routines?)\b", c))}
    if re.search(r"\b(?:drive|colis|livraison|robot|four|amele|machine|lave(?!-| vaisselle)|recharge|voiture|mail|recettes?|chauffage|noel|ferie)\b", t) and "rappel" not in t and "routine" not in t:
        return None
    for r in _QUAND:
        m = r.match(t)
        if m and _mots(m["x"]) and len(_mots(m["x"])) <= 6:
            return {"type": "quand", "cite": m["x"]}
    return None


# ---------------------------------------------------------------- répondre
def lignes_ouvertes(items, tz):
    out = []
    for i in items:
        d = _date(i.get("due"), tz)
        desc = i.get("description") or ""
        if d:
            out.append({"uid": i.get("uid"), "titre": i.get("summary") or "", "quand": d, "routine": desc.startswith("[routine]") and "[anniv]" not in desc})
    return out


def _date(v, tz):
    try:
        s = str(v or "")
        d = dt.datetime.fromisoformat(s if "T" in s or " " in s else s + "T08:00:00")
        return (d.replace(tzinfo=tz) if d.tzinfo is None else d.astimezone(tz)) if s else None
    except ValueError:
        return None


def passages(evs, titre, apres, tz, vacances=()):
    """Les dates d'une routine après une date, vacances sautées quand la routine le demande."""
    V = [(_date(v.get("start"), tz), _date(v.get("end"), tz)) for v in vacances]
    L = []
    for e in evs:
        d = _date(e.get("start"), tz)
        if e.get("summary") != titre or not d or d <= apres:
            continue
        if "hors vacances" in (e.get("description") or "") and any(a and b and a.replace(hour=0) <= d < b for a, b in V):
            continue
        L.append(d)
    return sorted(set(L))


def cible_precedente(fil, n):
    """Les rappels dont on parlait il y a moins de 10 minutes : la dernière réponse qui en montre."""
    for x in reversed(fil[-3:]):
        try:
            if (n - dt.datetime.fromisoformat(x.get("le") or "")).total_seconds() > 600:
                return []
        except (ValueError, TypeError):
            return []
        r = x.get("rappels") or {}
        if r.get("uid") and r.get("type") != "cocher":
            return [r["uid"]]
        u = [l["cible"] for l in x.get("lignes") or [] if l.get("genre") == "rappel" and l.get("cible")]
        a = x.get("action") or {}
        if not u and str(a.get("type") or "").startswith("rappel_") and a.get("cible"):
            u = [a["cible"]]
        if u:
            return list(dict.fromkeys(u))
    return []


BASE = {"sait": True, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""},
        "sources": [{"quoi": "Tes rappels", "detail": "Sans appel à Claude"}]}


def _rep(ess, sous="", **r):
    t = (ess + ("" if ess[-1:] in "?!." else ".") + (" " + sous + ("" if sous[-1:] in "?!." else ".") if sous else "")).strip()
    return dict(BASE, essentiel=ess, sous=sous, texte=t, texte_court=t, **r)


def repondre(d, n, ouverts, evs=(), vacances=(), fil=(), faits=()):
    """La réponse prête, ou None (elle part en question). `ouverts` : lignes_ouvertes ; `evs` : passages du calendrier des routines."""
    ty = d["type"]
    if ty == "ouvrir":
        k = sum(1 for l in ouverts if l["quand"].date() <= n.date())
        return _rep(f"{k} rappel{'s' if k > 1 else ''} pour aujourd'hui" if k else "Aucun rappel pour aujourd'hui", "", rappels={"type": "ouvrir"})
    if ty == "retard":
        L = sorted((l for l in ouverts if l["quand"] < n - dt.timedelta(minutes=30)), key=lambda l: l["quand"])
        return _rep(f"{len(L)} rappel{'s' if len(L) > 1 else ''} en retard" if L else "Aucun rappel en retard", "", rappels={"type": "quand"}, lignes=[_ligne(l, n) for l in L[-8:]])
    if ty == "prochain":
        L = sorted((l for l in ouverts if l["quand"] > n), key=lambda l: l["quand"])
        if not L:
            return _rep("Aucun rappel à venir", "", rappels={"type": "quand"})
        return _rep(f"{_nom(L[0])} : {quand_dit(L[0]['quand'], n)}", f"Ensuite : {_nom(L[1])}, {quand_dit(L[1]['quand'], n)}" if len(L) > 1 else "", rappels={"type": "quand", "uid": L[0]["uid"]})
    if ty == "absence":
        a, b = d["du"], d["au"]
        if b <= n:
            return None
        fin = b - dt.timedelta(minutes=1)
        nom = lambda x: f"{JOURS[x.weekday()]} {'1er' if x.day == 1 else x.day}" + (f" {MOIS[x.month - 1]}" if x.month != n.month else "")
        if fin.date() != a.date():
            dit = f"du {nom(a)} au {nom(fin)}"
        else:
            h = (a.hour, (b - a).total_seconds() / 3600)
            dit = nom(a) + {(0, 12.0): " au matin", (12, 6.0): " après-midi", (18, 6.0): " au soir"}.get(h, "")
        k = sum(1 for l in ouverts if a <= l["quand"] < b)
        return _rep(f"Absent {dit}", f"{k} chose{'s' if k > 1 else ''} prévue{'s' if k > 1 else ''} à ce moment-là, ouvre pour les ranger" if k else "Rien de prévu à ce moment-là",
                    rappels={"type": "absence", "du": a.isoformat(timespec="minutes"), "au": b.isoformat(timespec="minutes"), "dit": dit})
    par = {l["uid"]: l for l in ouverts}
    if ty == "quand":
        L = chercher(d["cite"], ouverts)
        if not L:  # une routine cochée sans ligne ouverte : la date vient de son calendrier
            noms = {}
            for e in evs:
                noms.setdefault(e.get("summary"), {"titre": e.get("summary") or "", "quand": n})
            R = chercher(d["cite"], list(noms.values()))
            if not R:
                return None
            P = passages(evs, R[0]["titre"], n, n.tzinfo, vacances)
            if not P:
                return None
            return _rep(f"{_nom(R[0])} : {quand_dit(P[0], n)}", f"Ensuite : {quand_dit(P[1], n)}" if len(P) > 1 else "", rappels={"type": "quand"})
        if len({x["titre"] for x in L}) > 1 and len(_mots(L[0]["titre"])) > len(_mots(d["cite"])):
            return _rep(f"{len(L[:4])} rappels correspondent", "", rappels={"type": "quand"},
                        lignes=[_ligne(l, n) for l in L[:4]])
        l = L[0]
        P = passages(evs, l["titre"], max(l["quand"], n), n.tzinfo, vacances) if l["routine"] else []
        ret = l["quand"] < n - dt.timedelta(minutes=30)
        return _rep(f"{_nom(l)} : {quand_dit(l['quand'], n)}" + (", pas encore coché" if ret else ""), f"Ensuite : {quand_dit(P[0], n)}" if P else "",
                    rappels={"type": "quand", "uid": l["uid"]})
    if ty == "cocher":
        if d["cite"]:
            L = chercher(d["cite"], ouverts)
            if not L:  # mal entendu (« partiels » pour « Eparcyl ») : il choisit, plutôt que de repartir en question
                P = sorted((x for x in ouverts if abs(x["quand"] - n) < dt.timedelta(days=2)), key=lambda x: abs(x["quand"] - n))[:5]
                return _choisir(sorted(P, key=lambda x: x["quand"]), n, "Je ne trouve pas ce rappel, lequel est fait ?") if d.get("rappel") and P else None
            if len({x["titre"] for x in L}) > 1 and len(_mots(L[0]["titre"])) > len(_mots(d["cite"])):
                return _choisir(L[:4], n)  # deux rappels possibles : il choisit, un mauvais rappel coché se perdrait
            l = L[0]
        else:
            U = [par[u] for u in cible_precedente(list(fil), n) if u in par]
            if len(U) == 1:
                l = U[0]
            elif U:
                return _choisir(U[:4], n)
            elif d["nu"]:
                return None  # « c'est fait » tout seul, sans rappel dont on parlait : ce n'est pas forcément un rappel
            else:
                P = sorted((x for x in ouverts if x["quand"] <= n + dt.timedelta(hours=1)), key=lambda x: x["quand"], reverse=True)[:4]
                return _choisir(P, n) if P else None
        P = passages(evs, l["titre"], max(l["quand"], n), n.tzinfo, vacances) if l["routine"] else []
        return _rep(f"{_nom(l)} : je le coche", f"Le suivant : {quand_dit(P[0], n)}" if P else "",
                    rappels={"type": "cocher", "uid": l["uid"], "titre": _nom(l), **({"suivant": quand_dit(P[0], n)} if P else {})})
    return None


def _ligne(l, n):
    e = (l["quand"].date() - n.date()).days
    j = "auj." if e == 0 else "demain" if e == 1 else f"{JOURS[l['quand'].weekday()][:3]}. {l['quand'].day}" if 1 < e < 21 else l["quand"].strftime("%d/%m")
    return {"quand": f"{j} {l['quand']:%H:%M}", "quoi": _nom(l), "cible": l["uid"], "genre": "rappel"}


def _choisir(L, n, ess="Lequel est fait ?"):
    r = _rep(ess, "", rappels={"type": "choisir"}, lignes=[_ligne(l, n) for l in L])
    r["texte"] = r["texte_court"] = ess + " " + ", ".join(_nom(l) for l in L) + "."
    return r
