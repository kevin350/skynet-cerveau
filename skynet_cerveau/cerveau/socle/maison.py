"""Le seul passage entre le socle et la maison. Lire : les listes, à l'instant. Écrire : rien d'autre que le capteur du lot en cours (la porte fait le reste).
La copie dans la base suit chaque liste dès que sa signature change ; sinon rien n'est relu."""
import json
import time

from . import listes
from .savoirs import Savoirs
from .sources import MAGASIN_TEXTE

CAPTEUR_LOT = "sensor.skynet_cerveau_lot"
LISTE_LOTS = "todo.skynet_lots"
TAILLE = 15000


class Maison:
    def __init__(self, ha):
        """ha : l'accès de l'app (lire, etat, publier), déjà limité à la lecture et à ses propres capteurs."""
        self.ha, self.sig, self.t = ha, {}, {}

    def _items(self, l):
        r = self.ha.lire("todo", "get_items", {"entity_id": l, "status": [listes.OUVERT, listes.FAIT]}) or {}
        if l not in r:
            raise RuntimeError("liste illisible : " + l)  # jamais prise pour une liste vide
        return r[l].get("items", [])

    def texte(self, e):
        v = (self.ha.etat(e) or {}).get("state")
        return "" if v in (None, "unknown", "unavailable") else v

    def etat(self, L):
        return listes.Etat({l: self._items(l) for l in L}, {MAGASIN_TEXTE: self.texte(MAGASIN_TEXTE)})

    def publier(self, corps):
        t = json.dumps(corps, ensure_ascii=False)
        if len(t.encode()) > TAILLE:
            raise RuntimeError("lot trop gros pour être publié d'un coup")
        self.ha.publier(CAPTEUR_LOT, corps.get("lot") or "rien", dict(corps, friendly_name="SkyOS · lot en cours", icon="mdi:playlist-check"))

    def appuis(self):
        """Ce que la porte a noté : quel lot, quelle version, si elle a fini. Elle seule écrit cette liste."""
        R = []
        for i in self._items(LISTE_LOTS):
            try:
                d = json.loads(i.get("description") or "{}")
            except ValueError:
                continue
            if d.get("lot"):
                R.append(d)
        return R

    def vrai(self, lot, empreinte, sorte):
        """0.75.0 : cet appui est-il le sien ? True, False, ou None si personne n'a entendu qui l'a noté (l'app redémarrait)."""
        q = getattr(self.ha, "signatures", None)
        if not q:
            return True  # les essais sans comptes ; l'app, elle, écoute toujours
        r = q.appui(LISTE_LOTS, lot, empreinte)
        return True if r == "lui" or r == "maison" and sorte == "direct" else None if r == "inconnu" else False

    def changees(self, L):
        """Les listes dont la signature a bougé depuis la dernière copie (contrôle de sûreté toutes les 10 minutes)."""
        C = []
        for l in L:
            s = self.ha.etat(l)
            if not s or s.get("state") in ("unavailable", "unknown", None):
                continue
            g = f"{s.get('state')}|{s.get('last_updated')}"
            if g != self.sig.get(l) or time.time() - self.t.get(l, 0) > 600:
                C.append((l, g))
        return C

    def suivre(self, registre, savoirs):
        """La base rejoint la maison. Rend les listes relues."""
        C = self.changees(list(registre.par_liste) + list(Savoirs.LECTEURS))
        lues = {l: self._items(l) for l, _ in C}
        if "todo.skynet_rappels" in lues or "todo.skynet_mails" in lues:  # les sujets citent leurs rappels et leurs mails : à relire après eux
            for l in ("todo.skynet_agenda", "todo.skynet_suivis"):
                lues.setdefault(l, self._items(l))
        registre.suivre_tout({l: v for l, v in lues.items() if l in registre.par_liste})
        for l, v in lues.items():
            if l in Savoirs.LECTEURS:
                savoirs.apprendre_liste(l, v)
        for l, g in C:
            self.sig[l], self.t[l] = g, time.time()
        return sorted(lues)
