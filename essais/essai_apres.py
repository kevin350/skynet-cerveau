"""La suite du robot (apres.py) et les rappels à plusieurs moments (main.comprendre_rappel), sur un monde inventé, sans la maison ni Claude."""
import datetime as dt
import os
import re
import tempfile
from types import SimpleNamespace as NS

from essais_monde import A_BASE, PARIS, RATES, FileMaison, ROBOTS as T, ok

os.environ.setdefault("DATA", tempfile.mkdtemp())
import apres  # noqa: E402
import main  # noqa: E402

J = lambda h, m=0, s=0, j=29: dt.datetime(2026, 12, j, h, m, s, tzinfo=PARIS)


class Maison:
    absent = essai = False
    tz, opts = PARIS, {}

    def __init__(self):
        self.F, self.ordre = FileMaison(), None
        self.E, self._differes, self.fil = {"vacuum.haut": ("docked", J(4), A_BASE), "input_select.bas": ("Aspi + serpillière", J(4), {})}, [], []
        self.robot(J(17), "cleaning", started=True)
        self.savoir = NS(table=lambda: T)
        self.ha = NS(lire=self.F.lire, etat=lambda e: (lambda x: x and {"state": x[0], "last_changed": x[1].isoformat(), "attributes": x[2]})(self.E.get(e)))

    def robot(self, q, etat, fin=None, **a):
        self.E["vacuum.bas"] = (etat, q, dict(A_BASE, **a))
        self.E["sensor.bas"] = (f"50|{fin.timestamp():.0f}|appris" if fin else "repos", q, {})

    est_absent = lambda s: s.absent
    differes = lambda s: s._differes

    def oublier_differe(self, D):
        self._differes = [d for d in self._differes if d["id"] not in D]


def outils(c):
    return NS(lire_json=lambda f, d: c.fil if f == "fil.json" else d, ecrire_json=lambda *a: None, log=lambda *a: None)


def dit(c, t, n, garde=False, **k):
    """Il parle ; la maison fait les lignes données. Libre : un robot à sa base part tout de suite."""
    c.ordre, c.__dict__["_file_vue"] = None, {}
    r = apres.demande(c, outils(c), "q" + str(c.F.n), t, n, **k)
    c.donne = c.ordre
    c.partis = c.F.faire(c.ordre, [q for q, e in (("rdc", "vacuum.bas"), ("1er", "vacuum.haut")) if c.E[e][0] == "docked"])
    if not garde:
        c.__dict__["_file_vue"] = {}
    return r


print("La phrase")


def lu(p):
    """« nettoie entree » → (verbe, pièces de la maison)"""
    v = "intense" if "intense" in p else p.split()[0]
    return v, sorted(q[2] for q in T["pieces"] if q[3] == "rdc" and " en bas" in p or re.search(r"\b(?:" + q[1] + r")\b", p))


c = Maison()
c.robot(J(17), "cleaning", fin=J(17, 26), started=True)
for t, p in (("et après, l'entrée", "nettoie entree"), ("aspire l'entrée quand le robot aura fini", "aspire entree"), ("quand il aura fini nettoie la cuisine", "nettoie cuisine"), ("dès qu'il a terminé, passe l'aspirateur dans le salon", "aspire salon"),
             ("ensuite la salle à manger et les toilettes", "nettoie salle a manger et toilettes"), ("après la cuisine, fais l'entrée", "nettoie entree"), ("mets un nettoyage intense de la cuisine à la suite", "nettoyage intense de cuisine"), ("après le robot aspire tout le bas", "aspire en bas"),
             ("Et après de nouveau nettoyage entrée stp", "nettoie entree"), ("Tu peux prévoir un passage nettoyage robot rdc pièce sortie et salle de jeux quand le robot aura terminé sa tâche actuelle ?", "nettoie sortie et salle de jeux")):
    c.F.L = []
    r = dit(c, t, J(17, 1))
    ok(t, isinstance(r, dict) and c.F.dit() == [lu(p)], (r, c.F.dit(), lu(p)))
c.F.L = []
for t in ("préviens-moi quand le robot aura fini", "après, il faut appeler Paul", "et après ?", "après manger on fait quoi", "ensuite on part au bureau", "aspire l'entrée", "rappelle-moi après le robot de ranger l'entrée", "le robot a fini l'entrée ?", "il faut acheter du lait après la cuisine"):
    ok("pas une suite : " + t, dit(c, t, J(17, 1)) is None and not c.F.L, c.F.dit())
r = dit(c, "et après, l'entrée", J(17, 1))
ok("ce qu'il lit", r["essentiel"] == "Juste après : l'entrée" and r["sous"] == "Aspi et serpillière, dès que le robot du bas a fini, vers 17:26", r)
ok("donné à la maison tout de suite, sans toucher à ce qu'il lit", c.donne["l"] == "robot:rdc:file_normal__entree" and c.donne["attente"] == 0 and c.donne["muet"], c.donne)
r = dit(c, "et ensuite le salon", J(17, 2))
ok("deux suites, dans l'ordre", r["essentiel"] == "Ensuite : le salon" and c.F.dit() == [("nettoie", ["Entrée"]), ("nettoie", ["Salon"])], (r, c.F.dit()))
r = dit(c, "et ensuite le salon", J(17, 2))
ok("redite : pas deux fois", len(c.F.L) == 2 and not c.donne, c.donne)
c.F.L = []
c.F.mettre("rdc", ["Salle à manger"], "normal", "passage de 20 h", "repas20")
r = dit(c, "et après, l'entrée en aspiration", J(17, 2))
ok("un passage automatique attend : la sienne passe devant", r["essentiel"] == "Juste après : l'entrée" and [x[1] for x in c.F.dit()] == [["Entrée"], ["Salle à manger"]], (r, c.F.dit()))
c.fil = [{"question": "aspire la cuisine", "le": J(16, 59).isoformat()}]
c.F.L = []
dit(c, "et après l'entrée", J(17, 1))
ok("le verbe d'avant est gardé", c.F.dit() == [("aspire", ["Entrée"])], c.F.dit())
c.fil, c.F.L = [], []
ok("l'étage est libre : tout de suite", dit(c, "quand le robot aura fini, nettoie le bureau", J(17, 1)) == "nettoie bureau")
c.absent = True
r = dit(c, "et après l'entrée", J(17, 1))
ok("absent : il confirme", r["maison"]["genre"] == "absent" and not c.F.L and not c.donne, r)
ok("puis c'est gardé", dit(c, "quand il aura fini nettoie entree", J(17, 1), oui=True)["essentiel"] == "Juste après : l'entrée" and len(c.F.L) == 1)
c.absent, c.F.L = False, []
c.essai = True
ok("à blanc, rien n'est gardé", dit(c, "et après l'entrée", J(17, 1))["essentiel"].startswith("Essai : ") and not c.donne)
c.essai = False
pris = {"r": "Le robot du bas est déjà en route", "s": "Je ne le relance pas.", "l": "robot:rdc:"}
c.ordre, c.__dict__["_file_vue"] = None, {}
r = apres.deja_en_route(c, outils(c), "q9", "aspire l'entrée", pris, J(17, 1))
ok("une pièce demandée pendant qu'il tourne", r["essentiel"] == "Juste après : l'entrée" and c.ordre["l"] == "robot:rdc:file_aspiration__entree", (r, c.ordre))
c.ordre = None
r = apres.deja_en_route(c, outils(c), "q9", "nettoie la véranda", pris, J(17, 1))
ok("une pièce que la table ne connaît pas : la maison lit la phrase", c.ordre["l"] == "robot:rdc:" and c.ordre["phrase"] == "nettoie la véranda" and c.ordre["attente"] == 0, c.ordre)
ok("un robot déjà à sa base n'est pas une suite", apres.deja_en_route(c, outils(c), "q8", "arrête le robot du bas", {"r": "Le robot du bas est déjà à la base", "l": "robot:rdc:"}, J(17, 1)) is None)
c.F.L = []
dit(c, "et après l'entrée", J(17, 1))
dit(c, "et ensuite le salon", J(17, 1))
V = apres.vises("annule l ordre d apres l entree", apres.file(c))
c.ordre = None
apres.retirer(c, V, "x")
c.F.faire(c.ordre)
ok("« annule l'ordre d'après : l'entrée »", c.F.dit() == [("nettoie", ["Salon"])] and [d["noms"] for d in apres.file(c)] == [["Salon"]], (c.ordre, c.F.dit()))
ok("arrêter le robot : ce qui tombe est compté", apres.oublier(c, "robot:rdc:base") == 1 and apres.oublier(c, "robot:1er:base") == 0)
c.E["input_text.robot_rdc_file"] = ("0|0|1767000000|40|1|", J(17), {})
r = dit(c, "et ensuite les toilettes", J(17, 3))
ok("arrêté en route : c'est dit, la file attend sa réponse", "attend ta réponse" in r["sous"], r)
c.E.pop("input_text.robot_rdc_file")
c = Maison()
c.robot(J(17), "cleaning", fin=J(17, 26), started=True)
dit(c, "et après l'entrée", J(17, 1))
c.F.L = []
c.__dict__["_file_vue"] = {}
r = dit(c, "et après l'entrée", J(17, 1), garde=True)
c.F.L = []  # la maison n'a pas encore écrit la ligne
ok("juste donnée, pas encore relue : elle compte déjà", [d["noms"] for d in apres.file(c)] == [["Entrée"]], apres.file(c))

print("Plusieurs étapes dans une phrase, chacune avec son mode")
T["pieces"].append(["Couloir", "couloir", "Couloir", "rdc"])
CINQ = "aspire salon et cuisine et sortie et salle de jeux et couloir"
for t, P in (("OK ensuite le robot du bas il devra faire en nettoyage normal l'entrée et après en aspirateur uniquement : salon, cuisine, sortie, salle de jeux et couloir. Questions ?", ["nettoie entree", CINQ]),
             ("nettoie l'entrée quand le robot aura fini et aspire le salon, la cuisine, la sortie, la salle de jeux et le couloir quand le robot aura fini", ["nettoie entree", CINQ]),
             ("ensuite nettoyage intense de la cuisine puis aspire l'entrée et ensuite le salon", ["nettoyage intense de cuisine", "aspire entree", "aspire salon"]),
             ("quand il aura fini nettoie l'entrée puis aspire le bureau", ["nettoie entree", "aspire bureau"]),
             ("et après l'entrée et ensuite le salon", ["nettoie entree", "nettoie salon"]),
             ("tu peux aspirer la cuisine quand il aura fini et ensuite laver l'entrée ?", ["aspire cuisine", "nettoie entree"])):
    c = Maison()
    c.robot(J(17), "cleaning", fin=J(17, 26), started=True)
    r = dit(c, t, J(17, 1))
    E, A, X = [lu(p) for p in P], c.F.dit(), [("aspire" if m == "aspiration" else "nettoie", sorted(p)) for m, p in c.partis]
    ok(t[:70], isinstance(r, dict) and [x for x in E if x not in X] == A and all(x in E for x in X), (r, A, X))
c = Maison()
c.robot(J(17), "cleaning", fin=J(17, 26), started=True)
PHRASE = "OK ensuite le robot du bas il devra faire en nettoyage normal l'entrée et après en aspirateur uniquement : salon, cuisine, sortie, salle de jeux et couloir. Questions ?"
r = dit(c, PHRASE, J(17, 1))
ok("ce qu'il lit : tout, les deux modes, l'heure", r["essentiel"] == "Juste après : l'entrée, puis le salon, la cuisine, la sortie dehors, la salle de jeux et le couloir" and r["sous"] == "Aspi et serpillière, puis aspiration seule, dès que le robot du bas a fini, vers 17:26", r)
ok("un « Annuler » par étape, qui ne vise qu'elle", [[d["mode"] for d in apres.vises(x["phrase"], apres.file(c))] for x in r["maison"]["choix"]] == [["normal"], ["aspiration"]], r["maison"]["choix"])
dit(c, PHRASE, J(17, 2))
ok("redite : rien en double", len(c.F.L) == 2, c.F.dit())
c = Maison()
c.robot(J(17), "docked")
r = dit(c, "nettoie l'entrée quand le robot aura fini et aspire le salon quand le robot aura fini", J(17, 5))
ok("robot libre : la première part, la deuxième attend son retour", r["essentiel"].startswith("Dans l'ordre") and c.partis == [("normal", ["Entrée"])] and c.F.dit() == [("aspire", ["Salon"])], (r, c.partis, c.F.dit()))
c = Maison()
c.absent = True
r = dit(c, PHRASE, J(17, 1))
ok("absent : une seule confirmation, rien de gardé", r["maison"]["genre"] == "absent" and not c.F.L, r)
dit(c, r["maison"]["phrase"], J(17, 1), oui=True)
ok("puis les deux étapes sont gardées", [x[0] for x in c.F.dit()] == ["nettoie", "aspire"], c.F.dit())
c = Maison()
c.essai = True
ok("à blanc, rien n'est gardé", dit(c, PHRASE, J(17, 1))["essentiel"].startswith("Essai : ") and not c.donne)
c = Maison()
for z in range(9):
    c.F.mettre("rdc", ["Cuisine"])
ok("pas la place pour les deux : aucune des deux", "Rien n'est ajouté" in dit(c, PHRASE, J(17, 1))["sous"] and len(c.F.L) == 9 and not c.donne)
c = Maison()
r = dit(c, "ensuite nettoie l'entrée puis aspire le salon puis nettoie la cuisine puis aspire l'entrée puis nettoie le salon puis aspire la cuisine", J(17, 1))
ok("plus de cinq étapes d'un coup : dit, rien de gardé", "Trop d'étapes" in r["essentiel"] and not c.donne, r)
c = Maison()
c.robot(J(17), "cleaning", started=True)
r = apres.deja_en_route(c, outils(c), "q1", "nettoie toute la maison", {"r": "Le robot du bas est déjà en route", "l": "robot:maison:"}, J(17, 1))
ok("toute la maison : une ligne par robot", [c.ordre["l"]] + [x["l"] for x in c.ordre["suite"]] == ["robot:rdc:file_normal__tout", "robot:1er:file_normal__tout"], c.ordre)
for t in ("le robot a nettoyé l'entrée et après aspiré le salon", "il nettoie l'entrée et après il aspire le salon ?", "le robot fait l'entrée et ensuite le salon", "combien de temps pour l'entrée et après le salon ?", "nettoie l'entrée et ensuite ferme les volets", "nettoie l'entrée puis aspire tout sauf le salon", "ensuite l'entrée mais pas le salon et après la cuisine", "rappelle-moi de nettoyer l'entrée et après le salon", "aspire le salon et après on mange", "et après l'entrée, préviens-moi puis le salon"):
    c = Maison()
    ok("rien de gardé : " + t, not isinstance(dit(c, t, J(17, 1)), dict) and not c.F.L, c.F.dit())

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
