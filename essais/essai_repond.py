"""La base répond (repond.py), sur un monde inventé : ce qui doit avoir une réponse, ce qui doit rester à Claude, ce qui s'écrit."""
import datetime as dt
import tempfile
from types import SimpleNamespace as NS

import essais_monde as M
from essais_monde import PARIS, i, ok

import agenda
import repond
from socle import Socle

R0 = [i("Appeler Paul pour le toit", "", "2027-01-02T09:00:00+01:00", uid="rp"), i("Faire Drive", "[routine] 2026-12-31T12:00", "2026-12-31T12:00:00+01:00", uid="rd"), i("Platine robot", "", "2026-12-31T14:00:00+01:00", uid="rb")]
S0 = [i("Sujet : Toit", {"k": "suj", "e": "on", "n": "Toit", "fin": "la facture est payée", "sav": [["Devis", "Durand, reçu le 3 décembre. À comparer."]], "ra": ["rp"], "rt": {}, "ml": [], "li": [{"id": "a1", "k": "attente", "t": "Le couvreur répond", "d": "Le couvreur"}]}, uid="st"),
      i("Magasins", {"k": "mag", "L": [{"id": "b", "n": "Biocoop", "v": "1 rue des Prés", "r": 12, "h": "Lundi 10:00-13:00 et 15:00-19:00. Mardi à samedi 09:00-19:00", "x": "Fermé vendredi 1er janvier"}]}, uid="mg"),
      i("Rdv Ana · 08/01", {"k": "rdv", "q": "Ana", "p": "Dr Petit", "deb": "2027-01-08T14:40:00+01:00", "fin": "2027-01-08T15:00:00+01:00", "ad": "5 rue Haute", "m": 25, "sp": ["1er étage"]}, uid="rv")]
C0 = [i("École", "famille · 2026-12-25 · Dit par toi")]
C0[0]["summary"] = "L'école finit à 16:30"
K0 = [i("Amazon", {"k": "1", "de": "Amazon", "etat": "route", "j": "2026-12-29", "art": ["Lampe de bureau en bois, chêne"]}, uid="k1")]
ha = M.maison(**{"todo.skynet_rappels": R0, "todo.skynet_suivis": S0, "todo.skynet_carnet": C0, "todo.skynet_colis": K0, "todo.skynet_mails": [], "todo.skynet_demandes": []})
S = Socle(ha, tempfile.mkdtemp(), None, "Lui", {}, lambda: M.N)
S.maison.suivre(S.registre, S.savoirs)


class Verrou:
    __enter__ = lambda s: s
    __exit__ = lambda s, *a: None


AG = agenda.Agenda(ha.L["todo.skynet_agenda"], (), (), {"autre": "Ana", "foyer": 4})
c = NS(pont=NS(actif=lambda: True, s=S, v=Verrou(), suivre=lambda: None, garde=lambda: []), etat={"echanges": []}, affaires=NS(d={}), savoir=NS(table=lambda: {}), lire_agenda=lambda n, frais=True: AG, mes_demandes=lambda: [])
L = repond.Local(c, lambda *a: ok("aucune erreur", False, a))


def q(t):
    for tot in (True, False):
        r = L.repondre(t, M.N, tot)
        if r is not None:
            c.etat["echanges"] = [{"question": t}]
            return r
    return None


ess = lambda t: (q(t) or {}).get("essentiel") if not isinstance(q(t), (str, list)) else q(t)
print("Ce qui a une réponse")
for t, voulu in (("où en est le toit", "Toit : appeler Paul"), ("le toit on en est où", "Toit : appeler"), ("on attend quoi pour le toit", "On attend le couvreur"), ("qui doit me répondre", "1 réponse"), ("c'est quoi le devis du toit", "Durand, reçu le 3 décembre"),
                 ("Biocoop est ouvert demain", "Biocoop : ouvert de 09:00 à 19:00 demain"), ("Biocoop est ouvert vendredi", "Biocoop : fermé"), ("l'adresse de Biocoop", "1 rue des Prés"), ("c'est quand le rendez-vous d'Ana", "Vendredi 8 janvier à 14:40"),
                 ("on est combien dimanche", "15 à table"), ("la lampe arrive quand", "En route, prévu demain"), ("l'école finit à quelle heure", "L'école finit à 16:30"), ("combien coûte le jambon", "3,00 €"), ("combien on a dépensé à Biocoop", "50,00 €"),
                 ("je suis libre samedi soir", "Rien de noté samedi soir"), ("j'ai quoi jeudi matin", "Jeudi matin")):
    ok(t, str(ess(t)).startswith(voulu), ess(t))
print("Une suite")
q("Biocoop est ouvert demain")
ok("et vendredi", str(ess("et vendredi")).startswith("Biocoop : fermé"), ess("et vendredi"))
print("Ce qui reste à la maison ou à Claude")
for t in ("pourquoi le couvreur ne répond pas", "le toit c'est pas fini", "je n'ai pas appelé Paul", "le robot arrive quand", "écris un mail à Paul", "jeudi je suis au bureau", "le couvreur a répondu", "trouve-moi un couvreur ouvert dimanche", "où en est le chauffage", "où en est la piscine", "merci", "annule"):
    ok(t, q(t) is None, q(t))
for t in ("ok note", "OK note.", "note"):
    ok(t, q(t) is None, q(t))  # 0.65.1 : il demande de noter, un « Ça marche » mentirait
for t in ("c'est noté", "ok parfait"):
    ok(t, ess(t) == "Ça marche", ess(t))
print("Ce qui s'écrit : jamais autre chose que ce qu'il a nommé")
r = q("j'ai appelé Paul pour le toit")
ok("fait : proposé, pas fait d'office", isinstance(r, repond.Gestes) and not r.clair and [g["verbe"] for g in r] == ["cocher"], r)
r = q("le toit c'est réglé")
ok("sujet fini : proposé, avec ses rappels", isinstance(r, repond.Gestes) and not r.clair and len(r) == 2, r)
r = q("note dans le sujet toit que Paul passe en Mars")
ok("ses mots gardés tels quels", isinstance(r, repond.Gestes) and r[0]["titre"] == "Paul passe en Mars", r)
r = q("dimanche on sera 12")
ok("nombre à table, foyer déduit", isinstance(r, repond.Gestes) and (r[0]["adultes"], r[0]["enfants"]) == (5, 3), r)
i_ = S.lots.preparer("x", list(q("idée cadeau pour Ana : une écharpe")), direct=True)
ok("et la porte l'accepte", all(g["etat"] != "bloque" for g in S.lots.lire(i_)["gestes"]))
print("\nRatés :", len(M.RATES), M.RATES)
raise SystemExit(bool(M.RATES))
