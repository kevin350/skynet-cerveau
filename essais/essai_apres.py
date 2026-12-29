"""La suite du robot (apres.py) et les rappels à plusieurs moments (main.comprendre_rappel), sur un monde inventé, sans la maison ni Claude."""
import datetime as dt
import os
import tempfile
from types import SimpleNamespace as NS

from essais_monde import A_BASE, PARIS, RATES, ROBOTS as T, ok

os.environ.setdefault("DATA", tempfile.mkdtemp())
import apres  # noqa: E402
import main  # noqa: E402

J = lambda h, m=0, s=0, j=29: dt.datetime(2026, 12, j, h, m, s, tzinfo=PARIS)


class Maison:
    absent = essai = False
    tz, opts = PARIS, {}

    def __init__(self):
        self.E, self._differes, self.fil = {"vacuum.haut": ("docked", J(4), A_BASE), "input_select.bas": ("Aspi + serpillière", J(4), {})}, [], []
        self.robot(J(17), "cleaning", started=True)
        self.savoir = NS(table=lambda: T)
        self.ha = NS(etat=lambda e: (lambda x: x and {"state": x[0], "last_changed": x[1].isoformat(), "attributes": x[2]})(self.E.get(e)))

    def robot(self, q, etat, fin=None, **a):
        self.E["vacuum.bas"] = (etat, q, dict(A_BASE, **a))
        self.E["sensor.bas"] = (f"50|{fin.timestamp():.0f}|appris" if fin else "repos", q, {})

    est_absent = lambda s: s.absent
    differes = lambda s: s._differes

    def oublier_differe(self, D):
        self._differes = [d for d in self._differes if d["id"] not in D]


def outils(c):
    return NS(lire_json=lambda f, d: c.fil if f == "fil.json" else d, ecrire_json=lambda *a: None, log=lambda *a: None)


def dit(c, t, n, **k):
    return apres.demande(c, outils(c), "q" + str(len(c._differes)), t, n, **k)


print("La phrase")
c = Maison()
c.robot(J(17), "cleaning", fin=J(17, 26), started=True)
for t, p in (("et après, l'entrée", "nettoie entree"), ("aspire l'entrée quand le robot aura fini", "aspire entree"), ("quand il aura fini nettoie la cuisine", "nettoie cuisine"), ("dès qu'il a terminé, passe l'aspirateur dans le salon", "aspire salon"),
             ("ensuite la salle à manger et les toilettes", "nettoie salle a manger et toilettes"), ("après la cuisine, fais l'entrée", "nettoie entree"), ("mets un nettoyage intense de la cuisine à la suite", "nettoyage intense de cuisine"), ("après le robot aspire tout le bas", "aspire en bas"),
             ("Et après de nouveau nettoyage entrée stp", "nettoie entree"), ("Tu peux prévoir un passage nettoyage robot rdc pièce sortie et salle de jeux quand le robot aura terminé sa tâche actuelle ?", "nettoie sortie et salle de jeux")):
    c._differes = []
    r = dit(c, t, J(17, 1))
    ok(t, isinstance(r, dict) and c._differes[0]["phrase"] == p, (r, c._differes))
c._differes = []
for t in ("préviens-moi quand le robot aura fini", "après, il faut appeler Paul", "et après ?", "après manger on fait quoi", "ensuite on part au bureau", "aspire l'entrée", "rappelle-moi après le robot de ranger l'entrée", "le robot a fini l'entrée ?", "il faut acheter du lait après la cuisine"):
    ok("pas une suite : " + t, dit(c, t, J(17, 1)) is None and not c._differes, c._differes)
r = dit(c, "et après, l'entrée", J(17, 1))
ok("ce qu'il lit", r["essentiel"] == "Juste après : l'entrée" and r["sous"] == "Aspi et serpillière, dès que le robot du bas a fini, vers 17:26", r)
r = dit(c, "et ensuite le salon", J(17, 2))
ok("deux suites, dans l'ordre", r["essentiel"] == "Ensuite : le salon" and [d["n"] for d in c._differes] == [1, 2], r)
c.fil = [{"question": "aspire la cuisine", "le": J(16, 59).isoformat()}]
c._differes = []
dit(c, "et après l'entrée", J(17, 1))
ok("le verbe d'avant est gardé", c._differes[0]["phrase"] == "aspire entree", c._differes)
c.fil, c._differes = [], []
ok("l'étage est libre : tout de suite", dit(c, "quand le robot aura fini, nettoie le bureau", J(17, 1)) == "nettoie bureau")
c.absent = True
r = dit(c, "et après l'entrée", J(17, 1))
ok("absent : il confirme", r["maison"]["genre"] == "absent" and not c._differes, r)
ok("puis c'est gardé", dit(c, "quand il aura fini nettoie entree", J(17, 1), oui=True)["essentiel"] == "Juste après : l'entrée" and len(c._differes) == 1)
c.absent, c._differes = False, []
c.essai = True
ok("à blanc, rien n'est gardé", dit(c, "et après l'entrée", J(17, 1))["essentiel"].startswith("Essai : ") and not c._differes)
c.essai = False
pris = {"r": "Le robot du bas est déjà en route", "s": "Je ne le relance pas.", "l": "robot:rdc:"}
r = apres.deja_en_route(c, outils(c), "q9", "aspire l'entrée", pris, J(17, 1))
ok("une pièce demandée pendant qu'il tourne", r["essentiel"] == "Juste après : l'entrée" and c._differes[0]["phrase"] == "aspire l'entrée", r)
ok("un robot déjà à sa base n'est pas une suite", apres.deja_en_route(c, outils(c), "q8", "arrête le robot du bas", {"r": "Le robot du bas est déjà à la base", "l": "robot:rdc:"}, J(17, 1)) is None)
ok("« annule l'ordre d'après »", [d["id"] for d in apres.vises("annule l ordre d apres l entree", c._differes)] == ["q9"])
ok("arrêter le robot annule la suite", apres.oublier(c, "robot:rdc:base") == 1 and not c._differes)

print("Le départ, sur le vrai déroulé d'un passage : retour, 20 s à la base, lavage, puis fini")
FILM = [(J(17, 0), "cleaning", dict(started=True)), (J(17, 5, 20), "returning", dict(started=True, returning=True)), (J(17, 5, 22), "cleaning", dict(started=True, washing=True)), (J(17, 7, 53), "docked", dict(started=True)), (J(17, 7, 54), "cleaning", dict(started=True)),
        (J(17, 11, 51), "paused", dict(started=True, paused=True)), (J(17, 13, 49), "cleaning", dict(started=True)), (J(17, 24, 33), "returning", dict(started=True, returning=True)), (J(17, 25, 56), "docked", {}), (J(17, 26, 14), "docked", dict(washing=True)),
        (J(17, 26, 15), "cleaning", dict(washing=True)), (J(17, 29, 15), "docked", {})]


def derouler(c, film, a, z):
    S, n = [], a
    while n <= z:
        q, e, at = [f for f in film if f[0] <= n][-1]
        if c.E["vacuum.bas"][:2] != (e, q):
            c.robot(q, e, **at) if e == "docked" and not at else c.robot(q, e, fin=J(17, 29), **at)
        S += [(n, x) for x in apres.guetter(c, outils(c), n)]
        n += dt.timedelta(seconds=10)
    return S


c = Maison()
dit(c, "et après l'entrée", J(17, 1))
dit(c, "et ensuite le salon", J(17, 1))
S = derouler(c, FILM, J(17, 1), J(17, 32))
ok("une seule part, une fois le lavage fini", len(S) == 1 and S[0][1] == ("nettoie entree",) and J(17, 30) <= S[0][0] <= J(17, 30, 40), S)
F2 = FILM + [(J(17, 30, 40), "cleaning", dict(started=True)), (J(17, 38), "docked", {}), (J(17, 38, 20), "cleaning", dict(washing=True)), (J(17, 41, 20), "docked", {})]
S = derouler(c, F2, J(17, 32, 10), J(17, 45))
ok("puis la deuxième", len(S) == 1 and S[0][1] == ("nettoie salon",) and S[0][0] >= J(17, 42), S)
c = Maison()
dit(c, "et après l'entrée", J(17, 1))
c.robot(J(17, 1), "cleaning", fin=J(17, 50), started=True)
apres.guetter(c, outils(c), J(17, 2))
S = derouler(c, [(J(17, 3), "docked", {})], J(17, 3), J(17, 6))
ok("arrêté bien avant la fin : il demande", len(S) == 1 and S[0][1][0] is None and "?" in S[0][1][1] and not c._differes, S)
c = Maison()
dit(c, "et après l'entrée", J(17, 1))
c.E["script.robots_tout_arreter"] = ("off", J(17, 4), {"last_triggered": J(17, 4).isoformat()})
S = derouler(c, [(J(17, 5), "docked", {})], J(17, 5), J(17, 8))
ok("tout arrêté d'un bouton : rien ne repart", len(S) == 1 and S[0][1][0] is None and not c._differes, S)
c = Maison()
dit(c, "et après l'entrée", J(17, 1))
S = derouler(c, [(J(17, 5), "error", dict(started=True))], J(17, 5), J(17, 40))
ok("bloqué : dit une seule fois, la suite attend", len(S) == 1 and "attend toujours" in S[0][1][1] and len(c._differes) == 1, S)
S = derouler(c, [(J(17, 41), "cleaning", dict(started=True)), (J(17, 50), "docked", {})], J(17, 41), J(17, 53))
ok("débloqué : elle part à la fin", [x[0] for _, x in S] == ["nettoie entree"], S)
c = Maison()
dit(c, "et après l'entrée", J(17, 1))
c.robot(J(17, 1), "unavailable")
ok("le robot ne répond plus : elle attend", apres.guetter(c, outils(c), J(17, 30)) == [])
S = apres.guetter(c, outils(c), J(21, 30))
ok("trop tard : c'est dit", len(S) == 1 and S[0][0] is None and not c._differes, S)

print("Les rappels à plusieurs moments")
N = J(18, 7)
B = {"ok": True, "titre": "arroser les plantes", "quand": "", "heure_devinee": False, "manque": "", "repetition": "", "autres": [], "jusqu": "", "lieu": "", "du_sujet": False}
lire = lambda **k: main.comprendre_rappel(dict(B, **k), N, PARIS)
x = lire(quand="2026-12-30T08:00", autres=["2026-12-30T18:00"], jusqu="2027-01-02T23:59")
ok("matin et soir jusqu'à samedi", x["regle"] == "FREQ=DAILY;COUNT=4" and x["autres"] == [{"quand": "2026-12-30T18:00", "regle": "FREQ=DAILY;COUNT=4"}] and x["dit"] == "tous les jours à 08:00 et 18:00 jusqu'au samedi 2 janvier" and x["titre"] == "Arroser les plantes", x)
x = lire(quand="2026-12-29T08:00", autres=["2026-12-29T20:00"], jusqu="2027-01-02T00:00")
ok("une heure déjà passée commence demain, l'autre ce soir", x["quand"] == J(20) and x["regle"].endswith("COUNT=5") and x["autres"][0] == {"quand": "2026-12-30T08:00", "regle": "FREQ=DAILY;COUNT=4"}, x)
x = lire(quand="2027-01-04T08:00", repetition="tous les lundis")
ok("une routine simple n'a pas changé", x["regle"] == "FREQ=WEEKLY;BYDAY=MO" and not x["autres"] and x["dit"] == "chaque lundi à 08:00", x)
x = lire(quand="2026-12-31T09:00", autres=["2027-01-04T09:00"])
ok("deux jours séparés : deux rappels", len(x["moments"]) == 2 and not x["regle"], x)
x = lire(quand="2026-12-29T19:00", autres=[], jusqu="2026-12-29T23:59")
ok("« jusqu'à ce soir » : un seul rappel", x["quand"] == J(19) and not x["regle"] and not x["manque"], x)
x = lire(quand="2026-12-29T17:00")
ok("une heure passée aujourd'hui : dans un quart d'heure", x["quand"] == J(18, 30) and x["devinee"], x)
x = lire(quand="2026-12-30T08:00", repetition="n'importe quand")
ok("répétition pas claire : une seule fois, et c'est dit", not x["regle"] and x["repetition"], x)
ok("rien à rappeler", lire(ok=False)["manque"] == "le jour ou l'heure" and lire(quand="bientôt")["manque"])
for t, v in (("Rappel pour 17h : mail du boulot à envoyer", True), ("Nouveau rappel matin 8h et soir 18h jusqu'à samedi soir : arroser", True), ("rappelle-moi demain de répondre au mail de Paul", False), ("rappelle-moi ce mail demain", False), ("mets un rappel avec le code reçu par mail", False), ("rappelle-moi ce que j'ai demain", False)):
    ok(t, main.est_rappel_ecrit(t) is v)
print(len(RATES), "raté(s)", RATES or "")
