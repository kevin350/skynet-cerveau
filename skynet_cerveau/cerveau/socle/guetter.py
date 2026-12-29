"""Attendre à sa place : une réponse par mail, une promo, un prix, une date, quelqu'un. La maison regarde, sans Claude ; quand c'est là, le sujet le montre.

Ce qui n'arrive jamais ne disparaît pas en silence : au bout du délai, une question dans le sujet. Aucun nom du foyer ici."""
import datetime as dt
import json
import re

from .base import PROUVE
from .sources import cle

VIDES = set("le la les de du des un une et ou a au aux en pour avec sur par reponse mail retour promo prix moins cher dispo disponible confirmation devis".split())
SUITES = ["Je relance", "J'attends encore", "Laisse tomber"]


def groupes(mots):
    """« devis portail, Dupont » : deux façons de le reconnaître. Un mot courant seul ne suffit jamais."""
    G = [cle(x).split() for x in re.split(r"[,;/|]|\bou\b", str(mots or ""))]
    return [g for g in G if any(m not in VIDES and len(m) > 2 for m in g)]


def reconnu(G, *textes):
    """Tous les mots d'une des façons ; à partir de quatre mots, un peut manquer."""
    T = set(cle(" ".join(str(t or "") for t in textes)).split())
    return any(sum(m in T for m in g) >= len(g) - (len(g) > 3) and any(m in T for m in g if m not in VIDES) for g in G)


def seuil(*textes):
    """« sous 30 € » : le prix à ne pas dépasser."""
    m = re.search(r"(\d+(?:[.,]\d{1,2})?)\s*(?:€|euros?)", " ".join(str(t or "") for t in textes))
    return float(m[1].replace(",", ".")) if m else None


def euro(x):
    return f"{x:.2f}".replace(".", ",") + " €"


class Guetteur:
    def __init__(self, base, sujets):
        self.b, self.s = base, sujets

    def ouverts(self):
        return [c for c in self.b.choses("guet") if c["etat"] == "valide"]

    def vu(self, g):
        """→ (ce qui est arrivé, en une ligne ; la chose concernée ou None), ou None."""
        p, G, depuis = g["plus"], groupes(g["plus"].get("mots") or g["titre"]), g["cree"]
        ou = p.get("ou") or "mail"
        if ou == "mail":
            for m in reversed(self.b.choses("mail", None, de=depuis[:16], n=400)):
                q = m["plus"]
                if q.get("tas") == "pub" or not m["debut"] or self.b.local(dt.datetime.fromisoformat(m["debut"])) < self.b.local(dt.datetime.fromisoformat(depuis)) - dt.timedelta(minutes=1):
                    continue
                if reconnu(G, m["titre"], m["qui"], q.get("objet"), q.get("bref")):
                    return f"{m['qui'] or 'Quelqu un'} a écrit : {q.get('bref') or m['titre']}".replace("Quelqu un", "Quelqu'un"), m
        elif ou in ("promo", "prix"):
            max_ = seuil(g["titre"], p.get("mots"), p.get("alors"))
            for f in self.b.lire("SELECT * FROM fait WHERE attribut='prix' AND vu>=? ORDER BY vu DESC LIMIT 400", depuis[:10]):
                v = json.loads(f["valeur"])
                if (v.get("promo") if ou == "promo" else True) and reconnu(G, v.get("nom")) and (max_ is None or v["p"] <= max_):
                    if ou == "prix" and max_ is None and not self._moins_cher(f["sur"], v, depuis):
                        continue
                    return f"{v['nom']} : {euro(v['p'])}{' (' + v['promo'] + ')' if v.get('promo') else ''}, {'à Biocoop' if v.get('ou') == 'B' else 'au Drive'}", None
        return None

    def _moins_cher(self, sur, v, depuis):
        A = [json.loads(r["valeur"]) for r in self.b.lire("SELECT valeur FROM fait WHERE sur=? AND attribut='prix' AND vu<?", sur, depuis[:10])]
        A = [a["p"] for a in A if a.get("ou") == v.get("ou") and a.get("f") == v.get("f")]
        return bool(A) and v["p"] < min(A) - .01

    def fin(self, g):
        q = str(g["fin"] or "")
        try:
            d = dt.datetime.fromisoformat(q)
        except ValueError:
            return None
        return self.b.local(d if len(q) > 10 else d.replace(hour=19, minute=30))

    def tour(self):
        """→ ce qui vient d'arriver : [{guet, sujet, quoi, chose, prete}]. Chaque chose n'arrive qu'une fois."""
        n, L = self.b.horloge(), []
        for g in self.ouverts():
            fin, ou = self.fin(g), g["plus"].get("ou") or "mail"
            r = self.vu(g) if ou in ("mail", "promo", "prix") else (g["plus"].get("alors") or g["titre"], None) if ou == "date" and fin and n >= fin else None
            t = self.s.tete(g["id"])
            t = t if t and t["id"] != g["id"] else None
            if r:
                quoi, m = r
                with self.b.ensemble():
                    self.b.poser({"id": g["id"], "etat": "fait", "plus": dict(g["plus"], arrive=quoi, le=self.b.maintenant())})
                    if m and t:
                        self.b.lier(m["id"], t["id"], "dans", source="guet", confiance=PROUVE)
                    i, _ = self.b.poser({"sorte": "prete", "titre": g["titre"], "etat": "valide", "source": "guet", "ref": "g/" + g["id"], "plus": {k: v for k, v in {"genre": "info", "lignes": [quoi], "question": quoi, "arrive": 1, "mail": m and {"ref": m["ref"]}, "alors": g["plus"].get("alors")}.items() if v}})
                    if t:
                        self.b.lier(i, t["id"], "dans", source="guet")
                L.append({"guet": g, "sujet": t and t["id"], "quoi": quoi, "chose": m and m["id"], "prete": i})
            elif fin and n >= fin:
                with self.b.ensemble():
                    self.b.poser({"id": g["id"], "etat": "perime"})
                    i, _ = self.b.poser({"sorte": "question", "titre": f"{g['titre']} : {'des nouvelles' if ou == 'personne' else 'toujours rien'}, on fait quoi ?"[:160], "etat": "valide", "source": "guet", "ref": "q/" + g["id"],
                                         "debut": n.isoformat()[:16], "plus": {"choix": SUITES, **({"detail": g["plus"]["alors"]} if g["plus"].get("alors") else {})}})
                    if t:
                        self.b.lier(i, t["id"], "dans", source="guet")
        return L


__all__ = ["Guetteur", "reconnu", "groupes"]
