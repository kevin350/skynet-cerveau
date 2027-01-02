"""0.68.0 — la suite du robot : « et après, l'entrée », « nettoie la cuisine quand il aura fini », ou une pièce demandée alors qu'il est déjà en route.

0.77.0 : la file d'attente est dans la maison, une par robot, la même pour les boutons, la voix, les passages automatiques et lui (script.robots_file, todo.robots_file). C'est elle qui fait partir la suite.
Ici : lire la phrase, dire où ça se place, donner la ligne à la maison, lire la file. Rien n'est lancé ni gardé dans ce fichier. Les pièces et les robots viennent de la table de la maison."""
import datetime as dt
import json
import re
import time

import savoir
from savoir import plat

LISTE = "todo.robots_file"
MODES = {"aspire": "aspiration", "nettoyage intense de": "approfondi"}
VERBES = {"aspiration": "aspire", "approfondi": "nettoyage intense de"}
ORDRES = 5           # la maison fait au plus tant d'ordres pour une phrase

_IL = r"(?:(?:le |l )?(?:robots?|aspirateur|menage|nettoyage)(?: (?:du|d en) (?:bas|haut)| de l etage| du rdc)?|il|ils|c|ca|ce)"
_QUAND = re.compile(r"[\s,]*\b(?:(?:quand|des que?|une fois que?|lorsqu?e?|apres que?) " + _IL + r" (?:(?:l |en )?(?:aura|auront|a|ont|est|sera|seront)(?: bien)? )?(?:fini|finie|finis|termine|terminee|termines|finit|finira|rentre|libre|revenu|fait)(?: (?:la|le|les|sa|son|ses|de|du|cette|l) \w+(?: \w+)?)?"
                    r"|une fois (?:le |l )?(?:robot|aspirateur|menage|nettoyage|ca) (?:fini|termine|rentre)|(?:juste )?apres (?:le |l |son )?(?:robot|aspirateur|menage|passage|nettoyage)(?: du robot)?|a la suite(?: du robot)?)\b")
_ET = re.compile(r"^(?:(?:ok|bon|et|puis|alors|skynet) )*(?:juste )?(?:apres|ensuite|a la suite|derriere|dans la foulee)\b ?(?:tu (?:peux |me )?|il (?:peut |faut |faudra )?|qu il )?|[\s,]*\b(?:juste apres|ensuite|a la suite|derriere|dans la foulee)$")
_PIECE = re.compile(r"^(?:(?:et|puis|ok|bon|alors) )*apres (?:la |le |les |l )[a-z ]{3,40}? (?=(?:fais|fait|nettoi\w+|aspire|passe|lave|tu fais)\b)")
VERBE = re.compile(r"\b(aspir\w*|nettoi\w*|nettoy\w*|lav\w*|serpilliere)\b")
_VIDES = set("aspire aspirer aspires aspirez aspirateur passe passer fais faire fait lance lancer nettoie nettoies nettoyer nettoyez nettoyage nettoye lave laver laves lavage un une coup de du des d le la les l dans et aussi puis en mode au a robot intense approfondi profondeur fond turbo serpilliere mets moi stp toute tout tous "
             "nouveau nouvelle repasse repasser refais refaire prevoir prevois prevoit passage programme programmer rdc bas haut etage "
             "rajoute ajoute rajouter ajouter y encore il faut faudra peut peux tu que qu piece pieces chambre normal normale uniquement seulement simple simplement aspiration seule classique".split())

# 0.75.0 : plusieurs étapes dans une phrase, chacune avec son mode : « l'entrée en nettoyage normal, et après en aspirateur seul le salon et la cuisine »
_FIN = re.compile(r"[\s,.;:!?]*\b(?:(?:des |d'autres )?questions?|(?:c'est |est-ce )?(?:bon|ok|clair|compris)(?: pour toi)?|tu as compris|d'accord)\s*[?.!]*\s*$", re.I)
_QUI = r"(?:le |l )?(?:robots?|aspirateur)(?: (?:du|d en) (?:bas|haut)| de l etage| du rdc)?"
_DOIT = re.compile(r"\b(?:" + _QUI + r" )?(?:il |qu il )?(?:devra|devrait|doit|pourra|faudra|faut|faudrait)(?: qu il| que le robot)?(?: (?:me )?(?:faire|fasse))?\b")
_RACONTE = re.compile(r"\b(?:" + _QUI + r"|il) (?:il )?(?:nettoie|aspire|lave|fait|passe|va|a|est)\b")
_PUIS = re.compile(r"\b(?:(?:et|puis|ensuite) )*(?:apres|ensuite|puis|derriere|dans la foulee|pour finir|enfin)(?: (?:ca|cela))?\b")
_NEUF = re.compile(r"\b(?:et )?(?=(?:aspire[rsz]?|nettoie[sz]?|nettoyer|lave[rsz]?|passe[rsz]?) )")


def etapes(texte, T):
    """La phrase dit plusieurs étapes, dans l'ordre : [(robots, pièces en clair, phrase des pièces, verbe ou « »)]. None : une seule, ou un morceau reste inexpliqué ; rien n'est alors gardé à moitié."""
    brut = _FIN.sub("", str(texte or ""))
    if brut.rstrip().endswith("?") and not re.search(r"\b(?:tu (?:peux|pourrais)|peux-tu|pourrais-tu)\b", brut, re.I) or re.search(r"\b(?:a|ont|est|as)\s+(?:déjà |bien )?(?:nettoyé|aspiré|lavé|fait|fini|passé)", _QUAND.sub(" ", brut), re.I):
        return None
    t = plat(brut)
    if re.search(r"\b(?:previens|rappelle|rappel|annonce|dis moi|alerte|combien|est ce que|pourquoi|quelle heure|quand est ce)\b", t) or _PIECE.search(t):
        return None
    t, dit = _QUAND.subn(" ", t)
    t = _DOIT.sub(" ", t)
    if _RACONTE.search(t) or not (dit or _PUIS.search(t)):
        return None
    t = re.sub(r"\b(?:aspire[rsz]?|aspirateur) et (?:la |le )?(?:lave[rsz]?|nettoie[sz]?|nettoyer|serpilliere)\b", "nettoie", t)
    L = [x for m in _PUIS.split(t) for x in _NEUF.split(m)]
    L = [x for x in (re.sub(r"^(?:(?:et|puis|alors|ok|bon|skynet) )+|(?: (?:et|puis))+$", "", re.sub(r"\s+", " ", x).strip()) for x in L) if set(x.split()) - set("et ok bon alors skynet puis tu peux pourrais me il faut stp".split())]
    E, v = [], ""
    for x in L:
        z = cible(x, T)
        if not z:
            return None
        v = verbe(x) or v
        E.append((*z, v))
    return E if len(E) > 1 else None


def lire(texte):
    """(la phrase sans le « quand il aura fini », vrai si c'était dit) ; None si la phrase ne parle pas d'une suite."""
    t = plat(texte)
    if m := _PIECE.search(t):  # « après la cuisine, fais l'entrée » : la cuisine se fait déjà
        return t[m.end():].strip(), True
    if re.search(r"\b(?:previens|rappelle|rappel|annonce|dis moi|alerte|combien|est ce que|pourquoi|quelle heure)\b", t):
        return None
    for e, dit in ((_QUAND, True), (_ET, False)):
        m = e.search(t)
        if m and (r := re.sub(r"\s+", " ", t[:m.start()] + " " + t[m.end():]).strip()):
            r = re.sub(r"^(?:(?:et|puis|alors|ok|bon|skynet|tu peux|est ce que tu peux) )+", "", r).strip()
            return (r, dit) if r else None
    return None


def cible(t, table):
    """Ce que nettoie la phrase : (les robots concernés, les pièces en clair, la phrase des pièces) ; None si un mot reste inexpliqué ou si aucune pièce n'est dite."""
    t = plat(t)
    I, reste = savoir._trouver(t, table.get("pieces"), 1)
    R = {r[0]: r for r in table.get("robots") or []}
    K, noms = list(dict.fromkeys(table["pieces"][i][3] for i in I)), [table["pieces"][i][0] for i in I]
    if not I:
        if re.search(r"\b(?:toute la maison|partout)\b", reste):
            K, noms, reste = [k for k in R if k != "m1"], ["toute la maison"], re.sub(r"\b(?:toute la maison|partout)\b", " ", reste)
        else:
            J, reste = savoir._trouver(reste, table.get("robots"), 2)
            K = [table["robots"][j][0] for j in J][:1]
            noms = [{"rdc": "tout le bas", "1er": "tout l'étage"}.get(k, "le garage") for k in K]
    if not K or any(k not in R for k in K) or set(reste.split()) - _VIDES:
        return None
    ou = {"rdc": "en bas", "1er": "en haut"}
    dit = " et ".join(t[m.start():m.end()] for i in I for m in [re.search(r"\b(?:" + table["pieces"][i][1] + r")\b", t)] if m) if I else "toute la maison" if len(K) > 1 else ou.get(K[0], "garage")
    return K, noms, re.sub(r"\ba k\b", "a et k", dit)


def verbe(t):
    """« aspire », « nettoie » ou « nettoyage intense de » ; « » si la phrase ne le dit pas."""
    t = plat(t)
    if re.search(r"\b(?:intense|approfondi|en profondeur)\b", t):
        return "nettoyage intense de"
    m = VERBE.search(re.sub(r"\ba(?:spirateur)\b(?= et (?:la )?serpilliere)", " ", t))
    return "" if not m else "aspire" if m[1].startswith("aspir") else "nettoie"


def article(nom):
    """« Entrée » → « l'entrée » ; « Chambre bleue » → « la chambre bleue »."""
    n = nom[:1].lower() + nom[1:]
    if re.match(r"(?:tout|ta|ton|tes|le|la|les|l')\b", n):
        return n
    return ("les " if n.startswith("toilettes") else "le " if re.match(r"(?:salon|s[ée]jour|couloir|bureau|garage|cellier)", n) else "l'" if re.match(r"[aeiouyéèêh]", n) else "la ") + n


def etat(ha, robot, n):
    """Où en est ce robot : {« muet », « pret » (il peut repartir), « arret » (pause ou erreur), « depuis » (secondes dans cet état), « fin » (heure prévue ou None)}."""
    e = ha.etat(robot[3]) or {}
    a, s = e.get("attributes") or {}, e.get("state")
    try:
        d = (n - dt.datetime.fromisoformat(str(e.get("last_changed")).replace("Z", "+00:00"))).total_seconds()
    except ValueError:
        d = 0
    fin = None
    p = str(((ha.etat(robot[5]) or {}) if robot[5] else {}).get("state") or "").split("|")
    if len(p) >= 2 and re.fullmatch(r"\d+(?:\.\d+)?", p[1].strip()):
        fin = dt.datetime.fromtimestamp(float(p[1]), n.tzinfo)
    occupe = any(a.get(k) for k in ("started", "washing", "returning", "returning_to_wash", "paused", "running"))
    return {"muet": s in (None, "unavailable", "unknown"), "pret": s in ("docked", "idle") and not occupe, "arret": s in ("error", "paused"), "depuis": d, "fin": fin}


# ------------------------------------------------------------ la file de la maison
def file(c):
    """Ce qui attend, robot par robot, dans l'ordre : ce que quelqu'un a demandé, puis les passages automatiques."""
    t = time.time()
    vu = c.__dict__.setdefault("_file_vue", {})
    if t - vu.get("t", 0) > 2:
        vu["t"], vu["L"] = t, []
        T = table(c)
        for x in ((c.ha.lire("todo", "get_items", {"entity_id": c.opts.get("liste_robots") or LISTE, "status": ["needs_action"]}) or {}).get(c.opts.get("liste_robots") or LISTE) or {}).get("items", []):
            try:
                d = json.loads(x.get("description") or "{}")
                k, P = d["r"], [str(p) for p in d["p"]]
                noms = [{"rdc": "tout le bas", "1er": "tout l'étage"}.get(k, "tout")] if d.get("t") else [next((q[0] for q in T.get("pieces") or [] if q[3] == k and plat(q[2]) == plat(p)), p) for p in P]
                vu["L"].append({"id": "file:" + str(d["i"]), "i": str(d["i"]), "apres": [k], "noms": noms, "slugs": ["tout"] if d.get("t") else [slug(p) for p in P], "mode": d.get("m") or "normal", "auto": str(d.get("a") or ""), "qui": str(d.get("q") or ""), "n": int(d.get("n") or 0)})
            except (KeyError, TypeError, ValueError):
                continue
    vu["dites"] = [d for d in vu.get("dites") or [] if t - d["dite"] < 20 and not any(meme(d, x) for x in vu["L"])]  # données à la maison à l'instant, pas encore relues
    L = sorted(vu["L"] + vu["dites"], key=lambda d: (bool(d["auto"]), d["n"]))
    for d in L:
        d["phrase"] = VERBES.get(d["mode"], "nettoie") + " " + " et ".join(d["noms"])
    return L


def slug(nom):
    return plat(nom).replace(" ", "_")


def meme(d, x):
    return d["apres"] == x["apres"] and d["mode"] == x["mode"] and not x["auto"] and ("tout" in x["slugs"] or set(d["slugs"]) <= set(x["slugs"]))


def lignes(c, K, noms, m):
    """Une demande → une ligne par robot : [(robot, pièces, ligne de la maison)] ; None si une pièce n'est pas dans la table."""
    P, L = table(c).get("pieces") or [], []
    for k in K:
        S = [slug(p[2]) for p in P if p[3] == k and p[0] in noms]
        if not S and set(noms) & {"toute la maison", "tout le bas", "tout l'étage"}:
            S = ["tout"]
        if not S or k not in ("rdc", "1er"):
            return None
        L.append((k, S, f"robot:{k}:file_{m}__" + "__".join(S)))
    return L if sum(len(x[1]) for x in L) >= len(noms) or L[0][1] == ["tout"] else None


def donner(c, L, phrase):
    """Des lignes de la maison à faire tout de suite, sans compte à rebours : rien ne bouge, ça prend place."""
    o = getattr(c, "ordre", None)
    N = [{"phrase": "", "l": x} for x in L]
    if o and o.get("l"):
        o["suite"] = list(o.get("suite") or []) + N
    elif N:
        c.ordre = {"phrase": phrase[:60], "l": N[0]["l"], "attente": 0, "f": "", "s": "", "b": [], "notif": False, "muet": True, "suite": N[1:]}


def retirer(c, D, phrase):
    donner(c, [f"robot:{d['apres'][0]}:retirer_{d['i']}" for d in D if d.get("i")], phrase)
    vu = c.__dict__.setdefault("_file_vue", {})
    ids = {d["id"] for d in D}
    vu["L"], vu["dites"] = [d for d in vu.get("L") or [] if d["id"] not in ids], [d for d in vu.get("dites") or [] if d["id"] not in ids]


def arrete(c, K):
    """Un de ces robots s'est arrêté en route : sa file attend une réponse."""
    return any((str((c.ha.etat(f"input_text.robot_{k}_file") or {}).get("state") or "") + "|||").split("|")[2] not in ("", "0") for k in K)


# ------------------------------------------------------------ la dire, la demander
def table(c):
    return c.savoir.table() or {}


def nom(c, k):
    return next((r[1] for r in table(c).get("robots") or [] if r[0] == k), "robot")


def les(d):
    return [article(x) for x in d.get("noms") or []]


def joindre(L):
    return ", ".join(L[:-1]) + " et " + L[-1] if len(L) > 1 else "".join(L)


def dire(d, L=()):
    """« Juste après : l'entrée », ou « Ensuite : … » si une autre suite passe avant."""
    avant = any(x.get("apres") and set(x["apres"]) & set(d["apres"]) and x["n"] < d["n"] and (d.get("auto") or not x.get("auto")) for x in L)
    return ("Ensuite : " if avant else "Juste après : ") + joindre(les(d))


def annuler(c, d, L=()):
    p = joindre(les(d))
    return {"nom": "Annuler " + p, "ligne": dire(d, L), "mot": "Annuler", "phrase": "annule l'ordre d'après : " + p}


def vises(t, L):
    """« annule l'ordre d'après : l'entrée » → les suites visées ; toutes si aucune n'est nommée."""
    A = [d for d in L if d.get("apres")]
    juste = [d for d in A if plat(t).endswith(" " + plat(joindre(les(d))))]
    return [d for d in juste if len(d["noms"]) == max(len(x["noms"]) for x in juste)] or [d for d in A if plat(joindre(les(d))) in plat(t)] or A


def _mode(c, o, K, n):
    """Le verbe qu'il n'a pas redit : celui de sa dernière demande au robot, sinon le mode réglé sur ses boutons."""
    T = table(c)
    for d in reversed([d for d in file(c) if not d["auto"] and d["qui"] in ("SkyOS", "Skynet", "Kevin", "")]):
        return VERBES.get(d["mode"], "nettoie")
    for e in reversed(o.lire_json("fil.json", [])[-40:]):
        try:
            if (n - dt.datetime.fromisoformat(e["le"])).total_seconds() > 6 * 3600:
                break
        except (KeyError, TypeError, ValueError):
            continue
        q = str(e.get("question") or "")
        if (v := verbe(q)) and (x := cible((lire(q) or (q,))[0], T)) and set(x[0]) & set(K):
            return v
    r = next((r for r in T.get("robots") or [] if r[0] == K[0]), None)
    m = plat((c.ha.etat(r[6]) or {}).get("state") if r and r[6] else "")
    return "nettoyage intense de" if m.startswith("appro") else "nettoie" if not m or "serp" in m else "aspire"


def demande(c, o, qid, texte, n, oui=False, dicte=False):
    """Sa phrase parle d'une suite : la réponse à montrer ; une phrase à donner tout de suite (plus aucun robot en route) ; None : ce n'en est pas une."""
    T = table(c) if _PUIS.search(plat(texte)) or _QUAND.search(plat(texte)) else {}
    E = etapes(texte, T) if T.get("pieces") else None
    if E:
        return garder_tout(c, o, qid, E, n, oui, dicte)
    x = lire(texte)
    z = cible(x[0], T) if x and T.get("pieces") else None
    if not z:
        return None
    K, noms, ou = z
    R = {r[0]: r for r in T["robots"]}
    occupe = any(not (e := etat(c.ha, R[k], n))["pret"] and not e["muet"] for k in K) or any(set(d["apres"]) & set(K) for d in file(c))
    if not occupe and not x[1]:
        return None
    ph = (verbe(x[0]) or _mode(c, o, K, n)) + " " + ou
    return garder(c, o, qid, ph, K, noms, n, oui, dicte) if occupe else ph


def deja_en_route(c, o, qid, phrase, p, n, oui=False, dicte=False):
    """La maison répond « … est déjà en route » : la pièce demandée se fera ensuite. → la réponse, ou None (la sienne reste)."""
    m = re.match(r"robot:(\w+):", str((p or {}).get("l") or ""))
    if not m or not str(p.get("r") or "").endswith("est déjà en route"):
        return None
    z = cible(phrase, table(c))
    K = z[0] if z else ["rdc", "1er"] if m[1] == "maison" else [m[1]]
    noms = z[1] if z else [re.sub(r"^(?:aspire|nettoie|lave|nettoyage intense)\w*\s+", "", phrase, flags=re.I)]
    return garder(c, o, qid, phrase, K, noms, n, oui, dicte)


def garder_tout(c, o, qid, E, n, oui, dicte):
    """Plusieurs étapes : toutes gardées, dans l'ordre dit, chacune avec son mode et son « Annuler ». Tout ou rien."""
    R = {r[0]: r for r in table(c)["robots"]}
    P = [((v or _mode(c, o, K, n)) + " " + ou, K, noms) for K, noms, ou, v in E]
    libre = all((e := etat(c.ha, R[k], n))["pret"] or e["muet"] for k in P[0][1]) and not any(set(d["apres"]) & set(P[0][1]) for d in file(c))
    lig = [lignes(c, K, noms, MODES.get(verbe(ph), "normal")) for ph, K, noms in P]
    if not all(lig):
        return None
    if not oui and c.est_absent():
        return {"essentiel": "Tu n'es pas chez toi", "sous": "Dans l'ordre : " + ", puis ".join(joindre(les({"noms": x[2]})) for x in P) + ". Je le fais quand même ?", "maison": {"genre": "absent", "phrase": ", et ensuite ".join(x[0] for x in P), "oui": "Oui, vas-y"}}
    if sum(len(x) for x in lig) > ORDRES:
        return {"essentiel": "Trop d'étapes d'un coup", "sous": f"Rien n'est ajouté. {ORDRES} au plus dans une phrase", "maison": {"genre": "dit"}}
    if any(sum(k in d["apres"] for d in file(c)) + sum(k in x[1] for x in P) > 10 for k in {k for x in P for k in x[1]}):
        return {"essentiel": "Trop de choses attendent déjà", "sous": "Rien n'est ajouté. Annules-en d'abord", "maison": {"genre": "dit"}}
    r = [garder(c, o, f"{qid}~{k}", ph, K, noms, n, True, dicte) for k, (ph, K, noms) in enumerate(P)]
    M = list(dict.fromkeys(mode(x[0]) for x in P))
    suite = ", puis ".join(joindre(les({"noms": x[2]})) for x in P)
    quand = "l'un après l'autre, dès maintenant" if libre else r[0]["sous"].split(", ", 1)[-1]
    essentiel, sous = ("Dans l'ordre : " if libre else "Juste après : ") + suite, ", puis ".join(M)
    sous = sous[:1].upper() + sous[1:]
    if c.essai:
        return {"essentiel": "Essai : " + essentiel, "sous": sous, "maison": {"genre": "dit"}}
    D = [{"noms": x[2], "apres": x[1], "n": i, "phrase": x[0]} for i, x in enumerate(P)]
    return {"essentiel": essentiel, "sous": sous + ", " + quand, "maison": {"genre": "preciser", "vu": True, "differe": "file",
            "choix": [dict(annuler(c, d, D), ligne=joindre(les(d))[:1].upper() + joindre(les(d))[1:] + " · " + mode(d["phrase"])) for d in D]}}


def mode(phrase):
    return {"aspire": "aspiration seule", "nettoyage intense de": "nettoyage intense"}.get(verbe(phrase), "aspi et serpillière")


def garder(c, o, qid, phrase, K, noms, n, oui, dicte):
    v = mode(phrase)
    m = MODES.get(verbe(phrase), "normal")
    L = [d for d in file(c) if set(d["apres"]) & set(K)]
    d = {"id": "file", "phrase": phrase, "apres": K, "noms": noms, "n": 1 << 62}
    if not oui and c.est_absent():
        return {"essentiel": "Tu n'es pas chez toi", "sous": f"{dire(d, L)} : je le fais quand même ?", "maison": {"genre": "absent", "phrase": phrase, "oui": "Oui, vas-y"}}
    if c.essai:
        return {"essentiel": "Essai : " + dire(d, L), "sous": v, "maison": {"genre": "dit"}}
    lig = lignes(c, K, noms, m)
    if not lig:
        if set(K) - {"rdc", "1er"}:
            return None  # le robot du garage n'a pas de file
        c.ordre = {"phrase": phrase, "l": f"robot:{K[0] if len(K) == 1 else 'maison'}:", "attente": 0, "f": "Noté, à la suite", "s": "", "b": [], "notif": False}  # la maison lit la phrase elle-même
        return {"essentiel": dire(d, L), "sous": v[:1].upper() + v[1:], "maison": {"genre": "dit"}}
    neuves = [(k, S, l) for k, S, l in lig if not any(meme({"apres": [k], "mode": m, "slugs": S}, x) for x in L)]
    if any(sum(k in x["apres"] for x in L) >= 10 for k, _, _ in neuves):
        return {"essentiel": "Dix choses attendent déjà ce robot", "sous": "Annules-en une d'abord", "maison": {"genre": "dit"}}
    if not neuves:
        d["n"] = min(x["n"] for x in L if meme({"apres": [lig[0][0]], "mode": m, "slugs": lig[0][1]}, x))
    R = {r[0]: r for r in table(c).get("robots") or []}
    F = [e["fin"] for k in K if k in R and (e := etat(c.ha, R[k], n))["fin"] and e["fin"] > n]
    fin, avant, stop = max(F, default=None), dire(d, L).startswith("Ensuite"), arrete(c, K) and bool(L)
    if neuves:
        donner(c, [l for _, _, l in neuves], phrase)
        t = time.time()
        c.__dict__.setdefault("_file_vue", {}).setdefault("dites", []).extend({"id": f"file:{qid}:{k}", "apres": [k], "noms": [x for x in noms if len(K) == 1 or x == "toute la maison" or any(p[0] == x and p[3] == k for p in table(c).get("pieces") or [])], "slugs": S, "mode": m, "auto": "", "qui": "SkyOS", "n": int(t * 1000) + i, "dite": t} for i, (k, S, _) in enumerate(neuves))
        o.log("suite du robot : donnée à la maison")
    attend = "que le précédent est fait" if avant else "que " + ("les robots ont" if len(K) > 1 else f"le {nom(c, K[0])} a") + " fini"
    tard = " ; après 22 h, il ne partira pas" if (fin or n) > n.replace(hour=21, minute=40, second=0) else ""
    sous = f"{v[:1].upper() + v[1:]}. Le robot s'est arrêté en route : la file attend ta réponse" if stop else f"{v[:1].upper() + v[1:]}, dès {attend}" + (f", vers {fin:%H:%M}" if fin and not avant else "") + tard
    return {"essentiel": dire(d, L), "sous": sous, "maison": {"genre": "preciser", "vu": True, "differe": "file", "choix": [dict(annuler(c, d, L), nom="Annuler", ligne="Si tu changes d'avis")]}}


def oublier(c, ligne):
    """« arrête le robot » : la maison vide aussi sa file. → combien de lignes tombent."""
    m = re.match(r"robot:(\w+):base$", str(ligne or ""))
    return len([d for d in file(c) if m[1] == "maison" or m[1] in d["apres"]]) if m else 0
