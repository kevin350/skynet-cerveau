"""0.73.0 — changer une routine en le disant : rythme, jour, heure, nom, pause, reprise, arrêt. Écrit ou dicté, la même entrée.

Ici, seulement lire la phrase, trouver la routine et calculer la nouvelle série d'après ce qui est écrit au calendrier. Rien n'est écrit : l'écran de Skynet
remplace la série, la relit, et garde de quoi annuler. Une routine ou un rythme pas sûr : une question, rien ne change. Aucun nom de la maison ici."""
import datetime as dt
import re

import demandes_rappels as dr
import oral
import revient
import routines
from regler import jours
from savoir import JOURS, plat

_J = "|".join(JOURS)
_PM = [plat(m) for m in routines.MOIS]
_POLI = re.compile(r"^(?:ok|bon|alors|et|si|mais|du coup|stp|skynet|s il te plait|tu peux|peux tu|tu pourrais|pourrais tu|est ce que tu (?:peux|pourrais)|je (?:veux|voudrais|prefere(?:rais)?)(?: que tu)?|il faut(?: que tu)?|il faudrait|faudrait|faut|merci de)\s+")
_CORRIGE = re.compile(r"^(?:non|en fait|finalement|plutot|c est|ca devrait etre)\s+")
_CHANGE = re.compile(r"^(?:(?:re)?(?:chang|modifi|pass|regl|bascul|transform|corrig|cal)(?:e|es|ez|er)|(?:re)?(?:mets|met|mettre)|fais|faire)\b\s*")
_STOP = re.compile(r"^(?:arret(?:e|es|ez|er)|stopp(?:e|er)|supprim(?:e|er)|enlev(?:e|er)|retir(?:e|er)|effac(?:e|er)|annul(?:e|er))\b\s*")
_PLUS = re.compile(r"^(?:ne )?(?:me )?rappelle (?:moi )?plus(?: d| de| du| des)?\s+|^(?:je )?(?:ne )?(?:veux|ai) plus (?:besoin )?(?:d |de |du |des |la |le )?(?:routine )?\s*(?=\w)")
_PAUSE = re.compile(r"^(?:mets?|mettre) en pause\b\s*(?P<a>.*)$|^(?:mets?|mettre) (?P<b>.+?) en pause\b\s*(?P<c>.*)$|^(?:suspend(?:s|re)?)\b\s*(?P<d>.*)$")
_REPRISE = re.compile(r"^(?:reprend(?:s|re)?|relanc(?:e|er)|reactiv(?:e|er)|redemarr(?:e|er)|remets? en route|enlev(?:e|er) la pause(?: de| du| sur)?)\b\s*")
_JUSQUA = re.compile(r"\b(?:jusqu (?:a|au|en)|avant le)\s+(?P<d>.+)$|\b(?:pendant|pour|durant) (?P<n>\d{1,2}|" + "|".join(routines.NB) + r") (?P<u>jours?|semaines?|mois)\b.*$")
_BON = re.compile(r"\b(?:pour (?:de bon|toujours)|definitivement)\b")
_TOUJOURS = re.compile(r"\b(?:toutes les fois|a chaque fois|(?:pour )?toute la suite|toujours|desormais|dorenavant|maintenant|a l avenir|a partir de maintenant|tout le temps|pour de bon)\b")
_CETTE = re.compile(r"\b(?:cette fois|la prochaine fois|ce coup ci|une seule fois|juste (?:demain|ce soir|aujourd hui))\b")
_LIEU_DE = re.compile(r"\s+(?:au lieu d|a la place d|plutot qu|et (?:non|plus)\b|et pas\b).*$")
_DEPART = re.compile(r"\s*\b(?:a partir d(?:u|e(?: la)?)|a compter d(?:u|e)|en commencant(?: par)?|des) (?P<d>(?:le |" + _J + r"|demain|apres demain|\d{1,2}(?:er)? ?(?:" + "|".join(_PM) + r")?|la semaine).*)$|\s*\ba partir d(?:u|e) (?P<e>.+)$")
_FREQ = re.compile(rf"\b(?:tou(?:s|t|te|tes) (?:les?|la)\b|chaques?\b|(?:une?|1) (?:{_J}|jour|semaine|mois) sur\b|(?:une|1) fois (?:par|tous|toutes)\b|le (?:\d{{1,2}}|1er|premier) (?:de chaque|du) mois\b|en semaine\b|du (?:{_J}) au (?:{_J})\b|(?:les? |tous )?(?:{_J})s? et (?:le |les )?(?:{_J})s?\b)")
_H = r"(\d{1,2}) ?h(?:eures?)?(?: ?(\d{2}))?\b"
_HEURE = re.compile(r"\s*\b(?:(?:a|vers|pour|des) )?" + _H)
_DE = re.compile(r"\b(?:celle )?d(?:e|u) " + _H + r"(?=\s)")
_JOUR = re.compile(rf"\s*\b(?P<p>le|les|au|aux|a)? ?(?P<j>{_J})s?$")
_JMOIS = re.compile(r"\s*\b(?:le|au) (\d{1,2})(?:er)?(?: du mois)?$")
_CREUX = revient._CREUX | set("rythme jour heure date nom chaine a en au aux du des et pour vers que qu soit devienne deviens elle il celle celui lui toutes tous moi ca".split())
_GARDES = re.compile(r"\b(?:drive|poubelles?|cantine|garderie)\b")  # la maison reconnaît ces routines-là à leur nom
ANNULE = re.compile(r"^(?:(?:non|oups|attends?|finalement|stp) )*(?:annule|defais|reviens en arriere|remets(?: la)? comme avant)(?: (?:ca|cela|le changement|la modification|la modif|ce changement))?(?: stp)?$")


def _net(b):
    b = re.sub(r"\b(\d{1,2}):(\d{2})\b", r"\1h\2", str(b or "").replace("’", "'"))
    b = re.sub(r"\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b", lambda m: f"{int(m[1])} {_PM[int(m[2]) - 1]}" if 1 <= int(m[2]) <= 12 else m[0], b)
    return re.sub(r"(?<!après[ -])(?<!apres[ -])\bmidi\b", "12h", b, flags=re.I)


def _bord(t):
    while (m := _POLI.match(t)):
        t = t[m.end():]
    return re.sub(r"(?: (?:stp|s il te plait|merci|ok))+$", "", t).strip()


def _cite(t):
    return " ".join(w for w in t.split() if w not in _CREUX)


def comprendre(texte, ouvert=""):
    """→ {"g": rythme | nom | pause | reprise | arret | jours, "cite", "exact", "routine" (le mot est dit), …} ou None : ce n'est pas un changement de routine. Ne lit rien."""
    b = re.sub(r"\s+", " ", re.sub(r"^ESSAI[\s:,–-]*", "", str(texte or ""))).strip()
    m = re.match(r"^\(?À propos d(?:u rappel|e) « (.{2,170}?) »\)? ?:? ?(.*)$", b)
    if m:
        ouvert, b = m[1], m[2]
    b = _net(re.sub(r"^À propos de tes questions : ", "", b))
    if not b or len(b) > 260 or "\n" in b:
        return None
    t0 = plat(b)
    if oral.question(re.sub(r"\s*\?$", "", b) if re.match(r"(?:(?:ok|bon|skynet|et) )*(?:tu peux|peux tu|tu pourrais|pourrais tu|est ce que tu p)", t0) else b):
        return None
    d = {"cite": "", "exact": False, "routine": bool(re.search(r"\broutine\b", t0)), "ouvert": ouvert}
    if re.search(r"\b(?:une|nouvelle|deuxieme) (?:nouvelle |autre )?routine\b|\broutines\b", t0):
        return None
    # le nom : ses lettres à lui sont gardées
    m = re.match(r"^(?:.{0,40}?\s)?renomm\w*[ -](?:«\s*(?P<x>.+?)\s*»|(?P<y>.*?))\s*(?::|\ben\b)\s*(?:«\s*)?(?P<n>.+?)(?:\s*»)?[ .!]*$", re.sub(r"(?i)\b(?:la |ma |cette )?routine\s+", "", b), re.I)
    if m:
        neuf = re.sub(r"\s+", " ", m["n"]).strip()
        return dict(d, g="nom", cite=m["x"] or _cite(plat(m["y"])), exact=bool(m["x"]), nom=neuf[:1].upper() + neuf[1:]) if 1 < len(neuf) <= 120 else None
    m = re.search(r"«\s*(.+?)\s*»", b)
    if m:
        d.update(cite=m[1], exact=True)
        b = b[:m.start()] + " " + b[m.end():]
    t = _bord(plat(b))
    corr = False
    while (m := _CORRIGE.match(t)):
        corr, t = True, _bord(t[m.end():])
    d["bon"] = bool(_BON.search(t))
    cite = lambda s: {} if d["exact"] else {"cite": _cite(s)}
    p = _PAUSE.match(t)
    if p or (_STOP.match(t) or re.match(r"pas (?:d|de) ", t)) and _JUSQUA.search(t):
        s = " ".join(x for x in (p["a"], p["b"], p["c"], p["d"]) if x) if p else re.sub(r"^pas (?:d|de) ", "", _STOP.sub("", t))
        j = _JUSQUA.search(s)
        return dict(d, g="pause", fin=(j["d"] or f"{j['n']} {j['u']}") if j else "", duree=bool(j and j["n"]), **cite(s[:j.start()] if j else s))
    m = re.match(rf"^(?P<v>enleve|retire|supprime|ajoute|rajoute) (?:aussi )?(?P<j>(?:(?:le|les|et|aussi) |(?:{_J})s?\b ?)+)(?:(?:a|de|du|d|pour|dans|sur) (?P<x>.*))?$", t)
    if m and jours(m["j"]):
        return dict(d, g="jours", plus=m["v"].endswith("ajoute"), J=jours(m["j"]), **cite(m["x"] or ""))
    if _REPRISE.match(t):
        return dict(d, g="reprise", **cite(_REPRISE.sub("", t)))
    if _STOP.match(t) or _PLUS.match(t):
        if re.search(r"\b(?:liste|courses?|tuile|carte|mails?|lien|sujet|agenda|minuteur|ordres?)\b", t):
            return None
        return dict(d, g="arret", **cite(_BON.sub("", _PLUS.sub("", t) if _PLUS.match(t) else _STOP.sub("", t))))
    v = _CHANGE.match(t)
    m = None if v or d["exact"] else re.match(r"^(?P<x>.+?) (?:doit (?:etre|revenir|passer|tomber)|devient|passe|c est(?=.*\b(?:maintenant|desormais|dorenavant)\b))\b (?P<y>.+)$", t)
    if m and (d["routine"] or _FREQ.search(m["y"])):  # « la routine comptes, c'est tous les lundis maintenant »
        corr, t = True, f"{m['x']} {m['y']}"
    if _CETTE.search(t) or not (v or corr or ouvert and _FREQ.search(t)):
        return None
    s = _LIEU_DE.sub("", t[v.end():] if v else t)
    toujours = bool(_TOUJOURS.search(s))
    s = re.sub(r"\s+", " ", _TOUJOURS.sub(" ", s)).strip()
    x = dict(d, g="rythme", freq="", heure=None, jour=None, jmois=None, depart="", de=None, net=False)
    m = _DEPART.search(s)
    if m and _FREQ.search(s[:m.start()] + " ") or m and not _FREQ.search(s):
        x["depart"], s = (m["d"] or m["e"]).strip(), s[:m.start()].strip()
    m = _DE.search(" " + s + " ")
    if m:
        x["de"], s = f"{int(m[1]):02d}:{m[2] or '00'}", (" " + s + " ")[:m.start()].strip() + " " + (" " + s + " ")[m.end():].strip()
    H = list(_HEURE.finditer(s))
    if len(H) > 1:
        return None
    if H:
        h, mn = int(H[0][1]), int(H[0][2] or 0)
        if h > 23 or mn > 59:
            return None
        if h < 12 and re.search(r"\b(?:soir|apres midi)\b", s):
            h += 12
        x["heure"], s = f"{h:02d}:{mn:02d}", (s[:H[0].start()] + " " + s[H[0].end():]).strip()
    s = re.sub(r"\s+", " ", s)
    f = _FREQ.search(s)
    if f:
        x["freq"], avant, x["net"] = s[f.start():].strip(), s[:f.start()], True
    else:
        s = re.sub(r"\s*\b(?:du |le |au )?(?:matin|soir|apres midi)$", "", s) if x["heure"] else s
        m, k = _JOUR.search(s), _JMOIS.search(s)
        if m:
            x["jour"], avant, x["net"] = JOURS.index(m["j"]), s[:m.start()], m["p"] in ("le", "les", "au", "aux")
        elif k:
            x["jmois"], avant = int(k[1]), s[:k.start()]
        else:
            avant = s
    if not (x["freq"] or x["heure"] or x["jour"] is not None or x["jmois"] or x["depart"]):
        return None
    if not d["exact"]:
        x["cite"] = _cite(avant)
    elif [w for w in _cite(avant).split() if w not in plat(d["cite"]).split()]:
        return None  # d'autres mots que la routine et son rythme : ce n'est pas ça qu'il demande
    x["net"] = x["net"] or toujours or d["routine"] or d["exact"] or corr
    x["reste"] = " ".join(y for y in (x["freq"] or (f"le {JOURS[x['jour']]}" if x["jour"] is not None else f"le {x['jmois']}" if x["jmois"] else ""), f"à {x['heure']}" if x["heure"] else "", f"à partir du {x['depart']}" if x["depart"] else "") if y)
    return x


# ---------------------------------------------------------------- de quelle routine il parle
_MOTS = set("tous tout toute toutes les le la l un une chaque jour jours semaine semaines mois an ans annee annees sur fois par de du d au a en et week end ends weekend matin matins soir soirs midi quinzaine quinzaines premier 1er pour".split()) | set(routines.NB)


def _maison(m):
    return bool(dr._MAISON_L.fullmatch(m))


def trouver(d, C, fil, n):
    """→ (la routine, []) ; (None, [celles qui iraient]) : il choisit ; (None, []) : aucune."""
    if d["exact"]:
        x = C.get(plat(d["cite"]))
        return x, []
    if d["cite"]:
        q = dr._mots(d["cite"])
        L = [x for x in C.values() if q and all(any(revient.proche(m, y) for y in dr._mots(x["titre"])) for m in q)]
        if not d["routine"] and not d["ouvert"] and all(_maison(m) for m in q):
            return None, []  # « mets le réveil à 7 h tous les jours » : un appareil, pas une routine
        E = [x for x in L if len(dr._mots(x["titre"])) == len(q)]
        return (E[0], []) if len(E) == 1 else (L[0], []) if len(L) == 1 else (None, sorted(L, key=lambda x: x["titre"]))
    if d["ouvert"]:
        return C.get(plat(d["ouvert"])), []
    return revient.viser(d, C, fil, n), []


# ---------------------------------------------------------------- la nouvelle série
def _regle(r):
    return dict(x.split("=", 1) for x in str(r).upper().removeprefix("RRULE:").split(";") if "=" in x)


def _ecrire(r):
    return ";".join(f"{k}={v}" for k, v in r.items())


def _a(q, h):
    return q.replace(hour=int(h[:2]), minute=int(h[3:]), second=0, microsecond=0)


def _tot(rg, q, lim, sauf=()):
    """La première fois que tomberait cette règle après « lim », sans changer son rythme : q en reste un passage."""
    d = lim.replace(hour=q.hour, minute=q.minute, second=0, microsecond=0)
    while d < q:
        if d > lim and d.date() not in sauf and routines.passages(rg, d, d) and any(p.date() == q.date() for p in routines.passages(rg, d, q)):
            return d
        d = (d + dt.timedelta(days=1)).replace(hour=q.hour, minute=q.minute)
    return q


class Doute(Exception):
    """Ce qui manque pour changer sans se tromper, en une question."""


def date_dite(t, n, duree=False):
    if duree:
        k, u = t.split()
        k = int(k) if k.isdigit() else routines.NB[k]
        return n + dt.timedelta(days=k * (7 if u.startswith("sem") else 30 if u == "mois" else 1))
    t = re.sub(r"^(?:le|la) (?=\d|semaine)", "", _net(t).strip())
    t = plat(t)
    if re.fullmatch(r"(?:fin |debut )?(?:" + "|".join(_PM) + r")", t):
        m = _PM.index(t.split()[-1]) + 1
        q = dt.datetime(n.year + (m < n.month), m, 28 if t.startswith("fin") else 1, 0, 0, tzinfo=n.tzinfo)
        return q
    j = dr.lire_jours("le " + t if re.match(r"\d", t) else t, n)
    return j[0] if j else dr.lire_report(t, n)


def _serie(d, s, P, ligne, faits, n):
    """Une série → (première fois, règle). s : {"regle", "fois"} ; P : ses passages pas faits ; ligne : la date affichée de son rappel ouvert, si elle est à venir."""
    r = _regle(s["regle"])
    borne = "COUNT" in r or "UNTIL" in r
    r.pop("COUNT", None), r.pop("UNTIL", None)
    base, k = _ecrire(r), int(r.get("INTERVAL", 1))
    lim = max([n] + [dt.datetime.combine(f, dt.time(23, 59), n.tzinfo) for f in faits if s["fois"][0].date() <= f <= s["fois"][-1].date()])  # déjà fait en avance : la suite vient après
    q0 = P[0]
    simple = not set(r) - {"FREQ", "INTERVAL", "BYDAY", "WKST"} and all(x in routines.JR for x in r.get("BYDAY", "").split(",") if x)
    arretee = simple and _tot(base, q0, lim) < q0 and q0 - n > dt.timedelta(days={"DAILY": 2, "WEEKLY": 8}.get(r["FREQ"], 32) * k)  # pas commencée, ou en pause : elle garde son départ
    fin = s["fois"][-1]
    h = d.get("heure") or f"{q0:%H:%M}"

    def rendre(rg, q, F=None):
        if borne:
            c = len([f for f in F if f >= q]) if F else len(routines.passages(rg, q, _a(fin, "23:59")))
            if not c:
                raise Doute("Cette routine s'arrête avant")
            rg += f";COUNT={c}"
        return q, rg
    if d["g"] == "pause":
        F = [f for f in s["fois"] if f.date() >= d["q"].date() and f in P]
        if not F:
            raise Doute("Elle ne revient pas dans l'année qui suit. Tu préfères l'arrêter ?")
        return rendre(base, F[0], s["fois"])
    if d["g"] == "reprise":
        return rendre(base, _tot(base, q0, lim, faits) if simple else q0, s["fois"])
    if d["g"] == "nom":
        return rendre(base, q0, s["fois"])
    if d["g"] == "jours":
        if not simple or k > 1 or r["FREQ"] not in ("DAILY", "WEEKLY"):
            raise Doute("Elle ne revient pas à jours fixes : dis-moi son nouveau rythme")
        J = set(range(7)) if r["FREQ"] == "DAILY" else {routines.JR.index(x) for x in r["BYDAY"].split(",")} if "BYDAY" in r else {q0.weekday()}
        J = J | set(d["J"]) if d["plus"] else J - set(d["J"])
        if not J:
            raise Doute("Il ne resterait aucun jour. Tu veux l'arrêter ?")
        rg = "FREQ=DAILY" if len(J) == 7 else "FREQ=WEEKLY;BYDAY=" + ",".join(routines.JR[j] for j in sorted(J))
        q = _a(q0, h)
        while q.weekday() not in J:
            q += dt.timedelta(days=1)
        return rendre(rg, q if arretee else _tot(rg, q, lim, faits))
    vu = ligne or q0  # la date affichée est la seule qui compte
    dep = None
    if d["depart"]:
        dep = date_dite(d["depart"], n)
        if not dep:
            raise Doute("Je n'ai pas compris à partir de quand")
        dep = _a(dep, h)
        if dep <= n:
            dep += dt.timedelta(days=1)
    if d["freq"]:
        if [w for w in routines.net(d["freq"]).split() if not (w in _MOTS or re.fullmatch(r"\d{1,2}", w) or w.rstrip("s") in JOURS)]:
            raise Doute("Je ne suis pas sûr du rythme, tu la veux tous les combien ?")
        q = dep or _a(vu, h)
        while q <= n:
            q += dt.timedelta(days=1)
        x = routines.regle(d["freq"], q)
        if not x:
            raise Doute("Je ne suis pas sûr du rythme, tu la veux tous les combien ?")
        rg, _, q = x
        fixe = re.search(r"\ble (?:\d{1,2}|1er|premier) (?:de chaque|du) mois\b", d["freq"])
        if not dep and not arretee and (fixe or "INTERVAL" not in rg and rg.startswith(("FREQ=DAILY", "FREQ=WEEKLY"))):  # plus souvent : dès que possible, pas seulement après la prochaine prévue
            q = _tot(rg, q, lim, faits)
        return rendre(rg, q)
    if d["jour"] is not None:
        if r["FREQ"] == "DAILY" or not simple or "," in r.get("BYDAY", "") or r["FREQ"] != "WEEKLY":
            raise Doute("Elle ne revient pas un seul jour par semaine : dis-moi son nouveau rythme, comme « tous les " + JOURS[d["jour"]] + "s »")
        r.pop("BYDAY", None)
        q = dep or _a(vu, h)
        if dep:
            q += dt.timedelta(days=(d["jour"] - q.weekday()) % 7)
        else:  # le jour voisin de la date affichée, avant ou après
            q += dt.timedelta(days=(d["jour"] - q.weekday() + 3) % 7 - 3)
            while q <= n:
                q += dt.timedelta(days=7)
        return rendre(_ecrire(r), q)
    if d["jmois"]:
        if r["FREQ"] != "MONTHLY" or "BYDAY" in r or not 1 <= d["jmois"] <= 28:
            raise Doute("Elle ne revient pas tous les mois : dis-moi son nouveau rythme")
        r.pop("BYMONTHDAY", None)
        q = _a(vu, h).replace(day=d["jmois"])
        while q <= n:
            q = (q.replace(day=1) + dt.timedelta(days=32)).replace(day=d["jmois"])
        return rendre(_ecrire(r), q)
    if dep and not d["heure"] and not simple or dep and r["FREQ"] not in ("WEEKLY", "DAILY"):
        raise Doute("Dis-moi aussi son rythme")
    if dep:
        if "BYDAY" in r:
            while routines.JR[dep.weekday()] not in r["BYDAY"].split(","):
                dep += dt.timedelta(days=1)
        return rendre(base, dep)
    F = [_a(f, h) for f in P]
    q = next((f for f in F if f > n), None)
    if not q:
        raise Doute("Je ne vois pas sa prochaine fois")
    return rendre(base, q, [_a(f, h) for f in s["fois"]])


def _dates(rg, q, F=()):
    try:
        L = routines.passages(";".join(x for x in rg.split(";") if not x.startswith("COUNT")), q, q + dt.timedelta(days=800))[:3]
        c = re.search(r"COUNT=(\d+)", rg)
        L = L[:int(c[1])] if c else L
    except (ValueError, KeyError):
        L = [f for f in F if f >= q][:3]
    return L or [q]


def dire_dates(L, n):
    an = lambda q: f" {q.year}" if q.year > n.year + 1 or (q - n).days > 300 else ""
    return ", ".join(f"{JOURS[q.weekday()]} {'1er' if q.day == 1 else q.day}" + (f" {routines.MOIS[q.month - 1]}{an(q)}" if i == len(L) - 1 or q.month != L[i + 1].month else "") for i, q in enumerate(L))


def choix(nom, phrase, mot="Choisir"):
    return {"nom": nom, "phrase": phrase, "mot": mot}


def _question(ess, sous, L, suite=""):
    """suite : le début de la phrase que sa réponse, écrite ou dictée en peu de mots, viendra finir."""
    return dr._rep(ess, sous, **({"maison": {"genre": "preciser", "choix": L}} if L else {}), **({"_suite": suite} if suite else {}))


def reponse(texte, att):
    """Sa réponse à la question d'avant, rendue en phrase entière. [] : il parle d'autre chose."""
    b = re.sub(r"^ESSAI[\s:,–-]*|^\(?À propos d(?:u rappel|e) « .{2,170}? »\)? ?:? ?|^À propos de tes questions : ", "", str(texte or "")).strip(" .!")
    t = plat(b)
    for c in att.get("choix") or []:
        if t == plat(c["nom"]) or len(att["choix"]) == 1 and re.fullmatch(r"(?:oui|ok|vas y|d accord)(?: (?:vas y|stp|merci|pour de bon))*", t):
            return [c["phrase"]]
    if not att.get("suite") or not t or len(t.split()) > 9 or oral.question(b):
        return []
    b = re.sub(r"(?i)^(?:(?:oui|ok|alors|plutôt|non|bon),? )+", "", b)
    return [att["suite"] + x + b for x in (("", "jusqu'au ", "pendant ") if att["suite"].startswith("Mets en pause") else ("",))]


def phrase(d, t, plus=""):
    """La même demande, avec le vrai nom de la routine : une seule façon de la dire ensuite."""
    g = d["g"]
    if g == "nom":
        return f"Renomme la routine « {t} » : {d['nom']}"
    if g == "pause":
        return f"Mets en pause la routine « {t} »" + ((" pendant " if d["duree"] else " jusqu'au ") + d["fin"] if d["fin"] else "")
    if g == "reprise":
        return f"Reprends la routine « {t} »"
    if g == "arret":
        return f"Arrête{' pour de bon' if plus == 'bon' or d['bon'] else ''} la routine « {t} »"
    if g == "jours":
        return ("Ajoute " if d["plus"] else "Enlève ") + " et ".join("le " + JOURS[j] for j in d["J"]) + f" à la routine « {t} »"
    return f"Change la routine « {t} »{plus or (' de ' + d['de'] if d['de'] else '')} : {d['reste']}"


def repondre(d, C, lignes, fil, n):
    """La réponse : ce que l'écran doit écrire (« rappels », type « routine »), une question avec ses choix, ou None (Claude reprend).
    C : revient.lire, un an ; lignes : ses rappels ouverts (demandes_rappels.lignes_ouvertes)."""
    x, L = trouver(d, C, fil, n)
    if not x:
        if L and len(L) <= 5:
            return _question("Laquelle ?", "Plusieurs routines s'appellent comme ça, rien n'a changé", [choix(dr._nom(y), phrase(d, y["titre"])) for y in L])
        return dr._rep(f"Je ne trouve pas la routine « {d['cite']} »", "Rien n'a changé") if d["exact"] else None
    t, nom = x["titre"], dr._nom(x)
    P = revient.prochaines(x, n, 9999)
    if not P:
        return None
    if d["g"] == "rythme" and not d["net"]:  # « passe l'arrosage à 18 h » : la suite, ou seulement la prochaine fois ?
        fois = f"Décale le rappel {dr.plat(t)} à " + ((JOURS[d["jour"]] + " ") if d["jour"] is not None else "") + (d["heure"].replace(":", " h ") if d["heure"] else "")
        ok = d["jour"] is not None or d["heure"] and not d["jmois"] and not d["depart"]
        return _question(f"{nom} : toutes les fois, ou la prochaine seulement ?", "Rien n'a changé pour l'instant", [choix("Toutes les fois", phrase(d, t))] + ([choix("La prochaine seulement", fois.strip())] if ok else []))
    S = [s for s in x["R"] if any(f in s["fois"] for f in P)]
    if d.get("de"):
        S = [s for s in S if f"{s['fois'][0]:%H:%M}" == d["de"]]
        if not S:
            return dr._rep(f"{nom} ne revient pas à {d['de']}", f"C'est enregistré {revient.frequence(x)}")
    avant = " et ".join(dict.fromkeys(f"{revient.dire(s['regle'], s['fois'][0]) or 'à des dates particulières'} à {s['fois'][0]:%H:%M}" for s in S))
    if d["g"] == "rythme" and len(S) > 1:
        return _question(f"{nom} revient à plusieurs heures, je change laquelle ?", "Rien n'a changé", [choix(f"Celle de {s['fois'][0]:%H:%M}", phrase(d, t, f" de {s['fois'][0]:%H:%M}")) for s in S[:4]])
    if d["g"] == "arret" and not d["bon"]:
        return _question(f"J'arrête « {nom} » pour de bon ?", f"Elle revient {avant}. Tu peux aussi la mettre en pause jusqu'à une date", [choix("Oui, pour de bon", phrase(d, t, "bon"), "Arrêter")])
    if d["g"] == "pause":
        if not d["fin"]:
            m = n + dt.timedelta(days=30)
            return _question(f"{nom} en pause jusqu'à quand ?", "Dis-moi une date, rien n'a changé pour l'instant", suite=f"Mets en pause la routine « {t} » ", L=[choix(a, phrase(dict(d, fin=b, duree=True), t)) for a, b in (("Deux semaines", "2 semaines"), ("Un mois", "1 mois"), ("Trois mois", "3 mois"))])
        d = dict(d, q=date_dite(d["fin"], n, d["duree"]))
        if not d["q"] or d["q"] <= n or d["q"] > n + dt.timedelta(days=330):
            return _question(f"{nom} en pause jusqu'à quand ?", "Je n'ai pas compris la date, rien n'a changé", [], f"Mets en pause la routine « {t} » ")
    if d["g"] == "nom":
        if _GARDES.search(plat(t)):
            return dr._rep(f"Je garde le nom « {nom} »", "La maison reconnaît cette routine à son nom pour la suivre. Je peux changer son rythme, son jour ou son heure")
        if plat(d["nom"]) in C and C[plat(d["nom"])] is not x:
            return dr._rep(f"Une routine s'appelle déjà « {d['nom']} »", "Rien n'a changé")
    neuf = d["nom"] if d["g"] == "nom" else t
    ln = sorted((l for l in lignes if l["titre"] == t and l["routine"]), key=lambda l: l["quand"])
    avenir = next((l for l in ln if l["quand"] > n), None)
    faits = {dt.date.fromisoformat(k[:10]) for k in x["faits"]}
    ch = []
    try:
        for s in S:
            p = [f for f in P if f in s["fois"]]
            if d["g"] == "arret":
                ch.append({"uid": s["uid"], "de": p[0], "rg": s["regle"]})
                continue
            q, rg = _serie(d, s, p, avenir["quand"] if avenir and len(S) == 1 else None, faits, n)
            ch.append({"uid": s["uid"], "de": p[0], "rg": s["regle"], "vers": q, "rg2": rg})
    except Doute as ex:
        return _question(str(ex), f"{nom} : {avant}. Rien n'a changé", [], f"Change la routine « {t} » : " if d["g"] in ("rythme", "jours") else "")
    if d["g"] != "arret" and neuf == t and all(c["vers"] == c["de"] and _regle(c["rg2"]) == _regle(c["rg"]) or not set(c["rg2"].split(";")) ^ set(c["rg"].split(";")) and c["vers"] == c["de"] for c in ch):
        return dr._rep(f"{nom} n'est pas en pause" if d["g"] == "reprise" else f"C'est déjà le cas : {nom}, {avant}", "Prochaines fois : " + dire_dates(P[:3], n))
    R = {"type": "routine", "g": d["g"], "titre": t, "nom": dr._nom({"titre": neuf}), "neuf": neuf, "av": avant,
         "ch": [{k: v.strftime("%Y-%m-%dT%H:%M") if isinstance(v, dt.datetime) else v for k, v in c.items()} for c in ch]}
    if d["g"] == "arret":
        R["ap"], R["fois"] = "arrêtée", ""
        R["lignes"] = [{"uid": l["uid"], "due": ""} for l in ln]
        return dr._rep(f"{nom} : j'arrête la routine", f"Elle revenait {avant}", rappels=R)
    q1 = min(c["vers"] for c in ch)
    R["ap"] = " et ".join(dict.fromkeys(f"{revient.dire(re.sub(r';COUNT=.*', '', c['rg2']), c['vers']) or 'aux mêmes dates'} à {c['vers']:%H:%M}" for c in ch))
    F = sorted(y for c, s in zip(ch, S) for y in _dates(c["rg2"], c["vers"], s["fois"]))[:3]
    R["fois"] = dire_dates(F, n)
    R["lignes"] = []
    for l in ln:
        if l["quand"] <= n:  # en retard : elle reste à faire ; seul le nom suit
            if neuf != t:
                R["lignes"].append({"uid": l["uid"], "due": l["quand"].strftime("%Y-%m-%dT%H:%M")})
            continue
        if d["g"] == "nom":
            z = l["quand"]
        elif d["g"] == "rythme" and not (d["freq"] or d["jour"] is not None or d["jmois"] or d["depart"]):  # l'heure seule : la date affichée ne bouge pas
            z = _a(l["quand"], d["heure"])
            z = z if z > n else q1
        else:
            z = q1
            if any("[" in s.get("desc", "") for s in S) and not d["g"] == "pause":  # elle saute des jours (vacances, bureau) : pas avant la semaine de la date affichée
                lu = (l["quand"] - dt.timedelta(days=l["quand"].weekday())).date()
                z = next((f for f in routines.passages(ch[0]["rg2"], ch[0]["vers"], l["quand"] + dt.timedelta(days=60)) if f.date() >= lu), q1)
        R["lignes"].append({"uid": l["uid"], "due": z.strftime("%Y-%m-%dT%H:%M")})
    ess = {"nom": f"{nom} s'appelle maintenant « {R['nom']} »", "pause": f"{nom} : en pause jusqu'au {dire_dates([q1], n)}", "reprise": f"{nom} reprend {dire_dates([q1], n)}"}.get(d["g"], f"{nom} : {R['ap']}")
    sous = f"Son rythme ne change pas, {avant}" if d["g"] in ("nom", "pause", "reprise") else f"Avant : {avant}. " + ("Prochaines fois : " if len(F) > 1 else "Prochaine fois : ") + R["fois"]
    return dr._rep(ess, sous, rappels=R)


def annuler(texte, fil, n):
    """« annule », juste après un changement : la série d'avant revient. None si la dernière chose dite n'en est pas un."""
    t = plat(re.sub(r"^ESSAI[\s:,–-]*|^\(?À propos d(?:u rappel|e) « .{2,170}? »\)? ?:? ?", "", str(texte or "")))
    x = fil[-1] if fil else None
    R = (x or {}).get("rappels") or {}
    if not ANNULE.match(t) or R.get("type") != "routine" or R.get("g") == "annule" or not str(x.get("fait") or "").startswith("Routine"):
        return None
    try:
        if (n - dt.datetime.fromisoformat(x["le"])).total_seconds() > 1800:
            return None
    except (TypeError, ValueError):
        return None
    return dr._rep(f"{R['titre']} : je remets comme avant", R["av"][:1].upper() + R["av"][1:], rappels={"type": "routine", "g": "annule", "de": x["id"], "titre": R["titre"], "nom": dr._nom({"titre": R["titre"]}), "ap": R["av"]})


def deja_la(x, regle, dit, mots, q, texte, n):
    """Une routine demandée porte le nom d'une autre, à un autre rythme : jamais une deuxième série à côté sans le dire."""
    f = revient.frequence(x)
    if not f:
        return None
    return _question(f"« {dr._nom(x)} » existe déjà : {f}", "Je n'ai rien ajouté pour l'instant", [
        choix("La passer à " + dit, f"Change la routine « {x['titre']} » : {mots} à {q:%H:%M}", "Changer"), choix("En ajouter une deuxième", "Ajoute une deuxième routine : " + re.sub(r"\s+", " ", texte)[:200], "Ajouter")])
