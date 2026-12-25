"""0.39.0 : ce que l'utilisateur a déjà répondu, pour ne pas lui redemander une chose réglée. Sans appel à Claude.

Sur un rappel qui porte un mail, deux sources passent avant le résumé du mail :
- « dit » : ce qu'il a écrit ou dicté à Skynet sur ce mail ou ce rappel (« Paiement automatique ») ;
- « suite » : la réponse qu'il a envoyée dans la même conversation, après la création du rappel.
Rien n'en est conclu : l'écran la cite avec sa date, et c'est lui qui confirme. Lecture seule."""
import datetime as dt
import re
import unicodedata
import urllib.parse
import uuid


def plat(t):
    t = unicodedata.normalize("NFD", str(t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def court(t, n):
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t if len(t) <= n else t[:n - 1].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"


def cree_le(uid):
    """L'heure de création d'une ligne de liste, gardée dans son identifiant (uuid de type 1). None sinon."""
    try:
        u = uuid.UUID(str(uid))
    except ValueError:
        return None
    if u.version != 1:
        return None
    return dt.datetime(1582, 10, 15, tzinfo=dt.timezone.utc) + dt.timedelta(microseconds=u.time // 10)


def message_id(ml):
    """Le Message-ID du mail joint à un rappel, lu dans son lien Gmail. Vide s'il n'y est pas."""
    m = re.search(r"rfc822msgid%3A([^&#\s]+)", str((ml or {}).get("l") or ""), re.I)
    mid = urllib.parse.unquote(m.group(1)).strip().strip("<>") if m else ""
    return mid if re.fullmatch(r"[^\s\"<>(){}]{5,250}", mid) else ""


# une question ou un ordre à Skynet n'apprend rien sur le sujet : seule une affirmation compte
_PAS_DIT = re.compile(
    r"^(?:ok |oui |non |et |bon |alors |stp )*(?:tu|t|vous|qui|que|quoi|quel\w*|quand|comment|combien|pourquoi|ou|est ce|c est quoi|y a|il y a|peux|pourrais|explique|montre|ouvre|cherche|trouve|"
    r"prepare|ecris|reponds?|repondre|envoie|transfere|mets?|mettre|ajoute|rajoute|rappelle|programme|decale|reporte|coche|decoche|range|garde|lis|lire|donne|dis|fais|resume|relie|lie|joins|"
    r"supprime|retire|enleve|annule|note|copie|telecharge|classe|cree|lance|arrete|stop|merci|super|parfait|test|essai)\b")
_SUJET = re.compile(r"^À propos d(?:u mail de .{2,80}? « (?P<objet>.{0,220}?) » du (?P<jour>\d\d/\d\d)|u rappel « (?P<rappel>.{1,160}?) ») : (?P<reste>.+)$", re.S)


def ce_qu_il_a_dit(fil, titre, ml, depuis=None):
    """Dans ses demandes gardées : la dernière affirmation sur ce mail ou ce rappel → {"le", "p"}, ou None."""
    objet, t0, out = plat((ml or {}).get("o")), plat(titre), None
    for x in sorted((x for x in fil or [] if isinstance(x, dict)), key=lambda x: str(x.get("le") or "")):
        if re.match(r"q[xt]", str(x.get("id"))):
            continue
        m = _SUJET.match(str(x.get("question") or "").strip())
        if not m:
            continue
        o, r = plat(m["objet"]), plat(m["rappel"])
        # l'objet et le titre peuvent être coupés dans la demande : un début assez long suffit
        if not (o and objet and (o == objet or len(o) >= 20 and objet.startswith(o)) or r and t0 and (r == t0 or len(r) >= 12 and t0.startswith(r))):
            continue
        reste = re.sub(r"\s+", " ", m["reste"]).strip()
        if "?" in reste or not 3 <= len(reste) <= 140 or _PAS_DIT.match(plat(reste)):
            continue
        try:
            le = dt.datetime.fromisoformat(str(x.get("le")))
        except ValueError:
            continue
        if depuis and le.tzinfo and le < depuis:
            continue
        out = {"le": le.strftime("%d/%m"), "p": court(reste.rstrip(" ."), 110)}
    return out


_SALUT = re.compile(r"^\s*(?:bonjour|bonsoir|salut|hello|coucou|re|ch[eè]re?)\b[^,:!.\n]{0,40}(?:[,:!.]+\s*|$)", re.I)
_FIN = re.compile(r"^(?:cordialement|bien (?:cordialement|a vous)|merci(?: (?:beaucoup|d avance|bien|a vous|a toi))?|bonne (?:journee|soiree|reception|fin de .{3,14})|belle journee|a bientot|envoye (?:de|depuis) .*|sent from .*|kind regards|best regards)$")


def sa_phrase(texte):
    """La première phrase utile d'un mail envoyé, telle quelle, sans bonjour, politesse ni signature. Vide s'il n'y en a pas."""
    fin = False
    for l in str(texte or "").split("\n"):
        for p in re.split(r"(?<=[.!?])\s+", _SALUT.sub("", l).strip()):
            q = plat(p)
            if _FIN.match(q):
                fin = True
            elif len(q) >= 3 and re.search(r"[a-z]{2}", q) and not (fin and re.fullmatch(r"(?:[A-ZÀ-Þ][\w'’-]*\s*){1,3}", p.strip())):
                return court(p.strip(" .-–"), 110)
    return ""


def sa_reponse(envoi, tz, depuis=None):
    """D'un mail qu'il a envoyé ({"date", "texte"}) → {"le", "p"}, ou None s'il est d'avant le rappel ou sans phrase utile."""
    d, p = (envoi or {}).get("date"), sa_phrase((envoi or {}).get("texte"))
    if not p or not isinstance(d, dt.datetime):
        return None
    d = d.astimezone(tz) if d.tzinfo else d.replace(tzinfo=tz)
    if depuis and d < depuis:
        return None
    return {"le": d.strftime("%d/%m"), "p": p}
