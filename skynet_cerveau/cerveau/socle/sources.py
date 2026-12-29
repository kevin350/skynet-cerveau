"""Un adaptateur par source. Chacun sait deux choses, et seulement deux :
- lire  : une ligne de la maison → des choses de la base (même format pour tout) ;
- poser : un geste (ajouter, changer, retirer, cocher, lier) → une retouche de l'état des listes (listes.Etat).
Vérifier, reprendre et annuler ne dépendent pas de la source : ils se déduisent de l'état (listes.py).

Une sorte inconnue n'est pas une erreur : elle vit dans la base, avec les mêmes gestes. Ajouter une sorte ne demande pas de code.
Aucun nom, lieu ni magasin du foyer ici : tout est lu dans la maison."""
import datetime as dt
import json
import re
from email.header import decode_header, make_header

from savoir import plat

from . import listes
from .base import DIT, PROUVE

VERBES = ("ajouter", "changer", "retirer", "cocher", "lier", "delier")
JC = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")


class Refus(Exception):
    """Ce geste ne peut pas se faire, et voici pourquoi (dit tel quel à l'utilisateur)."""


def cle(t):
    """Le même produit, au pluriel ou non : « Œufs » = « oeuf », « Pommes de terre » = « pomme de terre »."""
    return " ".join(m[:-1] if len(m) > 3 and m[-1] in "sx" else m for m in plat(t).split())


def en_clair(t):
    """Un expéditeur encore codé (« =?UTF-8?Q?Lo=C3=AFc_… ») : son vrai nom."""
    if "=?" not in str(t or ""):
        return t
    try:
        return str(make_header(decode_header(t)))
    except (ValueError, LookupError):
        return t


def objet(t, prefixe=""):
    t = (t or "").strip()
    if prefixe and t.startswith(prefixe):
        t = t[len(prefixe):].strip()
    try:
        d = json.loads(t or "{}")
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


ecrire = lambda d: json.dumps(d, ensure_ascii=False, separators=(",", ":"))


def nombre(x):
    if x is None:
        return ""
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",")


# ---------------------------------------------------------------- quantités
UNITES = {"g": ("g", 1), "gr": ("g", 1), "gramme": ("g", 1), "kg": ("g", 1000), "kilo": ("g", 1000), "ml": ("ml", 1), "cl": ("ml", 10), "l": ("ml", 1000), "litre": ("ml", 1000)}
PAQUETS = {"boite", "pot", "paquet", "sachet", "bouteille", "barquette", "brique", "pack", "plaquette", "bocal", "tube", "botte", "filet", "canette", "etui", "lot"}  # ce qu'on met dans le panier : c'est le compteur « ×N » de la carte
_QTE = re.compile(r"^(?:env(?:iron|\.)?\s*)?(\d+(?:[.,]\d+)?)\s*([^\W\d_]+)?\.?$")


def quantite(t):
    """« 1,2 kg » → (1200, "g") ; « 6 boîtes » → (6, "boîte") ; « 8 » → (8, ""). Autre chose → None."""
    m = _QTE.match(str(t or "").strip())
    if not m:
        return None
    n, u = float(m.group(1).replace(",", ".")), (m.group(2) or "")
    k = UNITES.get(cle(u))
    return (n * k[1], k[0]) if k else (n, u[:-1] if len(u) > 3 and u[-1] in "sx" else u)


def en_paquets(g):
    """Le compteur « ×N » : dit tel quel, ou « 6 boîtes », ou « 2 » tout court. 8 tranches ou 44 galettes ne sont pas des paquets."""
    q, u = g.get("quantite"), cle(g.get("unite"))
    if g.get("nombre"):  # « ×6 » et « 6 boîtes » : une seule fois
        if u in PAQUETS or not u and q == g["nombre"]:
            g.pop("quantite", None)
            g.pop("unite", None)
        d = quantite(g.get("detail"))
        if d and d[0] == g["nombre"] and cle(d[1]) in PAQUETS or cle(g.get("detail")) in PAQUETS:
            g.pop("detail")
    if not g.get("nombre") and q is not None and 0 < float(q) <= 99 and float(q) == int(q) and (u in PAQUETS or not u and float(q) <= 24):
        g["nombre"] = int(q)
        g.pop("quantite", None)
        g.pop("unite", None)
    return g


def couper_titre(g):
    """Un article = un mot simple : ce qui déborde passe dans la précision, au lieu d'être coupé au milieu."""
    t = str(g.get("titre") or "").strip()
    if len(t) > 40 or "(" in t:
        a = re.split(r"\s*[(,;:]", t, maxsplit=1)[0].strip()
        if len(a) > 40:
            a = a[:41].rsplit(" ", 1)[0].strip()
        if a and a != t:
            r = t[len(a):].strip(" (),;:")
            g["titre"] = a
            if r and r not in str(g.get("detail") or ""):
                g["detail"] = ", ".join(x for x in (r, g.get("detail")) if x)
    return g


def dire_quantite(n, u):
    if n is None:
        return ""
    k = UNITES.get(cle(u))
    if k and k[1] != 1:
        n, u = float(n) * k[1], k[0]
    if u == "g":
        return nombre(n / 1000) + " kg" if n >= 1000 else nombre(n) + " g"
    if u == "ml":
        return nombre(n / 1000) + " L" if n >= 1000 else nombre(n / 10) + " cl"
    if not u:
        return nombre(n)
    return f"{nombre(n)} {u}" + ("s" if n >= 2 and u[-1] not in "sxz" else "")


# ---------------------------------------------------------------- le socle commun
class Source:
    nom, listes, sortes, renommer, verbes = "", (), (), True, VERBES

    def __init__(self, base, opts=None):
        self.base, self.opts = base, opts or {}

    def lire(self, liste, i):
        """→ [choses], chacune avec sa référence ; « _dans » et « _liens » deviennent des liens."""
        return []

    def apres(self, vus):
        """Une fois toute la source lue."""

    def refuser(self, g):
        raise Refus("Je ne sais pas faire ça ici.")

    def poser(self, E, g, c):
        return getattr(self, "p_" + g["verbe"], lambda *a: self.refuser(g))(E, g, c)

    def _ligne(self, E, c, seule_ouverte=True):
        l, uid = c["plus"].get("_l") or self.listes[0], c["ref"].split("/")[0]
        i = E.trouver(l, uid)
        if not i:
            raise Refus(f"« {c['titre']} » n'est plus dans la liste.")
        if seule_ouverte and i["status"] != listes.OUVERT:
            raise Refus(f"« {c['titre']} » est déjà fait.")
        return l, i

    def p_retirer(self, E, g, c):
        l, i = self._ligne(E, c)
        E.retirer(l, i)

    def p_cocher(self, E, g, c):
        l, i = self._ligne(E, c)
        E.changer(l, i, status=listes.FAIT)


# ---------------------------------------------------------------- rappels et routines
_TAG = re.compile(r"^\[(\w+)\]\s?(.*)$")


class Rappels(Source):
    nom, listes, sortes = "rappels", ("todo.skynet_rappels",), ("rappel", "routine", "anniversaire")

    def lire(self, l, i):
        tags, note = {}, []
        for x in (i.get("description") or "").split("\n"):
            m = _TAG.match(x)
            if m:
                tags[m.group(1)] = m.group(2)
            elif x.strip():
                note.append(x)
        lieu, mail = objet(tags.get("lieu")) or {}, objet(tags.get("mail")) or {}
        c = {"sorte": "routine" if "routine" in tags else "anniversaire" if "anniv" in tags else "rappel", "titre": i.get("summary") or "", "debut": i.get("due") or None,
             "etat": "fait" if i.get("status") == listes.FAIT else "valide", "lieu": lieu.get("n") or None, "ref": i["uid"], "confiance": DIT,
             "plus": {k: v for k, v in {"note": "\n".join(note), "tags": sorted(tags), "route": lieu.get("m"), "agenda": lieu.get("ag"), "_l": l}.items() if v}}
        c["_liens"] = [("vient_de", "mails", mail["m"])] if mail.get("m") else []
        return [c]

    def _quand(self, g):
        q = str(g.get("quand") or "").strip()
        if not q:
            return None
        try:
            d = dt.datetime.fromisoformat(q)
        except ValueError:
            raise Refus("Je n'ai pas compris le moment.")
        if len(q) <= 10:
            d = d.replace(hour=9)
        d = self.base.local(d)
        if d < self.base.horloge() - dt.timedelta(minutes=1):
            raise Refus("Ce moment est déjà passé.")
        return d.isoformat(timespec="seconds")

    def _lieu(self, g):
        """Un magasin connu : la maison calcule le départ. Sinon le lieu reste écrit en clair dans la note."""
        x = g.get("lieu")
        if not x:
            return "", ""
        c = self.base.chose(x) or next((m for m in self.base.choses("magasin") if cle(m["titre"]) == cle(x)), None)
        p = (c or {}).get("plus") or {}
        if c and p.get("la") is not None:
            return "[lieu] " + ecrire({"n": c["titre"], "la": p["la"], "lo": p["lo"], "m": p.get("route") or 0, "g": 5}), ""
        return "", "Lieu : " + (c["titre"] if c else str(x))

    def p_ajouter(self, E, g, c):
        q = self._quand(g)
        if not q:
            raise Refus("Il me faut un jour et une heure pour ce rappel.")
        t = g["titre"].strip()[:120]
        M = [i for i in E.ouvertes(self.listes[0]) if cle(i["summary"]) == cle(t) and "[routine]" not in i["description"]]
        if meme := next((i for i in M if listes.meme_moment(i["due"], q)), None):
            return {"deja": "Ce rappel existe déjà.", "uid": meme["uid"]}
        if M and not g.get("serie"):  # 0.68.0 : la même chose à plusieurs moments, demandée d'un coup, est une série ; seule, elle ferait un double
            raise Refus(f"Un rappel « {M[0]['summary']} » existe déjà, à un autre moment.")
        lieu, clair = self._lieu(g)
        note = str(g.get("detail") or "").replace("[", "(").replace("]", ")").strip()[:400]
        i = E.ajouter(self.listes[0], t, "\n".join(x for x in ("Lié par Skynet.", lieu, clair, note) if x), q)
        return {"uid": i["uid"]}

    def p_changer(self, E, g, c):
        l, i = self._ligne(E, c)
        v, d = {}, i["description"]
        if g.get("titre") and g["titre"].strip() != i["summary"]:
            v["summary"] = g["titre"].strip()[:120]
        if g.get("quand"):
            q = self._quand(g)
            if not listes.meme_moment(q, i["due"]):
                v["due"] = q
        note = str(g.get("detail") or "").replace("[", "(").replace("]", ")").strip()[:400]
        if note and note not in d:
            d += ("\n" if d else "") + note
        if g.get("lieu"):
            lieu, clair = self._lieu(g)
            if lieu:
                d = "\n".join([x for x in d.split("\n") if not x.startswith("[lieu]")] + [lieu])
            elif clair not in d:
                d += ("\n" if d else "") + clair
        if d != i["description"]:
            v["description"] = d
        if not v:
            return {"deja": "C'est déjà le cas."}
        E.changer(l, i, **v)
        return {"uid": i["uid"]}

    def p_retirer(self, E, g, c):  # un rappel ne se supprime pas : il se coche
        return self.p_cocher(E, g, c)


# ---------------------------------------------------------------- courses (Bring)
MAGASIN_TEXTE = "input_text.courses_magasin_cette_fois"
_POUR = re.compile(r"pour « (.+?) »")


class Courses(Source):
    nom, listes, sortes, renommer = "courses", ("todo.maison", "todo.hors_courses", "todo.hors_budget"), ("article",), False

    @staticmethod
    def detail(d):
        """La précision d'un article : « ×2 · 400 g · pour « … » · choix : … »."""
        r = {"nombre": None, "quantite": None, "unite": None, "pour": [], "reste": []}
        for x in [x.strip() for x in str(d or "").split("·") if x.strip()]:
            m = re.fullmatch(r"[×xX]\s*(\d{1,2})", x)
            if m:
                r["nombre"] = int(m.group(1))
            elif _POUR.search(x):
                r["pour"] += _POUR.findall(x)
            elif r["quantite"] is None and quantite(x):
                r["quantite"], r["unite"] = quantite(x)
            else:
                r["reste"].append(x)
        return r

    @staticmethod
    def ecrire_detail(r):
        L = [f"×{r['nombre']}"] if (r.get("nombre") or 0) > 1 else []
        L += [dire_quantite(r["quantite"], r["unite"])] if r.get("quantite") is not None else []
        return " · ".join(L + list(r.get("reste") or []) + [f"pour « {p} »" for p in dict.fromkeys(r.get("pour") or [])])[:250]

    def lire(self, l, i):
        r = self.detail(i.get("description"))
        return [{"sorte": "article", "titre": i.get("summary") or "", "etat": "fait" if i.get("status") == listes.FAIT else "valide", "ref": i["uid"], "confiance": DIT,
                 "quantite": r["quantite"] if r["quantite"] is not None else r["nombre"], "unite": r["unite"] or None,
                 "plus": {k: v for k, v in {"nombre": r["nombre"], "pour": r["pour"], "note": " · ".join(r["reste"]), "cle": cle(i.get("summary")), "_l": l}.items() if v}}]

    # ---- quel magasin
    def habituel(self, titre):
        k = cle(titre)
        v = self.base.sait("produit:" + k, "magasin")
        if v:
            return v
        for f in self.base.faits(attribut="magasin_famille"):  # une règle dite pour toute une famille (« fruits et légumes »)
            if k in f["valeur"]["mots"] or k.split(" ")[0] in f["valeur"]["mots"]:
                return f["valeur"]["ou"]
        return ""

    def magasin(self, titre, E=None):
        t = (E.textes if E else {}).get(MAGASIN_TEXTE) or ""
        for x in t.split("|"):
            n, _, m = x.rpartition("=")
            if n == titre and m in ("B", "D"):
                return m
        return self.habituel(titre) or "D"

    def _carte(self, titre, E):
        """L'onglet où la carte des courses mettrait cet article d'elle-même : ce qu'on lui a dit, sinon ses mots connus, sinon le Drive."""
        for x in (E.textes.get(MAGASIN_TEXTE) or "").split("|"):
            n, _, m = x.rpartition("=")
            if n == titre and m in ("B", "D"):
                return m
        return next((f["valeur"] for f in self.base.faits("produit:" + cle(titre), "magasin") if f["source"] in ("carnet_courses", "courses_ub")), "D")

    def _ranger(self, E, titre, ou):
        """Dans quel onglet : même mémoire « pour cette fois » que la carte des courses. Elle tient en 255 caractères : on n'y retire que ce qui n'est plus dans la liste."""
        if ou not in ("B", "D") or ou == self._carte(titre, E):
            return ""
        P = [x for x in (E.textes.get(MAGASIN_TEXTE) or "").split("|") if x and x not in ("unknown", "unavailable") and x.rpartition("=")[0] != titre] + [f"{titre.replace('|', ' ')}={ou}"]
        if len("|".join(P)) > 255:
            L = {i["summary"] for i in E.ouvertes(self.listes[0])} | {titre}
            for x in list(P):
                if len("|".join(P)) <= 255:
                    break
                if x.rpartition("=")[0] not in L:
                    P.remove(x)
        if len("|".join(P)) > 255:
            return "Plus de place pour ranger cet article dans son onglet : à déplacer à la main."
        E.ecrire_texte(MAGASIN_TEXTE, "|".join(P))
        return ""

    def _voulu(self, g):
        en_paquets(g)
        r = {"nombre": int(g["nombre"]) if g.get("nombre") else None, "quantite": None, "unite": None, "pour": [g["pour"][:60]] if g.get("pour") else [], "reste": []}
        if g.get("quantite") is not None:
            u = str(g.get("unite") or "")
            k = UNITES.get(cle(u))
            r["quantite"], r["unite"] = (float(g["quantite"]) * k[1], k[0]) if k else (float(g["quantite"]), u[:-1] if len(u) > 3 and u[-1] in "sx" else u)
        if g.get("detail"):
            r["reste"] = [str(g["detail"]).replace("·", ",")[:80]]
        return r

    def p_ajouter(self, E, g, c):
        l = {"hors courses": self.listes[1], "hors budget": self.listes[2]}.get(plat(g.get("ou")), self.listes[0])
        t = couper_titre(g)["titre"].strip()[:40]
        w, x = self._voulu(g), next((i for i in E.ouvertes(l) if cle(i["summary"]) == cle(t)), None)
        ou = {"biocoop": "B", "drive": "D", "b": "B", "d": "D"}.get(plat(g.get("ou")), "")
        r = {}
        if x is None:
            i = E.ajouter(l, t, self.ecrire_detail(w))
            r["uid"] = i["uid"]
        else:
            i, a, r["uid"] = x, self.detail(x["description"]), x["uid"]
            n = dict(a, pour=a["pour"] + [p for p in w["pour"] if p not in a["pour"]], reste=a["reste"] + [q for q in w["reste"] if q not in a["reste"]])
            deja_pour = bool(w["pour"]) and w["pour"][0] in a["pour"]
            if w["quantite"] is not None:
                if a["quantite"] is None or deja_pour:
                    n["quantite"], n["unite"] = w["quantite"], w["unite"]
                elif cle(a["unite"] or "") == cle(w["unite"] or ""):
                    n["quantite"] = a["quantite"] + w["quantite"] if w["pour"] else w["quantite"]
                else:
                    n["reste"] = n["reste"] + [dire_quantite(w["quantite"], w["unite"])] if dire_quantite(w["quantite"], w["unite"]) not in n["reste"] else n["reste"]
            if w["nombre"]:  # pour une occasion : en plus de ce qui était prévu ; sinon c'est le nouveau nombre
                n["nombre"] = (a["nombre"] or 1) + w["nombre"] if w["pour"] and not deja_pour else w["nombre"]
                if deja_pour or not w["pour"]:
                    n["quantite"], n["unite"] = w["quantite"], w["unite"]
            d = self.ecrire_detail(n)
            if d != self.ecrire_detail(a):
                E.changer(l, i, description=d)
                fera = f"×{n['nombre']}" if n["nombre"] and n["nombre"] != a["nombre"] else dire_quantite(n["quantite"], n["unite"]) if n["quantite"] is not None and n["quantite"] != a["quantite"] else ""
                r["avis"] = "Déjà dans ta liste" + (f" pour {' et '.join(a['pour'])}" if a["pour"] and not deja_pour else "") + (f" : ça fera {fera} en tout." if fera else " : je complète la ligne.")
                avant, voulu = self.magasin(i["summary"], E), ou or self.habituel(t)
                if l == self.listes[0] and voulu and voulu != avant:  # une ligne n'a qu'un magasin : ce qui était prévu pour autre chose change aussi, ça se dit
                    r["avis"] += f" Tout passe {'au Drive' if voulu == 'D' else 'à Biocoop'}."
            else:
                r["deja"] = "Déjà dans ta liste."
        if l == self.listes[0]:
            p = self._ranger(E, i["summary"], ou or self.habituel(t))
            if p:
                r["avis"] = p
        return r

    def p_changer(self, E, g, c):
        l, i = self._ligne(E, c)
        a, w = self.detail(i["description"]), self._voulu(g)
        n = dict(a, pour=a["pour"] + [p for p in w["pour"] if p not in a["pour"]], reste=a["reste"] + [q for q in w["reste"] if q not in a["reste"]])
        for k in ("nombre", "quantite", "unite"):
            if w[k] is not None or k != "unite" and (w["nombre"] or w["quantite"] is not None):
                n[k] = w[k]
        v = {"description": self.ecrire_detail(n)}
        if g.get("titre") and g["titre"].strip() != i["summary"]:
            v["summary"] = g["titre"].strip()[:40]
        E.changer(l, i, **v)
        ou = {"biocoop": "B", "drive": "D", "b": "B", "d": "D"}.get(plat(g.get("ou")), "")
        r = {"uid": i["uid"]}
        if ou and l == self.listes[0]:
            p = self._ranger(E, i["summary"], ou)
            if p:
                r["avis"] = p
        return r


# ---------------------------------------------------------------- sujets et agenda : une ligne qui porte d'autres choses
ELEMENTS = ("achat", "attente", "note", "apres", "preparation")


class Porteur(Source):
    """Une ligne JSON avec des rappels liés (ra, rt), des mails (ml, mt) et des éléments (li)."""

    def _elements(self, uid, d, l):
        L = []
        for x in d.get("li") or []:
            if isinstance(x, dict) and x.get("id"):
                k = "apres" if x.get("k") == "rappel" else x.get("k") or "note"
                L.append({"sorte": k, "titre": x.get("t") or "", "etat": "fait" if x.get("o") else "valide", "qui": x.get("d") if k == "attente" else None, "ref": f"{uid}/{x['id']}", "confiance": DIT, "_dans": uid,
                          "plus": {a: b for a, b in {"detail": "" if k == "attente" else x.get("d"), "pourquoi": x.get("w"), "apres": x.get("ap"), "relance": x.get("r"), "_l": l}.items() if b}})
        return L

    def _corps(self, E, c):
        l, i = self._ligne(E, c)
        d = objet(i["description"])
        if d is None:
            raise Refus(f"La fiche « {c['titre']} » est illisible : je n'y touche pas.")
        return l, i, d

    def element(self, E, g, porteur, idn):
        """Ajoute un élément dans un sujet ou une chose de l'agenda."""
        l, i, d = self._corps(E, porteur)
        L = d.setdefault("li", [])
        k = {"apres": "rappel"}.get(g["sorte"], g["sorte"])
        y = next((x for x in L if cle(x.get("t")) == cle(g["titre"]) and x.get("k") == k and not x.get("o")), None)
        if y:
            return {"deja": "Déjà lié à ce sujet.", "uid": f"{i['uid']}/{y['id']}"}
        x = {"id": idn, "k": k, "t": g["titre"].strip()[:160], "d": str(g.get("qui") if g["sorte"] == "attente" and g.get("qui") else g.get("detail") or "")[:2000], "w": str(g.get("pourquoi") or "")[:160]}
        ap = self.base.chose(g["apres"]) if g.get("apres") else None
        if ap:
            x["ap"] = ap["ref"].split("/")[-1]
        L.append(x)
        E.changer(l, i, description=ecrire(d))
        return {"uid": f"{i['uid']}/{idn}"}

    def sur_element(self, E, g, c):
        """Changer, cocher ou retirer un élément : la même ligne de la maison, relue puis réécrite."""
        l, i, d = self._corps(E, dict(c, ref=c["ref"].split("/")[0]))
        x = next((x for x in d.get("li") or [] if x.get("id") == c["ref"].split("/")[1]), None)
        if not x:
            raise Refus(f"« {c['titre']} » n'est plus lié à ce sujet.")
        if g["verbe"] == "retirer":
            d["li"] = [y for y in d["li"] if y is not x]
        elif g["verbe"] == "cocher":
            x["o"] = 1
        elif g["verbe"] == "changer":
            for a, b in (("t", "titre"), ("d", "qui" if c["sorte"] == "attente" else "detail")):
                if g.get(b):
                    x[a] = str(g[b])
        else:
            self.refuser(g)
        E.changer(l, i, description=ecrire(d))
        return {"uid": c["ref"]}

    def rattacher(self, E, porteur, genre, uid, titre, oter=False, mail=None):
        l, i, d = self._corps(E, porteur)
        A, B = ("ra", "rt") if genre == "rappel" else ("ml", "mt")
        L = d.setdefault(A, [])
        if oter:
            if uid not in L:
                return {"deja": "Ce n'est pas lié."}
            d[A] = [u for u in L if u != uid]
            (d.get(B) or {}).pop(uid, None)
        else:
            if uid in L:
                return {"deja": "Déjà lié à ce sujet.", "uid": i["uid"]}
            L.append(uid)
            d.setdefault(B, {})[uid] = titre[:120] if genre == "rappel" else mail or {"o": titre[:80]}
        E.changer(l, i, description=ecrire(d))
        return {"uid": i["uid"]}


class Sujets(Porteur):
    nom, listes, sortes = "sujets", ("todo.skynet_suivis",), ("sujet", "magasin")

    def lire(self, l, i):
        d, k = objet(i.get("description")), None
        if d is None:
            return []
        k = d.get("k")
        if k == "mag":
            L = [{"sorte": "magasin", "titre": m.get("n") or "", "lieu": m.get("v") or None, "ref": f"{i['uid']}/{m['id']}", "confiance": DIT,
                  "plus": {a: b for a, b in {"route": m.get("r"), "la": m.get("la"), "lo": m.get("lo"), "horaires": m.get("h"), "exception": m.get("x"), "habitude": m.get("j"), "y_prend": m.get("a"), "verifie": m.get("hv"), "_l": l}.items() if b not in (None, "")}}
                 for m in d.get("L") or [] if m.get("id")]
            return L
        if k not in ("suj", "app", "drive") and not d.get("deb"):
            return []
        etat = "valide" if i.get("status") == listes.OUVERT and d.get("e", "on") == "on" else "abandonne" if d.get("e") == "aba" else "fait"
        c = {"sorte": "sujet" if k == "suj" else "suivi", "titre": d.get("n") if k in ("suj", "app") else (i.get("summary") or ""), "etat": etat, "ref": i["uid"], "confiance": DIT,
             "debut": d.get("deb"), "fin": d.get("lim") or (d.get("fin") if d.get("deb") and len(str(d.get("fin") or "")) > 8 else None) or None, "lieu": d.get("ad") or d.get("d") if d.get("deb") else None,
             "plus": {a: b for a, b in {"but": d.get("but"), "fini_quand": d.get("fin") if k == "suj" else None, "savoir": d.get("sav"), "etapes": [str(x.get("t") or "") + (" (fait)" if x.get("o") else "") for x in d.get("st") or [] if isinstance(x, dict)], "affaire": d.get("af"), "_l": l,
                                                         "alias": " ".join(str(x) for x in (d.get("q"), d.get("pf")) if x) if d.get("deb") else None, "infos": d.get("sp") if d.get("deb") else None, "route": d.get("m") if d.get("deb") else None}.items() if b}}
        c["_contient"] = [("rappels", u) for u in d.get("ra") or [] if isinstance(u, str)] if isinstance(d.get("ra"), list) else []
        c["_contient"] += [("mails", u) for u in d.get("ml") or [] if isinstance(u, str)] if isinstance(d.get("ml"), list) else []
        return [c] + (self._elements(i["uid"], d, l) if k == "suj" else [])

    def p_ajouter(self, E, g, c):
        if g["sorte"] != "sujet":
            self.refuser(g)
        t = g["titre"].strip()[:60]
        if any(cle((objet(i["description"]) or {}).get("n")) == cle(t) for i in E.ouvertes(self.listes[0])):
            raise Refus(f"Un sujet « {t} » existe déjà.")
        n = self.base.maintenant()
        d = {"k": "suj", "e": "on", "go": n, "cr": n, "n": t, "but": str(g.get("detail") or "")[:200], "lim": str(g.get("quand") or "")[:10], "fin": "", "sav": [], "non": ["lu", "fin", "rel"], "st": [], "ra": [], "rt": {}, "ml": [], "mt": {}, "li": []}
        return {"uid": E.ajouter(self.listes[0], "Sujet : " + t, ecrire(d))["uid"]}

    def p_changer(self, E, g, c):
        if "/" in c["ref"]:
            self.refuser(g) if c["sorte"] == "magasin" else None
            return self.sur_element(E, g, c)
        l, i, d = self._corps(E, c)
        for a, b, m in (("n", "titre", 60), ("but", "detail", 200), ("lim", "quand", 10)):
            if g.get(b):
                d[a] = str(g[b])[:m]
        E.changer(l, i, description=ecrire(d), **({"summary": "Sujet : " + d["n"]} if g.get("titre") else {}))
        return {"uid": i["uid"]}

    def p_cocher(self, E, g, c, etat="fin"):
        if "/" in c["ref"]:
            return self.sur_element(E, g, c)
        l, i, d = self._corps(E, c)
        if d.get("k") != "suj":
            raise Refus("Ce suivi se gère depuis « Tes suivis ».")
        d["e"] = etat
        E.changer(l, i, description=ecrire(d), status=listes.FAIT)
        return {"uid": i["uid"]}

    def p_retirer(self, E, g, c):
        return self.sur_element(E, g, c) if "/" in c["ref"] else self.p_cocher(E, g, c, "aba")


# Les étapes d'une chose de l'agenda : quand elles existent, comment on sait qu'elles sont réglées, comment on les règle. Des données, pas du code.
ETAPES = {
    "repas": {"titre": "Choisir le repas", "pour": "r", "champ": "rp", "si": ("rec", "invites>=3"), "forme": "liste"},
    "invite": {"titre": "Mode invité", "pour": "r", "champ": "inv", "si": (), "forme": "oui_non"},
    "robot": {"titre": "Robot avant l'arrivée", "pour": "r", "champ": "rob", "si": (), "forme": "oui_non", "regle_maison": "Tout le bas à 09:30 le jour même : heure fixe de la maison, la même quelle que soit l'heure d'arrivée. Seul oui ou non se choisit ici ; à une autre heure, c'est un ordre à la maison, dit au plus deux jours avant."},
}


FETES = re.compile(r"(?:gouter|anniversaire|anniv|repas|dejeuner|diner|brunch|apero|aperitif|barbecue|fete|soiree|raclette|reveillon|bapteme|cremaillere|pique nique)\b")


class Agenda(Porteur):
    nom, listes, sortes = "agenda", ("todo.skynet_agenda",), ("evenement", "etape")
    GENRE = {"r": "On reçoit", "v": "On est invités", "s": "Sortie", "a": "Absents"}
    GENRES = {"reception": "r", "invitation": "v", "sortie": "s", "absence": "a"}

    def lire(self, l, i):
        d = objet(i.get("description"))
        if not d or d.get("k") != "ev" or not d.get("j"):
            return []
        h, inv = {"midi": "12:00", "soir": "19:00"}.get(d.get("h"), d.get("h")), (d.get("a") or 0) + (d.get("e") or 0)
        z = str(d.get("f") or d["j"])  # le dernier jour : dit pour une absence, compté en nuits s'ils dorment là, le lendemain après minuit
        nuits = d["do"] if isinstance(d.get("do"), int) else 0
        if z == d["j"] and (nuits or d.get("fi") and h and d["fi"] <= h):
            z = (dt.date.fromisoformat(d["j"]) + dt.timedelta(days=nuits or 1)).isoformat()
        t = d.get("q") or ""
        dit = t[:1].lower() + t[1:] if d.get("t") == "r" and re.match(r"(?:Les?|La|Des|Une?|Mes|Mon|Ma|Nos|Notre)\s|L['’]", t) else t  # « On reçoit les cousins »
        fete = d.get("t") == "r" and FETES.match(plat(t))  # 0.67.0 : « Goûter d'anniversaire de Lou » se suffit, « On reçoit Goûter… » ne se dit pas
        c = {"sorte": "evenement", "titre": t if fete else f"{self.GENRE.get(d.get('t'), 'Agenda')} {dit}".strip(), "etat": "valide" if i.get("status") == listes.OUVERT else "fait", "ref": i["uid"], "confiance": DIT,
             "debut": d["j"] + ("T" + h if h else ""), "fin": z + ("T" + d["fi"] if d.get("fi") else ""), "lieu": d.get("l") or None, "qui": t or None,
             "plus": {a: b for a, b in {"genre": d.get("t"), "adultes": d.get("a"), "enfants": d.get("e"), "invites": inv, "note": d.get("n"), "repas": d.get("rp"), "id": d.get("id"), "_l": l}.items() if b}}
        c["_contient"] = [("rappels", u) for u in d.get("ra") or [] if isinstance(u, str)]
        L = [c]
        for k, e in ETAPES.items():
            v = d.get(e["champ"])
            if d.get("t") != e["pour"] or not v and v != 0 and e["si"] and not any(inv >= int(x.split(">=")[1]) if ">=" in x else d.get(x) for x in e["si"]):
                continue
            regle = bool(v) if e["forme"] == "liste" else v in (0, 1)
            L.append({"sorte": "etape", "titre": e["titre"], "etat": "fait" if regle else "propose", "debut": c["debut"], "ref": f"{i['uid']}/@{k}", "confiance": PROUVE, "_dans": i["uid"], "plus": {a: b for a, b in {"etape": k, "valeur": v, "regle_maison": e.get("regle_maison"), "_l": l}.items() if b is not None}})
        return L + self._elements(i["uid"], d, l)

    def _titre(self, d):
        j = dt.date.fromisoformat(d["j"])
        f = dt.date.fromisoformat(d["f"]) if d.get("f") else None
        return f"{JC[j.weekday()]} {j:%d/%m}{f' au {JC[f.weekday()]} {f:%d/%m}' if f else ''} · {self.GENRE.get(d.get('t'), 'Agenda')}{'' if d.get('t') == 'r' else ' :'} {d.get('q') or ''}".strip()

    def _nom(self, t):
        """« On reçoit les voisins » : l'écran écrit déjà « On reçoit », on ne garde que « les voisins »."""
        return re.sub(r"^(?:on reçoit|on est invités(?: chez)?|invités chez|sortie|absents?)\s*:?\s+", "", str(t or "").strip(), flags=re.I)[:80]

    def _jours(self, q, f):
        try:
            j = dt.date.fromisoformat(q[:10])
            z = dt.date.fromisoformat(f[:10]) if len(f) >= 10 else j
        except ValueError:
            raise Refus("Il me faut un jour pour l'agenda.")
        if z < j:
            raise Refus("La fin est avant le début.")
        return j, z

    def p_ajouter(self, E, g, c):
        q, f = str(g.get("quand") or ""), str(g.get("fin") or "")
        j, z = self._jours(q, f)
        genre = self.GENRES.get(plat(g.get("genre")))
        if not genre:
            raise Refus("Pour l'agenda, il me faut savoir si on reçoit, si on est invités, si on sort ou si on est absents. Un artisan qui passe, un appel, une chose à faire : c'est un rappel à cette heure-là.")
        n = (z - j).days
        if n > 1 and genre in "sv":  # plusieurs jours dehors : toute la maison doit le savoir
            genre = "a"
        d = {"ok": True, "k": "ev", "id": "mx" + g["_id"], "t": genre, "j": q[:10], "q": self._nom(g["titre"])}
        if n and genre == "a":
            d["f"] = z.isoformat()
        elif n and genre == "r" and not (n == 1 and f[11:16] and f[11:16] <= "06:00"):
            d["do"] = n
        d.update({k: v for k, v in {"h": "" if q[11:16] == "00:00" else q[11:16], "fi": "" if genre == "a" else f[11:16], "l": g.get("lieu") or "", "n": str(g.get("detail") or "")[:300], "a": int(g.get("adultes") or 0), "e": int(g.get("enfants") or 0)}.items() if v})
        if any((objet(i["description"]) or {}).get("j") == d["j"] and cle((objet(i["description"]) or {}).get("q")) == cle(d["q"]) for i in E.ouvertes(self.listes[0])):
            return {"deja": "C'est déjà dans l'agenda."}
        self._accord(d, g)
        return {"uid": E.ajouter(self.listes[0], self._titre(d), ecrire(d))["uid"]}

    def _accord(self, d, g):
        """« maison » : il a validé qu'on reçoive, la maison s'en occupe. Mode invité aux heures notées ; robot si la place de finir existe (il part à 09:30)."""
        if g.get("maison") and d.get("t") == "r":
            d["inv"] = 1
            if (d.get("h") or "") >= "11:00":
                d["rob"] = 1
            elif d.get("rob") == 1:
                d["rob"] = 0

    def p_changer(self, E, g, c):
        if "/@" in c["ref"]:
            return self.p_cocher(E, g, c)
        if "/" in c["ref"]:
            return self.sur_element(E, g, c)
        l, i, d = self._corps(E, c)
        q, f = str(g.get("quand") or ""), str(g.get("fin") or "")
        if q:
            self._jours(q, "")  # une date illisible est refusée, jamais écrite
        if q and d.get("f"):  # une absence déplacée garde sa durée
            a, _ = self._jours(q, "")
            d["f"] = (a + (dt.date.fromisoformat(d["f"]) - dt.date.fromisoformat(d["j"]))).isoformat()
        note = str(g.get("detail") or "").strip()
        if note and note not in (d.get("n") or ""):  # une précision s'ajoute, elle n'efface pas la sienne
            note = "\n".join(x for x in (d.get("n"), note) if x)[:300]
        for k, v in (("j", q[:10]), ("h", q[11:16]), ("fi", "" if d.get("t") == "a" else f[11:16]), ("q", self._nom(g.get("titre"))), ("l", g.get("lieu")), ("n", note)):
            if v:
                d[k] = v
        if d.get("t") == "a" and len(f) >= 10:
            d["f"] = self._jours(d["j"], f)[1].isoformat()
        if g.get("adultes") or g.get("enfants"):  # le nombre d'invités se redit en entier : « 6 dont 2 enfants » = 4 et 2, « 5 adultes » = 5 et 0
            for k, v in (("a", g.get("adultes")), ("e", g.get("enfants"))):
                d.pop(k, None)
                if v:
                    d[k] = int(v)
        self._accord(d, g)
        E.changer(l, i, description=ecrire(d), summary=self._titre(d))
        return {"uid": i["uid"]}

    def p_cocher(self, E, g, c):
        """Une étape réglée : par une liste, un plat, un oui ou un non. L'écran d'aujourd'hui la voit réglée aussi."""
        if "/@" not in c["ref"]:
            return self.sur_element(E, g, c) if "/" in c["ref"] else Source.p_cocher(self, E, g, c)
        l, i, d = self._corps(E, dict(c, ref=c["ref"].split("/")[0]))
        e = ETAPES[c["ref"].split("/@")[1]]
        if e["forme"] == "liste":
            v = [x for x in d.get(e["champ"]) or [] if isinstance(x, str)]
            t = (g.get("titre") or g.get("detail") or c["titre"]).strip()[:80]
            if t in v:
                return {"deja": "Déjà réglé.", "uid": i["uid"]}
            d[e["champ"]] = v + [t]
        else:
            d[e["champ"]] = 0 if plat(g.get("detail")) == "non" else 1
        d.setdefault("vu", {})[c["ref"].split("/@")[1]] = 1
        E.changer(l, i, description=ecrire(d))
        return {"uid": c["ref"]}

    def p_retirer(self, E, g, c):
        if "/@" in c["ref"]:  # « pas besoin de repas » : l'étape rouverte ou vidée
            l, i, d = self._corps(E, dict(c, ref=c["ref"].split("/")[0]))
            d.pop(ETAPES[c["ref"].split("/@")[1]]["champ"], None)
            E.changer(l, i, description=ecrire(d))
            return {"uid": c["ref"]}
        return self.sur_element(E, g, c) if "/" in c["ref"] else Source.p_retirer(self, E, g, c)


# ---------------------------------------------------------------- mails triés, colis, carnet
class Mails(Source):
    nom, listes, sortes = "mails", ("todo.skynet_mails",), ("mail",)

    def lire(self, l, i):
        d = objet(i.get("description")) or {}
        n, m = self.base.horloge(), re.match(r"(\d\d)/(\d\d) (\d\d:\d\d)", str(d.get("recu") or ""))
        q = None
        if m:
            a = n.year - (1 if (int(m.group(2)), int(m.group(1))) > (n.month, n.day) else 0)
            q = f"{a}-{m.group(2)}-{m.group(1)}T{m.group(3)}"
        c = {"sorte": "mail", "titre": d.get("titre") or i.get("summary") or "", "etat": "fait" if i.get("status") == listes.FAIT else "valide", "debut": q, "qui": en_clair(d.get("de")) or None, "ref": i["uid"], "confiance": PROUVE,
             "plus": {a: b for a, b in {"objet": i.get("summary"), "bref": d.get("bref"), "tas": d.get("tas"), "limite": d.get("limite"), "numero": d.get("sujet"), "uid": d.get("uid"), "lien": d.get("lien"), "_l": l}.items() if b}}
        return [c]

    def p_ajouter(self, E, g, c):
        raise Refus("Un mail ne se crée pas ici : je te prépare le texte, tu l'envoies.")

    def p_retirer(self, E, g, c):
        raise Refus("Jeter un mail reste ton geste.")

    p_changer = p_cocher = lambda self, E, g, c: self.refuser(g)


class Colis(Source):
    nom, listes, sortes = "colis", ("todo.skynet_colis",), ("colis",)

    def lire(self, l, i):
        d = objet(i.get("description")) or {}
        return [{"sorte": "colis", "titre": " + ".join(str(a)[:80] for a in d.get("art") or []) or i.get("summary") or "", "etat": "fait" if i.get("status") == listes.FAIT else "parti", "qui": d.get("de") or None, "debut": d.get("j") or None, "lieu": d.get("lieu") or None, "ref": i["uid"], "confiance": PROUVE,
                 "plus": {a: b for a, b in {"ou_en_est": d.get("etat"), "numero": d.get("k"), "suivi": d.get("bc"), "limite": d.get("lim"), "ville": d.get("ville"), "le": d.get("le"), "_l": l}.items() if b}}]

    p_ajouter = p_changer = p_retirer = lambda self, E, g, c: self.refuser(g)


class Carnet(Source):
    """Ce que Skynet sait de lui, dit par lui : une chose « savoir », et un fait solide pour les règles."""
    nom, listes, sortes = "carnet", ("todo.skynet_carnet",), ("savoir",)
    THEMES = ("toi", "famille", "maison", "courses", "mails", "projets", "stop")

    def lire(self, l, i):
        d = [x.strip() for x in str(i.get("description") or "").split("·")]
        t = i.get("summary") or ""
        return [{"sorte": "savoir", "titre": t, "etat": "valide", "ref": i["uid"], "confiance": DIT, "plus": {a: b for a, b in {"theme": d[0] if d[0] in self.THEMES else "stop", "le": d[1] if len(d) > 1 else "", "_l": l}.items() if b}}]

    def p_ajouter(self, E, g, c):
        t = g["titre"].strip()[:250]
        y = next((i for i in E.ouvertes(self.listes[0]) if cle(i["summary"]) == cle(t)), None)
        if y:
            return {"deja": "Je le savais déjà.", "uid": y["uid"]}
        th = plat(g.get("theme")) if plat(g.get("theme")) in self.THEMES else "toi"
        return {"uid": E.ajouter(self.listes[0], t, f"{th} · {self.base.horloge():%Y-%m-%d} · Dit par toi")["uid"]}

    def p_changer(self, E, g, c):
        l, i = self._ligne(E, c)
        E.changer(l, i, summary=g["titre"].strip()[:250])
        return {"uid": i["uid"]}

    p_cocher = Source.p_retirer


# ---------------------------------------------------------------- ce qui n'est nulle part ailleurs : la base elle-même
class Libre(Source):
    """Toute sorte que personne d'autre ne possède (idée, contact, garantie, devis, recette…). Les gestes se font dans la base, au moment du Oui."""
    nom, sortes = "base", ()


SOURCES = (Rappels, Courses, Sujets, Agenda, Mails, Colis, Carnet, Libre)


class Registre:
    def __init__(self, base, opts=None):
        self.toutes = {S.nom: S(base, opts) for S in SOURCES}
        self.base = base
        self.par_liste = {l: s for s in self.toutes.values() for l in s.listes}
        self.par_sorte = {k: s for s in self.toutes.values() for k in s.sortes}

    def de(self, c):
        return self.toutes.get(c["source"]) or self.toutes["base"]

    def pour(self, sorte):
        return self.par_sorte.get(sorte) or self.toutes["base"]

    def renommer(self, l):
        s = self.par_liste.get(l)
        return s.renommer if s else True

    # ------------------------------------------------------------ suivre une liste
    def suivre(self, liste, items):
        """La copie rejoint la vérité : nouveau, changé, fait, disparu. Rien de changé = rien d'écrit. Rend le nombre de changements."""
        s, b = self.par_liste[liste], self.base
        premier = not b.un("SELECT 1 FROM chose WHERE source=? LIMIT 1", s.nom)
        n, vus, suite = 0, set(), []
        with b.ensemble():
            C = [(i, c) for i in items if i.get("uid") for c in s.lire(liste, i)]
            avant = {c["ref"]: c for c in b.choses(source=s.nom, etats=None, n=100000) if c["ref"] and c["plus"].get("_l") == liste and c["etat"] != "retire"}
            refs = {c["ref"] for _, c in C}
            partis = [c for r, c in avant.items() if r not in refs]
            for i, c in C:
                # la maison redonne parfois un autre numéro à la même ligne (Bring renommé, liste recopiée) : ses liens la suivent
                c.setdefault("etat", "valide")
                if c["ref"] not in avant and c["etat"] in ("valide", "propose"):
                    j = next((p for p in partis if p["sorte"] == c["sorte"] and p["etat"] == c["etat"] and cle(p["titre"]) == cle(c["titre"]) and (p["debut"] == c.get("debut") or s.nom == "courses")), None)
                    if j:
                        partis.remove(j)
                        c["id"] = j["id"]
                liens, dans, contient = c.pop("_liens", []), c.pop("_dans", None), c.pop("_contient", None)
                for k in ("debut", "fin", "lieu", "qui", "quantite", "unite"):
                    c.setdefault(k, None)
                x, d = b.poser(dict(c, source=s.nom, lu_le=b.maintenant()), qui="maison", note=not premier)
                n += bool(d)
                vus.add(x)
                suite.append((x, liens, dans, contient))
            for c in partis:
                b.poser({"id": c["id"], "etat": "retire" if c["etat"] not in ("fait", "abandonne") else c["etat"], "plus": dict(c["plus"], _l="")}, qui="maison")
                n += 1
            for x, liens, dans, contient in suite:
                if dans and (p := b.par_ref(s.nom, dans)):
                    b.lier(x, p["id"], "dans", source=s.nom, confiance=DIT)
                for k, src, r in liens:
                    if p := b.par_ref(src, r):
                        b.lier(x, p["id"], k, source=s.nom)
                if contient is not None:
                    voulu = {p["id"] for src, r in contient if (p := b.par_ref(src, r))}
                    for p in b.lies(x, "dans", "de"):
                        if p["source"] in ("rappels", "mails") and p["id"] not in voulu and b.un("SELECT 1 FROM lien WHERE de=? AND vers=? AND sorte='dans' AND source=?", p["id"], x, s.nom):
                            b.delier(p["id"], x, "dans", source=s.nom)
                            n += 1
                    for p in voulu:
                        b.lier(p, x, "dans", source=s.nom, confiance=DIT)
            s.apres(vus)
        return n

    ORDRE = ("mails", "colis", "carnet", "rappels", "courses", "agenda", "sujets")

    def suivre_tout(self, lues):
        """Toutes les listes lues, dans l'ordre où elles se citent : un sujet vient après ses rappels et ses mails."""
        n = 0
        for nom in self.ORDRE:
            for l in self.toutes[nom].listes:
                if l in lues:
                    n += self.suivre(l, lues[l])
        return n


__all__ = ["Registre", "Refus", "cle", "quantite", "dire_quantite", "objet", "ecrire", "ETAPES", "ELEMENTS", "MAGASIN_TEXTE"]
