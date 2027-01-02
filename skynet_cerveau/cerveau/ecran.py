"""0.64.0 — ce que la tête montre : les tuiles, la page de chaque sujet, l'échange, et ce que ses doigts y font.

Le téléphone dessine, rien d'autre : tout ce qui est à l'écran sort de la base, dans un seul format (sujets, éléments, échanges).
Ses gestes arrivent par le canal des demandes, « §tete {…} ». Ce qui touche la maison devient un lot : la porte l'écrit après son appui.
Tête éteinte : ce fichier ne publie rien et ne fait rien. Aucun nom du foyer ici."""
import datetime as dt
import json
import re
import traceback
import urllib.parse

from savoir import plat
from socle import entrer
from socle.agi import Agi
from socle.base import DIT
from socle.esprit import FICHE, modeles
from socle.guetter import Guetteur
from socle.moment import Moment
from socle.sources import UNITES, cle, dire_quantite
from socle.sujet import TETES

TUILES, PAGES = "sensor.skynet_cerveau_tete", "sensor.skynet_cerveau_pages"
TAILLE = 14800
JOURS_MAIL = 14          # un mail reste « arrivé » deux semaines dans son sujet
DERNIERS = 5             # échanges montrés dans une page qui n'est pas ouverte
FIL = (25, 14, 8, 4, 2)  # 0.65.0 : la page ouverte a toute sa conversation, autant que la place le permet ; les plus anciens viennent en remontant
PREPARE_MAX = 12         # ce que Claude prépare par jour sans qu'il parle (une réponse guettée est arrivée…)
ENTRAINES = {"mode invité": "invite", "robot du bas": "robot"}
_QTE = re.compile(r"^(.*?)[\s:,]*(?:×\s*)?(\d+(?:[.,]\d+)?)\s*(kg|g|l|cl|ml|paquets?|bocal|bocaux|bo[iî]tes?|pots?|)\s*$", re.I)
_MAG = {"drive": "drive", "intermarche": "drive", "biocoop": "biocoop"}
_BOITE = r"(?:paquets?|bocal|bocaux|bo[iî]tes?|pots?|flacons?|bouteilles?|sachets?|barquettes?|briques?|packs?|plaquettes?|tubes?|filets?|bottes?|lots?)"
_AVANT = re.compile(r"^(\d+(?:[.,]\d+)?)\s*(kg|g|cl|ml|l)?\s+(?:(" + _BOITE + r")\s+)?(?:de\s+|d['’]\s*)?(\D.*)$", re.I)
GARDER = "Garde-le, c'est tout"
PIECES = 12              # au-delà, un nombre compte des pièces (32 tortillas), pas des paquets


def vers_ligne(x):
    """« Pâtes | 500 g | biocoop | 2,10 », « Pâtes 500 g (Biocoop) » ou « Drive : 1,2 kg de poulet » → un article, sa quantité, son magasin. Un nombre seul compte des paquets."""
    t = re.sub(r"\s+", " ", re.sub(r"https?://\S+", "", str(x or ""))).strip(" -•·")
    if "|" in t:
        C = [y.strip() for y in t.split("|")] + ["", "", ""]
        r = vers_ligne(f"{C[0]} {C[1]}" if re.match(r"×?\s*\d", C[1]) else C[0])
        m, p = _MAG.get(plat(C[2]), ""), re.search(r"\d+(?:[.,]\d+)?", C[3])
        return {k: v for k, v in dict(r, ou=m or r["ou"], prix=float(p[0].replace(",", ".")) if p else None).items() if v is not None}
    m = re.match(r"^(drive|intermarch[ée]|biocoop)\s*:\s*(.+)$", t, re.I)
    if m:  # 0.66.0 : le magasin devant n'est pas le nom de l'article
        return dict(vers_ligne(m[2]), ou=_MAG[plat(m[1])])
    ou = "biocoop" if re.search(r"\bbiocoop\b", t, re.I) else ""
    for _ in range(2):  # le magasin et le prix, dans un ordre ou dans l'autre
        t = re.sub(r"\s*[(,]?\s*(?:au |à |chez )?\b(?:drive|biocoop)\)?\s*$", "", t, flags=re.I)
        t = re.sub(r"[,;]?\s*(?:≈|environ)?\s*\d+(?:[.,]\d+)?\s*€\s*$", "", t).strip()
    m = _AVANT.match(t)
    if m:
        nom, q, u = m[4].strip(" :,"), float(m[1].replace(",", ".")), (m[2] or "").lower()
        nom = nom[:1].upper() + nom[1:]
        if u:
            k = {"kg": ("g", 1000), "g": ("g", 1), "l": ("ml", 1000), "cl": ("ml", 10), "ml": ("ml", 1)}[u]
            return {"titre": nom, "ou": ou, "quantite": round(q * k[1], 3), "unite": k[0]}
        if q > 99:
            return {"titre": t[:1].upper() + t[1:], "nombre": 1, "ou": ou}
        return {"titre": nom, "ou": ou, "nombre": max(1, int(q))} if m[3] or q <= PIECES else {"titre": nom, "ou": ou, "quantite": q, "unite": "pièces"}
    m = _QTE.match(t)
    if not m:
        return {"titre": t[:1].upper() + t[1:], "nombre": 1, "ou": ou}
    nom, q, u = m[1].strip(" :,"), float(m[2].replace(",", ".")), m[3].lower()
    if not nom:
        return {"titre": t[:1].upper() + t[1:], "nombre": 1, "ou": ou}
    r = {"titre": nom[:1].upper() + nom[1:], "ou": ou}
    if u in ("kg", "g", "l", "cl", "ml"):
        k = {"kg": ("g", 1000), "g": ("g", 1), "l": ("ml", 1000), "cl": ("ml", 10), "ml": ("ml", 1)}[u]
        return dict(r, quantite=q * k[1], unite=k[0])
    if q > 99:  # une référence ou une année, pas un nombre de paquets
        return {"titre": t[:1].upper() + t[1:], "nombre": 1, "ou": ou}
    return dict(r, nombre=max(1, int(q)))


def detail(t, n=160):
    """La note d'une chose, sans ses adresses ni ce que la maison y écrit pour elle-même ; jamais coupée au milieu d'un mot."""
    t = re.sub(r"\s*:?\s*https?://\S+", "", t)
    t = re.sub(r"(?:^|(?<=[\n.·]))\s*(?:(?:propos|li|prépar|ajout)é par (?:skynet|skyos)\.?|dicté à la voix\s*:\s*«[^»]*»\.?)", "", t, flags=re.I).strip(" .·\n") if re.search(r"par (?:skynet|skyos)|dicté à la voix", t, re.I) else t.strip()
    return t if len(t) <= n else re.sub(r"\s+\S*$", "", t[:n]).rstrip(" ,;:") + "…"


class Ecran:
    def __init__(self, pont):
        self.p, self.c, self.o, self.d = pont, pont.c, pont.o, pont.d
        self.s, self.e = pont.s, pont.e
        self.b, self.lots = self.s.base, self.s.lots
        self.moment = Moment(self.b, self.e.s, lambda: self.s.savoirs.tournee("D"))
        self.guetteur = Guetteur(self.b, self.e.s)
        self.agi = Agi(self)  # 0.74.0 : un achat peut répondre à un rappel
        self.sig, self.t_entrer, self.sig_e, self.sales, self.mains = {}, 0.0, "", True, []
        self.e.rangees = self.rangees
        self.encours = {}  # une chose dite dans un sujet, le temps que la réponse arrive : {sujet: {q, id, le}}

    def actif(self):
        return self.p.tete_actif()

    def n(self):
        return self.o.maintenant(self.c.tz)

    # ------------------------------------------------------------ chaque tour du pont (0,4 s) : léger tant que rien ne bouge
    def tour(self, horloge):
        if not self.actif():
            if self.d.get("tete_montree"):
                self.d["tete_montree"] = False
                self.p._sauver()
                self.effacer()
            return
        if horloge - self.t_entrer >= 20:
            self.t_entrer = horloge
            self.sales = self.sales or bool(self.lots.ouverts(("pret",)))  # 0.66.0 : un lot que rien n'écrit redevient une question
            try:
                self.entrer()
                self.guetter()
                self.agi.tour()
                self.redresser()
                self.rejoindre()
                self.refermer()
            except Exception as ex:
                self.o.log("écran : ce qui est prêt n'est pas entré :", type(ex).__name__, ex)
                traceback.print_exc()
        self.publier()

    def redresser(self):
        """0.65.1 : des modèles rangés à tort en liste de courses redeviennent un choix, sans quantité ni magasin inventés.
        Un seul modèle, déjà noté à acheter dans le même sujet : il a choisi, il n'y a plus rien à lui demander."""
        with self.p.v:
            for c in self.b.choses("prete"):
                p, L = c["plus"], c["plus"].get("lignes") or []
                if p.get("genre") == "liste" and L and any(re.match(r"(?:drive|biocoop)\s*:", str(w.get("t")), re.I) for w in p.get("W") or []):  # 0.66.0 : lue de travers, elle se relit
                    p = {k: v for k, v in p.items() if k != "W"}
                if p.get("genre") == "liste" and p.get("choisi"):
                    r = self.revenue(c)
                    p = {k: v for k, v in r.items() if k in p or k == "range"} if r else p
                if modeles(p):
                    p = dict({k: v for k, v in p.items() if k != "W"}, genre="choix")
                if p.get("genre") == "choix" and len(L) == 1 and not p.get("choisi"):
                    t, mots = self.e.s.tete(c["id"]), set(plat(str(L[0]).split(" · ")[0]).split())
                    if t and len(mots) > 2 and any(x["sorte"] == "achat" and x["ou"] == "decide" and mots <= set(plat(x["titre"]).split()) for x in self.e.s.morceaux(t["id"])):
                        p = dict(p, choisi=str(L[0]).split(" · ")[0][:120])
                if p is not c["plus"]:
                    self.b.poser({"id": c["id"], "plus": p}, note=False)
                    self.sales = True

    def revenue(self, c):
        """0.66.0 : une liste ajoutée puis retirée de ses courses, par « Annuler », en le disant ou dans Bring, est de nouveau prête. → ce qu'elle devient, ou None."""
        L = self.lots.lire(c["plus"].get("lot") or "") or self.lots.lire((self.b.un("SELECT id FROM lot WHERE demande=? ORDER BY cree DESC LIMIT 1", c["titre"]) or {"id": ""})["id"])
        if not L or L["etat"] in ("pret", "en_cours"):
            return None
        A = [g for g in L["gestes"] if g["verbe"] == "ajouter" and g.get("sorte") == "article" and g["garde"]]
        parti = lambda g: g["etat"] == "defait" or (self.b.chose(self.lots._id_de(L, f"n:{g['n']}") or "") or {}).get("etat") == "retire"
        if L["etat"] in ("abandonne", "perime", "annule") or A and all(parti(g) for g in A):
            return dict({k: v for k, v in c["plus"].items() if k not in ("choisi", "vu", "lot")}, range=self.n().isoformat(timespec="minutes"))  # il vient de dire « pas maintenant » : prête dans son sujet, sans tuile avant la veille
        return None

    def effacer(self):
        for k in (TUILES, PAGES):
            self.c.ha.publier(k, "off", {"friendly_name": "SkyOS · " + ("tuiles" if k == TUILES else "pages"), "icon": "mdi:head-lightbulb-outline", "actif": False})
        self.sig = {}

    # ------------------------------------------------------------ ce que les autres morceaux ont préparé entre dans les sujets
    def entrer(self):
        c, n = self.c, self.n()
        copie = lambda x: json.loads(json.dumps(x, ensure_ascii=False, default=str))
        M = c.missions
        with M.verrou:
            L = copie(list(M.d["missions"].values()))
        liens = copie({u: {"mid": v.get("mid")} for u, v in c.prepares.d["liens"].items() if v.get("mid") and not v.get("parti_le")})
        A = copie(c.affaires.ouvertes())
        R = copie([v for v in c.reponses.d["reponses"].values()])
        with c.recettes.verrou:
            S = copie(c.recettes.d.get("semaine") or {})
        montrer = self._recettes_a_montrer(S, n)
        T = self.s.savoirs.tournee("D") or {}
        avant = T.get("limite") if montrer and T.get("limite") and T["limite"][:16] > n.isoformat()[:16] else None
        reports = dict(getattr(c.prepares, "reports", {}) or {})
        sig = json.dumps([[(m.get("id"), m.get("statut"), m.get("prete_le"), m.get("choix"), bool(m.get("mail")), (m.get("pause") or {}).get("jusqu")) for m in L], liens, [(a.get("id"), a.get("maj_le")) for a in A], [(v.get("id"), v.get("le"), bool(v.get("ferme"))) for v in R],
                          [S.get(k) for k in ("id", "statut", "gardees", "refusees", "attentes", "prete_le")], [p.get("titre") for p in S.get("propositions") or []], montrer, avant, reports, self.p.sigs.get("mails_e")], default=str)
        if sig == self.sig_e:
            return
        self.sig_e = sig
        dep = (n - dt.timedelta(days=30)).isoformat()
        with self.p.v:
            entrer.missions(self.b, [m for m in L if str(m.get("prete_le") or m.get("le") or "") >= dep], liens, self.d.get("missions_de"))
            entrer.finies(self.b, L)
            entrer.affaires(self.b, A)
            entrer.reponses(self.b, R)
            entrer.recettes(self.b, S, montrer, avant)
            entrer.reports(self.b, reports)
            vieux = (n - dt.timedelta(days=10)).isoformat()
            for m in L:  # trouvé il y a longtemps, sans suite : dans le sujet, plus sur l'accueil
                x = self.b.par_ref("entrer", "m/" + str(m.get("id")))
                if x and str(m.get("prete_le") or m.get("le") or "") < vieux and not x["plus"].get("vu") and not x["debut"]:
                    self.b.poser({"id": x["id"], "plus": dict(x["plus"], vu="9")}, note=False)
        self.sales = True

    def _recettes_a_montrer(self, S, n):
        """Le jour où il passe sa commande, dès l'heure où il s'y met, ou deux jours s'il les a demandées ; jamais une fois la commande passée ni l'idée gardée."""
        if S.get("statut") != "prete" or not S.get("propositions"):
            return False
        q = (S.get("pause") or {}).get("jusqu") or ""
        if q > n.isoformat()[:16]:
            return False
        d = str(S.get("demande") or "")
        if d and (n - dt.datetime.fromisoformat(d)).total_seconds() < 48 * 3600:
            return True
        if S.get("gardees") or (n - dt.datetime.fromisoformat(S["le"])).days >= 6:
            return False
        try:
            if self.c.recettes.commande_passee(n):
                return False
        except Exception:
            return False
        T = self.s.savoirs.tournee("D") or {}
        if T.get("debut"):  # 0.70.0 : prêtes avant, montrées quand il fait le tour de ses besoins
            return not T.get("en_cours") and T["debut"][:16] <= n.isoformat()[:16] <= T["limite"][:16]
        return n.weekday() == 4 and n.hour >= 12

    # ------------------------------------------------------------ ce qu'il guette est arrivé
    def guetter(self):
        n = self.n()
        with self.p.v:
            L = self.guetteur.tour()
            attend = [x for x in self.d.get("a_preparer") or []] + [{"prete": x["prete"], "sujet": x["sujet"], "quoi": x["quoi"], "alors": x["guet"]["plus"].get("alors") or "", "titre": x["guet"]["titre"], "mail": x["chose"], "le": n.isoformat(timespec="seconds")} for x in L]
            jour = self.d.get("prepares") or {}
            jour = jour if jour.get("j") == n.date().isoformat() else {"j": n.date().isoformat(), "n": 0}
            reste, go = [], []
            for x in attend:
                age = (n - dt.datetime.fromisoformat(x["le"])).total_seconds()
                if x.get("mail") and age < 240:
                    reste.append(x)  # la réponse d'avance se prépare peut-être déjà : elle passe d'abord
                elif x.get("mail") and any(z["ref"].startswith("rp/") and z["etat"] == "valide" for z in self.b.lies(x["mail"], sens="de") + (self.b.lies(x["sujet"], "dans", "de") if x["sujet"] else []) if z["sorte"] == "prete" and z["plus"].get("mail", {}).get("ref") == (self.b.chose(x["mail"]) or {}).get("ref")):
                    continue
                elif x["sujet"] and jour["n"] < PREPARE_MAX and age < 86400:
                    jour["n"] += 1
                    go.append(x)
            if L or go or reste != (self.d.get("a_preparer") or []):
                self.d["a_preparer"], self.d["prepares"] = reste, jour
                self.p._sauver()
                self.sales = True
        for x in go:
            self.p.a_faire.append(lambda x=x: self.preparer(x))

    def preparer(self, x):
        """Ce qui était attendu est là : Claude prépare la suite. Il ne décide rien, il n'écrit rien : seulement ce qui se relit et se valide."""
        n, op = self.n(), self.c.opts
        dit = f"(Ce n'est pas lui qui parle, il ne lit pas ta réponse. Ce que tu guettais, « {x['titre']} », est arrivé : {x['quoi']}. Tu devais alors : {x['alors'] or 'lui en parler'}. Prépare dans « pret » ce qu'il aura à relire ou à valider, avec sa « question » ; aucun geste, aucune question.)"
        tete, _, compte = self.p._tete(n, op.get("modele_liens") or op.get("modele_questions") or "claude-sonnet-5-6", op.get("effort_liens") or "medium", self.p._etape, "sujet", "guet")
        try:
            with self.p.v:
                s = self.b.chose(x["sujet"])
                if not s:
                    return
                self.p.moment = self.p._instant(None, None)
                D, vue = self.e.dossier(dit, s, s["id"])
                o = tete(self.e.consigne(), D, dit, __import__("socle.esprit", fromlist=["SCHEMA"]).SCHEMA, vue)
                P = [p for p in o.get("pret") or [] if p.get("lignes")]
                if P:
                    self.e.garder({"pret": P}, s, neuf=True)
                    i = self.b.chose(x["prete"])
                    if i:
                        self.b.poser({"id": i["id"], "plus": dict(i["plus"], vu="9")})
                self.sales = True
            self.o.log(f"guet : arrivé, {len(P)} chose(s) préparée(s), {round(self.c.dep.eur(compte['eur']), 3)} €")
        except Exception as ex:
            self.o.log("guet : arrivé, rien de préparé :", type(ex).__name__, ex)

    # ------------------------------------------------------------ une chose, telle que l'écran la dessine
    def rangees(self, c):
        """La liste à valider, article par article, avec le magasin et le prix que la maison connaît."""
        p = c["plus"]
        if p.get("W"):
            return p["W"]
        G = [dict({k: v for k, v in vers_ligne(x).items() if v}, verbe="ajouter", sorte="article") for x in p.get("lignes") or []]
        dits = [g.get("prix") for g in G]
        if not G:
            return []
        i = self.lots.preparer("Liste prête : " + c["titre"], G)
        try:
            V = self.lots.vue(i)["lignes"]
        finally:
            self.lots.abandonner(i, "skynet")
        W = []
        for g, dit in zip(V, dits):
            w = {"t": g.get("t"), "m": g.get("m") or "D"}
            if g.get("qq") is not None:
                w.update(q=g["qq"], u=g.get("qu") or "")
            else:
                w["n"] = g.get("qn") or 1
            self.tarif(w, dit)
            a = " ".join(x for x in g.get("a") or [] if isinstance(x, str)) or (g.get("r") if g.get("e") in ("deja", "bloque") else "")
            if a:
                w["a"] = a[:120]
            if g.get("e") == "deja":
                w["off"] = 1
            W.append(w)
        self.b.poser({"id": c["id"], "plus": dict(p, W=W)}, note=False)
        return W

    def tarif(self, w, dit=None):
        """Le prix de cette ligne dans chaque magasin : relevé si la maison le connaît, sinon l'estimation de Claude, dite comme telle."""
        for k in ("pD", "pB", "r"):
            w.pop(k, None)
        for o in "DB":
            x = self.s.savoirs.prix(w["t"], w.get("q", w.get("n")), w.get("u"), o, dit if o == w.get("m", "D") else None)
            if x["prix"] is not None:
                w["p" + o] = x["prix"]
                if x["nature"] == "releve":
                    w["r"] = w.get("r", "") + o

    def element(self, c, plein=False):
        p, q = c["plus"], lambda s: str(s or "")[:16]
        x = {"r": c["id"], "s": c["sorte"], "ou": c.get("ou") or "decide", "t": c["titre"].lstrip("! "), "q": q(c["debut"]), "l": c["lieu"]}
        if c["sorte"] == "question":
            x.update(d=p.get("detail"), av=q(c["fin"]), cx=p.get("choix"))
        elif c["sorte"] == "guet":
            x.update(d=p.get("alors") and "ensuite : " + p["alors"], av=q(c["fin"]), q="")
        elif c["sorte"] == "prete":
            x.update(g=p.get("genre") or "texte", qu=p.get("question"), av="" if p.get("genre") in ("liste", "recettes") else q(c["fin"]), ch=p.get("choisi"), vu=1 if p.get("vu") or p.get("jete") else 0, so=self.sous(c))
            if p.get("arrive") and not p.get("vu"):
                x["ou"] = "arrive"
            if p.get("envoye") or p.get("choisi"):
                x["ou"] = "fait"
            if plein:
                L = p.get("lignes") or []
                if x["g"] == "liste":
                    x["W"] = self.rangees(c)
                elif x["g"] == "recettes":
                    x["R"] = p.get("R") or []
                else:
                    x["L"] = L
                x.update(pq=p.get("resume") or p.get("contexte"), lien=p.get("lien"), autres=p.get("autres"))
                if p.get("suppose"):
                    x["d"] = "Je suis parti de : " + ("; ".join(p["suppose"]) if isinstance(p["suppose"], list) else str(p["suppose"]))
                if p.get("mail"):
                    m = p["mail"]
                    x["mail"] = {k: m[k] for k in ("type", "uid", "de", "sujet", "a", "ref", "pieces") if m.get(k)}
                    if c["ref"] and c["ref"].startswith("m/"):
                        x["mail"]["mission"] = c["ref"][2:]
                    o = self.b.par_ref("mails", m["ref"]) if m.get("ref") else None
                    if o:
                        x["ma"] = [y for y in (o["plus"].get("bref") or o["titre"],) if y]
                        x["de"] = o["qui"]
        else:
            n = p.get("detail") or p.get("note") or p.get("bref")
            x.update(d=detail(str(n), self.long) if n else None)
            if c["sorte"] == "evenement":
                x["f"] = q(c["fin"])
            if c["quantite"] is not None:
                x["d"] = dire_quantite(c["quantite"], c["unite"] or "")
            if c["source"] in ("rappels", "mails", "agenda"):
                x["u"] = c["ref"]
        return {k: v for k, v in x.items() if v not in (None, "", [], {}, 0)}

    def sous(self, c):
        """Ce qu'il y a dedans, en quelques mots : le même sur la tuile, la fiche et la notification."""
        p, g = c["plus"], c["plus"].get("genre")
        if g == "liste":
            W = [w for w in self.rangees(c) if not w.get("off")]
            t = sum(w.get("p" + (w.get("m") or "D")) or 0 for w in W)
            return f"{len(W)} article{'s' if len(W) > 1 else ''}" + (f", ≈ {round(t)} €" if t else "")
        if g == "choix":
            return f"{len(p.get('lignes') or [])} choix"
        if g == "recettes":
            G = sum(1 for r in p.get("R") or [] if r.get("g"))
            return f"{len(p.get('R') or [])} idées" + (f", {G} gardée{'s' if G > 1 else ''}" if G else "")
        if g == "info":
            return ((p.get("lignes") or [""])[0])[:140]
        return "Réponse prête à relire" if p.get("arrive") else "Mail prêt à relire" if g == "mail" else "Texte prêt à copier"

    # ------------------------------------------------------------ un échange, avec ce qui a vraiment été fait
    def modifiable(self, c, g):
        """Ce que « Modifier » montre pour cette ligne : l'état d'aujourd'hui, pas celui du jour où elle a été écrite."""
        if c["sorte"] == "article":
            k = UNITES.get(cle(c["unite"])) if c["unite"] else None
            q = c["quantite"] if c["unite"] else None
            return {a: b for a, b in {"k": "a", "t": c["titre"] if g["verbe"] == "ajouter" else None, "q": q * k[1] if k and q is not None else q, "u": k[0] if k else c["unite"], "n": None if q is not None else c["plus"].get("nombre") or 1, "m": g.get("range") or "D"}.items() if b is not None}
        return {"k": "r" if c["sorte"] == "rappel" else "e", "t": (c["titre"] if c["sorte"] == "rappel" else c["qui"] or c["titre"]).lstrip("! "), "q": (c["debut"] or "")[:16]}

    def echange(self, r, der=False):
        """r : une ligne de la conversation. Le fait est relu dans les lots, jamais recopié de ce qui était prévu."""
        k = r["corps"]
        x = {"n": r["n"], "le": r["le"][:16], "lui": r["lui"][:600]}
        if not set(k) - {"id", "fait"}:  # 0.66.0 : une demande à confirmer, seule, sans phrase ni question, se montre aussi
            return dict(x, reponse=r["toi"][:900])
        x.update({a: k[a] for a in ("reponse", "questions", "aller", "cherche", "ordres", "lignes", "copier", "id", "rep", "panne") if k.get(a)})
        F, attente, auj, sur = [], False, self.n().date(), True
        for lot in k.get("lots") or []:
            L = self.lots.lire(lot)
            if not L:
                continue
            sorte = self.lots.pour_la_porte(lot)["sorte"] if L["etat"] == "pret" else ""
            if L["etat"] == "pret" and sorte != "direct" and not self.appuye(L):  # 0.66.0 : il manque son appui, on le lui demande au lieu de faire semblant d'écrire
                x["conf"] = {"lot": lot, "L": self.e.a_confirmer(lot)}
            else:
                attente |= L["etat"] in ("pret", "en_cours")
            sur &= L["etat"] in ("verifie", "annule") or L["etat"] == "partiel" and not any(g["etat"] in ("rate", "bloque") and g["garde"] for g in L["gestes"])
            if L["etat"] in ("abandonne", "perime"):
                x["laisse"] = 1
                continue
            if L["plus"].get("genre") == "annuler" and L["etat"] == "partiel":
                x["reponse"] = self.lots.dire(lot)
            V = self.lots.vue(lot)["lignes"]
            ne = {g["n"]: g.get("ne") for g in L["gestes"] if g["verbe"] == "ajouter"}
            G = {g["n"]: g for g in L["gestes"]}
            for g in V:
                if not g.get("ok") or g.get("remis") or L["etat"] in ("pret", "en_cours") and g["e"] == "a_faire":
                    continue
                c = self.b.chose(ne[g["n"]]) if ne.get(g["n"]) else None
                off = g["e"] == "defait" or L["etat"] == "annule" or bool(c and c["etat"] == "retire")  # partie avec ce qui la contenait
                F.append({a: b for a, b in {"t": self.e.mot(g, auj), "lot": lot, "n": g["n"], "off": 1 if off else 0, "non": (g.get("r") or "pas écrit") if g["e"] in ("rate", "bloque") else "", "re": 1 if g["e"] == "rate" else 0}.items() if b})
                j = self.lots.lire((G[g["n"]].get("corrige") or [""])[-1]) if not off else None
                if j and j["etat"] in ("pret", "en_cours"):
                    F[-1]["mw"] = 1
                elif j and j["etat"] != "verifie":
                    F[-1]["mr"] = (j["gestes"][0]["raison"] or "pas écrit")[:120]
                if der and not off and len(V) <= 15 and g["e"] in ("fait", "deja") and L["etat"] in ("verifie", "partiel") and (c1 := self.lots.touchee(L, G[g["n"]])):
                    F[-1]["md"] = self.modifiable(c1, self.lots.corrigee(G[g["n"]]))
            if L["etat"] in ("verifie", "partiel", "annule"):
                for t in k.get("entraine") or [] if lot == k["lots"][0] else []:
                    c = next((v for a, v in ENTRAINES.items() if t.startswith(a)), None)
                    F.append({a: b for a, b in {"t": t, "lot": lot, "n": c, "off": 1 if L["etat"] == "annule" or c in (k.get("sans") or []) else 0}.items() if b})
        if F:
            x["fait"] = F
        if attente:
            x["w"] = 1
        x["prev"] = [p for p in k.get("prev") or []] or None
        c = k.get("conf")
        if c and (self.lots.lire(c["lot"]) or {}).get("etat") in ("abandonne", "perime"):
            x["laisse"] = 1
        x["conf"] = c or x.get("conf")
        if not sur and x.get("reponse") and x["reponse"] in (FICHE, "C'est noté.", k.get("apres")):  # rien n'est dit fait avant d'avoir été relu
            x.pop("reponse")
        P = [i for i in k.get("prets") or [] if (c := self.b.chose(i)) and c["etat"] == "valide" and not c["plus"].get("choisi") and not c["plus"].get("vu")]
        x["prets"] = P or None
        x["s"] = r["sujet"] or None
        if r["page"] and r["sujet"] and r["page"] != r["sujet"]:  # rangé ailleurs que là où il l'a dit : l'écran le dit
            t, s = self.e.s.tete(r["page"]), self.b.chose(r["sujet"])
            if s and s["etat"] != "retire" and (not t or t["id"] != s["id"]):
                x["sn"] = s["titre"][:80]
        return {a: b for a, b in x.items() if b is not None}

    def noter(self, r, z, demande, qid, lieu, page):
        """La réponse de la tête, gardée telle que l'écran la montrera. → son numéro."""
        k = {"id": qid, "reponse": r["reponse"], "questions": [{a: q[a] for a in ("texte", "choix", "compteur") if q.get(a)} for q in r["questions"]],
             "prev": [{a: p[a] for a in ("qui", "quoi", "quand", "lot")} for p in r["previent"]], "lots": [r["lot"]] if r["lot"] else [], "entraine": r.get("entraine") or [],
             "lignes": [{a: b for a, b in (("quoi", y["quoi"]), ("quand", self.e.court(y["quand"], self.n().date()))) if b} for y in r.get("lignes") or []],
             "aller": self.trajet(r["aller"]) if r["aller"] else None, "cherche": 1 if r["recherche"] else 0, "ordres": r["ordres"]}
        if r["a_confirmer"]:
            k["conf"] = {"lot": r["a_confirmer"], "L": r.get("confirmer") or []}
        return self.e.noter(r, demande, page or "", {a: b for a, b in k.items() if b})

    def trajet(self, lieu):
        """Le premier lieu où il part : un magasin connu par son adresse, sinon ce qu'il a dit."""
        M = {m for m in cle(lieu).split() if len(m) > 2}
        c = next((m for m in self.b.choses("magasin") if cle(m["titre"]) and set(cle(m["titre"]).split()) <= M | {"a", "de"}), None)
        p = (c or {}).get("plus") or {}
        if p.get("la") is not None and p.get("lo") is not None:
            u = f"https://waze.com/ul?ll={float(p['la'])},{float(p['lo'])}&navigate=yes"
        else:
            u = "https://waze.com/ul?q=" + urllib.parse.quote(p.get("adresse") or (c or {}).get("lieu") or lieu) + "&navigate=yes"
        return {a: b for a, b in {"t": lieu, "d": f"{p['route']} min" if p.get("route") else "", "u": u}.items() if b}

    # ------------------------------------------------------------ les pages
    def sujet(self, c):
        p = c["plus"]
        x = {"r": c["id"], "s": c["sorte"], "t": c["titre"], "q": (c["debut"] or "")[:16], "f": (c["fin"] or "")[:16], "l": c["lieu"], "a": p.get("adultes"), "e": p.get("enfants"), "but": p.get("but") or p.get("note"), "u": c["ref"], "v": p.get("id") if c["source"] == "agenda" else c["ref"] if c["source"] == "sujets" else None, "k": c["source"], "g": p.get("genre")}
        return {k: v for k, v in x.items() if v not in (None, "", 0)}

    def morceaux(self, c):
        M = self.e.s.morceaux(c["id"])
        if c["sorte"] == "prete":  # prêt, sans sujet : il est sa propre page
            M = [dict(c, ou="prete")] + M
        lim = (self.n() - dt.timedelta(days=JOURS_MAIL)).isoformat()
        R = []
        for m in M:
            if m["sorte"] == "note" and m["ref"] and m["ref"].startswith("a/"):
                continue  # le résumé d'une affaire se lit dans la conversation, pas dans la liste
            if m["sorte"] == "mail" and (m["debut"] or "") < lim and m["etat"] == "fait":
                continue
            if m["sorte"] == "prete" and m["etat"] == "valide" and m["plus"].get("vu") and m["plus"].get("genre") == "info":
                continue
            R.append(m)
        rang = {"a_demander": 0, "prete": 1, "guet": 2, "decide": 3, "fait": 4}
        F = [m for m in R if m["ou"] == "fait"]
        return sorted([m for m in R if m["ou"] != "fait"], key=lambda m: (rang[m["ou"]], m["debut"] or "9")) + sorted(F, key=lambda m: m["maj"] or "", reverse=True)[:8]

    long = 160  # ce qui s'affiche d'un détail : tout, dans la page qu'il a sous les yeux

    def page(self, i, ouvert=None, combien=DERNIERS, avant=None):
        """La page d'un sujet : la fiche et l'échange. ouvert : la chose prête montrée en entier. avant : il remonte la conversation, le numéro du plus ancien qu'il a déjà."""
        c = self.b.chose(i)
        if not c:
            return None, []
        x, E = self.sujet(c), self.e.s.echanges(i, combien + 1, avant)
        x["M"] = [self.element(m, m["id"] == ouvert) for m in self.morceaux(c)][:60]
        x["conv"] = [e["n"] for e in E[-combien:]]
        if len(E) > combien:
            x["plus"] = 1
        E = E[-combien:]
        if avant and combien:  # ce qu'il vient de dire reste là aussi
            D = [e for e in self.e.s.echanges(i, 2) if e["n"] >= avant]
            E += D
            x["conv"] += [e["n"] for e in D]
        if i in self.encours:
            x["att"] = self.encours[i]
        if i == self.d.get("page") and (a := self.attache(c, self.trouver(self.d.get("dem")))):
            x["at"] = self.element(a)
        return x, E

    # ------------------------------------------------------------ les tuiles et « Mes sujets »
    VERBE = {"liste": "à valider", "choix": "à choisir", "mail": "à envoyer", "texte": "à envoyer", "question": "à décider", "recettes": "à choisir", "info": "à voir"}
    BOUTON = {"liste": "Voir", "choix": "Choisir", "mail": "Relire", "recettes": "Choisir", "question": "Répondre"}

    def tuile(self, x, n):
        c, s = self.b.chose(x["chose"]), self.b.chose(x["sujet"])
        g = "question" if c["sorte"] == "question" else c["plus"].get("genre") or "texte"
        nom = s["titre"]
        if g == "liste":
            W = [w for w in self.rangees(c) if not w.get("off")]
            nom = "Biocoop" if W and all(w.get("m") == "B" for w in W) else "Drive"
        if g == "recettes":
            nom = "Dîners"
        a, ur = x["avant"], x["genre"] == "urgent"
        d = dt.datetime.fromisoformat(a) if a else None
        fin = bool(d and d - n <= dt.timedelta(hours=1) and not x.get("courses"))
        v = self.VERBE.get(g, "à voir")
        if fin:
            t = f"{nom}, {v} avant {d:%H:%M}"
        elif ur:
            j = "demain" if (d.date() - n.date()).days == 1 else "aujourd'hui"
            t = f"{nom} {j} {v}" if nom != s["titre"] else f"{nom} : {v} avant {j}{f' {d:%H:%M}' if a and len(a) > 10 else ''}"
        else:
            t = c["plus"].get("question") if c["plus"].get("arrive") and c["plus"].get("question") else s["titre"]
        so = c["titre"] if g == "question" else ("La liste est prête, " if g == "liste" else "") + self.sous(c)
        if c["plus"].get("arrive"):
            m = self.b.par_ref("mails", (c["plus"].get("mail") or {}).get("ref") or "")
            so = (m or {}).get("plus", {}).get("bref") or so
            t = t if ur or fin else (f"{m['qui']} a écrit" if m and m["qui"] else s["titre"])
        return {k: y for k, y in {"s": s["id"], "m": c["id"], "g": g, "t": t[:120], "so": so[:160], "bo": self.BOUTON.get(g, "Voir"), "ur": 1 if ur or fin else 0, "fin": 1 if fin else 0, "av": a, "nb": x["autres"], "ml": (c["plus"].get("mail") or {}).get("ref") if c["plus"].get("arrive") else None}.items() if y}

    def tuiles(self):
        n, D = self.b.horloge(), []
        chez = True
        try:
            chez = not self.c.opts.get("personne") or (self.c.ha.etat(self.c.opts["personne"]) or {}).get("state") == "home"
        except Exception:
            pass
        for x in self.moment.tuiles(chez)[:14]:
            t = self.tuile(x, n)
            D.append((t, x))
        return D

    def notifier(self, D, n):
        """La veille à l'heure calme, une seule qui regroupe ; la dernière heure, une dans tous les cas. → ce que la maison envoie, ou None."""
        V, f = [t for t, x in D if x["notifier"] and not t.get("fin")], self.d.setdefault("notifies", {})
        jour, F = n.date().isoformat(), [t for t, x in D if t.get("fin") and f.get(t["m"]) != t["av"]]
        if F:
            for t in F:
                f[t["m"]] = t["av"]
            L, genre = F, "fin"
        elif V and f.get("soir") != jour and n.hour < 22:
            f["soir"] = jour
            L, genre = V, "soir"
        else:
            return None
        self.d["notifies"] = dict(list(f.items())[-40:])
        u = len(L) == 1
        return {"id": f"{genre}{n:%m%d%H%M}", "genre": genre, "titre": L[0]["t"] if u else f"{len(L)} choses à voir " + ("ce soir" if genre == "soir" else "maintenant"), "texte": L[0]["so"] if u else "\n".join(t["t"] for t in L[:4]),
                "sujet": L[0]["s"] if u else "", "element": L[0]["m"] if u else "", "bouton": L[0]["bo"] if u else "Voir", "tous": [t["m"] for t in L][:12], "enceinte": genre == "fin" and any(x["enceinte"] for t, x in D if t in L), "dire": f"{L[0]['t']}." if u else f"Tu as {len(L)} choses à valider dans l'heure."}

    def sujets(self, T):
        """« Mes sujets » : tout ce qui est ouvert, le plus proche d'abord."""
        n, L = self.b.horloge(), []
        U = {t["s"]: t for t in T}
        for c in self.b.choses(TETES, n=400):
            f = (c["fin"] or c["debut"] or "")
            if f and f[:10] < n.date().isoformat() or c["sorte"] == "suivi" and c["id"] not in U or c["etat"] not in ("valide", "propose"):
                continue
            if c["sorte"] == "evenement" and self.e.s.tete(c["id"])["id"] != c["id"]:
                continue
            M = self.e.s.morceaux(c["id"])
            nb = lambda o: sum(1 for m in M if m["ou"] == o and not m["plus"].get("vu") and not m["plus"].get("choisi"))
            if c["ref"] == "diners" and not nb("prete"):
                continue
            R_ = [bool(m["plus"].get("range")) for m in M if m["ou"] in ("a_demander", "prete") and not m["plus"].get("vu") and not m["plus"].get("choisi")]  # 0.74.0 : rangé par lui, il ne « l'attend » plus
            L.append({k: v for k, v in {"r": c["id"], "t": c["titre"], "q": (c["debut"] or "")[:16], "u": c["ref"], "v": c["plus"].get("id"), "nq": nb("a_demander"), "np": nb("prete"), "ng": nb("guet"), "pr": min([m["debut"][:16] for m in M if m["ou"] == "decide" and (m["debut"] or "") > n.isoformat()] or [""]), "ur": 1 if U.get(c["id"], {}).get("ur") else 0, "fe": 1 if c["sorte"] == "sujet" and c["source"] in ("sujets", "entrer") else 0, "rg": 1 if R_ and all(R_) else 0}.items() if v})
        for c in self.b.choses("prete", n=200):  # prêt sans sujet : sa propre page, ou celle du rappel qu'il sert
            if c["etat"] == "valide" and not any(c["plus"].get(k) for k in ("vu", "choisi", "envoye", "jete")):
                s = self.e.s.tete(c["id"])
                if s["etat"] == "valide" and s["sorte"] not in TETES and not any(x["r"] == s["id"] for x in L):
                    L.append({k: v for k, v in {"r": s["id"], "t": s["titre"].lstrip("! "), "np": 1, "ur": 1 if U.get(s["id"], {}).get("ur") else 0}.items() if v})
        return sorted(L, key=lambda x: x.get("q") or "9")[:60]

    # ------------------------------------------------------------ publier : deux capteurs, seulement quand quelque chose a bougé
    def publier(self):
        n = self.n()
        m = (self.b.db.total_changes, n.strftime("%H%M"), len(self.d.get("dites_e") or []), json.dumps([self.d.get("page"), self.d.get("dem"), self.d.get("el"), self.d.get("av"), self.encours], default=str), (self.d.get("dites_e") or [[""]])[-1][0])
        if m == self.sig.get("m") and not self.sales:
            return
        self.sales = False
        with self.p.v:
            D = self.tuiles()
            T = [t for t, _ in D]
            z = self.notifier(D, n)
            if z:
                self.d["notif"] = z
                self.p._sauver()
            S = self.sujets(T)
            ouv, el = self.d.get("page") or "", self.d.get("el")
            P, E, reste = {}, {}, TAILLE - 500
            suite = [ouv] + [t["s"] for t in T if t.get("ur")] + [t["s"] for t in T] + [s["r"] for s in S[:12]]
            taille = lambda x: len(json.dumps(x, ensure_ascii=False).encode()) + 24
            for z, e in enumerate([] if ouv else self.recents()):  # l'échange général : les dernières choses dites, d'où qu'elles viennent
                x = self.echange(e, z == 0)
                if taille(x) < reste - 4000:
                    E[str(e["n"])] = x
                    reste -= taille(x)
            for k, i in enumerate(dict.fromkeys(x for x in suite if x)):
                vis = [t["m"] for t in T if t["s"] == i][:1]
                av = self.d.get("av") if i == ouv else None
                for plein, conv in ([(el, k) for k in FIL] + [(None, 4)] if i == ouv else [(vis[0] if vis else None, DERNIERS), (None, 2)]) + [(None, 1), (None, 0)]:
                    self.long = 700 if i == ouv and conv else 160
                    x, C = self.page(i, plein, max(conv, 1), av if conv else None)
                    if not x:
                        break
                    C = {str(e["n"]): self.echange(e, i == ouv and e is C[-1]) for e in C} if conv else {}
                    if not conv:
                        x.update(conv=[], M=x["M"][:24], plus=1)
                    t = taille(x) + sum(taille(v) for a, v in C.items() if a not in E)
                    if t <= reste:
                        P[i] = x
                        E.update(C)
                        reste -= t
                        break
                if reste < 900:
                    break
            a = {"friendly_name": "SkyOS · tuiles", "icon": "mdi:head-lightbulb-outline", "actif": True, "tuiles": T, "sujets": S, "notif": self.d.get("notif") or {}, "regles": self.agi.montrer(n), "pris": [c["plus"]["mail"]["ref"] for c in self.b.choses("prete") if c["etat"] == "valide" and not c["plus"].get("vu") and (c["plus"].get("mail") or {}).get("ref")][:40], "dites": (self.d.get("dites_e") or [])[-10:]}
            while len(json.dumps(a, ensure_ascii=False).encode()) > TAILLE and a["sujets"]:
                a["sujets"].pop()
            b = {"friendly_name": "SkyOS · pages", "icon": "mdi:file-document-outline", "actif": True, "ouverte": ouv, "dem": self.d.get("dem") or "", "element": el or "", "pages": P, "echanges": E}
            self.sig["m"] = (self.b.db.total_changes,) + m[1:]
        for k, v, x in ((TUILES, str(sum(1 for t in T if t.get("ur"))), a), (PAGES, (ouv or "accueil")[:60], b)):
            g = json.dumps(x, ensure_ascii=False, sort_keys=True)
            if g != self.sig.get(k):
                self.c.ha.publier(k, v, x)
                self.sig[k] = g
        if not self.d.get("tete_montree"):
            self.d["tete_montree"] = True
            self.p._sauver()

    def recents(self):
        L = self.b.lire("SELECT rowid AS n, * FROM echange WHERE le>=? ORDER BY rowid DESC LIMIT 6", (self.b.horloge() - dt.timedelta(hours=12)).isoformat(timespec="seconds"))
        return [dict(r, corps=json.loads(r["corps"] or "{}")) for r in L]

    # ------------------------------------------------------------ ses doigts : « §tete {…} »
    def dite(self, qid, ok, porte=None):
        """L'écran sait que c'est pris en compte ; « porte » : le lot que son appui vient d'accepter, à faire écrire."""
        self.d["dites_e"] = ((self.d.get("dites_e") or []) + [[qid, 1 if ok else 0] + ([porte] if porte else [])])[-10:]
        self.p._sauver()

    def message(self, qid, m):
        f = str(m.get("f") or "")
        if f == "dire":
            return  # une phrase : le fil principal s'en occupe, Claude peut répondre longtemps
        ok, porte = False, None
        try:
            with self.p.v:
                g = getattr(self, "g_" + f, None) if re.fullmatch(r"[a-z]{2,12}", f) else None
                r = g(m) if g else False
                ok, porte = (r[0], r[1]) if isinstance(r, tuple) else (bool(r), None)
                self.p._porte()
        except Exception as ex:
            self.o.log(f"écran : geste « {f} » impossible :", type(ex).__name__, ex)
            traceback.print_exc()
        self.dite(qid, ok, porte)
        self.sales = True
        self.p.publier()
        self.publier()

    # ------------------------------------------------------------ 0.70.0 : tout est un sujet, un mail ou un rappel y est seulement attaché
    def trouver(self, i):
        """La chose que l'écran désigne, par son numéro dans la base ou par celui de sa liste."""
        i = str(i or "")
        return (self.b.chose(i) or next((c for k in ("agenda", "sujets", "rappels", "mails", "entrer") if (c := self.b.par_ref(k, i))), None)) if i else None

    def en_sujet(self, c):
        """Le sujet où se tient la conversation sur cette chose. Elle n'en a pas : il naît quand il en parle, elle s'y attache avec ce qu'elle portait déjà. → le sujet"""
        t = self.e.s.tete(c["id"]) if c["sorte"] not in TETES else c
        with self.b.ensemble():
            if t["sorte"] not in TETES:
                i, _ = self.b.poser({"sorte": "sujet", "titre": t["titre"].lstrip("! ")[:80], "source": "entrer", "ref": f"s/{t['source']}/{t['ref'] or t['id']}", "etat": "valide", "plus": {"ne_de": t["id"]}})
                for x in [t] + self.b.lies(t["id"], "dans", "de"):
                    self.b.lier(x["id"], i, "dans", source="entrer", confiance=DIT)
                self.b.db.execute("UPDATE echange SET sujet=CASE sujet WHEN ? THEN ? ELSE sujet END, page=CASE page WHEN ? THEN ? ELSE page END WHERE sujet=? OR page=?", [t["id"], i, t["id"], i, t["id"], t["id"]])
                t = self.b.chose(i)
            elif t["etat"] == "fait" and t["plus"].get("ne_de"):  # refermé tout seul : il en reparle, il se rouvre
                self.b.poser({"id": t["id"], "etat": "valide"})
                t = self.b.chose(t["id"])
        return t

    def attache(self, s, vu=None):
        """Ce qu'il a sous les yeux dans cette conversation : ce qu'il vient d'ouvrir, sinon ce qui a fait naître le sujet."""
        if vu and vu["id"] != s["id"] and vu["sorte"] not in TETES:
            return vu
        if s["sorte"] not in TETES:
            return s
        return self.b.chose(s["plus"]["ne_de"]) if s["plus"].get("ne_de") else None

    def rejoindre(self):
        """Le mail ou le rappel a été rangé depuis dans un vrai sujet : la conversation tenue sur lui l'y suit."""
        with self.p.v:
            for c in self.b.choses("sujet", source="entrer", etats=("valide", "fait")):
                t = self.e.s.tete(c["plus"]["ne_de"]) if c["plus"].get("ne_de") else None
                if not t or t["id"] == c["id"] or t["sorte"] not in TETES:
                    continue
                with self.b.ensemble():
                    for x in self.b.lies(c["id"], "dans", "de"):
                        self.b.lier(x["id"], t["id"], "dans", source="entrer", confiance=DIT)
                        self.b.delier(x["id"], c["id"], "dans")
                    self.b.db.execute("UPDATE echange SET sujet=CASE sujet WHEN ? THEN ? ELSE sujet END, page=CASE page WHEN ? THEN ? ELSE page END WHERE sujet=? OR page=?", [c["id"], t["id"], c["id"], t["id"], c["id"], c["id"]])
                    self.b.poser({"id": c["id"], "etat": "remplace"})
                if self.d.get("page") == c["id"]:
                    self.d["page"] = t["id"]
                self.sales = True

    def refermer(self):
        """Né d'un mail ou d'un rappel, plus rien d'ouvert dedans, plus un mot depuis un jour : il se ferme sans un mot. Sa conversation reste, il se rouvre s'il en reparle."""
        h = self.b.horloge().strftime("%d%H")
        if self.sig.get("ferme") == h:
            return
        self.sig["ferme"] = h
        lim = (self.b.horloge() - dt.timedelta(days=1)).isoformat(timespec="seconds")
        with self.p.v:
            for c in self.b.choses("sujet", source="entrer"):
                if not c["plus"].get("ne_de") or c["plus"].get("garde") or any(m["ou"] != "fait" and not (m["sorte"] == "prete" and (m["plus"].get("vu") or m["plus"].get("choisi"))) and m["sorte"] != "note" for m in self.e.s.morceaux(c["id"])):
                    continue
                E = self.e.s.echanges(c["id"], 1)
                if not E or E[0]["le"] < lim:
                    self.b.poser({"id": c["id"], "etat": "fait"})
                    self.sales = True

    def g_page(self, m):
        c = self.trouver(m.get("i"))
        if c and c["sorte"] not in TETES:  # un mail, un rappel : la page est celle du sujet qui le tient
            t = self.e.s.tete(c["id"])
            c = t if t["sorte"] in TETES else c
        i = c["id"] if c else ""
        self.d.pop("loin", None)
        self.d.update(dem=str(m.get("i") or "") if c else "", page=i, el=str(m.get("m") or "") or None, av=m["av"] if isinstance(m.get("av"), int) else None)
        return True

    def _prete(self, m):
        c = self.b.chose(str(m.get("m") or ""))
        return c if c and c["sorte"] in ("prete", "question", "guet") else None

    def _plus(self, c, **k):
        p = {a: b for a, b in dict(c["plus"], **k).items() if b not in (None, "")}
        self.b.poser({"id": c["id"], "plus": p}, qui="lui")

    def g_vu(self, m):
        c = self._prete(m)
        if c:
            self._plus(c, vu="9")
        return c

    def g_tard(self, m):
        """« Plus tard » : sans moment, la tuile est rangée (0.65.0) ; avec, c'est lui qui a dit quand. Au-delà de la limite, la limite gagne : la tuile revient la veille."""
        if isinstance(m.get("M"), list):  # « Demain matin » sous la notification du soir : tout ce qu'elle citait
            return any([self.g_tard({"m": i, "q": m.get("q")}) for i in m["M"][:12]])
        if m.get("i") and not m.get("m"):  # 0.74.0 : la ligne d'un sujet, glissée à droite : tout ce qui attend dedans se range
            t = self.trouver(m["i"])
            M = [x for x in (self.e.s.morceaux(t["id"]) if t else []) if x["sorte"] in ("prete", "question") and x["etat"] == "valide" and not x["plus"].get("choisi") and not x["plus"].get("vu")]
            for x in M:
                self.b.poser({"id": x["id"], **self.e.remis(x["plus"])}, qui="lui")
            return bool(t)
        c = self._prete(m)
        try:
            q = dt.datetime.fromisoformat(str(m["q"])[:16]) if m.get("q") else None
        except ValueError:
            return False
        if c and q:
            self.b.poser({"id": c["id"], **self.e.remis(c["plus"], q)}, qui="lui")
        elif c:  # la tuile montre un sujet, pas une seule chose : tout ce qu'elle aurait montré ensuite se range avec
            t = self.e.s.tete(c["id"])
            for x in {x["id"]: x for x in [c] + (self.e.s.morceaux(t["id"]) if t else []) if x["sorte"] in ("prete", "question") and x["etat"] == "valide" and not x["plus"].get("choisi") and not x["plus"].get("vu")}.values():
                self.b.poser({"id": x["id"], **self.e.remis(x["plus"])}, qui="lui")
        return c

    def g_fini(self, m):
        """0.74.0 : la ligne d'un sujet, glissée à gauche : il est fini. Un sujet suivi se ferme par la porte, avec ses rappels ; un sujet né en parlant se ferme ici. Une date de l'agenda ne se ferme pas."""
        c = self.trouver(m.get("i"))
        if not c or c["sorte"] != "sujet" or c["etat"] != "valide":
            return False
        if c["source"] == "entrer":
            self.b.poser({"id": c["id"], "etat": "fait", "plus": {k: v for k, v in c["plus"].items() if k != "garde"}}, qui="lui")
            return True
        if c["source"] != "sujets":
            return False
        R = [x for x in self.b.lies(c["id"], "dans", "de") if x["sorte"] == "rappel" and x["etat"] == "valide"][:20]
        i = self.lots.preparer(f"Fermé : {c['titre']}"[:120], [{"verbe": "cocher", "id": c["id"]}] + [{"verbe": "cocher", "id": x["id"]} for x in R], direct=True)
        if any(g["etat"] == "bloque" for g in self.lots.lire(i)["gestes"]):
            self.lots.abandonner(i, "skynet")
            return False
        self._devant(i)
        return True, i

    def g_rouvrir(self, m):
        """« Annuler » après « Fait » sur un sujet."""
        L = self.lots.lire(str(m.get("lot") or ""))
        if L:
            a = self.lots.annuler(L["id"])
            if not a:
                return False
            self._devant(a)
            return True, a
        c = self.trouver(m.get("i"))
        if not c or c["sorte"] != "sujet" or c["source"] != "entrer":
            return False
        self.b.poser({"id": c["id"], "etat": "valide", "plus": dict(c["plus"], garde=1)}, qui="lui")
        return True

    def g_interesse(self, m):
        """0.74.0 : « Ça m'intéresse » sur un mail où il n'y a rien à faire : il devient un sujet, avec une seule question. Sans Claude ; ce qu'il répond part comme une phrase."""
        c = self.trouver(m.get("u"))
        if not c:
            self.p.suivre()
            c = self.trouver(m.get("u"))
        if not c or c["sorte"] != "mail":
            return False
        s, lim = self.en_sujet(c), str(c["plus"].get("limite") or "")[:10]
        self.b.poser({"id": s["id"], "etat": "valide", "plus": dict(s["plus"], garde=1)}, qui="lui")
        if not any(x["source"] == "interesse" and x["etat"] == "valide" for x in self.b.lies(s["id"], "dans", "de")):
            avant = lim >= self.n().date().isoformat()
            i, _ = self.b.poser({"sorte": "question", "titre": "Je fais quoi pour toi ?", "etat": "valide", "source": "interesse", "ref": c["ref"], "plus": {"choix": ["Rappelle-le-moi avant la fin" if avant else "Rappelle-le-moi", "Regarde si ça vaut le coup", GARDER], **({"detail": f"L'offre finit le {lim[8:]}/{lim[5:7]}"} if avant else {})}})
            self.b.lier(i, s["id"], "dans")
        return True

    def g_desinteresse(self, m):
        """« Annuler » juste après : le mail redevient un mail, son sujet se referme."""
        c = self.trouver(m.get("u"))
        s = self.e.s.tete(c["id"]) if c else None
        if not s or s["source"] != "entrer" or s["plus"].get("ne_de") != c["id"]:
            return False
        for x in self.b.lies(s["id"], "dans", "de"):
            if x["source"] == "interesse":
                self.b.poser({"id": x["id"], "etat": "retire"}, qui="lui")
        self.b.poser({"id": s["id"], "etat": "fait", "plus": {k: v for k, v in s["plus"].items() if k != "garde"}}, qui="lui")
        return True

    def g_laisse(self, m):
        c = self._prete(m)
        if c:
            self.b.poser({"id": c["id"], "etat": "abandonne"}, qui="lui")
        return c

    def g_choisi(self, m):
        c, k = self._prete(m), m.get("i")
        L = (c or {}).get("plus", {}).get("lignes") or []
        if not isinstance(k, int) or not 0 <= k < len(L):
            return False
        self._plus(c, choisi=str(L[k]).split(" · ")[0][:120])
        if c["ref"] and c["ref"].startswith("m/"):
            i, n = c["ref"][2:], self.n()
            self.p.a_faire.append(lambda: self.c.missions.commande("k", f"choix {i} {k}", n))
        return True

    def g_liste(self, m):
        """Il retouche la liste : seulement les lignes changées arrivent. [[rang, {ce qui change}] ou [« + », {…}]]"""
        c = self._prete(m)
        if not c:
            return False
        W = json.loads(json.dumps(self.rangees(c)))
        for k, x in m.get("W") or []:
            x = {a: b for a, b in x.items() if a in ("t", "q", "u", "n", "m", "off")}
            if k == "+" and str(x.get("t") or "").strip():
                w = dict({"m": self.s.registre.toutes["courses"].magasin(x["t"])}, **{a: b for a, b in x.items() if b})
                w = w if w.get("q") else dict({"n": 1}, **w)
                self.tarif(w)
                W.append(w)
            elif isinstance(k, int) and 0 <= k < len(W):
                a = W[k]
                n0, n1 = a.get("q") or a.get("n") or 1, x.get("q") or x.get("n") or a.get("q") or a.get("n") or 1
                if "n" in x and a.get("q") is not None and "q" not in x:  # « prends-en 2 » : le poids d'avant ne vaut plus
                    a.pop("q"), a.pop("u", None)
                    x["_prix"] = 1
                if "t" in x and plat(x["t"]) != plat(a.get("t")):  # « Remplacer » : un autre article, donc un autre prix
                    x = dict(x, _prix=1, t=str(x["t"]).strip()[:40])
                    x["t"] = x["t"][:1].upper() + x["t"][1:]
                    a.pop("a", None)
                if x.pop("_prix", 0):
                    a.update(x)
                    self.tarif(a)
                    continue
                if n0 != n1:
                    for o in "DB":
                        if a.get("p" + o) is not None:
                            a["p" + o] = round(a["p" + o] * n1 / n0, 2)
                a.update(x)
        self._plus(c, W=W)
        return True

    def g_ajoute(self, m):
        """« Ajoute 12 articles » : un seul lot, écrit par la porte."""
        c = self._prete(m)
        W = [w for w in self.rangees(c) if not w.get("off")] if c else []
        if not W:
            return False
        t = self.e.s.tete(c["id"])
        G = self.e.articles(c)
        i = self.lots.preparer(c["titre"], G, sujet=t["id"] if t and t["id"] != c["id"] else None, direct=True)
        self.ajoutee(c, i, len(W))
        self._devant(i)
        if m.get("tu"):
            return True, i
        self.dire_fait(t["id"] if t and t["id"] != c["id"] else c["id"], f"Ajoute {len(W)} article{'s' if len(W) > 1 else ''}", [i])
        return True, i

    def ajoutee(self, c, lot, n):
        """La liste part dans ses courses avec ce lot : s'il est défait ou laissé, elle redevient prête (revenue)."""
        self._plus(c, choisi=f"{n} article{'s' if n > 1 else ''} dans les courses", vu="9", lot=lot)

    def appuye(self, L):
        """Son doigt vient de le demander : le téléphone porte l'appui, quelques secondes."""
        a = L["plus"].get("appui")
        return bool(a) and (self.b.horloge() - dt.datetime.fromisoformat(a)).total_seconds() < 20

    def _devant(self, i):
        L = self.lots.lire(i)
        if L and L["etat"] == "pret":
            L["plus"]["appui"] = self.b.maintenant()
            self.lots.ecrire(L)
        self.d["devant"] = i
        self.p.sigs.pop("porte", None)

    def dire_fait(self, sujet, lui, lots, reponse=""):
        return self.e.s.dire(lui, reponse or "C'est noté.", sujet or "", sujet or "", {"reponse": reponse, "lots": lots})

    def g_mail(self, m):
        """Le texte du mail qu'il a retouché, gardé jusqu'à l'envoi."""
        c = self._prete(m)
        if c:
            self._plus(c, tx=str(m.get("x") or "")[:6000])
        return c

    def g_envoye(self, m):
        """Son appui a fait partir le mail (la maison l'envoie). Il quitte la tuile ; sans réponse dans la semaine, on en reparle."""
        c = self._prete(m)
        if not c:
            return False
        self._plus(c, envoye=self.b.maintenant(), vu="9")
        self.b.poser({"id": c["id"], "etat": "fait"}, qui="lui")
        t, a = self.e.s.tete(c["id"]), [str(x) for x in (c["plus"].get("mail") or {}).get("a") or []]
        qui = (self.b.par_ref("mails", (c["plus"].get("mail") or {}).get("ref") or "") or {}).get("qui") or (re.sub(r"[._-]+", " ", a[0].split("@")[0]) if a else "")
        if qui and t and t["id"] != c["id"] and not any(g["etat"] == "valide" and (g["sorte"] == "attente" or g["sorte"] == "guet" and g["plus"].get("ou") == "mail") for g in self.b.lies(t["id"], "dans", "de")):
            f = (self.b.horloge() + dt.timedelta(days=7)).replace(hour=19, minute=30)
            i, _ = self.b.poser({"sorte": "guet", "titre": f"La réponse de {qui}"[:160], "etat": "valide", "fin": f.isoformat()[:16], "plus": {"ou": "mail", "mots": qui, "alors": "voir ce que ça change"}})
            self.b.lier(i, t["id"], "dans")
        for r in self.b.lies(t["id"], "dans", "de") if t and t["id"] != c["id"] else []:  # le rappel qui disait de l'écrire : à lui de dire s'il est réglé
            if r["sorte"] == "rappel" and r["etat"] == "valide" and re.match(r"(?:r?envoyer|(?:re|r)?écrire|répondre|transmettre)\b", r["titre"].lower()):
                i, _ = self.b.poser({"sorte": "question", "titre": f"Le mail est parti : je coche « {r['titre']} » ?"[:160], "etat": "valide", "source": "envoi", "ref": "coche/" + r["id"], "plus": {"choix": ["Oui", "Non"]}})
                self.b.lier(i, t["id"], "dans")
        return True

    def g_recette(self, m):
        v, i, n = str(m.get("v")), m.get("i"), self.n()
        if v not in ("garder", "une", "retirer", "non") or not isinstance(i, int):
            return False
        self.p.a_faire.append(lambda: self.c.recettes.commande(f"{v} {i}", n))
        self.t_entrer = 0
        c = self._prete(m)
        if c:  # visible tout de suite, avant que l'ancien morceau l'ait noté
            R = json.loads(json.dumps(c["plus"].get("R") or []))
            for r in R:
                if r.get("i") == i:
                    r.update({"garder": {"g": 1}, "retirer": {"g": 0}, "une": {"w": 1}, "non": {"w": 0}}[v])
            self._plus(c, R=R)
            if v == "garder":
                r = next((r for r in R if r.get("i") == i), {})
                G = [dict({"verbe": "ajouter", "sorte": "article", "titre": a, "detail": ""}, **{k: x for k, x in vers_ligne(f"{a} {q}").items() if k in ("quantite", "unite", "nombre")}, ou="biocoop" if o == "B" else "drive", pour=r["t"]) for a, q, o in r.get("C") or []]
                if G:
                    j = self.lots.preparer(r["t"], G, direct=True)
                    self._devant(j)
                    self.dire_fait(self.e.s.tete(c["id"])["id"], "Je garde " + r["t"], [j])
                    return True, j
        return True

    # -- ce que demande un échange : prévenir, confirmer, défaire une ligne
    def reponse_relue(self, qid, texte):
        """Une réponse qui attendait d'être écrite et relue dit maintenant ce qui est vrai."""
        with self.p.v:
            for r in self.b.lire("SELECT rowid AS n, corps FROM echange WHERE corps LIKE ? ORDER BY rowid DESC LIMIT 3", f'%"{qid}"%'):
                if json.loads(r["corps"] or "{}").get("id") == qid:
                    self.e.s.corps(r["n"], lambda k: k.update(reponse=texte))
                    self.sales = True
        self.publier()

    def _echange_de(self, lot, e=None):
        L = self.b.lire("SELECT rowid AS n, corps FROM echange WHERE corps LIKE ? ORDER BY rowid DESC LIMIT 3", f'%"{lot}"%')
        return next((r["n"] for r in L if not e or r["n"] == e), L[0]["n"] if L else None)

    def _repondu(self, lot, dit, garde):
        e = self._echange_de(lot)
        if not e:
            return

        def f(k):
            for p in k.get("prev") or []:
                if p["lot"] == lot:
                    p["dit"] = dit
            if (k.get("conf") or {}).get("lot") == lot:
                k["conf"]["dit"] = dit
            if garde and lot not in k.setdefault("lots", []):
                k["lots"].append(lot)
        self.e.s.corps(e, f)
        for A in (self.d.get("attend") or {}).values():
            A["items"] = [x for x in A["items"] if x.get("lot") != lot]
        self.d["attend"] = {k: A for k, A in (self.d.get("attend") or {}).items() if A["items"] or A["dit"]}

    def g_oui(self, m):
        i = str(m.get("lot") or "")
        L = self.lots.lire(i)
        if not L or L["etat"] != "pret":
            return False
        L["plus"]["direct"] = True
        self.lots.ecrire(L)
        self._devant(i)
        self._repondu(i, 1, True)
        return True, i

    def g_non(self, m, dit=2):
        i = str(m.get("lot") or "")
        L = self.lots.lire(i)
        if not L or L["etat"] != "pret":
            return False
        self.lots.abandonner(i)
        self._repondu(i, dit, False)
        return True

    def g_soir(self, m):
        L = self.lots.lire(str(m.get("lot") or ""))
        if not self.g_non(m, 3):
            return False
        self.ce_soir(L)
        return True

    def ce_soir(self, L):
        """« On voit ce soir » : la question revient à l'heure calme, sur ce qu'il voulait déplacer."""
        n = self.n()
        c = next((self.b.chose(g["id"]) for g in L["gestes"] if g.get("id")), None)
        j = n if (n.hour, n.minute) < (19, 30) else n + dt.timedelta(days=1)
        i, _ = self.b.poser({"sorte": "question", "titre": f"{c['titre'] if c else L['demande']} : on le met quand ?"[:160], "etat": "valide", "debut": j.replace(hour=19, minute=30).isoformat()[:16], "fin": j.replace(hour=23, minute=0).isoformat()[:16], "plus": {}})
        if c:
            self.b.lier(i, c["id"], "dans")

    def g_defaire(self, m):
        i, n = str(m.get("lot") or ""), m.get("n")
        if n in ENTRAINES.values():
            return self._entraine(i, n, "non")
        a = isinstance(n, int) and self.lots.defaire_corrigee(i, n) or self.lots.annuler(i, [n] if isinstance(n, int) else None)
        if not a:
            return False
        self._devant(a)
        return True, a

    def g_modifier(self, m):
        """0.67.0 : « Modifier » sous une ligne faite. t : le texte ou l'article ; q : le moment (rappel, agenda) ou la quantité, u ; n9 : le nombre ; m : « D » ou « B »."""
        i, n = str(m.get("lot") or ""), m.get("n")
        L = self.lots.lire(i)
        g = next((g for g in (L or {}).get("gestes") or [] if g["n"] == n), None)
        c = self.lots.touchee(L, g) if g else None
        if not c:
            return False
        a, d, t = self.modifiable(c, self.lots.corrigee(g)), {}, re.sub(r"\s+", " ", str(m.get("t") or "")).strip()[:120]
        if t and t != a.get("t"):
            d["titre"] = ("! " if c["titre"].startswith("! ") else "") + t[0].upper() + t[1:] if c["sorte"] != "evenement" else t
        if c["sorte"] == "article":
            if d.get("titre") and any(cle(x["titre"]) == cle(t) and x["id"] != c["id"] for x in self.b.choses("article", etats=("valide",))):
                return False  # déjà dans la liste : pas deux lignes du même nom
            if isinstance(m.get("q"), (int, float)) and m["q"] > 0 and m["q"] != a.get("q"):
                d.update(quantite=m["q"], unite=a.get("u") or "")
            elif isinstance(m.get("n9"), int) and 0 < m["n9"] <= 99 and m["n9"] != a.get("n"):
                d["nombre"] = m["n9"]
            if m.get("m") in ("D", "B") and m["m"] != a["m"]:
                d["ou"] = m["m"]
        elif m.get("q") and str(m["q"])[:16] != a["q"]:
            try:
                q = dt.datetime.fromisoformat(str(m["q"])[:16])
            except ValueError:
                return False
            if q.date() < self.n().date():
                return False
            d["quand"] = str(m["q"])[:16]
            if c["sorte"] == "evenement" and c["fin"] and len(c["fin"]) > 10 and len(c["debut"] or "") > 10 and len(d["quand"]) > 10:  # il garde sa durée
                f = q + (dt.datetime.fromisoformat(c["fin"][:16]) - dt.datetime.fromisoformat(c["debut"][:16]))
                if c["fin"][:10] == c["debut"][:10] and f.date() == q.date():
                    d["fin"] = f.isoformat(timespec="minutes")
        if not d:
            return True
        j = self.lots.corriger(i, n, d)
        if j is None:
            return False
        if not j:
            return True
        if d.get("quand"):
            s = self.e.s.tete(c["id"])
            if s and s["id"] == c["id"]:
                self.e.decaler(s, d["quand"])
                X, e = self.e.entraine({"verbe": "changer", "quand": d["quand"], "fin": d.get("fin")}, c), self._echange_de(i)
                if e and g.get("maison"):
                    self.e.s.corps(e, lambda k: k.update(entraine=X))
            elif s and c["sorte"] == "rappel":
                self.e.au_rappel(s, dict(d, titre=d.get("titre") or c["titre"]), c)
        self._devant(j)
        return True, j

    def g_remettre(self, m):
        i, n = str(m.get("lot") or ""), m.get("n")
        if n in ENTRAINES.values():
            return self._entraine(i, n, "oui")
        j = self.lots.remettre(i, n) if isinstance(n, int) else None
        if not j:
            return False
        e = self._echange_de(i)
        if e:
            self.e.s.corps(e, lambda k: k.setdefault("lots", []).append(j))
        self._devant(j)
        return True, j

    def _entraine(self, lot, quoi, dit):
        """« Mode invité », « robot » : ce que la maison fait parce qu'on reçoit se règle sur la réception elle-même."""
        L = self.lots.lire(lot)
        g = next((g for g in (L or {}).get("gestes") or [] if g.get("maison")), None)
        c = self.b.chose(self.lots._id_de(L, f"n:{g['n']}") if g["verbe"] == "ajouter" else g.get("id")) if g else None
        x = self.b.par_ref("agenda", f"{c['ref']}/@{quoi}") if c else None
        if not x:
            return False
        j = self.lots.preparer(("Sans " if dit == "non" else "Avec ") + x["titre"].lower(), [{"verbe": "changer", "id": x["id"], "detail": dit}], direct=True)
        e = self._echange_de(lot)

        def f(k):
            S = set(k.get("sans") or [])
            k["sans"] = sorted(S | {quoi} if dit == "non" else S - {quoi})
        if e:
            self.e.s.corps(e, f)
        self._devant(j)
        return True, j

    def g_reessayer(self, m):
        i = str(m.get("lot") or "")
        ok = self.lots.reessayer(i) == "reprise"
        if ok:
            self.lots.maison.publier(self.lots.pour_la_porte(i))
        return ok

    # ------------------------------------------------------------ une phrase dite dans une page (fil principal)
    def dire(self, qid, m, n):
        """La même chose que l'échange général, avec le sujet sous les yeux : la maison et la base d'abord, puis la tête."""
        i, q = str(m.get("i") or ""), re.sub(r"\s+", " ", str(m.get("q") or "")).strip()[:900]
        essai, x0 = bool(re.match(r"q[xt]", qid)), None
        with self.p.v:
            c = self.trouver(i)
            if i and not c:  # il vient d'arriver : la base ne l'a pas encore lu
                self.p.suivre()
                c = self.trouver(i)
            if c and q:
                vu = self.trouver(m.get("e")) or c
                s = self.en_sujet(c) if not essai else self.e.s.tete(c["id"]) if c["sorte"] not in TETES else c
                x0 = self.attache(s, vu)
                if self.d.get("page") in (c["id"], vu["id"]):
                    self.d["page"] = s["id"]
                c, i = s, s["id"]
        if not c or not q:
            self.dite(qid, False)
            return
        with self.p.v:
            if m.get("m") and (x := self._prete(m)) and x["sorte"] == "question" and not essai:  # la réponse à une question de la fiche
                lui = str(m.get("v") or q)[:300]
                if x["source"] == "agi":  # 0.74.0 : « je coche ? » : la maison sait déjà quoi faire
                    dit_, lot = self.agi.repondu(x, lui)
                    self.e.s.dire(lui, dit_ or "C'est coché.", i, i, {"id": qid, "reponse": dit_, **({"lots": [lot]} if lot else {})})
                    self.sales = True
                    self.dite(qid, True)
                    self.publier()
                    return
                self.b.poser({"id": x["id"], "etat": "fait"}, qui="lui")
                if x["source"] == "interesse" and plat(lui) == plat(GARDER):
                    self.e.s.dire(lui, "Gardé. Tu le retrouves dans Mes sujets.", i, i, {"id": qid, "reponse": "Gardé. Tu le retrouves dans Mes sujets."})
                    self.sales = True
                    self.dite(qid, True)
                    self.publier()
                    return
            self.encours[i] = {"q": str(m.get("v") or q)[:300], "id": qid, "le": n.isoformat(timespec="seconds")}
            self.sales = True
        self.dite(qid, True)
        self.publier()
        dit, e = {}, None
        if hasattr(self.c, "fin_en_cours"):  # 0.65.0 : l'écran dit ce qu'il est en train de regarder
            self.c.en_cours(qid=qid, dit="", src="")
        try:
            z = self.p.parler(qid, "id", x0["id"] if x0 and x0["etat"] != "retire" else i, q, [], n, essai, lui=str(m.get("v") or "") or None, page=i)
            if not z:
                raise LookupError("sujet introuvable")
            e, suite = z
            if suite.get("mission") and not essai and self.c.missions.actif():
                mid = self.c.missions.lancer(qid, q, suite["mission"], n)
                if mid:
                    self.d["missions_de"] = dict(list((self.d.get("missions_de") or {}).items())[-30:], **{mid: i})
            if (suite.get("ordre") or {}).get("phrase"):
                a = e["r"]
                self.c.liens._suites(qid, q, {"ordre": suite["ordre"], "retenir": []}, e, n)
                dit = {"maison": e["r"]} if e["r"] != a else {}
            with self.p.v:
                if not e.get("tete"):  # répondu sans la tête : la conversation le garde quand même
                    e["tete"] = self.e.s.dire(str(m.get("v") or q), e["r"], i, i, {"id": qid, "reponse": e["r"], **({"lots": [e["lot"]], "apres": e["r"]} if e.get("lot") else {}), **({"prets": e["prets"]} if e.get("prets") else {}), **({"questions": e["questions"], "reponse": e.get("sous") or ""} if e.get("questions") else {})}) if not essai else None
                elif dit:
                    self.e.s.corps(e["tete"], lambda k: k.update(reponse=dit["maison"], ordres=[]))
        except Exception as ex:
            self.o.log(f"page {qid} : impossible :", type(ex).__name__, ex)
            traceback.print_exc()
            with self.p.v:
                self.e.s.dire(str(m.get("v") or q), "Claude ne répond pas en ce moment.", i, i, {"id": qid, "reponse": "", "panne": 1})
        finally:
            with self.p.v:
                self.encours.pop(i, None)
                self.sales = True
                self.p._porte()
            self.publier()
            if hasattr(self.c, "fin_en_cours"):
                self.c.fin_en_cours()
            if e and e.get("tete") and not e.get("seul"):  # « seul » : la demande a déjà sa ligne dans l'échange
                self.au_fil(qid, e, n)

    def au_fil(self, qid, e, n):
        """0.65.0 : ce qu'il dit dans un sujet rejoint aussi l'échange général : il s'y retrouve, la mémoire de la nuit, les pouces et la revue le lisent."""
        try:
            with self.p.v:
                r = self.b.un("SELECT rowid AS n, * FROM echange WHERE rowid=?", e["tete"])
                p = self.b.chose(r["page"]) if r else None
            if not p or not hasattr(self.c, "noter_page"):
                return
            self.c.noter_page({"id": qid, "question": r["lui"][:400], "le": self.n().isoformat(timespec="seconds"), "pose": n.isoformat(timespec="seconds"), "sait": True, "voix": False, "essentiel": (r["toi"] or ("C'est parti." if e.get("lot") else "C'est noté."))[:400],
                               "tete": e["tete"], "lot": e.get("lot") or f"t{e['tete']}", "sj": {"r": p["id"], "t": p["titre"].lstrip("! ")[:60]}, **({"cout_eur": e["eur"], "ecrit_par": "Claude"} if e.get("eur") else {})}, n)
        except Exception as ex:
            self.o.log("page : pas rangé dans le fil :", type(ex).__name__, ex)


__all__ = ["Ecran", "TUILES", "PAGES", "vers_ligne"]
