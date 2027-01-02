"""SkyVox et « Maison seule » : le vrai cerveau, la maison et Claude en papier. Tout appel à Claude est compté."""
import json
import re

import essai_question as Q
from essais_monde import RATES, ok

import main
import vox

c, claude = Q.c, Q.claude
K = [0]


def dis(t, claude_ok=0, **k):
    K[0] += 1
    i = f"qv{K[0]:04d}"
    claude.clear()
    c.demande_vox(i, t, bool(claude_ok), main.maintenant(), **k)
    return next(x for x in main.lire_json("fil.json", []) if x["id"] == i)


def noms():
    ok("la phrase et le réglage se lisent", vox.lire('§vox {"t":"ferme  les volets","c":0}') == ("ferme les volets", False) and vox.lire('§vox {"t":"x y","c":1}')[1] and vox.lire("ferme") is None and vox.lire("§vox cassé") is None)
    for t in ("demande à Claude", "Oui demande à Claude.", "passe-le à Claude stp", "pose la question à Claude"):
        ok("à Claude : " + t, vox.a_claude(t))
    for t in ("demande à Claude s'il pleut", "Claude", "demande le programme"):
        ok("pas à Claude : " + t, not vox.a_claude(t))
    for t, v in (("je voulais dire ferme les volets", "ferme les volets"), ("Non, je voulais dire : il fait combien dehors.", "il fait combien dehors"), ("non je veux dire la cuisine", "la cuisine"), ("c'est-à-dire le salon", "le salon")):
        ok("voulait dire : " + t, vox.voulait(t) == v, vox.voulait(t))
    ok("« dire » ailleurs n'est pas une explication", not vox.voulait("je veux dire aux filles de descendre") or vox.voulait("je veux dire aux filles de descendre") == "aux filles de descendre")
    for t, v in (("quand je dis extinction des feux ça veut dire éteins la télé", ("extinction des feux", "éteins la télé")), ("Quand je te dis « on décolle », ça veut dire « ferme les volets ».", ("on décolle", "ferme les volets"))):
        ok("quand je dis : " + t, vox.quand(t) == v, vox.quand(t))
    for t in ("quelles phrases tu n'as pas comprises ?", "quelles phrases tu n'as pas comprises", "les phrases que tu n'as pas comprises", "tu n'as pas compris quoi ?", "montre les phrases pas comprises"):
        ok("liste : " + t, vox.pas_comprises(t))


def seule():
    r = dis("il est quelle heure")
    ok("la maison sait : elle répond, sans Claude", r.get("sait") and not r.get("refus") and not claude, r)
    r = dis("raconte moi la vie de Napoléon")
    ok("elle ne sait pas : elle dit non, sans Claude", r.get("refus") and r["essentiel"] == vox.NON and not claude and not r.get("cout_eur"), (r, claude, Q.JOURNAL[-5:]))
    ok("un bouton pour la passer à Claude", r["maison"]["choix"][0]["phrase"] == "raconte moi la vie de Napoléon", r)
    ok("la phrase est gardée telle quelle", any(x["genre"] == "voix" and x["demande"] == "raconte moi la vie de Napoléon" for x in c.rates(1)), c.rates(1))
    ok("et sera relue la nuit", any(x["q"] == "raconte moi la vie de Napoléon" and "non" in x["rep"] for x in c.appris.d["passees"]))
    Q.TETE.append({"decide": False, "reponse": "Napoléon est né en Corse."})
    r = dis("demande à Claude")
    ok("« demande à Claude » : la même phrase, avec Claude", "Corse" in str(r.get("essentiel")) and claude and "Napoléon" in r["question"], (r, claude))
    Q.TETE.clear()
    r = dis("demande à Claude")
    ok("sans phrase refusée avant, ce n'est qu'une phrase de plus", r.get("refus") and not claude, r)
    Q.TETE.append({"decide": False, "reponse": "Parce que."})
    r = dis("pourquoi la mer est salée", 1)
    ok("« avec Claude » : il répond", r["essentiel"].startswith("Parce que") and claude, (r, claude))
    Q.TETE.clear()
    r = dis("propose-moi de nouvelles idées de dîners")
    ok("chercher des dîners : refusé, rien n'est lancé", r.get("refus") and not claude and c.recettes.file.empty(), (r, c.recettes.file.qsize()))
    dis("raconte moi la vie de Napoléon")
    r = dis("on est quel jour")
    ok("juste après un non, une phrase neuve est une phrase neuve", r.get("sait") and not r.get("refus"), r)
    dis("raconte moi la vie de Napoléon")
    r = dis("non merci")
    ok("« non merci » après un non : on n'insiste pas", not r.get("refus") and not claude, r)
    Q.robot("docked", depuis=900)
    r = dis("aspire le salon")
    m = c.etat.get("maison") or {}
    ok("un ordre : dix secondes pour dire « annule »", (r.get("maison") or {}).get("a") == 10 and m.get("attente") == 10 and not claude, (r, m))
    Q.dis("aspire la cuisine")
    ok("écrit à l'écran : cinq, comme avant", (c.etat.get("maison") or {}).get("attente") == 5, c.etat.get("maison"))
    ok("après coup, rien ne reste bridé", not vox.seule())


def filet():
    """Le vrai appeler_claude et le vrai converser, pas ceux en papier."""
    import importlib.util
    def neuf(m):
        x = importlib.util.spec_from_file_location("vrai_" + m.__name__, m.__file__)
        y = importlib.util.module_from_spec(x)
        x.loader.exec_module(y)
        return y
    A, B = neuf(main), neuf(main.reflexion)
    with vox.Seule(True):
        for f in (lambda: A.appeler_claude({"cle_api": "x"}, None, "", "questions", "m", "", "", "", None, 1), lambda: B.converser(main.OUTILS, {"cle_api": "x"}, None, "", "sujet", "m", "", "", "", "", {}, [], None)):
            try:
                f()
                ok("le filet arrête l'appel", False)
            except vox.MaisonSeule:
                ok("le filet arrête l'appel", True)
            except Exception as ex:
                ok("le filet arrête l'appel", False, repr(ex))


def apprend():
    dis("c'est quoi l'heure qu'il se fait au clocher")
    r = dis("je voulais dire il est quelle heure")
    ok("« je voulais dire » : la bonne demande est faite", r.get("sait") and not r.get("refus") and not claude, r)
    ok("et la phrase est retenue", r.get("retenu") and any(g["dit"].startswith("c'est quoi l'heure") and g.get("lui") for g in c.appris.d["regles"]), (r, c.appris.d["regles"]))
    r = dis("c'est quoi l'heure qu'il se fait au clocher")
    ok("redite, elle est comprise", r.get("sait") and not r.get("refus") and not claude, r)
    r = dis("quelles phrases tu n'as pas comprises")
    ok("la liste des phrases pas comprises", "pas comprise" in r["essentiel"] and any("Napoléon" in l["quoi"] for l in r.get("lignes", [])) and not any("clocher" in l["quoi"] for l in r.get("lignes", [])), r)
    r = dis("quand je dis top chrono ça veut dire il est quelle heure")
    ok("« quand je dis … » : retenu", r["essentiel"] == "C'est retenu" and not claude, r)
    r = dis("top chrono")
    ok("et compris", r.get("sait") and not r.get("refus"), r)
    r = dis("quand je dis bidule machin ça veut dire raconte moi la vie de Napoléon")
    ok("la maison ne comprend pas l'explication : rien retenu, et c'est dit", r["essentiel"] == "Rien retenu", r)
    a = c.appris.part()
    dis("parle moi des volcans d'Auvergne")
    ok("un non ne compte ni pour la maison ni pour Claude", c.appris.part() == a and any(j.get("refus") for j in c.appris.d["jours"].values()), c.appris.d["jours"])


if __name__ == "__main__":
    RATES.clear()
    noms()
    seule()
    filet()
    apprend()
    print(len(RATES), "raté(s)", RATES or "")
