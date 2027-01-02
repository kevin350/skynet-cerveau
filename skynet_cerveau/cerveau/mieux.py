"""0.40.0 — mieux lire la maison, et mieux répondre.

Règle des réponses (choix de Kevin, 25/12/2026) : d'abord la réponse à SA question, puis deux ou trois infos utiles, une par ligne
(38 caractères environ). En tout 3 à 4 lignes dans la plupart des cas. Rien d'utile à ajouter : on s'arrête.

Une période que le sujet ne sait pas lire n'est jamais ignorée : elle va aux compteurs de la maison (gardés sans limite), ou la
réponse dit qu'on ne l'a pas. Aucun nom, aucune entité ici : tout vient de la table privée (script de Home Assistant).
"""

import datetime as dt
import json
import re

import majs
import savoir
from savoir import JOURS, LONG, MOIS, duree, liste, maj, nb, pl, plat

J = dt.timedelta(days=1)


# ---------------------------------------------------------------- la dictée, et les autres façons de dire
def dictee(t):
    """La ponctuation dictée en toutes lettres : « … , point d'interrogation » → « … ? »."""
    t = re.sub(r"[\s,]*\bpoint d['’ ]?interrogation\b[\s.?!]*", " ? ", str(t or ""), flags=re.I)
    t = re.sub(r"[\s,]*\b(?:point d['’ ]?exclamation|(?:retour )?à la ligne)\b[\s.!]*", ". ", t, flags=re.I)
    t = re.sub(r"(?<!\ble)(?<!\bun)(?<!\bau)(?<!\bce)(?<!\bde)[\s,]+(?:point|virgule)\s*[.?!]*$", "", t, flags=re.I)
    return re.sub(r"\s+", " ", t).strip()


AUTREMENT = [(re.compile(a, re.I), b) for a, b in (
    # questions
    (r"^(?:du coup |alors |et )?(?:il (?:nous |me )?(?:manque|faut)|il (?:nous |me )?faut (?:r)?acheter|(?:on|je) dois? (?:r)?acheter|on a besoin de) quoi(?: (?:comme courses|aux courses|pour les courses))?\s*[?.]*$", "il y a quoi dans la liste de courses"),
    (r"\best rest[eé]e?r? allum[eé]e?r?\b", "est restée allumée"),
    (r"^(?:et )?(?:du coup )?(.*)\bil faisait combien\b", r"\1il a fait combien"),
    (r"^combien de batterie (?:il )?(?:me |lui )?reste[- ]?(?:t[- ]il )?(?:[àa]|dans|sur) (?:la |ma )?(voiture|bmw)\b", r"la batterie de la \1"),
    (r"^(?:quels?|quelles?|c'est quoi|donne[- ]moi|montre[- ]moi) (?:sont )?(?:mes|les) rappels(?: (?:du jour|d'aujourd'hui))?\s*\??$", "ouvre mes rappels"),
    (r"^(?:c'est |on sort |on met )?(?:quel jour|quand)(?: est-ce)?(?: qu')?(?: ?on)? (?:sort|met|descend) (?:la |les )?poubelles?\s*\??$", "c'est quand la prochaine poubelle"),
    (r"^c'est quelle poubelle(?: cette semaine| demain)?\s*\??$", "c'est quand la prochaine poubelle"),
    (r"^l'anniversaire de ([\wà-ÿ-]+)(?: c'est)?(?: quand)?\s*\??$", r"c'est quand l'anniversaire de \1"),
    (r"^c'est quand le prochain rendez[- ]vous\s*\??$", "c'est quoi le prochain rappel"),
    (r"^(.*\bco[uû]te\b.*) par mois\s*\??$", r"\1 le mois dernier"),
    # ordres
    (r"\bà sa base\b", "à la base"),
    (r"^remets? les volets en (?:mode )?auto(?:matique)?\b", "remets les volets automatiques"),
    (r"^mets? les cam[ée]ras en silence(?: pendant)? (1 h(?:eure)?|une heure|12 h(?:eures)?|douze heures)\b", r"coupe les alertes des caméras pendant \1"),
    (r"^stop (?:la )?musique$", "coupe la musique"),
    (r"^(?:lance|d[ée]marre) le m1$", "aspire le garage"),
    (r"^(?:baisse|un peu moins fort) un peu$|^un peu moins fort$", "moins fort"),
    (r"^monte un peu$|^un peu plus fort$", "plus fort"),
    (r"^(?:mets?|lance)(?: moi)? (\d+|une|deux|trois|cinq|dix|quinze|vingt) ?(min(?:ute)?s?) pour (.+)$", r"mets un minuteur de \1 \2 pour \3"),
    (r"^ra?joute (\d+|une|deux|trois|cinq|dix) ?(min(?:ute)?s?)$", r"ajoute \1 \2 au minuteur"),
    (r"^(?:passe |mets |fais )?un (?:petit )?coup de serpill?i[èe]re (.+)$", r"lave \1"),
    (r"^(?:passe |fais )?un (?:petit )?coup d['e ]+aspi(?:rateur)? (.+)$", r"aspire \1"),
    (r"^mets? (19|21|22)(?: degr[ée]s| °)? (?:au salon|dans le salon|en bas|à la maison|dans la maison)$", r"mets le chauffage à \1"),
    (r"^allume le chauffage$", "mets le chauffage à 21"),
    (r"^(?:mets?|allume|lance) la clim$", "mets la clim à 25"),
    (r"^(?:[ée]teins?|coupe) la t[ée]l[ée] et la musique$", "éteins la télé et coupe la musique"),
    (r"^(?:[ée]teins?|coupe) la musique et la t[ée]l[ée]$", "coupe la musique et éteins la télé"),
    (r"^(ouvre|ferme)( .+?) et (ouvre|ferme) ceux (de l'[ée]tage|du bas|du haut|d'en bas|d'en haut)$", r"\1\2 et \3 les volets \4"),
    (r"^(?:laisse|garde) le sapin(?: allum[ée])? toute la nuit$", "laisse le sapin allumé cette nuit"),
    (r"^(?:renvoie|remets) (?:le |les )?robots? (.*?)à la base$", r"renvoie le robot \1à la base"),
)]


def autrement(t):
    """La même demande, dite comme la maison la connaît. La phrase d'origine reste affichée."""
    net = re.sub(r"\s+", " ", str(t or "").replace("’", "'")).strip()
    fin = re.sub(r"[\s.!]+$", "", net)
    for r, b in AUTREMENT:
        y = r.sub(b, fin)
        if y != fin:
            return y
    return net


DEBUT = re.compile(r"^(?:(?:dis|dis moi|dites|tu sais|tu peux me dire|tu peux regarder|est ce qu(?:e|il|elle)?|ok|et|bon|alors|eh|hey|skynet|au fait|du coup|stp|s il te plait|j aimerais savoir|je voudrais savoir|regarde|verifie|si) )+")
FIN = re.compile(r"(?: (?:stp|s il te plait|svp|merci|en ce moment|maintenant|la|a la maison|chez nous|chez moi|dans la maison|deja|encore|s?i? possible|actuellement))+$")


def nu(t):
    t = plat(dictee(t))
    a = DEBUT.sub("", t)
    return FIN.sub("", a) or a


# ce que la maison n'a pas : le dire tout de suite, sans payer Claude pour l'apprendre
ABSENTS = [(re.compile(r), n, i) for r, n, i in (
    (r"\b(?:portes?|porte fenetre)\b(?!.*\b(?:voiture|bmw|robot)\b)(?!.*\bcamera)", "les portes", ["Je vois les volets et la voiture"]),
    (r"\bportail\b", "le portail", []),
    (r"\bfenetres?\b(?!.*\b(?:voiture|bmw)\b)", "les fenêtres", ["Je vois seulement les volets"]),
    (r"\b(?:frigo|frigidaire|refrigerateur|congelateur|congelo)\b", "le frigo et le congélateur", []),
    (r"\b(?:adoucisseur|sel de l adoucisseur)\b", "l'adoucisseur", []),
    (r"\b(?:courrier|boite aux lettres)\b(?!.*\bcolis\b)", "le courrier", ["Je vois les colis et les passages"]),
    (r"\bbatterie\b.*\bipad\b|\bipad\b.*\b(?:batterie|charge)\b", "la batterie de l'iPad", []),
    (r"\b(?:vitesse|debit)\b.*\b(?:internet|wifi|connexion)\b", "la vitesse d'internet", ["Je sais dire s'il est coupé"]),
    (r"\bprogrammes? (?:de la |a la )?tele\b", "le programme de la télé", []))]
QUESTION = re.compile(r"\b(?:est|sont|etait|a|ont|marche|va|fonctionne|combien|batterie|vitesse|quand|quel(?:le)?s?|reste|bien|arrive|ferme(?:e|s|es)?|ouvert(?:e|s|es)?|encore)\b")

# ce qu'il ne fera pas, avec ce qu'il peut faire à la place
REFUS = [(re.compile(r), e, i) for r, e, i in (
    (r"^(?:eteins?|coupe|redemarre|relance|reboote) (?:internet|la box|le wifi|le reseau|la deco)$", "Je ne touche pas à internet", ["Sans lui, je ne réponds plus", "Je te dis s'il est coupé"]),
    (r"^(?:redemarre|relance|reboote|arrete|eteins?) (?:home assistant|le serveur|le pi|la maison|le raspberry)$", "Je ne redémarre pas la maison", ["Ça se fait dans Home Assistant", "Paramètres, puis Redémarrer"]),
    (r"^(?:desarme|coupe|eteins?|desactive|arrete) (?:l alarme|la surveillance|les cameras|les detecteurs?.*)$", "Je ne coupe pas la surveillance", ["Je peux mettre les alertes en silence", "« Silence des caméras 1 heure »"]),
    (r"^(?:declenche|allume|lance|active) (?:la |les )?(?:sirene|alarme)s?$", "Je ne déclenche pas la sirène", []),
    (r"^(?:verrouille|deverrouille|ferme|ouvre|prechauffe|klaxonne|chauffe) (?:la |ma )?(?:voiture|bmw)$", "Je ne commande pas la voiture", ["Je lis la batterie et les portes", "Je commande seulement la recharge"]),
    (r"^(?:eteins?|allume|arrete|lance|demarre|prechauffe|coupe) (?:le )?four(?: a \d+)?$", "Je ne commande pas le four", ["Je le lis : allumé, réglage, fin"]),
    (r"^(?:mets?|lance|demarre|arrete|allume|eteins?|coupe) (?:la |le |une )?(?:machine(?: a laver)?|lave linge|lessive|lave vaisselle|seche linge)(?: en route)?$", "Je ne commande pas la machine", ["Je peux te prévenir quand elle finit"]),
    (r"^(?:allume|eteins?|coupe) (?:la |le )?(?:multiprise|prise)(?: \d+| du .*| de la .*)?$", "Je ne commande pas cette prise", ["Je commande la télé et le sapin"]),
    (r"^(?:allume|eteins?|coupe) (?:la |les |toutes les )?(?:lumieres?|lampes?)(?: (?:du salon|de la cuisine|de l entree|de la chambre|du bureau|en haut|en bas))?$", "Aucune lampe n'est reliée à la maison", ["Je peux allumer dehors, ou le sapin"]),
    (r"^(?:ouvre|ferme) (?:la porte.*|le portail|le garage)$", "Je ne commande ni portes ni portail", ["Je commande les volets"]),
    (r"^(?:envoie|ecris|dis|previens) (?:un (?:message|sms|texto) (?:a|pour) )(?:ma femme|quelqu un|(?!moi\b)[a-z]{3,12}).*$", "Je n'envoie pas de message", ["Je peux l'annoncer sur les enceintes"]),
    (r"^(?:fais|lance) une sauvegarde$", "Je ne lance pas de sauvegarde", ["Une se fait seule chaque nuit"]),
    (r"^(?:mets?|lance|ouvre|allume) (?:netflix|youtube|disney\w*|prime(?: video)?|molotov)(?: sur la tele)?$", "Je ne lance pas les applis de la télé", ["Je l'allume, je l'éteins, je règle le son"]),
)]


class Mieux(savoir.Savoir):
    """Les réponses en 3 à 4 lignes. Un sujet sans « m_… » ici garde sa réponse d'avant."""

    # périodes que les anciennes réponses savent vraiment lire ; le reste passe par les compteurs, ou est dit
    PASSE = {"hier", "avanthier", "semaine", "mois", "annee", "nuit", "matin", "semder", "moisder", "anneeder"}
    LIT = {
        "tele": {"hier", "avanthier", "semaine", "mois", "annee", "nuit", "matin", "soir", "semder", "moisder", "j", "mm", "d"},
        "sapin": {"hier", "avanthier", "semaine", "mois", "nuit", "matin", "soir", "semder", "moisder", "j", "mm", "d"},
        "chauffage": {"hier", "avanthier", "semaine", "mois", "nuit", "matin", "soir", "semder", "moisder", "j", "mm", "d"},
        "four": {"hier", "avanthier", "semaine", "mois", "nuit", "matin", "soir", "semder", "moisder", "j", "mm", "d"},
        "voiture": {"hier", "avanthier", "semaine", "mois", "nuit", "matin", "soir", "semder", "moisder", "j", "mm", "d"},
        "robots": {"hier", "avanthier", "semaine", "mois", "annee", "nuit", "matin", "soir", "j", "d"},
        "temperature": {"hier", "avanthier", "nuit", "matin", "semaine", "j"},
        "electricite": {"hier", "avanthier", "semaine", "mois", "annee", "d", "j", "nuit", "matin", "soir", "semder", "moisder", "anneeder", "mm"},
        "linge": {"hier", "avanthier", "semaine", "matin", "nuit", "j"}, "musique": {"hier", "avanthier", "semaine", "matin", "nuit", "soir", "j"},
        "presence": {"hier", "avanthier", "nuit", "matin", "soir", "j"}, "passages": {"hier", "avanthier", "matin", "soir", "nuit", "j"},
        "meteo": {"demain", "apresdemain", "weekend", "semaine", "nuit", "matin", "soir", "j"}, "edf": {"demain"}, "journee": set(), "anniversaires": {"mois", "semaine"},
        "internet": {"nuit", "hier", "matin"}, "volets": {"hier", "avanthier", "matin", "soir", "nuit", "j"}, "vacances": {"demain", "semaine", "mois"}, "drive": {"demain", "semaine", "weekend", "j"},
        "colis": {"demain", "semaine", "weekend", "j", "soir"}, "reveil": {"demain", "matin", "semaine", "weekend", "j"}, "minuteur": set(), "soleil": {"demain", "matin", "soir"}}
    NOM = {"humidite": "l'humidité", "chauffe_eau": "le chauffe-eau", "volets": "les volets", "voiture": "la voiture", "robots": "les robots", "four": "le four", "linge": "le lave-linge", "musique": "la musique", "tele": "la télé",
           "sapin": "le sapin", "chauffage": "le chauffage", "temperature": "les températures", "presence": "les présences", "piles": "les piles", "imprimante": "l'imprimante", "internet": "internet", "systeme": "le système",
           "lave_vaisselle": "le lave-vaisselle", "plaques": "les plaques", "seche_serviettes": "le sèche-serviettes", "passages": "les passages", "cameras": "les caméras", "journee": "la journée", "colis": "les colis"}

    def sait_lire(self, s, m):
        if m in ("", "auj") or s not in self.LIT:
            return s not in self.LIT and m in ("", "auj") or m in ("", "auj")
        g = "j" if re.fullmatch(r"j\d", m) else "mm" if m.startswith("mm") else "d" if LONG.fullmatch(m) else m
        return g in self.LIT[s]

    # -- les compteurs que la maison garde sans limite (statistiques)
    def releve(self, eid, deb, fin, types=("change",), pas=None):
        """[(début, ligne)] d'un compteur, heure par heure jusqu'à 10 jours, jour par jour au-delà."""
        rond = lambda d: d.hour == d.minute == 0
        pas = pas or ("day" if (fin - deb).days > 10 and rond(deb) else "hour")
        cle = (eid, deb.isoformat(), fin.isoformat(), tuple(types), pas)
        if cle not in self._vu:
            r = self.ha.lire("recorder", "get_statistics", {"statistic_ids": [eid], "start_time": deb.isoformat(), "end_time": fin.isoformat(), "period": pas, "types": list(types)}) or {}
            L = [(self.q(x.get("start")), x) for x in (r.get("statistics") or {}).get(eid) or []]
            self._vu[cle] = [(a, x) for a, x in L if a and deb <= a < fin]
        return self._vu[cle]

    def compteur(self, cle, m="", f=None):
        """Un compteur de la table sur une période → {"v", "dit", "deb", "court"} ; None si la maison ne l'a pas."""
        c = (self.t.get("compteurs") or {}).get(cle)
        f = f or (self.fenetre(m or "auj") if c else None)
        if not f:
            return None
        ids = c["id"] if isinstance(c["id"], list) else [c["id"]]
        L = sorted((a, x["change"]) for i in ids for a, x in self.releve(i, f[0], f[1]) if x.get("change") is not None)
        if not L:
            return None
        court = (L[0][0] - f[0]).days >= 1
        return {"v": sum(max(v, 0) for _, v in L) * (c.get("k") or 1), "dit": f[2], "deb": L[0][0], "court": court, "jours": max(1, round((min(f[1], self.n) - L[0][0]).total_seconds() / 86400)), "L": L, "c": c}

    @staticmethod
    def compte_depuis(d):
        return f"Compté depuis le {'1er' if d.day == 1 else d.day} {MOIS[d.month - 1]}"

    def prix_moyen(self, f):
        """Le prix moyen du kWh sur la période (mémoire des jours), sinon celui du moment."""
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        L = [v for j, v in d.items() if f[0].date().isoformat() <= j <= f[1].date().isoformat() and v.get("kwh") and v.get("eur")]
        return sum(v["eur"] for v in L) / sum(v["kwh"] for v in L) if L else self.f("prix")

    def comparer(self, v, ref, seuil=0.2):
        """« Un tiers de moins que d'habitude », ou « Comme d'habitude » ; seulement si la référence existe."""
        if not ref:
            return ""
        e = v / ref - 1
        if abs(e) < seuil:
            return "Comme d'habitude"
        k = abs(e)
        dit = ("Deux fois plus" if 0.85 <= e <= 1.2 else "Beaucoup plus" if e > 1.2 else "La moitié de plus" if e >= 0.42 else "Un tiers de plus" if e >= 0.29 else "Un quart de plus") if e > 0 else \
              ("Presque rien, bien moins" if k > 0.85 else "Trois fois moins" if k >= 0.62 else "Moitié moins" if k >= 0.42 else "Un tiers de moins" if k >= 0.29 else "Un quart de moins")
        return f"{dit} que d'habitude ({nb(ref, 0 if ref >= 10 else 1)} kWh)"

    def habitude(self, h=None):
        """La médiane des 7 derniers jours à la même heure, en kWh."""
        j0 = self.n.replace(hour=0, minute=0, second=0, microsecond=0)
        S = {}
        for a, x in self.releve(self.id("kwh_jour"), j0 - 7 * J, j0, pas="hour"):
            if (h is None or a.hour < h) and x.get("change") is not None:
                S[a.date()] = S.get(a.date(), 0) + max(0, x["change"])
        L = sorted(S.values())
        return L[len(L) // 2] if len(L) >= 4 else None

    # ---------------------------------------------------------------- la réponse entière
    def repondre(self, q):
        if "capacites" in q["sujets"] or len(q["sujets"]) > 1:
            return self.en_lignes(super().repondre(q))
        s, m = q["sujets"][0], q["moment"]
        x = None
        if "conso" in q["marques"] or s in ("lave_vaisselle", "plaques", "seche_serviettes") and (m not in ("", "auj") or re.search(r"\bcout\w*|\beuros?\b|\bprix\b", q["texte"])) or s == "voiture" and re.search(r"\b(?:cout|coute|prix|paye|euros?|recharges)\b", q["texte"]) and m or \
                s == "chauffage" and re.search(r"\b(?:cout\w*|euros?|paye|prix)\b", q["texte"]) or s in ("chauffe_eau", "imprimante") and m not in ("", "auj") or s == "chauffe_eau" and re.search(r"\bcout\w*|\beuros?\b", q["texte"]):
            x = self.conso_de(s, q)
        if not x and getattr(self, "m_" + s, None):
            x = getattr(self, "m_" + s)(q)
        if not x and m not in ("", "auj") and not self.sait_lire(s, m):
            x = self.pas_cette_periode(s, q)
        if not x:
            r = self.en_lignes(super().repondre(q))
            if r is None and m not in ("", "auj", "demain", "apresdemain", "weekend", "soir"):
                x = self.pas_cette_periode(s, q)
            else:
                return r
        rep = self.trois(x, q)
        if x.get("choix"):
            rep["maison"] = {"genre": "preciser", "vu": True, "choix": [{"nom": c, "phrase": c} for c in x["choix"]]}
        return rep

    def trois(self, x, q):
        """Trois infos au plus sous la réponse : 3 à 4 lignes en tout."""
        return self.forme(dict(x, infos=[i for i in x.get("infos") or [] if i][:3]), q)

    @staticmethod
    def en_lignes(rep):
        """Une réponse d'avant : « a. b » devient deux lignes."""
        if rep and rep.get("sous") and "\n" not in rep["sous"]:
            L = [y.strip().rstrip(".") for y in re.split(r"(?<=[a-zà-ÿ0-9°%)])\.\s+(?=[A-ZÀ-Ý0-9])", rep["sous"]) if y.strip()]
            if len(L) > 1:
                rep["sous"] = "\n".join(L[:3])
        return rep

    def pas_cette_periode(self, s, q):
        """La règle : une période qu'on ne sait pas lire n'est jamais ignorée en silence."""
        f = self.calendrier(q["moment"]) or self.fenetre(q["moment"])
        dit = f[2] if f else {"demain": "demain", "apresdemain": "après-demain", "weekend": "ce week-end", "soir": "ce soir", "matin": "ce matin"}.get(q["moment"], "ce moment-là")
        a = getattr(self, "r_" + s, None)
        x = a(dict(q, moment="", moments=[], marques=set())) if a else None
        c = self.conso_de(s, q) if s in (self.t.get("compteurs") or {}) else None
        if c and not c["ess"].startswith("Rien"):  # pas la durée, mais ce que l'appareil a consommé
            return {"ess": f"Je n'ai pas la durée {dit}" if dit.startswith(("en ", "sur ", "cette", "ce ")) else f"Je n'ai pas la durée pour {dit}", "infos": [c["ess"]] + [i for i in c["infos"] if i][:1]}
        return {"ess": f"Je n'ai pas {self.NOM.get(s, 'ça')} pour {dit}".replace(" pour en ", " en ").replace(" pour sur ", " sur "), "infos": ["En ce moment : " + x["ess"][:1].lower() + x["ess"][1:]] if x and x.get("ess") else [], "l": (x or {}).get("l", "")}

    def conso_de(self, s, q):
        """« combien a consommé / coûté … » : le compteur de l'appareil, sur la période dite."""
        t, C = q["texte"], self.t.get("compteurs") or {}
        euros = bool(re.search(r"\b(?:cout\w*|euros?|paye|prix)\b", t))
        if s == "voiture" and re.search(r"\b(?:recharges|charges)\b", t) and "combien" in q["marques"] and not euros:
            x = self.compteur("recharges", q["moment"])
            k = self.compteur("voiture", q["moment"])
            return {"ess": f"{pl(round(x['v']), 'recharge')} {x['dit']}", "infos": [f"{nb(k['v'], 0)} kWh en tout" if k else "", "Chaque reprise après une pause compte", self.compte_depuis(x["deb"]) if x["court"] else ""]} if x else None
        if s == "imprimante":
            x = self.compteur("pages", q["moment"])
            return {"ess": f"{pl(round(x['v']), 'page')} {x['dit']}", "infos": [self.compte_depuis(x["deb"]) if x["court"] else ""]} if x else None
        c = C.get(s)
        x = self.compteur(s, q["moment"]) if c else None
        if not x:
            return None
        nom, k, f = c["nom"], x["v"], self.fenetre(q["moment"] or "auj")
        e = None
        if c.get("eur"):
            y = self.compteur(c["eur"], q["moment"])
            e = y["v"] if y else None
        elif euros or k >= 1:
            p = self.prix_moyen(f)
            e = k * p if p else None
        if s == "chauffe_eau" and "conso" not in q["marques"] and not euros:
            return {"ess": f"Oui, {nb(k)} kWh {x['dit']}" if k >= 0.05 else f"Non, pas {x['dit']}", "infos": ["C'est une estimation"]}
        if "moyenne" in q["marques"] and x["jours"] >= 1:
            y = x if x["jours"] > 2 else self.compteur(s, "mois")
            z = (self.compteur(c["eur"], "mois" if y is not x else q["moment"]) if c.get("eur") else None) if y else None
            if y:
                p = self.prix_moyen(self.fenetre("mois"))
                pj, ej = y["v"] / y["jours"], (z["v"] / z["jours"] if z else y["v"] / y["jours"] * p if p else None)
                return {"ess": (f"Environ {nb(ej, 2)} € par jour" if euros and ej is not None else f"{nb(pj)} kWh par jour"), "infos": [f"{nb(pj)} kWh par jour" if euros else f"Environ {nb(ej, 2)} € par jour" if ej is not None else "", maj(y["dit"]), "C'est une estimation" if c.get("est") else ""]}
        kw = f"{nb(k, 0 if k >= 100 else 1 if k >= 1 else 2)} kWh"
        eu = f"{nb(e, 0 if e >= 20 else 2)} €" if e is not None else ""
        ess = (f"{eu if c.get('eur') else 'Environ ' + eu} pour {nom} {x['dit']}" if euros and eu else f"{kw} pour {nom} {x['dit']}") if k >= 0.005 else f"Rien pour {nom} {x['dit']}"
        inf = []
        if k >= 0.005:
            inf.append(kw if euros and eu else ("" if not eu else eu if c.get("eur") else "Environ " + eu))
        if q["moment"] in ("", "auj"):
            y = self.compteur(s, "hier")
            z = self.compteur(s, "mois")
            inf += [f"{nb(y['v'], 1)} kWh hier" if y and y["v"] >= 0.05 else "", f"{nb(z['v'], 0)} kWh ce mois-ci" if z and z["v"] >= 1 else ""]
        elif x["jours"] > 2 and k >= 1:
            inf.append(f"{nb(k / x['jours'])} kWh par jour en moyenne")
        if x["court"]:
            inf.append(self.compte_depuis(x["deb"]))
        if c.get("est"):
            inf.append("C'est une estimation")
        return {"ess": ess, "infos": inf[:4]}

    # ---------------------------------------------------------------- sujet par sujet
    def m_electricite(self, q):
        t, m = q["texte"], q["moment"]
        w, k = self.f("watts"), self.f("kwh_jour")
        G = self._gros()
        court = lambda n: re.sub(r"^(?:l'|le |la |les )", lambda z: z[0], n)
        ici = f"{nb(w / 1000)} kW en ce moment" if w is not None else ""
        gros = f"surtout {court(G[0][1])}" if G else ""
        la = re.search(r"\b(?:la|maintenant|en ce moment|actuel\w*|puissance|watts?|kilowatts?|tire)\b", t) and not re.search(r"\bkwh\b|\bjournee\b", t)
        prix = re.search(r"\bfacture\b|\bnote\b|\bcout\w*\b|\beuros?\b|\bpay\w*\b", t)
        if la and m in ("", "auj") and not prix and not re.search(r"\b(?:de|la) (?:journee|nuit)\b", t) and re.search(r"\bla$|\bmaintenant\b|en ce moment|actuel|puissance|watt|\btire", t):
            hc = self.s("periode")
            return {"ess": ici or "Le compteur ne répond pas", "infos": [maj(gros + (f" ({nb(G[0][0] / 1000)} kW)" if G else "")), f"{nb(k)} kWh depuis minuit" if k is not None else "", "Heures creuses" if hc == "hc" else "Heures pleines" if hc else ""]}
        if prix and m in ("", "auj", "mois"):
            f, z = self.f("facture"), self.f("facture_fin")
            if f is None:
                return None
            return {"ess": f"{nb(f, 0)} € ce mois-ci à ce jour", "infos": [f"Environ {nb(z, 0)} € à la fin du mois" if z else "", "Abonnement compris"] + self._kwh_mois()}
        if m in ("", "auj") and len(q["moments"]) < 2 and k is not None and not q["marques"] & {"moyenne"}:
            h = self.habitude(self.n.hour)
            hier = self.conso("hier")
            return {"ess": f"{nb(k)} kWh depuis minuit", "infos": [self.comparer(k, h) if self.n.hour >= 6 else "", ici + (", " + gros if gros and ici else ""), f"{nb(hier[1])} kWh hier sur la journée" if hier else ""]}
        if m in ("nuit", "matin", "soir") and len(q["moments"]) < 2:
            f = self.fenetre(m)
            if not f:
                return None
            v = sum(max(0, x["change"]) for a, x in self.releve(self.id("kwh_jour"), f[0].replace(minute=0), f[1], pas="hour") if x.get("change") is not None)
            K = []
            for i in range(1, 8):
                L = [max(0, x["change"]) for a, x in self.releve(self.id("kwh_jour"), f[0] - i * J, f[1] - i * J, pas="hour") if x.get("change") is not None]
                if L:
                    K.append(sum(L))
            K.sort()
            return {"ess": f"{nb(v)} kWh {f[2]}", "infos": [f"De {f[0]:%H:%M} à {f[1]:%H:%M}", self.comparer(v, K[len(K) // 2] if len(K) >= 4 else None), f"{nb(k)} kWh depuis minuit" if k is not None and m != "nuit" else ""]}
        if m in ("hier", "avanthier") or re.fullmatch(r"j\d", m):
            f = self.fenetre(m)
            g = ((self._lire_json("jours.json", {}) if self._lire_json else {}) or {}).get(f[0].date().isoformat()) or {}
            if len(q["moments"]) > 1 or not g.get("kwh"):
                return None
            h = self.habitude()
            return {"ess": f"{nb(g['kwh'])} kWh {f[2]}" + (f", {nb(g['eur'], 2)} €" if g.get("eur") else ""),
                    "infos": [self.comparer(g["kwh"], h), f"{nb(g.get('hp', 0) / g['kwh'] * 100, 0)} % en heures pleines" if g.get("hp") else "", "Jour Sobriété" if g.get("edf") == "sobriete" else "", "Hors abonnement" if g.get("eur") else ""]}
        if m in ("semder", "moisder", "anneeder") or m.startswith("mm"):
            return self._periode_kwh(m, bool(prix))
        if m and len(q["moments"]) < 2:
            x = self.conso(m)
            if not x or not x[3]:
                return None
            nom, kw, e, n, prem = x
            avant = ""
            if m == "semaine" or LONG.fullmatch(m) and int(m[1:]) <= 60:
                j = 7 if m == "semaine" else int(m[1:])
                d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
                V = [d[i]["kwh"] for z in range(j + 1, 2 * j + 1) for i in [(self.n.date() - dt.timedelta(days=z)).isoformat()] if (d.get(i) or {}).get("kwh")]
                if len(V) == j:
                    v = (kw / sum(V) - 1) * 100
                    avant = f"{nb(abs(v), 0)} % de {'plus' if v > 0 else 'moins'} que les {j} jours d'avant" if abs(v) >= 3 else f"Pareil que les {j} jours d'avant"
            return {"ess": f"{nb(kw, 0)} kWh {nom}" + (f", {nb(e, 0)} €" if e else ""), "infos": [f"{nb(kw / n)} kWh par jour en moyenne", avant, ("Hors abonnement" if e else ""), f"Compté depuis le {prem}" if prem else ""]}
        return None

    def _kwh_mois(self):
        x = self.conso("mois")
        return [f"{nb(x[1], 0)} kWh jusqu'à hier"] if x and x[3] else []

    def _periode_kwh(self, m, prix=False):
        """Un mois ou une semaine finis : le compteur Linky (depuis plus d'un an), sinon la mémoire des jours."""
        f = self.calendrier(m)
        if not f:
            return None
        g = self.jours_gardes("kwh", m)
        jours = (f[1] - f[0]).days
        x = self.compteur("linky", f=f)
        if x and (x["court"] or len(x["L"]) < jours - 1) and len(g) >= jours - 1:
            x = None
        k = x["v"] if x else sum(v for _, v in g) if g else None
        if k is None:
            return None
        n = len(x["L"]) if x else len(g)
        deb = x["deb"].date() if x else dt.date.fromisoformat(g[0][0])
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        E = [d[j]["eur"] for j, _ in g if (d.get(j) or {}).get("eur")]
        eur = sum(E) if len(E) >= jours - 1 and E else None
        inf = [f"{nb(k / n)} kWh par jour en moyenne"]
        an = self.compteur("linky", f=(f[0].replace(year=f[0].year - 1), f[1].replace(year=f[1].year - 1), "")) if m != "semder" and not (f[1].month == 2 and f[1].day == 29) else None
        if an and not an["court"] and x and not x["court"]:
            e = (k / an["v"] - 1) * 100
            inf.append(f"{nb(abs(e), 0)} % de {'plus' if e > 0 else 'moins'} qu'il y a un an" if abs(e) >= 2 else "Pareil qu'il y a un an")
        if eur:
            inf.append(f"{nb(eur, 0)} €, hors abonnement")
        elif prix:
            p = self.prix_moyen(f)
            inf.append(f"Environ {nb(k * p, 0)} €, hors abonnement" if p else "")
        if (deb - f[0].date()).days >= 1:
            inf.append(self.compte_depuis(dt.datetime.combine(deb, dt.time())))
        return {"ess": f"{nb(k, 0)} kWh {f[2]}", "infos": inf}

    def _duree_jour(self, eid, etats, m):
        f = self.fenetre(m)
        s = self.segs(eid, etats, f[0], f[1]) if f else []
        return self.somme(s), s

    def m_tele(self, q):
        if self.s("tele") is None or "conso" in q["marques"]:
            return None
        on, d, m, t = self.s("tele") == "on", self.dep("tele"), q["moment"], q["texte"]
        l = "tele::on" if on else ""
        if re.search(r"\bqui (?:a|est ce qui a)\b", t):
            return self.cause("tele", "la télé", "La télé est " + ("allumée" if on else "éteinte") + " " + self.depuis(d), "Télécommande, voix ou bouton", l)
        if re.search(r"\b(?:appli\w*|chaine)\b", t):
            return None
        if self.duree_voulue(q) or m == "auj" or "combien" in q["marques"]:
            r = self.temps("tele", ("on",), m, "tele", "télé")
            if r is None:
                return None
            s, P, dit = r
            inf = []
            if m in ("", "auj"):
                h, H = self._duree_jour("tele", ("on",), "hier")
                en = f"en {'une' if len(P) == 1 else 'deux' if len(P) == 2 else 'trois' if len(P) == 3 else len(P)} fois"
                inf = [maj(en) if len(P) > 1 else self.plages(P, on) if P else "", (f"{maj(duree(h))} hier" + (f", en {'deux' if len(H) == 2 else len(H)} fois" if len(H) > 1 else "")) if h else "Pas de télé hier non plus" if not s else "Pas de télé hier", f"Allumée {self.depuis(d)}" if on else f"Éteinte {self.depuis(d)}"]
            elif m == "semaine" and s:
                x = self.semaine(P, "")
                a, _, b = x.partition(", le plus ")
                inf = [a.replace(" en moyenne", ", en moyenne"), "Le plus : " + b.replace(" avec ", ", ") if b else ""]
            elif P:
                inf = [f"De {a:%H:%M} à {b:%H:%M}" for a, b, _ in P[:3]] if len(P) <= 3 else [f"En {len(P)} fois", f"La dernière de {P[-1][0]:%H:%M} à {P[-1][1]:%H:%M}"]
            return {"ess": f"{maj(duree(s))} de télé {dit}" if s else f"Pas de télé {dit}", "infos": inf, "l": l}
        s, P = self._duree_jour("tele", ("on",), "auj")
        h, _ = self._duree_jour("tele", ("on",), "hier")
        dit_oui = not q["marques"] & {"quand", "depuis", "dernier"}
        oui = dit_oui and bool(re.search(r"\b(?:allumee|marche|tourne)\b", t))
        non = dit_oui and bool(re.search(r"\beteinte\b", t))
        ess = ("Oui, " if oui and on or non and not on else "Non, " if oui or non else "La télé est ") + ("allumée " if on else "éteinte ") + self.depuis(d)
        return {"ess": ess, "infos": [f"{maj(duree(s))} aujourd'hui" if s else "Pas allumée aujourd'hui", f"{maj(duree(h))} hier" if h else ""], "l": l}

    def cause(self, role, mots, ess, main, l=""):
        """Ce qui a changé l'état : l'automatisme de la maison qui s'est déclenché au même moment, sinon quelqu'un."""
        d = self.dep(role)
        A = []
        for e, x in self.E.items():
            if e.startswith("automation."):
                a = self.q((x.get("attributes") or {}).get("last_triggered"))
                if d and a and -90 <= (d - a).total_seconds() <= 90 or d and a and 0 <= (d - a).total_seconds() <= 180:
                    n = str((x.get("attributes") or {}).get("friendly_name") or "")
                    if any(w in plat(n) for w in (self.t.get("causes") or {}).get(role) or [plat(mots).split()[-1]]) and not re.search(r"\b(?:journal|indicateur|annonce|alerte|voix)", plat(n)):
                        A.append(n)
        return {"ess": ess, "infos": ["Fait par la maison, automatiquement"] if A else ["Pas par un automatisme", main], "l": l}

    def m_volets(self, q):
        t, m = q["texte"], q["moment"]
        V = self.t.get("volets") or []
        idx = q["volets"] or [i for i, v in enumerate(V) if not q.get("etages") or v[4] in q["etages"]]
        if m in ("hier", "avanthier", "matin", "nuit", "soir") or re.fullmatch(r"j\d", m) or q["marques"] & {"quand"} and re.search(r"\b(?:se sont|ont ete|s est|a ete)\b", t):
            f = self.fenetre(m or "auj")
            if not f:
                return None
            O, F = [], []
            for i in idx:
                h = next(iter(self.ha.historique([V[i][3]], (f[0]).isoformat(), f[1].isoformat()) or []), [])
                P = [(self.q(x.get("last_changed")), x.get("state")) for x in h]
                for (a, u), (b, v) in zip(P, P[1:]):
                    if b and v in ("opening", "open") and u in ("closed", "closing"):
                        O.append((b, i))
                    if b and v in ("closing", "closed") and u in ("open", "opening"):
                        F.append((b, i))
            def dire(L, mot):
                if not L:
                    return ""
                a = min(b for b, _ in L)
                N = {i for _, i in L}
                qui = "" if len(N) == len(idx) or len(idx) == 1 else f" ({pl(len(N), 'volet')})"
                return f"{mot} à {a:%H:%M}{qui}"
            o, c = dire(O, "Ouverts"), dire(F, "Fermés")
            L = [c, o] if re.search(r"\bferm", t) else [o, c]
            L = [x for x in L if x]
            return {"ess": f"{L[0]} {f[2]}" if L else f"Les volets n'ont pas bougé {f[2]}", "infos": L[1:] + self._volets_suite(), "l": "volet:tout:"}
        if len(idx) == 1:
            i = idx[0]
            s, p, d = self.s(V[i][3]), self.a(V[i][3], "current_position"), self.dep(V[i][3])
            if not s:
                return None
            ou = s in ("open", "opening")
            part = f" à {p} %" if s == "open" and p is not None and 0 < p < 100 else ""
            dit = {"closed": "fermé", "opening": "en train de s'ouvrir", "closing": "en train de se fermer", "open": "ouvert" + part}[s] if s in ("closed", "opening", "closing", "open") else s
            x = "Oui, " if re.search(r"\bouvert", t) and ou or re.search(r"\bferme", t) and not ou else "Non, " if re.search(r"\bouvert|\bferme", t) else f"Le volet {self.du(V[i][1])} est "
            if "combien" in q["marques"] and p is not None:
                x, dit = f"Le volet {self.du(V[i][1])} est ", f"à {p} %"
            return {"ess": f"{x}{dit}", "infos": [maj(self.depuis(d))] + self._volets_suite(), "l": f"volet:{V[i][0]}:"}
        S = {i: (self.s(V[i][3]), self.a(V[i][3], "current_position")) for i in idx}
        ou, fe, mu = [i for i in idx if S[i][0] in ("open", "opening")], [i for i in idx if S[i][0] in ("closed", "closing")], [i for i in idx if S[i][0] is None]
        base = "tout" if not q.get("etages") or len(q["etages"]) > 1 else q["etages"][0]
        ens = {"tout": "tous", "rdc": "ceux du bas", "etage": "ceux de l'étage"}[base]
        ens2 = {"tout": "Tous les volets", "rdc": "Les volets du bas", "etage": "Les volets de l'étage"}[base]
        if re.search(r"\bqui (?:a|est ce qui a)\b|\bpourquoi\b", t) and V:
            x = self.cause(V[idx[0]][3], "volets", f"{ens2} sont {'ouverts' if not fe else 'fermés' if not ou else 'à moitié'} {self.depuis(self.dep(V[idx[0]][3]))}", "Bouton, app ou voix", f"volet:{base}:")
            return x
        noms = lambda L: maj(liste([V[i][1] for i in L[:4]]) + (f" et {len(L) - 4} autres" if len(L) > 4 else ""))
        veut_o, veut_f = bool(re.search(r"\bouvert", t)), bool(re.search(r"\bferme", t))
        quels = bool(re.search(r"\b(?:quels?|lesquels|combien)\b", t))
        if mu:
            return None
        if not fe:
            ess = ("Oui, " + ens + " ouverts" if veut_o and not quels else "Non, " + ens + " ouverts" if veut_f and not quels else f"{ens2} sont ouverts")
        elif not ou:
            ess = ("Oui, " + ens + " fermés" if veut_f and not quels else "Non, " + ens + " fermés" if veut_o and not quels else f"{ens2} sont fermés")
        else:
            ess = f"{pl(len(ou), 'volet')} ouvert{'s' if len(ou) > 1 else ''}, {len(fe)} fermé{'s' if len(fe) > 1 else ''}"
        part = [i for i in ou if S[i][1] is not None and 0 < S[i][1] < 95]
        inf = [(("Fermé : " if len(fe) == 1 else "Fermés : ") + noms(fe)[:1].lower() + noms(fe)[1:] if len(fe) <= len(ou) else ("Ouvert : " if len(ou) == 1 else "Ouverts : ") + noms(ou)[:1].lower() + noms(ou)[1:]) if ou and fe else maj(self.depuis(max(self.dep(V[i][3]) for i in idx))),
               "Pas en grand : " + liste([f"{V[i][1]} {S[i][1]} %" for i in part[:2]]) if part and len(part) < len(ou) else f"Entrouverts, à {S[part[0]][1]} %" if part else ""] + self._volets_suite()
        return {"ess": ess, "infos": inf, "l": f"volet:{base}:"}

    def _volets_suite(self):
        """Ce que les volets feront seuls ensuite, ou pourquoi ils ne bougeront pas."""
        import seul
        if self.s("volets_auto") == "off":
            return ["Volets automatiques coupés"]
        p = (self.a("pauses", "paused") or {}).get(((self.t.get("retenir") or {}).get("volets") or ["", [""]])[1][0])
        if p and self.q(p.get("resume_at")):
            return ["Automatiques en pause jusqu'à " + self.moment(self.q(p.get("resume_at")))]
        try:
            L = [x for x in seul.prevus(self, self.n, self.n + dt.timedelta(hours=24), ("volets",)) if not x["non"]]
            return [f"{maj(x['dit'].replace('les volets ', 'ils '))} {self.vers(x['q'])}" for x in L[:1]]
        except Exception:
            return []

    def m_chauffage(self, q):
        t, m = q["texte"], q["moment"]
        o = self.s("chauffage")
        deg, froid = self.ORDRES.get(o), o == "froid25"
        d = self.dep("chauffage")
        L = self.t.get("lieux") or []
        sal = self.f(L[0][2]) if L else None
        ici = f"{nb(sal)}° {L[0][0]}" + (f", {nb(self.f('dehors'))}° dehors" if self.f("dehors") is not None else "") if sal is not None else ""
        chaud = ("chaud19", "chaud21", "chaud22")
        if re.search(r"\bqui (?:a|est ce qui a)\b", t):
            return self.cause("chauffage", "chauffage", (f"À {deg} degrés " if deg else "Coupé ") + self.depuis(d), "Bouton, app ou voix", "chauffage::")
        if q["marques"] & {"quand", "depuis", "dernier"} and re.search(r"\b(?:allume|demarre|lance|mis en route|tourne)\b", t) and not deg:
            f = (self.n - 9 * J, self.n)
            S = self.segs("chauffage", chaud, *f)
            if not S:
                return None
            a, b, e = S[-1]
            return {"ess": f"Allumé {self.le(a)}", "infos": [f"Coupé {self.le(b)}, après {duree((b - a).total_seconds())}", f"Réglé à {self.ORDRES[e]} degrés", maj(ici)], "l": "chauffage::"}
        if self.duree_voulue(q) or "combien" in q["marques"] and re.search(r"\b(?:heures|temps|tourne)\b", t):
            r = self.temps("chauffage", chaud, m, "chauffage", "chauffage")
            h = self.compteur("chauffage_h", m) if m in ("mois", "moisder", "semder", "annee") or m.startswith("mm") or LONG.fullmatch(m) else None
            if h and h["v"] > 0:  # le compteur d'heures va plus loin que la mémoire des jours
                y = self.compteur("chauffage", m)
                return {"ess": f"{nb(h['v'], 0)} h de chauffage {h['dit']}", "infos": [f"{maj(duree(h['v'] / h['jours'] * 3600))} par jour en moyenne", f"Environ {nb(y['v'], 0)} kWh" if y else "", self.compte_depuis(h["deb"]) if h["court"] else ""], "l": "chauffage::"}
            if r is None:
                return None
            s, S, dit = r
            inf = []
            y = self.compteur("chauffage", m)
            if m in ("", "auj"):
                h, _ = self._duree_jour("chauffage", chaud, "hier")
                inf.append(f"{maj(duree(h))} hier" if h else "Pas de chauffage hier" if s else "")
            elif m == "semaine":
                x = self.semaine(S, "").partition(", le plus ")
                inf += [x[0].replace(" en moyenne", ", en moyenne"), "Le plus : " + x[2].replace(" avec ", ", ") if x[2] else ""]
            elif not S and s and m in ("mois", "moisder"):
                n = len(self.jours_gardes("chauffage", m)) or 1
                inf.append(f"{maj(duree(s / n))} par jour en moyenne")
            if s and y and y["v"] >= 0.5:
                inf.append(f"Environ {nb(y['v'], 0 if y['v'] >= 10 else 1)} kWh")
            if not s:
                inf.append(maj(ici))
            return {"ess": f"{maj(duree(s))} de chauffage {dit}" if s else f"Pas de chauffage {dit}", "infos": inf, "l": "chauffage::"}
        etat = f"à {deg} degrés" if deg else "clim en froid à 25" if froid else "coupé"
        if re.search(r"\b(?:regle|consigne|combien|temperature)\b", t) or "combien" in q["marques"]:
            ess = f"Réglé à {deg} degrés" if deg else "Il est coupé, pas de consigne" if not froid else "Clim réglée à 25 degrés"
        elif re.search(r"\b(?:allume|marche|tourne|route|fonctionne)\b", t):
            ess = f"Oui, {etat}" if deg or froid else "Non, il est coupé"
        elif re.search(r"\b(?:eteint|coupe|arrete)\b", t):
            ess = f"Non, il est {etat}" if deg or froid else "Oui, il est coupé"
        else:
            ess = "Chauffage " + etat if not froid else maj(etat)
        main, auto = self.s("chauffage_main") == "on", self.s("chauffage_auto") == "on"
        return {"ess": ess, "infos": [maj(self.depuis(d)), maj(ici), self._reprise() or ("Réglé à la main, jusqu'au prochain horaire" if main else "En automatique" if auto else "L'automatique est coupé")], "l": "chauffage::" + ("25" if froid else "")}

    def _reprise(self):
        """Quand le chauffage automatique repart, dans les mots de la maison (seul.py) ; vide si elle ne sait pas."""
        import seul
        try:
            x = seul.repondre(self, "le chauffage reprend quand") if self.s("chauffage") == "off" else None
            y = (x or {}).get("ess") or ""
            return y if re.search(r"\d", y) and len(y) <= 42 else ""
        except Exception:
            return ""

    def m_temperature(self, q):
        t, m, L = q["texte"], q["moment"], self.t.get("lieux") or []
        val = lambda i: self.f(L[i][2])
        dehors = len(L) - 1
        dans = [i for i in range(len(L)) if i != dehors and "garage" not in L[i][1] and "cave" not in L[i][1] and val(i) is not None]
        if "moyenne" in q["marques"] and not m and dans:
            r = sorted((val(i), i) for i in dans)
            return {"ess": f"{nb(sum(v for v, _ in r) / len(r))}° en moyenne", "infos": [f"Le plus frais : {nb(r[0][0])}° {L[r[0][1]][0]}", f"Le plus chaud : {nb(r[-1][0])}° {L[r[-1][1]][0]}", f"{nb(val(dehors))}° dehors" if val(dehors) is not None else ""]}
        if m in ("hier", "avanthier", "nuit", "matin", "semaine", "soir", "mois", "moisder", "semder") or re.fullmatch(r"j\d", m) or m.startswith("mm") or LONG.fullmatch(m) or q["marques"] & {"max", "min"} and q["lieux"]:
            f = self.fenetre(m or "auj")
            if not f:
                return None
            lieux = q["lieux"] or ([dehors] if m == "nuit" and not re.search(r"\bpiece|maison|dedans", t) else [0, dehors])
            R = []
            for i in lieux[:3]:
                S = [x for _, x in self.releve(L[i][2], f[0].replace(minute=0), f[1], ("min", "max", "mean"))]
                S = [x for x in S if x.get("min") is not None]
                if S:
                    R.append((i, min(x["min"] for x in S), max(x["max"] for x in S), sum(x["mean"] for x in S) / len(S)))
            if not R:
                return self.pas_cette_periode("temperature", q) if q["marques"] & {"max", "min"} else None
            i, a, b, c = R[0]
            if q["marques"] & {"max", "min"} or re.search(r"\bmin(?:i|imum)?\b|\bmax(?:i|imum)?\b", t):
                mx = "max" in q["marques"] or bool(re.search(r"\bmax", t))
                ess, inf = f"{nb(b if mx else a)}° au plus {'chaud' if mx else 'froid'} {L[i][0]}, {f[2]}", [f"{nb(a if mx else b)}° au plus {'froid' if mx else 'chaud'}", f"{nb(c)}° en moyenne"]
            elif len(R) == 1:
                ess, inf = f"{nb(c)}° en moyenne {L[i][0]} {f[2]}", [f"De {nb(a)} à {nb(b)}°"]
            else:
                ess, inf = f"De {nb(a)} à {nb(b)}° {L[i][0]} {f[2]}", [f"De {nb(x)} à {nb(y)}° {L[k][0]}" for k, x, y, _ in R[1:]]
            if val(i) is not None:
                inf.append(f"{nb(val(i))}° en ce moment")
            return {"ess": ess, "infos": inf}
        return None

    def m_humidite(self, q):
        L, t = self.t.get("lieux") or [], q["texte"]
        if q["moment"] not in ("", "auj") or len(q["lieux"]) != 1:
            return None
        i = q["lieux"][0]
        v, g = self.f(L[i][3]), self.f(L[i][2])
        if v is None:
            return None
        juge = "un peu sec" if v < 40 else "normal" if v <= 60 else "un peu humide" if v <= 70 else "trop humide"
        ess = f"{'Oui, ' if v > 60 else 'Non, '}{nb(v, 0)} % {L[i][0]}" if re.search(r"\bhumides?\b", t) else f"{nb(v, 0)} % d'humidité {L[i][0]}"
        A = sorted((self.f(x[3]), k) for k, x in enumerate(L) if k != i and self.f(x[3]) is not None and k != len(L) - 1 and "cave" not in x[1] and "garage" not in x[1])
        return {"ess": ess, "infos": [maj(juge) + (", l'idéal est entre 40 et 60" if v <= 60 and v >= 40 else ", vise 40 à 60"), f"{nb(A[-1][0], 0)} % {L[A[-1][1]][0]}, le plus humide" if A and A[-1][0] > v else f"{nb(g)}° dans la pièce" if g is not None else ""]}

    # -- la météo, heure par heure
    def heures(self, deb, fin):
        return [(d, x) for d, x in ((self.q(x.get("datetime")), x) for x in self._prevision("hourly")) if d and deb <= d < fin]

    def _ciel(self, H):
        """« Brouillard le matin, éclaircies dès 13 h » : ce qui change dans la journée, et quand."""
        fam = lambda c: {"clear-night": "sunny", "windy": "cloudy", "windy-variant": "cloudy", "pouring": "rainy", "lightning-rainy": "lightning"}.get(c, c)
        S = []
        for d, x in H:
            c = fam(x.get("condition"))
            if S and S[-1][0] == c:
                S[-1][2] += 1
            else:
                S.append([c, d, 1])
        S = [s for s in S if s[2] >= 2] or S
        R = []
        for s in S:
            if R and R[-1][0] == s[0]:
                R[-1][2] += s[2]
            else:
                R.append(s)
        nom = lambda c: {"sunny": "soleil", "partlycloudy": "éclaircies"}.get(c, self.TEMPS.get(c, c or ""))
        if not R:
            return ""
        if len(R) == 1:
            return maj(nom(R[0][0])) + " toute la journée"
        b = R[1][1].hour
        return f"{maj(nom(R[0][0]))} {'le matin' if 10 <= b <= 14 else f'jusque vers {b} h'}, {nom(R[1][0])} " + (f"dès {b} h" if b < 15 else f"ensuite")

    def m_meteo(self, q):
        t, m = q["texte"], q["moment"]
        auj = self.n.date()
        k = {"demain": 1, "apresdemain": 2}.get(m)
        if k is None and re.fullmatch(r"j\d", m):
            k = (int(m[1]) - self.n.weekday()) % 7
        D = {d.date(): x for d, x in ((self.q(x.get("datetime")), x) for x in self._prevision("daily")) if d}
        jour = lambda j: dt.datetime.combine(j, dt.time(), self.tz)
        mot = next((n for n, r in (("neige", r"\bneig"), ("gel", r"\bgel|verglas"), ("pluie", r"\bplu|\bpleu|averse|parapluie"), ("orage", r"orage"), ("brouillard", r"brouillard"), ("vent", r"\bvent\b")) if re.search(r, t)), "")
        x = D.get(auj + dt.timedelta(days=k or 0))
        dit = {0: "aujourd'hui", 1: "demain", 2: "après-demain"}.get(k or 0) or JOURS[(auj + dt.timedelta(days=k)).weekday()]
        eau = lambda y: f"{nb(y.get('precipitation') or 0)} mm de pluie" if (y.get("precipitation") or 0) >= 0.3 else "sans pluie"
        if mot == "brouillard" and x is not None:
            a = jour(auj + dt.timedelta(days=k or 0))
            H = self.heures(max(a, self.n - dt.timedelta(hours=1)), a + J)
            F = [d for d, y in H if y.get("condition") == "fog"]
            if not F:
                return {"ess": f"Pas de brouillard prévu {dit}", "infos": [self._ciel(H)]}
            suite = next((d for d, y in H if d > F[0] and y.get("condition") != "fog"), None)
            return {"ess": f"Oui, du brouillard {dit}", "infos": [(f"De {F[0].hour} h à {suite.hour} h" if suite else f"À partir de {F[0].hour} h"), f"De {nb(x.get('templow') or 0, 0)} à {nb(x.get('temperature') or 0, 0)}°, {eau(x)}"]}
        juge_vent = lambda v: "Presque pas de vent" if v < 12 else "Un peu de vent" if v < 30 else "Du vent" if v < 50 else "Beaucoup de vent"
        if mot == "vent" and m in ("weekend", "semaine"):
            js = [auj + dt.timedelta(days=i) for i in ([(5 - auj.weekday()) % 7, (5 - auj.weekday()) % 7 + 1] if m == "weekend" else range(7))]
            V = [(v, j) for v, j in ((self._vent(D[j], j), j) for j in js if j in D) if v is not None]
            if not V:
                return None
            v, j = max(V, key=lambda y: y[0])
            nom = lambda j: {0: "aujourd'hui", 1: "demain"}.get((j - auj).days) or JOURS[j.weekday()]
            return {"ess": f"{juge_vent(v)} {'ce week-end' if m == 'weekend' else 'cette semaine'}, {nb(v, 0)} km/h au plus", "infos": [", ".join(f"{nom(b)} {nb(a, 0)} km/h" for a, b in V) if m == "weekend" else f"Le plus fort : {nom(j)}"]}
        if mot == "vent" and x is not None:
            v = self._vent(x, auj + dt.timedelta(days=k or 0))
            if v is None:
                return None
            juge = juge_vent(v)
            H = [(y.get("wind_speed") or 0, d) for d, y in self.heures(max(self.n - dt.timedelta(hours=1), jour(auj + dt.timedelta(days=k or 0))), jour(auj + dt.timedelta(days=(k or 0) + 1)))]
            p = max(H) if H else None
            return {"ess": f"{juge} {dit}, {nb(v, 0)} km/h", "infos": [f"Au plus fort vers {p[1].hour} h, {nb(p[0], 0)} km/h" if p and p[0] else "", f"De {nb(x.get('templow') or 0, 0)} à {nb(x.get('temperature') or 0, 0)}°, {eau(x)}"]}
        if mot in ("pluie",) and (m in ("", "auj", "soir") or k is not None):
            pleut = lambda y: (y.get("precipitation") or 0) >= 0.2 or y.get("condition") in ("rainy", "pouring", "lightning-rainy", "snowy-rainy")
            H = self.heures(self.n - dt.timedelta(minutes=50), self.n + 9 * J)
            la = bool(re.search(r"\bpleut\b", t)) and m in ("", "auj") and not q["marques"] & {"quand"}
            jr = [(d, y) for d, y in H if d.date() == auj + dt.timedelta(days=k or 0)]
            if "parapluie" in t and not m:  # « je prends un parapluie ? » : d'ici ce soir
                m, jr = "auj", [(d, y) for d, y in H if d.date() == auj]
            P = [(d, y) for d, y in (jr if m else H) if pleut(y)]
            proch = next((d for d, y in H if pleut(y)), None)
            loin = next((j for j in sorted(D) if j > auj and (D[j].get("precipitation") or 0) >= 0.5), None)
            apres = f"La prochaine : {self.vers(proch).replace('vers ', '')}" if proch else f"La prochaine : {JOURS[loin.weekday()]}, {nb(D[loin]['precipitation'])} mm" if loin else f"Rien d'ici {JOURS[max(D).weekday()]}" if D else ""
            if la:
                w = (self.E.get(self._meteo or next((e for e in self.E if e.startswith("weather.")), "")) or {}).get("state")
                ici = w in ("rainy", "pouring", "lightning-rainy", "snowy-rainy")
                fin = next((d for d, y in H if not pleut(y)), None)
                return {"ess": "Oui, il pleut" if ici else "Non, il ne pleut pas", "infos": [f"Ça s'arrête {self.vers(fin)}" if ici and fin else apres, self._ciel([z for z in H if z[0].date() == auj])]}
            if P:
                mm = sum(y.get("precipitation") or 0 for _, y in P)
                return {"ess": f"Oui, {self.vers(P[0][0])}" if "quand" not in q["marques"] else f"Pluie {self.vers(P[0][0])}", "infos": [f"{nb(mm)} mm" + (f" {dit}" if m else ""), "Prends un parapluie" if "parapluie" in t else f"Pendant {pl(len(P), 'heure')}" if m else ""]}
            return {"ess": f"Pas de pluie {'prévue ' if 'parapluie' not in t else ''}{dit if m else 'dans les jours qui viennent'}" if "parapluie" not in t else f"Pas besoin de parapluie {dit}", "infos": [apres if m else "", self._ciel(jr)]}
        if mot or m in ("semaine", "weekend", "nuit") or x is None:
            return None
        a = jour(auj + dt.timedelta(days=k or 0))
        if m == "matin" or re.search(r"\bmatin\b", t) and k is not None:
            H = self.heures(a + dt.timedelta(hours=6), a + dt.timedelta(hours=12))
            T = [y.get("temperature") for _, y in H if y.get("temperature") is not None]
            return {"ess": f"De {nb(min(T), 0)} à {nb(max(T), 0)}° {dit} matin".replace("aujourd'hui matin", "ce matin"), "infos": [self._ciel(H).replace(" toute la journée", ""), f"L'après-midi jusqu'à {nb(x.get('temperature') or 0, 0)}°"]} if T else None
        H = self.heures(max(a + dt.timedelta(hours=7), self.n - dt.timedelta(minutes=50)), a + dt.timedelta(hours=21))
        froid = min(((y["temperature"], d) for d, y in self.heures(max(a, self.n), a + J) if y.get("temperature") is not None), default=None)
        beau = re.search(r"\b(?:beau|soleil)\b", t)
        soleil = [d for d, y in H if y.get("condition") in ("sunny", "partlycloudy")]
        ciel = self._ciel(H) or maj(self.TEMPS.get(x.get("condition"), ""))
        inf = [f"De {nb(x.get('templow') or 0, 0)} à {nb(x.get('temperature') or 0, 0)}°, {eau(x)}"]
        if k is None and self.f("dehors") is not None:
            inf.insert(0, f"{nb(self.f('dehors'))}° dehors en ce moment")
        elif froid:
            inf.append(f"Au plus froid vers {froid[1].hour} h, " + ("il gèle" if froid[0] <= 0 else "pas de gel prévu"))
        if beau:
            inf.insert(0, ciel)
            ciel = ("Oui, surtout " + (f"dès {soleil[0].hour} h" if soleil[0].hour > 9 else "le matin" if soleil[-1].hour < 13 else "toute la journée")) if soleil else "Non, pas de soleil prévu"
        return {"ess": ciel, "infos": inf}

    # -- la voiture
    def m_voiture(self, q):
        t, m, nom = q["texte"], q["moment"], (self.t.get("noms") or {}).get("voiture", "La voiture")
        b = self.f("auto_batterie") if self.f("auto_batterie") is not None else self.f("auto_batterie2")
        si, o, fin, km = self.s("auto_situation"), self.f("auto_objectif"), self.q(self.s("auto_fin")), self.f("auto_autonomie")
        l = "recharge::reprendre" if si == "en_charge" else "recharge::pause" if si == "attente" else ""
        pct, aut = f"{nb(b, 0)} %" if b is not None else "", f"{nb(km, 0)} km d'autonomie" if km is not None else ""
        lui = nom[:1].lower() + nom[1:]
        lieu = self.s("auto_lieu")
        etat = {"en_charge": "Elle charge", "chargee": "Chargée, encore branchée", "attente": "Branchée, elle attend les heures creuses", "debranchee": "Pas branchée", "deplacement": "Elle est sortie", "borne_hors_ligne": "La borne ne répond pas"}.get(si, "")
        if re.search(r"\b(?:kilometrages?|compteur|roule|parcouru|km|kilometres)\b", t) and not re.search(r"\bautonomie\b|\breste\b|\bencore\b", t):
            if m not in ("", "auj") or "combien" in q["marques"] and re.search(r"\bfait|roule|parcouru\b", t):
                x = self.compteur("km", m)
                if x:
                    return {"ess": f"{nb(x['v'], 0)} km {x['dit']}", "infos": [f"{nb(x['v'] / x['jours'], 0)} km par jour en moyenne" if x["jours"] > 2 else "", self.compte_depuis(x["deb"]) if x["court"] else "", f"{nb(self.f('auto_km') or 0, 0)} km au compteur"]}
            k, x, y = self.f("auto_km"), self.compteur("km", "mois"), self.compteur("km", "auj")
            return {"ess": f"{nb(k, 0)} km au compteur", "infos": [f"{nb(x['v'], 0)} km ce mois-ci" if x else "", f"{nb(y['v'], 0)} km aujourd'hui" if y and y["v"] >= 1 else ""]} if k is not None else None
        if re.search(r"\bpneus?\b|\bpression\b|\bverrouille|\ba cle\b|\bcable\b", t) or "conso" in q["marques"]:
            return None
        if "ou" in q["marques"] or re.search(r"\best ou\b|\bou est\b", t):
            if lieu is None:
                return None
            d = self.dep("auto_situation")
            return {"ess": "Elle est à la maison" if lieu == "home" else "Elle est sur la route" if self.s("auto_trajet") == "on" else "Elle est sortie" if lieu == "not_home" else f"Elle est à {lieu}", "infos": [etat if lieu == "home" else maj(self.depuis(d)) if si == "deplacement" else "", ", ".join(x for x in (pct, aut) if x)], "l": l}
        if re.search(r"\b(?:cout\w*|prix|paye|euros?)\b", t):
            a, z, p = self.f("auto_compteur"), self.f("auto_compteur_debut"), self.f("prix")
            ici = si == "en_charge" and a is not None and z is not None and a >= z
            k = a - z if ici else self.f("auto_derniere_kwh")
            if k is None:
                return None
            x, e = self.compteur("voiture", "mois"), self.compteur("voiture_eur", "mois")
            return {"ess": f"Environ {nb(k * p, 2)} €" + (" pour l'instant" if ici else ", la dernière recharge") if p else f"{nb(k)} kWh", "infos": [f"{nb(k)} kWh" + (f", à {nb(p * 100, 0)} centimes le kWh" if p else ""), f"{nb(e['v'], 0)} € ce mois-ci, {nb(x['v'], 0)} kWh" if x and e else ""], "l": l}
        charge = re.search(r"\b(?:charge|chargee|charger|recharge|pleine|chargement|complete)\b", t)
        if m not in ("", "auj", "demain", "matin", "soir") or q["marques"] & {"duree", "total", "depuis", "moyenne"}:
            return None
        if q["marques"] & {"quand", "reste"} or re.search(r"\bfin(?:it|i|ir|ie)?\b", t):
            if si == "en_charge" and fin:
                r = (fin - self.n).total_seconds()
                return {"ess": maj(self.vers(fin).replace("vers ", "vers ") if self.jour(fin) == "aujourd'hui" else f"{self.jour(fin)} vers {fin:%H:%M}"), "infos": [f"{pct} pour l'instant" + (f", objectif {nb(o, 0)} %" if o else ""), f"Encore {duree(r)} de recharge" if r > 0 else "", f"{aut} si tu pars maintenant" if aut else ""], "l": l}
            if si == "chargee":
                return {"ess": f"C'est fini, elle est à {pct}", "infos": [maj(self.depuis(self.dep('auto_situation'))), aut], "l": l}
            return {"ess": {"deplacement": "Elle ne charge pas, elle est sortie", "debranchee": "Elle ne charge pas, pas branchée", "attente": "Elle attend les heures creuses"}.get(si, "Elle ne charge pas"), "infos": [", ".join(x for x in (pct, aut) if x), self._heures_creuses() if si == "attente" else ""], "l": l}
        if charge and not re.search(r"\bbranche", t) and "combien" not in q["marques"]:
            if re.search(r"\b(?:chargee|pleine|complete)\b|\bfini", t):
                plein = si == "chargee" or b is not None and o and b >= o - 1
                return {"ess": f"{'Oui' if plein else 'Non'}, {pct}", "infos": [etat + (f", fin {self.vers(fin)}" if si == "en_charge" and fin else ""), aut], "l": l}
            return {"ess": f"Oui, {pct} pour l'instant" if si == "en_charge" else {"deplacement": "Non, elle est sortie", "debranchee": "Non, elle n'est pas branchée", "chargee": "Non, elle est chargée", "attente": "Pas encore, elle attend"}.get(si, "Non"),
                    "infos": [f"Fin {self.vers(fin)}" + (f", objectif {nb(o, 0)} %" if o else "") if si == "en_charge" and fin else pct + (f", {aut}" if aut else "") if b is not None else "", aut if si == "en_charge" else self._heures_creuses() if si == "attente" else ""], "l": l}
        if charge and "combien" in q["marques"] and si != "en_charge" and re.search(r"\bkw|puissance|charge a\b", t):
            return {"ess": {"deplacement": "Elle ne charge pas, elle est sortie", "debranchee": "Elle ne charge pas, pas branchée"}.get(si, "Elle ne charge pas"), "infos": [", ".join(x for x in (pct, aut) if x)], "l": l}
        if charge and "combien" in q["marques"] and re.search(r"\bkw|puissance|charge a\b", t):
            w = self.f("auto_watts")
            return {"ess": f"Elle charge à {nb(w)} kW" if w else f"Elle charge, {pct}", "infos": [f"{pct} pour l'instant" + (f", objectif {nb(o, 0)} %" if o else ""), f"Fin {self.vers(fin)}" if fin else ""], "l": l}
        if re.search(r"\bbranche", t) and self.s("auto_cable") is not None:
            on = self.s("auto_cable") == "on"
            return {"ess": "Oui, elle est branchée" if on else "Non, elle n'est pas branchée", "infos": [etat if on or si == "deplacement" else "", ", ".join(x for x in (pct, aut) if x), f"Fin {self.vers(fin)}" if si == "en_charge" and fin else ""], "l": l}
        if b is None:
            return None
        y = self.compteur("km", "auj")
        if "autonomie" in t:
            return {"ess": aut or "Elle ne donne pas son autonomie", "infos": [f"Batterie à {pct}", etat, f"{nb(y['v'], 0)} km roulés aujourd'hui" if y and y["v"] >= 1 else ""], "l": l}
        return {"ess": f"{nom} est à {pct}", "infos": [aut, etat + (f", fin {self.vers(fin)}" if si == "en_charge" and fin else ""), f"{nb(y['v'], 0)} km roulés aujourd'hui" if y and y["v"] >= 1 else ""], "l": l}

    def _heures_creuses(self, detail=False):
        """« Heures creuses à 20:00 » d'après les plages pleines de la table."""
        HP = self.t.get("heures_pleines") or [[8, 13], [18, 20]]
        h = self.n.hour + self.n.minute / 60
        for a, b in HP:
            if a <= h < b:
                return f"Heures creuses à {b:02d}:00"
        p = next((a for a, b in HP if h < a), HP[0][0])
        return f"Heures creuses jusqu'à {p:02d}:00"

    # -- qui est là
    def m_presence(self, q):
        G, t, m = self.t.get("personnes") or [], q["texte"], q["moment"]
        etat = lambda i: (self.E.get(G[i][0]) or {}).get("state")
        if m == "soir" and not q["gens"] and re.search(r"\b(?:quelqu un|du monde|on a)\b", t):
            return self.m_invite(q)
        def fiche(i):
            """Où elle est, depuis quand, et ses derniers passages."""
            e, d, fem = etat(i), self.dep(G[i][0]), G[i][3] == "f"
            j0 = self.n.replace(hour=0, minute=0, second=0, microsecond=0)
            S = self.segs(G[i][0], ("home",), j0 - 3 * J, self.n, 60)
            return e, d, fem, S
        if q["gens"] and len(q["gens"]) == 1 and G[q["gens"][0]][3] and q["gens"][0]:
            i = q["gens"][0]
            e, d, fem, S = fiche(i)
            nom, ee = G[i][1], "e" if fem else ""
            la = e == "home"
            zone = e if e not in ("home", "not_home") and e not in savoir.VIDE else ""
            ou = "à la maison" if la else "au travail" if zone and plat(zone).startswith("travail") else f"à {zone}" if zone else "sorti" + ee
            arr = S[-1][0] if S else None
            part = S[-1][1] if S and not la else None
            if m not in ("", "auj", "soir"):
                return None
            if re.search(r"\b(?:rentre|arrive|arrivera|revient)\b", t) and q["marques"] & {"quand"} and not la:
                p = self.q(self.s("arrivee_prevue"))
                dp = self.q(self.s("depart_travail"))
                if p and dp and dp.date() == self.n.date() and p > self.n - dt.timedelta(minutes=5) and (self.n - dp).total_seconds() < 7200:
                    return {"ess": f"Vers {p:%H:%M}", "infos": [f"Parti{ee} du travail à {dp:%H:%M}", f"Encore {duree(max(60, (p - self.n).total_seconds()))} de route"]}
                return {"ess": "Pas encore en route" if zone else "Je ne sais pas", "infos": [f"Elle est {ou} {self.depuis(d)}" if fem else f"Il est {ou} {self.depuis(d)}", "Je le saurai à son départ du travail" if zone else ""]}
            if re.search(r"\btravail|\bboulot|\bbureau", t) and re.search(r"\barrive|\best\b", t):
                ici = bool(zone) and plat(zone).startswith("travail")
                return {"ess": f"Oui, {self.depuis(d)}" if ici else f"Non, elle est {ou}" if fem else f"Non, il est {ou}", "infos": [maj(self.depuis(d)) if not ici else "", f"Parti{ee} de la maison {self.le(part)}" if part else ""]}
            inf = [f"Parti{ee} de la maison {self.le(part)}" if part and d and abs((part - d).total_seconds()) > 300 else "", f"Dernier retour {self.le(arr)}" if arr and not la and (self.n - arr).days < 3 else ""]
            if re.search(r"\bparti", t) and q["marques"] & {"quand"}:
                return {"ess": f"Parti{ee} {self.le(part)}" if part else f"{nom} est {ou}", "infos": [f"Absent{ee} depuis {duree((self.n - part).total_seconds())}" if part and (self.n - part).days < 1 else f"{maj(ou)} depuis", ""][:1] + [f"Dernier retour {self.le(arr)}" if arr and part else ""]}
            oui = re.search(r"\b(?:rentre\w*|a la maison|la|present\w*|arrive\w*)\b", t) and "ou" not in q["marques"] and not q["marques"] & {"quand", "depuis"}
            ess = (f"Oui, {self.depuis(d)}" if la else f"Non, {'elle' if fem else 'il'} est {ou}") if oui else f"{nom} est {ou}"
            return {"ess": ess, "infos": ([maj(self.depuis(d))] if not (oui and la) else []) + inf}
        if q["gens"] or m not in ("", "auj"):
            return None
        la = [i for i in range(len(G)) if etat(i) == "home"]
        if re.search(r"\bvide\b", t):
            if la:
                x = max((self.dep(G[i][0]) for i in la if self.dep(G[i][0])), default=None)
                return {"ess": "La maison n'est pas vide", "infos": [f"{G[i][1]}, {self.depuis(self.dep(G[i][0]))}" for i in la]}
            d = max(self.dep(g[0]) for g in G)
            return {"ess": f"Vide {self.depuis(d)}", "infos": [f"Depuis {duree((self.n - d).total_seconds())}" if (self.n - d).days < 2 else ""]}
        if q["marques"] & {"quand", "depuis", "duree"}:
            return None
        lignes = [f"{G[i][1]}, {'là ' if i in la else ('absente ' if G[i][3] == 'f' else 'absent ')}{self.depuis(self.dep(G[i][0]))}" for i in range(len(G)) if i or not la]
        inv = self.s("invite") == "on"
        monde = re.search(r"\b(?:quelqu un|du monde|personne)\b", t)
        ess = ("Personne à la maison" if not la else "Vous êtes là tous les deux" if len(la) == len(G) == 2 else "Toi seulement" if la == [0] else f"{G[la[0]][1]} seulement")
        if monde and la:
            ess = "Oui, " + ("vous êtes là tous les deux" if len(la) == len(G) == 2 else "toi seulement" if la == [0] else f"{G[la[0]][1]}")
        return {"ess": ess, "infos": lignes + (["Un invité est prévu à la maison"] if inv else [])}

    def m_invite(self, q):
        on, f, t = self.s("invite") == "on", self.q(self.s("invite_fin")), q["texte"]
        if q["moment"] == "soir" or re.search(r"\bquelqu un\b", t):
            return {"ess": "Oui, un invité est prévu" if on else "Pas d'invité prévu", "infos": [f"Jusqu'à {self.h(f)}" if on and f else "Dis « mode invité ce soir » pour l'allumer"]}
        return {"ess": "Le mode invité est allumé" if on else "Le mode invité est éteint", "infos": [f"Jusqu'à {self.h(f)}" if on and f and f > self.n else "", "" if on else "Dis « mode invité ce soir » pour l'allumer"]}

    # -- les robots
    def _tout_etage(self, pieces, k):
        """Les pièces d'un passage, ou « tout le bas » quand elles y sont toutes (ou presque)."""
        P = [p for p in self.t.get("pieces") or [] if p[3] == k]
        n = [p for p in P if any(plat(p[2]) == plat(x) for x in pieces)]
        if P and len(n) >= len(P) - 1 and len(n) >= 3:
            return "tout le bas" if k == "rdc" else "tout l'étage"
        return liste([p[0][:1].lower() + p[0][1:] for p in n[:3]]) + (f" et {len(n) - 3} autres" if len(n) > 3 else "")

    def _dernier(self, i):
        """Le dernier passage d'un robot → (début, fin, « Aspiration de tout le bas », durée en s) ou None."""
        P = self._passages(i)
        if not P:
            return None
        a, b, x, _ = P[-1]
        p = [y.strip() for y in x.split("·")]
        L = [z for y in p[1:] if "passage" not in y for z in re.split(r"\s*[,+]\s*", y)]
        ou = self._tout_etage(L, self.t["robots"][i][0]) if L else ""
        mode = self.mode(p[0])
        return a, b, f"{mode}{(' : ' if ou and not ou.startswith('tout') else ' de ') + ou if ou else ''}", (b - a).total_seconds() if a and b else 0

    def m_robots(self, q):
        R, t, m = self.t.get("robots") or [], q["texte"], q["moment"]
        idx = q["robots"] or [i for i in range(len(R)) if R[i][0] != "m1"]
        if q.get("pieces") or m not in ("", "auj") or re.search(r"\b(?:sacs?|brosses?|usure|entretien|serpillieres?|changer|eau|batterie|bac|filtres?)\b", t) and not re.search(r"\bfiltres?\b", t):
            return None
        if re.search(r"\bfiltres?\b", t):
            L = [(self.f(R[i][4] + "filter_left"), R[i][1]) for i in (q["robots"] or range(len(R)))]
            L = [(v, n) for v, n in L if v is not None]
            if not L:
                return None
            v, n = min(L)
            return {"ess": f"Filtre à changer : {n}" if v <= 10 else "Les filtres sont encore bons" if len(L) > 1 else f"Le filtre est encore bon", "infos": [f"{nb(a, 0)} % sur le {b}" for a, b in L[:3]]}
        vus = {i: self._robot(i) for i in idx}
        if any(vus[i][2] for i in idx) or self.duree_voulue(q) or (re.search(r"\b(?:combien|quoi)\b", t) or q["marques"] & {"combien"}) and "reste" not in q["marques"]:
            return None
        D = {i: self._dernier(i) for i in idx}
        fait = {i: d for i, d in D.items() if d and (d[1] or d[0]).date() == self.n.date()}
        cote = {"rdc": "en bas", "1er": "à l'étage", "m1": "au garage"}
        pre = self._robots_prevus(idx)
        muets = [i for i in idx if self.s(R[i][3]) is None]
        if muets and len(muets) == len(idx):
            return None
        def suite(i, avec=True):
            d = D.get(i)
            return ([f"{d[2]}"[:46] + (f", en {duree(d[3])}" if d[3] >= 60 and len(d[2]) < 28 else "")] if d and avec else [])
        dern = max((x for x in D.items() if x[1]), key=lambda x: x[1][1] or x[1][0], default=None)
        if re.search(r"\b(?:menage|passe|fait|faite|nettoye|fini|termine)\b", t) and not q["marques"] & {"probleme", "dernier"} and "quand" not in q["marques"]:
            if fait:
                i = max(fait, key=lambda k: fait[k][1] or fait[k][0])
                autres = [k for k in idx if k not in fait]
                return {"ess": f"Oui {cote[R[i][0]]}, fini {self.le(fait[i][1] or fait[i][0])}", "infos": suite(i) + [f"Rien {cote[R[k][0]]} aujourd'hui" for k in autres[:1]] + pre}
            return {"ess": "Pas encore aujourd'hui", "infos": [f"Dernier passage {self.le(dern[1][1] or dern[1][0])}, {cote[R[dern[0]][0]]}" if dern else ""] + pre}
        if "probleme" in q["marques"]:
            return {"ess": "Aucun souci avec les robots" if len(idx) > 1 else f"Aucun souci avec le {R[idx[0]][1]}", "infos": ["Ils sont à leur base" if len(idx) > 1 else "Il est à sa base"] + pre}
        if q["marques"] & {"quand"} and re.search(r"\bfini|\btermin", t) or "reste" in q["marques"]:
            return {"ess": "Aucun robot en route", "infos": [f"Dernier fini {self.le(dern[1][1] or dern[1][0])}" if dern else ""] + pre}
        if q["marques"] & {"dernier", "quand"} and dern:
            return {"ess": f"Dernier passage {self.le(dern[1][1] or dern[1][0])}", "infos": suite(dern[0]) + pre}
        ess = f"Le {R[idx[0]][1]} est à sa base" if len(idx) == 1 else "Les robots sont à leur base"
        if muets:
            ess = f"{maj(liste(['le ' + R[i][1] for i in muets]))} ne répond pas"
        return {"ess": ess, "infos": [f"Dernier passage {self.le(dern[1][1] or dern[1][0])}" if dern else "", suite(dern[0])[0] if dern else ""] + pre}

    def _robots_prevus(self, idx=None):
        import seul
        try:
            L = [x for x in seul.prevus(self, self.n, self.n + dt.timedelta(hours=26), ("robots",)) if not x["non"]]
            if not L:
                return []
            x = L[0]
            d = re.sub(r"^le robot (?:du bas|de l'étage) ", "", x["dit"])
            return [f"Prochain : {x['q']:%H:%M}" + ("" if x["q"].date() == self.n.date() else " " + self.jour(x["q"])) + (f", {self._piece_de(x['dit'])}" if self._piece_de(x["dit"]) else "")]
        except Exception:
            return []

    def _piece_de(self, dit):
        for p in self.t.get("pieces") or []:
            if re.search(r"\b" + re.escape(plat(p[2])) + r"\b", plat(dit)):
                return p[0][:1].lower() + p[0][1:]
        return ""

    # -- le reste, court
    def m_internet(self, q):
        ok = (self.E.get(self.id("internet")) or {}).get("state")
        x = re.match(r"^(\d\d)/(\d\d) · (\d\d:\d\d) → (\d\d:\d\d)(?: · (.+))?$", self.s("internet_coupure") or "")
        if ok not in ("on", "off"):
            return None
        der = ""
        if x:
            a = self.n.year - (1 if int(x[2]) > self.n.month else 0)
            d = dt.datetime(a, int(x[2]), int(x[1]), int(x[3][:2]), int(x[3][3:]), tzinfo=self.tz)
            der = f"Dernière coupure : {self.jour(d)} à {x[3]}"
            if q["moment"] in ("nuit", "hier", "matin", "auj", "semaine"):
                f = self.fenetre(q["moment"])
                oui = f[0] <= d <= f[1]
                return {"ess": f"{'Oui' if oui else 'Non'}, {'une coupure' if oui else 'pas de coupure'} {f[2]}", "infos": [f"De {x[3]} à {x[4]}" + (f", {x[5]}" if x[5] else "") if oui else der, "Internet marche en ce moment" if ok == "on" else "Il est coupé en ce moment"]}
        return {"ess": "Internet marche" if ok == "on" else "Internet est coupé", "infos": [der, f"Pendant {x[5]}" if x and x[5] else ""]}

    def m_vacances(self, q):
        L = sorted(x for x in self._evenements("vacances", 200) if x[1] and x[1] > self.n)
        if not L:
            return None
        t = q["texte"]
        a, b, s, _ = L[0]
        fin, court = b - J, lambda x: f"{JOURS[x.weekday()]} {'1er' if x.day == 1 else x.day} {MOIS[x.month - 1]}"
        en = a <= self.n
        if re.search(r"\becole\b", t) and q["moment"] in ("demain", "auj", "") and "quand" not in q["marques"]:
            j = self.n + (J if q["moment"] == "demain" else 0 * J)
            vac = a.date() <= j.date() < b.date()
            non = vac or j.weekday() in (2, 5, 6)
            return {"ess": ("Non, " + ("c'est les vacances" if vac else "pas d'école le " + JOURS[j.weekday()])) if non else "Oui, il y a école", "infos": [f"L'école reprend {court(b)}" if vac else ""]}
        if re.search(r"\bvacances\b", t) and "quand" not in q["marques"] and re.search(r"\bc est\b|\ben vacances\b|\bon est\b", t):
            return {"ess": "Oui, " + s[:1].lower() + s[1:] if en else "Non, pas en ce moment", "infos": [f"Jusqu'au {court(fin)}" if en else f"{s} dans {(a.date() - self.n.date()).days} jours", f"Ensuite : {court(L[1][0])}" if en and len(L) > 1 else ""]}
        return None

    def m_musique(self, q):
        t, V = q["texte"], self.t.get("lecteurs") or []
        if re.search(r"\b(?:son|volume)\b", t):
            vol = lambda x: self.a(x[3] if self.s(x[3]) is not None else x[2], "volume_level")
            W = [(k, dit, vol(x)) for x in V for k, dit in [(x[0], x[1])]]
            W = [w for w in W if isinstance(w[2], (int, float))]
            U = [w for w in W if re.search(r"\b" + re.escape(plat(w[0]).split()[0]) + r"\b", t)]
            if U:
                w = U[0]
                return {"ess": f"{nb(w[2] * 100, 0)} % {w[1]}", "infos": [f"{nb(z[2] * 100, 0)} % {z[1]}" for z in W if z is not w][:2]}
        if re.search(r"\bplaylists?\b", t) and re.search(r"\b(?:mes|quelles|liste|toutes)\b", t):
            L = [x.strip() for x in re.split(r"[|;,]", self.s("playlists") or "") if x.strip()]
            return {"ess": "Tes playlists sont dans Musique", "infos": ["Dis « joue la playlist » et son nom"] + ([", ".join(L[:3])] if L else [])}
        return None

    def m_detecteurs(self, q):
        t = q["texte"]
        if not re.search(r"\bpiles?\b", t):
            return None
        L = sorted((self.f(e), n) for n, e in self.t.get("piles") or [] if self.f(e) is not None and re.search(r"fumee|monoxyde|\bco\b", plat(n)))
        if not L:
            return {"ess": "Je n'ai pas le niveau de leurs piles", "infos": ["Les détecteurs veillent", "Une pile faible les fait biper"]}
        return {"ess": "Leurs piles vont bien" if L[0][0] > 20 else f"Pile à changer : {L[0][1]}", "infos": [f"{nb(v, 0)} %, {n}" for v, n in L[:3]]}

    def m_cameras(self, q):
        t = q["texte"]
        mode = {"home": "Domicile", "away": "Absent", "disarm": "Désarmé", "off": "Éteint"}.get(self.s("hub"), "Nuit" if self.s("ferme") == "on" and self.s("hub") else self.s("hub") or "")
        j = self.q(self.s("cameras_silence"))
        silence = f"Alertes en silence jusqu'à {self.h(j)}" if j and j > self.n else "Les alertes sont actives"
        if re.search(r"\b(?:disque|stockage|enregistre)\b", t):
            v = self.f("cameras_disque")
            return {"ess": f"Le disque des caméras est à {nb(v, 0)} %" if v is not None else "Je n'ai pas le disque des caméras", "infos": ["C'est normal : le plus ancien s'efface" if v and v > 85 else ""]}
        if re.search(r"\balarme\b|\bmode\b|\bscene\b", t) and mode:
            return {"ess": f"Les caméras sont en mode {mode}", "infos": [silence, "Il n'y a pas d'alarme sonore armée" if "alarme" in t else ""], "l": "cameras::1h" if j and j > self.n else "cameras::reactiver"}
        c = self.s("cameras") or ""
        return {"ess": silence, "infos": [f"Mode {mode}" if mode else "", c], "l": "cameras::1h" if j and j > self.n else "cameras::reactiver"}

    def m_colis(self, q):
        e = self.id("colis")
        L = [i for i in ((self.ha.lire("todo", "get_items", {"entity_id": e, "status": ["needs_action"]}) or {}).get(e) or {}).get("items") or []]
        k, p = self.f("colis_attendus"), self.q(self.s("colis_prochain"))
        if L or not k:
            return None
        return {"ess": f"Le prochain {self.jour(p)}" if p and p > self.n else f"{pl(int(k), 'colis', '')} en préparation", "infos": [f"{pl(int(k), 'colis', '')} en préparation" if p and p > self.n else "", "Aucun n'est encore en route"]}

    def m_four(self, q):
        return None

    def m_linge(self, q):
        t = q["texte"]
        st, d = self.s("linge"), self.q(self.a("linge_fini", "last_triggered"))
        if re.search(r"\bprogramme\b", t):
            x = [f"Lavage à {self.s('linge_temp')}°" if self.s("linge_temp") else "", f"Essorage à {self.s('linge_essorage')} tours" if self.s("linge_essorage") else ""]
            return {"ess": "Elle tourne en ce moment" if st == "run" else "Elle ne tourne pas", "infos": x + ([] if st == "run" else [f"Dernière machine finie {self.le(d)}" if d else ""])}
        if re.search(r"\btambour\b", t):
            k = self.f("linge_tambour")
            return {"ess": f"Dans {pl(int(k), 'machine')}" if k else "Oui, c'est le moment", "infos": ["Pour le nettoyage du tambour"]} if k is not None else None
        if re.search(r"\b(?:lessive|produit|adoucissant)\b", t) and re.search(r"\breste|\bmanque|\bassez\b", t) and self.t["e"].get("linge_lessive"):
            a, b = self.s("linge_lessive"), self.s("linge_adoucissant")
            return {"ess": "Lessive bientôt vide" if a == "on" else "Il reste de la lessive", "infos": ["Adoucissant bientôt vide" if b == "on" else "L'adoucissant aussi"]}
        if q["marques"] & {"combien", "total"} and q["moment"] in ("mois", "moisder", "annee", "semder") or q["moment"].startswith("mm"):
            x = self.compteur("lessives", q["moment"])
            return {"ess": f"{pl(round(x['v']), 'lessive')} {x['dit']}", "infos": [f"Une tous les {nb(x['jours'] / x['v'], 1)} jours" if x["v"] >= 2 else "", self.compte_depuis(x["deb"]) if x["court"] else ""]} if x else None
        return None

    def m_lave_vaisselle(self, q):
        return self._estime("lave_vaisselle", "Le lave-vaisselle", "tourne", "ne tourne pas", q)

    def m_plaques(self, q):
        return self._estime("plaques", "Les plaques", "sont sans doute allumées", "sont éteintes", q)

    def m_seche_serviettes(self, q):
        return self._estime("seche_serviettes", "Le sèche-serviettes", "chauffe", "est éteint", q)

    def _estime(self, cle, nom, oui, non, q):
        w = self.f(cle + "_watts")
        if w is None or q["moment"] not in ("", "auj"):
            return None
        d = self.dep(cle + "_watts")
        x = self.compteur(cle, "auj")
        return {"ess": f"{nom} {oui if w > 30 else non}", "infos": [f"Environ {nb(w, 0)} W" if w > 30 else "", f"{nb(x['v'], 2 if x['v'] < 1 else 1)} kWh aujourd'hui" if x and x["v"] >= 0.05 else "Pas utilisé aujourd'hui" if x else "", "D'après la consommation, pas un capteur"]}

    def m_systeme(self, q):
        t = q["texte"]
        if x := self.pi4(t):
            return x
        if re.search(r"\bchauffe\b|\btemperature\b", t):
            p = self.f("processeur")
            return {"ess": f"{'Non' if p < 70 else 'Oui'}, il est à {nb(p, 0)}°", "infos": [f"Mémoire {nb(self.f('memoire') or 0, 0)} %, disque {nb(self.f('disque') or 0, 0)} %"]} if p is not None else None
        return None

    def m_drive(self, q):
        if not re.search(r"\b(?:total|montant|cout\w*|combien|prix|paye)\b", q["texte"]) or "quand" in q["marques"]:
            return None
        return self.d_drive_total(q["texte"], None)

    # ---------------------------------------------------------------- les questions qui n'ont pas de sujet à elles
    DIRECT = None

    def directs(self):
        if Mieux.DIRECT is None:
            Mieux.DIRECT = [(re.compile(r"^(?:" + a + r")$"), f) for a, f in (
                (r"(?:ok et )?(?:a la maison )?tout va bien(?: a la maison)?(?: temperature conso robots?)?|(?:la maison|tout) va bien|(?:il y a|y a t il|y a|as tu|tu as) (?:quelque chose a signaler|un (?:probleme|souci)(?: a la maison)?|des (?:problemes|soucis|alertes)(?: a la maison)?)|quelque chose a signaler|rien a signaler|(?:c est quoi|quelles sont) les alertes|(?:il y a |y a |j ai )?des choses a (?:voir|faire)(?: a la maison| en rentrant(?: a la maison)?)?|resume de la maison|la maison|bien a la maison|ouais bien a la maison|etat de la maison", "bilan"),
                (r"(?:qu est ce qui|quoi|qu est ce qu il y a d) (?:est )?(?:allume|tourne|marche|en marche|en route)|(?:tu peux |peux tu |tu pourrais )?(?:me |nous )?(?:(?:fais|faire|donne|donner|dis|montre|liste|je veux|je voudrais|il me faut)(?: moi)? )?(?:(?:un|le|la|une|petit) )*(?:recap\w*|resume|liste|point|tour) (?:de |sur |des |d )?(?:tout )?(?:ce qui|appareils qui|choses qui) (?:tourne|tournent|marche|marchent|fonctionne\w*|est (?:allume|en route|en marche|en cours)|sont (?:allumes|en route|en marche))(?: (?:a|dans) la maison| en ce moment| chez (?:moi|nous)| actuellement| la| maintenant)*|(?:tout )?ce qui tourne(?: a la maison| en ce moment)*|(?:j ai|on a) (?:oublie|laisse) (?:d eteindre )?(?:quelque chose|un truc)(?: allumee?)?|tout est (?:bien )?(?:eteint|coupe)|(?:il reste|reste t il|y a) (?:quelque chose|des choses|un truc) (?:d )?allumee?s?", "allume"),
                (r"qui est ce qui consomme(?: le plus| autant)?|qu est ce qui consomme(?: le plus| autant| beaucoup)?|(?:la )?repartition(?: de la conso(?:mmation)?)?|(?:la )?conso(?:mmation)? par appareil(?: aujourd hui)?|c est normal (?:\d+|un|deux) kw|le talon(?: de la maison)?|la conso(?:mmation)? de fond", "gros"),
                (r"(?:quelle (?:est la )?)?puissance max(?:imum|i|imale)?(?: aujourd hui| du jour| d hier| hier| ce mois ci)?|(?:on|est ce qu on) (?:a )?depasse(?:e)?(?: les)? (?:9|neuf) kva|(?:le )?pic (?:de conso|du jour|d aujourd hui)", "pic"),
                (r"(?:les )?heures creuses (?:commencent|sont|reprennent|finissent|c est)? ?(?:a quelle heure|quand)|(?:a quelle heure|quand) (?:commencent|sont|c est|reprennent)? ?les heures creuses|(?:je peux|on peut|c est le (?:bon )?moment (?:de|pour)|c est bon pour|il vaut mieux) (?:lancer|faire tourner|mettre|faire) (?:une machine|le lave vaisselle|le lave linge|la machine|une lessive|la lessive)|quand (?:est ce que )?(?:je|on) (?:lance|peux lancer|mets|peut lancer) (?:une machine|le lave vaisselle|le lave linge|la machine|une lessive)", "creuses"),
                (r"(?:il faut|faut il|je dois|dois je|faut|on doit) (?:que je )?branche[rz]? la (?:voiture|bmw)(?: ce soir)?", "brancher"),
                (r"(?:la voiture|elle|la bmw|on|j ai|il y a) ?(?:a )?(?:assez de (?:batterie|charge|autonomie)) pour (?:aller (?:a |au |en |chez )?)?(.+)", "assez"),
                (r"(?:quand est |c est quand |a quand )?(?:le |son )?prochain(?:e)? (?:entretien|revision)(?: de la (?:voiture|bmw))?|l entretien de la (?:voiture|bmw)|(?:la )?(?:voiture|bmw) (?:a besoin|doit avoir) d(?:e| un)? ?(?:entretien|revision)", "entretien"),
                (r"(?:il y a |y a t il |y a )?(?:une |des |quelle )?(?:alertes?|messages?|voyants?|problemes?) sur la (?:voiture|bmw)|la (?:voiture|bmw) a (?:un |une )?(?:probleme|alerte|souci|voyant)", "alertes_auto"),
                (r"les (?:portes|portieres|fenetres|vitres)(?: et les (?:portes|fenetres))? de la (?:voiture|bmw) sont (?:bien )?(?:fermees|ouvertes)|la (?:voiture|bmw) est (?:bien )?fermee", "portes_auto"),
                (r"(?:quel est |c est quoi )?(?:l )?etat de sante de la batterie(?: de la voiture)?|(?:la )?sante de la batterie(?: de la (?:voiture|bmw))?", "sante_auto"),
                (r"(?:il |ca |elle )?(?:fera|va faire|fait) (?:combien|quelle temperature) a (\d{1,2}) ?h(?:eures?)?(?: demain| ce soir)?|quel temps (?:a|vers) (\d{1,2}) ?h(?:eures?)?(?: demain)?", "a_heure"),
                (r"il (?:va|fera) (?:faire )?beau(?: demain| aujourd hui| ce week end)?", "beau"),
                (r"(?:il )?(?:faut|faudra|va falloir) gratter(?: la voiture)?(?: le pare brise)?(?: demain| demain matin| ce matin)?|(?:ca va|il va) geler sur la voiture", "gratter"),
                (r"(?:l )?(?:indice )?uv(?: aujourd hui| du jour)?|(?:quel est )?l indice uv(?: aujourd hui)?", "uv"),
                (r"(?:la )?nuit tombe (?:a quelle heure|quand)|(?:a quelle heure|quand) (?:tombe la nuit|la nuit tombe|il fait nuit|fait il nuit)", "nuit_tombe"),
                (r"(?:il )?fait (?:t )?(?:il )?plus (?:chaud|froid) dehors que dedans|(?:c est|il fait) mieux dehors|(?:je peux|on peut) ouvrir les fenetres|(?:il )?faut aerer", "dehors_dedans"),
                (r"(?:quel est |c est quoi )?l ecart (?:de temperature )?entre (?:le |la |l )?(.+?) et (?:le |la |l )?(.+)", "ecart"),
                (r"(?:quel|la maison est en quel|on est en quel) mode(?: est actif| on est)?|la maison est en (?:quel mode|mode nuit|mode jour)|l alarme est (?:activee|armee|mise|en marche)|(?:la maison est|on est) en mode (?:nuit|jour|absent)", "mode"),
                (r"(?:a quelle heure )?(?:on s est|la maison s est|vous vous etes|je me suis) (?:couches?|leves?|reveillee?s?|endormie?s?)(?: a quelle heure)?(?: hier| ce matin| hier soir)?", "lever"),
                (r"(?:il y a |y a t il |y a |tu as |on a |j ai )?(?:quoi comme |quelles? |des |une |les |mes |combien de )?mises? a jour(?: sont| est| de)?(?: a faire| a installer| en attente| pretes?| dispo(?:nibles?)?)?(?: sur home assistant| de home assistant| pour la maison)?", "maj"),
                (r"(?:quels?|quel|des|il y a des|les|combien d) (?:capteurs?|appareils?|sondes?) (?:qui )?(?:ne )?(?:repond(?:ent)?|marche(?:nt)?|sont) (?:plus|pas|muets?|hors ligne)|(?:les )?appareils muets", "muets"),
                (r"combien d appareils (?:sont )?(?:connectes|en ligne|sur le wifi)(?: au wifi)?", "connectes"),
                (r"combien (?:coute|coutes|a coute|t as coute|tu as depense|as tu depense|tu coutes) ?(?:skynet|claude|tu)?(?: aujourd hui| ce mois ci| par mois)?|(?:il te reste|tu as) combien de credit|(?:ton |le )?credit claude", "cout_skynet"),
                (r"(?:le )?(?:total|montant|prix) (?:du|de mon) (?:dernier )?drive(?: de cette semaine)?|combien (?:a coute|coute|on a paye) (?:le |mon )?(?:dernier )?drive|combien (?:on a|j ai) depense (?:en courses|au drive)(?: ce mois ci| ce mois| le mois dernier)?", "drive_total"),
                (r"(?:une? |des |le |la )?(chat|chats|chien|animal|animaux|voitures?|vehicules?) (?:est|sont|a|ont) (?:passee?s?|venue?s?)(?: devant)?(?: cette nuit| aujourd hui| ce matin| hier)?", "animal"),
                (r"(?:combien|quel nombre) de (?:m2?|metres carres|m²) (?:nettoyes|faits|aspires)(?: aujourd hui| hier| ce mois ci| cette semaine)?", "surface"),
                (r"(?:le |les )?robots? (?:re)?passe(?:nt)? (?:quand|a quelle heure)|(?:quand|a quelle heure) (?:re)?passe(?:nt)? (?:le |les )?robots?", "robot_quand"),
                (r"(?:il faut|faut il) (?:changer|faire) quoi sur les robots|(?:le )?bac du robot (?:est )?plein|il reste du produit dans le robot", "robot_entretien"),
                (r"(?:compare|comparer) (?:ma |la |notre )?conso(?:mmation)?(?: a| avec)?(?: la)? (?:semaine derniere|mois dernier)|(?:on|j) (?:a |ai )?consomme(?:e)? plus que (?:la semaine derniere|le mois dernier|hier|d habitude)|on consomme plus que d habitude", "comparer"),
                (r"(?:le |quel est le |c est quel )?jour (?:ou|le plus) (?:on|j)? ?(?:a |ai )?(?:le plus )?(?:consommee?|gros|cher)(?: le plus)?(?: du mois| ce mois ci)?", "record"),
                (r"(?:demain|aujourd hui) (?:c est |est )?ferie|c est (?:un jour )?ferie (?:demain|aujourd hui)|(?:le )?prochain jour ferie|c est quand le prochain jour ferie", "ferie"),
                (r"(?:la )?batterie de (?:mon (?:iphone|telephone)|ma montre|mon apple watch)|(?:il reste )?combien (?:il reste )?de batterie (?:a|sur) (?:mon (?:iphone|telephone)|ma montre)|(?:mon (?:iphone|telephone)|ma montre) est chargee?|il reste combien de batterie a (?:mon (?:iphone|telephone)|ma montre)", "batterie_moi"),
                (r"(?:la )?batterie de la (?:sonos|roam)(?: 2)?|la (?:sonos|roam) 2? ?est chargee|la sonos 2 est chargee", "sonos"),
                (r"(?:la )?cave(?: a vin)? est (?:a la )?(?:bonne temperature|ok|bien)(?: temperature)?|(?:la )?temperature de la cave", "cave"),
                (r"(?:c est quoi |quelle est )?(?:cette |la )?musique (?:qui passe|en cours|qui joue)(?: c est quoi)?|c est quoi la musique qui passe|qu est ce qui passe a la radio", "musique_ici"),
                (r"qu est ce qui passe a la tele|(?:quelle|c est quelle) (?:application|appli|chaine) (?:tourne |passe |est )?(?:sur la|a la) tele", "tele_quoi"),
                (r"il (?:a|avait) fait combien (?:au |de )?(?:max(?:imum|i)?|min(?:imum|i)?) (?:hier |cette nuit |aujourd hui )?(.+?)(?: hier| cette nuit)?", "extreme"),
                (r"(?:la )?chambre de (\w+) est trop (?:froide|chaude)|il fait (?:trop )?(?:froid|chaud) (?:chez|dans la chambre d(?:e|es)) (?:les )?(filles|enfants|\w+)", "chambre"),
                (r"(?:j ai|on a|est ce que j ai) (?:bien )?ferme(?:r)? la maison", "ferme"),
                (r"(?:il |ca )?(?:fera|va faire) (?:combien|quelle temperature|chaud|froid) (demain matin|demain|ce soir|apres demain|(?:lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?: matin)?)", "fera"),
                (r"pourquoi (?:est ce que )?(?:les |le |la )?(volets?|chauffage|clim|robots?|aspirateur|tele|sapin)(?: .*)? (?:est|sont|tourne|tournent|s est|se sont|a|marche)(?: .*)?|qui a (?:allume|eteint|coupe|mis|lance|ouvert|ferme) (?:les |le |la )(volets?|chauffage|clim|robots?|aspirateur|tele|sapin)", "pourquoi"),
                (r"(?:il )?(?:faut|faudrait|faut il) (?:nettoyer|laver) le tambour|(?:le )?nettoyage du tambour(?: c est quand)?", "tambour"),
                (r"(?:le |les )?robots? (?:fait|font) trop de bruit|(?:le )?robot est (?:trop )?bruyant|mets? le robot en (?:mode )?silencieux", "robot_bruit"),
                (r"(?:je|kevin) (?:suis|est) (?:ou|rentre a quelle heure(?: hier)?)|je suis rentre a quelle heure(?: hier| aujourd hui)?", "moi"),
            )]
        return Mieux.DIRECT

    def direct(self, texte):
        """Une question sans sujet à elle (« tout va bien ? », « qu'est-ce qui est allumé ? ») → la réponse prête, ou None."""
        t = nu(texte)
        if not t or len(t) > 110:
            return None
        for r, e, i in REFUS:
            if r.match(t):
                return self.forme({"ess": e, "infos": i}, {})
        for r, f in self.directs():
            z = r.match(t)
            if z:
                x = getattr(self, "d_" + f)(t, z)
                if x and x.get("ess"):
                    rep = self.trois(x, {})
                    if x.get("choix"):
                        rep["maison"] = {"genre": "preciser", "vu": True, "choix": [{"nom": c, "phrase": c} for c in x["choix"]]}
                    return rep
        if len(t.split()) <= 9 and QUESTION.search(t) and not savoir.ORDRE.match(t) and not savoir.POUR_CLAUDE.search(t.replace("programme", "")):
            for r, n, i in ABSENTS:
                if r.search(t):
                    return self.forme({"ess": f"Je n'ai pas de capteur pour {n}", "infos": i}, {})
        return None

    def vise(self, texte):
        """La phrase est-elle de ce genre ? (aucune lecture de la maison)"""
        t = nu(texte)
        if not t or len(t) > 110:
            return False
        return any(r.match(t) for r, _, _ in REFUS) or any(r.match(t) for r, _ in self.directs()) or \
            len(t.split()) <= 9 and bool(QUESTION.search(t)) and not savoir.ORDRE.match(t) and any(r.search(t) for r, _, _ in ABSENTS)

    # -- « tout va bien ? »
    def soucis(self):
        """Ce qui n'est pas normal en ce moment, le plus grave d'abord."""
        S = []
        on = [n for n, e in self.t.get("detecteurs") or [] if (self.E.get(e) or {}).get("state") == "on"]
        if on:
            S.append("ALERTE " + liste(on))
        if (self.E.get(self.id("internet")) or {}).get("state") == "off":
            S.append("internet coupé")
        for i, r in enumerate(self.t.get("robots") or []):
            if self.s(r[4] + "error") not in (None, "no_error"):
                S.append(f"le {r[1]} a un souci")
        v = (self.E.get(self.id("vigilance")) or {}).get("attributes") or {}
        if any(y in ("Orange", "Rouge") for y in v.values()):
            S.append("une vigilance météo")
        bas = [n for n, e in self.t.get("piles") or [] if self.f(e) is not None and self.f(e) <= 10]
        if bas:
            S.append(f"pile faible : {bas[0]}")
        if self.f("auto_alertes"):
            S.append("une alerte sur la voiture")
        for r, m in (("memoire", 90), ("disque", 90)):
            if (self.f(r) or 0) > m:
                S.append(f"{'mémoire' if r == 'memoire' else 'disque'} presque plein")
        return S

    def d_bilan(self, t, z):
        S = self.soucis()
        L = self.t.get("lieux") or []
        k, h = self.f("kwh_jour"), self.habitude(self.n.hour)
        c = self.comparer(k, h) if k is not None and h and self.n.hour >= 6 else ""
        V = self.t.get("volets") or []
        o = self._ouverts()
        vol = "Volets fermés" if not o else "Volets ouverts" if len(o) == len(V) else f"{pl(len(o), 'volet')} ouvert{'s' if len(o) > 1 else ''}"
        R = [self._robot(i) for i in range(len(self.t.get("robots") or [])) if self.t["robots"][i][0] != "m1"]
        rob = next((x[0].lower() for x in R if x[2]), "robots rentrés")
        jug = re.sub(r" \(.*\)", "", c)
        jug = {"Comme d'habitude": "comme d'habitude"}.get(jug, "moins que d'habitude" if "moins" in jug else "plus que d'habitude" if jug else "")
        a = self._dedans()
        if re.search(r"alerte|signaler|probleme|souci|choses", t):
            return {"ess": S[0][:1].upper() + S[0][1:] if S else "Rien à signaler", "infos": [maj(x) for x in S[1:3]] + ([maj(a), f"{vol}, {rob}"] if len(S) < 3 else [])}
        oui = "va bien" in t
        return {"ess": (("Oui, sauf " if oui else "Tout va bien, sauf ") + S[0] if not S[0].startswith(("ALERTE", "pile", "le ")) else S[0][:1].upper() + S[0][1:]) if S else "Oui, tout va bien" if oui else "Tout va bien",
                "infos": [("Aussi : " + ", ".join(S[1:3])) if len(S) > 1 else "", maj(a), f"{nb(k)} kWh" + (f", {jug}" if jug else " depuis minuit") if k is not None else "", f"{vol}, {rob}"]}

    def d_allume(self, t, z):
        A = [n for n, _, _ in self._allumes()]
        for r, n in (("four", "le four"),):
            if self.s(r) == "on":
                A.append(n)
        for c, n in (("plaques", "les plaques"), ("seche_serviettes", "le sèche-serviettes"), ("lave_vaisselle", "le lave-vaisselle"), ("chauffe_eau", "le chauffe-eau")):
            if (self.f(c + "_watts") or 0) > 30:
                A.append(n)
        if self.s("linge") == "run":
            A.append("le lave-linge")
        if self.s("chauffage") in self.ORDRES:
            A.append(f"le chauffage à {self.ORDRES[self.s('chauffage')]}")
        A += [self._robot(i)[0][:1].lower() + self._robot(i)[0][1:] for i in range(len(self.t.get("robots") or [])) if self.s(self.t["robots"][i][3]) == "cleaning"]
        if self.s("auto_situation") == "en_charge":
            A.append("la voiture charge")
        w = self.f("watts")
        oubli = re.search(r"oubli|laisse|eteint|coupe|reste", t)
        if oubli:  # ce qui tourne tout seul n'est pas un oubli
            seuls = [x for x in A if re.search(r"chauffe-eau|chauffage|voiture|robot|lave-", x)]
            A = [x for x in A if x not in seuls]
            if not A:
                return {"ess": "Oui, tout est éteint" if re.search(r"eteint|coupe", t) and "oubli" not in t else "Non, tout est éteint", "infos": [f"{maj(seuls[0])} tourne seul, c'est normal" if seuls and "voiture" not in seuls[0] else "", f"{nb(w / 1000)} kW en ce moment" if w else "", "Je ne vois pas les lampes"]}
        if not A:
            return {"ess": "Oui, tout est éteint" if "eteint" in t else "Rien d'allumé", "infos": [f"{nb(w / 1000)} kW en ce moment, le fond de la maison" if w else "", "Je ne vois pas les lampes"]}
        if re.search(r"recap|resume|liste|point|tour |tout ce qui", t):  # 0.44.0 : il veut tout, pas les quatre premiers
            return {"ess": "En ce moment : " + liste([re.sub(r" (?:nettoie|en route)\b.*$", "", x).replace("la voiture charge", "la recharge de la voiture") for x in A]), "infos": [f"{nb(w / 1000)} kW en tout" if w else ""], "choix": []}
        return {"ess": (("Encore allumé : " if oubli else "") + A[0])[:1].upper() + (("Encore allumé : " if oubli else "") + A[0])[1:], "infos": [maj(x) for x in A[1:4]] + [f"{nb(w / 1000)} kW en tout" if w else ""], "choix": []}

    def d_gros(self, t, z):
        G, w, k = self._gros(), self.f("watts"), self.f("fond")
        if w is None:
            return None
        if re.search(r"talon|fond", t):
            return {"ess": f"Environ {nb(k, 0)} W en permanence", "infos": [f"Soit {nb(k * 24 / 1000)} kWh par jour", f"{nb(w / 1000)} kW en ce moment"]} if k else None
        if re.search(r"par appareil|repartition", t):
            L = [(self.compteur(c, "auj"), (self.t.get("compteurs") or {})[c]["nom"]) for c in ("voiture", "chauffage", "chauffe_eau", "four", "plaques", "lave_vaisselle", "seche_serviettes") if c in (self.t.get("compteurs") or {})]
            L = sorted(((x["v"], n) for x, n in L if x and x["v"] >= 0.1), reverse=True)
            j = self.f("kwh_jour")
            return {"ess": f"Surtout {L[0][1]} aujourd'hui" if L else "Rien de gros aujourd'hui", "infos": [f"{nb(v)} kWh, {n}" for v, n in L[:3]] + [f"{nb(j)} kWh en tout, en partie estimé" if j else ""]}
        return {"ess": f"{maj(G[0][1])}, {nb(G[0][0] / 1000)} kW" if G else f"Rien de gros, {nb(w / 1000)} kW en tout", "infos": [f"{maj(n)}, {nb(v / 1000)} kW" for v, n in G[1:3]] + [f"{nb(w / 1000)} kW en tout" if G else "", f"Le fond de la maison : {nb(k, 0)} W" if k and not G else ""]}

    def d_pic(self, t, z):
        m = "hier" if "hier" in t else "mois" if "mois" in t else "auj"
        f = self.fenetre(m)
        L = [(x["max"], a) for a, x in self.releve(self.id("kva"), f[0], f[1], ("max",), "hour" if m != "mois" else "day") if x.get("max") is not None] if (self.t.get("e") or {}).get("kva") else []
        if not L:
            return None
        v, a = max(L)
        p = 9
        return {"ess": (f"{'Oui' if v >= p * 1000 else 'Non'}, {nb(v / 1000)} kVA au plus haut" if "depass" in t else f"{nb(v / 1000)} kVA au plus haut {f[2]}"), "infos": [f"Vers {a.hour} h" if m != "mois" else maj(self.jour(a)), f"Ton contrat va jusqu'à {p} kVA"]}

    def d_creuses(self, t, z):
        x = self._heures_creuses()
        HP = self.t.get("heures_pleines") or [[8, 13], [18, 20]]
        dans = x.startswith("Heures creuses jusqu")
        fin = x[-5:]
        p = self.f("prix")
        lancer = re.search(r"lanc|machine|vaisselle|lessive|moment", t)
        q = "Pleines de " + " et de ".join(f"{a} h à {b} h" for a, b in HP)
        if lancer:
            return {"ess": (f"Maintenant, creuses jusqu'à {fin}" if "quand" in t else f"Oui, creuses jusqu'à {fin}") if dans else f"Attends {fin}, c'est moins cher", "infos": [f"{nb(p * 100, 1)} centimes le kWh en ce moment" if p else "", q]}
        return {"ess": f"On y est, jusqu'à {fin}" if dans else f"À {fin}", "infos": [q, f"{nb(p * 100, 1)} centimes le kWh en ce moment" if p else ""]}

    def _besoin_km(self):
        """L'aller-retour du lendemain, en km (rappel de branchement de la maison), si la table le donne."""
        return self.f("auto_besoin_km") or (self.t.get("aller_retour_km") or 0)

    def d_brancher(self, t, z):
        b = self.f("auto_batterie") if self.f("auto_batterie") is not None else self.f("auto_batterie2")
        km, si, x = self.f("auto_autonomie"), self.s("auto_situation"), self._besoin_km()
        if b is None:
            return None
        if self.s("auto_cable") == "on":
            return {"ess": "Non, elle est déjà branchée", "infos": [f"{nb(b, 0)} %" + (f", {nb(km, 0)} km d'autonomie" if km else ""), self.SITU.get(si, "").capitalize()]}
        faut = b < 60 or bool(x and km and km < x * 1.2)
        return {"ess": f"{'Oui' if faut else 'Pas obligé'}, elle est à {nb(b, 0)} %", "infos": [f"{nb(km, 0)} km d'autonomie" if km else "", "Je te le rappelle sous 60 %, dès 19 h" if faut else "Je le rappelle seulement sous 60 %"]}

    def d_assez(self, t, z):
        km, ou = self.f("auto_autonomie"), z[1].strip()
        b = self.f("auto_batterie") if self.f("auto_batterie") is not None else self.f("auto_batterie2")
        if km is None:
            return None
        if re.fullmatch(r"demain|la semaine|ce soir|aujourd hui|le travail|aller travailler", ou):
            x = self._besoin_km()
            if not x:
                return None
            return {"ess": f"{'Oui' if km >= x * 1.2 else 'Non, branche-la'}, {nb(km, 0)} km", "infos": [f"Aller-retour au travail : {nb(x, 0)} km", f"Batterie à {nb(b, 0)} %" if b is not None else ""]}
        r = self.ha.lire("script", "skynet_trajet", {"lieu": ou}) or {}
        d = r.get("km") if isinstance(r, dict) else None
        if not d or not re.search(r"\d", str(d)):
            return None
        d = float(d)
        return {"ess": f"{'Oui, aller et retour' if km >= d * 2.2 else 'Oui, mais pas le retour' if km >= d * 1.15 else 'Non, pas assez'}", "infos": [f"{str(r.get('lieu') or maj(ou))} : {nb(d, 0)} km", f"{nb(km, 0)} km d'autonomie, {nb(b, 0)} %" if b is not None else ""]}

    PIECES_AUTO = {"Brake fluid": "liquide de frein", "Vehicle check": "contrôle du véhicule", "Gas pressure springs for bonnet": "vérins du capot", "Engine oil": "vidange", "Vehicle inspection": "contrôle technique", "Front brake": "freins avant", "Rear brake": "freins arrière"}

    def d_entretien(self, t, z):
        L = []
        for x in self.a("auto_entretien", "items") or []:
            y = re.match(r"(\d{4})-(\d{2})", str(x.get("date") or ""))
            if y:
                L.append((int(y[1]), int(y[2]), self.PIECES_AUTO.get(x.get("title"), str(x.get("title") or ""))))
        L.sort()
        if not L:
            return None
        a, m, _ = L[0]
        n = (a - self.n.year) * 12 + m - self.n.month
        return {"ess": f"En {MOIS[m - 1]} {a}", "infos": [maj(liste([p for x, y, p in L if (x, y) == (a, m)])), f"Dans {n // 12} an{'s' if n >= 24 else ''}" + (f" et {n % 12} mois" if n % 12 else "") if n >= 12 else f"Dans {n} mois", "D'après la voiture"]}

    def d_alertes_auto(self, t, z):
        k = self.f("auto_alertes")
        L = [str(x.get("text") or x.get("title") or "") for x in self.a("auto_alertes", "items") or []]
        return {"ess": f"{pl(int(k), 'alerte')} sur la voiture" if k else "Aucune alerte sur la voiture", "infos": [x[:60] for x in L[:2]] + ([] if k else [self._pneus()])} if k is not None else None

    def _pneus(self):
        P = [(self.f(a), self.f(c)) for _, a, c in self.t.get("pneus") or []]
        P = [(a, c) for a, c in P if a and c]
        return "Les 4 pneus sont bons" if len(P) == 4 and all(a >= c - 10 for a, c in P) else ""

    def d_portes_auto(self, t, z):
        p = self.s("auto_portes")
        if not p:
            return None
        ok = p in ("secured", "locked", "selective_locked")
        return {"ess": "Oui, la voiture est verrouillée" if ok else "La voiture n'est pas verrouillée", "infos": ["Portes et fenêtres fermées" if p == "secured" else "", "Elle est à la maison" if self.s("auto_lieu") == "home" else "Elle est sortie" if self.s("auto_lieu") else ""]}

    def d_sante_auto(self, t, z):
        v = self.f("auto_sante")
        return {"ess": f"{nb(v)} kWh de capacité", "infos": ["Mesuré par la voiture"]} if v else None

    def d_a_heure(self, t, z):
        h = int(next(x for x in z.groups() if x))
        if h > 23:
            return None
        d = self.n.replace(hour=h, minute=0, second=0, microsecond=0) + (J if "demain" in t or h <= self.n.hour else 0 * J)
        x = next((y for a, y in self.heures(d, d + dt.timedelta(hours=1))), None)
        if not x:
            return None
        p = x.get("precipitation") or 0
        return {"ess": f"{nb(x.get('temperature') or 0)}° à {h} h" + (" demain" if d.date() > self.n.date() else ""), "infos": [maj(self.TEMPS.get(x.get("condition"), "")), f"{nb(p)} mm de pluie" if p >= 0.1 else "Pas de pluie", f"{nb(self.f('dehors'))}° en ce moment" if self.f("dehors") is not None else ""]}

    def _q(self, t, s="meteo"):
        m = next((n for n, r in savoir.MOMENTS if r.search(t)), "")
        return {"texte": t, "moment": m, "moments": [m] if m else [], "marques": set(), "lieux": [], "sujets": [s], "gens": [], "volets": [], "robots": [], "pieces": []}

    def d_beau(self, t, z):
        q = self._q(t)
        return self.m_meteo(q) if q["moment"] != "weekend" else self.r_meteo(q)

    def d_gratter(self, t, z):
        k = 0 if "ce matin" in t else 1
        a = self.n.replace(hour=5, minute=0, second=0, microsecond=0) + k * J
        T = [(y["temperature"], d) for d, y in self.heures(a, a + dt.timedelta(hours=4)) if y.get("temperature") is not None]
        if not T:
            return None
        v, d = min(T)
        hum = any(y.get("condition") == "fog" for _, y in self.heures(a, a + dt.timedelta(hours=4)))
        return {"ess": "Oui, prévois de gratter" if v <= 0 else "Peut-être, ce sera limite" if v <= 2 else "Non, il ne gèlera pas", "infos": [f"{nb(v)}° au plus froid, vers {d.hour} h", "Avec du brouillard" if hum else ""]}

    def d_uv(self, t, z):
        v = self.f("uv")
        return {"ess": f"UV {nb(v, 0)}, " + ("faible" if v <= 2 else "modéré" if v <= 5 else "élevé" if v <= 7 else "très élevé"), "infos": ["Pas besoin de crème" if v <= 2 else "Crème et chapeau à midi"]} if v is not None else None

    def d_nuit_tombe(self, t, z):
        c = self.q(self.a("soleil", "next_setting"))
        if not c:
            return None
        n = c + dt.timedelta(minutes=33)
        return {"ess": f"Vers {n:%H:%M}" + ("" if n.date() == self.n.date() else " demain"), "infos": [f"Coucher du soleil à {c:%H:%M}"] + self._volets_suite()}

    def d_dehors_dedans(self, t, z):
        L = self.t.get("lieux") or []
        a, b = self.f(L[0][2]), self.f("dehors")
        if a is None or b is None:
            return None
        h = self.f(L[0][3])
        if re.search(r"aerer|fenetres", t):
            ok = b >= 12
            return {"ess": "Oui, dix minutes suffisent" if h is not None and h > 60 or "aerer" in t and (h or 0) >= 55 else "Oui, il fait bon dehors" if ok else "Quelques minutes, il fait froid", "infos": [f"{nb(b)}° dehors, {nb(a)}° {L[0][0]}", f"{nb(h, 0)} % d'humidité {L[0][0]}" if h is not None else ""]}
        return {"ess": f"Non, {nb(abs(a - b))}° de moins dehors" if b < a else f"Oui, {nb(b - a)}° de plus dehors", "infos": [f"{nb(b)}° dehors", f"{nb(a)}° {L[0][0]}"]}

    def d_ecart(self, t, z):
        L = self.t.get("lieux") or []
        a, _ = savoir._trouver_lieux("a " + z[1], self.t)
        b, _ = savoir._trouver_lieux("a " + z[2], self.t)
        if not a or not b:
            return None
        x, y = self.f(L[a[0]][2]), self.f(L[b[0]][2])
        return {"ess": f"{nb(abs(x - y))}° d'écart", "infos": [f"{nb(x)}° {L[a[0]][0]}", f"{nb(y)}° {L[b[0]][0]}"]} if x is not None and y is not None else None

    def d_mode(self, t, z):
        nuit = self.s("ferme") == "on"
        x = self.m_cameras({"texte": "mode", "moment": "", "marques": set()})
        if re.search(r"mode nuit|mode jour", t):
            ok = nuit == ("nuit" in t)
            return {"ess": ("Oui, " if ok else "Non, ") + ("mode nuit" if nuit else "mode jour") + " " + self.depuis(self.dep("ferme")), "infos": [x["ess"]]}
        return {"ess": x["ess"], "infos": [f"La maison est en mode {'nuit' if nuit else 'jour'}", *[i for i in x["infos"] if i][:2]]}

    def d_lever(self, t, z):
        cou = re.search(r"couche|endorm", t)
        S = self.segs("ferme", ("on",), self.n - 2 * J, self.n)
        if not S:
            return None
        a, b, _ = S[-1]
        en = (self.n - b).total_seconds() < 90
        return {"ess": f"Mode nuit {self.le(a)}" if cou else f"Mode jour {self.le(b)}" if not en else "La maison est encore en mode nuit", "infos": [f"Mode jour {self.le(b)}" if cou and not en else f"Mode nuit {self.le(a)}", "C'est l'heure de la maison, pas la vôtre"]}

    def d_maj(self, t, z):
        a = (self.E.get("sensor.skynet_cerveau_majs") or {}).get("attributes") or {}
        if "pretes" in a:  # 0.84.0 : celles qui ont 7 jours, et la date des autres
            return majs.phrase(a, self.n)
        L = [re.sub(r"\s*(?:Mise à jour|Update|Micrologiciel|Firmware)\s*$", "", str((x.get("attributes") or {}).get("friendly_name") or e), flags=re.I) for e, x in self.E.items() if e.startswith("update.") and x.get("state") == "on"]
        return {"ess": f"{pl(len(L), 'mise')} à jour en attente" if L else "Tout est à jour", "infos": [x[:38] for x in L[:3]] + (["Elles se font dans Home Assistant"] if L else [])}

    def d_muets(self, t, z):
        L = []
        for n, e in [(x[1], x[3]) for x in self.t.get("volets") or []] + [(x[1], x[3]) for x in self.t.get("robots") or []] + [(re.sub(r"^(?:au|à la|dans la|dans|de) ", "sonde ", x[0]), x[2]) for x in self.t.get("lieux") or []] + [(n, e) for n, e in self.t.get("detecteurs") or []] + [("imprimante", "imprimante"), ("lave-linge", "linge"), ("four", "four"), ("sapin", "sapin")]:
            if self.s(e) is None:
                L.append(n)
        return {"ess": f"{pl(len(L), 'appareil')} ne répond{'ent' if len(L) > 1 else ''} pas" if L else "Tout répond", "infos": [maj(x) for x in L[:3]] + ([] if L else ["Volets, robots, sondes et détecteurs"])}

    def d_connectes(self, t, z):
        L = [self.f(e) for e in self.t.get("clients_wifi") or [] if self.f(e) is not None]
        return {"ess": f"{int(sum(L))} appareils sur le Wi-Fi", "infos": [f"{int(max(L))} sur la borne la plus chargée" if len(L) > 1 else ""]} if L else None

    def d_cout_skynet(self, t, z):
        d = self.a("carnet_cerveau", "depense") or {}
        c, jour, tot = self.a("carnet_cerveau", "credit_eur"), d.get("aujourdhui_eur"), d.get("total_eur")
        if jour is None:
            return None
        reste = f"Il reste environ {nb(c - tot, 0)} € de crédit" if isinstance(c, (int, float)) and isinstance(tot, (int, float)) else ""
        k = next((x.get("appels") for x in d.get("par_tache") or [] if x.get("tache") == "questions"), 0)
        q = f"{pl(k, 'question')} posée{'s' if k > 1 else ''} à Claude" if k else "Aucune question posée à Claude"
        if "credit" in t and reste:
            return {"ess": reste, "infos": [f"{nb(jour, 2)} € aujourd'hui", f"{nb(tot, 0)} € depuis le début"]}
        return {"ess": f"{nb(jour, 2)} € aujourd'hui", "infos": [q, f"{nb(tot, 0)} € depuis le début" if tot else "", reste]}

    def d_drive_total(self, t, z):
        e = self.id("drive_commandes")
        L = []
        for i in ((self.ha.lire("todo", "get_items", {"entity_id": e, "status": ["needs_action"]}) or {}).get(e) or {}).get("items") or []:
            d = str(i.get("description") or "")
            a, b, n = re.search(r'"total":\s*"([\d\s,.]+)', d), re.search(r'"retrait":\s*"(\d\d)/(\d\d)/(\d{4})', d), re.search(r"(\d+) produits", d)
            if a and b:
                L.append((dt.date(int(b[3]), int(b[2]), int(b[1])), float(a[1].replace(" ", "").replace(",", ".")), int(n[1]) if n else 0))
        L.sort()
        if not L:
            return None
        d, v, n = L[-1]
        M = [x for x in L if (x[0].year, x[0].month) == (self.n.year, self.n.month)]
        x = dt.datetime.combine(d, dt.time(10), self.tz)
        if re.search(r"depense|mois", t):
            return {"ess": f"{nb(sum(y[1] for y in M), 2)} € de Drive ce mois-ci", "infos": [f"{pl(len(M), 'commande')}, {nb(sum(y[1] for y in M) / len(M), 0)} € en moyenne", f"La dernière : {nb(v, 2)} €", "Sans Biocoop"]} if M else None
        return {"ess": f"{nb(v, 2)} €", "infos": [(f"{n} produits, " if n else "") + ("à retirer " if d >= self.n.date() else "retiré ") + self.jour(x), f"{nb(sum(y[1] for y in M), 2)} € de Drive ce mois-ci" if len(M) > 1 else ""]}

    def d_animal(self, t, z):
        ani = re.search(r"chat|chien|anim", z[1])
        E = [e for e in self.t.get("cameras_animal" if ani else "cameras_vehicule") or []]
        if not E:
            return None
        m = next((x for x, r in (("nuit", "nuit"), ("hier", "hier"), ("matin", "matin")) if r in t), "auj")
        f = self.fenetre(m)
        P = []
        for n, e in E:
            P += [(a, n) for a, _, _ in self.segs(e, ("on",), f[0], f[1], 120)]
        P.sort()
        quoi = "animal" if ani else "voiture"
        return {"ess": f"Oui, {'un animal' if ani else 'une voiture'} {self.le(P[-1][0])}" if P else f"Aucun{'e' if not ani else ''} {quoi} {f[2]}", "infos": [maj(P[-1][1]) if P else "", f"{len(P)} fois {f[2]}" if len(P) > 1 else ""]}

    def d_surface(self, t, z):
        m = next((x for x, r in (("hier", "hier"), ("mois", "mois"), ("semaine", "semaine")) if r in t), "auj")
        X = [(self.compteur(c, m), n) for c, n in (("m2_rdc", "en bas"), ("m2_1er", "à l'étage"))]
        X = [(x["v"], n, x["dit"]) for x, n in X if x]
        return {"ess": f"{nb(sum(v for v, _, _ in X), 0)} m² {X[0][2]}", "infos": [f"{nb(v, 0)} m² {n}" for v, n, _ in X if v]} if X else None

    def d_robot_quand(self, t, z):
        p = self._robots_prevus()
        D = [self._dernier(i) for i in range(2)]
        D = [d for d in D if d]
        d = max(D, key=lambda x: x[1] or x[0]) if D else None
        return {"ess": p[0].replace("Prochain : ", "À ") if p else "Rien de prévu d'ici demain", "infos": [f"Dernier passage {self.le(d[1] or d[0])}" if d else ""]}

    def d_robot_entretien(self, t, z):
        return self.r_robots(dict(self._q("entretien robots", "robots"), texte="entretien changer filtres"))

    def d_comparer(self, t, z):
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        if "mois" in t:
            n = self.n.day - 1
            f = self.calendrier("moisder")
            a = sum(d.get((self.n.date() - dt.timedelta(days=i)).isoformat(), {}).get("kwh") or 0 for i in range(1, n + 1))
            x = self.compteur("linky", f=(f[0], f[0] + n * J, ""))
            if not n or not x or x["court"] or not a:
                return None
            b, dit = x["v"], f"du 1er au {n} {MOIS[f[0].month - 1]}"
            ici = f"{nb(a, 0)} kWh depuis le 1er"
        elif re.search(r"\bhier\b|habitude", t):
            k, h = self.f("kwh_jour"), self.habitude(self.n.hour)
            if k is None or not h:
                return None
            return {"ess": self.comparer(k, h, 0.08) if abs(k / h - 1) >= 0.08 else "Non, comme d'habitude", "infos": [f"{nb(k)} kWh depuis minuit", f"{nb(h)} kWh d'habitude à cette heure"]}
        else:
            A = [d.get((self.n.date() - dt.timedelta(days=i)).isoformat(), {}).get("kwh") for i in range(1, 15)]
            if None in A or len(A) < 14:
                return None
            a, b, dit, ici = sum(A[:7]), sum(A[7:]), "les 7 jours d'avant", f"{nb(sum(A[:7]), 0)} kWh sur 7 jours"
        e = (a / b - 1) * 100
        return {"ess": f"{nb(abs(e), 0)} % de {'plus' if e > 0 else 'moins'}" if abs(e) >= 2 else "Pareil, à peu près", "infos": [ici, f"{nb(b, 0)} kWh {dit}"]}

    def d_record(self, t, z):
        d = (self._lire_json("jours.json", {}) if self._lire_json else {}) or {}
        L = sorted(((v["kwh"], j) for j, v in d.items() if v.get("kwh")), reverse=True)
        if not L:
            return None
        x = lambda j: dt.datetime.combine(dt.date.fromisoformat(j), dt.time(12), self.tz)
        return {"ess": f"{maj(self.jour(x(L[0][1])))}, {nb(L[0][0])} kWh", "infos": [f"Puis {self.jour(x(L[1][1]))}, {nb(L[1][0])} kWh" if len(L) > 1 else "", f"Le plus bas : {self.jour(x(L[-1][1]))}, {nb(L[-1][0])}", self.compte_depuis(x(min(d)))]}

    def d_ferie(self, t, z):
        import seul
        d = self.n.date() + (dt.timedelta(days=1) if "demain" in t else dt.timedelta(0))
        F = sorted(x for a in (d.year, d.year + 1) for x in seul.feries(a) if x > self.n.date())
        dit = lambda x: f"{JOURS[x.weekday()]} {'1er' if x.day == 1 else x.day} {MOIS[x.month - 1]}"
        if "prochain" in t:
            return {"ess": maj(dit(F[0])), "infos": [f"Dans {(F[0] - self.n.date()).days} jours"]}
        ok = d in seul.feries(d.year)
        return {"ess": f"{'Oui' if ok else 'Non'}, {'demain est' if 'demain' in t else 'aujourd’hui est'} {'férié' if ok else 'un ' + JOURS[d.weekday()] + ' normal'}".replace("’", "'"), "infos": [f"Le prochain : {dit(F[0] if not ok else next(x for x in F if x > d))}"]}

    def d_batterie_moi(self, t, z):
        tel, mon = self.t.get("mon_telephone") or [], self.t.get("ma_montre") or []
        v = self.a(tel[0], tel[1]) if len(tel) == 2 else self.f(tel[0]) if tel else None
        w = self.f(mon[0]) if mon else None
        v = float(v) if isinstance(v, (int, float)) or str(v or "").replace(".", "").isdigit() else None
        if "montre" in t or "watch" in t:
            return {"ess": f"Ta montre est à {nb(w, 0)} %", "infos": [f"Ton iPhone à {nb(v, 0)} %" if v is not None else ""]} if w is not None else None
        return {"ess": f"Ton iPhone est à {nb(v, 0)} %", "infos": [f"Ta montre à {nb(w, 0)} %" if w is not None else ""]} if v is not None else {"ess": "Ton iPhone ne me le dit pas", "infos": ["Il l'envoie quand l'app est ouverte"]}

    def d_sonos(self, t, z):
        v = self.f("sonos_batterie")
        return {"ess": f"La Sonos 2 est à {nb(v, 0)} %", "infos": []} if v is not None else {"ess": "La Sonos 2 ne répond pas", "infos": ["Elle est éteinte ou déchargée"]}

    def d_cave(self, t, z):
        L = self.t.get("lieux") or []
        i = next((k for k, x in enumerate(L) if "cave" in x[1]), None)
        v = self.f(L[i][2]) if i is not None else None
        if v is None:
            return None
        return {"ess": ("Oui, " if 10 <= v <= 15 else "Un peu chaude, " if v > 15 else "Un peu froide, ") + f"{nb(v)}°", "infos": ["L'idéal est entre 10 et 15°", f"{nb(self.f(L[i][3]), 0)} % d'humidité" if self.f(L[i][3]) is not None else ""]}

    def d_musique_ici(self, t, z):
        return self.r_musique(dict(self._q("morceau en cours", "musique")))

    def d_tele_quoi(self, t, z):
        on = self.s("tele") == "on"
        a = self.s("tele_appli") if self.t["e"].get("tele_appli") else None
        return {"ess": f"{a}" if on and a else "La télé est éteinte" if not on else "Je ne vois pas ce qui passe", "infos": [maj(("allumée " if on else "éteinte ") + self.depuis(self.dep("tele")))]}

    def d_extreme(self, t, z):
        L = self.t.get("lieux") or []
        a, _ = savoir._trouver_lieux(z[1], self.t)
        q = dict(self._q(t, "temperature"), lieux=a[:1] or [0], marques={"max" if "max" in t else "min"})
        return self.m_temperature(q)

    def d_chambre(self, t, z):
        L = self.t.get("lieux") or []
        n = next(x for x in z.groups() if x)
        G = next((idx for mots, idx in self.t.get("groupes") or [] if re.search(r"\b(?:" + mots + r")\b", n)), None) or savoir._trouver_lieux("chambre de " + n, self.t)[0]
        V = [(self.f(L[i][2]), i) for i in G if self.f(L[i][2]) is not None]
        if not V:
            return None
        v, i = min(V)
        froid = "froid" in t
        ok = v < 18 if froid else max(V)[0] > 21
        return {"ess": f"{'Oui' if ok else 'Non'}, {nb(v)}° {L[i][0]}", "infos": [f"{nb(x)}° {L[k][0]}" for x, k in V if k != i] + ["Pour dormir, 17 à 19° suffisent", maj(self._dedans())]}

    def d_fera(self, t, z):
        q = self._q(t)
        x = self.m_meteo(q)
        if x and not re.search(r"matin|soir", z[1]):  # la température d'abord : c'est la question
            i = next((y for y in x["infos"] if y.startswith("De ")), "")
            return {"ess": i.partition(",")[0] or x["ess"], "infos": [x["ess"]] + [y for y in x["infos"] if y and y != i]}
        if "soir" in z[1]:
            a = self.n.replace(hour=18, minute=0, second=0, microsecond=0)
            T = [y["temperature"] for _, y in self.heures(max(a, self.n - dt.timedelta(minutes=50)), a + dt.timedelta(hours=5)) if y.get("temperature") is not None]
            return {"ess": f"De {nb(min(T), 0)} à {nb(max(T), 0)}° ce soir", "infos": [f"{nb(self.f('dehors'))}° en ce moment" if self.f("dehors") is not None else ""]} if T else None
        return x

    def d_pourquoi(self, t, z):
        import seul
        k = next(x for x in z.groups() if x)
        if t.startswith("pourquoi") and k not in ("chauffage", "clim"):  # 0.57.3 : dire l'état n'est pas dire la cause : Claude cherche
            return None
        if k.startswith("volet"):
            return self.m_volets(dict(self._q("qui a volets", "volets")))
        if k in ("chauffage", "clim"):
            x = seul.repondre(self, "pourquoi le chauffage est coupe" if re.search(r"coup|eteint|arret", t) else "pourquoi le chauffage tourne") if t.startswith("pourquoi") else None
            return x if x and x.get("ess") else self.m_chauffage(dict(self._q("qui a chauffage", "chauffage")))
        if k.startswith(("robot", "aspi")):
            R = [r for r in (self.t.get("robots") or [])[:2]]
            r = next((r for r in R if self.s(r[3]) == "cleaning"), None) or max(R, key=lambda y: self.dep(y[3]) or self.n - 9 * J)
            a = self._robot(R.index(r))
            return self.cause(r[3], "robot", a[0], "Bouton, app ou voix", f"robot:{r[0]}:" if a[2] else "")
        role = {"tele": "tele", "sapin": "sapin"}[k]
        on = self.s(role) == "on"
        return self.cause(role, k, ("La télé est " if k == "tele" else "Le sapin est ") + (("allumée " if k == "tele" else "allumé ") if on else ("éteinte " if k == "tele" else "éteint ")) + self.depuis(self.dep(role)), "Télécommande, bouton ou voix")

    def d_ferme(self, t, z):
        o, p = self._ouverts(), self.s("auto_portes")
        ok = p in ("secured", "locked", "selective_locked")
        return {"ess": "Les volets sont tous fermés" if not o else "Tous les volets sont ouverts" if len(o) == len(self.t.get("volets") or []) else f"{pl(len(o), 'volet')} encore ouvert{'s' if len(o) > 1 else ''}",
                "infos": [maj(liste([v[1] for v in o[:4]])) if o and len(o) < 5 else "", ("La voiture est verrouillée" if ok else "La voiture n'est pas verrouillée") if p else "", "Je n'ai pas de capteur sur les portes"], "l": "volet:tout:"}

    def d_tambour(self, t, z):
        return self.m_linge(dict(self._q("tambour", "linge")))

    def d_robot_bruit(self, t, z):
        L = [r for r in self.t.get("robots") or [] if self.s(r[3]) == "cleaning"]
        return {"ess": "Je ne règle pas son bruit", "infos": ["Je peux le mettre en pause, ou l'arrêter" if L else "Aucun robot ne tourne en ce moment"], "choix": ["Mets le robot en pause", "Arrête les robots"] if L else []}

    def d_moi(self, t, z):
        G = self.t.get("personnes") or []
        if "rentre" in t:
            f = self.fenetre("hier" if "hier" in t else "auj")
            S = [a for a, _, _ in self.segs(G[0][0], ("home",), f[0], f[1], 60) if a > f[0]]
            P = [b for _, b, _ in self.segs(G[0][0], ("home",), f[0], f[1], 60) if b < f[1]]
            return {"ess": f"À {S[-1]:%H:%M} {f[2]}" if S else f"Je n'ai pas vu de retour {f[2]}", "infos": [f"Parti à {P[0]:%H:%M}" if P else ""]}
        e = (self.E.get(G[0][0]) or {}).get("state")
        return {"ess": "Tu es à la maison" if e == "home" else "Tu n'es pas à la maison", "infos": [maj(self.depuis(self.dep(G[0][0])))]}
