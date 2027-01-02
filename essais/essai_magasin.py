"""0.83.0 — le magasin d'un article : écrit sur l'article, lu sur l'article. Monde inventé, sans maison ni Claude."""
import sys
from types import SimpleNamespace as NS

exec(open(__file__.replace("essai_magasin", "essais")).read().split('print("La base")')[0])  # les mêmes outils que essais.py (monde, i, ok), sans rejouer ses contrôles
from socle.sources import magasin_note  # noqa: E402

print("\nLe magasin sur l'article")
ok("lu où qu'il soit, sans se laisser tromper", [magasin_note(x) for x in ("×5 · Biocoop · pour « Fête »", "biocoop", "2 kg · DRIVE", "pas à Biocoop", "pour « Drive »", "", None)] == ["B", "B", "D", "", "", "", ""])
ok("relu puis réécrit, rien ne se perd", Courses.ecrire_detail(Courses.detail("×2 · 400 g · Biocoop · pas de mâche · pour « Wraps »")) == "×2 · 400 g · Biocoop · pas de mâche · pour « Wraps »")
ok("une précision trop longue garde le magasin", "Biocoop" in Courses.ecrire_detail(dict(Courses.detail("Biocoop"), reste=["x" * 80] * 4)))
NOMS = [f"Article numéro {k} assez long" for k in range(60)]
ha, s = monde(**{"todo.maison": [i("Lait", "×2"), i("Oignons", "×5 · Biocoop · pour « Fête »")]})
C = s.registre.toutes["courses"]
for t in NOMS:
    x = s.lots.preparer("x", [{"verbe": "ajouter", "sorte": "article", "titre": t, "ou": "biocoop"}], direct=True)
    P = s.lots.pour_la_porte(x)
    s.maison.publier(P)
    ha.porte(P["lot"], P["empreinte"])
    s.tour()
E = s.maison.etat(["todo.maison"])
ok("60 articles à Biocoop d'un coup : aucun perdu (l'ancienne mémoire en tenait une quinzaine)", sum(C.magasin(t, E) == "B" for t in NOMS) == 60 and C.magasin("Oignons", E) == "B" and C.magasin("Lait", E) == "D")
ok("et l'ancienne mémoire reste vide", not ha.T.get("input_text.courses_magasin_cette_fois"))


def dire(t, **p):
    x = s.lots.preparer("x", [dict({"verbe": "ajouter", "sorte": "article", "titre": t}, **p)], direct=True)
    P = s.lots.pour_la_porte(x)
    s.maison.publier(P)
    ha.porte(P["lot"], P["empreinte"])
    s.tour()
    return next(k["description"] for k in ha.L["todo.maison"] if k["summary"] == t and k["status"] == "needs_action")


ok("redit sans magasin, il garde le sien", dire("Oignons", quantite=8) == "×8 · Biocoop · pour « Fête »", dire("Oignons"))
ok("« plutôt au Drive » : il change", dire("Oignons", ou="drive") == "×8 · Drive · pour « Fête »", dire("Oignons"))
ok("habitude Biocoop : écrite sans qu'il la dise", dire("Café") == "Biocoop", dire("Café"))
ok("habitude Biocoop, au Drive pour cette fois", dire("Soupe", ou="drive") == "Drive")
import savoir  # noqa: E402
S = savoir.Savoir(NS(), None, lambda: {})
S.habituel = C.habituel
ok("l'ancien moteur lit la même chose", [S.magasin("Café"), S.magasin("Café", "×2 · Drive"), S.magasin("Lait", "Biocoop"), S.magasin("Inconnu")] == ["B", "D", "B", "D"])
print(len(RATES), "raté(s)", RATES)
sys.exit(bool(RATES))
