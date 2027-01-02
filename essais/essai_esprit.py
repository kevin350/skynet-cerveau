"""La tête sans Claude : ce que le code laisse partir, ce qu'il retient, et le moment d'en parler. Données inventées, tirées au hasard."""
import datetime as dt
import os
import random
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skynet_cerveau", "cerveau"))
from socle import Socle  # noqa: E402
from socle.esprit import Esprit  # noqa: E402
from socle.moment import Moment  # noqa: E402
from socle.papier import Papier  # noqa: E402

TZ = dt.timezone(dt.timedelta(hours=1))
RATES = []


def dit(ok, quoi):
    if not ok:
        RATES.append(quoi)
        print("RATÉ :", quoi)


def monde(h="2027-01-04T10:00"):
    t = [dt.datetime.fromisoformat(h).replace(tzinfo=TZ)]
    ha = Papier({"todo.skynet_rappels": [{"uid": "r1", "summary": "Appeler Zoé", "description": "", "status": "needs_action", "due": "2027-01-09T10:00:00+01:00"}, {"uid": "r2", "summary": "Tailler la haie", "description": "", "status": "needs_action", "due": "2027-01-09T14:00:00+01:00"}],
                 "todo.skynet_agenda": [{"uid": "e1", "summary": "Zoé", "status": "needs_action", "description": '{"k":"ev","id":"m1","t":"r","j":"2027-01-10","h":"12:00","fi":"16:00","q":"Zoé","a":2,"ra":["r1"]}'}]})
    s = Socle(ha, None, None, "lui", horloge=lambda: t[0])
    s.tour()
    return ha, s, Esprit(s.base, s.registre, s.savoirs, s.lots, s.travail), t


def oui(ha, s, lot):
    P = s.lots.pour_la_porte(lot)
    s.maison.publier(P)
    ha.porte(lot, P["empreinte"], P["sorte"] == "direct")
    for _ in range(8):
        s.tour()
        if s.lots.lire(lot)["etat"] != "en_cours":
            break
        ha.porte(lot, ha.capteurs["sensor.skynet_cerveau_lot"]["empreinte"], True)
    return s.lots.lire(lot)["etat"]


def essais():
    ha, s, e, t = monde()
    ev = s.base.par_ref("agenda", "e1")
    D, vue = e.dossier("Zoé vient plus tôt", ev)
    R = {s.base.chose(i)["titre"]: r for r, i in vue.R.items()}
    dit("Appeler Zoé" in D and "toi" not in R, "le sujet montre ses rappels")
    ap = R["Appeler Zoé"]
    haie = vue.ref(s.base.par_ref("rappels", "r2"))
    # décidé : ce qui se défait part ; ce qu'il n'a pas dit et qui défait attend
    r = e.recevoir({"sujet": R["On reçoit Zoé"], "reponse": "", "decide": True, "gestes": [
        {"verbe": "changer", "ref": R["On reçoit Zoé"], "quand": "2027-01-10T11:00", "il_l_a_dit": True}, {"verbe": "cocher", "ref": ap, "il_l_a_dit": False}, {"verbe": "changer", "ref": haie, "quand": "2027-01-11T14:00", "il_l_a_dit": False},
        {"verbe": "retirer", "ref": R["On reçoit Zoé"], "il_l_a_dit": True}]}, vue, "Zoé vient plus tôt", ev)
    dit(len(s.lots.lire(r["lot"])["gestes"]) == 1 and len(s.lots.lire(r["a_confirmer"])["gestes"]) == 3, "annuler, cocher et bousculer attendent un Oui à part")
    dit(r["reponse"] == "C'est noté, tout est dans la fiche.", "décidé, rien à dire : une ligne")
    dit(oui(ha, s, r["lot"]) == "verifie", "le lot décidé est écrit et relu")
    dit(next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "r2")["due"].startswith("2027-01-09"), "la haie n'a pas bougé")
    # pas décidé : rien ne part, sauf ce qu'il apprend
    r = e.recevoir({"sujet": R["On reçoit Zoé"], "reponse": "Tu veux quoi ? Zoé vient c12 dimanche.", "decide": False, "questions": [{"texte": "À quelle heure ?", "choix": ["11:00"], "compteur": False}],
                    "gestes": [{"verbe": "ajouter", "sorte": "savoir", "titre": "Zoé ne mange pas de noix"}, {"verbe": "ajouter", "sorte": "rappel", "titre": "Pain", "quand": "2027-01-10T09:00"}]}, vue, "?", ev)
    dit([g["sorte"] for g in s.lots.lire(r["lot"])["gestes"]] == ["savoir"] and not r["a_confirmer"], "une question ouverte : seul ce qu'il apprend est gardé")
    dit(r["reponse"] == "Zoé vient dimanche.", "la question sort de la phrase, la référence aussi : " + r["reponse"])
    # un sujet qui naît : ce qui est prêt s'y range après l'écriture
    r = e.recevoir({"sujet": "n:2", "decide": True, "gestes": [{"verbe": "cocher", "ref": haie, "il_l_a_dit": False}, {"verbe": "ajouter", "sorte": "evenement", "titre": "Zoé", "quand": "2027-03-14T19:00", "genre": "invitation", "il_l_a_dit": True},
                                                                   {"verbe": "ajouter", "sorte": "rappel", "titre": "Prendre le dessert", "quand": "2027-03-14T17:00", "vers": "n:2", "il_l_a_dit": True}],
                    "pret": [{"titre": "Le dessert", "genre": "choix", "lignes": ["A", "B"], "question": "Lequel ?", "montrer": "2027-03-11T19:30", "avant": "2027-03-13T12:00"}]}, vue, "le 14 mars à 19h chez Zoé", None)
    dit(oui(ha, s, r["lot"]) == "verifie", "le sujet neuf est écrit")
    x = e.suite(r, "le 14 mars à 19h chez Zoé")
    M = {c["titre"]: c["ou"] for c in e.s.morceaux(x)} if x else {}
    dit(M == {"Prendre le dessert": "decide", "Le dessert": "prete"}, f"tout est dans le sujet neuf : {M}")
    dit(e.s.courant()["id"] == x, "sans page ouverte, la suite parle du même sujet")
    t[0] += dt.timedelta(minutes=30)
    dit(e.s.courant() is None, "une demi-heure après, non")
    # quelqu'un l'attend, un double, le ménage, ce que la maison fera
    memoire = (ha, s, e, t)
    ha, s, e, t = monde()
    ev = s.base.par_ref("agenda", "e1")
    e.poser([{"sorte": "prete", "titre": "Idées de plat", "etat": "valide", "debut": None, "fin": None, "plus": {"genre": "choix", "lignes": ["A"]}}], ev["id"])
    D, vue = e.dossier("Zoé", ev)
    R = {s.base.chose(i)["titre"]: r for r, i in vue.R.items()}
    r = e.recevoir({"sujet": R["On reçoit Zoé"], "decide": True, "reponse": "", "termine": [R["Idées de plat"], R["Appeler Zoé"]], "gestes": [{"verbe": "changer", "ref": R["On reçoit Zoé"], "quand": "2027-01-17T12:00", "fin": "2027-01-17T16:00", "il_l_a_dit": True}]}, vue, "Zoé vient le 17", ev)
    dit("Idées de plat" not in [c["titre"] for c in e.s.morceaux(ev["id"])], "ce qui a servi à choisir s'en va")
    dit([g["verbe"] for g in s.lots.lire(r["a_confirmer"])["gestes"]] == ["cocher"], "le vrai rappel inutile se demande")
    dit(any("mode invité" in x for x in r["fait"]) and any("robot" in x for x in r["fait"]), f"la maison dit ce qu'elle fera : {r['fait']}")
    r = e.recevoir({"sujet": "", "decide": True, "reponse": "", "gestes": [{"verbe": "changer", "ref": R["Appeler Zoé"], "quand": "2027-01-12T10:00", "il_l_a_dit": True, "attend": "Zoé"}]}, vue, "décale", ev)
    dit(not r["lot"] and r["previent"] and r["previent"][0]["qui"] == "Zoé", "quelqu'un l'attend : rien ne bouge avant sa réponse")
    r = e.recevoir({"sujet": R["On reçoit Zoé"], "decide": True, "reponse": "", "gestes": [{"verbe": "changer", "ref": R["Appeler Zoé"], "quand": "2027-01-12T10:00", "il_l_a_dit": False}]}, vue, "x", ev)
    dit(not r["lot"] and r["a_confirmer"], "une heure ne bouge pas toute seule")
    r = e.recevoir({"sujet": "", "decide": True, "reponse": "C'est noté, tout est dans la fiche.", "gestes": [], "ordres": ["ouvre les volets"]}, vue, "ouvre les volets", None)
    dit(r["reponse"] == "J'ouvre les volets.", r["reponse"])
    G = [{"verbe": "ajouter", "sorte": "evenement", "titre": "Les voisins", "quand": "2027-01-23T19:00", "fin": "2027-01-23T23:00", "genre": "reception", "adultes": 2, "il_l_a_dit": True}]
    for phrase, part in (("les voisins viennent samedi 23 au soir", 0), ("les voisins viennent samedi 23 à 20h", 1), ("les voisins viennent le 23 à midi", 1)):
        r = e.recevoir({"sujet": "n:1", "decide": True, "reponse": "", "gestes": [dict(g) for g in G]}, vue, phrase, None)
        dit(bool(r["lot"]) == bool(part) and bool(r["questions"]) != bool(part), f"l'heure se demande : {phrase} {r['questions']}")
    r = e.recevoir({"sujet": "n:1", "decide": True, "reponse": "", "gestes": [dict(g) for g in G]}, vue, "les voisins viennent samedi 23 au soir", None)
    e.suite(r, "les voisins viennent samedi 23 au soir")
    r = e.recevoir({"sujet": "n:1", "decide": True, "reponse": "", "gestes": [dict(g) for g in G]}, vue, "19:30", None)
    dit(bool(r["lot"]) and not r["questions"], "l'heure donnée, tout se fait")
    # le moment d'en parler
    ha, s, e, t = memoire
    m = Moment(s.base, e.s)
    for h, genre, notif, son in (("2027-03-10T12:00", None, 0, 0), ("2027-03-11T20:00", "normal", 0, 0), ("2027-03-12T12:30", "urgent", 0, 0), ("2027-03-12T19:30", "urgent", 1, 0), ("2027-03-13T11:15", "urgent", 1, 1), ("2027-03-13T12:30", None, 0, 0)):
        t[0] = dt.datetime.fromisoformat(h).replace(tzinfo=TZ)
        T = m.tuiles()
        dit((T[0]["genre"] if T else None) == genre and bool(T and T[0]["notifier"]) == bool(notif) and bool(T and T[0]["enceinte"]) == bool(son), f"{h} : {genre} attendu, {T}")


def hasard(n, graine):
    """Quoi que Claude rende, rien ne disparaît sans qu'il l'ait dit, et rien ne part tant qu'il n'a pas décidé."""
    A = random.Random(graine)
    for k in range(n):
        ha, s, e, t = monde()
        ev = s.base.par_ref("agenda", "e1") if A.random() < 0.7 else None
        D, vue = e.dossier("Zoé la haie", ev)
        refs = list(vue.R) + ["c99", "", "n:1", "n:7"]
        G = [{"verbe": A.choice(["ajouter", "changer", "retirer", "cocher", "lier", "delier"]), "sorte": A.choice(["rappel", "evenement", "article", "savoir", "sujet", "note", "idee", "", "achat"]), "ref": A.choice(refs), "titre": A.choice(["Zoé", "Pain", "", "Tailler la haie"]),
              "quand": A.choice(["2027-01-12T10:00", "", "n'importe", "2020-01-01T10:00"]), "genre": A.choice(["reception", "sortie", ""]), "vers": A.choice(refs), "il_l_a_dit": A.random() < 0.5} for _ in range(A.randint(0, 6))]
        o = {"sujet": A.choice(refs), "reponse": A.choice(["", "Quoi ?", "C'est bon."]), "decide": A.random() < 0.5, "gestes": [dict(g) for g in G], "questions": [{"texte": "Quand ?", "choix": [], "compteur": False}] if A.random() < 0.4 else []}
        avant = {l: {i["uid"]: i["status"] for i in I} for l, I in ha.L.items()}
        try:
            r = e.recevoir(o, vue, "x", ev)
            if r["lot"]:
                oui(ha, s, r["lot"])
                e.suite(r, "x")
        except Exception as ex:
            dit(False, f"hasard {graine}/{k} : {type(ex).__name__} {ex} {o}")
            continue
        apres = {l: {i["uid"]: i["status"] for i in I} for l, I in ha.L.items()}
        perdu = [u for l in avant for u, x in avant[l].items() if apres[l].get(u) != x]
        permis = {s.base.chose(vue.R[g["ref"]])["ref"] for g in G if g["ref"] in vue.R and g["il_l_a_dit"] and g["verbe"] in ("retirer", "cocher")} if o["decide"] else set()
        dit(not [u for u in perdu if u not in permis], f"hasard {graine}/{k} : perdu {perdu}")
        if not o["decide"]:
            dit(sum(map(len, apres.values())) - sum(map(len, avant.values())) <= bool(r["lot"]) + sum(g["sorte"] == "savoir" for g in G), f"hasard {graine}/{k} : écrit sans décision")


if __name__ == "__main__":
    essais()
    hasard(int(sys.argv[1]) if len(sys.argv) > 1 else 300, int(sys.argv[2]) if len(sys.argv) > 2 else 1)
    print("esprit :", len(RATES), "raté(s)")
    sys.exit(bool(RATES))
