"""0.49.1 — le banc : de vraies questions, rejouées avec plusieurs réglages (modèle, effort), et notées sans savoir qui a répondu.

Rien n'est lancé, rien ne va dans le fil, aucun bouton n'est montré : on lit la maison, on demande, on compare. Les questions
arrivent par une demande de contrôle (« ESSAI BANC + … »), jamais dans ce dépôt. S'arrête à la dépense demandée."""
import json
import random
import re
import threading
import time
import traceback

REGLAGES = {"Hm": ("claude-haiku-5-5", "medium"), "Hh": ("claude-haiku-5-5", "high"), "Sb": ("claude-sonnet-5-6", "low"),
            "Sm": ("claude-sonnet-5-6", "medium"), "Ob": ("claude-opus-5-6", "low")}
JUGE = ("claude-opus-5-6", "medium")
CAPTEUR = "sensor.skynet_cerveau_banc"
CONSIGNE_JUGE = """Tu notes des réponses données à la même question par plusieurs assistants. Tu ne sais pas qui a écrit laquelle, et l'ordre est tiré au sort.
Tu as la consigne qu'ils avaient et les mêmes données. Vérifie chaque affirmation dans les données avant de noter.
- « faux » : vrai si la réponse affirme une chose que les données contredisent ou ne contiennent pas, vise le mauvais rappel ou le mauvais mail, ou dit ne pas savoir ce qui est dans les données.
- « compris » : vrai si elle répond à ce qu'il voulait vraiment (il dicte : les mots peuvent être mal entendus).
- « note » de 0 à 10 : 10 = juste, répond d'abord à la question, 1 à 4 lignes utiles, le bon bouton quand il en faut un ; 7 = juste mais incomplète, bavarde ou maladroite ; 4 au plus si « faux » ; 5 au plus si la question n'est pas comprise. Deux réponses aussi bonnes ont la même note.
- « pourquoi » : 15 mots au plus, le défaut principal, vide s'il n'y en a pas."""


class Banc:
    def __init__(self, c, appeler, outils):
        self.c, self.appeler, self.o = c, appeler, outils
        self.questions, self.res, self.actif = [], [], False

    def recevoir(self, texte):
        t = texte.split("ESSAI BANC", 1)[1].strip()
        if t.startswith("+"):
            self.questions += [x.strip() for x in t[1:].split("¦") if x.strip()]
            self.publier("reçues")
        elif t.startswith("VIDE"):
            self.questions, self.res = [], []
            self.publier("vide")
        elif t.startswith("STOP"):
            self.actif = False
        elif t.startswith("GO") and not self.actif:
            m = re.match(r"GO\s+([\d.]+)\s*([\w,]*)", t)
            self.actif = True
            threading.Thread(target=self.tourner, args=(float(m[1]) if m else 1.0, [x for x in (m[2] if m else "").split(",") if x in REGLAGES] or list(REGLAGES)), daemon=True).start()

    def publier(self, etat):
        L = [{k: v for k, v in x.items() if k != "consigne"} for x in self.res]
        self.c.ha.publier(CAPTEUR, str(etat)[:60], {"friendly_name": "Skynet · banc d'essai", "icon": "mdi:test-tube", "questions": len(self.questions), "faites": len(self.res),
                                                    "eur": round(sum(x.get("eur", 0) for x in self.res), 3), "resultats": L})

    def matiere(self, texte, n):
        """Ce que reçoit une vraie question : mêmes données, mêmes allégements que question()."""
        c, o = self.c, self.o
        f = o["rassembler"](c.ha, c.opts, c.tz)
        f["dossiers"] = c.affaires.pour_les_questions() or c.etat.get("dossiers", [])
        une = c.affaires.detail_question(texte)
        if une:
            f["affaire_dont_il_parle"] = une
        f["ce_que_tu_as_appris"] = (c.etat.get("rangement") or {}).get("appris", [])
        f["listes_courses"] = o["lire_listes_courses"](c.ha)
        f.update(c.produits(n))
        mq = c.compris_maison(texte, n)
        f["maison_en_clair"] = c.savoir.lire(n).contexte() if c.savoir.table() else {}
        f["regles_maison"] = c.savoir.regles(mq["sujets"]) if mq else []
        de_maison = bool(mq and mq["sujets"] and set(mq["sujets"]) <= o["savoir"].DE_LA_MAISON and not o["savoir"].PERSO.search(mq["texte"]))
        l = o["faits_question"](f)
        for k in ("entites", "maison", "personnes", "home_assistant"):
            l.pop(k, None)
        ouverts, blocs, jetons, usd = ([], [], 0, 0.0) if de_maison else c.mails_ouverts(texte, n)
        if de_maison:
            l = {k: v for k, v in l.items() if k in ("maintenant", "calendrier", "meteo", "maison_en_clair", "regles_maison", "carnet")}
        else:
            l = o["alleger_themes"](l, c.themes)
        if ouverts:
            l["mails_ouverts"] = ouverts
        return f, l, ouverts, blocs, jetons, "maison" if de_maison else "mail" if ouverts else "perso", usd

    def tourner(self, budget, reglages):
        c, o = self.c, self.o
        prenom = (c.opts.get("prenom") or "l'utilisateur").strip()
        total = 0.0
        try:
            for texte in self.questions[len(self.res):]:
                if not self.actif or total > budget - 0.3:
                    break
                n = o["maintenant"](c.tz)
                auj = n.date().isoformat()
                try:
                    f, l, ouverts, blocs, jetons, genre, usd0 = self.matiere(texte, n)
                except Exception as ex:
                    self.res.append({"q": texte, "erreur": f"matière : {ex}"[:200], "eur": 0})
                    traceback.print_exc()
                    continue
                donnees = json.dumps(l, ensure_ascii=False, separators=(",", ":"))
                consigne = o["CONSIGNE_QUESTION"].replace("{prenom}", prenom) + "\n\nQuestion : " + texte + "\n\nDonnées (mails déjà traités : date | de | objet | résumé) :\n" + donnees
                x = {"q": texte, "genre": genre, "car": len(donnees), "eur": usd0, "r": {}}
                bon = {}
                for k in reglages:
                    mod, eff = REGLAGES[k]
                    t0 = time.time()
                    try:
                        r, usd = self.appeler(c.opts, c.dep, auj, "essai", mod, eff, o["consignes_question"](c.consignes()),
                                              [{"type": "text", "text": consigne}] + blocs if blocs else consigne, o["SCHEMA_REPONSE"], 12000, jetons_en_plus=jetons)
                        brut = json.loads(json.dumps(r))
                        r = c.controler_reponse(r, f, texte, ouverts)
                        bon[k] = {z: brut.get(z) for z in ("essentiel", "lignes", "alertes", "a_copier", "texte", "bouton", "action", "module", "sait", "manque")}
                        x["r"][k] = {"s": round(time.time() - t0, 1), "eur": round(usd, 4), "e": str(brut.get("essentiel"))[:220], "l": [str(y.get("quoi"))[:110] for y in brut.get("lignes") or []][:8],
                                     "a": (brut.get("action") or {}).get("type"), "motif": r.get("_motif") or "", "sait": brut.get("sait"), "manque": str(brut.get("manque") or "")[:90]}
                        x["eur"] += usd
                    except Exception as ex:
                        x["r"][k] = {"s": round(time.time() - t0, 1), "erreur": str(ex)[:160]}
                if len(bon) > 1:
                    ordre = list(bon)
                    random.shuffle(ordre)
                    lettres = dict(zip("ABCDEFG", ordre))
                    try:
                        obj = o["_obj"]
                        sch = obj({"notes": {"type": "array", "items": obj({"lettre": {"type": "string", "enum": list(lettres)}, "note": {"type": "integer"}, "faux": {"type": "boolean"},
                                                                          "compris": {"type": "boolean"}, "pourquoi": {"type": "string"}})}})
                        dit = "\n\n".join(f"Réponse {z} :\n" + json.dumps(bon[k], ensure_ascii=False) for z, k in lettres.items())
                        r, usd = self.appeler(c.opts, c.dep, auj, "essai", JUGE[0], JUGE[1], CONSIGNE_JUGE,
                                              [{"type": "text", "text": "Consigne et données des assistants :\n" + consigne}] + blocs + [{"type": "text", "text": "À noter :\n\n" + dit}], sch, 12000, jetons_en_plus=jetons)
                        x["eur"] += usd
                        for y in r.get("notes") or []:
                            if y.get("lettre") in lettres:
                                x["r"][lettres[y["lettre"]]].update(n=y["note"], faux=y["faux"], ok=y["compris"], p=str(y["pourquoi"])[:120])
                    except Exception as ex:
                        x["juge"] = str(ex)[:160]
                total += x["eur"]
                self.res.append(x)
                self.publier("en cours")
        finally:
            self.actif = False
            self.publier("fini")
