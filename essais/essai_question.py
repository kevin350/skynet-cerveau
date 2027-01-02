"""Le vrai cerveau (main.Cerveau.question, les demandes, les pages), dans un monde inventé : la maison et Claude sont en papier."""
import datetime as dt
import json
import os
import re
import tempfile
import time

os.environ["SKYNET_DATA"] = D = tempfile.mkdtemp()
import essais_monde as M  # noqa: E402
from essais_monde import A_BASE, PARIS, RATES, FileMaison, ROBOTS as T, ok  # noqa: E402

import main  # noqa: E402
import reflexion  # noqa: E402

json.dump({"cle_api": "x", "prenom": "Lui", "personne": "person.lui"}, open(os.path.join(D, "options.json"), "w"))
T0, N = time.time(), [dt.datetime(2026, 12, 29, 17, 1, tzinfo=PARIS)]
main.maintenant = lambda tz=None: N[0] + dt.timedelta(seconds=time.time() - T0)
main.log = lambda *a: JOURNAL.append(" ".join(map(str, a)))
JOURNAL, HAIKU, TETE, claude, CAL, PANNE = [], [], [], [], [], []
F = FileMaison()  # la file des robots, tenue par la maison
ha = M.maison(**{"todo.skynet_demandes": [], "todo.skynet_mails": [], "todo.skynet_carnet": [], "todo.skynet_colis": []})
E = {"person.lui": {"state": "home"}, "sun.sun": {"state": "below_horizon", "attributes": {}}}


def robot(etat, fin=None, depuis=600, **a):
    n = main.maintenant()
    E["vacuum.bas"] = {"state": etat, "last_changed": (n - dt.timedelta(seconds=depuis)).isoformat(), "attributes": dict(A_BASE, **a)}
    E["sensor.bas"] = {"state": f"50|{fin.timestamp():.0f}|appris" if fin else "repos"}


E["vacuum.haut"] = {"state": "docked", "last_changed": "2026-12-29T04:00:00+01:00", "attributes": A_BASE}


class HA:
    def __init__(self, *a):
        pass

    def etat(self, e):
        return E.get(e) or ha.etat(e)

    def etats(self):
        return []

    def config(self):
        return {"time_zone": "Europe/Paris", "state": "RUNNING"}

    def historique(self, *a, **k):
        return []

    def lire(self, d, s, c):
        if d == "todo" and c.get("entity_id") == "todo.robots_file":
            return F.lire()
        return {"donnees": T} if d == "script" and s == "skynet_savoir" else {} if d == "script" else ha.lire(d, s, c)

    def calendrier(self, e, a, b):
        if PANNE:
            raise OSError("calendrier muet")
        return CAL

    def publier(self, e, s, a):
        if not getattr(main.BLANC, "on", False):
            ha.publier(e, s, a)


main.HA = HA


def appeler(opts, dep, auj, tache, *a, **k):
    if tache != "rappels_voix" or not HAIKU:
        raise main.PlafondAtteint("pas prévu : " + tache)
    return dict({"ok": True, "titre": "", "quand": "", "heure_devinee": False, "manque": "", "repetition": "", "autres": [], "jusqu": "", "lieu": "", "du_sujet": False}, **HAIKU.pop(0)), 0.001


main.appeler_claude = appeler


def converser(o, opts, dep, auj, tache, modele, effort, consigne, donnees, demande, *a, **k):
    claude.append(demande)
    if not TETE:
        raise main.PlafondAtteint("pas prévu")
    x = TETE.pop(0)
    x = x(donnees) if callable(x) else x
    return {**{"demandes": [], "sujet": "", "reponse": "", "decide": True, "liste_ok": False, "questions": [], "gestes": [], "pret": [], "guet": [], "plus_tard": [], "termine": [], "ranger": "", "recherche": "", "ordres": [], "aller": ""}, **x}, 0.01, 1


reflexion.converser = converser
c = main.Cerveau()
VERBES = re.compile(r"^(aspire|nettoie|nettoyage intense de) (.+)$", re.I)
c.maison.demander = lambda cmds, delai=6: [{"results": [{"match": bool(VERBES.match(s) or re.match(r"arrête le robot", s)), "source": "trigger", "sentence_template": "robot"} for s in x["sentences"]]} if "sentences" in x else
                                           {"config": {"triggers": [{"trigger": "conversation", "id": "nettoie", "command": ["robot"]}]}} if x.get("entity_id") == "automation.voix_aspirateurs" else {} for x in cmds]


def maison(qid, mz, avant=False):
    m = VERBES.match(mz["phrase"])
    if not m:
        return {"dit": "§" + json.dumps({"t": "Le robot du bas rentre à la base", "s": "", "l": "robot:rdc:base", "v": True})}
    if E["vacuum.bas"]["state"] not in ("docked", "idle"):
        return {"dit": "§" + json.dumps({"r": "Le robot du bas est déjà en route", "s": "Je ne le relance pas.", "l": "robot:rdc:"})}
    return {"dit": "§" + json.dumps({"t": "Le robot du bas part", "f": "Le robot du bas est parti", "s": m[2], "l": "robot:rdc:"})}


c._demander_maison = maison
P = c.pont
P.demarrer = None
P.s = main.pont.Socle(c.ha, D, None, "Lui", c.opts, lambda: main.maintenant())
P.penser_avec()
P.regler(True)
P.regler_tete(True)
P.tour()
ok("le vrai cerveau tourne, la tête aussi", P.actif() and P.tete_actif())
k = [0]


def dis(t):
    k[0] += 1
    q = f"q{k[0]:03d}"
    claude.clear()
    if main.est_rappel_ecrit(t) and c.rappel_voix(q, t, main.maintenant(), ecrit=True):
        pass
    else:
        c.etat["maison"], c.__dict__["_file_vue"] = {}, {}
        c.question(q, t, main.maintenant())
        if "robot:" in json.dumps(c.etat.get("maison") or {}):
            F.faire(c.etat["maison"])
            c.__dict__["_file_vue"] = {}
    return next((x for x in reversed(main.lire_json("fil.json", [])) if x["id"] == q), {})


if __name__ == "__main__":
    print("Le robot tourne")
    robot("cleaning", fin=dt.datetime(2026, 12, 29, 17, 26, tzinfo=PARIS), started=True)
    r = dis("et après, l'entrée")
    ok("« et après, l'entrée »", r.get("essentiel") == "Juste après : l'entrée" and not claude and F.dit() == [("nettoie", ["Entrée"])], (r, claude, F.dit(), JOURNAL[-5:]))
    r = dis("aspire le salon")
    ok("une pièce de plus, demandée tout court", r.get("essentiel") == "Ensuite : le salon" and not claude and len(F.L) == 2, (r, claude))
    r = dis("quels ordres sont programmés ?")
    ok("il les montre", r.get("essentiel", "").startswith("2 ordres") and [x["ligne"] for x in r["maison"]["choix"]] == ["Juste après : l'entrée", "Ensuite : le salon"], r)
    r = dis(r["maison"]["choix"][1]["phrase"] if r.get("maison") else "")
    ok("un seul s'annule", r.get("essentiel") == "Annulé, rien ne partira ensuite" and F.dit() == [("nettoie", ["Entrée"])], (r, F.dit()))
    r = dis("nettoie la cuisine quand il aura fini")
    r = dis("annule")
    ok("« annule », juste après", r.get("essentiel", "").startswith("Annulé") and F.dit() == [("nettoie", ["Entrée"])], (r, F.dit()))
    F.mettre("rdc", ["Salle à manger"], "normal", "passage de 20 h", "repas20")
    r = dis("quels ordres sont programmés ?")
    ok("un passage automatique qui attend est dit aussi", any("passage de 20 h" in x["ligne"] or "salle à manger" in x["ligne"] for x in r["maison"]["choix"]), r)
    r = dis("aspire l'entrée et nettoie le salon")
    ok("deux ordres dans une phrase : deux lignes, dans l'ordre", F.dit()[1:3] in ([("aspire", ["Entrée"]), ("nettoie", ["Salon"])],) and not claude, (r, F.dit(), c.etat.get("maison")))
    F.L = []
    c._differes = [{"id": "z", "phrase": "aspire le salon", "a": time.time() - 5, "dit": "le salon", "le": main.maintenant().isoformat(timespec="minutes")}]
    c.guetter_differes()
    F.faire(c.etat.get("maison"))
    ok("un ordre à heure fixe qui trouve le robot pris attend son tour", not c.differes() and F.dit() == [("aspire", ["Salon"])], (F.dit(), c.etat.get("reponse")))
    c.__dict__["_file_vue"] = {}
    r = dis("arrête le robot")
    ok("arrêter le robot : la maison vide sa file, et c'est dit", (c.etat.get("maison") or {}).get("l") == "robot:rdc:base" and "annulé" in (r.get("sous") or ""), (r, c.etat.get("maison")))
    F.L = []
    robot("docked", depuis=900)
    r = dis("aspire l'entrée quand le robot aura fini")
    ok("il a déjà fini : tout de suite", (c.etat.get("maison") or {}).get("phrase", "").startswith("aspire entree") and not F.L, (r, c.etat.get("maison")))

    print("Les rappels")
    HAIKU.append({"titre": "arroser les plantes", "quand": "2026-12-30T08:00", "autres": ["2026-12-30T18:00"], "jusqu": "2027-01-02T23:59"})
    r = dis("Nouveau rappel matin 8h et soir 18h jusqu'à samedi soir : arroser les plantes")
    ok("deux heures par jour, jusqu'à samedi", r["genre"] == "rappel" and r["regle"] == "FREQ=DAILY;COUNT=4" and r["autres"] == [{"quand": "2026-12-30T18:00", "regle": "FREQ=DAILY;COUNT=4"}] and r["dit"].startswith("tous les jours à 08:00 et 18:00") and c.etat["rappel_voix"]["quand"] == "2026-12-30T08:00", r)
    HAIKU.append({"titre": "sortir le linge", "quand": "2026-12-31T09:00", "autres": ["2027-01-04T09:00"]})
    r = dis("rappelle-moi jeudi et lundi à 9h de sortir le linge")
    L = P.s.lots.lire(r["lot"]) if r.get("lot") else {}
    ok("deux jours séparés : deux rappels, sans rien demander", L and [g["etat"] for g in L["gestes"]] == ["a_faire"] * 2 and P.s.lots.pour_la_porte(r["lot"])["sorte"] == "direct", (r, L))
    HAIKU.append({"titre": "mail du boulot à envoyer", "quand": "2026-12-29T17:30"})
    toit = next(x for x in P.s.base.choses("sujet") if x["titre"] == "Toit")
    z = P.parler("q800", "id", toit["id"], "Rappel pour 17h30 : mail du boulot à envoyer", [], main.maintenant())
    L = P.s.lots.lire(z[0]["lot"]) if z and z[0].get("lot") else {}
    ok("dit depuis un sujet, sans rapport : créé, et pas rangé dedans", L and not L["sujet"] and L["gestes"][0]["etat"] == "a_faire" and not claude and not any(o["l"] == "todo.skynet_suivis" for o in L["plus"]["ops"]), (z, L))
    HAIKU.append({"titre": "relancer le couvreur", "quand": "2026-12-30T10:00", "du_sujet": True})
    z = P.parler("q801", "id", toit["id"], "rappelle-moi demain 10h de relancer le couvreur", [], main.maintenant())
    L = P.s.lots.lire(z[0]["lot"]) if z and z[0].get("lot") else {}
    ok("dit depuis un sujet, et il en parle : rangé dedans", L and L["sujet"] == toit["id"] and any(o["l"] == "todo.skynet_suivis" for o in L["plus"]["ops"]), (z, L))
    HAIKU.append({"titre": "arroser", "quand": "2026-12-30T08:00", "repetition": "tous les jours"})
    z = P.parler("q802", "id", toit["id"], "rappelle-moi tous les jours à 8h d'arroser", [], main.maintenant())
    e = next((x for x in main.lire_json("fil.json", []) if x["id"] == "q802"), {})
    ok("une routine dite depuis un sujet", z and z[0].get("seul") and e.get("regle") == "FREQ=DAILY", (z, e))

    print("Dans une page, sans Claude")
    claude.clear()
    page = lambda t, x=toit: (P.parler("q810", "id", x["id"], t, [], main.maintenant()) or [None])[0]
    tuiles = lambda: [x["titre"] for x in P.ecran.moment.tuiles()]
    P.e.poser([{"sorte": "prete", "titre": "Trois couvreurs", "etat": "valide", "debut": None, "fin": None, "plus": {"genre": "choix", "lignes": ["A", "B"]}}], toit["id"])
    ok("prêt : une tuile", tuiles() == ["Toit"], tuiles())
    ok("« on verra samedi matin »", page("on verra samedi matin")["r"] == "D'accord, je te le remontre samedi à 08:00." and tuiles() == [])
    ok("« plus tard »", page("plus tard")["r"].startswith("D'accord, je le garde ici") and tuiles() == [])
    P.e.poser([{"sorte": "prete", "titre": "Courses", "etat": "valide", "debut": None, "fin": None, "plus": {"genre": "liste", "lignes": ["Pain | 1 | drive | 1"]}}], toit["id"], True)
    ok("« tu as cette liste ? »", len(page("tu as cette liste ?")["prets"]) == 1)
    r = page("tu as mis quoi au 2 ?")
    ok("« tu as mis quoi au 2 ? »", "Samedi 2" in r["r"] and "Appeler Paul" in r["r"], r)
    ok("« tu as gardé les voisins le 3 ? »", page("tu as gardé les voisins le 3 ?")["r"].startswith("Oui, dimanche 3"))
    ok("tout ça sans Claude", not claude, claude)
    for t in ("demain j'appelle Paul", "la liste des couvreurs", "samedi il pleut"):
        try:
            page(t)
            r = "répondu"
        except main.PlafondAtteint:
            r = "Claude"
        ok("un mot de plus, Claude reprend : " + t, r == "Claude")
    ha.L["todo.skynet_rappels"].append(M.i("Support de casserole", "", "2026-12-29T19:00:00+01:00", uid="sp"))
    P.sigs.clear()
    P.t_suivi = 0
    P.suivre()
    sp = next(x for x in P.s.base.choses("rappel") if x["titre"] == "Support de casserole")
    r = page("demain", sp)
    ok("« demain » sur un rappel : son heure à lui", r["r"] == "Je te le rappelle demain à 19:00." and r.get("lot"), r)
    P.e.poser([{"sorte": "prete", "titre": "Deux modèles", "etat": "valide", "debut": None, "fin": None, "plus": {"genre": "choix", "lignes": ["A", "B"]}}], sp["id"], True)
    ok("un choix prêt pour ce rappel a sa tuile", "Support de casserole" in tuiles(), tuiles())
    next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "sp")["status"] = "completed"
    P.sigs.clear()
    P.t_suivi = 0
    P.suivre()
    ok("le rappel coché, la tuile ne revient pas", "Support de casserole" not in tuiles(), tuiles())

    print("La tête")
    G = {"verbe": "ajouter", "sorte": "rappel", "titre": "Appeler Paul", "il_l_a_dit": True}
    TETE.append({"gestes": [dict(G, quand="2026-12-31T09:00")]})
    r = dis("note que je dois appeler Paul jeudi matin")
    ok("refusé : il le dit, jamais « C'est noté »", r["essentiel"].startswith("Rien n'a été noté : un rappel « Appeler Paul » existe déjà") and not str(r.get("lot")).startswith("l"), r)
    rp = next(x for x in P.s.base.choses("rappel") if x["titre"] == "Appeler Paul")
    TETE.append(lambda D: {"decide": False, "reponse": "Le voici : https://www.exemple.fr/p/1", "gestes": [{"verbe": "changer", "ref": next(l.split()[0] for l in D.split("\n") if "Appeler Paul" in l and l.startswith("c")), "titre": "Appeler Paul, plombier", "detail": "https://www.exemple.fr/p/1"}]})
    z = P.parler("q820", "id", rp["id"], "ah oui c'est le plombier, regarde s'il a un site", [], main.maintenant())
    ok("préciser le rappel ouvert ne se demande pas", z[0].get("lot") and not z[0].get("choix") and P.s.lots.pour_la_porte(z[0]["lot"])["sorte"] == "direct", z)
    TETE.append({"termine": ["c1"]})
    r = dis("déjà acheté")
    ok("rien d'écrit : pas de « C'est noté »", r["essentiel"] == "C'est réglé.", r)
    TETE.append({"gestes": [dict(G, titre="Boire", quand=f"2026-12-3{j}T{h}:00") for j in (0, 1) for h in ("08", "18")]})
    r = dis("non c'est plusieurs fois, regarde bien")
    L = P.s.lots.lire(r["lot"]) if r.get("lot") else {}
    ok("la même chose à quatre moments : quatre lignes, aucune refusée", L and [g["etat"] for g in L["gestes"]] == ["a_faire"] * 4, (r, L))
    TETE.append({"ordres": ["rappelle-moi tous les jours à 8h et 18h jusqu'à samedi : arroser les fleurs"]})
    HAIKU.append({"titre": "arroser les fleurs", "quand": "2026-12-30T08:00", "autres": ["2026-12-30T18:00"], "jusqu": "2027-01-02T23:59"})
    r = dis("non c'est une routine, matin et soir jusqu'à samedi")
    ok("une série comprise par la tête : la maison la crée, sous ses mots à lui", r.get("genre") == "rappel" and r["regle"] == "FREQ=DAILY;COUNT=4" and r["question"].startswith("non c'est une routine"), (r, JOURNAL[-6:]))

    print("Confirmer (sa demande du 30/12)")
    import routines

    def passages(t, regle, q, uid):
        return [{"summary": t, "start": {"dateTime": d.isoformat()}, "rrule": regle, "uid": uid} for d in routines.passages(regle, q, q + dt.timedelta(days=380))]
    J = main.maintenant()
    SAM = (J + dt.timedelta(days=(5 - J.weekday()) % 7 + 7)).replace(hour=13, minute=0, second=0, microsecond=0)
    MOI = {"titre": "arroser la plante", "quand": SAM.isoformat()[:16], "repetition": "tout les 14j le samedi"}
    HAIKU.append(dict(MOI))
    ok("créée", c.rappel_voix("q901", "Créé une routine tout les 14j le samedi à 13h : arroser la plante", main.maintenant(), ecrit=True))
    x = next(x for x in main.lire_json("fil.json", []) if x["id"] == "q901")
    ok("la règle : un samedi sur deux", x["regle"] == "FREQ=WEEKLY;INTERVAL=2" and x["dit"] == "un samedi sur deux à 13:00", x)
    ok("Claude lit la fréquence de ce qui a été créé", any("un samedi sur deux à 13:00, première fois le" in y["toi"] for y in reflexion.fil(c, main, main.maintenant())), reflexion.fil(c, main, main.maintenant()))
    CAL[:] = passages("Arroser la plante", "FREQ=WEEKLY;BYDAY=SA", SAM, "k1")  # comme le 30/12 : enregistrée de travers
    r = dis("Ta routine est bien tout les 14j ?")
    ok("enregistrée autrement : « Non », et ce qui est écrit, sans Claude", r["essentiel"] == "Non, c'est enregistré chaque samedi à 13:00" and not claude, (r, JOURNAL[-4:]))
    CAL[:] = passages("Arroser la plante", "FREQ=WEEKLY;INTERVAL=2", SAM, "k1")
    r = dis("Ta routine est bien tout les 14j ?")
    ok("bien enregistrée : « Oui »", r["essentiel"] == "Oui, un samedi sur deux à 13:00" and not claude, r)
    TETE.append({"decide": False, "reponse": "Je ne trouve pas cette routine."})
    r = dis("tu es sûr que la piscine est notée comme je l'ai demandé, chaque dimanche ?")
    ok("introuvable : Claude reprend, l'agenda ne répond pas à côté", r["essentiel"].startswith("Je ne trouve pas") and claude, r)
    PANNE.append(1)
    vu = []
    TETE.append(lambda D: vu.append(D) or {"decide": False, "reponse": "Je ne vois pas sa fréquence."})
    r = dis("Ta routine est bien tout les 14j ?")
    ok("calendrier muet : Claude reprend, rien d'inventé par la maison", vu and r["essentiel"].startswith("Je ne vois pas"), (r, JOURNAL[-4:]))
    PANNE.clear()
    avant = len([x for x in main.lire_json("fil.json", []) if x.get("genre") == "rappel"])
    HAIKU.append(dict(MOI))
    r = c.rappel_voix("q905", "Créé une routine tout les 14j le samedi à 13h : arroser la plante", main.maintenant(), ecrit=True)
    c.question("q905", "Créé une routine tout les 14j le samedi à 13h : arroser la plante", main.maintenant())
    x = next(x for x in main.lire_json("fil.json", []) if x["id"] == "q905")
    ok("déjà là : dit, rien créé", r is False and "existe déjà : un samedi sur deux à 13:00" in x["essentiel"] and avant == len([x for x in main.lire_json("fil.json", []) if x.get("genre") == "rappel"]), x)
    HAIKU.append(dict(MOI, titre="tailler la haie", repetition="tous les samedis pairs"))
    ok("fréquence pas claire : rien n'est créé", c.rappel_voix("q906", "crée une routine tous les samedis pairs : tailler la haie", main.maintenant(), ecrit=True) is False)
    TETE.append({"decide": False, "questions": [{"texte": "Un samedi sur deux, à partir de quand ?", "choix": ["Samedi 9", "Samedi 16"], "compteur": False, "rien": [], "liste": ""}]})
    c.question("q906", "crée une routine tous les samedis pairs : tailler la haie", main.maintenant())
    x = next(x for x in main.lire_json("fil.json", []) if x["id"] == "q906")
    ok("elle est demandée", "à partir de quand" in json.dumps(x, ensure_ascii=False), x)
    HAIKU.append(dict(MOI, titre="tailler la haie", repetition="tous les samedis pairs"))
    ok("dictée : la tête reprend", c.rappel_voix("r907", "rappelle-moi tous les samedis pairs de tailler la haie", main.maintenant()) is None)
    TETE.append({"ordres": ["rappelle-moi tous les samedis pairs : tailler la haie"]})
    HAIKU += [dict(MOI, titre="tailler la haie", repetition="tous les samedis pairs")] * 2
    r = dis("non c'est la haie que je veux, les samedis pairs")
    ok("même la tête la dit mal : rien de « noté », et ça s'arrête", "noté" not in str(r.get("essentiel")).lower().replace("rien n'a été noté", "") and r.get("fait") is None and len(claude) <= 2, (r, claude, JOURNAL[-6:]))
    HAIKU.clear()
    TETE.clear()
    P.s.base.poser({"sorte": "routine", "titre": "Arroser la plante", "etat": "valide", "debut": SAM.isoformat(), "source": "essai", "ref": "zz"})
    V = P.e.dossier("arroser la plante, tu l'as notée comment")[0]
    ok("la tête a la vraie fréquence sous les yeux", "revient un samedi sur deux à 13:00 (écrit au calendrier" in V, V[-900:])
    print(len(RATES), "raté(s)", RATES or "")
