"""0.36.0 — ce que la maison fait toute seule : « les volets se ferment à quelle heure ? », « le robot passe quand ? », « le chauffage reprend quand ? », « qu'est-ce qui se passe tout seul demain matin ? ».

Les horaires, les conditions et les noms viennent de la table privée de la maison (« seul », « chauffe »). Ici, seulement le moteur : il rapproche ces horaires des pauses et de l'état du moment."""
import datetime as dt
import re

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_H = r"(?:a quelle heure|vers quelle heure|quelle heure|quand(?: est ce qu(?:e|il))?|c est quand|dans combien de temps|jusqu a (?:quand|quelle heure))"
_AUTO = r"(?:tout(?:es?)? seule?s?|automatiquement|d elle meme|d eux memes|de lui meme|par elle meme|sans moi|en auto(?:matique)?)"
_VOLET = re.compile(r"\b(?:volets?|stores?)\b")
_FUTUR_VOLET = re.compile(r"\b(?:(?:se |s )?(?:ferment|fermeront|ferme|fermer|fermeront|ouvrent|ouvriront|ouvre|ouvrir|baissent|levent)|fermeture|ouverture)\b")
_ROBOT = re.compile(r"\b(?:robots?|aspirateurs?|menage)\b")
_FUTUR_ROBOT = re.compile(r"\b(?:passe|passent|passera|passeront|passer|part|partent|partira|demarre|demarrent|lance|lancent|vient|programmes?|prevus?|prochains? passages?|passages? (?:prevus?|automatiques?)|horaires?|planning)\b")
_CHAUFF = re.compile(r"\b(?:chauffage|clim)\b")
_FUTUR_CHAUFF = re.compile(r"\b(?:redemarre\w*|repren\w*|reprise|(?:se |s )?(?:r?allume\w*|relance\w*|remet\w*|coupe\w*|arrete\w*|eteint|eteindre|eteindra|declenche\w*)|repart\w*|revient|horaires?|planning)\b")
_POURQUOI = re.compile(r"\b(?:pourquoi|comment ca se fait|pour quelle raison|qu est ce qu il a|c est normal)\b")
_COUPE = re.compile(r"\b(?:coupe|coupee|eteint|eteinte|arrete|arretee|marche pas|tourne pas|fonctionne pas|allume pas|demarre pas|off|chauffe pas|froid)\b")
_SAPIN = re.compile(r"\b(?:sapin|guirlandes?)\b")
_VOITURE = re.compile(r"\b(?:recharge|charge)\b")
_GENERAL = re.compile(r"\b(?:qu est ce (?:qui|que)|quoi|c est quoi|quelles? (?:choses?|trucs?)|liste|dis moi ce)\b.*\b" + _AUTO + r"\b|\b(?:maison|skynet)\b.*\b(?:fait|fera|va faire|prevoit|a prevu)\b.*\b(?:quoi|" + _AUTO[3:-1] + r")\b|\bprogramme de la maison\b|\bqu est ce que la maison (?:fait|fera|va faire|a prevu|prevoit)\b|\bles automatismes (?:de |prevus?|du |de la )")
_QUESTION = re.compile(r"\b(?:" + _H[3:-1] + r"|est ce qu(?:e|il)|pourquoi|prevus?|prochains?|horaires?|planning|vont|va)\b|\?")
_PASSE = re.compile(r"\b(?:est passee?|sont passee?s|a tourne|ont tourne|a nettoye|ont nettoye|s est|se sont|hier|dernier passage|depuis)\b")
PETITS = set("a au aux ce ces c ca de du des d dans demain matin soir nuit midi journee aujourd hui apres en est et eux elle elles il ils je j la le les l leur lui ma mes me mon moi ne n nous on ou par pas pour pourquoi qu quand que quel quelle quelles quels qui quoi s se sa ses si son sont sur ta te tes toi ton tout toute tous toutes tu un une va vont vers y "
             "active actives actif actifs activee activees desactive desactives marchent heure heures seul seuls seule seules automatiquement automatique automatiques auto maison skynet prevu prevus prevue prevues prochain prochaine prochains passage passages normalement encore deja combien temps jusqu dis dit moi stp alors donc bien cette lundi mardi mercredi jeudi vendredi samedi dimanche week end "
             "volet volets store stores ferment fermer ferme fermeront fermeture ouvrent ouvrir ouvre ouvriront ouverture baissent levent bas haut etage robot robots aspirateur aspirateurs menage passe passent passera passeront passer part partent partira demarre demarrent lance lancent vient programme programmes horaire horaires planning "
             "chauffage clim redemarre redemarrer redemarrera reprend reprendra reprise reprendre allume allumer allumera rallume rallumer relance relancer remet remettre remettra coupe coupee couper coupera arrete arretee arreter arretera eteint eteinte eteindre eteindra repart repartir repartira revient declenche declencher marche tourne fonctionne froid fait normal raison comment sapin guirlande guirlandes "
             "mode couperait couperaient coupera couperont coupent reprendrait repartirait redemarrerait relancerait allumerait rallumerait arreterait eteindrait t deja toujours piece chambre salon bloque "
             "recharge charge voiture bmw pause chose choses truc trucs fera faire automatismes prevoit meme memes elle liste sans off chauffe a0".split())


def feries(a):
    """Les jours fériés français d'une année."""
    g = a % 19
    c, e = a // 100, a % 100
    h = (19 * g + c - c // 4 - (c - (c + 8) // 25 + 1) // 3 + 15) % 30
    k = (32 + 2 * (c % 4) + 2 * (e // 4) - h - e % 4) % 7
    m = (g + 11 * h + 22 * k) // 451
    p = dt.date(a, (h + k - 7 * m + 114) // 31, (h + k - 7 * m + 114) % 31 + 1)
    j = dt.timedelta
    return {dt.date(a, 1, 1), p + j(days=1), dt.date(a, 5, 1), dt.date(a, 5, 8), p + j(days=39), p + j(days=50), dt.date(a, 7, 14), dt.date(a, 8, 15), dt.date(a, 11, 1), dt.date(a, 11, 11), dt.date(a, 12, 25)}


def _hm(x, d, tz):
    return dt.datetime.combine(d, dt.time(int(x[:2]), int(x[3:5])), tz)


def heure(S, r, d):
    """(l'heure de ce passage le jour d, approximative ?) ou None."""
    h = r.get("h")
    if isinstance(h, list):
        h = h[d.weekday()]
    if not h:
        return None
    if h[0].isdigit():
        return _hm(h, d, S.tz), False
    m = re.match(r"(coucher|lever)\+(\d+)", h)
    s = S.q(S.a("soleil", "next_setting" if m[1] == "coucher" else "next_rising")) if m else None
    if not s:
        return None
    q = dt.datetime.combine(d, s.timetz()) + dt.timedelta(minutes=int(m[2]))  # le soleil bouge de 2 minutes par jour au plus : assez juste pour demain ou après-demain
    libre = d.weekday() > 4 or d in feries(d.year)
    ecole = not libre and d.weekday() != 2 and S.s("vacances") != "on"
    if r.get("min"):
        q = max(q, _hm(r["min"][1 if libre else 0], d, S.tz))
    if r.get("max"):
        q = min(q, _hm(r["max"][0 if ecole else 1], d, S.tz))
    q = q.replace(second=0, microsecond=0)
    if d == S.n.date() and q <= S.n and S.s("ferme") == ("off" if m[1] == "coucher" else "on") and (S.n - q).total_seconds() < 5 * 3600:  # la lumière tarde : la maison n'est pas encore passée en nuit (ou en jour)
        q = S.n + dt.timedelta(minutes=5)
    return q, True


def pause(S, r, q=None):
    """Ce qui empêche ce passage au moment q : ("", None) ; ("pause", fin) ; ("coupe", None)."""
    if r.get("b") and S.s(r["b"]) == "off":
        return "coupe", None
    a = r.get("a")
    p = (S.a("pauses", "paused") or {}).get(a)
    if p:
        f = S.q(p.get("resume_at"))
        if not f or q is None or q < f:
            return "pause", f
    elif a and S.s(a) == "off":
        return "coupe", None
    p = (S.a("pauses", "scheduled") or {}).get(a)
    if p and q is not None:
        x, f = S.q(p.get("disable_at")), S.q(p.get("resume_at"))
        if x and f and x <= q < f:
            return "pause", f
    return "", None


def prevus(S, a, b, sujets=None):
    """Ce que la maison fera seule entre deux moments : [{"q", "vers", "dit", "s", "k", "non", "fin"}], dans l'ordre."""
    out, d = [], a.date()
    while d <= b.date():
        for r in S.t.get("seul") or []:
            if sujets and r["s"] not in sujets or r.get("si") and S.s(r["si"][0]) not in r["si"][1]:
                continue
            if r.get("sij"):  # 0.44.0 : seulement certains jours EDF : [capteur du jour, capteur de demain, valeurs] ; au-delà, on ne sait pas
                k = (d - S.n.date()).days
                if k not in (0, 1) or S.s(r["sij"][k]) not in r["sij"][2]:
                    continue
            h = heure(S, r, d)
            if h and a <= h[0] < b:
                non, fin = pause(S, r, h[0])
                out.append({"q": h[0], "vers": h[1], "dit": r["dit"], "c": r.get("c") or r["dit"], "s": r["s"], "k": r["k"], "non": non, "fin": fin})
        d += dt.timedelta(days=1)
    return sorted(out, key=lambda x: x["q"])


def _periode(t, n):
    """(début, fin, comment le dire) de la période dite, ou les 24 heures qui viennent."""
    j0 = n.replace(hour=0, minute=0, second=0, microsecond=0)
    H, J = lambda k: dt.timedelta(hours=k), dt.timedelta(days=1)
    if re.search(r"\bdemain matin\b", t):
        return j0 + J, j0 + J + H(12), "demain matin"
    if re.search(r"\bdemain soir\b", t):
        return j0 + J + H(17), j0 + 2 * J, "demain soir"
    if re.search(r"\bdemain\b", t):
        return j0 + J, j0 + 2 * J, "demain"
    m = re.search(r"\b(" + "|".join(JOURS) + r")\b(?: (matin|soir))?", t)
    if m:
        d = j0 + J * ((JOURS.index(m[1]) - n.weekday()) % 7 or 7)
        return d + H(17 if m[2] == "soir" else 0), d + H(12 if m[2] == "matin" else 24), m[1] + (" " + m[2] if m[2] else "")
    if re.search(r"\bcette nuit\b", t):
        return max(n, j0 + H(21)) if n.hour > 5 else n, (j0 + J if n.hour > 5 else j0) + H(8), "cette nuit"
    if re.search(r"\bce soir\b", t):
        return n, j0 + J, "ce soir"
    if re.search(r"\baujourd hui\b|\bapres midi\b|\bce matin\b", t):
        return n, j0 + J, "aujourd'hui"
    return n, n + J, ""


def _quand(S, x):
    if x["vers"] and (x["q"] - S.n).total_seconds() <= 300:
        return "d'une minute à l'autre"
    return ("vers " if x["vers"] else "à ") + (S.h(x["q"]) if S.jour(x["q"]) == "aujourd'hui" else f"{x['q']:%H:%M} {S.jour(x['q'])}")


def _jusqua(S, f):
    if not f:
        return "en pause"
    j = S.jour(f)
    return "en pause jusqu'à " + (f"{f:%H:%M}" if j == "aujourd'hui" else f"{j} {f:%H:%M}")


def parle(t):
    """Vrai : la phrase demande peut-être ce que la maison fera seule (sans rien lire de la maison)."""
    if len(t.split()) > 16:
        return False
    if _GENERAL.search(t):
        return True
    if _CHAUFF.search(t) and _POURQUOI.search(t) and _COUPE.search(t):
        return True
    if _PASSE.search(t) or not (_QUESTION.search(t) or re.search(r"\b" + _AUTO + r"\b|\bauto(?:matiques?)?\b", t)):
        return False
    return bool(_VOLET.search(t) and (_FUTUR_VOLET.search(t) or re.search(r"\bauto(?:matiques?)?\b", t)) or _ROBOT.search(t) and _FUTUR_ROBOT.search(t) or _CHAUFF.search(t) and _FUTUR_CHAUFF.search(t)
                or _SAPIN.search(t) and _FUTUR_CHAUFF.search(t) or _VOITURE.search(t) and re.search(r"\b(?:reprend\w*|redemarre\w*|se coupe|s arrete|se remet\w*|se met en pause)\b", t))


def repondre(S, t):
    """La réponse, ou None si un mot n'est pas expliqué ou si la table ne sait pas."""
    if not S.t.get("seul") or [m for m in t.split() if m not in PETITS and not m.isdigit()]:
        return None
    n = S.n
    a, b, dit = _periode(t, n)
    if _GENERAL.search(t):
        L = [x for x in prevus(S, a, b) if not x["non"]]
        non = sorted({x["s"] for x in prevus(S, a, b) if x["non"]})
        if not L:
            return {"ess": f"Rien de prévu {dit or 'dans les 24 heures'}", "sous": ""}
        sous = ("En pause : " + ", ".join(non)) if non else ""
        if len(L) > 8:  # une ligne par sujet : « Robots : couloir 06:00, salle de bain 19:00 »
            P = {}
            for x in L:
                if any(x["k"] == y["k"] for y in L[:L.index(x)]):
                    continue
                P.setdefault(x["s"], []).append(f"{x['c']} {'vers ' if x['vers'] else ''}{x['q']:%H:%M}")
            return {"ess": f"Ce que la maison fait seule{' ' + dit if dit else ''}", "sous": sous, "lignes": [{"quand": "", "quoi": f"{ {'voiture': 'Recharge'}.get(k, k[:1].upper() + k[1:]) } : {', '.join(dict.fromkeys(v))}", "geste": ""} for k, v in P.items()]}
        return {"ess": f"{len(L)} choses prévues {dit or 'dans les 24 heures'}" if len(L) > 1 else "Une seule chose prévue", "sous": sous,
                "lignes": [{"quand": ("" if S.jour(x["q"]) == "aujourd'hui" or dit else S.jour(x["q"]) + " ") + ("vers " if x["vers"] else "") + f"{x['q']:%H:%M}", "quoi": x["dit"][:1].upper() + x["dit"][1:], "geste": ""} for x in L[:12]]}
    if _VOLET.search(t):
        return _volets(S, t, a, b, dit)
    if _CHAUFF.search(t):
        return _chauffage(S, t)
    sujet = "robots" if _ROBOT.search(t) else "sapin" if _SAPIN.search(t) else "voiture"
    L = prevus(S, a if dit else n, b if dit else n + dt.timedelta(days=2), (sujet,))
    if sujet == "robots":
        return _robots(S, L, dit)
    if sujet == "sapin":
        on = re.search(r"\b(?:allume\w*|reprend\w*|repart\w*|declenche\w*|rallume\w*)\b", t)
        L = [x for x in L if ("allume" in x["dit"]) == bool(on)]
    elif re.search(r"\b(?:reprend\w*|redemarre\w*|se remet\w*)\b", t):
        L = [x for x in L if "reprend" in x["dit"]]
    else:
        L = [x for x in L if "reprend" not in x["dit"]]
    L = [x for x in L if not x["non"]]
    return {"ess": f"{L[0]['dit'][:1].upper() + L[0]['dit'][1:]} {_quand(S, L[0])}", "sous": ""} if L else None


def _volets(S, t, a, b, dit):
    ouvre = bool(re.search(r"\b(?:ouvr\w*|ouverture|levent)\b", t))
    ferme = bool(re.search(r"\b(?:ferm\w*|baissent)\b", t))
    if not ouvre and not ferme:  # « les volets auto sont activés ? »
        R = [r for r in S.t["seul"] if r["s"] == "volets"]
        non, fin = pause(S, R[0], S.n) if R else ("", None)
        x = next((x for x in prevus(S, S.n, S.n + dt.timedelta(days=1), ("volets",)) if not x["non"]), None)
        if non:
            return {"ess": "Les volets automatiques sont " + (_jusqua(S, fin) if non == "pause" else "arrêtés"), "sous": "", "l": "auto:volets:" + ("off" if non == "coupe" else "j0")}
        return {"ess": "Oui, les volets automatiques sont actifs", "sous": f"{x['dit'][:1].upper() + x['dit'][1:]} {_quand(S, x)}" if x else ""}
    L = [x for x in prevus(S, a if dit else S.n, b if dit else S.n + dt.timedelta(days=2), ("volets",)) if ("ouvr" in x["dit"]) == (ouvre and not ferme or ouvre and not re.search(r"\bferm\w*\b", t))]
    if not L:
        return None
    x = L[0]
    sens = "s'ouvriront" if "ouvr" in x["dit"] else "se fermeront"
    j = S.jour(x["q"])
    if x["non"]:
        return {"ess": f"Les volets ne {sens} pas seuls" + ("" if j == "aujourd'hui" else " " + j), "sous": "Les volets automatiques sont " + (_jusqua(S, x["fin"]) if x["non"] == "pause" else "arrêtés"), "l": "auto:volets:" + ("off" if x["non"] == "coupe" else "j0")}
    soir = "ferm" in x["dit"]
    d = (x["q"].date() - S.n.date()).days
    ph = (f"Ne ferme pas les volets {'ce soir' if d == 0 else 'demain soir'}" if soir else f"N'ouvre pas les volets {'demain matin' if d == 1 else 'ce matin'}") if d in (0, 1) else ""
    return {"ess": f"{x['dit'][:1].upper() + x['dit'][1:]} {_quand(S, x)}", "sous": "Quand les caméras voient la nuit" if soir else "Quand il fait jour", "choix": [ph] if ph else None}


def _robots(S, L, dit):
    ok = [x for x in L if not x["non"]]
    non = [x for x in L if x["non"]]
    if not ok:
        f = max((x["fin"] for x in non if x["fin"]), default=None)
        return {"ess": f"Aucun passage prévu {dit}".strip(), "sous": "Les robots sont " + _jusqua(S, f) if f else "", **({"l": "auto:robots:j0"} if f else {})} if non or dit else None
    R = [r for r in S.t["seul"] if r["s"] == "robots" and not r.get("h")]
    libre = next((r["dit"] for r in R if not pause(S, r, S.n)[0]), "")
    ph = "Pas d'aspirateur " + (dit if dit and dit not in ("cette nuit", "aujourd'hui") else "ce soir" if S.jour(ok[0]["q"]) == "aujourd'hui" and ok[0]["q"].hour >= 17 else "demain" if S.jour(ok[0]["q"]) == "demain" else "aujourd'hui")
    vu, lignes = set(), []
    for x in ok[:8]:
        if (x["k"], x["q"].date()) not in vu and (dit or x["k"] not in {k for k, _ in vu}):
            vu.add((x["k"], x["q"].date()))
            lignes.append({"quand": ("" if S.jour(x["q"]) == "aujourd'hui" or dit else S.jour(x["q"]) + " ") + f"{x['q']:%H:%M}", "quoi": x["dit"][:1].upper() + x["dit"][1:], "geste": ""})
    un = ok[0]
    return {"ess": f"{un['dit'][:1].upper() + un['dit'][1:]} {_quand(S, un)}" if len(lignes) < 2 else f"{len(lignes)} passages {dit}" if dit else f"Prochain passage {_quand(S, un)}", "sous": (libre[:1].upper() + libre[1:]) if libre else "", "lignes": lignes if len(lignes) > 1 else [], "choix": [ph]}


def seuils(S, C):
    """Ce qui fait couper le mode auto en ce moment : [(lieu, degrés)], et vrai si c'est à cause du soleil prévu."""
    x = C.get("soleil") or {}
    if x and S.s(x["e"]) == "on" and _hm(x["h"][0], S.n.date(), S.tz) <= S.n < _hm(x["h"][1], S.n.date(), S.tz):
        return x["haut"], True
    return C.get("haut") or [], False


def _coupera(S, C, ordre, temp, lieu, nb, en_h, suivant, horaire):
    """« Le mode auto couperait le chauffage ? », « pourquoi il ne se coupe pas ? » : la pièce qui bloque, puis la règle."""
    haut, soleil = seuils(S, C)
    regle = "Il coupe à " + " et ".join(f"{b}° {lieu(i)[0]}" for i, b in haut) + (", avec le soleil prévu" if soleil else "")
    tard = f"Au plus tard {en_h(suivant)}, heures pleines" if suivant and S.s("invite") != "on" else ""
    if S.s("chauffage_main") == "on" and horaire:
        return {"ess": f"Pas avant {en_h(horaire).removeprefix('à ')}, il est réglé à la main", "sous": regle, "l": "chauffage::"}
    if S.s("chauffage_auto") == "off":
        return {"ess": "Non, le mode auto est arrêté", "sous": "Dis « remets le chauffage en automatique »", "l": "chauffage::"}
    f = C.get("force") or {}
    fin = next((_hm(b, S.n.date(), S.tz) for a, b, jours in f.get("h") or [] if S.n.weekday() in jours and _hm(a, S.n.date(), S.tz) <= S.n < _hm(b, S.n.date(), S.tz)), None)
    if fin and ordre == f.get("ordre"):
        return {"ess": f"Pas avant {fin:%H:%M}, il monte à 22° exprès", "sous": "Pour passer les heures pleines au chaud", "l": "chauffage::"}
    froid = [(i, b) for i, b in haut if temp(i) is not None and temp(i) < b]
    if not froid:
        return {"ess": "D'ici quelques minutes, il fait assez chaud", "sous": regle, "l": "chauffage::"}
    return {"ess": "Pas encore, il fait " + " et ".join(f"{nb(temp(i))}° {lieu(i)[0]}" for i, _ in froid), "sous": "\n".join(x for x in (regle, tard) if x), "l": "chauffage::"}


def regles_chauffage(S):
    """Les seuils du mode auto, en clair, pour Claude."""
    from savoir import nb
    C = S.t.get("chauffe") or {}
    if not C:
        return ""
    nom = lambda i: (S.t.get("lieux") or [])[i][0]
    t = lambda i: S.f((S.t.get("lieux") or [])[i][2])
    haut, soleil = seuils(S, C)
    L = ["il s'allume à 21° sous " + " ou ".join(f"{b}° {nom(i)}" for i, b in C.get("bas") or []), "il se coupe quand il fait " + " et ".join(f"{b}° {nom(i)}" for i, b in haut) + (" (soleil prévu cet après-midi)" if soleil else "") + ", les deux à la fois"]
    bl = [f"{nb(t(i))}° {nom(i)}" for i, b in haut if t(i) is not None and t(i) < b]
    L.append("ce qui l'empêche de se couper en ce moment : " + " et ".join(bl) if bl else "en ce moment il fait assez chaud pour qu'il se coupe ou reste coupé")
    L.append("heures pleines, coupé : " + ", ".join(f"{a} à {b}" for a, b in C.get("pleines") or []))
    L += list(C.get("dire") or [])
    return " ; ".join(L)


def _chauffage(S, t):
    """« pourquoi le chauffage est coupé ? », « il reprend quand ? », « il se coupe quand ? »"""
    C, n = S.t.get("chauffe") or {}, S.n
    if not C:
        return None
    ordre = S.s("chauffage")
    marche = ordre not in (None, "off")
    veut_coupe = bool(re.search(r"\b(?:se coupe\w*|s arrete\w*|s etei\w*|couper\w+|arreter\w+|eteindr\w+)\b", t)) and not _POURQUOI.search(t)
    pourquoi = bool(_POURQUOI.search(t))
    lieu = lambda i: (S.t.get("lieux") or [])[i]
    temp = lambda i: S.f(lieu(i)[2])
    from savoir import nb  # la façon de dire un nombre est celle du savoir
    dites = " et ".join(f"{nb(temp(i))}° {lieu(i)[0]}" for i, _ in C.get("bas") or [] if temp(i) is not None)
    dans = next(((x, y) for x, y in ((_hm(u, n.date(), S.tz), _hm(v, n.date(), S.tz)) for u, v in C.get("pleines") or []) if x <= n < y), None)
    suivant = min((h for d in (0, 1) for u, v in C.get("pleines") or [] for h in (_hm(u, n.date() + dt.timedelta(days=d), S.tz),) if h > n), default=None)
    horaire = min((h for d in (0, 1) for u in C.get("horaires") or [] for h in (_hm(u, n.date() + dt.timedelta(days=d), S.tz),) if h > n), default=None)
    en_h = lambda q: ("à " if S.jour(q) == "aujourd'hui" else S.jour(q) + " à ") + f"{q:%H:%M}"
    if marche and (veut_coupe or pourquoi and re.search(r"\bpas\b", t)):  # 0.44.0 : quand il coupera, et quelle pièce l'en empêche
        return _coupera(S, C, ordre, temp, lieu, nb, en_h, suivant, horaire)
    if marche:
        if pourquoi:  # « pourquoi le chauffage est coupé ? » alors qu'il tourne
            return {"ess": f"Il tourne, à {S.ORDRES.get(ordre, '')}".rstrip(", à "), "sous": dites, "l": "chauffage::"}
        haut = " et ".join(f"{b}° {lieu(i)[0]}" for i, b in C.get("haut") or [])
        return {"ess": f"Il tourne déjà, à {S.ORDRES.get(ordre, '')}".rstrip(", à "), "sous": f"Il se coupe quand il fait {haut}" + (f". Heures pleines {en_h(suivant)}" if suivant else ""), "l": "chauffage::"}
    if veut_coupe:
        return {"ess": "Il est déjà coupé", "sous": dites, "l": "chauffage::"}
    r = next((r for r in S.t["seul"] if r["s"] == "chauffage"), {})
    p = (S.a("pauses", "paused") or {}).get(C.get("auto"))
    if p:
        f = S.q(p.get("resume_at"))
        return {"ess": f"Il est {_jusqua(S, f)}", "sous": dites, "l": "auto:chauffage:j0"}
    if S.s("chauffage_auto") == "off" or C.get("auto") and S.s(C["auto"]) == "off":
        return {"ess": "Le chauffage automatique est arrêté", "sous": "Dis « remets le chauffage en automatique »", "l": "chauffage::"}
    if dans and S.s("invite") != "on":
        return {"ess": f"Heures pleines : il reprend à {dans[1]:%H:%M}" if pourquoi else f"À {dans[1]:%H:%M}, fin des heures pleines", "sous": "S'il fait assez chaud, il attendra. " + dites if dites else "", "l": "chauffage::"}
    if S.s("chauffage_main") == "on" and horaire:
        return {"ess": ("Arrêté à la main, " if pourquoi else "") + (f"il reprend {en_h(horaire)}" if pourquoi else en_h(horaire)[:1].upper() + en_h(horaire)[1:]), "sous": ("" if pourquoi else "Il a été arrêté à la main. ") + dites, "l": "chauffage::"}
    bas = " ou ".join(f"{b}° {lieu(i)[0]}" for i, b in C.get("bas") or [])
    assez = all(temp(i) is None or temp(i) >= b for i, b in C.get("bas") or [])
    if assez and dites:
        return {"ess": f"Il fait assez chaud : {dites}" if pourquoi else f"Quand il fera moins de {bas}", "sous": f"Il repart sous {bas}" if pourquoi else f"{dites} en ce moment", "l": "chauffage::"}
    return None
