"""La tête branchée dans le pont, sans la maison ni Claude : dans l'échange et dans un sujet, demander, toucher une réponse, faire, prévenir, confirmer, contrôler à blanc, couper."""
import datetime as dt
import json
import tempfile
import time
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, ok

import pont as module
import reflexion

T0 = time.time()
maintenant = lambda tz: M.N + dt.timedelta(seconds=time.time() - T0)
ha = M.maison(**{"todo.skynet_demandes": []})
F, dits, fil, rendre, recu = {}, [], [], [], []


class Cerveau:
    opts, tz, dep, ha = {"prenom": "Lui"}, PARIS, NS(eur=lambda x: x), ha
    recettes, liens = NS(d={}, commande=lambda *a: None), NS(d={"ech": []})
    savoir = NS(table=lambda: {"pour_claude": "rien"}, lire=lambda n: NS(contexte=lambda: {"Voiture": "pas branchée, 84 %"}))
    en_cours = lambda self, **k: None
    produits = lambda self, n: {}
    lire_agenda = lambda self, n, frais=True: None
    a_blanc = lambda self, p, n: {"genre": "ordre", "dit": p} if "volets" in p else None
    marquer_fil_lot = lambda self, i, dit: fil.append((i, dit))


def converser(o, opts, dep, auj, tache, modele, effort, consigne, donnees, demande, schema, *a, **k):
    recu.append((donnees, demande))
    x = rendre.pop(0)
    return (x(donnees) if callable(x) else x), 0.01, 1


reflexion.converser = converser
c = Cerveau()
P = module.Pont(c, NS(lire_json=lambda f, d: json.loads(F.get(f, json.dumps(d))), ecrire_json=lambda f, v: F.__setitem__(f, json.dumps(v)), log=lambda *a: dits.append(a), maintenant=maintenant, PlafondAtteint=RuntimeError, outils=NS(lire_json=lambda f, d: d, log=print), dossier=tempfile.mkdtemp()))
P.s = module.Socle(ha, P.o.dossier, None, "Lui", c.opts, lambda: maintenant(PARIS))
P.penser_avec()
P.regler(True)
P.tour()
ok("coupée tant qu'on ne l'allume pas", not P.tete_actif())
P.regler_tete(True)
ok("allumée", P.tete_actif())
ref = lambda D, t: next(l.split()[0] for l in D.split("\n") if t in l and l.startswith("c"))
dire = lambda t: P.repondre("q", t, maintenant(PARIS), {}, {"fil": [], "maison_en_clair": {"Voiture": "pas branchée"}}, "m", "e")[0]
porte = lambda: ha.capteurs["sensor.skynet_cerveau_lot"]
ag = lambda q: next((json.loads(i["description"]) for i in ha.L["todo.skynet_agenda"] if json.loads(i["description"]).get("q") == q), None)


def ecrire():
    r = ha.porte(porte()["lot"], porte()["empreinte"], True)
    P.tour()
    P.vider()
    return r


print("Dans l'échange")
R = {"verbe": "ajouter", "sorte": "evenement", "titre": "Les cousins", "quand": "2027-01-23T19:00", "fin": "2027-01-23T23:00", "genre": "reception", "adultes": 2, "il_l_a_dit": True}
rendre.append({"sujet": "n:1", "decide": True, "gestes": [dict(R)]})
r = dire("les cousins viennent samedi 23 au soir")
ok("l'heure se demande, rien n'est prêt à écrire", r["essentiel"] == "À quelle heure ?" and r["choix"][0] == "19:00" and not r["_lot"], r)
ok("la maison et le sujet sont sous ses yeux", "pas branchée" in recu[-1][0] and "## Maintenant" in recu[-1][0])
y = P.toucher("19:30")
ok("la réponse touchée repart à la tête", y == "19:30", y)
rendre.append({"sujet": "n:1", "decide": True, "gestes": [dict(R, quand="2027-01-23T19:30")], "questions": [{"texte": "Un plat ?", "choix": ["Gratin", "Pizza"], "compteur": False}, {"texte": "Un dessert ?", "choix": ["Tarte", "Glace"], "compteur": False}]})
r = dire(y)
ok("décidé : ça part sans un Oui de plus, et la suite se demande", porte()["sorte"] == "direct" and porte()["lot"] == r["_lot"] and "mode invité" in r["texte"] + r["essentiel"] and r["choix"] == ["Gratin", "Pizza"], (porte()["sorte"], r))
ok("écrit", ecrire() == "ok" and fil[-1][1] == "Fait, vérifié.", fil)
d = ag("Les cousins") or ag("les cousins")
ok("mode invité et robot vraiment réglés dans l'agenda", d and d.get("inv") == 1 and d.get("rob") == 1, d)
s = next(x for x in P.s.base.choses("evenement") if "cousins" in x["titre"].lower())
ok("la conversation est rangée dans le sujet né, avec la question d avant", len(P.e.s.echanges(s["id"])) == 2, P.e.s.echanges(None))
y = P.toucher("Gratin")
ok("la deuxième question vient sans Claude", isinstance(y, dict) and y["texte"] == "Un dessert ?" and y["choix"] == ["Tarte", "Glace"], y)
y = P.toucher("Glace")
ok("les deux réponses repartent ensemble", y == "Un plat ? Gratin ; Un dessert ? Glace", y)
ok("après, plus rien n'est attendu", P.toucher("Glace") is None)

print("Quelqu'un l'attend")
rendre.append(lambda D: {"decide": True, "gestes": [{"verbe": "changer", "ref": ref(D, "Appeler Paul"), "quand": "2027-01-04T18:00", "il_l_a_dit": True, "attend": "Paul"}], "aller": "Garage à Lyon", "ordres": ["ouvre les volets"]})
r = dire("je file décale Paul et ouvre les volets")
ok("rien ne bouge avant sa réponse", not r["_lot"] and "Paul t'attend" in r["essentiel"] + r["texte"] and r["choix"][1] == "On voit ce soir" and r["ordre"] == {"phrase": "ouvre les volets", "clair": True}, r)
y = P.toucher(r["choix"][0])
ok("oui du doigt : la porte l'écrit", isinstance(y, dict) and y["lot"] and porte()["sorte"] == "direct" and ecrire() == "ok" and any((k.get("due") or "").startswith("2027-01-04") for k in ha.L["todo.skynet_rappels"]), (y, porte()))
rendre.append(lambda D: {"decide": True, "gestes": [{"verbe": "changer", "ref": ref(D, "Appeler Paul"), "quand": "2027-01-05T18:00", "il_l_a_dit": True, "attend": "Paul"}]})
r = dire("redécale Paul")
y = P.toucher("On voit ce soir")
ok("on voit ce soir : la question attend 19:30", "19:30" in y["texte"] and any(q["debut"].endswith("19:30") for q in P.s.base.choses("question")), y)

print("Dans un sujet")
rendre.append(lambda D: {"sujet": ref(D, "Appeler Paul"), "decide": True, "gestes": [{"verbe": "cocher", "ref": ref(D, "Appeler Paul"), "il_l_a_dit": False}, {"verbe": "ajouter", "sorte": "rappel", "titre": "Bâcher le toit", "quand": "2027-01-06T10:00", "il_l_a_dit": True}]})
e, _ = P.parler("q9", "suj", "st", "le toit fuit je bâche mercredi", [], maintenant(PARIS))
ok("fait, puis demandé à part", e.get("lot") and "Je coche « Appeler Paul »" in e["r"] and e["choix"] == ["Oui", "Non"], e)
ok("écrit dans le sujet", ecrire() == "ok" and any(k["summary"] == "Bâcher le toit" for k in ha.L["todo.skynet_rappels"]))
n0 = len(recu)
e, _ = P.parler("q10", "suj", "st", "Non", [dict(e, q="x", id="q9")], maintenant(PARIS))
ok("non : laissé, sans Claude", e["r"] == "Je le laisse." and e["eur"] == 0 and len(recu) == n0 and next(k for k in ha.L["todo.skynet_rappels"] if k["uid"] == "rp")["status"] == "needs_action", e)

print("À blanc, et coupée")
a, b = len(P.s.base.lire("SELECT 1 FROM lot")), len(P.s.base.choses("question")) + len(P.s.base.choses("prete"))
rendre.append({"sujet": "n:1", "decide": True, "gestes": [dict(R, titre="Essai blanc", quand="2027-02-06T12:00", fin="")], "pret": [{"titre": "Le menu", "genre": "liste", "lignes": ["pain 1"]}]})
r = P.repondre("qx", "essai le 6 février à midi", maintenant(PARIS), {}, {"fil": []}, "m", "e", blanc=True)[0]
ok("un contrôle ne laisse rien", not r["_lot"] and any("Essai blanc" in l["quoi"] for l in r["lignes"]) and len(P.s.base.lire("SELECT 1 FROM lot")) == a and len(P.s.base.choses("question")) + len(P.s.base.choses("prete")) == b, r)
P.regler_tete(False)
rendre.append({"reponse": "Avant.", "lignes": [], "a_copier": [], "gestes": [], "clair": False, "question": "", "choix": [], "ordre": "", "corrige": False})
ok("coupée : la consigne d'avant répond", dire("x")["essentiel"] == "Avant." and P.toucher("Oui") is None)
rendre.append({"decide": True, "gestes": [dict(R, titre="Encore", quand="2027-02-13T12:00", fin="")]})
r = P.repondre("qx", "ESSAI TETE les voisins le 13 février à midi", maintenant(PARIS), {}, {"fil": []}, "m", "e", blanc=True)[0]
ok("éteinte, un contrôle peut quand même l'essayer", not r["_lot"] and any("Encore" in l["quoi"] for l in r["lignes"]) and recu[-1][1].endswith("les voisins le 13 février à midi") and not {"TETE", "ESSAI"} & set(recu[-1][1].split()), r)
print(f"\n{len(M.RATES)} raté(s)", M.RATES or "")
raise SystemExit(bool(M.RATES))
