"""0.60.0 — le pont : le socle (une base, un format, un chemin) branché sur l'app.

Toute demande que la maison ne sait pas faire seule passe ici : dite dans l'échange, à la voix, dans un sujet, un rappel ou l'agenda.
Le socle cherche, prépare un lot, le contrôle ; l'écran le montre ; la porte de la maison écrit après l'appui ; le pont relit et dit la vérité.
Un fil d'exécution à part suit les appuis et les retouches : ils n'attendent jamais qu'une réponse de Claude soit finie.
Interrupteur sans nouvelle version : demande de contrôle « ESSAI SOCLE OUI » ou « ESSAI SOCLE NON » (gardé dans pont.json)."""
import collections
import datetime as dt
import json
import re
import threading
import time
import traceback

import demandes_rappels
import ecran
import outils
import plus_tard
import reflexion
import revient
import signature
from savoir import plat
from socle import Socle, corriger, esprit, reprise
from socle.esprit import Esprit
from socle.maison import LISTE_LOTS
from socle.sources import UNITES, cle

CAPTEUR = "sensor.skynet_cerveau_lots"
TAILLE = 14500
FRAIS = 3 * 3600     # une proposition se corrige en parlant pendant trois heures, tant qu'elle est la dernière chose dite
GARDES = 24 * 3600   # un lot fini reste montré un jour (Annuler), puis l'échange n'en garde que la phrase
CONNUES = ("maison_en_clair", "regles_maison", "meteo", "erreurs_lecture", "agenda_du_foyer", "mode_invite_raison", "a_savoir_sur_la_maison", "ce_que_la_maison_comprend", "ce_que_tu_as_appris",
           "affaire_dont_il_parle", "deja_affiche", "recettes_et_missions")
AUTRES = {"name": "chercher", "description": "Ce que « trouver » n'a pas : echanges (ce qui s'est dit et fait avec SkyOS, 7 jours), missions (ce que SkyOS a préparé, en entier), recettes (idées, à cuisiner, consignes), affaires. « mots » vide = tout, le plus récent d'abord.",
          "input_schema": {"type": "object", "properties": {"ou": {"type": "string", "enum": ["echanges", "missions", "recettes", "affaires"]}, "mots": {"type": "string"}}, "required": ["ou"]}}
# « attends, mets pas dans mon drive » : un verbe qui défait, et rien d'autre que des mots vides ou les courses
ANNULE = re.compile(r"^(?:(?:non|oups|euh|mince|zut|attends?|stop|ah|oh|finalement|en fait|tu)\s+)*(?:(?:annule|enleve|retire|supprime|defais)\w*|(?:ne )?(?:(?:les?|l|la) )?(?:mets?|ajoutes?|rajoutes?) (?:(?:les?|l|la|ca) )?pas)\b\s*(.*)$")
VIDES = set("ca cela tout tous toute toutes les le la l dans sur mon ma mes au a du de des drive courses liste panier biocoop intermarche articles article stp svp finalement en fait ces cette chez moi maintenant pour instant y plait s il te".split())
COURSES = {"drive", "courses", "panier", "biocoop", "intermarche", "article", "articles"}
REPONSE = 3 * 3600   # une question garde ses réponses à toucher pendant trois heures
SORTE_ECRAN = {"suj": "sujets", "rap": "rappels", "ev": "agenda"}


class Pont:
    def __init__(self, c, o):
        """c : le cerveau. o : ce que main.py prête (lire_json, ecrire_json, log, maintenant, PlafondAtteint, outils, dossier)."""
        self.c, self.o = c, o
        self.d = o.lire_json("pont.json", {})
        self.v = threading.RLock()
        self.s, self.sig, self.vus = None, "", collections.deque(self.d.get("vus") or [], 300)
        self.sigs, self.t_suivi, self.t_recettes, self.panne = {}, 0.0, 0.0, ""
        self.a_faire = collections.deque()  # ce que seul le fil principal peut faire (le fil des échanges)
        self.marques = set()

    # ------------------------------------------------------------ vie du pont
    def demarrer(self):
        try:
            self.s = Socle(self.c.ha, self.o.dossier, None, (self.c.opts.get("prenom") or "lui").strip(), self.c.opts, lambda: self.o.maintenant(self.c.tz))
            self.s.lots.internes["recettes"] = self._recette
            self.penser_avec()
            threading.Thread(target=self._vivre, name="pont", daemon=True).start()
        except Exception as ex:  # l'app marche sans lui, par le chemin d'avant
            self.s, self.panne = None, f"{type(ex).__name__} : {ex}"
            self.o.log("socle : pas démarré :", ex)
            traceback.print_exc()

    def actif(self):
        return bool(self.s and self.d.get("actif") and self.d.get("pret"))

    def penser_avec(self):
        """0.63.0 : la tête (socle/esprit.py) : le sujet entier sous les yeux, demander avant de décider, le reste se range seul."""
        self.moment = {}
        s = self.s
        self.e = Esprit(s.base, s.registre, s.savoirs, s.lots, s.travail, self._planning, lambda: self.moment, self._ordre)
        s.travail.revient = self._revient
        self.suites = {}  # lot → ce qui se range une fois qu'il est écrit
        self.ecran = ecran.Ecran(self)  # 0.64.0 : les tuiles, les pages et les gestes

    def tete_actif(self):
        return bool(self.actif() and self.d.get("tete") and getattr(self, "e", None))

    def pour_la_tete(self, texte):
        return self.tete_actif() or bool(re.match(r"ESSAI[\s:,–-]*TETE ", texte))

    def regler_tete(self, oui):
        self.d["tete"] = bool(oui)
        self.d.pop("attend", None)
        if getattr(self, "ecran", None):
            self.ecran.sales, self.ecran.t_entrer = True, 0.0
        self._sauver()
        self.o.log("tête : " + ("en service" if oui else "coupée, la consigne d'avant reprend"))

    def _revient(self):
        n = self.o.maintenant(self.c.tz)
        return {k: revient.en_clair(x, n) for k, x in self.c.ce_qui_revient(n, 400).items()}

    def _planning(self):
        try:
            return self.c.lire_agenda(self.o.maintenant(self.c.tz), frais=False)
        except Exception as ex:
            self.o.log("tête : planning illisible :", ex)
            return None

    def _ordre(self, phrase):
        """La phrase, si la maison la comprend comme un ordre ; rien n'est lancé. Un rappel n'en est pas un : c'est un geste, il ne part pas deux fois."""
        if re.match(r"^(?:rappel|nouveau rappel|(?:mets|cr[ée]e|ajoute|programme)(?:[- ]moi)? un rappel)", str(phrase or "").strip(), re.I):
            return None
        try:
            v = self.c.a_blanc(phrase, self.o.maintenant(self.c.tz))
        except Exception as ex:
            self.o.log("tête : ordre pas essayé :", ex)
            return None
        return phrase if v and v["genre"] == "ordre" else None

    def regler(self, oui):
        self.d["actif"] = bool(oui)
        self._sauver()
        self.sig = ""
        self.o.log("socle : " + ("en service" if oui else "coupé, le chemin d'avant reprend"))

    def _sauver(self):
        self.d["vus"] = list(self.vus)
        self.o.ecrire_json("pont.json", self.d)

    def _vivre(self):
        time.sleep(3)
        while True:
            try:
                self.tour()
                self.panne = ""
            except Exception as ex:
                x = f"{type(ex).__name__} : {ex}"[:200]
                if x != self.panne:
                    self.panne = x
                    self.o.log("socle : tour impossible :", x)
                    traceback.print_exc()
                time.sleep(3)
            time.sleep(0.4)

    def _signature(self, e):
        s = self.c.ha.etat(e)
        return None if not s or s.get("state") in (None, "unavailable", "unknown") else f"{s.get('state')}|{s.get('last_updated')}"

    def tour(self):
        g = self._signature(LISTE_LOTS)
        if not g:  # sans la liste des appuis, rien ne peut être fait ni vérifié : le chemin d'avant sert
            if self.d.get("pret"):
                self.d["pret"] = False
                self._sauver()
                self.o.log("socle : la liste des lots manque, je m'arrête")
            return
        if not self.d.get("pret"):
            self.d["pret"] = True
            self._sauver()
        self._messages()
        with self.v:
            bouge = False
            if g != self.sigs.get(LISTE_LOTS) or self.s.lots.ouverts(("en_cours",)):
                bouge = self._avancer()
                self.sigs[LISTE_LOTS] = g
            if bouge or time.time() - self.t_suivi > 5:
                self.suivre()
            self._porte()
        self.publier()
        if getattr(self, "ecran", None):
            try:
                self.ecran.tour(time.time())
            except Exception as ex:  # l'écran d'avant et les lots continuent sans elle
                x = f"{type(ex).__name__} : {ex}"[:200]
                if x != self.sigs.get("ecran"):
                    self.sigs["ecran"] = x
                    self.o.log("écran : tour impossible :", x)
                    traceback.print_exc()
        n = self.o.maintenant(self.c.tz)
        if n.hour == 3 and self.d.get("nuit") != n.date().isoformat():
            self.d["nuit"] = n.date().isoformat()
            self._sauver()
            with self.v:
                R = self.s.nuit()
                K = reprise.reprendre(self.s.base, self.o.dossier)
            self.o.log(f"socle : nuit faite, {len(R['doublons'])} doublon(s), {R['perimes']} périmé(s), {sum(x == 'repris' for x in K.values())} ancien(s) fichier(s) suivi(s)")

    def _avancer(self):
        B = self.s.travail.avancer()
        for i in B:
            self._dire_au_fil(i)
        return bool(B)

    def suivre(self):
        """La base rejoint la maison ; une proposition pas encore acceptée est recalculée si la maison a bougé."""
        self.t_suivi = time.time()
        if self.s.maison.suivre(self.s.registre, self.s.savoirs):
            self._avancer()  # la porte note l'appui avant d'écrire : ce qu'on vient de lire est peut-être déjà son œuvre
            for i in self.s.lots.ouverts(("pret",)):
                self.s.lots.rafraichir(i)
        if time.time() - self.t_recettes > 60:
            self.t_recettes = time.time()
            e = self.c.ha.etat("sensor.skynet_cerveau_recettes")
            if e and e.get("last_updated") != self.sigs.get("recettes"):
                reprise.recettes(self.s.base, e.get("attributes") or {})
                self.sigs["recettes"] = e.get("last_updated")

    def _recette(self, chose, verbe):
        """Une idée de recette retirée par un lot : l'ancien morceau des recettes est prévenu, elle quitte ses écrans."""
        try:
            s = (self.c.recettes.d.get("semaine") or {})
            sem, _, pid = str(chose["ref"]).partition("/")
            i = next((k for k, p in enumerate(s.get("propositions") or []) if sem == str(s.get("id")) and pid in (str(p.get("id")), str(p.get("titre")))), None)
            if i is not None and verbe in ("retirer", "cocher"):
                self.c.recettes.commande(f"non {i}", self.o.maintenant(self.c.tz))
        except Exception as ex:
            self.o.log("socle : recette pas retirée des idées :", ex)

    # ------------------------------------------------------------ ce que la porte et l'écran reçoivent
    def _porte(self):
        """Un seul lot à la fois devant la porte : celui qui s'écrit, sinon celui qu'il regarde, sinon le dernier préparé."""
        L = self.s.lots
        if L.ouverts(("en_cours",)):
            return
        P = L.ouverts(("pret",))
        i = self.d.get("devant") if self.d.get("devant") in P else P[-1] if P else None
        if not i:
            return
        x = L.lire(i)
        if x["plus"].get("direct") and (self.o.maintenant(self.c.tz) - dt.datetime.fromisoformat(x["cree"])).total_seconds() > 120:  # une demande claire restée en route (panne) ne part plus toute seule
            x["plus"]["direct"] = False
            L.ecrire(x)
        p = L.pour_la_porte(i)
        if p["sorte"] == "direct" and not p["ops"]:  # demandé clairement, et tout se passe dans la base : rien à écrire dans la maison
            if L.oui(i, x["empreinte"]):
                L.verifier(i)
                self._dire_au_fil(i)
            return
        if self.sigs.get("porte") != (i, x["empreinte"]):
            L.maison.publier(L.pour_la_porte(i))
            self.sigs["porte"] = (i, x["empreinte"])

    def vues(self):
        """Les lots à montrer, du plus récent au plus ancien, dans la place d'un capteur."""
        lim = (self.o.maintenant(self.c.tz) - dt.timedelta(seconds=GARDES)).isoformat(timespec="seconds")
        with self.v:
            I = [r["id"] for r in self.s.base.lire("SELECT id FROM lot WHERE etat IN ('pret','en_cours') OR (maj>=? AND etat IN ('verifie','partiel','annule')) ORDER BY etat IN ('pret','en_cours') DESC, maj DESC LIMIT 12", lim)]
            V = [self.s.lots.vue(i) for i in I]
            for v in V:  # « direct » pour l'écran : il part tout seul, rien à demander
                v["direct"] = v["etat"] == "pret" and self.s.lots.pour_la_porte(v["id"])["sorte"] == "direct"
        R, reste = {}, TAILLE - 700
        for v in V:
            v = dict({k: x for k, x in v.items() if x not in (None, "", [], {}, False) and k not in ("demande", "nom", "sujet", "dit" if v["etat"] == "pret" else "reponse")}, q=v["nom"])
            v["lignes"] = [{k: x for k, x in g.items() if x not in (None, "") and not (k in ("w", "a", "pr", "pf", "pu", "pl") and v["etat"] in ("verifie", "annule"))} for g in v.get("lignes") or []]
            for coupe in ((), ("w",), ("w", "pr", "pf", "pl", "o"), ("w", "pr", "pf", "pl", "o", "a", "d", "quoi", "pu")):
                x = dict(v, lignes=[{k: y for k, y in g.items() if k not in coupe} for g in v["lignes"]])
                t = len(json.dumps(x, ensure_ascii=False).encode()) + 20
                if t <= reste:
                    R[v["id"]], reste = x, reste - t
                    break
        return R

    def garde(self):
        """Ce que SkyOS garde et qui n'a sa place dans aucune liste de la maison."""
        with self.v:
            return [{k: v for k, v in {"id": c["id"], "k": c["sorte"], "t": c["titre"][:90], "s": str(c["plus"].get("detail") or c["qui"] or "")[:120], "q": (c["debut"] or "")[:16]}.items() if v}
                    for c in self.s.base.choses(source="base", etats=("propose", "valide"), n=60)][:40]

    def publier(self):
        V, G = self.vues(), self.garde()
        while G and len(json.dumps([V, G], ensure_ascii=False).encode()) > TAILLE:
            G.pop()
        a = {"friendly_name": "SkyOS · propositions", "icon": "mdi:playlist-check", "actif": self.actif(), "ordre": list(V), "lots": V, "garde": G, "dites": (self.d.get("dites") or [])[-8:]}
        g = json.dumps(a, ensure_ascii=False, sort_keys=True)
        if g != self.sig:
            self.c.ha.publier(CAPTEUR, str(sum(v["etat"] == "pret" for v in V.values())), a)
            self.sig = g

    def republier(self):
        """Home Assistant a redémarré : ses capteurs sont vides."""
        self.sig = ""
        self.sigs.pop("porte", None)
        if getattr(self, "ecran", None):
            self.ecran.sig, self.ecran.sales = {}, True

    def _dire_au_fil(self, i):
        with self.v:
            x = self.s.lots.lire(i)
            if not x or x["etat"] not in ("verifie", "partiel"):
                return
            if i in getattr(self, "suites", {}):
                r, demande = self.suites.pop(i)
                self.e.suite(r, demande)
            if getattr(self, "ecran", None):
                self.ecran.sales, self.ecran.t_entrer = True, 0.0  # une liste défaite redevient prête tout de suite
            if x["plus"].get("lignes"):  # une ligne défaite : le reste est toujours fait, l'échange le montre déjà
                return
            i, dit = x["plus"].get("annule") or i, self.s.lots.dire(i)
        self.a_faire.append(lambda: self.c.marquer_fil_lot(i, dit))

    def vider(self):
        """Appelé par le fil principal, seul écrivain du fil des échanges."""
        while self.a_faire:
            try:
                self.a_faire.popleft()()
            except Exception as ex:
                self.o.log("socle : échange pas mis à jour :", ex)

    # ------------------------------------------------------------ ce que l'écran demande : « §lot {…} », par le canal des demandes
    def _messages(self):
        liste = self.c.opts.get("liste_demandes") or "todo.skynet_demandes"
        g = self._signature(liste)
        if not g or g == self.sigs.get(liste):
            return
        r = self.c.ha.lire("todo", "get_items", {"entity_id": liste, "status": ["needs_action"]}) or {}
        self.sigs[liste] = g
        for it in (r.get(liste) or {}).get("items", []):
            u = it.get("uid")
            if not u or u in self.vus or not re.search(r"§(?:lot|tete) |\\u00a7(?:lot|tete) ", it.get("description") or ""):
                continue
            self.vus.append(u)
            self._sauver()
            try:
                d = json.loads(it["description"])
                t = str(d.get("texte") or "")
                q = getattr(self.c, "signatures", None)
                if q and not signature.demande_permise(q.ligne(liste, it), str(it.get("summary") or ""), d, t):  # 0.75.0 : le refus est dit et noté par le fil principal
                    continue
                if t.startswith(("§lot ", "§tete ")):
                    q = dt.datetime.fromisoformat(d["le"])
                    n = self.o.maintenant(self.c.tz)
                    if (n - (q if q.tzinfo else q.replace(tzinfo=self.c.tz))).total_seconds() < 300:
                        x = str(it.get("summary") or ""), json.loads(t.split(" ", 1)[1])
                        if t.startswith("§lot "):
                            self.message(*x)
                        elif self.tete_actif():
                            self.ecran.message(*x)
            except Exception as ex:
                self.o.log("socle : geste de l'écran pas compris :", ex)
                traceback.print_exc()

    def message(self, qid, m):
        """{"id": lot, "f": voir | non | annuler | reessayer} ; {"id": lot, "r": [retouches]} ; {"f": oublier, "c": chose}. « dites » : l'écran sait que c'est pris en compte."""
        L, i, f, ok = self.s.lots, str(m.get("id") or ""), m.get("f") or "", True
        with self.v:
            if m.get("r"):
                ok = L.retoucher(i, [x for x in m["r"][:60] if isinstance(x, dict)])
                self.d["devant"] = i
            elif f == "voir":
                self.d["devant"] = i
            elif f == "non":
                L.abandonner(i)
                self.a_faire.append(lambda: self.c.marquer_fil_lot(i, "Laissé, rien n'a été fait."))
            elif f == "annuler":
                a = L.annuler(i)
                ok = bool(a)
                self.d["devant"] = a or self.d.get("devant")
            elif f == "reessayer":
                ok = L.reessayer(i) == "reprise"
                if ok:
                    L.maison.publier(L.pour_la_porte(i))
            elif f == "oublier":
                c = self.s.base.chose(str(m.get("c") or ""))
                ok = bool(c and c["source"] == "base")
                if ok:
                    self.s.base.poser({"id": c["id"], "etat": "retire"}, qui="lui")
            self._porte()
        self.d["dites"] = ((self.d.get("dites") or []) + [[qid, 1 if ok else 0]])[-8:]
        self._sauver()
        self.publier()

    # ------------------------------------------------------------ une demande
    def _tete(self, n, modele, effort, etape, tache, qid):
        t = outils.Outils(self.c, self.o.outils, n)
        compte = {"eur": 0.0, "tours": 0}
        defs = [y for y in outils.DEFINITIONS if y["name"] != "chercher"] + [AUTRES, outils.WEB]

        def tete(consigne, donnees, demande, schema, vue):
            def executer(nom, e):
                if nom in ("trouver", "ouvrir", "prix"):
                    self.c.en_cours(dit=etape(nom, e), src="")
                    t.vus.append((nom, " ".join(str(v) for v in (e or {}).values())[:80]))
                    with self.v:
                        r = vue.executer(nom, e, t.executer)
                    if isinstance(r[0], str):
                        t.lu.append(r[0])
                    return r
                return t.executer(nom, e)
            t.lu.append(donnees)
            self.v.release()  # la maison et les appuis continuent pendant que Claude réfléchit
            try:
                r, usd, k = reflexion.converser(self.o.outils, self.c.opts, self.c.dep, n.date().isoformat(), tache, modele, effort, consigne, "Données du moment :\n" + donnees, "Il te dit : " + demande, schema,
                                                vue.OUTILS + defs, executer, 16000, reprises=1, note=t.vus)
            finally:
                self.v.acquire()
            if signature.a_ouvert(t.vus):  # 0.75.0 : il a lu un mail ou une page : ni ordre ni chose à retenir sans son Oui
                r = dict(r, _ouvert="un mail" if any(a in ("ouvrir_mail", "gmail") for a, _ in t.vus) else "une page", **({"clair": False} if "clair" in r else {}))
            compte["eur"] += usd
            compte["tours"] += k
            self.o.log(f"{tache} {qid} : socle, {len(donnees)} caractères donnés, {k} aller(s)-retour(s), {', '.join(a for a, _ in t.vus) or 'aucune recherche'}")
            return r
        return tete, t, compte

    @staticmethod
    def _etape(nom, e):
        s = str((e or {}).get("sorte") or "")
        return {"mail": "Je cherche dans tes mails", "rappel": "Je regarde tes rappels", "article": "Je regarde tes courses", "evenement": "Je regarde l'agenda"}.get(s, {"prix": "Je regarde les prix", "ouvrir": "J'ouvre ce qui en parle"}.get(nom, "Je cherche"))

    def demander(self, qid, demande, n, sujet=None, plus=None, corrige=None, modele="claude-sonnet-5-6", effort="medium", tache="questions", blanc=False, lui=None, page=None):
        """→ (ce que rend le socle, euros en dollars, le jeu d'outils). blanc : un contrôle, rien ne reste."""
        tete, t, compte = self._tete(n, modele, effort, self._etape, tache, qid)
        essai = blanc and re.match(r"(?:ESSAI[\s:,–-]*)?TETE ", demande)  # un contrôle peut l'essayer même éteinte
        if self.tete_actif() or essai:
            demande = re.sub(r"^ESSAI[\s:,–-]*", "", demande[essai.end():] if essai else demande)
            return self._penser(tete, demande, sujet, plus, corrige, blanc, qid, lui, page), compte["eur"], t
        with self.v:
            self.suivre()
            self.s.travail.cerveau = tete
            try:
                r = self.s.travail.demander(demande, sujet, plus, corrige)
            finally:
                self.s.travail.cerveau = None
            if r["lot"]:
                L = self.s.lots.lire(r["lot"])
                r["n"] = len(L["gestes"])
                if blanc and r.get("meme"):
                    r["blanc"], r["lot"] = ["la même proposition"], None
                elif blanc:
                    r["blanc"] = [f"{g['verbe']} {g.get('sorte') or ''} {g.get('titre') or (self.s.base.chose(g.get('id')) or {}).get('titre') or ''}".strip()[:90] + ("" if g["etat"] != "bloque" else " (bloqué)") for g in L["gestes"]]
                    self.s.lots.abandonner(r["lot"], "skynet")
                    r["lot"] = None
                else:
                    self.d["devant"] = r["lot"]
                    self.d.setdefault("contexte", {})[r["lot"]] = sujet or ""
                    self.d["contexte"] = dict(list(self.d["contexte"].items())[-40:])
                    self._sauver()
                    self._porte()
        if r["lot"]:
            self.publier()  # l'écran doit déjà l'avoir quand la réponse arrive
        return r, compte["eur"], t

    # ------------------------------------------------------------ 0.63.0 : la tête, et ce qu'elle demande
    def _instant(self, plus, corrige):
        """Ce que la maison sait dire de l'instant, court : la tête lit le reste dans le sujet et avec ses outils."""
        p = plus or {}
        x = {"La maison en ce moment": p.get("maison_en_clair"), "Météo": p.get("meteo"), "Pourquoi le mode invité": p.get("mode_invite_raison"), "Pas lu à l'instant": p.get("erreurs_lecture"), "Ce qu'il faut savoir sur cette maison": p.get("a_savoir_sur_la_maison"), "Recettes et recherches en cours": p.get("recettes_et_missions")}
        if not x["La maison en ce moment"]:
            try:
                x["La maison en ce moment"] = self.c.savoir.lire(self.o.maintenant(self.c.tz)).contexte()
            except Exception as ex:
                self.o.log("tête : maison pas lue :", type(ex).__name__)
        L = self.s.lots.lire(corrige) if corrige else None
        if L and L["etat"] == "pret":
            x["Ce que tu lui as proposé et qu'il n'a pas encore accepté"] = [self.s.lots.vue(corrige)["nom"]] + [f"- {g['verbe']} {g.get('titre') or (self.s.base.chose(g.get('id')) or {}).get('titre') or ''}" for g in L["gestes"] if g["garde"]]
        return {k: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) and k == "Météo" else v for k, v in x.items() if v}

    def _penser(self, tete, demande, sujet, plus, corrige, blanc, qid="", lui=None, page=None):
        e, ou = self.e, page or sujet  # 0.70.0 : il parle dans le sujet « ou », « sujet » est ce qu'il a sous les yeux
        with self.v:
            self.suivre()
            self.moment = self._instant(plus, corrige)
            s = e.s.courant(sujet)
            D, vue = e.dossier(demande, s, sujet)
            o = tete(e.consigne(), D, demande, esprit.SCHEMA, vue)
            if blanc:
                try:
                    with self.s.base.ensemble():
                        r = e.recevoir(o, vue, demande, s, sujet)
                        L = [x for x in [r["lot"], r["a_confirmer"]] + [p["lot"] for p in r["previent"]] if x]
                        G = [f"{g['verbe']} {g.get('sorte') or ''} {g.get('titre') or (self.s.base.chose(g.get('id')) or {}).get('titre') or ''}".strip()[:90] + ("" if g["etat"] != "bloque" else " (bloqué)") for i in L for g in self.s.lots.lire(i)["gestes"]]
                        r = dict(self._rendre(r, demande, None), lot=None, blanc=G, n=len(G))
                        raise _Rien
                except _Rien:
                    return r
            r = e.recevoir(o, vue, demande, s, sujet)
            if corrige and r["lot"] and corrige != r["lot"]:
                self.s.lots.abandonner(corrige, "skynet")
            self._en_suspens(r, ou)
            if r.get("liste") and (r["lot"] or r["a_confirmer"]):
                l = self.s.base.chose(r["liste"])
                self.ecran.ajoutee(l, r["lot"] or r["a_confirmer"], len(e.articles(l)))
            z = self._rendre(r, demande, ou or "echange")
            z["_tete"] = r["_e"] = self.ecran.noter(r, z, lui or demande, qid, ou or "echange", page)
            if r["lot"]:
                self.suites[r["lot"]] = (r, demande)
                self.d["devant"] = r["lot"]
                self.d.setdefault("contexte", {})[r["lot"]] = r["sujet"] or ou or ""
                self.d["contexte"] = dict(list(self.d["contexte"].items())[-40:])
            elif r.get("force") and r["a_confirmer"] and not r["sujet"]:  # le sujet naîtra de son Oui : ce qui va dedans l'attend
                self.suites[r["a_confirmer"]] = (dict(r, lot=r["a_confirmer"]), demande)
            else:
                e.suite(r, demande)
            self._sauver()
            self._porte()
            self.ecran.sales = True
        if z["lot"]:
            self.publier()
        return z

    def _en_suspens(self, r, page):
        """0.66.0 : ce qu'on lui demandait de confirmer ici et qu'il n'a pas confirmé. Une nouvelle proposition prend sa place ; sinon la question reste devant lui."""
        if not page:
            return
        for x in reversed(self.s.lots.ouverts(("pret",))):
            L = self.s.lots.lire(x)
            if x in (r["lot"], r["a_confirmer"]) or x in [p["lot"] for p in r["previent"]] or not self.ecran._echange_de(x) or (self.d.get("contexte") or {}).get(x, L["sujet"]) not in (page, r["sujet"]) and L["sujet"] not in (page, r["sujet"]) or self.s.lots.pour_la_porte(x)["sorte"] == "direct":
                continue
            if r["lot"] or r["a_confirmer"] or r["questions"]:
                self.s.lots.abandonner(x, "skynet")
            elif L["gestes"] or L["plus"].get("annule"):
                r["a_confirmer"], r["confirmer"] = x, self.e.a_confirmer(x)

    def _rendre(self, r, demande, lieu):
        """Ce que la tête rend, dit avec les écrans d'aujourd'hui : une chose à lui demander à la fois, avec ses réponses à toucher."""
        I = []
        for x in r["previent"]:
            I.append({"q": f"{x['qui']} t'attend{'' if plat(x['qui']) in plat(x['quoi']) else ' pour « ' + x['quoi'] + ' »'} : tu préviens, et je décale ?", "choix": [x["quand"][:1].upper() + x["quand"][1:] or "Je décale", "On voit ce soir"], "lot": x["lot"], "quoi": x["quoi"], "sorte": "previent"})
        if r["a_confirmer"]:
            dit = " ; ".join(re.sub(r"^(coché|retiré) : (.+)$", lambda m: f"{'je coche' if m[1] == 'coché' else 'je retire'} " + (m[2] if re.match(r"\d+ articles", m[2]) else f"« {m[2]} »"), x) for x in r.get("confirmer") or [])
            if dit:
                I.append({"q": dit[:1].upper() + dit[1:] + " ?", "choix": ["Oui", "Non"], "lot": r["a_confirmer"], "sorte": "confirmer"})
        I += [dict({"q": q["texte"], "choix": q["choix"] or [], "sorte": "question"}, **({"compteur": 1} if q.get("compteur") else {}), **{k: q[k] for k in ("rien", "liste", "ordre") if q.get(k)}) for q in r["questions"]]
        T = [r["reponse"]] + ([f"D'abord : {r['aller']}."] if r["aller"] else [])
        fait = [x for x in r["fait"] if x.startswith(("mode invité", "robot du bas"))]  # le reste se lit sur les lignes du lot, juste dessous
        if lieu is not None:
            A = self.d.setdefault("attend", {})
            A.pop(lieu, None)
            if I:
                A[lieu] = {"le": self.o.maintenant(self.c.tz).isoformat(timespec="seconds"), "items": I, "dit": []}
            self.d["attend"] = dict(list(A.items())[-12:])
        return {"lot": r["lot"], "reponse": "\n".join(x for x in T if x), "question": I[0]["q"] if I else "", "choix": I[0]["choix"] if I else [], "fait": fait, "ordre": "" if I and I[0]["sorte"] == "question" and not r["ordres"] else " et ".join(r["ordres"]), "clair": True, "refs": r["refs"], "mission": r["recherche"] if not r["lot"] else "", "lignes": [{"date": y["quand"][:10], "heure": y["quand"][11:16], "quoi": y["quoi"], "ref": y["ref"]} for y in r.get("lignes") or []], "a_copier": [], "module": "", "manque": ""}

    def mission_de(self, mid, echange):
        """La recherche demandée au milieu d'un sujet y revient."""
        with self.v:
            e = self.s.base.un("SELECT sujet FROM echange WHERE rowid=?", echange)
            if e and e["sujet"]:
                self.d["missions_de"] = dict(list((self.d.get("missions_de") or {}).items())[-30:], **{mid: e["sujet"]})
                self._sauver()

    def attendu(self, lieu):
        """Ce que SkyOS vient de lui demander à cet endroit, s'il peut encore y répondre."""
        A = (self.d.get("attend") or {}).get(lieu)
        if not A or not self.tete_actif() or (self.o.maintenant(self.c.tz) - dt.datetime.fromisoformat(A["le"])).total_seconds() > REPONSE:
            return None
        return A

    def toucher(self, texte, lieu="echange"):
        """Une réponse touchée. → {« texte », « choix », « lot »} : fait ici, sans Claude ; une phrase : ses réponses réunies, à la tête de continuer ; None : il parle d'autre chose."""
        with self.v:
            A = self.attendu(lieu)
            if not A:
                return None
            m = re.match(r"^À propos de tes questions : (.+)$", texte, re.S)
            if m:  # 0.64.0 : l'écran les a posées une à une ; ses réponses arrivent ensemble
                Q, R = [x for x in A["items"] if x["sorte"] == "question"], [y.strip() for y in m[1].split(" ; ")]
                if not Q:
                    return m[1]
                if len(R) == len(Q) and all(x.get("ordre") for x in Q) and not A["dit"]:  # 0.75.0 : il dit oui ou non à un ordre : la maison le fait, Claude n'y revient pas
                    A["items"] = [x for x in A["items"] if x["sorte"] != "question"]
                    if not A["items"]:
                        self.d["attend"].pop(lieu, None)
                    self._sauver()
                    return self._oui_ordre([x for x, y in zip(Q, R) if plat(y) == "oui"])
                z = self._sans_claude(A, Q, R, lieu)
                if z:
                    return z
                A["items"] = [x for x in A["items"] if x["sorte"] != "question"]
                D = A["dit"] + [[x["q"], y] for x, y in zip(Q, R)] + [["", y] for y in R[len(Q):]]
                A["dit"] = []
                if not A["items"]:
                    self.d["attend"].pop(lieu, None)
                self._sauver()
                return " ; ".join(f"{q} {y}".strip() for q, y in D) if len(D) > 1 else D[0][1]
            x = next((x for x in A["items"] if any(plat(c) == plat(texte) for c in x["choix"])), A["items"][0]) if A["items"] else None
            k = next((c for c in x["choix"] if plat(c) == plat(texte)), None) if x else None
            if not k:
                return None
            A["items"].remove(x)
            dit, lot = "", None
            if x.get("ordre") and not A["dit"] and not A["items"]:
                self.d["attend"].pop(lieu, None)
                self._sauver()
                return self._oui_ordre([x] if k == x["choix"][0] else [])
            if x["sorte"] == "question":
                A["dit"].append([x["q"], k])
            else:
                oui = k == x["choix"][0]
                L = self.s.lots.lire(x["lot"])
                if L and L["etat"] == "pret" and oui:  # il vient de le dire du doigt : la porte l'écrit sans le redemander
                    L["plus"]["direct"] = True
                    self.s.lots.ecrire(L)
                    self.d["devant"] = lot = x["lot"]
                    self.sigs.pop("porte", None)  # déjà devant la porte comme une question : elle doit la relire comme un oui
                    self.ecran._repondu(x["lot"], 1, True)
                    dit = "C'est décalé. Tu préviens." if x["sorte"] == "previent" else "C'est noté."
                elif L and L["etat"] == "pret":
                    self.s.lots.abandonner(x["lot"])
                    dit = "Je le laisse." if x["sorte"] == "confirmer" else "On voit ça ce soir à 19:30."
                    self.ecran._repondu(x["lot"], 3 if x["sorte"] == "previent" else 2, False)
                    if x["sorte"] == "previent":
                        self.ecran.ce_soir(L)
                else:
                    dit = "C'est déjà réglé."
            y = A["items"][0] if A["items"] else None
            if not y:
                (self.d.get("attend") or {}).pop(lieu, None)
            self._sauver()
            self._porte()
            if not y and A["dit"]:
                return " ; ".join(f"{q} {r}" for q, r in A["dit"]) if len(A["dit"]) > 1 else A["dit"][0][1]
        self.publier()
        return {"texte": "\n".join(z for z in (dit, y and y["q"]) if z), "choix": y["choix"] if y else [], "lot": lot}

    @staticmethod
    def _oui_ordre(L):
        """0.75.0 : → « ordre » : la phrase à dire à la maison, comme s'il venait de la dire lui-même."""
        P = " et ".join(p for x in L for p in x["ordre"])
        return {"texte": "" if P else "Je ne lance rien.", "choix": [], "lot": None, "ordre": P}

    def _sans_claude(self, A, Q, R, lieu):
        """0.66.0 : les réponses touchées dont la suite est déjà connue. Rien à changer, ou la liste prête à ajouter : fait ici, tout de suite."""
        if A["dit"] or len(R) != len(Q):
            return None
        rien = lambda x, y: any(plat(y) == plat(z) for z in x.get("rien") or [])
        L = self.e.liste(self.e.s.courant(lieu)) if lieu != "echange" and len(Q) == 1 and Q[0].get("liste") and plat(Q[0]["liste"]) == plat(R[0]) else None
        if not L and not all(rien(x, y) for x, y in zip(Q, R)):
            return None
        lot = None
        if L:
            ok = self.ecran.g_ajoute({"m": L["id"], "tu": 1})
            if not ok:
                return None
            lot = ok[1]
            x = self.s.lots.lire(lot)
            x["plus"].update(vu=True)
            x["plus"].pop("appui", None)
            self.s.lots.ecrire(x)
        A["items"] = [x for x in A["items"] if x["sorte"] != "question"]
        if not A["items"]:
            (self.d.get("attend") or {}).pop(lieu, None)
        self._sauver()
        self._porte()
        return {"texte": "" if lot else "D'accord, je ne change rien.", "choix": [], "lot": lot}

    def _annule_dit(self, q, x):
        """0.66.0 : « attends, mets pas dans mon drive », « annule » juste après un ajout : c'est ce qui vient d'être fait qui se défait, sans Claude. → (phrase, lot) ou None."""
        m = ANNULE.match(plat(q))
        if not m or set(m[1].split()) - VIDES or {"drive", "biocoop"} <= set(m[1].split()):
            return None
        E = self.e.s.echanges(x["id"], 1)
        if not E or not E[0]["corps"].get("lots") or (self.s.base.horloge() - dt.datetime.fromisoformat(E[0]["le"])).total_seconds() > 600:
            return None
        i = E[0]["corps"]["lots"][-1]
        L = self.s.lots.lire(i)
        A = [g for g in L["gestes"] if g["verbe"] == "ajouter" and g.get("sorte") == "article" and g["etat"] in ("fait", "deja")] if L else []
        if not L or L["plus"].get("annule") or set(m[1].split()) & COURSES and not A or not (a := self.s.lots.annuler(i)):
            return None
        y = self.s.lots.lire(a)
        y["plus"]["direct"] = True
        self.s.lots.ecrire(y)
        self.d["devant"] = a
        self.sigs.pop("porte", None)
        seuls = len(A) == len([g for g in L["gestes"] if g["etat"] in ("fait", "deja")])
        deux = len({g.get("range") for g in A}) > 1
        liste = [c["id"] for c in self.s.base.choses("prete") if c["plus"].get("lot") == i]
        n = len(A)
        return (f"{n} article{'s' if n > 1 else ''} retiré{'s' if n > 1 else ''} de tes courses" + (", Drive et Biocoop" if deux else "") + "." if seuls and A else "C'est annulé.") + (" La liste reste prête ici." if liste else ""), a, liste

    def _corrige_liste(self, q, x):
        """0.66.0 : « enlève le bacon », « 2 cheddar », « ajoute des citrons » : la liste prête de ce sujet se corrige en le disant, sans Claude."""
        c = self.e.liste(x)
        W = self.ecran.rangees(c) if c else []
        if not W:
            return None
        k = corriger.corriger([{k: v for k, v in {"n": i, "verbe": "ajouter", "sorte": "article", "titre": w["t"], "nombre": w.get("n"), "quantite": w.get("q"), "unite": w.get("u")}.items() if v is not None} for i, w in enumerate(W)], q)
        if not k or k[0] == "non":
            return None
        R = []
        for r in k[0]:
            v = r.get("ajouter") or r
            y = {a: b for a, b in {"t": v.get("titre"), "n": v.get("nombre"), "m": {"drive": "D", "biocoop": "B"}.get(v.get("ou"))}.items() if b}
            if v.get("quantite"):
                u = UNITES.get(cle(v.get("unite")))
                y.update(q=v["quantite"] * (u[1] if u else 1), u=u[0] if u else v.get("unite") or "")
            if "garde" in v:
                y["off"] = 0 if v["garde"] else 1
            R.append(["+" if "ajouter" in r else r["n"], y])
        return (k[1], c["id"]) if self.ecran.g_liste({"m": c["id"], "W": R}) else None

    def lot_local(self, demande, gestes, dit, clair, sujet=None, blanc=False):
        """0.61.0 : une petite écriture que le code a comprise seul. Même chemin que celles de Claude. Une ligne que la maison refuse : None, et Claude reprend."""
        with self.v:
            i = self.s.lots.preparer(demande, list(gestes), sujet=(sujet or {}).get("id"), reponse=dit, direct=clair)
            x = self.s.lots.lire(i)
            mal = any(g["etat"] == "bloque" for g in x["gestes"])
            if mal or blanc:
                self.s.lots.abandonner(i, "skynet")
            if mal:
                return None
            if not blanc:
                self.d["devant"] = i
                self.d.setdefault("contexte", {})[i] = (sujet or {}).get("id") or ""
                self._sauver()
                self._porte()
        if not blanc:
            self.publier()
        r = {"essentiel": dit, "sous": "", "lignes": [], "sait": True, "bouton": "", "action": {"type": "aucune", "titre": "", "quand": "", "cible": ""}, "texte": dit,
             "texte_court": dit + ("" if clair else " Ouvre SkyOS pour dire oui."), "sources": []}
        return dict(r, essentiel="Essai : " + dit) if blanc else dict(r, lot=i)

    LISTE = re.compile(r"^(?:(?:ok|et|bon) )*(?:(?:montre|affiche|redonne|donne|remontre|remets|ouvre|envoie|je veux(?: voir)?|je peux voir|tu as|t as|ou est|elle est ou|c est quoi) ?(?:moi )?)?(?:toute )?(?:la|cette|ma|ta) liste(?: (?:de courses|des courses|d ingredients|des ingredients|complete|entiere|prete))?(?: (?:elle est ou|stp|entiere|complete))*$")
    TARD = re.compile(r"^(?:(?:ok|oui|non|bon|plutot|pas maintenant|on (?:verra|voit|regarde|regardera|fera|fait|en reparle)|je (?:verrai|regarderai|ferai)|reparle(?: moi| m)?(?: en)?|remets|repousse|decale|reporte|garde|laisse|rappelle(?: le| la)? moi|remontre(?: le| la)? moi|ca|cela|le|la|a|pour|ca attendra) )*ORDRE$")

    def _sous_la_main(self, q, x, n, essai):
        """0.68.0 : « la liste », « demain », « on verra samedi matin », dits dans une page : la réponse est déjà là. Au moindre mot de plus, la tête reprend."""
        q = re.sub(r"^\(À propos de « .{1,200}? »\) ", "", q)
        t = plat(q)
        if not t or len(t.split()) > 9:
            return None
        with self.v:
            s = self.e.s.tete(x["id"]) or x
            if self.LISTE.match(t):
                c = self.e.liste(s)
                return {"r": "La voilà.", "eur": 0, "prets": [c["id"]]} if c else None
            tard = re.sub(r"\bplus tard$", "ORDRE", t)
            z = None if tard != t else plus_tard.lire(q.rstrip(" .!"), n)
            if z and not z.get("quand") and not z.get("flou"):
                return None
            reste = plat(z["phrase"]) if z else tard
            if not self.TARD.match((reste + " ORDRE").strip() if z else reste):
                return None
            jour = not z or bool(z.get("flou") and not z["flou"][1])
            d = None if not z else z.get("quand")
            if z and not d:
                j = plus_tard._jour(z["flou"][0], n) or n.date()
                h = {"matin": 8, "midi": 12, "soir": 19}.get(z["flou"][1].split(" ")[-1], 14 if "midi" in z["flou"][1] else 8)
                d = dt.datetime.combine(j, dt.time(h), n.tzinfo)
            if d and d <= n:
                return None
            M = [c for c in [x] + self.e.s.morceaux(s["id"]) if c["sorte"] in ("prete", "question") and c["etat"] == "valide" and not c["plus"].get("choisi")]
            seul = x["sorte"] == "rappel"  # 0.70.0 : c'est lui qu'il a sous les yeux, dans son sujet ou pas
            if not M and not seul or x["sorte"] == "routine":
                return None
            if seul and d and jour and len(x["debut"] or "") > 10:  # le jour dit, son heure à lui
                d = dt.datetime.combine(d.date(), dt.time.fromisoformat(x["debut"][11:16]), n.tzinfo)
            if essai:
                return {"r": "Essai : remis" + (" " + plus_tard.dire(d, n) if d else ""), "eur": 0}
            if not seul:
                self.e.ranger(d.isoformat()[:16] if d else "oui", s["id"])
                self._sauver()
                self.ecran.sales = True
        if seul:
            r = self.lot_local(q, [{"verbe": "changer", "id": x["id"], "quand": d.isoformat()[:16]}], f"Je te le rappelle {plus_tard.dire(d, n)}.", True, x) if d else None
            if not r:
                return None
            with self.v:
                self.e.ranger(d.isoformat()[:16], s["id"])
            return {"r": r["texte"], "eur": 0, "lot": r["lot"]}
        self.publier()
        return {"r": f"D'accord, je te le remontre {plus_tard.dire(d, n)}." if d else "D'accord, je le garde ici sans t'en reparler.", "eur": 0}

    def _ce_rappel(self, q, x, n, essai):
        """0.70.0 : « c'est fait », « décale-le à mercredi 13 h », dits devant un rappel : le même geste partout, sans Claude."""
        if x["sorte"] not in ("rappel", "routine") or x["etat"] != "valide":
            return None
        q = re.sub(r"^\(À propos de « .{1,200}? »\) ", "", q)
        d = demandes_rappels.comprendre(f"À propos du rappel « {x['titre'].lstrip('! ')[:110]} » : {q}", n) or {}
        if d.get("type") == "cocher":
            g, dit = {"verbe": "cocher", "id": x["id"]}, "C'est coché."
        elif d.get("type") == "decaler":
            a = dt.datetime.fromisoformat(x["debut"][:16]).replace(tzinfo=n.tzinfo) if len(x["debut"] or "") > 10 else None
            k = demandes_rappels.lire_report(d["w"], n, a)
            if not k or k <= n:
                return None
            g, dit = {"verbe": "changer", "id": x["id"], "quand": k.isoformat()[:16]}, f"Je te le rappelle {plus_tard.dire(k, n)}."
        else:
            return None
        s = self.e.s.tete(x["id"]) or x
        r = self.lot_local(q, [g], dit, True, s, essai)
        return r and dict({"r": r["texte"], "eur": 0}, **({"lot": r["lot"]} if r.get("lot") else {}))

    def _rappel(self, qid, q, x, n, essai):
        """0.68.0 : « rappel pour 17 h : le mail du boulot », dit depuis un sujet."""
        f = getattr(self.c, "rappel_de_page", None)
        q = re.sub(r"^\(À propos de « .{1,200}? »\) ", "", q)
        if not f:
            return None
        with self.v:
            s = self.e.s.tete(x["id"]) or x
            dedans = ", ".join(dict.fromkeys(c["titre"] for c in self.e.s.morceaux(s["id"])))
        try:
            return f(qid, q, n, s, dedans, essai)
        except self.o.PlafondAtteint:
            raise
        except Exception as ex:
            self.o.log("rappel depuis un sujet : pas lu, la tête reprend :", type(ex).__name__, ex)
            return None

    def ouverte(self, sujet="", ids=()):
        """La proposition qu'il a sous les yeux et qu'il peut corriger en parlant."""
        n = self.o.maintenant(self.c.tz)
        for i in ids:
            x = self.s.lots.lire(i) if i else None
            if x and x["etat"] == "pret" and (n - dt.datetime.fromisoformat(x["maj"])).total_seconds() < FRAIS:
                return x
        return None

    def corriger(self, lot, phrase):
        """Une correction que le code comprend seul : gratuite. → la phrase à dire, ou None."""
        with self.v:
            x = self.s.lots.lire(lot)
            r = corriger.corriger(x["gestes"], phrase) if x and x["etat"] == "pret" else None
            if not r:
                return None
            if r[0] == "non":
                self.s.lots.abandonner(lot)
            elif not self.s.lots.retoucher(lot, r[0]):
                return None
            self.d["devant"] = lot
            self._porte()
        self.publier()
        return r

    # ------------------------------------------------------------ dans l'échange : même forme de réponse que le chemin d'avant
    def repondre(self, qid, texte, n, faits, donnees, modele, effort, refaire="", indice=None, blanc=False, corrige=None):
        """→ (réponse au schéma des questions, dépense, le jeu d'outils)."""
        plus = {k: donnees.get(k) for k in CONNUES if donnees.get(k)}
        plus["vos_derniers_echanges"] = donnees.get("fil")
        sujet, demande = (self.d.get("contexte") or {}).get(corrige or "") or None, texte
        m = re.match(r"^À propos d(?:u|e la) (rappel|mail) « (.{2,170}?) » : (.+)$", texte, re.S)
        if m:
            with self.v:
                C = [c for c in self.s.base.choses("mail" if m[1] == "mail" else ("rappel", "routine")) if plat(c["titre"]) == plat(m[2])]
            if C:
                sujet, demande = C[0]["id"], m[3]
        if indice:
            demande += f"\n\n(La maison a répondu toute seule « {indice['essentiel']}{'. ' + indice['sous'] if indice.get('sous') else ''} », mais ça ne suffit pas : {indice['pourquoi']}. Reprends sa demande.)"
        if refaire:
            demande += f"\n\n(Tu lui avais déjà répondu, et il a jugé ta réponse mauvaise : {refaire}. Cherche ce qu'il voulait vraiment, revérifie chaque fait, réponds autrement.)"
        r, usd, t = self.demander(qid, demande, n, sujet, plus, corrige, modele, effort, "questions", blanc)
        with self.v:
            return self._forme(r, faits, t), usd, t

    def _forme(self, r, faits, t):
        """La réponse du socle, dans le format que l'échange, la voix et les notifications savent déjà lire."""
        rep = re.sub(r"\s*[—–]\s*", ", ", str(r.get("reponse") or "").strip())
        if r.get("question"):
            rep = (rep + " " if rep and plat(rep) != plat(r["question"]) else "") + r["question"] if not rep or plat(r["question"]) not in plat(rep) else rep
        if r.get("fait"):
            rep += ("\n" if rep else "") + "(" + " ; ".join(r["fait"]) + ")"
        ess, suite = couper(rep)
        lignes = []
        for l in (r.get("lignes") or [])[:12]:
            c = self.s.base.chose((r.get("refs") or {}).get(str(l.get("ref") or ""), "")) if l.get("ref") else None
            cible = (c or {}).get("ref") if c and c["source"] in ("rappels", "mails") else ""
            lignes.append({"date": str(l.get("date") or ""), "heure": str(l.get("heure") or ""), "quoi": str(l.get("quoi") or ""), "cible": cible or ""})
            if cible and c["source"] == "mails":
                t.ouverts.append({"uid": cible})  # la ligne ouvrira ce mail
        if r.get("blanc"):
            lignes += [{"date": "", "heure": "", "quoi": "Essai : " + x, "cible": ""} for x in r["blanc"][:20]]
        action = {"type": "aucune", "titre": "", "quand": "", "cible": ""}
        if (r.get("mission") or "").strip() and not r["lot"]:
            action = dict(action, type="mission", titre=r["mission"].strip()[:80])
        elif r.get("mission"):
            self.o.log("socle : mission laissée, un lot est déjà prêt")
        court = ess + (" " + ", ".join(l["quoi"] for l in lignes[:4]) + (f" et {len(lignes) - 4} de plus" if len(lignes) > 4 else "") + "." if lignes and not r.get("blanc") else "") + (" Ouvre SkyOS pour voir et dire oui." if r["lot"] and not r.get("clair") else "")
        return {"essentiel": ess, "texte": suite, "texte_court": court, "lignes": lignes, "alertes": [], "a_copier": r.get("a_copier") or [], "sait": not r.get("manque"), "sources": [], "bouton": "Préparer" if action["type"] == "mission" else "", "action": action, "agenda": "",
                "module": r.get("module") or "", "manque": r.get("manque") or "", "ordre": {"phrase": r.get("ordre") or "", "clair": bool(r.get("clair"))}, "action_claire": False, "retenir": [], "choix": (r.get("choix") or []) if r.get("question") else [], "nouveau_titre": "", "_lot": r["lot"], "_tete": r.get("_tete")}

    # ------------------------------------------------------------ dans un sujet, un rappel, une chose de l'agenda
    def parler(self, qid, c, i, q, avant, n, essai=False, lui=None, page=None):
        """→ (ce que l'écran du sujet montre, la suite pour la maison), ou None si ce qu'il a sous les yeux n'est pas dans la base."""
        with self.v:
            self.suivre()
        x = self.cible(c, i)
        if not x:
            return None
        z = getattr(self.c, "routine_de_page", lambda *a: None)(qid, re.sub(r"^\(À propos de « .{1,200}? »\) ", "", q), n, x, essai)  # 0.73.0 : changer une routine
        if z:
            return z
        ou = page or x["id"]  # 0.70.0 : le sujet où il parle ; x : ce qu'il a sous les yeux dedans
        y = self.toucher(q, ou) if not essai else None  # 0.63.0 : une réponse touchée
        if isinstance(y, dict) and y.get("ordre"):
            return {"r": "Je m'en occupe.", "eur": 0}, {"ordre": {"phrase": y["ordre"], "clair": True}}
        if isinstance(y, dict):
            return dict({"r": y["texte"], "eur": 0}, **({"choix": y["choix"][:4]} if y["choix"] else {}), **({"lot": y["lot"]} if y["lot"] else {})), {}
        reponse = bool(y)
        q = y or q
        o = self.ouverte(ids=[(avant[-1].get("lot") if avant else "") or ""])
        k = self.corriger(o["id"], q) if o and not essai else None
        if k:
            return {"r": k[1], "eur": 0, **({} if k[0] == "non" else {"lot": o["id"]})}, {}
        if not essai and not reponse and self.tete_actif():
            with self.v:
                t = self.e.s.tete(x["id"]) or x
                q0, q = q, re.sub(r"^\(À propos de « .{1,200}? »\) ", "", q)  # l'écran dit ce qu'il a ouvert : ce sont ses mots à lui qu'on lit
                a = self._annule_dit(q, t)
                z = None if a else self._corrige_liste(q, t)
                q = q0
                if a or z:
                    (self.d.get("attend") or {}).pop(ou, None)
                    self._sauver()
                    self._porte()
            if a or z:
                self.publier()
                return dict({"r": (a or z)[0], "eur": 0}, **({"lot": a[1], "prets": a[2]} if a else {"prets": [z[1]]})), {}
        if not reponse and self.tete_actif() and (r := self._rappel(qid, q, x, n, essai) or not self.attendu(ou) and (self._ce_rappel(q, x, n, essai) or self._sous_la_main(q, x, n, essai))):
            return r, {}
        for tot in () if reponse or self.attendu(ou) else (True, False):  # 0.61.0 : la base d'abord, avec ce qu'il a sous les yeux
            y = getattr(self.c, "par_la_base", lambda *a: None)(qid, ("ESSAI " if essai else "") + q, n, tot, x)
            if y and not isinstance(y, str):
                return dict({"r": y["texte"][:1800], "eur": 0}, **({"lot": y["lot"]} if y.get("lot") else {})), {}
        T = self.c.savoir.table() or {}
        P = self.o.outils
        plus = {"vos_echanges_sur_ce_sujet": [{"lui": e["q"], "toi": str(e.get("r") or "")[:600], **({"fait": e["fait"]} if e.get("fait") else {})} for e in avant] or None, "vos_derniers_echanges": reflexion.fil(self.c, P, n), "a_savoir_sur_la_maison": T.get("pour_claude"),
                "ce_que_la_maison_comprend": reflexion.SURES, "recettes_et_missions": self.c.produits(n)}
        op = self.c.opts
        r, usd, t = self.demander(qid, q, n, x["id"], {a: b for a, b in plus.items() if b}, o["id"] if o else None, op.get("modele_liens") or op.get("modele_questions") or "claude-sonnet-5-6", op.get("effort_liens") or "medium", "sujet", essai, lui, ou)
        with self.v:
            f = self._forme(r, {}, t)
        dit = "\n".join([y for y in (f["essentiel"], f["texte"]) if y] + [(f"{l['date'][8:10]}/{l['date'][5:7]} " if len(l["date"]) == 10 else "") + (l["heure"] + " : " if l["heure"] else "") + l["quoi"] for l in f["lignes"]] + [f"{z['libelle']} : {z['valeur']}" for z in f["a_copier"][:3]])
        e = {"r": dit[:1800] or ("Voilà ce que je te propose." if r["lot"] else "Je n'ai pas compris, dis-le-moi autrement."), "eur": round(self.c.dep.eur(usd), 3)}
        if r["lot"]:
            e["lot"] = r["lot"]
        if f["choix"]:
            e["choix"] = [str(z)[:90] for z in f["choix"][:4]]
        if f.get("_tete"):
            e["tete"] = f["_tete"]
        return e, {"ouvert": signature.a_ouvert(t.vus), "ordre": f["ordre"], "mission": f["action"]["titre"] if f["action"]["type"] == "mission" else ""}

    def cible(self, c, i):
        """L'écran désigne par le numéro de la liste ; la base a le sien."""
        with self.v:
            if c == "id":  # 0.64.0 : le nouvel écran connaît le numéro de la base
                x = self.s.base.chose(i)
            elif c == "ev":
                x = next((e for e in self.s.base.choses("evenement", None, source="agenda", n=5000) if i in (e["plus"].get("id"), e["ref"])), None)
            else:
                x = self.s.base.par_ref(SORTE_ECRAN.get(c, "-"), i)
        return x if x and x["etat"] != "retire" else None


class _Rien(Exception):
    """Un contrôle à blanc : tout ce que la base a noté est défait."""


def couper(t):
    """La première phrase, puis le reste : une info par ligne."""
    t = t.strip()
    m = re.match(r"^(.{3,170}?[.!?])(?:\s+|\n+)(?=\S)", t.replace("\n", "  ") if "\n" not in t[:170] else t, re.S)
    if "\n" in t[:170]:
        a, _, b = t.partition("\n")
        return a.strip(), b.strip()
    if not m:
        return t, ""
    k = len(m.group(1))
    return t[:k].strip(), t[k:].strip()


__all__ = ["Pont", "couper"]
