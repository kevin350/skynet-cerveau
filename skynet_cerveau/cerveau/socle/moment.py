"""Quand en parler, et par où. Skynet prépare dès qu'il sait ; ici, on décide seulement du moment.

- une tuile toujours : rien n'est jeté ;
- la veille de l'échéance, la tuile change de couleur, passe devant et se nomme par l'échéance ; une notification à l'heure calme, une seule, groupée ;
- la dernière heure, une notification dans tous les cas, et l'enceinte s'il est à la maison ;
- au bout, rien n'est fait à sa place ;
- un jour de travail, ce qui n'est que pour le lendemain reste discret jusqu'à 18:00 ;
- l'heure d'un rappel n'est pas une limite : c'est lui qui l'a choisie ;
- « Plus tard » range la tuile sans rien demander (« range » : quand il l'a dit) : elle ne revient que la veille de sa limite, ou s'il y a du neuf ;
- une question que Skynet a mise de côté en parlant ne revient pas en tuile dans la foulée : la veille du jour où ça presse, ou au rappel qu'il a demandé pour elle ;
- un moment qu'il a dit (« tard ») est tenu : rien ne revient avant, sauf la dernière heure avant la limite.
- les courses (une liste, les dîners) suivent sa journée de commande (0.70.0) : rien avant l'heure où il s'y met, orange ensuite, une seule notification le soir si rien n'est fait. Skynet prépare avant, sans le lui montrer.
Les règles tiennent dans les données (« montrer », « avant ») : aucun cas particulier ici."""
import datetime as dt

from .base import OUVERTS
from .sujet import JL

CALME = dt.time(19, 30)      # les enfants sont couchés
DEBUT, SOIR = dt.time(8), dt.time(18)  # ses heures de travail, au bureau comme en télétravail
VEILLE, DERNIERE = dt.timedelta(days=1), dt.timedelta(hours=1)
A_LUI = ("prete", "question")
COURSES = ("liste", "recettes")
AUJ = "aujourd'hui"


def lire(s, b):
    try:
        d = dt.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return b.local(d if len(str(s)) > 10 else d.replace(hour=CALME.hour, minute=CALME.minute))


def echeance(d, n):
    j = (d.date() - n.date()).days
    return f"{'aujourd hui' if j == 0 else 'demain' if j == 1 else JL[d.weekday()]}{f' avant {d:%H:%M}' if j == 0 else ''}".replace("aujourd hui", "aujourd'hui")


def veille(avant, n):
    return bool(avant and (avant - n <= VEILLE or avant.date() == n.date() + VEILLE and n.time() >= dt.time(8)))


class Moment:
    def __init__(self, base, sujets, tournee=None):
        self.b, self.s, self.tournee = base, sujets, tournee or (lambda: None)

    def journee(self, c, t, avant, T):
        """La journée de commande qui sert cette chose : (début, fin). None : elle n'en dépend pas. False : la commande est déjà partie."""
        g = c["plus"].get("genre") if c["sorte"] == "prete" else None
        if g not in COURSES or not T or not T.get("debut"):
            return None
        d, f, r = (self.b.local(dt.datetime.fromisoformat(T[k])) for k in ("debut", "limite", "retrait"))
        if g == "recettes":
            return (d, f) if avant else None
        k = 0
        if t and t["sorte"] == "evenement" and t["debut"]:
            e = dt.date.fromisoformat(t["debut"][:10])
            if e < r.date():
                return False if T.get("en_cours") and e >= dt.date.fromisoformat(T["en_cours"][:10]) else None
            k = (e - r.date()).days // 7
        if avant:  # prévue pour une commande plus proche : c'est celle-là
            z = max(0, round((avant.date() - d.date()).days / 7))
            k = min(k, z) if t and t["sorte"] == "evenement" else z
        return d + dt.timedelta(days=7 * k), f + dt.timedelta(days=7 * k)

    def reporte(self, p, montrer, J, n):
        """« Plus tard » pendant sa journée de commande : elle revient le soir même, ou à l'heure qu'il a dite."""
        soir = J[1].replace(hour=CALME.hour, minute=CALME.minute)
        r = lire(p.get("range"), self.b)
        if r and r >= J[0]:
            return r >= soir or n < soir
        return bool(p.get("tard") and montrer and montrer > n and not (montrer > J[1] and n >= soir))

    def presse(self, avant, n):
        """La veille, sauf pendant qu'il travaille : là, le lendemain attend le soir."""
        if not veille(avant, n):
            return False
        if avant.date() <= n.date() or not DEBUT <= n.time() < SOIR:
            return True
        try:
            ag = self.s.planning()
            return not (ag and ag.val(n.date().isoformat(), "K") in ("b", "t"))
        except Exception:
            return True

    def rappelee(self, c, t, avant):
        """Cette « limite » est l'heure d'un de ses rappels dans le même sujet."""
        q = avant.isoformat()[:16]
        return any(x["sorte"] in ("rappel", "routine") and str(x["debut"] or "")[:16] == q for x in ([t] + self.s.morceaux(t["id"]) if t else []))

    def dort(self, p, montrer, avant, n):
        """Il l'a rangée ou remise, ou ce n'est pas encore l'heure de la montrer."""
        if p.get("range"):  # rangée la veille même : elle a déjà été vue ce jour-là, il ne reste que la dernière heure
            r = lire(p["range"], self.b)
            return not avant or not (avant - n <= DERNIERE or self.presse(avant, n) and not (r and self.presse(avant, r)))
        if not montrer or montrer <= n:
            return False
        if p.get("tard") and avant:
            dite = lire(p["tard"], self.b) if isinstance(p["tard"], str) else None
            return not (avant - n <= DERNIERE or montrer > avant and self.presse(avant, n) and not (dite and self.presse(avant, dite)))
        return not (avant and avant - n <= VEILLE)

    def attentes(self):
        """Ce qui attend un mot de lui : chaque chose avec son sujet, le moment de la montrer et sa limite."""
        for c in self.b.choses(A_LUI):
            if c["plus"].get("choisi") or c["plus"].get("vu") and c["plus"]["vu"] >= (c["maj"] or ""):
                continue
            t = self.s.tete(c["id"])
            t = t if t and t["id"] != c["id"] else None
            if t and t["etat"] not in OUVERTS:  # 0.68.0 : le rappel est coché, ou le sujet fini : ce qui était prêt pour lui ne revient plus
                continue
            avant = lire(c["fin"], self.b)
            if avant and c["sorte"] == "prete" and self.rappelee(c, t, avant):
                avant = None
            if not avant and c["sorte"] == "prete" and t and t["sorte"] == "evenement" and len(t["debut"] or "") > 10:  # prêt pour une date : après, ça ne sert plus
                avant = lire(t["debut"], self.b)
            yield c, t, lire(c["debut"], self.b), avant

    def tuiles(self, maison=True):
        """→ [{sujet, chose, genre, titre, dit, notifier, enceinte}], la plus pressée d'abord. Une tuile par sujet."""
        n, L, D = self.b.horloge(), {}, self.tournee()
        for c, t, montrer, avant in self.attentes():
            J = self.journee(c, t, avant, D)
            if J is False:
                continue
            if J:
                avant = J[1]
            if avant and avant < n:
                continue  # l'échéance est passée : ce n'est plus une question, le sujet garde la trace
            if J:
                if n < J[0] and c["plus"]["genre"] == "liste" or self.reporte(c["plus"], montrer, J, n) or n < J[0] and c["plus"].get("range"):
                    continue
            elif self.dort(c["plus"], montrer, avant, n):
                continue
            if c["sorte"] == "question" and avant and not montrer and c["source"] == "base" and not veille(avant, n):
                continue  # 0.67.0 : mise de côté en parlant (« on verra plus tard », « rappelle-moi ») : elle attend la veille du jour où ça presse
            if c["sorte"] == "question" and not avant and not montrer:
                continue  # une question sans date vit dans le sujet ; elle ne vient pas le chercher
            urgent = n >= J[0] if J else self.presse(avant, n)
            fin = bool(avant and avant - n <= DERNIERE and not J)
            nom = (t or c)["titre"]
            x = {"sujet": (t or c)["id"], "chose": c["id"], "genre": "urgent" if urgent else "normal", "titre": f"{nom} : {AUJ if J else echeance(avant, n)}" if urgent else nom, "dit": c["plus"].get("question") or c["titre"], "avant": avant and avant.isoformat(timespec="minutes"),
                 "notifier": fin or urgent and n.time() >= CALME, "enceinte": fin and maison, "courses": bool(J)}
            k = x["sujet"]
            if k not in L or (x["genre"] == "urgent", -(avant or n + dt.timedelta(days=999)).timestamp()) > (L[k]["genre"] == "urgent", -(dt.datetime.fromisoformat(L[k]["avant"]) if L[k]["avant"] else n + dt.timedelta(days=999)).timestamp()):
                L[k] = dict(x, autres=L[k]["autres"] + 1 if k in L else 0)
            else:
                L[k]["autres"] += 1
        return sorted(L.values(), key=lambda x: (x["genre"] != "urgent", x["avant"] or "9"))

    def notification(self, maison=True):
        """Une seule, qui regroupe. None s'il n'y a rien à dire maintenant."""
        T = [x for x in self.tuiles(maison) if x["notifier"]]
        if not T:
            return None
        return {"titre": T[0]["titre"] if len(T) == 1 else f"{len(T)} choses à voir ce soir", "texte": T[0]["dit"] if len(T) == 1 else " ; ".join(x["titre"] for x in T[:4]), "enceinte": any(x["enceinte"] for x in T), "sujets": [x["sujet"] for x in T]}


__all__ = ["Moment"]
