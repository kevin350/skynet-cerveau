"""Le coffre : le Pi 4 vient chercher les sauvegardes de Home Assistant et les garde hors de portée.
Personne ne peut lui en envoyer ni lui en faire effacer. Il ne prend que des fichiers chiffrés et n'a jamais la clé.
Garde 7 jours, 4 semaines, 6 mois. Tourne sous son propre compte, à part du gardien. Lancement : coffre.py <réglages.toml>"""
import asyncio, datetime as dt, hashlib, json, os, pathlib, re, shutil, sys, tarfile, time, tomllib
import httpx

JOURS, SEMAINES, MOIS = 7, 4, 6


def garder(dates, aujourdhui, jours=JOURS, semaines=SEMAINES, mois=MOIS):
    """Quelles copies garder. La plus récente de chaque jour, semaine et mois. Jamais moins que les 3 dernières."""
    d = sorted(dates, reverse=True)
    g = set(d[:3])
    for cle, k in ((lambda x: x.date(), jours), (lambda x: x.isocalendar()[:2], semaines), (lambda x: (x.year, x.month), mois)):
        vus = {}
        for x in d:
            vus.setdefault(cle(x), x)
        g |= set(sorted(vus.values(), reverse=True)[:k])
    return g


def choisir(liste, deja):
    """Une copie par jour, la dernière, complète et chiffrée ; les autres ne servent à rien ici."""
    par_jour = {}
    for b in liste:
        a = next((x for x in b.get("agents", {}) if x.endswith(".local")), None)
        if a and b["agents"][a].get("protected") and b.get("homeassistant_included") and not b.get("failed_agent_ids"):
            quand = dt.datetime.fromisoformat(b["date"]).astimezone()
            j = par_jour.get(quand.date())
            if not j or quand > j["quand"]:
                par_jour[quand.date()] = {"id": b["backup_id"], "agent": a, "quand": quand, "taille": b["agents"][a]["size"], "nom": b.get("name", "")}
    return [x for _, x in sorted(par_jour.items()) if x["id"] not in deja]


def saine(chemin, identifiant):
    """Le fichier s'ouvre, c'est bien celui demandé, et il est chiffré."""
    try:
        with tarfile.open(chemin) as t:
            for m in t:
                if m.name.lstrip("./") == "backup.json" and m.size < 5_000_000:
                    j = json.load(t.extractfile(m))
                    return j.get("slug") == identifiant and j.get("protected") is True
    except (tarfile.TarError, OSError, ValueError, AttributeError):
        pass
    return False


class Coffre:
    def __init__(s, c):
        s.c, s.lieu = c, pathlib.Path(c["dossier"])
        s.lieu.mkdir(parents=True, exist_ok=True)
        os.chmod(s.lieu, 0o700)
        s.index = s.lieu / "index.json"

    def lire(s):
        return json.loads(s.index.read_text()) if s.index.exists() else {}

    def ecrire(s, j):
        t = s.index.with_suffix(".tmp")
        t.write_text(json.dumps(j, ensure_ascii=False, indent=1))
        os.replace(t, s.index)

    def dire(s, soucis):
        """Ce que l'écran SkyShield a le droit de savoir : des dates et un nombre, jamais où ni quoi."""
        if f := s.c.get("dit"):
            v = list(s.lire().values())
            j = {"dernier": max((dt.datetime.fromisoformat(x["date"]).timestamp() for x in v), default=0), "pris": max((x.get("pris", 0) for x in v), default=0), "copies": len(v), "soucis": soucis, "le": time.time()}
            with open(os.open(f + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640), "w") as x:
                json.dump(j, x, ensure_ascii=False)
            os.replace(f + ".tmp", f)

    async def liste(s, h):
        """Par la connexion de HA : il n'y a pas de route simple pour lister."""
        import websockets
        u = s.c["home_assistant"].replace("http", "ws", 1) + "/api/websocket"
        async with websockets.connect(u, max_size=20_000_000, proxy=None) as w:
            await w.recv()
            await w.send(json.dumps({"type": "auth", "access_token": s.c["jeton"]}))
            if json.loads(await w.recv())["type"] != "auth_ok":
                raise RuntimeError("Home Assistant refuse le compte du coffre")
            await w.send(json.dumps({"id": 1, "type": "backup/info"}))
            r = json.loads(await w.recv())
            if not r.get("success"):
                raise RuntimeError(str(r.get("error")))
            return r["result"]["backups"]

    async def prendre(s, h, b):
        fin = s.lieu / f"{b['quand']:%Y-%m-%d_%H%M}_{re.sub('[^a-z0-9]', '', b['id'])}.tar"
        tmp = fin.with_suffix(".part")
        if shutil.disk_usage(s.lieu).free < b["taille"] * 1.2 + s.c.get("reserve", 2_000_000_000):
            raise RuntimeError("plus assez de place sur la carte du Pi 4")
        try:
            e = hashlib.sha256()
            async with h.stream("GET", f"{s.c['home_assistant']}/api/backup/download/{b['id']}", params={"agent_id": b["agent"]}, headers={"Authorization": "Bearer " + s.c["jeton"]}) as r:
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    async for m in r.aiter_bytes(1 << 20):
                        f.write(m)
                        e.update(m)
                        if f.tell() > b["taille"] * 1.5 + 50_000_000:
                            raise RuntimeError("fichier bien plus gros qu'annoncé")
                    f.flush()
                    os.fsync(f.fileno())
            if not saine(tmp, b["id"]):
                raise RuntimeError("fichier abîmé, ou pas chiffré")
            os.chmod(tmp, 0o400)
            os.replace(tmp, fin)
        finally:
            tmp.unlink(missing_ok=True)
        return {"id": b["id"], "nom": b["nom"], "date": b["quand"].isoformat(), "taille": fin.stat().st_size, "sha256": e.hexdigest(), "pris": time.time()}, fin.name

    async def tour(s, maintenant=None):
        """Un passage. Rend les soucis à dire à Kevin."""
        soucis, idx, maintenant = [], s.lire(), maintenant or dt.datetime.now().astimezone()
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(600, connect=15)) as h:
            try:
                for b in choisir(await s.liste(h), {x["id"] for x in idx.values()}):
                    if b["quand"] < maintenant - dt.timedelta(days=JOURS):
                        continue
                    if b["quand"] > maintenant + dt.timedelta(hours=1):
                        soucis.append("Une sauvegarde porte une date dans le futur : laissée de côté.")
                        continue
                    try:
                        fiche, nom = await s.prendre(h, b)
                        idx[nom] = fiche
                        s.ecrire(idx)
                    except (httpx.HTTPError, RuntimeError, OSError) as x:
                        soucis.append(f"Sauvegarde du {b['quand']:%d/%m} pas copiée : {x or type(x).__name__}.")
            except Exception as x:
                soucis.append(f"Home Assistant ne donne pas ses sauvegardes : {x or type(x).__name__}.")
        dates = {n: dt.datetime.fromisoformat(f["date"]) for n, f in idx.items()}
        # On n'efface que si une copie récente et saine est là : une maison muette ou piégée ne vide jamais le coffre.
        if dates and max(dates.values()) > maintenant - dt.timedelta(hours=36):
            bons = garder(dates.values(), maintenant)
            for n in [n for n, d in dates.items() if d not in bons]:
                (s.lieu / n).unlink(missing_ok=True)
                del idx[n]
            s.ecrire(idx)
        else:
            soucis.append("Aucune sauvegarde de moins de 36 h dans le coffre.")
        for n, f in idx.items():
            p = s.lieu / n
            if not p.exists() or p.stat().st_size != f["taille"]:
                soucis.append(f"Copie abîmée ou disparue : {n}.")
        return soucis

    def controler(s):
        """Une fois par semaine : relire tout, octet par octet."""
        mauvais = []
        for n, f in s.lire().items():
            e = hashlib.sha256()
            try:
                with open(s.lieu / n, "rb") as x:
                    while m := x.read(1 << 20):
                        e.update(m)
            except OSError:
                pass
            if e.hexdigest() != f["sha256"]:
                mauvais.append(n)
        return mauvais


async def main(chemin):
    c = tomllib.load(open(chemin, "rb"))
    k = Coffre(c)
    soucis = await k.tour()
    if dt.date.today().weekday() == 6:
        soucis += [f"Copie abîmée : {n}." for n in k.controler()]
    k.dire(soucis)
    if soucis:
        p = c["pushover"]
        try:
            async with httpx.AsyncClient(timeout=15) as h:
                await h.post(p.get("adresse", "https://api.pushover.net/1/messages.json"), data={"token": p["application"], "user": p["utilisateur"], "title": "SkyShield · coffre", "message": "\n".join(soucis)[:1000], "priority": 1})
        except httpx.HTTPError as x:
            print("Pushover injoignable :", type(x).__name__)
    print("\n".join(soucis) or f"Coffre à jour : {len(k.lire())} copies.")
    return bool(soucis)


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1])))
