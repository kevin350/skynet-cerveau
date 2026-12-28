"""Le pont en vrai, sans la maison ni Claude : une demande dans l'échange, dans un sujet, retouchée, corrigée en parlant, acceptée, ratée, reprise, annulée."""
import datetime as dt
import json
import tempfile
import threading
import time
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, i, ok

import pont as module
import reflexion
import savoir

T0 = time.time()
maintenant = lambda tz: M.N + dt.timedelta(seconds=time.time() - T0)
ha = M.maison(**{"todo.skynet_demandes": []})
F = {}
dits, fil, repondre = [], [], []


class Cerveau:
    opts, tz, dep = {"prenom": "Lui"}, PARIS, NS(eur=lambda x: x)
    recettes = NS(d={}, commande=lambda *a: dits.append(a))
    savoir = NS(table=lambda: {"pour_claude": "rien"})
    liens = NS(d={"ech": []})

    def __init__(self):
        self.ha = ha

    def en_cours(self, **k):
        pass

    def produits(self, n):
        return {}

    def marquer_fil_lot(self, i, dit):
        fil.append((i, dit))


def converser(o, opts, dep, auj, tache, modele, effort, consigne, donnees, demande, schema, defs, executer, *a, **k):
    x = repondre.pop(0)
    time.sleep(x.pop("_dort", 0))
    x = x["f"](executer, donnees) if "f" in x else x
    return {**{"reponse": "", "lignes": [], "a_copier": [], "gestes": [], "clair": False, "question": "", "choix": [], "ordre": "", "corrige": False}, **x}, 0.01, 1


reflexion.converser = converser
D = tempfile.mkdtemp()
c = Cerveau()
P = module.Pont(c, NS(lire_json=lambda f, d: json.loads(F.get(f, json.dumps(d))), ecrire_json=lambda f, v: F.__setitem__(f, json.dumps(v)), log=lambda *a: dits.append(a), maintenant=maintenant, PlafondAtteint=RuntimeError, outils=NS(lire_json=lambda f, d: d, log=print), dossier=D))
P.demarrer = None
P.s = module.Socle(ha, D, None, "Lui", c.opts, lambda: maintenant(PARIS))
P.s.lots.internes["recettes"] = P._recette
P.regler(True)
P.tour()
ok("en service quand la liste des appuis existe", P.actif())
lots = lambda: ha.capteurs["sensor.skynet_cerveau_lots"]["lots"]
porte = lambda: ha.capteurs["sensor.skynet_cerveau_lot"]
A = lambda t, **k: dict({"verbe": "ajouter", "sorte": "article", "titre": t}, **k)
_q = [0]


def dire(m, attendre=True):
    _q[0] += 1
    ha.ajouter("todo.skynet_demandes", f"q{_q[0]}", json.dumps({"ok": True, "texte": "§lot " + json.dumps(m), "le": maintenant(PARIS).isoformat()}))
    P.tour()


def appui(i, auto=False):
    r = ha.porte(i, lots()[i]["empreinte"] if i in lots() else porte()["empreinte"], auto)
    P.tour()
    P.vider()
    return r


ev = next(e for e in P.s.base.choses("evenement"))
print("Dans un sujet")
repondre.append({"f": lambda ex, d: {"reponse": "Voilà pour onze. Retire ce que tu veux.", "gestes": [A("Tortillas", nombre=2, prix=6), A("Thon", nombre=3, prix=6), A("Carottes", quantite=1, unite="kg", prix=2)] if "trouver" and ex("trouver", {"mots": "lait"})[0] and "les voisins" in d else []}})
e, s = P.parler("q1", "ev", "m1", "des wraps pour dimanche", [], maintenant(PARIS))
x = e["lot"]
ok("la réponse arrive avec le lot déjà publié, devant la porte", lots()[x]["etat"] == "pret" and len(lots()[x]["lignes"]) == 3 and porte()["lot"] == x and e["r"].startswith("Voilà pour onze.\nRetire"), e)
dire({"id": x, "r": [{"n": 2, "garde": False}, {"n": 1, "nombre": 4}]})
v = lots()[x]
ok("retouché du doigt : quantité, estimation au prorata, ligne retirée", v["lignes"][1]["ok"] == 0 and v["lignes"][0]["qn"] == 4 and v["lignes"][0]["p"] == 12 and porte()["empreinte"] == v["empreinte"], v["lignes"])
ok("l'écran sait que c'est pris en compte", ha.capteurs["sensor.skynet_cerveau_lots"]["dites"][-1] == [f"q{_q[0]}", 1])
e2, _ = P.parler("q2", "ev", "m1", "remets le thon et ajoute des citrons", [dict(e, q="des wraps", id="q1")], maintenant(PARIS))
ok("corrigé en parlant, sans Claude", e2["lot"] == x and e2["eur"] == 0 and not repondre and [g["t"] for g in lots()[x]["lignes"] if g["ok"]] == ["Tortillas", "Thon", "Carottes", "Citrons"], (e2, lots()[x]["lignes"]))
repondre.append({"corrige": True, "reponse": "Plus léger.", "gestes": [A("Tortillas", nombre=4), A("Salade", nombre=1)]})
e3, _ = P.parler("q3", "ev", "m1", "fais plus léger", [dict(e2, q="x", id="q2")], maintenant(PARIS))
ok("corrigé par Claude : la nouvelle remplace l'ancienne", e3["lot"] != x and x not in lots() and lots()[e3["lot"]]["etat"] == "pret")
x = e3["lot"]
r = appui(x)
ok("un Oui, écrit, relu, dit", r == "ok" and lots()[x]["dit"] == "Fait, vérifié." and fil[-1] == (x, "Fait, vérifié.") and any(k["summary"] == "Salade" for k in ha.L["todo.maison"]), (r, lots().get(x)))
dire({"id": x, "f": "annuler"})
a = porte()["lot"]
r = appui(a)
ok("annulé, relu, dit au même échange", r == "ok" and lots()[x]["etat"] == "annule" and fil[-1] == (x, "Annulé, vérifié.") and not any(k["summary"] == "Salade" for k in ha.L["todo.maison"]), (r, fil))
print("Un raté, puis réessayer")
repondre.append({"reponse": "Ok.", "gestes": [A("Pain"), A("Beurre")]})
e, _ = P.parler("q4", "ev", "m1", "pain beurre", [], maintenant(PARIS))
x, ha.n = e["lot"], 0
ha.panne = {"rate": range(1, 99)}
appui(x)
for _ in range(4):
    if porte()["sorte"] == "reprise" and P.s.lots.lire(x)["etat"] == "en_cours":
        ha.porte(x, porte()["empreinte"], True)
        P.tour()
ok("raté deux fois : dit tel quel", lots()[x]["etat"] == "partiel" and "Il manque" in lots()[x]["dit"], lots()[x])
ha.panne = {}
dire({"id": x, "f": "reessayer"})
ok("réessayer repart par la porte, sans nouvel appui à donner", porte()["sorte"] == "reprise" and porte()["lot"] == x, porte())
ha.porte(x, porte()["empreinte"], True)
P.tour()
ok("et finit", lots()[x]["etat"] == "verifie" and sum(k["summary"] == "Pain" for k in ha.L["todo.maison"]) == 1, lots()[x])
print("Dans l'échange")
repondre.append({"reponse": "Je le décale à lundi.", "clair": True, "f": lambda ex, d: {"reponse": "Je décale.", "clair": True, "gestes": [{"verbe": "changer", "ref": json.loads(ex("trouver", {"mots": "Paul", "sorte": "rappel"})[0])[0]["ref"], "quand": "2027-01-04T09:00"}]}})
r, usd, t = P.repondre("q5", "décale Paul à lundi", maintenant(PARIS), {}, {"fil": []}, "m", "e")
ok("une demande claire part sans écran", porte()["sorte"] == "direct" and porte()["lot"] == r["_lot"] and "Ouvre Skynet" not in r["texte_court"], r)
appui(r["_lot"], True)
ok("et elle est vérifiée", lots()[r["_lot"]]["etat"] == "verifie" and any((k.get("due") or "").startswith("2027-01-04") for k in ha.L["todo.skynet_rappels"]))
repondre.append({"reponse": "Tu as deux choses. La première est demain.", "lignes": [{"date": "2027-01-02", "heure": "09:00", "quoi": "Appeler", "ref": "c1"}], "ordre": "ferme les volets", "clair": True})
r, usd, t = P.repondre("q6", "x", maintenant(PARIS), {}, {"fil": []}, "m", "e")
ok("une réponse simple : phrase, suite, lignes, ordre, pas de lot", r["essentiel"] == "Tu as deux choses." and r["texte"].startswith("La première") and r["lignes"][0]["quoi"] == "Appeler" and r["ordre"] == {"phrase": "ferme les volets", "clair": True} and r["_lot"] is None, r)
n0 = len(ha.ecrits)
repondre.append({"reponse": "Je le note.", "clair": True, "gestes": [A("Essai")]})
r, _, _ = P.repondre("qx1", "x", maintenant(PARIS), {}, {"fil": []}, "m", "e", blanc=True)
ok("un contrôle ne laisse rien partir", r["_lot"] is None and any("Essai : ajouter article Essai" == l["quoi"] for l in r["lignes"]) and len(ha.ecrits) == n0 and not P.s.lots.ouverts(("pret",)))
repondre.append({"reponse": "C'est gardé.", "clair": True, "gestes": [{"verbe": "ajouter", "sorte": "idee", "titre": "Un casque", "qui": "Ana", "detail": "pour ses rollers"}]})
r, _, _ = P.repondre("q7", "idée cadeau", maintenant(PARIS), {}, {"fil": []}, "m", "e")
P.tour()
g = ha.capteurs["sensor.skynet_cerveau_lots"]["garde"]
ok("ce qui n'a pas de place est gardé, montré, et s'oublie", len(g) == 1 and g[0]["t"] == "Un casque", (g, lots().get(r["_lot"]), porte()))
dire({"f": "oublier", "c": g[0]["id"]}) if g else None
ok("oublié", not ha.capteurs["sensor.skynet_cerveau_lots"]["garde"])
print("Pendant que Claude réfléchit")
repondre.append({"reponse": "a", "gestes": [A("Miel")]})
r, _, _ = P.repondre("q8", "miel", maintenant(PARIS), {}, {"fil": []}, "m", "e")
x = r["_lot"]
repondre.append({"_dort": 1.5, "reponse": "b", "gestes": [A("Sel")]})
f = threading.Thread(target=lambda: P.repondre("q9", "sel", maintenant(PARIS), {}, {"fil": []}, "m", "e"))
f.start()
time.sleep(.4)
t = time.time()
appui(x)
ok("l'appui sur une autre proposition n'attend pas", lots()[x]["etat"] == "verifie" and time.time() - t < 1, time.time() - t)
f.join()
P.tour()
ok("et la suivante arrive devant la porte", lots()[porte()["lot"]]["lignes"][0]["t"] == "Sel" if porte()["lot"] in lots() else False, porte())
print("Une conversation sur la même proposition")
repondre.append({"reponse": "Voici.", "gestes": [A("Poivre"), A("Cumin")]})
r, _, _ = P.repondre("q20", "Un mélange pour le chili", maintenant(PARIS), {}, {"fil": []}, "m", "e")
p1 = r["_lot"]
repondre.append({"reponse": "Il ne manque que ton Oui.", "corrige": True})
r, _, _ = P.repondre("q21", "et du coup ?", maintenant(PARIS), {}, {"fil": []}, "m", "e", corrige=p1)
ok("il en parle sans rien changer : la même reste devant lui", r["_lot"] == p1 and lots()[p1]["etat"] == "pret" and len(lots()[p1]["lignes"]) == 2, r)
repondre.append({"reponse": "Refait.", "corrige": True, "gestes": [A("Poivre"), A("Cumin"), A("Paprika")]})
r, _, _ = P.repondre("q22", "plus relevé non ?", maintenant(PARIS), {}, {"fil": []}, "m", "e", corrige=p1)
p2 = r["_lot"]
ok("refaite, elle garde son nom", p2 != p1 and p1 not in lots() and lots()[p2]["q"] == "Un mélange pour le chili", lots().get(p2))
repondre.append({"reponse": "Oui.", "corrige": True})
r, _, _ = P.repondre("q23", "c'est bon ça ?", maintenant(PARIS), {}, {"fil": []}, "m", "e", corrige=p2, blanc=True)
ok("un contrôle à blanc ne touche pas la proposition", lots()[p2]["etat"] == "pret", r)
P.message("q24", {"id": p2, "f": "non"})
print("Interrupteur, et coupure")
P.regler(False)
ok("coupé : le chemin d'avant", not P.actif())
P.regler(True)
P2 = module.Pont(c, P.o)
P2.s = module.Socle(ha, D, None, "Lui", c.opts, lambda: maintenant(PARIS))
P2.tour()
ok("après un redémarrage, tout est encore là", P2.actif() and any(v["etat"] == "pret" and v["lignes"][0]["t"] == "Sel" for v in lots().values()), lots())
repondre.append({"reponse": "c", "clair": True, "gestes": [A("Riz")]})
P2.v.acquire()
P2.v.release()
r, _, _ = P2.repondre("q10", "riz", maintenant(PARIS), {}, {"fil": []}, "m", "e")
T0 -= 400
P2.republier()
P2.tour()
ok("une demande claire restée en route ne part plus toute seule", porte()["lot"] == r["_lot"] and porte()["sorte"] == "oui", porte())
ha.L.pop("todo.skynet_lots")
P2.tour()
ok("sans la liste des appuis : le chemin d'avant", not P2.actif())
L = [module.couper(x) for x in ("Bonjour. Ça va ?", "Une\nDeux\nTrois", "Sans point", "Il est 9 h 30 à St. Jean, voilà. Fin.")]
ok("première phrase puis le reste", L[:3] == [("Bonjour.", "Ça va ?"), ("Une", "Deux\nTrois"), ("Sans point", "")], L)
print(f"\n{len(M.RATES)} raté(s)", M.RATES or "")
raise SystemExit(bool(M.RATES))
