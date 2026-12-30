"""Ce que les anciens morceaux ont préparé (missions, affaires, rappels préparés, recettes) entre dans les sujets.

Chaque chose est reconnue par sa référence d'origine : relire deux fois ne double rien. Ce qui n'a pas de sujet sûr reste sur le rappel
qui l'a demandé, sinon en devient un. Une fois tout repris, les anciens morceaux ne servent plus."""
import hashlib
import json

from .base import DEDUIT, OUVERTS, PROUVE
from .sources import cle

COURANTS = set("le la de du des un une et pour avec sans dans sur modele choix dossier mail rappel achat acheter trouver chercher voir faire mettre 3 4".split())


def mots(*T):
    return {m for t in T for m in cle(t).split() if len(m) > 2 and m not in COURANTS}


def ressemble(base, *textes):
    """Le sujet ouvert qui parle de la même chose : au moins un mot rare en commun, et le meilleur seul en tête. Sinon rien : on ne devine pas."""
    T, N = mots(*textes), []
    C = [c for c in base.choses(("sujet", "evenement", "suivi", "rappel")) if c["sorte"] != "suivi" or c["debut"]]
    freq = {}
    for c in C:
        for m in mots(c["titre"], c["qui"]):
            freq[m] = freq.get(m, 0) + 1
    for c in C:
        M = T & mots(c["titre"], c["qui"], c["plus"].get("but"), c["plus"].get("note"))
        n = sum(1 / freq.get(m, 3) for m in M)
        if M and n >= 0.5:
            N.append((n + (c["sorte"] != "rappel") * 0.3, c))
    N.sort(key=lambda x: -x[0])
    return N[0][1] if N and (len(N) == 1 or N[0][0] > N[1][0] or N[0][1]["sorte"] != "rappel") else None


SES_GESTES = ("vu", "choisi", "tard", "range", "W", "tx", "envoye", "jete")  # ce que lui a fait d'une chose prête : la relire ne l'efface pas


def sur(m, s):
    """Ce mail est bien de ce sujet : la même personne, tout le nom du sujet, ou deux mots rares. Sinon il garde sa place à lui."""
    A, S = mots(m["titre"], m["qui"], m["plus"].get("objet"), m["plus"].get("bref")), mots(s["titre"], s["qui"])
    return bool(mots(m["qui"]) & S or S and mots(s["titre"]) <= A or len(A & S) >= 2)


DIT = ("lignes", "genre", "question", "resume", "suppose", "contexte")  # ce que la conversation peut changer d'une chose prête


def _ranger(base, x, ou, nom=""):
    a, src = base.par_ref(x["source"], x["ref"]), ""
    if x["sorte"] == "prete" and x["plus"].get("genre") != "recettes":
        src = hashlib.md5(json.dumps(x["plus"].get("lignes") or [], ensure_ascii=False).encode()).hexdigest()[:10]
        x = dict(x, plus=dict(x["plus"], src=src))
    if a and x.get("plus") is not None:
        neuf = a["plus"].get("lignes") != x["plus"].get("lignes") or a["plus"].get("R") != x["plus"].get("R") and x["plus"].get("genre") != "recettes"  # refaite : il ne l'a pas encore vue
        if neuf and src and a["plus"].get("src") == src:  # 0.65.2 : la recherche n'a pas bougé, c'est lui qui l'a fait changer en parlant : ce qui en est sorti reste
            neuf = False
            x = dict(x, plus={k: v for k, v in dict(x["plus"], **{k: a["plus"].get(k) for k in DIT}).items() if v})
        garde = {k: a["plus"][k] for k in SES_GESTES if k in a["plus"] and not (neuf and k in ("vu", "range", "W", "tx", "choisi", "jete"))}
        x = dict(x, plus=dict(garde, **{k: v for k, v in x["plus"].items() if k != "choisi" or v}))
        if a["etat"] in ("fait", "abandonne") and not neuf and not (a["etat"] == "fait" and x["plus"].get("genre") == "recettes"):  # 0.70.0 : les dîners prêts d'avance attendent sans se montrer, puis se montrent
            x["etat"] = a["etat"]
    i, _ = base.poser(x)
    if not ou and nom:
        ou, _ = base.poser({"sorte": "sujet", "titre": nom[:80], "source": "entrer", "ref": "s/" + x["ref"], "etat": "valide"})
    if ou:
        base.lier(i, ou, "dans", source="entrer", confiance=DEDUIT)
    return i


def missions(base, L, liens=None, vers=None):
    """liens : {numéro du rappel: {mid}} ; vers : {mission: sujet d'où il l'a demandée}. Une recherche refaite remplace la précédente sur le même sujet."""
    par_mission = {v.get("mid"): k for k, v in (liens or {}).items() if v.get("mid")}
    vus = {}
    with base.ensemble():
        for m in sorted(L or [], key=lambda m: str(m.get("le"))):
            if m.get("statut") not in ("prete", "choisie", "attente") or not m.get("titre"):
                continue
            P = m.get("propositions") or []
            r = base.par_ref("rappels", par_mission.get(m["id"])) if m["id"] in par_mission else None
            s = r or (base.chose(vers[m["id"]]) if (vers or {}).get(m["id"]) else None) or ressemble(base, m["titre"], m.get("demande"))
            s = next((t for t in base.lies(s["id"], "dans") if t["etat"] in OUVERTS), s) if s and s["sorte"] == "rappel" else s  # préparé pour un rappel : ça va dans le sujet du rappel
            mail = m.get("mail") or {}
            genre = "choix" if m.get("forme") == "choix" or P else "mail" if m.get("mail") else "texte"
            lignes = [" · ".join(str(y) for y in (p.get("titre"), p.get("budget"), p.get("pourquoi"), p.get("lien")) if y) for p in P] or [str(x) for x in m.get("etapes") or []]
            if mail.get("texte"):
                lignes = [f"Objet : {mail.get('sujet') or ''}"] + [x for x in str(mail["texte"]).split("\n") if x.strip()]
            choisi = P[m["choix"]].get("titre") if P and isinstance(m.get("choix"), int) and m["choix"] < len(P) and m["statut"] == "choisie" else None
            x = {"sorte": "prete", "titre": m["titre"][:160], "source": "entrer", "ref": "m/" + m["id"], "etat": "valide", "confiance": PROUVE,
                 "plus": {k: v for k, v in {"genre": genre, "lignes": lignes[:30 if mail else 8], "resume": m.get("resume"), "suppose": m.get("hypotheses"), "choisi": choisi, "contexte": m.get("contexte"), "mail": m.get("mail"),
                                            "question": "Tu le relis et tu l'envoies ?" if mail else None if choisi or not P else "Lequel tu prends ?"}.items() if v}}
            i = _ranger(base, x, s and s["id"], m["titre"])
            k = s["id"] if s else i
            q = (m.get("pause") or {}).get("jusqu")
            if q and not base.chose(i)["debut"]:  # mise de côté sur l'ancien écran : elle garde son moment
                base.poser({"id": i, "debut": q})
            if genre == "choix" and k in vus:
                base.poser({"id": vus[k], "etat": "remplace"})
            if genre == "choix":
                vus[k] = i
    return len(vus)


def affaires(base, L):
    with base.ensemble():
        for a in L or []:
            s = ressemble(base, a.get("nom"), a.get("sous"))
            if s and s["sorte"] == "rappel" and (t := base.lies(s["id"], "dans")):
                s = t[0]
            if not s:
                continue
            _ranger(base, {"sorte": "note", "titre": "Où on en est", "source": "entrer", "ref": "a/" + a["id"], "etat": "valide", "confiance": DEDUIT, "plus": {"detail": a.get("resume") or ""}}, s["id"])
            for k, v in enumerate(a.get("a_verifier") or []):
                y = ressemble(base, v.get("texte")) if a.get("parties") else None  # une affaire en plusieurs parties : chaque question va dans la sienne
                if a.get("parties") and not y:
                    continue  # on ne sait pas de quelle partie elle parle : pas rangée au hasard
                _ranger(base, {"sorte": "question", "titre": str(v.get("texte"))[:160], "source": "entrer", "ref": f"a/{a['id']}/{k}", "etat": "valide", "confiance": DEDUIT, "plus": {"detail": v.get("pourquoi") or ""}}, y["id"] if y and y["sorte"] in ("sujet", "evenement") else s["id"])


def finies(base, L):
    """Une recherche fermée ou retirée par lui quitte son sujet."""
    vives = {"m/" + m["id"] for m in L or [] if m.get("statut") in ("prete", "choisie", "attente", "en_cours")}
    for c in base.choses("prete", source="entrer"):
        if c["ref"].startswith("m/") and c["ref"] not in vives:
            base.poser({"id": c["id"], "etat": "fait"})


def reponses(base, L):
    """Les réponses écrites d'avance : chacune va dans le sujet de son mail, prête à relire. Le mail rangé ou répondu, elle s'en va."""
    vives = set()
    with base.ensemble():
        for v in L or []:
            m = base.par_ref("mails", str(v.get("id") or ""))
            P = [p for p in v.get("propositions") or [] if p.get("texte")]
            if not m or v.get("ferme") or v.get("relance") or not P or m["etat"] != "valide":
                continue
            k = v.get("conseillee") if isinstance(v.get("conseillee"), int) and v["conseillee"] < len(P) else 0
            P = [P[k]] + P[:k] + P[k + 1:]
            t = next((x for x in base.lies(m["id"], "dans") if x["etat"] in OUVERTS), None)
            if not t and (s := ressemble(base, m["titre"], m["qui"], m["plus"].get("objet"))) and s["sorte"] in ("sujet", "evenement") and sur(m, s):
                t = s
                base.lier(m["id"], s["id"], "dans", source="entrer", confiance=DEDUIT)
            ref = "rp/" + m["ref"]
            vives.add(ref)
            _ranger(base, {"sorte": "prete", "titre": f"Réponse à {m['qui'] or v.get('de') or m['titre']}"[:160], "source": "entrer", "ref": ref, "etat": "valide", "confiance": PROUVE,
                           "plus": {k: x for k, x in {"genre": "mail", "lignes": [x for x in P[0]["texte"].split("\n") if x.strip()], "autres": [{"t": p.get("titre") or "Autre réponse", "x": p["texte"]} for p in P[1:3]],
                                                      "mail": {"type": "repondre", "uid": v.get("uid"), "de": v.get("de"), "sujet": m["plus"].get("objet") or m["titre"], "a": [v["qui"]] if v.get("qui") else [], "ref": m["ref"]}, "question": f"{m['qui'] or 'On'} attend ta réponse", "arrive": 1}.items() if x}}, t["id"] if t else m["id"])
        for c in base.choses("prete", source="entrer"):
            if c["ref"].startswith("rp/") and c["ref"] not in vives:
                base.poser({"id": c["id"], "etat": "fait"})


def recettes(base, s, montrer=None, avant=None):
    """Les idées de dîners de la semaine : une seule chose à regarder, dans le sujet des dîners, à valider avant la commande."""
    P = [p for p in (s or {}).get("propositions") or [] if p.get("titre")]
    with base.ensemble():
        a = base.choses("prete", source="recettes")
        if not P or s.get("statut") not in ("prete", None):
            for c in a:
                base.poser({"id": c["id"], "etat": "retire"})
            return None
        ou, _ = base.poser({"sorte": "sujet", "titre": "Les dîners", "source": "entrer", "ref": "diners", "etat": "valide"})
        R = [{k: v for k, v in {"i": i, "t": p["titre"], "mn": p.get("total"), "oc": p.get("occupe"), "ac": p.get("accroche"), "pq": p.get("pourquoi"), "we": 1 if p.get("we") else 0, "g": 1 if i in (s.get("gardees") or []) else 0,
                                "w": 1 if i in (s.get("attentes") or []) else 0, "C": [[c.get("article"), c.get("quantite") or "", "B" if c.get("magasin") == "biocoop" else "D"] for c in p.get("courses") or []], "E": p.get("etapes"), "u": p.get("lien")}.items() if v not in (None, "", [])}
             for i, p in enumerate(P) if i not in (s.get("refusees") or [])]
        for c in a:
            if c["ref"] != "sem/" + str(s.get("id")):
                base.poser({"id": c["id"], "etat": "retire"})
        return _ranger(base, {"sorte": "prete", "titre": "Les idées de dîners", "source": "recettes", "ref": "sem/" + str(s.get("id")), "etat": "valide" if montrer else "fait", "fin": avant, "plus": {"genre": "recettes", "R": R, "lignes": [p["t"] for p in R], "question": "Lesquelles tu gardes ?"}}, ou)


def reports(base, R):
    """Un rappel repoussé trois fois n'est pas en retard : il est peut-être de trop. Le compte sert à poser la question."""
    for u, n in (R or {}).items():
        base.oublier(u, "repousse")
        base.apprendre(u, "repousse", n, "maison")


def a_cuisiner(base, L):
    """Les recettes gardées : un seul sujet, les dîners de la semaine."""
    L = [r for r in L or [] if r.get("titre")]
    if not L:
        return
    with base.ensemble():
        s, _ = base.poser({"sorte": "sujet", "titre": "Les dîners", "source": "entrer", "ref": "diners", "etat": "valide"})
        for r in L:
            i, _ = base.poser({"sorte": "recette", "titre": r["titre"], "etat": "valide", "source": "entrer", "ref": "r/" + str(r.get("id") or r["titre"]), "plus": {k: r[k] for k in ("temps", "lien", "ingredients") if r.get(k)}})
            base.lier(i, s, "dans", source="entrer")


__all__ = ["missions", "finies", "affaires", "a_cuisiner", "reponses", "recettes", "reports", "ressemble"]
