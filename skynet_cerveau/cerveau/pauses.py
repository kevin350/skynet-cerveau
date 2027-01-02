"""0.36.0 — ce que la maison fait toute seule, et qu'il ne veut pas cette fois : « n'ouvre pas les volets demain matin », « pas d'aspirateur demain »,
« pas de réveil demain », « pas de chauffage cette nuit », « demain, grasse matinée ».

Ici, seulement la lecture de la phrase et le calcul de la pause (de quand à quand). Rien n'est lancé, rien n'est gardé dans ce fichier.
La pause elle-même est tenue par Home Assistant : elle se lève seule, même si le cerveau est arrêté."""
import datetime as dt
import re

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_J = "(?:" + "|".join(JOURS) + ")"
_QUAND = re.compile(r"\b(?:(?P<apres>apres demain)|(?P<demain>demain)|(?P<jour>" + _J + r")|(?P<noel>(?:le jour de |a )?noel)|(?P<ce>ce soir|cette nuit|ce matin|cet apres midi|aujourd hui|tout a l heure|pour la nuit|toute la nuit|pour la soiree|jusqu a demain))\b"
                    r"(?: (?P<part>matin|soir|apres midi|midi))?")
_TOUJOURS = re.compile(r"\b(?:tous les (?:jours|matins?|soirs?)|chaque (?:jour|matin|soir)|automatiquement|tout seuls?|toutes? seules?|jamais|le matin|le soir|la nuit|le week end|la journee|pour de bon|definitivement|jusqu a nouvel ordre)\b")
_VOLET = r"\b(?:volets?|stores?)\b"
_NE = r"(?:surtout )?(?:ne |n )?(?:pas |les )?(?:me |nous )?"
_PAS = r"(?: moi| nous| les| le)?(?: surtout)? (?:pas|plus|jamais)\b"
_VOLETS = (  # (ce qu'il ne veut pas, la phrase)
    ("ouvrir", re.compile(r"\bouvr(?:e|es|ez|ir|ent|ait)\b" + _PAS + r".*" + _VOLET + r"|" + _VOLET + r".*\bs? ?ouvr(?:e|ent|ir)" + _PAS + r"|\bne pas ouvrir\b.*" + _VOLET
                          + r"|\b(?:laiss|gard|mainten|maintien|rest)\w*\b.*" + _VOLET + r".*\bfermee?s?\b|" + _VOLET + r".*\brest\w*\b.*\bfermee?s?\b|\barrete[rz]? d ouvrir\b.*" + _VOLET + r"|\bsans ouvrir\b.*" + _VOLET
                          + r"|\b(?:ve(?:ux|ut)|voudrais?|faut|faudrait|doivent|doit)\w* (?:surtout )?pas\b.*\bouvr\w*" + r"(?=.*)")),
    ("fermer", re.compile(r"\bferm(?:e|es|ez|er|ent)\b" + _PAS + r".*" + _VOLET + r"|" + _VOLET + r".*\bs? ?(?:se )?ferm(?:e|ent|er)" + _PAS + r"|\bne pas fermer\b.*" + _VOLET
                          + r"|\b(?:laiss|gard|mainten|maintien|rest)\w*\b.*" + _VOLET + r".*\bouverte?s?\b|" + _VOLET + r".*\brest\w*\b.*\bouverte?s?\b|\barrete[rz]? de fermer\b.*" + _VOLET + r"|\bsans fermer\b.*" + _VOLET
                          + r"|\b(?:ve(?:ux|ut)|voudrais?|faut|faudrait|doivent|doit)\w* (?:surtout )?pas\b.*\bferm\w*" + r"(?=.*)")),
)
_C = r"\b(?:chauffage|clim)\b"
_CHAUFFAGE = re.compile(r"\b(?:allum|rallum|mets|mett|remets|remett|lanc|relanc|demarr|redemarr|chauff)\w*" + _PAS + r".*" + _C + r"|\b(?:pas|sans|plus|jamais) (?:de |du )?(?:chauffage|clim)\b|" + _C + r".*\bs? ?(?:r?allum|relanc|demarr)\w*" + _PAS
                        + r"|\blaiss\w* .*" + _C + r".*\b(?:coupee?|eteinte?|arretee?|off)\b|\bchauffe" + _PAS + r"|\b(?:coup|arret|etei|suspend)\w* .*" + _C + r".*\b(?:cette nuit|pour la nuit|toute la nuit|pour la soiree|jusqu a demain)\b")
_ROB = r"\b(?:aspirateurs?|robots?|menage)\b"
_ROBOTS = re.compile(r"\b(?:lanc|pass|demarr|fai|envo|sor|aspir|nettoi|nettoy|lav)\w*" + _PAS + r"(?=.*(?:" + _ROB + r"|\b(?:salle|couloir|cuisine|salon|entree|toilettes|etage|bas|maison|tout)\b))|\b(?:pas|sans|plus|jamais) (?:d |de |le |les |l )?" + _ROB
                     + r"|\b(?:evite[rz]?|saute[rz]?|annule[rz]?|zappe[rz]?|supprime[rz]?|enleve[rz]?|suspen\w*) .*" + _ROB + r"(?=.*\b(?:demain|ce soir|cette nuit|aujourd hui|ce matin|du (?:matin|soir)|de \d{1,2} ?h|" + _J + r")\b)|\blaiss\w* .*" + _ROB + r".*\b(?:tranquilles?|base|dormir|repos|chargent?|arretee?s?|coupee?s?)\b|" + _ROB + r".*\b(?:pass|part|parten|demarr|se lanc)\w*" + _PAS)
_REVEIL = re.compile(r"\b(?:pas|sans|plus|jamais) (?:de |d |le |mon )?reveil\b|\b(?:ne )?(?:me|nous) reveille[rsz]?" + _PAS + r"|\b(?:annul|coup|saut|enlev|supprim|desactiv|retir)\w* (?:le |mon |du )?reveil (?:de |pour |du )?(?=demain|apres|cette|" + _J + r")|\b(?:mets|programme|active)" + _PAS + r" (?:le |de |mon )?reveil\b|\breveil .*\bsonn\w*" + _PAS)
_SAPIN = (("allume", re.compile(r"\b(?:laiss|gard)\w* .*\bsapin\b.*\ballumee?\b|\b(?:eteins?|eteindre|eteint|coupe[rz]?)" + _PAS + r".*\bsapin\b|\bsapin\b.*\brest\w* allumee?\b|\ballum\w* .*\bsapin\b.*\bjusqu a\b")),
          ("eteint", re.compile(r"\ballum\w*" + _PAS + r".*\bsapin\b|\bpas de sapin\b|\blaiss\w* .*\bsapin\b.*\beteint\b")))
_JUSQUA = re.compile(r"\bjusqu (?:a|au) (?:(?P<h>\d{1,2}) ?h(?:eures?)? ?(?P<m>\d{2})?|(?P<mi>minuit))\b")
_GRASSE = re.compile(r"\bgrasse mat(?:inee|ine|in)?\b|\b(?:laisse|laissez) (?:nous|moi|les filles|tout le monde) dormir\b|\b(?:on|je) (?:dort|dors|se leve|me leve|veut dormir|veux dormir|va dormir|vais dormir)\b.* tard\b|\bne (?:nous|me) reveille[rz]? pas\b")
_ORDRE_GRASSE = re.compile(r"\b(?:laisse|laissez) (?:nous|moi|les filles|tout le monde) dormir\b|\bne (?:nous|me) reveille[rz]? pas\b|\b(?:prepare|mets|programme|active)\b.*\bgrasse mat")
_QUESTION = re.compile(r"^(?:est ce|pourquoi|quand|comment|combien|qui|que (?!les volets|le chauffage|la maison|l aspi|le robot)|quoi|quel|quels|quelle|quelles|a quelle|c est quoi|si )\b")
_AILLEURS = re.compile(r"\b(?:rappelle|rappel|note|liste|courses|drive|mails?|mail|fil|recettes?|idees?|mission|brief|agenda|dis a|ecris|reponds)\b")


_CONSTAT = re.compile(r"^(?:(?:et|mais|bon|alors|demain|euh|ben) )*(?:je n ai|j ai|je ne (?!veux)|on n a|on ne (?!veut)|il n y a|y a|il ne|elle ne|ils ne|elles ne|tu n as|(?:les )?(?:volets?|stores?) (?:ne )?(?:s |se )|(?:le )?(?:chauffage|robot|reveil) (?:ne|n) )")
_AVANT = re.compile(r"\bavant (?:(?P<h>\d{1,2}) ?h(?:eures?)? ?(?P<m>\d{2})?|(?P<midi>midi))\b")


def lire(t, n):
    """t : la phrase mise à plat (savoir.plat). → {"quoi", "sens", "part", "date", "toujours", "un", "dit"} ou None : ce n'est pas ce genre de demande."""
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    if not t or len(t.split()) > 18 or _QUESTION.match(t) or _AILLEURS.search(t):
        return None
    quoi = sens = ""
    m = None
    if _GRASSE.search(t):
        quoi, sens = "grasse", "ordre" if _ORDRE_GRASSE.search(t) else ""
    else:
        for s, r in _VOLETS:
            m = r.search(t) if re.search(_VOLET, t) else None
            if m:
                quoi, sens = "volets", s
                break
        for s, r in _SAPIN if not quoi else ():
            m = r.search(t)
            if m:
                quoi, sens = "sapin", s
                break
        for k, r in (("reveil", _REVEIL), ("chauffage", _CHAUFFAGE), ("robots", _ROBOTS)):
            m = m or r.search(t)
            if m and not quoi:
                quoi = k
    if not quoi or quoi != "grasse" and _CONSTAT.match(t) and not (quoi == "volets" and re.search(r"\bdemain\b|\b" + _J + r"\b", t)):  # « les volets ne s'ouvrent pas » : une panne, pas une demande
        return None
    q = _QUAND.search(t)
    base = n.date() - dt.timedelta(days=1 if n.hour < 4 else 0)  # à 0 h 30, « demain matin » est la matinée qui vient
    j, part, dit = None, "", ""
    if q:
        dit = q[0]
        part = {"matin": "matin", "soir": "soir", "apres midi": "jour", "midi": "matin"}.get(q["part"] or "", "")
        if q["apres"]:
            j = base + dt.timedelta(days=2)
        elif q["demain"]:
            j = base + dt.timedelta(days=1)
        elif q["jour"]:
            j = base + dt.timedelta(days=(JOURS.index(q["jour"]) - base.weekday()) % 7 or 7)
        elif q["noel"]:
            j = dt.date(base.year + (1 if base > dt.date(base.year, 12, 25) else 0), 12, 25)
        else:
            j, c = base, q["ce"]
            part = "soir" if c in ("ce soir", "pour la soiree") else "nuit" if "nuit" in c or c.startswith("jusqu") else "matin" if c == "ce matin" else "jour"
            if part == "matin":
                j = n.date()
    av = _AVANT.search(t)
    avant = (12, 0) if av and av["midi"] else (int(av["h"]), int(av["m"] or 0)) if av and int(av["h"]) < 24 and int(av["m"] or 0) < 60 else None
    if avant and j is None:  # « pas d'aspirateur avant 10 h » : ce matin s'il est encore temps, sinon demain
        j = n.date() if dt.time(*avant) > n.time() else base + dt.timedelta(days=1)
        part = part or ("matin" if avant[0] <= 12 else "soir")
    ju = _JUSQUA.search(t)
    jusqua = (0, 0) if ju and ju["mi"] else (int(ju["h"]), int(ju["m"] or 0)) if ju and int(ju["h"]) < 24 and int(ju["m"] or 0) < 60 else None
    toujours = bool(not q and (_TOUJOURS.search(t) or re.search(r"\b(?:plus (?!tard|fort|haut|bas|chaud|doucement)|jamais\b)", t)))
    return {"quoi": quoi, "sens": sens, "part": part, "date": j, "toujours": toujours, "dit": dit, "avant": avant, "jusqua": jusqua,
            "un": bool(quoi == "volets" and re.search(r"\b(?:le|du|au) (?:volet|store)\b|\b(?:volets?|stores?) (?:de la |de l |de |du |des |d )(?!demain)", t)),
            "piece": "salle_de_bain" if quoi == "robots" and re.search(r"\bde 19 ?h", t) else "repas" if quoi == "robots" and re.search(r"\bde 20 ?h", t) else "robot_matin" if quoi == "robots" and re.search(r"\bde [67] ?h|\brobot du matin\b|\bcouloir\b", t) else "salle_de_bain" if quoi == "robots" and re.search(r"\bsalle de bain", t) else "repas" if quoi == "robots" and re.search(r"\bsalle a manger\b|\brepas\b", t) else ""}


def _a(d, h, tz, m=0):
    return dt.datetime.combine(d, dt.time(h, m), tz)


def fenetre(x, n, ferme=False):
    """→ (début ou None = tout de suite, fin). « ferme » : les volets du soir sont déjà fermés."""
    deb, fin = _fenetre(x, n, ferme)
    if x.get("avant") and not (x["quoi"] == "volets" and x["sens"] == "fermer"):  # « pas d'aspirateur avant 10 h » : la pause finit à cette heure-là
        f = dt.datetime.combine(fin.date(), dt.time(*x["avant"]), n.tzinfo)
        f = f if x["quoi"] != "chauffage" and x["quoi"] != "robots" or f <= fin else f - dt.timedelta(days=1)
        fin = f if f > (deb or n) else fin
    return deb, fin


def _fenetre(x, n, ferme=False):
    tz, d, p = n.tzinfo, x["date"], x["part"]
    base = n.date() - dt.timedelta(days=1 if n.hour < 4 else 0)
    if d is None:
        d = base + dt.timedelta(days=1) if x["quoi"] in ("reveil", "grasse") or x["quoi"] == "volets" and x["sens"] == "ouvrir" else base
    un = dt.timedelta(days=1)
    if x["quoi"] == "volets" and x["sens"] == "ouvrir":
        veille = _a(d - un, 23, tz)
        return (None if n >= veille or ferme and n.date() == (d - un) else veille), _a(d, 12, tz)
    if x["quoi"] == "volets":
        return (None if d <= base else _a(d, 12, tz)), _a(d + un, 5, tz)
    if x["quoi"] == "sapin":
        return (None if d <= base else _a(d, 12, tz)), _a(d + un, 5, tz)
    if x["quoi"] == "reveil":
        return (None if d <= base + un else _a(d - un, 12, tz)), _a(d, 12, tz)
    if x["quoi"] == "robots":
        veille = _a(d - un, 23, tz)
        deb = None if n >= veille.replace(hour=20, minute=30) else veille
        if p in ("soir", "nuit"):
            return (None if d <= base else _a(d, 12, tz)), _a(d + un, 5, tz)
        return deb, _a(d, 12, tz) if p == "matin" else _a(d + un, 5, tz)
    # chauffage
    if p in ("soir", "nuit"):
        return (None if d <= base else _a(d, 18, tz)), _a(d + un, 5, tz)
    return (None if d <= base or x.get("avant") and d <= base + un else _a(d, 0, tz)), _a(d, 12, tz) if p == "matin" else _a(d + un, 5, tz)


def ligne(k, debut, fin):
    """L'ordre pour la maison : « auto:volets:d202612242300_j202612251200 »."""
    f = "%Y%m%d%H%M"
    return f"auto:{k}:" + (f"d{debut.strftime(f)}_" if debut else "") + f"j{fin.strftime(f)}"


def moment(q, n):
    """« 12:00 », « demain 05:00 », « samedi 12:00 »."""
    k = (q.date() - n.date()).days
    return ("" if k == 0 else "demain " if k == 1 else JOURS[q.weekday()] + " ") + q.strftime("%H:%M")


def quel_moment(x, n):
    """Le moment tel qu'il se dit : « demain matin », « ce soir », « samedi »."""
    base = n.date() - dt.timedelta(days=1 if n.hour < 4 else 0)
    d, p = x["date"], x["part"]
    if x["quoi"] == "volets":
        p = "matin" if x["sens"] == "ouvrir" else "soir"
    elif x["quoi"] in ("reveil", "grasse"):
        p = "matin" if x["quoi"] == "grasse" else ""
    d = d or (base + dt.timedelta(days=1) if x["quoi"] in ("reveil", "grasse") or x["quoi"] == "volets" and x["sens"] == "ouvrir" else base)
    k = (d - base).days
    nomme = re.search(r"\b" + _J + r"\b", x.get("dit") or "")
    if nomme:
        return nomme[0] + (" " + {"nuit": "soir"}.get(p, p) if p in ("matin", "soir", "nuit") else "")
    if k <= 0:
        return {"soir": "ce soir", "nuit": "cette nuit", "matin": "ce matin"}.get(p, "aujourd'hui")
    j = "demain" if k == 1 else "après-demain" if k == 2 else JOURS[d.weekday()]
    return (f"dans la nuit de {j}" if p == "nuit" else f"{j} {p}" if p in ("matin", "soir") else j)
