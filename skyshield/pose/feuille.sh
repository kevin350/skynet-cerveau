#!/bin/bash
# Un QR code à l'écran, à scanner avec l'iPhone sur le Wi-Fi de la maison. À l'installation, et si l'iPhone ET la feuille sont perdus.
cd /opt/skyshield && exec runuser -u skyshield -- venv/bin/python app.py /etc/skyshield/skyshield.toml feuille
