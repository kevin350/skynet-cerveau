"""Contrôles précis du socle, sur des données inventées. Un par règle."""
import datetime as dt
import json
import os
import sqlite3
import tempfile
import time
import zoneinfo

os.environ["TZ"] = "UTC"  # comme dans l'app : la machine n'est pas à l'heure de la maison
time.tzset()
PARIS = zoneinfo.ZoneInfo("Europe/Paris")
from fausse_maison import FausseHA  # noqa: E402
from socle import Socle, reprise  # noqa: E402
from socle.base import DEDUIT, DIT, PROUVE, SUPPOSE, Base, propre  # noqa: E402
from socle.savoirs import contenance  # noqa: E402
from socle.sources import Courses, cle, quantite  # noqa: E402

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


def monde(**plus):
    L = {"todo.maison": [i("Lait", "×2")], "todo.skynet_rappels": [i("Faire Drive", "[routine] 2026-12-31T12:00", "2026-12-31T12:00:00+01:00", uid="rd"), i("Appeler Paul", "", "2027-01-02T09:00:00+01:00", uid="rp")],
         "todo.skynet_agenda": [i("Fête", {"k": "ev", "id": "m1", "t": "r", "j": "2027-01-03", "h": "11:00", "fi": "18:00", "q": "les voisins", "a": 8, "e": 3, "rec": 1}, uid="ev")],
         "todo.skynet_suivis": [i("Sujet : Toit", {"k": "suj", "e": "on", "n": "Toit", "ra": ["rp"], "rt": {}, "ml": [], "li": []}, uid="st")],
         "todo.courses_commandes": [i("Commande", 'COMMANDE {"n":111111111,"recu":"2026-12-%02dT16:00+01:00","retrait":"%02d/12/2026 entre 10h00 et 10h30","total":"9 €","texte":"2 produits\\nMarque Lait demi-écrémé\\nla bouteille de 1l\\nx2\\n1,10 €\\n2,20 €\\nMarque Jambon\\nla barquette de 200 g\\nx1\\n3,00 €\\n3,00 €"}' % (j - 1, j)) for j in (12, 19, 26)],
         "todo.courses_prix_biocoop": [i("Carottes", 'PRIX {"prix":1.7,"le":"2026-12-26","produits":["Carottes 0,595 kg (2,90 €/kg) · 1,73 €"]}'), i("Ticket", 'TICKET {"le":"2026-12-26","total":50}')],
         "todo.courses_carnet": [i("Magasin · Biocoop : Café, Soupe"), i("Magasin · fruits et légumes ailleurs, sauf les avocats (Drive)")],
         "todo.skynet_recettes": [i("Foyer", {"p": 4, "rouge": 1, "e": ["Arachide"]}), i("Goûts Ana", {"a": [], "n": ["Poireaux"]})]}
    L.update(plus)
    ha = FausseHA(L)
    s = Socle(ha, horloge=lambda: N)
    s.tour()
    return ha, s


print("La base")
b = Base(horloge=lambda: N)
a, _ = b.poser({"sorte": "sujet", "titre": "A"})
c, _ = b.poser({"sorte": "note", "titre": "B"})
ok("pas de cercle", b.lier(c, a, "dans") and not b.lier(a, c, "dans"))
b.lier(a, c, "pas_pareil", confiance=DIT)
ok("« Séparer » est définitif", not b.lier(a, c, "pareil", confiance=PROUVE))
b.apprendre("x", "heure", "17:00", "mail", vu="2026-12-20", confiance=PROUVE)
b.apprendre("x", "heure", "16:30", "lui", vu="2026-12-01", confiance=DIT)
b.apprendre("x", "heure", "18:00", "calcul", vu="2026-12-28", confiance=DEDUIT)
b.apprendre("x", "heure", "19:00", "calcul", vu="2026-12-28", confiance=SUPPOSE)
ok("ce qu'il a dit passe avant ce qui est lu, qui passe avant ce qui est déduit", [f["valeur"] for f in b.faits("x", "heure")] == ["16:30", "17:00", "18:00", "19:00"])
b.apprendre("x", "code", "ABC", "mail", jusqua="2026-12-01")
ok("un fait périmé n'est plus rendu", b.sait("x", "code") is None)
leve(lambda: [None for _ in [0] if b.ensemble().__enter__() and b.poser({"titre": "Z"})] and 1 / 0)
b.db.execute("ROLLBACK") if b.db.in_transaction else None
b._prof = 0


def moitie():
    with b.ensemble():
        b.poser({"sorte": "note", "titre": "Moitié"})
        raise ValueError


leve(moitie)
ok("une coupure au milieu n'écrit rien", not b.chercher("moitié"))
ok("chercher sans accent, au pluriel", b.poser({"sorte": "note", "titre": "Œufs frais du marché"}) and b.chercher("oeuf marche")[0]["titre"].startswith("Œufs"))
import socle.base as sb  # noqa: E402
bon, sb.MOTS = sb.MOTS, "CREATE VIRTUAL TABLE mots USING absent(x)"
y = Base(horloge=lambda: N)
sb.MOTS = bon
y.poser({"titre": "Relancer la mairie pour le mur"})
ok("sans index de mots, la recherche marche quand même", not y.index and y.chercher("murs mairie"))
ok("jamais une carte, un IBAN, un mot de passe", "4970" not in propre("carte 4970 1012 3456 7890".replace("4970 1012 3456 7890", "4539 1488 0343 6467")) and "4539" not in propre("carte 4539 1488 0343 6467") and "FR76" not in propre("FR76 3000 6000 0112 3456 7890 189") and "Azerty1!" not in propre("mot de passe : Azerty1!"))
ok("un numéro de commande ou de colis reste", propre("Commande 40456570799527521, colis FR3315667644") == "Commande 40456570799527521, colis FR3315667644")
with tempfile.TemporaryDirectory() as d:
    x = Base(os.path.join(d, "s.db"), lambda: N)
    x.poser({"titre": "Copie"})
    f = x.copier(os.path.join(d, "c"))
    ok("la copie se relit", sqlite3.connect(f).execute("SELECT count(*) FROM chose").fetchone()[0] == 1)
    x.fermer()

print("Les anciens fichiers")
with tempfile.TemporaryDirectory() as d:
    V = {"fil": [{"q": "a", "n": 1}, {"q": "é"}], "fait": {"b": [1, 2], "a": None}, "etat": {}, "depense": 3.5}
    for k, v in V.items():
        json.dump(v, open(os.path.join(d, k + ".json"), "w"))
    open(os.path.join(d, "avis.json"), "w").write("{cassé")
    r = reprise.reprendre(b, d)
    ok("repris à l'identique", all(reprise.rendre(b, k) == v for k, v in V.items()) and list(reprise.rendre(b, "fait")) == ["b", "a"])
    ok("illisible ou absent : dit, rien d'effacé", r["avis"] == "illisible" and r["missions"] == "absent" and reprise.reprendre(b, d)["fil"] == "inchangé")

print("Lire la maison")
ha, s = monde()
b, T = s.base, s.lots
ev = b.par_ref("agenda", "ev")
et = b.par_ref("agenda", "ev/@repas")
ok("une réception, ses étapes, son nombre", ev["plus"]["invites"] == 11 and et["etat"] == "propose" and b.lies(ev["id"], "dans", "de")[0]["id"] == et["id"])
ok("un sujet contient ses rappels", b.par_ref("rappels", "rp")["sujet"] == b.par_ref("sujets", "st")["id"])
ok("quantités", quantite("1,2 kg") == (1200, "g") and quantite("6 boîtes") == (6, "boîte") and quantite("quelques brins") is None and contenance("les 6 bouteilles de 1l - 6l") == (6000, "ml") and contenance("6 × 1,5 L") == (9000, "ml"))
ok("la précision d'un article se relit et se réécrit", Courses.ecrire_detail(Courses.detail("×2 · 400 g · bio · pour « Tarte »")) == "×2 · 400 g · bio · pour « Tarte »")
ok("tournée d'après les vrais passages", s.savoirs.tournee("D") == {"debut": "2026-12-31T12:00+01:00", "limite": "2026-12-31T23:59+01:00", "retrait": "2027-01-02T10:00+01:00"})
from socle.moment import Moment  # noqa: E402
m = Moment(b, s.sujets if hasattr(s, "sujets") else None)
T0 = s.savoirs.tournee("D")
J = lambda T, av=None, j=None, g="liste": m.journee({"sorte": "prete", "plus": {"genre": g}}, j and {"sorte": "evenement", "debut": j}, av, T)
jour = lambda x: x and x[0].isoformat()[:16]
ok("une liste suit la commande qui la livre", jour(J(T0)) == "2026-12-31T12:00" and jour(J(T0, None, "2027-01-03T11:00")) == "2026-12-31T12:00" and jour(J(T0, None, "2027-01-23T19:00")) == "2027-01-21T12:00", [jour(J(T0, None, x)) for x in ("2027-01-03T11:00", "2027-01-23T19:00")])
ok("avant le retrait, elle n'en dépend pas ; un texte non plus", J(T0, None, "2027-01-01T11:00") is None and J(T0, None, None, "texte") is None and J(None) is None)
ok("commande partie : la liste de ce week-end n'est plus à valider", J(dict(T0, en_cours="2027-01-02T10:00+01:00", retrait="2027-01-09T10:00+01:00", debut="2027-01-08T12:00+01:00", limite="2027-01-08T23:59+01:00"), None, "2027-01-03T11:00") is False)
b.poser({"sorte": "routine", "titre": "Valider recettes et faire Drive", "etat": "fait", "debut": "2026-12-31T10:00"})
ok("le premier rappel du jour, même coché, donne le début", s.savoirs.tournee("D")["debut"][:16] == "2026-12-31T10:00")
b.poser({"id": next(c["id"] for c in b.choses("routine", etats=None) if c["titre"].startswith("Valider")), "etat": "retire"})
p = s.savoirs.prix("Lait", 3000, "ml", "D")
ok("prix relevé, ramené à la quantité", p["prix"] == 3.3 and p["nature"] == "releve")
ok("prix au kilo", s.savoirs.prix("Carottes", 1000, "g", "B")["prix"] == 2.9)
ok("pas de prix connu : l'estimation, dite estimée ; sinon rien", s.savoirs.prix("Caviar", 1, None, "D", 40)["nature"] == "estime" and s.savoirs.prix("Caviar", 1, None, "D")["prix"] is None)
n = len(b.lire("SELECT 1 FROM journal"))
s.tour()
ok("rien de changé, rien d'écrit", len(b.lire("SELECT 1 FROM journal")) == n)
ha.panne = {"lire": "todo.maison"}
ha.bouge("todo.maison")
leve(s.tour)
ha.panne = {}
ok("une liste illisible n'est pas une liste vide", len(b.choses("article")) == 1)
b.lier(b.choses("article")[0]["id"], ev["id"], "nourrit")
ha.L["todo.maison"][0]["uid"] = "autre"
ha.bouge("todo.maison")
s.tour()
ok("la même ligne sous un autre numéro garde ses liens", len(b.lies(ev["id"], "nourrit", "de")) == 1)


def faire(G, sujet=None, **k):
    x = T.preparer("essai", G, sujet, **k)
    P = T.pour_la_porte(x)
    s.maison.publier(P)
    ha.porte(x, P["empreinte"], P["sorte"] == "direct")
    s.tour()
    return x, T.lire(x)


print("Contrôler avant de montrer")
A = lambda t, **k: dict({"verbe": "ajouter", "sorte": "article", "titre": t}, **k)
L = T.lire(T.preparer("x", [A("Bœuf haché"), A("Poireaux"), A("Beurre d'arachide")], ev["id"]))
av = [[a["niveau"] for a in g["avis"]] for g in L["gestes"]]
ok("une habitude cède devant beaucoup d'invités, « jamais » non", av[0] == ["info"] and av[2] == ["attention"], av)
L = T.lire(T.preparer("x", [A("Bœuf haché")]))
ok("sans invités, l'habitude est rappelée", L["gestes"][0]["avis"][0]["niveau"] == "attention")
L = T.lire(T.preparer("x", [{"verbe": "ajouter", "sorte": "paiement", "titre": "Facture"}, {"verbe": "ajouter", "sorte": "rappel", "titre": "Hier", "quand": "2026-12-01T09:00"}, {"verbe": "changer", "id": "inconnu"}]))
ok("payer, le passé, l'inconnu : refusés avec leur raison", [g["etat"] for g in L["gestes"]] == ["bloque"] * 3 and all(g["raison"] for g in L["gestes"]) and not L["plus"]["ops"])
ha2, s2 = monde(**{"todo.skynet_agenda": [i("F", {"k": "ev", "id": "m2", "t": "r", "j": "2026-12-30", "h": "11:00", "q": "Zoé", "a": 6}, uid="e2")]})
L = s2.lots.lire(s2.lots.preparer("x", [A("Pain")], s2.base.par_ref("agenda", "e2")["id"]))
ok("arrivera trop tard : dit", "Trop tard" in L["gestes"][0]["avis"][0]["texte"])
L = T.lire(T.preparer("x", [{"verbe": "ajouter", "sorte": "rappel", "titre": "Jardin", "quand": "2027-01-03T14:00"}]))
ok("déjà pris à ce moment-là : dit", "les voisins" in L["gestes"][0]["avis"][0]["texte"])

print("Faire, vérifier, annuler")
x, L = faire([A("Salades", quantite=3, regle=et["id"]), A("lait", quantite=1, unite="L"), {"verbe": "cocher", "id": et["id"], "titre": "Un buffet"}], ev["id"])
M = {k["summary"]: k["description"] for k in ha.L["todo.maison"]}
ok("fait et vérifié", L["etat"] == "verifie" and T.dire(x) == "Fait, vérifié." and M["Salades"] == "×3 · Biocoop · pour « les voisins »", M)
ok("la ligne qui existe est complétée, pas doublée", M["Lait"] == "×2 · 1 L · pour « les voisins »" and len(M) == 2, M)
ok("l'étape est réglée, dans la maison et dans la base", '"rp":["Un buffet"]' in ha.L["todo.skynet_agenda"][0]["description"] and b.chose(et["id"])["etat"] == "fait")
ok("chaque article a son origine, l'étape sait ce qui la règle", {c["titre"] for c in b.lies(ev["id"], "vient_de", "de")} == {"Salades", "Lait"} and [c["titre"] for c in b.lies(et["id"], "couvre", "de")] == ["Salades"])
ok("légume : Biocoop est écrit sur l'article, et nulle part ailleurs", ha.T["input_text.courses_magasin_cette_fois"] == "" and b.par_ref("courses", next(k["uid"] for k in ha.L["todo.maison"] if k["summary"] == "Salades"))["plus"]["ou"] == "B")
P = T.pour_la_porte(T.annuler(x))
s.maison.publier(P)
ha.porte(P["lot"], P["empreinte"])
s.tour()
ok("annulé en entier", [k["summary"] + k["description"] for k in ha.L["todo.maison"]] == ["Lait×2"] and '"rp"' not in ha.L["todo.skynet_agenda"][0]["description"] and ha.T["input_text.courses_magasin_cette_fois"] == "" and b.chose(et["id"])["etat"] == "propose" and not b.lies(et["id"], "couvre", "de"))
x, L = faire([{"verbe": "ajouter", "sorte": "sujet", "titre": "Voyage"}, {"verbe": "ajouter", "sorte": "rappel", "titre": "Passeports", "quand": "2027-06-01T09:00", "vers": "n:1"}, {"verbe": "ajouter", "sorte": "garantie", "titre": "Valise", "vers": "n:1"}, {"verbe": "ajouter", "sorte": "attente", "titre": "Réponse", "qui": "L'agence", "vers": "n:1"}])
v = next(c for c in b.choses("sujet") if c["titre"] == "Voyage")
ok("un sujet neuf et tout ce qui va dedans, d'un coup, sorte jamais prévue comprise", {c["titre"] for c in b.lies(v["id"], "dans", "de")} == {"Passeports", "Valise", "Réponse"}, [c["titre"] for c in b.lies(v["id"], "dans", "de")])
ok("heure d'été respectée", next(k for k in ha.L["todo.skynet_rappels"] if k["summary"] == "Passeports")["due"] == "2027-06-01T09:00:00+02:00")
x, L = faire([A("Sel")], direct=True)
ok("demande claire : sans écran, vérifiée quand même", L["etat"] == "verifie")
x = T.preparer("x", [A("Riz"), {"verbe": "retirer", "id": b.choses("article")[0]["id"]}], direct=True)
ok("demande claire qui retire un article : elle part (0.66.0)", T.pour_la_porte(x)["sorte"] == "direct")
T.abandonner(x)
x = T.preparer("x", [{"verbe": "retirer", "id": b.choses("evenement")[0]["id"]}], direct=True)
ok("demande claire qui retire une chose de l'agenda : montrée avant", T.pour_la_porte(x)["sorte"] == "oui")
x = T.preparer("x", [A("Poivre")])
e = T.lire(x)["empreinte"]
ha.ajouter("todo.maison", "Poivre")
s.tour()
ok("la liste a bougé avant le Oui : recalculé", T.lire(x)["empreinte"] != e and T.lire(x)["gestes"][0]["etat"] == "deja")
ok("hors ligne : un prix sans Claude", "1,10 €" in s.travail.demander("combien coûte le lait ?")["reponse"])
r = s.travail.depuis_claude({"reponse": "", "gestes": [{"verbe": "retirer", "ref": "c99"}], "clair": True}, {}, "x")
ok("une référence inventée ne touche rien", r["perdus"] == 1 and T.lire(r["lot"])["gestes"][0]["etat"] == "bloque")
x, L = faire([{"verbe": "ajouter", "sorte": "rappel", "titre": f"Tâche {k}", "quand": "2027-05-01T09:00", "detail": "x" * 200, "vers": v["id"]} for k in range(150)])
for _ in range(12):
    c = ha.capteurs["sensor.skynet_cerveau_lot"]
    if T.lire(x)["etat"] != "en_cours":
        break
    ha.porte(x, c["empreinte"], c["sorte"] == "reprise")
    s.tour()
ok("150 lignes, un seul Oui, en plusieurs fois", T.lire(x)["etat"] == "verifie" and sum(k["summary"].startswith("Tâche") for k in ha.L["todo.skynet_rappels"]) == 150 and len(b.lies(v["id"], "dans", "de")) == 153, T.dire(x))
print("Les fautes vues avec la vraie tête")
E = lambda **k: json.loads(next(x for x in ha.L["todo.skynet_agenda"] if all(json.loads(x["description"]).get(a) == v for a, v in k.items()))["description"])
x, L = faire([{"verbe": "changer", "id": ev["id"], "titre": "On reçoit les voisins", "quand": "2027-01-03T12:30", "adultes": 5, "detail": "Un végétarien"}])
o = E(id="m1")
ok("le nombre d'invités change vraiment, le titre n'est pas doublé, la note s'ajoute", (o["a"], o.get("e"), o["q"], o["h"], o["n"]) == (5, None, "les voisins", "12:30", "Un végétarien"), o)
x, L = faire([{"verbe": "ajouter", "sorte": "evenement", "titre": "Absents : ski", "genre": "sortie", "quand": "2027-02-13T08:00", "fin": "2027-02-20T18:00"}])
o, c = E(q="ski"), next(c for c in b.choses("evenement") if c["qui"] == "ski")
ok("plusieurs jours dehors : absents jusqu'au dernier jour", (o["t"], o["j"], o["f"], c["fin"]) == ("a", "2027-02-13", "2027-02-20", "2027-02-20") and any(" au sam. 20/02" in k["summary"] for k in ha.L["todo.skynet_agenda"]), (o, c["fin"]))
x, L = faire([{"verbe": "changer", "id": c["id"], "quand": "2027-02-14"}])
ok("une absence déplacée garde sa durée", E(q="ski")["f"] == "2027-02-21")
g = T.lire(T.preparer("x", [A("Saumon", quantite=8, unite="tranche", prix=14), A("Peinture murs acrylique lessivable et couvrante (couleur à choisir)"), A("thon", quantite=6, unite="boîtes")]))["gestes"]
ok("8 tranches ne sont pas 8 paquets, un titre trop long n'est pas coupé au milieu, 6 boîtes = le compteur", "nombre" not in g[0] and g[1]["titre"] == "Peinture murs acrylique lessivable et" and "couleur à choisir" in g[1]["detail"] and g[2]["nombre"] == 6, g)
s.savoirs.base.apprendre("produit:chausson", "prix", {"p": 7.0, "ou": "D", "nom": "Chaussons", "f": "les 4"}, "essai", vu="2026-12-20")
g = T.lire(T.preparer("x", [A("Chaussons", quantite=8, prix=14), A("Chaussons", nombre=2, prix=14)]))["gestes"]
ok("un prix relevé trop loin de l'ordre de grandeur n'est pas pris pour vrai", [z["prix_vu"]["nature"] for z in g] == ["estime", "releve"], [z["prix_vu"] for z in g])
W = s.travail
r = W.depuis_claude({"reponse": "", "gestes": [A("Carottes"), A("Vis", ou="Brico", nombre=2)]}, {}, "on prend tout au drive")
g = T.lire(r["lot"])["gestes"]
ok("« tout au Drive » : partout ; un autre magasin : un achat là-bas", g[0]["ou"] == "drive" and g[0]["range"] == "D" and g[1]["sorte"] == "achat" and "×2" in g[1]["detail"] and "Brico" in g[1]["detail"], g)
r = W.depuis_claude({"reponse": "", "gestes": [A("Carottes", ou="Drive"), A("Lait", ou="Drive")]}, {}, "une liste pour dimanche")
ok("aucun magasin nommé : l'habituel, même si Claude écrit autre chose", [g["range"] for g in T.lire(r["lot"])["gestes"]] == ["B", "D"], T.lire(r["lot"])["gestes"])
r = W.depuis_claude({"reponse": "", "gestes": [A("Carottes", ou="Drive")]}, {}, "et des carottes", None, "ajoute du lait au drive")
ok("magasin nommé juste avant : respecté", T.lire(r["lot"])["gestes"][0]["range"] == "D")
tours = []


def tete(K, D, q, S, vue):
    tours.append(q)
    return {"reponse": "ok", "gestes": [dict({"verbe": "ajouter", "sorte": "rappel", "titre": "Choisir la couleur"}, **({"quand": "2027-01-09T10:00"} if len(tours) > 1 else {}))], "clair": True}


W.cerveau = tete
r = W.demander("peindre")
W.cerveau = None
ok("une ligne refusée par la maison est refaite avant d'être montrée, une seule fois", len(tours) == 2 and "Il me faut un jour" in tours[1] and T.lire(r["lot"])["gestes"][0]["etat"] == "a_faire")
g = T.lire(T.preparer("x", [A("Thon", nombre=6, quantite=6, unite="boîtes", detail="6 boîtes"), A("Galettes", nombre=4, quantite=32, unite="galettes")]))["gestes"]
ok("« ×6 » et « 6 boîtes » : dit une seule fois", "quantite" not in g[0] and "detail" not in g[0] and g[1]["quantite"] == 32, g)
from socle.travail import Vue  # noqa: E402
ml = lambda t, o, r, de="Vidéo": i(o, {"de": de, "titre": t, "recu": r, "bref": t + ".", "tas": "info"}, st="completed")
ha3, s3 = monde(**{"todo.skynet_mails": [ml("Essai Trucflix", "Vous avez souscrit à Trucflix", "23/12 20:30"), ml("Trucflix résilié", "Modification de votre abonnement Trucflix", "23/12 20:31"), ml("Autre chose", "Votre avis", "24/12 10:00")]})
V3 = Vue(s3.travail)
r = {c["titre"]: V3.court(c).get("depuis_ce_mail") for c in s3.base.choses("mail", ("fait",))}
ok("un mail se lit avec celui qui l'a suivi", len(r["Essai Trucflix"] or []) == 1 and "résilié" in r["Essai Trucflix"][0] and not r["Autre chose"] and not r["Trucflix résilié"], r)
print("La nuit")
R = s.nuit()
ok("la nuit passe", s.base.saine() and R["perimes"] == 0)
print(f"\n{len(RATES)} raté(s)", RATES or "")
raise SystemExit(bool(RATES))
