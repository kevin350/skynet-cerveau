"""0.81.0 : le Pi 4 et SkyShield, demandés à la maison."""
import datetime as dt, os, sys, zoneinfo
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skynet_cerveau", "cerveau"))
import savoir, mieux
R = []
def ok(n, v, d=""):
    print("  bon " if v else "  RATÉ", n, "" if v else d)
    if not v: R.append(n)
T = {"e": {"processeur": "sensor.p5", "memoire": "sensor.m", "disque": "sensor.d", "disque_libre": "sensor.l", "pi4": "sensor.p4", "skyshield": "sensor.sk"}, "lieux": [["au salon", "salon", "sensor.s", "sensor.h", "Salon"], ["dehors", "dehors", "sensor.x", "sensor.y", "Dehors"]]}
def dire(phrase, p4="48.2", sk="actif", ph="SkyShield veille. Tout est en place."):
    st = lambda v, **a: {"state": v, "attributes": a}
    M = mieux.Mieux.__new__(mieux.Mieux); M.t, M.tz = T, zoneinfo.ZoneInfo("Europe/Paris"); M._vu = {}
    M.n = dt.datetime(2027, 1, 2, 9, tzinfo=M.tz); M.E = {"sensor.p5": st("55"), "sensor.m": st("60"), "sensor.d": st("20"), "sensor.l": st("180"), "sensor.p4": st(p4), "sensor.sk": st(sk, phrase=ph), "sensor.s": st("21"), "sensor.x": st("3")}
    q = savoir.comprendre(phrase, T)
    if not q or "systeme" not in q["sujets"] or q.get("reste"): return f"PAS COMPRIS {q}"
    x = M.m_systeme(q) or M.r_systeme(q)
    return x["ess"] + " | " + " ".join(x.get("infos") or [x.get("sous") or ""])
for p in ("quelle est la température du pi 4 ?", "Température du Pi 4", "il fait combien le pi4", "le pi 4 chauffe ?", "la température du raspberry 4", "le Pi 4 est à quelle température."):
    d = dire(p); ok(p, d == "Le Pi 4 est à 48° | C'est normal", d)
for p in ("skyshield tourne ?", "SkyShield va bien ?", "sky shield fonctionne", "état de SkyShield", "le pi 4 marche ?", "est-ce que SkyShield est actif ?"):
    d = dire(p); ok(p, d.startswith("SkyShield veille") and "48°" in d, d)
d = dire("température du pi 4", p4="67"); ok("trop chaud : il le dit", "67°" in d and "trop chaud" in d, d)
d = dire("température du pi 4", p4="unavailable"); ok("pas de nouvelles : il ne donne pas de chiffre", "ne donne pas" in d, d)
d = dire("skyshield tourne ?", p4="unavailable", sk="unavailable"); ok("SkyShield absent : jamais « tout va bien »", d.startswith("Je n'ai pas de nouvelles"), d)
d = dire("skyshield tourne ?", sk="muet", ph="Le Pi 4 ne répond pas. Depuis dehors, rien de nouveau n'entre."); ok("Pi 4 muet : dit, sans vieille température", "ne répond pas" in d and "48" not in d, d)
d = dire("le pi chauffe ?"); ok("« le Pi » tout court reste le Pi 5", d.startswith("Non, il est à 55°"), d)
d = dire("température du pi 5"); ok("le Pi 5 nommé aussi", "55°" in d, d)
print("", len(R), "raté(s)", R or ""); sys.exit(bool(R))
