"""La base s'enrichit seule, sans Claude : achats, prix, magasins habituels, tournées, goûts, liens sûrs. Et le rangement de la nuit.
Chaque fait garde sa source et sa date. Un prix relevé n'est jamais mélangé avec une estimation."""
import collections
import datetime as dt
import math
import re

from savoir import plat

from .base import DEDUIT, DIT, OUVERTS, PROUVE
from .sources import cle, objet, quantite

PRIX_FRAIS = 75  # jours : au-delà, un prix relevé est annoncé comme une estimation
# Familles de mots, générales (aucun produit du foyer) : pour comprendre une règle dite sur toute une famille.
VIANDE_ROUGE = "boeuf bourguignon steak entrecote veau agneau gigot bavette onglet merguez tartare chevreuil cheval".split()
FRUITS_LEGUMES = ("salade laitue batavia roquette tomate carotte poireau oignon echalote ail chou courgette aubergine poivron concombre radi navet panai betterave celeri fenouil endive epinard brocoli courge potimarron potiron patate artichaut asperge champignon haricot petit "
                  "pomme poire banane orange citron clementine mandarine kiwi raisin fraise framboise peche abricot prune cerise melon pasteque ananas mangue fruit legume persil coriandre basilic menthe ciboulette sauge thym romarin gingembre").split()
_EURO = re.compile(r"(\d+(?:[.,]\d+)?)\s*€")
_POIDS = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|cl|ml|l)\b", re.I)


def contenance(t):
    """« les 6 bouteilles de 1l - 6l » → (6000, "ml") ; « la barquette de 200 g » → (200, "g") ; « la pièce » → (1, "pièce")."""
    P = _POIDS.findall(str(t or ""))
    if P:
        m = re.search(r"(\d+)\s*[×x]\s*(\d+(?:[.,]\d+)?)\s*(kg|g|cl|ml|l)\b", str(t), re.I)
        if m:
            q = quantite(m.group(2) + " " + m.group(3).lower())
            return q[0] * int(m.group(1)), q[1]
        return quantite(P[-1][0] + " " + P[-1][1].lower())
    return (1, "pièce") if "piece" in plat(t) else None


class Savoirs:
    def __init__(self, base, registre):
        self.base, self.reg = base, registre

    # ------------------------------------------------------------ lire ce que la maison relève déjà
    def _prix(self, nom, p, format, ou, le, source, mots=(), promo=""):
        if not nom or not isinstance(p, (int, float)) or p <= 0:
            return
        c = contenance(format)
        self.base.apprendre("produit:" + cle(nom), "prix", {k: v for k, v in {"p": round(float(p), 2), "f": format, "c": c, "ou": ou, "nom": nom, "promo": promo}.items() if v}, source, vu=le)
        for m in mots:
            if m and cle(m) != cle(nom):
                self.base.apprendre("produit:" + cle(m), "est", cle(nom), source, vu=le)

    def commandes(self, items):
        for i in items:
            f = objet(i.get("description"), "COMMANDE ")
            if not f:
                continue
            m = re.match(r"(\d\d)/(\d\d)/(\d{4}) entre (\d\d)h(\d\d)", str(f.get("retrait") or ""))
            r = f"{m.group(3)}-{m.group(2)}-{m.group(1)}T{m.group(4)}:{m.group(5)}" if m else None
            le = str(f.get("recu") or r or "")[:10]
            self.base.apprendre("magasin:D", "passage", {"commande": str(f.get("recu") or "")[:16], "retrait": r, "n": str(f.get("n") or ""), "total": str(f.get("total") or "")}, "commandes", vu=le)
            L = [x.strip() for x in str(f.get("texte") or "").splitlines() if x.strip()]
            for k, x in enumerate(L):
                q = re.fullmatch(r"x\s?(\d{1,3})", x)
                if not q or k < 2 or k + 1 >= len(L) or "indisponible" in L[k - 1].lower():
                    continue
                e = _EURO.search(L[k + 1])
                if e:
                    self._prix(L[k - 2], float(e.group(1).replace(",", ".")), L[k - 1], "D", le, "commandes")
                    self.base.apprendre("produit:" + cle(L[k - 2]), "achat", {"q": int(q.group(1)), "ou": "D", "le": le}, "commandes", vu=le)

    def promos(self, items):
        for i in items:
            f = objet(i.get("description"), "PROMO ")
            if f:
                self._prix(i.get("summary"), f.get("prix"), f.get("format") or "", "D", str(f.get("le") or "")[:10], "promos", [f.get("mot")], f.get("promo") or "")

    def biocoop(self, items):
        for i in items:
            d = str(i.get("description") or "")
            t = objet(d, "TICKET ") if d.startswith("TICKET") else None
            if t:
                self.base.apprendre("magasin:B", "passage", {"retrait": str(t.get("le")), "total": t.get("total")}, "tickets", vu=str(t.get("le")))
                continue
            f, m = objet(d, "PRIX "), i.get("summary") or ""
            if not f:
                continue
            le = str(f.get("le") or "")[:10]
            self.base.apprendre("produit:" + cle(m), "magasin", "B", "tickets", vu=le, confiance=DEDUIT)
            for p in f.get("produits") or []:
                nom, _, eu = str(p).rpartition(" · ")
                e = _EURO.search(eu)
                if not nom or not e:
                    continue
                v, k = float(e.group(1).replace(",", ".")), re.search(r"\((\d+(?:[.,]\d+)?)\s*€/kg\)", nom)
                propre = re.sub(r"\s*\([^)]*\)", "", nom).strip()
                mult = re.search(r"× (\d+)", propre)
                if k:
                    v, fmt = float(k.group(1).replace(",", ".")), "1 kg"
                    propre = re.sub(r"\s*\d+(?:[.,]\d+)?\s*(?:kg|g)\b", "", propre)
                else:
                    v, fmt = v / int(mult.group(1)) if mult else v, " ".join(" ".join(x) for x in _POIDS.findall(propre)[-1:])
                self._prix(propre, v, fmt, "B", le, "tickets", [m], "promo" if "(promo" in nom else "")
                if k:
                    self.base.apprendre("produit:" + cle(propre), "au_poids", True, "tickets", vu=le)

    def besoins(self, items):
        """Les unités de besoin de la maison : quel magasin, quel rythme."""
        for i in items:
            f = objet(i.get("description"), "UB ")
            for m in (f or {}).get("mots") or []:
                k = "produit:" + cle(m)
                if f.get("magasin") in ("B", "D"):
                    self.base.apprendre(k, "magasin", f["magasin"], "courses_ub", confiance=PROUVE)
                self.base.apprendre(k, "rythme", {a: f.get(b) for a, b in (("type", "type"), ("delai", "delai"), ("dernier", "dernier"), ("prevision", "prevision")) if f.get(b)}, "courses_ub")

    def regles_courses(self, items):
        """Le carnet des courses : ses règles, dites par lui, passent avant ce qui est déduit."""
        for i in items:
            t = i.get("summary") or ""
            m = re.match(r"Magasin · (.+?) : (.+)", t)
            if m and plat(m.group(1)) == "biocoop":
                for x in re.sub(r"\([^)]*\)", "", re.sub(r", ingrédients de .*", "", m.group(2))).split(","):
                    if x.strip():
                        self.base.apprendre("produit:" + cle(x), "magasin", "B", "carnet_courses", confiance=DIT)
            m = re.match(r"Magasin · fruits et légumes ailleurs(?:, sauf les (\w+) \(Drive\))?", t)
            if m:
                sauf = cle(m.group(1) or "")
                self.base.apprendre("famille:fruits_legumes", "magasin_famille", {"mots": [w for w in FRUITS_LEGUMES if w != sauf], "ou": "B"}, "carnet_courses", confiance=DEDUIT)
                if sauf:
                    self.base.apprendre("produit:" + sauf, "magasin", "D", "carnet_courses", confiance=DIT)
            if i.get("uid") and not self.base.par_ref("carnet_courses", i["uid"]):
                self.base.poser({"sorte": "regle", "titre": t, "source": "carnet_courses", "ref": i["uid"], "confiance": DIT, "plus": {"domaine": "courses"}}, qui="maison", note=False)

    def gouts(self, items):
        for i in items:
            t, f = i.get("summary") or "", objet(i.get("description")) or {}
            if t.startswith("Goûts "):
                q = t[6:].strip()
                self.base.oublier("foyer", "aime_pas", "recettes:" + q)
                for m in f.get("n") or []:
                    self.base.apprendre("foyer", "aime_pas", {"mots": [cle(m)], "dit": m}, "recettes:" + q, a_qui=q, confiance=DIT)
            elif t == "Foyer":
                self.base.oublier("foyer", None, "recettes:foyer")
                if f.get("rouge") == 1:
                    self.base.apprendre("foyer", "habitude", {"mots": VIANDE_ROUGE, "dit": "pas de viande rouge"}, "recettes:foyer", a_qui="foyer", confiance=DIT)
                for m in f.get("e") or []:
                    self.base.apprendre("foyer", "jamais", {"mots": [cle(m)], "dit": str(m)}, "recettes:foyer", a_qui="foyer", confiance=DIT)
                if f.get("p"):
                    self.base.apprendre("foyer", "personnes", int(f["p"]), "recettes:foyer", confiance=DIT)

    LECTEURS = {"todo.courses_commandes": "commandes", "todo.courses_promos": "promos", "todo.courses_prix_biocoop": "biocoop", "todo.courses_ub": "besoins", "todo.courses_carnet": "regles_courses", "todo.skynet_recettes": "gouts"}

    def apprendre_liste(self, liste, items):
        with self.base.ensemble():
            getattr(self, self.LECTEURS[liste])(items)

    # ------------------------------------------------------------ s'en servir
    def _cles(self, titre):
        k = cle(titre)
        return [k] + [f["valeur"] for f in self.base.faits("produit:" + k, "est")]

    def _meme(self, M, nom):
        """Le mot cherché nomme-t-il ce produit, ou seulement son parfum ou sa marque ? Une eau au concombre n'est pas un concombre, « Atelier Blini Houmous » n'est pas un blini.
        Un autre besoin connu juste avant ou juste après le mot = un autre produit : mieux vaut une estimation qu'un faux relevé."""
        tetes = {f["sur"][8:].split()[0] for a in ("rythme", "magasin") for f in self.base.faits(attribut=a) if f["sur"].startswith("produit:") and f["sur"][8:]} - set(M)
        N = cle(nom.split(" - ")[0]).split()
        if not set(M) <= set(N):
            return False
        i = N.index(M[0])
        if i == 1 and len({tuple(cle(f["valeur"]["nom"]).split()[2:3]) for f in self.base.faits(attribut="prix") if cle(f["valeur"]["nom"]).split()[:2] == N[:2]}) > 1:
            return False  # une marque en deux mots, commune à plusieurs produits
        return not tetes & set(N[:i]) and not tetes & set(N[max(N.index(m) for m in M) + 1:][:1])

    def prix(self, titre, q=None, u=None, ou="", estime=None):
        """→ {prix, nature : relevé ou estimé, le, produit}. « Relevé » seulement si le format se compare et que le prix est récent ; sinon « estimé », ou rien."""
        F = [f for k in self._cles(titre) for f in self.base.faits("produit:" + k, "prix")]
        if not F:  # un produit dont le nom contient tous les mots demandés
            M = cle(titre).split()
            for r in self.base.lire("SELECT DISTINCT sur FROM fait WHERE attribut='prix' AND sur LIKE ?", f"%{M[0] if M else '¤'}%"):
                N = r["sur"][8:].split()
                if set(M) <= set(N[:9]) and (N.index(M[0]) == 0 or N[N.index(M[0]) - 1] not in ("au", "aux", "saveur", "gout", "sauce", "a", "la")):
                    F += [f for f in self.base.faits(r["sur"], "prix") if self._meme(M, f["valeur"]["nom"])]
        F = [f for f in F if not ou or f["valeur"].get("ou") == ou] or []
        jour, meilleur = self.base.horloge().date(), None
        M = set(cle(titre).split())
        for f in sorted(F, key=lambda f: (M <= set(cle(f["valeur"]["nom"]).split()), f["vu"]), reverse=True):  # le vrai nom d'abord, puis l'équivalent
            v, c = f["valeur"], f["valeur"].get("c")
            poids = self.base.sait(f["sur"], "au_poids")
            if q is None:
                n = 1 if not poids else None
            elif u in ("g", "ml"):
                n = (q / c[0] if poids else math.ceil(q / c[0] - .05)) if c and c[1] == u else None
            else:
                n = q if not poids and not u else None  # « 8 tranches » ne dit pas combien de paquets
            if n is None or estime and not .4 <= v["p"] * n / float(estime) <= 2.5:  # si loin de l'ordre de grandeur que ce n'est pas le même format
                continue
            age = (jour - dt.date.fromisoformat(f["vu"][:10])).days
            meilleur = {"prix": round(v["p"] * n, 2), "nature": "releve" if age <= PRIX_FRAIS else "estime", "le": f["vu"][:10], "produit": v["nom"], "unite": v["p"], "format": v.get("f") or "", "paquets": n if isinstance(n, int) else None}
            break
        if meilleur:
            return meilleur
        return {"prix": round(float(estime), 2), "nature": "estime"} if estime else {"prix": None, "nature": "inconnu"}

    def tournee(self, ou, le=None):
        """La prochaine fois où ce magasin livre : jour habituel d'après les vrais passages, jour de commande d'après ses rappels. Rien de codé en dur.
        0.70.0 : « debut » = l'heure où il s'y met (le premier rappel de ce jour-là), « limite » = la fin de cette journée. L'heure d'un rappel n'est pas une fermeture."""
        n = le or self.base.horloge()
        P = [self.base.local(dt.datetime.fromisoformat(f["valeur"]["retrait"])) for f in self.base.faits("magasin:" + ou, "passage") if f["valeur"].get("retrait")]
        if not P:
            return None
        jour = collections.Counter(p.weekday() for p in P).most_common(1)[0][0]
        heure = collections.Counter(p.hour for p in P if p.weekday() == jour).most_common(1)[0][0] or 10
        debut, limite, encours, depart = None, None, None, n
        if ou == "D":
            if max(P) > n:
                depart = encours = max(P)  # la commande en cours est déjà passée : ce qui s'ajoute attendra la suivante
            A = lambda etats: [self.base.local(dt.datetime.fromisoformat(c["debut"])) for c in self.base.choses(("rappel", "routine"), etats, n=5000) if c["debut"] and {"faire", "drive"} <= set(plat(c["titre"]).split())]
            q = min((q for q in A(OUVERTS) if (q > encours if encours else q.date() >= n.date())), default=None)
            if q:
                debut = min(x for x in A(OUVERTS + ("fait",)) if x.date() == q.date())  # le premier rappel coché ne décale pas le début
                limite = q.replace(hour=23, minute=59, second=0, microsecond=0)
                depart = max(depart, q)
        d = depart.replace(hour=heure, minute=0, second=0, microsecond=0) + dt.timedelta(days=(jour - depart.weekday()) % 7)
        if d <= depart:
            d += dt.timedelta(days=7)
        dit = lambda x: x.isoformat(timespec="minutes") if x else None
        return dict({"debut": dit(debut), "limite": dit(limite), "retrait": dit(d)}, **({"en_cours": dit(encours)} if encours else {}))

    # ------------------------------------------------------------ liens sûrs, sans demander
    def relier(self):
        """Même numéro de commande, de colis ou de dossier = même chose. Deux mots communs ne suffisent jamais : ça, c'est une question."""
        b, G, n = self.base, collections.defaultdict(list), 0
        for c in b.choses(("mail", "colis", "rappel", "suivi", "affaire"), etats=None, n=20000):
            if c["etat"] == "retire":
                continue
            N = {str(c["plus"].get("numero") or "")} if c["sorte"] in ("mail", "colis") else set(re.findall(r"\b\d{9,20}\b", " ".join([c["titre"], c["plus"].get("note", "")])))
            for x in N:
                if len(x) >= 8:
                    G[x].append(c)
        with b.ensemble():
            for L in G.values():
                tete = next((c for s in ("colis", "suivi", "affaire", "rappel") for c in L if c["sorte"] == s), None)
                for c in L if tete else ():
                    if c["id"] != tete["id"] and not b.un("SELECT 1 FROM lien WHERE de=? AND vers=? AND sorte='pareil'", c["id"], tete["id"]):
                        n += b.lier(c["id"], tete["id"], "pareil", source="numero", confiance=PROUVE)
        return n

    # ------------------------------------------------------------ la nuit
    def nuit(self, copies=None):
        """Doublons à demander, périmés, contrôle, copie. Ne supprime rien de ce qui appartient à la maison."""
        b, R = self.base, {"doublons": [], "perimes": 0, "liens": self.relier()}
        n = b.horloge()
        G = collections.defaultdict(list)
        for c in b.choses(("rappel", "article", "sujet", "note", "idee"), n=20000):
            G[c["sorte"], cle(c["titre"]), str(c["debut"] or "")[:10], c["plus"].get("_l")].append(c)
        for L in G.values():
            if len(L) > 1 and not b.un("SELECT 1 FROM lien WHERE sorte='pas_pareil' AND de IN (?,?) AND vers IN (?,?)", L[0]["id"], L[1]["id"], L[0]["id"], L[1]["id"]):
                R["doublons"].append([c["id"] for c in L])
        with b.ensemble():
            hier = (n - dt.timedelta(days=1)).isoformat(timespec="minutes")
            for c in b.choses(source="base", n=20000):
                if c["fin"] and c["fin"] < hier and c["etat"] == "propose":
                    b.poser({"id": c["id"], "etat": "perime"})
                    R["perimes"] += 1
            for r in b.lire("SELECT id FROM lot WHERE etat='pret' AND maj<?", (n - dt.timedelta(days=14)).isoformat(timespec="seconds")):
                b.db.execute("UPDATE lot SET etat='perime' WHERE id=?", [r["id"]])
                R["perimes"] += 1
            b.db.execute("DELETE FROM fait WHERE jusqua IS NOT NULL AND jusqua<?", [(n - dt.timedelta(days=400)).isoformat()])
            b.db.execute("DELETE FROM journal WHERE le<? AND quoi IN ('changé','nouveau') AND qui='maison'", [(n - dt.timedelta(days=730)).isoformat()])
        if not b.saine():
            raise RuntimeError("la base est abîmée : reprendre la dernière copie")
        R["copie"] = b.copier(copies) if copies else None
        b.db.execute("PRAGMA optimize")
        b.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return R


__all__ = ["Savoirs", "contenance"]
