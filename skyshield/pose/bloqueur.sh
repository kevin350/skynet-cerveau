#!/bin/bash
# Relie SkyShield au bloqueur de Home Assistant, puis redémarre SkyShield. À lancer quand Home Assistant montre le code.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "À lancer avec sudo."; exit 1; }
cd /opt/skyshield && venv/bin/python relier_bloqueur.py /etc/skyshield/skyshield.toml
echo "Valide maintenant dans Home Assistant, puis appuie sur Entrée ici."; read -r
systemctl restart skyshield; sleep 8
grep -q '"quoi": "bloqueur_absent"' <(tail -n 3 /var/lib/skyshield/journal.jsonl) && echo "Le bloqueur ne répond pas encore." || echo "SkyShield écoute le bloqueur."
