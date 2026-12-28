"""Corriger une proposition en le disant, sans Claude : « enlève le thon », « 10 avocats », « tout au Drive », « ajoute des citrons ».
Prudent : si un seul mot de la phrase n'est pas compris, rend None et la phrase suit son chemin normal."""
import re

from savoir import plat

from .sources import cle, dire_quantite

OU = {"drive": "drive", "intermarche": "drive", "biocoop": "biocoop"}
NOMBRES = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10, "douze": 12, "quinze": 15, "vingt": 20}
PETITS = {"le", "la", "les", "l", "un", "une", "de", "du", "des", "d", "stp", "aussi", "plutot", "encore", "finalement", "non", "ok", "alors", "skynet", "moi", "en", "ces", "cet", "cette", "ce"}
AILLEURS = re.compile(r"\b(?:agenda|rappel\w*|sujet|note|mail|liste|volets?|chauffage|robot|tele|musique|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|demain|matin|soir|heures?|minutes?|personnes?|invites?|adultes?|enfants?)\b|\d\s?h\b")
RETIRER = r"(?:enleve|enlever|retire|retirer|supprime|supprimer|vire|sans|pas de|pas d|laisse tomber)"
AJOUTER = r"(?:ajoute|ajouter|rajoute|rajouter|il manque|il faut aussi)"
REMETTRE = r"(?:remets|remet|garde|garder|laisse)"
CHANGER = r"(?:mets|met|prends|prend|passe|change|plutot|il faut|il en faut|faut)"


def _mots(t):
    return [m for m in cle(t).split() if m not in PETITS and len(m) > 1]


def _trouver(G, t):
    """La ligne dont il parle : tous ses mots, une seule réponse possible."""
    M = _mots(t)
    if not M:
        return None
    for test in (lambda T: T == M, lambda T: all(m in T for m in M), lambda T: T and T[0] == M[0] and len(M) == 1):
        L = [g for g in G if test(_mots(g.get("titre") or ""))]
        if len(L) == 1:
            return L[0]
        if L:
            return None
    return None


def _combien(t):
    """« 2 kg de carottes » → (2, « kg », « carottes ») ; « trois citrons » → (3, « », « citrons »)."""
    m = re.match(r"^(\d+(?:[.,]\d+)?|" + "|".join(NOMBRES) + r")\s*(kg|kilos?|g|grammes?|l|litres?|cl)?\b\s*(?:de |d )?(.*)$", t.strip())
    if not m or m.group(1) in ("un", "une") and not m.group(2) and not m.group(3):
        return None, "", t.strip()
    n = float(m.group(1).replace(",", ".")) if m.group(1)[0].isdigit() else NOMBRES[m.group(1)]
    u = (m.group(2) or "")[:2].rstrip("ri") if m.group(2) else ""
    return n, {"ki": "kg", "k": "kg", "kg": "kg", "g": "g", "l": "l", "cl": "cl"}.get(u, u), re.sub(r"^(?:boites?|pots?|paquets?|sachets?|bouteilles?|barquettes?|briques?|packs?|bocaux|bocal|bottes?|filets?)\s+(?:de |d )", "", m.group(3).strip())


def corriger(gestes, phrase):
    """gestes : ceux du lot montré. → (retouches, phrase pour lui) ; ("non", …) ; None si ce n'est pas une correction sûre."""
    t = re.sub(r"\s+", " ", re.sub(r"(?<=\d),(?=\d)", "§", str(phrase or "").lower()))
    t = " ".join(plat(re.sub(r"[,;]|\bni\b", " et ", t).replace("§", " virgule ")).split()).replace(" virgule ", ".")
    t = re.sub(r"^(?:ok |alors |skynet |non |oui |mais |et )+(?=\w)", "", t).strip()
    A = [g for g in gestes if g["verbe"] == "ajouter" and g.get("sorte") == "article"]
    if re.fullmatch(r"(?:non|laisse tomber|oublie|annule|annule tout|non merci|abandonne)", t or "non"):
        return "non", "D'accord, je laisse. Rien n'a été fait."
    if AILLEURS.search(t) or len(t) > 160:
        return None
    ou = next((OU[m] for m in t.split() if m in OU), "")
    if ou and re.fullmatch(r"(?:(?:mets|met|passe|prends|prend|on prend|plutot) )?(?:tout|toute la liste|tous les articles)(?: les articles)?(?: va)? (?:au|a|chez) \w+", t) and A:
        return [{"n": g["n"], "ou": ou} for g in A], "Tout passe " + ("au Drive." if ou == "drive" else "à Biocoop.")
    s = re.sub(r"\s*\b(?:au|a|chez) (?:drive|intermarche|biocoop)\b", "", t).strip()
    B = [x.strip() for x in re.split(r"\s+et\s+", re.sub(r"^et ", "", s)) if x.strip()]
    if not B or len(B) > 12:
        return None
    R, dits, genre = [], [], ""
    for x in B:
        for k, r in (("retirer", RETIRER), ("ajouter", AJOUTER), ("remettre", REMETTRE), ("changer", CHANGER)):  # « remets le thon et ajoute des citrons » : chaque morceau a son verbe, sinon celui d'avant
            m = re.match(rf"^{r}\s+(.+)$", x)
            if m:
                genre, x = k, m.group(1)
                break
        n, u, nom = _combien(re.sub(r"^(?:moi |plutot |aussi )+", "", x))
        if len(nom.split()) > 6:
            return None
        g = _trouver([y for y in gestes], nom) if genre in ("retirer", "remettre") else _trouver(A, nom)
        if genre == "retirer":
            if not g or n:
                return None
            R.append({"n": g["n"], "garde": False})
            dits.append(f"{g['titre']} : retiré")
        elif genre == "remettre" and g and not n and not ou:
            R.append({"n": g["n"], "garde": True})
            dits.append(f"{g['titre']} : gardé")
        elif g and (n or ou):  # une ligne connue : sa quantité, son magasin
            r = {"n": g["n"], "garde": True}
            if n and u:
                r.update(quantite=n, unite=u)
            elif n:
                r["nombre"] = int(n) or 1
            if ou:
                r["ou"] = ou
            R.append(r)
            dits.append(f"{g['titre']} : " + ", ".join(y for y in ((dire_quantite(n, u) if u else f"×{int(n)}") if n else "", {"drive": "au Drive", "biocoop": "à Biocoop"}.get(ou, "")) if y))
        elif genre == "ajouter" and A and _mots(nom):  # nouveau : seulement s'il dit « ajoute », dans une liste de courses
            if g:
                R.append({"n": g["n"], "garde": True})
                dits.append(f"{g['titre']} : déjà dedans")
                continue
            v = re.sub(r"^(?:du |de la |des |de l |de |d |le |la |les |l |un |une )+", "", nom)
            vrai = _comme_dit(phrase, v)
            R.append({"ajouter": {k: y for k, y in {"titre": vrai, "nombre": int(n) if n and not u else None, "quantite": n if u else None, "unite": u or None, "ou": ou or None}.items() if y}})
            dits.append(f"{vrai} : ajouté")
        else:
            return None
    return (R, ". ".join(dits) + ".") if R else None


def _comme_dit(phrase, plate):
    """Le mot avec ses accents, tel qu'il l'a écrit."""
    M = re.findall(r"[^\W_]+", phrase)
    P = [plat(m) for m in M]
    v = plate.split()
    for i in range(len(P) - len(v) + 1):
        if P[i:i + len(v)] == v:
            plate = " ".join(M[i:i + len(v)])
            break
    return plate[:1].upper() + plate[1:]
