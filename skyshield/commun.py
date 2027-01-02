"""Ce que partagent le veilleur et les leurres : le journal qu'on ne peut pas retoucher en douce, et la notification."""
import asyncio, hashlib, json, logging, os, time
import httpx

log = logging.getLogger("skyshield")


def lire(chemin):
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return None


def ecrire(chemin, texte):
    t = chemin + ".tmp"
    with open(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640), "w", encoding="utf-8") as f:
        f.write(texte)
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, chemin)


class Journal:
    """Une ligne par événement, chaînée à la précédente : une ligne retirée ou changée se voit."""
    def __init__(s, chemin, maxi=20_000_000):
        s.chemin, s.fin, s.maxi, s.plein = str(chemin), "0" * 64, maxi, False
        if os.path.exists(s.chemin):
            with open(s.chemin, encoding="utf-8") as f:
                for l in f:
                    try:
                        s.fin = json.loads(l)["sceau"]
                    except (ValueError, KeyError):  # ligne coupée par une panne de courant : la chaîne repart, et verifier() le montre
                        pass

    def __call__(s, quoi, **d):
        if s.plein or os.path.exists(s.chemin) and os.path.getsize(s.chemin) > s.maxi:
            s.plein = True  # un intrus ne remplit pas la carte du Pi 4
            return
        j = {"le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "quoi": quoi, **d}
        s.fin = j["sceau"] = hashlib.sha256((s.fin + json.dumps(j, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
        with open(s.chemin, "a", encoding="utf-8") as f:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")

    @staticmethod
    def verifier(chemin):
        fin = "0" * 64
        with open(chemin, encoding="utf-8") as f:
            for i, l in enumerate(f, 1):
                try:
                    j = json.loads(l)
                    sceau = j.pop("sceau")
                except (ValueError, KeyError):
                    return i
                fin = hashlib.sha256((fin + json.dumps(j, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
                if sceau != fin:
                    return i
        return 0


class Pousser:
    """Pushover, sans passer par Home Assistant ni Gmail. Ne lève jamais : rend vrai si le message est bien parti.
    niveau : True = urgent, redit chaque minute jusqu'au « vu », avec le lien « Tout couper » ; « haut » = une fois, qui se remarque ;
    False = normal ; « doux » = s'affiche sans sonner."""
    def __init__(s, c, journal, lien=None):
        s.c, s.journal, s.lien, s.h = c, journal, lien, httpx.AsyncClient(timeout=15)

    async def __call__(s, titre, message, niveau=False):
        d = {"token": s.c["application"], "user": s.c["utilisateur"], "title": titre[:250],
             "message": message if len(message) < 1000 else message[:950] + "\n… suite dans le carnet", "priority": {True: 2, "haut": 1, "doux": -1}.get(niveau, 0)}
        if niveau is True:
            d |= {"retry": 60, "expire": 1800}
            l = lire(s.lien) if s.lien else None
            if l and l.get("url") and l.get("fin", 0) > time.time():
                d |= {"url": l["url"], "url_title": "Tout couper"}
        for essai in range(3):
            try:
                r = await s.h.post(s.c.get("adresse", "https://api.pushover.net/1/messages.json"), data=d)
                if r.status_code == 200:
                    return True
                log.error("Pushover répond %s", r.status_code)
                if r.status_code < 500:
                    break
            except httpx.HTTPError as e:
                log.error("Pushover injoignable : %s", type(e).__name__)
            await asyncio.sleep(s.c.get("pause", 2) * (essai + 1))
        s.journal("notification_ratee", titre=titre)
        return False
