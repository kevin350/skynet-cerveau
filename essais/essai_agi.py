"""0.74.0 : une commande qui répond à un rappel, « Ça m'intéresse », la mi-journée. Données inventées, sans la maison ni Claude."""
import datetime as dt
import json
import tempfile
import threading
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, i as ligne, ok

import pont as module
import reflexion

H = [M.N]
maintenant = lambda tz=None: H[0]
F, dits, juges, rendre = {}, [], [], []
mail = lambda uid, titre, bref, tas="info", plus=None, h=None: ligne(titre, dict({"de": "Boutique", "titre": titre, "bref": bref, "recu": f"{(h or H[0]):%d/%m %H:%M}", "tas": tas, "uid": "9" + uid}, **(plus or {})), uid=uid)
ha = M.maison(**{"todo.skynet_demandes": [], "todo.skynet_mails": [mail("vieux", "Séparateurs de poêle commandés", "Avant la pose", h=M.N - dt.timedelta(hours=3))], "todo.skynet_colis": []})
R = ha.L["todo.skynet_rappels"]
R += [ligne("Séparateurs de poêle", "", "2027-01-03T09:00:00+01:00", uid="r1"), ligne("Changer le filtre à charbon de la cave à vin", "", "2027-01-04T09:00:00+01:00", uid="r2"),
      ligne("Nettoyer les filtres de la clim", "[routine] 2027-01-23T07:30", "2027-01-23T07:30:00+01:00", uid="r3"), ligne("Faire Drive des poêles", "", "2027-01-03T18:00:00+01:00", uid="r4")]


class Cerveau:
    opts, tz, dep, ha = {"prenom": "Lui", "personne": "person.lui"}, PARIS, NS(eur=lambda x: x), ha
    liens = NS(d={"ech": []}, _suites=lambda *a: None)
    missions = NS(verrou=threading.RLock(), d={"missions": {}}, commande=lambda *a: None, actif=lambda: True, lancer=lambda *a: "mi")
    prepares = NS(d={"liens": {}}, reports={})
    affaires = NS(ouvertes=lambda: [])
    reponses = NS(d={"reponses": {}})
    recettes = NS(verrou=threading.RLock(), d={"semaine": {}}, commande=lambda *a: None, commande_passee=lambda n: False)
    savoir = NS(table=lambda: {}, lire=lambda n: NS(contexte=lambda: {}))
    en_cours = lambda self, **k: None
    produits = lambda self, n: {}
    lire_agenda = lambda self, n, frais=True: None
    a_blanc = lambda self, p, n: None
    marquer_fil_lot = lambda self, x, dit: None

    def juger_un_geste(self, consigne, donnees, schema, n):
        juges.append(donnees)
        x = rendre.pop(0)
        if isinstance(x, Exception):
            raise x
        return x(donnees), 0.004


reflexion.converser = lambda *a, **k: (_ for _ in ()).throw(AssertionError("Claude appelé pour rien"))
_etat = ha.etat
ha.etat = lambda e: {"state": "home", "last_updated": "x"} if e == "person.lui" else _etat(e)
P = module.Pont(Cerveau(), NS(lire_json=lambda f, d: json.loads(F.get(f, json.dumps(d))), ecrire_json=lambda f, v: F.__setitem__(f, json.dumps(v)), log=lambda *a: dits.append(a), maintenant=maintenant, PlafondAtteint=RuntimeError, outils=NS(lire_json=lambda f, d: d, log=print), dossier=tempfile.mkdtemp()))
P.s = module.Socle(ha, P.o.dossier, None, "Lui", P.c.opts, lambda: maintenant())
P.penser_avec()
P.regler(True)
P.regler_tete(True)
E, B = P.ecran, P.s.base
T = lambda: ha.capteurs[module.ecran.TUILES]
porte = lambda: ha.capteurs.get("sensor.skynet_cerveau_lot") or {}
etat = lambda uid: next(i["status"] for i in R if i["uid"] == uid)
ref = lambda D, t: next(l.split(" :")[0] for l in D.split("Ses rappels ouverts :\n")[1].split("\n") if t in l)
nb = [0]


def tour(minutes=1):
    H[0] += dt.timedelta(minutes=minutes)
    E.t_entrer = P.t_suivi = 0
    P.tour()
    P.vider()
    P.tour()


def arrive(*a, **k):
    ha.L["todo.skynet_mails"].append(mail(*a, **k))
    if hasattr(ha, "bouge"):
        ha.bouge("todo.skynet_mails")
    tour()


def ecrire():
    p = porte()
    r = ha.porte(p["lot"], p["empreinte"], p["sorte"] != "oui")
    tour()
    return r


def geste(**m):
    nb[0] += 1
    E.message(f"qz{nb[0]}", m)
    return next(d for d in T()["dites"] if d[0] == f"qz{nb[0]}")


print("Une commande répond à un rappel")
tour()
ok("à la pose, un mail d'avant ne coche rien", not juges and etat("r1") == "needs_action")
arrive("p1", "Vente privée de poêles, commandez vite", "", "pub")
arrive("p2", "Votre colis de croquettes est livré", "")
arrive("p3", "Une recette au poêle", "Rien à commander")
ok("pub, autre chose ou simple lecture : Claude n'est pas appelé", len(juges) == 1 or not juges, juges)
juges.clear()
rendre[:] = [lambda D: {"rappel": ref(D, "Séparateurs"), "verdict": "fait", "objet": "les protège-poêles"}]
arrive("m1", "Protège-poêles commandés", "12,99 €, livraison demain")
ok("un seul appel, avec les bons rappels ; le Drive garde son suivi", len(juges) == 1 and "Séparateurs" in juges[0] and "Drive" not in juges[0] and "charbon" not in juges[0], juges)
ok("sûr : la porte peut l'écrire sans lui", porte().get("sorte") == "direct" and [o["v"] for o in porte()["ops"]] == ["cocher"], porte())
ok("pas encore écrit : rien n'est dit réglé", T()["regles"] == [])
ok("écrit", ecrire() == "ok" and etat("r1") == "completed")
g = T()["regles"]
ok("« Réglé pour toi » le montre, avec le mail", len(g) == 1 and g[0]["t"] == "Séparateurs de poêle" and g[0]["o"] == "les protège-poêles" and g[0]["u"] == "m1" and not g[0].get("off"), g)
arrive("m2", "Protège-poêles expédiés", "")
ok("la même commande, un mail plus tard : pas rejugée", len(juges) == 1, juges)
d = geste(f="defaire", lot=g[0]["lot"], n=1)
ok("Annuler : le rappel revient", d[1] == 1 and len(d) > 2 and ecrire() == "ok" and etat("r1") == "needs_action", (d, porte()))
ok("et c'est montré annulé", T()["regles"][0].get("off") == 1, T()["regles"])
arrive("m3", "Protège-poêles livrés", "")
ok("annulé par lui : jamais recoché pour la même commande", len(juges) == 1 and etat("r1") == "needs_action")

print("Une étape, un doute, une routine : une question")
rendre[:] = [lambda D: {"rappel": ref(D, "charbon"), "verdict": "etape", "objet": "un filtre à charbon"}]
arrive("m4", "Filtre à charbon commandé", "Pour cave à vin")
Q = [t for t in T()["tuiles"] if "charbon" in t.get("so", "") + t["t"]]
ok("étape : rien n'est coché, une tuile demande", etat("r2") == "needs_action" and len(Q) == 1 and Q[0]["g"] == "question", T()["tuiles"])
q = next(c for c in B.choses("question") if c["source"] == "agi")
ok("la question se lit seule", q["titre"] == "Tu viens de commander un filtre à charbon. Je coche « Changer le filtre à charbon de la cave à vin » ?", q["titre"])
E.dire("qd1", {"f": "dire", "i": Q[0]["s"], "m": q["id"], "q": "x " + "Oui, coche-le", "v": "Oui, coche-le"}, H[0])
ok("oui : écrit sans Claude", porte()["sorte"] in ("direct", "oui") and ha.porte(porte()["lot"], porte()["empreinte"], False) == "ok" and etat("r2") == "completed", porte())
tour()
ok("plus de tuile", not [t for t in T()["tuiles"] if t["g"] == "question"], T()["tuiles"])
rendre[:] = [lambda D: {"rappel": ref(D, "clim"), "verdict": "fait", "objet": "des filtres"}]
arrive("m5", "Filtres pour clim commandés", "")
ok("une routine n'est jamais cochée d'office", etat("r3") == "needs_action" and any(c["source"] == "agi" for c in B.choses("question")))
q = next(c for c in B.choses("question") if c["source"] == "agi")
E.dire("qd2", {"f": "dire", "i": E.e.s.tete(q["id"])["id"], "m": q["id"], "q": "Non, garde-le", "v": "Non, garde-le"}, H[0])
tour()
ok("non : gardé, la question ne revient pas", etat("r3") == "needs_action" and not any(c["source"] == "agi" for c in B.choses("question")))
rendre[:] = [RuntimeError("plafond")]
R.append(ligne("Acheter un parapluie", "", "2027-01-04T09:00:00+01:00", uid="r5"))
tour()
arrive("m6", "Parapluie commandé", "")
ok("Claude en panne : rien ne change", etat("r5") == "needs_action")
rendre[:] = [lambda D: {"rappel": "r9", "verdict": "fait", "objet": "x"}]
arrive("m7", "Parapluie payé", "")
ok("un numéro inventé ne coche rien", etat("r5") == "needs_action")

print("Ça m'intéresse")
arrive("i1", "Offre de parrainage", "Jusqu'à 300 €", "pub", {"limite": (H[0] + dt.timedelta(days=5)).date().isoformat()})
ok("il devient un sujet, sans Claude", geste(f="interesse", u="i1")[1] == 1)
s = next(s for s in T()["sujets"] if s["t"] == "Offre de parrainage")
ok("visible dans ses sujets, avec une question", s.get("nq") == 1 and s["u"] == "s/mails/i1", s)
ok("une seule fois", geste(f="interesse", u="i1")[1] == 1 and next(s for s in T()["sujets"] if s["t"] == "Offre de parrainage")["nq"] == 1)
ok("pas de tuile en plus", not any(t["s"] == s["r"] for t in T()["tuiles"]))
geste(f="page", i=s["r"], m="")
P0 = ha.capteurs[module.ecran.PAGES]["pages"][s["r"]]
q = next(m for m in P0["M"] if m["ou"] == "a_demander")
ok("la première réponse suit la date de fin", q["cx"][0] == "Rappelle-le-moi avant la fin" and "L'offre finit le" in q["d"], q)
E.dire("qd3", {"f": "dire", "i": s["r"], "m": q["r"], "q": q["cx"][2], "v": q["cx"][2]}, H[0])
E.sig.pop("ferme", None)
tour(60 * 30)
ok("« Garde-le » : il reste ouvert, même un jour après", any(x["t"] == "Offre de parrainage" for x in T()["sujets"]), T()["sujets"])
arrive("i2", "Vente d'archives", "", "pub")
geste(f="interesse", u="i2")
geste(f="desinteresse", u="i2")
ok("annuler le referme", not any(x["t"] == "Vente d'archives" for x in T()["sujets"]))
ok("rien d'inconnu ne devient un sujet", geste(f="interesse", u="nul")[1] == 0)

print("Une ligne de « Mes sujets » glissée")
toit = next(s for s in T()["sujets"] if s["t"] == "Toit")
ok("un sujet se ferme, une date non", toit.get("fe") == 1 and not any(s.get("fe") for s in T()["sujets"] if "voisins" in s["t"]), T()["sujets"])
d = geste(f="fini", i=toit["r"])
ok("fini : par la porte, avec son rappel", d[1] == 1 and porte()["sorte"] == "direct" and {o["u"] for o in porte()["ops"]} == {"st", "rp"} and ecrire() == "ok" and etat("rp") == "completed" and not any(s["t"] == "Toit" for s in T()["sujets"]), (d, porte()))
r = geste(f="rouvrir", lot=d[2])
ok("annuler : il revient, le rappel aussi", r[1] == 1 and ecrire() == "ok" and etat("rp") == "needs_action" and any(s["t"] == "Toit" for s in T()["sujets"]), porte())
p = next(s for s in T()["sujets"] if s["t"] == "Offre de parrainage")
ok("né d'un mail : il se ferme et se rouvre", geste(f="fini", i=p["r"])[1] == 1 and not any(s["r"] == p["r"] for s in T()["sujets"]) and geste(f="rouvrir", i=p["r"])[1] == 1 and any(s["r"] == p["r"] for s in T()["sujets"]))
ok("une date de l'agenda : refusé", geste(f="fini", i="ev")[1] == 0)
ok("plus tard sur un sujet", geste(f="tard", i=toit["r"])[1] == 1)

print("La mi-journée")
import matin  # noqa: E402
S = NS(n=H[0])
vu = []
for k in ("_proche", "_manque", "_chauffage", "_tourne", "_auto", "_temperatures", "_colis"):
    setattr(matin, k, lambda *a, k=k: vu.append(k) or ({"t": k} if k != "_tourne" else 1 / 0))
L = matin.lignes_midi(S, lambda *a: None)
ok("sept lignes au plus, une panne n'en retire qu'une", len(vu) == 7 and len(L) == 6 and {x["m"] for x in L} == {"midi"}, L)
ok("matin jusqu'à midi, soir dès 18 h", (matin.DEBUT, matin.FIN, matin.SOIR) == (5, 12, 18))
print("Contrôle sans effet")
av = json.dumps([porte(), T()["sujets"]], default=str)
P.ecran.agi.essai("Commande de filtres à charbon || Filtre à charbon cave à vin ; Vidange", H[0])
ok("rien ne bouge", json.dumps([porte(), T()["sujets"]], default=str) == av)
print(f"{len(M.RATES)} raté(s)")
