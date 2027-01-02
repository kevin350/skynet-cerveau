"""0.69.0 : les vacances posées et les filles chez quelqu'un (agenda.py), sur un foyer inventé, puis dans le vrai cerveau. Pour la maison, un jour de vacances reste un jour de repos."""
import datetime as dt
import json

import essai_question as Q
from essais_monde import PARIS, RATES, ok
import agenda

NOMS = {"moi": "Lui", "autre": "Ana", "enfants": "filles", "foyer": 4, "liste": "todo.skynet_agenda"}
VAC = [{"start": "2026-12-19", "end": "2027-01-04"}, {"start": "2027-02-13", "end": "2027-03-01"}, {"start": "2027-04-10", "end": "2027-04-26"}, {"start": "2027-05-06", "end": "2027-05-10"}]
TYPE = {"uid": "ty", "summary": "Semaine type", "status": "needs_action", "description": json.dumps({"k": "type", "K": "tbbbtoo", "A": "wwowwwo", "F": "eeoeeoo"})}
N = dt.datetime(2026, 12, 30, 9, 30, tzinfo=PARIS)
it = [TYPE]
AG = lambda: agenda.Agenda(it, VAC, [], NOMS)
cle = lambda i: (lambda o: {"type": "type", "exc": "x" + o.get("j", ""), "ev": "e" + o.get("id", ""), "sej": "s" + o.get("id", "")}[o["k"]])(json.loads(i["description"]))


def ecrit(L):
    for l in L or []:
        it[:] = [i for i in it if cle(i) != l["c"]]
        if l["o"]:
            it.append({"uid": l["c"], "summary": agenda.titre(AG(), l["o"]), "status": "needs_action", "description": json.dumps(l["o"], ensure_ascii=False)})


def dis(t, ecrire=True):
    a = AG()
    d = agenda.comprendre(t, N, a)
    if not d:
        return "", []
    r, L, _ = agenda.repondre(d, a, N)
    if ecrire:
        ecrit(L)
    return r["essentiel"], L or []


print("Une phrase, plusieurs périodes")
e, L = dis("Ana est en vacances du 22 au 27 février et du 19 au 26 avril")
ok("les deux périodes", e == "Noté : Ana en vacances du 22 au 27 février et du 19 au 26 avril" and len(L) == 14, (e, len(L)))
a = AG()
ok("elle est en vacances, la maison la voit au repos", a.conge("2027-02-23", "A") and a.val("2027-02-23", "A") == "o" and "Ana en vacances" in a.resume("2027-02-23"), a.resume("2027-02-23"))
ok("ses jours libres ne coupent pas la période", a.periodes("A") == [(dt.date(2027, 2, 22), dt.date(2027, 2, 27)), (dt.date(2027, 4, 19), dt.date(2027, 4, 26))], a.periodes("A"))
m = a.pour_la_maison(dt.datetime(2027, 2, 15, 9, tzinfo=PARIS), PARIS)["jours"]
ok("ce que lit la maison ne connaît que ses lettres", set(m.split("|")[2]) <= set("wo") and m.split("|")[2][7:14] == "ooooooo", m)
ok("la redire ne réécrit rien", dis("Ana est en vacances du 22 au 27 février") == ("C'est déjà noté : Ana en vacances du 22 au 27 février", []))
e, L = dis("vacances ana semaine 8 et s16", False)
ok("par numéro de semaine", e.startswith("C'est déjà noté : Ana en vacances du 22 au 27 février et du 19 au 24 avril"), e)
e, L = dis("Vacances février 22 au 27 s8 et la S16 du 19 au 26 ok pour moi", False)
ok("sans dire qui : il demande", e == "Les vacances de qui ?" and not L, e)
r = agenda.repondre(agenda.comprendre("Vacances février 22 au 27 s8 et la S16 du 19 au 26", N, AG()), AG(), N)[0]
ok("chaque bouton se comprend", all(agenda.comprendre(c["phrase"], N, AG())["type"] == "conges_oui" for c in r["maison"]["choix"]), r["maison"])
e, L = dis("je suis en vacances du 15 au 19 février")
ok("lui aussi", e == "Noté : toi en vacances du 15 au 19 février" and len(L) == 5, (e, L))
ok("les deux ensemble, sans se gêner", dis("Ana et moi on est en vacances le 18 février")[0].startswith("Noté : toi et Ana") and AG().conge("2027-02-18", "K") and AG().conge("2027-02-18", "A"))
dis("je suis au bureau le 18 février")
ok("revenu au bureau : elle garde ses vacances", AG().val("2027-02-18", "K") == "b" and not AG().conge("2027-02-18", "K") and AG().conge("2027-02-18", "A"), AG().exc.get("2027-02-18"))
ok("« c'est quand ? »", dis("c'est quand les vacances d'Ana ?")[0] == "Ana : le 18 février, du 22 au 27 février et du 19 au 26 avril", dis("c'est quand les vacances d'Ana ?"))
e, L = dis("je ne suis plus en vacances du 15 au 19 février")
ok("enlevées : le planning habituel revient", e.startswith("C'est enlevé") and AG().val("2027-02-16", "K") == "b" and AG().conge("2027-02-18", "A"), (e, AG().exc))
ok("un jour férié reste férié", all(l["c"] != "x2027-05-08" for l in dis("je suis en congés du 3 au 9 mai", False)[1]))
ok("une date impossible : rien", dis("je suis en vacances du 30 au 31 février") == ("", []))
ok("« repos » n'est pas « vacances »", dis("je suis off vendredi 8 janvier")[0].endswith("toi en repos") and not AG().conge("2027-01-08", "K"))

print("Les filles chez quelqu'un")
e, L = dis("les filles sont chez Mamy Rose du 12 au 16 avril")
ok("une seule ligne pour tout le séjour", e == "Noté : les filles chez Mamy Rose du 12 au 16 avril" and len(L) == 1 and L[0]["o"]["k"] == "sej", (e, L))
ok("ni absence, ni sortie", not AG().absent("2027-04-13") and not AG().evs("2027-04-12") and AG().resume("2027-04-13").endswith("filles chez Mamy Rose"), AG().resume("2027-04-13"))
e, L = dis("les filles sont chez Mamy Rose du 12 au 17 avril")
ok("dates corrigées : la même ligne", len(L) == 1 and len(AG().sej) == 1 and AG().sej[0]["f"] == "2027-04-17", AG().sej)
ok("la première semaine des vacances", "du 12 au 17 avril" in dis("Mamy Rose garde les filles la première semaine des vacances d'avril", False)[0], dis("Mamy Rose garde les filles la première semaine des vacances d'avril", False))
ok("elles n'y vont plus", dis("les filles ne vont plus chez Mamy Rose")[0] == "C'est enlevé" and not AG().sej)
for t in ("les filles vont chez le dentiste mardi", "les filles vont chez Mamie samedi à 14h", "c'est quand les vacances ?", "ma mère vient lundi garder les filles", "rappelle-moi de poser mes vacances mercredi 13 janvier à 12h", "mets la musique des vacances", "bonnes vacances"):
    d = agenda.comprendre(t, N, AG())
    ok("pas pour lui : " + t, not d or d["type"] not in ("conges", "conges_oui", "conges_non", "conges_qui", "sejour", "sejour_fini"), d)

print("Dans le vrai cerveau")
Q.T["agenda"] = NOMS
Q.ha.L["todo.skynet_agenda"].insert(0, TYPE)
Q.c._agenda_vac = (Q.time.time(), VAC)
for t, dit in (("Ana est en vacances du 22 au 27 février et du 19 au 26 avril", "Noté : Ana en vacances"), ("les filles sont chez Mamy Rose du 12 au 16 avril", "Noté : les filles chez Mamy Rose"), ("Vacances février 22 au 27 s8 et la S16 du 19 au 26 ok pour moi", "Les vacances de qui"), ("je suis en congés du 15 au 19 février", "Noté : toi en vacances")):
    r = Q.dis(t)
    ok("sans Claude : " + t, str(r.get("essentiel")).startswith(dit) and not Q.claude, (r.get("essentiel"), Q.claude, Q.JOURNAL[-3:]))
lot = Q.ha.capteurs.get("sensor.skynet_cerveau_agenda_lot") or {}
ok("la maison reçoit de quoi écrire", len(lot.get("ops") or []) == 5 and all(json.loads(o["d"])["cg"] == "K" for o in lot["ops"]), lot)
r = Q.dis("annule")
ok("« annule » défait tout", str(r.get("essentiel")).startswith("C'est annulé") and all(not o["s"] for o in Q.ha.capteurs["sensor.skynet_cerveau_agenda_lot"]["ops"]), r.get("essentiel"))
print(len(RATES), "raté(s)")
