"""Le témoin : une petite app dans Home Assistant (Pi 5), les yeux et les mains du veilleur (Pi 4), et le bout du lien chiffré.

Il ne décide de rien. Il dit de quoi la maison est faite (des empreintes et des noms, jamais un mot de passe ni une clé),
garde une copie de chaque module accepté, et remet la dernière bonne version quand le veilleur le demande.
Tout ce que le Pi 4 demande au Pi 5 passe par stunnel (TLS 1.3, une clé connue des deux seuls) : 8211 = Home Assistant, 8212 = le témoin.
Chaque demande est en plus signée, ne sert qu'une fois, et chaque réponse est signée aussi."""
import base64, hashlib, hmac, json, os, pathlib, re, secrets, shutil, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "0.2.0"
CONF = pathlib.Path(os.environ.get("TEMOIN_CONF", "/homeassistant"))
DATA = pathlib.Path(os.environ.get("TEMOIN_DATA", "/data"))
SUPERVISEUR = os.environ.get("TEMOIN_SUPERVISEUR", "http://supervisor")
APPAIRAGE = 600  # secondes après le premier démarrage, une seule fois
NOM = re.compile(r"[a-z0-9_]{1,80}")
MAXI = 20_000


class Refus(Exception):
    pass


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Maison:
    def __init__(s, conf=CONF, data=DATA):
        s.conf, s.data, s.cc = pathlib.Path(conf), pathlib.Path(data), pathlib.Path(conf) / "custom_components"
        s.cache, s.verrou = {}, threading.Lock()
        for d in ("bons", "coupes"):
            (s.data / d).mkdir(parents=True, exist_ok=True)

    # Empreintes
    def fichier(s, p, frais=False):
        """La date de changement (ctime) ne se falsifie pas depuis un module : on ne relit que ce qui a bougé. La nuit, on relit tout."""
        e = p.lstat()
        if p.is_symlink():
            return "lien:" + os.readlink(p)
        if not p.is_file():
            return "special"
        cle, vu = str(p), (e.st_ino, e.st_size, e.st_mtime_ns, e.st_ctime_ns)
        if not frais and s.cache.get(cle, (None,))[0] == vu:
            return s.cache[cle][1]
        h = hashlib.sha256()
        with open(p, "rb") as f:
            while m := f.read(1 << 20):
                h.update(m)
        s.cache[cle] = (vu, h.hexdigest())
        return h.hexdigest()

    def arbre(s, racine, frais=False):
        """(empreinte du dossier, fichiers compilés à part). Un lien vers ailleurs compte comme un fichier, il n'est pas suivi."""
        lignes, compiles = [], {}
        for d, ds, fs in os.walk(racine):
            ds.sort()
            for n in sorted(fs) + [x for x in ds if (pathlib.Path(d) / x).is_symlink()]:
                p = pathlib.Path(d) / n
                r = str(p.relative_to(racine))
                try:
                    if "__pycache__" in p.parts and n.endswith(".pyc") and not p.is_symlink():
                        if frais:  # on saute l'en-tête, qui porte la date : seul le programme compte
                            with open(p, "rb") as f:
                                f.seek(16)
                                compiles[r] = sha(f.read())[:16]
                        continue
                    lignes.append(f"{r}\0{s.fichier(p, frais)}")
                except FileNotFoundError:
                    continue
        return sha("\n".join(lignes).encode()), compiles

    def modules(s, frais=False):
        r = {}
        if not s.cc.is_dir():
            return r
        for p in sorted(s.cc.iterdir()):
            if p.name == "__pycache__":
                continue
            if p.is_symlink() or p.is_dir():
                e, c = (s.fichier(p), {}) if p.is_symlink() else s.arbre(p, frais)
                try:
                    m = json.loads((p / "manifest.json").read_text("utf-8"))
                    nom, v = str(m.get("name", ""))[:80], str(m.get("version", ""))[:40]
                except (OSError, ValueError, AttributeError):
                    nom, v = "", ""
                r[p.name] = {"e": e, "nom": nom, "v": v, **({"compiles": c} if c else {})}
            else:
                r[p.name] = {"e": s.fichier(p, frais), "nom": "", "v": ""}
        return r

    def demarrage(s):
        """Quand Home Assistant a démarré, d'après son propre fichier de verrou."""
        try:
            return float(json.loads((s.conf / ".ha_run.lock").read_text())["start_ts"])
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def stockage(s, nom):
        try:
            return json.loads((s.conf / ".storage" / nom).read_text("utf-8"))["data"]
        except (OSError, ValueError, KeyError):
            return {}

    def comptes(s):
        """Qui existe et qui est connecté. Jamais les jetons eux-mêmes."""
        d = s.stockage("auth")
        noms = {u["id"]: u.get("name") or "sans nom" for u in d.get("users", [])}
        return {
            "comptes": {u["id"]: {"nom": noms[u["id"]], "droits": ",".join(sorted(u.get("group_ids", []))) + (" proprio" if u.get("is_owner") else ""),
                                  "actif": bool(u.get("is_active")), "local": bool(u.get("local_only"))} for u in d.get("users", [])},
            "acces": {t["id"]: {"compte": noms.get(t.get("user_id"), "?"), "nom": str(t.get("client_name") or t.get("client_id") or "")[:80],
                                "type": t.get("token_type", ""), "ip": str(t.get("last_used_ip") or "")} for t in d.get("refresh_tokens", [])
                      if t.get("token_type") != "system"},
        }

    def integrations(s):
        return {e["entry_id"]: {"domaine": e.get("domain", ""), "nom": str(e.get("title", ""))[:80], "coupee": bool(e.get("disabled_by"))}
                for e in s.stockage("core.config_entries").get("entries", [])}

    @staticmethod
    def morceaux(texte, liste):
        """automations.yaml (liste) ou scripts.yaml (clés), coupé objet par objet, tel que Home Assistant l'écrit."""
        r, k, b = {}, None, []
        for l in texte.splitlines() + [None]:
            debut = l is None or (l.startswith("- ") if liste else re.match(r"[^\s#][^:]*:", l))
            if debut:
                if b:
                    t = "\n".join(b)
                    a = re.search(r"^\s+alias: (.+)$|^- alias: (.+)$", t, re.M)
                    i = (re.search(r"^- id: (.+)$|^\s+id: (.+)$", t, re.M) if liste else None)
                    cle = ((i[1] or i[2]) if i else k).strip().strip("'\"") if (i or k) else sha(t.encode())[:12]
                    r[cle] = {"e": sha(t.encode())[:16], "nom": (a[1] or a[2]).strip().strip("'\"")[:80] if a else ""}
                b = []
            if l is not None:
                if debut and not liste:
                    k = l.split(":")[0]
                if debut or b:
                    b.append(l)
        return r

    def maison(s):
        """La grande photo de la nuit."""
        def lire(n):
            try:
                return (s.conf / n).read_text("utf-8")
            except OSError:
                return ""
        yaml = {}
        for p in [*s.conf.glob("*.yaml"), *(x for d in ("packages", "custom_templates", "python_scripts", "blueprints", "pyscript") for x in (s.conf / d).rglob("*"))]:
            n = str(p.relative_to(s.conf))
            if p.is_file() and n not in ("automations.yaml", "scripts.yaml"):
                yaml[n] = s.fichier(p, True)[:16]
        www = {}
        for d, ds, fs in os.walk(s.conf / "www"):
            for n in fs:
                p = pathlib.Path(d) / n
                if p.suffix.lower() in (".js", ".mjs", ".html", ".css", ".gz", ".svg") or p.is_symlink():
                    www[str(p.relative_to(s.conf / "www"))] = s.fichier(p, True)[:16]
        res = {str(x.get("id")): {"e": sha(json.dumps([x.get("url"), x.get("type")]).encode())[:16], "nom": str(x.get("url", ""))[:60]} for x in s.stockage("lovelace_resources").get("items", [])}
        tab = {p.name: sha(p.read_bytes())[:16] for p in (s.conf / ".storage").glob("lovelace*") if p.name != "lovelace_resources"} if (s.conf / ".storage").is_dir() else {}
        apps = {}
        for a in s.stockage("core.device_registry").get("devices", []):
            for i in a.get("identifiers", []):
                if len(i) == 2 and i[0] == "hassio":
                    apps[i[1]] = {"nom": str(a.get("name", ""))[:80], "v": str(a.get("sw_version", ""))[:40]}
        return {"modules": s.modules(True), **s.comptes(), "integrations": s.integrations(), "apps": apps, "version": lire(".HA_VERSION").strip()[:20],
                "automatismes": s.morceaux(lire("automations.yaml"), True), "scripts": s.morceaux(lire("scripts.yaml"), False),
                "ecrans": res, "tableaux": tab, "yaml": yaml, "www": www, "demarrage": s.demarrage()}

    # Gestes
    def _module(s, nom):
        if not NOM.fullmatch(str(nom)):
            raise Refus("nom de module impossible")
        return s.cc / nom

    def accepter(s, nom, empreinte):
        """Garde une copie de la version acceptée (les deux dernières)."""
        with s.verrou:
            p, bons = s._module(nom), s.data / "bons" / nom
            fin = bons / str(empreinte)
            if not re.fullmatch(r"[0-9a-f]{64}", str(empreinte)) or not p.is_dir() or p.is_symlink():
                raise Refus("rien à garder")
            if not fin.exists():
                bons.mkdir(parents=True, exist_ok=True)
                tmp = bons / ("tmp" + secrets.token_hex(4))
                try:
                    shutil.copytree(p, tmp, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
                    if s.arbre(tmp)[0] != empreinte:
                        raise Refus("le module a changé entre-temps")
                    tmp.rename(fin)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)
            fin.touch()
            for vieux in sorted(bons.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True)[2:]:
                shutil.rmtree(vieux, ignore_errors=True)
            return {"garde": True}

    def _mettre(s, source, p):
        tmp = s.conf / (".skyshield_" + secrets.token_hex(4))
        try:
            shutil.copytree(source, tmp, symlinks=True)
            tmp.rename(p)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def couper(s, nom, vue, bonne=None):
        """Écarte la version « vue » et remet « bonne » s'il y en a une. Ne coupe que ce que le veilleur a vraiment vu."""
        with s.verrou:
            p = s._module(nom)
            if not (p.exists() or p.is_symlink()):
                raise Refus("le module n'est plus là")
            la = s.fichier(p) if p.is_symlink() or p.is_file() else s.arbre(p, True)[0]
            if la != vue:
                raise Refus("le module a encore changé")
            source = s.data / "bons" / nom / str(bonne) if bonne else None
            if source and (not re.fullmatch(r"[0-9a-f]{64}", str(bonne)) or not source.is_dir() or s.arbre(source, True)[0] != bonne):
                source = None  # copie absente ou abîmée : on écarte quand même
            coupe = s.data / "coupes" / nom
            if coupe.is_symlink() or coupe.is_file():
                coupe.unlink()
            shutil.rmtree(coupe, ignore_errors=True)
            shutil.move(str(p), coupe)
            if source:
                s._mettre(source, p)
            return {"coupe": True, "remis": bool(source)}

    def remettre(s, nom, vue):
        """Kevin a dit « c'est moi » : la version écartée revient."""
        with s.verrou:
            p, coupe = s._module(nom), s.data / "coupes" / nom
            if not coupe.is_dir() or coupe.is_symlink() or s.arbre(coupe, True)[0] != vue:
                raise Refus("la version écartée n'est plus là")
            if p.exists():
                shutil.rmtree(p)
            s._mettre(coupe, p)
            return {"remis": True}

    # Superviseur
    def superviseur(s, methode, chemin):
        r = urllib.request.Request(SUPERVISEUR + chemin, method=methode, headers={"Authorization": "Bearer " + os.environ.get("SUPERVISOR_TOKEN", "")}, data=b"{}" if methode == "POST" else None)
        with urllib.request.urlopen(r, timeout=20) as x:
            return json.loads(x.read() or b"{}").get("data") or {}

    def port(s):
        """Sur quelle porte Home Assistant répond : elle se change dans ses réglages, on la demande au lieu de la supposer."""
        for _ in range(10):
            try:
                return int(s.superviseur("GET", "/core/info")["port"])
            except (OSError, ValueError, KeyError, TypeError):
                time.sleep(float(os.environ.get("TEMOIN_PAUSE", 3)))
        return 8123

    def occupe(s):
        """Une sauvegarde ou une mise à jour en cours ? Dans le doute : oui."""
        def vivant(js):
            return any(not j.get("done") or vivant(j.get("child_jobs") or []) for j in js)
        try:
            return vivant(s.superviseur("GET", "/jobs/info").get("jobs", []))
        except Exception:
            return True

    def redemarrer(s):
        if s.occupe():
            raise Refus("sauvegarde ou mise à jour en cours")
        threading.Thread(target=lambda: s.superviseur("POST", "/core/restart"), daemon=True).start()
        return {"parti": True}


class Porte:
    """Signature des deux côtés, avec un jeton à usage unique."""
    def __init__(s, maison, horloge=time.time, relie=lambda cle: None):
        s.m, s.t, s.defis, s.debut, s.verrou, s.relie = maison, horloge, {}, horloge(), threading.Lock(), relie
        s.fic = maison.data / "cle"

    def cle(s):
        return s.fic.read_text().strip() if s.fic.exists() else None

    def appairer(s, cle):
        with s.verrou:
            if s.cle() or s.t() - s.debut > APPAIRAGE:
                raise Refus("déjà relié, ou trop tard : réinstaller le témoin pour recommencer")
            if not re.fullmatch(r"[0-9a-f]{64}", str(cle)):
                raise Refus("clé illisible")
            with open(os.open(s.fic, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
                f.write(cle)
        s.relie(cle)
        return {"code": sha(("appairage" + cle).encode())[:6]}

    def defi(s):
        with s.verrou:
            s.defis = {d: f for d, f in s.defis.items() if f > s.t()}
            if len(s.defis) >= 200:
                raise Refus("trop de demandes")
            d = secrets.token_hex(16)
            s.defis[d] = s.t() + 30
            return {"defi": d}

    def traiter(s, corps, defi, preuve):
        cle = s.cle()
        if not cle or not hmac.compare_digest(str(preuve).encode(), hmac.new(cle.encode(), f"demande\n{defi}\n".encode() + corps, "sha256").hexdigest().encode()):
            raise Refus("signature")
        with s.verrou:
            if s.defis.pop(defi, 0) <= s.t():
                raise Refus("trop tard ou déjà servi")
        j = json.loads(corps)
        faire = {"modules": lambda: {"modules": s.m.modules(), "demarrage": s.m.demarrage(), "heure": time.time(), **s.m.comptes()},
                 "maison": s.m.maison, "occupe": lambda: {"occupe": s.m.occupe()}, "redemarrer": s.m.redemarrer,
                 "accepter": lambda: s.m.accepter(j["module"], j["empreinte"]), "couper": lambda: s.m.couper(j["module"], j["vue"], j.get("bonne")),
                 "remettre": lambda: s.m.remettre(j["module"], j["vue"])}.get(j.get("quoi"))
        if not faire:
            raise Refus("demande inconnue")
        return faire()

    def signer(s, defi, corps):
        return hmac.new((s.cle() or "").encode(), f"reponse\n{defi}\n".encode() + corps, "sha256").hexdigest()


def serveur(porte, adresse):
    class H(BaseHTTPRequestHandler):
        timeout, server_version, sys_version = 20, "temoin", ""

        def _dire(s, code, j, defi=None):
            b = json.dumps(j, ensure_ascii=False).encode()
            s.send_response(code)
            s.send_header("Content-Length", str(len(b)))
            if defi:
                s.send_header("X-Preuve", porte.signer(defi, b))
            s.end_headers()
            s.wfile.write(b)

        def do_POST(s):
            defi = s.headers.get("X-Defi", "")[:64]
            try:
                n = int(s.headers.get("Content-Length") or 0)
                if not 0 <= n <= MAXI:
                    raise Refus("trop gros")
                corps = s.rfile.read(n)
                if s.path == "/defi":
                    return s._dire(200, porte.defi())
                if s.path == "/appairer":
                    return s._dire(200, porte.appairer(json.loads(corps)["cle"]))
                if s.path != "/":
                    return s._dire(404, {})
                s._dire(200, {"ok": True, **porte.traiter(corps, defi, s.headers.get("X-Preuve", ""))}, defi)
            except Refus as e:
                signe = str(e) not in ("signature", "trop tard ou déjà servi", "trop gros")
                s._dire(409 if signe else 403, {"ok": False, "refus": str(e) if signe else ""}, defi if signe and porte.cle() else None)
            except (ValueError, KeyError, TypeError):
                s._dire(400, {"ok": False})
            except OSError as e:
                s._dire(500, {"ok": False, "refus": type(e).__name__}, defi if porte.cle() else None)

        def log_message(s, *a):
            pass
    return ThreadingHTTPServer(adresse, H)


class Lien:
    """Le bout du lien chiffré, tenu par stunnel. D'abord avec un code écrit au journal de l'app, que Kevin tape une fois sur le Pi 4 ;
    puis, dès que les deux Pi sont reliés, avec une clé que personne n'a vue."""
    def __init__(s, data, ports=(8211, 8212), vers=("homeassistant:8123", "127.0.0.1:8210"), ecoute="0.0.0.0"):
        s.d, s.p, s.ports, s.vers, s.ecoute = pathlib.Path(data), None, ports, vers, ecoute

    def code(s):
        f = s.d / "code"
        if not f.exists():
            with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as x:
                x.write(base64.b32encode(secrets.token_bytes(15)).decode())
        c = f.read_text()
        return "-".join(c[i:i + 4] for i in range(0, 24, 4))

    def poser(s, graine):
        with open(os.open(s.d / "lien.psk", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(f"pi4:{psk(graine)}\n")
        (s.d / "stunnel.conf").write_text("foreground = yes\npid =\nsyslog = no\ndebug = 3\nsslVersionMin = TLSv1.3\n" + "".join(
            f"[{n}]\naccept = {s.ecoute}:{p}\nconnect = {v}\nciphers = PSK\nPSKsecrets = {s.d}/lien.psk\nTIMEOUTidle = 3600\n" for n, p, v in zip(("maison", "temoin"), s.ports, s.vers)))
        vieux, s.p = s.p, None
        if vieux:
            vieux.terminate()
            vieux.wait(10)
        s.p = subprocess.Popen(["stunnel", str(s.d / "stunnel.conf")])

    def relie(s, cle):
        def plus_tard():
            time.sleep(1)  # la réponse part d'abord par l'ancien lien
            s.poser(cle)
            (s.d / "code").unlink(missing_ok=True)
        threading.Thread(target=plus_tard, daemon=True).start()


def psk(graine):
    return sha(("lien:" + graine.replace("-", "").upper()).encode()) if len(graine) < 64 else sha(("lien:" + graine).encode())


if __name__ == "__main__":
    DATA.mkdir(parents=True, exist_ok=True)
    port = int(os.environ.get("TEMOIN_PORT", 8210))
    base = int(os.environ.get("LIEN_PORT", 8211))
    m = Maison()
    l = Lien(DATA, (base, base + 1), (os.environ.get("LIEN_MAISON") or f"homeassistant:{m.port()}", f"127.0.0.1:{port}"), os.environ.get("LIEN_ECOUTE", "0.0.0.0"))
    p = Porte(m, relie=l.relie)
    l.poser(p.cle() or l.code())
    print("Home Assistant :", l.vers[0], flush=True)
    print("Témoin", VERSION, "· relié au Pi 4" if p.cle() else f"· attend le Pi 4 pendant 10 minutes · code à taper sur le Pi 4 : {l.code()}", flush=True)
    threading.Thread(target=serveur(p, ("127.0.0.1", port)).serve_forever, daemon=True).start()
    while True:  # si le lien tombe, l'app s'arrête et Home Assistant la relance
        time.sleep(5)
        if l.p and l.p.poll() is not None:
            sys.exit("Le lien chiffré s'est arrêté")
