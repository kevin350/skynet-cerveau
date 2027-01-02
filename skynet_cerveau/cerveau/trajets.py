"""0.38.0 — les trajets en voiture et le trafic, sans Claude.

Ce fichier lit seulement la phrase : est-ce un trajet, vers où, pour quand ? Le temps est demandé à la maison (option `script_trajet`,
qui interroge le service de trafic). Aucune adresse ni aucun nom ici. Même règle d'or que `savoir.py` : un mot que rien n'explique,
et la phrase suit le chemin d'avant.
"""

import datetime as dt
import re

from savoir import PETITS, plat

AILLEURS = re.compile(r"\b(?:trains?|avions?|velos?|pieds?|bus|cars?|tgv|metro|tram|marche|mails?|messages?|factures?|courses?|liste|colis|livreur|facteur|robots?|aspirateur|tondeuse|minuteur|minuterie|"
                      r"recette|cuisson|charger?|recharger?|recharge|video|film|musique|playlist)\b")
ORDRE = re.compile(r"^(?:skynet )?(?:rappelle|rappel|programme|ajoute|rajoute|note|previens|previens|fais moi penser|mets|met|cree|decale|supprime|enleve|retire|envoie|ecris|prepare|prevois)\b")
SUJET = re.compile(r"\b(?:trajets?|routes?|trafics?|circulation|circule|bouchons?|embouteillages?|bouchonne|itineraires?|waze|ca roule|roule)\b")
DUREE = re.compile(r"\bcombien (?:de )?(?:temps|minutes?|km|kilometres?)\b|\ben combien\b|\b(?:quelle|quel) heure\b|\bquand\b")
ALLER = re.compile(r"\b(?:aller|rendre|arrive[rs]?|arriverai|arriverais|arriverait|serai|serais|suis|rentre[rs]?|rentree?s?|rentrerai|rentrerais|venir|en voiture|de voiture)\b")
RENTRER = re.compile(r"\b(?:rentre[rs]?|rentree?s?|rentrant|rentrerai|rentrerais|retour|retourner|chez (?:moi|nous)|(?:a |jusqu a |pour |vers )?(?:la |ma |mon )?(?:maison|domicile))\b")
MOTS = PETITS | set("""trajet trajets route routes trafic trafics circulation circule bouchon bouchons embouteillage embouteillages bouchonne itineraire waze roule rouler temps combien minutes minute heure
quelle quel quand aller rendre arrive arriver arrives arriverai arriverais serai serais suis rentrer rentre rentres rentree rentrees rentrant rentrerai rentrerais retour retourner venir voiture maison domicile
jusqu carte plan avec comment comme va bien mal charge chargee chargees dense fluide libre degage degagee chaud normal normale correct correcte beaucoup monde peu trop pars partir partant part partirais partais met mettre mets mettrais
faut faudrait prend prendre prendra prendrait reste restant long longue estime estimation estimee kilometres km distance loin dites direct problemes probleme soucis souci ralentissement ralentissements accident accidents
propose propre dernier derniere calcule calculer afficher montrer habitude tot tard ete dois devrais devrait vite boulot la leur ils aujourd hui actuel actuelle temps reel sens ouais allez""".split())
# « trajet pour X », « combien de temps pour aller à X », « des bouchons vers X »
VERS = re.compile(r"(?:.*\b)?(?:aller|rendre|route|routes|trajet|trafic|circulation|bouchons?|embouteillages?|itinéraire|waze|voiture|venir|arrive|arriver|arriverai|serai|temps|minutes|ça roule|sur la route)\s+"
                  r"(?:pour (?:aller |me rendre |nous rendre )?|jusqu'(?=[aàe]))?(?:(à la |à l'|aux |au |à |en |chez |vers la |vers les |vers le |vers l'|vers |pour la |pour les |pour le |pour l'|pour |dans le |dans la |dans |direction |sur )(?!combien|quand|quelle))(.+)$")
JOUR = r"(?:demain|après-demain|apres-demain|après demain|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?: (?:matin|midi|après-midi|soir|prochain))?"
HEURE = re.compile(r"\b(?:(?:en partant|si (?:je|on) (?:pars?|partais|partait|rentre)|(?:en )?partant|départ) )?(?:(?:pour|vers|à|a|de|dès) )?([01]?\d|2[0-3]) ?(?:h(?:eures?)?|:) ?([0-5]\d)?\b")
AUTRUI = re.compile(r"\b(?:il|elle|ils|elles|tout le monde) (?:\w+ )?(?:rentre|arrive|sera|serait)\b|\b(?:est|sont|es) (?:t )?(?:il|elle|ils|elles)\b|\b(?:il|elle|ils|elles) (?:est|sont)\b|\bla rentree\b")  # quelqu'un d'autre, un colis, l'école
SERVICE = set("integration acces accede relie reliee connecte connectee connexion lien lie branche utilise utiliser application appli app marche fonctionne installe service un une donnees".split())  # « tu as Waze ? »
CHEZ = re.compile(r"^(?:(?:la |ma |notre |mon )?(?:maison|domicile)|moi|nous|chez (?:moi|nous)|home)$")


def nettoyer(texte):
    t = " " + str(texte or "").lower().replace("’", "'").replace("\n", " ") + " "
    t = re.sub(r"[?!…]+", " ", t)
    t = re.sub(r"(?<!\d),|[,;](?=\s)", " ", t)
    t = re.sub(r"\.(?=\s)", " ", t)
    t = re.sub(r"\s(?:point d'interrogation|point d'exclamation|virgule|point final)(?=\s)", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def lire(texte, n, avant=False):
    """→ {"genre": "waze"} (« tu as Waze ? »), {"genre": "ou"} (vers où ?), {"genre": "trajet", "maison", "vers", "jour", "heure"} ou None.
    avant : on vient de parler d'un trajet (« et pour Lyon ? », « et à 18 h ? »)."""
    t = nettoyer(texte)
    p = plat(t)
    if not p or len(p) > 170 or p.startswith("a propos du ") or ORDRE.match(p) or AILLEURS.search(p) or AUTRUI.search(p):
        return None
    # le moment, mis à part : il ne sert ni à trouver le lieu, ni à juger les mots
    jour, heure = "", ""
    m = re.search(r"\b" + JOUR + r"\b", t)
    if m:
        jour = m[0].replace("apres-demain", "après-demain").replace("après demain", "après-demain")
        t = t.replace(m[0], " ", 1)
    m = HEURE.search(t)
    if m:
        heure = f"{int(m[1])}h{m[2] or ''}" if (m[2] or "00") != "00" else f"{int(m[1])}h"
        t = t[:m.start()] + " " + t[m.end():]
        d = n.replace(hour=int(m[1]), minute=int(m[2] or 0), second=0, microsecond=0)
        if not jour and abs((d - n).total_seconds()) <= 1800:  # « à 16 h », et il est 15 h 46 : c'est maintenant
            heure = ""
        elif not jour and d < n:
            heure = "" if (n - d).total_seconds() < 3600 else heure
    elif not jour and re.search(r"\bce soir\b", t):
        jour = "ce soir"
    en_voiture = bool(re.search(r"\b(?:en|de) voiture\b", p))  # 0.38.1
    t = re.sub(r"\b(?:pour |d')?aujourd'hui\b|\b(?:ce soir|ce matin|cet après-midi|tout de suite|maintenant|là maintenant|en ce moment|en (?:partant|voiture)|actuellement|s'il te plaît|s'il te plait|stp|svp|merci|avec le trafic|avec les bouchons|avec waze|sur waze|dans waze|via waze|par waze)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    p = plat(t)
    suite = re.match(r"^(?:et |ok |du coup |sinon )+(?:(?:pour|vers|jusqu'à|à|au|aux|en) .+|chez .+)$", t) if avant else None
    if avant and re.fullmatch(r"(?:(?:et|ok|du coup|sinon|si je pars|en|a|pour|vers|la) ?)*", p) and (jour or heure):
        return {"genre": "trajet", "suite": True, "jour": jour, "heure": heure}
    sujet = bool(SUJET.search(p)) or en_voiture and bool(DUREE.search(p))
    if not sujet and not (DUREE.search(p) and ALLER.search(p)) and not suite:
        if not (avant and re.fullmatch(r"(?:et )?(?:pour )?rentrer(?: (?:chez moi|a la maison))?", p)):
            return None
    reste = lambda x: [w for w in plat(x).split() if w not in MOTS and not w.isdigit()]
    # vers un lieu dit
    v = VERS.match(t)
    if not v and suite:
        v = re.match(r"^(?:et |ok |du coup |sinon )+(?:pour aller |pour |jusqu')?(à la |à l'|aux |au |à |en |chez |vers |pour )?(.+)$", t)
    if v:
        prep, x = (v[1] or "à "), v[2].strip(" '-.")
        x = re.sub(r"^(?:aller|me rendre|nous rendre|rentrer)(?: |$)", "", x)
        x = re.sub(r"^(?:à la |à l'|aux |au |à |en |chez )", lambda k: "", x) if prep.strip() in ("pour", "vers") and re.match(r"^(?:à|au|aux|en|chez)\b", x) else x
        x = re.sub(r"\s+(?:ça donne quoi|c'est (?:comment|bon|ok)|ça roule.*|ça bouchonne.*|c'est combien.*|combien (?:de )?(?:temps|minutes).*|il y a (?:du|des) .*|y a (?:du|des) .*|est[- ](?:ce )?.*)$", "", x)
        avant_v = t[:v.start(1) if v[1] else v.start(2)]
        if CHEZ.match(x) or (prep == "chez " and x in ("moi", "nous")):
            return None if reste(t) else {"genre": "trajet", "maison": True, "vers": "", "jour": jour, "heure": heure}
        # un lieu : court, avec au moins un mot qui n'est pas de la phrase elle-même, et tout ce qui précède est expliqué
        if x and len(x.split()) <= 9 and (reste(x) or re.match(r"^(?:mon |ton |le |l'|la )?(?:travail|boulot|bureau|drive)$", x)) and not reste(avant_v) and not re.search(r"\b(?:que|qui|quoi|est-ce|je|tu|il|elle|on|mais|donc)\b", x):
            a = {"vers la ": "à la ", "pour la ": "à la ", "dans la ": "à la ", "vers le ": "au ", "pour le ": "au ", "dans le ": "au ", "vers les ": "aux ", "pour les ": "aux ", "vers l'": "à l'", "pour l'": "à l'", "vers ": "à ", "pour ": "à ", "direction ": "à ", "sur ": "à ", "dans ": "à "}.get(prep, prep)
            return {"genre": "trajet", "maison": False, "vers": a + x, "jour": jour, "heure": heure}
    if "waze" in p.split() and not re.search(r"\b(?:trajets?|routes?|trafics?|bouchons?|embouteillages?|combien|quand|rentrer)\b", p) and not set(reste(t)) - SERVICE:
        return {"genre": "waze"}
    if reste(t):  # un mot inconnu : pas sûr que ce soit ça
        return None
    if RENTRER.search(p):
        return {"genre": "trajet", "maison": True, "vers": "", "jour": jour, "heure": heure}
    if sujet and not re.search(r"\bca roule\b|\broule\b", p) or DUREE.search(p) and re.search(r"\barriv", p):
        return {"genre": "ou", "jour": jour, "heure": heure}
    return None


def demande(x):
    """La phrase que le script de la maison sait lire."""
    quand = (" " + x["jour"] if x.get("jour") else "") + (f" à {x['heure']}" if x.get("heure") else "")
    return "combien de temps pour aller " + ("à la maison" if x.get("maison") else x["vers"]) + quand


def duree(m):
    return f"{m} min" if m < 60 else f"{m // 60} h" + (f" {m % 60:02d}" if m % 60 else "")


def dire(x, r, n):
    """La réponse courte, d'après ce que le script rend : {essentiel, sous, lien}."""
    dit = str(r.get("dit") or "").strip()
    m, km = int(r.get("minutes") or 0), int(r.get("km") or 0)
    if not m or not r.get("lieu") or km < 1:
        b = [y.strip() for y in re.split(r"(?<=[.!?])\s+", dit) if y.strip()] or ["Waze ne répond pas. Réessaie dans un moment."]
        return {"essentiel": b[0].rstrip("."), "sous": " ".join(b[1:]), "sait": bool(re.match(r"Tu y es", dit))}
    but = "pour rentrer" if x.get("maison") else ""
    flou = re.match(r"^Je n'ai pas trouvé .*?le plus proche\.", dit)
    futur = bool(x.get("jour") or x.get("heure"))
    out = {"essentiel": f"{duree(m)} {but}".strip() if but else f"{r['lieu']} : {duree(m)}", "sait": True}
    if futur:
        out["essentiel"] += " d'habitude"
        b = [f"{km} km. Le trafic de ce moment-là, redemande-le juste avant de partir."]
    else:
        h, plus = int(r.get("habituel") or 0), 0
        plus = m - h if h else int(r.get("bouchon") or 0)
        etat = f"Ça bouchonne, {plus} min de plus que d'habitude" if plus >= 10 else f"Un peu chargé, {plus} min de plus que d'habitude" if plus >= 4 else "Ça roule bien" if h else ""
        b = [y for y in (etat, f"Arrivée vers {n + dt.timedelta(minutes=m):%H:%M} en partant maintenant, {km} km") if y]
        b = [". ".join(b) + "."]
    out["sous"] = (flou[0] + " " if flou else "") + b[0]
    if r.get("la") and r.get("lo"):
        out["lien"] = {"t": "Ouvrir Waze", "u": f"https://waze.com/ul?ll={float(r['la'])},{float(r['lo'])}&navigate=yes"}
    return out


# « montre nos derniers échanges » : ils sont sur son écran
ECHANGES = re.compile(r"^(?:(?:ok|skynet|stp|tu peux|peux tu|est ce que tu peux|je veux|je voudrais|je peux) )*(?:(?:re)?(?:montre[rs]?|affiche[rs]?|ouvre|ouvrir|voir|retrouve[rs]?|remonte[rs]?)(?: moi)? )?"
                      r"(?:(?:tous |toutes )?(?:nos|mes|les|l) )?(?:(?:derniers?|anciens?|precedents?|dernieres?|anciennes?|precedentes?) )?(?:echanges?|conversations?|discussions?|historique(?: (?:de )?(?:nos|des) (?:echanges|conversations))?)"
                      r"(?: (?:precedents?|d avant|passes?|ensemble|stp|avec toi|s il te plait|recents?))*$")
