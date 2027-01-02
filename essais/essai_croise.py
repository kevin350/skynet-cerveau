"""0.79.0 : l'agenda et les rappels qui se croisent (croise.py), dans un monde inventé."""
import datetime as dt
import json
import os
import re
import sys
import tempfile

os.environ["SKYNET_DATA"] = D = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skynet_cerveau", "cerveau"))
from essais_monde import PARIS, RATES, i, ok  # noqa: E402
import agenda  # noqa: E402
import croise  # noqa: E402

q = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=PARIS)
L = lambda n, la, lo, m=15, g=0, **k: "[lieu] " + json.dumps(dict({"n": n, "la": la, "lo": lo, "m": m, "g": g}, **k), ensure_ascii=False)
R = lambda t, due, d="", uid=None: i(t, d, due + ":00+01:00", uid=uid)
rdv = lambda p, deb, fin=None, ll="45.10,5.10", **k: i("Rdv", dict({"k": "rdv", "p": p, "deb": deb + ":00+01:00", "ll": ll, "v": "Ville", "m": 20, "g": 10, "n": p}, **({"fin": fin + ":00+01:00"} if fin else {}), **k))
ev = lambda t, j, h, **k: i("Ev", dict({"k": "ev", "id": f"m{t}{j}{h}", "t": t, "j": j, "h": h}, **k))
TYPE = i("Semaine type", {"k": "type", "K": "ooooooo", "A": "ooooooo", "F": "ooooooo"})
MAISON = (45.0, 5.0)


def T(n, rap=(), sui=(), age=(), rout=()):
    return croise.tout(list(rap), list(sui), agenda.Agenda([TYPE, *age]), q(n), PARIS, MAISON, rout)


# --- pendant qu'il est pris
rec = ev("r", "2027-03-06", "18:00", fi="00:00", q="les voisins", a=4)
r = T("2027-03-05T19:00", [R("Arroser", "2027-03-06T18:30", uid="u1"), R("Lire", "2027-03-06T17:30"), R("Plier", "2027-03-06T17:50")], age=[rec])["lignes"]
ok("un rappel pendant la réception est dit la veille", [x["t"] for x in r] == ["Plier", "Arroser"], r)
ok("la phrase dit pourquoi", r[1]["s"] == "Tu reçois les voisins, de 18:00 à minuit", r)
ok("à midi, encore le cas : encore dit", len(T("2027-03-06T12:10", [R("Arroser", "2027-03-06T18:30")], age=[rec])["lignes"]) == 1)
ok("pendant la réception, plus rien", not T("2027-03-06T18:10", [R("Arroser", "2027-03-06T18:30")], age=[rec])["lignes"])
ok("deux jours avant, pas encore", not T("2027-03-04T19:00", [R("Arroser", "2027-03-06T18:30")], age=[rec])["lignes"])
ok("un rappel sans heure ne tombe jamais", not T("2027-03-05T19:00", [i("Sans date"), i("Jour entier", "", "2027-03-06")], age=[rec])["lignes"])
ok("un anniversaire n'est pas dit", not T("2027-03-05T19:00", [R("Anniversaire", "2027-03-06T19:00", "[anniv]")], age=[rec])["lignes"])
g = [R(t, "2027-03-06T19:00", "[routine] 2027-03-06T19:00", uid=t) for t in ("Comptes :", "Eau")] + [R("Appeler", "2027-03-06T19:00", uid="a")]
r = T("2027-03-05T19:00", g, age=[rec])["lignes"]
ok("les routines de la même heure tiennent en une ligne", [x["t"] for x in r] == ["Appeler", "Tes 2 routines du soir"] and r[1]["s"] == "Comptes, Eau" and r[1]["u"] == ["Comptes :", "Eau"], r)
r = T("2027-03-05T19:00", [], age=[rec], rout=[("Comptes", q("2027-03-06T19:00")), ("Eau", q("2027-03-06T19:00")), ("Loin", q("2027-03-07T19:00"))])["lignes"]
ok("une routine de demain pas encore créée est dite, sans geste", [x["t"] for x in r] == ["Tes 2 routines du soir"] and r[0]["u"] == [], r)
r = T("2027-03-05T19:00", g[:2], age=[rec], rout=[("Comptes", q("2027-03-06T19:00"))])["lignes"]
ok("jamais deux fois la même routine", len(r) == 1 and r[0]["t"] == "Tes 2 routines du soir", r)
r = T("2027-03-05T19:00", [R("Comptes", "2027-03-06T14:00", "[routine] 2027-03-06T19:00")], age=[rec], rout=[("Comptes", q("2027-03-06T19:00"))])["lignes"]
ok("une routine déplacée cette fois ne revient pas à son ancienne heure", not r, r)
r = T("2027-03-05T19:00", [R("Valider", "2027-03-06T12:00")], [rdv("Coiffeur Bidule", "2027-03-06T12:30", "2027-03-06T13:30")])["lignes"]
ok("pile au départ : dit, avec départ et retour", len(r) == 1 and r[0]["s"] == "Tu pars vers 12:00 chez Coiffeur Bidule, retour vers 13:50", r)
ok("le rendez-vous de l'autre adulte ne le prend pas", not T("2027-03-05T19:00", [R("Valider", "2027-03-06T12:40")], [rdv("Dr X", "2027-03-06T12:30", am=1)])["lignes"])
ok("quelqu'un qui garde les enfants la journée ne l'occupe pas", not T("2027-03-05T19:00", [R("Valider", "2027-03-06T10:40")], age=[ev("r", "2027-03-06", "08:00", fi="17:00", q="Mamie", a=1)])["lignes"])
ok("réception refusée pour le mode invité : pas pris", not T("2027-03-05T19:00", [R("Valider", "2027-03-06T18:40")], age=[dict(rec, description=rec["description"].replace('"a": 4', '"a": 4, "inv": 0'))])["lignes"])
r = T("2027-03-05T19:00", [R("Valider", "2027-03-06T17:00")], age=[ev("r", "2027-03-06", "15:00", q="Goûter de Zoé", a=4)])["lignes"]
ok("sans heure de fin, elle n'est pas inventée", r and r[0]["s"] == "Goûter de Zoé à partir de 15:00", r)
ok("un rappel avec un lieu n'est pas « à faire à la maison »", not T("2027-03-05T19:00", [R("Passer au dépôt", "2027-03-06T19:00", L("Dépôt", 45.1, 5.1))], age=[rec])["lignes"])

# --- deux endroits
A = rdv("Coiffeur", "2027-03-06T12:30", "2027-03-06T13:30")
P = lambda *a, **k: T("2027-03-01T09:00", *a, **k)["deux"]
r = P([], [A, rdv("Dentiste", "2027-03-06T13:00", ll="45.30,5.40")])
ok("deux rendez-vous qui se chevauchent", len(r) == 1 and r[0]["q"] == "2027-03-06T13:00+01:00" and not r[0]["suite"], r)
al = croise.alerte(r[0])
ok("la phrase de l'alerte", al["s"] == "Samedi 6 à 13:00 : Coiffeur, et Dentiste à 13:00.", al)
ok("pas le temps d'aller de l'un à l'autre", [x["suite"] for x in P([], [A, rdv("Dentiste", "2027-03-06T13:35", ll="45.40,5.50")])] == [1])
ok("le temps d'y aller : rien", not P([], [A, rdv("Dentiste", "2027-03-06T15:00", ll="45.40,5.50")]))
ok("même cabinet, l'un après l'autre : rien", not P([], [A, rdv("Dentiste", "2027-03-06T13:30")]))
ok("deux courses dans le même coin : rien", not P([R("Passer au dépôt", "2027-03-06T10:00", L("Dépôt", 45.10, 5.10)), R("Pain", "2027-03-06T10:00", L("Boulanger", 45.11, 5.10))]))
ok("deux courses loin l'une de l'autre", len(P([R("Passer au dépôt", "2027-03-06T10:00", L("Dépôt", 45.10, 5.10)), R("Pain", "2027-03-06T10:00", L("Boulanger", 45.40, 5.10))])) == 1)
ok("l'autre adulte y va : rien", not P([], [A, rdv("Dentiste", "2027-03-06T13:00", am=1, ll="45.30,5.40")]))
ok("sortir pendant qu'on reçoit", len(P([], [rdv("Dentiste", "2027-03-06T19:00", ll="45.30,5.40")], [rec])) == 1)
ok("un rendez-vous et son rappel ne se cognent pas", not P([R("Rdv Coiffeur", "2027-03-06T12:30", "[rdv] posé\n" + L("Ville", 45.1, 5.1), uid="ra1")], [dict(A, description=A["description"].replace('"k": "rdv"', '"k": "rdv", "ra": "ra1"'))]))
s = ev("s", "2027-03-06", "14:00", fi="16:00", q="Piscine", l="rue X")
dep = R("Piscine", "2027-03-06T14:00", "Noté\n" + L("Piscine", 45.2, 5.2, ag=json.loads(s["description"])["id"]))
ok("une sortie et son rappel de départ ne se cognent pas", not P([dep], [], [s]))
ok("un retrait et son rappel ne se cognent pas", not P([R("Retrait", "2027-03-06T10:00", "[drive] x\n" + L("Drive", 45.3, 5.3), uid="rd")], [i("Drive", {"k": "drive", "deb": "2027-03-06T10:00:00+01:00", "fin": "10:30", "ll": "45.0,5.0", "ra": "rd", "d": "Ville", "m": 19})]))
ok("annulé : rien", not P([], [A, rdv("Dentiste", "2027-03-06T13:00", an=1)]))

# --- une seule alerte par conflit
n = q("2027-03-01T09:00")
X = P([], [A, rdv("Dentiste", "2027-03-06T13:00", ll="45.30,5.40")])
a1, m1 = croise.neuves(X, {}, n)
a2, m2 = croise.neuves(X, m1, n)
a3, m3 = croise.neuves(P([], [A, rdv("Dentiste", "2027-03-06T13:10", ll="45.30,5.40")]), m2, n)
ok("dit une fois, puis plus ; déplacé et toujours en conflit : redit", len(a1) == 1 and not a2 and len(a3) == 1 and list(m3) != list(m1))
ok("réglé : oublié", croise.neuves([], m1, n) == ([], {}))
ok("des listes abîmées ne cassent rien", T("2027-03-05T19:00", [i("X", "[lieu] {pas du json", "2027-03-06T10:00:00+01:00"), i("Y", "", "n'importe quoi")], [i("Z", '{"k":"rdv","deb":"?"}'), i("W", "[1]")]) == {"lignes": [], "deux": []})

# --- branché dans le vrai cerveau
import main  # noqa: E402

json.dump({"cle_api": "x", "prenom": "Lui"}, open(os.path.join(D, "options.json"), "w"))
main.maintenant = lambda tz=None: N[0]
N, PUB = [q("2027-03-05T19:00")], []
LI = {"todo.skynet_rappels": [R("Arroser", "2027-03-06T18:30", uid="u1")], "todo.skynet_suivis": [A], "todo.ag": [TYPE, rec]}


class Ha:
    def lire(self, d, s, c):
        return {c["entity_id"]: {"items": LI.get(c["entity_id"], [])}} if d == "todo" else {}

    def etat(self, e):
        return {"attributes": {"latitude": 45.0, "longitude": 5.0}} if e == "zone.home" else None

    def publier(self, *a):
        PUB.append(a)

    def calendrier(self, *a):
        return [{"start": {"dateTime": "2027-03-06T19:00:00+01:00"}, "summary": "Comptes", "rrule": "FREQ=DAILY", "uid": "c"}]


c = main.Cerveau.__new__(main.Cerveau)
c.ha, c.opts, c.tz, c.etat = Ha(), {}, PARIS, {}
c.savoir = type("S", (), {"table": lambda self: {"agenda": {"liste": "todo.ag"}}})()
c.publier_croise()
ok("publié : la ligne et la routine de demain", PUB and PUB[-1][0] == main.CROISE and PUB[-1][1] == "0" and [x["t"] for x in PUB[-1][2]["lignes"]] == ["Arroser", "Comptes"], PUB)
c.publier_croise()
ok("rien n'a changé : rien n'est republié", len(PUB) == 1)
LI["todo.skynet_suivis"] = [A, rdv("Dentiste", "2027-03-06T13:00", ll="45.30,5.40")]
c.etat["echanges"] = [{"id": "qmybyr7g2vjb", "le": "2027-03-05T18:59:00+01:00"}]
c.publier_croise()
ok("un conflit neuf, écrit à l'instant dans SkyOS : l'écran le dit", PUB[-1][1] == "1" and PUB[-1][2]["alertes"][0]["dit"] == 1, PUB[-1])
LI["todo.skynet_suivis"][1] = rdv("Dentiste", "2027-03-06T13:05", ll="45.30,5.40")
N[0] += dt.timedelta(hours=1)
c.publier_croise()
ok("arrivé autrement : une notification", len(PUB[-1][2]["alertes"]) == 1 and PUB[-1][2]["alertes"][0]["dit"] == 0, PUB[-1])
c.publier_croise(True)
ok("republié après un redémarrage de la maison, sans nouvelle alerte", len(PUB[-1][2]["alertes"]) == 1 and PUB[-1][2]["alertes"][0]["le"].startswith("2027-03-05T20"))
ok("la mémoire est écrite", json.load(open(os.path.join(D, "etat.json")))["croise"]["dits"])

print(f"{len(RATES)} raté(s)")
sys.exit(1 if RATES else 0)
