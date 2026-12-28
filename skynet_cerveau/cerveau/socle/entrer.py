"""Ce que les anciens morceaux ont préparé (missions, affaires, rappels préparés, recettes) entre dans les sujets.

Chaque chose est reconnue par sa référence d'origine : relire deux fois ne double rien. Ce qui n'a pas de sujet sûr reste sur le rappel
qui l'a demandé, sinon en devient un. Une fois tout repris, les anciens morceaux ne servent plus."""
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


def _ranger(base, x, ou, nom=""):
    i, _ = base.poser(x)
    if not ou and nom:
        ou, _ = base.poser({"sorte": "sujet", "titre": nom[:80], "source": "entrer", "ref": "s/" + x["ref"], "etat": "valide"})
    if ou:
        base.lier(i, ou, "dans", source="entrer", confiance=DEDUIT)
    return i


def missions(base, L, liens=None):
    """liens : {numéro du rappel: {mid}}. Une recherche refaite remplace la précédente sur le même sujet."""
    par_mission = {v.get("mid"): k for k, v in (liens or {}).items() if v.get("mid")}
    vus = {}
    with base.ensemble():
        for m in sorted(L or [], key=lambda m: str(m.get("le"))):
            if m.get("statut") not in ("prete", "choisie", "attente") or not m.get("titre"):
                continue
            P = m.get("propositions") or []
            r = base.par_ref("rappels", par_mission.get(m["id"])) if m["id"] in par_mission else None
            s = r or ressemble(base, m["titre"], m.get("demande"))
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


__all__ = ["missions", "affaires", "a_cuisiner", "reports", "ressemble"]
