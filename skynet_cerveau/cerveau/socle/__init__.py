"""Le socle de Skynet : une base, un format, un chemin. Voir base.py (la base), listes.py (l'état des listes), sources.py (un adaptateur par source),
savoirs.py (enrichir sans Claude), controle.py (les sept questions), lots.py (préparer, faire, vérifier, annuler), travail.py (le chemin), reprise.py (les anciens fichiers)."""
import os

from .base import Base
from .lots import Lots
from .maison import Maison
from .savoirs import Savoirs
from .sources import Registre
from .travail import Travail


class Socle:
    def __init__(self, ha, dossier=None, cerveau=None, prenom="lui", opts=None, horloge=None, maison=None):
        self.dossier = dossier
        self.base = Base(os.path.join(dossier, "skynet.db") if dossier else ":memory:", horloge)
        self.registre = Registre(self.base, opts)
        self.savoirs = Savoirs(self.base, self.registre)
        self.maison = maison or Maison(ha)
        self.lots = Lots(self.base, self.registre, self.savoirs, self.maison)
        self.travail = Travail(self.base, self.registre, self.savoirs, self.lots, cerveau, prenom)

    def tour(self):
        """Un tour de l'app : suivre la maison, puis avancer les lots. Une liste illisible n'arrête rien et n'efface rien."""
        bouge = self.travail.avancer()  # d'abord : un lot relu garde les liens de ce qu'il vient d'écrire
        lues = self.maison.suivre(self.registre, self.savoirs)
        if lues:
            bouge += [i for i in self.lots.ouverts(("pret",)) if self.lots.rafraichir(i)]
        return bouge

    def nuit(self):
        return self.savoirs.nuit(os.path.join(self.dossier, "copies") if self.dossier else None)
