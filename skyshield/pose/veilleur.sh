#!/bin/bash
# Le veilleur et les deux leurres, sur le Pi 4. À lancer après installer.sh (0.5.0). Ils observent et préviennent : rien n'est coupé.
# Peut être relancé sans risque. Pour tout retirer : sudo bash pose/veilleur.sh retirer
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo."; exit 1; }
T="/etc/skyshield/skyshield.toml"; V="/etc/veilleur/veilleur.toml"; L="/etc/leurres/leurres.toml"
[ -s "$T" ] && [ -s "/opt/skyshield/veilleur.py" ] || { echo "Lance d'abord : sudo bash pose/installer.sh"; exit 1; }
ICI="$(python3 -c 'import sys,tomllib;print(tomllib.load(open(sys.argv[1],"rb"))["maison"]["ecoute"])' "$T")"
pose() { sed -i "1,/^\[/{/^$1 = /d}" "$T"; sed -i "1i $1 = \"$2\"" "$T"; }   # en tête du fichier, une seule fois ; plus bas, « veilleur » est aussi le nom d'une clé

if [ "${1:-}" = retirer ]; then
  systemctl disable -q --now veilleur leurres || true
  [ -s /etc/leurres/adresses ] && { . /etc/leurres/adresses; for a in "$CAMERA" "$MAISON"; do ip addr del "$a/32" dev "$PRISE" 2>/dev/null || true; done; }
  rm -rf /etc/veilleur /etc/leurres /var/lib/skydit/leurres /var/lib/skydit/veilleur /etc/systemd/system/{veilleur,leurres}.service; systemctl daemon-reload   # leurs carnets restent dans /var/lib
  sed -i '/^veilleur = "http/d; /^accords_partages = /d; /^appareils_partages = /d' "$T"
  bash pose/pare-feu.sh "$ICI"; systemctl restart skyshield; echo "Veilleur et leurres retirés."; exit 0
fi

# Leurs deux adresses ne s'écrivent pas ici : un piège dont l'adresse est publique n'en est plus un. Elles se donnent une fois, puis le script s'en souvient.
C="${CAMERA:-}"; M="${MAISON:-}"; if [ -s /etc/leurres/adresses ]; then . /etc/leurres/adresses; fi; CAMERA="${C:-${CAMERA:-}}"; MAISON="${M:-${MAISON:-}}"
[ -n "$CAMERA" ] || read -rp "Adresse de la fausse caméra (hors de la plage du Deco) : " CAMERA
[ -n "$MAISON" ] || read -rp "Adresse de la fausse maison : " MAISON
PRISE="$(ip -4 route get 192.168.68.1 | sed -n 's/.* dev \([^ ]*\).*/\1/p')"
echo "1/4 · Les deux adresses des leurres : $CAMERA et $MAISON"
for a in "$CAMERA" "$MAISON"; do
  case "$a" in 192.168.6[89].*|192.168.7[01].*) ;; *) echo "  $a n'est pas une adresse de la maison."; exit 1;; esac
  if ! ip -4 -o addr show | grep -q " $a/" && { ping -c 2 -W 1 "$a" >/dev/null 2>&1 || ip neigh show "$a" | grep -q lladdr; }; then
    echo "  $a est déjà prise par un autre appareil : je m'arrête là, rien n'est changé."; exit 1; fi
done; echo "  libres"

echo "2/4 · Les comptes et les réglages"
for c in veilleur leurres; do
  id "$c" >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin "$c"
  mkdir -p "/etc/$c" "/var/lib/skydit/$c"; chown "root:$c" "/etc/$c"; chmod 0750 "/etc/$c"
  chown "$c:skyshield" "/var/lib/skydit/$c"; chmod 2750 "/var/lib/skydit/$c"   # SkyShield lit leur état pour l'écran, personne d'autre
done
umask 027
lu() { python3 -c 'import sys,tomllib
c=tomllib.load(open(sys.argv[1],"rb"))
for k in sys.argv[2].split("."): c=c[k]
print(c)' "$1" "$2"; }
P="$(printf '[pushover]\napplication = "%s"\nutilisateur = "%s"\n' "$(lu "$T" pushover.application)" "$(lu "$T" pushover.utilisateur)")"
[ -s "$V" ] && MODE="$(lu "$V" mode)" || MODE="observe"   # relancé : le mode choisi est gardé
cat > "$V" <<F
etat = "/var/lib/skydit/veilleur/etat.json"
journal = "/var/lib/veilleur/carnet.jsonl"
accords = "/var/lib/skydit/skyshield/accords.jsonl"
lien = "/var/lib/skydit/skyshield/lien.json"
mode = "$MODE"
nuit = "05:15"
pas = 300
home_assistant = "http://127.0.0.1:8123"
skyshield = "http://$ICI:8201"
port = 8202
noms = ["127.0.0.1:8202"]
cle = "$(lu "$T" appareils.veilleur)"
[temoin]
adresse = "http://127.0.0.1:8210"
cle = "$(lu /etc/skyshield-lien/lien.toml temoin.cle)"
$P
F
cat > "$L" <<F
camera = "$CAMERA"
maison = "$MAISON"
etat = "/var/lib/skydit/leurres/etat.json"
journal = "/var/lib/leurres/journal.jsonl"
appareils = "/var/lib/skydit/skyshield/appareils.json"
lien = "/var/lib/skydit/skyshield/lien.json"
$P
F
printf 'CAMERA=%s\nMAISON=%s\nPRISE=%s\n' "$CAMERA" "$MAISON" "$PRISE" > /etc/leurres/adresses
chown root:veilleur "$V"; chown root:leurres "$L"; chmod 0640 "$V" "$L"
pose veilleur "http://127.0.0.1:8202"
pose accords_partages "/var/lib/skydit/skyshield/accords.jsonl"
pose appareils_partages "/var/lib/skydit/skyshield/appareils.json"
sed -i 's#^veilleur = "/var/lib/.*#veilleur = "/var/lib/skydit/veilleur/etat.json"#; s#^leurres = "/var/lib/.*#leurres = "/var/lib/skydit/leurres/etat.json"#' "$T"
chown root:skyshield "$T"; chmod 0640 "$T"
for s in veilleur leurres; do install -m 0644 "pose/$s.service" "/etc/systemd/system/"; done
systemctl daemon-reload

echo "3/4 · Démarrage"
bash pose/pare-feu.sh "$ICI"
systemctl enable -q veilleur leurres
systemctl restart skyshield; sleep 6; systemctl restart veilleur leurres; sleep 20

echo "4/4 · Contrôle"
MAL=0
ok() { if eval "$2"; then echo "  $1 : marche"; else echo "  $1 : NE MARCHE PAS. Pour voir pourquoi : journalctl -n 30 -u $3"; MAL=1; fi; }
ok "Veilleur" 'curl -sf -m 10 -o /dev/null -H "Host: 127.0.0.1:8202" http://127.0.0.1:8202/badge' veilleur
ok "Première photo des modules" 'for i in $(seq 30); do python3 -c "import json;assert json.load(open(\"/var/lib/skydit/veilleur/etat.json\"))[\"vu_le\"]" 2>/dev/null && break; sleep 2; done; [ "$i" -lt 30 ]' veilleur
ok "Fausse maison" 'curl -s -m 10 "http://$MAISON:8123/" | grep -q "Home Assistant"' leurres
ok "Vieille caméra" '[ "$(curl -s -m 10 -o /dev/null -w "%{http_code}" "http://$CAMERA/")" = 401 ]' leurres
ok "SkyShield" 'curl -sf -m 10 -o /dev/null "http://$ICI:8201/badge"' skyshield
[ "$MAL" = 0 ] || exit 1
echo "C'est posé. Le veilleur est en « $MODE »."
