"""Quand en parler, et par où. Skynet prépare dès qu'il sait ; ici, on décide seulement du moment.

- une tuile toujours : rien n'est jeté ;
- la veille de l'échéance, la tuile change de couleur, passe devant et se nomme par l'échéance ; une notification à l'heure calme, une seule, groupée ;
- la dernière heure, une notification dans tous les cas, et l'enceinte s'il est à la maison ;
- au bout, rien n'est fait à sa place.
Les règles tiennent dans les données (« montrer », « avant ») : aucun cas particulier ici."""
import datetime as dt

from .sujet import JL

CALME = dt.time(19, 30)      # les enfants sont couchés
VEILLE, DERNIERE = dt.timedelta(days=1), dt.timedelta(hours=1)
A_LUI = ("prete", "question")


def lire(s, b):
    try:
        d = dt.datetime.fromisoformat(str(s))
    except (TypeError, ValueError):
        return None
    return b.local(d if len(str(s)) > 10 else d.replace(hour=CALME.hour, minute=CALME.minute))


def echeance(d, n):
    j = (d.date() - n.date()).days
    return f"{'aujourd hui' if j == 0 else 'demain' if j == 1 else JL[d.weekday()]}{f' avant {d:%H:%M}' if j == 0 else ''}".replace("aujourd hui", "aujourd'hui")


class Moment:
    def __init__(self, base, sujets):
        self.b, self.s = base, sujets

    def attentes(self):
        """Ce qui attend un mot de lui : chaque chose avec son sujet, le moment de la montrer et sa limite."""
        for c in self.b.choses(A_LUI):
            if c["plus"].get("choisi") or c["plus"].get("vu") and c["plus"]["vu"] >= (c["maj"] or ""):
                continue
            t = self.s.tete(c["id"])
            t = t if t and t["id"] != c["id"] else None
            avant = lire(c["fin"], self.b)
            if not avant and c["sorte"] == "prete" and t and t["sorte"] == "evenement" and len(t["debut"] or "") > 10:  # prêt pour une date : après, ça ne sert plus
                avant = lire(t["debut"], self.b)
            yield c, t, lire(c["debut"], self.b), avant

    def tuiles(self, maison=True):
        """→ [{sujet, chose, genre, titre, dit, notifier, enceinte}], la plus pressée d'abord. Une tuile par sujet."""
        n, L = self.b.horloge(), {}
        for c, t, montrer, avant in self.attentes():
            if avant and avant < n:
                continue  # l'échéance est passée : ce n'est plus une question, le sujet garde la trace
            if montrer and montrer > n and not (avant and avant - n <= VEILLE):
                continue
            if c["sorte"] == "question" and not avant and not montrer:
                continue  # une question sans date vit dans le sujet ; elle ne vient pas le chercher
            urgent = bool(avant and (avant - n <= VEILLE or avant.date() == n.date() + VEILLE and n.time() >= dt.time(8)))
            fin = bool(avant and avant - n <= DERNIERE)
            nom = (t or c)["titre"]
            x = {"sujet": (t or c)["id"], "chose": c["id"], "genre": "urgent" if urgent else "normal", "titre": f"{nom} : {echeance(avant, n)}" if urgent else nom, "dit": c["plus"].get("question") or c["titre"], "avant": avant and avant.isoformat(timespec="minutes"),
                 "notifier": fin or urgent and n.time() >= CALME, "enceinte": fin and maison}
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
