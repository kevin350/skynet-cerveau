"""Kevin est-il là ? Le Pi 4 regarde lui-même si son iPhone est sur le Wi-Fi, sans demander à Home Assistant.
Un iPhone en veille se tait : on ne ferme qu'après « absence » secondes sans le voir. Dans le doute au démarrage : dehors."""
import re, socket, subprocess, time


def voisin(ip):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as x:  # réveille la table des voisins, même sans réponse
        x.sendto(b"", (ip, 5353))
    time.sleep(1)
    return subprocess.run(["ip", "neigh", "show", ip], capture_output=True, text=True, timeout=5).stdout


def mac_de(ip, voisins=voisin):
    """L'adresse matérielle de celui qui parle en ce moment, ou rien."""
    m = re.search(r"lladdr ([0-9a-f:]{17}).*\b(REACHABLE|DELAY|PROBE|STALE)\b", voisins(ip))
    return m[1] if m else ""


class Presence:
    def __init__(s, ip="", mac="", absence=600, horloge=time.monotonic, voisins=voisin):
        s.absence, s.t, s.voisins = absence, horloge, voisins
        s.suivre(ip, mac)

    def suivre(s, ip, mac):
        s.ip, s.mac, s.vu = ip, mac.lower(), None

    def entendu(s, ip):
        """Un badge arrive : si c'est bien cet appareil, il est là, même si le Deco lui a donné une autre adresse."""
        if s.mac and mac_de(ip, s.voisins) == s.mac:
            s.ip, s.vu = ip, s.t()

    def regarder(s):
        if s.ip and s.mac:
            m = re.search(r"lladdr ([0-9a-f:]{17}).*\bREACHABLE\b", s.voisins(s.ip))
            if m and m[1] == s.mac:
                s.vu = s.t()
        return s.vu is not None and s.t() - s.vu <= s.absence
