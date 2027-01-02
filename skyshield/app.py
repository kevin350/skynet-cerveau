"""SkyShield, le réseau. Deux portes séparées :
  - celle de Claude (127.0.0.1, au bout de la liaison sortante) : une route pour les outils, et une qui ne sait que tout couper ;
  - celle de Kevin (réseau de la maison) : le badge, l'écran, le détail d'une demande et la feuille de secours.
ha-mcp tourne à côté, sur 127.0.0.1, et n'est joignable que par ici. Le bloqueur de Home Assistant est interrogé toutes les 5 s (maison.py)."""
import asyncio, hashlib, html, ipaddress, json, logging, os, re, secrets, sys, time, tomllib
from collections import deque
from urllib.parse import parse_qs
from contextlib import asynccontextmanager
import httpx, uvicorn
from starlette.applications import Starlette
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route
import controle, ecran, maison, pages, presence as pres
from gardien import ETAPES_MAX, FAMILLES, MAISON_FERME, MAISON_OUVRE, TAILLE_MAX, Gardien, masquer, propre, sha, titre_court
from presence import Presence

log = logging.getLogger("skyshield")
VERSION = "0.5.1"
JOUR, BISCUIT, LIENS_MAX = 86400, 400 * 86400, 60
NUM = {"type": "object", "properties": {"numero": {"type": "integer"}}, "required": ["numero"], "additionalProperties": False}
OUTILS = [
    {"name": "skyshield_demander", "annotations": {"readOnlyHint": False, "destructiveHint": False},
     "description": "Demande à Kevin, en UNE fois, l'accord pour une liste de modifications (gestes) et/ou des lectures sensibles. Regroupe tout un déploiement ici : un seul badge. Donne le numéro à Kevin et attends sa réponse dans la conversation.",
     "inputSchema": {"type": "object", "additionalProperties": False, "properties": {
         "titre": {"type": "string", "description": "Ce que tu veux faire, en quelques mots simples."},
         "gestes": {"type": "array", "maxItems": ETAPES_MAX, "items": {"type": "object", "properties": {"outil": {"type": "string"}, "arguments": {"type": "object"}}, "required": ["outil", "arguments"], "additionalProperties": False}},
         "lectures": {"type": "array", "items": {"type": "string", "enum": list(FAMILLES)}}}}},
    {"name": "skyshield_etat", "annotations": {"readOnlyHint": True}, "description": "Où en est une demande, ou l'accès en général (sans numéro).",
     "inputSchema": {"type": "object", "properties": {"numero": {"type": "integer"}}, "additionalProperties": False}},
    {"name": "skyshield_poser", "annotations": {"readOnlyHint": False, "destructiveHint": True},
     "description": "Pose, dans l'ordre, les gestes d'une demande que Kevin vient d'accorder. S'arrête au premier échec ; un geste refusé par ha-mcp peut être reposé tel quel pendant les 10 minutes, sans nouveau badge. « etape » pose un seul geste. « config_hash » (avec « etape ») et « BestPracticeKey » remplacent ceux de la demande s'ils ont changé.",
     "inputSchema": {"type": "object", "properties": {"numero": {"type": "integer"}, "etape": {"type": "integer"}, "config_hash": {"type": "string"}, "BestPracticeKey": {"type": "string"}}, "required": ["numero"], "additionalProperties": False}},
]
MODE = ("SkyShield garde cette maison. Lire est libre une fois l'accès ouvert par le badge de Kevin. Toute modification attend son accord : prépare tout, "
        "puis un seul appel à skyshield_demander avec la liste complète, donne le numéro à Kevin, attends qu'il dise avoir badgé, puis skyshield_poser. "
        "Ne cherche jamais à contourner un refus.\n\n")
LIBRE_RPC = {"initialize", "ping", "tools/list", "resources/list", "resources/read", "resources/templates/list", "prompts/list", "prompts/get"}
FERMEE = {"Referrer-Policy": "no-referrer", "Cache-Control": "no-store", "X-Frame-Options": "DENY"}


def texte(t, erreur=False):
    return {"content": [{"type": "text", "text": t}], "isError": erreur}


class Journal:
    """Une ligne par événement, chaînée à la précédente : une ligne retirée ou changée se voit."""
    def __init__(s, chemin):
        s.chemin, s.fin, s.n, s.recents = chemin, "0" * 64, 0, deque(maxlen=300)
        if os.path.exists(chemin):
            for l in open(chemin, encoding="utf-8"):
                j = json.loads(l)
                # Le numéro qui suit est celui des demandes de Claude : ceux du bloqueur ne comptent pas
                s.fin, s.n = j["sceau"], max(s.n, j.get("n") or 0) if j["quoi"] not in ("nouveau", "badge_maison") else s.n
                s.recents.append(j)

    def __call__(s, quoi, **d):
        j = {"le": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "quoi": quoi, **d}
        s.fin = j["sceau"] = hashlib.sha256((s.fin + json.dumps(j, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
        s.recents.append(j)
        with open(s.chemin, "a", encoding="utf-8") as f:
            f.write(json.dumps(j, ensure_ascii=False) + "\n")

    @staticmethod
    def verifier(chemin):
        fin = "0" * 64
        for i, l in enumerate(open(chemin, encoding="utf-8"), 1):
            j = json.loads(l)
            sceau = j.pop("sceau")
            fin = hashlib.sha256((fin + json.dumps(j, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
            if sceau != fin:
                return i
        return 0


class Appareil:
    """Le seul appareil qui a la main : sa clé, son adresse sur le Wi-Fi, et l'empreinte de la feuille en cours."""
    def __init__(s, chemin):
        s.chemin, s.le = chemin, 0

    def lire(s):
        if not os.path.exists(s.chemin):
            return {}
        s.le = os.stat(s.chemin).st_mtime_ns
        with open(s.chemin, encoding="utf-8") as f:
            return json.load(f)

    def change(s):
        return os.path.exists(s.chemin) and os.stat(s.chemin).st_mtime_ns != s.le

    def ecrire(s, **d):
        maison.ecrire(s.chemin, {**s.lire(), **d})
        s.le = os.stat(s.chemin).st_mtime_ns


class Memoire:
    """Ce que SkyShield ne doit pas oublier en redémarrant : tout est-il coupé, quels écrans sont ouverts, quels liens de coupure valent
    encore. Jamais un lien ni un souvenir en clair : leurs empreintes."""
    def __init__(s, chemin):
        s.chemin = chemin
        s.d = {"coupe": None, "rouvrir": False, "liens": {}, "servis": [], "ecrans": {}, "intrus": None, "intrus_vu": 0, "verrous": {}, "menu": "titres", **(maison.lire(chemin) or {})}

    def garder(s, **k):
        s.d.update(k)
        maison.ecrire(s.chemin, s.d)

    def __getitem__(s, k):
        return s.d[k]


class SkyShield:
    def __init__(s, c):
        s.c, s.taches = c, set()
        s.journal = Journal(c["journal"])
        s.appareil = Appareil(c["appareil"])
        s.m = Memoire(c.get("memoire") or os.path.join(os.path.dirname(c["journal"]), "memoire.json"))
        s.g = Gardien({k: v for k, v in c.get("appareils", {}).items() if k != "iphone"}, time.monotonic, s.prevenir, s.consigner, s.journal.n + 1)
        for a, k in s.g.appareils.items():
            if len(k) < 32:
                sys.exit(f"La clé de « {a} » est trop courte (32 caractères au moins).")
        if len(c["claude"]["chemin"]) < 32:
            sys.exit("L'adresse secrète de Claude est trop courte (32 caractères au moins).")
        s.g.coupe = bool(s.m["coupe"])
        s.haut = httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(225, connect=10))
        s.dehors = httpx.AsyncClient(timeout=15)
        s.presence = Presence(absence=c.get("absence", 600)) if c.get("presence", True) else None
        s.g.chez = s.presence is None  # dehors tant que l'iPhone n'a pas été vu
        s.origines = [ipaddress.ip_network(x) for x in c["claude"].get("origines", [])]
        s.lecture_seule, s.pose, s.imprimer, s.entrees, s.annonces, s.macs, s.ne_le = None, asyncio.Lock(), {}, {}, {}, {}, time.time()
        s.a_redire, s.bloqueur, s.guet = [], None, None
        s.chaleur, s.pi4_le, s.appareils_le, s.ecran_voulu = maison.Chaleur(time.monotonic), 0.0, 0.0, 0.0
        if b := c.get("bloqueur"):
            s.etat_maison = b["etat"]
            s.guet = maison.Guet(maison.lire(b["etat"]), time.time, s.journal, s.g.fermer)
            s.bloqueur = maison.Bloqueur(b["adresse"], b["cle"], s.haut)
            s.bloqueur.depuis, s.bloqueur.reveil = s.guet.e["depuis"], s.guet.e["reveil"]
            s.parle = asyncio.Lock()
        s.verrous = controle.Verrous(s.m["verrous"], time.time, s.journal)
        s.relire()
        s.partager_lien()

    def relire(s):
        a = s.appareil.lire()
        s.g.feuille = a.get("feuille")
        if a.get("cle"):
            s.g.appareils["iphone"] = a["cle"]
        if s.presence and (a.get("ip"), a.get("mac")) != (s.presence.ip, s.presence.mac):
            s.presence.suivre(a.get("ip", ""), a.get("mac", ""))

    def consigner(s, quoi, **d):
        """Le journal, et pour le veilleur la copie de ce qui le regarde, rien d'autre : ce que nomme une liste de Claude, et si Kevin l'a accordée."""
        s.journal(quoi, **d)
        f = s.c.get("accords_partages")
        if f and (quoi == "accord" or quoi == "demande" and d.get("sorte") == "poser"):
            try:
                plein = os.path.exists(f) and os.path.getsize(f) > 300_000
                with open(os.open(f, os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if plein else os.O_APPEND), 0o640), "w", encoding="utf-8") as x:
                    x.write(json.dumps({"quoi": quoi, **{k: d[k] for k in ("n", "sorte", "vise", "jokers") if k in d}}, ensure_ascii=False) + "\n")
            except OSError as e:
                log.error("accords partagés : %s", type(e).__name__)

    # Notification : Pushover, sans passer par HA ni Gmail
    def prevenir(s, titre, message, demande=None, urgence=False, tag=None, haut=False):
        s.tacher(s._pousser(titre, message, demande, urgence, tag, haut=haut))

    def tacher(s, co):
        t = asyncio.create_task(co)
        s.taches.add(t)
        t.add_done_callback(s.taches.discard)

    async def _pousser(s, titre, message, demande, urgence, tag=None, redite=False, haut=False):
        p = s.c["pushover"]
        doux = urgence == "doux"  # une bonne nouvelle : elle s'affiche, elle ne sonne pas, et l'iPhone ne la marque pas « urgent »
        urgence = bool(urgence) and not doux
        d = {"token": p["application"], "user": p["utilisateur"], "title": titre[:250], "message": message if len(message) < 1000 else message[:950] + "\n… suite dans le détail", "priority": 2 if urgence else -1 if doux else 1 if demande or haut else 0}
        if urgence:
            d |= {"retry": 60, "expire": 1800} | ({"tags": tag} if tag else {})
            if not demande and not s.g.coupe:  # un seul lien par message chez Pushover
                d |= {"url": s.lien_couper(), "url_title": "Tout couper"}
        if demande:
            d |= {"url": f"{s.c['maison']['adresse']}/d/{demande['n']}?k={demande['page']}", "url_title": "Voir le détail", "ttl": 600}
        for essai in range(3):
            try:
                r = await s.dehors.post(p.get("adresse", "https://api.pushover.net/1/messages.json"), data=d)
                if r.status_code == 200:
                    return True
                log.error("Pushover répond %s", r.status_code)
                if r.status_code < 500:
                    break
            except httpx.HTTPError as e:
                log.error("Pushover injoignable : %s", type(e).__name__)
            await asyncio.sleep(2 * (essai + 1))
        if not redite:
            s.journal("notification_ratee", titre=titre)
            if urgence:  # une coupure d'Internet ne doit pas avaler une alerte : redite chaque minute, pendant un jour
                s.a_redire = [*s.a_redire, (time.time(), titre, message, tag)][-20:]
        return False

    async def redire(s):
        s.a_redire = [x for x in s.a_redire if time.time() - x[0] < JOUR]
        while s.a_redire:
            le, titre, message, tag = s.a_redire[0]
            if not await s._pousser(titre, f"{time.strftime('%H:%M', time.localtime(le))} · {message}", None, True, tag, True):
                return
            s.a_redire.pop(0)

    async def taire(s, tag):
        """Une alerte urgente sonne chaque minute jusqu'à un « vu ». Répondue au badge, elle se tait toute seule."""
        s.a_redire = [x for x in s.a_redire if x[3] != tag]
        p = s.c["pushover"]
        base = p.get("adresse", "https://api.pushover.net/1/messages.json").rsplit("/", 1)[0]
        try:
            await s.dehors.post(f"{base}/receipts/cancel_by_tag/{tag}.json", data={"token": p["application"]})
        except httpx.HTTPError:
            pass

    # Tout couper, tout rouvrir
    def lien_couper(s):
        """Une adresse à usage unique, bonne un jour, qui ne sait que couper. Par la liaison publique si elle existe, sinon à la maison seulement."""
        k, t = secrets.token_urlsafe(32), time.time()
        l = {**{h: f for h, f in s.m["liens"].items() if f > t}, sha(k): t + JOUR}
        s.m.garder(liens=dict(list(l.items())[-LIENS_MAX:]))
        return f"{s.c.get('dehors') or s.c['maison']['adresse']}/c/{k}"

    def partager_lien(s):
        """Le veilleur et les leurres préviennent eux-mêmes : ils mettent ce lien dans leurs alertes. Ils ne peuvent rien lire d'autre ici."""
        if f := s.c.get("lien_partage"):
            try:
                maison.ecrire(f, {"url": s.lien_couper(), "fin": time.time() + JOUR})
            except OSError as e:
                log.error("lien partagé : %s", type(e).__name__)
        s.lien_le = time.time()

    async def couper(s, par):
        """Claude d'abord, tout de suite et quoi qu'il arrive ; le reste est demandé au bloqueur, et redemandé tant que ce n'est pas fait."""
        if s.g.coupe:
            return False
        s.g.couper()
        s.m.garder(coupe={"le": time.time(), "par": par, "dit": False}, rouvrir=False, servis=list(s.m["liens"]), liens={})
        s.journal("coupe", par=par)
        s.prevenir("SkyShield · tout est coupé", f"Depuis {par}. Claude n'a plus accès" + (", et je ferme l'accès de l'extérieur et SkyOS. La maison continue." if s.bloqueur else ". Le reste, non : sans le bloqueur, l'accès de l'extérieur et SkyOS restent ouverts.") + " Pour rouvrir : ton badge, à la maison.", haut=True)
        await s.demander_coupe("couper")
        return True

    async def rouvrir(s):
        s.g.coupe = False
        s.m.garder(coupe=None, rouvrir=s.bloqueur is not None)
        s.journal("rouvert")
        s.partager_lien()
        return await s.demander_coupe("rouvrir")

    async def demander_coupe(s, verbe):
        if not s.bloqueur:
            return False
        try:
            r = await s.battre(verbe)
            if verbe == "rouvrir" and r["ok"]:
                s.m.garder(rouvrir=False)
            return r["ok"]
        except (httpx.HTTPError, ConnectionError, PermissionError, ValueError, KeyError):
            return False

    async def accorder_coupe(s):
        """Le Pi 4 et Home Assistant doivent dire la même chose. Dans le doute, coupé."""
        j = s.guet.dernier if s.guet and s.guet.frais() else None
        c = s.m["coupe"]
        if j is not None and "coupe" in j:
            if c and not j["coupe"]:
                await s.demander_coupe("couper")
            elif j["coupe"] and not c:
                if s.m["rouvrir"]:
                    await s.demander_coupe("rouvrir")
                else:  # le Pi 4 a perdu la mémoire : la maison, elle, sait qu'elle est coupée
                    s.g.couper()
                    s.m.garder(coupe={"le": j["coupe"]["le"], "par": "Home Assistant", "dit": False})
            elif not j["coupe"] and s.m["rouvrir"]:
                s.m.garder(rouvrir=False)
        if c and not c["dit"] and time.time() - c["le"] > s.c.get("patience", 150):
            rates = [f"{n} : {t.replace(', je réessaie', '')}" for n, t, e in s.bilan_coupe() if e == "ko"]
            if rates:
                c["dit"] = True
                s.m.garder(coupe=c)
                s.prevenir("SkyShield · pas tout coupé", "Claude n'a plus accès, mais je n'arrive pas au reste. " + " ; ".join(rates) + ". Je réessaie. Dans le doute, débranche la box.", urgence=True)

    def bilan_coupe(s):
        """(nom, où ça en est, ok|ko|…) : ce qui est vraiment fait, jamais ce qui est seulement demandé."""
        j = s.guet.dernier if s.guet and s.guet.frais() else None
        e = (j or {}).get("coupe") or {}
        sans = "il me faut le bloqueur pour le couper" if not s.guet else "la maison ne répond pas, je réessaie" if not j else "je coupe…"
        dit = lambda x, fait, absent: (fait, "ok") if x == "fait" else (absent, "ok") if x == "absent" else ("je n'y arrive pas, je réessaie", "ko") if x == "echec" else (sans, "ko" if sans != "je coupe…" else "")
        return [("Claude", "plus aucun accès", "ok"), ("Depuis dehors", *dit(e.get("dehors"), "plus personne n'entre, toi compris", "il n'y avait pas d'accès")), ("SkyOS", *dit(e.get("skyos"), "en pause", "pas trouvé dans la maison"))]

    # Vers ha-mcp
    async def monter(s, methode, params, i=1):
        r = await s.haut.post(s.c["ha_mcp"], json={"jsonrpc": "2.0", "id": i, "method": methode, "params": params}, headers={"Accept": "application/json, text/event-stream"})
        t = r.text
        if "event-stream" in r.headers.get("content-type", ""):
            t = [l[5:] for l in t.splitlines() if l.startswith("data:")][-1]
        return json.loads(t)

    async def outils(s):
        j = await s.monter("tools/list", {})
        s.lecture_seule = s.g.sures = {t["name"] for t in j["result"]["tools"] if (t.get("annotations") or {}).get("readOnlyHint") is True}
        s.connait = {k: {t["name"] for t in j["result"]["tools"] if k in t["inputSchema"].get("properties", {})} for k in ("config_hash", "BestPracticeKey")}
        j["result"]["tools"] = OUTILS + [t for t in j["result"]["tools"] if not t["name"].startswith("skyshield_")]
        return j["result"]

    async def agir(s, outil, args, permises):
        if "_save_result_to_file" in args:
            args = {k: v for k, v in args.items() if k != "_save_result_to_file"}
        j = await s.monter("tools/call", {"name": outil, "arguments": args})
        if "error" in j:
            return texte(f"Erreur de ha-mcp : {j['error'].get('message')}", True)
        r = j["result"]
        return masquer(r, permises)

    async def outil(s, nom, args):
        if nom.startswith("skyshield_"):
            return await s.le_mien(nom, args)
        if s.lecture_seule is None and not s.g.coupe:
            await s.outils()
        sens, suite = s.g.appel(nom, args)
        if sens == "retenu":
            return texte(suite)
        return await s.agir(nom, args, suite)

    async def le_mien(s, nom, a):
        g = s.g
        if nom == "skyshield_demander":
            gestes, lectures = a.get("gestes") or [], a.get("lectures") or []
            if not (isinstance(gestes, list) and isinstance(lectures, list) and all(isinstance(x, dict) and isinstance(x.get("outil"), str) and isinstance(x.get("arguments"), dict) for x in gestes) and set(map(str, lectures)) <= set(FAMILLES)):
                return texte("Liste mal formée.", True)
            if any(x["outil"].startswith("skyshield_") for x in gestes):
                return texte("Un geste de SkyShield ne se demande pas.", True)
            if gestes and lectures:
                return texte("Deux demandes à part : les gestes d'un côté, les lectures sensibles de l'autre.", True)
            d, non = g.demander("poser", [(x["outil"], x["arguments"]) for x in gestes], titre=a.get("titre", "")) if gestes else g.demander("lire", familles=lectures, titre=a.get("titre", "")) if lectures else g.demander("ouvrir")
            return texte(non or g.consigne(d) + "\n\nCe que Kevin lit :\n" + d["texte"])
        if nom == "skyshield_etat":
            g.attendues()
            if a.get("numero") is None:
                return texte("Accès ouvert." if g.ouvert() else "Tout est coupé par Kevin." if g.coupe else "Accès fermé.")
            d = g.dem.get(a["numero"])
            return texte(f"N° {d['n']} : {d['etat']}, {len(d['reste'])} geste(s) à poser." if d else "Numéro inconnu.")
        if nom == "skyshield_poser":
            async with s.pose:
                return await s.poser(a)
        return texte("Outil inconnu.", True)

    async def poser(s, a):
        g, d = s.g, s.g.dem.get(a.get("numero"))
        if not d or d["etat"] != "accordee" or g.t() > d["fin"] or not g.ouvert():
            return texte("Rien d'accordé sous ce numéro (pas encore badgé, trop tard, déjà posé ou fermé).", True)
        if a.get("etape") is not None and a["etape"] - 1 not in d["reste"]:
            return texte("Cette étape est déjà posée ou n'existe pas.", True)
        if a.get("config_hash") is not None and a.get("etape") is None:
            return texte("config_hash demande aussi l'étape.", True)
        if s.lecture_seule is None:
            await s.outils()
        bilan, casse = [], False
        for i in [a["etape"] - 1] if a.get("etape") is not None else list(d["reste"]):
            if not g.ouvert() or g.t() > d["fin"] or i not in d["reste"]:
                casse = True
                bilan.append(f"{i + 1}. Pas posé : accès refermé ou temps écoulé.")
                break
            outil, args = d["etapes"][i]
            args = {**args, **{k: str(a[k]) for k in ("config_hash", "BestPracticeKey") if a.get(k) is not None and outil in s.connait[k]}}
            g.prendre(d, i)  # pris avant d'agir : un geste ne part jamais deux fois
            try:
                r = await s.agir(outil, args, g.permises())
            except (httpx.HTTPError, ValueError, IndexError) as e:
                r = texte(f"ha-mcp n'a pas répondu ({type(e).__name__}) : vérifie l'état réel avant de redemander.", True)
            t = "\n".join(x.get("text", "") for x in r.get("content", []))
            casse = bool(r.get("isError")) or '"success": false' in t[:400] or '"success":false' in t[:400]
            s.journal("resultat", n=d["n"], etape=i + 1, bon=not casse)
            if casse and "n'a pas répondu" not in t[:60]:
                g.rendre(d, i)  # ha-mcp a dit non : le même geste peut être reposé. Sans réponse : jamais, il est peut-être parti.
            bilan.append(f"{i + 1}. {outil} : {'ÉCHEC' if casse else 'fait'}\n{t[:200_000 if a.get('etape') is not None else 6000]}")  # une étape seule : la réponse entière (une facture, par exemple)
            if casse:
                break
        reste = [x + 1 for x in d["reste"]]
        if casse:
            bilan.append("Arrêté au premier échec." + (f" Pas posés : {reste}." if reste else ""))
        return texte("\n\n".join(bilan), casse)

    # Porte de Claude
    async def claude(s, q):
        if s.origines:
            ip = q.headers.get(s.c["claude"].get("entete_ip", "x-forwarded-for"), "")
            try:
                if not any(ipaddress.ip_address(ip) in r for r in s.origines):
                    raise ValueError
            except ValueError:
                s.journal("origine_refusee", ip=ip[:60])
                return Response(status_code=404)
        if int(q.headers.get("content-length") or 0) > TAILLE_MAX:
            return Response(status_code=413)
        corps = b""
        async for m in q.stream():
            corps += m
            if len(corps) > TAILLE_MAX:
                return Response(status_code=413)
        rep = lambda i, **k: JSONResponse({"jsonrpc": "2.0", "id": i, **k})
        try:
            j = json.loads(corps)
            assert isinstance(j, dict) and isinstance(j.get("method"), str) and isinstance(j.get("params", {}), dict)
        except (ValueError, AssertionError, RecursionError):
            return JSONResponse({"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Demande illisible"}}, 400)
        m, p, i = j["method"], j.get("params", {}), j.get("id")
        if i is None:
            return Response(status_code=202)  # notifications : rien à transmettre
        try:
            if m == "tools/call":
                nom, args = p.get("name"), p.get("arguments") or {}
                if not isinstance(nom, str) or not isinstance(args, dict):
                    return rep(i, error={"code": -32602, "message": "Appel mal formé"})
                return rep(i, result=await s.outil(nom, args))
            if m == "tools/list":
                return rep(i, result=await s.outils() if not s.g.coupe else {"tools": OUTILS})
            if s.g.coupe and m not in ("initialize", "ping"):  # coupé veut dire coupé : ha-mcp n'entend plus rien de lui
                return rep(i, error={"code": -32603, "message": "Kevin a tout coupé. Seul son badge rouvre."})
            if m not in LIBRE_RPC:
                return rep(i, error={"code": -32601, "message": "Method not found"})
            if m == "resources/read" and not str(p.get("uri", "")).startswith("skill://"):
                return rep(i, error={"code": -32602, "message": "Retenu par SkyShield"})
            h = await s.monter(m, p)
            if m == "initialize" and "result" in h:
                h["result"]["instructions"] = MODE + (h["result"].get("instructions") or "")
            return rep(i, **{k: h[k] for k in ("result", "error") if k in h})
        except (httpx.HTTPError, ValueError, IndexError, KeyError) as e:
            log.error("ha-mcp : %s", type(e).__name__)
            return rep(i, error={"code": -32603, "message": "ha-mcp ne répond pas"})

    async def couper_dehors(s, q):
        """Le lien d'une alerte urgente, ouvert de n'importe où. L'ouvrir ne coupe rien ; le bouton, si. Il ne sait faire que ça, une fois."""
        h = sha(q.path_params["k"])
        if s.m["liens"].get(h, 0) <= time.time():
            if q.method == "GET" and s.g.coupe and h in s.m["servis"]:  # le même lien rouvert : où en est-on ?
                return HTMLResponse(pages.coupure(s.bilan_coupe(), True), headers={"Content-Security-Policy": pages.SANS_JS, **FERMEE})
            return Response(status_code=404)
        if q.method == "GET":
            return HTMLResponse(pages.coupure(), headers={"Content-Security-Policy": pages.SANS_JS, **FERMEE})
        await s.couper("le lien d'une alerte")
        for _ in range(s.c.get("attente_coupe", 16)):  # dire ce qui est vraiment fait, pas ce qui est demandé
            if all(e for _, _, e in s.bilan_coupe()):
                break
            await asyncio.sleep(.5)
            await s.demander_coupe("battement")
        return HTMLResponse(pages.coupure(s.bilan_coupe()), headers={"Content-Security-Policy": pages.SANS_JS, **FERMEE})

    # Porte de Kevin
    def chez_nous(s, q):
        return q.headers.get("host", "") in s.c["maison"]["noms"]

    async def entendu(s, q):
        """Celui qui parle est-il l'appareil de Kevin ? Alors il est là, sans attendre le prochain tour de garde."""
        if s.presence and q.client:
            await asyncio.to_thread(s.presence.entendu, q.client.host)
            if s.presence.vu is not None and s.presence.t() - s.presence.vu < 5:
                s.g.presence(True)

    async def badge(s, q):
        """Ce que le raccourci montre après le badge : un choix par ligne."""
        if not s.chez_nous(q):
            return Response(status_code=404)
        choix, ici = {}, q.client.host if q.client else ""
        if s.g.coupe:
            choix["🔓 Tout rouvrir"] = {"verbe": "rouvrir", "n": 0, "defi": s.g.proposer("rouvrir"), "texte": "L'extérieur et SkyOS reviennent. Claude, lui, reste dehors."}
        for x in s.guet.en_attente() if s.guet else ():  # quelqu'un attend devant son écran : d'abord lui
            qui = f"{x['compte']}, {propre(x['quoi'], 40)}"
            ou = "ici" if x["ip"] == ici else s.guet.ou(x)
            nom = "un compte" if x["compte"].lower() in ("claude", "") else x["compte"]  # « Claude n° 3 » veut dire une demande de Claude, rien d'autre
            for verbe, mot in (("entrer", "🟢 Accepter " if ou in ("ici", "maison", "box") else "⚠️ Accepter "), ("chasser", "🔴 Refuser ")):
                choix[titre_court(mot, nom, f" n° {x['n']}")] = {"verbe": verbe, "n": x["n"], "defi": s.g.proposer(verbe, x["n"], x["id"]), "texte": s.guet.phrase(x, True)[1], "qui": qui, "ou": ou}
        for d in s.g.attendues():
            choix[f"🟢 Accepter Claude n° {d['n']}"] = {"verbe": "accord", "n": d["n"], "defi": d["defi"], "texte": d["texte"]}
            choix[f"🔴 Refuser Claude n° {d['n']}"] = {"verbe": "refus", "n": d["n"], "defi": d["defi"], "texte": ""}
        vei = await s.veilleur_dit()
        for x in vei:
            if x["verbe"] in ("moi", "laisser"):  # une question du veilleur : module changé sans annonce
                choix[titre_court("🟢 C'est moi : " if x["verbe"] == "moi" else "🔴 Pas moi : ", x["nom"])] = {"verbe": "v_" + x["verbe"], "n": 0, "defi": s.g.proposer("v_" + x["verbe"], 0, x["n"]), "texte": x["texte"]}
        if s.ecran_voulu > time.monotonic():  # Chrome a oublié l'iPhone et vient de demander l'écran : sinon Kevin a déjà son bouton
            choix["📱 Ouvrir l'écran"] = {"verbe": "ecran", "n": 0, "defi": s.g.proposer("ecran"), "texte": ""}
        if not s.g.coupe:
            verbe, t = ("fermer", "🔒 Fermer l'accès") if s.g.ouvert() else ("ouvrir", "🔓 Ouvrir l'accès")
            choix[t] = {"verbe": verbe, "n": 0, "defi": s.g.defi_ouvrir(), "texte": ""}
        for x in vei:
            if x["verbe"] in ("annonce", "fini"):
                choix["🔧 Modifier la maison" if x["verbe"] == "annonce" else "🔧 Modif terminée"] = {"verbe": "v_" + x["verbe"], "n": 0, "defi": s.g.proposer("v_" + x["verbe"]), "texte": ""}
        if s.guet and s.guet.frais():
            verbe, t = ("comptes_fini", "👤 Comptes : terminé") if s.guet.e["annonce"] > time.time() else ("comptes", "👤 Changer un compte")
            choix[t] = {"verbe": verbe, "n": 0, "defi": s.g.proposer(verbe), "texte": ""}
        choix["📄 Feuille de secours"] = {"verbe": "feuille", "n": 0, "defi": s.g.defi_ouvrir(), "texte": ""}
        if not s.g.coupe:
            choix["⛔ Tout couper"] = {"verbe": "couper", "n": 0, "defi": s.g.proposer("couper"), "texte": ""}
        # « menu » : ce que l'iPhone montre. Une liste garde l'ordre et n'affiche que les titres ; l'ancienne façon (un dictionnaire, avec son
        # numéro technique gris) ne sert que si l'iPhone perd les signes cachés. Le raccourci est le même dans les deux cas.
        menu = {k: f"{x['verbe']}:{x['n']}:{x['defi']}" for k, x in choix.items()} if s.m["menu"] == "numeros" else None
        return JSONResponse({"ouvert": s.g.ouvert(), "menu": menu if menu is not None else [s.g.offrir(k, x["verbe"], x["n"], x["defi"]) for k, x in choix.items()], "choix": choix})

    async def reponse(s, q):
        if not s.chez_nous(q) or int(q.headers.get("content-length") or 0) > 4000:
            return Response(status_code=404)
        await s.entendu(q)
        plus = {}
        try:
            j = json.loads((await q.body())[:4000])
            if "choix" in j:  # le raccourci renvoie la ligne du menu telle quelle ; la preuve porte dessus, comme avant
                l = str(j["choix"])
                if re.fullmatch(r"\s*[a-z_]+:-?\w+:\w+\s*", l):  # l'ancienne façon
                    j["verbe"], j["n"], j["defi"] = l.strip().split(":")
                    j["appareil"] = "iphone"
                else:
                    r = s.g.choisi(l, j["preuve"])
                    if r == "nu":
                        s.m.garder(menu="numeros")
                        s.journal("menu_ancien")
                        return JSONResponse({"ok": False, "texte": "Ton iPhone a perdu un repère caché. J'ai remis l'ancien menu, rien n'a été fait : rebadge."}, 403)
                    if not isinstance(r, tuple):
                        return JSONResponse({"ok": False, "texte": "Trop tard, recommence." if r == "vieux" else "Refusé."}, 403)
                    (j["verbe"], j["n"], j["defi"]), j["appareil"] = r, "iphone"
                    j["preuve"] = s.g.preuve("iphone", *r)
            if str(j["verbe"]) in MAISON_OUVRE | MAISON_FERME:
                ok, t = s.g.repondre_maison(j["appareil"], j["verbe"], j["n"], j["defi"], j["preuve"])
                if ok:
                    ok, t, plus = await s.agir_maison(j["verbe"], int(j["n"]), t)
                return JSONResponse({"ok": ok, "texte": t, **plus}, 200 if ok else 403)
            ok, t = s.g.repondre(j["appareil"], j["verbe"], j["n"], j["defi"], j["preuve"])
            if ok and j["verbe"] == "feuille":
                k = secrets.token_urlsafe(24)
                s.imprimer = {k: time.monotonic() + 300}
                plus = {"url": f"{s.c['maison']['adresse']}/feuille?k={k}"}
        except (ValueError, KeyError, TypeError):
            ok, t = False, "Demande illisible."
        return JSONResponse({"ok": ok, "texte": t, **plus}, 200 if ok else 403)

    async def agir_maison(s, verbe, n, cible, ou="badge"):
        """Le badge est bon. Pour la maison, c'est le bloqueur qui exécute, et sa propre réponse est celle que Kevin lit."""
        if verbe == "couper":
            await s.couper("ton badge")
            return True, "Tout est coupé pour Claude. " + ("Je ferme l'extérieur et SkyOS." if s.bloqueur else "Sans le bloqueur, l'extérieur et SkyOS restent ouverts."), {}
        if verbe == "rouvrir":
            fait = await s.rouvrir()
            return True, "Tout est rouvert. Claude, lui, reste dehors." if fait or not s.bloqueur else "Noté, je rouvre dès que Home Assistant répond. Claude, lui, reste dehors.", {}
        if verbe == "v_annonce":
            k = secrets.token_urlsafe(24)
            s.annonces = {k: time.monotonic() + 300}
            return True, "Dis-moi ce que tu vas changer.", {"url": f"{s.c['maison']['adresse']}/annonce?k={k}"}
        if verbe.startswith("v_"):
            return *await s.veilleur_repond(verbe[2:], cible or ""), {}
        if verbe == "ecran":
            s.ecran_voulu = 0.0
            k = secrets.token_urlsafe(24)
            s.entrees = {k: time.monotonic() + 120}
            u = f"{s.c['maison']['adresse']}/ecran/entrer?k={k}"
            return True, "L'écran s'ouvre.", {"url": u.replace("http://", "googlechrome://", 1) if s.c.get("navigateur") == "chrome" else u}
        if not s.guet:
            return False, "Le bloqueur de Home Assistant n'est pas posé.", {}
        try:
            r = await s.battre({"entrer": "accord", "chasser": "refus", "comptes": "comptes", "comptes_fini": "fini"}[verbe], **({"id": cible} if cible else {}))
        except (httpx.HTTPError, ConnectionError, PermissionError, ValueError, KeyError):
            return False, "Home Assistant ne répond pas. Rien n'a changé, " + ("rebadge dans une minute." if ou == "badge" else "recommence dans une minute."), {}
        s.journal("badge_maison", verbe=verbe, n=n, ok=r["ok"])
        if r["ok"]:
            s.guet.e["alertes"], s.guet.e["pluie"] = [], 0  # Kevin a répondu : le compteur des alertes repart
        if r["ok"] and cible:
            s.tacher(s.taire(f"n{n}"))
        return r["ok"], r["dit"] + (" Si ce n'était ni toi ni un proche, change ce mot de passe." if verbe == "chasser" and r["ok"] else ""), {}

    async def detail(s, q):
        d = s.g.dem.get(q.path_params["n"])
        if not s.chez_nous(q) or not d or not hashlib.sha256(q.query_params.get("k", "").encode()).digest() == hashlib.sha256(d["page"].encode()).digest():
            return Response(status_code=404)
        e = html.escape
        brut = "".join(f"<h2>{k}. {e(o)}</h2><pre>{e(json.dumps(a, ensure_ascii=False, indent=2))}</pre>" for k, (o, a) in enumerate(d["etapes"], 1))
        dit = f"<p class=c>Claude écrit : « {e(d['titre'])} »</p>" if d["titre"] else ""
        return HTMLResponse(f"""<!DOCTYPE html><html lang=fr><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>SkyShield n° {d['n']}</title>
<style>:root{{color-scheme:light dark}}body{{font:17px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:720px;padding:20px 16px 40px}}h1{{font-size:28px;margin:0}}h2{{font-size:17px;margin:26px 0 6px}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:14px}}.t{{white-space:pre-wrap;font-weight:600}}.c{{opacity:.7}}</style>
<h1>Demande n° {d['n']}</h1><p>{e(d['etat'].replace('attend', 'attend ta réponse').replace('accordee', 'accordée').replace('refusee', 'refusée').replace('expiree', 'expirée').replace('fermee', 'fermée'))}</p><p class=t>{e(d['texte'])}</p>{dit}{brut}""",
            headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", **FERMEE})

    # La feuille de secours
    async def feuille(s, q):
        """La page à imprimer. S'ouvre une seule fois ; c'est là que l'ancienne feuille cesse de valoir."""
        if not s.chez_nous(q) or s.imprimer.pop(q.query_params.get("k", ""), 0) <= time.monotonic():
            return Response("Cette page ne s'ouvre qu'une fois. Badge et redemande une feuille.", 404, media_type="text/plain; charset=utf-8")
        secret = s.g.nouvelle_feuille()
        s.appareil.ecrire(feuille=s.g.feuille)
        return HTMLResponse(pages.feuille(s.c["maison"]["adresse"], secret, time.strftime("%d/%m/%Y")), headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'", **FERMEE})

    async def secours(s, q):
        if not s.chez_nous(q):
            return Response(status_code=404)
        if q.method == "GET":
            return HTMLResponse(pages.SECOURS, headers={"Content-Security-Policy": pages.CSP, **FERMEE})
        if int(q.headers.get("content-length") or 0) > 4000 or "application/json" not in q.headers.get("content-type", ""):
            return Response(status_code=404)
        ip = q.client.host if q.client else ""
        mac = await asyncio.to_thread(pres.mac_de, ip) if s.presence else ""
        if s.presence and not mac:
            return JSONResponse({"ok": False, "texte": "Je ne te vois pas sur le Wi-Fi de la maison."}, 403)
        if s.appareil.change():
            s.relire()
        try:
            j = json.loads((await q.body())[:4000])
            ok, t = s.g.adopter(j["defi"], j["preuve"])
        except (ValueError, KeyError, TypeError):
            ok, t = False, "Demande illisible."
        r = JSONResponse({"ok": ok, "texte": t}, 200 if ok else 403)
        if ok:
            s.appareil.ecrire(cle=s.g.appareils["iphone"], ip=ip, mac=mac, feuille=None, le=time.strftime("%Y-%m-%d %H:%M"))
            s.macs.clear()
            s.m.garder(ecrans={})  # les écrans ouverts par l'ancien appareil se ferment ; celui-ci reçoit le sien
            s.souvenir(r)
            if s.presence:
                s.presence.suivre(ip, mac)
                await s.entendu(q)
        return r

    async def secours_defi(s, q):
        return JSONResponse({"defi": s.g.defi_ouvrir()}) if s.chez_nous(q) else Response(status_code=404)

    # L'écran : il regarde, il ferme, il n'ouvre jamais
    def souvenir(s, r):
        """Ce que le navigateur de Kevin garde, illisible par la page. Sans chiffrement sur le Wi-Fi, il ne doit jamais suffire à ouvrir quoi que ce soit."""
        k, t = secrets.token_urlsafe(32), time.time()
        l = {**{h: f for h, f in s.m["ecrans"].items() if f > t}, sha(k): t + BISCUIT}
        s.m.garder(ecrans=dict(list(l.items())[-3:]))
        r.set_cookie("skyshield", k, max_age=BISCUIT, path="/ecran", httponly=True, samesite="strict")

    async def a_lui(s, q):
        """Le bon souvenir ET le bon appareil : recopié ailleurs, il ne vaut rien."""
        if not s.chez_nous(q) or s.m["ecrans"].get(sha(q.cookies.get("skyshield", "")), 0) <= time.time():
            return False
        if not s.presence:
            return True
        ip, t = q.client.host if q.client else "", time.monotonic()
        mac, fin = s.macs.get(ip, ("", 0))
        if fin <= t:
            for n in range(3):  # un trou de Wi-Fi d'une seconde ne ferme pas l'écran (02/01/2027, 8h23)
                mac = await asyncio.to_thread(pres.mac_de, ip)
                if mac or n == 2:
                    break
                await asyncio.sleep(0.4)
            s.macs = {**{i: x for i, x in s.macs.items() if x[1] > t}, ip: (mac, t + (s.c.get("revoir_mac", 60) if mac else 2))} if len(s.macs) < 100 else {}
        return bool(mac) and mac == s.presence.mac

    def pas_lui(s, q):
        if s.chez_nous(q):
            s.ecran_voulu = time.monotonic() + 600  # le menu du badge le propose pendant 10 min
        if s.chez_nous(q) and s.m["ecrans"].get(sha(q.cookies.get("skyshield", "")), 0) > time.time():  # le bon souvenir, mais pas (encore) le bon appareil : souvent un trou de Wi-Fi
            return Response("Je ne reconnais pas encore ton iPhone sur le Wi-Fi. Je réessaie tout seul.\n\nSi ça dure : badge, puis choisis « Ouvrir l'écran ».", 404, {"Refresh": "3", "Cache-Control": "no-store"}, media_type="text/plain; charset=utf-8")
        return Response("Badge, puis choisis « Ouvrir l'écran ».", 404, media_type="text/plain; charset=utf-8")

    async def ecran_entrer(s, q):
        bon = s.chez_nous(q) and s.entrees.pop(q.query_params.get("k", ""), 0) > time.monotonic()
        if bon and s.presence:
            bon = await asyncio.to_thread(pres.mac_de, q.client.host if q.client else "") == s.presence.mac
        if not bon and not await s.a_lui(q):
            return s.pas_lui(q)
        r = RedirectResponse("/ecran", 303, headers=FERMEE)
        if bon:
            s.souvenir(r)
        return r

    async def ecran_page(s, q):
        if not await s.a_lui(q):
            return s.pas_lui(q)
        return HTMLResponse(ecran.PAGE, headers={"Content-Security-Policy": ecran.CSP, **FERMEE})

    async def ecran_police(s, q):
        n, d = q.path_params["nom"], s.c.get("polices")
        f = os.path.join(d, n + ".woff2") if d and n in ecran.POLICES else ""
        if not f or not os.path.exists(f) or not await s.a_lui(q):
            return Response(status_code=404)
        with open(f, "rb") as x:
            return Response(x.read(), media_type="font/woff2", headers={"Cache-Control": "private, max-age=2592000"})

    async def ecran_etat(s, q):
        return JSONResponse(ecran.vue(s), headers=FERMEE) if await s.a_lui(q) else Response(status_code=404)

    async def ecran_geste(s, q):
        """Seulement des gestes qui ferment. L'en-tête maison empêche un autre site d'appuyer à la place de Kevin."""
        if q.headers.get("x-skyshield") != "1" or int(q.headers.get("content-length") or 0) > 1000 or not await s.a_lui(q):
            return Response(status_code=404)
        try:
            j = json.loads((await q.body())[:1000])
            ok, t = await s.geste(str(j["geste"]), int(j.get("n") or 0))
        except (ValueError, KeyError, TypeError):
            ok, t = False, "Demande illisible."
        return JSONResponse({"ok": ok, "texte": t, "vue": ecran.vue(s)})

    async def geste(s, quoi, n):
        if quoi == "couper":
            return True, "Tout est coupé." if await s.couper("ton écran") else "C'était déjà coupé."
        if quoi == "fermer":
            s.g.fermer("Fermé depuis ton écran.", False)
            return True, "Accès refermé."
        if quoi == "refuser":
            d = next((d for d in s.g.attendues() if d["n"] == n), None)
            return (True, s.g._refuser(d)) if d else (False, "Cette demande n'attend plus.")
        if quoi == "chasser":
            x = next((x for x in s.guet.en_attente() if x["n"] == n), None) if s.guet else None
            return (await s.agir_maison("chasser", n, x["id"], "ecran"))[:2] if x else (False, "Cette connexion n'attend plus.")
        if quoi == "regle":
            s.m.garder(intrus=None, intrus_vu=time.time())
            return True, "Noté. S'il revient, je te préviens."
        if quoi == "pasmoi":
            return await s.laisser_coupe()
        return False, "Geste inconnu."

    async def laisser_coupe(s):
        """« Pas moi », depuis l'écran : pour tout ce qui a changé sans annonce."""
        l = await s.veilleur_dit(10)
        if l is None:
            return False, "Le veilleur ne répond pas, recommence dans une minute."
        r = [await s.veilleur_repond("laisser", x["n"]) for x in l if x["verbe"] == "laisser"]
        return r[-1] if r else (False, "Plus rien n'attend ta réponse.")

    # Le veilleur n'écoute que le Pi 4 lui-même : Kevin lui parle à travers le menu de SkyShield. La clé des deux est la leur, jamais celle de l'iPhone.
    async def veilleur_dit(s, delai=3):
        """Ses questions et ce qu'on peut lui dire. Une liste vide s'il n'est pas posé ; None s'il ne répond pas et qu'on a le temps d'attendre."""
        u = s.c.get("veilleur")
        try:
            return (await s.haut.get(u + "/badge", timeout=delai)).json()["choix"] if u else []
        except (httpx.HTTPError, ValueError, KeyError):
            return [] if delai < 5 else None

    async def veilleur_repond(s, verbe, n):
        k = s.g.appareils.get("veilleur")
        for x in await s.veilleur_dit() or ():
            if x["verbe"] == verbe and (verbe in ("annonce", "fini") or x["n"] == n):
                try:
                    r = (await s.haut.post(s.c["veilleur"] + "/reponse", json={"verbe": verbe, "n": n, "defi": x["defi"], "preuve": sha(f"{k}:{verbe}:{n}:{x['defi']}:{k}")}, timeout=60)).json()
                    return bool(r["ok"]), str(r["texte"])
                except (httpx.HTTPError, ValueError, KeyError):
                    break
        return False, "Le veilleur ne répond pas ou n'attend plus ça. Recommence dans une minute."

    async def annonce(s, q):
        """Après le badge : Kevin dit ce qu'il va changer. L'adresse ne sert qu'une fois, et seulement à son appareil."""
        k = q.query_params.get("k", "")
        if not s.chez_nous(q) or s.annonces.get(k, 0) <= time.monotonic() or s.presence and await asyncio.to_thread(pres.mac_de, q.client.host if q.client else "") != s.presence.mac:
            return Response("Cette page ne sert qu'une fois. Badge et recommence.", 404, media_type="text/plain; charset=utf-8")
        dit = ""
        if q.method == "POST":
            if int(q.headers.get("content-length") or 0) > 2000:
                return Response(status_code=413)
            sujet = propre((parse_qs((await q.body())[:2000].decode("utf-8", "replace")).get("sujet") or [""])[0], 120)
            if sujet:
                ok, dit = await s.veilleur_repond("annonce", sujet)
                if ok:
                    s.annonces.pop(k, None)
                return HTMLResponse(pages.annonce(k, dit, ok), headers={"Content-Security-Policy": pages.SANS_JS, **FERMEE})
            dit = "Il manque le sujet."
        return HTMLResponse(pages.annonce(k, dit), headers={"Content-Security-Policy": pages.SANS_JS, **FERMEE})

    async def veiller(s):
        while True:
            try:
                if s.appareil.change():
                    s.relire()
                if s.presence:
                    s.g.presence(await asyncio.to_thread(s.presence.regarder))
                s.g.attendues()
                ecran.guetter_intrus(s)
                if x := s.chaleur.voir(maison.thermometre(*s.thermo())):
                    s.journal("chaleur", texte=x[1])
                    s.prevenir(x[0], x[1], urgence=x[2], haut=True)
                if time.time() - s.lien_le > JOUR / 2:
                    s.partager_lien()
            except Exception:  # un doute sur la présence ferme
                log.exception("veille")
                s.g.presence(False)
            await asyncio.sleep(s.c.get("pas", 20))

    # Le bloqueur de Home Assistant
    async def battre(s, verbe="battement", **k):
        """Un seul à la fois : chaque réponse porte le défi de la question suivante."""
        if verbe == "battement" and time.monotonic() >= s.pi4_le and (d := maison.thermometre(*s.thermo())) is not None:
            k["pi4"], s.pi4_le = {"degres": d}, time.monotonic() + s.c.get("pas_thermo", 60)  # une fois par minute : Home Assistant en fait un capteur
        async with s.parle:
            j = await s.bloqueur.ordre(verbe, **k)
            s.guet.voir(j, s.g.chez)
            s.guet.e["depuis"], s.guet.e["reveil"] = s.bloqueur.depuis, s.bloqueur.reveil
        s.parler()
        return j

    def thermo(s):
        return (s.c["thermometre"],) if s.c.get("thermometre") else ()

    async def partager_appareils(s):
        """Les noms que Home Assistant donne aux appareils du réseau, pour que les leurres disent « Mi Box » et pas une adresse. Une fois par heure."""
        f = s.c.get("appareils_partages")
        if f and s.guet.frais() and time.monotonic() >= s.appareils_le:
            s.appareils_le = time.monotonic() + 3600
            if a := (await s.battre("appareils")).get("appareils"):
                maison.ecrire(f, {"le": time.time(), "appareils": a})

    def parler(s):
        for titre, t, urgent, tag in s.guet.sortir():
            s.prevenir(titre, t, urgence=urgent, tag=tag)
        garde = json.dumps(s.guet.e, sort_keys=True)
        # La carte SD n'est écrite que s'il y a du nouveau ; l'heure de fin d'une annonce bouge tout le temps, elle ne compte pas
        vu = json.dumps({**s.guet.e, "annonce": 0}, sort_keys=True)
        if vu != getattr(s, "garde", None):
            s.garde = vu
            maison.ecrire(s.etat_maison, json.loads(garde))

    async def guetter(s):
        b, prochaine_box, prochaine_redite, rates = s.c["bloqueur"], 0.0, 0.0, 0
        while True:
            try:
                if time.monotonic() >= prochaine_box:
                    vue = set(b["box"]) if "box" in b else await asyncio.to_thread(maison.box)
                    s.guet.box = vue or s.guet.box
                    prochaine_box = time.monotonic() + (600 if vue else 60)
                try:
                    await s.battre()
                except ConnectionRefusedError:
                    s.guet.absent("eteint")
                except PermissionError:
                    s.guet.absent("cle")
                except (httpx.HTTPError, ValueError, KeyError):
                    s.guet.absent("injoignable")
                s.parler()
                await s.accorder_coupe()
                await s.partager_appareils()
                if s.a_redire and time.monotonic() >= prochaine_redite:
                    prochaine_redite = time.monotonic() + b.get("redite", 60)
                    await s.redire()
                rates = 0
            except Exception:
                log.exception("guet")
                rates += 1
                if rates == 3:  # un défaut du programme ne doit pas rendre SkyShield muet sans que Kevin le sache
                    s.prevenir("SkyShield · je suis en panne", "Je n'arrive plus à suivre les connexions de Home Assistant. Le bloqueur, lui, retient toujours. Préviens Claude.", urgence=True)
            await asyncio.sleep(b.get("pas", 5))

    async def guichet(s, contexte):
        r = await s.battre("guichet", contexte=contexte)
        return r["dit"] if r["ok"] else None

    async def verifier(s):
        """Les verrous qui peuvent lâcher seuls : après chaque démarrage de Home Assistant, à l'arrivée d'un volet, et une fois par jour."""
        c = s.c["controle"]
        while True:
            await asyncio.sleep(c.get("pas", 10))
            try:
                j = s.guet.dernier if s.guet and s.guet.frais() else None
                if s.g.coupe or s.guet and j is None:
                    continue  # SkyOS à l'arrêt ou maison muette : un refus ne prouverait rien
                v = (j or {}).get("volets") or []
                if not s.verrous.a_faire((j or {}).get("reveil"), v):
                    continue
                res, aveugle = {"volets": await controle.volets(v)}, ""
                try:
                    res |= await controle.essayer(c["adresse"], c["jeton"], (j or {}).get("skyos"), s.guichet if s.bloqueur else None)
                except controle.Aveugle as e:
                    aveugle = str(e)
                except (OSError, TimeoutError, ValueError, KeyError, httpx.HTTPError, controle.websockets.WebSocketException) as e:
                    log.error("verrous : %s", type(e).__name__)
                    s.verrous.e["du"] = time.time() + 300
                    continue
                s.verrous.noter(res, aveugle)
                for titre, t, urgent in s.verrous.sortir():
                    s.prevenir(titre, t, urgence=urgent)
                s.m.garder(verrous=s.verrous.e)
            except Exception:
                log.exception("verrous")

    def apps(s):
        @asynccontextmanager
        async def vie(_):
            t = [asyncio.create_task(s.veiller())] + ([asyncio.create_task(s.guetter())] if s.guet else []) + ([asyncio.create_task(s.verifier())] if s.c.get("controle") else [])
            yield
            for x in t:
                x.cancel()
        lien = Route("/c/{k}", s.couper_dehors, methods=["GET", "POST"])
        return (Starlette(routes=[Route("/" + s.c["claude"]["chemin"], s.claude, methods=["POST"]), lien], lifespan=vie),
                Starlette(routes=[Route("/badge", s.badge), Route("/reponse", s.reponse, methods=["POST"]), Route("/d/{n:int}", s.detail), Route("/feuille", s.feuille), Route("/annonce", s.annonce, methods=["GET", "POST"]), lien,
                                  Route("/secours", s.secours, methods=["GET", "POST"]), Route("/secours/defi", s.secours_defi, methods=["POST"]),
                                  Route("/ecran", s.ecran_page), Route("/ecran/entrer", s.ecran_entrer), Route("/ecran/etat", s.ecran_etat), Route("/ecran/geste", s.ecran_geste, methods=["POST"]), Route("/ecran/p/{nom}", s.ecran_police)]))


def premiere_feuille(c):
    """Au clavier du Pi 4 : une feuille à l'écran, à scanner avec l'iPhone. Sert à l'installation, et si tout est perdu."""
    import segno
    secret = secrets.token_urlsafe(24)
    Appareil(c["appareil"]).ecrire(feuille=sha("feuille:" + secret))
    segno.make(f"{c['maison']['adresse']}/secours#{secret}", error="l", micro=False).terminal(compact=True)
    print("Scanne ce QR code avec l'iPhone, sur le Wi-Fi de la maison. Il ne sert qu'une fois.")


async def main(c):
    s = SkyShield(c)
    s.journal("demarre", version=VERSION)
    a, b = s.apps()
    commun = dict(access_log=False, server_header=False, log_level="warning")
    await asyncio.gather(*(uvicorn.Server(uvicorn.Config(x, host=h, port=p, **commun)).serve() for x, h, p in (
        (a, "127.0.0.1", c["claude"]["port"]), (b, c["maison"]["ecoute"], c["maison"]["port"]))))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    conf = tomllib.load(open(sys.argv[1], "rb"))
    premiere_feuille(conf) if sys.argv[2:] == ["feuille"] else asyncio.run(main(conf))
