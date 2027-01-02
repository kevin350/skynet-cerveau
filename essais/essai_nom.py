"""0.78.0 : SkyOS et Skynet sont le même nom, écrits, dits ou déjà notés."""
import os, re, sys, glob
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skynet_cerveau", "cerveau"))
import savoir, agenda, demandes_rappels, liens, ecran, main, oral, maison
R = []
def ok(n, v, d=""):
    print("  bon " if v else "  RATÉ", n, "" if v else d)
    if not v: R.append(n)
NOMS = ["SkyOS", "Sky OS", "sky os", "SkyOs", "Skyos", "ski OS", "Skios"]
for f in (savoir.plat, agenda.plat, demandes_rappels.plat):
    ok("la phrase est la même avec chaque nom (" + f.__module__ + ")", all(f(n + " il fait combien dehors") == f("Skynet il fait combien dehors") for n in NOMS), [f(n) for n in NOMS])
ok("« kiosque », « dos » et « disque os » ne bougent pas", [savoir.plat(x) for x in ("kiosque", "sky ostende", "un os")] == ["kiosque", "sky ostende", "un os"], [savoir.plat(x) for x in ("kiosque", "sky ostende", "un os")])
for q in ("rappelle-moi de sortir le pain à 18h", "ferme les volets", "tu peux ajouter du lait"):
    v = {n: main._SIMPLE_PREFIXE.sub("", (n + ", " + q).lower()) for n in NOMS + ["Skynet"]}
    ok("le nom du début s'enlève : " + q, len(set(v.values())) == 1, v)
ok("ce qui est déjà noté reste reconnu", all(liens.AUTO.search(p + " par " + n + ".") for p in ("Posé", "Proposé", "Lié") for n in ("Skynet", "SkyOS")))
S = []
for f in glob.glob(os.path.join(os.path.dirname(main.__file__), "**", "*.py"), recursive=True):
    for i, l in enumerate(open(f), 1):
        if re.search(r"\bSkynet\b", l) and not re.search(r"Skynet\|SkyOS|avant : Skynet|31/12/2026 : Skynet|Skynet-maison|\"SkyOS\", \"Skynet\"", l): S.append(f"{os.path.basename(f)}:{i}")
ok("l'ancien nom n'est plus écrit nulle part ailleurs", not S, S)
print("", len(R), "raté(s)", R or "")
sys.exit(bool(R))
