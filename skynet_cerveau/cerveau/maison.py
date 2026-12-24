"""0.33.0 — les phrases de la maison (musique, son, minuteurs, questions sur l'état de la maison).

Le cerveau ne tient aucune liste de phrases : il demande à Home Assistant si la phrase est une de celles que l'assistant
vocal de la maison connaît déjà (commande « debug » de l'agent local : elle reconnaît, elle ne lance rien), et de quelle
automatisation elle vient. Seules les automatisations de PHRASES comptent ; tout le reste part en question comme avant.
Le cerveau ne lance rien lui-même : il publie la phrase reconnue, une automatisation de la maison la fait et dépose sa réponse.

0.34.0 — les commandes (robots, volets, chauffage, télé, recharge, silence des caméras). La phrase est d'abord posée « à blanc » :
la même automatisation dit ce qu'elle ferait, sans rien lancer (réponse « §{json} »). Le cerveau répond aussitôt, puis publie l'ordre
avec le temps laissé pour annuler. Clés du json : t titre, s détail, f titre une fois fait, l ligne « module:cible:ordre »,
v tout de suite, c toujours une confirmation, r rien à faire (déjà fait, impossible), q + choix = il faut préciser.
"""

import base64
import difflib
import json
import os
import re
import socket
import ssl
import struct
import time
import unicodedata
import urllib.parse

# automatisation des phrases → "" : Skynet la fait faire ; sinon ce qu'il laisse encore à l'autre assistant
PHRASES = {
    "automation.voix_questions_et_musique": "",
    "automation.minuteur_maison_voix": "",
    "automation.voix_etat_de_la_maison_et_recap": "",
    "automation.voix_aspirateurs": "",
    "automation.voix_repas_termine_nettoyage_de_la_salle_a_manger": "",
    "automation.voix_tondeuse": "la tondeuse",
    "automation.voix_volets": "",
    "automation.voix_chauffage_et_clim": "",
    "automation.voix_cameras_tele_et_voiture": "",
}
COMMANDES = {"automation.voix_aspirateurs", "automation.voix_repas_termine_nettoyage_de_la_salle_a_manger", "automation.voix_volets",
             "automation.voix_chauffage_et_clim", "automation.voix_cameras_tele_et_voiture"}  # d'abord à blanc, puis le temps d'annuler
LIGNE = re.compile(r"^(?:volet|chauffage|robot|tele|recharge|cameras):[a-z0-9_]*:[a-z0-9_]*$")
INCONNU = "§inconnu"  # réponse d'une phrase maison qui n'a pas compris le détail (« il fait combien à Lyon ») : la demande part en question
# « nettoie ma boîte mail » ressemble à un ordre de robot : ces mots-là restent des demandes à Skynet
A_SKYNET = re.compile(r"\b(mails?|e-?mails?|messages?|rappels?|agenda|colis|missions?|dossiers?|factures?|recettes?|courses)\b")
ETAPES = {"joue": "Je lance la musique", "stop_musique": "Je coupe la musique", "son_niveau": "Je règle le son",
          "son_relatif": "Je règle le son", "suivant": "Je passe au suivant", "lancer": "Je lance le minuteur"}


class Socket:
    """Le strict nécessaire du protocole WebSocket, sans dépendance."""

    def __init__(self, url, delai=6):
        u = urllib.parse.urlsplit(url)
        port = u.port or (443 if u.scheme == "wss" else 80)
        self.s = socket.create_connection((u.hostname, port), delai)
        if u.scheme == "wss":
            self.s = ssl.create_default_context().wrap_socket(self.s, server_hostname=u.hostname)
        self.s.settimeout(delai)
        cle = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {u.path or '/'} HTTP/1.1\r\nHost: {u.hostname}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {cle}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.tampon = b""
        while b"\r\n\r\n" not in self.tampon:
            self._recevoir()
        tete, self.tampon = self.tampon.split(b"\r\n\r\n", 1)
        if b" 101 " not in tete.split(b"\r\n", 1)[0] + b" ":
            raise OSError("connexion refusée : " + tete.split(b"\r\n", 1)[0].decode(errors="replace"))

    def _recevoir(self):
        b = self.s.recv(65536)
        if not b:
            raise OSError("connexion fermée")
        self.tampon += b

    def _lire(self, n):
        while len(self.tampon) < n:
            self._recevoir()
        r, self.tampon = self.tampon[:n], self.tampon[n:]
        return r

    def envoyer(self, objet, code=1):
        d = objet if isinstance(objet, bytes) else json.dumps(objet).encode()
        m = os.urandom(4)
        n = len(d)
        tete = bytes([0x80 | code]) + (bytes([0x80 | n]) if n < 126 else bytes([0xFE]) + struct.pack(">H", n) if n < 65536
                                       else bytes([0xFF]) + struct.pack(">Q", n))
        self.s.sendall(tete + m + bytes(b ^ m[i % 4] for i, b in enumerate(d)))

    def lire(self):
        morceaux = b""
        while True:
            a, b = self._lire(2)
            n = b & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._lire(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._lire(8))[0]
            d = self._lire(n)
            code = a & 0x0F
            if code == 8:
                raise OSError("connexion fermée")
            if code == 9:
                self.envoyer(d, 10)
                continue
            if code == 10:
                continue
            morceaux += d
            if a & 0x80:
                return json.loads(morceaux.decode())

    def fermer(self):
        try:
            self.envoyer(struct.pack(">H", 1000), 8)
            self.s.close()
        except OSError:
            pass


def adresse_ws(url_api):
    """http://supervisor/core/api → ws://supervisor/core/websocket ; http://hote:8123/api → ws://hote:8123/api/websocket"""
    u = url_api.rstrip("/")
    u = u[:-len("/core/api")] + "/core/websocket" if u.endswith("/core/api") else u + "/websocket"
    return re.sub(r"^http", "ws", u)


def nettoyer(texte):
    """La phrase telle que l'assistant vocal l'entendrait : sans le nom de Skynet ni la politesse."""
    t = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip()
    t = re.sub(r"^(?:(?:dis|hey|ok)\s+)?skynet\b[\s,:.]*", "", t, flags=re.I)
    t = re.sub(r"[\s,]*(?:s'il te pla[iî]t|stp|merci)?[\s.!?]*$", "", t, flags=re.I)
    return t.strip()


class Maison:
    def __init__(self, url_api, jeton, journal=print):
        self.url, self.jeton, self.log = adresse_ws(url_api), jeton, journal
        self.table, self.table_le = {}, 0.0

    def demander(self, commandes, delai=6):
        """Plusieurs commandes de lecture dans une seule connexion ; None à la place de celles qui échouent."""
        s = Socket(self.url, delai)
        try:
            s.lire()  # auth_required
            s.envoyer({"type": "auth", "access_token": self.jeton})
            r = s.lire()
            if r.get("type") != "auth_ok":
                raise OSError("jeton refusé")
            for i, c in enumerate(commandes, 1):
                s.envoyer(dict(c, id=i))
            rep, fin = {}, time.time() + delai
            while len(rep) < len(commandes) and time.time() < fin:
                m = s.lire()
                if m.get("type") == "result":
                    rep[m.get("id")] = m.get("result") if m.get("success") else None
            return [rep.get(i) for i in range(1, len(commandes) + 1)]
        finally:
            s.fermer()

    def relire_table(self):
        """Les phrases de chaque automatisation, telles qu'elles sont en ce moment : rien n'est recopié ici."""
        noms = list(PHRASES)
        t = {}
        for nom, r in zip(noms, self.demander([{"type": "automation/config", "entity_id": n} for n in noms])):
            c = (r or {}).get("config") or {}
            for d in c.get("triggers") or c.get("trigger") or []:
                if (d.get("trigger") or d.get("platform")) != "conversation":
                    continue
                cmds = d.get("command") or []
                for p in [cmds] if isinstance(cmds, str) else cmds:
                    t.setdefault(p, (nom, str(d.get("id") or "")))
        if t:
            self.table, self.table_le = t, time.time()
        return self.table

    def reconnaitre(self, texte):
        """{"phrase", "genre", "refus"} si c'est une phrase de la maison, sinon None. Ne lance rien."""
        phrase = nettoyer(texte)
        if not phrase or len(phrase) > 160 or "\n" in str(texte).strip():
            return None
        r = self.demander([{"type": "conversation/agent/homeassistant/debug", "language": "fr", "sentences": [phrase]}])[0]
        x = ((r or {}).get("results") or [None])[0]
        if not x or not x.get("match") or x.get("source") != "trigger":
            return None
        p = x.get("sentence_template") or ""
        if p not in self.table or time.time() - self.table_le > 600:
            self.relire_table()
        if p not in self.table:
            return None
        nom, genre = self.table[p]
        commande = nom in COMMANDES
        if (commande or PHRASES[nom]) and A_SKYNET.search(phrase.lower()):
            return None
        return {"phrase": phrase, "genre": genre, "refus": PHRASES[nom], "commande": commande}


# ---------------------------------------------------------------- la réponse, mise en forme pour l'échange

def _maj(t):
    return t[:1].upper() + t[1:]


def _son(t):
    """Une écriture proche de ce qu'on entend, pour rapprocher un nom mal dicté."""
    t = unicodedata.normalize("NFD", str(t or "").lower())
    t = re.sub(r"[^a-z0-9 ]", "", "".join(c for c in t if not unicodedata.combining(c)))
    for a, b in ((r"ch\b", "k"), (r"ck|qu|q|c(?![eiy])", "k"), ("ph", "f"), ("y", "i"), (r"e\b|s\b", ""), (r"(.)\1+", r"\1")):
        t = re.sub(a, b, t)
    return t.replace(" ", "")


def proches(nom, listes, k=2, seuil=0.45):
    """Les playlists de la bibliothèque les plus proches d'un nom pas trouvé."""
    a, vus = _son(nom), []
    for uri, n in listes:
        b = _son(n)
        if not a or len(b) < 2 or not re.fullmatch(r"library://playlist/\d+", str(uri)):
            continue
        s = difflib.SequenceMatcher(None, a, b).ratio()
        if len(a) > 2 and (a in b or b in a):
            s = max(s, 0.75)
        vus.append((s, n, uri))
    vus.sort(key=lambda v: -v[0])
    return [{"nom": n, "uri": u} for s, n, u in vus[:k] if s >= seuil]


def refus(quoi):
    ess, sous = "Je n'ai rien lancé", f"Pour {quoi}, demande encore à Jarvis."
    return {"essentiel": ess, "sous": sous, "maison": {"genre": "refus"}}


def absent(phrase):
    return {"essentiel": "Tu n'es pas chez toi", "sous": "Je la lance quand même à la maison ?", "maison": {"genre": "absent", "phrase": phrase}}


def mettre_en_forme(genre, phrase, r):
    """La réponse de la maison → essentiel, sous, et de quoi dessiner les gestes. None = pas compris, la demande part en question."""
    dit = re.sub(r"\s+", " ", str(r.get("dit") or "")).strip()
    if dit.startswith(INCONNU):
        return None
    if not dit:
        return {"essentiel": "La maison n'y est pas arrivée", "sous": "Regarde si c'est fait avant de redemander.", "sait": False, "maison": {"genre": "dit"}}
    court = dit[:-1] if dit.endswith(".") and not dit.endswith("..") else dit
    base = {"essentiel": court, "sous": "", "maison": {"genre": "question"}}
    if genre == "joue":
        base["maison"] = {"genre": "dit"}
        m = re.match(r"^Je (?:mets|joue) (?:la playlist |l'album |la radio )?(.+)$", court)
        if m and not court.endswith("?"):
            t = re.sub(r", à \d{1,3} ?%$", "", m.group(1))
            lieu = "bureau" if t.endswith(" dans le bureau") else "salon" if t.endswith(" au salon") else "sonos 2" if t.endswith(" sur la Sonos 2") else "partout"
            vol = r.get("vol")
            coeur = t.startswith("Coups de cœur")
            son = f"à {vol} %" if isinstance(vol, int) and 0 < vol <= 100 else ""
            base.update(essentiel=_maj(t), sous=("Le dernier cœur d'abord" + (", " + son if son else "")) if coeur else _maj(son),
                        maison={"genre": "musique", "piece": lieu})
        elif "rien trouvé" in dit:
            n = re.search(r"« (.+?) »", dit)
            nom = n.group(1) if n else ""
            ch = proches(nom, r.get("listes") or [])
            base.update(essentiel=f"Je ne trouve pas « {nom} »" if nom else court, sous="Rien n'est lancé." + (" Tu voulais dire ?" if ch else ""),
                        maison={"genre": "choix", "choix": ch})
        elif court.endswith("?"):
            base["sous"] = "Une playlist, un artiste, un titre ou une radio."
    elif genre in ("stop_musique", "son_niveau", "son_relatif", "suivant", "arreter"):
        base["maison"] = {"genre": "dit"}
    elif genre == "lancer":
        mn = r.get("minuteur") or {}
        base["maison"] = {"genre": "dit"}
        if mn.get("n") and mn.get("fin"):
            nom = str(mn.get("nom") or "").strip()
            base.update(essentiel=f"Minuteur{' ' + nom if nom else ''}, jusqu'à {mn.get('heure')}",
                        sous="Il sonne sur ton iPhone, et au salon s'il y a quelqu'un.",
                        maison={"genre": "minuteur", "n": str(mn["n"]), "nom": nom, "depuis": mn.get("depuis"), "fin": mn["fin"]})
    elif re.search(r" est au travail$", court):
        base["sous"] = "L'heure d'arrivée viendra au départ du travail."
    return base


# ---------------------------------------------------------------- 0.34.0 : les commandes, d'abord à blanc

def prevu(dit):
    """La réponse « à blanc » de la maison → dict ; None si la phrase n'est pas comprise (la demande part en question)."""
    dit = str(dit or "").strip()
    if not dit.startswith("§{"):
        return None
    try:
        d = json.loads(dit[1:])
    except ValueError:
        return None
    if not isinstance(d, dict) or not (d.get("t") or d.get("r") or d.get("q")):
        return None
    if not LIGNE.match(str(d.get("l") or "")):
        d.pop("l", None)
    return d if d.get("l") or not d.get("t") else None  # un ordre sans ligne connue ne part pas


def boutons(ligne, loin=False):
    """Les deux boutons d'une notification pour cette ligne. Loin de la maison : seulement ceux qui arrêtent."""
    if not ligne:
        return []
    mod, cible, ordre = ligne.split(":")
    va = lambda o: f"{mod}:{cible}:{o}"
    b = []
    if mod == "volet":
        b = {"fermer": [("Stop", "stop"), ("Rouvrir", "ouvrir")], "ouvrir": [("Stop", "stop"), ("Refermer", "fermer")]}.get(
            ordre, [("Ouvrir", "ouvrir"), ("Fermer", "fermer")])
    elif mod == "chauffage":
        b = {"off": [("19", "19"), ("21", "21")], "": [("19", "19"), ("21", "21")], "21": [("Arrêt", "off"), ("19", "19")], "25": [("Arrêt", "off")]}.get(
            ordre, [("Arrêt", "off"), ("21", "21")])
    elif mod == "robot" and ordre != "base" and cible:
        b = [("Arrêter", "base")]
    elif mod == "tele":
        b = [("Éteindre", "off")] if ordre == "on" else [("Allumer", "on")]
    elif mod == "recharge":
        b = [("Pause", "pause")] if ordre == "reprendre" else [("Reprendre", "reprendre")]
    elif mod == "cameras" and ordre != "reactiver":
        b = [("Réactiver", "reactiver")]
    return [{"nom": n, "l": va(o)} for n, o in b if not loin or o in ("stop", "off", "base", "pause", "reactiver")]


def commande(phrase, d, loin=False, oui=False, dicte=False):
    """(réponse à montrer, ordre à publier ou None) d'après ce que la maison a dit qu'elle ferait."""
    sous, ligne = str(d.get("s") or ""), d.get("l") or ""
    if d.get("q"):
        ch = [{"nom": str(x.get("nom"))[:30], "phrase": str(x.get("phrase"))[:120]} for x in d.get("choix") or [] if isinstance(x, dict) and x.get("phrase")][:3]
        return {"essentiel": str(d["q"]), "sous": sous, "maison": {"genre": "preciser", "choix": ch}}, None
    if d.get("r"):
        return {"essentiel": str(d["r"]), "sous": sous, "maison": {"genre": "ligne", "l": ligne, "b": boutons(ligne, loin)} if ligne else {"genre": "dit"}}, None
    t = str(d["t"])
    if not oui and (loin or d.get("c")):
        det = t + (f" ({sous[:1].lower() + sous[1:]})" if sous else "")
        if loin:
            return {"essentiel": "Tu n'es pas chez toi", "sous": f"{det} : je le fais quand même ?", "maison": {"genre": "absent", "phrase": phrase, "oui": "Oui, vas-y"}}, None
        return {"essentiel": t + " ?", "sous": sous, "maison": {"genre": "absent", "phrase": phrase, "oui": "Oui, vas-y"}}, None
    a = 0 if oui or d.get("v") else 10 if dicte else 5
    f, b = str(d.get("f") or t), boutons(ligne, loin)
    return ({"essentiel": t, "sous": sous, "maison": {"genre": "depart", "l": ligne, "a": a, "f": f, "b": b}},
            {"phrase": phrase, "l": ligne, "attente": a, "f": f, "s": sous, "b": b, "notif": bool(dicte)})
