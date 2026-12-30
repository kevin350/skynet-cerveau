"""0.71.0 — ce qui est vraiment écrit pour une chose qui revient : sa fréquence et ses prochaines fois, lues dans le calendrier.

Une confirmation ne se donne jamais d'après la demande ni d'après une réponse d'avant : elle se lit. La fréquence d'une routine n'est pas dans la liste des
rappels, seulement dans le calendrier ; sans elle, « c'est bien tous les 14 jours ? » recevait un oui de politesse. Lecture seule, aucun nom de la maison ici."""
import datetime as dt
import re

import demandes_rappels as dr
import oral
import routines
from savoir import JOURS, plat

_RANG = {1: "1er", 2: "2e", 3: "3e", 4: "4e", 5: "5e", -1: "dernier"}
_de = lambda m: ("d'" if m[0] in "aoâ" else "de ") + m


def dire(rg, q):
    """La règle du calendrier en clair, sans l'heure : « un samedi sur deux », « le 5 de chaque mois ». Vide si elle est trop particulière : les dates suffisent."""
    try:
        r = dict(x.split("=", 1) for x in str(rg or "").upper().removeprefix("RRULE:").split(";") if "=" in x)
        k, f = int(r.get("INTERVAL", 1)), r.get("FREQ")
        J = [x for x in (r.get("BYDAY") or "").split(",") if x]
    except ValueError:
        return ""
    if set(r) & {"BYSETPOS", "BYHOUR", "BYWEEKNO", "BYYEARDAY"} or "," in r.get("BYMONTHDAY", "") or "," in r.get("BYMONTH", ""):
        return ""
    if f == "DAILY" and not J:
        if k % 7 or k == 0:
            return "tous les jours" if k == 1 else f"tous les {k} jours"
        f, k = "WEEKLY", k // 7
    if f == "WEEKLY":
        if any(x not in routines.JR for x in J):
            return ""
        L = sorted(routines.JR.index(x) for x in J) or [q.weekday()]
        if k == 1:
            return routines.dire_repete(L)
        if len(L) == 1:
            return f"un {JOURS[L[0]]} sur deux" if k == 2 else f"un {JOURS[L[0]]} toutes les {k} semaines"
        return f"{routines.dire_jours(L)}, toutes les {k} semaines"
    le = f"le {'1er' if q.day == 1 else q.day}"
    if J:
        m = re.fullmatch(r"(-1|[1-5])([A-Z]{2})", J[0])
        if len(J) > 1 or not m or m[2] not in routines.JR:
            return ""
        le = f"le {_RANG[int(m[1])]} {JOURS[routines.JR.index(m[2])]}"
    if f == "MONTHLY":
        return (le + (" du mois" if J else "") + f", tous les {k} mois") if k > 1 else le + (" du mois" if J else " de chaque mois")
    if f == "YEARLY":
        m = routines.MOIS[q.month - 1]
        return f"{le} {_de(m) if J else m}, " + ("tous les ans" if k == 1 else f"tous les {k} ans")
    return ""


def lire(evs, tz, coches=()):
    """Les passages du calendrier → {titre à plat : {"titre", "R": [{"regle", "fois": […]}], "faits"}}, une série par règle : une chose peut revenir à deux heures.
    coches : les lignes cochées de ses rappels ; un passage déjà fait, même en avance, n'est plus une prochaine fois."""
    out = {}
    for e in evs or []:
        s = e.get("start")
        d = dr._date(s.get("dateTime") or s.get("date") if isinstance(s, dict) else s, tz)
        t = str(e.get("summary") or "").strip()
        if d and t and e.get("rrule"):
            x = out.setdefault(plat(t), {"titre": t, "S": {}})
            x["S"].setdefault(e.get("uid") or e["rrule"], {"uid": e.get("uid") or "", "regle": e["rrule"], "desc": str(e.get("description") or ""), "fois": []})["fois"].append(d)
    for x in out.values():
        x["R"] = sorted(x.pop("S").values(), key=lambda s: min(s["fois"]))
        for s in x["R"]:
            s["fois"].sort()
        x["faits"] = set()
    for i in coches or []:
        m = re.match(r"\[routine\] (\d{4}-\d\d-\d\dT\d\d:\d\d)", str(i.get("description") or ""))
        if m and plat(i.get("summary")) in out:
            out[plat(i["summary"])]["faits"].add(m[1])
    return out


def frequence(x):
    """« un samedi sur deux à 13:00 » ; plusieurs séries : « tous les jours à 08:00 et tous les jours à 18:00 »."""
    L = [(dire(s["regle"], s["fois"][0]), s["fois"][0]) for s in x["R"]]
    return " et ".join(dict.fromkeys(f"{a} à {q:%H:%M}" for a, q in L)) if all(a for a, _ in L) else ""


def prochaines(x, n, k=3):
    return sorted(q for s in x["R"] for q in s["fois"] if q >= n and f"{q:%Y-%m-%dT%H:%M}" not in x["faits"])[:k]


def en_clair(x, n):
    """Ce que Claude lit à côté d'une routine."""
    f, P = frequence(x), prochaines(x, n)
    return "revient " + (f or "à des dates particulières") + (" (écrit au calendrier ; prochaines fois : " + ", ".join(f"{JOURS[q.weekday()]} {q:%d/%m/%Y %H:%M}" for q in P) + ")" if P else " (écrit au calendrier)")


def memes(x, regle, q):
    """Vrai si la règle demandée donne exactement les passages déjà écrits, à la même heure."""
    F = sorted(d for s in x["R"] for d in s["fois"])
    a = next((d for d in F if d >= q), None)
    return bool(a) and a == q and [d.date() for d in routines.passages(regle, q, F[-1])] == [d.date() for d in F if d >= q]


def existe(x, n):
    P = prochaines(x, n, 1)
    return dr._rep(f"« {dr._nom(x)} » existe déjà : {frequence(x)}", f"Je n'ai rien ajouté. Prochaine fois : {dr.quand_dit(P[0], n)}" if P else "Je n'ai rien ajouté")


# ---------------------------------------------------------------- « c'est bien tous les 14 jours ? », « ça revient tous les combien ? »
_J = "|".join(JOURS)
_DIT = re.compile(rf"\b(?:tou(?:s|t|te|tes) les|chaques?|(?:une?|1) (?:{_J}|jour|semaine|mois) sur|(?:une|1) fois (?:par|tous|toutes)|le \d{{1,2}} (?:de chaque|du) mois)\b.*$")
_COMBIEN = re.compile(r"\b(?:tou(?:s|t|te|tes) les combien|(?:a )?quelle (?:frequence|repetition)|c est quoi (?:la |sa )?(?:frequence|repetition)|combien de fois (?:par|tous|toutes))\b.*$")
_ORDRE = re.compile(r"^(?:(?:non|si|ok|alors|et|bon|mais) )*(?:mets?|mettre|cree[rsz]?|ajoute[rsz]?|programme[rsz]?|change[rsz]?|passe[rsz]?|fais|faire|decale[rsz]?|rappelle|note[rsz]?|pose[rsz]?|modifie[rsz]?|corrige[rsz]?|il faut|faut|je (?:veux|voudrais|prefere)|plutot)\b")
_CONFIRME = re.compile(r"\b(?:bien|bon|c est ca|correct|vraiment|toujours|encore|sure?|certaine?|confirme[rsz]?|verifie[rsz]?|comme (?:je l ai |j ai )?(?:demande|dit|prevu))\b")
# les mots de la question, pas ceux du titre
_CREUX = set("es ta ton tes sa la le les l de du d des ce cette cet c ca est sont etait bien bon routine routines rappel rappels il elle on tu as a mis mise note notee cree creee programme programmee enregistre enregistree revient revienne reviennent tombe "
             "prevu prevue toujours encore vraiment correct que qu et alors ok donc du coup stp merci skynet dis moi en fait y pour qui se repete repetee sur sure certain certaine confirme confirmes verifie verifies peux si je j ai comme demande dit notes notees ma mon mes sur quelle a frequence repetition c quoi".split())


def question(texte):
    """→ {"cite": les mots du titre, "dit": la fréquence qu'il avance ou ""} ; None si la phrase n'interroge pas une fréquence."""
    brut = re.sub(r"^(?:ESSAI[\s:,–-]*)?(?:\(?À propos d(?:u|e) .{1,200}? ?»\)? ?:? ?)?", "", str(texte or "")).strip()
    t = plat(brut)
    if not t or len(t) > 160 or _ORDRE.match(t):
        return None
    m = _COMBIEN.search(t)
    dit = ""
    if not m:
        m = _DIT.search(t)
        if not m or not (_CONFIRME.search(t[:m.start()]) or brut.endswith("?") and re.search(r"\b(?:routine|rappel|revient|c est|repete)\b", t[:m.start()])):
            return None
        dit = re.sub(r"(?: (?:ou pas|ou non|non|hein|c est ca|c est bien ca|stp|merci|du coup|sans exception|exactement|comme (?:je l ai |j ai )?(?:demande|dit|prevu)))+$", "", m[0])
        if re.search(r"\b(?:ou|et) (?:tou|un|chaque|seulement)", dit):
            return None  # « tous les samedis ou un sur deux ? » : un choix, pas une confirmation
    return {"cite": " ".join(w for w in t[:m.start()].split() if w not in _CREUX), "dit": dit}


def proche(a, b):
    """« arrosage » et « arroser », « nettoyage » et « nettoyer » : le même geste."""
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return dr._colle(a, b) or k >= 5 and k * 10 >= 6 * max(len(a), len(b))


def viser(d, C, fil, n, ouvert=""):
    """La routine dont il parle : celle qu'il nomme, celle de la page ouverte, sinon la dernière dont il vient d'être question. None dans le doute."""
    if d["cite"]:
        q = dr._mots(d["cite"])
        L = sorted((x for x in C.values() if q and all(any(proche(m, y) for y in dr._mots(x["titre"])) for m in q)), key=lambda x: len(dr._mots(x["titre"])))
        return L[0] if L and (len(L) == 1 or len(dr._mots(L[0]["titre"])) == len(q) < len(dr._mots(L[1]["titre"]))) else None
    if ouvert:
        return C.get(plat(ouvert))
    for x in reversed(list(fil)[-3:]):
        try:
            if (n - dt.datetime.fromisoformat(x.get("le") or "")).total_seconds() > 1800:
                return None
        except (TypeError, ValueError):
            return None
        for t in (x.get("essentiel") if x.get("genre") == "rappel" else None, (x.get("rappels") or {}).get("titre")):
            if t and C.get(plat(t)):
                return C[plat(t)]
    return None


def repondre(d, x, n):
    """La réponse, d'après le calendrier seul. None si ce qu'il avance n'est pas clair : Claude reprend, avec la vraie fréquence sous les yeux."""
    f, P = frequence(x), prochaines(x, n)
    if not P:
        return None
    an = lambda q: f" {q.year}" if q.year > n.year + 1 or (q - n).days > 300 else ""
    suite = ("Prochaines fois : " if len(P) > 1 else "Prochaine fois : ") + ", ".join(f"{JOURS[q.weekday()]} {'1er' if q.day == 1 else q.day}" + (f" {routines.MOIS[q.month - 1]}{an(q)}" if i == len(P) - 1 or q.month != P[i + 1].month else "") for i, q in enumerate(P))
    f = f or "à ces dates-là"
    if not d["dit"]:
        return dr._rep(f"{dr._nom(x)} : {f}", suite)
    q0 = P[0]
    r = routines.regle(d["dit"], q0)
    if not r:
        return None
    fin = min(max(q for s in x["R"] for q in s["fois"]), q0 + dt.timedelta(days=380)).date()
    vrai = {q.date() for s in x["R"] for q in s["fois"] if q >= q0 and q.date() <= fin}
    oui = {q.date() for q in routines.passages(r[0], q0, dt.datetime.combine(fin, dt.time(23, 59), q0.tzinfo))} == vrai
    h = re.search(r"\b(\d{1,2}) ?h(?:eures?)?(?: ?(\d{2}))?\b", d["dit"])
    if h and f"{int(h[1]):02d}:{h[2] or '00'}" not in {f"{q:%H:%M}" for q in P}:
        oui = False
    return dr._rep(f"Oui, {f}" if oui else f"Non, c'est enregistré {f}", suite)
