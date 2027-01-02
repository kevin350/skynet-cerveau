"""Le monde inventé des essais du pont : les mêmes listes que essais.py."""
import datetime as dt
import json
import os
import time
import zoneinfo

os.environ["TZ"] = "UTC"  # comme dans l'app : la machine n'est pas à l'heure de la maison
time.tzset()
PARIS = zoneinfo.ZoneInfo("Europe/Paris")
from fausse_maison import FausseHA  # noqa: E402

N = dt.datetime(2026, 12, 28, 17, tzinfo=PARIS)
RATES = []


def ok(nom, v, quoi=""):
    print("  bon " if v else "  RATÉ", nom, "" if v else quoi)
    if not v:
        RATES.append(nom)


def leve(f, *a, **k):
    try:
        f(*a, **k)
    except Exception as e:
        return e
    return None


def i(t, d="", due=None, st="needs_action", uid=None, _n=[0]):
    _n[0] += 1
    return dict({"uid": uid or f"u{_n[0]}", "summary": t, "description": d if isinstance(d, str) else json.dumps(d, ensure_ascii=False), "status": st}, **({"due": due} if due else {}))


def maison(**plus):
    L = {"todo.maison": [i("Lait", "×2")], "todo.skynet_rappels": [i("Faire Drive", "[routine] 2026-12-31T12:00", "2026-12-31T12:00:00+01:00", uid="rd"), i("Appeler Paul", "", "2027-01-02T09:00:00+01:00", uid="rp")],
         "todo.skynet_agenda": [i("Fête", {"k": "ev", "id": "m1", "t": "r", "j": "2027-01-03", "h": "11:00", "fi": "18:00", "q": "les voisins", "a": 8, "e": 3, "rec": 1}, uid="ev")],
         "todo.skynet_suivis": [i("Sujet : Toit", {"k": "suj", "e": "on", "n": "Toit", "ra": ["rp"], "rt": {}, "ml": [], "li": []}, uid="st")],
         "todo.courses_commandes": [i("Commande", 'COMMANDE {"n":111111111,"recu":"2026-12-%02dT16:00+01:00","retrait":"%02d/12/2026 entre 10h00 et 10h30","total":"9 €","texte":"2 produits\\nMarque Lait demi-écrémé\\nla bouteille de 1l\\nx2\\n1,10 €\\n2,20 €\\nMarque Jambon\\nla barquette de 200 g\\nx1\\n3,00 €\\n3,00 €"}' % (j - 1, j)) for j in (12, 19, 26)],
         "todo.courses_prix_biocoop": [i("Carottes", 'PRIX {"prix":1.7,"le":"2026-12-26","produits":["Carottes 0,595 kg (2,90 €/kg) · 1,73 €"]}'), i("Ticket", 'TICKET {"le":"2026-12-26","total":50}')],
         "todo.courses_carnet": [i("Magasin · Biocoop : Café, Soupe"), i("Magasin · fruits et légumes ailleurs, sauf les avocats (Drive)")],
         "todo.skynet_recettes": [i("Foyer", {"p": 4, "rouge": 1, "e": ["Arachide"]}), i("Goûts Ana", {"a": [], "n": ["Poireaux"]})]}
    L.update(plus)
    return FausseHA(L)


# 0.68.0 : la table de la maison, pour les robots
ROBOTS = {"e": {}, "pieces": [["Entrée", "entree", "Entrée", "rdc"], ["Salon", "salon|sejour", "Salon", "rdc"], ["Salle à manger", "salle a manger|coin repas", "Salle à manger", "rdc"], ["Cuisine", "cuisine", "Cuisine", "rdc"], ["Sortie dehors", "sortie(?: dehors)?", "Sortie dehors", "rdc"], ["Salle de jeux", "salle de jeux?", "Salle de jeux", "rdc"], ["Toilettes", "toilettes?|wc", "Toilettes", "rdc"],
                ["Ta chambre", "chambre (?:parentale|des parents)|(?:ma|notre) chambre", "A", "1er"], ["Bureau", "bureau", "Bureau", "1er"], ["Salle de bain", "salle de bains?|sdb", "Salle de bain", "1er"]],
     "robots": [["rdc", "robot du bas", "(?:du |d en )?(?:bas|rez de chaussee|rdc)", "vacuum.bas", "", "sensor.bas", "input_select.bas"], ["1er", "robot de l'étage", "(?:de l |du |d en |a l )?(?:etage|haut)", "vacuum.haut", "", "sensor.haut", ""], ["m1", "robot du garage", "(?:du )?garage", "vacuum.g", "", "", ""]]}
A_BASE = {"started": False, "washing": False, "returning": False}


class FileMaison:
    """0.77.0 : la file des robots tenue par la maison (script.robots_file), en faux : elle lit les lignes que le cerveau donne."""

    def __init__(self):
        self.L, self.n = [], 0

    def lire(self, *a):
        import json
        return {"todo.robots_file": {"items": [{"uid": x["i"], "summary": "x", "status": "needs_action", "description": json.dumps(x)} for x in self.L]}}

    def faire(self, ordre, libre=()):
        """→ les départs immédiats"""
        import apres
        import re
        D = []
        for l in [x["l"] for x in ([ordre] + list(ordre.get("suite") or []) if ordre else [])]:
            assert re.match(r"^(volet|chauffage|robot|tele|recharge|cameras|sapin|reveil|auto|invite|lumiere|musique):[a-z0-9_]*:[a-z0-9_]*$", l), l
            k, o = l.split(":")[1:]
            if o.startswith("retirer_"):
                self.L = [x for x in self.L if x["i"] != o[8:]]
            elif m := re.match(r"file_(aspiration|normal|approfondi)__([a-z_]+)$", o):
                S = m[2].split("__")
                P = [q[2] for q in ROBOTS["pieces"] if q[3] == k and (S == ["tout"] or apres.slug(q[2]) in S)]
                assert len(P) == len(S) or S == ["tout"], (S, P)
                if k in libre and not any(x["r"] == k for x in self.L):
                    D.append((m[1], P))
                    libre = [x for x in libre if x != k]
                else:
                    self.mettre(k, P, m[1], tout=S == ["tout"])
        return D

    def mettre(self, k, P, m="normal", q="Skynet", a="", tout=False):
        self.n += 1
        self.L.append({"i": str(1000 + self.n), "n": self.n, "r": k, "p": P, "t": tout, "m": m, "v": "standard", "q": q, "a": a})

    def dit(self):
        return [("aspire" if x["m"] == "aspiration" else "intense" if x["m"] == "approfondi" else "nettoie", sorted(x["p"])) for x in sorted(self.L, key=lambda x: (x["a"] != "", x["n"]))]
