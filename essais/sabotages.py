"""L'épreuve vaut-elle quelque chose ? On abîme le socle ou la porte exprès, une chose à la fois : chaque sabotage doit être repéré."""
import sys

import epreuve
import fausse_maison
from socle import listes, lots, sources

FH, L, C, P, R = fausse_maison.FausseHA, lots.Lots, sources.Courses, sources.Porteur, sources.Rappels
_verif, _diff, _une, _porte, _envers, _dire, _ranger, _aj, _el, _oui = listes.verifier, listes.difference, FH._une, FH.porte, L._envers, L.dire, C._ranger, C.p_ajouter, P.element, L.oui


def tout_fait(ops, avant, relu, deja=()):
    return {n: ("fait", "", r[2]) for n, r in _verif(ops, avant, relu, deja).items()}


def porte_sans_memoire(self, lot, e, automatique=False):
    self.L["todo.skynet_lots"] = [i for i in self.L["todo.skynet_lots"] if i["summary"] != lot]
    return _porte(self, lot, e, automatique)


def porte_aveugle(self, o, num):
    i = self.trouver(o["l"], o.get("u")) if o["v"] != "texte" else None
    return _une(self, dict(o, si=listes.empreinte(i)) if i else o, num)


def ranger_tout(self, E, titre, ou):
    if ou in ("B", "D"):
        E.ecrire_texte(sources.MAGASIN_TEXTE, (E.textes.get(sources.MAGASIN_TEXTE) or "") + f"|{titre}={ou}" * 3)
    return ""


def ajoute_sans_regarder(self, E, g, c):
    return {"uid": E.ajouter(self.listes[0], g["titre"].strip()[:40], self.ecrire_detail(self._voulu(g)))["uid"]}


def ecrase(self, E, g, porteur, idn):
    l, i, d = self._corps(E, porteur)
    d["li"] = []
    E.changer(l, i, description=sources.ecrire(d))
    return _el(self, E, g, porteur, idn)


def ecrit_avant(self, id):
    self.maison.ha.ajouter("todo.maison", "Trop tôt")
    return _pp(self, id)


_pp = L.pour_la_porte
SABOTAGES = {
    "dit toujours que tout est fait": (listes, "verifier", tout_fait),
    "ne dit jamais ce qui manque": (L, "dire", lambda s, i: "Fait, vérifié."),
    "la porte accepte deux appuis": (FH, "porte", porte_sans_memoire),
    "la porte écrase une ligne changée": (FH, "_une", porte_aveugle),
    "annuler oublie de défaire": (L, "_envers", lambda s, l, r: _envers(s, l, r)[1:]),
    "les onglets débordent": (C, "_ranger", ranger_tout),
    "ajoute sans regarder la liste": (C, "p_ajouter", ajoute_sans_regarder),
    "un élément efface les autres": (P, "element", ecrase),
    "écrit en plus de ce qui est prévu": (L, "pour_la_porte", ecrit_avant),
    "le Oui n'est pas gardé": (L, "oui", lambda s, i, e: True),
}

if __name__ == "__main__":
    n, rate = int(sys.argv[1]) if len(sys.argv) > 1 else 160, 0
    PANNES = ("aucune", "autre_avant", "rate", "rate_toujours", "coupe", "pendant", "double")
    for nom, (o, a, f) in SABOTAGES.items():
        vieux = getattr(o, a)
        setattr(o, a, f)
        vu, ex = 0, ""
        for g in range(n):
            try:
                X = epreuve.une(g, PANNES[g % len(PANNES)])[1]
            except Exception as e:
                X = [f"{type(e).__name__}"]
            if X:
                vu += 1
                ex = ex or X[0]
        setattr(o, a, vieux)
        rate += not vu
        print("repéré " if vu else "RATÉ   ", f"{vu:4d}/{n}", nom, "|", ex[:90])
    sys.exit(bool(rate))
