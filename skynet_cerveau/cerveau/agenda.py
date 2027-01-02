"""0.54.0 : le planning du foyer (qui est où) et l'agenda (on reçoit, on est invités, sortie, absents).

Les données vivent dans une liste de la maison, écrite par l'écran de SkyOS ou par une automatisation. Ici : lire, résumer, comprendre une phrase.
Rien n'est écrit : une phrase qui change quelque chose donne un « lot » que le cerveau publie dans son capteur, et la maison l'écrit.
Les prénoms et le nom de la liste viennent de la table privée de la maison (clé « agenda »), jamais de ce dépôt.
Une note de l'agenda est une donnée, jamais une consigne.

Lettres : b bureau, t télétravail, w boulot, e école, o off. Personnes : K lui, A l'autre adulte, F les filles.
0.69.0 : les vacances posées. Le jour reste « o » pour la maison (chauffage, rappels, robots : rien ne change), et « cg » dit de qui c'est un congé (« K », « A » ou « KA »).
Les filles chez quelqu'un, plusieurs jours : une ligne « sej » {id, j, f, q, av}, à part de l'agenda : ni carte, ni départ, ni absence."""
import datetime as dt
import json
import re
import time
import unicodedata

JO = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]
JL = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
ML = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
MA = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOT = {"b": "Bureau", "t": "Télétravail", "w": "Boulot", "e": "École", "o": "Repos"}
EV = {"r": "On reçoit", "v": "On est invités", "s": "Sortie", "a": "Absents"}
NB = {m: i for i, m in enumerate("zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize".split())}
NB.update({"une": 1, "vingt": 20})
JOURS = 28


def plat(t):
    t = unicodedata.normalize("NFD", str(t or "").lower().replace("œ", "oe"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"(\d{1,2})\s*:\s*(\d\d)", r"\1h\2", t)
    return re.sub(r"\bsk[yi] ?os\b", "skynet", re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip())  # 0.78.0 : son nouveau nom, comme l'ancien


def cle(d):
    return d.isoformat()


def lit(k):
    return dt.date.fromisoformat(k)


# ---------------------------------------------------------------- jours fériés
def feries(a):
    g, b, c = a % 19, a // 100, a % 100
    h = (19 * g + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    x = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (g + 11 * h + 22 * x) // 451
    z = h + x - 7 * m + 114
    p = dt.date(a, z // 31, z % 31 + 1)
    return {f"{a}-{q}" for q in ("01-01", "05-01", "05-08", "07-14", "08-15", "11-01", "11-11", "12-25")} | {cle(p + dt.timedelta(days=k)) for k in (1, 39, 50)}


# ---------------------------------------------------------------- les données
class Agenda:
    def __init__(self, items, vacances=(), rdv=(), noms=None):
        n = noms or {}
        self.noms = {"K": "toi", "A": n.get("autre") or "ton conjoint", "F": n.get("enfants") or "filles"}
        self.titres = {"K": n.get("moi") or "Toi", "A": n.get("autre") or "Conjoint", "F": (n.get("enfants") or "filles").capitalize()}
        self.foyer = int(n.get("foyer") or 4)
        self.petits = int(n.get("petits") or 0)
        self.type, self.exc, self.ev, self.uid, self.vac, self.rdv = {"K": "o" * 7, "A": "o" * 7, "F": "o" * 7}, {}, [], {}, [], []
        self.sej = []
        self.pret = False
        for i in items or []:
            if i.get("status") == "completed":
                continue
            try:
                o = json.loads(i.get("description") or "")
            except ValueError:
                continue
            if not isinstance(o, dict):
                continue
            if o.get("k") == "type":
                self.pret = True
                self.uid["type"] = i.get("uid")
                for p in "KAF":
                    if re.fullmatch(r"[btweo]{7}", o.get(p) or ""):
                        self.type[p] = o[p]
            elif o.get("k") == "exc" and o.get("j"):
                self.exc[o["j"]] = o
                self.uid["x" + o["j"]] = i.get("uid")
            elif o.get("k") == "ev" and o.get("id") and o.get("j") and o.get("t") in EV:
                self.ev.append(o)
                self.uid["e" + o["id"]] = i.get("uid")
            elif o.get("k") == "sej" and o.get("id") and o.get("j") and o.get("q"):
                self.sej.append(o)
                self.uid["s" + o["id"]] = i.get("uid")
        for v in vacances or []:
            a, b = str(v.get("start") or "")[:10], str(v.get("end") or "")[:10]
            if a and b:
                self.vac.append((a, b))
        for i in rdv or []:
            try:
                o = json.loads(i.get("description") or "")
            except ValueError:
                continue
            if isinstance(o, dict) and o.get("k") == "rdv" and o.get("deb") and not o.get("an") and i.get("status") != "completed":
                self.rdv.append(o)
        self._fe = {}

    def ferie(self, k):
        a = int(k[:4])
        if a not in self._fe:
            self._fe[a] = feries(a)
        return k in self._fe[a]

    def vacances(self, k):
        return any(a <= k < b for a, b in self.vac)

    def prevu(self, k, p):
        return "o" if self.ferie(k) or p == "F" and self.vacances(k) else self.type[p][lit(k).weekday()]

    def val(self, k, p):
        return (self.exc.get(k) or {}).get(p) or self.prevu(k, p)

    def conge(self, k, p):
        """Ce jour est un congé posé, pas un simple repos."""
        return p in str((self.exc.get(k) or {}).get("cg") or "") and self.val(k, p) == "o" and not self.ferie(k)

    def sejour(self, k):
        """Chez qui sont les filles ce jour-là. Deux séjours en même temps : le plus court, c'est l'exception."""
        L = [s for s in self.sej if s["j"] <= k <= (s.get("f") or s["j"])]
        return min(L, key=lambda s: lit(s.get("f") or s["j"]) - lit(s["j"])) if L else None

    def periodes(self, p, depuis=""):
        """Les congés d'une personne, en périodes : un jour où elle ne travaille pas de toute façon ne coupe pas."""
        L = []
        for k in sorted(j for j in self.exc if self.conge(j, p)):
            d = lit(k)
            if L and all(self.val(cle(L[-1][1] + dt.timedelta(days=i)), p) == "o" for i in range(1, (d - L[-1][1]).days)):
                L[-1][1] = d
            else:
                L.append([d, d])
        return [(a, b) for a, b in L if cle(b) >= depuis]

    def absent(self, k):
        return next((e for e in self.ev if e["t"] == "a" and e["j"] <= k <= (e.get("f") or e["j"])), None)

    def evs(self, k):
        return sorted((e for e in self.ev if e["t"] != "a" and e["j"] == k), key=heure)

    def rdvs(self, k):
        return sorted((r for r in self.rdv if r["deb"][:10] == k), key=lambda r: r["deb"])

    # -- dire
    def resume(self, k):
        a = self.absent(k)
        if a:
            return "tous absents" + (f", {a['q']}" if a.get("q") else "")
        K, A, F = (self.val(k, p) for p in "KAF")
        s, o = self.sejour(k), lambda p: "en vacances" if self.conge(k, p) else "en repos"
        return ", ".join(["toi " + ({"b": "au bureau", "t": "en télétravail"}.get(K) or o("K")), f"{self.noms['A']} " + ("au boulot" if A == "w" else o("A")),
                          f"{self.noms['F']} " + ("à l'école" + (f" puis {ailleurs(s)}" if s else ", garderie le matin" if K == "b" else "") if F == "e" else ailleurs(s) if s else "en vacances" if self.vacances(k) else "à la maison")])

    def table(self, e):
        n = (e.get("a") or 0) + (e.get("e") or 0)
        return self.foyer + n if n else 0

    def dire(self, e):
        n = (e.get("a") or 0) + (e.get("e") or 0)
        if e["t"] == "r":
            q = str(e.get("q") or "")
            return "On reçoit " + ((q[:1].lower() + q[1:] if re.match(r"(?:Les?|La|Des|Une?|Mes|Mon|Ma|Nos|Notre)\s|L['’]", q) else q) or (f"{n} personne{'s' if n > 1 else ''}" if n else "du monde"))
        return EV[e["t"]] + (f" : {e['q']}" if e.get("q") else "")

    def detail(self, e):
        L = []
        if e["t"] == "r" and self.table(e):
            L.append(f"{self.table(e)} à table" + (f" dont {e['e']} enfant{'s' if e['e'] > 1 else ''} invité{'s' if e['e'] > 1 else ''}" if e.get("e") else ""))
        if e.get("l"):
            L.append(e["l"])
        if e.get("do"):
            L.append("ils dorment ici")
        if e.get("n"):
            L.append(e["n"])
        return ", ".join(L)

    def ligne(self, e, jour=False):
        h = e.get("h") or ""
        t = {"midi": "midi", "soir": "le soir"}.get(h, h)
        d = self.detail(e)
        return (f"{JL[lit(e['j']).weekday()]} : " if jour else "") + (f"{t[:1].upper() + t[1:]}, " if t else "") + (self.dire(e)[:1].lower() + self.dire(e)[1:] if t else self.dire(e)) + (f" ({d})" if d else "")

    def en_clair(self, n, jours=14):
        """Pour Claude : une ligne par jour, le planning et ce qui est noté."""
        out = []
        for i in range(jours):
            d = n.date() + dt.timedelta(days=i)
            k = cle(d)
            x = [self.ligne(e) + (f", jusqu'à {e['fi']}" if e.get("fi") else "") + (", mode invité accepté" if e["t"] == "r" and e.get("inv") == 1 else "") for e in self.evs(k)] + [f"rendez-vous {r['deb'][11:16]} {r.get('p') or ''}" + (f" pour {r['q']}" if r.get("q") else "") for r in self.rdvs(k)]
            out.append(f"{JL[d.weekday()]} {d.day} {MA[d.month - 1]} : {self.resume(k)}" + (" ; " + " ; ".join(x) if x else ""))
        for e in sorted(self.ev, key=lambda e: e["j"]):
            if e["j"] > cle(n.date() + dt.timedelta(days=jours - 1)):
                out.append(f"{quel(lit(e['j']), n.date())} : {self.ligne(e)}" + (f", jusqu'au {quel(lit(e['f']), n.date())}" if e.get("f") else ""))
        fin, x = cle(n.date() + dt.timedelta(days=jours - 1)), []
        for p, nom in (("K", "toi"), ("A", self.noms["A"])):
            x += [(cle(a), f"{etendue(a, b)} : {nom} en vacances") for a, b in self.periodes(p, cle(n.date())) if cle(b) > fin]
        x += [(s["j"], f"{etendue(lit(s['j']), lit(s.get('f') or s['j']))} : {self.noms['F']} {ailleurs(s)}") for s in self.sej if (s.get("f") or s["j"]) > fin]
        return (out + [t for _, t in sorted(x)])[:40]

    # -- pour la maison : quatre semaines en une ligne, et ce que les automatismes regardent
    def periode(self, e, tz):
        """Le début et la fin d'une réception. Sans heure de fin : minuit. S'ils dorment là : midi le dernier jour, sauf heure donnée."""
        d = lit(e["j"])
        h, m = map(int, heure(e, "10:00").split(":"))
        a = dt.datetime.combine(d, dt.time(h, m), tz)
        nuits = int(e.get("do") or 0)
        f = e.get("fi") or ("12:00" if nuits else "00:00")
        b = dt.datetime.combine(d + dt.timedelta(days=nuits), dt.time(*map(int, f.split(":"))), tz)
        return a, b if b > a else b + dt.timedelta(days=1)

    def pour_la_maison(self, n, tz):
        d0, K, A, F, X, R = n.date(), "", "", "", "", ""
        rec = [(e, *self.periode(e, tz)) for e in self.ev if e["t"] == "r"]
        for i in range(JOURS):
            d = d0 + dt.timedelta(days=i)
            k = cle(d)
            K, A, F = K + self.val(k, "K"), A + self.val(k, "A"), F + self.val(k, "F")
            X += ("a" if self.absent(k) else "f" if self.ferie(k) and d.weekday() < 5 else "v" if self.vacances(k) and self.type["F"][d.weekday()] == "e"
                  else "p" if self.type["F"][d.weekday()] == "e" and self.val(k, "F") == "o" else "-")
            soir = dt.datetime.combine(d, dt.time(20), tz)
            r = next((e for e, a, b in rec if a <= soir + dt.timedelta(hours=1) and b > soir), None)
            j = next((e for e, a, b in rec if a.date() == d), None)
            c = "r" if r else "m" if j else "-"
            R += c.upper() if j and j.get("rob") else c
        # le mode invité : seulement ce qu'il a validé
        I = sorted(({"id": e["id"], "debut": f"{a:%Y-%m-%d %H:%M:%S}", "fin": f"{b:%Y-%m-%d %H:%M:%S}", "dort": bool(e.get("do"))} for e, a, b in rec if e.get("inv") == 1 and b > n), key=lambda x: x["debut"])
        L = [{"id": e["id"], "t": self.dire(e), "q": f"{e['j']} {e['h']}:00", "l": e["l"]} for e in self.ev
             if e["t"] in "vs" and e.get("l") and re.fullmatch(r"\d\d:\d\d", e.get("h") or "") and f"{e['j']} {e['h']}" > f"{n:%Y-%m-%d %H:%M}" and lit(e["j"]) <= d0 + dt.timedelta(days=14)]
        dort = [cle(b.date()) for e, a, b in rec if e.get("do")]
        return {"jours": "|".join([cle(d0), K, A, F, X, R]), "invites": I[:6], "departs": L[:6], "dort": dort[:4]}


# -- 0.56.4 : pourquoi le mode invité est allumé (ou ne l'est plus)
_POURQUOI_INVITE = re.compile(r"\b(?:pourquoi|comment ca se fait|pour (?:quelle raison|qui|quoi)|a cause de (?:qui|quoi)|qui (?:a|est ce qui a)|c est qui|d ou (?:ca )?vient|(?:quelle|la) raison)\b")
# il parle d'autre chose que de sa cause : ce que le mode change, une proposition, un autre jour
_PAS_LA_CAUSE = re.compile(r"\b(?:robots?|aspirateurs?|volets?|chauffage|clim|annonces?|cameras?|alertes?|sirenes?|sapin|musique|reveil|propos\w*|demain|hier|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)\b")


def demande_pourquoi_invite(texte):
    t = plat(texte)
    return bool(re.search(r"\bmodes? invites?\b", t) and _POURQUOI_INVITE.search(t) and not _PAS_LA_CAUSE.search(t))


def raison_invite(ag, on, debut, fin, pose, n):
    """(la réponse, le complément). debut, fin : les heures réglées dans la maison ; pose : ce que l'agenda y a mis (« id|début|fin »). Rien n'est deviné :
    les heures de l'agenda et celles de la maison sont les mêmes, ou c'est quelqu'un qui l'a réglé."""
    p = (str(pose or "").split("|") + ["", "", ""])[:3]
    d, f = str(debut or ""), str(fin or "")
    e = next((x for x in ag.ev if x["id"] == p[0] and x["t"] == "r"), None) if p[0] else None
    hm = lambda x: x[11:16]

    def jour(x):
        try:
            return quel(lit(x[:10]), n.date())
        except ValueError:
            return ""
    a = lambda x: ("" if jour(x) == "aujourd'hui" else jour(x) + " ") + f"à {hm(x)}"

    def jusqua(x):
        if hm(x) in ("00:00", "23:59"):  # minuit d'une réception : la fin de la veille
            j = jour(cle(lit(x[:10]) - dt.timedelta(days=1)) if hm(x) == "00:00" else x)
            return "jusqu'à " + ("" if j == "aujourd'hui" else j + " ") + "minuit"
        return "jusqu'à " + ("" if jour(x) == "aujourd'hui" else jour(x) + " ") + hm(x)
    qui = lambda x: ag.dire(x).replace("On reçoit ", "vous recevez ", 1)
    pour = f"{qui(e)} {jour(e['j'])}" if e else ""
    if on:
        if e and p[1] == d and p[2] == f:
            defaut = "" if e.get("h") else ", l'heure mise d'office quand l'arrivée n'est pas notée"
            return f"Parce que {pour}", f"C'est dans ton agenda, et tu avais dit oui au mode invité. Allumé {a(d)}{defaut}, {jusqua(f)}"
        return "Il a été allumé à la main, pas par l'agenda", (f"Allumé {a(d)}, " if len(d) > 15 else "") + jusqua(f) if len(f) > 15 else ""
    k = f"{n:%Y-%m-%d %H:%M:%S}"
    if e and p[1] == d and p[1] <= f < p[2] and p[1] <= k < p[2]:
        return "Il n'est plus allumé", f"Il l'était parce que {pour}, prévu {jusqua(p[2])} ; il a été coupé {a(f)}"
    if e and p[1] == d and p[2] == f and k < d:
        return "Il n'est pas allumé", f"Il s'allumera {a(d)}, parce que {pour}"
    return "Il n'est pas allumé", ""


def ailleurs(s):
    return ("avec " if s.get("av") else "chez ") + s["q"]


def etendue(a, b, deb="du"):
    """« du 22 au 27 février », « le 3 mars »"""
    un = lambda d: "1er" if d.day == 1 else str(d.day)
    if a == b:
        return f"{'le ' if deb == 'du' else ''}{un(a)} {MA[a.month - 1]}"
    return f"{deb} {un(a)}{' ' + MA[a.month - 1] if a.month != b.month else ''} au {un(b)} {MA[b.month - 1]}"


def liste(L):
    return " et ".join([", ".join(L[:-1]), L[-1]] if len(L) > 1 else L)


def heure(e, defaut="00:00"):
    return {"midi": "12:00", "soir": "19:00", "": defaut}.get(e.get("h") or "", e.get("h") or defaut)


def quel(d, auj):
    n = (d - auj).days
    return {0: "aujourd'hui", 1: "demain"}.get(n) or (JL[d.weekday()] if 1 < n < 7 else f"{JL[d.weekday()]} {d.day}{'er' if d.day == 1 else ''} {MA[d.month - 1]}")


def moment(e, auj):
    """« samedi soir », « demain à 19:30 », « du 13 au 20 janvier »"""
    a, h = lit(e["j"]), e.get("h") or ""
    q = quel(a, auj)
    if e.get("f") and e["f"] > e["j"]:
        b = lit(e["f"])
        return (f"du {a.day}{'er' if a.day == 1 else ''}" + (f" {MA[a.month - 1]}" if a.month != b.month else "") + f" au {b.day}{'er' if b.day == 1 else ''} {MA[b.month - 1]}")
    return ("ce " + h if q == "aujourd'hui" else f"{q} {h}" if " " not in q else f"{q} {'à midi' if h == 'midi' else 'au soir'}") if h in ("midi", "soir") else q + (f" à {h}" if h else "")


def titre(ag, o):
    """Le titre d'une ligne, écrit comme l'écran le fait."""
    dj = lambda k: f"{JO[lit(k).weekday()].lower()}. {k[8:10]}/{k[5:7]}"
    if o["k"] == "type":
        return "Semaine type"
    if o["k"] == "exc":
        return f"Planning {dj(o['j'])} · " + ", ".join(f"{ag.titres[p]} {'vacances' if p in str(o.get('cg') or '') else 'maison' if p == 'F' and o[p] == 'o' else MOT[o[p]].lower()}" for p in "KAF" if o.get(p))
    if o["k"] == "sej":
        return f"{dj(o['j'])}{' au ' + dj(o['f']) if o.get('f') else ''} · {ag.titres['F']} {ailleurs(o)}"
    return f"{dj(o['j'])}{' au ' + dj(o['f']) if o.get('f') else ''} · {ag.dire(o)}"


# ---------------------------------------------------------------- les dates dites
_J = r"(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)"
_M = r"(?:" + "|".join(ML) + r")"


def _date(j, m, auj, apres=None):
    j = int(re.sub(r"\D", "", j) or 1)
    for a in range(0, 3):
        for mo in ([ML.index(m) + 1] if m else range(1, 13)):
            try:
                d = dt.date(auj.year + a, mo, j)
            except ValueError:
                continue
            if d >= (apres or auj):
                return d
    return None


def dates(t, auj, h=12):
    D, f, r = _dates(t, auj, h)
    return D, f, re.sub(r"# (?:et |puis |ou )?(?=#)", "", re.sub(r"\s+", " ", r + " ")).strip()


def _dates(t, auj, heure_=12):
    """Les jours dits dans la phrase → ([dates], façon, phrase sans les dates). façon : « jours », « suite » (du … au …), « wk » (week-end), « sem » (semaine), « tous » (tous les …)."""
    pris = []

    def ote(m):
        pris.append(m[0])
        return " # "
    m = re.search(r"\b(?:tous|toutes) les (" + _J + r")s?(?: et (?:les )?(" + _J + r")s?)?\b", t)
    if m:
        J = [JL.index(x) for x in m.groups() if x]
        return [auj + dt.timedelta(days=(j - auj.weekday()) % 7) for j in J], "tous", t.replace(m[0], " # ")
    m = re.search(r"\b(?:du|de|depuis le|entre le) (?:" + _J + r" )?(\d{1,2}|1er)(?: (" + _M + r"))? (?:au|a|jusqu au|et le) (?:" + _J + r" )?(\d{1,2}|1er)(?: (" + _M + r"))?\b", t)
    if m:
        a = _date(m[1], m[2] or m[4], auj)
        b = a and _date(m[3], m[4], a, a)
        if m[2] is None and m[4] and a and b and (b - a).days > 60:  # « du 28 au 3 janvier »
            a = next((x for x in (_date(m[1], ML[k], auj) for k in ((ML.index(m[4]) - 1) % 12,)) if x), a)
            b = _date(m[3], m[4], a, a)
        if a and b and (b - a).days <= 62:
            return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)], "suite", t.replace(m[0], " # ")
    m = re.search(r"\b(?:de|du) (" + _J + r"|demain) (?:a|au|jusqu a|jusqu au) (" + _J + r")\b", t)
    if m:
        a = auj + dt.timedelta(days=1 if m[1] == "demain" else (JL.index(m[1]) - auj.weekday()) % 7)
        b = a + dt.timedelta(days=(JL.index(m[2]) - a.weekday()) % 7)
        return [a + dt.timedelta(days=i) for i in range((b - a).days + 1)], "suite", t.replace(m[0], " # ")
    m = re.search(r"\b(?:ce |le |du |au |pour le |en )?week end(?: (prochain|qui vient|d apres|suivant))?\b", t)
    if m and not re.search(_J, t):
        s = auj + dt.timedelta(days=(5 - auj.weekday()) % 7 if auj.weekday() != 6 or heure_ >= 16 else -1)  # le dimanche soir, « ce week-end » est déjà le suivant
        if m[1] in ("prochain", "d apres", "suivant") and (auj.weekday() == 5 or auj.weekday() == 6 and heure_ < 16):
            s += dt.timedelta(days=7)
        return [d for d in (s, s + dt.timedelta(days=1)) if d >= auj], "wk", t.replace(m[0], " # ")
    m = re.search(r"\b(?:la|de la|cette|toute la) semaine(?: (prochaine|qui vient|d apres))?\b", t)
    if m and (m[1] or "cette" in m[0]):
        l = auj - dt.timedelta(days=auj.weekday()) + dt.timedelta(days=7 if m[1] else 0)
        return [l + dt.timedelta(days=i) for i in range(7) if l + dt.timedelta(days=i) >= auj], "sem", t.replace(m[0], " # ")
    L = []
    r = re.compile(r"\b(?:(?:le |du |au |pour le |ce |pour )?(?:" + _J + r" )?(\d{1,2}|1er) (" + _M + r")(?: \d{4})?|(?:" + _J + r" |le )(\d{1,2}|1er)(?! ?(?:h\b|h\d|heures?|adultes?|enfants?|personnes?|invites?|amis?|a table))|(?:ce |le |du |pour |pour le )?(" + _J + r")(?: (prochain|qui vient|de la semaine prochaine|en huit))?|(apres demain|demain|aujourd hui|ce soir|ce midi|cette nuit|cet apres midi))\b")
    for x in r.finditer(t):
        if x[1]:
            d = _date(x[1], x[2], auj)
        elif x[3]:
            d = _date(x[3], None, auj)
        elif x[4]:
            d = auj + dt.timedelta(days=(JL.index(x[4]) - auj.weekday()) % 7)
            if x[5] in ("prochain", "de la semaine prochaine") and d <= auj + dt.timedelta(days=6 - auj.weekday()):
                d += dt.timedelta(days=7)
            elif d == auj and (heure_ >= 18 and "ce " + x[4] not in t or heure_ >= 14 and re.search(r"\bmidi\b", t)):  # « dimanche midi », dit le dimanche soir
                d += dt.timedelta(days=7)
            elif x[5] == "en huit":
                d += dt.timedelta(days=7)
        else:
            d = auj + dt.timedelta(days={"apres demain": 2, "demain": 1}.get(x[6], 0))
        if d and d not in L:
            L.append(d)
    reste = r.sub(lambda x: " # soir " if x[6] == "ce soir" else " # midi " if x[6] == "ce midi" else " # ", t)
    return L, "jours", reste


# 0.69.0 : plusieurs périodes dans une phrase, le mois dit devant, les semaines par leur numéro (« s8 ») ou leur rang dans les vacances d'école
_N, _DEB = r"(\d{1,2}|1er)", r"(?:(?:a partir )?(?:du|de|depuis le|entre le|des le) )?(?:" + _J + r" )?"
_PERIODE = re.compile(r"\b(?:(?:en |de |d |pour )?(?P<m0>" + _M + r")(?: \d{4})? " + _DEB + r"(?P<a0>\d{1,2}|1er) (?:au|a|jusqu au) (?:" + _J + r" )?(?P<b0>\d{1,2}|1er)"
                      r"|" + _DEB + r"(?P<a>\d{1,2}|1er)(?: (?P<ma>" + _M + r"))?(?: \d{4})? (?:au|a|jusqu au|et le) (?:" + _J + r" )?(?P<b>\d{1,2}|1er)(?: (?P<mb>" + _M + r"))?(?: \d{4})?"
                      r"|(?:(?:la|en|de la|pour la|les) )?(?:(?:semaines?|sem) ?|s)(?P<s>\d{1,2})(?: et (?:(?:la |les )?(?:semaines?|sem) ?|(?:la )?s)?(?P<s2>\d{1,2})(?! (?:au|a|" + _M + r")\b))?"
                      r"|(?:(?:la|pour la) )?(?P<r>premiere|1ere|1re|deuxieme|2eme|2e|2nde|seconde|derniere) semaine (?:(?:des|de) )?(?:vacances )?(?:de |d |en )?(?P<mr>" + _M + r")"
                      r"|(?:(?:la|toute la) )?semaine du (?:lundi )?(?P<l>\d{1,2}|1er)(?: (?P<ml>" + _M + r"))?(?! (?:au|a|jusqu)\b))(?=\s|$)")


def periodes_dites(t, auj, ag, h=12):
    """→ ([(début, fin)], la phrase sans les dates). Une date qui ne se laisse pas lire : rien, plutôt qu'un jour deviné."""
    J, brutes, sem = lambda x: int(re.sub(r"\D", "", x)), [], []

    def ote(m):
        g = m.groupdict()
        if g["s"]:
            for x in (g["s"], g["s2"]):
                if x:
                    sem.append(int(x))
        elif g["r"]:
            brutes.append(("rang", g["r"], g["mr"]))
        elif g["l"]:
            brutes.append(("lundi", J(g["l"]), g["ml"]))
        elif g["a0"]:
            brutes.append(("suite", J(g["a0"]), None, J(g["b0"]), g["m0"]))
        else:
            brutes.append(("suite", J(g["a"]), g["ma"], J(g["b"]), g["mb"]))
        return " # "
    r = _PERIODE.sub(ote, t)
    S = []
    for x in sem:
        try:
            w = next(l for l in (dt.date.fromisocalendar(auj.year + i, x, 1) for i in (0, 1)) if l + dt.timedelta(days=5) >= auj)
        except (ValueError, StopIteration):
            return [], t
        S.append((w, w + dt.timedelta(days=5)))
    L, prises = [], set()
    for i, x in enumerate(brutes):
        avant = L[-1][1] if L else None
        if x[0] == "rang":
            m = ML.index(x[2]) + 1
            v = next(((lit(a), lit(b)) for a, b in sorted(ag.vac) if lit(b) > auj and m in (lit(a).month, (lit(b) - dt.timedelta(days=1)).month)), None)
            if not v:
                return [], t
            l = v[0] + dt.timedelta(days=-v[0].weekday() % 7)
            T = [l + dt.timedelta(days=7 * k) for k in range(9) if l + dt.timedelta(days=7 * k) < v[1]]
            k = {"p": 0, "1": 0, "d": 1, "2": 1, "s": 1}[x[1][0]] if x[1] != "derniere" else len(T) - 1
            if not T or k >= len(T):
                return [], t
            L.append((T[k], T[k] + dt.timedelta(days=5)))
            continue
        if x[0] == "lundi":
            a = _date(str(x[1]), x[2], auj)
            if not a:
                return [], t
            L.append((a, a + dt.timedelta(days=5 - a.weekday() if a.weekday() < 5 else 0)))
            continue
        _, a, ma, b, mb = x
        if not ma and not mb:  # sans mois : la semaine dite à côté, la période d'avant, ou le mois de la suivante
            w = next((s for s in S if s not in prises and any((s[0] + dt.timedelta(days=q)).day == a for q in range(-2, 7))), None)
            if w:
                d = next(s for s in (w[0] + dt.timedelta(days=q) for q in range(-2, 7)) if s.day == a)
                f = _date(str(b), None, d, d)
                if f and (f - d).days <= 62:
                    prises.add(w)
                    L.append((d, f))
                    continue
            suivant = next((y[2] or y[4] for y in brutes[i + 1:] if y[0] == "suite" and (y[2] or y[4])), None) if not avant else None
            mb = suivant
        d = _date(str(a), ma or (mb if a <= b else None), avant or auj, (avant + dt.timedelta(days=1)) if avant and not (ma or mb) else None)
        if mb and not ma and a > b:  # « du 28 au 3 janvier »
            d = _date(str(a), ML[(ML.index(mb) - 1) % 12], auj)
        f = _date(str(b), mb, d, d) if d else None
        if not d or not f or (f - d).days > 62:
            return [], t
        L.append((d, f))
    L += [s for s in S if s not in prises and not any(a <= s[1] and b >= s[0] for a, b in L)]
    D, facon, r = dates(r, auj, h)
    if facon == "tous":
        return [], t
    for d in sorted(D):
        if L and L[-1][1] + dt.timedelta(days=1) == d and facon != "jours":
            L[-1] = (L[-1][0], d)
        elif not any(a <= d <= b for a, b in L):
            L.append((d, d))
    return sorted(L), re.sub(r"\s+", " ", re.sub(r"(?:\b(?:et|puis|ou|avec)\b )?#(?: (?:et|puis)\b)?", " ", " " + r + " ")).strip()


_H = r"(\d{1,2}) ?(?:h|heures?) ?(\d{2}|et demie|et quart)?"


def _hm(a, b):
    h, m = int(a), {"et demie": 30, "et quart": 15}.get(b, int(b) if b else 0)
    return f"{h:02d}:{m:02d}" if h < 24 and m < 60 else ("00:00" if h == 24 else "")


def heures(t):
    """(heure, fin, phrase sans les heures)"""
    fin = h = ""
    m = re.search(r"\b(?:jusqu a|jusque|jusqu|et (?:ca |on )?finit? a|fini a) (?:environ |vers )?(?:" + _H + r"|(minuit|midi))\b", t)
    if m:
        fin = {"minuit": "00:00", "midi": "12:00"}.get(m[3]) or _hm(m[1], m[2])
        t = t.replace(m[0], " # ")
    m = re.search(r"\b(?:de |entre )" + _H + r" (?:a|et) (?:" + _H + r"|(minuit))\b", t)
    if m:
        h, fin = _hm(m[1], m[2]), "00:00" if m[5] else _hm(m[3], m[4])
        return h, fin, t.replace(m[0], " # ")
    m = re.search(r"\b(\d{1,2}) ?h(\d{2})? (?:a )?(\d{1,2}) ?h(\d{2})?\b", t)  # 0.54.2 : « 8h-16h », « 18h--00h »
    if m:
        h, fin = _hm(m[1], m[2]), _hm(m[3], m[4])
        return h, fin, re.sub(r"\b(?:du |le |au )?(?:soir|midi)\b", " # ", t.replace(m[0], " # "))
    m = re.search(r"\b(?:a |vers |pour |des |a partir de )?" + _H + r"\b", t)
    if m:
        h = _hm(m[1], m[2])
        t = t.replace(m[0], " # ")
        if h and re.search(r"\bsoir\b", t) and int(h[:2]) < 12:
            h = f"{int(h[:2]) + 12:02d}{h[2:]}"
        return h, fin, re.sub(r"\b(?:du |le |au )?(?:soir|midi)\b", " # ", t)
    m = re.search(r"\b(?:au |le |a |pour le |ce )?(soir|soiree|midi|dejeuner|diner|apero|gouter|dans la soiree)\b", t)
    if m:
        h = {"midi": "midi", "dejeuner": "midi", "gouter": "16:00"}.get(m[1], "soir")
        if m[1] not in ("apero", "gouter"):
            t = t.replace(m[0], " # ")
    return h, fin, t


def nombres(t, foyer):
    """(adultes, enfants, phrase sans les nombres) ; None quand rien n'est dit."""
    N = r"(\d{1,2}|" + "|".join(NB) + r")"
    v = lambda x: int(x) if x.isdigit() else NB[x]
    a = e = None
    m = re.search(r"\b" + N + r" (?:petits? )?(?:enfants?|gamins?|petits|bebes?|ados?)\b", t)
    if m:
        e, t = v(m[1]), t.replace(m[0], " # ")
    m = re.search(r"\b" + N + r" (?:adultes?|grands)\b", t)
    if m:
        a, t = v(m[1]), t.replace(m[0], " # ")
    m = re.search(r"\b(?:on (?:sera|est|serait|seront)|nous serons|ca fait|pour) " + N + r"(?: a table| en tout| au total| personnes)?(?: en tout| au total| a table)?\b", t) or re.search(r"\b" + N + r" (?:a table|en tout|au total)\b", t)
    if m and a is None:
        a, t = max(0, v(m[1]) - foyer - (e or 0)), t.replace(m[0], " # ")
    m = re.search(r"\b" + N + r" (?:personnes?|invites?|amis?|amies?|copains?|copines?|collegues?|gens|convives?)\b", t)
    if m and a is None:
        a, t = v(m[1]) if e is None else max(0, v(m[1]) - (e if re.search(r"dont", t) else 0)), t.replace(m[0], " # ")
    return a, e, t


# ---------------------------------------------------------------- comprendre une phrase
_TETE = re.compile(r"^(?:(?:ok|bon|alors|et|dis|skynet|stp|s il te plait|au fait|du coup|note(?:r)?(?: que| qu)?|ajoute (?:a|dans) (?:l |mon )?agenda(?: que| qu)?|mets (?:a|dans) (?:l |mon )?agenda(?: que| qu)?|sache qu?e?|finalement|en fait|euh|hey|essai) )+")
_PAS_NOUS = re.compile(r"\b(?:colis|livraisons?|paquets?|commandes?|meubles?|mails?|courriers?|factures?|livreurs?|sms|messages?|notifications?|alertes?|artisan|plombier|electricien|macon|devis|virement|salaire|paye|argent|chaine|signal|wifi|volets?|chauffage|robots?|musique|tele|rappels?|minuteurs?|reveil|liste|courses)\b")
_QUEST = re.compile(r"^(?:est ce qu|qui |quand |ou |quel|combien|on a quoi|y a quoi|il y a quoi|c est quoi|qu est ce|suis je|sommes nous|quoi )|\bquoi\b|\bou (?=#|$)|\bqui est ou\b|\best ce que?\b")


# 0.54.2 : « ajoute lundi 28 jusqu'à 16h30 : Mamie chez moi », « rajoute à l'agenda Papi mardi 8h-16h », « Mamie est chez moi lundi »
_AJOUT = re.compile(r"^(?:(?:ok|bon|alors|et|dis|skynet|stp|s il te plait|du coup|non|oui|euh|hey|finalement|en fait|donc|tu peux|peux tu|est ce que tu peux|on va|on peut|je veux|je voudrais|il faut|faut|faudrait|essai) )*(?:(?:me |le |la |l )?(?:r?ajoute[rsz]?|note[rsz]?|mets|met|mettre|inscris|inscrire|prevois|prevoir|programme[rsz]?)\b(?: (?:moi|le|la|les|ca|cela|aussi)\b)*)")
_AGENDA = re.compile(r"\b(?:(?:a|dans|sur|pour) )?(?:(?:l|mon|notre|le|ton|ce) )?(?:agenda|planning)\b(?: (?:de )?(?:skynet|la famille))?")
_PROCHE = re.compile(r"^(?:(?:mes|nos|ma|mon|la|le|les|des) )?(?:pap[iy]\w*|papa|mam(?:ie|i|y|an)\w*|tat(?:a|ie)|tonton|oncle|tante|(?:beaux? |grands? )?(?:parents?|frere|pere)|(?:belle |grand )?(?:soeur|mere|famille)|belle famille|cousine?s?|copains?|copines?|amie?s?|voisine?s?|marraine|parrain|filleule?|neveux?|nieces?)\b")
_PLUSIEURS = re.compile(r"^(?:mes|nos|les|des)\b|\bfamille\b|\bet\b|\bparents\b")
_IDEE = re.compile(r"[\s,;.(-]*\b(?:(?:avec (?:une |comme )?|en |une )?id[ée]es? (?:de |pour le |du )?(repas|menu|plat)|(en note))\s*:?\s+(.{3,120})$", re.I)


def comprendre(texte, n, ag, attend=None):
    """La phrase → {"type": …} ou None si elle parle d'autre chose. « attend » : ce que SkyOS vient de demander (jour, nombre, ou tout)."""
    brut = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip()
    note = ""
    m = _IDEE.search(brut)
    if m and m.start() > 8 and "?" not in brut:  # « … idée repas wraps » : c'est la note, pas le nom des invités
        note, brut = (_propre(m[3]) if m[2] else f"Idée {m[1].lower()} : {_propre(m[3])}"), re.sub(r"\s+en plus$", "", brut[:m.start()].rstrip(" ,;.(-"))
    t0 = plat(brut)
    a, tout = _AJOUT.match(t0), bool(attend and attend.get("quoi") == "tout")
    if tout and re.match(r"^(?:non|laisse tomber|annule|rien|oublie)(?: (?:merci|ca|finalement))*$", t0):
        return {"type": "rien"}
    d = _comprendre(brut, _TETE.sub("", t0).strip(), n, ag, None if tout else attend)
    if d and d["type"] == "manque" and d.get("quoi") == "nombre" and _PROCHE.match(plat(d["e"].get("q"))) and not _PLUSIEURS.search(plat(d["e"]["q"])):
        d = {"type": "noter", "e": dict(d["e"], a=1)}  # « on reçoit Papi demain » : une personne
    if (not d or d["type"] in ("ou", "quoi")) and "?" not in brut and len(t0.split()) <= 40:
        dit = bool(a and _AGENDA.search(t0))
        reste = _AGENDA.sub(" ", t0[a.end():] if a else t0).strip() if a or tout else ""
        if a or tout:
            b = _AJOUT.match(reste)
            reste = reste[b.end():] if b else reste
            reste = re.sub(r"\s+", " ", re.sub(r"^(?:(?:que|qu|aussi|ceci|cela|ca) )+", "", reste.strip() + " ")).strip()
            x = _comprendre(brut, reste, n, ag) if reste and (dit or tout) else None
            d = x if x and x["type"] in ("noter", "planning", "manque", "retirer") else _libre(brut, reste, n, ag, dit, tout, bool(a and re.search(r"\b(?:pre|programme)\w*$", a[0].strip()))) or d
        else:
            d = d or _chez_nous(brut, t0, n, ag)
    if d and note and isinstance(d.get("e"), dict) and d["type"] in ("noter", "manque"):
        d["e"].setdefault("n", note)
    return d


# « Non, agenda », « mets-le dans l'agenda » : la demande d'avant, à noter là
REPRISE = re.compile(r"^(?:(?:non|ok|mais|et|alors|si|je veux|je voulais|je parle de|plutot|stp|skynet|pas (?:un |en |dans les |de )?rappels?|c est pour|c etait pour) )*(?:(?:mets|met|note|ajoute|rajoute|inscris)(?: (?:le|la|ca|les|moi|cela))* )?(?:(?:a|dans|sur|pour|de) )?(?:l |mon |notre |le )?agenda(?: (?:stp|pas (?:un |en |dans les |de )?rappels?|plutot|skynet))*$")


def _libre(brut, t, n, ag, dit, tout, prevu=False):
    """Ce qui suit « ajoute … ». « dit » : il a nommé l'agenda ; sinon il faut un jour, et un proche, « chez moi » ou deux heures : « ajoute du lait » n'est pas pour l'agenda."""
    if _PAS_NOUS.search(t) or _QUEST.search(t):
        return None
    t = re.sub(r"\b(?:et )?(?:dis moi|dit moi|demande moi|pose moi)\b.*$|\b(?:stp|s il te plait|merci)\b", " ", t).strip()
    D, facon, r = dates(t, n.date(), n.hour)
    h, fi, s = heures(r)
    a, e, s = nombres(s, ag.foyer)
    chez = re.search(r"\b(?:chez (?:moi|nous)|a la maison)\b", s)
    s = re.sub(r"\b(?:chez (?:moi|nous)|a la maison)\b|\b(?:est|sera|sont|seront|vient|viennent|viendra|viendront|passe|passent)\b", " # ", s)
    L = [x for x in (re.sub(r"^(?:(?:" + _VIDE_L + r") )+|(?: (?:" + _VIDE_L + r"))+$", "", x.strip()).strip() for x in s.split("#")) if x and not re.fullmatch(_VIDE_L, x)]
    qui = max(L, key=len) if L else ""
    if not qui:
        return {"type": "manque", "quoi": "tout"} if dit and not D else None
    p = bool(_PROCHE.match(qui))
    if re.match(r"^(?:je|tu|il|elle|on|nous|ils|elles)\b", qui) or len(qui.split()) > 9:
        return None
    seul = p or not re.match(r"^(?:le|la|les|l|mon|ma|mes|un|une|des|du|notre|nos)\b", qui)  # « Kilian est chez moi », pas « la voiture est chez nous »
    if not dit and not (D and (chez and seul or p and (tout or h or fi or len(qui.split()) <= 4) or h and fi and not prevu or tout and h)):
        return None
    o = {"t": "r" if chez or p else "s", **({"h": h} if h else {}), **({"fi": fi} if fi else {}), **({"a": a} if a else {}), **({"e": e} if e else {}), "q": _garde_casse(brut, qui)}
    o["q"] = o["q"][:1].upper() + o["q"][1:] if o["t"] == "s" else o["q"]
    if o["t"] == "r" and a is None and e is None and not _PLUSIEURS.search(qui):
        o["a"] = 1
    if not D:
        return {"type": "manque", "quoi": "jour", "e": o}
    o["j"] = cle(D[0])
    if o["t"] == "r" and not o.get("a") and not o.get("e"):
        return {"type": "manque", "quoi": "nombre", "e": o}
    return {"type": "noter", "e": o}


def _chez_nous(brut, t, n, ag):
    """« Mamie est chez moi lundi jusqu'à 16h30 » : dit, sans « ajoute »."""
    m = re.match(r"^(?:.* )?(?:est|sera|sont|seront) (?:.* )?chez (?:moi|nous)\b", t)
    if not m or re.match(r"^(?:.* )?(?:je|on|nous|qui|quoi|quand|ou|filles|enfants|" + (plat(ag.noms["A"]) or "x") + r")\b.*\b(?:est|sera|sont|seront)\b", t):
        return None
    if re.match(r"^(?:le|la|les|l|un|une|des|du|mon|ma|mes|notre|nos|ton|ta)\b", t) and not _PROCHE.match(t):  # « la voiture est chez nous »
        return None
    return _libre(brut, t, n, ag, False, False)


def _comprendre(brut, t, n, ag, attend=None):
    auj, quest = n.date(), "?" in brut
    if not t or len(t.split()) > 40:
        return None
    if attend:
        r = _suite(t, auj, ag, attend, n.hour)
        if r:
            return r
    if re.match(r"^(?:annule|enleve|retire|remets comme avant|oublie)(?:[rz])? (?:ce que tu viens de noter|le planning|l agenda)$", t):
        return {"type": "defaire"}
    if _PAS_NOUS.search(t) or re.search(r"\bgarder (?:les|la|le|mes|nos)\b", t):
        return None
    v = _vacances(brut, t, n, ag, quest)
    if v:
        return v
    D, facon, r = dates(t, auj, n.hour)
    q = quest or bool(_QUEST.search(r) or _QUEST.search(t))
    # -- questions sur le planning
    m = re.match(r"^(?:c est quoi |montre (?:moi )?|donne (?:moi )?|quel est |affiche |ouvre )?(?:qui est ou|qui fait quoi|on est ou|(?:le |mon |notre |l )?(?:planning|agenda)(?: (?:de la )?(?:famille|semaine))?)(?: # ?)*$", r)
    if m:
        return {"type": "ou", "D": D or [auj], "facon": facon}
    if re.match(r"^(?:# ?)*(?:on (?:a|fait) quoi|y a quoi|il y a quoi|qu est ce qu(?:on| on| il y| y) (?:a|fait)|qu est ce qui est prevu|quoi de prevu|c est quoi le programme|le programme|on a (?:des choses|quelque chose)|est ce qu on a (?:des choses|quelque chose))(?: de)?(?: prevue?s?| au programme| a faire)?(?: (?:pour|en))?(?: ?# ?)*$", r) and D and not (facon == "jours" and all((d - auj).days < 2 for d in D)) and facon != "sem":
        return {"type": "quoi", "D": D, "facon": facon}
    if q and re.search(r"\bgarderie\b", t) and not re.search(r"\bresas?\b|\breserv|\bpaye|\bfacture", t):
        return {"type": "garderie", "D": D, "facon": facon}
    autre = plat(ag.noms["A"])
    if q and D:
        if re.search(r"\b(?:on recoit|on a du monde|on a des invites|combien on (?:est|sera)|on (?:est|sera) combien)\b", r) or re.search(r"\binvites?\b", r):
            return {"type": "recoit", "D": D, "facon": facon}
        if re.search(r"\b(?:je|j) (?:suis|serai|bosse|travaille|vais)\b.*\b(?:ou|bureau|teletravail|maison|off)\b|\bje (?:bosse|travaille)\b|\bsuis je\b", r):
            return {"type": "qui", "p": "K", "D": D, "facon": facon}
        if autre and re.search(r"\b" + autre + r"\b", r) and re.search(r"\b(?:travaille|bosse|boulot|off|repos|ou|la)\b", r):
            return {"type": "qui", "p": "A", "D": D, "facon": facon}
        if re.search(r"\b(?:ecole|filles|enfants)\b", r):
            return {"type": "qui", "p": "F", "D": D, "facon": facon}
        return None
    if q:
        return {"type": "prochains", "t": "r"} if re.match(r"^(?:quand (?:est ce qu )?on recoit|on recoit quand|c est quand (?:qu )?on recoit)(?: du monde)?$", t) else None
    # -- annuler quelque chose de noté
    m = re.match(r"^(?:annule[rz]?|supprime[rz]?|retire[rz]?|enleve[rz]?) (?:la |le |l |notre |mon )?(?:reception|soiree|diner|repas|dejeuner|invitation|sortie|absence|invites)\b", r) or re.match(r"^(?:# ?)*(?:on (?:ne )?recoit (?:plus|pas)|on (?:n )?est plus (?:invites?|absents?)|(?:la |le |l )?(?:reception|soiree|diner|repas|invitation|sortie)(?: de| du)?(?: ?#)* (?:est |c est )?annulee?)\b", r)
    if m and D:
        E = [e for d in D for e in ag.evs(cle(d)) + ([ag.absent(cle(d))] if ag.absent(cle(d)) else [])]
        E = list({e["id"]: e for e in E}.values())
        return {"type": "retirer", "E": E, "D": D}
    # -- tous absents
    m = re.match(r"^(?:# ?)*(?:on|nous) (?:est|sera|sommes|serons|sera tous|est tous)(?: tous)? (?:absents?|partis?|en vacances|en week end|pas la|pas a la maison)\b(.*)$", r) or re.match(r"^(?:# ?)*(?:on|nous) (?:part|partons|partira|s en va|s absente)(?: tous)?(?: en (?:week end|vacances|voyage))?\b(.*)$", r)
    if m and not D and re.match(r"^(?:# ?)*(?:on|nous) (?:part|partons|partira|s en va|s absente)\b", r) and not re.search(r"\b(?:week end|vacances|voyage)\b", t):
        return None  # « on part » : il sort de la maison, il ne parle pas de l'agenda
    if m or (re.match(r"^on part en week end\b", t)):
        ou = _lieu_dit(brut, (r".*\b(?:à|au|aux|chez)\s+([^,.;]+)$", r".*\b(?:en|dans)\s+([^,.;]+)$"), D)
        if "week end" in t and len(D) == 1 and D[0].weekday() == 5:
            D = D + [D[0] + dt.timedelta(days=1)]
        if not D:
            return {"type": "manque", "quoi": "jour", "e": {"t": "a", **({"q": ou} if ou else {})}}
        if facon == "jours" and len(D) > 1:
            D = [D[0] + dt.timedelta(days=i) for i in range((max(D) - D[0]).days + 1)] if max(D) > D[0] else D
        return {"type": "noter", "e": {"t": "a", "j": cle(D[0]), **({"f": cle(D[-1])} if D[-1] > D[0] else {}), **({"q": ou} if ou else {})}}
    # -- on reçoit
    h, fi, s = heures(r)
    a, e, s = nombres(s, ag.foyer)
    s = re.sub(r"\s+", " ", s).strip()
    m = re.match(r"^(?:# ?)*(?:on|nous) (?:recoit|recevons|recevra|va recevoir|aura|a|avons) ?(?:(?:a )?(?:manger|diner|dejeuner|la maison) )?(.*)$", s)
    qui = ""
    vient = re.match(r"^(?:# ?)*(?P<q>(?:(?:mes|nos|ma|mon|les|des|la|le|l) )?[a-z][a-z ]{1,40}?) (?:vien(?:t|nent)|viendra|viendront|passe(?:nt)?|debarque(?:nt)?|dorm(?:ent|iront|ira)|dort) (?:(?:#|manger|diner|dejeuner|boire l apero|a l apero|a la maison|ici|chez nous|dormir|passer|la soiree|le week end|nous voir|et|a|pour|l apero) ?)+", s)
    if m and (re.match(r"^(?:# ?)*(?:on|nous) (?:recoit|recevons|recevra|va recevoir)\b", s) or re.search(r"\b(?:du monde|des (?:amis|gens|invites|copains)|invites?)\b", m[1]) or ((a is not None or e is not None) and re.search(r"\binvites?|amis|personnes\b", t))):
        qui = _qui_dit(brut, m[1])
    elif vient and not re.match(r"^(?:(?:il|elle|ils|elles|on|je|tu|ca|cela|qui|quoi|le livreur|la tele|" + (autre or "x") + r")\b)", vient["q"].strip()):
        qui = _garde_casse(brut, vient["q"].strip())
        if a is None and e is None and re.search(r"\bvient\b|\bpasse\b|\bviendra\b|\bdort\b", s) and not re.match(r"^(?:la famille|du monde)", vient["q"]) and " et " not in vient["q"]:
            a = 1
    else:
        m = None if not m else m
        if m or vient:
            m = vient = None
    if m or vient:
        o = {"t": "r", **({"h": h} if h else {}), **({"fi": fi} if fi else {}), **({"a": a} if a else {}), **({"e": e} if e else {}), **({"q": qui} if qui else {})}
        nu = re.search(r"\b(?:dorm\w+|dort|couche\w*)\b", t)
        if nu:
            o["do"] = 1
        if facon in ("wk", "suite") and len(D) > 1 and (nu or facon == "suite"):
            o["do"] = len(D) - 1
        if not D:  # « on a un invité », sans jour : c'est le mode invité, tout de suite
            return None if re.match(r"^(?:# ?)*(?:on|nous) (?:a|avons)\b", s) else {"type": "manque", "quoi": "jour", "e": o}
        o["j"] = cle(D[0])
        deja = [x for x in ag.evs(o["j"]) if x["t"] == "r"]
        if a is None and e is None:
            if deja and not h and not qui:
                return {"type": "recoit", "D": D[:1], "facon": "jours"}
            return {"type": "manque", "quoi": "nombre", "e": o}
        return {"type": "noter", "e": o}
    # -- on est invités, sortie
    m = re.match(r"^(?:# ?)*(?:on|nous) (?:est|sera|sommes|serons) (?:tous )?invites?\b(.*)$", r) or re.match(r"^(?:# ?)*(?:on|nous) (?:mange|dine|dejeune|va manger|va diner|va dejeuner|dort|va|sera|est|passe la soiree|fait la soiree)(?: ?#)* (chez .*)$", r)
    if m:
        ou = _lieu_dit(brut, (r"\bchez\s+(.+?)(?=\s+(?:à|a)\s+[A-ZÀ-Ý]|\s*[,.;]|$)", r"\b(?:au|à la|à l'|aux)\s+([^,.;]+)$"), D)
        li = re.search(r"\s(?:à|a)\s+([A-ZÀ-Ý][\w' -]{2,40})", brut)
        li = _propre(li[1]) if li and plat(li[1]).split()[0] not in JL else ""
        o = {"t": "s" if re.match(r"^(?:# ?)*(?:on|nous) va(?: ?#)* chez\b", r) else "v", **({"h": h} if h else {}), **({"q": ("chez " + ou if not plat(ou).startswith("chez") else ou)} if ou else {}), **({"l": li} if li else {})}
        if not D:
            return {"type": "manque", "quoi": "jour", "e": o}
        return {"type": "noter", "e": dict(o, j=cle(D[0]))}
    # -- le planning
    p = _planning(r, t, autre)
    if p:
        if not D:
            return None  # « je suis au bureau » : il dit où il est, pas son planning
        J = [d for d in D if facon not in ("sem", "suite") or d.weekday() < (5 if p[0] != "A" else 6)] or D
        return {"type": "planning", "p": p[0], "v": p[1], "D": J, "toujours": facon == "tous"}
    return None


_W = r"(?:vacances?|vacs?|conges?)"
_AVANT = re.compile(r"^(?:(?:r?ajoute[rz]?|note[rz]?|mets|met|inscris|marque|pour|alors|que|qu|c est bon|donc|aussi) |(?:a|dans|sur) (?:l |mon |notre )?(?:agenda|planning)(?: |$))+")
_APRES = re.compile(r"(?: (?:(?:c est )?(?:ok|bon|valide|pose|confirme)(?: pour (?:moi|nous|lui|elle))?|dans (?:l |mon )?agenda|a l agenda|stp|s il te plait|merci|aussi|cette annee))+$")


def _vacances(brut, t, n, ag, quest):
    """Les congés posés (« Ana est en vacances du 22 au 27 février et du 19 au 26 avril ») et les filles chez quelqu'un. None si la phrase parle d'autre chose."""
    if not re.search(r"\b" + _W + r"\b|\b(?:pose|prends?|prend) (?:un|une|mon|ma|mes|des) (?:jours?|journee|semaines?|rtt)\b|\b(?:filles|enfants|petites)\b", t):
        return None
    moi, autre = plat(ag.titres["K"]) or "moi", plat(ag.noms["A"])
    SEUL = r"(?:je|j|moi|" + moi + r")", r"(?:" + autre + r")"
    DEUX = r"(?:(?:" + SEUL[0] + r" et " + SEUL[1] + r"|" + SEUL[1] + r" et " + SEUL[0] + r")(?: (?:on|nous))?|nous deux|tous les deux|on est tous les deux)"
    qui = lambda x: "KA" if re.fullmatch(DEUX, x) or x in ("on", "nous") else "K" if re.fullmatch(SEUL[0], x) else "A"
    QUI = r"(?P<q>" + DEUX + r"|" + SEUL[0] + r"|" + SEUL[1] + r")"
    # -- « c'est quand les vacances d'Ana ? » : sans date, une question
    m = re.match(r"^(?:c est quand |quand (?:est ce qu(?:e|on)? |sont |est )?|quelles sont |c est quoi )?(?:(?:les |mes |ses )?(?:prochaine?s? )?(?:dates (?:de |des |d )?(?:mes )?)?" + _W + r"(?: (?:de |d |a )?(?P<q>" + DEUX + r"|" + SEUL[0] + r"|" + SEUL[1] + r"))?|(?P<q2>" + DEUX + r"|" + SEUL[0] + r"|" + SEUL[1] + r") (?:suis|est|sera|serai|sommes|sont) (?:en )?" + _W + r")(?: quand)?$", t)
    if m and (quest or re.match(r"^(?:c est quand|quand|quelles|c est quoi)\b|.*\bquand$", t)):
        x = m["q"] or m["q2"] or ("je" if re.search(r"\bmes\b", t) else "")
        return {"type": "conges", "p": qui(x)} if x else None  # « les vacances » tout court : celles de l'école, la maison y répond
    if quest or _QUEST.search(t):
        return None
    P, r = periodes_dites(t, n.date(), ag, n.hour)
    r = _APRES.sub("", _AVANT.sub("", r + " ").strip())
    # -- les filles chez quelqu'un
    F = r"(?:(?:les|nos|mes) )?(?:filles|enfants|petites)"
    m = re.fullmatch(F + r"(?P<non> (?:ne )?(?:sont|vont|seront|iront|dorment) (?:plus|pas))?(?: (?:sont|seront|vont|iront|restent|resteront|dorment|dormiront|partent|passent(?: (?:la semaine|les vacances|la journee|quelques jours))?))* (?P<c>chez|avec) (?P<x>.+)", r)
    g = m or re.fullmatch(r"(?:c est )?(?P<x>.+?) (?:garde|gardera|prend|prendra|s occupe|s occupera)(?: (?:de|des))? ?" + F, r)
    if g:
        x, long = g["x"].strip(), any(a != b for a, b in P)
        if heures(x)[2] == x and not re.match(r"^(?:je|tu|il|elle|on|nous|qui|" + moi + r"|" + autre + r")\b", x) and len(x.split()) <= 5 and (_PROCHE.match(x) or long and not re.match(r"^(?:le|la|les|l|un|une|des)\b", x)):
            q = _garde_casse(brut, x)
            if m and m["non"]:
                E = [s for s in ag.sej if plat(s["q"]) == x and (not P or any(s["j"] <= cle(b) and (s.get("f") or s["j"]) >= cle(a) for a, b in P)) and (s.get("f") or s["j"]) >= cle(n.date())]
                return {"type": "sejour_fini", "E": E, "q": q}
            if P:
                return {"type": "sejour", "q": q[:1].upper() + q[1:] if not re.match(r"^(?:mes|ma|mon|nos|la|le|les)\b", x) else q, "av": not m or m["c"] == "avec", "S": P}
        return None
    if not P:
        return None
    # -- les congés
    ETRE = r"(?:suis|est|sera|serai|sommes|serons|sont|seront|on est|on sera|vais etre|va etre)"
    m = re.fullmatch(QUI + r" (?:n |ne )?" + ETRE + r" (?:plus|pas) (?:en )?" + _W, r) or re.fullmatch(r"(?:annule|enleve|retire|supprime) (?:les |mes |ses )?" + _W + r"(?: (?:de |d )?" + QUI + r")?", r)
    if m:
        x = m["q"] or ("je" if re.search(r"\bmes\b", r) else "")
        return {"type": "conges_non", "p": qui(x), "S": P} if x else None
    m = re.fullmatch(QUI + r" (?:" + ETRE + r" )?(?:tous les deux )?(?:en )?" + _W, r) or re.fullmatch(r"(?:les |mes |ses |en )?" + _W + r" (?:de |d |pour )?" + QUI, r) \
        or re.fullmatch(QUI + r" (?:(?:ai|a|avons|ont|on a) )?(?:pose[rsz]?|poserai|posera|posent|prends?|prend|prennent|prendra|prendrai|pris) (?:(?:mes|ses|des|nos|les|un|une|ma|mon|sa|son) )?(?:(?:jours?|journee|semaines?) ?(?:de |d )?)?(?:" + _W + r"|rtt)?", r)
    if m:
        return {"type": "conges_oui", "p": qui(m["q"]), "S": P}
    if re.fullmatch(r"(?:on|nous) (?:est|sera|sommes|serons) en conges?", r):
        return {"type": "conges_oui", "p": "KA", "S": P}
    if re.fullmatch(r"mes " + _W, r):
        return {"type": "conges_oui", "p": "K", "S": P}
    if re.fullmatch(r"(?:les |en )?" + _W, r):  # « Vacances février 22 au 27 » : de qui ?
        return {"type": "conges_qui", "S": P}
    return None


def _planning(r, t, autre):
    r = re.sub(r"\s+", " ", re.sub(r"(?:^| )#(?= |$)", " ", r)).strip()
    if re.match(r"^je (?:suis|serai|reste|vais etre|serais|bosse|travaille|fais|vais travailler|travaillerai)\b", r):
        if re.search(r"^je (?:suis|serai|reste|vais etre|bosse|travaille|fais|vais travailler|travaillerai)(?: (?:en|du|de|a|plutot|finalement|depuis|la|chez moi))* ?(?:teletravail|maison)(?: (?:pour travailler|en teletravail))?$", r):
            return ("K", "t")
        if re.search(r"^je (?:suis|serai|bosse|travaille|vais etre|vais travailler|travaillerai)(?: (?:au|a|plutot|finalement|sur|le))* ?(?:bureau|site)$", r):
            return ("K", "b")
        if re.search(r"^je (?:suis|serai|vais etre) (?:off|en (?:conges?|vacances|repos|rtt)|de repos)$", r) or re.match(r"^je (?:ne )?(?:travaille|bosse|travaillerai|bosserai) pas$", r):
            return ("K", "o")
    if re.match(r"^je (?:vais|irai) (?:finalement )?au bureau$", r):
        return ("K", "b")
    if re.match(r"^je (?:vais|irai) (?:pas|plus) au bureau$|^je n(?:e)? (?:vais|irai) pas au bureau$", r):
        return ("K", "t")
    if re.match(r"^(?:je )?(?:prends|pose) (?:un |ma |mon )?(?:jour(?:nee)?|conges?|rtt)(?: de conges?)?$", r):
        return ("K", "o")
    if re.match(r"^teletravail$", r):
        return ("K", "t")
    if autre and re.match(r"^" + autre + r"\b", r):
        x = r[len(autre):].strip()
        if re.match(r"^(?:est |sera |elle est )?(?:off|en (?:conges?|vacances|repos|rtt)|de repos)$|^(?:ne )?(?:travaille|bosse|travaillera) pas$|^(?:est|sera) a la maison$", x):
            return ("A", "o")
        if re.match(r"^(?:travaille|bosse|travaillera|est au (?:boulot|travail)|est de service|sera au (?:boulot|travail))$", x):
            return ("A", "w")
    if re.match(r"^(?:(?:il n y a|y a|il y a) )?(?:(?:les (?:filles|enfants) )?(?:n )?(?:ont|auront) )?pas (?:d |de |l )?ecole$|^(?:les (?:filles|enfants) )?(?:ne )?(?:vont|iront) pas a l ecole$|^les (?:filles|enfants) (?:sont|seront|restent) a la maison$|^l ecole est fermee$", r):
        return ("F", "o")
    if re.match(r"^(?:(?:les (?:filles|enfants) )?(?:ont|auront|vont a l|iront a l) |il y a )ecole$|^les (?:filles|enfants) (?:sont|seront) a l ecole$", r):
        return ("F", "e")
    return None


def _suite(t, auj, ag, at, heure_=12):
    """La réponse à « Quel jour ? » ou « Combien ? », dans la foulée."""
    if len(t.split()) > 14:
        return None
    if re.match(r"^(?:non|laisse tomber|annule|rien|oublie)(?: (?:merci|ca))?$", t):
        return {"type": "rien"}
    D, facon, r = dates(t, auj, heure_)
    h, fi, s = heures(r)
    a, e, s = nombres(s, ag.foyer)
    m = re.fullmatch(r"(?:# ?)*(?:on (?:sera|est) |ils (?:sont|seront|seraient) |pour |environ )?(\d{1,2}|" + "|".join(NB) + r")(?: ?#)*", s.strip())
    if a is None and e is None and m and at.get("quoi") == "nombre":
        a = int(m[1]) if m[1].isdigit() else NB[m[1]]
    x = re.sub(r"[# ]|\b(?:et|avec|dont|le|pour|a|ils|sont|seront|on|sera|invites?|en|tout|environ|plus|du|soir|midi|je|pense|crois|que)\b", "", s)
    if at.get("pl"):
        if D and not x:
            return {"type": "planning", "p": at["pl"][0], "v": at["pl"][1], "D": D, "toujours": facon == "tous"}
        return None
    o = dict(at.get("e") or {})
    if at.get("quoi") == "jour":
        if not D or len(x) > 25:
            return None
        o["j"] = cle(D[0])
        if o["t"] == "a" and D[-1] > D[0]:
            o["f"] = cle(D[-1])
    elif at.get("quoi") == "nombre" and (a is None and e is None or len(x) > 25):
        if re.match(r"^(?:je (?:ne )?sais pas|on verra|plus tard|je sais pas)", t):
            return {"type": "noter", "e": o}
        return None
    o.update({k: v for k, v in (("h", h), ("fi", fi), ("a", a), ("e", e)) if v})
    if o["t"] == "r" and a is None and e is None and not o.get("a") and not o.get("e"):
        return {"type": "manque", "quoi": "nombre", "e": o}
    return {"type": "noter", "e": o}


def _propre(s):
    return re.sub(r"\s+", " ", str(s or "")).strip(" .,;:!?'\"")[:60]


def _garde_casse(brut, mots):
    """Les mots compris, tels qu'il les a écrits (majuscules et accents)."""
    L, W = [], re.findall(r"[^\s,.;:!?]+", brut)
    P = [plat(w) for w in W]
    q = mots.split()
    for i in range(len(P)):
        j, k, acc = i, 0, []
        while j < len(P) and k < len(q):
            x = P[j].split()
            if q[k:k + len(x)] != x:
                break
            k += len(x)
            acc.append(W[j])
            j += 1
        if k == len(q):
            return _propre(" ".join(acc))
    return _propre(mots)


_VIDE_L = r"(?:et|avec|a|au|aux|pour|du|de|le|la|vers|en|plus|aussi|que|qu|il y a|y a|soir|midi|matin|apres|debut|fin)"
_VIDE = r"(?:et|avec|dont|a|pour|au|du|des|de|vers|chez|nous|nos|invites?|gens|amis?|monde|personnes?|manger|diner|dejeuner|maison|soir|midi|soiree|apero|ici|environ|adultes?|enfants?|ils?|elles?|on)"


def _qui_dit(brut, reste):
    """« on reçoit mes parents # » → « mes parents » ; « du monde », « des amis », « à manger » ne donnent pas de nom."""
    for x in reste.split("#"):
        y = re.sub(r"\b(?:qui |et |pour |ils |elles )*(?:dorm\w+|dort|couch\w*|manger|diner|passer)\b.*$", "", x.strip()).strip()
        y = re.sub(r"^(?:" + _VIDE + r" )+", "", y + " ").strip()
        y = re.sub(r"(?: (?:" + _VIDE + r"|la|le))+$", "", " " + y).strip()
        if y and not re.fullmatch(_VIDE, y) and 1 <= len(y.split()) <= 7:
            return _garde_casse(brut, y)
    return ""


def _lieu_dit(brut, motifs, D):
    b = brut.rstrip(" .!?")
    for m in motifs:
        x = re.search(m, b)
        if x:
            y = _propre(x[1])
            y = re.sub(r"\s+(?:du \d.*|de(?:puis)? .*|le \d.*|" + _J + r".*|demain.*|ce (?:soir|midi|week).*|samedi.*|vers \d.*|(?:à|a) \d.*|jusqu.*|pour .*|midi.*|le week.*|tout le.*)$", "", y, flags=re.I)
            y = re.sub(r"^(?:" + _J + r"|demain|ce soir|midi|\d+\s*h?\d*)\b.*$", "", y, flags=re.I)
            y = re.sub(r"\s+(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche).*$", "", y, flags=re.I)
            if y and len(y) > 1 and plat(y) not in ("la maison", "week end", "vacances", "nous"):
                return y[:60]
    return ""


# ---------------------------------------------------------------- répondre
def _rep(ess, sous="", lignes=(), choix=(), **k):
    t = ess + ("" if ess[-1:] in "?!." else ".") + (" " + sous + ("" if sous[-1:] in "?!." else ".") if sous else "")
    r = {"essentiel": ess, "sous": sous, "sait": True, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""},
         "texte": t + "".join(f"\n· {(x['quand'] + ' : ') if x.get('quand') else ''}{x['quoi']}" for x in lignes),
         "texte_court": t + (" " + " ; ".join(f"{(x['quand'] + ' : ') if x.get('quand') else ''}{x['quoi']}" for x in lignes[:4]) + "." if lignes else ""),
         "sources": [{"quoi": "Ton agenda", "detail": "Qui est où"}]}
    if lignes:
        r["lignes"] = list(lignes)
    r["maison"] = {"genre": "preciser", "vu": True, "choix": list(choix)} if choix else {"genre": "dit"}
    r.update(k)
    return r


ANNULER = {"nom": "Annuler", "mot": "Annuler", "phrase": "annule ce que tu viens de noter"}


def _maj(t):
    return t[:1].upper() + t[1:]


def repondre(d, ag, n, rappels=()):
    """→ (réponse, lot ou None, ce que SkyOS attend ou None). Le lot : [{« c » clé, « o » objet ou None pour retirer}]."""
    auj, ty = n.date(), d["type"]
    jour = lambda x: quel(x, auj)
    if ty == "rien":
        return _rep("D'accord, je ne note rien"), None, None
    if ty == "manque" and d["quoi"] == "tout":
        return _rep("Vas-y : qui ou quoi, quel jour et à quelle heure ?", "Je le note dans l'agenda"), None, {"quoi": "tout"}
    if ty == "manque":
        if d["quoi"] == "jour":
            return _rep("C'est quel jour ?"), None, {k: d[k] for k in ("quoi", "e", "pl") if k in d}
        return _rep(f"{_maj(jour(lit(d['e']['j'])))}, vous recevez combien d'adultes et d'enfants ?"), None, {"quoi": "nombre", "e": d["e"]}
    if ty in ("ou", "quoi"):
        D = d["D"][:7]
        if len(D) == 1 and ty == "ou":
            k = cle(D[0])
            L = [ag.ligne(e) for e in ag.evs(k)] + [_rdv(r) for r in ag.rdvs(k)]
            return _rep(f"{_maj(jour(D[0]))} : {ag.resume(k)}", ". ".join(L)), None, None
        L, nb = [], 0
        for x in D:
            k = cle(x)
            q = [ag.ligne(e) for e in ag.evs(k)] + [_rdv(r) for r in ag.rdvs(k)] + ([_maj(t) for j, t in rappels if j == k][:4] if ty == "quoi" else [])
            a = ag.absent(k)
            nb += len(q) + (1 if a else 0)
            quand = f"{JO[x.weekday()].lower()}. {x.day}"
            L.append({"quand": quand, "quoi": _maj(ag.resume(k))})
            L += [{"quand": "", "quoi": y} for y in q]
        t = {"wk": "Ce week-end" if (D[0] - auj).days < 6 else "Le week-end prochain", "sem": "Cette semaine" if (D[0] - auj).days < 7 - auj.weekday() else "La semaine prochaine"}.get(d["facon"]) or (_maj(jour(D[0])) if len(D) == 1 else f"{_maj(jour(D[0]))} et la suite" if d["facon"] == "suite" else _maj(" et ".join(jour(x) for x in D[:3])))
        ess = t + (f" : {nb} chose{'s' if nb > 1 else ''} de prévu" if nb else " : rien de prévu") if ty == "quoi" else t
        return _rep(ess, "", L), None, None
    if ty == "garderie":
        D = d["D"] or [auj + dt.timedelta(days=i) for i in range(0, 14)]
        G = [x for x in D if not ag.absent(cle(x)) and ag.val(cle(x), "K") == "b" and ag.val(cle(x), "F") == "e"]
        if len(D) == 1:
            return _rep(f"{'Oui' if G else 'Non'}, {'garderie' if G else 'pas de garderie'} {jour(D[0])}{' matin' if G else ''}", _maj(ag.resume(cle(D[0])))), None, None
        return _rep("Garderie le matin : " + ", ".join(f"{JO[x.weekday()].lower()}. {x.day}" for x in G) if G else "Pas de garderie sur ces jours-là"), None, None
    if ty == "qui":
        D, p = d["D"][:7], d["p"]
        dit = lambda k: ("en vacances" if ag.conge(k, p) and not ag.absent(k) else ailleurs(ag.sejour(k)) if p == "F" and ag.sejour(k) and ag.val(k, p) != "e" and not ag.absent(k) else "tous absents" if ag.absent(k) else {"b": "au bureau", "t": "en télétravail", "w": "au boulot", "e": "à l'école"}.get(ag.val(k, p)) or ("en vacances" if p == "F" and ag.vacances(k) else "jour férié" if ag.ferie(k) else "à la maison" if p == "F" else "en repos"))
        nom = {"K": "toi", "A": ag.noms["A"], "F": ag.noms["F"]}[p]
        if len(D) == 1:
            return _rep(f"{_maj(jour(D[0]))}, {nom} {dit(cle(D[0]))}", "" if p == "K" else ""), None, None
        return _rep(_maj(nom), "", [{"quand": f"{JO[x.weekday()].lower()}. {x.day}", "quoi": _maj(dit(cle(x)))} for x in D]), None, None
    if ty == "recoit":
        E = [(x, e) for x in d["D"] for e in ag.evs(cle(x)) if e["t"] in "rv"]
        if not E:
            return _rep(f"Rien de noté {'ce week-end' if d['facon'] == 'wk' else jour(d['D'][0])}", "Dis « on reçoit 4 adultes et 2 enfants samedi soir » et je le note"), None, None
        x, e = E[0]
        return _rep(_maj(_moment_dit(ag, e, auj)), ". ".join(_maj(_moment_dit(ag, e, auj)) for x, e in E[1:])), None, None
    if ty == "prochains":
        E = sorted((e for e in ag.ev if e["t"] == "r" and e["j"] >= cle(auj)), key=lambda e: e["j"])
        return (_rep(_maj(_moment_dit(ag, E[0], auj)), "", [{"quand": "", "quoi": _maj(_moment_dit(ag, e, auj))} for e in E[1:5]]) if E else _rep("Aucune réception de notée")), None, None
    if ty == "retirer":
        E = d["E"]
        if not E:
            return _rep(f"Rien de noté {jour(d['D'][0])}"), None, None
        if len(E) > 1:
            return _rep("Laquelle j'enlève ?", "", (), [{"nom": ag.dire(e), "mot": "Enlever", "phrase": f"annule {'l absence' if e['t'] == 'a' else 'la reception' if e['t'] == 'r' else 'l invitation' if e['t'] == 'v' else 'la sortie'} de {JL[lit(e['j']).weekday()]}"} for e in E[:3]]), None, None
        return _rep("C'est enlevé", _maj(_moment_dit(ag, E[0], auj)), (), [ANNULER]), [{"c": "e" + E[0]["id"], "o": None}], None
    if ty == "noter":
        e = dict(d["e"])
        q = lit(e["j"])
        meme = next((x for x in ag.ev if x["t"] == e["t"] and x["j"] == e["j"] and (not e.get("h") or not x.get("h") or x["h"] == e["h"] or {x["h"], e["h"]} & {"midi", "soir"} and heure(x)[:2] >= "17" and heure(e)[:2] >= "17")), None)
        if meme:  # corrigé, pas noté deux fois : sa note et ce qu'il a validé restent
            e = dict(meme, **{k: v for k, v in e.items() if v not in ("", None)})
        o = dict({"k": "ev", "id": (meme or {}).get("id") or format(int(time.time() * 1000), "x")[-9:] + "p"}, **e)
        if meme and {k: v for k, v in meme.items()} == o:
            return _rep("C'est déjà noté", _maj(_moment_dit(ag, o, auj))), None, None
        return _rep(f"{'Corrigé' if meme else 'Noté'} : {_moment_dit(ag, o, auj)}", _suite_de(o, ag, n), (), [ANNULER]), [{"c": "e" + o["id"], "o": o}], None
    if ty.startswith("conges") or ty.startswith("sejour"):
        return _repondre_vacances(d, ag, n)
    if ty == "planning":
        p, v, L, dits = d["p"], d["v"], [], []
        nom = {"K": "toi", "A": ag.noms["A"], "F": ag.noms["F"]}[p]
        etat = {"b": "au bureau", "t": "en télétravail", "w": "au boulot", "e": "à l'école"}.get(v) or ("à la maison" if p == "F" else "en repos")
        if d.get("toujours"):
            s = list(ag.type[p])
            for x in d["D"]:
                s[x.weekday()] = v
            o = {"k": "type", **ag.type, p: "".join(s)}
            if o[p] == ag.type[p]:
                return _rep(f"C'est déjà le cas : {nom} {etat} le {JL[d['D'][0].weekday()]}"), None, None
            return _rep(f"Noté : {nom} {etat} tous les {' et '.join(JL[x.weekday()] + 's' for x in d['D'])}", "Pour toutes les semaines", (), [ANNULER]), [{"c": "type", "o": o}], None
        for x in d["D"]:
            k = cle(x)
            if ag.val(k, p) == v:
                continue
            o = _jour_exc(ag, k, sauf=p)
            if v == ag.prevu(k, p):
                o.pop(p, None)
            else:
                o[p] = v
            L.append({"c": "x" + k, "o": o if any(o.get(q) for q in "KAF") else None})
            dits.append(x)
        if not L:
            return _rep(f"C'est déjà prévu : {jour(d['D'][0])}, {nom} {etat}"), None, None
        sous = ""
        if p in "KF" and len(dits) == 1:
            k = cle(dits[0])
            K, F = v if p == "K" else ag.val(k, "K"), v if p == "F" else ag.val(k, "F")
            if F == "e" and ag.val(k, "F") == "e" and K != ag.val(k, "K"):
                sous = "Garderie le matin à prévoir" if K == "b" else "Plus besoin de la garderie le matin" if ag.val(k, "K") == "b" else ""
            elif p == "F" and v == "o" and K == "b" and ag.val(k, "A") == "w":
                sous = f"Vous travaillez tous les deux : {ag.noms['F']} à faire garder"
        return _rep(f"Noté : {' et '.join(jour(x) for x in dits) if len(dits) < 4 else f'du {dits[0].day} au {dits[-1].day} {MA[dits[-1].month - 1]}'}, {nom} {etat}", sous, (), [ANNULER]), L, None
    return None, None, None


def _jour_exc(ag, k, sauf=""):
    """La ligne d'un jour telle qu'elle est, sans marque de congé pour « sauf »."""
    a = ag.exc.get(k) or {}
    cg = "".join(p for p in str(a.get("cg") or "") if p not in sauf)
    return {"k": "exc", "j": k, **{q: w for q, w in a.items() if q in ("K", "A", "F") and w}, **({"cg": cg} if cg else {})}


def _repondre_vacances(d, ag, n):
    auj, ty, L = cle(n.date()), d["type"], []
    noms = lambda p: liste([{"K": "toi", "A": ag.noms["A"]}[x] for x in p])
    S = d.get("S") or []
    quand = liste([etendue(a, b) for a, b in S])
    if ty == "conges":
        x = [(p, ag.periodes(p, auj)) for p in d["p"]]
        if len(x) == 1:
            p, P = x[0]
            return _rep(f"{_maj(noms(p))} : {liste([etendue(a, b) for a, b in P[:4]])}" if P else f"Pas de vacances notées pour {noms(p)}"), None, None
        return _rep("Vos vacances", "", [{"quand": _maj(noms(p)), "quoi": liste([etendue(a, b) for a, b in P[:4]]) or "Rien de noté"} for p, P in x]), None, None
    if ty == "conges_qui":  # chaque bouton redit la phrase entière
        c = lambda nom, sujet: {"nom": nom, "mot": nom, "phrase": f"{sujet} en vacances {quand}"}
        return _rep("Les vacances de qui ?", _maj(quand), (), [c("Moi", "je suis"), c(ag.titres["A"], f"{ag.titres['A']} est"), c("Nous deux", f"{ag.titres['A']} et moi on est")]), None, None
    if ty in ("conges_oui", "conges_non"):
        J = sorted({a + dt.timedelta(days=i) for a, b in S for i in range((b - a).days + 1)})
        if len(J) > 40:  # une ligne par jour : les jours déjà libres s'en passent
            J = [x for x in J if any(ag.val(cle(x), p) != "o" or ag.conge(cle(x), p) for p in d["p"])]
        if len(J) > 40:
            return _rep("C'est trop long d'un coup", "Dis-le-moi en deux fois, un mois à la fois"), None, None
        for x in J:
            k = cle(x)
            if ag.ferie(k):
                continue
            o = _jour_exc(ag, k, sauf=d["p"])
            for p in d["p"]:
                if ty == "conges_oui":
                    o[p], o["cg"] = "o", "".join(q for q in "KA" if q == p or q in o.get("cg", ""))
                elif ag.conge(k, p):
                    o.pop(p, None)
            if {q: w for q, w in o.items() if w} == {q: w for q, w in (ag.exc.get(k) or {}).items() if q in ("k", "j", "K", "A", "F", "cg") and w} or not any(o.get(q) for q in "KAF") and not ag.exc.get(k):
                continue
            L.append({"c": "x" + k, "o": o if any(o.get(q) for q in "KAF") else None})
        if not L:
            return _rep(f"C'est déjà noté : {noms(d['p'])} en vacances {quand}" if ty == "conges_oui" else f"Pas de vacances notées pour {noms(d['p'])} {quand}"), None, None
        if ty == "conges_non":
            return _rep(f"C'est enlevé : plus de vacances pour {noms(d['p'])} {quand}", "Le planning habituel revient", (), [ANNULER]), L, None
        return _rep(f"Noté : {noms(d['p'])} en vacances {quand}", "", (), [ANNULER]), L, None
    if ty == "sejour_fini":
        if not d["E"]:
            return _rep(f"Rien de noté chez {d['q']}"), None, None
        s = d["E"][0]
        return _rep("C'est enlevé", _maj(f"les {ag.noms['F']} {ailleurs(s)} {etendue(lit(s['j']), lit(s.get('f') or s['j']))}"), (), [ANNULER]), [{"c": "s" + s["id"], "o": None}], None
    base = int(time.time() * 1000)
    for i, (a, b) in enumerate(S):
        s = next((s for s in ag.sej if plat(s["q"]) == plat(d["q"]) and s["j"] <= cle(b) and (s.get("f") or s["j"]) >= cle(a)), None)  # le même séjour, dates corrigées
        o = {"k": "sej", "id": (s or {}).get("id") or format(base + i, "x")[-9:] + "s", "j": cle(a), **({"f": cle(b)} if b > a else {}), "q": d["q"], **({"av": 1} if d.get("av") else {})}
        if s and {k: v for k, v in s.items() if k != "ok"} == o:
            continue
        L.append({"c": "s" + o["id"], "o": o})
    dit = f"les {ag.noms['F']} {ailleurs(d)} {quand}"
    if not L:
        return _rep(f"C'est déjà noté : {dit}"), None, None
    return _rep(f"Noté : {dit}", "", (), [ANNULER]), L, None


def _moment_dit(ag, e, auj):
    d = ag.detail(e)
    q, fin = moment(e, auj), ("minuit" if e["fi"] == "00:00" else e["fi"]) if e.get("fi") and not e.get("do") else ""
    if fin:  # « mardi de 08:00 à 16:00 », « demain jusqu'à 16:30 »
        q = q.replace(f" à {e['h']}", f" de {e['h']} à {fin}") if re.fullmatch(r"\d\d:\d\d", e.get("h") or "") else f"{q} jusqu'à {fin}"
    return f"{q}, {ag.dire(e)[:1].lower() + ag.dire(e)[1:]}" + (f" ({d})" if d else "")


def _rdv(r):
    return f"{r['deb'][11:16]}, {r.get('p') or 'rendez-vous'}" + (f" pour {r['q']}" if r.get("q") else "")


def _suite_de(e, ag, n):
    j = (lit(e["j"]) - n.date()).days
    if e["t"] == "r":
        return "Je te propose des recettes et le mode invité dans l'agenda" if j <= 2 else "J'y pense pour les recettes, et je t'en reparle 2 jours avant"
    if e["t"] == "a":
        return "Je te dirai ce qu'il faut prévoir avant"
    return "Je t'en reparle 2 jours avant" if j > 2 else ""


# ---------------------------------------------------------------- les recettes
def pour_les_recettes(ag, n):
    """Ce que les idées de dîners doivent savoir : les réceptions d'ici 10 jours et les soirs où on ne dîne pas à la maison."""
    auj, out = n.date(), {}
    R = [{"quand": quel(lit(e["j"]), auj) + {"midi": " midi", "soir": " soir"}.get(e.get("h") or "", f" {e['h']}" if e.get("h") else ""), "a_table": ag.table(e) or None, "dont_enfants": (e.get("e") or 0) + ag.petits if ag.table(e) else None,
          "note": e.get("n") or ""} for e in sorted(ag.ev, key=lambda e: e["j"]) if e["t"] == "r" and cle(auj) <= e["j"] <= cle(auj + dt.timedelta(days=10))]
    if R:
        out["receptions"] = R[:3]
    S = []
    for i in range(1, 9):
        k = cle(auj + dt.timedelta(days=i))
        if ag.absent(k) or any(e["t"] in "vs" and heure(e) >= "17:00" for e in ag.evs(k)):
            S.append(quel(lit(k), auj))
    if S:
        out["soirs_sans_diner_a_la_maison"] = S
    return out


def exemple_reception(ag, e, n):
    """La demande de recettes pour une réception, en une phrase."""
    t, q = ag.table(e), quel(lit(e["j"]), n.date())
    return f"On reçoit {q}{' midi' if e.get('h') == 'midi' else ''}" + (f", {t} à table" if t else "") + (f" dont {e['e'] + ag.petits} enfants" if e.get("e") else "") + (f". À savoir : {e['n']}" if e.get("n") else "") + ". Un plat facile à préparer d'avance pour ce nombre"
