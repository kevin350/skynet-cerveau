"""L'essai à blanc dans l'app : la vraie tête, les vraies données, une maison en papier.

Les listes sont lues une fois, puis copiées en mémoire. Chaque demande part de cette copie neuve : elle est préparée par Claude, le Oui est donné,
la porte en papier écrit, le résultat est relu. On juge ce qui a changé dans la copie. Rien n'est écrit dans la maison, ni même dans la base de l'app."""
from . import Socle, listes, reprise
from .maison import MAGASIN_TEXTE
from .papier import Papier
from .savoirs import Savoirs
from .sources import Registre
from .base import Base


def photo(ha, capteur_recettes="sensor.skynet_cerveau_recettes"):
    """Lecture seule : toutes les listes que le socle suit, le texte des onglets, les idées de recettes."""
    L = list(Registre(Base()).par_liste) + list(Savoirs.LECTEURS)
    P = {l: ((ha.lire("todo", "get_items", {"entity_id": l, "status": [listes.OUVERT, listes.FAIT]}) or {}).get(l) or {}).get("items", []) for l in L if ha.etat(l)}
    return {"listes": P, "textes": {MAGASIN_TEXTE: (ha.etat(MAGASIN_TEXTE) or {}).get("state") or ""}, "recettes": (ha.etat(capteur_recettes) or {}).get("attributes") or {}}


def monter(ph, cerveau, prenom, horloge):
    ha = Papier(ph["listes"], ph["textes"])
    s = Socle(ha, None, cerveau, prenom, horloge=horloge)
    s.tour()
    reprise.recettes(s.base, ph["recettes"])
    return ha, s


def _sac(ha):
    return {l: {i["uid"]: (i["summary"], i.get("description") or "", str(i.get("due") or "")[:16], i["status"]) for i in I} for l, I in ha.L.items() if l != "todo.skynet_lots"}


def essayer(ph, demande, sujet, cerveau, prenom, horloge, plus=None):
    """→ un compte rendu court : ce qu'il a compris, les lignes proposées, ce qui a changé dans la copie, et si Annuler remet tout."""
    ha, s = monter(ph, cerveau, prenom, horloge)
    b, x = s.base, {}
    if sujet:
        c = b.chercher(sujet, ("sujet", "evenement", "rappel", "suivi", "attente"), 1, ("valide", "propose"))
        if not c:
            return {"erreur": "sujet introuvable : " + sujet}
        sujet = c[0]["id"]
        x["depuis"] = c[0]["titre"]
    avant, texte = _sac(ha), dict(ha.T)
    r = s.travail.demander(demande, sujet or None, plus)
    x.update({k: r[k] for k in ("reponse", "question", "choix", "ordre", "perdus") if r.get(k)})
    if _sac(ha) != avant:
        x["faute"] = "écrit avant le Oui"
    if not r.get("lot"):
        return x
    v = s.lots.vue(r["lot"])
    x["lignes"] = [" · ".join(str(z) for z in (g["v"], g.get("k"), g.get("t"), g.get("quoi"), g.get("q"), g.get("quand"), f"fin {g['fin']}" if g.get("fin") else None, f"{g['inv']} invités" if g.get("inv") else None, {"D": "Drive", "B": "Biocoop"}.get(g.get("m")), f"{g['p']} € {g['pn']}" if g.get("p") is not None else None, g.get("d"), ("bloqué : " + g["r"]) if g["e"] == "bloque" else g.get("r"), " / ".join(g.get("a", []))) if z)[:260] for g in v["lignes"]]
    x["total"] = v["total"]
    P = s.lots.pour_la_porte(r["lot"])
    x["porte"] = P["sorte"]
    s.maison.publier(P)
    ha.porte(r["lot"], P["empreinte"], P["sorte"] == "direct")
    for _ in range(12):
        s.tour()
        c = ha.capteurs["sensor.skynet_cerveau_lot"]
        if s.lots.lire(r["lot"])["etat"] != "en_cours":
            break
        ha.porte(r["lot"], c["empreinte"], True)
    x["etat"], x["dit"] = s.lots.lire(r["lot"])["etat"], s.lots.dire(r["lot"])
    apres = _sac(ha)
    x["change"] = {l.split(".")[1]: {k: v for k, v in {"plus": [list(z)[:3] for u, z in apres[l].items() if u not in A], "moins": [z[0] for u, z in A.items() if u not in apres[l]], "autre": [[z[0], apres[l][u][1][-160:] if apres[l][u][1] != z[1] else "", apres[l][u][2] if apres[l][u][2] != z[2] else "", apres[l][u][3] if apres[l][u][3] != z[3] else ""] for u, z in A.items() if u in apres[l] and apres[l][u] != z]}.items() if v} for l, A in avant.items() if apres[l] != A}
    if ha.T != texte:
        x["change"]["onglets"] = {k: v[-300:] for k, v in ha.T.items() if v != texte.get(k)}
    a = s.lots.annuler(r["lot"])
    if a:
        P = s.lots.pour_la_porte(a)
        s.maison.publier(P)
        ha.porte(a, P["empreinte"])
        s.tour()
        sac = lambda S: {l: sorted(I.values()) for l, I in S.items()}
        x["annuler"] = "exact" if sac(_sac(ha)) == sac(avant) and ha.T == texte else s.lots.dire(a)
    return x


__all__ = ["photo", "essayer"]
