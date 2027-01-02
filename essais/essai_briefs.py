"""0.82.0 — la vigilance dite par son nom, et la ligne SkyShield dans les quatre briefs. Monde inventé, sans maison ni Claude."""
import datetime as dt
import os
import sys
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo
sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skynet_cerveau", "cerveau")]
import matin  # noqa: E402
import savoir  # noqa: E402

Z, rates = ZoneInfo("Europe/Paris"), 0


def ok(t, v, x=""):
    global rates
    rates += not v
    print(("  ok  " if v else "  RATÉ "), t, "" if v else x)


def monde(vig=None, etat="actif", deg="49.7", phrase="", soucis=()):
    n = dt.datetime(2027, 1, 2, 7, 40, tzinfo=Z)
    S = NS(n=n, tz=Z, E={"v": {"attributes": vig or {}}}, id=lambda k: "v", soucis=lambda: list(soucis), s=lambda k: None, f=lambda k: None, t={}, d_muets=lambda *a: {"ess": "Tout répond"})
    for k in ("q", "depuis", "jour", "h", "le"):
        if hasattr(savoir.Savoir, k):
            setattr(S, k, getattr(savoir.Savoir, k).__get__(S))
    if etat:
        S.E[matin.SKYSHIELD] = {"state": etat, "last_changed": "2027-01-02T03:10:00+00:00", "attributes": {"phrase": phrase}}
    if deg:
        S.E[matin.PI4] = {"state": deg}
    return S


print("La vigilance")
v = lambda **k: matin._vigilance(monde({a.replace("_", "-"): b for a, b in k.items()}))  # noqa: E731
ok("rien en orange : pas de ligne", v(Vent="Jaune", Orages="Vert") is None)
x = v(Avalanches="Orange", Neige_verglas="Orange", Orages="Vert")
ok("laquelle, les avalanches en second", (x["t"], x["s"]) == ("Vigilance orange : neige-verglas", "Avalanches aussi en orange"), x)
ok("orange, et n'ouvre rien", x["or"] == 1 and "l" not in x)
ok("une seule", v(Orages="Orange") == {"t": "Vigilance orange : orages", "s": "", "or": 1})
x = v(Orages="Orange", Inondation="Rouge")
ok("le rouge d'abord", (x["t"], x["s"]) == ("Vigilance rouge : inondation", "Orages en orange"), x)
x = v(Orages="Orange", Inondation="Rouge", Vent="Rouge", Avalanches="Orange")
ok("les deux niveaux", (x["t"], x["s"]) == ("Vigilance rouge : inondation", "Vent aussi en rouge, orages et avalanches en orange"), x)
x = matin._manque(monde(soucis=["une vigilance météo", "le robot du bas a un souci"]))
ok("le reste garde sa ligne et Système", x["t"] == "Le robot du bas a un souci" and x["s"] == "" and x["l"] == "#systeme", x)
ok("la vigilance seule : plus de ligne fourre-tout", matin._manque(monde(soucis=["une vigilance météo"])) is None)

print("SkyShield")
g = matin._skyshield
ok("tout va bien", g(monde()) == {"t": "SkyShield veille", "s": "Tout est en place, Pi 4 à 50°", "l": "#systeme"}, g(monde()))
ok("température inconnue : pas de chiffre", g(monde(deg="unavailable"))["s"] == "Tout est en place")
x = g(monde(etat="muet"))
ok("muet, et depuis quand", x["t"] == "SkyShield ne répond plus" and x["s"] == "Depuis 04:10" and x["or"] == 1, x)
ok("module arrêté = pareil", g(monde(etat="unavailable"))["t"] == "SkyShield ne répond plus")
x = g(monde(etat="attention", phrase="Tout est coupé. Ton badge rouvre."))
ok("à regarder, avec sa phrase", x["s"].startswith("Tout est coupé") and x["or"] == 1, x)
ok("trop chaud à 65", g(monde(deg="65"))["t"] == "Pi 4 trop chaud, 65°" and g(monde(deg="64.9")).get("or") is None, g(monde(deg="65")))
ok("pas de capteur : pas de ligne", g(monde(etat=None)) is None)

print("Sa place dans les quatre briefs")
for k in ("_nuit", "_recharge", "_coupures", "_proche", "_chauffage", "_tourne", "_voiture", "_auto", "_volets", "_temperatures", "_meteo", "_conso", "_demain", "_mails", "_colis", "_livres", "_faits", "_retenu"):
    assert hasattr(matin, k), k
    setattr(matin, k, lambda *a, k=k, **b: {"t": k})
n = monde().n
B = {"matin": lambda S: matin.lignes(S, print), "midi": lambda S: matin.lignes_midi(S, print), "soir": lambda S: matin.lignes_soir(S, print), "retour": lambda S: matin.lignes_retour(S, n, n, print)}
for m, f in B.items():
    for etat, apres in (("actif", "temp"), ("muet", "vigilance" if m in ("matin", "midi") else "proche")):
        L = [x for x in f(monde({"Orages": "Orange"}, etat)) if x["b"] == "la"]
        K = [x["k"] for x in L]
        ok(f"{m}, {etat} : une seule ligne, après « {apres} »", K.count("skyshield") == 1 and K[K.index("skyshield") - 1] == apres and ("vigilance" in K) == (m in ("matin", "midi")), K)
print("\n", rates, "raté" + "s" * (rates > 1))
sys.exit(bool(rates))
