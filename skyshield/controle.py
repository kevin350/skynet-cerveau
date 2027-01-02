"""Les verrous posés ailleurs tiennent-ils toujours ? On ne croit personne sur parole : un compte simple, « Contrôle », essaie vraiment
de lire ce qui est à Kevin, et doit être refusé. Les volets, eux, disent sans mot de passe s'ils en demandent un.

Rien de ce qui est essayé ici n'a d'effet si un verrou a lâché : une boîte mail qui n'existe pas, une action inconnue du guichet,
une lecture qu'on jette. Tout passe par la connexion permanente de Home Assistant : par les adresses simples, chaque refus compterait
comme un mot de passe faux, et Home Assistant finirait par bloquer le Pi 4.

Verrous : les règles et les alertes, sans réseau. essayer() et volets() : les vrais essais."""
import asyncio, json, re, time
import httpx, websockets

NOMS = {"mails": "Boîte mail", "donnees": "Données SkyOS", "skyos": "SkyOS", "volets": "Volets"}
LACHE = {"mails": "Un compte simple, comme celui de la télé, peut commander ta boîte mail", "donnees": "Un compte simple, comme celui de la télé, peut lire tes données SkyOS",
         "skyos": "SkyOS écoute un autre compte que le tien", "volets": "Un volet s'ouvre sans mot de passe"}
PRIVES = re.compile(r"(todo|sensor|calendar)\.skynet_")
TIENT, PARTI, FLOU = "tient", "lache", "inconnu"
APRES_REVEIL, CONFIRMER, CHAQUE = 120, 30, 86400


class Verrous:
    """Rend des alertes (titre, texte, urgent). Un verrou « lâché » est toujours revérifié avant d'être dit."""
    def __init__(s, etat=None, horloge=time.time, journal=lambda quoi, **k: None):
        s.t, s.journal = horloge, journal
        s.e = {"v": {}, "aveugle": "", "le": 0, "reveil": None, "volets": None, "du": 0, "revoir": 0, **(etat or {})}
        s.sortie = []

    def dire(s, titre, texte, urgent=False):
        s.sortie.append((titre, texte, urgent))

    def sortir(s):
        g, s.sortie = s.sortie, []
        return g

    def a_faire(s, reveil, volets):
        """Faut-il contrôler maintenant ? Après un redémarrage (donc une mise à jour), un volet ajouté ou remplacé, et une fois par jour."""
        e, t = s.e, s.t()
        if reveil != e["reveil"]:
            e["reveil"], e["du"] = reveil, t + APRES_REVEIL
        if volets != e["volets"]:
            e["volets"], e["du"] = volets, min(e["du"] or t + 5, t + 5)
        return bool(e["revoir"] and t >= e["revoir"] or e["du"] and t >= e["du"] or t - e["le"] >= CHAQUE)

    def noter(s, res, aveugle=""):
        """res : nom → (état, détail)."""
        e, t = s.e, s.t()
        e["le"], e["du"], e["revoir"] = t, 0, 0
        if aveugle != e["aveugle"]:
            e["aveugle"] = aveugle
            s.dire("SkyShield · verrous", f"Je ne peux plus contrôler tes verrous : {aveugle}." if aveugle else "Je contrôle de nouveau tes verrous.", False if aveugle else "doux")
        for nom, (etat, dit) in res.items():
            v = e["v"].setdefault(nom, {"etat": FLOU, "dit": "", "le": 0, "tenu": False, "mal": 0})
            v["dit"] = dit
            if etat == FLOU:
                if v["le"] and t - v["le"] > 2 * CHAQUE:
                    v["etat"] = FLOU  # trop vieux pour le croire encore
                continue
            if etat == PARTI:
                v["mal"] += 1
                if v["mal"] < 2:
                    e["revoir"] = t + CONFIRMER
                    continue
                if v["etat"] != PARTI:
                    s.journal("verrou", nom=nom, etat=PARTI, dit=dit, tenu=v["tenu"])
                    if v["tenu"]:
                        s.dire(f"SkyShield · verrou lâché : {NOMS[nom]}", f"{LACHE[nom]}{' : ' + dit if dit else ''}. Il tenait avant. Après une mise à jour ou un appareil remis à zéro, préviens Claude. Sinon, regarde de près.", True)
                    else:
                        s.dire("SkyShield · pas encore fermé", f"{LACHE[nom]}{' : ' + dit if dit else ''}. Ce verrou n'a jamais tenu depuis que je regarde : sans doute pas encore posé.")
            else:
                if v["etat"] == PARTI:
                    s.dire("SkyShield · verrous", f"{NOMS[nom]} : le verrou tient de nouveau." if v["tenu"] else f"{NOMS[nom]} : c'est fermé, et ça tient.", "doux")
                    s.journal("verrou", nom=nom, etat=TIENT, dit=dit)
                v["mal"], v["tenu"] = 0, True
            v["etat"], v["le"] = etat, t

    def laches(s):
        """Ceux qui tenaient et ne tiennent plus. Un verrou jamais posé n'a pas lâché : il est « pas encore fermé »."""
        return [n for n, v in s.e["v"].items() if v["etat"] == PARTI and v["tenu"]]

    def jamais(s):
        return [n for n, v in s.e["v"].items() if v["etat"] == PARTI and not v["tenu"]]


class Aveugle(Exception):
    """Le contrôle lui-même ne vaut plus rien : ne rien conclure."""


async def essayer(adresse, jeton, existe=None, guichet=None):
    """Les trois verrous de Home Assistant, avec la clé du compte simple. existe : ce que le bloqueur voit vraiment dans la maison ;
    un refus ne prouve rien si la chose n'est pas là. guichet(contexte) : demander au bloqueur ce que le guichet a répondu, car un
    script de Home Assistant qui refuse ne le dit pas à celui qui l'appelle."""
    ex = {"mails": True, "cerveau": True, "imap": True, "guichet": True, **(existe or {})}
    async with websockets.connect(adresse.replace("http", "ws", 1) + "/api/websocket", proxy=None, max_size=None, open_timeout=15) as w:
        n = 0

        async def dire(**m):
            nonlocal n
            n += 1
            await w.send(json.dumps({"id": n, **m}))
            while True:
                r = json.loads(await asyncio.wait_for(w.recv(), 20))
                if r.get("id") == n and r["type"] == "result":
                    return r

        await w.recv()
        await w.send(json.dumps({"type": "auth", "access_token": jeton}))
        if json.loads(await w.recv())["type"] != "auth_ok":
            raise Aveugle("le compte « Contrôle » n'est plus accepté par Home Assistant")
        if (await dire(type="auth/current_user"))["result"]["is_admin"]:
            raise Aveugle("le compte « Contrôle » est devenu administrateur, il ne prouve plus rien")
        code = lambda r: (r.get("error") or {}).get("code")
        mot = lambda r: str((r.get("error") or {}).get("message"))
        res = {}

        r = await dire(type="call_service", domain="imap", service="fetch", service_data={"entry": "skyshield-controle", "uid": "1"}, return_response=True)
        res["mails"] = (TIENT, "") if code(r) == "unauthorized" or mot(r).lower() == "unauthorized" else (FLOU, "boîte mail absente de Home Assistant") if not ex["imap"] or code(r) == "not_found" else (PARTI, "")

        fuites = []
        r = await dire(type="get_states")
        if any(PRIVES.match(x["entity_id"]) for x in r.get("result") or ()):
            fuites.append("les capteurs")
        r = await dire(type="todo/item/list", entity_id="todo.skynet_mails")
        if r["success"]:
            fuites.append("la liste des mails")
        r = await dire(type="render_template", template="{{ states('sensor.skynet_cerveau') }}", report_errors=True)
        if r["success"]:
            while True:
                x = json.loads(await asyncio.wait_for(w.recv(), 10))
                if x.get("id") == n and x["type"] == "event":
                    break
            if x["event"].get("result") not in (None, "", "unknown", "unavailable"):
                fuites.append("par un calcul")
        res["donnees"] = (PARTI, ", ".join(fuites)) if fuites else (TIENT, "") if ex["mails"] and ex["cerveau"] else (FLOU, "SkyOS absent de Home Assistant")

        r = await dire(type="call_service", domain="script", service="skynet_guichet", service_data={"action": "skyshield_controle"})
        if not ex["guichet"] or code(r) == "not_found":
            res["skyos"] = (FLOU, "guichet absent")
        else:
            t = mot(r) if not r["success"] else await guichet(r["result"]["context"]["id"]) if guichet else None
            res["skyos"] = (FLOU, "je n'ai pas vu sa réponse") if not t else (TIENT, "") if t.lower() == "unauthorized" or "pas le compte" in t else (PARTI, "")
        return res


async def volets(liste, http=None):
    """liste : [nom, adresse] donnés par Home Assistant, donc un volet neuf ou remplacé est vu tout seul."""
    if not liste:
        return FLOU, "aucun volet dans Home Assistant"
    async with http or httpx.AsyncClient(trust_env=False, timeout=5) as h:
        async def un(nom, hote):
            try:
                j = (await h.get(f"http://{hote}/shelly")).json()
                if not (j.get("auth_en") if "auth_en" in j else j.get("auth")):
                    return nom, PARTI
                return nom, TIENT if (await h.get(f"http://{hote}/rpc/Sys.GetStatus")).status_code in (401, 404) else PARTI
            except (httpx.HTTPError, ValueError, AttributeError):
                return nom, FLOU
        r = await asyncio.gather(*(un(n, a) for n, a in liste))
    ouverts, muets = [n for n, e in r if e == PARTI], [n for n, e in r if e == FLOU]
    if ouverts:
        return PARTI, ", ".join(ouverts)
    if len(muets) == len(r):
        return FLOU, "aucun volet ne répond"
    return TIENT, f"{len(r) - len(muets)} sur {len(r)}, {', '.join(muets)} ne répond pas" if muets else f"les {len(r)}"
