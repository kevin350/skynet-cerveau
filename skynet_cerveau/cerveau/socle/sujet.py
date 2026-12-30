"""Le sujet entier : ce qu'il faut avoir sous les yeux pour en parler, rassemblé par la maison, sans Claude.

Un sujet = une chose de l'agenda, un sujet suivi, ou n'importe quelle chose dont il parle. Tout vit dedans : rappels, courses, mails, cadeau,
recherche, ce qui est prêt et attend, ce qu'on guette, les questions encore ouvertes, et la conversation, une seule, d'où qu'il parle.
Rien ici ne décide quoi que ce soit : c'est de la matière. Aucun nom du foyer dans ce fichier."""
import datetime as dt
import json
import re

from savoir import plat

from .base import DIT, OUVERTS
from .sources import cle, dire_quantite

JL = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
TETES = ("sujet", "evenement", "suivi")          # ce qui porte un sujet
INTERNES = ("prete", "guet", "question")        # ce que Skynet garde pour lui dans le sujet : rien à écrire dans la maison
SUITE = 20 * 60                                  # sans page ouverte : la dernière chose dite reste le sujet, vingt minutes
ECHANGES = 8

# Ce que la maison sait faire : ce que ça fait, ce que ça entraîne, ses limites. Jamais « quand » : c'est à lui de le déduire.
CAPACITES = {
    "robots": "Un robot par étage, aspire ou lave, pièce par pièce. Environ une heure et demie pour tout le bas ; bruyant, sol humide un quart d'heure après. Ne part ni la nuit, ni tout seul quand il y a des invités.",
    "mode invité": "La maison se fait discrète entre deux heures : pas de robot, annonces muettes, chauffage sans coupure. Se met et s'arrête seul aux heures de l'agenda.",
    "courses": "Deux magasins, une liste. Le Drive se commande par lui, puis se retire à un créneau ; après la commande, trop tard pour ajouter. Un article porte sa quantité et pour quoi il est pris.",
    "repas": "Des recettes simples cherchées sur le web, avec les goûts de chacun et le nombre à table ; les ingrédients vont dans les courses.",
    "rappels et trajet": "Un rappel avec un lieu calcule la route et prévient avant de partir, avec Waze. Deux choses au même endroit peuvent se faire en un seul trajet.",
    "mails": "Lire tous ses mails, préparer une réponse ou une relance. C'est toujours lui qui envoie.",
    "guetter": "Attendre à sa place : une réponse par mail, une promo, un prix, une date, une chose de la maison ; puis en reparler.",
    "recherche": "Chercher sur le web en fond, comparer deux ou trois choix avec prix et adresse, et revenir avec.",
    "confort": "Chauffage du salon, volets, télé, musique, annonces sur les enceintes, lumière dehors, minuteurs, réveil.",
}


def quand(s, auj):
    """Une date qui se lit : « samedi 02/01 18:00 »."""
    try:
        d = dt.datetime.fromisoformat(str(s)[:16])
    except (TypeError, ValueError):
        return str(s or "")
    j = (d.date() - auj).days
    nom = "aujourd'hui" if j == 0 else "demain" if j == 1 else JL[d.weekday()]
    return f"{nom} {d:%Y-%m-%d}" + (f" {d:%H:%M}" if len(str(s)) > 10 else "")


class Sujet:
    def __init__(self, base, savoirs, planning=None):
        """planning() → l'agenda du foyer (agenda.Agenda) : qui est où, sans rien recalculer ici."""
        self.b, self.sav, self.planning = base, savoirs, planning or (lambda: None)

    # ------------------------------------------------------------ de quel sujet parle-t-il ?
    def tete(self, id):
        """Le sujet qui contient cette chose, ou elle-même."""
        vus, c = set(), self.b.chose(id) if id else None
        while c and c["sorte"] not in ("sujet", "suivi") and c["id"] not in vus:
            vus.add(c["id"])
            D = [x for x in self.b.lies(c["id"]) if x["etat"] != "retire" and (x["lien"] == "dans" and c["sorte"] != "evenement" or x["lien"] in ("dans", "vient_de") and x["sorte"] == "sujet")]  # une date née d'un sujet en fait partie
            if not D:
                break
            c = next((x for x in D if x["source"] != "entrer"), D[0])  # 0.70.0 : un sujet qu'il suit passe avant celui né en parlant
        return c

    def courant(self, page=None):
        """La page ouverte d'abord ; sinon la dernière chose dite, si elle est fraîche. Sinon rien : à lui de le comprendre."""
        if page:
            return self.tete(page)
        e = self.b.un("SELECT sujet, le FROM echange WHERE sujet<>'' ORDER BY rowid DESC LIMIT 1")
        if e and (self.b.horloge() - dt.datetime.fromisoformat(e["le"])).total_seconds() < SUITE:
            return self.b.chose(e["sujet"])
        return None

    # ------------------------------------------------------------ la conversation : une seule, rangée par sujet
    def dire(self, lui, toi, sujet="", page="", corps=None):
        with self.b.ensemble():
            self.b.db.execute("INSERT INTO echange (le, sujet, page, lui, toi, corps) VALUES (?,?,?,?,?,?)", [self.b.maintenant(), sujet or "", page or "", lui, toi, json.dumps(corps or {}, ensure_ascii=False)])
            return self.b.un("SELECT last_insert_rowid() AS n")["n"]

    def ranger(self, n, sujet):
        """Une chose dite rejoint son sujet ; celles d'avant, dites au même endroit et restées sans sujet, viennent avec elle."""
        if not sujet:
            return
        with self.b.ensemble():
            e = self.b.un("SELECT * FROM echange WHERE rowid=?", n)
            if not e or e["sujet"]:
                return
            for x in self.b.lire("SELECT rowid AS n, * FROM echange WHERE rowid<=? AND page=? ORDER BY rowid DESC LIMIT 6", n, e["page"]):
                if x["sujet"] or x["n"] != n and ("?" not in x["toi"] or (dt.datetime.fromisoformat(e["le"]) - dt.datetime.fromisoformat(x["le"])).total_seconds() > SUITE):
                    break  # une question à lui, puis sa réponse : la même conversation
                self.b.db.execute("UPDATE echange SET sujet=? WHERE rowid=?", [sujet, x["n"]])

    def corps(self, n, f):
        """Ce qui a bougé dans un échange (répondu, défait) : f(corps) le change."""
        e = self.b.un("SELECT corps FROM echange WHERE rowid=?", n)
        if e:
            c = json.loads(e["corps"] or "{}")
            f(c)
            with self.b.ensemble():
                self.b.db.execute("UPDATE echange SET corps=? WHERE rowid=?", [json.dumps(c, ensure_ascii=False), n])

    def echanges(self, sujet=None, n=ECHANGES, avant=None):
        """Ceux du sujet, et ceux dits dans sa page même s'ils parlaient d'autre chose (0.65.0) ; sans sujet, les tout derniers. avant : seulement les plus anciens que ce numéro."""
        L = self.b.lire("SELECT rowid AS n, * FROM echange WHERE (? IS NULL OR sujet=? OR page=?) AND (? IS NULL OR rowid<?) ORDER BY rowid DESC LIMIT ?", sujet, sujet, sujet, avant, avant, n)
        return [dict(r, corps=json.loads(r["corps"] or "{}")) for r in reversed(L)]

    # ------------------------------------------------------------ ce qui vit dedans
    def morceaux(self, id):
        """(Les étapes écrites d'avance, robot ou repas à chaque réception, n'en sont plus : c'est lui qui voit ce qu'il faut.)
        Tout ce qui est dans le sujet, et où ça en est : a_demander, prete, guet, decide, fait. C'est aussi ce que montre l'écran."""
        L, vus = [], set()
        for c in self.b.lies(id, "dans", "de") + [x for x in self.b.lies(id, sens="de") + self.b.lies(id) if x["lien"] not in ("dans", "pas_pareil", "preuve")]:
            if c["id"] in vus or c["id"] == id or c["etat"] == "retire" or c["sorte"] == "etape" or c["sorte"] in TETES and not (c["sorte"] == "evenement" and c["lien"] in ("dans", "vient_de")):
                continue
            vus.add(c["id"])
            ou = "fait" if c["etat"] in ("fait", "abandonne", "perime", "remplace") else {"question": "a_demander", "prete": "prete", "guet": "guet", "attente": "guet"}.get(c["sorte"]) or "decide"
            L.append(dict(c, ou=ou))
        return L

    # ------------------------------------------------------------ autour : la revue que quelqu'un d'attentif ferait en silence
    def jours(self, de, combien, sauf=None, rappels=True):
        """Une ligne par jour : qui travaille, ce qui est prévu, ce qu'il a à faire ce jour-là."""
        ag, auj, L = self.planning(), self.b.horloge().date(), []
        E, R = {}, {}
        for c in self.b.choses(("evenement", "suivi"), de=(de - dt.timedelta(days=15)).isoformat(), a=(de + dt.timedelta(days=combien)).isoformat()):
            if c["id"] == sauf:
                continue
            a, z = dt.date.fromisoformat(c["debut"][:10]), dt.date.fromisoformat((c["fin"] or c["debut"])[:10])
            if (c["fin"] or "")[11:16] in ("00:00",) and z > a:
                z -= dt.timedelta(days=1)
            for k in range(min((z - a).days, 20) + 1):
                E.setdefault(a + dt.timedelta(days=k), []).append((f"{c['debut'][11:16]}" + (f"-{c['fin'][11:16]}" if len(c["fin"] or "") > 10 else "") + " " if len(c["debut"]) > 10 else "") + c["titre"])
        for c in self.b.choses("rappel", de=de.isoformat(), a=(de + dt.timedelta(days=combien)).isoformat()):
            R.setdefault(dt.date.fromisoformat(c["debut"][:10]), []).append(f"{c['debut'][11:16]} {c['titre'][:60]}")
        T = {}
        for c in self.b.choses("routine", de=de.isoformat(), a=(auj + dt.timedelta(days=12)).isoformat()):
            T.setdefault(dt.date.fromisoformat(c["debut"][:10]), []).append(c["titre"][:40])
        for k in range(combien):
            j = de + dt.timedelta(days=k)
            x = []
            if ag:
                w = ag.resume(j.isoformat()) if callable(getattr(ag, "resume", None)) else ""
                x.append(w if isinstance(w, str) else ", ".join(str(y) for y in w or []))
            if E.get(j):
                x.append("prévu : " + " ; ".join(E[j]))
            if rappels and R.get(j):
                x.append("à faire : " + " ; ".join(R[j][:6]) + (f" et {len(R[j]) - 6} autres" if len(R[j]) > 6 else ""))
            if rappels and T.get(j):
                x.append("habitudes : " + ", ".join(T[j][:6]))
            L.append(f"{JL[j.weekday()]} {j}{' (demain)' if (j - auj).days == 1 else ' (aujourd hui)' if j == auj else ''} · " + " · ".join(y for y in x if y))
        return L

    def ce_qu_il_sait(self, demande, s, n=14):
        """Ce qu'il a dit, un jour, et qui touche à ce sujet ; les règles de vie passent toujours."""
        T = set(cle(" ".join(str(x or "") for x in (demande, (s or {}).get("titre"), (s or {}).get("qui")))).split())
        L = []
        for c in self.b.choses("savoir"):
            if c["plus"].get("theme") == "stop":
                continue
            m = len(T & set(cle(c["titre"]).split()))
            L.append((m, c["plus"].get("theme") in ("famille", "courses"), c["titre"]))
        return [t for m, f, t in sorted(L, key=lambda x: (-x[0], -x[1])) if m or f][:n]


__all__ = ["Sujet", "CAPACITES", "TETES", "INTERNES", "quand", "JL"]
