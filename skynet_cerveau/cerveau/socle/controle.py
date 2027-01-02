"""Le contrôle, dans le code, avant de montrer : les sept questions appliquées à un lot, quel que soit le sujet.

1 encore utile ? 2 déjà fait ? 3 possible à temps ? 4 qui a le droit ? 5 est-ce bon ? (6 ça a marché ? et 7 à qui le dire ? viennent après, dans lots.py)
Un avis « attention » est montré sur la ligne. Un geste impossible est « bloqué », avec sa raison. Rien n'est caché, rien n'est décidé à sa place."""
import datetime as dt

from savoir import plat

from .sources import UNITES, cle, couper_titre, en_paquets

INTERDITS = {"paiement", "envoi", "achat_en_ligne", "suppression", "securite", "alarme", "serrure"}
JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def moment(b, t):
    if not t:
        return None
    try:
        d = dt.datetime.fromisoformat(t)
    except ValueError:
        return None
    return b.local(d if len(t) > 10 else d.replace(hour=23, minute=59))


def dire(d):
    return f"{JOURS[d.weekday()]} {d.day}" + (f" à {d:%H:%M}" if (d.hour, d.minute) != (23, 59) else "")


def porte_mot(mots, titre):
    T = cle(titre).split()
    return any(set(m.split()) <= set(T) for m in mots)


def controler(b, sav, L, E):
    n, avis = b.horloge(), lambda g, t, niveau="attention": g["avis"].append({"niveau": niveau, "texte": t}) if all(a["texte"] != t for a in g["avis"]) else None
    sujet = b.chose(L["sujet"]) if L["sujet"] else None
    usage = moment(b, sujet["debut"]) if sujet else None
    invites = (sujet["plus"].get("invites") or 0) if sujet and sujet["sorte"] == "evenement" else 0
    foyer = b.sait("foyer", "personnes") or 0
    if sujet and sujet["etat"] not in ("propose", "valide", "parti"):  # 1
        for g in L["gestes"]:
            if g["etat"] == "a_faire":
                avis(g, f"« {sujet['titre']} » est déjà fini.")
    regles = [(k, f) for k in ("jamais", "aime_pas", "habitude") for f in b.faits("foyer", k)]
    tours = {}
    for g in L["gestes"]:
        if g["etat"] in ("bloque", "ecarte"):
            continue
        if plat(g.get("sorte")).replace(" ", "_") in INTERDITS:  # 4
            g.update(etat="bloque", raison="Ça reste ton geste : je prépare, tu le fais.")
            continue
        q = moment(b, g.get("quand"))
        if q and g.get("sorte") in ("rappel", None, "") or q and g.get("id") and (b.chose(g["id"]) or {}).get("sorte") in ("rappel", "routine"):  # 3
            if usage and usage > n and q > usage and g["verbe"] == "ajouter":
                avis(g, f"C'est après « {sujet['titre']} » ({dire(usage)}).", "info")
            for e in b.choses("evenement", de=q.date().isoformat(), a=(q.date() + dt.timedelta(days=1)).isoformat()):
                a, z = moment(b, e["debut"]), moment(b, e["fin"])
                if a and z and len(e["debut"]) > 10 and a <= q < z and (not sujet or e["id"] != sujet["id"]):
                    avis(g, f"À ce moment-là : {e['titre']}.")
            continue
        if g.get("sorte") != "article" or g["verbe"] not in ("ajouter", "changer"):
            continue
        t = couper_titre(en_paquets(g)).get("titre") or (b.chose(g.get("id")) or {}).get("titre") or ""
        s, u = sav.reg.toutes["courses"], _unite(g)
        ou = {"biocoop": "B", "drive": "D", "b": "B", "d": "D"}.get(plat(g.get("ou"))) or s.magasin(t, E)
        g["range"] = "H" if plat(g.get("ou")).startswith("hors") else ou
        if g["range"] != "H":
            combien = (g["nombre"], "") if g.get("nombre") else (g.get("quantite"), u)
            g["prix_vu"] = sav.prix(t, *combien, ou, g.get("prix"))
            if g["prix_vu"]["prix"] is None and ou:  # connu dans l'autre magasin : un ordre de grandeur, dit comme tel
                x = sav.prix(t, *combien, "", g.get("prix"))
                if x["prix"] is not None:
                    g["prix_vu"] = dict(x, nature="estime")
            if u in ("g", "ml") and (g["prix_vu"].get("paquets") or 0) >= 6:  # 5 : un poids qui demande un tas de petits paquets n'est peut-être pas le bon produit
                avis(g, f"{g['prix_vu']['paquets']} paquets du produit habituel ({g['prix_vu']['format']}). C'est bien celui-là ?")
            if usage:  # 3 : un article doit être à la maison avant l'usage
                if ou not in tours:
                    tours[ou] = sav.tournee(ou)
                T = tours[ou]
                if T and moment(b, T["retrait"]) >= usage:
                    avis(g, f"Trop tard pour « {sujet['titre']} » : prochain passage {dire(moment(b, T['retrait']))}.")
        for k, f in regles:  # 5 : un goût a un propriétaire et une portée ; une habitude cède quand les invités sont plus nombreux que la maison
            if not porte_mot(f["valeur"]["mots"], t):
                continue
            if k != "jamais" and invites > foyer:
                avis(g, f"{_maj(f['valeur']['dit'])} d'habitude. Gardé, vu le nombre d'invités.", "info")
            else:
                avis(g, f"{_maj(f['valeur']['dit'])}." if k != "aime_pas" else f"{f['a_qui']} n'aime pas ({f['valeur']['dit'].lower()}).")
        P = (g.get("quantite"), foyer + invites)
        for f in b.faits("produit:" + cle(t), "part"):  # quantité par personne, quand elle est connue
            v = f["valeur"]
            if P[0] and P[1] and v.get("u") == _unite(g):
                x = _base(g)
                if x < v["q"] * P[1] * .8:
                    avis(g, f"Un peu juste pour {P[1]}.")
                elif x > v["q"] * P[1] * 1.6:
                    avis(g, f"Beaucoup pour {P[1]}.")


def _unite(g):
    k = UNITES.get(cle(g.get("unite")))
    if k and k[1] != 1 and g.get("quantite") is not None:  # 1,2 kg → 1200 g, une fois pour toutes
        g["quantite"], g["unite"] = float(g["quantite"]) * k[1], k[0]
    return k[0] if k else (g.get("unite") or None)


def _base(g):
    _unite(g)
    return float(g["quantite"])


_maj = lambda t: t[:1].upper() + t[1:]
__all__ = ["controler", "moment"]
