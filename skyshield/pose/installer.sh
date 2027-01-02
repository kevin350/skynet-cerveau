#!/bin/bash
# SkyShield 0.5.1, installation sur le Pi 4 (Raspberry Pi OS Lite 64 bits). Peut être relancé : ce qui est fait n'est pas refait, aucune clé n'est changée.
# Les clés naissent ici ou se tapent ici. Rien n'est envoyé ailleurs.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo."; exit 1; }
umask 022
dit() { printf '\n\033[1m%s\033[0m\n' "$*"; }
cle() { python3 -c "import secrets;print(secrets.$1)"; }
ferme() { chown "$1" "$3"; chmod "$2" "$3"; }
ICI="$(ip -4 route get 192.168.68.1 | sed -n 's/.* src \([0-9.]*\).*/\1/p')"
PI5="${PI5:-192.168.68.69}"

dit "1/7 · Le système (quelques minutes)"
apt-get update -qq
apt-get install -y -qq python3-venv stunnel4 unattended-upgrades curl iproute2 nftables >/dev/null
systemctl disable --now stunnel4 2>/dev/null || true
echo 'APT::Periodic::Update-Package-Lists "1"; APT::Periodic::Unattended-Upgrade "1";' > "/etc/apt/apt.conf.d/20auto-upgrades"
getent group skydit >/dev/null || groupadd --system skydit
for c in hamcp skyshield coffre lien; do id "$c" >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin "$c"; done
mkdir -p /opt/skyshield/polices /etc/{hamcp,skyshield,coffre,skyshield-lien} /var/lib/skyshield /var/lib/skydit/{coffre,skyshield}
chmod 0750 /etc/{hamcp,skyshield,coffre,skyshield-lien}
for c in hamcp skyshield coffre; do chown "root:$c" "/etc/$c"; done; chown root:lien "/etc/skyshield-lien"
chown skyshield:skyshield "/var/lib/skyshield"; chmod 0750 "/var/lib/skyshield"
# Ce que chacun laisse voir aux autres, et rien de plus : le coffre à l'écran, SkyShield (le lien « Tout couper ») au veilleur et aux leurres
chown coffre:skyshield "/var/lib/skydit/coffre"; chown skyshield:skydit "/var/lib/skydit/skyshield"; chmod 2750 /var/lib/skydit/{coffre,skyshield}

dit "2/7 · Python 3.14 et l'accès de Claude (ha-mcp 10.0.1)"
export UV_PYTHON_INSTALL_DIR="/opt/python" UV_NO_CACHE=1
[ -x "/opt/uv/bin/uv" ] || { python3 -m venv "/opt/uv"; "/opt/uv/bin/pip" install -q uv; }
UV="/opt/uv/bin/uv"
[ -x "/opt/hamcp/bin/ha-mcp-web" ] || { "$UV" venv -q --python 3.14 "/opt/hamcp"; "$UV" pip install -q --python "/opt/hamcp/bin/python" ha-mcp==10.0.1; }
[ -x "/opt/skyshield/venv/bin/uvicorn" ] || { "$UV" venv -q --python 3.14 "/opt/skyshield/venv"; "$UV" pip install -q --python "/opt/skyshield/venv/bin/python" -r pose/requis.txt; }
install -m 0644 gardien.py app.py maison.py presence.py pages.py ecran.py controle.py relier_bloqueur.py coffre.py temoin.py lien.py jetons.py commun.py veilleur.py leurres.py "/opt/skyshield/"
PY="/opt/skyshield/venv/bin/python"
# Les lettres de l'écran, celles de la maquette. Sans elles, l'écran prend celles de l'iPhone.
police() { [ -s "/opt/skyshield/polices/ibm-plex-$1-latin-400-normal.woff2" ] && return; local d; d="$(mktemp -d)"
  if curl -sfL -m 60 -o "$d/p" "https://registry.npmjs.org/@fontsource/ibm-plex-$1/-/ibm-plex-$1-$2.tgz" && echo "$3  $d/p" | sha256sum -c --quiet - 2>/dev/null; then
    tar -xzf "$d/p" -C "$d" && for g in $4; do install -m 0644 "$d/package/files/ibm-plex-$1-latin-$g-normal.woff2" "/opt/skyshield/polices/"; done
  else echo "  (lettres de l'écran pas téléchargées : sans gravité)"; fi; rm -rf "$d"; }
police sans 6.0.3 5f40a529471374d27d4d440427efad1d3ddae703bb823b8b3b937f565543d6c1 "400 500 600"
police mono 6.0.2 6c7b9eeb8258a803a86f0bd4edcd22c573cc6079aeaf2b8683c861d5740f64a4 "400"

umask 027   # à partir d'ici, tout ce qui s'écrit contient des clés
dit "3/7 · Les clés de ce Pi"
T="/etc/skyshield/skyshield.toml"
if [ ! -s "$T" ]; then
  echo "Pushover (page pushover.net de ton compte). Vide = plus tard."
  read -r -p "  User Key : " PU; read -r -p "  API Token de l'application SkyShield : " PA
  cat > "$T" <<F
journal = "/var/lib/skyshield/journal.jsonl"
appareil = "/var/lib/skyshield/appareil.json"
ha_mcp = "http://127.0.0.1:8086/interne"
absence = 600
navigateur = "chrome"
polices = "/opt/skyshield/polices"
lien_partage = "/var/lib/skydit/skyshield/lien.json"
[claude]
port = 8200
chemin = "$(cle 'token_urlsafe(32)')"
origines = ["160.79.104.0/21", "153.61.208.0/20"]
entete_ip = "x-forwarded-for"
[maison]
ecoute = "$ICI"
port = 8201
adresse = "http://$ICI:8201"
noms = ["$ICI:8201"]
[voisins]
coffre = "/var/lib/skydit/coffre/coffre.json"
veilleur = "/var/lib/veilleur/etat.json"
leurres = "/var/lib/leurres/etat.json"
[appareils]
veilleur = "$(cle 'token_hex(32)')"
[pushover]
application = "$PA"
utilisateur = "$PU"

F
fi
[ -s "/etc/veilleur/veilleur.toml" ] || sed -i '/^veilleur = "http/d' "$T"   # elle viendra avec pose/veilleur.sh
ferme root:skyshield 0640 "$T"
L="/etc/skyshield-lien/lien.toml"
[ -s "$L" ] || printf 'pi5 = "%s"\n[temoin]\nadresse = "http://127.0.0.1:8210"\ncle = "%s"\n' "$PI5" "$(cle 'token_hex(32)')" > "$L"
ferme root:root 0600 "$L"
install -m 0644 pose/hamcp.env "/etc/hamcp/env"
for s in hamcp skyshield skyshield-lien coffre; do install -m 0644 "pose/$s.service" "/etc/systemd/system/"; done
install -m 0644 pose/coffre.timer "/etc/systemd/system/"
systemctl daemon-reload

dit "4/7 · Le lien chiffré avec le Pi 5"
if [ ! -s "/etc/skyshield-lien/skyshield.psk" ] || ! curl -sf -m 5 -o /dev/null http://127.0.0.1:8123/manifest.json; then
  echo "Dans Home Assistant : Paramètres, Apps, SkyShield témoin, Journal. Le code change à chaque installation de l'app et vaut 10 minutes."
  read -r -p "  Code (ABCD-EFGH-…) : " CODE
  systemctl enable -q skyshield-lien
  "$PY" "/opt/skyshield/lien.py" "$L" "$CODE"
fi
curl -sf -m 10 -o /dev/null http://127.0.0.1:8123/manifest.json || { echo "La maison ne répond pas à travers le lien."; exit 1; }

dit "5/7 · Les comptes de Home Assistant (trois, tous « réseau local uniquement »)"
J() { "$PY" "/opt/skyshield/jetons.py" http://127.0.0.1:8123 "$@"; }
[ -s "/etc/hamcp/jeton" ] || { echo "Compte « SkyShield », administrateur, celui de Claude :"; J "Pi 4 · accès de Claude" "/etc/hamcp/jeton" HOMEASSISTANT_TOKEN=; }
C="/etc/coffre/coffre.toml"
if [ ! -s "$C" ]; then
  echo "Compte « Coffre », administrateur :"; J "Pi 4 · coffre" "/etc/coffre/jeton"
  { echo 'dossier = "/var/lib/coffre"'; echo 'dit = "/var/lib/skydit/coffre/coffre.json"'; echo 'home_assistant = "http://127.0.0.1:8123"'; echo "jeton = \"$(cat "/etc/coffre/jeton")\""; sed -n '/^\[pushover\]/,/^$/p' "$T"; } > "$C"; rm -f "/etc/coffre/jeton"
fi
if ! grep -q '^\[controle\]' "$T"; then
  echo "Compte « Contrôle », SIMPLE (pas administrateur) : il essaie tes verrous et doit être refusé."; J "Pi 4 · contrôle" "/etc/skyshield/jeton" "" simple
  printf '[controle]\nadresse = "http://127.0.0.1:8123"\njeton = "%s"\n' "$(cat "/etc/skyshield/jeton")" >> "$T"; rm -f "/etc/skyshield/jeton"
fi
ferme root:hamcp 0640 "/etc/hamcp/jeton"; ferme root:coffre 0640 "$C"

dit "6/7 · Démarrage"
systemctl enable -q hamcp skyshield coffre.timer
systemctl restart hamcp skyshield; systemctl start coffre.timer; sleep 25
[ ! -s "/etc/veilleur/veilleur.toml" ] || systemctl restart veilleur leurres
bash pose/pare-feu.sh "$ICI"
controle() { if curl -s -m 10 -o /dev/null "$2"; then echo "  $1 : marche"; else echo "  $1 : NE RÉPOND PAS. Pour voir pourquoi : journalctl -n 30 -u $3"; MAL=1; fi; }
MAL=0
controle "Lien avec le Pi 5" http://127.0.0.1:8123/manifest.json skyshield-lien
controle "Accès de Claude (ha-mcp)" http://127.0.0.1:8086/ hamcp
controle "SkyShield" "http://$ICI:8201/badge" skyshield
[ "$MAL" = 0 ] || exit 1

dit "7/7 · Reste à faire, dans l'ordre"
echo "  sudo bash pose/feuille.sh     un QR code à scanner avec l'iPhone, qui devient ta clé"
echo "  sudo bash pose/liaison.sh     Tailscale, puis l'adresse à donner à Claude"
echo "  sudo bash pose/veilleur.sh    le veilleur et les leurres, en observation"
