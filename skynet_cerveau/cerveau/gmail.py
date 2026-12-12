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
import email.policy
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


def pieces_jointes(msg):
    """Les pièces jointes d'un mail (nom, type, contenu), pour un transfert."""
    out = []
    for part in msg.iter_attachments():
        nom = part.get_filename()
        if not nom:
            continue
        try:
            data = part.get_payload(decode=True) or b""
        except Exception:
            continue
        out.append((nom, part.get_content_maintype(), part.get_content_subtype(), data))
    return out


class Gmail:
    def __init__(self, adresse, mot_de_passe, nom=""):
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
    def _dossier_tous(m):
        """Le dossier « Tous les messages » (son nom dépend de la langue du compte)."""
        typ, lignes = m.list()
        for l in lignes or []:
            t = l.decode(errors="replace") if isinstance(l, bytes) else str(l)
            if "\\All" in t:
                nom = t.rsplit(' "/" ', 1)[-1].strip()
                return nom
        return '"[Gmail]/All Mail"'

    @staticmethod
    def _lire_uid(m, uid):
        typ, data = m.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if typ != "OK" or not data:
            return None
        for d in data:
            if isinstance(d, tuple) and len(d) > 1 and d[1]:
                return email.message_from_bytes(d[1], policy=email.policy.default)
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
        m = self._imap()
        try:
            msg = None
            if uid:
                m.select("INBOX", readonly=True)
                msg = self._lire_uid(m, uid)
                if msg is not None and not self._correspond(msg, de, sujet):
                    msg = None
            if msg is None and (sujet or de):
                m.select(self._dossier_tous(m), readonly=True)
                q = []
                adr = email.utils.parseaddr(de or "")[1] or (de if adresse_valide(de) else "")
                if adr:
                    q.append(f"from:{adr}")
                if sujet:
                    q.append('subject:"' + _norm_sujet(sujet).replace('"', " ")[:120] + '"')
                typ, data = m.uid("SEARCH", "X-GM-RAW", '"' + " ".join(q).replace('"', '\\"') + '"')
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

    # -- construire et envoyer
    def _de(self):
        return email.utils.formataddr((self.nom, self.adresse)) if self.nom else self.adresse

    def _envoyer(self, msg):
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

    def nouveau(self, destinataires, sujet, texte):
        """Un nouveau mail (sans mail d'origine), aux adresses choisies par l'utilisateur."""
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
