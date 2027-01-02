# skynet-cerveau

Dépôt pour Home Assistant. Une app : **SkyOS cerveau** (`skynet_cerveau/`), qui lit la maison en lecture seule, réfléchit avec Claude et publie des propositions dans un capteur. Elle ne commande rien.

Aucune donnée personnelle ni clé dans ce dépôt : tout vient des réglages de l'app sur la machine.

Et un petit module (`custom_components/skyshield_mails/`), **SkyShield mails** : il réserve les commandes `imap.*` aux administrateurs et aux automatisations.
