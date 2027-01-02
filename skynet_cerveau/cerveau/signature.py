"""0.75.0 — qui a écrit cette ligne ? SkyOS n'obéit qu'au compte de celui à qui il sert.

Tout compte de la maison (une tablette, une télé, un autre adulte) peut écrire dans ses listes et appeler ses scripts : Home Assistant ne
cloisonne pas. Le guichet et la porte refusent déjà les autres comptes ; ici, une ligne écrite à la main dans une liste est refusée aussi.

Regarder qui a changé la liste en dernier ne suffit pas : la relire suffit à fausser cette marque, et il suffirait d'écrire juste avant lui.
La maison annonce chaque appel avec le compte qui l'a fait. On l'écoute, et chaque ligne doit retrouver son appel : même liste, même titre,
même texte. Une annonce ne vaut que pour une ligne. Une ligne jamais entendue (l'app redémarrait) n'est pas crue : il est prié de redire.
Aucun nom ni identifiant ici : son compte est celui de sa personne dans Home Assistant (réglage « personne »)."""
import collections
import json
import re
import select
import threading
import time

import maison
from savoir import plat

LUI, FOYER, AUTRE, MAISON, INCONNU = "lui", "foyer", "autre", "maison", "inconnu"  # maison : une automatisation, sans compte
PATIENCE = 2.0      # la ligne se lit parfois un instant avant son annonce
SILENCE = 20        # secondes sans rien entendre avant de demander à la maison si elle est là
CONTROLE = 30 * 60  # ce que dure un contrôle ouvert par lui
OUVRE = re.compile(r"^(?:laisse|autorise|permets a) claude (?:a |de )?(?:me |te |le |les )?(?:controler|verifier|tester)(?: skynet)?(?: pendant (?:30 min\w*|une demi heure))?$")
FERME = re.compile(r"^(?:(?:ferme|arrete|coupe|stoppe?) (?:le |les )?controles?(?: de)? claude|claude a (?:fini|termine)(?: (?:de controler|ses controles|de verifier))?|(?:n autorise|ne laisse) plus claude (?:a )?(?:controler|verifier|tester))$")


def corps(x):
    """Le même texte, quelle que soit la façon dont il a voyagé."""
    if isinstance(x, str):
        try:
            x = json.loads(x)
        except ValueError:
            return x.strip()
    return json.dumps(x, ensure_ascii=False, sort_keys=True) if isinstance(x, (dict, list)) else str(x if x is not None else "").strip()


class Signatures:
    def __init__(self, ha, url, jeton, personne, log, listes, ouvrir=maison.Socket):
        self.ha, self.url, self.jeton, self.personne, self.log, self.listes, self.ouvrir = ha, url, jeton, personne or "", log, set(listes), ouvrir
        self.v = threading.Condition()
        self.dits = collections.deque(maxlen=400)  # {liste, titre, corps, compte, uid : la ligne à qui cette annonce a servi}
        self.lignes = collections.OrderedDict()    # (liste, uid, texte) → rang
        self.vivante, self.compte, self._t, self._foyer, self._t_foyer, self._panne = False, "", 0.0, set(), 0.0, ""

    # ------------------------------------------------------------ les comptes
    def son_compte(self):
        """Son compte, relu toutes les 5 minutes ; le dernier connu sert si la maison ne répond pas."""
        if self.personne and (not self.compte or time.time() - self._t > 300):
            self._t = time.time()
            try:
                u = ((self.ha.etat(self.personne) or {}).get("attributes") or {}).get("user_id")
                self.compte = u or self.compte
            except Exception as ex:
                self.log("signature : compte pas relu :", type(ex).__name__)
        return self.compte

    def rang(self, compte):
        if not compte:
            return MAISON
        if compte == self.son_compte():
            return LUI
        if time.time() - self._t_foyer > 300:
            self._t_foyer = time.time()
            try:
                self._foyer = {u for s in self.ha.etats() or [] if s["entity_id"].startswith("person.") and (u := (s.get("attributes") or {}).get("user_id"))}
            except Exception as ex:
                self.log("signature : personnes pas relues :", type(ex).__name__)
        return FOYER if compte in self._foyer else AUTRE

    def d_un_champ(self, etat):
        """Un champ texte ne porte qu'une valeur : son compte est le bon. Sans marque du tout : inconnu."""
        c = (etat or {}).get("context")
        return self.rang(c.get("user_id")) if isinstance(c, dict) else INCONNU

    # ------------------------------------------------------------ une ligne, un appui
    def ligne(self, liste, it):
        """→ LUI, FOYER, AUTRE, MAISON ou INCONNU. Attend l'annonce deux secondes au plus."""
        k = (liste, str(it.get("uid")), str(it.get("summary") or "").strip(), corps(it.get("description")))
        with self.v:
            if k in self.lignes:
                return self.lignes[k]
            d = self._attendre(lambda d: not d["uid"] and d["liste"] == liste and d["titre"] == k[2] and d["corps"] == k[3])
            if d:
                d["uid"] = k[1]
            compte = d["compte"] if d else None
        r = self.rang(compte) if d else INCONNU
        with self.v:
            self.lignes[k] = r
            while len(self.lignes) > 400:
                self.lignes.popitem(last=False)
        return r

    def appui(self, liste, lot, empreinte):
        """Qui a noté l'appui sur ce lot, dans cette version ? Le meilleur compte entendu : un autre ne peut pas effacer le sien."""
        def bon(d):
            if d["liste"] != liste:
                return False
            try:
                x = json.loads(d["corps"])
            except ValueError:
                return False
            return isinstance(x, dict) and x.get("lot") == lot and x.get("empreinte") == empreinte
        with self.v:
            self._attendre(bon)
            C = [d["compte"] for d in self.dits if bon(d)]
        R = {self.rang(c) for c in C}
        return next((r for r in (LUI, MAISON, FOYER, AUTRE) if r in R), INCONNU)

    def _attendre(self, bon):
        fin = time.time() + PATIENCE
        while True:
            d = next((d for d in self.dits if bon(d)), None)
            reste = fin - time.time()
            if d or not self.vivante or reste <= 0:
                return d
            self.v.wait(min(reste, 0.25))

    # ------------------------------------------------------------ écouter la maison
    def demarrer(self):
        threading.Thread(target=self._vivre, name="signature", daemon=True).start()

    def _vivre(self):
        while True:
            s = None
            try:
                s = self.ouvrir(maison.adresse_ws(self.url), 10)
                self._ecouter(s)
            except Exception as ex:
                x = f"{type(ex).__name__} : {ex}"[:160]
                if x != self._panne:
                    self._panne = x
                    self.log("signature : écoute coupée, je reprends :", x)
            with self.v:
                self.vivante = False
                self.v.notify_all()
            if s:
                try:
                    s.fermer()
                except Exception:
                    pass
            time.sleep(1)

    def _ecouter(self, s):
        if s.lire().get("type") == "auth_required":
            s.envoyer({"type": "auth", "access_token": self.jeton})
            if s.lire().get("type") != "auth_ok":
                raise OSError("jeton refusé")
        s.envoyer({"id": 1, "type": "subscribe_trigger", "trigger": {"trigger": "event", "event_type": "call_service", "event_data": {"domain": "todo", "service": "add_item"}}})
        s.s.settimeout(4 * SILENCE)  # la maison donne signe de vie toutes les 55 s, et « lire » ne rend pas la main avant une vraie annonce : à 10 s, l'écoute se coupait à chaque moment calme
        n, entendu = 1, time.time()
        while True:
            if not s.tampon and not getattr(s.s, "pending", lambda: 0)() and not select.select([s.s], [], [], SILENCE)[0]:
                if time.time() - entendu > 3 * SILENCE:
                    raise OSError("la maison ne répond plus")
                n += 1
                s.envoyer({"id": n, "type": "ping"})
                continue
            m = s.lire()
            entendu = time.time()
            if m.get("type") == "result" and m.get("id") == 1:
                if not m.get("success"):
                    raise OSError("écoute refusée")
                with self.v:
                    self.vivante, self._panne = True, ""
                self.log("signature : j'écoute qui écrit")
            elif m.get("type") == "event" and m.get("id") == 1:
                self.entendre(((((m.get("event") or {}).get("variables") or {}).get("trigger") or {}).get("event")) or {})

    def entendre(self, e):
        d = (e.get("data") or {}).get("service_data") or {}
        L = d.get("entity_id") or []
        with self.v:
            for l in L if isinstance(L, list) else [L]:
                if l in self.listes:
                    self.dits.append({"liste": l, "titre": str(d.get("item") or "").strip(), "corps": corps(d.get("description")), "compte": (e.get("context") or {}).get("user_id"), "uid": ""})
            self.v.notify_all()


# ---------------------------------------------------------------- ce que chacun a le droit de demander
def demande_permise(rang, qid, d, texte, controle=False):
    """Une ligne de la liste des demandes. Une automatisation ne dépose que la suite d'un appui sur ses notifications à lui ; un autre compte, rien,
    sauf un contrôle sans effet pendant le temps qu'il a donné."""
    if rang == LUI:
        return True
    if not texte:  # une réponse de la maison, « c'est fait », un pouce, un bandeau vu
        return rang in (MAISON, INCONNU)
    if rang == MAISON:
        if texte.startswith("§tete "):
            try:
                return json.loads(texte[6:]).get("f") == "tard"
            except (ValueError, AttributeError):
                return False
        return bool(d.get("notif")) and not texte.startswith("§")
    return rang != INCONNU and controle and bool(re.match(r"q[xt]", qid)) and texte.startswith("ESSAI")


def champ_permis(rang, qid):
    """Le champ des questions. L'assistant vocal du salon n'a pas de compte : il pose un rappel, rien d'autre. Un autre compte : rien."""
    return rang == LUI or rang == MAISON and qid[:1] == "r"


def controle_dit(texte):
    """« laisse Claude contrôler » → « ouvre » ; « ferme le contrôle de Claude » → « ferme » ; sinon None."""
    t = plat(texte)
    return "ouvre" if OUVRE.match(t) else "ferme" if FERME.match(t) else None


# ---------------------------------------------------------------- 0.75.0 : après un mail ou une page, un Oui
OUVERTS = ("ouvrir_mail", "gmail", "web_search")


def a_ouvert(vus):
    """A-t-il lu, pour répondre, un texte écrit par quelqu'un d'autre ? Alors un ordre à la maison ou une chose à retenir attend son Oui."""
    return any(nom in OUVERTS for nom, *_ in vus or [])
