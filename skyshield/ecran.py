"""L'écran SkyShield, sur l'iPhone de Kevin : le bouclier en tête de la liste (dessin choisi le 01/01/2027, repris tel quel).

vue() : ce que l'écran montre, en phrases prêtes à lire. Tout vient de ce que SkyShield sait vraiment ; une chose pas encore posée ou
plus vue depuis longtemps se dit, elle ne s'affiche jamais comme bonne. PAGE : l'écran, qui ne fait que dessiner vue()."""
import base64, datetime as dt, hashlib, json, os, time
import maison
from controle import NOMS
from gardien import FAMILLES, propre

POLICES = {"ibm-plex-sans-latin-400-normal", "ibm-plex-sans-latin-500-normal", "ibm-plex-sans-latin-600-normal", "ibm-plex-mono-latin-400-normal"}
OU = {"ici": "depuis ton iPhone", "maison": "depuis le Wi-Fi de la maison", "box": "par Internet, depuis ta box", "dehors": "PAS depuis la maison", "interne": "un programme de Home Assistant", "inconnu": "par Internet, origine inconnue"}


def hm(t):
    """14:05, « hier 14:05 », ou la date : une heure seule ferait croire à aujourd'hui."""
    if not t:
        return "jamais"
    x, j = time.localtime(t), (dt.date.today() - dt.date.fromtimestamp(t)).days
    h = f"{x.tm_hour}:{x.tm_min:02d}"
    return h if j <= 0 else f"hier {h}" if j == 1 else f"le {x.tm_mday:02d}/{x.tm_mon:02d}"


def fichier(c, nom):
    """L'état d'un voisin (coffre, veilleur, leurres), lu seulement. None : pas posé, ou pas lisible."""
    f = (c.get("voisins") or {}).get(nom)
    return maison.lire(f) if f else None


def guetter_intrus(s):
    """Les leurres oublient au bout d'une heure ; l'écran, lui, garde l'intrus jusqu'à « C'est réglé »."""
    e = fichier(s.c, "leurres")
    for x in (e or {}).get("dit", {}).values():
        if x["le"] > max(s.m["intrus_vu"], (s.m["intrus"] or {}).get("le", 0)):
            s.m.garder(intrus={"le": x["le"], "nom": propre(x.get("nom") or "Un appareil inconnu", 60), "ou": x.get("ou") or "un piège"})


MOTS = {  # quoi → (titre, détail, couleur) ; rien pour ce qui n'intéresse que la machine
    "ouvert": lambda j: ("Accès ouvert", "Avec ton badge", "vi"), "ferme": lambda j: ("Accès fermé", j.get("pourquoi", ""), ""),
    "accord": lambda j: (f"Demande {j['n']} acceptée", "Avec ton badge", "vi"), "refus": lambda j: (f"Demande {j['n']} refusée", "Rien n'a été posé", ""), "expiree": lambda j: (f"Demande {j['n']} sans réponse", "Donc refusée", ""),
    "nouveau": lambda j: (f"{'Changement de compte' if j['sorte'] == 'compte' else 'Connexion'} retenu{'e' * (j['sorte'] != 'compte')}, n° {j['n']}", f"{j['compte']}, {j.get('essai', '')}", "or"),
    "badge_maison": lambda j: {"entrer": (f"N° {j['n']} accordé", "Avec ton badge", "vi"), "chasser": (f"N° {j['n']} refusé", "Il reste dehors", ""), "comptes": ("Changement de compte annoncé", "10 minutes", "vi"), "comptes_fini": ("Annonce finie", "Les comptes sont refermés", "")}.get(j["verbe"]) if j.get("ok") else None,
    "fait": lambda j: (propre(j["texte"], 90), "", "co" if j.get("urgent") else "") if not j["texte"].startswith(("Tout est coupé", "Tout est rouvert")) else None, "coupe": lambda j: ("Tout coupé", f"Depuis {j['par']}", "co"), "rouvert": lambda j: ("Tout rouvert", "Avec ton badge", "vi"),
    "adopte": lambda j: ("Nouvel appareil", "Par la feuille de secours", "or"), "feuille_neuve": lambda j: ("Nouvelle feuille de secours", "L'ancienne ne vaut plus rien", "vi"),
    "bloqueur_absent": lambda j: {"injoignable": ("Maison muette", "Home Assistant ne répondait plus", "co"), "eteint": ("Bloqueur éteint", "Plus rien n'était retenu", "co")}.get(j["genre"], ("Mauvaise clé", "Le bloqueur ne me reconnaissait plus", "co")),
    "bloqueur_revenu": lambda j: ("Bloqueur revenu", "Tout est de nouveau retenu", "ve"), "verrou": lambda j: (f"{NOMS[j['nom']]} : {'fermé' if j['etat'] != 'lache' else 'verrou lâché' if j.get('tenu', True) else 'pas encore fermé'}", j.get("dit", ""), "ve" if j["etat"] != "lache" else "co" if j.get("tenu", True) else ""),
    "chaleur": lambda j: ("Température du Pi 4", j["texte"], "or"), "menu_ancien": lambda j: ("Ancien menu remis", "L'iPhone perdait les repères cachés", ""),
    "faux_badge": lambda j: ("Faux badge", f"{j['fois']} essai(s) refusé(s)", "co"), "fausse_feuille": lambda j: ("Feuille de secours refusée", "Elle ne valait rien", "co"),
}


def frise(s, co, ve, n=40):
    l = []
    for j in s.journal.recents:
        if (f := MOTS.get(j["quoi"])) and (x := f(j)):
            l.append((dt.datetime.strptime(j["le"], "%Y-%m-%dT%H:%M:%S%z").timestamp(), *x))
    if co and co.get("dernier"):
        l.append((co.get("pris") or co["dernier"], "Copie mise au coffre", "Home Assistant, chiffrée", "ve"))
    if ve and (ve.get("maison") or {}).get("le"):
        l.append((ve["maison"]["le"], "Toute la maison vérifiée", "Par le veilleur", "ve"))
    l.sort(key=lambda x: -x[0])
    return [[hm(t), a, b, k] for t, a, b, k in l[:n]]


def degres():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f, open("/proc/uptime") as u:
            d, j = int(f.read()) // 1000, int(float(u.read().split()[0]) // 86400)
        return f"{d}°, allumé depuis {f'{j} jour' + 's' * (j > 1) if j else 'moins d’un jour'}", "ok" if d < 65 else "ko"
    except (OSError, ValueError):
        return "pas lisible", ""


def vue(s):
    g, m, t = s.g, s.guet, time.time()
    dem, abs_ = g.attendues(), m.e["absence"] if m else None
    frais = m.frais() if m else False
    att = m.en_attente() if m else []
    le, co, ve = fichier(s.c, "leurres"), fichier(s.c, "coffre"), fichier(s.c, "veilleur")
    aff = [(k, a) for k, a in (ve or {}).get("affaires", {}).items() if a["etat"] in ("signale", "question", "coupe", "coupe_en_cours")]
    nomme = lambda k: propre((ve or {}).get("noms", {}).get(k) or k, 30)
    laches, jamais, intrus = s.verrous.laches(), s.verrous.jamais(), s.m["intrus"]
    eteint = bool(abs_ and abs_["dit"] and abs_["genre"] != "injoignable")
    casse = bool(m and m.e["tient"]) and not eteint
    muet = bool(m and not frais and not eteint and (m.dernier is None or t - m.le > 60) and t - s.ne_le > 20)
    depuis = hm(m.le or (abs_ or {}).get("du")) if m else ""
    sit = ("coupe" if g.coupe else "alerte" if intrus else "session" if att else "demande" if dem else "change" if aff else "verrou" if eteint or casse or laches else "muet" if muet else "ouvert" if g.ouvert() else "calme")
    fin = g.fin_session - g.t() if g.ouvert() else 0
    d0, a0 = dem[0] if dem else None, att[0] if att else None
    ch = aff[0] if aff else None
    titre, sous = {
        "calme": lambda: ("Tout est calme", "L'accès de Claude est fermé."),
        "ouvert": lambda: ("Claude a accès", f"Jusqu'à {hm(t + fin)}, ou dès que tu sors."),
        "demande": lambda: ("Claude attend ton badge", f"Demande {d0['n']} : vérifie le numéro dans la conversation."),
        "session": lambda: (("Connexion retenue", "Bon mot de passe, mais pas de badge.") if a0["sorte"] == "session" else ("Nouvelle clé retenue" if a0["sorte"] == "cle" else "Téléphone retenu", "Demandé depuis une session déjà ouverte.")),
        "change": lambda: ("Changé sans toi", f"{nomme(ch[0])}, à {hm(ch[1].get('du'))}. " + ("J'ai remis celui d'avant." if ch[1].get("remis") else "Je l'ai retiré." if ch[1]["etat"] == "coupe" else "Je n'ai rien coupé.")),
        "alerte": lambda: ("On fouille ton Wi-Fi", f"{intrus['nom']} a touché {intrus['ou']} à {hm(intrus['le'])}."),
        "verrou": lambda: ("Un verrou a lâché", "Le bloqueur est éteint, plus rien n'est retenu." if eteint else "Le bloqueur ne retient plus tout." if casse else f"{', '.join(NOMS[x] for x in laches)} : ça ne tient plus."),
        "coupe": lambda: ("Tout est coupé", "Pose ton badge à la maison pour rouvrir."),
        "muet": lambda: ("La maison ne répond plus", f"Depuis {depuis}, je ne peux rien te garantir."),
    }[sit]()
    # Les quatre lignes
    faux = (m.dernier or {}).get("faux_mdp") if frais else None
    tenus = [n for n, v in s.verrous.e["v"].items() if v["etat"] == "tient"]
    flous = [n for n in NOMS if s.verrous.e["v"].get(n, {}).get("etat", "inconnu") == "inconnu"] if s.c.get("controle") else list(NOMS)
    sans_feuille, vieux = not g.feuille, co is not None and (not co.get("dernier") or t - co["dernier"] > 36 * 3600)
    rangs = [
        ["intrus", "Intrus", f"piège touché à {hm(intrus['le'])}" if intrus else "personne" if le else "pièges pas encore posés", bool(intrus), not (intrus or le)],
        ["chg", "Changements", f"{nomme(ch[0])}, sans toi" if ch else "pas encore surveillés" if ve is None else "rien sans toi" if t - (ve.get("vu_le") or 0) < 1800 else f"plus vus depuis {hm(ve.get('vu_le'))}", bool(ch) or ve is not None and t - (ve.get("vu_le") or 0) >= 1800, ve is None],
        ["verrou", "Verrous", "bloqueur éteint" if eteint else f"plus vus depuis {depuis}" if muet else f"{', '.join(NOMS[x] for x in laches)}" if laches else "à regarder" if casse or s.verrous.e["aveugle"] else "pas encore posés" if not m and not tenus else f"{NOMS[jamais[0]]} : pas encore fermé" if len(jamais) == 1 else f"{len(jamais)} pas encore fermés" if jamais else f"{len(flous)} pas contrôlé{'s' * (len(flous) > 1)}" if flous else "tous en place", bool(eteint or muet or laches or casse or s.verrous.e["aveugle"]), bool(flous or jamais or not m)],
        ["secours", "Secours", "feuille à refaire" if sans_feuille else "pas encore de coffre" if co is None else f"copie : {hm(co.get('dernier'))}" if vieux else f"copie de {hm(co['dernier'])} à l'abri", sans_feuille or vieux, co is None],
    ]
    # Ce qui prend la place des quatre lignes
    corps = None
    if sit == "demande":
        corps = [[i, *x] for i, x in enumerate([(FAMILLES[f][0].upper() + FAMILLES[f][1:], "30 minutes") for f in d0["familles"]] if d0["sorte"] == "lire" else [("Entrer et lire la maison", "3 heures, sans rien changer")] if d0["sorte"] == "ouvrir" else [decoupe(x) for x in lignes(d0)], 1)]
    elif sit == "session":
        corps = [["cle", f"{x['compte']}, {propre(x['quoi'], 40)}", f"n° {x['n']}, {OU[m.ou(x)]}, à {hm(x['le'])}"] for x in att]
    elif sit == "coupe":
        corps = [[i, n, x] for i, (n, x, _) in zip(("cle", "dehors", "pause"), s.bilan_coupe())] + [["maison", "La maison continue", "volets, chauffage, voix"]]
    tuile = {
        "ouvert": ("Il lit, il ne change rien", "Pour modifier, il te redemandera ton badge.", [["Refermer maintenant", "fermer", 1, 0]]),
        "demande": ("", "", [["Refuser, rien ne part", "refuser", 0, d0["n"] if d0 else 0]]),
        "session": ("C'est toi ?", "Pose ton badge, puis recommence.", [["Ce n'est pas moi", "chasser", 1, a0["n"] if a0 else 0]]),
        "change": ("C'était toi ?", "Oui : pose ton badge, « C'est moi »." , [["Voir", "f:chg", 0, 0], ["Pas moi", "pasmoi", 1, 0]]),
        "alerte": ("Bloque-le dans l'app Deco", "L'accès de Claude est fermé." if not g.ouvert() else "Claude a encore accès.", [["Voir", "f:intrus", 0, 0], ["C'est réglé", "regle", 1, 0]]),
        "verrou": ("Regarde de près", "Après une mise à jour, préviens Claude.", [["Voir", "f:verrou", 1, 0]]),
    }.get(sit)
    fi = frise(s, co, ve)
    f = s.verrous.e["v"]
    ver = lambda n: (f"plus vu depuis {depuis}", "ko") if muet else {"tient": (f[n]["dit"] or "fermé", "ok"), "lache": (f[n]["dit"] or "OUVERT", "ko") if n in laches else ("pas encore fermé", "")}.get(f.get(n, {}).get("etat"), ("pas encore contrôlé", "")) if n in f else ("pas encore contrôlé", "")
    nuit = (ve or {}).get("nuit_le")
    feuilles = {
        "intrus": ["Intrus", "Il n'a rien trouvé, mais il fouille ton réseau." if intrus else "Deux pièges sur ton Wi-Fi. Personne n'a de raison d'y toucher." if le else "Les deux pièges ne sont pas encore posés.", [
            *([["", [["Quand", hm(intrus["le"]), ""], ["Ce qu'il a touché", intrus["ou"], "ko"], ["Appareil", intrus["nom"], "ko"]]]] if intrus else []),
            ["Les pièges", [["Fausse vieille caméra", "en place" if le else "pas posée", "ok" if le else ""], ["Fausse maison", "en place" if le else "pas posée", "ok" if le else ""]]],
            ["La porte", [["Mots de passe faux, depuis le démarrage", "pas de nouvelles" if faux is None else str(faux) if faux else "aucun", "" if faux is None or faux else "ok"], ["Connexions qui attendent", str(len(att)) if att else "aucune" if frais else "pas de nouvelles", "ko" if att else "ok" if frais else ""]]]]],
        "chg": ["Changements", "Ce qui bouge dans Home Assistant sans que tu l'aies annoncé." if ve is not None else "Le veilleur n'est pas encore posé : je ne vois pas les modules changer.", [
            *([["", [[nomme(k), ("remis comme avant" if a.get("remis") else "retiré") if a["etat"] == "coupe" else "laissé en place", "ok" if a["etat"] == "coupe" else "ko"] for k, a in aff]]] if aff else []),
            ["", [["Modules et comptes", f"vus à {hm(ve.get('vu_le'))}", "ok"], ["Toute la maison", f"vérifiée {hm((ve.get('maison') or {}).get('le'))}" if nuit else "pas encore", "ok" if nuit else ""]] if ve is not None else [["Modules", "pas surveillés", ""]]],
            ["", [["Changement de compte annoncé", "en cours" if m and m.e["annonce"] > t else "aucun", ""]]]]],
        "verrou": ["Verrous", "Ce que tu as fermé, et si ça tient.", [
            ["", [["Nouvelles connexions et comptes", "pas posé" if not m else "ÉTEINT" if eteint else f"plus vu depuis {depuis}" if muet else "ne tient plus tout" if casse else "retenus", "" if not m else "ok" if frais and not casse else "ko"], *([NOMS[n], *ver(n)] for n in NOMS), ["Dernier contrôle", s.verrous.e["aveugle"] or hm(s.verrous.e["le"]), "ko" if s.verrous.e["aveugle"] else ""]]]]],
        "secours": ["Secours", "De quoi repartir si tout casse.", [["", [
            ["Dernière copie", "pas encore de coffre" if co is None else hm(co.get("dernier")), "" if co is None else "ko" if vieux else "ok"], ["Copies gardées", "aucune" if not co else str(co.get("copies", 0)), ""],
            ["Feuille de secours", "à refaire : badge, puis imprime" if sans_feuille else "prête, jamais servie", "ko" if sans_feuille else "ok"], ["Pi 4", *degres()]]]] + ([["À regarder", [[x, "", "ko"] for x in co["soucis"][:5]]]] if co and co.get("soucis") else [])],
        "journal": ["Journal", "Tout ce que j'ai vu et fait.", []],
    }
    return {"sit": sit, "titre": titre, "sous": sous, "a": hm(t), "frais": not muet, "fin": max(0, int(fin)), "demande": {"n": d0["n"], "reste": max(0, int(d0["lim"] - g.t()))} if d0 else None,
            "rangs": rangs, "corps": corps, "tuile": tuile, "feuilles": feuilles, "frise": fi, "n": len(dem) + len(att) + len(aff) + bool(intrus) + bool(eteint or casse or laches)}


def lignes(d):
    """Le texte de la demande est déjà écrit d'après les vrais gestes : on le recoupe, un geste par ligne."""
    l, k = [], 0
    for x in d["texte"].split("\n"):
        if x.startswith(f"{k + 1}. "):
            l.append(x.split(". ", 1)[1])
            k += 1
        elif l:
            l[-1] += "\n" + x
    return l


def decoupe(x):
    a, _, b = x.partition("\n")
    return a, " · ".join(y.strip() for y in b.split("\n") if y.strip()) or "rien de sensible"


FOND = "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CwAKJQAAAAAAAAQASqgqCoKgACAoAAAAAAAD/8QAFBABAAAAAAAAAAAAAAAAAAAAwP/aAAgBAQABBQIox//EABQRAQAAAAAAAAAAAAAAAAAAAKD/2gAIAQMBAT8BKN//xAAUEQEAAAAAAAAAAAAAAAAAAACg/9oACAECAQE/ASjf/8QAFBABAAAAAAAAAAAAAAAAAAAAwP/aAAgBAQAGPwIox//EABoQAQEAAgMAAAAAAAAAAAAAABEAEDBAoLD/2gAIAQEAAT8h9qUiIiIiIiIiIiIiIiIiI4JERERERERERERERERERERERERERGkwRERERERERERERERERERERERER17/AP/aAAwDAQACAAMAAAAQwwwwx1xBBBBH++Ce6WiaG6Ga2OOAAEIABBBBFd98iC+i6Wi6GmamOS+++888sM9995xAe6Wi6emm6amO+yyyyyyywxxBBFd8C6Giq66aOyOODHHGOOOOOMNd95hUi6WWWWWieiGxxxzzyy2+yyxhBdxUmqaKqqeie/NNNNNNPOOKOP8AeYXYWHltlhuluo8MMMcccc88sggh3YXZaKKmlonqg/ssssMcdTzvvssx3ZeXVJKnhvqgzznvvjDTTTzjnsszeXZaXBKFvggoTTTzjjjTTTysstj+ZeXYXIFPDjvcYTTzjjjSUcsspjm4XYXeBPPPvj/cZTTissccc8spjm8xXcQVPOMAox3cTTmssvfX7zjjm88wTTfKABHH+xcTSsrjiQQwwhhks8//AP32kTyCt+FmVqY5PH3/AP6yyy/PLT39BdhcFpdlgama3NBBGOayyPL3rXpVpdl5dkk6OmaPZx5yiGezPTr3Tr9Fl5go4aaGmbPxNNOymK3Lr3XHrrZZFWWWmnnnbdxMMKyuSKrXXXXjnnlpXXTbrr7YEwEMa2KmWXXXXXXXTdV7WHquUUkocwwyu2a/bXXXTLrrrpi6Wo0UUUEoAMC2CqrrfXXrvnnXXVh9B5VVVRpR1rXDrrrrXLrXXXbb5dhdg5ZZJ1BDD/Drrr3Lr3XLrrrEkYkwMko0b3P/AM2110y5126759x4uDJGDJBpshjj8z5552y751111122z92yLIKnsssr0755922y6666+51559103lqgjglq10222223115655w666663olvrity7122x54+114SZY221x4+hvutvj8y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"  # l'image de fond de l'accueil Maison (thème Frosted Glass, licence MIT), réduite
CSS = r"""@font-face{font-family:"Plex";font-weight:400;src:url(/ecran/p/ibm-plex-sans-latin-400-normal) format("woff2")}@font-face{font-family:"Plex";font-weight:500;src:url(/ecran/p/ibm-plex-sans-latin-500-normal) format("woff2")}@font-face{font-family:"Plex";font-weight:600;src:url(/ecran/p/ibm-plex-sans-latin-600-normal) format("woff2")}@font-face{font-family:"Plex Mono";font-weight:400;src:url(/ecran/p/ibm-plex-mono-latin-400-normal) format("woff2")}
:root{color-scheme:dark;--tx:#EDF1F4;--s:#A9B5C0;--g:#B5C0CA;--li:rgba(255,255,255,.12);--bo:rgba(127,221,235,.5);--bl:#7FDDEB;--vi:#CBA4F5;--or:#FFB877;--ve:#7FD6A0;--co:#FF8F80;--nu:#0E1318;--c:var(--bl)}
*{box-sizing:border-box;min-width:0;-webkit-tap-highlight-color:transparent}
html,body{margin:0;height:100%;overflow:hidden;overscroll-behavior:none;background:#07090F;color:var(--tx);font:16px/22px "Plex",-apple-system,system-ui,sans-serif}
body{display:flex;flex-direction:column;height:100dvh}
button{font:inherit;color:inherit;border:0;margin:0;padding:0;background:none;text-align:left;cursor:pointer}
button:focus-visible{outline:2px solid var(--tx);outline-offset:2px}
svg{display:block}p,h1,h2{margin:0}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
#ec{position:relative;flex:1;min-height:0;width:100%;max-width:430px;margin:0 auto;overflow:hidden;background:#0B0F17 url(data:image/jpeg;base64,@FOND@) center/cover no-repeat}
#v{position:absolute;inset:0;display:flex;flex-direction:column;padding:0 12px 12px}
.hd{flex:none;display:flex;align-items:center;gap:10px;padding:10px 4px 6px;min-height:46px}.hd b{font-size:18px;font-weight:600;flex:1}
.hd .jo{display:flex;align-items:center;gap:6px;height:28px;padding:0 10px;border-radius:14px;font-size:14px;color:var(--g);box-shadow:inset 0 0 0 1px var(--li)}.hd .jo::before{content:"";width:7px;height:7px;border-radius:4px;background:var(--ve)}.muet .hd .jo::before{background:var(--or)}
.calme{--c:var(--bl)}.ouvert{--c:var(--vi)}.demande,.change,.session,.verrou{--c:var(--or)}.alerte{--c:var(--co)}.coupe{--c:var(--tx)}.muet{--c:#8D9CAB}
.bo rect[style]{fill:var(--c);transition:fill .4s,opacity .4s}.bo .no{opacity:.17}.bo text{fill:var(--tx);font-family:"Plex",system-ui,sans-serif;text-anchor:middle}
.calme .bo rect[style]{--c:var(--k)}.calme .lt rect[style]{animation:ronde 7s linear infinite;animation-delay:calc(var(--i)*146ms - 7s)}@keyframes ronde{0%{opacity:1;fill:#fff}14%,100%{opacity:.82;fill:var(--c)}}
.alerte .lt rect[style]{animation:pu 1.3s ease-in-out infinite}@keyframes pu{50%{opacity:.35}}
h1{font-size:22px;line-height:26px;font-weight:600;letter-spacing:-.3px}
.ve{flex:0 1 auto;display:flex;flex-direction:column;overflow:hidden;padding:0 8px;border-radius:24px;background:linear-gradient(180deg,rgba(255,255,255,.075),rgba(255,255,255,.035));box-shadow:inset 0 0 0 1px rgba(255,255,255,.16)}
.dq{overflow:auto;flex:0 1 auto;scrollbar-width:none;padding:8px 0 4px;border-top:1px solid var(--li)}.dq.pl{-webkit-mask:linear-gradient(#000 calc(100% - 30px),transparent);mask:linear-gradient(#000 calc(100% - 30px),transparent)}
.r{display:flex;align-items:center;gap:11px;width:100%;min-height:46px;padding:4px 10px 4px 12px;margin-bottom:5px;border-radius:16px;background:rgba(255,255,255,.065)}
.r>svg{flex:none;color:var(--bl)}.r b{font-weight:600;flex:none}.r i{flex:1;font-style:normal;font-size:14px;color:var(--g);text-align:right;line-height:18px}.r .ch{color:var(--s);margin-left:-5px}
.r.w>svg:first-child,.r.w i{color:var(--c)}.calme .r.w,.ouvert .r.w,.coupe .r.w{--c:var(--or)}.r.z>svg:first-child{color:var(--s)}.r u{text-decoration:none;flex:none;width:28px;height:28px;border-radius:14px;display:grid;place-items:center;background:var(--c);color:var(--nu);font-weight:600;font-size:15px}
.r>span{flex:1}.r>span i,.r>span b{display:block;text-align:left;overflow-wrap:anywhere}.r.d2{min-height:54px}button.r:active{background:rgba(255,255,255,.13)}
.ca{flex:none;margin-top:10px;border-radius:24px;background:rgba(255,255,255,.06);box-shadow:inset 0 0 0 1px rgba(255,255,255,.13);padding:12px 14px}.ca h2{font-size:17px;font-weight:600}.ca p{font-size:14px;line-height:19px;color:var(--g)}
.ca div{display:flex;gap:8px;margin-top:10px}.ca button{flex:1;height:44px;border-radius:22px;text-align:center;font-weight:500;box-shadow:inset 0 0 0 1.5px var(--bo)}.ca .on{background:var(--bl);color:var(--nu);font-weight:600;box-shadow:none}.ca button:active{transform:scale(.96)}.ca button:disabled{opacity:.5}.ca.se{padding:0;background:none;box-shadow:none}.ca.se div{margin:0}
.lt{flex:none;display:flex;align-items:center;gap:14px;padding:12px 4px 12px 6px}.lt.dr{flex-direction:row-reverse;padding:12px 10px 12px 8px;gap:12px}.lt.dr>div{flex:1}.lt svg{width:104px;height:114px;flex:none}.lt #cpt{font-size:150px;transform:translateY(20px)}.lt p{font-size:15px;line-height:20px;color:var(--g);margin-top:3px}
.e2{font-size:14px;line-height:19px;font-weight:600;color:var(--s);padding:6px 4px 7px}
.fr{position:relative;display:flex;gap:10px;padding:0 4px 11px;font-size:15px}.fr em{flex:none;width:76px;font:400 13px/22px "Plex Mono",ui-monospace,monospace;color:var(--s)}.fr s{flex:none;width:12px;height:12px;border-radius:6px;margin-top:5px;background:var(--k,#5F6B76)}.fr:not(:last-child)::after{content:"";position:absolute;left:95.5px;top:20px;bottom:-3px;width:1px;background:rgba(169,194,220,.35)}.fr span{flex:1;overflow-wrap:anywhere}.fr small{display:block;font-size:14px;line-height:18px;color:var(--s)}
.tc{flex:none;touch-action:none;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}.tc>*{pointer-events:none}
.gb{border-radius:30px}.gb{position:relative}.gb .an{position:absolute;left:50%;top:50%;width:128px;height:128px;margin:-64px;transform:rotate(-90deg);opacity:0}.t .gb .an{opacity:1}.gb .an circle{fill:none;stroke:var(--co);stroke-width:6;stroke-linecap:round}.gb .an circle:first-child{stroke:rgba(255,255,255,.14)}.gb .an circle+circle{stroke-dasharray:402;stroke-dashoffset:402}.lt .ai{display:block;font-size:14px;line-height:18px;color:var(--s);margin-top:7px}.t .ai{color:var(--co)}
.pb{position:relative;width:44px;height:44px;margin:-4px 0;border-radius:22px;background:rgba(12,17,24,.85);box-shadow:inset 0 0 0 1px rgba(255,255,255,.2);display:grid;place-items:center}.pb .lo{width:42px;height:42px}
.pb .an{position:absolute;inset:-5px;width:54px;height:54px;transform:rotate(-90deg)}.pb .an circle{fill:none;stroke:var(--co);stroke-width:5;stroke-linecap:round;stroke-dasharray:214;stroke-dashoffset:214}.t .pb .an circle{stroke-dashoffset:0;transition:stroke-dashoffset 1.4s linear}
#fo{position:absolute;inset:0;background:#05070B;opacity:0;pointer-events:none;transition:opacity .25s;z-index:5}#fo.o{opacity:.62;pointer-events:auto}
#fe{position:absolute;left:0;right:0;bottom:0;max-height:92%;display:flex;flex-direction:column;border-radius:28px 28px 0 0;background:linear-gradient(180deg,#232C38,#151B25 60%);box-shadow:inset 0 1px 0 rgba(255,255,255,.18);z-index:6;transform-origin:50% 100%;visibility:hidden}#fe.o{visibility:visible;animation:lev .42s cubic-bezier(.2,.9,.3,1)}@keyframes lev{from{transform:perspective(1100px) rotateX(-60deg) translateY(40%);opacity:0}}
#fe .po{flex:none;height:22px;display:grid;place-items:center}#fe .po::before{content:"";width:40px;height:5px;border-radius:3px;background:#5F6B76}
#fs{overflow:auto;overscroll-behavior:contain;padding:2px 16px 22px;scrollbar-width:none}#fs h2{font-size:22px;line-height:28px;font-weight:600}#fs>p{color:var(--g);margin:3px 0 10px}#fs h3{margin:16px 4px 7px;font-size:15px;line-height:20px;font-weight:600;color:var(--s)}
.gr{border-radius:20px;background:rgba(255,255,255,.055);box-shadow:inset 0 0 0 1px rgba(255,255,255,.11)}.gr+.gr{margin-top:12px}.gr div{display:flex;align-items:center;gap:12px;padding:11px 14px;min-height:46px}.gr div+div{border-top:1px solid var(--li)}.gr span{flex:1}.gr em{font-style:normal;font-size:15px;color:var(--g);text-align:right;max-width:56%}.gr em:empty{display:none}.gr em.ok{color:var(--ve)}.gr em.ko{color:var(--or)}
#fs .fr{padding:0 4px 14px}
.dep .r,.dep .gr div,.dep .fr{transform-origin:50% 0;animation:dep .5s cubic-bezier(.2,1.2,.4,1) both;animation-delay:calc(var(--n,0)*55ms)}@keyframes dep{from{transform:perspective(900px) rotateX(-88deg);opacity:0}}
#mo{position:absolute;width:48px;height:48px;margin:-24px;z-index:8;pointer-events:none;opacity:0}#mo svg{width:100%;height:100%}
#to{position:absolute;left:12px;right:12px;top:8px;z-index:9;min-height:48px;border-radius:24px;background:var(--tx);color:var(--nu);font-weight:500;display:grid;place-items:center;padding:8px 18px;text-align:center;transform:translateY(-70px);opacity:0;transition:transform .4s cubic-bezier(.2,1.4,.4,1),opacity .2s;pointer-events:none}#to.o{transform:none;opacity:1}""".replace("@FOND@", FOND)
JS = r"""const LG={v:"M-113 -82L-126 -60L-137 -37L-148 -15L-158 9L-166 32L-173 56L-181 79L-188 103L-193 127L-197 150L-200 174L-202 198L-202 221L-201 244L-198 266L-194 288L-189 310L-182 330L-174 350L-164 369L-154 387L-141 404L-127 419L-112 433L-96 444L-78 454L-59 462L-40 467L-20 471L0 472L20 471L40 467L59 462L78 454L96 444L112 433L127 419L141 404L154 387L164 369L174 350L182 330L189 310L194 288L198 266L201 244L202 221L202 198L200 174L197 150L193 127L188 103L181 79L173 56L166 32L158 9L148 -15L137 -37L126 -60L113 -82L57 -47L68 -28L78 -8L88 12L96 32L103 53L109 74L112 95L114 115L115 136L115 156L114 175L111 194L108 212L104 228L99 244L94 259L88 273L81 285L74 297L67 307L59 315L52 323L44 329L37 334L30 339L24 342L18 345L12 347L6 348L0 348L-6 348L-12 347L-18 345L-24 342L-30 339L-37 334L-44 329L-52 323L-59 315L-67 307L-74 297L-81 285L-88 273L-94 259L-99 244L-104 228L-108 212L-111 194L-114 175L-115 156L-115 136L-114 115L-112 95L-109 74L-103 53L-96 32L-88 12L-78 -8L-68 -28L-57 -47Z",g:"M127 -57L115 -79L101 -100L87 -121L71 -141L55 -160L38 -178L22 -197L5 -214L-13 -231L-32 -246L-51 -260L-70 -273L-91 -285L-111 -296L-132 -305L-153 -312L-174 -318L-195 -323L-216 -326L-237 -327L-258 -326L-279 -324L-299 -320L-319 -314L-337 -305L-354 -294L-370 -282L-385 -268L-398 -253L-409 -236L-418 -218L-425 -199L-429 -180L-432 -160L-432 -139L-431 -119L-426 -99L-420 -80L-412 -60L-402 -42L-390 -24L-377 -7L-363 9L-347 24L-330 38L-311 52L-292 64L-272 76L-251 86L-229 95L-206 104L-183 111L-159 117L-135 122L-111 127L-86 132L-61 135L-36 138L-11 139L14 139L12 73L-10 73L-32 72L-54 70L-76 67L-97 63L-118 57L-138 50L-157 41L-175 32L-192 21L-208 11L-223 -0L-237 -12L-250 -24L-261 -36L-271 -48L-280 -61L-288 -73L-294 -84L-299 -96L-303 -107L-305 -117L-307 -126L-308 -135L-309 -143L-308 -150L-308 -157L-306 -163L-304 -169L-301 -174L-298 -179L-294 -183L-290 -188L-284 -192L-278 -196L-271 -199L-263 -203L-254 -206L-244 -209L-232 -211L-220 -212L-207 -213L-193 -212L-178 -211L-162 -208L-146 -204L-129 -199L-112 -193L-95 -186L-78 -177L-60 -167L-43 -156L-26 -144L-9 -131L6 -116L20 -99L34 -82L46 -64L58 -45L69 -26Z",d:"M-14 139L11 139L36 138L61 135L86 132L111 127L135 122L159 117L183 111L206 104L229 95L251 86L272 76L292 64L311 52L330 38L347 24L363 9L377 -7L390 -24L402 -42L412 -60L420 -80L426 -99L431 -119L432 -139L432 -160L429 -180L425 -199L418 -218L409 -236L398 -253L385 -268L370 -282L354 -294L337 -305L319 -314L299 -320L279 -324L258 -326L237 -327L216 -326L195 -323L174 -318L153 -312L132 -305L111 -296L91 -285L70 -273L51 -260L32 -246L13 -231L-5 -214L-22 -197L-38 -178L-55 -160L-71 -141L-87 -121L-101 -100L-115 -79L-127 -57L-69 -26L-58 -45L-46 -64L-34 -82L-20 -99L-6 -116L9 -131L26 -144L43 -156L60 -167L78 -177L95 -186L112 -193L129 -199L146 -204L162 -208L178 -211L193 -212L207 -213L220 -212L232 -211L244 -209L254 -206L263 -203L271 -199L278 -196L284 -192L290 -188L294 -183L298 -179L301 -174L304 -169L306 -163L308 -157L308 -150L309 -143L308 -135L307 -126L305 -117L303 -107L299 -96L294 -84L288 -73L280 -61L271 -48L261 -36L250 -24L237 -12L223 -0L208 11L192 21L175 32L157 41L138 50L118 57L97 63L76 67L54 70L32 72L10 73L-12 73Z"};
const $=i=>document.getElementById(i),NS='http://www.w3.org/2000/svg',rad=Math.PI/180,esc=x=>String(x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]);
const K={tx:'#EDF1F4',bl:'#7FDDEB',vi:'#CBA4F5',or:'#FFB877'};
// le bouclier en 48 petits traits
const BOU='M0 -322C78 -262 168 -238 262 -234Q290 -233 290 -206V-14C290 152 172 262 0 332C-172 262 -290 152 -290 -14V-206Q-290 -233 -262 -234C-168 -238 -78 -262 0 -322Z';
const PB=(d=>{const p=document.createElementNS(NS,'path');p.setAttribute('d',d);const L=p.getTotalLength(),o=[];for(let k=0;k<48;k++){const s=k*L/48,c=p.getPointAtLength(s),a=p.getPointAtLength((s+L-16)%L),b=p.getPointAtLength((s+16)%L);o.push([c.x,c.y,Math.atan2(b.y-a.y,b.x-a.x)/rad])}return o})(BOU);
const trait=(k,l,x)=>`<rect x="-13.5" y="${-l}" width="27" height="${l}" rx="9" ${x} transform="translate(${PB[k][0].toFixed(1)} ${PB[k][1].toFixed(1)}) rotate(${PB[k][2].toFixed(1)})"/>`;
const TRI=PB.map(q=>{const an=(Math.atan2(q[0],-q[1])/rad+360)%360,e=z=>Math.min(Math.abs(an-z),360-Math.abs(an-z));return K[[[319,'bl'],[78,'or'],[198,'vi']].sort((a,b)=>e(a[0])-e(b[0]))[0][1]]});
const BI={or:[388,-80],bl:[-263,-296],vi:[-124,376]};let no=0;
function trefle(k,y,nu){const P=d=>`<path d="${d}" fill="${K.tx}"/>`,id='m'+(++no);return`<g transform="translate(0 ${y}) scale(${k})"><mask id="${id}" maskUnits="userSpaceOnUse" x="-520" y="-520" width="1040" height="1100"><rect x="-520" y="-520" width="1040" height="1100" fill="#fff"/>${Object.values(BI).map(q=>`<circle cx="${q[0]}" cy="${q[1]}" r="119"/>`).join('')}</mask><g mask="url(#${id})">${P(LG.v)+P(LG.g)+P(LG.d)}</g>${Object.keys(BI).map(q=>`<circle cx="${BI[q][0]}" cy="${BI[q][1]}" r="95" fill="${nu?'#7F95AF':K[q]}"/>`).join('')}</g>`}
const logo=()=>`<svg viewBox="-512 -512 1024 1024" aria-hidden="true"><g transform="scale(1.07) translate(0 6)">${PB.map((_,k)=>trait(k,66,`fill="${TRI[k]}"`)).join('')}</g>${trefle(.49,-24)}</svg>`;
const I={intrus:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 1v4M12 19v4M1 12h4M19 12h4',chg:'M4 12a8 8 0 0 1 13.700-5.600L20 8.500M20 4v4.500h-4.500M20 12a8 8 0 0 1-13.700 5.600L4 15.500M4 20v-4.500h4.500',verrou:'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3M12 14.500v2',secours:'M4 5h16v14H4zM12 8.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7M12 12l2-2M7 19v2M17 19v2',ch:'M9 6l6 6-6 6',maison:'M4 11l8-7 8 7M6 9.500V20h12V9.500M10 20v-5h4v5',dehors:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18',pause:'M9 6v12M15 6v12',cle:'M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8M11 12l8-8M16 7l3 3'};
const ico=(k,n=24)=>`<svg ${k=='ch'?'class="ch" ':''}width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.900" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${I[k]}"/></svg>`;
// ---------- ce que dit SkyShield ; sans nouvelles de lui, rien ne s'affiche comme bon
const CO='@COUPE@',GR=CO.startsWith('grand');let V=null,S='',recu=0,t0=0,dit1='';
const DUR={ouvert:10800,demande:180},reste=()=>Math.max(0,(S=='demande'&&V.demande?V.demande.reste:V.fin)-(Date.now()-t0)/1000),part=()=>DUR[S]?reste()/DUR[S]:S=='coupe'||S=='muet'?0:1;
const SIGNE={change:'chg',session:'cle',verrou:'verrou'};
const dedans=()=>S=='calme'?trefle(.47,-22):S=='coupe'||S=='muet'?`<g opacity=".5">${trefle(.47,-22,1)}</g>`:S=='alerte'?'<path d="M0 -130V40M0 138v2" stroke="#EDF1F4" stroke-width="46" stroke-linecap="round"/>':SIGNE[S]?`<g transform="translate(-168 -190) scale(14)" fill="none" stroke="#EDF1F4" stroke-width="2.100" stroke-linecap="round" stroke-linejoin="round"><path d="${I[SIGNE[S]]}"/></g>`:'<text id="cpt" y="18" font-weight="600" letter-spacing="-4"></text>';
const grand=t=>`<svg class="bo" viewBox="-385 -420 770 850" role="img" aria-label="${esc(t)}">${PB.map((_,k)=>trait(k,70,`style="--i:${k};--k:${TRI[k]}"`)).join('')}<g class="ro">${PB.map((_,k)=>trait(k,92,'fill="#FF8A7A" opacity="0"')).join('')}</g>${dedans()}</svg>`;
const ligne=(r,n)=>`<button class="r${r[3]?' w':r[4]?' z':''}" style="--n:${n}" data-f="${r[0]}">${ico(r[0])}<b>${esc(r[1])}</b><i>${esc(r[2])}</i>${ico('ch',18)}</button>`;
const fixe=(x,n)=>`<div class="r d2" style="--n:${n}">${I[x[0]]?ico(x[0]):`<u>${esc(x[0])}</u>`}<span><b>${esc(x[1])}</b><i>${esc(x[2])}</i></span></div>`;
const COUL={ve:'var(--ve)',vi:'var(--vi)',or:'var(--or)',co:'var(--co)'};
const frise=l=>l.map((j,n)=>`<div class="fr" style="--n:${n}${COUL[j[3]]?`;--k:${COUL[j[3]]}`:''}"><em>${esc(j[0])}</em><s></s><span>${esc(j[1])}${j[2]?`<small>${esc(j[2])}</small>`:''}</span></div>`).join('');
const tuile=t=>t?`<section class="ca${t[0]?'':' se'}">${t[0]?`<h2>${esc(t[0])}</h2><p>${esc(t[1])}</p>`:''}<div>${t[2].map(b=>`<button class="${b[2]?'on':''}" data-a="${b[1]}" data-n="${b[3]}">${esc(b[0])}</button>`).join('')}</div></section>`:'';
function tic(){if(!V)return;const n=Math.ceil(part()*48-1e-6);document.querySelectorAll('#v .bo rect[style]').forEach((r,k)=>r.classList.toggle('no',k>=n));const r=reste(),c=$('cpt');if(c)c.textContent=S=='demande'?`${Math.floor(r/60)}:${String(Math.floor(r%60)).padStart(2,'0')}`:`${Math.floor(r/3600)} h ${String(Math.floor(r%3600/60)).padStart(2,'0')}`;
 if(Date.now()-recu>15000&&S!='muet'&&dit1)dessine({...V,sit:'muet',titre:'SkyShield ne répond pas',sous:`Depuis ${V.a}. Es-tu sur le Wi-Fi de la maison ?`,frais:false,corps:null,tuile:null,n:0,rangs:V.rangs.map(x=>[x[0],x[1],`à ${V.a} : ${x[2]}`,0,1])},1)}
function dessine(v,anime){V=v;S=v.sit;const e=$('v'),d=e.querySelector('.dq'),y=d?d.scrollTop:0;e.className=S+(anime?' dep':'');
 e.innerHTML=`<div class="hd">${CO=='gauche'?petit():''}<b>SkyShield</b><button class="jo" data-f="journal" aria-label="Ouvrir le journal">${v.frais?'à jour, '+v.a:'pas à jour'}${ico('ch',16)}</button>${CO=='droite'?petit():''}</div><div class="ve"><div class="lt${CO=='grand-droite'?' dr':''}">${GR?`<button class="tc gb" aria-label="${esc(v.titre)}. Tenir pour tout couper">${grand(v.titre)}<svg class="an" viewBox="0 0 136 136"><circle cx="68" cy="68" r="64"/><circle cx="68" cy="68" r="64"/></svg></button>`:grand(v.titre)}<div><h1>${esc(v.titre)}</h1><p>${esc(v.sous)}</p>${GR&&!v.tuile?'<small class="ai"></small>':''}</div></div><div class="dq">${v.corps?v.corps.map(fixe).join(''):v.rangs.slice().sort((a,b)=>!!b[3]-!!a[3]).map(ligne).join('')}${v.corps&&S!='session'||!v.frise.length?'':`<p class="e2">Derniers événements</p>${frise(v.frise.slice(0,8))}`}</div></div>${tuile(v.tuile)}`;
 const q=e.querySelector('.dq'),f=()=>q.classList.toggle('pl',q.scrollHeight-q.scrollTop-q.clientHeight>6);q.onscroll=f;q.scrollTop=anime?0:y;f();if(!th)aide();tic()}
// où tenir pour tout couper : « grand-droite » ou « grand » (le bouclier de la liste, à droite ou à gauche du texte), « gauche » ou « droite » (un petit, en haut)
const petit=()=>`<button class="tc pb" aria-label="Tenir pour tout couper"><svg class="an" viewBox="0 0 74 74"><circle cx="37" cy="37" r="34"/></svg><span class="lo">${logo()}</span></button>`;
const mot=x=>{const a=document.querySelector('#v .ai'),b=document.querySelector('.hd b');if(a)a.textContent=x||(S=='coupe'?'':'Tiens-le pour tout couper');else b.textContent=x||'SkyShield'};
const aide=()=>mot('');
function prend1(v){recu=t0=Date.now();const c=JSON.stringify([v.sit,v.titre,v.sous,v.rangs,v.corps,v.tuile,v.frise.slice(0,8),v.n,v.frais,v.demande&&v.demande.n]),neuf=!V||v.sit!=V.sit||V.titre=='SkyShield ne répond pas';if(c!=dit1||neuf){dit1=c;dessine(v,neuf)}else{V=v;const b=document.querySelector('.hd .jo');b.firstChild.textContent=v.frais?'à jour, '+v.a:'pas à jour';tic()}}
let perdu=0;async function demande(){if(!document.hidden)try{const r=await fetch('/ecran/etat',{cache:'no-store'});if(r.status==404){if(++perdu>4)location.reload()}else if(r.ok){perdu=0;prend1(await r.json())}}catch(e){}setTimeout(demande,3000)}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)fetch('/ecran/etat',{cache:'no-store'}).then(r=>r.ok&&r.json()).then(j=>j&&prend1(j)).catch(()=>{})});
let tt;function dit(x){$('to').textContent=x;$('to').classList.add('o');clearTimeout(tt);tt=setTimeout(()=>$('to').classList.remove('o'),4200)}
async function geste(g,n,b){if(b)b.disabled=true;try{const r=await(await fetch('/ecran/geste',{method:'POST',headers:{'Content-Type':'application/json','X-SkyShield':'1'},body:JSON.stringify({geste:g,n:n||0})})).json();prend1(r.vue);dit(r.texte)}catch(e){dit('SkyShield ne répond pas : rien n\u2019est fait.')}if(b)b.disabled=false}
// ---------- les feuilles ; tout ce qui se ferme se replie en petit logo, comme dans SkyOS
const fe=$('fe'),fo=$('fo'),calmeMvt=matchMedia('(prefers-reduced-motion:reduce)').matches;let ret=null,ouv=false;
function ouvre(k,b){if(!V)return;const f=V.feuilles[k];let n=0;$('fs').innerHTML=`<h2>${esc(f[0])}</h2><p>${esc(f[1])}</p>${k=='journal'?frise(V.frise)||'<p>Rien encore.</p>':f[2].map(g=>`${g[0]?`<h3>${esc(g[0])}</h3>`:''}<div class="gr">${g[1].map(x=>`<div style="--n:${n++}"><span>${esc(x[0])}</span><em class="${x[2]}">${esc(x[1])}</em></div>`).join('')}</div>`).join('')}`;$('fs').scrollTop=0;ret=b;ouv=true;fe.getAnimations().forEach(a=>a.cancel());fe.style.transform='';fe.className='o dep';fo.className='o';fo.style.opacity='';fe.focus({preventScroll:true})}
function ferme(){if(!ouv)return;ouv=false;fo.className='';fo.style.opacity='';const y=fe.style.transform,H=fe.offsetHeight,E=$('ec').clientHeight,dy=parseFloat((y.match(/translateY\(([\d.]+)/)||[])[1]||0),cy=Math.min(E-60,E-H/2+dy);
 const range=()=>{fe.className='';fe.style.transform='';if(ret&&ret.isConnected)ret.focus({preventScroll:true})};if(calmeMvt)return range();
 const a=fe.animate([{transform:y||'none',opacity:1,borderRadius:'28px'},{transform:`translateY(${cy-(E-H/2)}px) scale(${52/fe.offsetWidth},${52/H})`,opacity:0,borderRadius:'50%'}],{duration:330,easing:'cubic-bezier(.5,0,.3,1)'});fe.style.transformOrigin='50% 50%';a.onfinish=a.oncancel=()=>{fe.style.transformOrigin='';if(!ouv)range()};
 const m=$('mo');m.innerHTML=logo();m.style.left='50%';m.style.top=cy+'px';m.animate([{opacity:0,transform:'scale(2.2) perspective(300px) rotateY(0)'},{opacity:1,transform:'scale(1) perspective(300px) rotateY(180deg)',offset:.5},{opacity:0,transform:'scale(.5) perspective(300px) rotateY(360deg)'}],{duration:640,delay:120})}
let y0=null,dy=0;const prend=y=>{y0=y;dy=0},suit=(y,e)=>{if(y0===null)return;const n=y-y0;if(dy>0||(n>0&&$('fs').scrollTop<=0)){if(e.cancelable)e.preventDefault();dy=Math.max(0,n);fe.style.transform=`translateY(${dy}px)`;fo.style.opacity=.62*Math.max(0,1-dy/fe.offsetHeight)}else if(n<0&&dy<=0)y0=y},lache=()=>{if(y0===null)return;y0=null;if(dy>80)ferme();else if(dy){fe.animate([{transform:fe.style.transform},{transform:'none'}],{duration:180,easing:'ease-out'});fe.style.transform=fo.style.opacity=''}dy=0};
fe.addEventListener('touchstart',e=>prend(e.touches[0].clientY),{passive:true});fe.addEventListener('touchmove',e=>suit(e.touches[0].clientY,e),{passive:false});fe.addEventListener('touchend',lache);fe.addEventListener('touchcancel',lache);
fe.addEventListener('mousedown',e=>prend(e.clientY));addEventListener('mousemove',e=>{if(e.buttons)suit(e.clientY,e)});addEventListener('mouseup',lache);fo.addEventListener('click',ferme);
// Chrome recharge la page quand on tire vers le bas : on l'en empêche hors des listes
$('ec').addEventListener('touchmove',e=>{if(!e.target.closest('.dq,#fe')&&e.cancelable)e.preventDefault()},{passive:false});
// ---------- tenir le bouclier : tout couper
let th=null,td=0;const ec=$('ec'),tc=e=>e.target.closest&&e.target.closest('.tc'),TENIR=1400;
// Trait par trait, à la main et pas en CSS : sur l'iPhone, un dessin déjà animé ne changeait pas de couleur. L'anneau tourne autour et se remplit en même temps, comme sur l'ancien bouton (Kevin, 01/01, 23h05 : « c'est hyper visuel »).
const plein=p=>{const g=document.querySelector('#v .gb');if(!g)return;const n=Math.ceil(p*48);g.querySelectorAll('.ro rect').forEach((r,k)=>r.setAttribute('opacity',k<n?1:0));g.querySelector('.an circle+circle').style.strokeDashoffset=402*(1-p)};
const avance=()=>{if(!th)return;plein(Math.min(1,(performance.now()-td)/TENIR));requestAnimationFrame(avance)};
const tient=()=>{if(th||!V)return;if(S=='coupe'){mot('Ton badge, et tout repart');return setTimeout(aide,2500)}ec.classList.add('t');mot('Tiens encore…');td=performance.now();th=setTimeout(()=>{th=null;plein(1);ec.classList.remove('t');ferme();geste('couper').then(()=>{plein(0);aide()})},TENIR);avance()},lacheLg=()=>{if(!th)return;clearTimeout(th);th=null;plein(0);ec.classList.remove('t');mot('Lâché trop tôt');setTimeout(()=>{if(!th)aide()},1600)};
ec.addEventListener('touchstart',e=>{if(tc(e)){if(e.cancelable)e.preventDefault();tient()}},{passive:false});ec.addEventListener('pointerdown',e=>{if(tc(e))tient()});for(const x of['pointerup','pointercancel','touchend','touchcancel','blur'])addEventListener(x,lacheLg);ec.addEventListener('contextmenu',e=>{if(tc(e))e.preventDefault()});
ec.addEventListener('keydown',e=>{if(tc(e)&&(e.key==' '||e.key=='Enter')&&!e.repeat){e.preventDefault();tient()}});ec.addEventListener('keyup',e=>{if(tc(e))lacheLg()});
document.addEventListener('click',e=>{const t=e.target.closest('[data-f],[data-a]');if(!t)return;const q=t.dataset;if(q.f)ouvre(q.f,t);else if(q.a.startsWith('f:'))ouvre(q.a.slice(2),t);else geste(q.a,+q.n,t)});
addEventListener('keydown',e=>{if(e.key=='Escape')ferme()});
setInterval(tic,1000);demande();"""
COUPE = "grand-droite"  # choisi par Kevin le 01/01/2027, 23h02 : « le grand à droite »
JS = JS.replace("@COUPE@", COUPE)
PAGE = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#07090F"><title>SkyShield</title><style>{CSS}</style></head><body>
<div id="ec"><main id="v"></main>
<div id="fo"></div><section id="fe" role="dialog" aria-modal="true" aria-label="Détail" tabindex="-1"><div class="po"></div><div id="fs"></div></section><div id="mo"></div><div id="to" role="status"></div></div><script>{JS}</script></body></html>"""
CSP = f"default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src 'self'; script-src 'sha256-{base64.b64encode(hashlib.sha256(JS.encode()).digest()).decode()}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
