"""0.84.0 : les mises à jour, prêtes, en attente ou de sécurité (majs.py), dans un monde inventé."""
import datetime as dt, json, os, sys, tempfile, urllib.error, zoneinfo
os.environ["SKYNET_DATA"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skynet_cerveau", "cerveau"))
import majs, mieux, savoir
P = zoneinfo.ZoneInfo("Europe/Paris"); R = []
def ok(n, v, d=""):
    print("  bon " if v else "  RATÉ", n, "" if v else d)
    if not v: R.append(n)
q = lambda s: dt.datetime.fromisoformat(s).replace(tzinfo=P)
def u(nom, de, v, depot="moi/lampe", etat="on", e=None, **k):
    return {"entity_id": "update." + (e or nom.lower().replace(" ", "_")), "state": etat, "attributes": dict({"friendly_name": nom, "installed_version": de, "latest_version": v, "release_url": depot and f"https://github.com/{depot}/releases/tag/{v}"}, **k)}
rel = lambda t, le, body="", pre=False, **k: dict({"tag_name": t, "published_at": le + "T10:00:00Z", "body": body, "prerelease": pre, "draft": False, "name": t}, **k)
def gh(rep, vu=None):
    def f(c):
        if vu is not None: vu.append(c)
        for k, v in rep.items():
            if c.startswith(k):
                if isinstance(v, Exception): raise v
                return v
        raise urllib.error.HTTPError(c, 404, "", {}, None)
    return f
def T(et, rep, n="2027-03-10T12:00", garde=None):
    G, p = majs.relire(et, garde or {}, q(n), gh(rep)); return majs.trier(G, q(n)), G, p

L = {"moi/lampe/releases?": [rel("v1.2", "2027-03-08"), rel("v1.1", "2027-03-01"), rel("v1.0", "2027-02-01")]}
x, G, _ = T([u("Lampe", "v1.0", "v1.2")], L)
ok("la plus récente qui a 7 jours, pas la toute dernière", x["pretes"] == [{"n": "Lampe", "de": "1.0", "v": "1.1", "j": 9, "trop": "1.2"}], x)
x, _, _ = T([u("Lampe", "v1.1", "v1.2")], L); ok("trop récente : la date où elle sera prête", x["attente"] == [{"n": "Lampe", "de": "1.1", "v": "1.2", "pret": "2027-03-15"}] and not x["pretes"], x)
x, _, _ = T([u("Lampe", "v1.1", "v1.2")], L, "2027-03-15T10:59"); ok("6 jours 23 h : pas encore", not x["pretes"], x)
x, _, _ = T([u("Lampe", "v1.1", "v1.2")], L, "2027-03-15T11:01"); ok("7 jours : prête", x["pretes"] and "trop" not in x["pretes"][0], x)
S = {"moi/lampe/releases?": [rel("1.3", "2027-03-09"), rel("1.2", "2027-03-08", "- SECURITY ISSUE: leaks info"), rel("1.1", "2027-03-01")]}
x, _, _ = T([u("Lampe", "1.1", "1.3")], S); ok("faille corrigée entre les deux : sécurité, avec la dernière version", x["securite"] == [{"n": "Lampe", "de": "1.1", "v": "1.3", "le": "2027-03-09"}] and not x["attente"], x)
x, _, _ = T([u("Lampe", "1.2", "1.3")], S); ok("faille déjà corrigée chez lui : pas d'alerte", not x["securite"], x)
x, _, _ = T([u("Lampe", "0.1", "1.3")], S); ok("version installée inconnue : pas de vieille faille", not x["securite"], x)
B = {"moi/lampe/releases?": [rel("2.0b1", "2027-03-09", "security fix", True)], "moi/lampe/releases/tags/1.2": rel("1.2", "2027-03-01")}
x, _, _ = T([u("Lampe", "1.1", "1.2")], B); ok("noyée sous les essais : retrouvée, les essais ne comptent pas", x["pretes"] and x["pretes"][0]["v"] == "1.2", x)
x, _, _ = T([u("Icônes", "8eafd8c", "85895ce", None, release_url="https://github.com/moi/icones")], {"moi/icones/commits/85895ce": {"commit": {"committer": {"date": "2027-03-01T10:00:00Z"}, "message": "maj"}}}); ok("sans version, la date de l'envoi", x["pretes"] and x["pretes"][0]["j"] == 9, x)
x, _, _ = T([u("Pi Micrologiciel", "2026-09-25", "2026-12-02", "moi/rom", device_class="firmware")], {}); ok("micrologiciel : sa version est sa date", x["pretes"] and x["pretes"][0]["fw"] == 1 and x["pretes"][0]["n"] == "Pi", x)
x, _, _ = T([u("Outil MCP Server Mise à jour", "10.0", "10.1", None, e="app"), u("HA-MCP — Le reste", "v10.0", "v10.1", "moi/mcp")], {"moi/mcp/releases?": [rel("v10.1", "2027-03-01"), rel("v10.0", "2027-02-01")]}); ok("l'app et le module du même outil : une ligne, avec sa date", len(x["pretes"]) == 1 and x["pretes"][0]["n"] == "HA-MCP" and "nl" not in x["pretes"][0], x)
x, _, _ = T([u("SkyOS cerveau", "1", "2", e="skynet_cerveau_mise_a_jour"), u("Lampe", "1", "2", etat="off")], {}); ok("SkyOS lui-même et ce qui est à jour : rien", not any(x.values()), x)
x, _, _ = T([u("Core", "2027.2.0", "2027.3.0", None, e="home_assistant_core_update")], {"home-assistant/core/releases?": [rel("2027.3.0", "2027-03-03", "security fix"), rel("2027.2.0", "2027-02-03")]}); ok("Home Assistant : sa date, mais pas de double alerte", x["attente"] + x["pretes"] and not x["securite"], x)

# pannes
vu = []; ET = [u("Lampe", "1.1", "1.2"), u("Four", "1", "2", "moi/four")]
G, p = majs.relire(ET, {}, q("2027-03-10T12:00"), gh({"moi": OSError("coupé")}, vu)); x = majs.trier(G, q("2027-03-10T12:00"))
ok("pas d'Internet : un seul essai, et rien n'est dit prêt", p and len(vu) == 1 and len(x["attente"]) == 2 and not x["pretes"] and all(y["nl"] for y in x["attente"]), (vu, x))
r = majs.phrase(x, q("2027-03-10T12:00")); ok("la réponse dit que les notes n'ont pas été lues", any("pas vérifié" in i and "Lampe" in i for i in r["infos"]) and "à jour" not in r["ess"], r)
G2, p = majs.relire(ET, json.loads(json.dumps(G)), q("2027-03-10T12:30"), gh(dict(L, **{"moi/four": [rel("2", "2027-03-01"), rel("1", "2027-01-01")]}), vu)); ok("revenu : lu au tour suivant", not p and G2["update.lampe"]["L"] and G2["update.four"]["L"])
vu.clear(); majs.relire(ET, json.loads(json.dumps(G2)), q("2027-03-10T13:00"), gh({}, vu)); ok("déjà connu : GitHub n'est plus interrogé", not vu, vu)
G3, _ = majs.relire([u("Lampe", "1.1", "1.2", etat="unavailable")], G2, q("2027-03-10T13:00"), gh({})); ok("la maison redémarre : rien n'est oublié", len(G3) == 2)
G4, _ = majs.relire([], G3, q("2027-03-13T13:00"), gh({})); ok("module retiré : oublié après deux jours", not G4)
G5, _ = majs.relire([u("Lampe", "1.2", "1.2", etat="off")], G2, q("2027-03-10T13:00"), gh({})); ok("installée : elle part tout de suite", "update.lampe" not in G5)
e429 = urllib.error.HTTPError("", 429, "", {}, None); G, p = majs.relire(ET, {}, q("2027-03-10T12:00"), gh({"moi": e429})); ok("GitHub dit « trop » : on attend", p == "code 429" and G["update.lampe"]["L"] is None)

# les mots d'une faille
for t in ("- SECURITY ISSUE: versions prior to this can leak", "Fixes CVE-2026-12345", "## Security\n- hide token", "🔒 Security", "Bump orjson to fix CVE-2026-9999", "see GHSA-ab12-cd34-ef56", "Fix a vulnerability in login", "Correctif de sécurité"): ok("faille : " + t[:30], majs.faille(t))
for t in ("Add security camera support", "alarm security code", "Bump security-utils to 3, security update", "No security issues in this release", "This is not a security fix", "Nothing", "", None, "home security system"): ok("pas une faille : " + str(t)[:30], not majs.faille(t))

# la tuile du dimanche
X = lambda p=(), s=(), a=(): {"pretes": list(p), "attente": list(a), "securite": list(s)}
a, b, s = {"n": "Lampe", "v": "1.1", "j": 9}, {"n": "Four", "v": "2", "j": 8}, {"n": "Borne", "v": "3", "le": "2027-03-09"}
D0 = lambda av, p, t: majs.dimanche(av, X(p), q(t))
d = D0({}, [a], "2027-03-10T12:00"); ok("premier jour en semaine : pas de lot", "le" not in d, d)
d = D0(d, [a, b], "2027-03-14T10:59"); ok("dimanche avant 11 h : rien", "le" not in d, d)
d = D0(d, [a, b], "2027-03-14T11:10"); ok("dimanche 11 h : le lot", d["le"] == "2027-03-14" and d["c"] == ["Lampe 1.1", "Four 2"], d)
c3 = dict(s, v="9", j=7); e = D0(d, [a, b, c3], "2027-03-16T12:00"); ok("prête le mardi : elle attend dimanche", e == d, e)
e = D0(d, [a, b], "2027-03-21T11:10"); ok("dimanche suivant, rien de neuf : même lot, donc pas de nouvelle tuile", e["le"] == "2027-03-14", e)
e = D0(e, [a, b, c3], "2027-03-28T12:10"); ok("du neuf : nouveau lot, avec tout", e["le"] == "2027-03-28" and len(e["c"]) == 3, e)
e = D0(d, [a, b, c3], "2027-03-22T09:00"); ok("app éteinte dimanche : rattrapé lundi", e["le"] == "2027-03-22", e)
ok("le micrologiciel seul ne fait pas de tuile", "le" not in D0({"dim": "2027-03-07"}, [dict(a, fw=1)], "2027-03-14T11:10"))

# la réponse de SkyOS
def dire(t, at=None, n="2027-03-10T12:00", autre={}):
    M = mieux.Mieux.__new__(mieux.Mieux); M.t, M.tz, M._vu, M.n = {"e": {}}, P, {}, q(n); M.E = dict(autre, **({"sensor.skynet_cerveau_majs": {"state": "1", "attributes": at}} if at is not None else {}))
    return M.direct(t)
c = X([a], [s], [{"n": "Four", "v": "2", "pret": "2027-03-11"}])
for t in ("des mises à jour ?", "il y a des mises à jour", "Quelles mises à jour sont prêtes ?", "mises à jour en attente.", "tu as des mises à jour à faire", "les mises à jour"):
    r = dire(t, c); ok(t, r and "sécurité" in r["essentiel"] and {"quand": "Demain", "quoi": "Four 2"} in r["lignes"], r)
r = dire("des mises à jour ?", X()); ok("rien : tout est à jour", r["essentiel"] == "Tout est à jour", r)
r = dire("des mises à jour ?", None, autre={"update.a": {"state": "on", "attributes": {"friendly_name": "Lampe"}}}); ok("capteur absent : l'ancienne réponse", r["essentiel"].startswith("1 mise à jour"), r)
x = majs.phrase(X([dict(a, trop="1.2"), dict(b, fw=1)]), q("2027-03-10T12:00")); ok("la version trop récente est dite, le micrologiciel à part", x["ess"] == "1 mise à jour prête" and "trop récente" in x["lignes"][0]["quoi"] and "devant" in x["lignes"][1]["quoi"], x)
# branché dans le vrai cerveau
import main
D = os.environ["SKYNET_DATA"]; json.dump({"cle_api": "x"}, open(os.path.join(D, "options.json"), "w"))
N, PUB, KO = [q("2027-03-10T12:00")], [], [False]; main.maintenant = lambda tz=None: N[0]
class Ha:
    E = [u("Lampe", "1.1", "1.3")]
    def etats(self): return self.E
    def publier(self, *a):
        if KO[0]: raise OSError("la maison dort")
        PUB.append(a)
c = main.Cerveau.__new__(main.Cerveau); c.ha, c.opts, c.tz, c.etat = Ha(), {}, P, {}
majs.relire.__defaults__ = (gh(S),)
KO[0] = True
try: c.publier_majs(); ok("maison injoignable", False)
except OSError: ok("maison injoignable : rien n'est noté", not os.path.exists(os.path.join(D, "majs.json")))
KO[0] = False; N[0] += dt.timedelta(minutes=30); c.publier_majs()
ok("au tour suivant, c'est publié", PUB and PUB[-1][0] == "sensor.skynet_cerveau_majs" and PUB[-1][1] == "1" and PUB[-1][2]["securite"][0]["v"] == "1.3" and PUB[-1][2]["lot"] == {}, PUB)
N[0] += dt.timedelta(minutes=30); c.publier_majs(); ok("rien de neuf : rien n'est republié", len(PUB) == 1)
c.publier_majs(True); ok("la maison a redémarré : republié", len(PUB) == 2)
Ha.E = [u("Lampe", "1.3", "1.3", etat="off")]; c.publier_majs(); ok("installée : plus rien", PUB[-1][1] == "0" and not PUB[-1][2]["securite"], PUB[-1])
print("", len(R), "raté(s)", R or ""); sys.exit(bool(R))
