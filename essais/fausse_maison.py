"""La maison en papier du socle, pour les essais d'ici."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "skynet_cerveau", "cerveau"))
from socle.papier import Coupure, Papier as FausseHA  # noqa: E402,F401
