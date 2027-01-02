"""0.84.0 : les mises à jour de Home Assistant et de ses modules.

La règle de la maison : on attend 7 jours après la sortie d'une version, sauf si elle corrige une faille. Home Assistant dit qu'une version existe, jamais son âge.
Ici : la date de sortie et les notes sont lues sur GitHub (sans compte, une fois par version), et deux choses en sortent :
- « prêtes » : 7 jours passés. Une tuile le dimanche, seulement s'il y a du nouveau depuis la dernière ;
- « sécurité » : l'auteur écrit qu'une faille est corrigée. Une tuile orange le jour même.
Aucune notification.
Une version qui sort avant que la précédente ait 7 jours ne remet pas tout à zéro : la plus récente qui a 7 jours est proposée. Rien n'est jamais installé ici."""
import datetime as dt
import json
import re
import urllib.error
import urllib.request

ATTENTE = dt.timedelta(days=7)
JOUR, HEURE = 6, 11  # le dimanche, à partir de 11 h
API = "https://api.github.com/repos/"
# des mots qui ne se disent que d'une faille : « security camera » ou « alarm panel security code » n'en font pas partie
FAILLE = re.compile(r"\bGHSA(?:-[0-9a-z]{4}){3}\b|\bCVE-\d{4}-\d{3,}|\bsecurity[ -](?:issue|fix|fixes|flaw|update|advisory|advisories|vulnerabilit|patch|hole|release|problem)|\bvulnerabilit|\bvulnerable\b|\bfaille|\b(?:correctif|probleme|mise a jour) de securite", re.I)
SURE = re.compile(r"\bGHSA-|\bCVE-\d|\bvulnerab", re.I)
TITRE = re.compile(r"^\W*(?:security|securite)\W*$", re.I)  # une rubrique « Security » à elle seule
ROBOT = re.compile(r"dependabot|renovate|\bbump\b|\bdeps\b", re.I)  # la ligne d'un robot parle d'une bibliothèque, pas du module, sauf si elle nomme une faille
NON = re.compile(r"\b(?:no|not|non|without|aucune?|pas|sans)\b[^.;:]{0,25}$", re.I)
ABSENT = dt.timedelta(days=2)  # un module qui redémarre ne s'oublie pas ; retiré pour de bon, si
CONNUS = {"update.home_assistant_core_update": "home-assistant/core", "update.home_assistant_operating_system_update": "home-assistant/operating-system"}  # leur alerte de sécurité existe déjà dans la maison
A_NOUS = re.compile(r"skynet|skyshield|skyos", re.I)
VIDES = {"home", "assistant", "mise", "jour", "update", "app", "module", "card", "integration", "the", "with", "manage", "server"}
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def nu(v):
    return re.sub(r"^[vV](?=\d)", "", str(v or "").strip())


def _sans(t):
    return str(t or "").translate(str.maketrans("éèêëàâîïôûùç", "eeeeaaiiouuc"))


def nom(e, a):
    n = str(a.get("friendly_name") or a.get("title") or e)
    n = re.split(r"\s+[—–|]\s+", n)[0]
    return re.sub(r"\s*(?:Mise à jour|Update|Micrologiciel|Firmware)\s*$", "", n, flags=re.I).strip()[:40] or e


def faille(t):
    for l in _sans(t).splitlines():
        m = FAILLE.search(l)
        if TITRE.match(l) or m and not NON.search(l[:m.start()]) and (SURE.search(l) or not ROBOT.search(l)):
            return True
    return False


def _date(v):
    try:
        d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d


def github(chemin):
    r = urllib.request.Request(API + chemin, headers={"User-Agent": "maison (usage personnel)", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(r, timeout=8) as x:
        return json.loads(x.read(6_000_000))


def chercher(e, a, lire):
    """Les versions après celle installée, la plus récente d'abord : [{v, le, sec}]. Vide = on ne sait pas dater, la date où la maison l'a vue servira."""
    neuve, url = str(a.get("latest_version") or ""), str(a.get("release_url") or "")
    if re.fullmatch(r"20\d\d-\d\d-\d\d", neuve):  # un micrologiciel daté
        return [{"v": neuve, "le": neuve + "T00:00:00+00:00", "sec": 0}]
    m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+?)(?:\.git)?(?:/|$)", url)
    depot = CONNUS.get(e) or (m and m[1])
    if not depot:
        return []
    if re.fullmatch(r"[0-9a-f]{7,40}", neuve):  # pas de version, un envoi
        c = (lire(f"{depot}/commits/{neuve}") or {}).get("commit") or {}
        d = (c.get("committer") or {}).get("date")
        return [{"v": neuve, "le": d, "sec": int(faille(c.get("message")))}] if _date(d) else []
    L = lire(f"{depot}/releases?per_page=100") or []
    if not any(nu(r.get("tag_name")) == nu(neuve) for r in L):  # des dizaines d'essais publiés après elle
        L.append(lire(f"{depot}/releases/tags/{neuve}") or {})
    L = [r for r in L if _date(r.get("published_at")) and not r.get("draft")]
    L.sort(key=lambda r: _date(r["published_at"]), reverse=True)
    ici = next((r for r in L if nu(r.get("tag_name")) == nu(a.get("installed_version"))), None)
    haut = next((r for r in L if nu(r.get("tag_name")) == nu(neuve)), None)
    if not haut:
        return []
    R = []
    for r in L:
        d = _date(r["published_at"])
        if r is not haut and (r.get("prerelease") or d > _date(haut["published_at"])) or ici and d <= _date(ici["published_at"]):
            continue
        R.append({"v": nu(r["tag_name"]), "le": r["published_at"], "sec": int(e not in CONNUS and faille((r.get("name") or "") + "\n" + (r.get("body") or "")))})
        if not ici:  # version installée introuvable : seulement la dernière, pour ne pas ressortir de vieilles failles
            break
    return R[:15]


def relire(etats, garde, n, lire=github):
    """garde : {entité: {cle, vu, L}}. L = None : pas encore lu. Rend (garde, panne) ; GitHub n'est lu que pour une version pas encore connue."""
    G, panne, vus = {}, "", {s.get("entity_id"): s.get("state") for s in etats}
    for s in etats:
        e, a = s.get("entity_id") or "", s.get("attributes") or {}
        if not e.startswith("update.") or s.get("state") != "on" or A_NOUS.search(e) or not a.get("latest_version"):
            continue
        cle = f"{a.get('installed_version')}>{a['latest_version']}"
        g = garde.get(e) or {}
        if g.get("cle") != cle:
            g = {"cle": cle, "vu": n.isoformat(timespec="seconds"), "L": None}
        g = {k: g[k] for k in ("cle", "vu", "L")}
        if g["L"] is None and not panne:
            try:
                g["L"] = chercher(e, a, lire)
            except urllib.error.HTTPError as ex:
                if ex.code == 404:
                    g["L"] = []
                else:  # trop de demandes, GitHub en panne : au prochain tour
                    panne = f"code {ex.code}"
            except Exception as ex:  # pas d'Internet : on n'insiste pas pour les suivantes, la boucle attend
                panne = type(ex).__name__
        G[e] = dict(g, n=nom(e, a), fw=int(a.get("device_class") == "firmware"), v=nu(a["latest_version"]), de=nu(a.get("installed_version")))
    for e, g in garde.items():
        if e not in G and vus.get(e) not in ("off", "on"):
            d = g.get("abs") or n.isoformat(timespec="seconds")
            if n - _date(d) < ABSENT:
                G[e] = dict(g, abs=d)
    return G, panne


def _pareil(a, b):
    m = lambda x: {w for w in re.findall(r"[a-z0-9]{3,}", _sans(x).lower())} - VIDES
    return a["v"] == b["v"] and a["de"] == b["de"] and bool(m(a["n"]) & m(b["n"]))


def trier(G, n):
    """Ce que la maison sait dire : prêtes, en attente (avec leur date), sécurité."""
    P, A, S, faits = [], [], [], []
    for e, g in sorted(G.items(), key=lambda x: (not x[1].get("L"), x[1]["n"].lower())):  # celle qui a une date d'abord : l'app et le module d'un même outil ne font qu'une ligne
        if any(_pareil(g, f) for f in faits):
            continue
        faits.append(g)
        L = g.get("L") or [{"v": g["v"], "le": g["vu"], "sec": 0}]
        x = {"n": g["n"], "de": g["de"], **({"fw": 1} if g["fw"] else {} if g.get("L") else {"nl": 1})}  # nl : notes pas lues, donc rien n'est dit sur les failles
        if any(v["sec"] for v in L):
            S.append(dict(x, v=L[0]["v"], le=_date(L[0]["le"]).date().isoformat()))
            continue
        murs = [v for v in L if n - _date(v["le"]) >= ATTENTE]
        if murs:
            P.append(dict(x, v=murs[0]["v"], j=(n - _date(murs[0]["le"])).days, **({"trop": L[0]["v"]} if murs[0] is not L[0] else {})))
        else:
            J = [(_date(v["le"]).astimezone(n.tzinfo) + ATTENTE).date().isoformat() for v in L]
            A.append(dict(x, v=L[J.index(min(J))]["v"], pret=min(J)))  # la première à avoir 7 jours ; deux le même jour : la dernière des deux
    return {"pretes": P, "attente": sorted(A, key=lambda x: (x["pret"], x["n"].lower())), "securite": S}


def _liste(L):
    return L[0] if len(L) == 1 else ", ".join(L[:-1]) + " et " + L[-1] if L else ""


def dimanche(av, x, n):
    """Le lot montré en tuile : ce qui est prêt le dimanche à 11 h, seulement s'il y a du nouveau. av et le retour : {dim, le, c, dits}. Une app éteinte ce jour-là se rattrape après."""
    h = (n - dt.timedelta(hours=HEURE)).date()
    d = h - dt.timedelta(days=(h.weekday() - JOUR) % 7)
    if av.get("dim") and av["dim"] >= d.isoformat():
        return av
    P, dits = [f"{y['n']} {y['v']}" for y in x["pretes"] if not y.get("fw")], av.get("dits") or []
    if not av.get("dim") and d != n.date():  # premier jour : on attend dimanche
        return {"dim": d.isoformat(), "dits": []}
    neuf = {"le": n.date().isoformat(), "c": P} if any(k not in dits for k in P) else {k: av[k] for k in ("le", "c") if k in av}
    return dict(neuf, dim=d.isoformat(), dits=([k for k in dits if k not in P] + P)[-80:])


def dite(y):
    """« Lampe 1.2 » ; un envoi sans version (85895ce) ne dit rien à personne."""
    return y["n"] if re.fullmatch(r"(?=.*[a-f])[0-9a-f]{7,40}", y["v"]) else f"{y['n']} {y['v']}"


def jour(iso, n):
    d = dt.date.fromisoformat(iso)
    k = (d - n.date()).days
    return "demain" if k == 1 else "aujourd'hui" if k <= 0 else f"{JOURS[d.weekday()]} {d.day}" + ("er" if d.day == 1 else "")


def phrase(a, n):
    """La réponse à « des mises à jour ? », d'après le capteur."""
    S, P, A = ([y for y in a.get(k) or [] if isinstance(y, dict)] for k in ("securite", "pretes", "attente"))
    FW, P = [y for y in P if y.get("fw")], [y for y in P if not y.get("fw")]
    if not (S or P or A or FW):
        return {"ess": "Tout est à jour", "infos": []}
    pl = lambda k, s, p: s if k == 1 else p
    ess = (f"{pl(len(S), 'Une mise à jour', str(len(S)) + ' mises à jour')} de sécurité à faire" if S else f"{len(P)} {pl(len(P), 'mise à jour prête', 'mises à jour prêtes')}" if P else "Rien à installer pour l'instant")
    nl = [y["n"] for y in P + A if y.get("nl")]
    I = ["Son auteur annonce une faille corrigée, on n'attend pas 7 jours" if len(S) == 1 else "Leurs auteurs annoncent des failles corrigées, on n'attend pas 7 jours"] if S else []
    I += [f"Notes pas lues, donc pas vérifié : {_liste(nl[:3])}"] if nl else []
    I += ["Dites-le à Claude quand vous voulez les faire"] if P and not S else ["On attend 7 jours après la sortie"] if A and not S else []
    Q = [("Maintenant", dite(y)) for y in S] + [("Prête", dite(y) + (f" (la {y['trop']} est trop récente)" if y.get("trop") else "")) for y in P]
    Q += [(maj(jour(y["pret"], n)), dite(y)) for y in A] + [("Prête", f"{y['n']}, seulement devant l'appareil") for y in FW]
    return {"ess": ess, "infos": I, "lignes": [{"quand": a, "quoi": b} for a, b in Q[:14]]}


def maj(t):
    return t[:1].upper() + t[1:]
