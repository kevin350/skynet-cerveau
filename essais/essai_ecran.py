"""L'écran de la tête, sans la maison ni Claude : tuiles, pages, échange, Décider ligne par ligne, listes, choix, mails, recettes, guet, notifications. Données inventées."""
import datetime as dt
import json
import tempfile
import threading
import time
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, i as ligne, ok

import pont as module
import reflexion

H = [M.N]                       # l'heure de la maison, avancée à la main
maintenant = lambda tz=None: H[0]
F, dits, fil, rendre, recu, faites = {}, [], [], [], [], []
MAIL = lambda uid, de, titre, bref, recu_, tas="traiter": ligne(titre, {"de": de, "titre": titre, "bref": bref, "recu": recu_, "tas": tas, "uid": "9" + uid}, uid=uid)
ha = M.maison(**{"todo.skynet_demandes": [], "todo.skynet_mails": [MAIL("ma1", "Zoé Tuile", "Devis du toit", "Le devis est joint, 1 200 euros.", "28/12 09:00")], "todo.skynet_colis": []})
ha.L["todo.skynet_rappels"].append(ligne("Rendre le bois à Paul", "", "2027-01-03T09:00:00+01:00", uid="rz"))
missions = {"mi1": {"id": "mi1", "statut": "prete", "titre": "Choisir une bâche pour le toit", "demande": "une bâche", "le": "2026-12-28T10:00:00+01:00", "prete_le": "2026-12-28T10:05:00+01:00", "forme": "choix",
                    "propositions": [{"titre": "Bâche 4 × 6", "budget": "35 €", "pourquoi": "la plus solide", "lien": "https://exemple.fr/a"}, {"titre": "Bâche 3 × 4", "budget": "19 €", "pourquoi": "la moins chère"}]}}
semaine = {"id": "R1", "statut": "prete", "le": "2026-12-28T09:00:00+01:00", "demande": "2026-12-28T09:00:00+01:00", "gardees": [], "refusees": [], "attentes": [],
           "propositions": [{"id": "a", "titre": "Gratin", "total": 30, "occupe": 10, "we": False, "accroche": "Fondant", "courses": [{"article": "Pommes de terre", "quantite": "1 kg", "magasin": "biocoop"}, {"article": "Crème", "quantite": "", "magasin": "drive"}], "etapes": ["Couper", "Cuire"]}, {"id": "b", "titre": "Quiche", "total": 35, "we": True, "courses": [], "etapes": []}]}
reponses = {"ma1": {"id": "ma1", "uid": "9ma1", "de": "Zoé Tuile", "qui": "zoe@exemple.fr", "propositions": [{"titre": "Accepter", "texte": "Bonjour,\nC'est bon pour moi."}, {"titre": "Attendre", "texte": "Bonjour,\nJe reviens vers vous."}], "conseillee": 0, "le": "2026-12-28T10:00:00+01:00"}}


class Cerveau:
    opts, tz, dep, ha = {"prenom": "Lui", "personne": "person.lui"}, PARIS, NS(eur=lambda x: x), ha
    liens = NS(d={"ech": []}, _suites=lambda *a: None)
    missions = NS(verrou=threading.RLock(), d={"missions": missions}, commande=lambda k, t, n: faites.append(("mission", t)), actif=lambda: True, lancer=lambda q, d, t, n: "mi2")
    prepares = NS(d={"liens": {}}, reports={"rp": 3})
    affaires = NS(ouvertes=lambda: [])
    reponses = NS(d={"reponses": reponses})
    recettes = NS(verrou=threading.RLock(), d={"semaine": semaine}, commande=lambda t, n: faites.append(("recette", t)), commande_passee=lambda n: False)
    savoir = NS(table=lambda: {}, lire=lambda n: NS(contexte=lambda: {"Voiture": "branchée"}))
    en_cours = lambda self, **k: None
    produits = lambda self, n: {}
    lire_agenda = lambda self, n, frais=True: None
    a_blanc = lambda self, p, n: None
    marquer_fil_lot = lambda self, x, dit: fil.append((x, dit))


def converser(o, opts, dep, auj, tache, modele, effort, consigne, donnees, demande, schema, *a, **k):
    recu.append((donnees, demande))
    x = rendre.pop(0)
    return (x(donnees) if callable(x) else x), 0.01, 1


reflexion.converser = converser
ha.capteurs["person.lui"] = {}
_etat = ha.etat
chez = ["home"]
ha.etat = lambda e: {"state": chez[0], "last_updated": "x"} if e == "person.lui" else _etat(e)
c = Cerveau()
P = module.Pont(c, NS(lire_json=lambda f, d: json.loads(F.get(f, json.dumps(d))), ecrire_json=lambda f, v: F.__setitem__(f, json.dumps(v)), log=lambda *a: dits.append(a), maintenant=maintenant, PlafondAtteint=RuntimeError, outils=NS(lire_json=lambda f, d: d, log=print), dossier=tempfile.mkdtemp()))
P.s = module.Socle(ha, P.o.dossier, None, "Lui", c.opts, lambda: maintenant())
P.penser_avec()
P.regler(True)
P.tour()
E, B = P.ecran, P.s.base
ok("éteinte : rien n'est publié, aucun geste n'est lu", module.ecran.TUILES not in ha.capteurs and not E.actif())
P.regler_tete(True)
P.tour()
T = lambda: ha.capteurs[module.ecran.TUILES]
G = lambda: ha.capteurs[module.ecran.PAGES]
num = [0]
porte = lambda: ha.capteurs["sensor.skynet_cerveau_lot"]
ref = lambda D, t: next(l.split()[0] for l in D.split("\n") if t in l and l.startswith("c"))


def geste(**m):
    num[0] += 1
    q = f"qz{num[0]}"
    E.message(q, json.loads(json.dumps(m)))
    d = next(d for d in T()["dites"] if d[0] == q)
    return d


def ecrire(lot=None):
    """La maison : « direct » part tout seul ; « oui » seulement quand c'est son appui (le téléphone)."""
    p = porte()
    assert lot is None or p["lot"] == lot, (p["lot"], lot)
    r = ha.porte(p["lot"], p["empreinte"], p["sorte"] != "oui")
    if r != "ok": print("   porte :", r, json.dumps(p, ensure_ascii=False)[:900])
    P.tour()
    P.vider()
    E.publier()
    return r


def dire(t, page=None):
    if page:
        num[0] += 1
        E.dire(f"q{num[0]}a", {"f": "dire", "i": page, "q": t}, maintenant())
        return None
    r = P.repondre("q1", t, maintenant(), {}, {"fil": []}, "m", "e")[0]
    E.publier()
    return r


print("Ce qui est prêt entre dans les sujets")
toit = next(s for s in T()["sujets"] if s["t"] == "Toit")
t = next(t for t in T()["tuiles"] if t["s"] == toit["r"])
ok("la recherche et la réponse au mail sont dans le sujet, une seule tuile", sum(x["s"] == toit["r"] for x in T()["tuiles"]) == 1 and t["nb"] == 1, T()["tuiles"])
geste(f="page", i=toit["r"])
p = G()["pages"][toit["r"]]
ok("la page s'ouvre", G()["ouverte"] == toit["r"] and p["t"] == "Toit" and any(m["t"] == "Appeler Paul" for m in p["M"]), p)
mail = next(m for m in p["M"] if m.get("g") == "mail")
choix = next(m for m in p["M"] if m.get("g") == "choix")
ok("la réponse prête est « vient d'arriver »", mail["ou"] == "arrive", mail)
geste(f="page", i=toit["r"], m=mail["r"])
x = next(m for m in G()["pages"][toit["r"]]["M"] if m["r"] == mail["r"])
ok("ouverte en entier : le mail reçu, la réponse, l'autre réponse, à qui", x["ma"] == ["Le devis est joint, 1 200 euros."] and x["L"][0] == "Bonjour," and x["autres"][0]["t"] == "Attendre" and x["mail"]["type"] == "repondre" and x["mail"]["uid"] == "9ma1", x)
geste(f="page", i="st")
ok("la page s'ouvre aussi avec le numéro de la liste", G()["ouverte"] == toit["r"])
geste(f="page", i="")
d = next(t for t in T()["tuiles"] if t["g"] == "recettes")
ok("les dîners ont leur tuile", d["bo"] == "Choisir" and "2 idées" in d["so"], d)

print("Une réception, puis « Décider » ligne par ligne")
R = {"verbe": "ajouter", "sorte": "evenement", "titre": "Les cousins", "quand": "2027-01-23T19:00", "fin": "2027-01-23T23:00", "genre": "reception", "adultes": 2, "il_l_a_dit": True}
rendre.append({"sujet": "n:1", "decide": False, "gestes": [dict(R, quand="2027-01-23T19:00")], "questions": [{"texte": "À quelle heure ?", "choix": ["18:00", "19:00", "20:00", "21:00"], "compteur": False}, {"texte": "Vous serez combien ?", "choix": ["2 adultes", "2 adultes et 2 enfants"], "compteur": True}]})
r = dire("les cousins viennent samedi 23 au soir à 19h")
x = G()["echanges"][str(r["_tete"])]
ok("deux questions, quatre réponses, le compteur suit", len(x["questions"][0]["choix"]) == 4 and x["questions"][1].get("compteur"), x)
y = P.toucher("À propos de tes questions : 19:00 ; 3 adultes et 1 enfant")
ok("ses réponses repartent ensemble", y == "À quelle heure ? 19:00 ; Vous serez combien ? 3 adultes et 1 enfant", y)
rendre.append({"sujet": "n:1", "decide": True, "gestes": [dict(R, adultes=3, enfants=1), {"verbe": "ajouter", "sorte": "rappel", "titre": "Sortir la table", "quand": "2027-01-23T15:00", "vers": "n:1", "il_l_a_dit": True}, {"verbe": "ajouter", "sorte": "achat", "titre": "Jus de pomme", "vers": "n:1", "il_l_a_dit": True}],
               "pret": [{"titre": "Le repas", "genre": "liste", "lignes": ["Carottes 1 kg", "Lait ×3", "Olives (Biocoop)"], "question": "J'ajoute ?", "montrer": "2026-12-30T08:00", "avant": "2026-12-31T12:00"}], "aller": "Garage à Lyon"})
r = dire(y)
x = G()["echanges"][str(r["_tete"])]
ok("en route : rien n'est dit fait", x.get("w") and not x.get("fait") and x["aller"]["u"].startswith("https://waze.com/ul?q=Garage"), x)
ok("la maison écrit", porte()["sorte"] == "direct" and ecrire() == "ok")
x = G()["echanges"][str(r["_tete"])]
ok("fait, une ligne chacun, ce que la maison entraîne compris", [f["t"].split(" ")[0] for f in x["fait"]] == ["agenda", "rappel", "à", "mode", "robot"] and not x.get("w"), x["fait"])
ev = B.un("SELECT id FROM chose WHERE sorte='evenement' AND titre LIKE '%cousins%'")["id"]
ok("l'échange et la question d'avant sont dans le sujet né", x["s"] == ev and len(P.e.s.echanges(ev)) == 2, (x.get("s"), ev))
ag = lambda: next(json.loads(k["description"]) for k in ha.L["todo.skynet_agenda"] if "cousins" in k["description"].lower())
rap = lambda: [k["summary"] for k in ha.L["todo.skynet_rappels"] if k["status"] == "needs_action"]
f = next(f for f in x["fait"] if f["t"].startswith("rappel"))
g = geste(f="defaire", lot=f["lot"], n=f["n"])
ok("annuler une ligne : un retrait, donc son appui, jamais tout seul", ha.porte(porte()["lot"], porte()["empreinte"], True) == "pas prévu" and g[1] == 1 and porte()["lot"] == g[2] and porte()["sorte"] == "oui" and len(porte()["ops"]) >= 1, porte())
ok("écrit", ecrire(g[2]) == "ok" and "Sortir la table" not in rap() and ag()["a"] == 3, rap())
x = G()["echanges"][str(r["_tete"])]
ok("la ligne est barrée, les autres restent", [bool(y.get("off")) for y in x["fait"]].count(True) >= 1 and next(y for y in x["fait"] if y["t"].startswith("rappel")).get("off") and not next(y for y in x["fait"] if y["t"].startswith("à acheter")).get("off"), x["fait"])
f = next(y for y in x["fait"] if y["t"].startswith("rappel"))
g = geste(f="remettre", lot=f["lot"], n=f["n"])
ok("remettre la ligne", g[1] == 1 and ecrire(g[2]) == "ok" and rap().count("Sortir la table") == 1, (g, rap()))
x = G()["echanges"][str(r["_tete"])]
ok("elle n'est montrée qu'une fois, remise", [y.get("off") for y in x["fait"] if y["t"].startswith("rappel")] == [None], x["fait"])
f = next(y for y in x["fait"] if y["t"].startswith("mode"))
g = geste(f="defaire", lot=f["lot"], n=f["n"])
ok("sans mode invité : réglé sur la réception", g[1] == 1 and ecrire(g[2]) == "ok" and ag()["inv"] == 0 and ag()["rob"] == 1, ag())
x = G()["echanges"][str(r["_tete"])]
ok("dit sur la ligne", next(y for y in x["fait"] if y["t"].startswith("mode")).get("off"), x["fait"])
f = next(y for y in x["fait"] if y["t"].startswith("à acheter"))
g = geste(f="defaire", lot=f["lot"], n=f["n"])
ok("annuler un achat rangé dans la réception : elle reste", ecrire(g[2]) == "ok" and "Jus" not in json.dumps(ag()) and ag()["a"] == 3, ag())
x = G()["echanges"][str(r["_tete"])]
f = next(y for y in x["fait"] if y["t"].startswith("agenda"))
g = geste(f="defaire", lot=f["lot"], n=f["n"])
ok("annuler la réception après toutes ces retouches : tout part", ecrire(g[2]) == "ok" and not any("cousins" in k["description"].lower() for k in ha.L["todo.skynet_agenda"]), (g, ha.L["todo.skynet_agenda"]))
g = geste(f="remettre", lot=f["lot"], n=f["n"])
ok("et se remet", ecrire(g[2]) == "ok" and ag()["a"] == 3)
ev = B.un("SELECT id FROM chose WHERE sorte='evenement' AND titre LIKE '%cousins%' AND etat='valide'")["id"]

print("La veille, puis la dernière heure")
P.tour()
ok("trop tôt : pas de tuile, la liste attend dans la fiche", not any(t["g"] == "liste" for t in T()["tuiles"]) and not T()["notif"], T()["tuiles"])
A = lambda *q: (H.__setitem__(0, dt.datetime(*q, tzinfo=PARIS)), setattr(E, "t_entrer", 0), P.tour())
L = lambda: next((t for t in T()["tuiles"] if t["g"] == "liste"), None)
A(2026, 12, 30, 12)
ok("la veille : rien à y faire, la liste reste dans la fiche", not L(), T()["tuiles"])
A(2026, 12, 30, 19, 31)
ok("ni notification le soir de la veille", "Drive" not in json.dumps(T()["notif"]), T()["notif"])
A(2026, 12, 31, 11, 59)
ok("les dîners sont prêts sans se montrer", not any(x["g"] == "recettes" for x in T()["tuiles"]) and B.choses("prete", etats=None, source="recettes"), T()["tuiles"])
ok("ni avant l'heure où il s'y met", not L(), T()["tuiles"])
A(2026, 12, 31, 12, 0)
t = T()["tuiles"][0]
ok("à l'heure où il s'y met : orange, devant, sans heure de fermeture inventée", t["g"] == "liste" and t["ur"] and t["t"] == "Drive aujourd'hui à valider" and "3 articles" in t["so"], T()["tuiles"][:2])
ok("les dîners aussi, à la même heure et pas avant", any(x["g"] == "recettes" and x["ur"] and x["t"] == "Dîners aujourd'hui à choisir" for x in T()["tuiles"]), T()["tuiles"])
geste(f="tard", m=t["m"])
A(2026, 12, 31, 15, 0)
ok("« Plus tard » dans la journée : elle part", not L(), T()["tuiles"])
A(2026, 12, 31, 19, 31)
z = T()["notif"]
ok("à 19:30, pas commandé : elle revient, une notification qui regroupe, sans enceinte", L() and z["genre"] == "soir" and "Drive aujourd'hui à valider" in z["texte"] + z["titre"] and not z["enceinte"], z)
A(2026, 12, 31, 20, 15)
ok("une seule dans la soirée", T()["notif"]["id"] == z["id"])
A(2026, 12, 31, 23, 5)
ok("jamais une alerte avant minuit pour une heure qui n'existe pas", T()["notif"]["id"] == z["id"] and L(), T()["notif"])
A(2026, 12, 31, 20, 16)
m = t["m"]
geste(f="page", i=ev, m=m)
x = next(k for k in G()["pages"][ev]["M"] if k["r"] == m)
ok("la liste : magasin, quantité et prix de la maison", [w["m"] for w in x["W"]] == ["B", "D", "B"] and x["W"][0]["q"] == 1000 and x["W"][1]["n"] == 3 and x["W"][1].get("pD"), x["W"])
geste(f="liste", m=m, W=[[0, {"off": 1}], [1, {"n": 6}], ["+", {"t": "Pain", "n": 2}]])
x = next(k for k in G()["pages"][ev]["M"] if k["r"] == m)
ok("retouchée au doigt, le prix suit", x["W"][0]["off"] and x["W"][1]["n"] == 6 and x["W"][3]["t"] == "Pain" and "3 articles" in x["so"], x)
g = geste(f="ajoute", m=m)
ok("« Ajoute 3 articles » : un lot, écrit", g[1] == 1 and porte()["sorte"] == "direct" and ecrire(g[2]) == "ok" and {"Lait", "Olives", "Pain"} <= {k["summary"] for k in ha.L["todo.maison"]} and not any(k["summary"] == "Carottes" for k in ha.L["todo.maison"]), ha.L["todo.maison"])
ok("la tuile est partie", not any(t["g"] == "liste" for t in T()["tuiles"]), T()["tuiles"])

print("Quelqu'un l'attend, un Oui, un Non")
rendre.append(lambda D: {"decide": True, "gestes": [{"verbe": "changer", "ref": ref(D, "Appeler Paul"), "quand": "2027-01-04T18:00", "il_l_a_dit": True, "attend": "Paul"}, {"verbe": "cocher", "ref": ref(D, "Rendre le bois à Paul"), "il_l_a_dit": False}]})
geste(f="page", i="")
r = dire("je file décale Paul")
x = G()["echanges"][str(r["_tete"])]
ok("prévenir et confirmer, chacun à part", x["prev"][0]["qui"] == "Paul" and x["conf"]["L"] == ["coché : Rendre le bois à Paul"], x)
g = geste(f="soir", lot=x["prev"][0]["lot"])
ok("« On voit ce soir » : la question attend 19:30", any(q["debut"].endswith("19:30") for q in B.choses("question")) and G()["echanges"][str(r["_tete"])]["prev"][0]["dit"] == 3)
g = geste(f="oui", lot=x["conf"]["lot"])
ok("oui : écrit, et la ligne arrive dans le même échange", ecrire(g[2]) == "ok" and "Rendre le bois à Paul" not in rap() and any("coché" in y["t"] for y in G()["echanges"][str(r["_tete"])]["fait"]), G()["echanges"][str(r["_tete"])])
ok("plus rien n'est attendu", not P.attendu("echange") or not P.attendu("echange")["items"], P.d.get("attend"))

print("Choisir, envoyer, garder une recette, plus tard")
geste(f="page", i=toit["r"])
g = geste(f="choisi", m=choix["r"], i=1)
P.vider()
ok("choisi : dit partout, la mission le sait", next(k for k in G()["pages"][toit["r"]]["M"] if k["r"] == choix["r"])["ch"] == "Bâche 3 × 4" and ("mission", "choix mi1 1") in faites, faites)
geste(f="mail", m=mail["r"], x="Bonjour,\nD'accord.")
g = geste(f="envoye", m=mail["r"])
p = G()["pages"][toit["r"]]
ok("envoyé : la réponse est guettée une semaine", any(k["s"] == "guet" and "Zoé" in k["t"] for k in p["M"]) and next(k for k in p["M"] if k["r"] == mail["r"])["ou"] == "fait", p["M"])
E.t_entrer = 0
P.tour()
ok("relire les réponses ne la fait pas revenir", next(k for k in G()["pages"][toit["r"]]["M"] if k["r"] == mail["r"])["ou"] == "fait")
rec = next(t for t in T()["tuiles"] if t["g"] == "recettes")
geste(f="page", i=rec["s"], m=rec["m"])
g = geste(f="recette", m=rec["m"], v="garder", i=0)
P.vider()
ok("garder un plat : ses ingrédients dans les courses, l'ancien morceau prévenu", ecrire(g[2]) == "ok" and any(k["summary"] == "Pommes de terre" for k in ha.L["todo.maison"]) and ("recette", "garder 0") in faites, (faites, ha.L["todo.maison"]))
geste(f="tard", m=rec["m"], q="2027-01-02T18:00")
ok("plus tard, mais il commande ce soir : elle reste", any(t["g"] == "recettes" for t in T()["tuiles"]), T()["tuiles"])
H[0] = dt.datetime(2027, 1, 2, 9, tzinfo=PARIS)
semaine["demande"] = "2027-01-02T08:00:00+01:00"
E.t_entrer = 0
P.tour()
ok("la limite passée, elle attend l'heure qu'il a dite", not any(t["g"] == "recettes" for t in T()["tuiles"]), T()["tuiles"])
H[0] = dt.datetime(2027, 1, 2, 18, 1, tzinfo=PARIS)
E.t_entrer = 0
P.tour()
ok("et revient", any(t["g"] == "recettes" for t in T()["tuiles"]), T()["tuiles"])

print("Dans la page d'un sujet")
rendre.append({"decide": False, "questions": [{"texte": "Tu veux y aller quand ?", "choix": ["Samedi", "Dimanche"], "compteur": False}]})
dire("il faut que je monte voir", toit["r"])
p = G()["pages"][toit["r"]]
ok("l'échange est dans la page", G()["echanges"][str(p["conv"][-1])]["questions"][0]["texte"] == "Tu veux y aller quand ?" and "att" not in p, p)
rendre.append(lambda D: {"decide": True, "gestes": [{"verbe": "ajouter", "sorte": "rappel", "titre": "Monter voir le toit", "quand": "2027-01-04T10:00", "il_l_a_dit": True}], "recherche": "échelle de toit"})
dire("À propos de tes questions : Samedi", toit["r"])
ok("sa réponse continue au même endroit", recu[-1][1].endswith("Samedi") and ecrire() == "ok" and "Monter voir le toit" in rap(), (recu[-1][1], rap()))
ok("dans le sujet, avec le fait", any("Monter voir" in f["t"] for f in G()["echanges"][str(G()["pages"][toit["r"]]["conv"][-1])]["fait"]))
rendre.append(lambda D: (_ for _ in ()).throw(RuntimeError("panne")))
dire("et maintenant", toit["r"])
ok("Claude en panne : c'est dit, rien ne reste en attente", G()["echanges"][str(G()["pages"][toit["r"]]["conv"][-1])].get("panne") and not E.encours)

print("Guetter")
rendre.append({"decide": True, "guet": [{"quoi": "Le prix de la bâche", "ou": "promo", "mots": "bâche", "jusqua": "2027-01-20", "alors": "la prendre"}, {"quoi": "Le couvreur", "ou": "mail", "mots": "couvreur, Ardoise", "jusqua": "2027-01-10", "alors": "préparer la réponse"}, {"quoi": "Ouverture du magasin", "ou": "date", "mots": "", "jusqua": "2027-01-03T10:00", "alors": "passer prendre les tuiles"}]})
dire("tu guettes le couvreur", toit["r"])
n0 = sum(1 for t in T()["tuiles"])
ha.L["todo.skynet_mails"].append(MAIL("mp", "Pub Bâche", "Promo", "Bâche en promo chez Ardoise", "02/01 18:05", "pub"))
ha.toucher("todo.skynet_mails") if hasattr(ha, "toucher") else None
H[0] += dt.timedelta(minutes=10)
ha.L["todo.skynet_mails"].append(MAIL("mc", "Ardoise et fils", "Votre toit", "Il passe mardi à 9 h.", "02/01 18:08"))
P.s.maison.sig.clear()
P.t_suivi = E.t_entrer = 0
P.tour()
g = B.un("SELECT etat FROM chose WHERE titre='Le couvreur' AND sorte='guet'")
t = next((t for t in T()["tuiles"] if t["s"] == toit["r"]), None)
ok("le mail attendu est reconnu, pas la pub", g["etat"] == "fait" and any("Ardoise et fils a écrit" in (k.get("so") or "") for k in G()["pages"][toit["r"]]["M"]), (g, G()["pages"][toit["r"]]["M"]))
rendre.append({"decide": False, "gestes": [{"verbe": "retirer", "ref": "c1"}], "pret": [{"titre": "Répondre au couvreur", "genre": "mail", "lignes": ["Objet : Mardi", "C'est parfait."], "question": "Tu le relis ?"}]})
H[0] += dt.timedelta(minutes=5)
E.t_entrer = 0
P.tour()
P.vider()
P.tour()
ok("la suite est préparée toute seule, sans rien écrire", any(k["t"] == "Répondre au couvreur" for k in G()["pages"][toit["r"]]["M"]) and not P.s.lots.ouverts(), G()["pages"][toit["r"]]["M"])
H[0] = dt.datetime(2027, 1, 3, 10, 1, tzinfo=PARIS)
rendre.append({"decide": False})
E.t_entrer = 0
P.tour()
P.vider()
ok("une date guettée arrive à son heure", B.un("SELECT etat FROM chose WHERE titre='Ouverture du magasin' AND sorte='guet'")["etat"] == "fait")
H[0] = dt.datetime(2027, 1, 10, 19, 31, tzinfo=PARIS)
E.t_entrer = 0
P.tour()
q = [k["t"] for k in G()["pages"][toit["r"]]["M"] if k["ou"] == "a_demander"]
ok("sans réponse au bout du délai : une question, jamais le silence", any("toujours rien" in k for k in q), q)

print("Le rappel du mail, « Demain matin » pour toute la notification, les notes de la maison")
suj, _ = B.poser({"sorte": "sujet", "titre": "Le portail", "etat": "valide"})
rap, _ = B.poser({"sorte": "rappel", "titre": "Envoyer le mail au maçon", "etat": "valide", "debut": "2027-01-12T13:00"})
ml, _ = B.poser({"sorte": "prete", "titre": "Mail au maçon", "etat": "valide", "plus": {"genre": "mail", "lignes": ["Bonjour"], "mail": {"type": "nouveau", "a": ["jean-pierre.macon@exemple.fr"]}}})
B.lier(rap, suj, "dans"), B.lier(ml, suj, "dans")
geste(f="envoye", m=ml)
L = [c for c in B.lies(suj, "dans", "de")]
ok("le mail parti, il propose de cocher le rappel qui le demandait", any(c["sorte"] == "question" and "je coche « Envoyer le mail au maçon »" in c["titre"] for c in L), [c["titre"] for c in L])
ok("et il guette la réponse", any(c["sorte"] == "guet" and "jean pierre macon" in c["titre"] for c in L), [c["titre"] for c in L])
a1, _ = B.poser({"sorte": "prete", "titre": "Un", "etat": "valide", "plus": {"genre": "texte", "lignes": ["x"]}})
a2, _ = B.poser({"sorte": "prete", "titre": "Deux", "etat": "valide", "plus": {"genre": "texte", "lignes": ["x"]}})
geste(f="tard", M=[a1, a2], q="2027-01-12T08:00")
ok("« Demain matin » reporte tout ce que la notification citait", all(B.chose(x)["debut"] == "2027-01-12T08:00" for x in (a1, a2)))
D = module.ecran.detail
ok("les notes que la maison s'écrit ne s'affichent pas", (D("Lié par Skynet. Le portail"), D("Dicté à la voix : « mets un rappel »"), D("à voir : https://exemple.fr/x")) == ("Le portail", "", "à voir"), D("à voir : https://exemple.fr/x"))
ok("un détail n'est jamais coupé au milieu d'un mot", D("mot " * 60 + "interminable", 100).endswith("mot…"))

print("0.65.0 : la conversation reste où il parle, « Plus tard » range, un report dit est tenu")
notes = []
c.noter_page, c.fin_en_cours = (lambda e, n: notes.append(e)), (lambda: None)
H[0] = dt.datetime(2027, 1, 13, 10, 0, tzinfo=PARIS)
Q = lambda t, **p: B.poser({"sorte": "prete", "titre": t, "etat": "valide", "plus": dict({"genre": "choix", "lignes": ["Un · ≈ 70 €", "Deux · ≈ 45 €"]}, **p)})[0]
ou = lambda i: next((t for t in T()["tuiles"] if t["m"] == i), None)
hache = B.poser({"sorte": "sujet", "titre": "La hache", "etat": "valide"})[0]
jard = B.poser({"sorte": "sujet", "titre": "Jardinerie, bois et sel", "etat": "valide"})[0]
h1 = Q("Trois haches")
B.lier(h1, hache, "dans")
E.sales = True
E.publier()
ok("la tuile est là", ou(h1), T()["tuiles"])
geste(f="page", i=hache, m=h1)
rendre.append(lambda D: {"sujet": ref(D, "Jardinerie, bois et sel"), "decide": True, "ranger": "oui", "gestes": [{"verbe": "ajouter", "sorte": "note", "titre": "Regarder une hache sur place", "il_l_a_dit": True}]})
dire("je vais à la jardinerie bois et sel bientôt je regarderai là-bas", hache)
p = G()["pages"][hache]
x = G()["echanges"].get(str((p["conv"] or [0])[-1])) or {}
ok("rangée dans un autre sujet, la réponse est quand même là où il a parlé, et le dit", x.get("lui", "").startswith("je vais à la jardinerie") and x.get("sn") == "Jardinerie, bois et sel" and "att" not in p, (p, x))
ok("l'autre sujet l'a aussi", len(P.e.s.echanges(jard)) == 1)
ok("ce qu'il règle autrement quitte l'accueil", not ou(h1), T()["tuiles"])
ok("et rejoint l'échange général", notes and notes[-1]["sj"]["t"] == "La hache" and notes[-1]["tete"] == x["n"], notes)
rendre.append({"decide": False, "ranger": "", "reponse": "Les trois sont là.", "pret": [{"titre": "Trois haches", "genre": "choix", "lignes": [], "montrer": "2027-01-13T10:00", "avant": "2027-01-14T10:00"}, {"titre": "Mail au vendeur", "genre": "mail", "lignes": ["Bonjour"], "montrer": "2027-01-13T10:00", "avant": "2027-01-20T10:00"}]})
dire("c'est quoi les haches ?", hache)
ok("une question ne ramène pas la tuile, même la veille d'une limite", not [t for t in T()["tuiles"] if t["s"] == hache], T()["tuiles"])
ok("toute la conversation est là", len(G()["pages"][hache]["conv"]) == 2)
b1 = Q("Trois bancs")
banc = B.poser({"sorte": "sujet", "titre": "Le banc", "etat": "valide"})[0]
B.lier(b1, banc, "dans")
rendre.append({"decide": False, "ranger": "2027-01-14T19:00", "reponse": "C'est calé demain à 19:00."})
dire("Demain stp", banc)
ok("« demain » vaut pour la tuile", not ou(b1) and B.chose(b1)["debut"] == "2027-01-14T19:00", B.chose(b1))
rendre.append({"decide": False, "reponse": "Oui.", "pret": [{"titre": "Trois bancs", "genre": "choix", "lignes": ["Un"], "montrer": "2027-01-13T10:00", "avant": "2027-01-14T19:00"}]})
dire("et le banc ?", banc)
ok("en reparler ne l'avance pas", not ou(b1), T()["tuiles"])
H[0] = dt.datetime(2027, 1, 14, 18, 30, tzinfo=PARIS)
E.sales = True
E.publier()
ok("la dernière heure avant la limite, elle revient", ou(b1), T()["tuiles"])
H[0] = dt.datetime(2027, 1, 15, 9, 0, tzinfo=PARIS)
v1, v2 = Q("Sans limite"), B.poser({"sorte": "prete", "titre": "Limite dans dix jours", "etat": "valide", "fin": "2027-01-25T12:00", "plus": {"genre": "texte", "lignes": ["x"]}})[0]
for v in (v1, v2):
    geste(f="tard", m=v)
ok("« Plus tard » sans date : les deux tuiles partent", not ou(v1) and not ou(v2), T()["tuiles"])
ok("elles restent dans Mes sujets", {"Sans limite", "Limite dans dix jours"} <= {s["t"] for s in T()["sujets"]}, [s["t"] for s in T()["sujets"]])
H[0] = dt.datetime(2027, 1, 24, 9, 0, tzinfo=PARIS)
E.sales = True
E.publier()
ok("la veille de la limite revient, l'autre non", ou(v2) and ou(v2).get("ur") and not ou(v1), T()["tuiles"])
geste(f="tard", m=v2)
ok("rangée ce jour-là : plus rien avant la dernière heure", not ou(v2))
H[0] = dt.datetime(2027, 1, 25, 11, 10, tzinfo=PARIS)
E.sales = True
E.publier()
ok("dernière heure", ou(v2) and ou(v2).get("fin"), T()["tuiles"])
P.e.garder({"pret": [{"titre": "Trois haches", "genre": "choix", "lignes": ["Nouvelle"]}]}, B.chose(hache), neuf=True)
E.sales = True
E.publier()
ok("du neuf la ramène", ou(h1), T()["tuiles"])
H[0] = dt.datetime(2027, 2, 2, 10, 0, tzinfo=PARIS)
dos = B.poser({"sorte": "sujet", "titre": "Le dossier", "etat": "valide"})[0]
B.lier(B.poser({"sorte": "rappel", "titre": "Revoir le dossier", "etat": "valide", "debut": "2027-02-03T10:00"})[0], dos, "dans")
d1 = B.poser({"sorte": "prete", "titre": "Texte du dossier", "etat": "valide", "fin": "2027-02-03T10:00", "plus": {"genre": "texte", "lignes": ["x"]}})[0]
B.lier(d1, dos, "dans")
w1 = B.poser({"sorte": "prete", "titre": "Commande de demain", "etat": "valide", "fin": "2027-02-03T12:00", "plus": {"genre": "texte", "lignes": ["x"]}})[0]
travail = ["o"]
P.e.s.planning = lambda: NS(val=lambda j, p: travail[0], resume=lambda j: "")
E.sales = True
E.publier()
ok("l'heure d'un rappel n'est pas une limite", ou(d1) and not ou(d1).get("ur"), ou(d1))
ok("une vraie limite, un jour libre : la veille, en orange", ou(w1).get("ur"), ou(w1))
travail[0] = "t"
E.sales = True
E.publier()
ok("un jour de travail : rien en orange pour demain", ou(w1) and not ou(w1).get("ur"), ou(w1))
geste(f="tard", m=w1)
ok("rangée pendant le travail", not ou(w1))
H[0] = dt.datetime(2027, 2, 2, 18, 5, tzinfo=PARIS)
E.sales = True
E.publier()
ok("le soir, la vraie limite revient", ou(w1) and ou(w1).get("ur"), ou(w1))
for k in range(30):
    P.e.s.dire(f"phrase {k} " + "mots " * 30, "réponse " * 40, hache, hache, {"reponse": "réponse " * 40})
geste(f="page", i=hache)
p = G()["pages"][hache]
A0 = min(p["conv"])
ok("longue conversation : autant que la place le permet, et la suite se demande", len(p["conv"]) >= 8 and p.get("plus") and all(str(k) in G()["echanges"] for k in p["conv"]), len(p["conv"]))
geste(f="page", i=hache, av=A0)
p = G()["pages"][hache]
ok("en remontant : les plus anciens, et le dernier toujours là", min(p["conv"]) < A0 and max(p["conv"]) == P.e.s.echanges(hache, 1)[0]["n"], p["conv"])

print("0.65.1 : une réponse immédiate est reconnue, « ok note » note, des modèles ne sont pas des courses")
pat = B.poser({"sorte": "sujet", "titre": "Les patins", "etat": "valide"})[0]
LIEN = "https://www.exemple.fr/p/patin-decouverte/_/m9038914"
faux = B.poser({"sorte": "prete", "titre": "Patins : 3 modèles", "etat": "valide", "plus": {"genre": "liste", "lignes": ["Patin découverte réglable 25-32 · 19,99 € · " + LIEN]}})[0]
deux = B.poser({"sorte": "prete", "titre": "Casques", "etat": "valide", "plus": {"genre": "liste", "lignes": ["Casque bleu · 15 € · " + LIEN, "Casque vert · 12 € · " + LIEN]}})[0]
vrai = B.poser({"sorte": "prete", "titre": "Goûter", "etat": "valide", "plus": {"genre": "liste", "lignes": ["Lait 2", "Farine 500 g"]}})[0]
for v in (faux, deux, vrai):
    B.lier(v, pat, "dans")
E.redresser()
ok("des modèles avec leur page redeviennent un choix", B.chose(faux)["plus"]["genre"] == B.chose(deux)["plus"]["genre"] == "choix" and "W" not in B.chose(faux)["plus"], B.chose(faux))
ok("une vraie liste de courses reste une liste", B.chose(vrai)["plus"]["genre"] == "liste")
ok("pas encore noté : le choix attend", not B.chose(faux)["plus"].get("choisi"))
B.lier(B.poser({"sorte": "achat", "titre": "Patin découverte réglable 25-32 pour elle", "etat": "valide"})[0], pat, "dans")
E.redresser()
ok("déjà noté à acheter : le choix est réglé, l'autre reste", B.chose(faux)["plus"].get("choisi") == "Patin découverte réglable 25-32" and not B.chose(deux)["plus"].get("choisi"), B.chose(faux)["plus"])
ok("une référence n'est jamais une quantité", module.ecran.vers_ligne("Patin 25-32 · 19,99 € · " + LIEN)["nombre"] == 1 and module.ecran.vers_ligne("Patin 9038914")["nombre"] == 1 and module.ecran.vers_ligne("Lait 2")["nombre"] == 2)
from socle import entrer as EN
mis = {"id": "mzz", "statut": "prete", "titre": "Gants : 3 modèles", "forme": "choix", "le": "2027-01-10T10:00", "resume": "Trois styles", "propositions": [{"titre": "Gant A", "budget": "10 €"}, {"titre": "Gant B", "budget": "20 €"}, {"titre": "Gant C", "budget": "30 €"}]}
EN.missions(B, [mis], None, {"mzz": pat})
gz = B.par_ref("entrer", "m/mzz")
P.e.garder({"pret": [{"titre": "Gants : 3 modèles", "genre": "choix", "lignes": ["Gant D · 15 €"]}]}, B.chose(pat))
ok("il fait changer le choix en parlant : l'ancien résumé part", B.chose(gz["id"])["plus"]["lignes"] == ["Gant D · 15 €"] and "resume" not in B.chose(gz["id"])["plus"], B.chose(gz["id"])["plus"])
EN.missions(B, [mis], None, {"mzz": pat})
ok("un redémarrage ne ramène pas les anciens modèles", B.chose(gz["id"])["plus"]["lignes"] == ["Gant D · 15 €"] and "resume" not in B.chose(gz["id"])["plus"], B.chose(gz["id"])["plus"])
B.poser({"id": gz["id"], "etat": "abandonne"})
EN.missions(B, [mis], None, {"mzz": pat})
ok("laissé : il ne revient pas", B.chose(gz["id"])["etat"] == "abandonne")
EN.missions(B, [dict(mis, propositions=[{"titre": "Gant E", "budget": "12 €"}])], None, {"mzz": pat})
ok("une recherche vraiment refaite, elle, revient", B.chose(gz["id"])["etat"] == "valide" and B.chose(gz["id"])["plus"]["lignes"] == ["Gant E · 12 €"], B.chose(gz["id"]))
AVANT = getattr(c, "par_la_base", None)
c.par_la_base = lambda qid, t, n, tot, ctx=None: {"texte": "Ça marche."}
geste(f="page", i=pat)
E.dire("qzz1", {"f": "dire", "i": pat, "q": "parfait"}, maintenant())
x = G()["echanges"][str(G()["pages"][pat]["conv"][-1])]
ok("une réponse immédiate porte le numéro de la demande : l'attente s'arrête", x.get("id") == "qzz1" and x["reponse"] == "Ça marche." and "att" not in G()["pages"][pat], x)
if AVANT is None:
    del c.par_la_base
else:
    c.par_la_base = AVANT

print("0.66.0 : une réponse claire vaut le Oui, sinon il se voit ; une seule liste ; ce qui est dit fait l'est ; moins de Claude")
fete = B.par_ref("agenda", "ev")["id"]
LM = lambda: {k["summary"]: k["description"] for k in ha.L["todo.maison"] if k["status"] == "needs_action"}
page = lambda i=fete: G()["pages"][i]
der = lambda i=fete: G()["echanges"][str(page(i)["conv"][-1])]
geste(f="page", i=fete)
base0 = set(LM())
LIGNES = ["Grandes tortillas | 4 | drive | 9", "Poulet pané | 1,2 kg | drive | 11", "Bacon | 600 g | drive | 7", "Cheddar | 400 g | drive | 4", "Chèvre | 300 g | drive | 4", "Sauce ranch | 2 | drive | 5", "Tomates | 1,5 kg | drive | 4", "Salades | 3 | biocoop | 5", "Oignons rouges | 1 kg | biocoop | 3"]
rendre.append({"reponse": "La voici.", "decide": False, "pret": [{"titre": "Courses des wraps", "genre": "liste", "lignes": LIGNES, "question": "Je la mets dans tes courses ?"}]})
dire("fais-moi la liste", fete)
li = next(m["r"] for m in page()["M"] if m.get("g") == "liste")
geste(f="page", i=fete, m=li)
W = lambda: next(m for m in page()["M"] if m["r"] == li)["W"]
ok("chaque ligne : article, quantité, magasin, prix", [(w["t"], w.get("q") or w.get("n"), w["m"], w.get("p" + w["m"])) for w in W()][:4] == [("Grandes tortillas", 4, "D", 9), ("Poulet pané", 1200, "D", 11), ("Bacon", 600, "D", 7), ("Cheddar", 400, "D", 4)] and W()[7]["m"] == "B", W())
n0 = len(recu)
dire("(À propos de « Courses des wraps ») enlève le bacon et ajoute des citrons", fete)
ok("corrigée en le disant, sans Claude", len(recu) == n0 and next(w for w in W() if w["t"] == "Bacon").get("off") == 1 and W()[-1]["t"] == "Citrons" and der()["prets"] == [li], (der(), W()))
geste(f="liste", m=li, W=[[3, {"t": "comté"}]])
ok("remplacer un article : le nouveau nom, la même quantité, plus l'ancien prix", W()[3]["t"] == "Comté" and W()[3]["q"] == 400 and W()[3].get("pD") != 4, W()[3])
rendre.append({"reponse": "", "decide": True, "gestes": [dict({"verbe": "ajouter", "sorte": "article", "titre": t, "nombre": 7, "ou": "drive", "il_l_a_dit": True}) for t in ("Tortillas", "Poulet pané", "Cheddar", "Chèvre", "Sauce ranch", "Tomates", "Salade", "Oignons rouges")], "questions": [{"texte": "Et le dessert ?", "choix": ["Une galette", "On a déjà tout"], "rien": ["On a déjà tout"]}]})
dire("oui mets-la", fete)
ok("la liste retouchée part, pas une autre refaite de tête ; son Oui suffit", porte()["sorte"] == "direct" and not der().get("conf") and der().get("w") and ecrire() == "ok", (porte()["sorte"], der()))
neufs = {k: v for k, v in LM().items() if k not in base0}
ok("dans ses courses : des noms simples et la quantité", set(neufs) == {"Grandes tortillas", "Poulet pané", "Comté", "Chèvre", "Sauce ranch", "Tomates", "Salades", "Oignons rouges", "Citrons"} and "1,2 kg" in neufs["Poulet pané"] and "×2" in neufs["Sauce ranch"], neufs)
ok("fait : une ligne par article, avec sa quantité", any(f["t"] == "Poulet pané, 1,2 kg, au Drive" for f in der()["fait"]) and not der().get("w"), der()["fait"])
n0 = len(recu)
dire("À propos de tes questions : On a déjà tout", fete)
ok("une réponse touchée qui ne change rien : sans Claude", len(recu) == n0 and der()["reponse"] == "D'accord, je ne change rien.", der())
geste(f="page", i=fete, m=li)
ok("la liste est réglée", next(m for m in page()["M"] if m["r"] == li).get("ch"))
n0 = len(recu)
rendre.append({"reponse": "", "decide": True, "liste_ok": False, "gestes": [], "pret": [{"titre": "Encore des wraps", "genre": "liste", "lignes": ["Pâte à crêpes | 2 | drive | 3"], "question": "Je l'ajoute ?"}]})
dire("rajoute du pain dans une liste", fete)
ok("une seule liste de courses par sujet", sum(m.get("g") == "liste" for m in page()["M"]) == 1 and not next(m for m in page()["M"] if m["r"] == li).get("ch"), [m for m in page()["M"] if m.get("g") == "liste"])
rendre.append({"reponse": "", "decide": True, "questions": [{"texte": "Je l'ajoute ?", "choix": ["Oui, mets-la", "Pas encore"], "rien": ["Pas encore"], "liste": "Oui, mets-la"}]})
dire("et du coup", fete)
n0 = len(recu)
dire("À propos de tes questions : Oui, mets-la", fete)
ok("« Oui, mets-la » touché : la liste part sans Claude", len(recu) == n0 and porte()["sorte"] == "direct" and ecrire() == "ok" and "Pâte à crêpes" in LM(), (porte(), LM()))
dire("attends mets pas dans mon drive", fete)
x = der()
ok("« attends, mets pas » : ce qui vient d'être ajouté repart, sans Claude", len(recu) == n0 and porte()["sorte"] == "direct" and not x.get("reponse") and x.get("w") and ecrire() == "ok" and "Pâte à crêpes" not in LM() and "Poulet pané" in LM(), (porte(), LM(), x))
ok("et c'est dit une fois fait", der()["reponse"] == "1 article retiré de tes courses. La liste reste prête ici." and not der().get("w"), der())
E.t_entrer = 0
P.tour()
geste(f="page", i=fete, m=li)
ok("la liste redevient prête", not next(m for m in page()["M"] if m["r"] == li).get("ch") and W()[0]["t"] == "Pâte à crêpes" and not any(t["m"] == li for t in T()["tuiles"]), (T()["tuiles"], page()["M"]))
n0 = len(recu)
rendre.append({"reponse": "Rien de plus.", "decide": False})
dire("annule le rendez-vous de Paul", fete)
ok("« annule » autre chose : Claude, pas un retour en arrière", len(recu) == n0 + 1)
ROUGE = [k for k in LM() if k in neufs]
rendre.append(lambda D: {"reponse": "", "decide": True, "ordres": ["Retirer aussi les salades et les oignons rouges de la liste Biocoop"], "gestes": [{"verbe": "retirer", "ref": ref(D, t), "il_l_a_dit": True} for t in ("article | Salades", "article | Oignons rouges")]})
dire("retire aussi les salades et les oignons", fete)
ok("une demande, un seul chemin, et elle part", not der().get("ordres") and porte()["sorte"] == "direct" and ecrire() == "ok" and not {"Salades", "Oignons rouges"} & set(LM()), (der(), LM()))
rendre.append({"reponse": "", "decide": True, "gestes": [{"verbe": "ajouter", "sorte": "rappel", "titre": f"Étape {k}", "quand": f"2027-03-0{k}T09:00", "il_l_a_dit": True} for k in range(1, 9)]})
geste(f="page", i=toit["r"])
dire("mets-moi un rappel par jour", toit["r"])
x = der(toit["r"])
ok("beaucoup d'un coup, hors des courses : la question se voit, jamais « Je l'écris »", x.get("conf") and len(x["conf"]["L"]) == 8 and not x.get("w") and not x.get("reponse"), x)
rendre.append({"reponse": "Mardi.", "decide": False})
dire("il pleut quand", toit["r"])
ok("il parle d'autre chose : la question reste devant lui", der(toit["r"]).get("conf", {}).get("lot") == x["conf"]["lot"], der(toit["r"]))
g = geste(f="oui", lot=x["conf"]["lot"])
ok("son Oui l'écrit", g[1] == 1 and ecrire(g[2]) == "ok" and [k["summary"] for k in ha.L["todo.skynet_rappels"]].count("Étape 8") == 1)
geste(f="page", i=fete)
rendre.append(lambda D: {"reponse": "", "decide": True, "gestes": [{"verbe": "changer", "ref": ref(D, "les voisins"), "quand": page()["q"], "fin": page()["f"], "detail": "Ils apportent le dessert", "il_l_a_dit": True}]})
dire("ils apportent le dessert", fete)
ecrire()
ok("rien n'a bougé : rien n'est dit « déplacé »", der()["fait"] and not any("déplacé" in f["t"] or f["t"].startswith("mode") for f in der()["fait"]), der())
a = B.un("SELECT id FROM chose WHERE sorte='article' AND etat='retire' AND titre='Salades'")["id"]
x = P.s.lots.preparer("x", [{"verbe": "retirer", "id": a}], direct=True)
ok("déjà retiré : ce n'est pas un raté", P.s.lots.lire(x)["gestes"][0]["etat"] == "deja", P.s.lots.lire(x)["gestes"])
P.s.lots.abandonner(x)

print("Mis de côté en parlant : pas de tuile dans la foulée")
H0 = H[0]
H[0] = dt.datetime(2026, 12, 29, 15, 0, tzinfo=PARIS)
gou, _ = B.poser({"sorte": "sujet", "titre": "Goûter de Lou", "etat": "valide"})
geste(f="page", i=gou)
rendre.append({"reponse": "", "decide": False, "questions": [{"texte": "Et pour Mia, tu offres quelque chose ?", "choix": ["Oui", "On verra plus tard"]}], "plus_tard": [{"question": "Cadeau pour Mia : quoi ?", "avant": "2027-01-09T12:00"}, {"question": "Parking : on se gare où ?", "avant": "2027-01-12T12:00"}]})
dire("je n'offre rien", gou)
E.sales = True
P.tour()
tu = lambda: [t["so"] for t in T()["tuiles"] if t["s"] == gou]
ok("une question mise de côté ne revient pas tout de suite en tuile", not tu() and sum(m["ou"] == "a_demander" for m in page(gou)["M"]) == 2, (tu(), page(gou)["M"]))
rendre.append({"reponse": "", "decide": True, "gestes": [{"verbe": "ajouter", "sorte": "rappel", "titre": "Goûter : gâteau et cadeau", "quand": "2027-01-09T19:00", "il_l_a_dit": True}]})
dire("rappelle-moi une semaine avant pour le gâteau et le cadeau", gou)
ecrire()
def le(q):
    H[0] = dt.datetime.fromisoformat(q).replace(tzinfo=PARIS)
    E.sales = True
    P.tour()
    return tu()
ok("elle attend le rappel qu'il a demandé, elle ne le devance pas", not le("2027-01-08T20:00") and not le("2027-01-09T11:30") and le("2027-01-09T19:01") == ["Cadeau pour Mia : quoi ?"], tu())
ok("celle qui parle d'autre chose garde sa date : la veille", "Parking : on se gare où ?" in str([m for m in page(gou)["M"]]) and le("2027-01-11T19:00"), tu())
print("« Modifier » sous une ligne faite")
H[0] = dt.datetime(2026, 12, 29, 16, 0, tzinfo=PARIS)
geste(f="page", i=gou)
rendre.append({"reponse": "", "decide": True, "gestes": [{"verbe": "ajouter", "sorte": "rappel", "titre": "Commander le gâteau de Lou", "quand": "2027-01-10T19:00", "il_l_a_dit": True}, {"verbe": "ajouter", "sorte": "article", "titre": "Reblochon", "quantite": 400, "unite": "g", "ou": "drive"}]})
dire("rappelle-moi le gâteau dimanche 10, et prends du reblochon", gou)
ecrire()
li9 = lambda t: next((f for f in der(gou)["fait"] if t.lower() in f["t"].lower()), None)
rap9 = lambda: [(k["summary"], k["due"][:16], k["status"]) for k in ha.L["todo.skynet_rappels"] if "gâteau de" in k["summary"] or "tarte" in k["summary"]]
x = li9("gâteau de lou")
ok("la ligne dit ce qui se modifie", x["md"] == {"k": "r", "t": "Commander le gâteau de Lou", "q": "2027-01-10T19:00"} and li9("reblochon")["md"] == {"k": "a", "t": "Reblochon", "q": 400, "u": "g", "m": "D"}, der(gou)["fait"])
g = geste(f="modifier", lot=x["lot"], n=x["n"], t="commander la tarte", q="2027-01-09T18:30")
ok("modifier part sans un appui de plus", g[1] == 1 and g[2] and li9("gâteau de lou").get("mw") and porte()["sorte"] == "direct" and ecrire(g[2]) == "ok", (g, porte()))
ok("jour, heure et texte changés dans la maison, sur la même ligne", rap9() == [("Commander la tarte", "2027-01-09T18:30", "needs_action")] and li9("la tarte")["t"] == "rappel samedi 9/01 18:30 : Commander la tarte" and not li9("gâteau de lou") and len(der(gou)["fait"]) == 2, (rap9(), der(gou)["fait"]))
x = li9("la tarte")
ok("la même chose redite ne change rien", geste(f="modifier", lot=x["lot"], n=x["n"], t="Commander la tarte", q="2027-01-09T18:30")[1:] == [1])
ok("un jour passé est refusé, rien ne bouge", geste(f="modifier", lot=x["lot"], n=x["n"], q="2026-12-01T18:30")[1] == 0 and rap9()[0][1] == "2027-01-09T18:30")
g = geste(f="defaire", lot=x["lot"], n=x["n"])
ok("modifié puis annulé : la ligne repart en entier", ecrire(g[2]) == "ok" and not [r for r in rap9() if r[2] == "needs_action"] and li9("la tarte").get("off") and "md" not in li9("la tarte"), (rap9(), der(gou)["fait"]))
g = geste(f="remettre", lot=x["lot"], n=x["n"])
ok("remise, elle revient comme il l'avait modifiée", ecrire(g[2]) == "ok" and ("Commander la tarte", "2027-01-09T18:30", "needs_action") in rap9(), rap9())
cou9 = lambda: [(k["summary"], k["description"].split(" ·")[0]) for k in ha.L["todo.maison"] if k["summary"] in ("Reblochon", "Ossau") and k["status"] == "needs_action"]
x = li9("reblochon")
ok("un nom déjà dans la liste est refusé, pas de doublon", geste(f="modifier", lot=x["lot"], n=x["n"], t="comté")[1] == 0 and cou9() == [("Reblochon", "400 g")], cou9())
g = geste(f="modifier", lot=x["lot"], n=x["n"], t="ossau", q=650, m="B")
ok("un article : nom, quantité, magasin", ecrire(g[2]) == "ok" and cou9() == [("Ossau", "650 g")] and li9("ossau")["t"] == "Ossau, 650 g, à Biocoop" and li9("ossau")["md"]["m"] == "B", (cou9(), der(gou)["fait"]))
g = geste(f="defaire", lot=x["lot"], n=x["n"])
ok("renommé puis annulé : il quitte la liste", ecrire(g[2]) == "ok" and not cou9() and li9("ossau").get("off"), (cou9(), der(gou)["fait"]))
rendre.append(lambda D: {"reponse": "", "decide": True, "gestes": [{"verbe": "changer", "ref": ref(D, "Commander la tarte"), "quand": "2027-01-11T19:00", "il_l_a_dit": True}]})
dire("plutôt lundi 11 pour la tarte", gou)
ecrire()
x = li9("la tarte")
g = geste(f="modifier", lot=x["lot"], n=x["n"], q="2027-01-12T08:00")
ok("un rappel déplacé se retouche aussi", ecrire(g[2]) == "ok" and li9("la tarte")["t"].startswith("rappel déplacé mardi 12/01 08:00"), der(gou)["fait"])
g = geste(f="defaire", lot=x["lot"], n=x["n"])
ok("et « Annuler » le rend à son moment d'avant", ecrire(g[2]) == "ok" and ("Commander la tarte", "2027-01-09T18:30", "needs_action") in rap9(), rap9())
rendre.append({"sujet": "n:1", "reponse": "", "decide": True, "gestes": [{"verbe": "ajouter", "sorte": "evenement", "titre": "Goûter de Zoé", "quand": "2027-01-23T15:00", "fin": "2027-01-23T18:00", "genre": "reception", "enfants": 2, "il_l_a_dit": True}]})
dire("on reçoit Zoé le 23 à 15h jusqu'à 18h", gou)
ecrire()
x = li9("goûter de zoé")
g = geste(f="modifier", lot=x["lot"], n=x["n"], q="2027-01-24T14:00", t="Goûter de Zoé et Tom")
z = lambda: next(json.loads(k["description"]) for k in ha.L["todo.skynet_agenda"] if "Zoé" in k["summary"])
ok("l'agenda : le jour, l'heure, le nom ; la durée est gardée", ecrire(g[2]) == "ok" and (z()["j"], z()["h"], z()["fi"], z()["q"]) == ("2027-01-24", "14:00", "17:00", "Goûter de Zoé et Tom"), z())
ok("mode invité et robot suivent, sans « Modifier »", any(f["t"].startswith("mode invité dimanche 24/01 de 14:00 à 17:00") and "md" not in f for f in der(gou)["fait"]) and not any("23/01" in f["t"] for f in der(gou)["fait"]), der(gou)["fait"])
g = geste(f="defaire", lot=x["lot"], n=x["n"])
ok("modifiée puis annulée, la réception s'en va", ecrire(g[2]) == "ok" and not any("Zoé" in k["summary"] and k["status"] == "needs_action" for k in ha.L["todo.skynet_agenda"]), [k["summary"] for k in ha.L["todo.skynet_agenda"]])
H[0] = H0
r9 = next(c for c in B.choses("rappel") if c["titre"].startswith("Goûter : gâteau"))
ok("un rappel déplacé se dit rappel : ce n'est pas le goûter qui bouge", E.e.mot({"v": "changer", "k": "rappel", "t": r9["titre"], "quand": "2027-01-10T19:00"}, H0.date()).startswith("rappel déplacé dimanche 10/01 19:00"))

ag = next(x for x in P.s.lots.reg.toutes.values() if x.nom == "agenda")
nom9 = lambda q: ag.lire("todo.skynet_agenda", {"uid": "u9", "status": "needs_action", "description": json.dumps({"k": "ev", "t": "r", "j": "2027-01-16", "h": "15:00", "q": q})})[0]["titre"]
ok("une fête garde son nom, des invités gardent « On reçoit »", [nom9(q) for q in ("Goûter d'anniversaire de Lou", "Les voisins", "Mamie")] == ["Goûter d'anniversaire de Lou", "On reçoit les voisins", "On reçoit Mamie"], nom9("Goûter d'anniversaire de Lou"))

vieille = B.poser({"sorte": "prete", "titre": "Vieille liste", "etat": "valide", "plus": {"genre": "liste", "lignes": ["Drive : 32 grandes tortillas", "Biocoop : 3 salades vertes"], "W": [{"t": "Drive : 32 grandes tortillas", "n": 1, "m": "D"}, {"t": "Biocoop : 3 salades vertes", "n": 1, "m": "B"}]}})[0]
B.lier(vieille, toit["r"], "dans")
E.redresser()
ok("une liste lue de travers se relit", [(w["t"], w.get("q") or w.get("n"), w["m"]) for w in E.rangees(B.chose(vieille))] == [("Grandes tortillas", 32, "D"), ("Salades vertes", 3, "B")], B.chose(vieille)["plus"])

print("Tailles, et couper")
geste(f="page", i=toit["r"])
for k in range(60):
    i, _ = B.poser({"sorte": "sujet", "titre": f"Sujet {k} " + "très long " * 9, "etat": "valide"})
    for j in range(12):
        x, _ = B.poser({"sorte": "prete", "titre": f"Chose {j}", "etat": "valide", "plus": {"genre": "choix", "lignes": ["mots " * 40] * 6}})
        B.lier(x, i, "dans")
E.sales = True
P.tour()
ok("jamais plus que ce que la maison garde", all(len(json.dumps(ha.capteurs[k], ensure_ascii=False).encode()) < 16000 for k in (module.ecran.TUILES, module.ecran.PAGES)), [len(json.dumps(ha.capteurs[k], ensure_ascii=False).encode()) for k in (module.ecran.TUILES, module.ecran.PAGES)])
ok("la page ouverte passe d'abord", toit["r"] in G()["pages"])
P.regler_tete(False)
P.tour()
ok("coupée : les capteurs sont vides", T() == {"friendly_name": "Skynet · tuiles", "icon": "mdi:head-lightbulb-outline", "actif": False} and not G()["actif"], T())
mal = [d for d in dits if "impossible" in str(d) or "pas entré" in str(d)]
ok("aucune erreur en route, sauf la panne voulue", len(mal) == 1 and "panne" in str(mal), mal)
print(f"\n{len(M.RATES)} raté(s)", M.RATES or "")
raise SystemExit(bool(M.RATES))
