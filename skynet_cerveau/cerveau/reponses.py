"""0.51.0 : les réponses aux mails, écrites d'avance.

Un mail d'une personne (ou d'un service client) attend une réponse écrite : trois réponses sont prêtes avant que
l'utilisateur ne l'ouvre. Même chose pour la relance d'un mail resté sans réponse, un peu avant l'heure du rappel.
Rien n'est envoyé ici : le capteur sensor.skynet_cerveau_reponses est lu par l'écran, qui montre, laisse corriger,
et l'envoi ne part qu'après un appui (guichet de la maison, puis guetter_envois).
Lecture seule de Gmail et des listes de la maison. Aucune donnée personnelle dans ce fichier."""
import datetime as dt
import json
import re
import unicodedata

CAPTEUR = "sensor.skynet_cerveau_reponses"
AUTO = re.compile(r"no[-_.]?reply|ne[-_.]?pas[-_.]?repondre|donotreply|do[-_.]not[-_.]reply|mailer-daemon|postmaster|notifications?@|newsletter|auto-confirm|shipment|order-update|bounce", re.I)
EN_TETES = ("List-Unsubscribe", "List-Id", "List-ID", "Feedback-ID", "X-Auto-Response-Suppress", "X-Autoreply", "X-CSA-Complaints")
CAS = {"ecole_mairie": "l'école, la mairie, une administration", "artisan": "un artisan ou un professionnel avec qui il a une affaire en cours",
       "service_client": "un service client qui a répondu ou qui demande quelque chose", "proche": "la famille, un ami, une connaissance"}
JOURS = 3          # un mail plus vieux n'est plus préparé d'avance
MAX_JOUR = 8
GARDE = 4          # jours pendant lesquels les réponses d'un mail déjà rangé restent lisibles


def net(t):
    t = "".join(ch for ch in unicodedata.normalize("NFD", str(t or "").lower()) if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def automatique(orig, a_traiter):
    """Vrai si personne n'attend au bout : adresse qui ne lit pas, envoi en nombre. Un mail « à traiter » venu d'un
    logiciel de service client porte souvent ces marques : seule l'adresse compte alors."""
    exp = str(orig.get("Reply-To") or orig.get("From") or "")
    if AUTO.search(exp):
        return True
    if a_traiter:
        return False
    if any(orig.get(h) for h in EN_TETES):
        return True
    if str(orig.get("Precedence") or "").strip().lower() in ("bulk", "list", "junk"):
        return True
    return str(orig.get("Auto-Submitted") or "no").strip().lower() not in ("", "no")


def eid_relance(description):
    m = re.search(r'"relance":\s*"([^"]+)"', str(description or ""))
    return m.group(1) if m else ""


def mail_du_rappel(description):
    m = re.search(r"\[mail\]\s*(\{.*\})", str(description or ""))
    try:
        d = json.loads(m.group(1)) if m else {}
    except ValueError:
        d = {}
    return d if isinstance(d, dict) else {}


class Reponses:
    def __init__(self, c, o):
        """c : le cerveau ; o : ses outils (lire_json, ecrire_json, maintenant, log, taille, TAILLE_MAX, PlafondAtteint, ErreurGmail)."""
        self.c, self.o = c, o
        self.d = o.lire_json("reponses.json", {})
        for k, v in (("reponses", {}), ("vus", {}), ("jour", {}), ("arrivees", {})):
            self.d.setdefault(k, v)
        self.sig = None
        self.sig_mails, self.t_mails, self.t_rappels = None, 0.0, 0.0

    def actif(self):
        op = self.c.opts
        return bool(op.get("reponses_actif", True) and op.get("envois_actif", True) and (op.get("cle_api") or "").strip() and self.c.gmail.pret())

    def _reste(self, n):
        return int(self.c.opts.get("reponses_max_jour") or MAX_JOUR) - self.d["jour"].get(n.date().isoformat(), 0)

    def _items(self, cle, defaut, statuts):
        l = self.c.opts.get(cle) or defaut
        return ((self.c.ha.lire("todo", "get_items", {"entity_id": l, "status": list(statuts)}) or {}).get(l) or {}).get("items", [])

    def sauver(self, n):
        lim = (n - dt.timedelta(days=30)).isoformat()
        self.d["vus"] = {k: v for k, v in self.d["vus"].items() if (v.get("le") or "") >= lim}
        self.d["jour"] = {k: v for k, v in self.d["jour"].items() if k >= (n - dt.timedelta(days=9)).date().isoformat()}
        self.o.ecrire_json("reponses.json", self.d)

    # ------------------------------------------------------------ le tour : une chose au plus par minute
    def tour(self, n, horloge):
        if not self.actif():
            return
        if self.mails(n, horloge):
            return
        if horloge - self.t_rappels >= 300:
            self.t_rappels = horloge
            self.relances(n)

    def mails(self, n, horloge):
        lm = self.c.opts.get("liste_mails") or "todo.skynet_mails"
        s = self.c.ha.etat(lm)
        sig = (s.get("state"), s.get("last_updated")) if s else None
        if sig == self.sig_mails and horloge - self.t_mails < 600:
            return False
        items = []
        for it in self._items("liste_mails", "todo.skynet_mails", ("needs_action",)):
            try:
                items.append((it, json.loads(it.get("description") or "{}")))
            except ValueError:
                continue
        ouverts, change = {it.get("uid") for it, _ in items}, False
        for k, v in list(self.d["reponses"].items()):
            if v.get("relance"):
                continue
            if k not in ouverts and not v.get("ferme"):  # rangé : plus de carte, les réponses restent dans le mail
                v["ferme"] = n.isoformat(timespec="seconds")
                change = True
            elif k in ouverts and v.get("ferme"):  # remis dans la liste (envoi annulé ou refusé)
                v.pop("ferme")
                change = True
            elif v.get("ferme") and v["ferme"] < (n - dt.timedelta(days=GARDE)).isoformat():
                self.d["reponses"].pop(k)
                change = True
        if change:
            self.sauver(n)
            self.publier()
        faire = []
        for it, f in items:
            u = it.get("uid")
            if f.get("tas") == "pub" or f.get("code") or f.get("urgent") or f.get("regle") or u in self.d["vus"] or not f.get("uid"):
                continue
            if AUTO.search(str(f.get("de") or "")) or (f.get("desabo") and f.get("tas") != "traiter"):
                continue
            r = self.c.pret._recu(f)
            if r is None or (n - r).total_seconds() > JOURS * 86400:
                continue
            faire.append((0 if f.get("tas") == "traiter" else 1, r, it, f))
        if not faire:
            self.sig_mails, self.t_mails = sig, horloge
            return False
        if self._reste(n) <= 0:
            self.sig_mails, self.t_mails = sig, horloge
            return False
        faire.sort(key=lambda x: (x[0], x[1]))
        _, _, it, f = faire[0]
        return self.un_mail(it, f, n)

    def _vu(self, cle, dit, n):
        self.d["vus"][cle] = {"le": n.isoformat(timespec="seconds"), "dit": dit}

    def un_mail(self, it, f, n):
        """Un mail : écarté sans Claude s'il est automatique, sinon lu par Claude. Vrai si Claude a été appelé."""
        u, sujet = it.get("uid"), it.get("summary") or ""
        try:
            orig = self.c.gmail.original(f.get("uid"), f.get("de") or "", sujet)
            if self.c.gmail.adresse.lower() in str(orig.get("From") or "").lower() or automatique(orig, f.get("tas") == "traiter"):
                self._vu(u, "automatique", n)
                self.sauver(n)
                return False
            self.d["jour"][n.date().isoformat()] = self.d["jour"].get(n.date().isoformat(), 0) + 1
            b = self.c.trois_reponses(orig, f, False, n)
        except self.o.PlafondAtteint:
            return True  # demain
        except Exception as ex:
            essais = (self.d["arrivees"].get(u) or 0) + 1
            self.d["arrivees"][u] = essais
            self.o.log(f"réponses d'avance : mail illisible ({essais}) :", ex)
            if essais >= 2:
                self.d["arrivees"].pop(u, None)
                self._vu(u, "erreur", n)
            self.sauver(n)
            return True
        self.d["arrivees"].pop(u, None)
        garde = bool(b["attend"] and b["cas"] in CAS and b["propositions"])
        self._vu(u, b["cas"] if garde else "rien", n)
        if garde:
            self.d["reponses"][u] = self._fiche(b, n, id=u, uid=str(f.get("uid") or ""), de=str(f.get("de") or "")[:80], recu=str(f.get("recu") or ""))
        self.o.log(f"réponses d'avance : {'prêtes, ' + b['cas'] if garde else 'aucune réponse attendue'}, {b['cout_eur']} €")
        self.sauver(n)
        self.publier()
        return True

    @staticmethod
    def _fiche(b, n, **k):
        return dict({x: b.get(x) for x in ("propositions", "conseillee", "a", "qui", "sujet", "autres", "cas", "cout_eur")}, le=n.isoformat(timespec="seconds"), **k)

    # ------------------------------------------------------------ les relances : un rappel « Relancer … » bientôt dû
    def _missions_du(self, titre):
        """« Relancer : <nom> » posé après l'envoi d'un mail préparé : la mission, retrouvée par le nom que l'écran a pu mettre."""
        m0 = re.match(r"^\s*relancer\s*:\s*(.+)$", str(titre or ""), re.I)
        if not m0:
            return None
        cible = net(m0.group(1))
        noms = {}
        for a in self.c.affaires.ouvertes():
            for l, v in (a.get("liens") or {}).items():
                if v == "oui":
                    noms.setdefault(str(l), []).append(a.get("nom"))
        for it in self._items("liste_suivis", "todo.skynet_suivis", ("needs_action", "completed")):
            try:
                d = json.loads(it.get("description") or "{}")
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("k") == "suj" and isinstance(d.get("ac"), dict):
                noms.setdefault(str(d["ac"].get("mi") or ""), []).append(d.get("n"))
        with self.c.missions.verrou:
            L = [m for m in self.c.missions.d["missions"].values() if m.get("mail_envoye") and m.get("mail")]
        L = [m for m in L if cible and cible in {net(x) for x in [m.get("titre")] + noms.get(m.get("id"), [])}]
        return max(L, key=lambda m: (m["mail_envoye"] or {}).get("le") or "") if L else None

    def relances(self, n):
        rappels = {r.get("uid"): r for r in self._items("liste_rappels", "todo.skynet_rappels", ("needs_action",))}
        change = False
        for k, v in list(self.d["reponses"].items()):
            if v.get("relance") and (v.get("rappel") not in rappels or k != self._cle(rappels[v["rappel"]])):
                self.d["reponses"].pop(k)  # coché, retiré ou décalé : la relance se refera à la nouvelle date
                change = True
        for r in rappels.values():
            if not re.match(r"^\s*relancer\b", str(r.get("summary") or ""), re.I) or self._cle(r) in self.d["vus"]:
                continue
            try:
                quand = dt.datetime.fromisoformat(str(r.get("due") or ""))
            except ValueError:
                continue
            if quand.tzinfo is None:
                quand = quand.replace(tzinfo=n.tzinfo)
            if not (n - dt.timedelta(days=3) <= quand <= n + dt.timedelta(hours=2)):
                continue
            if self._reste(n) <= 0:
                break
            if self.une_relance(r, n):
                change = False  # déjà publié
                break
        if change:
            self.sauver(n)
            self.publier()

    @staticmethod
    def _cle(r):
        return f"{r.get('uid')}|{str(r.get('due') or '')[:16]}"

    def une_relance(self, r, n):
        cle, eid, m = self._cle(r), eid_relance(r.get("description")), mail_du_rappel(r.get("description"))
        rel = self.o.lire_json("relances.json", [])
        mi = None if m else self._missions_du(r.get("summary"))
        if not m and not mi:
            self._vu(cle, "rien", n)
            return False
        rec = next((x for x in rel if (eid and x.get("id") == eid) or (mi and x.get("mission") == mi["id"])), None)
        self.d["jour"][n.date().isoformat()] = self.d["jour"].get(n.date().isoformat(), 0) + 1
        try:
            if rec and rec.get("msgid") and not rec.get("repondu"):  # répondu depuis ? on regarde avant d'écrire une relance
                rec["thrid"], rep = self.c.gmail.reponse_dans_conversation(rec["msgid"], rec.get("thrid"), dt.datetime.fromisoformat(rec["envoye_le"]))
                if rep:
                    rec.update({"repondu": True, "repondu_le": rep.get("date"), "repondu_par": rep.get("de")})
                self.o.ecrire_json("relances.json", rel)
            if rec and rec.get("repondu"):
                self._vu(cle, "répondu", n)
                self.d["reponses"][cle] = {"id": "", "rappel": r.get("uid"), "relance": True, "repondu": str(rec.get("repondu_par") or "")[:60], "repondu_le": rec.get("repondu_le"),
                                           "propositions": [], "le": n.isoformat(timespec="seconds")}
                self.sauver(n)
                self.publier()
                self.c.publier()  # l'automatisme de la maison coche une relance de réponse
                return True
            if m:
                ligne = {"uid": "", "de": m.get("de") or "", "sujet": m.get("o") or "", "bref": m.get("b") or ""}
                orig = self.c.gmail.original("", ligne["de"], ligne["sujet"])
                b = self.c.trois_reponses(orig, ligne, True, n)
                plus = {"id": str(m.get("m") or ""), "de": ligne["de"][:80]}
            else:
                x = mi["mail"]
                b = self.c.trois_reponses(None, {}, True, n, parti={"a": x.get("a"), "objet": x.get("sujet"), "texte": str(x.get("texte") or "")[:6000], "date": mi["mail_envoye"].get("le")})
                plus = {"id": "", "mission": mi["id"], "adresses": [str(z.get("adresse") if isinstance(z, dict) else z) for z in (mi["mail_envoye"].get("a") or [])][:3]}
                b["sujet"] = str(x.get("sujet") or "")[:200]
        except self.o.PlafondAtteint:
            return True
        except Exception as ex:
            self._vu(cle, "erreur", n)
            self.o.log("relance d'avance impossible :", ex)
            self.sauver(n)
            return True
        self._vu(cle, "relance", n)
        if b["propositions"]:
            self.d["reponses"][cle] = self._fiche(b, n, rappel=r.get("uid"), relance=True, depuis=str((rec or {}).get("envoye_le") or (mi or {}).get("mail_envoye", {}).get("le") or "")[:10], **plus)
        self.o.log(f"relance d'avance : {len(b['propositions'])} textes, {b['cout_eur']} €")
        self.sauver(n)
        self.publier()
        return True

    # ------------------------------------------------------------ contrôle : « ESSAI REPONSES objet ¦ objet », rien n'est gardé ni montré
    def essai(self, texte, n):
        reste = texte.split("ESSAI REPONSES", 1)[1].strip()
        arrivee = reste.startswith("ARRIVEE")  # comme le jour où il est arrivé, avant toute réponse
        noms = [net(x) for x in (reste[7:] if arrivee else reste).split("¦") if x.strip() and x.strip() != "VIDE"][:12]
        out, items = [], self._items("liste_mails", "todo.skynet_mails", ("needs_action", "completed"))
        for k in noms:
            it = next((i for i in reversed(items) if net(i.get("summary")).startswith(k)), None)
            if not it:
                out.append({"o": k, "dit": "introuvable"})
                continue
            f = json.loads(it.get("description") or "{}")
            try:
                orig = self.c.gmail.original(f.get("uid"), f.get("de") or "", it.get("summary") or "")
                if AUTO.search(str(f.get("de") or "")) or automatique(orig, f.get("tas") == "traiter"):
                    out.append({"o": k, "dit": "automatique"})
                    continue
                b = self.c.trois_reponses(orig, f, False, n, arrivee=arrivee)
                out.append({"o": k, "dit": "attend" if b["attend"] else "rien", "cas": b["cas"], "qui": b["qui"], "eur": b["cout_eur"], "raison": b["raison"], "textes": [p["titre"] + " : " + p["texte"][:200] for p in b["propositions"]]})
            except Exception as ex:
                out.append({"o": k, "dit": f"erreur : {ex}"[:120]})
        self.publier(True, out)

    # ------------------------------------------------------------ ce que lit l'écran
    def publier(self, force=False, essai=None):
        L = sorted(self.d["reponses"].values(), key=lambda v: (bool(v.get("ferme")), -dt.datetime.fromisoformat(v["le"]).timestamp()))
        L = [{k: x for k, x in v.items() if x not in (None, "", [], False)} for v in L][:8]
        while L and self.o.taille({"reponses": L}) > self.o.TAILLE_MAX - 900:
            L.pop()
        sig = json.dumps(L, ensure_ascii=False, sort_keys=True)
        if sig == self.sig and not force:
            return
        self.c.ha.publier(CAPTEUR, str(sum(1 for v in L if not v.get("ferme"))), {"friendly_name": "Skynet · réponses prêtes", "icon": "mdi:email-edit-outline", "reponses": L, **({"essai": essai} if essai else {})})
        self.sig = sig
