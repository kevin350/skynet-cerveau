"""0.70.0 : tout est un sujet. Un mail, un rappel n'ont pas leur échange à eux : ils sont attachés à un sujet, et c'est là qu'il parle. Le vrai cerveau, un monde inventé."""
import datetime as dt

import essai_question as Q
from essai_question import HAIKU, M, P, RATES, T0, TETE, claude, ha, main, ok

E, B = P.ecran, P.s.base
MAIL = lambda uid, de, titre, bref: M.i("Commandé : " + titre, {"de": de, "titre": titre, "bref": bref, "recu": "29/12 10:15", "tas": "info", "uid": "9" + uid}, uid=uid)
ha.L["todo.skynet_mails"] += [MAIL("mf", "Boutique", "Filtre commandé", "Un filtre, livré entre le 9 et le 11 janvier."), MAIL("mg", "Mairie", "Dossier reçu", "Le dossier est complet.")]
ha.L["todo.skynet_rappels"] += [M.i("Poser mes congés", "", "2027-01-13T12:00:00+01:00", uid="rc"), M.i("Rendre le livre", "", "2027-01-05T18:00:00+01:00", uid="rl"), M.i("Laver le filtre", "[routine] 2027-01-01T12:00", "2027-01-01T12:00:00+01:00", uid="rr")]
P.sigs.clear()
P.t_suivi = 0
P.suivre()
k = [0]
G = lambda: ha.capteurs[main.pont.ecran.PAGES]
T = lambda: ha.capteurs[main.pont.ecran.TUILES]


def ouvre(u):
    k[0] += 1
    E.message(f"qo{k[0]}", {"f": "page", "i": u})
    return G()["pages"].get(G()["ouverte"])


def dire(u, t, e=None, q=None):
    k[0] += 1
    q = q or f"q9{k[0]:02d}"
    claude.clear()
    E.dire(q, dict({"f": "dire", "i": u, "q": t}, **({"e": e} if e else {})), main.maintenant())
    P.tour()
    E.publier()
    return next((x for x in G()["echanges"].values() if x.get("id") == q), {})


def ecrire():
    """La maison écrit ce que la porte montre, puis Skynet relit."""
    p = ha.capteurs["sensor.skynet_cerveau_lot"]
    r = ha.porte(p["lot"], p["empreinte"], p["sorte"] != "oui")
    P.t_suivi = 0
    P.tour()
    E.publier()
    return r


def fait(x):
    """Écrit, relu : l'échange tel qu'il le voit alors."""
    ecrire()
    return next((y for y in G()["echanges"].values() if y.get("id") == x.get("id")), {})


print("Un mail")
n0 = len(B.choses("sujet", None))
p = ouvre("mf")
ok("ouvert : le mail est attaché, aucun sujet n'est créé pour ça", p and p["at"]["s"] == "mail" and p["at"]["u"] == "mf" and "9 et le 11" in p["at"]["d"] and G()["dem"] == "mf" and len(B.choses("sujet", None)) == n0, p)
HAIKU.append({"titre": "changer le filtre", "quand": "2027-01-23T10:00", "du_sujet": True})
x = dire("mf", "rappelle-moi le 23 janvier à 10h de changer le filtre")
s = B.chose(G()["ouverte"])
ok("il en parle : un sujet est né, le mail y est attaché, la page ouverte est la sienne", s["sorte"] == "sujet" and s["titre"] == "Filtre commandé" and G()["dem"] == "mf" and G()["pages"][s["id"]]["at"]["u"] == "mf" and x.get("lui", "").startswith("rappelle-moi"), (s, x, Q.JOURNAL[-6:]))
ok("le rappel s'écrit", ecrire() == "ok" and any("changer le filtre" in i["summary"].lower() for i in ha.L["todo.skynet_rappels"]))
ok("et il est dans ce sujet", any(m["s"] == "rappel" and "filtre" in m["t"].lower() for m in G()["pages"][s["id"]]["M"]), G()["pages"][s["id"]]["M"])
recu = []
TETE.append(lambda D: recu.append(D) or {"reponse": "Entre le 9 et le 11 janvier.", "decide": False})
x = dire("mf", "il arrive quand ?")
ok("une question sur ce mail : Claude sait quel mail il a sous les yeux", x["reponse"] == "Entre le 9 et le 11 janvier." and "Il a cette page ouverte" in recu[0] and "Filtre commandé" in recu[0].split("Il a cette page ouverte")[1][:300], (x, recu[0][:900] if recu else ""))
ok("les deux échanges sont dans la même conversation", len(G()["pages"][s["id"]]["conv"]) == 2, G()["pages"][s["id"]])
ok("un seul sujet, visible dans « Mes sujets »", len(B.choses("sujet", None)) == n0 + 1 and any(y["r"] == s["id"] for y in T()["sujets"]), T()["sujets"])
ok("rouvrir le mail ramène à la même conversation", ouvre("mf")["r"] == s["id"] and len(G()["pages"][s["id"]]["conv"]) == 2)

print("Un rappel")
x = fait(dire("rc", "décale-le à lundi 11 janvier"))
s2 = B.chose(G()["ouverte"]) if G()["ouverte"] != s["id"] else B.par_ref("entrer", "s/rappels/rc")
ok("« décale-le à lundi 11 » : son heure à lui, sans Claude", "12:00" in x.get("reponse", "") and not claude and next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "rc")["due"].startswith("2027-01-11T12:00"), (x, claude))
p = ouvre("rc")
ok("sa page est un sujet, le rappel attaché", p["r"] == s2["id"] and p["at"]["u"] == "rc" and p["at"]["s"] == "rappel" and p["t"] == "Poser mes congés", p)
x = fait(dire("rc", "mercredi 13 à 9h"))
ok("la date toute seule", "09:00" in x.get("reponse", "") and not claude, (x, claude))
x = fait(dire(s2["id"], "c'est fait"))
ok("« c'est fait », dit plus tard depuis « Mes sujets »", x.get("reponse") == "C'est coché." and not claude and next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "rc")["status"] == "completed", (x, claude))
x = dire("rr", "coche-le")
ok("une routine se coche aussi", not claude and ecrire() == "ok" and next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "rr")["status"] == "completed", (x, claude))

print("Un rappel qui est déjà dans un sujet")
toit = next(c for c in B.choses("sujet") if c["titre"] == "Toit")
p = ouvre("rp")
ok("sa page est celle du sujet, avec ce rappel sous les yeux", p["r"] == toit["id"] and p["at"]["u"] == "rp", p)
x = dire("rp", "décale-le à demain", e="rp")
ok("« décale-le » porte sur lui, la conversation est celle du sujet", not claude and B.par_ref("entrer", "s/rappels/rp") is None and any(y.get("id") == x.get("id") for y in G()["echanges"].values()) and ecrire() == "ok" and next(i for i in ha.L["todo.skynet_rappels"] if i["uid"] == "rp")["due"].startswith("2026-12-30T09:00"), (x, claude))

print("Ce qu'il portait déjà, et la fin")
rl = B.par_ref("rappels", "rl")
P.e.poser([{"sorte": "prete", "titre": "Le message pour la bibliothèque", "etat": "valide", "debut": None, "fin": None, "plus": {"genre": "texte", "lignes": ["Bonjour"]}}], rl["id"], True)
P.e.s.dire("c'est où ?", "À la bibliothèque.", rl["id"], rl["id"], {"id": "qv", "reponse": "À la bibliothèque."})
TETE.append({"reponse": "D'accord.", "decide": False})
dire("rl", "je passerai en voiture")
p = G()["pages"][G()["ouverte"]] if G()["dem"] == "rl" else ouvre("rl")
ok("la chose prête et l'échange d'avant le suivent", any(m.get("g") == "texte" for m in p["M"]) and len(p["conv"]) == 2, p)
n1 = len(B.choses("sujet", None))
TETE.append({"reponse": "Rien à faire.", "decide": False})
dire("mg", "ESSAI rien", q="qx77")
ok("un contrôle ne crée aucun sujet", len(B.choses("sujet", None)) == n1)
E.refermer()
ok("rien ne se ferme le jour même", B.chose(s2["id"])["etat"] == "valide")
Q.N[0] += dt.timedelta(days=2)
E.refermer()
ok("deux jours après, tout est réglé : il se ferme seul ; ce qui a encore un rappel reste", B.chose(s2["id"])["etat"] == "fait" and B.chose(s["id"])["etat"] == "valide", (B.chose(s2["id"])["etat"], B.chose(s["id"])["etat"]))
TETE.append({"reponse": "C'était le 13.", "decide": False})
dire("rc", "je les avais posés quand ?")
ok("il en reparle : le même sujet se rouvre, avec sa conversation", B.chose(s2["id"])["etat"] == "valide" and len(P.e.s.echanges(s2["id"], 20)) == 4)

ha.L["todo.skynet_suivis"].append(M.i("Sujet : Dossier de la mairie", {"k": "suj", "e": "on", "n": "Dossier de la mairie", "ra": [], "rt": {}, "ml": [], "li": []}, uid="sd"))
TETE.append({"reponse": "Rien à faire pour l'instant.", "decide": False})
dire("mg", "je dois faire quelque chose ?")
s3 = B.par_ref("entrer", "s/mails/mg")
import json  # noqa: E402
x = next(i for i in ha.L["todo.skynet_suivis"] if i["uid"] == "sd")
x["description"] = json.dumps(dict(json.loads(x["description"]), ml=["mg"]), ensure_ascii=False)
ha.bouge("todo.skynet_suivis")
P.sigs.clear()
P.t_suivi = 0
P.suivre()
E.rejoindre()
sd = next(c for c in B.choses("sujet") if c["titre"] == "Dossier de la mairie")
ok("le mail est rangé ensuite dans un vrai sujet : la conversation l'y suit", B.chose(s3["id"])["etat"] == "remplace" and ouvre("mg")["r"] == sd["id"] and len(P.e.s.echanges(sd["id"], 20)) == 1 and not any(y["r"] == s3["id"] for y in T()["sujets"]), (B.chose(s3["id"])["etat"], ouvre("mg")))

print(len(RATES), "raté(s)", RATES or "")
