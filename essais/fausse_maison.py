"""Une maison en papier : mêmes listes, mêmes réponses, même porte que la vraie, et des pannes à la demande.
La porte d'ici suit exactement les règles de porte.yaml (contrôlées à part dans un vrai Home Assistant)."""
import copy
import hashlib
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skynet_cerveau", "cerveau"))
from socle import listes  # noqa: E402

BRING = ("todo.maison", "todo.hors_courses", "todo.hors_budget")
VERROU = ("todo.maison", "todo.hors_courses", "todo.hors_budget", "todo.skynet_rappels", "todo.skynet_agenda", "todo.skynet_suivis", "todo.skynet_carnet")
TEXTES = ("input_text.courses_magasin_cette_fois",)


class Coupure(Exception):
    pass


class FausseHA:
    def __init__(self, listes_, textes=None):
        self.L = {l: [dict(i) for i in I] for l, I in listes_.items()}
        self.L.setdefault("todo.skynet_lots", [])
        for l in BRING + VERROU:
            self.L.setdefault(l, [])
        self.T = dict(textes or {t: "" for t in TEXTES})
        self.capteurs, self.n, self.panne, self.lectures, self.ecrits = {}, 0, {}, 0, []
        self.v = {l: 0 for l in self.L}

    # ---- ce que voit le cerveau
    def lire(self, domaine, service, corps):
        assert (domaine, service) == ("todo", "get_items")
        l = corps["entity_id"]
        self.lectures += 1
        if self.panne.get("lire") == l:
            return {}
        return {l: {"items": copy.deepcopy([i for i in self.L.get(l, []) if i.get("status", "needs_action") in corps["status"]])}}

    def etat(self, e):
        if e in self.T:
            return {"state": self.T[e], "last_updated": ""}
        if e not in self.L:
            return None
        return {"state": str(sum(i.get("status") == "needs_action" for i in self.L[e])), "last_updated": str(self.v[e])}

    def publier(self, e, etat, attributs):
        assert e.startswith("sensor.skynet_cerveau")
        self.capteurs[e] = json.loads(json.dumps(attributs))

    # ---- ce que font les autres (la famille, Bring, les scripts)
    def bouge(self, l):
        self.v[l] += 1

    def ajouter(self, l, summary, description="", due=None):
        i = {"uid": str(uuid.uuid4()), "summary": summary, "description": description, "status": "needs_action"}
        if due:
            i["due"] = due
        self.L[l].append(i)
        self.bouge(l)
        return i["uid"]

    def trouver(self, l, uid):
        return next((i for i in self.L[l] if i["uid"] == uid), None)

    # ---- la porte
    def porte(self, lot, empreinte, automatique=False):
        """Un appui (ou l'automatisation, pour un lot direct ou une reprise). Refuse tout ce qui n'est pas prévu."""
        c = self.capteurs.get("sensor.skynet_cerveau_lot") or {}
        if c.get("lot") != lot or c.get("empreinte") != empreinte:
            return "autre version"
        if automatique and c["sorte"] == "oui" or not automatique and c["sorte"] == "reprise":
            return "pas prévu"
        ligne = next((i for i in self.L["todo.skynet_lots"] if i["summary"] == lot), None)
        d = json.loads(ligne["description"]) if ligne else None
        if ligne and c["sorte"] != "reprise":
            return "déjà fait"
        if c["sorte"] == "reprise" and (not d or d["empreinte"] != empreinte or any(o["s"] not in d["s"] for o in c["ops"])):
            return "pas accepté"
        if len(c["ops"]) > 80 or any(o["v"] not in listes.VERBES or o["l"] not in (TEXTES if o["v"] == "texte" else VERROU) for o in c["ops"]):
            return "interdit"
        if not ligne:
            d = {"lot": lot, "empreinte": empreinte, "s": c.get("accepte") or [o["s"] for o in c["ops"]], "fini": False, "tour": 0}
            ligne = {"uid": str(uuid.uuid4()), "summary": lot, "status": "needs_action", "description": json.dumps(d)}
            self.L["todo.skynet_lots"].append(ligne)
        num = dict(c.get("numeros") or {})
        for o in c["ops"]:
            self.n += 1
            if self.panne.get("coupe") == self.n:
                raise Coupure()
            if self.n in self.panne.get("rate", ()):
                continue
            self._une(o, num)
            f = self.panne.get("pendant")
            if f:
                f(self, o)
        d.update(fini=True, tour=d["tour"] + (c["sorte"] == "reprise"))
        ligne["description"] = json.dumps(d)
        self.bouge("todo.skynet_lots")
        return "ok"

    def _une(self, o, num):
        l, v = o["l"], o["v"]
        self.ecrits.append((v, l))
        if v == "texte":
            if hashlib.md5(self.T[l].encode()).hexdigest() == o["si"] and len(o["t"]) <= 255:
                self.T[l] = o["t"]
            return
        d = o.get("d")
        for a, b in num.items():
            d = d.replace(a, b) if d and b else d
        if d and "§" in d and listes._NEUF.search(d):
            return  # elle cite une ligne qui n'a pas pu être créée : pas écrite à moitié
        if v == "ajouter":
            u = self.ajouter(l, o["t"], d or "", o.get("q"))
            if o.get("k"):
                num[o["k"]] = u
            return
        i = self.trouver(l, o["u"])
        if not i or listes.empreinte(i) != o["si"]:
            return
        if v == "retirer":
            self.L[l].remove(i)
        elif v == "changer":
            i["summary"], i["description"] = o["t"], d or ""
            i.pop("due", None)
            if o.get("q"):
                i["due"] = o["q"]
        else:
            i["status"] = "completed" if v == "cocher" else "needs_action"
        self.bouge(l)
