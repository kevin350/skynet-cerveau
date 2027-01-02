"""Ce qui revient : comprendre une fréquence en entier ou la demander, et ne confirmer que ce qui est écrit au calendrier. Monde inventé, sans la maison ni Claude."""
import datetime as dt
import os
import tempfile

from essais_monde import PARIS, RATES, ok

os.environ.setdefault("SKYNET_DATA", tempfile.mkdtemp())
import main  # noqa: E402
import revient  # noqa: E402
import routines  # noqa: E402

N = dt.datetime(2026, 12, 30, 12, 25, tzinfo=PARIS)
Q = dt.datetime(2027, 1, 9, 13, 0, tzinfo=PARIS)

print("Une fréquence se comprend en entier, ou pas du tout")
DEUX = "FREQ=WEEKLY;INTERVAL=2"
for t, r in (("tout les 14j le samedi", DEUX), ("tous les 14 jours", DEUX), ("tous les quatorze jours", DEUX), ("tout les 15 jours", DEUX), ("toutes les 2 sem le samedi", DEUX), ("1 samedi sur 2", DEUX), ("tous les deux samedis", DEUX), ("toutes les quinzaines", DEUX),
             ("un samedi sur trois", "FREQ=WEEKLY;INTERVAL=3"), ("tous les 28 jours", "FREQ=WEEKLY;INTERVAL=4"), ("tous les 10 jours", "FREQ=DAILY;INTERVAL=10"), ("un jour sur deux", "FREQ=DAILY;INTERVAL=2"), ("tout les ans", "FREQ=YEARLY"), ("une fois par an", "FREQ=YEARLY"),
             ("tout les 3 mois", "FREQ=MONTHLY;INTERVAL=3"), ("une fois par semaine", "FREQ=WEEKLY;BYDAY=SA"), ("tous les lundis et jeudis à 9h", "FREQ=WEEKLY;BYDAY=MO,TH"), ("tous les jours", "FREQ=DAILY"), ("chaque matin", "FREQ=DAILY"), ("tous les jours ouvrés", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR"),
             ("tous les 14 trucs le samedi", None), ("tous les 10 jours le samedi", None), ("tous les samedis pairs", None), ("tous les mois le samedi", None), ("tous les jours d'école", None)):
    x = routines.regle(t, Q)
    ok(t, (x and x[0]) == r, x)
lu = lambda **k: dict({"ok": True, "titre": "arroser la plante", "quand": "2027-01-09T13:00", "heure_devinee": False, "manque": "", "repetition": "", "autres": [], "jusqu": "", "lieu": ""}, **k)
x = main.comprendre_rappel(lu(repetition="tout les 14j le samedi"), N, PARIS)
ok("sa phrase : une fois sur deux", x["regle"] == DEUX and x["dit"] == "un samedi sur deux à 13:00" and not x["manque"], x)
x = main.comprendre_rappel(lu(repetition="tous les samedis pairs"), N, PARIS)
ok("pas claire : rien n'est créé, la fréquence est demandée", x["manque"].startswith("la fréquence") and not x["regle"], x)

print("Ce qui est écrit")


def serie(t, regle, q, uid, jours=400):
    fin = N + dt.timedelta(days=jours)
    return [{"summary": t, "start": {"dateTime": d.isoformat()}, "end": {"dateTime": d.isoformat()}, "rrule": regle, "uid": uid} for d in routines.passages(regle, q, fin) if d >= N]


H = lambda j, h, m=1, a=2027: dt.datetime(a, m, j, h, tzinfo=PARIS)
E = serie("Arroser la plante", "FREQ=WEEKLY;BYDAY=SA", Q, "a") + serie("Tourner le matelas", "FREQ=WEEKLY;INTERVAL=4", H(23, 8), "b") + serie("Vitamines", "FREQ=DAILY", H(30, 8, 12, 2026) + dt.timedelta(days=1), "c") + serie("Vitamines", "FREQ=DAILY", H(30, 18, 12, 2026), "d") \
    + serie("Filtre de la cave", "FREQ=YEARLY", H(1, 12), "e", 370) + serie("Ongles", DEUX, H(3, 18), "f")
C = revient.lire(E, PARIS)
for t, f in (("arroser la plante", "chaque samedi à 13:00"), ("tourner le matelas", "un samedi toutes les 4 semaines à 08:00"), ("vitamines", "tous les jours à 18:00 et tous les jours à 08:00"), ("filtre de la cave", "le 1er janvier, tous les ans à 12:00"), ("ongles", "un dimanche sur deux à 18:00")):
    ok(t, revient.frequence(C[t]) == f, revient.frequence(C[t]))
for r, q, f in (("FREQ=YEARLY;BYMONTH=7;BYDAY=3SA", H(17, 13, 7), "le 3e samedi de juillet, tous les ans"), ("FREQ=MONTHLY", H(5, 8), "le 5 de chaque mois"), ("FREQ=MONTHLY;BYDAY=-1FR", H(29, 8), "le dernier vendredi du mois"), ("FREQ=DAILY;INTERVAL=10", H(5, 8), "tous les 10 jours"),
                ("FREQ=DAILY;INTERVAL=14", Q, "un samedi sur deux"), ("FREQ=MONTHLY;BYMONTHDAY=28,29;BYSETPOS=-1", H(28, 8), ""), ("FREQ=WEEKLY;BYDAY=MO,TU,TH,FR", H(4, 6), "lundi, mardi, jeudi et vendredi"), ("n'importe quoi", Q, "")):
    ok("en clair : " + r, revient.dire(r, q) == f, revient.dire(r, q))

print("Confirmer")
FIL = [{"id": "q1", "genre": "rappel", "essentiel": "Arroser la plante", "le": "2026-12-30T12:24:40+01:00", "question": "x"}]


def dit(t, fil=FIL, C=C, ouvert=""):
    d = revient.question(t)
    x = d and revient.viser(d, C, fil, N, ouvert)
    r = x and revient.repondre(d, x, N)
    return r["texte"] if r else None


r = dit("Ta routine est bien tout les 14j ?")
ok("sa question du 30/12 : non, et ce qui est écrit", r and r.startswith("Non, c'est enregistré chaque samedi à 13:00. Prochaines fois : samedi 9, samedi 16, samedi 23 janvier"), r)
C2 = dict(C, **revient.lire(serie("Arroser la plante", DEUX, Q, "a"), PARIS))
r = dit("Ta routine est bien tout les 14j ?", C=C2)
ok("corrigée : oui, avec les dates", r == "Oui, un samedi sur deux à 13:00. Prochaines fois : samedi 9, samedi 23 janvier, samedi 6 février.", r)
for t, d, ou in (("c'est bien un samedi sur deux la routine", "Oui", C2), ("arroser la plante c'est bien toutes les 2 semaines", "Oui", C2), ("la routine de la plante revient bien tous les samedis ?", "Oui", C), ("les ongles c'est bien toutes les semaines ?", "Non", C), ("le matelas c'est bien tous les 28 jours ?", "Oui", C),
                 ("la routine c'est bien tous les samedis à 14h ?", "Non", C), ("la routine c'est bien tous les samedis à 13h ?", "Oui", C), ("le filtre de la cave c'est bien une fois par an ?", "Oui", C), ("la routine ongles est tous les 15 jours ?", "Oui", C), ("tu es sûr que les ongles sont notés comme je l'ai demandé, chaque dimanche sans exception ?", "Non", C), ("vérifie que la plante c'est un samedi sur deux", "Oui", C2), ("tu me confirmes que les vitamines c'est tous les jours", "Oui", C)):
    r = dit(t, C=ou)
    ok(t, r and r.startswith(d), r)
ok("tous les combien", dit("les ongles ça revient tous les combien") == "Ongles : un dimanche sur deux à 18:00. Prochaines fois : dimanche 3, dimanche 17, dimanche 31 janvier.", dit("les ongles ça revient tous les combien"))
ok("la page ouverte", (dit("c'est tous les combien ?", [], ouvert="Ongles") or "").startswith("Ongles : un dimanche"), dit("c'est tous les combien ?", [], ouvert="Ongles"))
for t in ("mets la routine tous les 14 jours", "rappelle-moi tous les lundis à 8h de sortir le bac", "non change c'est tous les 14 jours", "éteins la télé tous les soirs à 22h", "tu as bien dormi", "on mange quoi samedi", "le chauffage a consommé combien", "la plante c'est tous les samedis ou un samedi sur deux ?",
          "c'est bien samedi le rendez-vous ?", "il faut bien arroser tous les 14 jours"):
    ok("pas une vérification : " + t, revient.question(t) is None, revient.question(t))
ok("personne n'en parlait : Claude reprend", dit("ta routine est bien tous les 14 jours ?", []) is None)
ok("nom inconnu : pas deviné", dit("la routine piscine est bien tous les 14 jours ?") is None)
ok("fréquence pas comprise : pas de oui", dit("la routine est bien tous les samedis pairs ?") is None, dit("la routine est bien tous les samedis pairs ?"))
t = revient.en_clair(C["arroser la plante"], N)
ok("Claude lit la vraie fréquence", t.startswith("revient chaque samedi à 13:00 (écrit au calendrier ; prochaines fois : samedi 09/01/2027 13:00"), t)

F = revient.lire(E, PARIS, [{"summary": "Filtre de la cave", "status": "completed", "description": "[routine] 2027-01-01T12:00"}])
ok("cochée en avance : la fois d'après", dit("le filtre de la cave ça revient tous les combien", C=F) == "Filtre de la cave : le 1er janvier, tous les ans à 12:00. Prochaine fois : samedi 1er janvier 2028.", dit("le filtre de la cave ça revient tous les combien", C=F))

print("Déjà là")
ok("la même : vue", revient.memes(C["filtre de la cave"], "FREQ=YEARLY", H(1, 12)) and "existe déjà : le 1er janvier, tous les ans à 12:00" in revient.existe(C["filtre de la cave"], N)["texte"], revient.existe(C["filtre de la cave"], N))
ok("une autre heure ou un autre rythme : pas la même", not revient.memes(C["filtre de la cave"], "FREQ=YEARLY", H(1, 13)) and not revient.memes(C["arroser la plante"], DEUX, Q))
print(len(RATES), "raté(s)", RATES or "")
