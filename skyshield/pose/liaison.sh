#!/bin/bash
# La liaison vers Claude, ouverte par le Pi 4 lui-même. Rien d'autre que l'adresse secrète et les liens « Tout couper » ne répond.
set -euo pipefail
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
tailscale status >/dev/null 2>&1 || tailscale up --qr
echo "S'il affiche une adresse à ouvrir : c'est l'autorisation de Funnel, à accepter une fois."
tailscale funnel --bg 8200
N="$(tailscale status --json | python3 -c 'import json,sys;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')"
T="/etc/skyshield/skyshield.toml"
# L'adresse publique, pour que « Tout couper » marche aussi de dehors, depuis une alerte
sed -i '/^dehors = /d' "$T"; sed -i "1i dehors = \"https://$N\"" "$T"; systemctl restart skyshield
C="$(python3 -c 'import sys,tomllib;print(tomllib.load(open(sys.argv[1],"rb"))["claude"]["chemin"])' "$T")"
/opt/skyshield/venv/bin/python -c 'import segno,sys;segno.make(sys.argv[1],error="l",micro=False).terminal(compact=True)' "https://$N/$C"
echo "Scanne, copie l'adresse, colle-la dans Claude : Paramètres, Connecteurs, Ajouter un connecteur personnalisé. Ne l'écris jamais dans une conversation."
