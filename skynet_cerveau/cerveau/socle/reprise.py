"""Reprise des anciens fichiers de l'app, sans perte : chaque fichier entre dans la base tel quel, morceau par morceau, et se relit à l'identique.
L'ancien morceau de code reste le seul à écrire son fichier tant qu'il n'est pas remplacé ; la base le suit. Jamais deux écrivains."""
import hashlib
import json
import os
import re

from savoir import MOIS

from .base import PROUVE

FICHIERS = ("affaires", "a_reprendre", "appris", "arrets", "attente", "avis", "courses_hist", "depense", "differes", "envois", "etat", "evenements", "fait", "fil", "habituels", "historique", "jours", "liens", "missions",
            "payees", "preuves", "pret", "promos", "rappels_prets", "rates", "recettes", "relances", "repetes", "reponses", "reports", "retours", "veilles")


def reprendre(base, dossier, fichiers=FICHIERS):
    """→ {fichier : « repris » | « inchangé » | « absent » | « illisible »}. Un fichier illisible n'efface jamais ce qui avait été repris."""
    R = {}
    for f in fichiers:
        try:
            with open(os.path.join(dossier, f + ".json"), encoding="utf-8") as h:
                brut = h.read()
            v = json.loads(brut)
        except FileNotFoundError:
            R[f] = "absent"
            continue
        except (OSError, ValueError):
            R[f] = "illisible"
            continue
        e = hashlib.sha1(brut.encode()).hexdigest()
        a = base.un("SELECT empreinte FROM ancien_fichier WHERE fichier=?", f)
        if a and a["empreinte"] == e:
            R[f] = "inchangé"
            continue
        forme = "dict" if isinstance(v, dict) else "list" if isinstance(v, list) else "simple"
        L = list(v.items()) if forme == "dict" else [(str(i), x) for i, x in enumerate(v)] if forme == "list" else [("", v)]
        with base.ensemble():
            base.db.execute("DELETE FROM ancien WHERE fichier=?", [f])
            base.db.executemany("INSERT INTO ancien VALUES (?,?,?,?)", [[f, k, i, json.dumps(x, ensure_ascii=False)] for i, (k, x) in enumerate(L)])
            base.db.execute("INSERT OR REPLACE INTO ancien_fichier VALUES (?,?,?,?,?)", [f, forme, len(L), e, base.maintenant()])
            if json.dumps(rendre(base, f), sort_keys=True) != json.dumps(v, sort_keys=True):
                raise RuntimeError(f"{f} : la reprise ne redonne pas l'original")
        R[f] = "repris"
    return R


def rendre(base, f):
    """Le fichier d'origine, reconstruit depuis la base (retour arrière)."""
    a = base.un("SELECT forme FROM ancien_fichier WHERE fichier=?", f)
    if not a:
        return None
    L = [(r["cle"], json.loads(r["contenu"])) for r in base.lire("SELECT cle, contenu FROM ancien WHERE fichier=? ORDER BY rang", f)]
    return dict(L) if a["forme"] == "dict" else [x for _, x in L] if a["forme"] == "list" else L[0][1]


def recettes(base, capteur):
    """Les idées de recettes en cours : des choses comme les autres, qu'un lot peut retirer ou garder."""
    vues = set()
    s = (capteur or {}).get("semaine") or {}
    with base.ensemble():
        for p in s.get("propositions") or []:
            if not p.get("titre"):
                continue
            r = f"{s.get('id')}/{p.get('id') or p['titre']}"
            vues.add(r)
            a = base.par_ref("recettes", r)
            if a and a["etat"] in ("retire", "fait"):
                continue  # il a déjà répondu : l'ancien affichage ne la fait pas revenir
            i, _ = base.poser({"sorte": "recette", "titre": p["titre"], "etat": "propose", "source": "recettes", "ref": r, "plus": {k: v for k, v in {"exemple": p.get("exemple"), "pourquoi": p.get("pourquoi"), "articles": [c.get("article") for c in p.get("courses") or []], "lien": p.get("lien"), "temps": p.get("temps")}.items() if v}}, note=False)
            m = re.search(r"On reçoit \w+ (\d{1,2})(?:er)? (\w+)", str(p.get("exemple") or ""))
            if m and m.group(2) in MOIS:  # des idées demandées pour une réception : elles sont dans cette réception
                for e in base.choses("evenement"):
                    if e["debut"][5:10] == f"{MOIS.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}" and e["plus"].get("genre") == "r":
                        base.lier(i, e["id"], "dans", source="recettes", confiance=PROUVE)
        for c in base.choses("recette", ("propose",), source="recettes"):
            if c["ref"] not in vues:
                base.poser({"id": c["id"], "etat": "retire"}, note=False)
    return len(vues)
