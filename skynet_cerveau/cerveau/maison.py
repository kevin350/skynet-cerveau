"""0.33.0 — les phrases de la maison (musique, son, minuteurs, questions sur l'état de la maison).

Le cerveau ne tient aucune liste de phrases : il demande à Home Assistant si la phrase est une de celles que l'assistant
vocal de la maison connaît déjà (commande « debug » de l'agent local : elle reconnaît, elle ne lance rien), et de quelle
automatisation elle vient. Seules les automatisations de PHRASES comptent ; tout le reste part en question comme avant.
Le cerveau ne lance rien lui-même : il publie la phrase reconnue, une automatisation de la maison la fait et dépose sa réponse.

0.34.0 — les commandes (robots, volets, chauffage, télé, recharge, silence des caméras). La phrase est d'abord posée « à blanc » :
la même automatisation dit ce qu'elle ferait, sans rien lancer (réponse « §{json} »). Le cerveau répond aussitôt, puis publie l'ordre
avec le temps laissé pour annuler. Clés du json : t titre, s détail, f titre une fois fait, l ligne « module:cible:ordre »,
v tout de suite, c toujours une confirmation, r rien à faire (déjà fait, impossible), q + choix = il faut préciser.

0.36.0 — une phrase mal entendue par la dictée (« respire le bureau ») est rapprochée d'une phrase de la maison : la maison doit la
reconnaître, puis dire à blanc un ordre précis ; sinon rien ne part. Deux ordres dans la même phrase sont faits l'un après l'autre.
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

import oral
import urllib.parse

# automatisation des phrases → "" : SkyOS la fait faire ; sinon ce qu'il laisse encore à l'autre assistant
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
    "automation.voix_pause_d_un_automatisme": "",
}
COMMANDES = {"automation.voix_aspirateurs", "automation.voix_repas_termine_nettoyage_de_la_salle_a_manger", "automation.voix_volets",
             "automation.voix_chauffage_et_clim", "automation.voix_cameras_tele_et_voiture", "automation.voix_pause_d_un_automatisme"}  # d'abord à blanc, puis le temps d'annuler
LIGNE = re.compile(r"^(?:volet|chauffage|robot|tele|recharge|cameras|sapin|reveil|musique|son|auto):[a-z0-9_]*:[a-z0-9_]*$")
INCONNU = "§inconnu"  # réponse d'une phrase maison qui n'a pas compris le détail (« il fait combien à Lyon ») : la demande part en question
# « nettoie ma boîte mail » ressemble à un ordre de robot : ces mots-là restent des demandes à SkyOS
A_SKYNET = re.compile(r"\b(mails?|e-?mails?|messages?|rappels?|agenda|colis|missions?|dossiers?|factures?|recettes?|courses)\b")
QUESTIONS = {"", "temp", "voiture", "four", "lave_linge", "batterie_sonos2", "duree"}  # ces phrases-là ne font que répondre
ETAPES = {"joue": "Je lance la musique", "stop_musique": "Je coupe la musique", "son_niveau": "Je règle le son", "son_enceinte": "Je règle le son",
          "son_remettre": "Je remets le son", "son_relatif": "Je règle le son", "suivant": "Je passe au suivant", "precedent": "Je reviens en arrière",
          "reprendre": "Je relance la musique", "coeur": "Je mets un cœur", "lancer": "Je lance le minuteur"}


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
    """La phrase telle que l'assistant vocal l'entendrait : sans le nom de SkyOS ni la politesse."""
    t = re.sub(r"\s+", " ", str(texte or "").replace("’", "'")).strip()
    t = re.sub(r"^(?:(?:dis|hey|ok)\s+)?(?:skynet|sk[yi] ?os)\b[\s,:.]*", "", t, flags=re.I)
    t = re.sub(r"(?:[\s,]*\b(?:s'il (?:te|vous) pla[iî]t|stp|svp|merci(?: beaucoup| d'avance)?|please))*[\s.!?]*$", "", t, flags=re.I)
    return t.strip()


# 0.36.0 : ce que la dictée entend à la place du verbe ; le reste est rapproché à l'oreille
ENTENDU = [(re.compile(r"^" + a + r"\b", re.I), b) for a, b in (
    (r"(?:respire|expire|inspire|soupire|transpire|la spire|a spire|as pire|d[ée]sire|empire|spire|aspir|aspires?[- ]moi|aspir[ée]e?s?)", "aspire"),
    (r"(?:et toi|n'est toi|net toi|n'est toit|nettoy[ée]e?s?|nettoyage(?: de)?)", "nettoie"), (r"(?:ouvert|ouvr[ée]e?s?|oeuvre|œuvre)", "ouvre"), (r"(?:ferm[ée]e?s?|terme|firme)", "ferme"),
    (r"(?:allum[ée]e?s?|alum)", "allume"), (r"(?:[ée]teint?e?s?|[ée]tain|et teint|atteins?t?)", "éteins"), (r"(?:mais|m'es|maies|mes|mai|m[ée])", "mets"), (r"(?:arr[êe]t[ée]e?s?|a rate)", "arrête"),
    (r"(?:jou[ée]e?s?|jouez|joues)", "joue"), (r"(?:charg[ée]e?s?|chargez)", "charge"), (r"(?:coup[ée]e?s?|coup|coupez|loupe)", "coupe"), (r"(?:baiss[ée]e?s?|bess|besse)", "baisse"), (r"mont[ée]e?s?", "monte"), (r"(?:lav[ée]e?s?|la veille)", "lave"))]
NOMS = ("volets", "volet", "télé", "chauffage", "sapin", "musique", "minuteur", "robot", "robots", "recharge", "voiture", "alertes", "caméras", "réveil", "aspirateur", "cuisine", "salon", "bureau",
        "couloir", "entrée", "toilettes", "garage", "salle de bain", "salle à manger", "salle de jeux", "chambre", "étage", "maison", "playlist", "son", "volume")


# 0.36.0 : la musique demandée autrement que « joue … » (« mets du jazz dans le bureau », « je veux écouter Untel »), ramenée à une phrase que la maison connaît
_DEMANDE = re.compile(r"^(?:(?:ok|bon|allez|alors|hop|et|euh|dis|vas[- ]y|tiens|du coup|maintenant|ah|oui|non|plut[ôo]t|finalement|en fait|tu peux|tu pourrais|peux-tu|est-ce que tu peux|on peut)[\s,]+)*"
                      r"(?:(?P<ecoute>(?:(?:je|on) (?:veux|veut|voudrais?|voulais?) (?:bien )?|j'aimerais (?:bien )?|j'ai (?:bien |trop )?envie d'|fais[- ](?:moi |nous )?)[ée]couter|(?:on )?[ée]coute[rz]?|balance)"
                      r"|(?P<met>mets|mettre|mettez|(?:on )?met|(?:on )?lance[rz]?|passer?|envoie|(?:je|on) (?:veux|veut|voudrais?)(?: mettre)?|j'ai (?:bien |trop )?envie(?: de mettre)?|joue[rz]?))\b"
                      r"(?:[- ](?:moi|nous)\b)?\s*(?P<quoi>.+)$", re.I)
_ENCEINTE = re.compile(r"\s+(?:(?:dans|sur|au|à|a) (?:le |la |les |l'|toute la |toutes les )?(?:(?:sonos|enceintes?)(?: (?:(?:du |de la )?(?:bureau|salon)|2|deux))?|bureau|salon|maison|roam(?: 2)?|portable)|partout(?: dans (?:toute )?la maison)?)$", re.I)
_SANS_ENCEINTE = re.compile(r"\s+(?:(?:dans|sur) (?:la |le |ma |mon |notre |sa |l')?(?:terrasse|jardin|garage|chambre(?: (?:de |d')?[\wà-ÿ]+)?|salle de (?:bains?|jeux)|salle à manger|cuisine|buanderie|couloir|entr[ée]e|douche)|à la cuisine|au garage|dehors|au jardin)$", re.I)
_VOLUME = re.compile(r"\s+(?:à|a) \d{1,3}\s*(?:%|pour ?cents?)?$", re.I)
_GENRES = re.compile(r"^(?:jazz|rock|rap|pop|m[ée]tal|techno|tech|hard ?tech|hard ?style|hard ?core|[ée]lectro|house|trance|reggae(?:ton)?|salsa|blues|soul|funk|disco|classique|piano|guitare|k-?pop|punk|folk|country|r ?(?:n|&|and) ?b|lo-?fi|chill|vari[ée]t[ée]s?|"
                     r"no[ëe]l|dance|hip[- ]?hop|slam|gospel|op[ée]ra|bossa(?: nova)?|acoustique|dubstep|raggamuffin|dub|ska|swing|latino|zouk|ann[ée]es (?:\d\d|[a-zà-ÿ-]+))(?: (?:fran[çc]aise?|am[ée]ricaine?|calme|cool|doux|douce|instrumentale?|moderne|ancienne?))?$", re.I)
_AMBIANCE = re.compile(r"^(?:douce?|calme|relax(?:ante?)?|zen|tranquille|d'ambiance|de fond|festive|f[êe]te|entra[iî]nante?|joyeuse|romantique|triste|motivante?|qui bouge|pour (?:dormir|travailler|bosser|se d[ée]tendre|cuisiner|manger|le repas|faire la f[êe]te|danser|le sport|faire du sport|le m[ée]nage|faire le m[ée]nage))$", re.I)
_RADIOS = re.compile(r"^(?:france (?:inter|info|culture|musique|bleu)|nrj|skyrock|rtl ?2?|rmc|europe ?[12]|nostalgie|ch[ée]rie(?: fm)?|fun radio|rfm|o[uü]i fm|radio nova|rire et chansons|mouv'?|fip)$", re.I)
# ces mots-là ne s'écoutent pas : la phrase parle d'autre chose
_PAS_MUSIQUE = re.compile(r"\b(?:volets?|stores?|chauffage|clim\w*|t[ée]l[ée]\w*|tv|box|lumi[èe]res?|lampes?|robots?|aspirateurs?|m[ée]nage|sapin|guirlandes?|alarme|r[ée]veil\w*|minuteurs?|rappels?|alertes?|notifi\w*|mode|silence|cam[ée]ras?|recharge|voiture|bmw|four|machine|"
                          r"lave\w*|pause|volume|sourdine|muet|listes?|courses?|drive|biocoop|mails?|agenda|calendrier|carnet|note[sr]?|fil|cœur|degr[ée]s|prochaine?|suivante?|pr[ée]c[ée]dente?|netflix|youtube|prime|disney\w*|canal\w*|tf1|m6|arte|bfm\w*|cnews|twitch|molotov|plex|"
                          r"france [2-5]|apple|spotify|deezer|sonos|wi-?fi|internet|bluetooth|claude|jarvis|skynet|siri|alexa|matin|midi|soir|heures?|minutes?|jours?|demain|jamais|toujours|quoi|qui|quel\w*|ça|cela|c'est|fermer?|ouvrir|tout)\b", re.I)
JE_METS_QUOI = re.compile(r"\bje mets quoi \?$", re.I)


def joue_dit(m):
    return bool(re.match(r"^(?:.*\s)?joue[rz]?$", (m["met"] or "").lower()))


def musique(texte, pause=False, joue=False, prenoms=()):
    """Une demande de musique dite librement → ("joue …", "") ; un nom dont on ne sait pas s'il s'écoute → ("", le nom) ; None : ce n'est pas de la musique, ou la maison connaît déjà la phrase."""
    t = nettoyer(texte)
    if joue and re.match(r"^(?:(?:mets|passe|je veux|lance)(?:[- ]moi)? )?(?:une autre (?:musique|chanson)|un autre (?:morceau|titre|son)|autre chose)$|^change[rz]? (?:de |la |le )?(?:musique|chanson|morceau|titre)$", t, re.I):
        return "titre suivant", ""
    m = _DEMANDE.match(t)
    if not m or re.match(r"^\W*[ée]coute[rz]?\s*,", t, re.I) or len(t) > 100 or A_SKYNET.search(t.lower()):
        return None
    x = re.match(r"^(?:.*\s)?(?:la |ma |cette )?musique ((?:un peu |beaucoup )?(?:plus|moins) fort)\b(.*)$", t, re.I)
    if x:
        return "mets " + x[1].lower() + x[2], ""
    quoi, fin = re.sub(r"\s+(?:en fond(?: sonore)?|en musique|en sourdine|un peu)$", "", m["quoi"].strip(), flags=re.I), ""
    for _ in range(2):
        for r in (_ENCEINTE, _VOLUME):
            x = r.search(quoi)
            if x:
                quoi, fin = quoi[:x.start()].strip(), x[0] + fin
    for lieu, r in ((" dans le bureau", r"\s+(?:à l'[ée]tage|en haut)$"), (" au salon", r"\s+(?:en bas|au rez-de-chauss[ée]e|dans le s[ée]jour)$")):  # l'enceinte de l'étage est celle du bureau
        x = re.search(r, quoi, re.I)
        if x:
            quoi, fin = quoi[:x.start()], lieu + fin
    x = _SANS_ENCEINTE.search(t)
    if x and not fin:  # une pièce sans enceinte : la même demande, et il choisit où
        y = musique(t[:x.start()], pause, joue, prenoms) or (("joue " + quoi[:_SANS_ENCEINTE.search(quoi).start()], "") if joue_dit(m) and _SANS_ENCEINTE.search(quoi) else None)
        return ("?" + y[0], "") if y and y[0] else None
    enceinte = bool(re.search(r"sonos|enceinte|partout|bureau|salon|roam|portable", fin, re.I))
    article = re.match(r"^(?:(?:un (?:petit )?peu|un max|plein) (?:de |d')|de la |de l'|du |des |d'|de |la |le |les |l'|une? |ma |mon |mes )", quoi, re.I)
    nu, art = quoi[article.end():].strip() if article else quoi, (article[0].strip().lower() if article else "")
    joue_deja = joue_dit(m)
    if not nu:
        return None
    if re.match(r"^(?:titres |morceaux |chansons )?(?:coups? de c(?:œ|oe)u?rs?|favoris?|pr[ée]f[ée]r[ée]e?s)$", nu, re.I):
        return ("joue mes coups de cœur" + fin, "") if not joue_deja or art != "mes" else None
    if re.match(r"^(?:playlist|liste de lecture) ", nu, re.I) and not re.match(r"^(?:mets|lance|joue) la playlist ", t, re.I):
        return "joue la playlist " + re.sub(r"^(?:playlist|liste de lecture) (?:de |du |des )?", "", nu, flags=re.I) + fin, ""
    if re.match(r"^(?:n'importe quoi|ce que tu veux|quelque chose|un truc|truc)$", quoi, re.I) and (m["ecoute"] or joue_deja or enceinte):
        return "joue mes coups de cœur" + fin, ""
    x = re.match(r"^(?:quelque chose|truc) (?:de |d')?(.+)$", nu if re.match(r"^truc", nu) else quoi, re.I)
    if x and (_AMBIANCE.match(x[1]) or _GENRES.match(x[1])):
        return "joue la playlist " + ("musique " if _AMBIANCE.match(x[1]) else "") + x[1] + fin, ""
    x = re.match(r"^(?:musiques?|zik|zic|chansons?|morceaux)\b\s*(.*)$", nu, re.I)
    if x:
        r = x[1].strip()
        if not r:
            if art in ("la", "") and pause and not fin:
                return "reprends la musique", ""
            if joue and art in ("la", ""):
                x = re.match(r"^\s+(?:à|a) (\d{1,3})", fin)
                return (f"mets le son à {x[1]}", "") if x else None
            return "joue mes coups de cœur" + re.sub(r"(\d)$", r"\1 %", fin), ""
        r2 = re.sub(r"^(?:de la |de l'|du |des |de |d')(?:films? |dessins? anim[ée]s? |s[ée]rie )?", "", r, flags=re.I).strip()
        if _AMBIANCE.match(r) or re.match(r"^(?:fran[çc]aises?|classique|latine|[ée]lectronique|de films?|du monde)$", r, re.I):
            return "joue la playlist " + ("musique " if not re.match(r"^chansons?", nu, re.I) else "chansons ") + r + fin, ""
        if _GENRES.match(r2):
            return "joue la playlist " + r2 + fin, ""
        return None if _PAS_MUSIQUE.search(r) or r2 == r else ("joue " + r2 + fin, "")
    if _PAS_MUSIQUE.search(quoi):
        return None
    if _GENRES.match(nu) and (nu.lower().startswith("ann") or art not in ("la", "le", "les", "une", "un", "ma", "mon", "mes")):
        return "joue la playlist " + nu + fin, ""
    if _RADIOS.match(nu):
        return "joue la radio " + nu + fin, ""
    if joue_deja:
        return None  # « joue … » : la maison connaît la phrase
    if m["ecoute"] and not re.match(r"(?:on )?[ée]coute[rz]?$", m["ecoute"], re.I):  # « je veux écouter … » ; « écoute, … » est souvent une entrée en matière
        return "joue " + (nu if art in ("du", "de la", "des", "de l'", "de", "d'") else quoi) + fin, ""
    noms = [w for w in re.findall(r"[A-ZÀ-Þ][\wà-ÿ'&.-]*", quoi) if w.lower() not in {str(p).lower() for p in prenoms}]
    if not noms or len(nu.split()) > 5 or re.search(r"\b(?:à|au|aux|dans|sur|chez|en|avec|pour)\b", quoi):
        return None
    partitif = art in ("du", "de la", "des", "de l'", "de", "d'") or art.startswith("un peu")
    nom = nu if partitif or art == "le" else quoi  # « mets du Nutella » se dit aussi pour les courses : là, il choisit
    return ("joue " + nom + fin, "") if enceinte or not partitif or not (m["met"] or "").lower().startswith(("met", "je", "on ve", "on vo", "j'")) else ("", nom)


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


    def _reconnues(self, phrases):
        """Parmi ces phrases, celles que la maison connaît (une seule demande, rien n'est lancé) : une liste de même longueur."""
        r = self.demander([{"type": "conversation/agent/homeassistant/debug", "language": "fr", "sentences": phrases}])[0] or {}
        out = []
        for ph, x in zip(phrases, r.get("results") or []):
            p = (x or {}).get("sentence_template") or ""
            if not x or not x.get("match") or x.get("source") != "trigger":
                out.append(None)
                continue
            if p not in self.table or time.time() - self.table_le > 600:
                self.relire_table()
            nom, genre = self.table.get(p, (None, ""))
            out.append({"phrase": ph, "genre": genre, "refus": PHRASES[nom], "commande": nom in COMMANDES} if nom else None)
        return out + [None] * (len(phrases) - len(out))

    def reformulee(self, texte, volets=()):
        """Un ordre bien entendu mais dit autrement (« passe l'aspirateur dans l'entrée », « ferme la cuisine ») → la phrase de la maison ; {"question": …} s'il manque quelque chose ; None sinon."""
        if "\n" in str(texte).strip() or len(str(texte)) > 120 or A_SKYNET.search(str(texte).lower()):
            return None
        c = reformuler(texte, volets)
        if not c or isinstance(c, dict):
            return c or None
        return next((x for x in self._reconnues(c[:6]) if x and not x["refus"]), None)

    def rapprocher(self, texte, noms=()):
        """Une phrase que personne n'a comprise, peut-être mal entendue → la phrase de la maison la plus proche, avec « compris » = [(entendu, compris)].
        Seulement un ordre : à l'appelant de vérifier qu'il donne une ligne précise à blanc."""
        phrase = re.sub(r"^(?:(?:ok|bon|alors|et|euh|vas-y|s'il te pla[iî]t|tu peux|peux-tu)[\s,]+)+", "", nettoyer(texte), flags=re.I)
        mots = phrase.split()
        if not 2 <= len(mots) <= 9 or "\n" in str(texte).strip() or A_SKYNET.search(phrase.lower()):
            return None
        essais = [(phrase, [])] if phrase != nettoyer(texte) else []
        for r, b in ENTENDU:
            for ph in dict.fromkeys((phrase, nettoyer(texte))):  # « et toi la cuisine » : « et » n'est pas un petit mot du début
                m = r.match(ph)
                if m and m[0].lower() != b:
                    essais.append((b + ph[m.end():], [(m[0].lower(), b)]))
                    break
        connus = {_son(x) for n in tuple(NOMS) + tuple(noms) for x in n.split()}
        for base, dits in list(essais) + [(phrase, [])]:  # un nom mal entendu : « ferme les volés »
            M = base.split()
            for i, w in enumerate(M[1:], 1):
                a = _son(w)
                if len(a) < 4 or a in connus:
                    continue
                s, n = max(((difflib.SequenceMatcher(None, a, _son(n)).ratio(), n) for n in tuple(NOMS) + tuple(noms) if " " not in n), default=(0, ""))
                if 0.79 <= s < 1:
                    essais.append((" ".join(M[:i] + [n] + M[i + 1:]), dits + [(w, n)]))
        essais = essais[:8]
        if not essais:
            return None
        for x, (_, d) in zip(self._reconnues([e[0] for e in essais]), essais):
            if x and x["commande"] and not x["refus"]:
                return dict(x, compris=d)
        return None

    def plusieurs(self, texte, musique_=None, completer=True):
        """« ferme les volets et éteins la télé » → les ordres un par un, si la maison connaît chaque morceau. Sinon None.
        completer : « ferme le volet du salon et de la cuisine », le verbe et l'appareil du début valent pour la suite."""
        t = re.sub(r"\ba (?:et|&) k\b", "a&k", nettoyer(texte), flags=re.I)
        l = [y.strip(" ,").replace("a&k", "a et k") for x in re.split(r"\s*,?\s+(?:et puis|et ensuite|puis|ensuite|et)\s+|\s*,\s+", t) for y in couper(x) if y.strip(" ,")]
        if not 2 <= len(l) <= 5 or len(t) > 200 or A_SKYNET.search(t.lower()):
            return None
        essais, tete = [], None
        for i, x in enumerate(l):
            c = [x]
            y = musique_(x) if musique_ else None
            if y and y[0] and y[0][0] != "?":
                c.append(y[0])
            sans_verbe = bool(tete) and not VERBE.match(x)
            if sans_verbe and not completer:
                return None
            if sans_verbe:  # « … et de la cuisine » : le verbe, et l'appareil s'il le faut, sont ceux d'avant
                verbe, objet = tete
                suite = re.sub(r"^(?:celui|celle|ceux|celles)\s+", "", x, flags=re.I)
                c = [f"{verbe} {o} {suite}" for o in dict.fromkeys((re.sub(r"^les (\w+?)s$", r"le \1", objet), objet)) if objet] + ([f"{verbe} {x}"] if suite == x else [])
                if not re.match(r"^(?:du|de|des|d'|dans|au|à|sur|celui|celle|ceux|celles)\b", x, re.I):
                    c = c[::-1]
            m = VERBE.match(x)
            if m:
                o = re.match(r"^\S+\s+((?:tous |toutes )?(?:les?|la|l'|un|une)\s*[\wà-ÿ-]+)", x[m.start(1):], re.I)
                tete = (m[1], re.sub(r"^(?:tous|toutes) ", "", o[1], flags=re.I) if o else "")
            elif not i:
                return None
            essais.append((c, sans_verbe))
        plat = [c for e, _ in essais for c in e]
        R = dict(zip(plat, self._reconnues(plat)))
        out = [next((R[c] for c in e if R.get(c) and not R[c]["refus"] and (R[c]["commande"] or not v and R[c]["genre"] in DITS)), None) for e, v in essais]  # « joue Untel et Unetelle » reste une seule demande
        return out if all(out) else None


# 0.44.0 : à l'oral, la virgule ne s'entend pas : « coupe le son éteins le sapin » est deux ordres
_COLLE = re.compile(r"(?<=[\wà-ÿ%])\s+(?=(?:ouvre|ferme|baisse|monte|remonte|arr[êe]te|allume|[ée]teins|coupe|mets|lance|relance|aspire|nettoie|lave|reprends|remets|joue|charge)[- ]+(?:moi |tous |toutes )?(?:les?|la|l'|un|une|du|de)\b)", re.I)


def couper(x):
    """Un morceau de phrase, coupé devant chaque nouvel ordre."""
    return _COLLE.split(x) if VERBE.match(x.strip(" ,")) else [x]


# 0.36.0 : les ordres dits autrement, ramenés à une phrase de la maison (qui la vérifie toujours, à blanc)
_INFINITIFS = {"fermer": "ferme", "fermes": "ferme", "ouvrir": "ouvre", "ouvres": "ouvre", "allumer": "allume", "allumes": "allume", "éteindre": "éteins", "eteindre": "éteins", "éteignes": "éteins", "mettre": "mets", "mettes": "mets",
               "baisser": "baisse", "baisses": "baisse", "monter": "monte", "montes": "monte", "remonter": "remonte", "couper": "coupe", "coupes": "coupe", "arrêter": "arrête", "arreter": "arrête", "arrêtes": "arrête", "stopper": "arrête",
               "lancer": "lance", "lances": "lance", "relancer": "relance", "aspirer": "aspire", "aspires": "aspire", "nettoyer": "nettoie", "nettoies": "nettoie", "laver": "lave", "laves": "lave", "régler": "règle", "remettre": "remets", "charger": "charge",
               "descendre": "descends", "passer": "passe", "passes": "passe", "envoyer": "envoie", "envoies": "envoie", "démarrer": "démarre", "faire": "fais", "fasses": "fais", "reprendre": "reprends", "réactiver": "réactive", "activer": "active", "désactiver": "désactive"}
_POLI = re.compile(r"^(?:(?:ok|bon|allez|alors|hop|et|euh|dis(?:-moi)?|vas[- ]y|tiens)[\s,]+)*(?:(?:est-ce que )?(?:tu peux|tu pourrais|tu veux bien|peux-tu|pourrais-tu|veux-tu bien)|(?:j'aimerais|je veux|je voudrais|j'aurais voulu)(?: bien)? que tu|il (?:faut|faudrait)(?: que tu)?|faut(?: que tu)?|merci de|pense à|essaie de|n'oublie pas de|va)\s+(?:me |nous |m'|bien )?", re.I)
_OU = r"(?:\s+(?:dans |sur |à |au |aux |en |de |du |des |d'|partout dans )?(?P<ou>.+))?$"
_ASPI = re.compile(r"^(?:passe|fais|mets|donne)\s+(?:un (?:petit )?coup d'|l'|un )?(?:aspirateur|aspi|aspiration|balai)" + _OU, re.I)
_SERP = re.compile(r"^(?:passe|fais|mets|donne)\s+(?:un (?:petit )?coup de |la |une )?(?:serpilli[èe]re|serpill[èe]re|wassingue|toile)" + _OU, re.I)
_MENAGE = re.compile(r"^(?:fais|passe|lance|démarre|commence)\s+(?:le |un (?:petit )?|du )?(?:ménage|menage|nettoyage)" + _OU, re.I)
_INTENSE = re.compile(r"^(?:lance|démarre|demarre|commence|fais|passe|mets|je veux)\s+(?:le |la |un |une |du )?(?:ménage|menage|nettoyage|lavage)\s+(?:en )?(?:mode )?(?:intense|approfondi|intensif|profondeur)" + r"(?:\s+(?P<ou>.+))?$", re.I)
_ROBOT = re.compile(r"^(?:lance|démarre|demarre|envoie|mets|allume|active|fais (?:partir|tourner|travailler|bosser))\s+(?:le |l'|un |les )?(?:robots?|aspirateurs?|aspi|dreame|robot aspirateur)(?:\s+en (?:route|marche))?" + _OU, re.I)


# ce qu'on tape vite : le mot juste, à l'oreille ou par ce raccourci
_ECRIT = {"etin": "éteins", "etein": "éteins", "etteins": "éteins", "eteind": "éteins", "éteind": "éteins", "eteinds": "éteins", "eteins": "éteins", "eteint": "éteins", "éteint": "éteins", "alum": "allume", "allum": "allume", "aspir": "aspire", "nettoi": "nettoie", "netoi": "nettoie", "nettoy": "nettoie",
          "ouvr": "ouvre", "ouvrez": "ouvre", "ferm": "ferme", "fermez": "ferme", "met": "mets", "met's": "mets", "a": "à", "dan": "dans", "tv": "télé", "teles": "télé", "etage": "étage", "l'etage": "l'étage"}
_MOTS = ("télé", "allume", "ferme", "ouvre", "volets", "volet", "chauffage", "sapin", "musique", "robots", "robot", "recharge", "voiture", "alertes", "caméras", "réveil", "aspirateur", "cuisine", "salon", "bureau", "étage", "arrête", "coupe", "baisse", "monte", "aspire",
         "nettoie", "règle", "salle", "chambre", "minuteur", "lance", "remets", "relance", "charge", "éteins", "manger", "jeux", "entrée", "couloir", "toilettes", "garage", "automatique")


def bien_ecrit(t):
    """« alume la tele » → « allume la télé » : l'orthographe des mots de la maison, sans toucher aux autres."""
    par = {}
    for m in _MOTS:
        par.setdefault(_son(m), m)
    out = []
    for w in t.split():
        b = w.lower().strip(",.")
        k = _ECRIT.get(b) or (par.get(_son(b)) if len(b) >= 4 else None)
        if k and k.rstrip("s") == b.rstrip("s"):  # seul le pluriel change : le mot écrit est gardé
            k = None
        out.append(k or w)
    t = " ".join(out)
    t = re.sub(r"\b(les|tous les|mes) (volet|robot|alerte|caméra)\b", r"\1 \2s", t, flags=re.I)
    return re.sub(r"\ble (volet|robot)s\b", r"le \1", t, flags=re.I)


_ARTICLE = {"volet": "le volet", "volets": "les volets", "télé": "la télé", "sapin": "le sapin", "chauffage": "le chauffage", "clim": "la clim", "musique": "la musique", "robot": "le robot", "robots": "les robots", "recharge": "la recharge", "charge": "la recharge", "réveil": "le réveil", "son": "le son", "volume": "le son"}
_NOM_VERBE = {"fermeture": "ferme", "ouverture": "ouvre", "extinction": "éteins", "allumage": "allume", "arrêt": "arrête", "arret": "arrête", "coupure": "coupe"}
_MARCHE = {"télé": ("allume la télé", "éteins la télé"), "sapin": ("allume le sapin", "éteins le sapin"), "chauffage": ("chauffage à 21", "arrête le chauffage"), "clim": ("", "arrête la clim"), "musique": ("reprends la musique", "coupe la musique"), "recharge": ("charge la voiture", "arrête la recharge"),
           "charge": ("charge la voiture", "arrête la recharge"), "robot": ("", "arrête les robots"), "robots": ("", "arrête les robots"), "réveil": ("remets le réveil", "coupe le réveil"), "volets": ("", "arrête les volets"), "volet": ("", "arrête les volets")}


def _de(lieu):
    """« cuisine » → « de la cuisine », « étage » → « de l'étage »."""
    l = lieu.strip().lower()
    if re.match(r"(?:du|de|des|d')\b", l):
        return " " + lieu
    return " " + ({"bureau": "du bureau", "salon": "du salon", "bas": "du bas", "haut": "de l'étage", "étage": "de l'étage", "repas": "du repas", "garage": "du garage"}.get(l) or (f"de l'{lieu}" if l[0] in "aeéè" and " " not in l else f"de la {lieu}" if re.match(r"(?:cuisine|salle|chambre|sonos|télé|maison)", l) else f"de {lieu}"))


def telegramme(texte):
    """« chauffage 21 », « télé off », « volet salon 50 % », « fermer volet cuisine » : l'ordre entier, ou \"\" si ce n'en est pas un."""
    t = bien_ecrit(nettoyer(texte))
    if len(t.split()) > 7 or oral.question(texte):
        return ""
    x = re.match(r"^(télé|sapin|chauffage|clim|musique|recharge|charge|robots?|réveil|volets?)\s*:?\s*(on|off|stop|pause|marche|arrêt|arret|allumée?|éteinte?|auto(?:matique)?)$", t, re.I)
    if x:
        n, o = x[1].lower(), x[2].lower()
        if o.startswith("auto"):
            return "remets le chauffage en automatique" if n == "chauffage" else ""
        if o in ("allumé", "allumée", "éteint", "éteinte"):
            return ""  # « télé allumée » : il demande plutôt l'état
        if o == "pause":
            return {"musique": "coupe la musique", "recharge": "arrête la recharge", "charge": "arrête la recharge", "robot": "mets le robot en pause", "robots": "mets les robots en pause"}.get(n, "")
        return _MARCHE[n][0 if o in ("on", "marche") else 1]
    x = re.match(r"^chauffage\s*:?\s*(1[89]|2[0-5])\s*(?:°|degrés?)?$", t, re.I)
    if x:
        return f"chauffage à {x[1]}"
    x = re.match(r"^volets?\s+(.*?)\s*(?:à )?(\d{1,3})\s*%?$", t, re.I)
    if x and int(x[2]) <= 100 and (x[1] or "%" in t or int(x[2]) >= 10):
        l = re.sub(r"^(?:les |le |la )", "", x[1]).strip(" :")
        return f"mets {'les volets' if not l or l.lower() in ('bas', 'haut', 'étage', 'du bas', 'du haut') else 'le volet'}{_de(l) if l else ''} à {x[2]} %"
    x = re.match(r"^(?:son|volume)\s*:?\s*(.*?)\s*(?:à )?(\d{1,3})\s*%?$", t, re.I)
    if x and int(x[2]) <= 100:
        return f"mets le son{_de(x[1]) if x[1] else ''} à {x[2]}"
    x = re.match(r"^réveil\s*:?\s*(?:à )?(\d{1,2}\s*(?:h|:)\s*\d{0,2})$", t, re.I)
    if x:
        return f"mets le réveil à {x[1]}"
    x = re.match(r"^(fermeture|ouverture|extinction|allumage|arr[êe]t|coupure)\s+((?:de la |du |des |de l'|de )?)(.+)$", t, re.I)
    if x:
        art = {"de la ": "la ", "du ": "le ", "des ": "les ", "de l'": "l'"}.get(x[2].lower(), "")
        return f"{_NOM_VERBE[x[1].lower()]} {art}{x[3]}"
    m = re.match(r"^(\S+)\s+(volets?|télé|sapin|chauffage|clim|musique|robots?|recharge|charge|réveil|son|volume)(?:\s+(.+))?$", t, re.I)
    v = _INFINITIFS.get(m[1].lower(), m[1].lower()) if m else ""
    if m and re.fullmatch(r"ferme|ouvre|éteins|allume|coupe|arrête|baisse|monte|remonte|descends|entrouvre|lance|relance|reprends|remets", v):
        n, suite = m[2].lower(), (m[3] or "").strip()
        lieu = re.match(r"^((?:du |de la |de l'|des )?[^\d%]+?)(\s+à .*|\s+\d.*)?$", suite)
        return f"{v} {_ARTICLE[n]}" + ((_de(lieu[1]) if n in ("volet", "volets", "son", "volume", "robot") else " " + lieu[1]) + (lieu[2] or "") if lieu and suite else (" " + suite if suite else ""))
    return ""


_DEBUT = re.compile(r"^(?:(?:ok|okay|bon|allez|alors|hop|et|euh|dis(?:-moi)?|vas[- ]y|tiens|du coup|donc|maintenant|attends|ah|oh|oui|non|finalement|plut[ôo]t|en fait|aussi|bref|il fait (?:d[ée]j[àa] |trop |tr[èe]s )?(?:nuit|jour|froid|chaud|sombre)|on (?:mange|part|dort|regarde un film))[\s,.!]+)+", re.I)
_SUJET = re.compile(r"^(?:(?:est-ce qu(?:e |'))?(?:on (?:peut|pourrait|va|devrait)|tu (?:vas|peux|pourrais|veux bien|devrais)|peux-tu|pourrais-tu|veux-tu(?: bien)?|j'aimerais(?: bien)? que tu|j'aimerais(?: bien)?|je (?:veux|voudrais)(?: bien)? que tu|il (?:faut|faudrait)(?: que tu)?|faut(?: que tu)?|merci de|pense à|essaie de|n'oublie pas de|tu|on))\s+(?:me |nous |m'|bien |juste |aussi )*", re.I)


def simplifier(texte):
    """« oui, tu peux me fermer les volets ? » → « ferme les volets » : l'ordre nu, ou la phrase telle quelle si ce n'est pas un ordre."""
    t0 = nettoyer(texte)
    t0 = re.sub(r"\b(minuteurs?|timer)\s+(?:pendant|pour|sur|à|dans)\s+(?=(?:\d|une?\b|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|vingt|trente|quarante|cinquante|trois|soixante))", r"\1 de ", t0, flags=re.I)
    t = _DEBUT.sub("", t0)
    t = _SUJET.sub("", t)
    t = re.sub(r"[\s,]+(?:mais (?:surtout )?pas|en laissant)\s+", " sauf ", t, flags=re.I)  # « ferme les volets mais pas la cuisine »
    t = re.sub(r"^([\wà-ÿ]+) (?:seulement|juste|uniquement|que) (?=l)", r"\1 ", t, flags=re.I)
    m = re.match(r"^([\wà-ÿ']+)(.*)$", t, re.S)
    if not m or t == t0:
        return t0
    t = _INFINITIFS.get(m[1].lower(), m[1]) + m[2]
    return t if VERBE.match(t) and not re.match(r"^(?:passe|lance|mets)\b.*\b(?:temps|week|vacances)\b", t, re.I) else t0


def reformuler(texte, volets=()):
    """Les phrases de la maison à essayer pour cette demande, la plus probable d'abord ; {"question": …} s'il manque la pièce ; [] : rien à proposer."""
    t0 = nettoyer(texte)
    t = bien_ecrit(re.sub(r"^(?:(?:ok|bon|allez|alors|hop|et|euh|dis(?:-moi)?|vas[- ]y|tiens|du coup|donc|maintenant|attends|ah|oh|oui|non|finalement|plut[ôo]t|en fait)[\s,]+)+", "", _POLI.sub("", t0), flags=re.I))
    m = re.match(r"^([\wà-ÿ-]+)\b(.*)$", t)
    if not m:
        return []
    t = _INFINITIFS.get(m[1].lower(), m[1].lower()) + m[2]
    t = re.sub(r"\b(?:légèrement|legerement|un (?:tout )?petit peu|un chou[ïi]a|un poil|un brin)\b", "un peu", t, flags=re.I)
    t = re.sub(r"\b(?:les |la )?(?:guirlandes?|lumières? du sapin|lumieres? du sapin)(?: du sapin| de no[ëe]l)?\b", "le sapin", t, flags=re.I)
    t = re.sub(r"^(ouvre|ferme|baisse|monte|descends|remonte)\s+(les? volets?.*?)\s+un peu$", r"\1 un peu \2", t, flags=re.I)
    c = [t] if t.lower() != t0.lower() else []
    t = re.sub(r"\b(?:les |mes |nos )?(?:3|trois) chambres\b", "les chambres", t, flags=re.I)
    x = _INTENSE.match(t)  # « lance le nettoyage intense de la cuisine », « fais un ménage en profondeur en bas »
    if x and (x["ou"] or "").strip():
        return c + [f"nettoyage intense {re.sub(r'^(?:dans|sur|de) ', '', x['ou'].strip(), flags=re.I)}"]
    if x:
        return {"question": {"essentiel": "Où ?", "sous": "Dis la pièce, ou :", "maison": {"genre": "preciser", "choix": [{"nom": "En bas", "phrase": "nettoyage intense en bas"}, {"nom": "À l'étage", "phrase": "nettoyage intense en haut"}, {"nom": "Toute la maison", "phrase": "nettoyage intense toute la maison"}]}}}
    x = re.match(r"^(?:lance|démarre|demarre|envoie|mets|passe|fais (?:partir|tourner))\s+(?:le |l'|les )?(?:robots?|aspirateurs?)\s+en (?:mode )?(?:aspiration|aspirateur|aspi)(?: seule?)?\s+(?:dans|sur|pour|à|au|aux|en|de|du|des)?\s*(.+)$", t, re.I)
    if x:
        return c + [f"aspire {x[1]}"]
    for r, verbe in ((_ASPI, "aspire"), (_SERP, "nettoie"), (_MENAGE, "nettoie"), (_ROBOT, "nettoie")):
        x = r.match(t)
        if x:
            ou = re.sub(r"^(?:le |la )?(?:robot|aspirateur) ", "", (x["ou"] or "").strip(" ."), flags=re.I)
            if ou:
                ou = {"bas": "en bas", "haut": "en haut", "étage": "en haut", "l'étage": "en haut", "rez-de-chaussée": "en bas", "le rez-de-chaussée": "en bas", "le bas": "en bas", "le haut": "en haut", "la maison": "toute la maison", "maison": "toute la maison", "d'en bas": "en bas", "d'en haut": "en haut"}.get(ou.lower(), ou)
                return c + [f"{verbe} {ou}"]
            return {"question": {"essentiel": "Où ?", "sous": "Dis la pièce, ou :", "maison": {"genre": "preciser", "choix": [{"nom": f"{verbe.capitalize()} en bas", "phrase": f"{verbe} en bas"}, {"nom": f"{verbe.capitalize()} à l'étage", "phrase": f"{verbe} en haut"},
                                                                                                                          {"nom": "Toute la maison", "phrase": f"{verbe} toute la maison"}]}}}
    if re.match(r"^(?:aspire|nettoie|lave)$", t, re.I):
        v = "aspire" if t.lower() == "aspire" else "nettoie"
        return {"question": {"essentiel": "Où ?", "sous": "Dis la pièce, ou :", "maison": {"genre": "preciser", "choix": [{"nom": f"{v.capitalize()} en bas", "phrase": f"{v} en bas"}, {"nom": f"{v.capitalize()} à l'étage", "phrase": f"{v} en haut"}, {"nom": "Toute la maison", "phrase": f"{v} toute la maison"}]}}}
    x = re.match(r"^(?:arrête|stoppe|limite|bloque|coupe)\s+(?:la )?(?:re)?charge(?: de la (?:voiture|bmw))?\s+(?:à|a)\s+(\d{2,3})\s*(?:%|pour ?cents?)?$", t, re.I)
    if x:
        return c + [f"charge la voiture à {x[1]} %"]
    if re.match(r"^(?:mets|branche)\s+(?:la )?(?:voiture|bmw)\s+(?:à|en) (?:charger?|recharger?)$", t, re.I):
        return c + ["charge la voiture"]
    if re.match(r"^mets\s+(?:la )?(?:télé|tele|tv)$|^(?:la )?(?:télé|tele|tv) on$", t, re.I):
        return c + ["allume la télé"]
    if re.match(r"^(?:mets|branche)\s+le sapin$", t, re.I):
        return c + ["allume le sapin"]
    if re.match(r"^(?:mets|fais)\s+(?:un peu )?plus (?:de chauffage|chaud)$|^chauffe(?: un peu| plus)*(?: la maison| le salon)?$|^mets (?:un peu de |du |le )?chauffage$", t, re.I):
        return c + ["monte le chauffage"]
    if re.match(r"^(?:fais|donne|dis|je veux)?(?:[- ]?moi)?\s*(?:un |le |l')?(?:petit )?(?:point|tour|topo|bilan|r[ée]sum[ée]|[ée]tat)(?: rapide| complet)? (?:de|sur|à|dans) (?:la |ma |toute la )?maison$|^comment va la maison$|^la maison va bien$|^tout est ok (?:à|dans) la maison$", t, re.I):
        return c + ["état de la maison"]
    x = re.match(r"^(?:mets|passe|règle)?\s*(?:le son|la musique|la télé|ça)?\s*(?:un peu )?plus (bas|doucement|doux|haut|fort)(?: (.+))?$", t, re.I)
    if x:
        return c + [("plus fort" if x[1].lower() in ("haut", "fort") else "moins fort") + (" " + x[2] if x[2] else "")]
    if re.match(r"^(?:remets|rejoue|reviens (?:à|sur)|repasse)\s+(?:la |le |à la |au )?(?:chanson|musique|titre|morceau) (?:d'avant|pr[ée]c[ée]dente?)$", t, re.I):
        return c + ["titre précédent"]
    if re.match(r"^(?:chut|silence|mute|muet|tais-toi|la ferme)$", t, re.I):
        return c + ["coupe la musique"]
    if re.match(r"^allume tout$", t, re.I):
        return {"question": {"essentiel": "Tout, c'est la télé et le sapin ?", "sous": "", "maison": {"genre": "preciser", "defaut": 0, "choix": [{"nom": "Les deux", "phrase": "allume la télé et allume le sapin"}, {"nom": "La télé", "phrase": "allume la télé"}, {"nom": "Le sapin", "phrase": "allume le sapin"}]}}}
    if re.match(r"^(?:mets|fais)\s+(?:un peu )?moins (?:de chauffage|chaud)$", t, re.I):
        return c + ["baisse le chauffage"]
    # « ferme la cuisine », « ouvre chez les filles » : dans une pièce, ce qui s'ouvre et se ferme ici, ce sont les volets
    x = re.match(r"^(ouvre|ferme|entrouvre|descends)\s+(un peu\s+)?(?:(?:la |le |l'|les |chez |dans |au |à |en )*)(.+)$", t, re.I)
    if x and not re.search(r"\bvolets?\b", t, re.I):
        lieu = re.sub(r"[^a-z0-9]+", " ", "".join(k for k in unicodedata.normalize("NFD", x[3].lower()) if not unicodedata.combining(k))).strip()
        v = f"{x[1]} {x[2] or ''}"
        if re.fullmatch(r"(?:chambres? des )?(?:filles|petites|enfants)", lieu):
            return c + [v + "les volets des filles"]
        if lieu in ("bas", "rez de chaussee", "haut", "etage", "chambres"):
            return c + [v + {"bas": "les volets du bas", "rez de chaussee": "les volets du bas", "chambres": "les volets des chambres"}.get(lieu, "les volets de l'étage")]
        for _, nom, mots, *_ in volets:
            if re.fullmatch(mots, lieu):
                return c + [f"{v}le volet {nom}", f"{v}le volet de {nom}", f"{v}le volet du {nom}"]
    return c


def musique_ou(mu):
    """La question à poser quand la demande de musique n'est pas sûre : à écouter ou à acheter, ou sur quelle enceinte."""
    if mu[1]:
        return {"essentiel": f"« {mu[1]} », à écouter ou à acheter ?", "sous": "", "maison": {"genre": "preciser", "choix": [{"nom": "L'écouter", "phrase": f"joue {mu[1]}"}, {"nom": "Aux courses", "mot": "Ajouter", "phrase": f"ajoute {mu[1]} à la liste de courses"}]}}
    ph = mu[0].lstrip("?")
    return {"essentiel": "Pas d'enceinte dans cette pièce. Où ?", "sous": "", "maison": {"genre": "preciser", "choix": [{"nom": "Sonos 2", "phrase": ph + " sur la sonos 2"}, {"nom": "Bureau", "phrase": ph + " dans le bureau"}, {"nom": "Partout", "phrase": ph}]}}


# les gestes qui n'ont pas de réponse « à blanc » : ce qui est annoncé quand ils accompagnent un autre ordre
VERBE = re.compile(r"^(?:(?:ok|bon|allez|alors|et|tu peux|vas-y)\s+)*(ouvre[sz]?|ouvrir|ferme[sz]?|fermer|baisse[sz]?|baisser|monte[sz]?|monter|remonte[rsz]?|descend[sz]?|descendre|arr[êe]te[rsz]?|stoppe[rsz]?|stop|allume[rsz]?|[ée]teins?|[ée]teindre|coupe[rsz]?|"
                   r"mets|met|mettre|r[èe]gle[rsz]?|passe[rsz]?|lance[rsz]?|relance[rsz]?|aspire[rsz]?|nettoie[sz]?|nettoyer|lave[rsz]?|reprends|remets|joue[rsz]?|augmente[rsz]?|diminue[rsz]?|active[rsz]?|d[ée]sactive[rsz]?|r[ée]active[rsz]?|programme[rsz]?|charge[rsz]?|entrouvre[sz]?|bloque[sz]?|"
                   r"[ée]coute[rsz]?|balance|envoie|reporte[rsz]?|annule[rsz]?|rentre[rsz]?|ram[èe]ne[rsz]?)\b", re.I)
DITS = {"stop_musique": "La musique s'arrête", "reprendre": "La musique reprend", "joue": "La musique se lance", "son_niveau": "Le son passe à {n} %", "son_enceinte": "Le son passe à {n} %", "son_relatif": "Le son {sens}",
        "son_remettre": "Le son revient", "suivant": "Titre suivant", "precedent": "Titre précédent", "lancer": "Le minuteur part", "arreter": "Le minuteur s'arrête"}


def annonce(mz):
    """Le même format qu'une réponse « à blanc », pour un geste qui n'en a pas : la phrase sera dite telle quelle à la maison."""
    n = re.search(r"(\d{1,3})", mz["phrase"])
    t = DITS[mz["genre"]].format(n=n[1] if n else "?", sens="baisse" if re.search(r"baisse|diminue|moins", mz["phrase"], re.I) else "monte")
    return {"t": t.replace(" à ? %", " au niveau dit"), "d": True, "v": True}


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
    if re.fullmatch(r"(?:Terminé|Done)\.?", dit):  # 0.36.0 : le mot par défaut de la maison quand son automatisation n'a rien répondu
        if genre in QUESTIONS:
            return None
        dit = ""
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
    elif genre == "reprendre" and court.startswith("Je reprends"):
        t = court[len("Je reprends"):].strip()
        base.update(essentiel=_maj(t) if t != "la musique" else "C'est reparti", maison={"genre": "musique", "piece": "partout"})
    elif genre in ("stop_musique", "son_niveau", "son_relatif", "son_enceinte", "son_remettre", "suivant", "precedent", "reprendre", "coeur", "arreter"):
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
        b = ([("Reprendre", "reprendre")] if ordre == "pause" else []) + [("Arrêter", "base")]
    elif mod == "tele":
        b = [("Éteindre", "off")] if ordre == "on" else [("Allumer", "on")]
    elif mod == "auto":
        b = [("Remettre", "on")] if ordre != "on" else []
    elif mod == "recharge" and cible:
        b = []
    elif mod == "recharge":
        b = [("100 %" if ordre != "100" else "80 %", "100" if ordre != "100" else "80")] if ordre.isdigit() else [("Pause", "pause")] if ordre == "reprendre" else [("Reprendre", "reprendre")]
    elif mod == "cameras":
        b = [("Réactiver", "reactiver")] if ordre != "reactiver" else [("Silence 1 h", "1h")]
    elif mod == "sapin":
        b = [("Éteindre", "off")] if ordre == "on" else [("Allumer", "on")]
    elif mod == "reveil":
        b = [("Remettre", "on")] if ordre in ("off", "stop") else [("Couper", "off")]
    elif mod == "lumiere":
        b = [("Éteindre", "off")] if ordre == "on" else [("Allumer", "on")]
    elif mod == "invite":
        b = [("Arrêter", "off")] if ordre != "off" else []
    return [{"nom": n, "l": va(o)} for n, o in b if not loin or o in ("stop", "off", "base", "pause", "reactiver") or mod == "auto"]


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
            {"phrase": phrase, "l": ligne, "attente": a, "f": f, "s": sous, "b": b, "notif": bool(dicte), **({"dire": True} if d.get("d") else {})})


def compris(dits, sous=""):
    """« Compris « aspire » pour « respire » », devant le détail."""
    t = ", ".join(f"« {b} » pour « {a} »" for a, b in dits)
    return (f"Compris {t}" if t else "") + (". " if t and sous else "") + (sous or "")


def ensemble(texte, P, loin=False, oui=False, dicte=False):
    """Plusieurs ordres d'une même phrase, déjà dits à blanc : [(phrase reconnue, réponse)] → (réponse à montrer, ordre à publier ou None)."""
    fait = [str(p["r"]) for _, p in P if p.get("r")]
    F = sorted(((mz, p) for mz, p in P if not p.get("r")), key=lambda x: not x[1].get("l"))  # le premier ordre porte la ligne et le compte à rebours
    if not F:
        return {"essentiel": fait[0], "sous": ". ".join(fait[1:]), "maison": {"genre": "dit"}}, None
    if len(F) == 1 and F[0][1].get("l"):
        r, o = commande(F[0][0]["phrase"], F[0][1], loin, oui, dicte)
        r["sous"] = ". ".join(x for x in (fait[0] if fait else "", r.get("sous") or "") if x)
        return r, o
    bas = lambda t: t[:1].lower() + t[1:]
    joint = lambda l: l[0] + "".join((" et " if i == len(l) - 1 else ", ") + bas(x) for i, x in enumerate(l) if i)
    t, f = joint([str(p["t"]) for _, p in F]), joint([str(p.get("f") or p["t"]) for _, p in F])
    if not oui and (loin or any(p.get("c") for _, p in F)):
        return {"essentiel": "Tu n'es pas chez toi" if loin else t + " ?", "sous": f"{t} : je le fais quand même ?" if loin else "", "maison": {"genre": "absent", "phrase": texte, "oui": "Oui, vas-y"}}, None
    a = 0 if oui or all(p.get("v") for _, p in F) else 10 if dicte else 5
    l = F[0][1].get("l") or ""
    sous = ". ".join(fait + [str(p["s"]) for _, p in F if p.get("s") and str(p.get("l") or "").startswith("robot:")])  # les pièces de chaque robot
    return ({"essentiel": t, "sous": sous, "maison": {"genre": "depart", "l": l, "a": a, "f": f, "b": []}},
            {"phrase": F[0][0]["phrase"], "l": l, "attente": a, "f": f, "s": sous, "b": [], "notif": bool(dicte), **({"dire": True} if F[0][1].get("d") else {}),
             "suite": [{"phrase": mz["phrase"], "l": p.get("l") or "", **({"dire": True} if p.get("d") else {})} for mz, p in F[1:]]})
