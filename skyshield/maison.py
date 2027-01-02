"""Ce qui est nouveau dans Home Assistant, vu du Pi 4 : parler au bloqueur, prévenir Kevin, et dire quand le bloqueur se tait.

Trois morceaux : Bloqueur (le lien signé), Guet (les règles des alertes, sans réseau), box() (l'adresse Internet de la maison)."""
import hashlib, hmac, ipaddress, json, os, secrets, socket, struct, time

INSISTE, PAR_HEURE, MENU_MAX = 10, 6, 6
ETEINT, APRES_PANNE, INJOIGNABLE = 15, 240, 600  # secondes avant de prévenir


class Bloqueur:
    """Chaque ordre est signé, chaque réponse vérifiée. ConnectionRefusedError : Home Assistant marche, le bloqueur non."""
    def __init__(s, adresse, cle, http):
        """http : un httpx.AsyncClient sans proxy. adresse : http://127.0.0.1:8123, le bout local du lien chiffré."""
        s.u, s.cle, s.h, s.defi, s.depuis, s.reveil = adresse.rstrip("/") + "/api/skyshield/ordre", cle, http, None, 0, None

    def signer(s, sens, defi, corps, cle=None):
        return hmac.new((cle or s.cle).encode(), f"{sens}\n{defi}\n".encode() + corps, hashlib.sha256).hexdigest()

    async def _dire(s, j, cle=None):
        if not s.defi:
            r = await s.h.post(s.u, content=b"{}", timeout=10)
            if r.status_code == 404:
                raise ConnectionRefusedError("bloqueur éteint")
            r.raise_for_status()
            s.defi = r.json()["defi"]
        d, s.defi = s.defi, None
        b = json.dumps({**j, "defi": d}, ensure_ascii=False).encode()
        r = await s.h.post(s.u, content=b, headers={"X-Preuve": s.signer("ordre", d, b, cle)}, timeout=10)
        if r.status_code == 404:
            raise ConnectionRefusedError("bloqueur éteint")
        if r.status_code >= 500:
            r.raise_for_status()
        if r.status_code != 200 or not hmac.compare_digest(r.headers.get("X-Preuve", ""), s.signer("reponse", d, r.content, cle)):
            raise PermissionError(f"réponse refusée ({r.status_code})")
        return r.json()

    async def relier(s, code):
        """Une seule fois, avec le code affiché par Home Assistant."""
        return (await s._dire({"verbe": "relier", "cle": s.cle}, code.replace("-", "").strip().upper()))["ok"]

    async def ordre(s, verbe, **k):
        """Rend tout l'état. « faits » : seulement ce qui n'a pas encore été dit."""
        for essai in (0, 1):
            try:
                j = await s._dire({"verbe": verbe, "depuis": s.depuis, **k})
                break
            except PermissionError:  # Home Assistant a redémarré entre deux : le défi gardé ne vaut plus rien
                if essai:
                    raise
        if j["reveil"] != s.reveil:
            s.reveil, avant = j["reveil"], s.depuis
            if avant:  # les compteurs sont repartis de zéro
                s.depuis = 0
                return await s.ordre("battement") | {"ok": j["ok"], "dit": j["dit"]}
        s.depuis = max([s.depuis, *(f["k"] for f in j["faits"])])
        s.defi = j["defi"]
        return j


def box(serveur=("208.67.222.222", 53)):
    """L'adresse Internet de la maison : une question au DNS d'OpenDNS, qui ne reçoit rien d'autre, et le réseau IPv6 du Pi 4.
    Sert à ne pas dire « dehors » à tort : l'app de Kevin passe par Internet même quand il est dans le salon."""
    r = set()
    try:
        n = secrets.token_bytes(2)
        q = n + struct.pack(">HHHHH", 0x0100, 1, 0, 0, 0) + b"\x04myip\x07opendns\x03com\x00" + struct.pack(">HH", 1, 1)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as x:
            x.settimeout(4)
            x.connect(serveur)
            x.send(q)
            a = x.recv(512)
        if a[:2] == n and struct.unpack(">H", a[6:8])[0] == 1 and a[-6:-4] == b"\x00\x04":
            r.add(str(ipaddress.ip_address(a[-4:])))
    except OSError:
        pass
    try:
        with open("/proc/net/if_inet6") as f:
            for l in f:
                h, _, _, portee, *_ = l.split()
                a = ipaddress.ip_address(bytes.fromhex(h))
                if portee == "00" and a.is_global:
                    r.add(str(ipaddress.ip_network((a, 64), False)))
    except OSError:
        pass
    return r


def meme_box(ip, adresses):
    try:
        a = ipaddress.ip_address(str(ip).split("%")[0])
    except ValueError:
        return False
    return any(a in ipaddress.ip_network(x) for x in adresses if ipaddress.ip_network(x).version == a.version)


def rassembler(lignes, n=850):
    """Une notification est courte : ce qui ne tient pas est compté, et reste dans le journal."""
    t, k = "", 0
    for l in lignes:
        if len(t) + len(l) > n:
            break
        t, k = t + ("\n" if t else "") + l, k + 1
    return t + (f"\n… et {len(lignes) - k} autres, dans le journal." if k < len(lignes) else "")


class Guet:
    """Rend des alertes (titre, texte, urgent, étiquette) ; ne fait rien lui-même. L'étiquette sert à faire taire une alerte urgente une fois répondue."""
    def __init__(s, etat=None, horloge=time.time, journal=lambda quoi, **k: None, fermer=lambda p: None):
        s.t, s.journal, s.fermer = horloge, journal, fermer
        s.e = {"vus": [], "insiste": [], "alertes": [], "pluie": 0, "tient": "", "mal": 0, "absence": None, "annonce": 0, "depuis": 0, "reveil": None, **(etat or {})}
        s.dernier, s.le, s.box, s.sortie = None, 0, set(), []

    def dire(s, titre, texte, urgent=False, tag=None):
        s.sortie.append((titre, texte, urgent, tag))

    def sortir(s):
        g, s.sortie = s.sortie, []
        return g

    def ou(s, e):
        """maison, box, dehors, interne, ou inconnu."""
        if e["ip"] == "dans la maison":
            return "interne"
        return "maison" if e["maison"] else "box" if meme_box(e["ip"], s.box) else "dehors" if s.box else "inconnu"

    def dou(s, e):
        ip = e["ip"]
        return {"interne": "depuis un programme de Home Assistant lui-même", "maison": f"depuis le Wi-Fi de la maison ({ip})", "box": "par Internet, mais depuis la box de la maison",
                "dehors": f"PAS depuis la maison ({ip})", "inconnu": f"par Internet ({ip}), je ne sais pas dire si c'est la maison"}[s.ou(e)]

    def phrase(s, e, la):
        attend = "C'est toi ? Badge, puis recommence." if la else "C'est toi ou un proche ? Ça attendra ton retour : tu badges, puis on recommence."
        if e["sorte"] == "session":
            return (f"SkyShield · connexion n° {e['n']}", f"« {e['compte']} », {e['quoi']}, {s.dou(e)}. Retenue, mais il a le bon mot de passe, et le code s'il y en a un.\n{attend}\nSinon, quelqu'un connaît ce mot de passe : change-le.")
        if e["sorte"] == "compte":
            return (f"SkyShield · comptes, n° {e['n']}", f"On a voulu {e['quoi']}, {s.dou(e)}. Retenu.\n{'C’est toi ? Badge, « Changer un compte », puis recommence.' if la else 'C’est toi ? Ça attendra ton retour.'}\nSinon, quelqu'un se sert d'une session déjà ouverte.")
        return (f"SkyShield · {'clé' if e['sorte'] == 'cle' else 'téléphone'} n° {e['n']}", f"« {e['compte']} » : {e['quoi']}, {s.dou(e)}. Retenu.\n{attend}\nSinon, quelqu'un se sert d'une session déjà ouverte.")

    def voir(s, j, la):
        """Un battement reçu."""
        t, e = s.t(), s.e
        s.dernier, s.le = j, t
        a, e["absence"] = e["absence"], None
        if a and a["dit"]:
            s.dire("SkyShield · bloqueur", "Le bloqueur de Home Assistant répond de nouveau.", "doux")
            s.journal("bloqueur_revenu")
        ids = {x["id"] for x in j["essais"]}
        e["vus"], e["insiste"] = [i for i in e["vus"] if i in ids], [i for i in e["insiste"] if i in ids]
        e["alertes"] = [x for x in e["alertes"] if t - x < 3600]
        neufs = [x for x in j["essais"] if x["id"] not in e["vus"]]
        for x in neufs:
            s.journal("nouveau", essai=x["quoi"], **{k: x[k] for k in ("n", "sorte", "compte", "ip", "maison", "lien")})
        cs = [x for x in neufs if x["sorte"] == "compte"]
        if len(cs) > 1:  # quelqu'un essaie tout ce qu'il peut : une alerte, pas dix
            neufs = [x for x in neufs if x["sorte"] != "compte"]
            s.alerter("SkyShield · comptes", f"On a voulu {rassembler([x['quoi'] for x in cs], 500)}\n{s.dou(cs[0])}. Tout est retenu.\nSi ce n'est pas toi, quelqu'un se sert d'une session déjà ouverte.", [f"n{x['n']}" for x in cs])
        for x in neufs:
            s.alerter(*s.phrase(x, la), [f"n{x['n']}"])
        e["vus"] = list(ids)  # seulement une fois dits
        for x in j["essais"]:
            if x["fois"] >= INSISTE and not x["refuse"] and x["id"] not in e["insiste"]:
                e["insiste"].append(x["id"])
                s.dire(f"SkyShield · n° {x['n']} insiste", f"« {x['compte']} », {x['quoi']}, {s.dou(x)} : déjà {x['fois']} essais. Toujours retenu. Badge pour le refuser.", False)
        for f in j["faits"]:
            s.journal("fait", texte=f["texte"], urgent=f["urgent"])
        for urgent, titre in ((True, "SkyShield · à regarder"), (False, "SkyShield · comptes et connexions")):
            if l := [f["texte"] for f in j["faits"] if f["urgent"] is urgent]:
                s.dire(titre, rassembler(l), urgent)
        # Un verrou manque ? Deux battements de suite, pour ne pas crier pendant qu'il s'installe.
        e["mal"] = 0 if j["tient"] else e["mal"] + 1
        etat = "" if j["tient"] else "manque:" + ",".join(j["manque"])
        if etat != e["tient"] and (j["tient"] or e["mal"] >= 2):
            e["tient"] = etat
            s.journal("verrous", tient=j["tient"], manque=j["manque"])
            s.dire("SkyShield · verrous", "Tous les verrous du bloqueur sont revenus.", "doux") if j["tient"] else s.dire("SkyShield · un verrou ne tient plus", "Home Assistant a changé et une partie du bloqueur ne retient plus rien" + (f" ({', '.join(j['manque'][:4])})" if j["manque"] else "") + ". Après une mise à jour, préviens Claude. Sinon, regarde de près.", True)
        e["annonce"] = t + j["annonce"]

    def alerter(s, titre, texte, tags):
        """Une alerte urgente, six par heure au plus : un pirate qui change d'adresse ne doit pas user la patience de Kevin."""
        e, t = s.e, s.t()
        if len(e["alertes"]) < PAR_HEURE:
            e["alertes"].append(t)
            s.dire(titre, texte, True, ",".join(tags[:8]))
        elif not e["pluie"] or t - e["pluie"] >= 3600:
            e["pluie"] = t
            s.dire("SkyShield · beaucoup d'essais", "Plus de six alertes en une heure : je me tais jusqu'à ce que ça se calme. Tout reste retenu, et la liste est dans le menu du badge.", True)

    def absent(s, genre):
        """Pas de battement. « eteint » : Home Assistant marche, pas le bloqueur. « cle » : il répond, mais pas avec notre clé. « injoignable » : rien ne répond."""
        t, a = s.t(), s.e["absence"]
        if a is None or a["genre"] != genre:
            a = s.e["absence"] = {"genre": genre, "du": t, "dit": False, "apres": a is not None and (a["genre"] == "injoignable" or a["apres"])}
        attente = INJOIGNABLE if genre == "injoignable" else APRES_PANNE if a["apres"] else ETEINT
        if a["dit"] or t - a["du"] < attente:
            return
        a["dit"] = True
        s.journal("bloqueur_absent", genre=genre)
        if genre == "injoignable":
            s.dire("SkyShield · je ne vois plus la maison", "Home Assistant ne me répond plus depuis 10 min. Si tu n'as rien arrêté, regarde de près : passé 15 min, le bloqueur laisse de nouveau entrer depuis le Wi-Fi de la maison, avec mot de passe et code.", True)
        elif t < s.e["annonce"] and genre == "eteint":
            s.dire("SkyShield · bloqueur éteint", "Tu l'as éteint pendant ton annonce. Plus rien n'est retenu dans Home Assistant.")
        else:
            s.fermer("Le bloqueur de Home Assistant ne répond plus comme il faut.")
            s.dire("SkyShield · bloqueur éteint" if genre == "eteint" else "SkyShield · mauvaise clé", ("Home Assistant marche, mais le bloqueur est éteint : plus rien n'est retenu. " if genre == "eteint" else "Le bloqueur répond avec une autre clé que la nôtre. ") + "Si ce n'est pas toi, quelqu'un a un compte administrateur. Regarde Appareils et services. J'ai fermé l'accès de Claude.", True)

    def frais(s):
        return s.dernier is not None and s.e["absence"] is None and s.t() - s.le < 60

    def en_attente(s):
        """Pour le menu du badge : ceux de la maison d'abord, puis les plus récents. Les comptes passent par l'annonce."""
        if not s.frais():
            return []
        l = [x for x in s.dernier["essais"] if not x["refuse"] and not x["accorde"]]
        return sorted([x for x in l if x["sorte"] != "compte"], key=lambda x: (not x["maison"], not meme_box(x["ip"], s.box), -x["le"]))[:MENU_MAX]


CHAUD, TIEDE, TIENT = 65, 60, 600


def thermometre(chemin="/sys/class/thermal/thermal_zone0/temp"):
    """La température du processeur du Pi 4, au dixième. None : pas lisible."""
    try:
        with open(chemin) as f:
            d = int(f.read()) / 1000
        return round(d, 1) if 0 < d < 130 else None
    except (OSError, ValueError):
        return None


class Chaleur:
    """65 °C ou plus pendant 10 min : une alerte, une seule, sans sonner en boucle. Redite seulement après être redescendu."""
    def __init__(s, horloge=time.time):
        s.t, s.du, s.frais, s.dit, s.haut = horloge, None, None, False, 0.0

    def voir(s, d):
        t = s.t()
        if d is None:
            return None
        s.du = (s.du or t) if d >= CHAUD else None
        s.frais = (s.frais or t) if d < TIEDE else None
        if s.du:
            s.haut = max(s.haut, d)
        if not s.dit and s.du and t - s.du >= TIENT:
            s.dit = True
            return ("SkyShield · le Pi 4 chauffe", f"{d:.0f} °C, et plus de {CHAUD} °C depuis 10 min. Ouvre la façade de la niche pour l'aérer. Passé 80 °C, il ralentit tout seul.", False)
        if s.dit and s.frais and t - s.frais >= TIENT:
            s.dit, h, s.haut = False, s.haut, 0.0
            return ("SkyShield · le Pi 4 a refroidi", f"{d:.0f} °C. Il était monté à {h:.0f} °C.", "doux")
        return None


def lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def ecrire(chemin, j):
    t = chemin + ".tmp"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640), "w", encoding="utf-8") as f:
        json.dump(j, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, chemin)
