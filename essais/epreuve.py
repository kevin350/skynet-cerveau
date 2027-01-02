"""L'épreuve : des situations tirées au hasard, jugées sur ce qu'il y a dans les listes à la fin, jamais sur ce que Skynet dit.
Aucune donnée réelle. Le juge ne connaît pas le code du socle : il ne regarde que la maison avant, la maison après, et la phrase rendue.

J1 « Fait, vérifié » n'est dit que si chaque geste se voit dans la maison.   J2 rien d'autre n'a bougé.   J3 ce que quelqu'un d'autre a changé est gardé.
J4 Annuler rend l'état d'avant.   J5 une coupure en plein lot se rattrape, sans doublon.   J6 un raté est dit, avec son nom.   J7 deux appuis = une seule fois.
J8 sans panne, rien ne rate."""
import collections
import datetime as dt
import json
import os
import random
import shutil
import sys
import tempfile
import time
import zoneinfo

os.environ["TZ"] = "UTC"  # comme dans l'app : la machine n'est pas à l'heure de la maison
time.tzset()
PARIS = zoneinfo.ZoneInfo("Europe/Paris")
from fausse_maison import Coupure, FausseHA  # noqa: E402
from socle import Socle  # noqa: E402
from socle.sources import cle  # noqa: E402

NOMS = "Lait|Pain|Beurre|Œufs|Pommes|Riz|Pâtes|Fromage|Yaourts|Café|Thé|Savon|Piles|Farine|Sucre|Citrons|Poires|Noix|Miel|Sel|Tortillas|Radis|Prunes|Sirop|Vis de 6|Ampoules|Enduit|Papier de verre".split("|")
QUOI = "Appeler le garage|Rendre les livres|Payer la cotisation|Tailler la haie|Changer le filtre|Envoyer le dossier|Prendre les billets|Vider la cave|Réserver la salle|Relire le contrat|Commander le gâteau|Voir le plombier".split("|")
LIBRES = ("idee", "contact", "garantie", "film", "cadeau", "mesure")


def maison(r, n):
    j = lambda a, b: (n + dt.timedelta(days=r.randint(a, b))).replace(hour=r.choice((8, 9, 12, 18, 19)), minute=0, second=0, microsecond=0)
    L = collections.defaultdict(list)
    u = lambda: "%032x" % r.getrandbits(128)
    for t in r.sample(NOMS, r.randint(0, 9)):
        L["todo.maison"].append({"uid": u(), "summary": t, "description": r.choice(("", "", "×2", "400 g", "2 pots · pour « le goûter »", "bio")), "status": r.choice(("needs_action",) * 3 + ("completed",))})
    for t in r.sample(QUOI, r.randint(1, 7)):
        L["todo.skynet_rappels"].append({"uid": u(), "summary": t, "due": j(1, 40).isoformat(), "description": r.choice(("", "[routine] 2027-01-01T08:00", "Dicté à la voix", "[lieu] {\"n\":\"Ville\",\"la\":45.1,\"lo\":5.2,\"m\":12,\"g\":5}")), "status": r.choice(("needs_action",) * 4 + ("completed",))})
    R = [i["uid"] for i in L["todo.skynet_rappels"] if i["status"] == "needs_action"]
    for k in range(r.randint(1, 3)):
        d = j(1, 20)
        L["todo.skynet_agenda"].append({"uid": u(), "summary": f"Réception {k}", "status": "needs_action", "description": json.dumps(dict({"k": "ev", "id": f"mx{k}", "t": r.choice("rs"), "j": d.date().isoformat(), "q": f"groupe {k}", "a": r.randint(1, 9), "rec": 1}, **({"h": "12:00", "fi": "18:00"} if r.random() < .7 else {}), **({"ra": [r.choice(R)]} if R and r.random() < .3 else {})), ensure_ascii=False)})
    L["todo.skynet_agenda"].append({"uid": u(), "summary": "Semaine type", "status": "needs_action", "description": '{"k":"type","K":"tbbbtoo"}'})
    for k in range(r.randint(0, 3)):
        L["todo.skynet_suivis"].append({"uid": u(), "summary": f"Sujet : Chantier {k}", "status": "needs_action", "description": json.dumps({"k": "suj", "e": "on", "n": f"Chantier {k}", "ra": r.sample(R, min(len(R), r.randint(0, 2))), "rt": {}, "ml": [], "li": [{"id": f"x{k}", "k": r.choice(("note", "achat", "attente")), "t": f"Élément {k}", "d": ""}] if r.random() < .6 else []}, ensure_ascii=False)})
    for t in r.sample(("Pas de sucre le soir", "Le samedi au marché"), r.randint(0, 2)):
        L["todo.skynet_carnet"].append({"uid": u(), "summary": t, "description": "toi · 2026-12-01 · Dit par toi", "status": "needs_action"})
    return dict(L), {"input_text.courses_magasin_cette_fois": "|".join(f"{r.choice(NOMS)}={r.choice('BD')}" for _ in range(r.choice((0, 2, 19))))[:255]}


def demande(r, s, n):
    """Une demande au hasard, dans le vocabulaire que Claude utilise. Rien n'est prévu dans le socle pour ces mélanges."""
    b, G = s.base, []
    P = b.choses(("evenement", "sujet"), ("valide",))
    sujet = r.choice(P)["id"] if P and r.random() < .7 else None
    quand = lambda: (n + dt.timedelta(days=r.randint(1, 200))).replace(hour=r.randint(7, 20), minute=r.choice((0, 30))).isoformat(timespec="minutes")[:16]
    if r.random() < .25:
        G.append({"verbe": "ajouter", "sorte": "sujet", "titre": f"Projet {r.randint(1, 999)}"})
        sujet = None
    neuf = "n:1" if G else None
    for _ in range(r.choice((1, 1, 2, 3, 5, 9, 16, 30))):
        k, v = r.random(), {"vers": neuf} if neuf and r.random() < .8 else {}
        if k < .42:
            G.append(dict({"verbe": "ajouter", "sorte": "article", "titre": r.choice(NOMS), "ou": r.choice(("", "", "drive", "biocoop"))}, **({"quantite": r.choice((1, 2, 6, 1.5, 400)), "unite": r.choice(("", "kg", "pot", "g"))} if r.random() < .7 else {}), **v))
        elif k < .56:
            G.append(dict({"verbe": "ajouter", "sorte": "rappel", "titre": r.choice(QUOI) + r.choice(("", " demain", " vite")), "quand": quand(), "detail": r.choice(("", "Penser au [code] 12"))}, **v))
        elif k < .66:
            G.append(dict({"verbe": "ajouter", "sorte": r.choice(("achat", "attente", "note", "apres")), "titre": f"Chose {r.randint(1, 99)}", "qui": r.choice(("", "Le maçon"))}, **v))
        elif k < .76:
            G.append(dict({"verbe": "ajouter", "sorte": r.choice(LIBRES), "titre": f"Libre {r.randint(1, 99)}", "detail": "x"}, **v))
        elif k < .8:
            G.append({"verbe": "ajouter", "sorte": "savoir", "titre": f"Règle {r.randint(1, 99)}"})
        else:
            C = [c for c in b.choses(etats=("valide", "propose")) if c["sorte"] in ("article", "rappel", "routine", "etape", "achat", "note", "attente", "sujet", "evenement") and c["source"] != "carnet_courses"]
            if not C:
                continue
            c = r.choice(C)
            x = r.choice(("changer", "retirer", "cocher") if c["sorte"] not in ("evenement", "sujet") else ("changer",))
            g = {"verbe": x, "id": c["id"]}
            if x == "changer":
                g.update({"rappel": {"quand": quand()}, "routine": {"quand": quand()}, "article": r.choice(({"quantite": 3, "unite": "kg"}, {"titre": r.choice(NOMS) + " bio"}))}.get(c["sorte"], {"detail": f"note {r.randint(1, 99)}"}))
            elif c["sorte"] == "etape":
                g["titre"] = "Un plat"
            G.append(g)
    return G, sujet


net = lambda ha: {l: {i["uid"]: (i["summary"], i.get("description") or "", i.get("due"), i["status"]) for i in L} for l, L in ha.L.items() if l != "todo.skynet_lots"}
sac = lambda ha: {l: sorted((i["summary"], i.get("description") or "", str(i.get("due")), i["status"]) for i in L) for l, L in ha.L.items() if l != "todo.skynet_lots"}


def se_voit(ha, s, g, sujet, L):
    """Le juge, geste par geste : est-ce dans la maison ?"""
    b = s.base
    if g["verbe"] == "ajouter":
        k, t = g["sorte"], g["titre"].strip()
        if k == "article":
            I = [i for i in ha.L["todo.maison"] if i["status"] == "needs_action" and cle(i["summary"]) == cle(t)]
            ou = {"biocoop": "B", "drive": "D"}.get(g.get("ou"))  # 0.83.0 : le magasin demandé est celui qu'on relit sur l'article
            return len(I) == 1 and (not g.get("pour") or f"« {g['pour'][:60]} »" in I[0]["description"]) and (not ou or s.registre.toutes["courses"].magasin(I[0]["summary"], s.maison.etat(["todo.maison"])) == ou)
        if k == "rappel":
            return any(i["summary"] == t[:120] and i["status"] == "needs_action" for i in ha.L["todo.skynet_rappels"])
        if k == "sujet":
            return any(i["summary"] == "Sujet : " + t for i in ha.L["todo.skynet_suivis"])
        if k == "savoir":
            return any(i["summary"] == t for i in ha.L["todo.skynet_carnet"])
        if k in ("achat", "attente", "note", "apres") and (sujet or g.get("vers")):
            return any(t in (i.get("description") or "") for l in ("todo.skynet_agenda", "todo.skynet_suivis") for i in ha.L[l])
        return any(c["titre"] == t for c in b.choses(k))
    c = b.chose(g["id"])
    if c["source"] == "base":
        return g["verbe"] == "changer" or c["etat"] in ("fait", "retire")
    i = next((i for L_ in ha.L.values() for i in L_ if i["uid"] == c["ref"].split("/")[0]), None)
    if g["verbe"] == "retirer" and c["sorte"] == "article":
        return i is None
    if "/" in c["ref"] and i:
        d = json.loads(i["description"])
        if "/@" in c["ref"]:
            return g["verbe"] == "retirer" or bool(d.get({"repas": "rp", "invite": "inv", "robot": "rob"}[c["ref"].split("@")[1]]) or 0 in (d.get("inv"), d.get("rob")))
        x = next((x for x in d.get("li") or [] if x["id"] == c["ref"].split("/")[1]), None)
        return x is None if g["verbe"] == "retirer" else bool(x and x.get("o")) if g["verbe"] == "cocher" else bool(x)
    if g["verbe"] in ("cocher", "retirer"):
        return i is not None and i["status"] == "completed"
    if g.get("quand"):
        return i is not None and str(i.get("due"))[:16] == g["quand"]
    return i is not None


def meme(s, g, h):
    """Un autre geste gardé du même lot porte sur la même chose : le dernier l'emporte, on ne juge que lui."""
    nom = lambda x: {cle(x.get("titre")), cle((s.base.chose(x.get("id")) or {}).get("titre")), cle(next((j["avant"]["titre"] for j in s.base.histoire(x.get("id"), n=20) if (j["avant"] or {}).get("titre")), "") if x.get("id") else "")} - {""}
    return h is not g and h["garde"] and h["etat"] == "fait" and bool(nom(g) & nom(h) or g.get("id") and g.get("id") == h.get("id"))


def une(graine, panne):
    r = random.Random(graine)
    n = dt.datetime(2026, r.randint(1, 12), r.randint(1, 28), 12).replace(tzinfo=PARIS)
    dossier = tempfile.mkdtemp(prefix="sk")
    try:
        ha = FausseHA(*maison(r, n))
        s = Socle(ha, dossier, horloge=lambda: n)
        s.tour()
        G, sujet = demande(r, s, n)
        if not G:
            return "vide", []
        X, avant, sac0, t0 = [], net(ha), sac(ha), dict(ha.T)
        id = s.lots.preparer("essai", G, sujet)
        if net(ha) != avant:
            X.append("J2 écrit avant le Oui")
        if r.random() < .3:
            s.lots.retoucher(id, [{"n": r.randint(1, len(G)), "garde": False}, {"ajouter": {"sorte": "article", "titre": "Ajout à la main"}}])
        autre = None
        if panne == "autre_avant":  # quelqu'un touche aux listes pendant qu'il regarde l'écran
            ha.ajouter("todo.maison", "Ajout d'un autre")
            autre = "Ajout d'un autre"
            avant, sac0 = net(ha), sac(ha)
            s.tour()
        P = s.lots.pour_la_porte(id)
        s.maison.publier(P)
        ha.n = 0
        if panne == "rate":
            ha.panne = {"rate": set(r.sample(range(1, len(P["ops"]) + 1), min(len(P["ops"]), r.randint(1, 3))))}
        if panne == "rate_toujours":
            ha.panne = {"rate": set(range(1, 500))}
        if panne == "coupe" and P["ops"]:
            ha.panne = {"coupe": r.randint(1, len(P["ops"]))}
        if panne == "pendant":
            fait = []

            def f(h, o):
                if not fait:
                    fait.append(h.ajouter("todo.maison", "Pendant"))
            ha.panne = {"pendant": f}
            autre = "Pendant"
        try:
            ha.porte(id, P["empreinte"])
            if panne == "double":
                ha.porte(id, P["empreinte"])
        except Coupure:
            s.base.fermer()  # tout redémarre
            ha.panne = {}
            s = Socle(ha, dossier, horloge=lambda: n)
            for i in ha.L["todo.skynet_lots"]:  # au redémarrage, une ligne restée ouverte est refermée par la maison
                d = json.loads(i["description"])
                d["fini"] = True
                i["description"] = json.dumps(d)
        for k in range(6):
            s.tour()
            c = ha.capteurs["sensor.skynet_cerveau_lot"]
            if s.lots.lire(id)["etat"] != "en_cours":
                break
            if c["sorte"] == "reprise":
                if panne == "rate":
                    ha.panne = {}
                ha.porte(id, c["empreinte"], automatique=True)
        L, apres = s.lots.lire(id), net(ha)
        dit = s.lots.dire(id)
        if L["etat"] not in ("verifie", "partiel"):
            X.append("J5 le lot ne finit pas : " + L["etat"])
        V = [g for g in L["gestes"] if g["garde"]]
        for g in V:
            if g["etat"] in ("fait", "deja") and not se_voit(ha, s, g, L["sujet"], L) and not any(meme(s, g, h) for h in V):
                X.append(f"J1 dit fait, pas dans la maison : {g['verbe']} {g.get('sorte')} {g.get('titre')}")
        if L["etat"] == "verifie" and any(g["etat"] in ("rate", "bloque") for g in V):
            X.append("J1 vérifié avec un raté")
        if panne == "rate_toujours" and P["ops"] and L["etat"] == "verifie":
            X.append("J1 rien n'a marché et il dit fait")
        for g in V:
            if g["etat"] in ("rate", "bloque") and (not g["raison"] or not ("manque" in dit or "Rien n'a été noté" in dit)):
                X.append("J6 raté pas dit")
        if panne in ("aucune", "double", "autre_avant") and any(g["etat"] == "rate" for g in V):
            X.append("J8 un raté alors que rien n'est en panne")
        touche = {o.get("u") for o in L["plus"]["ops"]}
        for l, A in avant.items():
            for u, v in A.items():
                if u not in touche and apres.get(l, {}).get(u) != v:
                    X.append(f"J2 une autre ligne a bougé : {v[0]}")
        nb = sum(len(v) for v in apres.values()) - sum(len(v) for v in avant.values())
        attendu = sum(o["v"] == "ajouter" for o in L["plus"]["ops"] if str(o["n"]) in L["plus"]["faites"]) - sum(o["v"] == "retirer" for o in L["plus"]["ops"] if str(o["n"]) in L["plus"]["faites"]) + (autre == "Pendant" and any(i["summary"] == "Pendant" for i in ha.L["todo.maison"]))
        if nb != attendu:
            X.append(f"J5/J7 {nb} lignes en plus au lieu de {attendu}")
        if autre and any(i["summary"] == autre for i in ha.L["todo.maison"]) is False and P["ops"]:
            X.append("J3 l'ajout de quelqu'un d'autre a disparu")
        dehors = [i["summary"] for i in ha.L["todo.maison"] if i["status"] == "needs_action"]
        if ha.T != t0:
            X.append("J2 SkyOS a écrit dans l'ancienne mémoire des onglets")
        # Annuler
        a = s.lots.annuler(id)
        if a:
            ha.panne = {}
            modif = None
            if r.random() < .25:  # quelqu'un a retouché une ligne entre-temps : elle ne doit pas être écrasée
                O = [i for i in ha.L["todo.maison"] if i["status"] == "needs_action" and i["uid"] not in avant["todo.maison"] and i["summary"] != "Pendant"]
                if O:
                    modif = r.choice(O)
                    modif["description"] = "changé par un autre"
                    ha.bouge("todo.maison")
            P = s.lots.pour_la_porte(a)
            s.maison.publier(P)
            ha.porte(a, P["empreinte"])
            for k in range(4):
                s.tour()
                c = ha.capteurs["sensor.skynet_cerveau_lot"]
                if s.lots.lire(a)["etat"] != "en_cours":
                    break
                if c["sorte"] == "reprise":
                    ha.porte(a, c["empreinte"], automatique=True)
            fin = sac(ha)
            if autre == "Pendant":
                fin["todo.maison"] = [x for x in fin["todo.maison"] if x[0] != "Pendant"]
            if modif is not None:
                if not any(i["description"] == "changé par un autre" for i in ha.L["todo.maison"]):
                    X.append("J3 Annuler a écrasé un changement")
                if "sauf" not in s.lots.dire(a):
                    X.append("J6 Annuler incomplet et pas dit : " + s.lots.dire(a))
            elif fin != sac0:
                X.append("J4 Annuler ne rend pas l'état d'avant : " + str([(l, [x for x in sac0[l] if x not in fin[l]][:2], [x for x in fin[l] if x not in sac0[l]][:2]) for l in sac0 if sac0[l] != fin[l]])[:300])
            elif ha.T != t0:
                X.append("J4 onglets pas remis")
        if not s.base.saine():
            X.append("base abîmée")
        s.base.fermer()
        return L["etat"], X
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


if __name__ == "__main__":
    n, d0 = int(sys.argv[1]) if len(sys.argv) > 1 else 300, int(sys.argv[2]) if len(sys.argv) > 2 else 0
    PANNES = ("aucune", "aucune", "autre_avant", "rate", "rate_toujours", "coupe", "pendant", "double")
    C, F, t = collections.Counter(), [], time.time()
    for g in range(d0, d0 + n):
        p = PANNES[g % len(PANNES)]
        try:
            e, X = une(g, p)
        except Exception as ex:
            e, X = "erreur", [f"{type(ex).__name__} : {ex}"]
            if len(sys.argv) > 3:
                raise
        C[p, e] += 1
        F += [(g, p, x) for x in X]
    print(f"{n} situations en {time.time() - t:.0f} s ; {len({f[0] for f in F})} en faute")
    print(dict(C))
    for x, k in collections.Counter(f[2][:48] for f in F).most_common(12):
        print(k, x, "| ex. graine", next(f[:2] for f in F if f[2][:48] == x), next(f[2] for f in F if f[2][:48] == x)[:260])
    sys.exit(bool(F))
