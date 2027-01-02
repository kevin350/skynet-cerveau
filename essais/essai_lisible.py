"""0.76.0 — une énumération est une liste : « j'ai quoi en rappel ce matin ? » par la maison, et la tête. Monde inventé, sans maison ni Claude."""
import contextlib
import datetime as dt
import io
import os
import tempfile
import types
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, i, ok

import repond
from socle import Socle

N = dt.datetime(2026, 12, 31, 9, 15, tzinfo=PARIS)
z = lambda h, j="2026-12-31": f"{j}T{h}:00+01:00"
R = [i("Arroser les plantes", "[routine] 2026-12-31T06:00", z("06:00"), uid="v"), i("! Garage Martin : vérifier le devis, sinon rappeler lundi matin", "", z("08:00"), uid="a"), i("Inscription piscine", "", z("08:00"), uid="b"),
     i("Tri du courrier", "", z("08:00"), uid="c"), i("Graisser les gonds", "", z("08:00"), uid="d"), i("Rangement du garage : la suite", "", z("08:00"), uid="e"), i("Prévoir de mettre les rideaux", "", z("10:00"), uid="f"),
     i("Relever le compteur", "[routine] 2026-12-31T12:00", z("12:00"), uid="g"), i("Sortir le chien", "[routine] 2026-12-31T19:00", z("19:00"), uid="h"), i("Appeler Paul", "", z("09:00", "2027-01-02"), uid="k")]
ha = M.maison(**{"todo.skynet_rappels": R, "todo.skynet_suivis": [], "todo.skynet_carnet": [], "todo.skynet_colis": [], "todo.skynet_mails": [], "todo.skynet_demandes": []})
S = Socle(ha, tempfile.mkdtemp(), None, "Lui", {}, lambda: N)
S.maison.suivre(S.registre, S.savoirs)
c = NS(pont=NS(actif=lambda: True, s=S, v=contextlib.nullcontext(), suivre=lambda: None, garde=lambda: []), etat={"echanges": []}, affaires=NS(d={}), savoir=NS(table=lambda: {}), lire_agenda=lambda n, frais=True: None, mes_demandes=lambda: [])
L = repond.Local(c, lambda *a: ok("aucune erreur", False, a))
q = lambda t: L.repondre(t, N, True)

print("La maison répond, en liste")
r = q("Non je veux dire j'ai quoi en rappel ce matin ?")
ok("le compte, et ce qui est en retard", r and r["essentiel"] == "Ce matin : 6 rappels, dont 5 en retard", r and r["essentiel"])
J = r["jours"][0]["lignes"]
ok("une chose par ligne, titres courts, à l'heure", [(x["heure"], x["quoi"]) for x in J if not x.get("routine")] == [("08:00", "Garage Martin"), ("08:00", "Inscription piscine"), ("08:00", "Tri du courrier"), ("08:00", "Graisser les gonds"), ("08:00", "Rangement du garage : la suite"), ("10:00", "Mettre les rideaux")], J)
ok("les routines à part, midi et soir non", [x["quoi"] for x in J if x.get("routine")] == ["Arroser les plantes"], J)
ok("chaque ligne ouvre son rappel, et un bouton les ouvre tous", all(x["cible"] for x in J) and r["bouton"] == "Ouvrir mes rappels" and r["action"]["type"] == "ouvrir_rappels", r)
for t in ("j'ai quoi en rappel ce matin", "j'ai quoi comme rappels ce matin ?", "mes rappels ce matin", "mes rappels de ce matin.", "je dois faire quoi ce matin", "c'est quoi mes rappels ce matin", "je voulais dire j'ai quoi dans mes rappels ce matin"):
    x = q(t)
    ok(t, isinstance(x, dict) and x["essentiel"].startswith("Ce matin : 6 ") and x.get("jours"), x)
ok("samedi matin : pas de « en retard »", q("j'ai quoi samedi matin")["essentiel"] == "Après-demain matin : 1 chose", q("j'ai quoi samedi matin"))
ok("une venue, sans rappel : pas de bouton", q("j'ai quoi dimanche matin")["jours"][0]["lignes"][0]["quoi"] == "On reçoit les voisins" and not q("j'ai quoi dimanche matin")["bouton"], q("j'ai quoi dimanche matin"))
ok("rien de noté", q("j'ai quoi vendredi matin")["essentiel"] == "Demain matin : rien de noté" and not q("j'ai quoi vendredi matin")["bouton"], q("j'ai quoi vendredi matin"))
ok("ce soir, aujourd'hui, demain : le programme d'avant", [isinstance(q(f"j'ai quoi en rappel {t}"), str) for t in ("ce soir", "aujourd'hui", "demain")] == [True] * 3, [q(f"j'ai quoi en rappel {t}") for t in ("ce soir", "aujourd'hui", "demain")])
for t in ("mets un rappel ce matin", "rappelle-moi ce matin d'appeler Paul", "non je veux dire samedi"):
    ok("pas pour elle : " + t, not isinstance(q(t), dict) or not q(t).get("jours"), q(t))

print("La tête : trois choses ou plus, une liste")
T = types.ModuleType("tete")
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "essai_tete.py"), encoding="utf-8") as f, contextlib.redirect_stdout(io.StringIO()):
    exec(compile(f.read().split('print("À blanc, et coupée")')[0], "essai_tete.py", "exec"), T.__dict__)
ref = next(x for x in T.P.s.base.choses("rappel"))
T.P.d["attend"] = {}
T.rendre.clear()
T.rendre.append(lambda D: {"sujet": "", "decide": False, "reponse": "3 choses ce matin, 2 en retard.", "lignes": [{"quoi": "garage Martin", "quand": "2027-01-02T08:00", "ref": ""}, {"quoi": "Les gonds", "quand": "", "ref": ""}, {"quoi": "Les gonds", "quand": "", "ref": ""}, {"quoi": "Rideaux", "quand": "2026-12-28T10:00", "ref": ""}]})
r = T.dire("on regarde ensemble ce que j'ai")
ok("le titre d'un côté, les lignes de l'autre, sans double", r["essentiel"] == "3 choses ce matin, 2 en retard." and [(x["date"], x["heure"], x["quoi"]) for x in r["lignes"]] == [("2027-01-02", "08:00", "Garage Martin"), ("", "", "Les gonds"), ("2026-12-28", "10:00", "Rideaux")], r)
ok("dit à la voix, en court", r["texte_court"] == "3 choses ce matin, 2 en retard. Garage Martin, Les gonds, Rideaux.", r["texte_court"])
e = T.P.ecran.echange(T.P.e.s.echanges(None)[-1], True)
ok("dans un sujet aussi : les mêmes lignes, l'heure dite", [(x["quoi"], x.get("quand", "")) for x in e["lignes"]] == [("Garage Martin", "samedi 2/01 08:00"), ("Les gonds", ""), ("Rideaux", "aujourd'hui 10:00")], e)
ok("il s'en souvient à la question d'après", "Rideaux" in T.P.e.s.echanges(None)[-1]["toi"])
T.rendre.append({"sujet": "", "decide": False, "reponse": "Oui, à 8 h."})
r = T.dire("c'est bien à 8 h ?")
ok("une réponse courte ne change pas", r["essentiel"] == "Oui, à 8 h." and r["lignes"] == [] and r["texte_court"] == "Oui, à 8 h.", r)
print(f"\n{len(M.RATES)} raté(s)", M.RATES or "")
raise SystemExit(bool(M.RATES))
