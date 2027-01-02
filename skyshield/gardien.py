"""SkyShield, les règles. Aucun réseau ici : tout se rejoue en essai.

Fermé d'origine. Un badge ouvre l'accès de Claude pour 3 h. Lire est alors libre, sauf ce qui est
sensible. Ce qui modifie attend un badge, pour une liste exacte et un numéro. Dehors, tout est fermé.
« Tout couper » passe avant tout : tant que Kevin n'a pas rouvert avec son badge, Claude n'obtient rien, même pas une question.
"""
import fnmatch, hashlib, hmac, json, re, secrets, unicodedata

SESSION, REPONDRE, POSER, LIRE, PUNITION = 3 * 3600, 180, 600, 1800, 900
ATTENTE_MAX, PAR_HEURE, ETAPES_MAX, TAILLE_MAX = 3, 12, 40, 2_000_000
VOLATILS = {"config_hash", "BestPracticeKey", "MandatoryBPS", "_save_result_to_file"}
# Ce que le badge dit au-delà de Claude. Ouvrir : à la maison seulement. Fermer : partout.
# « v_… » : ce qui part au veilleur, relayé par SkyShield.
MAISON_OUVRE, MAISON_FERME = {"entrer", "comptes", "rouvrir", "ecran", "v_moi", "v_annonce"}, {"chasser", "comptes_fini", "couper", "v_laisser", "v_fini"}
LARGEUR, CACHES = 24, "\u200c\u200d"  # une ligne du menu de l'iPhone ; les deux signes sans dessin qui portent le défi

LIBRES = {
    "ha_list_floors_areas", "ha_config_get_calendar_events", "ha_config_get_category", "ha_config_get_automation",
    "ha_config_get_dashboard", "ha_config_list_helpers", "ha_config_get_scene", "ha_config_get_script", "ha_get_entity",
    "ha_config_list_groups", "ha_get_hacs_info", "ha_config_get_label", "ha_get_device", "ha_config_list_dashboard_resources",
    "ha_get_overview", "ha_get_state", "ha_search", "ha_list_services", "ha_get_system_health", "ha_get_todo",
    "ha_get_automation_traces", "ha_get_skill_guide", "ha_get_integration",
}
FAMILLES = {
    "journaux": "les journaux", "historique": "l'historique", "cameras": "les images des caméras",
    "positions": "qui est à la maison", "mails": "les mails", "reglages": "les réglages des apps et des modules (mots de passe possibles)",
    "modeles": "des calculs sur toute la maison",
}
OUTILS_FAMILLE = {
    "ha_get_logs": "journaux", "ha_report_issue": "journaux", "ha_get_history": "historique", "ha_get_camera_image": "cameras",
    "ha_get_zone": "positions", "ha_get_app": "reglages", "ha_eval_template": "modeles",
}
# Outils qui lisent OU modifient : libres seulement avec cette valeur exacte et rien d'autre que ces champs.
LIRE_SI = {
    "ha_manage_updates": ("action", {"list", "get"}, {"entity_ids", "groups", "include_skipped", "include_release_notes", "release_notes_offset", "language"}),
    "ha_manage_energy_prefs": ("mode", {"get"}, {"include_schema", "include_statistics", "include_suggestions"}),
    "ha_manage_blueprints": ("action", {"list", "get"}, {"domain", "path"}),
    "ha_manage_theme": ("action", {"list", "get_engine_theme"}, {"detail_level"}),
    "ha_manage_backup": ("action", {"list", "view", "diff"}, {"scope", "backup_id", "domain", "entity_id", "backup_name", "limit"}),
}
SENSIBLES = {  # entités masquées dans les lectures libres
    "positions": ["person.*", "device_tracker.*", "zone.*", "sensor.*geocoded*"],
    "cameras": ["camera.*", "image.*"],
    "mails": ["todo.skynet_mails", "todo.skynet_envois", "sensor.skynet_cerveau_reponses"],
}
ETATS_NEUTRES = {"on", "off", "unavailable", "unknown", "idle", "playing", "paused"}
DANGERS = [
    ("cover.", "volets"), ("lock.", "serrure"), ("alarm_control_panel.", "alarme"), ("siren.", "sirène"), ("camera.", "caméras"),
    ("reolink", "caméras"), ("shell_command.", "commande système"), ("rest_command.", "envoi vers Internet"), ("python_script.", "programme"),
    ("hassio.", "apps ou système"), ("backup.", "sauvegardes"), ("notify.", "notification"), ("skynet_porte", "porte de Skynet"),
    ("skynet_guichet", "guichet de Skynet"), ("imap.", "mails"), ("webhook", "entrée par Internet"), ("person.", "présence"),
]
OUTILS_GRAVES = {
    "ha_config_set_dashboard_resource": "code d'écran", "ha_manage_hacs": "module", "ha_manage_app": "app", "ha_restart": "redémarrage",
    "ha_manage_backup": "sauvegardes", "ha_set_integration": "module", "ha_remove_helpers_integrations": "module", "ha_manage_updates": "mise à jour",
}
VERBES = [
    ("_remove", "SUPPRIMER"), ("_delete", "SUPPRIMER"), ("_call_service", "Commander"), ("_call_assist", "Dire à la maison"),
    ("_call_event", "Déclencher"), ("_restart", "REDÉMARRER"), ("_reload", "Recharger"), ("_manage", "Gérer"), ("_set", "Modifier"),
]
CHOSES = {
    "automation": "l'automatisation", "script": "le script", "scene": "la scène", "dashboard_resource": "le code d'écran", "dashboard": "le tableau",
    "helper": "l'aide", "calendar_event": "l'événement", "todo_item": "la ligne", "entity": "l'entité", "device": "l'appareil",
    "integration": "le module", "app": "l'app", "backup": "les sauvegardes", "hacs": "les modules", "updates": "les mises à jour",
    "restart": "Home Assistant", "service": "", "zone": "la zone", "group": "le groupe", "label": "l'étiquette", "category": "la catégorie",
}


def propre(x, n=70):
    """Un nom choisi par Claude ne doit pas pouvoir maquiller le message : une ligne, sans caractère invisible."""
    s = "".join(c if unicodedata.category(c)[0] not in "CZ" else " " for c in str(x))
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"


def visible(t):
    """Le titre tel que Kevin le lit : sans les signes cachés, quelle que soit la façon dont l'iPhone écrit les accents."""
    return "".join(c for c in unicodedata.normalize("NFC", str(t)) if c not in CACHES)


def titre_court(avant, nom, apres="", n=LARGEUR):
    """« 🟢 Accepter Kevin n° 3 » sur une ligne. Trop long : c'est le nom qui raccourcit, jamais le numéro."""
    return avant + propre(nom, max(3, n - len(avant) - len(apres))) + apres


def marche(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield str(k), v
            yield from marche(v)
    elif isinstance(x, list):
        for v in x:
            yield "", v
            yield from marche(v)


def sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def cle(outil, args):
    utile = {k: v for k, v in args.items() if k not in VOLATILS}
    return sha(json.dumps([outil, utile], sort_keys=True, ensure_ascii=True))


def famille_entite(e, sensibles=SENSIBLES):
    e = str(e).strip().lower()
    return next((f for f, m in sensibles.items() if any(fnmatch.fnmatchcase(e, p) for p in m)), None)


def familles_args(args):
    """Les familles sensibles visées par les réglages d'une lecture, où qu'elles soient écrites."""
    vus = set()
    for k, v in [("", args), *marche(args)]:
        if not isinstance(v, str):
            continue
        for mot in re.findall(r"[a-z_]+\.[a-z0-9_*]+", v.lower()):
            if f := famille_entite(mot):
                vus.add(f)
        if k in ("domain_filter", "domain", "domains", "query", "", "entity_id"):
            for mot in re.findall(r"[a-z_]+", v.lower()):
                if mot in ("person", "device_tracker", "zone"):
                    vus.add("positions")
                elif mot in ("camera", "image"):
                    vus.add("cameras")
    return vus


def classer(outil, args):
    """('libre'|'sensible'|'modifie', familles). Tout ce qui n'est pas connu modifie."""
    if outil in LIRE_SI:
        champ, valeurs, autres = LIRE_SI[outil]
        lit = isinstance(args.get(champ), str) and args[champ] in valeurs and set(args) - {champ} - VOLATILS <= autres
        return ("libre", set()) if lit else ("modifie", set())
    if outil in OUTILS_FAMILLE:
        return "sensible", {OUTILS_FAMILLE[outil]} | familles_args(args)
    if outil not in LIBRES:
        return "modifie", set()
    f = familles_args(args)
    if outil == "ha_get_integration" and set(args) & {"entry_id", "include_options", "include_options_form", "include_diagnostics", "include_flows", "include_subentries", "device_id", "diagnostics_data_path"}:
        f.add("reglages")
    if outil == "ha_config_get_dashboard" and args.get("include_screenshot"):
        f.add("cameras")
    if args.get("state_filter") is not None and str(args["state_filter"]).lower() not in ETATS_NEUTRES:
        f.add("positions")  # sinon « qui est home ? » se devine au nombre de réponses
    return ("sensible", f) if f else ("libre", f)


VISES = {"entity_id", "entity_ids", "identifier", "automation_id", "script_id", "url_path", "slug", "resource_id", "repository", "repository_id", "domain", "alias", "title", "name", "url", "path", "groups"}


def viser(etapes):
    """Pour le veilleur : tout ce que la liste nomme, et le nombre de modules désignés sans leur nom (un numéro, un groupe entier)."""
    vus, sans_nom = [], 0
    for o, a in etapes:
        for k, v in marche(a):
            for x in v if isinstance(v, list) else [v]:
                if k in VISES and isinstance(x, (str, int)) and not isinstance(x, bool) and str(x)[:120] not in vus:
                    vus.append(str(x)[:120])
        if o == "ha_manage_hacs" and str(a.get("repository_id") or "").isdigit():
            sans_nom += 1
        elif o == "ha_manage_updates" and a.get("groups"):
            sans_nom += 10
    return {"vise": vus[:200], "jokers": sans_nom}


def decrire(outil, args):
    """La phrase que Kevin lit. Écrite d'après le vrai geste, jamais d'après ce que Claude en dit."""
    v = next((b for a, b in VERBES if a in outil), "Utiliser")
    quoi = next((b for a, b in CHOSES.items() if outil.endswith(a) or f"_{a}" in outil), propre(outil))
    conf = args.get("config") if isinstance(args.get("config"), dict) else {}
    if outil == "ha_call_service":
        nom = f"{propre(args.get('domain', '?'), 40)}.{propre(args.get('service', '?'), 40)}"
        cible = args.get("entity_id") or (args.get("target") or {} if isinstance(args.get("target"), dict) else {}).get("entity_id") or (args.get("data") or {} if isinstance(args.get("data"), dict) else {}).get("entity_id")
        nom += f" sur {propre(cible)}" if cible else ""
    else:
        ids = [x for k in ("action", "entity_id", "entity_ids", "groups", "identifier", "automation_id", "script_id", "url_path", "slug", "resource_id", "item", "summary", "device_id", "repository_id", "repository", "domain", "entry_id", "command", "name", "text", "event_type", "backup_id") if args.get(k) for x in (args[k] if isinstance(args[k], list) else [args[k]])]
        ids = list(dict.fromkeys(propre(x, 60) for x in ids))
        nom = " · ".join(ids[:5]) + (f" et {len(ids) - 5} autres" if len(ids) > 5 else "")
        if a := conf.get("alias") or conf.get("title"):
            nom = f"« {propre(a, 50)} »" + (f" ({nom})" if nom else "")
    services, calcule = [], False
    for k, x in marche(args):
        if k in ("action", "service", "perform_action") and isinstance(x, str):
            if "{{" in x or "{%" in x:
                calcule = True
            elif re.fullmatch(r"[a-z_0-9]+\.[a-z_0-9]+", x):
                services.append(x)
    plat = json.dumps(args, ensure_ascii=False).lower()
    if outil == "ha_call_service":
        plat += f" {args.get('domain', '')}.{args.get('service', '')}".lower()
    alertes = [d for m, d in DANGERS if m in plat]
    if outil in OUTILS_GRAVES:
        alertes.insert(0, OUTILS_GRAVES[outil])
    if calcule:
        alertes.append("action calculée, invisible d'avance")
    t = " ".join(x for x in (v, quoi, nom) if x)
    if services:
        s = list(dict.fromkeys(services))
        t += "\n   fait : " + ", ".join(s[:4]) + (f" et {len(s) - 4} autres" if len(s) > 4 else "")
    if alertes:
        t += "\n   ⚠ " + ", ".join(dict.fromkeys(alertes))
    return t


def masquer(x, permises=()):
    """Retire des réponses libres ce qui touche aux présences, aux caméras et aux mails."""
    def cache(e):
        f = famille_entite(e)
        return f and f not in permises
    if isinstance(x, dict):
        if isinstance(x.get("entity_id"), str) and cache(x["entity_id"]):
            return {"entity_id": x["entity_id"], "masque": "SkyShield"}
        return {k: ("masqué par SkyShield" if isinstance(k, str) and "." in k and cache(k) else masquer(v, permises)) for k, v in x.items() if k != "persons" or "positions" in permises}
    if isinstance(x, list):
        return [masquer(v, permises) for v in x]
    if isinstance(x, str) and len(x) > 1 and x.lstrip()[:1] in "{[":
        try:
            return json.dumps(masquer(json.loads(x), permises), ensure_ascii=False)
        except ValueError:
            pass
    return x


class Gardien:
    def __init__(s, appareils, horloge, alerte=lambda *a, **k: None, journal=lambda *a, **k: None, premier=1):
        s.appareils, s.t, s.alerte, s.journal = appareils, horloge, alerte, journal
        s.n, s.dem, s.chez = premier - 1, {}, True
        s.fin_session = s.puni = 0.0
        s.lectures, s.refus, s.recentes, s.faux, s.defis = {}, 0, [], {}, {}
        s.sures = None  # outils que ha-mcp dit lui-même en lecture seule ; un outil libre ici doit l'être aussi là-bas
        s.feuille = None  # empreinte de la feuille de secours en cours ; la feuille elle-même n'est écrite nulle part
        s.maison = {}  # défi → (verbe, numéro, cible, fin) : un choix du badge qui parle au bloqueur
        s.menus = {}  # titre du menu, défi caché compris → (verbe, numéro, défi, fin)
        s.coupe = False  # « Tout couper » : rien pour Claude avant « Tout rouvrir », au badge

    # État
    def ouvert(s):
        return s.chez and not s.coupe and s.t() < s.fin_session and s.t() >= s.puni

    def permises(s):
        return {f for f, fin in s.lectures.items() if s.t() < fin} if s.ouvert() else set()

    def fermer(s, pourquoi, dire=True):
        etait = s.ouvert()
        s.fin_session, s.lectures = 0.0, {}
        for d in s.dem.values():
            if d["etat"] in ("attend", "accordee"):
                d["etat"] = "fermee"
        s.journal("ferme", pourquoi=pourquoi)
        if etait and dire:
            s.alerte("SkyShield fermé", pourquoi, urgence=False)

    def couper(s):
        s.fermer("Tu as tout coupé.", False)
        s.coupe = True

    def presence(s, la):
        if s.chez and not la:
            s.chez = False
            s.fermer("Tu n'es plus à la maison.")
        s.chez = la

    def attendues(s):
        for d in s.dem.values():
            if d["etat"] == "attend" and s.t() > d["lim"]:
                d["etat"] = "expiree"
                s.journal("expiree", n=d["n"])
        return [d for d in s.dem.values() if d["etat"] == "attend"]

    # Côté Claude
    def demander(s, sorte, etapes=(), familles=(), titre=""):
        """Rend (demande, None) ou (None, pourquoi)."""
        if s.coupe:
            return None, "FERMÉ : Kevin a tout coupé. Seul son badge rouvre. Ne réessaie pas."
        if not s.chez:
            return None, "FERMÉ : Kevin n'est pas à la maison. Rien ne peut être lu ni modifié. Ne réessaie pas."
        if s.t() < s.puni:
            return None, "FERMÉ : Kevin a refusé deux fois. Seul son badge rouvre. Ne réessaie pas."
        etapes = [(o, a) for o, a in etapes]
        if len(etapes) > ETAPES_MAX:
            return None, f"Trop long : {ETAPES_MAX} gestes au plus par demande."
        cles, fam = [cle(o, a) for o, a in etapes], sorted(familles)
        att = s.attendues()
        for d in att:
            if d["sorte"] == sorte and d["cles"] == cles and d["familles"] == fam:
                return d, None
        s.recentes = [x for x in s.recentes if x > s.t() - 3600]
        if len(att) >= ATTENTE_MAX or len(s.recentes) >= PAR_HEURE:
            s.journal("trop")
            return None, "Trop de demandes : attends que Kevin réponde aux précédentes."
        s.recentes.append(s.t())
        s.n += 1
        if sorte == "ouvrir":
            texte = "Claude demande à entrer : lire la maison pendant 3 h."
        elif sorte == "lire":
            texte = "Claude demande à lire, 30 min :\n" + "\n".join("• " + FAMILLES[f] for f in fam)
        else:
            lignes = [f"{i}. {decrire(o, a)}" for i, (o, a) in enumerate(etapes, 1)]
            grave = list(dict.fromkeys(x for l in lignes if "⚠ " in l for x in l.split("⚠ ")[1].split(", ")))
            # En tête : la notification coupe les longues listes, un geste grave ne doit pas se cacher à la fin.
            texte = f"Claude veut poser {len(etapes)} chose{'s' * (len(etapes) > 1)}" + (f"\n⚠ Attention : {', '.join(grave)}" if grave and len(etapes) > 1 else "") + " :\n" * (not grave or len(etapes) < 2) + "\n" * bool(grave and len(etapes) > 1) + "\n".join(lignes)
        d = dict(n=s.n, sorte=sorte, etapes=etapes, cles=cles, reste=list(range(len(etapes))), familles=fam, titre=propre(titre, 80), texte=texte,
                 defi=secrets.token_hex(16), page=secrets.token_urlsafe(16), lim=s.t() + REPONDRE, fin=0.0, etat="attend")
        s.dem[s.n] = d
        for k in [k for k in s.dem if k < s.n - 50]:
            del s.dem[k]
        s.journal("demande", n=s.n, sorte=sorte, texte=texte, cles=cles, **(viser(etapes) if sorte == "poser" else {}))
        s.alerte(f"SkyShield · demande n° {s.n}", texte, demande=d)
        return d, None

    def appel(s, outil, args):
        """('passe', familles permises) ou ('retenu', texte pour Claude)."""
        genre, fam = classer(outil, args)
        if genre != "modifie" and outil not in LIRE_SI and s.sures is not None and outil not in s.sures:
            genre = "modifie"
        if s.ouvert():
            if genre == "libre" or genre == "sensible" and fam <= s.permises():
                return "passe", s.permises()
            if genre == "modifie":
                k = cle(outil, args)
                for d in s.dem.values():
                    if d["etat"] == "accordee" and s.t() <= d["fin"]:
                        for i in d["reste"]:
                            if d["cles"][i] == k:
                                s.prendre(d, i)
                                return "passe", s.permises()
        if genre == "libre":
            d, non = s.demander("ouvrir")
        elif genre == "sensible":
            d, non = s.demander("lire", familles=fam)
        else:
            d, non = s.demander("poser", [(outil, args)])
        return "retenu", non or s.consigne(d)

    def prendre(s, d, i):
        d["reste"].remove(i)
        s.journal("pose", n=d["n"], etape=i + 1, cle=d["cles"][i])
        if not d["reste"]:
            d["etat"] = "finie"

    def rendre(s, d, i):
        if i not in d["reste"] and d["etat"] in ("accordee", "finie") and s.ouvert():
            d["reste"] = sorted([*d["reste"], i])
            d["etat"] = "accordee"

    @staticmethod
    def consigne(d):
        suite = {"ouvrir": "refais ensuite ta lecture", "lire": "refais ensuite ta lecture", "poser": f"appelle ensuite skyshield_poser(numero={d['n']})"}[d["sorte"]]
        return (f"RETENU par SkyShield. Demande n° {d['n']} envoyée sur l'iPhone de Kevin. Dis-lui ce numéro et ce que tu veux faire, "
                f"puis attends qu'il te dise qu'il a badgé ; {suite}. Sans réponse en 3 minutes, c'est non. Ne contourne pas et ne répète pas la demande.")

    # Côté Kevin
    def preuve(s, appareil, verbe, n, defi):
        k = s.appareils[appareil]
        return sha(f"{k}:{verbe}:{n}:{defi}:{k}")

    def defi_ouvrir(s):
        s.defis = {d: f for d, f in s.defis.items() if f > s.t()}
        if len(s.defis) > 50:
            s.defis.clear()
        d = secrets.token_hex(16)
        s.defis[d] = s.t() + 120
        return d

    def prouve(s, appareil, verbe, n, defi, preuve):
        if hmac.compare_digest(preuve.lower().encode(), s.preuve(appareil, verbe, n, defi).encode()):
            s.faux.pop(appareil, None)
            return True
        return s._faux(appareil)

    def _faux(s, appareil):
        # Pas de blocage : la preuve ne se devine pas, et un intrus s'en servirait pour bloquer Kevin.
        k = s.faux[appareil] = s.faux.get(appareil, 0) + 1
        s.journal("faux_badge", appareil=appareil, fois=k)
        if k in (3, 30, 300):
            s.alerte("SkyShield : faux badge", f"{k} essais refusés au nom de « {appareil} » sur le Wi-Fi de la maison.", urgence=True)
        return False

    def repondre(s, appareil, verbe, n, defi, preuve):
        """Le badge. Rend (accepté, phrase)."""
        appareil, verbe, defi, preuve = (str(x) for x in (appareil, verbe, defi, preuve))
        if not s.appareils.get(appareil) or verbe not in ("accord", "refus", "ouvrir", "fermer", "feuille"):
            return False, "Appareil inconnu."
        if appareil == "veilleur" and verbe != "fermer":
            return False, "Le veilleur ne sait que fermer."
        try:
            n = int(n)
        except (TypeError, ValueError):
            return False, "Numéro illisible."
        if not s.prouve(appareil, verbe, n, defi, preuve):
            return False, "Refusé."
        if verbe in ("ouvrir", "fermer", "feuille"):
            if s.defis.pop(defi, 0) <= s.t():
                return False, "Trop tard, recommence."
            if verbe == "fermer":
                s.fermer("Fermé par toi.")
                return True, "Accès de Claude fermé."
            if not s.chez:
                return False, "Impossible en dehors de la maison."
            if verbe == "feuille":
                return True, "Ta nouvelle feuille s'ouvre. Imprime-la, l'ancienne ne vaut plus rien."
            if s.coupe:
                return False, "Tout est coupé. Badge, puis « Tout rouvrir » d'abord."
            s._ouvrir(appareil)
            return True, "Accès de Claude ouvert pour 3 h."
        d = next((x for x in s.attendues() if x["n"] == n), None)
        if not d or not hmac.compare_digest(defi, d["defi"]):
            return False, "Cette demande n'attend plus."
        if verbe == "refus":
            return True, s._refuser(d)
        if not s.chez:
            return False, "Impossible en dehors de la maison."
        return True, s._accorder(d, appareil)

    # Le menu de l'iPhone : une liste de titres, dans l'ordre, et rien d'autre à lire
    def offrir(s, titre, verbe, n, defi):
        """Le défi est caché au bout du titre, en signes sans dessin. Le raccourci renvoie la ligne choisie et sa preuve, sans rien découper.
        La preuve porte sur la ligne entière : un menu truqué en chemin ne peut pas faire dire oui à autre chose que ce qui est écrit."""
        s.menus = {k: v for k, v in s.menus.items() if v[3] > s.t()}
        while len(s.menus) >= 400:
            s.menus.pop(next(iter(s.menus)))
        l = titre + "".join(secrets.choice(CACHES) for _ in range(64))
        s.menus[l] = (verbe, n, defi, s.t() + 120)
        return l

    def choisi(s, ligne, preuve):
        """(verbe, numéro, défi) ; None : refusé ; « vieux » : plus valable ; « nu » : l'iPhone a perdu les signes cachés."""
        ligne, preuve, k = str(ligne), str(preuve).lower().encode(), s.appareils.get("iphone")
        if not k or len(ligne) > 300:
            return None
        bonne = lambda t: hmac.compare_digest(preuve, sha(f"{k}:{t}:{k}").encode())
        vu = visible(ligne)
        ici = [l for l, v in s.menus.items() if v[3] > s.t() and visible(l) == vu]
        for l in ici:
            if bonne(l) or unicodedata.normalize("NFC", ligne) == unicodedata.normalize("NFC", l) and bonne(ligne):
                s.faux.pop("iphone", None)
                return s.menus.pop(l)[:3]
        if not bonne(ligne):
            s._faux("iphone")
            return None
        return "nu" if ici and not any(c in CACHES for c in ligne) else "vieux"

    # Le badge, pour ce qui est nouveau dans Home Assistant
    def proposer(s, verbe, n=0, cible=None):
        """Un choix du menu, lié à CET essai : badger pour l'un ne vaut jamais pour un autre."""
        s.maison = {d: v for d, v in s.maison.items() if v[3] > s.t()}
        while len(s.maison) >= 200:
            s.maison.pop(next(iter(s.maison)))
        d = secrets.token_hex(16)
        s.maison[d] = (verbe, n, cible, s.t() + 120)
        return d

    def repondre_maison(s, appareil, verbe, n, defi, preuve):
        """Rend (permis, cible ou phrase). C'est le bloqueur qui agit, pas le gardien."""
        appareil, verbe, defi, preuve = (str(x) for x in (appareil, verbe, defi, preuve))
        if appareil != "iphone" or not s.appareils.get(appareil) or verbe not in MAISON_OUVRE | MAISON_FERME:
            return False, "Appareil inconnu."
        try:
            n = int(n)
        except (TypeError, ValueError):
            return False, "Numéro illisible."
        if not s.prouve(appareil, verbe, n, defi, preuve):
            return False, "Refusé."
        v = s.maison.pop(defi, None)
        if v is None or v[:2] != (verbe, n) or v[3] <= s.t():
            return False, "Trop tard, recommence."
        if verbe in MAISON_OUVRE and not s.chez:
            return False, "Impossible en dehors de la maison."
        return True, v[2]

    def _ouvrir(s, par):
        if s.t() >= s.fin_session:
            s.lectures = {}
        s.fin_session, s.puni, s.refus = s.t() + SESSION, 0.0, 0
        s.journal("ouvert", par=par)

    def _accorder(s, d, par):
        s._ouvrir(par)
        s.journal("accord", n=d["n"], par=par)
        if d["sorte"] == "poser":
            d["etat"], d["fin"] = "accordee", s.t() + POSER
            return f"N° {d['n']} accordé, 10 minutes pour le poser."
        d["etat"] = "finie"
        for f in d["familles"]:
            s.lectures[f] = s.t() + LIRE
        return f"N° {d['n']} accordé."

    def _refuser(s, d):
        d["etat"] = "refusee"
        s.refus += 1
        s.journal("refus", n=d["n"])
        if s.refus >= 2:
            s.refus = 0
            s.fermer("Deux refus.")
            s.puni = s.t() + PUNITION
            return f"N° {d['n']} refusé. Deux refus : tout est fermé, seul ton badge rouvre."
        return f"N° {d['n']} refusé."

    # Secours : la feuille imprimée. Elle ne sert qu'une fois, et la clé du nouvel appareil se calcule des deux côtés.
    def nouvelle_feuille(s):
        secret = secrets.token_urlsafe(24)
        s.feuille = sha("feuille:" + secret)
        s.journal("feuille_neuve")
        return secret

    def adopter(s, defi, preuve):
        """La feuille scannée par un nouvel appareil. Marche même si l'ancien iPhone est mort, donc « dehors »."""
        defi, preuve, f = str(defi), str(preuve), s.feuille
        if s.defis.pop(defi, 0) <= s.t():
            return False, "Trop tard, scanne de nouveau la feuille."
        if not f or not hmac.compare_digest(preuve.lower().encode(), sha(f"{f}:adopter:{defi}:{f}").encode()):
            k = s.faux["feuille"] = s.faux.get("feuille", 0) + 1
            s.journal("fausse_feuille", fois=k)
            if k in (1, 10, 100):
                s.alerte("SkyShield : feuille refusée", "Quelqu'un a présenté une feuille de secours qui ne vaut rien, sur le Wi-Fi de la maison.", urgence=True)
            return False, "Cette feuille ne vaut plus rien."
        s.feuille = None
        s.faux.clear()
        s.maison.clear()
        s.menus.clear()
        s.fermer("Nouvel appareil adopté.")
        s.appareils["iphone"], s.puni, s.refus = sha(f"cle:{f}:{defi}"), 0.0, 0
        s.journal("adopte")
        s.alerte("SkyShield : nouvel appareil", "Ta feuille de secours vient de servir. L'ancien iPhone ne vaut plus rien. Si ce n'est pas toi, débranche le Pi 4.", urgence=True)
        return True, "C'est fait. L'ancien appareil ne vaut plus rien."
