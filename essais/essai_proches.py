"""0.84.1 : aucun prénom de proche dans le code ; celui de l'autre adulte vient de la maison."""
import datetime as dt, os, sys, zoneinfo
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skynet_cerveau", "cerveau"))
import demandes_rappels as d
n, R = dt.datetime(2027, 3, 2, 15, 0, tzinfo=zoneinfo.ZoneInfo("Europe/Paris")), []
def ok(q, v):
    print("  bon " if v else "  RATÉ", q)
    if not v: R.append(q)
ok("« c'est quand Zoé ? » : la maison dit où elle en est, pas les rappels", d.comprendre("c'est quand Zoé ?", n, ["Zoé"]) is None)
ok("un autre prénom reste un rappel", (d.comprendre("c'est quand le dentiste de Lou ?", n, ["Zoé"]) or {}).get("type") == "quand")
ok("« rappel » est dit : c'est un rappel", (d.comprendre("c'est quand le rappel Zoé ?", n, ["Zoé"]) or {}).get("type") == "quand")
ok("sans la table de la maison : rien ne casse", (d.comprendre("c'est quand le dentiste ?", n) or {}).get("type") == "quand")
print("", len(R), "raté(s)", R or ""); sys.exit(bool(R))
