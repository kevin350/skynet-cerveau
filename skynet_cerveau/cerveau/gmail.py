"""Envoi de mails par le Gmail de l'utilisateur (0.9.0).

Mot de passe d'application Gmail lu dans les réglages de l'app, jamais ailleurs.
- verifier() : se connecte en IMAP et en SMTP, n'envoie rien.
- original() : relit un mail reçu (IMAP, lecture seule : BODY.PEEK, rien n'est marqué lu).
- repondre() / transferer() : construisent et envoient le mail. La réponse reprend les en-têtes
  In-Reply-To et References, pour qu'elle se range dans la bonne conversation chez le destinataire.
  Gmail garde lui-même une copie dans « Messages envoyés ».
Les destinataires d'une réponse viennent toujours des en-têtes du mail d'origine, jamais d'un modèle.
"""

import email
import email.header
import email.policy
import unicodedata
import email.utils
import html
import imaplib
import re
import smtplib
from email.message import EmailMessage

IMAP_HOTE = "imap.gmail.com"
SMTP_HOTE = "smtp.gmail.com"
SMTP_PORT = 587
DELAI = 30
TEXTE_MAX = 12000
ADRESSE = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")


class ErreurGmail(Exception):
    """Erreur dite à l'utilisateur, en français simple."""


def adresse_valide(a):
    return bool(ADRESSE.match((a or "").strip()))


def _court(t, n=60):
    t = re.sub(r"\s+", " ", t or "").strip()
    return t[:n]


def _norm_sujet(s):
    s = re.sub(r"^\s*((re|tr|fwd?|réf)\s*:\s*)+", "", s or "", flags=re.I)
    return re.sub(r"\s+", " ", s).strip().lower()


def texte_de(msg, n=TEXTE_MAX):
    """Le texte lisible d'un mail : la partie texte, sinon le HTML sans balises."""
    corps = None
    try:
        corps = msg.get_body(preferencelist=("plain",))
    except Exception:
        corps = None
    if corps is not None:
        try:
            t = corps.get_content()
        except Exception:
            t = ""
    else:
        t = ""
        try:
            h = msg.get_body(preferencelist=("html",))
            if h is not None:
                t = h.get_content()
                t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
                t = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", t)
                t = html.unescape(re.sub(r"<[^>]+>", " ", t))
        except Exception:
            t = ""
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    t = re.sub(r"\n\s*\n\s*\n+", "\n\n", t).strip()
    return t[:n]


def noms_pieces(brut):
    """0.15.1 : les noms des pièces jointes lus par l'ancien décodeur de Python, qui recolle un nom coupé en plusieurs
    morceaux (RFC 2231) avant de le décoder ; le décodeur par défaut décode chaque morceau à part et abîme les accents
    (« attestation de témoin » lu « teěmoin » le 19/12)."""
    m = email.message_from_bytes(brut, policy=email.policy.compat32)
    out = []
    for p in m.walk():
        if p.is_multipart() or not p.get_filename():
            continue
        n = str(p.get_filename())
        if "=?" in n:  # mot codé (RFC 2047), que l'ancien décodeur laisse tel quel
            try:
                n = str(email.header.make_header(email.header.decode_header(n)))
            except Exception:
                pass
        out.append(unicodedata.normalize("NFC", re.sub(r"\s+", " ", n).strip()))
    return out


EXT_TYPE = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png"}


def _ext(n):
    e = n.rsplit(".", 1)[-1] if "." in n else ""
    return e if 1 <= len(e) <= 5 and e.isalnum() else ""


def _propre(n):
    """Un nom de fichier lisible en français : pas de mot codé, rien hors de l'alphabet d'Europe de l'Ouest."""
    try:
        n.encode("cp1252")
    except UnicodeEncodeError:
        return False
    return "=?" not in n and "\ufffd" not in n


def pieces_jointes(msg):
    """Les pièces jointes d'un mail (nom, type, contenu), pour un transfert."""
    out = []
    bons = list(getattr(msg, "_noms", None) or [])
    parts = [p for p in msg.iter_attachments() if p.get_filename()]
    for part in msg.iter_attachments():
        nom = part.get_filename()
        if nom:
            nom = unicodedata.normalize("NFC", str(nom))
            if len(bons) == len(parts) and part in parts:  # 0.15.1 : nom abîmé ou coupé → le nom recollé, s'il est propre
                b = bons[parts.index(part)]
                if b and _propre(b) and (not _propre(nom) or (_ext(b) and not _ext(nom))):
                    nom = b
            if not _ext(nom) and part.get_content_type() in EXT_TYPE:  # une pièce sans extension garde son type
                nom += EXT_TYPE[part.get_content_type()]
        if not nom:
            continue
        try:
            data = part.get_payload(decode=True) or b""
        except Exception:
            continue
        out.append((nom, part.get_content_maintype(), part.get_content_subtype(), data))
    return out


def piece_utile(nom, taille=None):
    """0.27.0 : une vraie pièce jointe, pas le logo d'une signature."""
    n = (nom or "").lower().strip()
    if n.endswith((".pdf", ".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods")):
        return True
    if n.endswith((".jpg", ".jpeg", ".png", ".heic")):
        return not re.match(r"(image|logo|outlook|img-)?[-_ ]?\d{0,3}\.|.*logo|.*signature|.*bandeau", n) and (taille is None or taille > 40_000)
    return False


def sans_citation(t):
    """0.27.0 : le texte d'un mail sans le mail cité dessous."""
    out = []
    t = re.split(r"\n\s*(?:le|on) [^\n]{6,120}\n?[^\n]{0,120}(?:a écrit|wrote)\s*:", t or "", maxsplit=1, flags=re.I)[0]
    for l in t.split("\n"):
        s = l.strip()
        if re.match(r"(le .{6,120} a écrit\s*:?$|on .{6,120} wrote:?$|-{3,} ?(message|forwarded|original))", s, re.I) and "forwarded" not in s.lower():
            break
        if out and re.match(r"de\s*:\s*.+", s, re.I) and len(" ".join(out)) > 20:
            break
        if s.startswith(">") or (re.match(r"le (lun|mar|mer|jeu|ven|sam|dim)", s, re.I) and "@" in s):
            continue
        out.append(l)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


class Gmail:
    def __init__(self, adresse, mot_de_passe, nom=""):
        self.dernier_msgid = None
        self.adresse = (adresse or "").strip()
        self.mdp = re.sub(r"\s+", "", mot_de_passe or "")  # Google l'affiche par blocs de 4
        self.nom = (nom or "").strip()

    def pret(self):
        return adresse_valide(self.adresse) and len(self.mdp) >= 16

    # -- connexions
    def _imap(self):
        try:
            m = imaplib.IMAP4_SSL(IMAP_HOTE, timeout=DELAI)
            m.login(self.adresse, self.mdp)
            return m
        except imaplib.IMAP4.error:
            raise ErreurGmail("Gmail refuse le mot de passe d'application (IMAP).") from None
        except OSError as e:
            raise ErreurGmail(f"Gmail injoignable (IMAP) : {e}") from None

    def _smtp(self):
        try:
            s = smtplib.SMTP(SMTP_HOTE, SMTP_PORT, timeout=DELAI)
            s.starttls()
            s.login(self.adresse, self.mdp)
            return s
        except smtplib.SMTPAuthenticationError:
            raise ErreurGmail("Gmail refuse le mot de passe d'application (envoi).") from None
        except (smtplib.SMTPException, OSError) as e:
            raise ErreurGmail(f"Gmail injoignable (envoi) : {e}") from None

    def verifier(self):
        """Connexion IMAP et SMTP, sans rien lire ni envoyer."""
        if not self.pret():
            raise ErreurGmail("Adresse ou mot de passe d'application manquant dans les réglages.")
        m = self._imap()
        try:
            m.logout()
        except Exception:
            pass
        s = self._smtp()
        try:
            s.quit()
        except Exception:
            pass

    # -- relire le mail d'origine


    @staticmethod
    def _dossier(m, attribut, defaut):
        typ, lignes = m.list()
        for l in lignes or []:
            t = l.decode(errors="replace") if isinstance(l, bytes) else str(l)
            if attribut in t:
                return t.rsplit(' "/" ', 1)[-1].strip()
        return defaut

    def destinataires(self, orig):
        """Les adresses du mail (expéditeur, À, Cc), sans la sienne : [(nom, adresse)]."""
        moi = self.adresse.lower()
        vus, out = set(), []
        for x in email.utils.getaddresses([str(orig.get("From", "")), str(orig.get("To", "")), str(orig.get("Cc", ""))]):
            a = (x[1] or "").lower()
            if adresse_valide(a) and a != moi and a not in vus:
                vus.add(a)
                out.append((x[0] or "", a))
        return out

    def habituels(self, n=200, garder=8):
        """Les personnes à qui l'utilisateur écrit le plus (ses 200 derniers envois), sans lui ni les
        adresses automatiques : [{nom, adresse, nb}]. Lecture seule."""
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\Sent", '"[Gmail]/Sent Mail"'), readonly=True)
            typ, data = m.uid("SEARCH", None, "ALL")
            uids = (data[0].split() if typ == "OK" and data and data[0] else [])[-n:]
            comptes, noms = {}, {}
            moi = self.adresse.lower()
            for i in range(0, len(uids), 50):
                lot = b",".join(uids[i:i + 50]).decode()
                typ, rep = m.uid("FETCH", lot, "(BODY.PEEK[HEADER.FIELDS (TO CC)])")
                for d in rep or []:
                    if not (isinstance(d, tuple) and len(d) > 1):
                        continue
                    h = email.message_from_bytes(d[1], policy=email.policy.default)
                    for nom, a in email.utils.getaddresses([str(h.get("To", "")), str(h.get("Cc", ""))]):
                        a = (a or "").lower()
                        if not adresse_valide(a) or a == moi or re.search(r"no-?reply|ne-?pas-?repondre|notification", a):
                            continue
                        comptes[a] = comptes.get(a, 0) + 1
                        nom = (nom or "").strip().strip("'\"")
                        if nom and "@" not in nom:
                            noms[a] = nom
            top = sorted(comptes.items(), key=lambda x: -x[1])[:garder]
            return [{"nom": noms.get(a) or a.split("@")[0], "adresse": a, "nb": nb} for a, nb in top]
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def reponse_dans_conversation(self, msgid, thrid=None, apres=None):
        """Cherche une réponse d'un autre que soi dans la conversation Gmail d'un mail envoyé.
        Renvoie (thrid, None) ou (thrid, {"de", "date"}). Lecture seule."""
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            if not thrid:
                typ, data = m.uid("SEARCH", "X-GM-RAW", '"rfc822msgid:' + msgid.strip("<>").replace('"', "") + '"')
                uids = data[0].split() if typ == "OK" and data and data[0] else []
                if not uids:
                    return None, None
                typ, rep = m.uid("FETCH", uids[-1].decode(), "(X-GM-THRID)")
                t = b" ".join(x if isinstance(x, bytes) else (x[0] if isinstance(x, tuple) else b"") for x in rep or [])
                mt = re.search(rb"X-GM-THRID (\d+)", t)
                if not mt:
                    return None, None
                thrid = mt.group(1).decode()
            typ, data = m.uid("SEARCH", "X-GM-THRID", thrid)
            uids = data[0].split() if typ == "OK" and data and data[0] else []
            moi = self.adresse.lower()
            for u in reversed(uids[-20:]):
                typ, rep = m.uid("FETCH", u.decode(), "(BODY.PEEK[HEADER.FIELDS (FROM DATE)])")
                for d in rep or []:
                    if not (isinstance(d, tuple) and len(d) > 1):
                        continue
                    h = email.message_from_bytes(d[1], policy=email.policy.default)
                    de = email.utils.parseaddr(str(h.get("From", "")))
                    if (de[1] or "").lower() == moi:
                        continue
                    try:
                        quand = email.utils.parsedate_to_datetime(str(h.get("Date", "")))
                    except Exception:
                        quand = None
                    if apres is not None and quand is not None and quand <= apres:
                        continue
                    return thrid, {"de": de[0] or de[1], "date": quand.isoformat() if quand else None}
            return thrid, None
        finally:
            try:
                m.logout()
            except Exception:
                pass

    @staticmethod
    def _lire_uid(m, uid):
        typ, data = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if typ != "OK" or not data:
            return None
        for d in data:
            if isinstance(d, tuple) and len(d) > 1 and d[1]:
                msg = email.message_from_bytes(d[1], policy=email.policy.default)
                try:
                    msg._noms = noms_pieces(d[1])  # 0.15.1
                except Exception:
                    pass
                return msg
        return None

    @staticmethod
    def _correspond(msg, de, sujet):
        if msg is None:
            return False
        ok_sujet = not sujet or _norm_sujet(str(msg.get("Subject", ""))) == _norm_sujet(sujet)
        exp = email.utils.parseaddr(str(msg.get("From", "")))
        de = (de or "").lower()
        ok_de = not de or de in (exp[1] or "").lower() or de in (exp[0] or "").lower() \
            or (exp[1] or "").lower() in de or ((exp[0] or "").lower() and (exp[0] or "").lower() in de)
        return ok_sujet and ok_de

    def original(self, uid, de="", sujet=""):
        """Le mail reçu, retrouvé par son numéro dans la boîte de réception, sinon par expéditeur
        et objet dans « Tous les messages ». Lecture seule : rien n'est marqué lu."""
        try:  # un nom d'expéditeur encore codé (=?utf-8?Q?…?=) est décodé
            de = str(email.header.make_header(email.header.decode_header(de or "")))
        except Exception:
            pass
        m = self._imap()
        try:
            msg = None
            if uid:
                m.select("INBOX", readonly=True)
                msg = self._lire_uid(m, uid)
                if msg is not None and not self._correspond(msg, de, sujet):
                    msg = None
            if msg is None and (sujet or de):
                m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
                q = []
                adr = email.utils.parseaddr(de or "")[1] or (de if adresse_valide(de) else "")
                if adr:
                    q.append(f"from:{adr}")
                elif de and not sujet:
                    q.append(f'from:"{de[:60]}"')
                if sujet:
                    q.append('subject:"' + _norm_sujet(sujet).replace('"', " ")[:120] + '"')
                m.literal = " ".join(q).encode("utf-8")  # accents : recherche en UTF-8
                typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
                uids = (data[0].split() if typ == "OK" and data and data[0] else [])
                for u in reversed(uids[-5:]):
                    c = self._lire_uid(m, u.decode())
                    if self._correspond(c, de, sujet):
                        msg = c
                        break
            if msg is None:
                raise ErreurGmail("Mail d'origine introuvable dans Gmail (supprimé ou déplacé ?).")
            return msg
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def par_msgid(self, msgid):
        """0.29.0 : un mail retrouvé par son identifiant unique (deux mails du même objet ne se confondent pas).
        Lecture seule : rien n'est marqué lu. None s'il n'est plus dans Gmail."""
        mid = re.sub(r'[\s<>"]', "", msgid or "")
        if not mid:
            return None
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            typ, data = m.uid("SEARCH", "X-GM-RAW", f'"rfc822msgid:{mid}"')
            uids = data[0].split() if typ == "OK" and data and data[0] else []
            return self._lire_uid(m, uids[-1].decode()) if uids else None
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def autour(self, orig, n=6, jours=365):
        """0.15.0 : les derniers échanges avec l'expéditeur d'un mail (reçus et envoyés), pour préparer un dossier.
        Lecture seule (BODY.PEEK) : rien n'est marqué lu. Renvoie [{date, de, a, objet, texte}], du plus récent au plus ancien,
        sans le mail lui-même."""
        exp = (email.utils.parseaddr(str(orig.get("From", "")))[1] or "").lower()
        if not adresse_valide(exp) or exp == self.adresse.lower():
            return []
        msgid = str(orig.get("Message-ID", "")).strip()
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            m.literal = f"(from:{exp} OR to:{exp}) newer_than:{int(jours)}d".encode("utf-8")
            typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
            uids = (data[0].split() if typ == "OK" and data and data[0] else [])[-(n + 2):]
            out = []
            for u in reversed(uids):
                c = self._lire_uid(m, u.decode())
                if c is None or (msgid and str(c.get("Message-ID", "")).strip() == msgid):
                    continue
                out.append({"date": str(c.get("Date", ""))[:40], "de": str(c.get("From", ""))[:120],
                            "a": str(c.get("To", ""))[:160], "objet": str(c.get("Subject", ""))[:160],
                            "pieces": [p[0] for p in pieces_jointes(c)][:5], "texte": texte_de(c, 1500)})
                if len(out) >= n:
                    break
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def chercher(self, requete, n=8, jours=730):
        """0.18.0 : les mails d'une recherche Gmail (reçus et envoyés), pour une mission. Lecture seule (BODY.PEEK) :
        rien n'est marqué lu. [{uid, gm, date, de, a, cc, objet, texte, pieces}], du plus récent au plus ancien ;
        pieces = [(nom, type, sous-type, contenu)]."""
        q = re.sub(r"\bnewer_than:\S+|\bolder_than:\S+", " ", str(requete or "")).strip()[:200]
        if not q:
            return []
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            m.literal = f"({q}) newer_than:{int(jours)}d -in:spam -in:trash".encode("utf-8")
            typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
            uids = (data[0].split() if typ == "OK" and data and data[0] else [])[-int(n):]
            out = []
            for u in reversed(uids):
                us = u.decode()
                c = self._lire_uid(m, us)
                if c is None:
                    continue
                gm = ""
                try:
                    typ, rep = m.uid("FETCH", us, "(X-GM-MSGID)")
                    brut = b" ".join(x[0] if isinstance(x, tuple) else x for x in (rep or []) if isinstance(x, (bytes, tuple)))
                    mt = re.search(rb"X-GM-MSGID (\d+)", brut)
                    gm = format(int(mt.group(1)), "x") if mt else ""
                except Exception:
                    gm = ""
                out.append({"uid": us, "gm": gm, "date": str(c.get("Date", ""))[:40], "de": str(c.get("From", ""))[:160],
                            "a": str(c.get("To", ""))[:300], "cc": str(c.get("Cc", ""))[:300],
                            "objet": str(c.get("Subject", ""))[:160], "texte": texte_de(c, 1500),
                            "pieces": pieces_jointes(c)[:6]})
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def affaire(self, requetes, fils=(), connus=(), n=60, corps=14, taille_max=20_000_000):
        """0.27.0 : tous les mails d'une affaire (reçus et envoyés), par ses recherches et ses conversations. Lecture seule
        (BODY.PEEK). Le texte et les pièces jointes ne sont relus que pour les mails nouveaux (pas dans « connus »).
        [{gm, fil, date (datetime ou None), de, adr, moi, a, objet, texte, noms, pieces}], du plus ancien au plus récent."""
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            uids, fils = set(), {str(x) for x in fils or [] if str(x).isdigit()}
            for q in list(requetes or [])[:4]:
                q = str(q or "").strip()[:200]
                if not q:
                    continue
                m.literal = f"({q}) newer_than:730d -in:spam -in:trash".encode("utf-8")
                typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
                uids |= {int(x) for x in (data[0].split() if typ == "OK" and data and data[0] else [])[-int(n):]}
            if uids:
                typ, rep = m.uid("FETCH", ",".join(str(u) for u in sorted(uids)[-int(n):]), "(X-GM-THRID)")
                for x in rep or []:
                    mt = re.search(rb"X-GM-THRID (\d+)", x[0] if isinstance(x, tuple) else x if isinstance(x, bytes) else b"")
                    if mt:
                        fils.add(mt.group(1).decode())
            for f in sorted(fils)[-25:]:  # la conversation entière : ses réponses à lui y sont
                typ, data = m.uid("SEARCH", "X-GM-THRID", f)
                uids |= {int(x) for x in (data[0].split() if typ == "OK" and data and data[0] else [])}
            moi, out = self.adresse.lower(), []
            for u in sorted(uids)[-int(n):]:
                typ, rep = m.uid("FETCH", str(u), "(X-GM-MSGID X-GM-THRID X-GM-LABELS RFC822.SIZE BODYSTRUCTURE "
                                                  "BODY.PEEK[HEADER.FIELDS (FROM TO DATE SUBJECT MESSAGE-ID)])")
                meta, tete = b"", b""
                for x in rep or []:
                    if isinstance(x, tuple):
                        meta += x[0] + b" "
                        if b"HEADER.FIELDS" in x[0]:
                            tete = x[1]
                        else:
                            meta += x[1] + b" "
                    elif isinstance(x, bytes):
                        meta += x + b" "
                gm, fil = re.search(rb"X-GM-MSGID (\d+)", meta), re.search(rb"X-GM-THRID (\d+)", meta)
                if not gm or b"\\\\Draft" in meta or b"\\Draft" in meta:
                    continue
                h = email.message_from_bytes(tete, policy=email.policy.default)
                exp = email.utils.parseaddr(str(h.get("From", "")))
                try:
                    quand = email.utils.parsedate_to_datetime(str(h.get("Date", "")))
                except Exception:
                    quand = None
                sz = re.search(rb"RFC822.SIZE (\d+)", meta)
                noms = []
                for b in re.findall(rb'"(?:FILE)?NAME" "((?:[^"\\]|\\.)*)"', meta, re.I):
                    t = b.decode("utf-8", "replace")
                    try:
                        t = str(email.header.make_header(email.header.decode_header(t))) if "=?" in t else t
                    except Exception:
                        pass
                    if t and t not in noms:
                        noms.append(t)
                out.append({"uid": u, "gm": format(int(gm.group(1)), "x"), "fil": fil.group(1).decode() if fil else "", "date": quand,
                            "de": (exp[0] or exp[1] or "").strip().strip("'\""), "adr": (exp[1] or "").lower(), "moi": (exp[1] or "").lower() == moi,
                            "a": str(h.get("To", ""))[:200], "objet": re.sub(r"\s+", " ", str(h.get("Subject", ""))).strip()[:200],
                            "mid": str(h.get("Message-ID", "")).strip().strip("<>")[:200], "taille": int(sz.group(1)) if sz else 0, "noms": noms, "texte": None, "pieces": []})
            connus = set(connus or ())
            neufs = [x for x in out if x["gm"] not in connus]
            lire = {x["gm"] for x in neufs[-int(corps):]} | {x["gm"] for x in neufs if any(piece_utile(z) for z in x["noms"])}
            for x in neufs:
                if x["gm"] not in lire or x["taille"] > taille_max:
                    continue
                c = self._lire_uid(m, x["uid"])
                if c is None:
                    continue
                x["texte"] = sans_citation(texte_de(c, 6000))
                x["pieces"] = [p for p in pieces_jointes(c) if piece_utile(p[0], len(p[3]))][:6]
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def mes_reponses(self, mids):
        """0.39.0 : pour chaque Message-ID, le dernier mail envoyé par l'utilisateur dans la même conversation, après ce mail :
        {mid: {"date", "texte"} ou None}. Une seule connexion, lecture seule (BODY.PEEK) : rien n'est marqué lu."""
        m, out, moi = self._imap(), {}, self.adresse.lower()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            for mid in list(dict.fromkeys(mids))[:20]:
                if not re.fullmatch(r"[^\s\"<>(){}]{5,250}", str(mid or "")):
                    continue
                m.literal = f"rfc822msgid:{mid}".encode("utf-8")
                typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
                uid = (data[0].split() if typ == "OK" and data and data[0] else [])[-1:]
                if not uid:
                    continue
                typ, rep = m.uid("FETCH", uid[0].decode(), "(X-GM-THRID)")
                fil = re.search(rb"X-GM-THRID (\d+)", b" ".join(x[0] if isinstance(x, tuple) else x for x in rep or [] if x))
                if not fil:
                    continue
                typ, data = m.uid("SEARCH", "X-GM-THRID", fil.group(1).decode())
                out[mid] = None
                for u in reversed([x for x in (data[0].split() if typ == "OK" and data and data[0] else []) if int(x) > int(uid[0])][-12:]):
                    typ, rep = m.uid("FETCH", u.decode(), "(X-GM-LABELS BODY.PEEK[HEADER.FIELDS (FROM DATE)])")
                    meta, tete = b"", b""
                    for x in rep or []:
                        if isinstance(x, tuple):
                            meta, tete = meta + x[0], x[1]
                        elif isinstance(x, bytes):
                            meta += x
                    h = email.message_from_bytes(tete, policy=email.policy.default)
                    if b"Draft" in meta or (email.utils.parseaddr(str(h.get("From", "")))[1] or "").lower() != moi:
                        continue
                    c = self._lire_uid(m, u.decode())
                    if c is None:
                        continue
                    try:
                        quand = email.utils.parsedate_to_datetime(str(h.get("Date", "")))
                    except Exception:
                        quand = None
                    out[mid] = {"date": quand, "texte": sans_citation(texte_de(c, 4000))}
                    break
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def derniers(self, affaires):
        """0.27.0 : pour chaque affaire {id: (requetes, fils)}, l'identifiant de ses mails les plus récents (7 jours). Une connexion."""
        m, out = self._imap(), {}
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            for aid, (requetes, fils) in affaires.items():
                uids = set()
                for q in list(requetes or [])[:4]:
                    m.literal = f"({str(q)[:200]}) newer_than:7d -in:spam -in:trash -in:drafts".encode("utf-8")
                    typ, data = m.uid("SEARCH", "CHARSET", "UTF-8", "X-GM-RAW")
                    uids |= {int(x) for x in (data[0].split() if typ == "OK" and data and data[0] else [])}
                for f in list(fils or [])[-12:]:
                    typ, data = m.uid("SEARCH", "X-GM-THRID", str(f))
                    uids |= {int(x) for x in (data[0].split() if typ == "OK" and data and data[0] else [])[-3:]}
                gms = set()
                if uids:
                    typ, rep = m.uid("FETCH", ",".join(str(u) for u in sorted(uids)[-20:]), "(X-GM-MSGID X-GM-LABELS)")
                    for x in rep or []:
                        t = x[0] if isinstance(x, tuple) else x if isinstance(x, bytes) else b""
                        mt = re.search(rb"X-GM-MSGID (\d+)", t)
                        if mt and b"Draft" not in t:
                            gms.add(format(int(mt.group(1)), "x"))
                out[aid] = gms
            return out
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def piece(self, uid, nom):
        """0.18.0 : une pièce jointe d'un mail de « Tous les messages », par son numéro et son nom. Lecture seule."""
        m = self._imap()
        try:
            m.select(self._dossier(m, "\\All", '"[Gmail]/All Mail"'), readonly=True)
            c = self._lire_uid(m, str(uid))
            if c is None:
                return None
            for p in pieces_jointes(c):
                if p[0] == nom:
                    return p
            return None
        finally:
            try:
                m.logout()
            except Exception:
                pass

    # -- construire et envoyer
    def _de(self):
        return email.utils.formataddr((self.nom, self.adresse)) if self.nom else self.adresse

    def _envoyer(self, msg):
        self.dernier_msgid = str(msg.get("Message-ID", "")).strip() or None
        s = self._smtp()
        try:
            refus = s.send_message(msg)
        except smtplib.SMTPRecipientsRefused:
            raise ErreurGmail("Gmail refuse le ou les destinataires.") from None
        except smtplib.SMTPException as e:
            raise ErreurGmail(f"Envoi refusé par Gmail : {e}") from None
        finally:
            try:
                s.quit()
            except Exception:
                pass
        if refus:
            raise ErreurGmail("Gmail a refusé : " + ", ".join(refus))

    def repondre(self, orig, texte, tous=False):
        """Répond à l'expéditeur (Reply-To s'il existe), et à tous si demandé. Renvoie les destinataires."""
        texte = (texte or "").strip()
        if not texte:
            raise ErreurGmail("Réponse vide.")
        moi = self.adresse.lower()
        rt = [x for x in email.utils.getaddresses([str(orig.get("Reply-To", ""))]) if adresse_valide(x[1])]
        if not rt:
            rt = email.utils.getaddresses([str(orig.get("From", ""))])
        a = [x for x in rt if adresse_valide(x[1]) and x[1].lower() != moi]
        cc = []
        if tous:
            deja = {x[1].lower() for x in a} | {moi}
            for x in email.utils.getaddresses([str(orig.get("To", "")), str(orig.get("Cc", ""))]):
                if adresse_valide(x[1]) and x[1].lower() not in deja:
                    deja.add(x[1].lower())
                    cc.append(x)
        if not a:
            raise ErreurGmail("Pas d'adresse à qui répondre dans le mail d'origine.")
        sujet = str(orig.get("Subject", "")).strip()
        if not re.match(r"^\s*re\s*:", sujet, re.I):
            sujet = "Re: " + sujet
        msg = EmailMessage()
        msg["From"] = self._de()
        msg["To"] = ", ".join(email.utils.formataddr(x) for x in a)
        if cc:
            msg["Cc"] = ", ".join(email.utils.formataddr(x) for x in cc[:10])
        msg["Subject"] = sujet
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Message-ID"] = email.utils.make_msgid(domain=self.adresse.split("@")[-1])
        mid = str(orig.get("Message-ID", "")).strip()
        if mid:
            msg["In-Reply-To"] = mid
            refs = str(orig.get("References", "")).split() + [mid]
            msg["References"] = " ".join(refs[-20:])
        date = str(orig.get("Date", "")).strip()
        qui = str(orig.get("From", "")).strip()
        cite = "\n".join("> " + l for l in texte_de(orig, 6000).splitlines())
        msg.set_content(f"{texte}\n\nLe {date}, {qui} a écrit :\n{cite}\n")
        self._envoyer(msg)
        return [x[1] for x in a + cc]

    @staticmethod
    def _adresses(destinataires):
        a = []
        for d in destinataires or []:
            d = (d or "").strip()
            if not adresse_valide(d):
                raise ErreurGmail(f"Adresse invalide : {d[:60]}")
            if d.lower() not in [x.lower() for x in a]:
                a.append(d)
        if not a:
            raise ErreurGmail("Aucune adresse valide.")
        if len(a) > 5:
            raise ErreurGmail("5 destinataires au plus.")
        return a

    def nouveau(self, destinataires, sujet, texte, pieces=None):
        """Un nouveau mail (sans mail d'origine), aux adresses choisies par l'utilisateur.
        0.18.0 : pieces = [(nom, type, sous-type, contenu)] jointes (mail préparé par une mission)."""
        a = self._adresses(destinataires)
        texte = (texte or "").strip()
        if not texte:
            raise ErreurGmail("Message vide.")
        msg = EmailMessage()
        msg["From"] = self._de()
        msg["To"] = ", ".join(a)
        msg["Subject"] = (sujet or "").strip()[:200]
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Message-ID"] = email.utils.make_msgid(domain=self.adresse.split("@")[-1])
        msg.set_content(texte + "\n")
        for nom, maj, sous, data in pieces or []:
            msg.add_attachment(data, maintype=maj, subtype=sous, filename=nom)
        self._envoyer(msg)
        return a

    def transferer(self, orig, destinataires, texte=""):
        a = self._adresses(destinataires)
        sujet = str(orig.get("Subject", "")).strip()
        if not re.match(r"^\s*(fwd?|tr)\s*:", sujet, re.I):
            sujet = "Fwd: " + sujet
        msg = EmailMessage()
        msg["From"] = self._de()
        msg["To"] = ", ".join(a)
        msg["Subject"] = sujet
        msg["Date"] = email.utils.formatdate(localtime=True)
        msg["Message-ID"] = email.utils.make_msgid(domain=self.adresse.split("@")[-1])
        entete = ("---------- Message transféré ---------\n"
                  f"De : {orig.get('From', '')}\nDate : {orig.get('Date', '')}\n"
                  f"Objet : {orig.get('Subject', '')}\nÀ : {orig.get('To', '')}\n")
        msg.set_content(((texte or "").strip() + "\n\n" if (texte or "").strip() else "")
                        + entete + "\n" + texte_de(orig))
        total = 0
        for nom, maj, sous, data in pieces_jointes(orig):
            total += len(data)
            if total > 20 * 1024 * 1024:
                raise ErreurGmail("Pièces jointes trop lourdes pour un transfert (plus de 20 Mo).")
            msg.add_attachment(data, maintype=maj, subtype=sous, filename=nom)
        self._envoyer(msg)
        return a
