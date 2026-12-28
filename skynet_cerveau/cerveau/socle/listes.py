"""Les listes de la maison vues comme un état : une photo avant, une photo voulue, et la différence entre les deux.

Tout le reste en découle, sans cas particulier :
- ce que la maison doit faire  = différence(avant, voulu)
- vérifier                     = relire et comparer avec ce qui était voulu
- reprendre                    = ce qui manque encore
- annuler                      = différence(après, avant), sauf ce que quelqu'un d'autre a changé entre-temps

Une opération est toujours simple et déjà résolue : la porte de la maison l'applique sans rien comprendre du sujet."""
import copy
import datetime as dt
import hashlib
import re

VERBES = ("ajouter", "changer", "retirer", "cocher", "rouvrir", "texte")
OUVERT, FAIT = "needs_action", "completed"
_NEUF = re.compile(r"§\d+§")
CHAMPS = (("summary", "t"), ("description", "d"), ("due", "q"))


def empreinte(i):
    """Ce que la porte compare avant de toucher une ligne : si elle a bougé entre-temps, elle ne touche à rien."""
    return hashlib.md5("|".join(str(i.get(k) or "") for k in ("summary", "description", "due")).encode()).hexdigest()


def ligne(i):
    return {"uid": i.get("uid"), "summary": str(i.get("summary") or ""), "description": str(i.get("description") or ""), "due": i.get("due") or None, "status": i.get("status") or OUVERT}


class Etat:
    """{liste: [lignes]} plus les textes simples de la maison ({entité: valeur}). On travaille sur une copie ; « touche » dit quel geste a changé quoi."""

    def __init__(self, listes, textes=None):
        self.listes = {l: [ligne(i) for i in L] for l, L in listes.items()}
        self.textes = dict(textes or {})
        self.gestes, self._n = {}, 0
        self.g = None  # le geste en cours

    def copie(self):
        c = Etat({}, self.textes)
        c.listes = copy.deepcopy(self.listes)
        return c

    def ouvertes(self, l):
        return [i for i in self.listes.get(l, []) if i["status"] == OUVERT]

    def trouver(self, l, uid):
        return next((i for i in self.listes.get(l, []) if i["uid"] == uid), None)

    def touche(self, l, uid):
        if self.g is not None:
            self.gestes.setdefault((l, uid), set()).add(self.g)

    def ajouter(self, l, summary, description="", due=None):
        self._n += 1
        i = {"uid": f"§{self._n}§", "summary": summary, "description": description or "", "due": due, "status": OUVERT}
        self.listes.setdefault(l, []).append(i)
        self.touche(l, i["uid"])
        return i

    def changer(self, l, i, **v):
        if any(i.get(k) != x for k, x in v.items()):
            i.update(v)
            self.touche(l, i["uid"])
        return i

    def retirer(self, l, i):
        self.listes[l] = [x for x in self.listes[l] if x["uid"] != i["uid"]]
        self.touche(l, i["uid"])

    def ecrire_texte(self, e, valeur):
        if self.textes.get(e) != valeur:
            self.textes[e] = valeur
            self.touche(e, "")


def difference(avant, voulu, renommer=lambda l: True):
    """Les opérations qui mènent de l'un à l'autre. renommer(l) faux : dans cette liste, changer de nom = retirer puis ajouter (Bring)."""
    O = []
    for l in sorted(set(avant.listes) | set(voulu.listes)):
        A = {i["uid"]: i for i in avant.listes.get(l, [])}
        V = {i["uid"]: i for i in voulu.listes.get(l, [])}
        g = lambda u: sorted(voulu.gestes.get((l, u), ()))
        for u, i in V.items():
            a = A.get(u)
            if a is None:
                O.append({"v": "ajouter", "l": l, "t": i["summary"], "d": i["description"], "q": i["due"], "gs": g(u), "_u": u})
                continue
            if a["summary"] != i["summary"] and not renommer(l):
                O.append({"v": "retirer", "l": l, "u": u, "t": a["summary"], "si": empreinte(a), "gs": g(u), "_avant": a})
                O.append({"v": "ajouter", "l": l, "t": i["summary"], "d": i["description"], "q": i["due"], "gs": g(u), "_u": u, "_ancien": u})
                continue
            d = {c: i[k] for k, c in CHAMPS if a[k] != i[k]}
            if d:
                O.append({"v": "changer", "l": l, "u": u, "t": i["summary"], "d": i["description"], "q": i["due"], "si": empreinte(a), "gs": g(u), "_avant": a, "_quoi": sorted(d)})
            if a["status"] != i["status"]:
                O.append({"v": "cocher" if i["status"] == FAIT else "rouvrir", "l": l, "u": u, "t": i["summary"], "si": empreinte(i if d else a), "gs": g(u), "_avant": a})
        for u, a in A.items():
            if u not in V:
                O.append({"v": "retirer", "l": l, "u": u, "t": a["summary"], "si": empreinte(a), "gs": g(u), "_avant": a})
    for e in sorted(voulu.textes):
        if voulu.textes[e] != avant.textes.get(e):
            O.append({"v": "texte", "l": e, "t": voulu.textes[e], "si": hashlib.md5(str(avant.textes.get(e) or "").encode()).hexdigest(), "gs": sorted(voulu.gestes.get((e, ""), ())), "_avant": avant.textes.get(e) or ""})
    # retirer avant d'ajouter, et les textes en premier (l'onglet d'un article est connu avant qu'il n'apparaisse)
    rang = {"texte": 0, "retirer": 1, "changer": 2, "ajouter": 3, "cocher": 4, "rouvrir": 4}
    O.sort(key=lambda o: rang[o["v"]])
    # une ligne qui cite une ligne pas encore créée passe après elle ; « k » : la porte retiendra le numéro donné par la maison
    cites = {x for o in O for x in _NEUF.findall(o.get("d") or "")}
    for o in O:
        if o.get("_u") in cites:
            o["k"] = o["_u"]
    fait, L = {o["_u"] for o in O if o.get("k")}, []
    while O:
        libres = [o for o in O if not (set(_NEUF.findall(o.get("d") or "")) & fait)] or O[:]
        L += libres
        fait -= {o.get("k") for o in libres}
        O = [o for o in O if not any(o is x for x in libres)]
    return [dict(o, n=k) for k, o in enumerate(L, 1)]


def resoudre(o, numeros):
    """L'opération avec les vrais numéros donnés par la maison à la place des provisoires."""
    d = o.get("d")
    return dict(o, d=_NEUF.sub(lambda m: numeros.get(m.group(0), m.group(0)), d)) if d and "§" in d else o


def pour_la_porte(o):
    """Ce que la maison reçoit : rien de plus que le geste."""
    return {k: v for k, v in o.items() if not k.startswith("_") and k != "gs" and v is not None}


def signature(o):
    """Une opération acceptée une fois peut être refaite telle quelle, rien d'autre."""
    return "s" + hashlib.md5("|".join(str(o.get(k) if o.get(k) is not None else "") for k in ("v", "l", "u", "t", "d", "q")).encode()).hexdigest()[:12]  # une lettre devant : fait de chiffres seuls, la maison en ferait un nombre


def meme_moment(a, b):
    if a == b:
        return True
    if not a or not b:
        return False
    try:
        x, y = dt.datetime.fromisoformat(a), dt.datetime.fromisoformat(b)
    except ValueError:
        return False
    if (x.tzinfo is None) != (y.tzinfo is None):
        x, y = x.replace(tzinfo=None), y.replace(tzinfo=None)
    return x == y and (len(a) > 10) == (len(b) > 10)


def verifier(ops, avant, relu, deja=()):
    """Relit ce qui a vraiment changé. → {n: ("fait" | "manque" | "different", raison, uid)}.
    Une ligne ajoutée est reconnue parce qu'elle n'était pas là avant : deux articles au même nom ne se confondent pas."""
    R, pris, numeros = {}, set(deja), {}
    for o in ops:
        o = resoudre(o, numeros)
        l, v = o["l"], o["v"]
        if v == "texte":
            lu = relu.textes.get(l)
            R[o["n"]] = ("fait", "", None) if lu == o["t"] else ("manque", "pas enregistré", None)
            continue
        L = relu.listes.get(l)
        if L is None:
            R[o["n"]] = ("manque", "liste illisible", None)
            continue
        i = next((x for x in L if o.get("u") and x["uid"] == o["u"]), None)
        if v == "ajouter":
            avant_l = {x["uid"] for x in avant.listes.get(l, [])}
            C = [x for x in L if x["uid"] not in avant_l and (l, x["uid"]) not in pris and x["summary"].strip() == o["t"].strip()]
            bon = [x for x in C if (x["description"] or "") == (o.get("d") or "") and meme_moment(x["due"], o.get("q"))]
            if bon:
                pris.add((l, bon[0]["uid"]))
                R[o["n"]] = ("fait", "", bon[0]["uid"])
                numeros[o.get("_u")] = bon[0]["uid"]
            elif C:
                pris.add((l, C[0]["uid"]))
                numeros[o.get("_u")] = C[0]["uid"]
                R[o["n"]] = ("different", "changé juste après", C[0]["uid"])
            else:
                R[o["n"]] = ("manque", "pas dans la liste", None)
        elif v == "retirer":
            R[o["n"]] = ("fait", "", o["u"]) if not i else ("manque", "toujours dans la liste", o["u"]) if empreinte(i) == o["si"] else ("different", "changé entre-temps, laissé tel quel", o["u"])
        elif v == "changer":
            if not i:
                R[o["n"]] = ("manque", "la ligne n'existe plus", o["u"])
            elif i["summary"] == o["t"] and (i["description"] or "") == (o.get("d") or "") and meme_moment(i["due"], o.get("q")):
                R[o["n"]] = ("fait", "", o["u"])
            elif empreinte(i) == o["si"]:
                R[o["n"]] = ("manque", "pas changé", o["u"])
            else:
                R[o["n"]] = ("different", "changé par quelqu'un d'autre", o["u"])
        else:
            uid = o["u"]
            veut = FAIT if v == "cocher" else OUVERT
            if not i:
                R[o["n"]] = ("fait", "", uid) if v == "cocher" and uid else ("manque", "la ligne n'existe plus", uid)
            else:
                R[o["n"]] = ("fait", "", uid) if i["status"] == veut else ("manque", "pas coché" if v == "cocher" else "toujours coché", uid)
    return R
