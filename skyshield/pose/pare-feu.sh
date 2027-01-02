#!/bin/bash
# Les portes ouvertes sur le Wi-Fi de la maison, et elles seules. Appelé par les deux installateurs, avec l'adresse du Pi 4.
set -euo pipefail
ICI="$1"; L="/etc/leurres/leurres.toml"; PIEGES=""
if [ -s "$L" ]; then  # les leurres ont leurs deux adresses : rien de vrai n'y répond, pas même SSH
  lu() { python3 -c 'import sys,tomllib;print(tomllib.load(open(sys.argv[1],"rb"))[sys.argv[2]])' "$L" "$1"; }
  PIEGES="ip saddr 192.168.68.0/22 ip daddr $(lu camera) tcp dport { 23, 80, 445, 554, 2323, 5555, 8080 } accept
    ip saddr 192.168.68.0/22 ip daddr $(lu maison) tcp dport { 80, 445, 8123 } accept"
fi
cat > "/etc/nftables.conf" <<F
#!/usr/sbin/nft -f
table inet skyshield {}
delete table inet skyshield
table inet skyshield {
  chain entree { type filter hook input priority 0; policy drop;
    ct state established,related accept
    iif lo accept
    ip protocol icmp accept
    meta l4proto ipv6-icmp accept
    ip saddr 192.168.68.0/22 ip daddr $ICI tcp dport { 22, 8201 } accept
    $PIEGES
  }
}
F
nft -c -f "/etc/nftables.conf" && systemctl enable -q nftables && systemctl restart nftables
