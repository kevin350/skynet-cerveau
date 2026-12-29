"""La base de Skynet : un seul fichier SQLite, un seul format pour tout.

- chose   : tout objet (rappel, article, mail, sujet, étape, magasin, idée…), même format quelle que soit la sorte.
- lien    : ce qui va avec quoi (dans, nourrit, débloque, couvre, remplace, vient de, preuve, pareil, pas pareil).
- fait    : ce que Skynet sait, avec sa source, sa date et sa solidité.
- journal : tout ce qui s'est passé, jamais réécrit.
- lot, geste : une demande préparée, puis faite et vérifiée.
- sorte, savoir_faire : des réglages, pas du code.

Aucun nom ni donnée du foyer dans ce fichier : la base vit dans /data, jamais dans le dépôt."""
import contextlib
import datetime as dt
import glob
import json
import os
import re
import sqlite3
import threading
import uuid

from savoir import plat

VERSION = 1

VIDES = set("le la les l un une des du de d a au aux et en dans sur pour par avec mon ma mes ton ta tes son sa ses ce cet cette ces que qui quoi quand est ai il elle on je tu me moi y ne pas plus faut faire fait ont ils qu se si ou".split())

# Solidité d'une information : la plus faible n'efface jamais la plus forte.
SUPPOSE, DEDUIT, PROUVE, DIT = 0, 1, 2, 3
ETATS = ("propose", "valide", "parti", "fait", "abandonne", "remplace", "perime", "retire")
OUVERTS = ("propose", "valide", "parti")
LIENS = ("dans", "nourrit", "debloque", "couvre", "remplace", "vient_de", "preuve", "pareil", "pas_pareil")
CHAMPS = ("sorte", "titre", "etat", "debut", "fin", "lieu", "qui", "quantite", "unite", "prix", "prix_nature", "prix_le", "confiance", "sujet", "plus")

SCHEMA_1 = """
CREATE TABLE chose (
  id TEXT PRIMARY KEY, sorte TEXT NOT NULL, titre TEXT NOT NULL DEFAULT '', etat TEXT NOT NULL DEFAULT 'valide',
  debut TEXT, fin TEXT, lieu TEXT, qui TEXT, quantite REAL, unite TEXT, prix REAL, prix_nature TEXT, prix_le TEXT,
  source TEXT NOT NULL DEFAULT 'base', ref TEXT, lu_le TEXT, confiance INTEGER NOT NULL DEFAULT 2, sujet TEXT,
  plus TEXT NOT NULL DEFAULT '{}', version INTEGER NOT NULL DEFAULT 1, cree TEXT NOT NULL, maj TEXT NOT NULL);
CREATE UNIQUE INDEX chose_ref ON chose(source, ref) WHERE ref IS NOT NULL;
CREATE INDEX chose_sorte ON chose(sorte, etat);
CREATE INDEX chose_debut ON chose(debut) WHERE debut IS NOT NULL;
CREATE INDEX chose_sujet ON chose(sujet) WHERE sujet IS NOT NULL;
CREATE TABLE lien (
  de TEXT NOT NULL, vers TEXT NOT NULL, sorte TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', confiance INTEGER NOT NULL DEFAULT 2,
  cree TEXT NOT NULL, PRIMARY KEY (de, vers, sorte)) WITHOUT ROWID;
CREATE INDEX lien_vers ON lien(vers, sorte);
CREATE TABLE fait (
  id INTEGER PRIMARY KEY, sur TEXT NOT NULL, attribut TEXT NOT NULL, valeur TEXT NOT NULL, a_qui TEXT NOT NULL DEFAULT '',
  portee TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT '', vu TEXT NOT NULL, jusqua TEXT, confiance INTEGER NOT NULL DEFAULT 2,
  UNIQUE (sur, attribut, valeur, a_qui, source, vu));
CREATE INDEX fait_sur ON fait(sur, attribut);
CREATE TABLE journal (
  id INTEGER PRIMARY KEY, le TEXT NOT NULL, qui TEXT NOT NULL, quoi TEXT NOT NULL, chose TEXT, lot TEXT, avant TEXT, apres TEXT);
CREATE INDEX journal_chose ON journal(chose);
CREATE INDEX journal_lot ON journal(lot);
CREATE TABLE lot (
  id TEXT PRIMARY KEY, demande TEXT NOT NULL DEFAULT '', sujet TEXT, etat TEXT NOT NULL, empreinte TEXT NOT NULL DEFAULT '',
  reponse TEXT NOT NULL DEFAULT '', plus TEXT NOT NULL DEFAULT '{}', cree TEXT NOT NULL, maj TEXT NOT NULL);
CREATE INDEX lot_etat ON lot(etat);
CREATE TABLE geste (
  lot TEXT NOT NULL, n INTEGER NOT NULL, garde INTEGER NOT NULL DEFAULT 1, etat TEXT NOT NULL DEFAULT 'a_faire', raison TEXT NOT NULL DEFAULT '',
  corps TEXT NOT NULL, PRIMARY KEY (lot, n)) WITHOUT ROWID;
CREATE TABLE sorte (nom TEXT PRIMARY KEY, plus TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE savoir_faire (nom TEXT PRIMARY KEY, texte TEXT NOT NULL, par TEXT NOT NULL DEFAULT 'depot', maj TEXT NOT NULL) WITHOUT ROWID;
CREATE TABLE ancien (fichier TEXT NOT NULL, cle TEXT NOT NULL, rang INTEGER NOT NULL, contenu TEXT NOT NULL, PRIMARY KEY (fichier, cle)) WITHOUT ROWID;
CREATE TABLE ancien_fichier (fichier TEXT PRIMARY KEY, forme TEXT NOT NULL, nombre INTEGER NOT NULL, empreinte TEXT NOT NULL, lu_le TEXT NOT NULL) WITHOUT ROWID;
"""
SCHEMA_2 = """
CREATE TABLE IF NOT EXISTS echange (le TEXT NOT NULL, sujet TEXT NOT NULL DEFAULT '', page TEXT NOT NULL DEFAULT '', lui TEXT NOT NULL, toi TEXT NOT NULL, corps TEXT NOT NULL DEFAULT '{}');
CREATE INDEX IF NOT EXISTS echange_sujet ON echange(sujet);
"""
MOTS = "CREATE VIRTUAL TABLE mots USING fts5(texte, chose UNINDEXED, tokenize = 'unicode61 remove_diacritics 2', prefix = '3 4')"

# ---------------------------------------------------------------- ce qui n'entre jamais dans la base
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]{4}){3,7}(?:[ ]?[A-Z0-9]{1,3})?\b")
_CARTE = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")
_CODE = re.compile(r"((?:mot de passe|password|code (?:de |d['’])?(?:securite|sécurité|verification|vérification|confirmation|connexion|acces|accès|validation)|code (?:pin|secret|sms|otp)|otp)[^\n\d]{0,40}?[:=\s])\s*([A-Za-z0-9@#$!%*?&_-]{4,})", re.I)


def _luhn(ch):
    s = 0
    for i, c in enumerate(reversed(ch)):
        n = int(c)
        if i % 2:
            n = n * 2 - 9 if n > 4 else n * 2
        s += n
    return s % 10 == 0


def propre(t):
    """Le texte sans numéro de carte, IBAN, mot de passe ni code de sécurité. Les numéros de commande et de colis restent."""
    if not isinstance(t, str) or len(t) < 6:
        return t
    t = _IBAN.sub("[numéro retiré]", t)

    def carte(m):
        ch = re.sub(r"\D", "", m.group(0))
        return "[numéro retiré]" if 13 <= len(ch) <= 19 and ch[0] in "23456" and (" " in m.group(0) or "-" in m.group(0) or len(ch) == 16) and _luhn(ch) else m.group(0)
    t = _CARTE.sub(carte, t)
    return _CODE.sub(lambda m: m.group(1) + " [code retiré]" if re.search(r"\d|[@#$!%*?&]", m.group(2)) else m.group(0), t)


def _propre(v):
    if isinstance(v, str):
        return propre(v)
    if isinstance(v, list):
        return [_propre(x) for x in v]
    if isinstance(v, dict):
        return {k: _propre(x) for k, x in v.items()}
    return v


js = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


class Base:
    def __init__(self, chemin=":memory:", horloge=None):
        self.chemin, self.horloge = chemin, horloge or (lambda: dt.datetime.now().astimezone())
        self.verrou, self._prof = threading.RLock(), 0
        self.db = sqlite3.connect(chemin, check_same_thread=False, isolation_level=None, timeout=15)
        self.db.row_factory = sqlite3.Row
        for p in ("journal_mode=WAL", "synchronous=FULL", "cache_size=-8000", "foreign_keys=ON", "temp_store=MEMORY"):
            self.db.execute("PRAGMA " + p)
        self._structure()

    # ------------------------------------------------------------ structure, copies
    def _structure(self):
        v = self.db.execute("PRAGMA user_version").fetchone()[0]
        if v > VERSION:
            raise RuntimeError(f"base plus récente ({v}) que le code ({VERSION})")
        if v < 1:
            self.db.executescript("BEGIN;" + SCHEMA_1 + "PRAGMA user_version=1;COMMIT;")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='echange'").fetchone():  # la conversation : une table de plus, sans changer de version, pour que le code d'avant sache toujours ouvrir la base
            self.db.executescript("BEGIN;" + SCHEMA_2 + "COMMIT;")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE name='mots'").fetchone():
            try:
                self.db.execute(MOTS)
            except sqlite3.OperationalError:  # SQLite sans index de mots : une table simple, mêmes réponses, plus lente
                self.db.execute("CREATE TABLE mots (texte TEXT, chose TEXT)")
        self.index = "fts5" in self.db.execute("SELECT sql FROM sqlite_master WHERE name='mots'").fetchone()[0]

    def saine(self):
        return self.db.execute("PRAGMA quick_check").fetchone()[0] == "ok"

    def copier(self, dossier, garder=7):
        """Une copie propre, même pendant l'usage. Relue avant de remplacer les anciennes : une copie abîmée ne compte pas."""
        os.makedirs(dossier, exist_ok=True)
        f = os.path.join(dossier, f"skynet-{self.horloge():%Y%m%d-%H%M%S}.db")
        with self.verrou:
            d = sqlite3.connect(f)
            self.db.backup(d)
        ok = d.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        d.execute("PRAGMA journal_mode=DELETE")
        d.close()
        if not ok:
            os.remove(f)
            raise RuntimeError("copie de la base abîmée")
        for x in sorted(glob.glob(os.path.join(dossier, "skynet-*.db")))[:-garder]:
            os.remove(x)
        return f

    def fermer(self):
        self.db.close()

    @contextlib.contextmanager
    def ensemble(self):
        """Tout ou rien : une coupure au milieu ne laisse jamais la base à moitié écrite."""
        with self.verrou:
            if self._prof:
                self._prof += 1
                try:
                    yield self
                finally:
                    self._prof -= 1
                return
            self.db.execute("BEGIN IMMEDIATE")
            self._prof = 1
            try:
                yield self
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            else:
                self.db.execute("COMMIT")
            finally:
                self._prof = 0

    def lire(self, sql, *a):
        with self.verrou:
            return self.db.execute(sql, a).fetchall()

    def un(self, sql, *a):
        with self.verrou:
            return self.db.execute(sql, a).fetchone()

    def local(self, d):
        """Une heure sans fuseau est toujours celle de la maison, été comme hiver ; jamais celle de la machine (l'app tourne à l'heure universelle)."""
        return d.replace(tzinfo=self.horloge().tzinfo) if d.tzinfo is None else d.astimezone(self.horloge().tzinfo)

    def maintenant(self):
        return self.horloge().isoformat(timespec="seconds")

    # ------------------------------------------------------------ choses
    @staticmethod
    def _chose(r):
        return None if r is None else dict(r, plus=json.loads(r["plus"]))

    def chose(self, id):
        return self._chose(self.un("SELECT * FROM chose WHERE id=?", id))

    def par_ref(self, source, ref):
        return self._chose(self.un("SELECT * FROM chose WHERE source=? AND ref=?", source, ref))

    def choses(self, sorte=None, etats=OUVERTS, source=None, sujet=None, de=None, a=None, n=1000):
        q, v = [], []
        for c, x in (("sorte", sorte), ("etat", etats), ("source", source), ("sujet", sujet)):
            if x is not None:
                L = [x] if isinstance(x, str) else list(x)
                q.append(f"{c} IN ({','.join('?' * len(L))})")
                v += L
        for op, x in ((">=", de), ("<", a)):
            if x:
                q.append(f"debut {op} ?")
                v.append(x)
        return [self._chose(r) for r in self.lire(f"SELECT * FROM chose{' WHERE ' + ' AND '.join(q) if q else ''} ORDER BY debut IS NULL, debut, rowid LIMIT {int(n)}", *v)]

    def poser(self, c, qui="skynet", lot=None, note=True):
        """Crée ou met à jour. Reconnue par son id, sinon par (source, ref). Rend (id, ce qui a changé). Rien de changé = rien d'écrit."""
        c = dict(c)
        inconnus = set(c) - set(CHAMPS) - {"id", "source", "ref", "lu_le"}
        if inconnus:
            raise ValueError("champs inconnus : " + ", ".join(sorted(inconnus)))
        if c.get("etat") not in (None,) + ETATS:
            raise ValueError("état inconnu : " + str(c["etat"]))
        for k in ("titre", "lieu", "qui", "plus"):
            if k in c:
                c[k] = _propre(c[k] if k == "plus" or c[k] is None else str(c[k]))
        with self.ensemble():
            n = self.maintenant()
            a = self.chose(c["id"]) if c.get("id") else self.par_ref(c.get("source") or "base", c["ref"]) if c.get("ref") else None
            if a is None:
                i = c.get("id") or uuid.uuid4().hex[:16]
                v = {k: c.get(k) for k in CHAMPS if c.get(k) is not None}
                v.setdefault("sorte", "note")
                v["plus"] = js(v.get("plus") or {})
                v.update(id=i, source=c.get("source") or "base", ref=c.get("ref"), lu_le=c.get("lu_le"), cree=n, maj=n)
                self.db.execute(f"INSERT INTO chose ({','.join(v)}) VALUES ({','.join('?' * len(v))})", list(v.values()))
                self._indexer(i, v.get("titre"), v["sorte"], json.loads(v["plus"]), c.get("lieu"), c.get("qui"))
                if note:
                    self.noter(qui, "nouveau", i, lot, None, {k: c[k] for k in CHAMPS if c.get(k) is not None and k != "plus"})
                return i, dict.fromkeys(k for k in CHAMPS if c.get(k) is not None)
            d = {k: c[k] for k in CHAMPS if k in c and c[k] != a[k]}
            r = {k: c[k] for k in ("ref", "source") if c.get(k) and c[k] != a[k]}
            if d or r:
                w = dict(d, **r, version=a["version"] + 1, maj=n)
                if "plus" in w:
                    w["plus"] = js(w["plus"])
                if c.get("lu_le"):
                    w["lu_le"] = c["lu_le"]
                self.db.execute(f"UPDATE chose SET {','.join(k + '=?' for k in w)} WHERE id=?", list(w.values()) + [a["id"]])
                if {"titre", "plus", "lieu", "qui"} & set(d):
                    x = dict(a, **d)
                    self._indexer(a["id"], x["titre"], x["sorte"], x["plus"], x["lieu"], x["qui"])
                if note and set(d) - {"plus"}:
                    self.noter(qui, "changé", a["id"], lot, {k: a[k] for k in d if k != "plus"}, {k: d[k] for k in d if k != "plus"})
            return a["id"], {k: a[k] for k in d}

    def _indexer(self, i, titre, sorte, plus, lieu, qui):
        L = [titre or "", lieu or "", qui or ""]

        def creuse(v, n=0):
            if isinstance(v, str):
                if not v.startswith(("http", "{", "[{")) and len(v) > 1:
                    L.append(v[:2000])
            elif n < 4 and isinstance(v, (list, dict)):
                for x in (v.values() if isinstance(v, dict) else v):
                    creuse(x, n + 1)
        creuse({k: v for k, v in plus.items() if not k.startswith("_")})
        self.db.execute("DELETE FROM mots WHERE chose=?", [i])
        self.db.execute("INSERT INTO mots (texte, chose) VALUES (?, ?)", [re.sub(r"\brdv\b", "rdv rendez vous", propre(plat(" ".join(L)))) + " " + plat(sorte), i])

    def chercher(self, texte, sortes=None, n=20, etats=None, large=False):
        """Les choses qui ont tous les mots, sinon le plus de mots. large : tout ce qui touche à un des mots, les mots rares comptant le plus."""
        M = [m for m in dict.fromkeys(plat(texte).split()) if len(m) > 1 and m not in VIDES] or [m for m in plat(texte).split() if len(m) > 1]
        if not M:
            return []
        racine = lambda m: m[:-1] if len(m) > 4 and m[-1] in "sx" else m
        q = " OR ".join(f'"{racine(m)}"*' for m in M)
        S, v = {}, []
        for r in self.lire("SELECT chose, texte, bm25(mots) AS b FROM mots WHERE mots MATCH ? ORDER BY b LIMIT 400", q) if self.index else self.lire("SELECT chose, texte, 0 AS b FROM mots WHERE " + " OR ".join("' ' || texte LIKE ?" for _ in M), *[f"% {racine(m)}%" for m in M]):
            sac = r["texte"].split()
            S[r["chose"]] = (sum(any(w.startswith(racine(m)) for w in sac) for m in M), -r["b"])
        haut = max((x[0] for x in S.values()), default=0)
        for i, (k, b) in S.items():
            if large or k == haut or haut > 2 and k >= haut - 1:
                c = self.chose(i)
                if c and (sortes is None or c["sorte"] in sortes) and (etats is None or c["etat"] in etats):
                    v.append(((b * (2 if c["etat"] in OUVERTS else 1), c["maj"]) if large else (k, c["etat"] in OUVERTS, b, c["maj"]), c))
        return [c for _, c in sorted(v, key=lambda x: x[0], reverse=True)[:n]]

    # ------------------------------------------------------------ liens
    def lier(self, de, vers, sorte, source="skynet", confiance=PROUVE, lot=None):
        """« dans » et « débloque » ne font jamais de cercle. Un « pas pareil » dit par lui empêche de réunir de nouveau."""
        if sorte not in LIENS:
            raise ValueError("lien inconnu : " + sorte)
        if de == vers or not self.un("SELECT 1 FROM chose WHERE id=?", de) or not self.un("SELECT 1 FROM chose WHERE id=?", vers):
            return False
        if sorte in ("dans", "debloque", "remplace") and self._atteint(vers, de, sorte):
            return False
        if confiance < DIT and (self.un("SELECT 1 FROM lien WHERE sorte='pas_pareil' AND (de=? AND vers=? OR de=? AND vers=?)", de, vers, vers, de)):
            return False
        with self.ensemble():
            a = self.un("SELECT confiance FROM lien WHERE de=? AND vers=? AND sorte=?", de, vers, sorte)
            if a and a["confiance"] >= confiance:
                return True
            self.db.execute("INSERT OR REPLACE INTO lien VALUES (?,?,?,?,?,?)", [de, vers, sorte, source, confiance, self.maintenant()])
            if sorte == "dans":
                self.db.execute("UPDATE chose SET sujet=? WHERE id=? AND (sujet IS NULL OR ?>=2)", [vers, de, confiance])
            self.noter(source, "lié", de, lot, None, {"vers": vers, "sorte": sorte})
        return True

    def delier(self, de, vers, sorte=None, source="skynet", lot=None):
        with self.ensemble():
            L = self.lire("SELECT sorte FROM lien WHERE de=? AND vers=? AND (? IS NULL OR sorte=?)", de, vers, sorte, sorte)
            for r in L:
                self.db.execute("DELETE FROM lien WHERE de=? AND vers=? AND sorte=?", [de, vers, r["sorte"]])
                if r["sorte"] == "dans":
                    self.db.execute("UPDATE chose SET sujet=NULL WHERE id=? AND sujet=?", [de, vers])
                self.noter(source, "délié", de, lot, {"vers": vers, "sorte": r["sorte"]}, None)
        return len(L)

    def _atteint(self, a, b, sorte):
        vus, P = set(), [a]
        while P:
            x = P.pop()
            if x == b:
                return True
            if x not in vus:
                vus.add(x)
                P += [r["vers"] for r in self.lire("SELECT vers FROM lien WHERE de=? AND sorte=?", x, sorte)]
        return False

    def lies(self, id, sorte=None, sens="vers"):
        """sens « vers » : ce que cette chose vise. « de » : ce qui la vise (le contenu d'un sujet)."""
        c, d = ("de", "vers") if sens == "vers" else ("vers", "de")
        return [dict(self._chose(r), lien=r["_s"]) for r in self.lire(f"SELECT c.*, l.sorte AS _s FROM lien l JOIN chose c ON c.id=l.{d} WHERE l.{c}=? AND (? IS NULL OR l.sorte=?) ORDER BY c.debut IS NULL, c.debut, c.rowid", id, sorte, sorte)]

    # ------------------------------------------------------------ faits
    def apprendre(self, sur, attribut, valeur, source, vu=None, confiance=PROUVE, a_qui="", portee="", jusqua=None):
        """Garde l'histoire. Redit à l'identique par la même source : seule la date avance."""
        valeur, vu = js(_propre(valeur)), vu or self.maintenant()
        with self.ensemble():
            a = self.un("SELECT id, vu, jusqua, confiance FROM fait WHERE sur=? AND attribut=? AND valeur=? AND a_qui=? AND source=? ORDER BY vu DESC", sur, attribut, valeur, a_qui, source)
            if a and attribut not in ("prix", "achat"):
                if vu > a["vu"] or jusqua != a["jusqua"] or confiance != a["confiance"]:
                    self.db.execute("UPDATE fait SET vu=max(vu, ?), jusqua=?, confiance=? WHERE id=?", [vu, jusqua, confiance, a["id"]])
                return a["id"]
            self.db.execute("INSERT OR IGNORE INTO fait (sur, attribut, valeur, a_qui, portee, source, vu, jusqua, confiance) VALUES (?,?,?,?,?,?,?,?,?)", [sur, attribut, valeur, a_qui, portee, source, vu, jusqua, confiance])
            return self.un("SELECT id FROM fait WHERE sur=? AND attribut=? AND valeur=? AND a_qui=? AND source=? AND vu=?", sur, attribut, valeur, a_qui, source, vu)["id"]

    def oublier(self, sur, attribut=None, source=None):
        with self.ensemble():
            return self.db.execute("DELETE FROM fait WHERE sur=? AND (? IS NULL OR attribut=?) AND (? IS NULL OR source=?)", [sur, attribut, attribut, source, source]).rowcount

    def faits(self, sur=None, attribut=None, le=None, a_qui=None):
        """Du plus solide au moins solide, puis du plus récent au plus ancien. Un fait périmé n'est pas rendu."""
        le = le or self.maintenant()
        L = self.lire("SELECT * FROM fait WHERE (? IS NULL OR sur=?) AND (? IS NULL OR attribut=?) AND (? IS NULL OR a_qui=?) AND (jusqua IS NULL OR jusqua>=?) ORDER BY confiance DESC, vu DESC, id DESC", sur, sur, attribut, attribut, a_qui, a_qui, le)
        return [dict(r, valeur=json.loads(r["valeur"])) for r in L]

    def sait(self, sur, attribut, defaut=None):
        L = self.faits(sur, attribut)
        return L[0]["valeur"] if L else defaut

    # ------------------------------------------------------------ journal
    def noter(self, qui, quoi, chose=None, lot=None, avant=None, apres=None):
        with self.verrou:
            self.db.execute("INSERT INTO journal (le, qui, quoi, chose, lot, avant, apres) VALUES (?,?,?,?,?,?,?)",
                            [self.maintenant(), qui, quoi, chose, lot, None if avant is None else js(avant), None if apres is None else js(apres)])

    def histoire(self, chose=None, lot=None, n=50):
        return [dict(r, avant=r["avant"] and json.loads(r["avant"]), apres=r["apres"] and json.loads(r["apres"])) for r in
                self.lire("SELECT * FROM journal WHERE (? IS NULL OR chose=?) AND (? IS NULL OR lot=?) ORDER BY id DESC LIMIT ?", chose, chose, lot, lot, n)]

    # ------------------------------------------------------------ la fiche d'une chose (le « CRM »)
    def fiche(self, id):
        c = self.chose(id)
        if not c:
            return None
        return {"chose": c, "contient": self.lies(id, "dans", "de"), "avec": [x for x in self.lies(id) + self.lies(id, sens="de") if x["lien"] != "dans"],
                "dans": self.lies(id, "dans"), "faits": self.faits(id), "histoire": self.histoire(id, n=20)}

    # ------------------------------------------------------------ réglages
    def sorte(self, nom):
        r = self.un("SELECT plus FROM sorte WHERE nom=?", nom)
        return json.loads(r["plus"]) if r else {}

    def regler_sorte(self, nom, plus):
        with self.ensemble():
            self.db.execute("INSERT OR REPLACE INTO sorte VALUES (?,?)", [nom, js(plus)])

    def savoir_faire(self, nom):
        r = self.un("SELECT texte FROM savoir_faire WHERE nom=?", nom)
        return r["texte"] if r else ""

    def regler_savoir_faire(self, nom, texte, par="lui"):
        """Corrigé à la main : le dépôt ne l'écrase plus."""
        with self.ensemble():
            a = self.un("SELECT par FROM savoir_faire WHERE nom=?", nom)
            if par == "depot" and a and a["par"] != "depot":
                return False
            self.db.execute("INSERT OR REPLACE INTO savoir_faire VALUES (?,?,?,?)", [nom, texte, par, self.maintenant()])
            return True
