"""0.68.0 — la suite du robot : « et après, l'entrée », « nettoie la cuisine quand il aura fini », ou une pièce demandée alors qu'il est déjà en route.

La suite part quand il a vraiment fini : tâche terminée, serpillière lavée, à sa base depuis un moment. Jamais à une heure devinée.
Ici, seulement la lecture de la phrase et de l'état du robot ; rien n'est lancé, rien n'est gardé dans ce fichier. Les pièces et les robots viennent de la table de la maison."""
import datetime as dt
import re

import savoir
from savoir import plat

STABLE = 60          # à sa base depuis tant de secondes : ni un simple passage, ni l'instant d'avant le lavage
BLOQUE = 900         # en pause ou en erreur depuis tant de secondes : c'est dit, une fois
GARDE = 4 * 3600     # au-delà, la suite n'attend plus
ARRETE = 900         # il restait plus que ça à faire : on l'a arrêté, la suite se redemande

_IL = r"(?:(?:le |l )?(?:robots?|aspirateur|menage|nettoyage)(?: (?:du|d en) (?:bas|haut)| de l etage| du rdc)?|il|ils|c|ca|ce)"
_QUAND = re.compile(r"[\s,]*\b(?:(?:quand|des que?|une fois que?|lorsqu?e?|apres que?) " + _IL + r" (?:(?:l |en )?(?:aura|auront|a|ont|est|sera|seront)(?: bien)? )?(?:fini|finie|finis|termine|terminee|termines|finit|finira|rentre|libre|revenu|fait)(?: (?:la|le|les|sa|son|ses|de|du|cette|l) \w+(?: \w+)?)?"
                    r"|une fois (?:le |l )?(?:robot|aspirateur|menage|nettoyage|ca) (?:fini|termine|rentre)|(?:juste )?apres (?:le |l |son )?(?:robot|aspirateur|menage|passage|nettoyage)(?: du robot)?|a la suite(?: du robot)?)\b")
_ET = re.compile(r"^(?:(?:ok|bon|et|puis|alors|skynet) )*(?:juste )?(?:apres|ensuite|a la suite|derriere|dans la foulee)\b ?(?:tu (?:peux |me )?|il (?:peut |faut |faudra )?|qu il )?|[\s,]*\b(?:juste apres|ensuite|a la suite|derriere|dans la foulee)$")
_PIECE = re.compile(r"^(?:(?:et|puis|ok|bon|alors) )*apres (?:la |le |les |l )[a-z ]{3,40}? (?=(?:fais|fait|nettoi\w+|aspire|passe|lave|tu fais)\b)")
VERBE = re.compile(r"\b(aspir\w*|nettoi\w*|nettoy\w*|lav\w*|serpilliere)\b")
_VIDES = set("aspire aspirer aspires aspirez aspirateur passe passer fais faire fait lance lancer nettoie nettoies nettoyer nettoyez nettoyage nettoye lave laver laves lavage un une coup de du des d le la les l dans et aussi puis en mode au a robot intense approfondi profondeur fond turbo serpilliere mets moi stp toute tout tous "
             "nouveau nouvelle repasse repasser refais refaire prevoir prevois prevoit passage programme programmer rdc bas haut etage "
             "rajoute ajoute rajouter ajouter y encore il faut faudra peut peux tu que qu piece pieces chambre".split())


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


# ------------------------------------------------------------ garder la suite, et la faire partir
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
    avant = any(x.get("apres") and set(x["apres"]) & set(d["apres"]) and x["n"] < d["n"] for x in L)
    return ("Ensuite : " if avant else "Juste après : ") + joindre(les(d))


def annuler(c, d, L=()):
    p = joindre(les(d))
    return {"nom": "Annuler " + p, "ligne": dire(d, L), "mot": "Annuler", "phrase": "annule l'ordre d'après : " + p}


def vises(t, L):
    """« annule l'ordre d'après : l'entrée » → les suites visées ; toutes si aucune n'est nommée."""
    A = [d for d in L if d.get("apres")]
    return [d for d in A if plat(joindre(les(d))) in plat(t)] or A


def _mode(c, o, K, n):
    """Le verbe qu'il n'a pas redit : celui de sa dernière demande au robot, sinon le mode réglé sur ses boutons."""
    T = table(c)
    for d in reversed(sorted((d for d in c.differes() if d.get("apres")), key=lambda d: d["n"])):
        if v := verbe(d["phrase"]):
            return v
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
    x = lire(texte)
    T = table(c) if x else {}
    z = cible(x[0], T) if x and T.get("pieces") else None
    if not z:
        return None
    K, noms, ou = z
    R = {r[0]: r for r in T["robots"]}
    occupe = any(not (e := etat(c.ha, R[k], n))["pret"] and not e["muet"] for k in K) or any(set(d.get("apres") or ()) & set(K) for d in c.differes())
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


def garder(c, o, qid, phrase, K, noms, n, oui, dicte):
    L = [d for d in c.differes() if d.get("apres")]
    v = {"aspire": "aspiration seule", "nettoyage intense de": "nettoyage intense"}.get(verbe(phrase), "aspi et serpillière")
    d = {"id": qid, "phrase": phrase, "apres": K, "noms": noms, "a": n.timestamp(), "le": n.isoformat(timespec="minutes"), "n": max((x["n"] for x in L), default=0) + 1}
    d["dit"] = joindre(les(d))
    if not oui and c.est_absent():
        return {"essentiel": "Tu n'es pas chez toi", "sous": f"{dire(d, L)} : je le fais quand même ?", "maison": {"genre": "absent", "phrase": phrase, "oui": "Oui, vas-y"}}
    if c.essai:
        return {"essentiel": "Essai : " + dire(d, L), "sous": v, "maison": {"genre": "dit"}}
    if len(c.differes()) >= 10:
        return {"essentiel": "Déjà 10 ordres programmés", "sous": "Annules-en un d'abord", "maison": {"genre": "dit"}}
    if meme := next((x for x in L if plat(x["phrase"]) == plat(phrase)), None):
        d = meme
    R = {r[0]: r for r in table(c).get("robots") or []}
    F = [e["fin"] for k in K if k in R and (e := etat(c.ha, R[k], n))["fin"] and e["fin"] > n]
    fin, avant = max(F, default=None), dire(d, L).startswith("Ensuite")
    if d is not meme:
        d["a"] = (fin or n).timestamp()
        d["fins"] = {}
        c._differes = c.differes() + [d]
        o.ecrire_json("differes.json", c._differes)
        o.log("suite du robot gardée")
    attend = "que le précédent est fait" if avant else "que " + ("les robots ont" if len(K) > 1 else f"le {nom(c, K[0])} a") + " fini"
    tard = " ; après 22 h, il ne partira pas" if (fin or n) > n.replace(hour=21, minute=40, second=0) else ""
    return {"essentiel": dire(d, L), "sous": f"{v[:1].upper() + v[1:]}, dès {attend}" + (f", vers {fin:%H:%M}" if fin and not avant else "") + tard, "maison": {"genre": "preciser", "vu": True, "differe": d["id"], "ordre_heure": phrase, "choix": [dict(annuler(c, d, L), nom="Annuler", ligne="Si tu changes d'avis")]}}


def oublier(c, ligne):
    """« arrête le robot » : ce qui devait suivre ne part pas non plus. → combien."""
    m = re.match(r"robot:(\w+):base$", str(ligne or ""))
    D = [d["id"] for d in c.differes() if d.get("apres") and (m[1] == "maison" or m[1] in d["apres"])] if m else []
    if D:
        c.oublier_differe(D)
    return len(D)


def guetter(c, o, n):
    """À chaque tour : la première suite de chaque robot part dès qu'il est vraiment libre. → [(phrase à donner, )] ou [(None, essentiel, détail, choix)] à dire."""
    L = sorted((d for d in c.differes() if d.get("apres")), key=lambda d: d["n"])
    if not L:
        return []
    T = table(c)
    R, vus, S, change = {r[0]: r for r in T.get("robots") or []}, set(), [], False
    if not R:
        return []
    tenus = c.__dict__.setdefault("_robots_tenus", {})
    t = n.timestamp()
    arret = (c.ha.etat(c.opts.get("script_robots_arret") or "script.robots_tout_arreter") or {}).get("attributes") or {}
    for d in L:
        K = [k for k in d["apres"] if k in R]
        if vus & set(K):
            continue
        vus |= set(K)
        refaire = [{"nom": "Le faire maintenant", "phrase": d["phrase"]}]
        quoi = joindre(les(d))
        qui = "les robots" if len(K) > 1 else "le " + nom(c, K[0]) if K else "le robot"
        try:
            coupe = str(arret.get("last_triggered") or "") and dt.datetime.fromisoformat(str(arret["last_triggered"]).replace("Z", "+00:00")) > dt.datetime.fromisoformat(d["le"]) + dt.timedelta(minutes=1)
        except (KeyError, TypeError, ValueError):
            coupe = False
        if coupe:  # tout a été arrêté d'un bouton : rien ne repart derrière
            c.oublier_differe([d["id"]])
            S.append((None, f"Pas fait : {quoi}", "Les robots ont été arrêtés entre-temps", refaire))
            continue
        if not K or (n - dt.datetime.fromisoformat(d["le"])).total_seconds() > GARDE:
            c.oublier_differe([d["id"]])
            S.append((None, f"Pas fait : {quoi}", f"{qui[:1].upper() + qui[1:]} n'{'ont' if len(K) > 1 else 'a'} pas fini à temps", refaire))
            continue
        E = {k: etat(c.ha, R[k], n) for k in K}
        for k, e in E.items():
            if not e["pret"] and e["fin"] and abs((d["fins"].get(k) or 0) - e["fin"].timestamp()) > 60:
                d["fins"][k], change = e["fin"].timestamp(), True
        if all(e["pret"] and e["depuis"] >= STABLE and tenus.get(k, 0) <= t for k, e in E.items()):
            c.oublier_differe([d["id"]])
            if any(d["fins"].get(k, 0) - t > ARRETE for k in K):
                S.append((None, f"Je fais quand même {quoi} ?", f"{qui[:1].upper() + qui[1:]} s'est arrêté bien avant la fin", refaire))
                continue
            tenus.update({k: t + 180 for k in K})  # le temps qu'il parte : la suite d'après ne le croit pas déjà libre
            S.append((d["phrase"],))
        elif any(e["arret"] and e["depuis"] >= BLOQUE for e in E.values()) and not d.get("bloque"):
            d["bloque"], change = 1, True
            S.append((None, f"{quoi[:1].upper() + quoi[1:]} attend toujours", f"{qui[:1].upper() + qui[1:]} est arrêté en route", []))
    if change:
        o.ecrire_json("differes.json", c.differes())
    return S
