"""Au clavier du Pi 4, une fois : relie SkyShield au bloqueur de Home Assistant, avec le code que Home Assistant affiche.
  relier_bloqueur.py <skyshield.toml>     La clé naît ici, elle n'est écrite que si le bloqueur l'a prise."""
import asyncio, os, re, secrets, sys, tomllib
import httpx
from maison import Bloqueur


async def relier(adresse, cle, code):
    async with httpx.AsyncClient(trust_env=False, timeout=20) as h:
        try:
            return await Bloqueur(adresse, cle, h).relier(code)
        except (ConnectionRefusedError, PermissionError, httpx.HTTPError):
            return False


def noter(chemin, adresse, cle):
    """Une nouvelle clé remplace l'ancienne ; tout le reste du fichier est gardé tel quel, où qu'il soit."""
    avant = re.sub(r"^\[bloqueur\]\n(?:(?!\[).*(?:\n|$))*", "", open(chemin, encoding="utf-8").read(), flags=re.M).rstrip("\n")
    dossier = os.path.dirname(tomllib.loads(avant)["journal"])
    with open(chemin, "w", encoding="utf-8") as f:  # même fichier, mêmes droits
        f.write(f'{avant}\n\n[bloqueur]\nadresse = "{adresse}"\ncle = "{cle}"\netat = "{dossier}/maison.json"\npas = 5\n')


if __name__ == "__main__":
    a, k = os.environ.get("BLOQUEUR", "http://127.0.0.1:8123"), secrets.token_hex(32)
    print("Dans Home Assistant : Paramètres, Appareils et services, Ajouter, « SkyShield bloqueur ». Il montre un code, valable 10 minutes.")
    if not asyncio.run(relier(a, k, input("Code (ABCD-EFGH-…) : "))):
        sys.exit("PAS relié : code faux, ou les 10 minutes sont passées. Referme la fenêtre dans Home Assistant, rouvre-la et recommence.")
    noter(sys.argv[1], a, k)
    print("Relié. Touche « Valider » dans Home Assistant.")
