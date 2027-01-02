"""Les deux leurres, chacun sous sa propre adresse du Pi 4. Rien de vrai derrière, rien ne s'exécute, rien ne sort.

- la vieille caméra : les portes que les programmes espions essaient d'office (23, 2323, 5555, 554, 80, 8080, 445) ;
- la fausse maison : une porte 8123 qui ressemble à celle de Home Assistant, et un dossier « Sauvegardes ». Aucune case pour
  taper un mot de passe : personne de la maison ne peut y laisser le sien par erreur.
Le premier contact sur 23, 2323 ou 5555 prévient tout de suite. Les autres portes : une semaine d'observation pour apprendre
qui fouille le réseau normalement, puis alerte pour tous les autres. Pendant cette semaine, rien ne sonne en boucle."""
import asyncio, json, logging, os, re, subprocess, sys, time, tomllib
from commun import Journal, Pousser, ecrire, lire

VERSION = "0.2.0"
JAMAIS = {23, 2323, 5555}  # rien de normal n'y va chez Kevin
PORTES = {23: "commande à distance", 2323: "commande à distance", 5555: "débogage Android", 554: "vidéo", 80: "page web", 8080: "page web", 445: "partage de fichiers", 8123: "Home Assistant"}
OBSERVE, RASSEMBLE, REPOS, JOURS = 7 * 86400, 8, 3600, 2
CONNEXIONS, PAR_IP, DUREE, LU = 60, 12, 20, 4096
BANALS = {"", "admin", "root", "1234", "12345", "123456", "password", "admin123", "888888", "666666", "xc3511", "vizxv", "juantech", "default", "guest", "support", "user", "xmhdipc", "7ujmko0admin", "anko", "hi3518", "jvbzd", "klv123"}


def court(b, n=80):
    return re.sub(r"[^\x20-\x7e]", "·", b.decode("latin-1"))[:n]


class Guet:
    """Qui a touché quoi. Sans réseau : tout se rejoue en essai."""
    def __init__(s, connus, etat=None, horloge=time.time, journal=lambda *a, **k: None, observe=OBSERVE):
        s.connaitre(connus)
        s.t, s.journal, s.observe = horloge, journal, observe
        s.e = etat or {"debut": horloge(), "vus": {}, "habitues": [], "bilan": False, "dit": {}}
        s.cours, s.gestes = {}, []

    def connaitre(s, connus):
        """Adresse matérielle → nom, d'après Home Assistant (SkyShield tient la liste à jour)."""
        s.connus = {k.lower(): v for k, v in connus.items()}

    def observation(s):
        return s.t() < s.e["debut"] + s.observe

    def nom(s, ip, mac):
        n = s.connus.get((mac or "").lower())
        return f"{n} ({ip})" if n else f"Un appareil inconnu ({ip}{', ' + mac if mac else ''})"

    def touche(s, ip, mac, leurre, porte, quoi=""):
        """Un contact. Les contacts d'un même appareil sont rassemblés quelques secondes : une fouille = une alerte."""
        qui, t = (mac or ip).lower(), s.t()
        cle, jour = f"{qui}|{leurre}|{porte}", int(t // 86400)
        s.journal("touche", ip=ip, mac=mac, leurre=leurre, porte=porte, tente=quoi)
        if len(s.e["vus"]) < 5000 or cle in s.e["vus"]:
            v = s.e["vus"].setdefault(cle, {"ip": ip, "fois": 0, "jours": []})
            v["fois"] += 1
            if jour not in v["jours"]:
                v["jours"] = (v["jours"] + [jour])[-10:]
        if len(s.cours) < 500 or qui in s.cours:
            c = s.cours.setdefault(qui, {"ip": ip, "mac": mac, "du": t, "portes": set(), "leurres": set(), "quoi": [], "grave": False})
            c["grave"] |= porte in JAMAIS or not (s.observation() or cle in s.e["habitues"])
            c["portes"].add(porte)
            c["leurres"].add(leurre)
            if quoi and len(c["quoi"]) < 3 and quoi not in c["quoi"]:
                c["quoi"].append(quoi)

    def tic(s):
        t = s.t()
        for qui, c in [(q, c) for q, c in s.cours.items() if t - c["du"] >= RASSEMBLE]:
            del s.cours[qui]
            if not c["grave"]:
                continue  # semaine d'observation, ou un habitué à sa porte
            dit = s.e["dit"].get(qui)
            if dit and t - dit["le"] < REPOS and c["portes"] <= set(dit["portes"]):
                continue  # déjà dit dans l'heure, rien de neuf
            ou = " et ".join(sorted(c["leurres"]))
            s.e["dit"][qui] = {"le": t, "portes": sorted(c["portes"] | set(dit["portes"] if dit and t - dit["le"] < REPOS else [])), "nom": s.nom(c["ip"], c["mac"]), "ou": ou}
            noms = ", ".join(sorted({PORTES.get(p, str(p)) for p in c["portes"]}))
            fouille = len(c["portes"]) >= 3
            m = f"{s.nom(c['ip'], c['mac'])} {'fouille le réseau : il a essayé ' + str(len(c['portes'])) + ' portes de' if fouille else 'a frappé à'} {ou} ({noms})."
            if c["quoi"]:
                m += " Il a tenté : " + " ; ".join(c["quoi"]) + "."
            m += " Rien de vrai derrière. Bloque-le dans l'app Deco, puis cherche ce que c'est." if fouille or c["portes"] & JAMAIS else " Rien de vrai derrière, mais personne n'a de raison d'y aller."
            s.gestes.append(("SkyShield · quelqu'un a touché un leurre", m, "haut" if s.observation() else True))
        if len(s.e["dit"]) > 300:
            s.e["dit"] = dict(sorted(s.e["dit"].items(), key=lambda x: x[1]["le"])[-300:])
        s.e["dit"] = {q: d for q, d in s.e["dit"].items() if t - d["le"] < REPOS}
        if not s.e["bilan"] and not s.observation():
            # Un habitué revient plusieurs jours de suite sur la même porte et il est connu de la maison ; un inconnu ne devient jamais un habitué.
            s.e["bilan"] = True
            hab, louches = {}, {}
            for cle, v in s.e["vus"].items():
                qui, leurre, porte = cle.split("|")
                if int(porte) in JAMAIS:
                    continue
                if qui in s.connus and len(v["jours"]) >= JOURS:
                    s.e["habitues"].append(cle)
                    hab.setdefault(s.connus[qui], set()).add(PORTES.get(int(porte), porte))
                else:
                    louches.setdefault(s.nom(v["ip"], qui if ":" in qui else ""), set()).add(PORTES.get(int(porte), porte))
            m = "La semaine d'observation est finie. " + ("Passent normalement, je n'en parlerai plus : " + " ; ".join(f"{n} ({', '.join(sorted(p))})" for n, p in hab.items()) + ". " if hab else "Personne ne fouille le réseau d'habitude. ")
            if louches:
                m += "À regarder : " + " ; ".join(f"{n} ({', '.join(sorted(p))})" for n, p in list(louches.items())[:8]) + ". "
            s.gestes.append(("SkyShield · leurres", m + "À partir de maintenant, tout autre contact t'alerte.", "haut" if louches else False))

    def sortir(s):
        g, s.gestes = s.gestes, []
        return g


def mot_de_passe(u, p):
    """Le nom essayé, et seulement si le mot de passe est un de ceux des programmes espions : jamais un vrai mot de passe dans le journal."""
    return f"« {court(u.encode('latin-1', 'replace'), 24)} » avec " + (f"« {p} », un mot de passe d'usine" if p.lower() in BANALS and p else "un mot de passe vide" if not p else "un mot de passe à lui")


class Leurres:
    def __init__(s, c, guet, voisin=None):
        s.c, s.g, s.voisin, s.n, s.ips = c, guet, voisin or s._voisin, 0, {}

    @staticmethod
    def _voisin(ip):
        try:
            m = re.search(r"lladdr ([0-9a-f:]{17})", subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True, timeout=3).stdout)
            return m[1] if m else ""
        except (OSError, subprocess.SubprocessError):
            return ""

    def porte(s, leurre, porte, jouer):
        """Une connexion : bornée en temps, en taille et en nombre. Le contact compte même si l'autre raccroche aussitôt."""
        async def entree(r, w):
            ip = (w.get_extra_info("peername") or ("?",))[0]
            if s.n >= CONNEXIONS or s.ips.get(ip, 0) >= PAR_IP:
                s.g.touche(ip, "", leurre, porte)
                w.transport.abort()
                return
            s.n += 1
            s.ips[ip] = s.ips.get(ip, 0) + 1
            quoi = ""
            try:
                async with asyncio.timeout(DUREE):
                    quoi = await jouer(r, w) or ""
                    await w.drain()
            except (TimeoutError, OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, ValueError):
                pass
            finally:
                s.n -= 1
                s.ips[ip] -= 1
                if not s.ips[ip]:
                    del s.ips[ip]
                s.g.touche(ip, await asyncio.to_thread(s.voisin, ip), leurre, porte, quoi or getattr(w, "note", ""))
                w.close()
        return entree

    # La vieille caméra
    @staticmethod
    async def telnet(r, w):
        async def ligne():
            b = await r.readuntil(b"\n")
            return re.sub(rb"\xff[\xfb-\xfe].|\xff.", b"", b).strip(b"\r\n\0").decode("latin-1")[:64]
        vu = []
        for _ in range(3):
            w.write(b"\r\n(none) login: ")
            await w.drain()
            u = await ligne()
            w.write(b"Password: ")
            await w.drain()
            p = await ligne()
            vu.append(mot_de_passe(u, p))
            w.note = vu[0]  # gardé même s'il raccroche avant la fin
            await asyncio.sleep(1)
            w.write(b"\r\nLogin incorrect\r\n")
        return vu[0]

    @staticmethod
    async def adb(r, w):
        b = await r.read(LU)
        return "une prise de contrôle Android" if b[:4] in (b"CNXN", b"SYNC", b"OPEN") else ""

    @staticmethod
    async def rtsp(r, w):
        b = await r.read(LU)
        c = re.search(rb"CSeq: *(\d{1,9})", b, re.I)
        w.write(b"RTSP/1.0 401 Unauthorized\r\nCSeq: " + (c[1] if c else b"1") + b'\r\nWWW-Authenticate: Digest realm="IPCamera", nonce="00"\r\n\r\n')
        return court(b.split(b"\r\n")[0])

    @staticmethod
    async def muet(r, w):
        await r.read(LU)

    @staticmethod
    async def _requete(r):
        b = await r.readuntil(b"\r\n\r\n")
        m = re.match(rb"([A-Z]{3,7}) (\S{1,400}) HTTP", b)
        return (m[1].decode(), m[2].decode("latin-1").split("?")[0], b) if m else ("", "", b)

    @staticmethod
    def _repond(w, code, corps=b"", genre="text/html; charset=utf-8", *plus):
        w.write("\r\n".join([f"HTTP/1.1 {code}", f"Content-Type: {genre}", f"Content-Length: {len(corps)}", *plus, "Connection: close", "", ""]).encode() + corps)

    @classmethod
    async def page_camera(cls, r, w):
        m, ch, b = await cls._requete(r)
        cls._repond(w, "401 Unauthorized", b"", "text/html", 'WWW-Authenticate: Digest realm="IPCamera", nonce="00"', "Server: Boa/0.94.13")
        return court(f"{m} {ch}".encode("latin-1"))

    # La fausse maison
    @classmethod
    async def page_maison(cls, r, w):
        m, ch, b = await cls._requete(r)
        if ch.startswith("/api"):
            cls._repond(w, "401 Unauthorized", b"401: Unauthorized", "text/plain; charset=utf-8")
        elif ch == "/manifest.json":
            cls._repond(w, "200 OK", b'{"name":"Home Assistant","short_name":"Home Assistant","start_url":"/"}', "application/manifest+json")
        elif ch == "/":
            cls._repond(w, "200 OK", b"<!DOCTYPE html><html><head><title>Home Assistant</title></head><body>Chargement</body></html>")
        else:
            cls._repond(w, "404 Not Found", b"404: Not Found", "text/plain; charset=utf-8")
        return court(f"{m} {ch}".encode("latin-1")) if ch != "/" else ""

    @classmethod
    async def sauvegardes(cls, r, w):
        m, ch, b = await cls._requete(r)
        noms = ["Sauvegarde_maison_complete.tar", "Sauvegarde_maison_ancienne.tar", "photos.zip"]
        if ch in ("/", "/Sauvegardes", "/Sauvegardes/"):
            cls._repond(w, "200 OK", ("<html><head><title>Index of /Sauvegardes/</title></head><body><h1>Index of /Sauvegardes/</h1><pre>" + "\n".join(f'<a href="/Sauvegardes/{n}">{n}</a>' for n in noms) + "</pre></body></html>").encode())
            return ""
        cls._repond(w, "403 Forbidden", b"Forbidden", "text/plain")
        return "ouvrir " + court(ch.encode("latin-1"))

    async def ouvrir(s):
        cam, mai = "la vieille caméra", "la fausse maison"
        plan = [(s.c["camera"], cam, {23: s.telnet, 2323: s.telnet, 5555: s.adb, 554: s.rtsp, 80: s.page_camera, 8080: s.page_camera, 445: s.muet}),
                (s.c["maison"], mai, {8123: s.page_maison, 80: s.sauvegardes, 445: s.muet})]
        ouvertes, s.ratees = [], []
        for ip, nom, ports in plan:
            for p, f in ports.items():
                try:
                    ouvertes.append(await asyncio.start_server(s.porte(nom, p, f), ip, p, limit=LU))
                except OSError:  # porte déjà prise : les autres s'ouvrent quand même
                    s.ratees.append(f"{nom} {p}")
        return ouvertes


def adresses_la(*ips):
    """Les deux adresses sont-elles toujours sur la prise réseau ? Un câble débranché peut les faire tomber ; systemd les remet en relançant."""
    try:
        t = subprocess.run(["ip", "-4", "-o", "addr", "show"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return True
    return all(f" {i}/" in t or i.startswith("127.") for i in ips)


async def main(chemin):
    with open(chemin, "rb") as f:
        c = tomllib.load(f)
    j = Journal(c["journal"])
    pousser = Pousser(c["pushover"], j, c.get("lien"))
    connus = lambda: {**((lire(c["appareils"]) or {}).get("appareils") or {} if c.get("appareils") else {}), **c.get("connus", {})}
    g = Guet(connus(), lire(c["etat"]), time.time, j, c.get("observe", OBSERVE))
    l = Leurres(c, g)
    portes = await l.ouvrir()
    j("demarre", version=VERSION, portes=len(portes), ratees=l.ratees)
    a_dire, garde, n, reprise = g.e.setdefault("a_dire", []), "", 0, 0.0
    if l.ratees:
        a_dire.append(["SkyShield · leurres", "Portes que je n'ai pas pu ouvrir : " + ", ".join(l.ratees) + ".", False])
    while True:
        await asyncio.sleep(1)
        n += 1
        if n % 30 == 0:
            g.connaitre(connus())
            if not adresses_la(c["camera"], c["maison"]):
                sys.exit("Les adresses des leurres ne sont plus sur la prise réseau : je redémarre pour les remettre.")
        g.tic()
        a_dire += [list(x) for x in g.sortir()]
        texte = json.dumps(g.e, ensure_ascii=False)
        if texte != garde:  # la carte SD n'est écrite que s'il y a du nouveau
            garde = texte
            ecrire(c["etat"], texte)
        while a_dire and time.monotonic() >= reprise:
            if not await pousser(*a_dire[0]):
                reprise = time.monotonic() + 60  # Internet coupé : on garde, on réessaie dans une minute
                break
            a_dire.pop(0)
        del a_dire[:-50]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    asyncio.run(main(sys.argv[1]))
