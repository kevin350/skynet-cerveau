"""Le veilleur : il surveille ce qui change dans la maison sans avoir été annoncé.

- toutes les 5 min et à chaque démarrage de Home Assistant : le code des modules ;
- la nuit : toute la maison, où il prévient sans rien couper.
Changé et annoncé (badge de Kevin, ou liste de Claude accordée par badge) = noté au carnet, jamais touché.
Changé sans annonce : en observation il le dit, et c'est Kevin qui tranche au badge (« C'est moi » ou « Pas moi ») ;
en mode « coupe », la dernière bonne version revient d'abord, et Home Assistant redémarre si le module tournait déjà.
Les comptes et la maison muette sont l'affaire de SkyShield et du bloqueur : ici, seulement au carnet. Une chose, une alerte.
Les règles sont ici sans réseau (tout se rejoue en essai) ; le réseau est dans la classe Service."""
import asyncio, hashlib, hmac, json, logging, os, re, secrets, sys, time, tomllib, unicodedata
import datetime as dt

VERSION = "0.2.0"
ANNONCE, ANNONCE_CLAUDE, QUESTION, MASSE, MASSE_NB = 1800, 1800, 180, 600, 5
JOUR, RETOUR, ATTENTE_OCCUPE, MUET, ESSAIS = 86400, 600, 3600, 900, 3
TOUT, LES_MODULES = {"tout"}, {"tout", "modules", "module", "misesajour", "miseajour", "maj"}


def plat(t):
    t = "".join(c for c in unicodedata.normalize("NFD", str(t).lower()) if unicodedata.category(c) != "Mn")
    return [m for m in re.split(r"[^a-z0-9]+", t) if m]


def jetons(t, longueur=12):
    """« update.tp_link_deco_update » contient « tplinkdeco » : on recolle les mots voisins."""
    m = plat(t)
    return {"".join(m[i:j]) for i in range(len(m)) for j in range(i + 1, min(len(m), i + longueur) + 1)}


def propre(x, n=60):
    s = " ".join("".join(c if unicodedata.category(c)[0] not in "CZ" else " " for c in str(x)).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def liste(xs, n=6):
    xs = list(xs)
    return ", ".join(xs[:n]) + (f" et {len(xs) - n} autres" if len(xs) > n else "")


class Veilleur:
    """Rend des gestes à faire ; ne fait rien lui-même. mode : « observe » (prévient) ou « coupe ».
    voisin : SkyShield et le bloqueur sont là et préviennent déjà pour les comptes et la maison muette."""
    def __init__(s, etat=None, horloge=time.time, journal=lambda *a, **k: None, mode="observe", voisin=False):
        s.t, s.journal, s.mode, s.voisin = horloge, journal, mode, voisin
        s.e = etat or {"ref": {}, "noms": {}, "comptes": None, "maison": None, "affaires": {}, "annonces": [], "vu_le": None,
                       "redemarrage": {"dernier": 0, "voulu": None, "parti": None}, "muet": {}}
        s.gestes = []

    # Sorties
    def dire(s, titre, texte, niveau=False):
        """niveau : True = urgent, « haut », False = normal, « doux » = sans sonner. En observation, rien ne sonne en boucle."""
        niveau = "haut" if niveau is True and s.mode != "coupe" else niveau
        s.journal("dit", titre=titre, texte=texte, niveau=niveau)
        s.gestes.append(("dire", titre, texte, niveau))

    def sortir(s):
        g, s.gestes = s.gestes, []
        return g

    def nom(s, m):
        n = s.e["noms"].get(m)
        return f"« {propre(n, 40)} » ({m})" if n and plat(n) != plat(m) else f"« {m} »"

    # Annonces
    def annoncer(s, par, sujet, duree=ANNONCE, vises=None, jokers=0):
        a = {"par": par, "sujet": propre(sujet, 300 if vises is None else 120), "vises": [str(x)[:120] for x in vises or []][:200], "du": s.t(), "au": s.t() + duree, "jokers": jokers, "servi": []}
        s.e["annonces"] = [x for x in s.e["annonces"] if x["au"] > s.t() - 2 * JOUR][-200:] + [a]
        s.journal("annonce", par=par, sujet=a["sujet"], vises=a["vises"], jokers=jokers, minutes=duree // 60)
        return a

    def finir(s):
        for a in s.e["annonces"]:
            if a["par"] == "Kevin":
                a["au"] = min(a["au"], s.t())

    def ouvertes(s, par=None):
        return [a for a in s.e["annonces"] if a["du"] <= s.t() <= a["au"] and par in (None, a["par"])]

    @staticmethod
    def vise(a, m, nom=""):
        """L'annonce nomme-t-elle cette chose ?"""
        cibles = {"".join(plat(m)), "".join(plat(nom or ""))} - {""}
        return any(cibles & jetons(t) for t in a["vises"] or [a["sujet"]])

    def en_gros(s, a, neuf):
        """« tout », « mises à jour », « modules robots » : les modules déjà là, jamais un inconnu ; et si un module est nommé, lui seul."""
        return a["par"] == "Kevin" and not neuf and bool(LES_MODULES & jetons(a["sujet"])) and not any(s.vise(a, x, s.e["noms"].get(x)) for x in s.e["ref"])

    def couverte(s, m, nom, neuf):
        for a in s.ouvertes():
            if s.vise(a, m, nom) or s.en_gros(a, neuf):
                return a
        for a in s.ouvertes():
            if a["jokers"] > 0:  # Claude a eu l'accord pour un module désigné par un numéro : un seul, et c'est dit
                a["jokers"] -= 1
                s.dire("SkyShield · veilleur", f"Module changé pendant une pose accordée à Claude : {s.nom(m)}. Si ce n'est pas celui que tu attendais, regarde de près.")
                return a
        return None

    # Le code des modules
    def modules(s, photo, demarre=None, heure=None):
        """demarre et heure : à l'horloge du Pi 5, pour ne pas dépendre de l'accord des deux horloges."""
        e, t = s.e, s.t()
        heure = t if heure is None else heure
        neuve = {m: x["e"] for m, x in photo.items()}
        e["noms"].update({m: x["nom"] for m, x in photo.items() if x.get("nom")})
        if e["vu_le"] is None:
            e["ref"], e["vu_le"] = neuve, heure
            s.journal("reference", modules=neuve)
            for m, h in neuve.items():
                s.gestes.append(("accepter", m, h))
            s.dire("SkyShield · veilleur", f"Première photo prise : {len(neuve)} modules. À partir de maintenant, tout changement non annoncé se verra.")
            return
        changes = [m for m in sorted(set(e["ref"]) | set(neuve)) if e["ref"].get(m) != neuve.get(m)]
        for m in [m for m, a in e["affaires"].items() if a["etat"] in ("signale", "question") and m not in changes]:
            del e["affaires"][m]  # revenu tout seul à la version connue
            s.journal("revenu", module=m)
        nouveaux = []
        for m in changes:
            avant, la = e["ref"].get(m), neuve.get(m)
            a = e["affaires"].get(m)
            if a and a["etat"] in ("signale", "question") and a["vue"] == la and not s.ouvertes():
                continue
            if ann := s.couverte(m, e["noms"].get(m), avant is None):
                s.accepter(m, la, ann["par"], ann["sujet"])
                ann["servi"].append(m)
                continue
            if a and a["etat"] in ("signale", "question") and a["vue"] == la:
                continue
            # Tournait-il déjà ? Oui si HA a démarré depuis la dernière photo sans ce changement. Un module neuf peut démarrer sans redémarrage.
            tourne = la is not None and (avant is None or demarre is None or demarre >= e["vu_le"])
            nouveaux.append((m, {"vue": la, "avant": avant, "tourne": tourne or bool(a and a.get("tourne")), "du": heure, "essais": 0}))
        s.juger(nouveaux)
        for m, a in e["affaires"].items():
            if a["etat"] in ("signale", "question") and demarre is not None and demarre >= a["du"]:
                a["tourne"] = True  # HA a redémarré pendant qu'on attendait
            if a["etat"] == "question" and t >= a["lim"]:
                s.bloquer(m, a)
        e["vu_le"] = heure

    def juger(s, nouveaux):
        if not nouveaux:
            return
        e, t = s.e, s.t()
        for m, a in nouveaux:
            e["affaires"][m] = a
            a["n"] = secrets.token_hex(4)
            s.journal("change", module=m, avant=a["avant"], vue=a["vue"], tourne=a["tourne"])
        noms = liste(s.nom(m) for m, _ in nouveaux)
        partis = [m for m, a in nouveaux if a["vue"] is None]
        restent = [(m, a) for m, a in nouveaux if a["vue"] is not None]
        for m, a in nouveaux:
            a["etat"] = "signale"
        if partis:
            s.dire("SkyShield · module retiré", f"{liste(s.nom(m) for m in partis)} : retiré de Home Assistant sans annonce. Si c'est toi, badge et réponds « C'est moi ».", True)
        if not restent:
            return
        if s.mode != "coupe":
            s.dire("SkyShield · module changé sans annonce", f"{noms}. Je n'ai rien touché, j'observe. C'est toi ? Badge, « C'est moi ». Sinon, badge, « Pas moi », et je remets la version d'avant.", True)
        elif len(restent) >= MASSE_NB:
            for _, a in restent:
                a["etat"], a["lim"] = "question", t + MASSE
            s.dire("SkyShield · beaucoup de modules changés", f"{len(restent)} d'un coup, sans annonce : {noms}. Une sauvegarde remise ? Badge et réponds « C'est moi ». Sans réponse dans 10 min, je remets les versions d'avant.", True)
        elif s.ouvertes("Kevin"):
            for _, a in restent:
                a["etat"], a["lim"] = "question", t + QUESTION
            s.dire("SkyShield · pas dans ton annonce", f"{noms} a changé, mais tu as annoncé « {s.ouvertes('Kevin')[-1]['sujet']} ». Si c'est toi, badge et réponds « C'est moi ». Sans réponse dans 3 min, je remets la version d'avant.", True)
        else:
            for m, a in restent:
                s.bloquer(m, a)

    def bloquer(s, m, a):
        a["etat"], a["essais"] = "coupe_en_cours", a["essais"] + 1
        s.gestes.append(("couper", m, a["vue"], a["avant"]))

    def coupe(s, m, ok, remis=False, pourquoi=""):
        """Ce que le témoin a vraiment fait."""
        a = s.e["affaires"].get(m)
        if not a:
            return
        if not ok:
            s.journal("coupe_ratee", module=m, pourquoi=pourquoi)
            if a["essais"] >= ESSAIS:
                a["etat"] = "signale"
                s.dire("SkyShield · je n'arrive pas à bloquer", f"{s.nom(m)} a changé sans annonce et je n'ai pas pu l'écarter ({pourquoi}). Ne redémarre pas Home Assistant et débranche le Pi 5 dans le doute.", True)
            else:
                a["etat"], a["lim"] = "question", s.t()  # nouvel essai au tour suivant
            return
        a["etat"], a["remis"] = "coupe", remis
        if remis:
            s.e["ref"][m] = a["avant"]
        else:
            s.e["ref"].pop(m, None)
        s.journal("coupe", module=m, remis=remis, tourne=a["tourne"])
        suite = "La version d'avant est revenue." if remis else "Il est retiré." if a["avant"] is None else "Il est retiré : je n'avais pas de bonne copie à remettre."
        if a["tourne"]:
            s.e["redemarrage"]["voulu"] = s.e["redemarrage"]["voulu"] or s.t()
            suite += " Il tournait peut-être déjà : je redémarre Home Assistant."
        else:
            suite += " Il n'avait pas encore servi, rien à redémarrer."
        voulu = a.pop("voulu", False)
        s.dire("SkyShield · module bloqué", f"{s.nom(m)} : {'comme tu l’as demandé' if voulu else 'changé sans annonce'}. {suite}" + ("" if voulu else " Si c'était toi, badge et réponds « C'est moi »."), False if voulu else True)
        if voulu:
            del s.e["affaires"][m]

    def accepter(s, m, h, par, sujet=""):
        a = s.e["affaires"].pop(m, None)
        if h is None:
            s.e["ref"].pop(m, None)
        else:
            s.e["ref"][m] = h
            s.gestes.append(("accepter", m, h))
        s.journal("accepte", module=m, vue=h, par=par, sujet=sujet, apres=a and a["etat"])

    # Réponses de Kevin (badge déjà vérifié par SkyShield)
    def _affaire(s, n):
        return next(((m, a) for m, a in s.e["affaires"].items() if a["n"] == n), (None, None))

    def c_est_moi(s, n):
        m, a = s._affaire(n)
        if not a:
            return False, "Cette question n'attend plus."
        if a["etat"] == "coupe":
            s.gestes.append(("remettre", m, a["vue"]))
            return True, f"Je remets {s.nom(m)}. Il marchera après un redémarrage de Home Assistant, quand tu veux."
        if a["etat"] == "coupe_en_cours":
            return False, "Je suis en train de le bloquer, réponds dans une minute."
        s.accepter(m, a["vue"], "Kevin", "c'est moi")
        return True, f"{s.nom(m)} accepté."

    def remis(s, m, ok, pourquoi=""):
        a = s.e["affaires"].get(m)
        if a and ok:
            s.accepter(m, a["vue"], "Kevin", "remis après blocage")
        elif a:
            s.dire("SkyShield · veilleur", f"Je n'ai pas pu remettre {s.nom(m)} ({pourquoi}). Réinstalle-le depuis Home Assistant, après l'avoir annoncé.")

    def laisser(s, n):
        """« Pas moi ». Déjà écarté : il le reste. Encore là (observation) : c'est Kevin qui demande de remettre la version d'avant."""
        m, a = s._affaire(n)
        if not a:
            return False, "Plus rien n'attend ta réponse."
        if a["etat"] == "coupe":
            del s.e["affaires"][m]
            s.journal("laisse_coupe", module=m)
            return True, f"{s.nom(m)} reste écarté."
        if a["etat"] == "coupe_en_cours":
            return True, "Je suis en train de l'écarter."
        if a["vue"] is None:
            return True, f"{s.nom(m)} a été retiré par quelqu'un d'autre : préviens Claude, puis réinstalle-le."
        a["voulu"] = True
        s.bloquer(m, a)
        return True, f"J'écarte {s.nom(m)}" + (" et je remets la version d'avant" if a["avant"] else "") + (", puis je redémarre Home Assistant." if a["tourne"] else ".")

    # Les comptes : au carnet si le bloqueur s'en occupe, sinon prévenir
    def comptes(s, photo):
        neuf = {"comptes": photo["comptes"], "acces": photo["acces"]}
        vieux, s.e["comptes"] = s.e["comptes"], neuf
        if vieux is None:
            s.journal("comptes", noms=[c["nom"] for c in neuf["comptes"].values()], acces=len(neuf["acces"]))
            return
        dits = []
        for i, c in neuf["comptes"].items():
            v = vieux["comptes"].get(i)
            if not v:
                dits.append(f"nouveau compte « {propre(c['nom'])} »" + (", administrateur" if "admin" in c["droits"] else ""))
            else:
                if c["droits"] != v["droits"]:
                    dits.append(f"droits changés pour « {propre(c['nom'])} »" + (", maintenant administrateur" if "admin" in c["droits"] and "admin" not in v["droits"] else ""))
                if v["local"] and not c["local"]:
                    dits.append(f"« {propre(c['nom'])} » peut maintenant se connecter de l'extérieur")
                if c["actif"] and not v["actif"]:
                    dits.append(f"compte « {propre(c['nom'])} » réactivé")
        dits += [f"compte « {propre(c['nom'])} » supprimé" for i, c in vieux["comptes"].items() if i not in neuf["comptes"]]
        dits += [f"nouvelle clé d'accès longue durée « {propre(a['nom'])} » sur le compte « {propre(a['compte'])} »" for i, a in neuf["acces"].items() if i not in vieux["acces"] and "long" in a["type"]]
        connus = {(a["compte"], a["nom"]) for a in vieux["acces"].values()}
        doux = [f"« {propre(a['compte'])} » s'est connecté depuis {propre(a['nom']) or 'un appareil'}" + (f" ({a['ip']})" if a["ip"] else "") for i, a in neuf["acces"].items()
                if i not in vieux["acces"] and "long" not in a["type"] and (a["compte"], a["nom"]) not in connus]
        if s.voisin:
            if dits or doux:
                s.journal("comptes_changes", quoi=(dits + doux)[:20])
            return
        if dits:
            s.dire("SkyShield · comptes de Home Assistant", "Ça vient de changer : " + liste(dits, 8) + ". Si ce n'est pas toi, coupe tout de suite.", True)
        if doux:
            s.dire("SkyShield · nouvelle connexion", liste(doux, 5) + ".")

    # La nuit : toute la maison
    TITRES = {"integrations": ("intégration", "domaine"), "apps": ("app", "nom"), "automatismes": ("automatisme", "nom"), "scripts": ("script", "nom"), "ecrans": ("code d'écran", "nom"),
              "tableaux": ("tableau", None), "yaml": ("fichier de réglage", None), "www": ("fichier d'écran", None)}

    def nuit(s, photo):
        p = {k: photo.get(k) or {} for k in s.TITRES}
        p["compiles"] = {f"{m}/{f}": [photo["modules"][m]["e"], h] for m in photo["modules"] for f, h in photo["modules"][m].get("compiles", {}).items()}
        p["version"], p["le"] = photo.get("version"), s.t()
        vieux = s.e["maison"]
        if vieux is None:
            s.e["maison"] = p
            s.journal("maison", **{k: len(p[k]) for k in s.TITRES})
            return None
        dites = [a for a in s.e["annonces"] if a["au"] > vieux["le"]]
        sans, avec = [], 0
        for k, (mot, champ) in s.TITRES.items():
            for i in sorted(set(vieux.get(k, {})) | set(p[k])):
                a, b = vieux.get(k, {}).get(i), p[k].get(i)
                if a == b:
                    continue
                x = b or a
                n = (x.get(champ) if champ and isinstance(x, dict) else None) or i
                if any(s.vise(d, i, n) or d["par"] == "Kevin" and TOUT & jetons(d["sujet"]) for d in dites):
                    avec += 1
                    continue
                v = f" ({a['v']} → {b['v']})" if k == "apps" and a and b and a["v"] != b["v"] else ""
                sans.append((mot, f"{'nouveau' if not a else 'retiré' if not b else 'changé'} : {mot} « {propre(n, 45)} »{v}"))
        triches = sorted({f.split("/")[0] for f, x in p["compiles"].items() if (a := vieux.get("compiles", {}).get(f)) and a[0] == x[0] and a[1] != x[1]})
        s.e["maison"] = p
        for m, h in s.e["ref"].items():  # chaque nuit : une bonne copie de chaque module accepté
            if photo["modules"].get(m, {}).get("e") == h:
                s.gestes.append(("accepter", m, h))
        s.journal("nuit", sans=[x for _, x in sans], avec=avec, triches=triches)
        l = []
        meme = vieux.get("version") == p["version"]
        if triches and meme:
            l.append(f"⚠ Programme préparé d'avance différent alors que le code n'a pas bougé : {liste(triches)}.")
        if not meme:
            l.append(f"Home Assistant est passé de {vieux.get('version')} à {p['version']}.")
        if sans:
            if len(sans) > 12:
                compte = {}
                for mot, _ in sans:
                    compte[mot] = compte.get(mot, 0) + 1
                l.append("Changé sans annonce : " + ", ".join(f"{n} × {m}" for m, n in compte.items()) + ". Le détail est dans le carnet.")
            else:
                l += ["Sans annonce :"] + ["• " + x for _, x in sans]
        if avec:
            l.append(f"{avec} autre{'s' * (avec > 1)} changement{'s' * (avec > 1)}, annoncé{'s' * (avec > 1)}.")
        if sans or triches and meme:  # il est 5 h du matin : ça s'affiche, ça ne réveille pas, sauf un vrai doute une fois l'observation finie
            s.dire("SkyShield · ce qui a changé hier", "\n".join(l), True if triches and meme and s.mode == "coupe" else "doux")
        return l

    # Redémarrage : une fois par 24 h, jamais pendant une sauvegarde
    def redemarrer(s, occupe, debout):
        r, t = s.e["redemarrage"], s.t()
        if r["parti"]:
            if debout and t - r["parti"] > 45:
                s.dire("SkyShield · veilleur", "Home Assistant a redémarré et répond de nouveau.", "doux")
                r["parti"] = None
            elif not debout and t - r["parti"] > RETOUR and not r.get("dit"):
                r["dit"] = True
                s.dire("SkyShield · la maison ne répond plus", "Home Assistant n'est pas revenu 10 min après mon redémarrage. Débranche le Pi 5 dix secondes, une seule fois.", True)
            if debout and not r["parti"]:
                r["dit"] = False
            return
        if not r["voulu"]:
            return
        if r["dernier"] and t - r["dernier"] < JOUR:
            r["voulu"] = None
            s.dire("SkyShield · à toi de redémarrer", "Un module bloqué tournait peut-être, mais j'ai déjà redémarré Home Assistant il y a moins de 24 h. Redémarre-le toi-même dès que possible.", True)
        elif occupe:
            if t - r["voulu"] > ATTENTE_OCCUPE:
                r["voulu"] = None
                s.dire("SkyShield · à toi de redémarrer", "Une sauvegarde ou une mise à jour dure depuis plus d'une heure. Redémarre Home Assistant toi-même quand elle est finie.", True)
        else:
            s.gestes.append(("redemarrer",))

    def redemarre(s, ok, pourquoi=""):
        r = s.e["redemarrage"]
        s.journal("redemarrage", ok=ok, pourquoi=pourquoi)
        if ok:
            r.update(dernier=s.t(), voulu=None, parti=s.t(), dit=False)

    # Quelqu'un ne répond plus
    def vivant(s, qui, la):
        """qui : « maison » (Home Assistant) ou « temoin ». Un redémarrage voulu ne compte pas."""
        m, t = s.e["muet"], s.t()
        if la:
            if m.get(qui, {}).get("dit") and not (qui == "maison" and s.voisin):
                s.dire("SkyShield · veilleur", {"maison": "Home Assistant répond de nouveau.", "temoin": "Le témoin répond de nouveau, la surveillance des modules reprend."}[qui], "doux")
            m.pop(qui, None)
            return
        x = m.setdefault(qui, {"du": t, "dit": False})
        if qui == "maison" and s.e["redemarrage"]["parti"]:
            return
        if not x["dit"] and t - x["du"] >= (RETOUR if qui == "maison" else MUET):
            if qui == "temoin" and m.get("maison"):
                return  # tout le Pi 5 est tombé : une seule alerte suffit
            x["dit"] = True
            if qui == "maison" and s.voisin:
                return s.journal("maison_muette")  # SkyShield le dit déjà
            s.dire(*{"maison": ("SkyShield · la maison ne répond plus", "Home Assistant ne répond plus depuis 10 min.", True),
                     "temoin": ("SkyShield · témoin muet", "Home Assistant marche, mais le témoin ne répond plus depuis 15 min : je ne vois plus les modules. Si tu n'as rien arrêté, regarde de près.", True)}[qui])


class Temoin:
    """Le lien signé avec le témoin."""
    def __init__(s, adresse, cle, http):
        s.a, s.cle, s.h = adresse.rstrip("/"), cle, http

    async def __call__(s, quoi, **k):
        d = (await s.h.post(s.a + "/defi")).json()["defi"]
        corps = json.dumps({"quoi": quoi, **k}).encode()
        r = await s.h.post(s.a + "/", content=corps, headers={"X-Defi": d, "X-Preuve": hmac.new(s.cle.encode(), f"demande\n{d}\n".encode() + corps, "sha256").hexdigest()}, timeout=240 if quoi in ("maison", "accepter", "couper", "remettre") else 60)
        bon = hmac.new(s.cle.encode(), f"reponse\n{d}\n".encode() + r.content, "sha256").hexdigest()
        if not hmac.compare_digest(r.headers.get("x-preuve", ""), bon):
            raise ValueError("réponse du témoin pas signée")
        return r.json()


class Service:
    def __init__(s, c):
        import httpx
        from commun import Journal, Pousser, lire
        s.c, s.etat = c, c["etat"]
        s.http = httpx.AsyncClient(trust_env=False, timeout=60)
        s.journal = Journal(c["journal"])
        s.pousser = Pousser(c["pushover"], s.journal, c.get("lien"))
        s.v = Veilleur(lire(s.etat), time.time, s.journal, c.get("mode", "observe"), bool(c.get("skyshield")))
        s.t = Temoin(c["temoin"]["adresse"], c["temoin"]["cle"], s.http)
        s.defis, s.faux, s.a_dire, s.lu = {}, 0, s.v.e.setdefault("a_dire", []), s.v.e.setdefault("lu", 0)
        for a in s.v.e["affaires"].values():
            if a["etat"] == "coupe_en_cours":  # le veilleur s'est arrêté au milieu : on reprend
                a["etat"], a["lim"] = "question", 0
        s.pas, s.verrou, s.debout = c.get("pas", 300), asyncio.Lock(), True

    def garder(s):
        from commun import ecrire
        s.v.e["mode"] = s.v.mode
        ecrire(s.etat, json.dumps(s.v.e, ensure_ascii=False))

    async def agir(s):
        """Fait les gestes décidés. Un message pas parti est gardé et renvoyé."""
        for _ in range(20):
            gestes = s.v.sortir()
            if not gestes:
                break
            for g in gestes:
                if g[0] == "dire":
                    s.a_dire.append(list(g[1:]))
                    if g[3] is True:  # jamais pendant l'observation
                        await s.fermer_claude()
                    continue
                try:
                    if g[0] == "accepter":
                        await s.t("accepter", module=g[1], empreinte=g[2])
                    elif g[0] == "couper":
                        r = await s.t("couper", module=g[1], vue=g[2], bonne=g[3])
                        s.v.coupe(g[1], r["ok"], r.get("remis", False), r.get("refus", ""))
                    elif g[0] == "remettre":
                        r = await s.t("remettre", module=g[1], vue=g[2])
                        s.v.remis(g[1], r["ok"], r.get("refus", ""))
                    elif g[0] == "redemarrer":
                        r = await s.t("redemarrer")
                        s.v.redemarre(r["ok"], r.get("refus", ""))
                except Exception as x:
                    p = type(x).__name__
                    if g[0] == "couper":
                        s.v.coupe(g[1], False, pourquoi=p)
                    elif g[0] == "remettre":
                        s.v.remis(g[1], False, p)
                    elif g[0] == "redemarrer":
                        s.v.redemarre(False, p)
                    s.journal("geste_rate", geste=g[0], pourquoi=p)
        s.garder()
        while s.a_dire:
            if not await s.pousser(*s.a_dire[0]):
                del s.a_dire[:-50]
                break
            s.a_dire.pop(0)
        s.garder()

    def lire_accords(s):
        """Écrit par SkyShield : une liste de Claude accordée par badge vaut annonce, pour ce qu'elle nomme."""
        chemin = s.c.get("accords")
        if not chemin or not os.path.exists(chemin):
            return
        if s.v.e["lu"] > os.path.getsize(chemin):
            s.v.e["lu"] = 0
        with open(chemin, "rb") as f:
            f.seek(s.v.e["lu"])
            bloc = f.read()
        fin = bloc.rfind(b"\n") + 1
        dem = s.v.e.setdefault("demandes", {})
        for l in bloc[:fin].splitlines():
            try:
                j = json.loads(l)
            except ValueError:
                continue
            if j.get("quoi") == "demande" and j.get("sorte") == "poser":
                dem[str(j["n"])] = {"vise": j.get("vise", []), "jokers": j.get("jokers", 0)}
            elif j.get("quoi") == "accord" and str(j.get("n")) in dem:
                d = dem.pop(str(j["n"]))
                s.v.annoncer("Claude", f"demande n° {j['n']}", ANNONCE_CLAUDE, d["vise"], d["jokers"])
        for k in list(dem)[:-50]:
            del dem[k]
        s.v.e["lu"] += fin

    async def fermer_claude(s):
        """Une alerte grave ferme l'accès de Claude, le temps que Kevin regarde. Chez SkyShield, la clé du veilleur ne sait faire que ça."""
        k = s.c.get("cle")
        if not k or not s.c.get("skyshield"):
            return
        try:
            j = (await s.http.get(s.c["skyshield"] + "/badge", timeout=8)).json()
            x = next((x for x in j["choix"].values() if x["verbe"] == "fermer"), None)
            if x:
                p = hashlib.sha256(f"{k}:fermer:0:{x['defi']}:{k}".encode()).hexdigest()
                await s.http.post(s.c["skyshield"] + "/reponse", json={"appareil": "veilleur", "verbe": "fermer", "n": 0, "defi": x["defi"], "preuve": p}, timeout=8)
        except Exception as x:
            s.journal("geste_rate", geste="fermer", pourquoi=type(x).__name__)

    async def ha_la(s):
        try:
            return (await s.http.get(s.c["home_assistant"] + "/manifest.json", timeout=10)).status_code < 500
        except Exception:
            return False

    async def tour(s, nuit=False):
        async with s.verrou:
            s.lire_accords()
            s.debout = await s.ha_la()
            s.v.vivant("maison", s.debout)
            occupe = True
            try:
                r = await s.t("modules")
                s.v.vivant("temoin", True)
                s.v.modules(r["modules"], r["demarrage"], r["heure"])
                s.v.comptes(r)
                if nuit:
                    s.v.nuit(await s.t("maison"))
                occupe = (await s.t("occupe"))["occupe"]
            except Exception as x:
                logging.getLogger("skyshield").error("témoin : %s", type(x).__name__)
                s.v.vivant("temoin", False)
            await s.agir()
            s.v.redemarrer(occupe, s.debout)
            await s.agir()

    async def veiller(s):
        """Un tour toutes les 5 min, et tout de suite quand Home Assistant revient."""
        prochain, faite = 0.0, s.v.e.get("nuit_le")
        while True:
            try:
                debout = await s.ha_la()
                m = dt.datetime.now()
                la_nuit = m.strftime("%H:%M") >= s.c.get("nuit", "05:15") and m.hour < 12 and faite != str(m.date())
                r = s.v.e["redemarrage"]
                if la_nuit or time.monotonic() >= prochain or debout != s.debout or r["parti"] or r["voulu"] or any(a["etat"] in ("question", "coupe_en_cours") for a in s.v.e["affaires"].values()):
                    await s.tour(la_nuit)
                    prochain = time.monotonic() + s.pas
                    if la_nuit and s.v.e["maison"] and s.v.e["maison"]["le"] > time.time() - 3600:
                        faite = s.v.e["nuit_le"] = str(m.date())
                        s.garder()
            except Exception:
                logging.getLogger("skyshield").exception("veille")
            await asyncio.sleep(s.c.get("guet", 30))

    # Ce que SkyShield met dans le menu du badge. Le veilleur n'écoute que le Pi 4 lui-même.
    def _defi(s):
        s.defis = {d: f for d, f in s.defis.items() if f > time.monotonic()}
        if len(s.defis) > 200:
            s.defis.clear()
        d = secrets.token_hex(16)
        s.defis[d] = time.monotonic() + 60
        return d

    async def badge(s, q):
        from starlette.responses import JSONResponse, Response
        if q.headers.get("host", "") not in s.c["noms"]:
            return Response(status_code=404)
        choix = []
        for m, a in list(s.v.e["affaires"].items())[:6]:
            if a["etat"] in ("signale", "question", "coupe"):
                nom = propre(s.v.e["noms"].get(m) or m, 40)
                choix += [{"verbe": v, "n": a["n"], "nom": nom, "texte": f"Module « {m} »"} for v in ("moi", "laisser")]
        if s.v.ouvertes("Kevin"):
            choix.append({"verbe": "fini", "n": ""})
        else:
            choix.append({"verbe": "annonce", "n": ""})
        return JSONResponse({"choix": [{**x, "defi": s._defi()} for x in choix]})

    async def reponse(s, q):
        """SkyShield relaie ce que le badge a accordé. Preuve : sha256(clé:verbe:n:défi:clé), avec la clé commune aux deux ; pour une annonce, n est le sujet."""
        from starlette.responses import JSONResponse, Response
        if q.headers.get("host", "") not in s.c["noms"] or int(q.headers.get("content-length") or 0) > 4000:
            return Response(status_code=404)
        try:
            j = json.loads((await q.body())[:4000])
            verbe, n, defi, preuve = (str(j[k]) for k in ("verbe", "n", "defi", "preuve"))
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"ok": False, "texte": "Demande illisible."}, 403)
        k = s.c.get("cle")
        if not k or not hmac.compare_digest(preuve.lower().encode(), hashlib.sha256(f"{k}:{verbe}:{n}:{defi}:{k}".encode()).hexdigest().encode()):
            s.faux += 1
            s.journal("faux_relais", fois=s.faux)
            return JSONResponse({"ok": False, "texte": "Refusé."}, 403)
        if s.defis.pop(defi, 0) <= time.monotonic():
            return JSONResponse({"ok": False, "texte": "Trop tard, recommence."}, 403)
        async with s.verrou:
            if verbe == "moi":
                ok, t = s.v.c_est_moi(n)
            elif verbe == "laisser":
                ok, t = s.v.laisser(n)
            elif verbe == "fini":
                s.v.finir()
                ok, t = True, "Noté. Tout nouveau changement sera vu comme non annoncé."
            elif verbe == "annonce" and plat(n):
                s.v.annoncer("Kevin", n)
                ok, t = True, f"Noté pour 30 min : « {propre(n)} ». Badge, « Modif terminée », quand c'est fini."
            else:
                ok, t = False, "Il manque le sujet." if verbe == "annonce" else "Réponse inconnue."
            s.garder()
        asyncio.get_running_loop().create_task(s._suite(verbe == "fini"))
        return JSONResponse({"ok": ok, "texte": t}, 200 if ok else 403)

    async def _suite(s, tour):
        if tour:  # « C'est fini » : ce qui vient d'être annoncé est regardé tout de suite, avant que l'annonce ne s'oublie
            return await s.tour()
        async with s.verrou:
            await s.agir()

    def app(s):
        from contextlib import asynccontextmanager
        from starlette.applications import Starlette
        from starlette.routing import Route

        @asynccontextmanager
        async def vie(_):
            t = asyncio.create_task(s.veiller())
            yield
            t.cancel()
        return Starlette(routes=[Route("/badge", s.badge), Route("/reponse", s.reponse, methods=["POST"])], lifespan=vie)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    with open(sys.argv[1], "rb") as f:
        conf = tomllib.load(f)
    for a, k in {"SkyShield": conf["cle"], "témoin": conf["temoin"]["cle"]}.items():
        if len(k) < 32:
            sys.exit(f"La clé de « {a} » est trop courte.")
    import uvicorn
    uvicorn.run(Service(conf).app(), host="127.0.0.1", port=conf["port"], access_log=False, server_header=False, log_level="warning")
