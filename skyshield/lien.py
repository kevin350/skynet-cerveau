"""Le bout du lien chiffré côté Pi 4. À lancer une seule fois, à l'installation, avec le code lu dans l'app « SkyShield témoin » :
  lien.py /etc/skyshield-lien/lien.toml ABCD-EFGH-…
Ensuite tout ce qui va au Pi 5 passe par 127.0.0.1 : 8123 = Home Assistant, 8210 = le témoin."""
import hashlib, os, pathlib, shutil, subprocess, sys, time, tomllib, urllib.request, json
from temoin import psk

CONF = """foreground = yes
pid =
syslog = no
debug = 3
client = yes
sslVersionMin = TLSv1.3
[maison]
accept = 127.0.0.1:{a}
connect = {pi5}:{b}
ciphers = PSK
PSKidentity = pi4
PSKsecrets = {psk}
[temoin]
accept = 127.0.0.1:{c}
connect = {pi5}:{d}
ciphers = PSK
PSKidentity = pi4
PSKsecrets = {psk}
"""


def ecrire(dossier, graine, pi5, ici=(8123, 8210), labas=(8211, 8212)):
    d = pathlib.Path(dossier)
    with open(os.open(d / "skyshield.psk", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(f"pi4:{psk(graine)}\n")
    (d / "skyshield.conf").write_text(CONF.format(a=ici[0], b=labas[0], c=ici[1], d=labas[1], pi5=pi5, psk=d / "skyshield.psk"))


def relier(adresse, cle):
    r = urllib.request.Request(adresse + "/appairer", data=json.dumps({"cle": cle}).encode(), method="POST")
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=20) as x:
        return json.loads(x.read()).get("code") == hashlib.sha256(("appairage" + cle).encode()).hexdigest()[:6]


if __name__ == "__main__":
    c = tomllib.load(open(sys.argv[1], "rb"))
    d = c.get("dossier", "/etc/skyshield-lien")

    def poser(graine):
        ecrire(d, graine, c["pi5"])
        shutil.chown(d + "/skyshield.psk", c.get("compte", "lien"))
        os.chmod(d + "/skyshield.conf", 0o644)  # aucun secret dedans, et le compte du lien doit pouvoir la lire
        subprocess.run(["systemctl", "restart", "skyshield-lien"], check=True)
        time.sleep(3)

    poser(sys.argv[2])
    try:
        ok = relier(c["temoin"]["adresse"], c["temoin"]["cle"])
    except OSError:
        ok = False
    if not ok:
        sys.exit("PAS relié : code faux, ou les 10 minutes sont passées. Réinstalle « SkyShield témoin » dans Home Assistant et recommence.")
    time.sleep(3)
    poser(c["temoin"]["cle"])
    print("Relié. Le code ne sert plus à rien.")
