"""0.57.0 — ce que Claude peut aller chercher lui-même quand la maison n'a pas su répondre, au lieu de deviner avec ce qu'on lui a donné.

Que de la lecture : rien n'est lancé, coché, envoyé ni écrit d'ici. Une action passe toujours par la réponse finale, puis par le chemin
habituel de la maison (mêmes confirmations, même temps pour annuler). Aucun nom, aucun lieu, aucun capteur dans ce fichier : tout vient de la maison."""
import base64
import datetime as dt
import json
import math
import re

import mode_emploi
import revient
from savoir import plat

MAX = 7000  # caractères rendus par recherche
SECRET = re.compile(r"token|entity_picture|password|passwd|secret|api_key|access|\burl\b|_url$|stream|supported_features|icon$", re.I)
VIDES = set("le la les l un une des du de d a au aux et en dans sur pour par avec mon ma mes ton ta tes son sa ses ce cet cette ces que qui quoi est il elle on".split())
SOURCES = ("rappels", "mails", "agenda", "carnet", "sujets", "courses", "recettes", "missions", "echanges", "colis", "affaires")
ETAPES = {"appareils": ("Je regarde la maison", "maison"), "historique": ("Je relis les heures d'avant", "maison"), "maison": ("Je demande à la maison", "maison"),
          "ouvrir_mail": ("J'ouvre le mail", "mail"), "gmail": ("Je cherche dans tes mails", "mail"), "mode_emploi": ("Je vérifie comment ça marche", ""), "web_search": ("Je cherche sur Internet", "")}
DITS = {"rappels": "Je regarde tes rappels", "mails": "Je cherche dans tes mails", "agenda": "Je regarde l'agenda", "carnet": "Je relis ce que je sais", "sujets": "Je regarde tes sujets", "courses": "Je regarde tes courses",
        "recettes": "Je regarde les recettes", "missions": "Je relis ce que j'ai préparé", "echanges": "Je relis nos échanges", "colis": "Je regarde tes colis", "affaires": "Je relis l'affaire"}

_T = {"type": "string"}


def _d(nom, dit, props, obligatoires=()):
    return {"name": nom, "description": dit, "input_schema": {"type": "object", "properties": props, "required": list(obligatoires)}}


DEFINITIONS = [
    _d("appareils", "Cherche dans tous les appareils, capteurs, personnes, réglages et automatismes de la maison, par mots (nom, pièce, marque) ou par identifiant exact. Rend l'état du moment, depuis quand, et les détails quand il y a peu de "
       "résultats (pièces d'un robot, position d'une personne et distance de la maison, minuteurs, programme…). À utiliser dès qu'une information sur la maison ou sur quelqu'un manque dans les données.",
       {"mots": {"type": "string", "description": "2 ou 3 mots, ou un identifiant exact"}}, ("mots",)),
    _d("historique", "Ce qu'ont fait un ou plusieurs appareils dans le passé (10 jours environ) : chaque changement d'état avec son heure, ou mini, maxi et moyennes pour un nombre. Identifiants pris dans « appareils ».",
       {"entites": {"type": "array", "items": _T}, "du": {"type": "string", "description": "AAAA-MM-JJTHH:MM"}, "au": {"type": "string", "description": "AAAA-MM-JJTHH:MM, vide = maintenant"}}, ("entites", "du")),
    _d("chercher", "Cherche dans ce que Skynet garde : rappels (ouverts et faits), mails (triés, 60 jours), agenda, carnet (ce qu'il sait de lui), sujets (les suivis et ce qui y est lié), courses, recettes (idées, réceptions, à cuisiner, consignes), "
       "missions (ce que Skynet a préparé, en entier), echanges (ce qui s'est dit et fait avec Skynet, 7 jours), colis, affaires. « mots » vide = tout, le plus récent d'abord.",
       {"ou": {"type": "string", "enum": list(SOURCES)}, "mots": _T}, ("ou",)),
    _d("ouvrir_mail", "Ouvre un mail en entier, pièces jointes comprises (lecture seule). « uid » : celui donné par « chercher » dans les mails, par les données, ou par « gmail ».", {"uid": _T}, ("uid",)),
    _d("gmail", "Cherche dans toute la boîte Gmail, deux ans en arrière, comme dans la barre de recherche de Gmail (from:, subject:, mots). Seulement si « chercher » dans les mails n'a pas suffi.", {"requete": _T}, ("requete",)),
    _d("maison", "Dit la phrase à la maison SANS RIEN LANCER : elle répond à la question, ou dit ce qu'elle ferait de l'ordre, ou qu'elle ne comprend pas. Elle calcule elle-même les durées, la consommation, les heures, les trajets avec le trafic. "
       "À utiliser pour une question reformulée avec le bon nom, et toujours pour vérifier un ordre avant de le mettre dans « ordre ».", {"phrase": _T}, ("phrase",)),
    _d("mode_emploi", "Comment marche Skynet et la maison : pourquoi une carte est là, quand les recettes se préparent, comment un écran s'ouvre, ce que Skynet sait ou ne sait pas faire. À lire avant d'expliquer Skynet ou de dépanner un écran. "
       "Rubriques : " + ", ".join(mode_emploi.RUBRIQUES) + ".", {"rubrique": {"type": "string", "enum": list(mode_emploi.RUBRIQUES)}}, ("rubrique",)),
]
WEB = {"type": "web_search_20250305", "name": "web_search", "max_uses": 2, "user_location": {"type": "approximate", "country": "FR", "timezone": "Europe/Paris"}}


def mots(t):
    return [w for w in plat(t).split() if w not in VIDES]


def _touche(m, sac):
    """« chambres » trouve « chambre », « arrivee » trouve « arrivée » ; pas « port » dans « portail » si le mot est court."""
    r = m[:-1] if len(m) > 4 and m[-1] in "sx" else m
    return any(w == m or w == r or len(r) >= 4 and w.startswith(r) or len(w) >= 5 and r.startswith(w) for w in sac)


def trier(L, dits):
    """[(texte, ligne)] : celles qui ont tous les mots, sinon le plus de mots."""
    if not dits:
        return [l for _, l in L]
    N = []
    for i, (t, l) in enumerate(L):
        sac = plat(t).split()
        k = sum(_touche(m, sac) for m in dits)
        if k:
            N.append((-k, i, l))
    N.sort(key=lambda x: x[:2])
    haut = -N[0][0] if N else 0
    return [l for k, _, l in N if -k == haut or -k >= max(1, haut - 1) and haut > 2]


def resume(v, n=0):
    """Une donnée imbriquée, en court : les objets qui portent un nom deviennent leur nom."""
    if isinstance(v, list):
        return [resume(x, n + 1) for x in v[:40]]
    if isinstance(v, dict):
        nom = v.get("name") or v.get("nom") or v.get("title") or v.get("titre")
        if n and nom:
            return str(nom)
        return {k: resume(x, n + 1) for k, x in list(v.items())[:40] if not SECRET.search(str(k))} if n < 4 else "…"
    return v if not isinstance(v, str) else v[:200]


def couper(t, m=MAX):
    return t if len(t) <= m else t[:m].rsplit("\n", 1)[0] + "\n(… la suite est coupée : précise les mots)"


def km(a, b):
    p = [math.radians(float(x)) for x in (a[0], a[1], b[0], b[1])]
    h = math.sin((p[2] - p[0]) / 2) ** 2 + math.cos(p[0]) * math.cos(p[2]) * math.sin((p[3] - p[1]) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


class Outils:
    """Un jeu d'outils par demande : ce qui a été lu est gardé, pour vérifier ensuite un code ou un numéro recopié."""

    def __init__(self, c, o, n):
        self.c, self.o, self.n = c, o, n
        self.lu, self.vus, self.ouverts, self.E = [], [], [], None

    # ---------------------------------------------------------------- l'aiguillage
    def executer(self, nom, e):
        """→ (contenu pour Claude, erreur). Une recherche ratée le dit, elle n'arrête jamais la réponse."""
        e = e if isinstance(e, dict) else {}
        dit, src = ETAPES.get(nom, ("Je cherche", ""))
        if nom == "chercher":
            dit, src = DITS.get(e.get("ou"), dit), "mail" if e.get("ou") == "mails" else ""
        try:
            self.c.en_cours(dit=dit, src=src)
        except Exception:
            pass
        self.vus.append((nom, " ".join(str(v) for v in e.values())[:80]))
        try:
            f = getattr(self, "o_" + str(nom), None)
            r = f(e) if f else "Outil inconnu."
            r = r or "Rien trouvé."
            if isinstance(r, str):
                r = couper(r)
                self.lu.append(r)
            else:
                self.lu += [b["text"] for b in r if b.get("type") == "text"]
            return r, False
        except self.o.PlafondAtteint:
            raise
        except Exception as ex:
            self.o.log(f"outil {nom} :", ex)
            return f"Impossible à lire en ce moment ({type(ex).__name__}). Fais sans, et dis-le si ça manque à la réponse.", True

    # ---------------------------------------------------------------- la maison
    def etats(self):
        if self.E is None:
            self.E = {s["entity_id"]: s for s in self.c.ha.etats()}
        return self.E

    def _quand(self, v):
        try:
            d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(self.c.tz)
        except ValueError:
            return ""
        j = (self.n.date() - d.date()).days
        return f"{d:%H:%M}" if j == 0 else f"hier {d:%H:%M}" if j == 1 else f"{d:%d/%m %H:%M}"

    def alias(self):
        """Les noms de la maison (table privée) pour les appareils : « arrivée prévue », « la voiture », les prénoms."""
        T, A = self.c.savoir.table() or {}, {}
        for r, e in (T.get("e") or {}).items():
            if isinstance(e, str):
                A.setdefault(e, []).append(str(r).replace("_", " "))
        for p in T.get("personnes") or []:
            A.setdefault(p[0], []).append(f"{p[1]} {str(p[2]).replace('|', ' ')}")
        for k in ("robots", "volets", "pieces", "lecteurs"):
            for x in T.get(k) or []:
                noms = [str(y) for y in x if isinstance(y, str) and "." not in y]
                for y in x:
                    if isinstance(y, str) and re.fullmatch(r"[a-z_]+\.[a-z0-9_]+", y):
                        A.setdefault(y, []).append(" ".join(noms))
        return A

    def _attributs(self, s, m):
        a = {k: v for k, v in (s.get("attributes") or {}).items() if not SECRET.search(k) and k not in ("friendly_name", "unit_of_measurement", "editable", "id", "device_class", "state_class", "attribution") and v not in (None, "", [], {})}
        # une liste de pièces, de programmes ou de zones ne garde que ses noms, et passe devant : c'est souvent ce qu'il demande
        noms = {k: resume(v) for k, v in a.items() if isinstance(v, (dict, list)) and not k.endswith("_list")}
        reste = {k: v for k, v in a.items() if not isinstance(v, (dict, list)) and v is not False}
        t = json.dumps(dict(noms, **reste), ensure_ascii=False, default=str) if noms or reste else ""
        z = self.etats().get("zone.home") or {}
        za = z.get("attributes") or {}
        if a.get("latitude") is not None and za.get("latitude") is not None and not s["entity_id"].startswith("zone."):
            d = km((a["latitude"], a["longitude"]), (za["latitude"], za["longitude"]))
            t += f" | à {d:.1f} km de la maison à vol d'oiseau (position relevée à {self._quand(s.get('last_updated') or s.get('last_changed'))})"
        return t[:m]

    def o_appareils(self, e):
        q, E = str(e.get("mots") or "").strip(), self.etats()
        if q in E:
            L = [E[q]]
        else:
            A, D = self.alias(), mots(q)
            L = trier([(" ".join([k.replace("_", " ").replace(".", " "), str((s.get("attributes") or {}).get("friendly_name") or "")] + A.get(k, [])), s) for k, s in E.items()
                       if not k.startswith(("sensor.skynet_cerveau", "update.", "conversation.", "tts.", "stt."))], D)
            L.sort(key=lambda s: s.get("state") in ("unavailable", "unknown"))
        if not L:
            return f"Aucun appareil ne répond à « {q} ». Essaie un autre mot, un seul, ou le nom de la pièce."
        out = []
        for s in L[:30]:
            a = s.get("attributes") or {}
            out.append(f"{s['entity_id']} | {a.get('friendly_name') or ''} | {str(s.get('state'))[:200]}{' ' + a['unit_of_measurement'] if a.get('unit_of_measurement') else ''} | depuis {self._quand(s.get('last_changed'))}"
                       + (f"\n   {self._attributs(s, 2600 if len(L) <= 3 else 500)}" if len(L) <= 12 else ""))
        return "\n".join(out) + (f"\n({len(L) - 30} autres : précise)" if len(L) > 30 else "")

    def _date(self, v, defaut):
        try:
            d = dt.datetime.fromisoformat(str(v or "").strip()[:16])
            return d.replace(tzinfo=self.c.tz) if d.tzinfo is None else d
        except ValueError:
            return defaut

    def o_historique(self, e):
        ids = [x for x in (e.get("entites") or []) if x in self.etats()][:4]
        if not ids:
            return "Identifiant inconnu : cherche-le d'abord avec « appareils »."
        a = max(self._date(e.get("du"), self.n - dt.timedelta(days=1)), self.n - dt.timedelta(days=31))
        b = min(self._date(e.get("au"), self.n), self.n)
        out = []
        for i, H in zip(ids, self.c.ha.historique(ids, a.isoformat(), b.isoformat()) or []):
            i = (H[0].get("entity_id") if H else None) or i
            P = [(self._date_utc(x.get("last_changed") or x.get("last_updated")), str(x.get("state"))) for x in H]
            P = [p for p in P if p[0] and p[1] not in ("unavailable", "unknown", "")]
            nb = []
            for q, v in P:
                try:
                    nb.append((q, float(v)))
                except ValueError:
                    nb = None
                    break
            if not P:
                out.append(f"{i} : rien de gardé sur cette période.")
            elif nb and len(nb) > 12:
                mi, ma = min(nb, key=lambda x: x[1]), max(nb, key=lambda x: x[1])
                par = {}
                for q, v in nb:
                    par.setdefault(q.strftime("%d/%m %Hh"), []).append(v)
                pas = max(1, len(par) // 36)
                out.append(f"{i} : mini {mi[1]:g} ({mi[0]:%d/%m %H:%M}), maxi {ma[1]:g} ({ma[0]:%d/%m %H:%M}), début {nb[0][1]:g}, fin {nb[-1][1]:g}. Moyennes par heure : "
                           + ", ".join(f"{k} {sum(v) / len(v):.4g}" for k, v in list(par.items())[::pas]))
            else:
                sans = [p for k, p in enumerate(P) if k == 0 or p[1] != P[k - 1][1]]
                out.append(f"{i} :\n" + "\n".join(f"  {q:%d/%m %H:%M} {v[:80]}" for q, v in sans[-60:]))
        return "\n".join(out) or "Rien de gardé sur cette période."

    def _date_utc(self, v):
        try:
            d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            return d.astimezone(self.c.tz) if d.tzinfo else d.replace(tzinfo=dt.timezone.utc).astimezone(self.c.tz)
        except ValueError:
            return None

    def o_maison(self, e):
        p = re.sub(r"\s+", " ", str(e.get("phrase") or "")).strip()[:300]
        if not p:
            return "Phrase vide."
        r = self.c.a_blanc(p, self.n)
        if not r:
            return "La maison ne comprend pas cette phrase."
        if r.get("genre") == "ordre":
            return f"ORDRE COMPRIS, rien n'est lancé. La maison ferait : {r['dit']}"
        if r.get("genre") == "precise":
            return f"La maison demanderait : {r['dit']}"
        return ("La maison répond : " if r.get("sait", True) else "La maison ne sait pas : ") + r["dit"]

    def o_mode_emploi(self, e):
        return mode_emploi.RUBRIQUES.get(str(e.get("rubrique") or "")) or "Rubrique inconnue."

    # ---------------------------------------------------------------- ce que Skynet garde
    def _liste(self, e, statuts=("needs_action",)):
        return ((self.c.ha.lire("todo", "get_items", {"entity_id": e, "status": list(statuts)}) or {}).get(e) or {}).get("items", [])

    def o_chercher(self, e):
        ou = str(e.get("ou") or "")
        if ou not in SOURCES:
            return "« ou » doit être l'un de : " + ", ".join(SOURCES)
        L = getattr(self, "s_" + ou)()
        D = mots(e.get("mots") or "")
        R = trier(L, D)
        if not R and D:
            return f"Rien sur « {e.get('mots')} » dans {ou} ({len(L)} ligne(s) lues). Essaie un seul mot, un autre mot, ou « mots » vide pour tout voir."
        return "\n".join(R[:40]) + (f"\n({len(R) - 40} autres : précise)" if len(R) > 40 else "")

    def s_rappels(self):
        lr = self.c.opts.get("liste_rappels") or "todo.skynet_rappels"
        O = sorted(self._liste(lr), key=lambda i: str(i.get("due") or "9"))
        F = sorted(self._liste(lr, ("completed",)), key=lambda i: str(i.get("completed") or ""), reverse=True)[:120]
        C = self.c.ce_qui_revient(self.n) if hasattr(self.c, "ce_qui_revient") else {}
        rv = lambda i: f" | {revient.en_clair(C[plat(i.get('summary'))], self.n)}" if str(i.get("description") or "").startswith("[routine]") and plat(i.get("summary")) in C else ""
        f = lambda i, x: (f"{i.get('summary')} {i.get('description') or ''}", f"[{i.get('uid')}] {x} | pour {str(i.get('due') or 'sans date')[:16]} | {i.get('summary')}{rv(i)}" + (f" | note : {' '.join(str(i['description']).split())[:400]}" if i.get("description") else ""))
        return [f(i, "à faire") for i in O] + [f(i, f"FAIT {self._quand(i.get('completed'))}") for i in F]

    def s_mails(self):
        L = []
        for it, f in self.c.pret._items_mails(("needs_action", "completed")):
            q = self.c.pret._recu(f)
            if q and (self.n - q).days <= 60:
                L.append((q, it, f))
        L.sort(key=lambda x: x[0], reverse=True)
        return [(f"{f.get('de')} {it.get('summary')} {f.get('bref') or ''} {f.get('action') or ''}",
                 f"[{it.get('uid')}] {q:%d/%m %H:%M} | {self.o._decode(f.get('de'))} | {it.get('summary')}" + (f" | {str(f['bref'])[:220]}" if f.get("bref") else "") + (f" | limite {f['limite']}" if f.get("limite") else "")
                 + (" | à traiter" if it.get("status") == "needs_action" else f" | {f.get('fait') or 'lu'}")) for q, it, f in L]

    def s_agenda(self):
        ag = self.c.lire_agenda(self.n)
        return [(l, l) for l in (ag.en_clair(self.n, 28) if ag else [])]

    def s_carnet(self):
        return [(f"{i.get('summary')} {i.get('description') or ''}", f"{i.get('summary')}" + (f" ({i['description']})" if i.get("description") else "")) for i in self._liste(self.c.opts.get("liste_carnet") or "todo.skynet_carnet")]

    def s_sujets(self):
        noms = {i.get("uid"): i.get("summary") for i in self._liste(self.c.opts.get("liste_rappels") or "todo.skynet_rappels")}
        out = []
        for i in self._liste(self.c.opts.get("liste_suivis") or "todo.skynet_suivis"):
            try:
                d = json.loads(i.get("description") or "{}")
            except ValueError:
                d = {}
            if not isinstance(d, dict) or d.get("k") in ("des",):
                continue
            d = {k: v for k, v in d.items() if v not in (None, "", [], {}, 0) and k not in ("jn", "uid")}
            if d.get("ra"):
                d["ra"] = [noms.get(u) or "(rappel fait)" for u in d["ra"] if isinstance(u, str)]
            t = json.dumps(d, ensure_ascii=False, default=str)
            out.append((f"{i.get('summary')} {t}", f"{i.get('summary')} : {t[:900]}"))
        return out

    def s_courses(self):
        out = [(f"{k} liste {x}", f"liste {k} : {x}") for k, L in self.o.lire_listes_courses(self.c.ha).items() for x in L]
        for i in sorted(self._liste(self.c.opts.get("liste_commandes") or "todo.courses_commandes", ("needs_action", "completed")), key=lambda i: str(i.get("due") or i.get("completed") or ""), reverse=True)[:6]:
            out.append((f"commande drive {i.get('summary')} {i.get('description') or ''}", f"commande Drive : {i.get('summary')} | {' '.join(str(i.get('description') or '').split())[:900]}"))
        return out

    def s_recettes(self):
        r, out = self.c.recettes, []
        s = r.d.get("semaine") or {}
        tete = {k: s.get(k) for k in ("semaine", "statut", "le", "demande", "pause", "vue", "prete_le", "reception", "pour") if s.get(k)}
        if tete:
            out.append(("semaine idees", "état : " + json.dumps(tete, ensure_ascii=False, default=str)[:900]))
        try:
            out.append(("prochaines idees quand", f"prochaines idées de la semaine : {r.prochain(self.n)}"))
        except Exception:
            pass
        for i, p in enumerate(s.get("propositions") or []):
            et = "gardée" if i in (s.get("gardees") or []) else "refusée" if i in (s.get("refusees") or []) else "proposée"
            pour = p.get("reception") or p.get("pour") or ""
            out.append((f"{p.get('titre')} {pour}", f"idée {et} : {p.get('titre')} ({p.get('temps')})" + (f" pour {json.dumps(pour, ensure_ascii=False, default=str)[:160]}" if pour else "") + " | " + ", ".join(str(c.get("article")) for c in p.get("courses") or [])))
        for p in r.a_cuisiner() or []:
            out.append((f"a cuisiner {p.get('titre')}", f"à cuisiner (gardée) : {p.get('titre')} ({p.get('temps')}) | " + ", ".join(str(c.get("article")) for c in p.get("courses") or [])))
        try:
            out.append(("consignes gouts", "consignes du foyer : " + json.dumps(r.consignes(), ensure_ascii=False, default=str)[:1200]))
        except Exception:
            pass
        return out

    def s_missions(self):
        L = sorted(self.c.missions.d["missions"].values(), key=lambda m: m.get("le") or "", reverse=True)[:25]
        garde = ("id", "titre", "demande", "statut", "jour", "le", "resume", "hypotheses", "contexte", "etapes", "propositions", "choix", "ajoute", "texte", "mail", "rappels", "conseils")
        return [(json.dumps({k: m.get(k) for k in garde}, ensure_ascii=False, default=str), json.dumps({k: m[k] for k in garde if m.get(k) not in (None, "", [], {})}, ensure_ascii=False, default=str)[:2600]) for m in L]

    def s_echanges(self):
        out = []
        for x in reversed(self.o.lire_json("fil.json", [])):
            if re.match(r"q[xtb]", str(x.get("id"))) or str(x.get("question") or "").startswith("ESSAI"):
                continue
            rep = " / ".join(str(y) for y in [x.get("essentiel"), x.get("sous"), " ; ".join(f"{l.get('quand') or ''} {l.get('quoi')}".strip() for l in x.get("lignes") or []), x.get("suite")] if y)
            l = f"{self._quand(x.get('le'))} | lui : {str(x.get('question'))[:260]} | Skynet : {rep[:420]}" + (f" | fait : {x['fait']}" if x.get("fait") else "")
            out.append((l, l))
        try:
            for x in reversed(self.c.liens.d.get("ech") or []):
                l = f"{self._quand(x.get('le'))} | (dans un sujet) lui : {x.get('q')} | Skynet : {str(x.get('r') or '')[:300]}"
                out.append((l, l))
        except Exception:
            pass
        return out

    def s_colis(self):
        out = []
        for i in self._liste("todo.skynet_colis", ("needs_action", "completed"))[-60:]:
            t = " ".join(str(i.get("description") or "").split())[:500]
            out.append((f"{i.get('summary')} {t}", f"{i.get('summary')} | {'en cours' if i.get('status') == 'needs_action' else 'classé'} | {t}"))
        return out

    def s_affaires(self):
        out = []
        for a in self.c.affaires.d["affaires"].values():
            t = json.dumps({k: v for k, v in a.items() if v not in (None, "", [], {})}, ensure_ascii=False, default=str)
            out.append((t, f"{a.get('nom')} : {t[:3000]}"))
        return out

    # ---------------------------------------------------------------- les mails, en entier
    def o_ouvrir_mail(self, e):
        u = str(e.get("uid") or "").strip().strip("[]")
        if any(x["uid"] == u for x in self.ouverts):
            return "Déjà ouvert plus haut."
        if len(self.ouverts) >= 5:
            return "Cinq mails déjà ouverts : réponds avec ça."
        it, f = next(((it, f) for it, f in self.c.pret._items_mails(("needs_action", "completed")) if it.get("uid") == u), (None, None))
        if not it:
            return "Ce mail n'est pas dans la liste : prends l'identifiant entre crochets donné par « chercher »."
        y, blocs, _ = self.c.ouvrir_un_mail(it, f)
        self.ouverts.append(y)
        return [{"type": "text", "text": f"De : {y['de']}\nObjet : {y['objet']}\nReçu : {y['recu']}\nPièces jointes : {', '.join(y.get('pieces') or []) or 'aucune'}\n\n{y['texte']}"}] + blocs

    def o_gmail(self, e):
        if not self.c.gmail.pret():
            return "Gmail n'est pas relié."
        q = re.sub(r"\s+", " ", str(e.get("requete") or "")).strip()[:200]
        out = []
        R = [m if isinstance(m, dict) else {"texte": str(m)} for m in self.c.gmail.chercher(q, 20) or []]
        if len(R) > 5:  # beaucoup de mails : une ligne chacun, avec les montants : de quoi compter en une seule recherche
            for y in R:
                t = " ".join(str(y.get("texte") or "").split())
                E = list(dict.fromkeys(re.findall(r"(?:[^\s€]+ ){0,4}\d[\d  ]*(?:[.,]\d{2})? ?(?:€|EUR\b)", t)))[:5]
                out.append(" | ".join(x for x in (str(y.get("date") or "")[:22], str(y.get("de") or "")[:60], str(y.get("objet") or "")[:120], t[:150], "montants : " + " ; ".join(E) if E else "", "uid " + str(y.get("uid") or "")) if x))
            return f"{'Les 20 plus récents (il y en a peut-être plus : découpe par dates avec after: et before:)' if len(R) >= 20 else str(len(R)) + ' mails, tous ceux qui répondent à la recherche'}, du plus récent au plus ancien :\n" + "\n".join(out)
        for y in R:
            out.append(" | ".join(f"{k} : {' '.join(str(v).split())[:1200 if k in ('texte', 'corps') else 160]}" for k, v in y.items() if isinstance(v, (str, int, float)) and v not in ("", None)))
        return "\n\n".join(out)
