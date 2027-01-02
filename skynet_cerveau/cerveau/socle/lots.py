"""Un lot = une demande préparée : tout ce qu'il faut ajouter, changer, retirer, cocher ou lier, d'un coup.

pret → (retouches) → Oui → en_cours → verifie | partiel ; puis « Annuler » = un autre lot, à l'envers, par la même porte.
Le cerveau n'écrit rien dans la maison : il publie des opérations simples, la porte les applique après l'appui, puis le cerveau relit.
« Fait » n'est écrit qu'après relecture. L'état est dans la base avant chaque étape : une coupure se reprend par la vérification."""
import hashlib
import json
import re
from collections import Counter

from . import controle, listes
from .base import DIT, js
from .sources import ELEMENTS, UNITES, Refus, cle, dire_quantite

def _rapport(a, b):
    """Combien de fois plus qu'avant, si ça se compte dans la même unité. None sinon."""
    def n(x):
        if x.get("quantite"):
            u = UNITES.get(cle(x.get("unite"))) or (cle(x.get("unite")), 1)
            return u[0], float(x["quantite"]) * u[1]
        return "", float(x.get("nombre") or 1)
    (ua, qa), (ub, qb) = n(a), n(b)
    if ua != ub and a.get("nombre") and b.get("nombre"):
        ua, qa, ub, qb = "", float(a["nombre"]), "", float(b["nombre"])
    return qb / qa if ua == ub and qa else None


FINIS = ("verifie", "partiel", "annule", "abandonne", "perime")
CHAMPS = ("verbe", "sorte", "id", "titre", "quand", "fin", "lieu", "qui", "quantite", "unite", "nombre", "prix", "ou", "detail", "pourquoi", "pour", "vers", "lien", "regle", "apres", "serie", "theme", "genre", "adultes", "enfants", "forme", "maison")
ESSAIS = 2          # une reprise automatique, pas plus
DIRECT_MAX = 6      # hors des courses : au-delà, même une demande claire se montre avant
COURSES_MAX = 40    # 0.66.0 : dans les listes de courses, une demande claire part en entier, retraits compris ; tout s'y remet d'un appui
COURSES = ("todo.maison", "todo.hors_courses", "todo.hors_budget")
TRANCHE = (60, 12000)  # opérations et octets envoyés à la porte en une fois : un gros lot part en plusieurs fois, avec un seul Oui


def sans_appui(ops):
    """Ce qu'une demande claire peut écrire sans un appui de plus. La même règle est dans la porte (maison/porte.yaml)."""
    A = [o for o in ops if o["l"] in COURSES]
    B = [o for o in ops if o["l"] not in COURSES and o["v"] != "texte"]
    return len(A) <= COURSES_MAX and len(B) <= DIRECT_MAX and all(o["v"] in ("ajouter", "changer", "cocher") for o in B)


class Lots:
    def __init__(self, base, registre, savoirs, maison):
        """maison : .etat(listes) → listes.Etat relu à l'instant ; .publier(corps) ; .appuis() → ce que la porte a noté."""
        self.b, self.reg, self.sav, self.maison = base, registre, savoirs, maison
        self.internes = {}  # {source: f(chose, verbe)} : un ancien morceau du cerveau prévenu qu'une de ses choses a été retirée ou gardée

    # ------------------------------------------------------------ lire et ranger un lot
    def lire(self, id):
        r = self.b.un("SELECT * FROM lot WHERE id=?", id)
        if not r:
            return None
        L = dict(r, plus=json.loads(r["plus"]))
        L["gestes"] = [dict(json.loads(g["corps"]), n=g["n"], garde=bool(g["garde"]), etat=g["etat"], raison=g["raison"]) for g in self.b.lire("SELECT * FROM geste WHERE lot=? ORDER BY n", id)]
        return L

    def ecrire(self, L):
        with self.b.ensemble():
            n = self.b.maintenant()
            self.b.db.execute("INSERT INTO lot VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET etat=excluded.etat, empreinte=excluded.empreinte, reponse=excluded.reponse, plus=excluded.plus, maj=excluded.maj",
                              [L["id"], L["demande"], L["sujet"], L["etat"], L["empreinte"], L["reponse"], js(L["plus"]), L.get("cree") or n, n])
            self.b.db.execute("DELETE FROM geste WHERE lot=?", [L["id"]])
            self.b.db.executemany("INSERT INTO geste VALUES (?,?,?,?,?,?)", [[L["id"], g["n"], int(g["garde"]), g["etat"], g["raison"], js({k: v for k, v in g.items() if k not in ("n", "garde", "etat", "raison")})] for g in L["gestes"]])

    def ouverts(self, etats=("pret", "en_cours")):
        return [r["id"] for r in self.b.lire(f"SELECT id FROM lot WHERE etat IN ({','.join('?' * len(etats))}) ORDER BY cree", *etats)]

    # ------------------------------------------------------------ préparer
    def preparer(self, demande, gestes, sujet=None, reponse="", direct=False, genre="", id=None):
        """gestes : une liste de {verbe, sorte, …}. Rien n'est écrit dans la maison. direct : demandé clairement, donc pas besoin d'un Oui de plus."""
        if not id:
            graine = f"{self.b.maintenant()}|{demande}|{len(self.b.lire('SELECT 1 FROM lot'))}"
            id = "l" + hashlib.sha1(graine.encode()).hexdigest()[:11]
        G = []
        for k, g in enumerate(gestes, 1):
            g = {a: v for a, v in g.items() if a in CHAMPS and v not in (None, "", [])}
            if g.get("verbe") not in ("ajouter", "changer", "retirer", "cocher", "lier", "delier"):
                raise ValueError("geste inconnu : " + str(g.get("verbe")))
            G.append(dict(g, n=k, garde=True, etat="a_faire", raison="", _id=hashlib.sha1(f"{id}{k}".encode()).hexdigest()[:9]))
        L = {"id": id, "demande": demande, "sujet": sujet, "etat": "pret", "empreinte": "", "reponse": reponse, "plus": {"direct": bool(direct), "genre": genre, "essais": 0}, "gestes": G}
        self._calculer(L)
        self.ecrire(L)
        self.b.noter("skynet", "lot préparé", sujet, id, None, {"demande": demande, "gestes": len(G), "operations": len(L["plus"]["ops"])})
        return id

    def _listes(self, L):
        """Seulement les listes que ce lot peut toucher : on ne relit pas toute la maison."""
        S = set()
        for g in L["gestes"]:
            c = self.b.chose(g["id"]) if g.get("id") else None
            s = self.reg.de(c) if c else self.reg.pour(g.get("sorte"))
            S |= set(s.listes[:1] if s.nom == "courses" and not c else [c["plus"].get("_l")] if c and c["plus"].get("_l") else s.listes)
            if s.nom == "courses" and cle(g.get("ou")).startswith("hor"):
                S |= set(s.listes)
            for x in (g.get("vers"), g.get("regle"), L["sujet"]):
                p = self.b.chose(x) if isinstance(x, str) else None
                if p and self.reg.de(p).listes:
                    S.add(p["plus"].get("_l") or self.reg.de(p).listes[0])
        return sorted(x for x in S if x)

    def _calculer(self, L):
        """Des gestes aux opérations : rejouable à tout moment sur l'état du moment. Tant qu'il n'a pas dit Oui, rien n'est figé."""
        E0 = self.maison.etat(self._listes(L))
        V, neufs, P = E0.copie(), {}, L["plus"]
        N = Counter(cle(g.get("titre")) for g in L["gestes"] if g["verbe"] == "ajouter" and g.get("sorte") == "rappel")
        for g in L["gestes"]:  # 0.68.0 : « lundi, mercredi et vendredi » : le même rappel plusieurs fois, voulu
            if g["verbe"] == "ajouter" and g.get("sorte") == "rappel" and N[cle(g.get("titre"))] > 1:
                g["serie"] = 1
        rang = lambda g: 0 if g["verbe"] == "ajouter" and self.reg.pour(g.get("sorte")).nom in ("sujets", "agenda") else 2 if g["verbe"] in ("lier", "delier") else 1
        for g in sorted(L["gestes"], key=rang):
            g.update(etat="a_faire" if g["garde"] else "ecarte", raison="", avis=[], effets=[])
            g.pop("uid", None)
            if not g["garde"]:
                continue
            V.g = g["n"]
            try:
                r = self._un(V, g, neufs, L) or {}
            except Refus as ex:
                g.update(etat="bloque", raison=str(ex))
                continue
            if r.get("avis"):
                g["avis"].append({"niveau": "info", "texte": r["avis"]})
            if r.get("uid"):
                g["uid"] = r["uid"]
            if r.get("deja"):
                g["raison"] = r["deja"]
            if (r.get("deja") or not g["effets"]) and not any(g["n"] in S for S in V.gestes.values()):
                c = self.b.chose(g["id"]) if g.get("id") else None
                u = str(r.get("uid") or (c or {}).get("ref") or "").split("/")[0]
                for (l, x), S in V.gestes.items():  # « déjà le cas » grâce à un geste d'avant du même lot : ils réussissent ou ratent ensemble
                    if u and x == u:
                        S.add(g["n"])
        ops = listes.difference(E0, V, self.reg.renommer)
        touches = {n for o in ops for n in o["gs"]}
        for g in L["gestes"]:
            if g["etat"] == "a_faire" and g["n"] not in touches and not g["effets"]:
                g.update(etat="deja", raison=g["raison"] or "C'est déjà le cas.")
            elif g["etat"] == "a_faire":
                g["raison"] = ""
        controle.controler(self.b, self.sav, L, E0)
        P["ops"] = ops
        P["avant"] = {l: [i["uid"] for i in E0.listes.get(l, [])] for l in {o["l"] for o in ops if o["v"] != "texte"}}
        P["total"] = self._total(L)
        L["empreinte"] = "v" + hashlib.sha1("|".join([L["id"]] + [listes.signature(o) + o.get("si", "") for o in ops] + [js(e) for g in L["gestes"] for e in g["effets"]]).encode()).hexdigest()[:12]

    def _porteur(self, x, neufs):
        """Le sujet ou la chose de l'agenda visé : déjà connu, ou créé par ce même lot (« n:2 » = le geste 2)."""
        c = neufs.get(int(x[2:])) if isinstance(x, str) and x.startswith("n:") and x[2:].isdigit() else self.b.chose(x) if x else None
        if c and c["sorte"] == "etape":
            c = self.b.par_ref(c["source"], c["ref"].split("/")[0])
        return c

    def _un(self, V, g, neufs, L):
        b, v, k = self.b, g["verbe"], g.get("sorte") or ""
        c = self._porteur(g["id"], neufs) if str(g.get("id") or "").startswith("n:") else b.chose(g["id"]) if g.get("id") else None
        if v != "ajouter" and not c:
            raise Refus("Je ne retrouve pas de quoi il s'agit.")
        if c and (v == "retirer" and c["etat"] in ("retire", "abandonne") or v == "cocher" and c["etat"] == "fait" and c["sorte"] != "etape"):
            return {"deja": "C'est déjà fait."}  # 0.66.0 : demandé et déjà là, ce n'est pas un raté
        if c and c["etat"] in ("retire", "abandonne") or c and v in ("changer", "cocher") and c["etat"] == "fait" and c["sorte"] != "etape":
            raise Refus(f"« {c['titre']} » est déjà fini.")
        cible = None if g.get("vers") == "-" else self._porteur(g.get("vers") or (L["sujet"] if v == "ajouter" else None), neufs)  # « - » : sans rapport avec le sujet ouvert
        if v == "ajouter" and str(g.get("vers") or "").startswith("n:") and not cible and k in ELEMENTS:
            raise Refus("Le sujet où le ranger n'est pas gardé.")
        porte = cible is not None and cible["sorte"] in ("sujet", "evenement") and self.reg.de(cible).nom in ("sujets", "agenda")
        effet = lambda **x: g["effets"].append(x)
        moi = f"n:{g['n']}" if v == "ajouter" else c["id"]
        if v == "ajouter" and not (g.get("titre") or "").strip():
            raise Refus("Il manque de quoi il s'agit.")
        if v in ("lier", "delier"):
            if not cible:
                raise Refus("Je ne retrouve pas à quoi le lier.")
            sorte = g.get("lien") or "dans"
            if sorte == "dans" and porte and c["source"] in ("rappels", "mails"):
                m = {"de": c["qui"] or "", "o": c["titre"][:80], "r": str(c["debut"] or "")[:16]} if c["sorte"] == "mail" else None
                return self.reg.de(cible).rattacher(V, cible, "mail" if c["sorte"] == "mail" else "rappel", c["ref"], c["titre"], v == "delier", m)
            effet(f=v, de=moi, vers=g["vers"], sorte=sorte)
            return {}
        s = self.reg.de(c) if c else self.reg.pour(k)
        r = {}
        if v == "ajouter" and k in ELEMENTS and porte:
            r = self.reg.de(cible).element(V, g, cible, "lm" + g["_id"]) or {}
        elif s.nom == "base":  # une sorte que seule la base possède : le geste se fait chez elle, au moment du Oui
            if v == "ajouter":
                x = b.un("SELECT id FROM chose WHERE source='base' AND sorte=? AND titre=? AND etat IN ('propose','valide')", k or "note", g["titre"].strip())
                if x:
                    return {"deja": "Déjà noté."}
            effet(f="chose", verbe=v, id=moi, champs={a: g[z] for a, z in (("titre", "titre"), ("debut", "quand"), ("fin", "fin"), ("lieu", "lieu"), ("qui", "qui"), ("quantite", "quantite"), ("unite", "unite"), ("prix", "prix")) if g.get(z) is not None}, sorte=k, plus={a: g[a] for a in ("detail", "pourquoi", "ou") if g.get(a)})
        else:
            if k == "article" and v == "ajouter" and cible and not g.get("pour"):
                g["pour"] = cible["qui"] if cible["sorte"] == "evenement" and cible["qui"] else cible["titre"]
            r = s.poser(V, g, c) or {}
        if v == "ajouter":
            if r.get("uid"):
                neufs[g["n"]] = {"id": moi, "sorte": k, "source": s.nom, "titre": g["titre"], "ref": r["uid"], "etat": "valide", "plus": {}, "qui": None, "debut": g.get("quand")}
            if porte and k == "rappel" and r.get("uid") and not r.get("deja"):
                self.reg.de(cible).rattacher(V, cible, "rappel", r["uid"], g["titre"])
            elif cible and not (porte and k in ELEMENTS + ("rappel",)):
                effet(f="lier", de=moi, vers=cible["id"], sorte="vient_de" if s.nom != "base" else "dans")
        if g.get("regle"):  # ce geste règle une étape : un repas par une liste, un choix par un achat
            effet(f="lier", de=moi, vers=g["regle"], sorte="couvre")
        return r

    def _total(self, L):
        T = {}
        for g in L["gestes"]:
            if g.get("sorte") == "article" and g["verbe"] == "ajouter" and g["garde"] and g["etat"] == "a_faire":
                p = g.get("prix_vu") or {}
                t = T.setdefault(g.get("range") or "D", {"nb": 0, "prix": 0, "releves": 0, "inconnus": 0})
                t["nb"] += 1
                t["prix"] = round(t["prix"] + (p.get("prix") or 0), 2)
                t["releves"] += p.get("nature") == "releve"
                t["inconnus"] += p.get("prix") is None
        return T

    # ------------------------------------------------------------ retoucher avant le Oui
    def retoucher(self, id, retouches):
        """[{n, garde}, {n, quantite, unite, ou, titre…}, {ajouter: {…}}] : cocher, retirer, changer, ajouter, sans repasser par Claude."""
        L = self.lire(id)
        if not L or L["etat"] != "pret":
            return False
        for r in retouches:
            if "ajouter" in r:
                n = max((g["n"] for g in L["gestes"]), default=0) + 1
                modele = next((g for g in L["gestes"] if g["verbe"] == "ajouter"), {})
                g = {a: v for a, v in dict({"verbe": "ajouter", "sorte": modele.get("sorte") or "note"}, **{a: modele[a] for a in ("vers", "pour") if modele.get(a)}, **r["ajouter"]).items() if a in CHAMPS and v not in (None, "")}
                L["gestes"].append(dict(g, n=n, garde=True, etat="a_faire", raison="", _id=hashlib.sha1(f"{id}{n}".encode()).hexdigest()[:9]))
                continue
            g = next((g for g in L["gestes"] if g["n"] == r.get("n")), None)
            if not g:
                continue
            if "garde" in r:
                g["garde"] = bool(r["garde"])
            avant = {a: g.get(a) for a in ("quantite", "unite", "nombre", "prix")}
            for a in ("titre", "quantite", "unite", "nombre", "ou", "quand", "fin", "lieu", "detail"):
                if a in r:
                    g[a] = r[a]
            if "nombre" in r and "quantite" not in r or "titre" in r:  # un compteur changé : le poids d'avant ne vaut plus
                g.pop("quantite", None), g.pop("unite", None)
            elif "quantite" in r and "nombre" not in r:
                g.pop("nombre", None)
            if g.get("prix"):  # l'estimation suit la quantité quand elle se compte pareil, sinon elle ne vaut plus
                k = _rapport(avant, g)
                g["prix"] = round(g["prix"] * k, 2) if k and "titre" not in r else None
                g["prix"] or g.pop("prix")
        self._calculer(L)
        self.ecrire(L)
        return True

    def rafraichir(self, id):
        """La maison a bougé avant le Oui (quelqu'un d'autre, Bring) : on recalcule. Rend vrai si ce qui sera fait a changé."""
        L = self.lire(id)
        if not L or L["etat"] != "pret" or L["plus"].get("genre") == "annuler":
            return False
        a = L["empreinte"]
        self._calculer(L)
        if L["empreinte"] != a:
            self.ecrire(L)
            return True
        return False

    def abandonner(self, id, qui="lui"):
        L = self.lire(id)
        if L and L["etat"] == "pret":
            L["etat"] = "abandonne"
            self.ecrire(L)
            self.b.noter(qui, "lot refusé" if qui == "lui" else "lot refait avant de montrer", L["sujet"], id)

    # ------------------------------------------------------------ ce que la porte reçoit
    def pour_la_porte(self, id):
        L = self.lire(id)
        reste = [o for o in L["plus"]["ops"] if str(o["n"]) not in L["plus"].get("faites", {})]
        num, tout = L["plus"].get("numeros") or {}, L["plus"]["ops"]
        clair = L["plus"]["direct"] and sans_appui(tout) and (L["plus"].get("vu") or not any(a["niveau"] == "attention" for g in L["gestes"] for a in g.get("avis") or []))  # vu : la liste qu'il avait sous les yeux, avec ses remarques
        T, taille = [], 0
        for o in reste:
            x = dict(listes.pour_la_porte(o), s=listes.signature(o))
            taille += len(json.dumps(x, ensure_ascii=False).encode())
            if T and (len(T) >= TRANCHE[0] or taille > TRANCHE[1]):
                break
            T.append(x)
        return {"lot": id, "empreinte": L["empreinte"], "t": L["plus"].get("tours", 0), "sorte": "direct" if clair and L["etat"] == "pret" else "reprise" if L["etat"] == "en_cours" else "oui",
                "ops": T, "accepte": [listes.signature(o) for o in tout] if L["etat"] == "pret" else [], "numeros": {k: v for k, v in num.items() if any(k in (o.get("d") or "") for o in T)}}

    # ------------------------------------------------------------ après l'appui
    def oui(self, id, empreinte):
        """La porte a noté l'appui. Tout est écrit avant de continuer : une coupure ici se rattrape."""
        L = self.lire(id)
        if not L or L["etat"] != "pret" or L["empreinte"] != empreinte:
            return False
        L["etat"] = "en_cours"
        L["plus"].update(oui=self.b.maintenant(), faites={}, numeros={}, essais=0, tours=0, envoyees=[o["n"] for o in self.pour_la_porte(id)["ops"]])
        self.ecrire(L)
        self.b.noter("lui", "oui", L["sujet"], id, None, {"operations": len(L["plus"]["ops"])})
        return True

    def deja_ecrit(self, id):
        """Tout ce que la porte devait écrire en premier est-il là ?"""
        P, T = self.lire(id)["plus"], self.pour_la_porte(id)["ops"]
        if not T:
            return False
        relu = self.maison.etat(sorted({o["l"] for o in P["ops"] if o["v"] != "texte"}))
        R = listes.verifier(P["ops"], listes.Etat({l: [{"uid": u} for u in U] for l, U in P["avant"].items()}), relu)
        return all(R[o["n"]][0] == "fait" for o in T)

    def verifier(self, id, dernier=True):
        """Relit les listes touchées. dernier faux : la porte travaille encore, on compte seulement ce qui est arrivé.
        → « verifie », « partiel », « reprise » (la porte doit refaire ce qui manque) ou « en_cours »."""
        L = self.lire(id)
        if not L or L["etat"] != "en_cours":
            return L and L["etat"]
        P = L["plus"]
        relu = self.maison.etat(sorted({o["l"] for o in P["ops"] if o["v"] != "texte"}))
        avant = listes.Etat({l: [{"uid": u} for u in U] for l, U in P["avant"].items()})
        R = listes.verifier(P["ops"], avant, relu)
        P["faites"] = {str(n): r[0] for n, r in R.items() if r[0] != "manque"}
        P["numeros"] = {o["_u"]: R[o["n"]][2] for o in P["ops"] if o.get("_u") and R[o["n"]][2]}
        manque = [o["n"] for o in P["ops"] if R[o["n"]][0] == "manque"]
        suite = [n for n in manque if n not in P["envoyees"]]  # la tranche suivante : pas un raté
        if manque and (not dernier or suite or P["essais"] + 1 < ESSAIS):
            if dernier:
                P["essais"], P["tours"] = P["essais"] + (not suite), P["tours"] + 1
                self.ecrire(L)
                P["envoyees"] = sorted(set(P["envoyees"]) | {o["n"] for o in self.pour_la_porte(id)["ops"]})
            self.ecrire(L)
            return "reprise" if dernier else "en_cours"
        faits = []
        for g in L["gestes"]:
            if g["etat"] not in ("a_faire", "deja"):
                continue
            M = [R[o["n"]] for o in P["ops"] if g["n"] in o["gs"]]
            rate = next((r for r in M if r[0] == "manque"), None)
            autre = next((r for r in M if r[0] == "different"), None)
            if rate:
                g.update(etat="rate", raison=rate[1])
            else:
                g.update(etat="deja" if g["etat"] == "deja" else "fait", raison=(autre[1] if autre else g["raison"]))
                faits.append(g)
        laisse = [o["t"] for o in P["ops"] if P.get("annule") and R[o["n"]][0] != "fait"]
        P["laisse"] = laisse
        L["etat"] = "partiel" if laisse or any(g["etat"] in ("rate", "bloque") and g["garde"] for g in L["gestes"]) else "verifie"
        with self.b.ensemble():
            for o in P["ops"]:  # la même chose sous un nouveau numéro (renommée, ou remise après un Annuler) : ses liens la suivent
                u = R[o["n"]][2]
                if o.get("_ancien") and u and u != o["_ancien"] and R[o["n"]][0] != "manque":
                    x = self.b.par_ref(self.reg.par_liste[o["l"]].nom, o["_ancien"])
                    y = self.b.par_ref(x["source"], u) if x else None
                    if y and y["id"] != x["id"]:  # déjà vue sous son nouveau numéro : une seule des deux reste, celle qui porte les liens
                        self.b.db.execute("UPDATE chose SET ref=NULL, etat='retire' WHERE id=?", [y["id"]])
                    if x:
                        self.b.poser({"id": x["id"], "ref": u, "etat": "valide", "plus": dict(x["plus"], _l=o["l"])}, qui="lui", lot=id, note=False)
            self.reg.suivre_tout({l: relu.listes[l] for l in P["avant"]})
            for g in faits:
                self._effets(L, g)
            for g in faits:  # son vrai numéro, une fois pour toutes : la ligne de la maison peut en changer
                if g["verbe"] == "ajouter" and not g.get("ne") and (i := self._id_de(L, f"n:{g['n']}")):
                    g["ne"] = i
            for g in L["gestes"]:
                g.pop("uid", None) if g["etat"] == "rate" else None
            P["envers"] = [] if P.get("annule") else self._envers(L, R)
            if P.get("annule"):
                a, S = self.lire(P["annule"]), P.get("lignes")
                self._defaire(a, S)
                if S:
                    for g in a["gestes"]:
                        if g["n"] in S:
                            g["etat"] = "defait"
                    a["plus"]["envers"] = [dict(o, _gs=[n for n in o.get("_gs") or [] if n not in S]) for o in a["plus"].get("envers") or [] if not o.get("_gs") or set(o["_gs"]) - set(S)]
                else:
                    a["etat"] = "annule"
                self.ecrire(a)
            self.ecrire(L)
            self._envers_a_jour(P["ops"], relu, P.get("numeros") or {}, id)
            self.b.noter("skynet", "lot " + L["etat"], L["sujet"], id, None, {"faits": len(faits), "rates": [g["n"] for g in L["gestes"] if g["etat"] == "rate"]})
        return L["etat"]

    def _id_de(self, L, x):
        """« n:3 » → la chose née du geste 3, une fois la maison relue."""
        if not (isinstance(x, str) and x.startswith("n:")):
            return x
        g = next((g for g in L["gestes"] if g["n"] == int(x[2:])), None)
        if not g:
            return None
        if g.get("ne"):
            return g["ne"]
        u = listes.resoudre({"d": g.get("uid") or ""}, L["plus"].get("numeros") or {})["d"]
        c = u and next((c for s in self.reg.toutes.values() if (c := self.b.par_ref(s.nom, u))), None)
        return c["id"] if c else None

    def _effets(self, L, g):
        b = self.b
        for e in g["effets"]:
            if e["f"] == "chose":
                if e["verbe"] == "ajouter":
                    g["ne"] = b.poser(dict(e["champs"], sorte=e["sorte"] or "note", etat="valide", confiance=DIT, plus=e["plus"]), qui="lui", lot=L["id"])[0]
                else:
                    e["id"] = self._id_de(L, e["id"])  # une chose née de ce même lot a maintenant son vrai numéro
                    a = b.chose(e["id"]) if e["id"] else None
                    if not a:
                        continue
                    e["avant"] = {k: a[k] for k in ("titre", "debut", "fin", "lieu", "qui", "quantite", "unite", "prix", "etat", "plus")}
                    b.poser(dict(e["champs"], id=e["id"], **({"plus": dict(a["plus"], **e["plus"])} if e["plus"] else {}), **({"etat": "fait" if e["verbe"] == "cocher" else "retire"} if e["verbe"] != "changer" else {})), qui="lui", lot=L["id"])
                    if a["source"] in self.internes:
                        self.internes[a["source"]](a, e["verbe"])
        for e in g["effets"]:
            if e["f"] in ("lier", "delier"):
                de, vers = self._id_de(L, e["de"]), self._id_de(L, e["vers"])
                if de and vers:
                    e["fait"] = [de, vers]
                    b.lier(de, vers, e["sorte"], source="lui", confiance=DIT, lot=L["id"]) if e["f"] == "lier" else b.delier(de, vers, e["sorte"], source="lui", lot=L["id"])
        i = self._id_de(L, f"n:{g['n']}") if g["verbe"] == "ajouter" else None
        p = g.get("prix_vu") or {}
        if i and p.get("prix") is not None:
            b.poser({"id": i, "prix": p["prix"], "prix_nature": p["nature"], "prix_le": p.get("le")}, lot=L["id"], note=False)

    def reessayer(self, id):
        """Il a touché « Réessayer » : seulement ce qui manque, déjà accepté. Ce qui est fait n'est pas refait."""
        L = self.lire(id)
        if not L or L["etat"] != "partiel" or L["plus"].get("annule") or not any(g["etat"] == "rate" for g in L["gestes"]):
            return False
        for g in L["gestes"]:
            if g["etat"] == "rate":
                g.update(etat="a_faire", raison="")
        L["etat"], L["plus"]["essais"] = "en_cours", 0
        self.ecrire(L)
        self.b.noter("lui", "réessayer", L["sujet"], id)
        return self.verifier(id, dernier=True)

    # ------------------------------------------------------------ annuler
    def _envers(self, L, R):
        """L'envers de ce qui a vraiment été fait. Une ligne changée par quelqu'un d'autre depuis ne sera pas touchée : l'empreinte la protège."""
        O, num = [], L["plus"]["numeros"]
        relu = self.maison.etat(sorted(L["plus"]["avant"]))
        for o in reversed(L["plus"]["ops"]):
            etat, _, uid = R[o["n"]]
            if etat != "fait":
                continue
            gs, k = o["gs"], len(O)
            o, a, l = listes.resoudre(o, num), o.get("_avant"), o["l"]
            i = relu.trouver(l, uid) if uid else None
            si = listes.empreinte(i) if i else None
            if o["v"] == "ajouter":
                O.append({"v": "retirer", "l": l, "u": uid, "t": o["t"], "si": si})
            elif o["v"] == "changer" and i:
                O.append({"v": "changer", "l": l, "u": uid, "t": a["summary"], "d": a["description"], "q": a["due"], "si": si, "_avant": i})
            elif o["v"] == "retirer":
                O.append({"v": "ajouter", "l": l, "t": a["summary"], "d": a["description"], "q": a["due"], "_u": f"§{o['n']}§", "_ancien": o["u"]})
            elif o["v"] in ("cocher", "rouvrir") and i:
                O.append({"v": "rouvrir" if o["v"] == "cocher" else "cocher", "l": l, "u": uid, "t": a["summary"], "si": si, "_avant": i})
            elif o["v"] == "texte":
                O.append({"v": "texte", "l": l, "t": a, "si": hashlib.md5(o["t"].encode()).hexdigest(), "_avant": o["t"]})
            for x in O[k:]:
                x["_gs"] = gs  # quelles lignes de l'écran ce retour défait
        # deux gestes sur la même ligne : le deuxième compare avec ce que le premier vient d'écrire
        ecrit = {}
        for o in O:
            if o.get("u") in ecrit and "si" in o:
                o["si"] = listes.empreinte(ecrit[o["u"]])
            if o["v"] == "changer":
                ecrit[o["u"]] = {"summary": o["t"], "description": o["d"], "due": o["q"]}
        return [dict({k: v for k, v in o.items() if v is not None}, n=k, gs=[]) for k, o in enumerate(O, 1)]

    def annuler(self, id, seul=None):
        """→ le lot à l'envers, prêt pour la porte (l'appui sur Annuler vaut Oui). None s'il n'y a rien à défaire. seul : les numéros des lignes à défaire, le reste ne bouge pas."""
        L = self.lire(id)
        if not L or L["etat"] not in ("verifie", "partiel") or not L["plus"].get("envers") and not any(g["effets"] for g in L["gestes"] if g["etat"] == "fait"):
            return None
        a, ops, reste = id + "a", L["plus"].get("envers") or [], {g["n"] for g in L["gestes"] if g["etat"] in ("fait", "deja")}
        S = set(seul or reste)
        if seul or any(g["etat"] == "defait" for g in L["gestes"]):  # une partie seulement, ou ce qui reste après une partie
            ops, S = self._une_partie(L, ops, S)
            if ops is None:
                return None
            seul = sorted(S) if reste - S else None
            a += str(min(S)) if seul else ""
        x = self.lire(a)
        if x and x["etat"] == "pret":
            return a
        while x:  # défaite, remise puis défaite encore : un autre numéro à chaque fois
            a += "b"
            x = self.lire(a)
        relu = self.maison.etat(sorted({o["l"] for o in ops if o["v"] != "texte"}))
        A = {"id": a, "demande": "Annuler : " + L["demande"], "sujet": L["sujet"], "etat": "pret", "reponse": "", "gestes": [],
             "plus": {"direct": False, "genre": "annuler", "essais": 0, "ops": ops, "annule": id, **({"lignes": sorted(S)} if seul else {}), "total": {}, "avant": {l: [i["uid"] for i in relu.listes[l]] for l in relu.listes}}}
        A["empreinte"] = "v" + hashlib.sha1("|".join([a] + [listes.signature(o) for o in ops]).encode()).hexdigest()[:12]
        self.ecrire(A)
        return a

    def _une_partie(self, L, ops, S):
        """Défaire quelques lignes sans toucher aux autres. → (les opérations, les lignes qui partent vraiment) ; (None, _) si c'est impossible.
        Une réception emporte ce qu'elle contient ; un rappel rangé dedans s'en détache et la laisse entière."""
        G, S = {g["n"]: g for g in L["gestes"]}, set(S)
        ne = {n: self.b.chose(self._id_de(L, f"n:{n}") or "") for n in G if G[n]["verbe"] == "ajouter"}
        chef = lambda n: bool(ne.get(n)) and self.reg.de(ne[n]).nom in ("sujets", "agenda") and "/" not in str(ne[n]["ref"])
        vifs = {n for n in G if G[n]["etat"] in ("fait", "deja")}
        n0 = -1
        while n0 != len(S):
            n0 = len(S)
            for o in ops:
                X = set(o.get("_gs") or []) & vifs
                if X & S and (any(chef(n) for n in X & S) or o["v"] in ("changer", "texte") and any(G[n]["verbe"] != "ajouter" for n in X & S)):
                    S |= X  # écrits d'un seul geste, impossibles à séparer
        partis = {ne[n]["id"] for n in S if chef(n)}
        D = []
        for n in sorted(S):
            c = ne.get(n)
            if not c or chef(n):
                continue
            if "/" in str(c["ref"]):
                p = self.b.par_ref(c["source"], c["ref"].split("/")[0])
                D += [{"verbe": "retirer", "id": c["id"]}] if p and p["id"] not in partis else []
            else:
                D += [{"verbe": "delier", "id": c["id"], "vers": p["id"]} for p in self.b.lies(c["id"], "dans") if self.reg.de(p).nom in ("sujets", "agenda") and p["id"] not in partis and p["etat"] not in ("retire", "fait", "abandonne")]
        O = [o for o in ops if set(o.get("_gs") or []) & S and (o["v"] not in ("changer", "texte") and not (set(o["_gs"]) & vifs) - S or o["v"] in ("changer", "texte") and any(G[n]["verbe"] != "ajouter" or o["v"] == "texte" for n in set(o["_gs"]) & S))]
        if D:
            i = self.preparer("Détacher", D)
            x = self.lire(i)
            self.abandonner(i, "skynet")
            if any(g["etat"] == "bloque" for g in x["gestes"]):
                return None, S
            O += [dict(o, gs=[]) for o in x["plus"]["ops"]]
        return [dict(o, n=k, gs=[]) for k, o in enumerate(O, 1)] or None, S

    def _envers_a_jour(self, ops, relu, num, sauf):
        """Une ligne qu'il a créée puis retouchée par ici : « Annuler » sait toujours la retirer, même après la retouche."""
        T = {}
        for o in ops:
            o = listes.resoudre(o, num)
            i = relu.trouver(o["l"], o["u"]) if o["v"] == "changer" and o.get("u") else None
            if i:
                T[(o["l"], o["u"])] = listes.empreinte(i)
        if not T:
            return
        for r in self.b.lire("SELECT id FROM lot WHERE etat IN ('verifie','partiel') AND id<>? ORDER BY maj DESC LIMIT 30", sauf):
            x = self.lire(r["id"])
            E = [o for o in x["plus"].get("envers") or [] if o["v"] == "retirer" and (o["l"], o.get("u")) in T and o.get("si") != T[(o["l"], o["u"])]]
            for o in E:
                o["si"] = T[(o["l"], o["u"])]
            if E:
                self.b.db.execute("UPDATE lot SET plus=? WHERE id=?", [js(x["plus"]), x["id"]])

    def _defaire(self, L, seul=None):
        b = self.b
        for g in L["gestes"]:
            if g["etat"] != "fait" or seul and g["n"] not in seul:
                continue
            for e in g["effets"]:
                if e["f"] == "chose" and e["verbe"] == "ajouter" and g.get("ne"):
                    b.poser({"id": g["ne"], "etat": "retire"}, qui="lui", lot=L["id"] + "a")
                elif e["f"] == "chose" and e.get("avant"):
                    b.poser(dict(e["avant"], id=e["id"]), qui="lui", lot=L["id"] + "a")
                elif e.get("fait"):
                    (b.delier if e["f"] == "lier" else b.lier)(*e["fait"], e["sorte"], source="lui", lot=L["id"] + "a")

    def corriger(self, id, n, d):
        """0.67.0 : une ligne déjà faite, modifiée du doigt sous « Décider » (d : titre, quand, fin, quantite, unite, nombre, ou). → le lot qui l'écrit, "" si rien ne change, None si c'est impossible."""
        L = self.lire(id)
        g = next((g for g in (L or {}).get("gestes") or [] if g["n"] == n and g["etat"] in ("fait", "deja")), None)
        c = self.touchee(L, g) if g else None
        if not c or L["etat"] not in ("verifie", "partiel"):
            return None
        i = self.preparer("Modifier : " + c["titre"], [dict(d, verbe="changer", id=c["id"])], sujet=L["sujet"], direct=True)
        etat = self.lire(i)["gestes"][0]["etat"]
        if etat != "a_faire":
            self.abandonner(i, "skynet")
            return "" if etat == "deja" else None
        g["corrige"] = (g.get("corrige") or []) + [i]
        self.ecrire(L)
        return i

    def touchee(self, L, g):
        """La chose encore ouverte que cette ligne a ajoutée ou changée. None si elle n'est plus là, ou si elle vit dans une autre."""
        c = self.b.chose(self._id_de(L, f"n:{g['n']}") or "") if g["verbe"] == "ajouter" else self.b.chose(g.get("id") or "") if g["verbe"] == "changer" else None
        return c if c and c["etat"] == "valide" and c["ref"] and "/" not in c["ref"] and c["sorte"] in ("rappel", "evenement", "article") else None

    def corrigee(self, g):
        """La ligne telle qu'il l'a modifiée, une fois écrit pour de bon."""
        for i in g.get("corrige") or []:
            x = self.lire(i)
            z = x["gestes"][0] if x and x["etat"] in ("verifie", "partiel") else None
            if not z or z["etat"] not in ("fait", "deja"):
                continue
            if z.get("quantite") is not None or z.get("nombre"):
                g = {k: v for k, v in g.items() if k not in ("quantite", "unite", "nombre")}
            g = dict(g, **{k: z[k] for k in ("titre", "quand", "fin", "quantite", "unite", "nombre", "ou") if z.get(k) not in (None, "")})
            if z.get("ou"):
                g["range"] = z["ou"]
        return g

    def defaire_corrigee(self, id, n):
        """« Annuler » sur une ligne qu'il avait modifiée : elle repart en entier. → le lot à écrire, ou None pour le chemin ordinaire."""
        L = self.lire(id)
        g = next((g for g in (L or {}).get("gestes") or [] if g["n"] == n and g.get("corrige")), None)
        c = self.touchee(L, g) if g else None
        if not c:
            return None
        if c["sorte"] == "article" and g["verbe"] == "ajouter":  # renommé, il a pu changer de numéro dans la liste
            return self.preparer("Retirer " + c["titre"], [{"verbe": "retirer", "id": c["id"]}], sujet=L["sujet"], direct=True)
        for i in g["corrige"]:  # ce que sa propre retouche a écrit n'est pas le changement de quelqu'un d'autre
            for e in (self.lire(i) or {"plus": {}})["plus"].get("envers") or []:
                for o in L["plus"].get("envers") or []:
                    if e["v"] == o["v"] == "changer" and (e["l"], e.get("u")) == (o["l"], o.get("u")):
                        o["si"] = e["si"]
        self.ecrire(L)
        return None

    def remettre(self, id, n):
        """Une ligne défaite que finalement il veut : le même geste, dans un lot neuf. → son numéro, ou None."""
        L = self.lire(id)
        S = [g for g in (L or {}).get("gestes") or [] if g["n"] == n and (g["etat"] == "defait" or L["etat"] == "annule" or g.get("ne") and (self.b.chose(g["ne"]) or {}).get("etat") == "retire")]
        if not S:
            return None
        G = [{k: (self._id_de(L, v) or "" if isinstance(v, str) and v.startswith("n:") else v) for k, v in self.corrigee(g).items() if k in CHAMPS} for g in S]
        i = self.preparer(L["demande"], G, sujet=L["sujet"], direct=True)
        x, c = self.lire(i), self.b.chose(self._id_de(L, f"n:{n}") or "")
        if c and c["ref"] and "/" not in str(c["ref"]):  # la même chose revient : ce que le sujet contenait la suit
            for o in x["plus"]["ops"]:
                if o["v"] == "ajouter" and o["t"].endswith(c["qui"] or c["titre"]):
                    o["_ancien"] = c["ref"]
            self.ecrire(x)
        for g in S:
            g["etat"], g["remis"] = "defait", 1
        self.ecrire(L)
        return i

    # ------------------------------------------------------------ dire la vérité
    def dire(self, id):
        """Une phrase vraie, tirée de ce qui a été relu."""
        L = self.lire(id)
        G = [g for g in L["gestes"] if g["garde"]]
        G = [g for g in G if g["etat"] != "defait"]
        ok, ko = [g for g in G if g["etat"] in ("fait", "deja")], [g for g in G if g["etat"] in ("rate", "bloque")]
        if L["plus"].get("genre") == "annuler":
            return {"verifie": "Annulé, vérifié.", "partiel": "Annulé, sauf : " + ", ".join(dict.fromkeys(L["plus"].get("laisse") or [])) + " (changé entre-temps)."}.get(L["etat"], "J'annule.")
        if L["etat"] == "pret":
            return L["reponse"]
        if L["etat"] == "en_cours":
            return f"{len(L['plus'].get('faites') or {})} sur {len(L['plus']['ops'])}"
        if L["etat"] == "annule":
            return "Annulé, vérifié."
        if not ko:
            return "Fait, vérifié." if ok else "Rien à faire."
        if not ok and all(g["etat"] == "bloque" for g in ko):  # 0.68.0 : rien n'est écrit, et ça se dit d'abord
            return "Rien n'a été noté : " + self.pourquoi(ko) + "."
        return f"{len(ok)} sur {len(G)} fait{'s' if len(ok) > 1 else ''}. Il manque : " + self.pourquoi(ko) + "."

    def _nom(self, g):
        return (g.get("titre") or (self.b.chose(g["id"]) or {}).get("titre") or "une ligne") if g.get("id") or g.get("titre") else "une ligne"

    def pourquoi(self, G):
        """Ce qui n'a pas pu s'écrire : une raison ne se dit qu'une fois, même pour sept lignes."""
        R = {}
        for g in G:
            r = (g["raison"] or "refusé").rstrip(".")
            R.setdefault(r if re.match(r"«|Un rappel «", r) else f"{self._nom(g)} ({r[:1].lower() + r[1:]})", []).append(g)
        L = [(x[:1].lower() + x[1:] if x.startswith("Un ") else x) + (f" ({len(v)} fois)" if len(v) > 1 else "") for x, v in R.items()]
        return " ; ".join(L[:6]) + (f" ; et {len(L) - 6} autres" if len(L) > 6 else "")

    def refuse(self, id):
        """Vrai si aucune ligne gardée de ce lot ne peut s'écrire."""
        L = self.lire(id) if id else None
        G = [g for g in L["gestes"] if g["garde"]] if L else []
        return bool(G) and all(g["etat"] == "bloque" for g in G)

    def nommer(self, id, avant):
        """0.62.0 : une proposition refaite garde le nom de la première : « Et du coup ? » n'est pas un titre."""
        a, L = self.lire(avant), self.lire(id)
        if a and L:
            L["plus"]["nom"] = a["plus"].get("nom") or a["demande"]
            L["sujet"] = L["sujet"] or a["sujet"]
            self.ecrire(L)

    def titre(self, L):
        """De quoi parle la proposition : le sujet ou la chose de l'agenda qu'elle touche, sinon sa première demande."""
        c = self.b.chose(L["sujet"]) if L["sujet"] else None
        if not c:
            S = {v for g in L["gestes"] for v in (g.get("vers"),) if isinstance(v, str) and not v.startswith("n:")}
            c = self.b.chose(S.pop()) if len(S) == 1 else None
        if c and "/" in str(c.get("ref") or "") and c.get("sujet"):
            c = self.b.chose(c["sujet"]) or c
        if c and c["sorte"] in ("evenement", "sujet") and c["titre"]:
            return c["titre"][:80]
        return re.sub(r"^À propos d.{3,170}? : ", "", str(L["plus"].get("nom") or L["demande"]).split("\n")[0])[:80]

    def vue(self, id):
        """Ce que l'écran unique montre : des lignes, groupées, retouchables. Le même format pour tout."""
        L = self.lire(id)
        G, F = [], L["plus"].get("faites") or {}
        for g in map(self.corrigee, L["gestes"]):
            O = [o for o in L["plus"].get("ops") or [] if g["n"] in o["gs"]] if L["etat"] == "en_cours" else []
            c = self.b.chose(g["id"]) if g.get("id") and not str(g["id"]).startswith("n:") else None
            p = g.get("prix_vu") or {}
            G.append({k: v for k, v in {"n": g["n"], "v": g["verbe"], "k": g.get("sorte") or (c or {}).get("sorte"), "t": g.get("titre") or (c or {}).get("titre"), "quoi": (c or {}).get("titre") if c and g.get("titre") and g["titre"] != c["titre"] else None,
                                        "q": " · ".join(x for x in (f"×{g['nombre']}" if g.get("nombre") else "", dire_quantite(g.get("quantite"), g.get("unite")) if g.get("quantite") is not None else "") if x), "inv": (g.get("adultes") or 0) + (g.get("enfants") or 0) or None, "fin": g.get("fin"), "quand": g.get("quand"), "m": g.get("range"), "p": p.get("prix"), "pn": p.get("nature") if p.get("prix") is not None else None, "pl": p.get("le"), "pr": p.get("produit"), "pf": p.get("format") or None, "pu": p.get("unite"),
                                        "w": g.get("pourquoi"), "d": g.get("detail"), "o": g.get("pour"), "ok": 1 if g["garde"] else 0, "e": g["etat"], "r": g["raison"], "remis": g.get("remis"), "a": [x["texte"] for x in g.get("avis") or []], "f": 1 if O and all(str(o["n"]) in F for o in O) else None, "qn": g.get("nombre"), "qq": g.get("quantite"), "qu": g.get("unite")}.items() if v not in (None, "", [])})
        return {"id": id, "etat": L["etat"], "empreinte": L["empreinte"], "demande": L["demande"], "nom": self.titre(L), "reponse": L["reponse"], "dit": self.dire(id), "lignes": G, "total": L["plus"].get("total") or {}, "faits": len(F), "a_faire": len(L["plus"].get("ops") or []), "direct": bool(L["plus"].get("direct")), "annule": L["plus"].get("annule"), "sujet": L["sujet"], "annulable": L["etat"] in ("verifie", "partiel") and not L["plus"].get("annule") and bool(L["plus"].get("envers") or any(g["effets"] for g in L["gestes"] if g["etat"] == "fait"))}


__all__ = ["Lots", "FINIS", "sans_appui"]
