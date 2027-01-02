"""Changer une routine en le disant : comprendre, viser la bonne, calculer la série, demander dans le doute, annuler. Puis le vrai cerveau, de bout en bout. Monde inventé."""
import datetime as dt
import json

import essai_question as Q
from essais_monde import PARIS, RATES, ok

import changer  # noqa: E402
import main  # noqa: E402
import revient  # noqa: E402
import routines  # noqa: E402

N = dt.datetime(2026, 12, 30, 13, 5, tzinfo=PARIS)
H = lambda j, h, m=1, a=2027, mn=0: dt.datetime(a, m, j, h, mn, tzinfo=PARIS)


def serie(t, rg, q, uid, desc="", n=N):
    return [{"summary": t, "start": {"dateTime": d.isoformat()}, "rrule": rg, "uid": uid, "description": desc} for d in routines.passages(rg, q, n + dt.timedelta(days=400)) if d >= n]


DEUX, QUATRE = "FREQ=WEEKLY;INTERVAL=2", "FREQ=WEEKLY;INTERVAL=4"
E = (serie("Arroser sapin en pot", DEUX, H(9, 13), "sap") + serie("Budget", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA", H(30, 19, 12, 2026), "bud") + serie("Loyer du box", "FREQ=MONTHLY", H(1, 12), "loy") + serie("Tourner le matelas", QUATRE, H(2, 8), "mat")
     + serie("Poubelle verte", "FREQ=WEEKLY", H(3, 17), "pou") + serie("Robot du jardin", "FREQ=WEEKLY;BYDAY=TH,FR,SA", H(1, 12, 4), "jar") + serie("Gélules", "FREQ=DAILY", H(31, 8, 12, 2026), "g1") + serie("Gélules", "FREQ=DAILY", H(30, 18, 12, 2026), "g2")
     + serie("Nettoyer la hotte", QUATRE, H(23, 7), "hot") + serie("Nettoyer le grille-pain", QUATRE, H(2, 12), "gri") + serie("Cartable", "FREQ=WEEKLY;BYDAY=MO,TU,TH,FR", H(31, 6, 12, 2026), "car", "[hors vacances]") + serie("Vinaigre", "FREQ=WEEKLY", H(1, 7), "vin")
     + serie("Cure", "FREQ=DAILY;COUNT=5", H(31, 9, 12, 2026), "cur")[:5] + [{"summary": "Bloc du toit", "start": {"dateTime": H(17, 13, 7).isoformat()}, "rrule": "FREQ=YEARLY;BYDAY=3SA;BYMONTH=7", "uid": "blo"}])
C = revient.lire(E, PARIS, [{"summary": "Vinaigre", "description": "[routine] 2027-01-01T07:00"}])
LI = [{"uid": "l" + t[:3], "titre": t, "quand": q, "routine": True} for t, q in (("Arroser sapin en pot", H(9, 13)), ("Budget", H(30, 19, 12, 2026)), ("Tourner le matelas", H(16, 8)), ("Cartable", H(4, 6)), ("Vinaigre", H(8, 7)))]
FIL = [{"id": "q1", "genre": "rappel", "essentiel": "Arroser sapin en pot", "le": "2026-12-30T13:03:00+01:00", "question": "x"}]


def dit(t, fil=(), ouvert="", li=LI):
    d = changer.comprendre(t, ouvert)
    return changer.repondre(d, C, li, list(fil), N) if d else None


def ch(r):
    return [(x["uid"], x.get("vers"), x.get("rg2")) for x in (r or {}).get("rappels", {}).get("ch", [])]


if __name__ == "__main__":
    print("Ce qu'il dit, ce qui sera écrit")
    for t, u, v, rg in (("passe l'arrosage du sapin à toutes les 3 semaines", "sap", "2027-01-09T13:00", "FREQ=WEEKLY;INTERVAL=3"), ("Tu peux passer l'arrosage du sapin toutes les 3 semaines ?", "sap", "2027-01-09T13:00", "FREQ=WEEKLY;INTERVAL=3"),
                        ("change la routine arroser sapin en pot tous les samedis", "sap", "2027-01-02T13:00", "FREQ=WEEKLY;BYDAY=SA"), ("mets la routine de l'arrosage du sapin à 18h", "sap", "2027-01-09T18:00", DEUX), ("passe l'arrosage du sapin au dimanche", "sap", "2027-01-10T13:00", DEUX),
                        ("passe la routine du sapin au vendredi à 9h30", "sap", "2027-01-08T09:30", DEUX), ("change la routine du sapin à toutes les 2 semaines à partir du 16 janvier", "sap", "2027-01-16T13:00", DEUX), ("la routine budget c'est tous les lundis à 18h maintenant", "bud", "2027-01-04T18:00", "FREQ=WEEKLY;BYDAY=MO"),
                        ("change la routine budget à 20:30", "bud", "2026-12-30T20:30", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA"), ("change la routine budget à 8h", "bud", "2026-12-31T08:00", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA"), ("change la routine loyer au 5", "loy", "2027-01-05T12:00", "FREQ=MONTHLY"),
                        ("passe le loyer le 5 de chaque mois", "loy", "2027-01-05T12:00", "FREQ=MONTHLY"), ("passe le matelas à toutes les 6 semaines", "mat", "2027-01-16T08:00", "FREQ=WEEKLY;INTERVAL=6"), ("change l'heure de la routine matelas à 9h", "mat", "2027-01-02T09:00", QUATRE),
                        ("passe la routine du robot du jardin à tous les jours", "jar", "2027-04-01T12:00", "FREQ=DAILY"), ("enlève le mercredi à la routine budget", "bud", "2026-12-31T19:00", "FREQ=WEEKLY;BYDAY=MO,TU,TH,FR,SA"), ("ajoute le dimanche à la routine budget", "bud", "2026-12-30T19:00", "FREQ=DAILY"),
                        ("change la routine bloc du toit à 10h", "blo", "2027-07-17T10:00", "FREQ=YEARLY;BYDAY=3SA;BYMONTH=7"), ("mets l'arrosage du sapin en pause jusqu'au 15 février", "sap", "2027-02-20T13:00", DEUX), ("suspends la routine budget pendant 2 semaines", "bud", "2027-01-13T19:00", "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA"),
                        ("passe le vinaigre tous les lundis et jeudis à 9h au lieu de tous les vendredis", "vin", "2027-01-04T09:00", "FREQ=WEEKLY;BYDAY=MO,TH"), ("change la routine cure à 10h", "cur", "2026-12-31T10:00", "FREQ=DAILY;COUNT=5"), ("Change la routine « Gélules » de 08:00 : à 09:00", "g1", "2026-12-31T09:00", "FREQ=DAILY")):
        r = dit(t)
        ok(t, ch(r) == [(u, v, rg)], (ch(r), (r or {}).get("texte")))
    r = dit("passe l'arrosage du sapin à toutes les 3 semaines")
    ok("l'avant, l'après et les prochaines fois", r["texte"] == "Arroser sapin en pot : un samedi toutes les 3 semaines à 13:00. Avant : un samedi sur deux à 13:00. Prochaines fois : samedi 9, samedi 30 janvier, samedi 20 février.", r["texte"])
    ok("la date affichée d'un rappel déplacé garde son jour", dit("change la routine matelas à 9h")["rappels"]["lignes"] == [{"uid": "lTou", "due": "2027-01-16T09:00"}], dit("change la routine matelas à 9h")["rappels"]["lignes"])
    ok("hors vacances : le rappel ne revient pas pendant les vacances", dit("change la routine cartable à 7h")["rappels"]["lignes"] == [{"uid": "lCar", "due": "2027-01-04T07:00"}])
    T = [dict(LI[1], quand=H(29, 19, 12, 2026))]
    ok("en retard : il reste à faire, rien ne le décale", dit("change la routine budget tous les lundis", li=T)["rappels"]["lignes"] == [])
    r = dit("mets en pause la routine gélules jusqu'au 10 janvier")
    ok("deux heures par jour : les deux en pause", sorted(ch(r)) == [("g1", "2027-01-10T08:00", "FREQ=DAILY"), ("g2", "2027-01-10T18:00", "FREQ=DAILY")], ch(r))
    r = dit("renomme la routine budget en Faire les comptes")
    ok("renommer garde le rythme et ses majuscules", r["rappels"]["neuf"] == "Faire les comptes" and ch(r)[0][2] == "FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR,SA", r)
    r = dit("arrête pour de bon la routine sapin")
    ok("arrêter", ch(r) == [("sap", None, None)] and r["rappels"]["lignes"] == [{"uid": "lArr", "due": ""}], r)
    pause = dict(C, **revient.lire(serie("Arroser sapin en pot", DEUX, H(20, 13, 2), "sap"), PARIS))
    r = changer.repondre(changer.comprendre("reprends la routine sapin"), pause, [], [], N)
    ok("reprendre : le même rythme, dès que possible", ch(r) == [("sap", "2027-01-09T13:00", DEUX)], r)

    print("Juste après, ou depuis la routine ouverte")
    ok("« plutôt toutes les 3 semaines »", ch(dit("plutôt toutes les 3 semaines", FIL)) == [("sap", "2027-01-09T13:00", "FREQ=WEEKLY;INTERVAL=3")])
    ok("« change-la tous les dimanches à 10h »", ch(dit("change-la tous les dimanches à 10h", FIL)) == [("sap", "2027-01-03T10:00", "FREQ=WEEKLY;BYDAY=SU")])
    ok("la page ouverte", ch(dit("toutes les 2 semaines le lundi", ouvert="Budget")) == [("bud", "2027-01-04T19:00", DEUX)], ch(dit("toutes les 2 semaines le lundi", ouvert="Budget")))
    ok("le rappel ouvert", ch(dit("À propos du rappel « Budget » : passe-la à tous les lundis")) == [("bud", "2027-01-04T19:00", "FREQ=WEEKLY;BYDAY=MO")])
    ok("personne n'en parlait : pas deviné", dit("change-la tous les dimanches") is None)

    print("Dans le doute, une question ; rien ne change")
    for t, q, k in (("mets l'arrosage du sapin à 18h", "toutes les fois", 2), ("passe l'arrosage du sapin à dimanche", "toutes les fois", 2), ("change la routine nettoyer tous les dimanches", "Laquelle", 2), ("change la routine gélules à 9h", "plusieurs heures", 2), ("arrête la routine sapin", "pour de bon", 1), ("supprime la routine budget", "pour de bon", 1),
                    ("mets en pause l'arrosage du sapin", "jusqu'à quand", 3), ("change la routine sapin tous les 14 trucs", "tous les combien", 0), ("change la routine budget au 5", "nouveau rythme", 0), ("change la routine sapin tous les samedis sauf en août", "tous les combien", 0)):
        r = dit(t)
        ok(t, r and q in r["essentiel"] and not r.get("rappels") and len((r.get("maison") or {}).get("choix") or []) == k, r)
        for x in (r.get("maison") or {}).get("choix") or [] if r else []:
            y = changer.comprendre(x["phrase"])
            ok("   le bouton « " + x["nom"] + " » se comprend", x["nom"].startswith("La prochaine") and not y or y and changer.repondre(y, C, LI, [], N), x)
    ok("une autre s'appelle déjà comme ça", "déjà" in dit("renomme la routine sapin en Budget")["essentiel"])
    ok("un nom dont la maison se sert reste", "Je garde le nom" in dit("renomme la routine poubelle verte en Bac")["essentiel"])
    ok("déjà le cas", dit("change la routine sapin tous les 14 jours")["essentiel"].startswith("C'est déjà le cas"))
    ok("pas en pause", dit("reprends la routine budget")["essentiel"] == "Budget n'est pas en pause")
    ok("nom exact inconnu : dit", dit("Change la routine « Piscine » : tous les lundis")["essentiel"] == "Je ne trouve pas la routine « Piscine »")

    print("Ce qui n'est pas pour elle")
    for t in ("mets le réveil à 7h tous les jours", "mets le chauffage à 21 tous les jours", "arrête le robot", "éteins la télé tous les soirs à 22h", "rappelle-moi tous les lundis à 8h de sortir le bac", "décale la routine sapin à demain", "décale l'arrosage du sapin à dimanche", "passe la route à Lyon", "change la musique", "mets du lait tous les samedis",
              "crée une routine tous les lundis à 9h : ranger", "la routine sapin est bien tous les 14 jours ?", "on mange quoi samedi", "enlève le bacon", "annule", "mets la télé en pause", "reprends la musique", "arrête la musique", "supprime le sujet toit", "renomme le sujet toit en Toiture", "ajoute du lait", "mets le volume à 10", "quelles routines j'ai ?",
              "change la routine sapin juste demain", "passe l'aspirateur tous les jours à 9h", "fais les courses samedi", "mets les volets en pause jusqu'à demain", "arrête de me parler du sapin"):
        ok(t, dit(t) is None or t.startswith("arrête de") and not dit(t).get("rappels"), dit(t))

    print("Le vrai cerveau")
    c, dis = Q.c, Q.dis
    n = main.maintenant()
    SAM = n.replace(hour=13, minute=0, second=0, microsecond=0) + dt.timedelta(days=(5 - n.weekday()) % 7 or 7)
    cal = lambda t, rg, q, uid: serie(t, rg, q, uid, n=n)
    Q.CAL[:] = cal("Arroser la plante", "FREQ=WEEKLY;INTERVAL=2", SAM, "k1") + cal("Budget", "FREQ=DAILY", SAM, "k2")
    r = dis("passe l'arrosage de la plante à toutes les 3 semaines")
    ok("calculé sans Claude, l'écran l'écrira", (r.get("rappels") or {}).get("type") == "routine" and r["rappels"]["ch"][0]["rg2"] == "FREQ=WEEKLY;INTERVAL=3" and not Q.claude and not r.get("fait"), r)
    ok("rien n'est dit fait avant d'être relu", "fait" not in r["essentiel"].lower(), r["essentiel"])
    r = dis("annule")
    ok("pas encore écrit : « annule » n'invente rien", (r.get("rappels") or {}).get("type") != "routine", r)
    r = dis("passe l'arrosage de la plante à toutes les 3 semaines")
    c.marquer_fil(r["id"], fait="Routine changée")
    c.routine_ecrite(r["id"], "Routine changée")
    a = dis("annule")
    ok("« annule » juste après", a.get("rappels") == {"type": "routine", "g": "annule", "de": r["id"], "titre": "Arroser la plante", "nom": "Arroser la plante", "ap": "un samedi sur deux à 13:00"}, a)
    r = dis("mets l'arrosage de la plante à 18h")
    ok("une question, deux boutons", [x["nom"] for x in r["maison"]["choix"]] == ["Toutes les fois", "La prochaine seulement"], r)
    r = dis("toutes les fois")
    ok("sa réponse, en mots", (r.get("rappels") or {}).get("ch", [{}])[0].get("vers", "")[11:] == "18:00", r)
    r = dis("arrête la routine budget")
    r = dis("il fait combien dehors")
    r = dis("oui")
    ok("« oui » après autre chose n'arrête rien", not r.get("rappels"), r)
    dis("arrête la routine budget")
    r = dis("oui")
    ok("« oui » juste après : arrêtée", (r.get("rappels") or {}).get("g") == "arret", r)
    dis("mets en pause la routine budget")
    r = dis("un mois")
    ok("« un mois »", (r.get("rappels") or {}).get("g") == "pause", r)
    dis("mets en pause la routine budget")
    r = dis("jusqu'au 1er mars")
    ok("« jusqu'au 1er mars »", (r.get("rappels") or {}).get("g") == "pause" and r["rappels"]["ch"][0]["vers"].startswith("2027-03-01"), r)
    dis("change la routine budget tous les 14 trucs")
    r = dis("toutes les 2 semaines")
    ok("le rythme redit", (r.get("rappels") or {}).get("ch", [{}])[0].get("rg2") == DEUX, r)
    dis("change la routine budget tous les 14 trucs")
    Q.robot("docked", depuis=900)
    r = dis("aspire le salon")
    ok("il passe à autre chose : l'ordre part", not r.get("rappels"), r)
    Q.TETE.append({"ordres": ["Change la routine « Arroser la plante » : tous les lundis à 9h"]})
    r = dis("la plante, je préfère m'en occuper le lundi en début de matinée, chaque semaine")
    ok("dit autrement : Claude le traduit, la maison calcule", len(Q.claude) == 1 and (r.get("rappels") or {}).get("ch", [{}])[0].get("rg2") == "FREQ=WEEKLY;BYDAY=MO", (r, Q.claude, Q.JOURNAL[-6:]))
    Q.PANNE.append(1)
    r = dis("change la routine budget tous les lundis")
    ok("calendrier muet : dit, rien ne change", "Je n'arrive pas à lire" in r["essentiel"] and not r.get("rappels"), r)
    Q.PANNE.clear()
    avant = len(main.lire_json("fil.json", []))
    c.question("qx9", "ESSAI change la routine budget tous les lundis", main.maintenant())
    ok("contrôle à blanc : rien à écrire", c.etat["reponse"]["essentiel"].startswith("Essai : Budget") and not c.etat["reponse"].get("rappels"), c.etat["reponse"])
    MOI = {"titre": "arroser la plante", "quand": SAM.strftime("%Y-%m-%dT%H:%M"), "repetition": "tous les samedis"}
    Q.HAIKU.append(dict(MOI))
    r = dis("rappelle-moi tous les samedis à 13h d'arroser la plante")
    ok("même nom, autre rythme : pas de deuxième série dans son dos", "existe déjà" in r["essentiel"] and [x["mot"] for x in r["maison"]["choix"]] == ["Changer", "Ajouter"] and not r.get("regle"), r)
    r2 = dis(r["maison"]["choix"][0]["phrase"])
    ok("« La passer à… »", (r2.get("rappels") or {}).get("ch", [{}])[0].get("rg2") == "FREQ=WEEKLY;BYDAY=SA", r2)
    Q.HAIKU.append(dict(MOI))
    r2 = dis(r["maison"]["choix"][1]["phrase"])
    ok("« En ajouter une deuxième »", r2.get("genre") == "rappel" and r2.get("regle") == "FREQ=WEEKLY;BYDAY=SA", r2)

    print("Depuis une page")
    P = Q.P
    P.s.base.poser({"sorte": "routine", "titre": "Arroser la plante", "etat": "valide", "debut": SAM.isoformat(), "source": "essai", "ref": "zr"})
    x = next(y for y in P.s.base.choses("routine") if y["titre"] == "Arroser la plante")
    P.ecran.dire("q950", {"i": x["id"], "q": "passe-la à toutes les 3 semaines"}, main.maintenant())
    f = next((y for y in main.lire_json("fil.json", []) if y["id"] == "q950"), {})
    der = lambda: P.ecran.echange(P.e.s.echanges(P.e.s.tete(x["id"])["id"])[-1])  # la conversation se tient dans son sujet
    e = der()
    ok("la routine ouverte : l'échange et la page le disent, une seule fois", (f.get("rappels") or {}).get("type") == "routine" and "toutes les 3 semaines" in e.get("reponse", "") and len([y for y in main.lire_json("fil.json", []) if y["id"].startswith("q950")]) == 1, (f, e))
    c.marquer_fil("q950", fait="Routine changée")
    c.routine_ecrite("q950", "Routine changée")
    e = der()
    ok("écrit et relu : la page le dit", "Fait, relu au calendrier" in e["reponse"], e)
    P.ecran.dire("q951", {"i": x["id"], "q": "mets-la à 18h"}, main.maintenant())
    e = der()
    ok("la question et ses choix dans la page", [z["choix"] for z in e.get("questions") or []] == [["Toutes les fois", "La prochaine seulement"]], e)
    P.ecran.dire("q952", {"i": x["id"], "q": "À propos de tes questions : Toutes les fois", "v": "Toutes les fois"}, main.maintenant())
    f = next((y for y in main.lire_json("fil.json", []) if y["id"] == "q952"), {})
    ok("touchée : elle change", (f.get("rappels") or {}).get("ch", [{}])[0].get("vers", "")[11:] == "18:00", (f, Q.JOURNAL[-4:]))
    print(len(RATES), "raté(s)", RATES or "")
