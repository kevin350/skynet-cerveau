"""« Décider » au hasard : un lot de plusieurs lignes, on en défait et on en remet n'importe lesquelles, dans n'importe quel ordre. Jugé sur la maison seulement."""
import datetime as dt
import json
import os
import random
import sys
import time

import essais_monde as M
from essais_monde import PARIS
from socle import Socle

H = dt.datetime(2026, 12, 28, 17, tzinfo=PARIS)
N, pb, defaites, refus = int(sys.argv[1]) if len(sys.argv) > 1 else 150, [], 0, 0


def photo(ha):
    """Ce qu'un œil humain voit : les articles, les rappels ouverts, l'agenda et ce qu'il contient."""
    R = {("article", k["summary"]) for k in ha.L["todo.maison"] if k["status"] == "needs_action"} | {("rappel", k["summary"]) for k in ha.L["todo.skynet_rappels"] if k["status"] == "needs_action"}
    u = {k["uid"]: k["summary"] for k in ha.L["todo.skynet_rappels"]}
    for k in ha.L["todo.skynet_agenda"]:
        d = json.loads(k["description"])
        R |= {("agenda", d["q"])} | {("dedans", d["q"], x["t"]) for x in d.get("li") or []} | {("lié", d["q"], u.get(x, x)) for x in d.get("ra") or []}
    return R


for g in range(N):
    r = random.Random(g)
    ha = M.maison()
    t0 = time.time()
    s = Socle(ha, None, None, "Lui", {}, lambda: H + dt.timedelta(seconds=time.time() - t0))
    s.tour()
    G = [{"verbe": "ajouter", "sorte": "evenement", "titre": "Les cousins", "quand": "2027-01-23T19:00", "genre": "reception", "adultes": 2}] if r.random() < .7 else []
    fete = s.base.choses("evenement")[0]["id"]
    vers = "n:1" if G else fete
    for k in range(r.randint(2, 5)):
        t = f"Chose {k}"
        G.append(r.choice([{"verbe": "ajouter", "sorte": "article", "titre": t}, {"verbe": "ajouter", "sorte": "rappel", "titre": t, "quand": "2027-01-20T10:00", "vers": vers}, {"verbe": "ajouter", "sorte": "rappel", "titre": t, "quand": "2027-01-20T10:00"}, {"verbe": "ajouter", "sorte": "achat", "titre": t, "vers": vers}, {"verbe": "ajouter", "sorte": "note", "titre": t, "vers": vers}]))

    def ecrire(i):
        for _ in range(3):
            c = ha.capteurs.get("sensor.skynet_cerveau_lot") or {}
            s.maison.publier(s.lots.pour_la_porte(i))
            c = ha.capteurs["sensor.skynet_cerveau_lot"]
            ha.porte(i, c["empreinte"], c["sorte"] != "oui")
            s.tour()
            if s.lots.lire(i)["etat"] in ("verifie", "partiel", "annule"):
                break
        return s.lots.lire(i)["etat"]

    avant = photo(ha)
    i = s.lots.preparer("essai", G, direct=True)
    e = ecrire(i)
    apres = photo(ha)
    if e != "verifie":
        pb.append((g, "écrire", e))
        continue
    # ce que chaque ligne a mis
    ou = {k: (i, k) for k in range(1, len(G) + 1)}
    vivant = set(ou)
    met = lambda k: next(iter({x for x in apres - avant if x[-1] == ("Les cousins" if G[k - 1]["sorte"] == "evenement" else G[k - 1]["titre"])}), None)
    for _ in range(r.randint(1, 6)):
        k = r.choice(sorted(ou))
        lot, n = ou[k]
        chef = G[k - 1]["sorte"] == "evenement"
        if k in vivant:
            a = s.lots.annuler(lot, [n])
            if not a:
                refus += 1
                pb.append((g, "défaire refusé", k, G[k - 1]))
                break
            e = ecrire(a)
            L = s.lots.lire(lot)
            partis = {j for j in vivant if ou[j][0] == lot and (L["etat"] == "annule" or next(x for x in L["gestes"] if x["n"] == ou[j][1])["etat"] == "defait")}
            if e != "verifie" or k not in partis or not chef and partis != {k}:
                pb.append((g, "défaire", k, e, partis, G[k - 1]))
                break
            vivant -= partis
            defaites += 1
        else:
            if vers == "n:1" and G[k - 1].get("vers") == "n:1" and 1 not in vivant:
                continue  # sa réception n'est plus là
            j = s.lots.remettre(lot, n)
            e = ecrire(j) if j else "refusé"
            if e != "verifie":
                pb.append((g, "remettre", k, e, G[k - 1], [x["raison"] for x in (s.lots.lire(j) or {"gestes": []})["gestes"]] if j else ""))
                break
            ou[k] = (j, 1)
            vivant.add(k)
        if vers == "n:1" and 1 not in vivant:  # rangé dans une réception qui n'est plus là : parti avec elle
            vivant -= {j for j in vivant if G[j - 1].get("vers") == "n:1" and G[j - 1]["sorte"] in ("achat", "note")}
        P = photo(ha)
        noms = {x[-1] for x in P - avant}
        veut = {"Les cousins" if G[j - 1]["sorte"] == "evenement" else G[j - 1]["titre"] for j in vivant}
        if noms != veut or avant - P:
            pb.append((g, "la maison ne dit pas pareil", noms ^ veut, avant - P))
            break
print(f"{N} parties, {defaites} lignes défaites, {len(pb)} problème(s)")
for p in pb[:8]:
    print("  ", str(p)[:400])
raise SystemExit(bool(pb))
