"""0.61.0 — la base répond : sujets, rappels, agenda, courses, prix, mails, colis, magasins, gens, règles dites. Sans Claude.

Une phrase = une intention (une tournure) + ce dont il parle (une chose de la base) + parfois un moment. Les trois doivent être reconnus en entier :
si un seul mot reste inexpliqué, ce fichier se tait et Claude reprend. Rien n'est deviné : une réponse vient toujours d'une ligne de la base.
Une nouvelle façon de dire = une ligne dans TOURNURES. Une nouvelle chose = rien à faire, elle est déjà dans la base.
Aucun nom, lieu ni magasin du foyer ici."""
import collections
import datetime as dt
import re

import agenda
import demandes_rappels as dr
from savoir import JOURS, MOIS, liste, maj, pl, plat
from socle.base import OUVERTS
from socle.sources import cle

J2 = [plat(j) for j in JOURS]
M2 = [plat(m) for m in MOIS]
AUCUNE = {"type": "aucune", "titre": "", "quand": "", "cible": ""}
SUITE_S = 240
MAG = {"D": "au Drive", "B": "à Biocoop"}

# ---------------------------------------------------------------- les mots
POLI = re.compile(r"^(?:(?:bon|alors|ok|et|du coup|dis moi|dis donc|dis|hey|skynet|stp|s il te plait|tu peux|peux tu|est ce que tu peux|me dire|rappelle moi|juste|sinon|au fait|deja|en fait|je veux savoir|est ce que|est ce qu|non je (?:veux|voulais) dire|je (?:veux|voulais) dire) )+")
FIN = re.compile(r"(?: (?:stp|s il te plait|merci|deja|la|du coup|alors|en fait|skynet|finalement|exactement))+$")
OUTILS = set("""le la les l un une des du de d a au aux et en dans sur pour par avec mon ma mes ton ta tes son sa ses notre nos ce cet cette ces c s y il elle ils elles on je j tu me m moi nous que qu qui est sont etait sera
chez vers sujet dossier affaire rappel rappels prochain prochaine prochains dernier derniere rendez vous rdv prevu prevue prevus chose truc histoire projet""".split())
VERBES = set("""arrive arrivent arrivera vient viennent passe passent tombe commence debute finit va vais allons vont dois doit faut prevois compte fais fait faire aller lieu recoit recois recevons voit vois sors sort""".split())
PAREIL = {"coiffeur": ("barber", "barbier", "coupe"), "toubib": ("docteur", "dr"), "medecin": ("docteur", "dr"), "docteur": ("dr",), "ophtalmo": ("ophtalmologue", "ophtalmologie"), "clim": ("climatisation",), "elec": ("electricite",),
          "electrique": ("electricite",), "resto": ("restaurant",), "anniv": ("anniversaire",), "anniversaire": ("anniv",), "voiture": ("auto",), "appt": ("appartement",), "litiere": ("litiere",), "banque": ("bank",)}


def racine(m):
    for f in ("eront", "erons", "erai", "era", "ent", "er", "ez", "ee", "es", "e", "s", "x"):
        if len(m) - len(f) >= 4 and m.endswith(f):
            return m[:-len(f)]
    return m


def va_avec(m, mots):
    """Ce mot dit nomme-t-il un des mots de la chose ? Au pluriel ou non, conjugué ou non ; un début de mot d'au moins quatre lettres suffit (« clim »)."""
    if m in mots:
        return True
    r = racine(m)
    if m.isdigit() or len(r) < 4:
        return any(x in mots for x in PAREIL.get(m, ())) or len(m) == 3 and any(racine(x) == m for x in mots)
    return any(x.startswith(r) for x in mots if not x.isdigit()) or any(x in mots for x in PAREIL.get(m, ()))


def utiles(x, verbes=False):
    return [m for m in plat(x).split() if m not in OUTILS and not (verbes and m in VERBES)]


# ---------------------------------------------------------------- dire
def euros(x):
    return f"{x:,.2f} €".replace(",", "\u202f").replace(".", ",")


OUVRIR = "Ouvrir mes rappels"  # le même mot partout


def rep(ess, sous="", lignes=(), source="Ce que je garde", detail="", choix=(), copier=(), **k):
    lignes = [l for l in lignes if l and l.get("quoi")][:12]
    txt = ess + ("." if ess[-1:] not in ".?!:" else "") + (f" {sous}" + ("." if sous[-1:] not in ".?!" else "") if sous else "") + "".join(f"\n· {(l.get('quand') + ' : ') if l.get('quand') else ''}{l['quoi']}" for l in lignes)
    court = ess + ("." if ess[-1:] not in ".?!:" else "") + (f" {sous}" if sous else " " + ", ".join(l["quoi"] for l in lignes[:3]) if lignes else "")
    r = {"essentiel": ess, "sous": sous, "lignes": lignes, "sait": True, "bouton": "", "action": dict(AUCUNE), "texte": txt, "texte_court": court[:400], "sources": [{"quoi": source, "detail": detail}]}
    if copier:
        r["a_copier"] = [{"libelle": a, "valeur": b} for a, b in copier]
    if choix:
        r["maison"] = {"genre": "preciser", "choix": [{"nom": n, "phrase": p, "mot": "Voir"} for n, p in choix[:3]]}
    return dict(r, **k)


class Autrement(str):
    """La même demande, dite comme le reste de l'app la connaît déjà."""


class Gestes(list):
    """Ce qu'il faut écrire : passe par le chemin unique (proposition, porte, relecture, Annuler)."""
    def __init__(self, L, dit, clair=False):
        super().__init__(L)
        self.dit, self.clair = dit, clair


# ---------------------------------------------------------------- les tournures : (nom, tôt ?, expression). {x} : ce dont il parle ; {q} : un moment.
Q = r"(?:quand|a quelle heure|quel jour|quelle date|quelle heure)"
X = r"(?P<x>.+?)"
AVOIR = r"(?:j ai|on a|il y a|y a|j aurais|as tu|a t on)"
TOURNURES = [
    # -- les sujets
    ("ajouter_sujet", 1, r"(?:cree|creer|ajoute|fais|nouveau|commence|demarre)(?: moi)?(?: (?:un|le))?(?: nouveau)? sujet (?:pour |sur |de |nomme |appele )?" + X),
    ("lier", 1, r"(?:lie|relie|mets|range|ajoute|rattache) (?:le |mon )?rappel (?:de |du |pour |sur )?" + X + r" (?:au|a|dans|avec) (?:le |la |l )?(?:sujet |dossier )(?:de |du |la |le |l )?(?P<y>.+)"),
    ("noter_sujet", 1, r"(?:note|ajoute|ecris|mets)(?: une note)? (?:dans|sur|au|pour) (?:le |la |l )?(?:sujet |dossier )(?:de |du |la |le |l )?" + X + r" (?:que|qu) (?P<y>.+)"),
    ("attendre", 1, r"(?:j attends|on attend) (?:une reponse|un retour|des nouvelles|un devis|le devis|la reponse|le retour) (?:de |du |des |d )(?P<y>.+?) (?:pour|sur|concernant) (?:le |la |l |les )?" + X),
    ("sujet_fini", 1, r"(?:le sujet |le dossier )?" + X + r" (?:c est|est) (?:regle|termine|fini|boucle|clos|resolu)"),
    ("attentes", 1, r"(?:qui (?:doit|devait) (?:me |nous )(?:repondre|recontacter|rappeler)|(?:j|on) attends? (?:une |des |quelles? )?(?:reponses?|nouvelles|retours?) (?:de|d) qui|(?:j|on) attends? qui|(?:mes|les) (?:attentes|reponses attendues|relances)|qui (?:est ce que )?(?:j|on) attends?|de qui (?:j|on) attends? (?:une |des )?(?:reponses?|nouvelles))"),
    ("sujets", 1, r"(?:quels? (?:sont|est) |c est quoi |j ai quoi comme |quoi de neuf (?:dans|sur) |ou en sont |(?:fais moi )?(?:le |un )?point sur )?(?:tous )?(?:mes|les|nos) (?:sujets|dossiers|projets)(?: (?:en cours|ouverts|du moment|de la semaine|a suivre))*|(?:j ai|il y a) (?:combien de|quels) (?:sujets|dossiers|projets)(?: (?:en cours|ouverts))?|combien de (?:sujets|dossiers)(?: (?:en cours|ouverts))?|quels (?:sujets|dossiers|projets) sont (?:en cours|ouverts)"),
    ("dorment", 1, r"(?:quels? |mes |les )?(?:sujets?|dossiers?|projets?) (?:qui )?(?:n avance(?:nt)? pas|dorment|trainent|sont bloques|bloques|sans rien de prevu|a l arret)|qu est ce qui (?:n avance pas|traine|bloque)"),
    ("point", 1, r"(?:ou en (?:est|sont)|on en est ou|ou on en est|ou (?:j|on) en (?:suis|est)|ou en est on)(?: (?:avec|pour|sur|de|du))?(?: " + X + r")?"),
    ("point", 1, X + r" (?:on en est ou|ca en est ou|ou en est on|ca avance|ca donne quoi|ca dit quoi|tu en es ou|c est en cours)"),
    ("point", 1, r"(?:il se passe quoi|il y a du nouveau|du nouveau|du neuf|quoi de neuf|des nouvelles|j ai des nouvelles|ca avance|ca donne quoi) (?:du cote (?:de|du) |cote |avec |pour |sur |de |du |des |dans |chez )(?:la |le |les |l )?" + X),
    ("point", 1, r"(?:fais (?:moi )?|refais (?:moi )?)?(?:un |le |petit )*(?:point|resume|recap) (?:sur|de|du|pour) " + X),
    ("point", 1, r"(?:resume|recapitule|ouvre|affiche|montre|voir)(?: moi)? (?:le |mon )?(?:sujet|dossier|projet) " + X),
    ("etape", 1, r"(?:c est quoi |quelle est |quoi )?(?:la |ma )?(?:prochaine|suite|suivante)(?: etape| chose a faire| action)?(?: (?:pour|de|du|sur|avec) " + X + r")?"),
    ("etape", 1, r"(?:il (?:me )?reste quoi|qu est ce qu il (?:me )?reste|il y a encore quoi|qu est ce que je dois|je dois|j ai quoi|qu est ce que j ai|qu est ce qu il faut|il faut)(?: encore)?(?: a)?(?: faire)?(?: quoi)? (?:pour|sur|avec|concernant) " + X),
    ("attend_sujet", 1, r"(?:on|j|tu) attends? (?:quoi|qui)(?: (?:pour|de|du|sur|avec) " + X + r")?|qu est ce qu on attend(?: (?:pour|de|du|sur|avec) " + X.replace("<x>", "<x2>") + r")?"),
    ("numero", 1, r"(?:c est quoi |quel est |redonne moi |j ai besoin (?:de|du) )?(?:le |la |mon )?(?:numero|reference|ref|n)(?: (?:de|du|d))?(?: (?:dossier|contrat|client|commande|reclamation))?(?: (?:de|du|chez|pour|d))? " + X),
    ("montant", 1, X + r" (?:me|nous) doi(?:t|vent)(?: encore)? combien|combien (?:me|nous) doi(?:t|vent)(?: encore)? (?P<x2>.+)|combien (?P<x3>.+) (?:me|nous) doi(?:t|vent)"),
    ("devis", 1, r"(?:c est quoi |il dit quoi |il est a combien |ou est |j ai )?(?:le |un )devis (?:de|du|pour) " + X + r"(?: (?:il dit quoi|est a combien|c est combien))?"),
    # -- magasins
    ("magasins", 1, r"(?:c est quoi |quels sont )?(?:mes|les) magasins(?: (?:habituels|enregistres))?"),
    ("horaires", 1, r"(?:c est quoi |quels sont |donne moi )?(?:les |l )?(?:horaires?|heures d ouverture)(?: d ouverture)? (?:de|du|des|d|chez)(?: la| le| l)? " + X),
    ("horaires", 1, X + r" (?:c |il |ca )?(?:est |sera )?(?:ouvre|ouvert|ouverte|ouvrent|ferme|fermee|ferment)(?: encore)?(?: (?:quand|jusqu a quand|jusqu a quelle heure|a quelle heure|a quel moment|quels jours|maintenant|la))?"),
    ("horaires", 1, r"(?:a quelle heure|quand|jusqu a quelle heure|jusqu a quand|quels jours)(?: est ce que?)? (?:ouvre|ferme|est ouvert|est ferme)(?: (?:le|la|l))? " + X),
    ("horaires", 1, r"(?:a quelle heure|quand|jusqu a quelle heure|jusqu a quand) (?:le |la |l )?" + X + r" (?:ouvre|ferme|est ouvert|est ferme)"),
    ("adresse", 1, r"(?:c est quoi |quelle est |redonne moi )?(?:l |la )?adresse (?:de|du|des|d|chez)(?: la| le| l)? " + X),
    # -- agenda du foyer
    ("a_table", 1, r"(?:on (?:est|sera|serait)|nous (?:serons|sommes)|vous etes) combien(?: a table| en tout| au total)?|combien (?:on est|on sera|de personnes|d invites|sera t on)(?: a table| en tout)?|il y a combien de (?:personnes|monde|invites)|on (?:recoit|attend) combien(?: de (?:personnes|monde|gens|invites))?"),
    ("invites", 1, r"(?:qui (?:vient|passe|est ce qu on recoit|on recoit|est invite)|on (?:recoit|a|attend) (?:qui|du monde|des invites)|c est quand qu on (?:recoit|a du monde)|on a du monde quand|quand est ce qu on (?:recoit|a du monde))(?: a la maison| (?:a )?manger| a (?:dejeuner|diner))?"),
    ("quand", 1, r"(?:c est )?quand (?:est ce )?qu on recoit " + X + r"|on recoit (?P<x2>.+) quand"),
    ("repas", 1, r"(?:on mange quoi|on fait quoi a manger|qu est ce qu on mange|il y a quoi a manger|c est quoi le (?:repas|menu)|le (?:repas|menu)(?: c est quoi)?)(?: pour " + X + r")?"),
    ("manque", 1, r"(?:il (?:nous |me )?manque quoi|qu est ce qu il (?:nous |me )?manque|il (?:nous |me )?reste quoi a (?:faire|prevoir|preparer)|tout est (?:pret|ok|bon)|on a tout|on est prets|il faut prevoir quoi|qu est ce qu il faut prevoir)(?: pour(?: " + X + r")?)?"),
    ("planning", 1, r"(?P<p>je|tu|elle|\w+) (?:(?:ne )?(?P<v>travaille|bosse|suis au bureau|est au bureau|suis en teletravail|est en teletravail|suis off|est off|suis en conge|est en conge|suis de repos|est de repos|est au boulot|suis au boulot))(?: (?:quand|quels jours))?"),
    ("planning", 1, r"(?:c est quoi |quels sont )?(?:mes|les) (?:jours|journees) (?:de |d )?(?P<v>bureau|teletravail|off|repos)()"),
    # -- courses
    ("liste", 1, r"(?:il (?:me|nous) reste quoi|qu est ce qu il (?:me|nous) reste|j ai quoi|on a quoi|il y a quoi|qu est ce qu il faut|il faut) a? ?(?:acheter|prendre)(?: quoi)?(?: (?:au magasin|en courses))?"),
    ("total", 1, r"(?:c est quoi |quel est )?(?:le )?(?:total|prix|montant|cout) (?:de |des |d )?(?:la |ma |mes |nos |les )?(?:liste(?: de courses)?|courses|panier)|(?:ca va (?:me |nous )?couter|ca (?:me |nous )?(?:coutera|fera|fait)|il y en a pour|j en ai pour|on en a pour)(?: a peu pres| environ)? combien(?: (?:les |la |de |pour les |pour la )?(?:courses|liste|panier)(?: de courses)?)?|combien (?:vont couter|coute|coutent|va couter) (?:les courses|la liste|ma liste)(?: de courses)?"),
    ("depense", 1, r"(?:combien (?:est ce qu |est ce que )?(?:on a|j ai|on)|(?:on a|j ai)) (?:depense|paye|claque|mis)(?: combien)?(?: (?:de|en|dans les|pour les) courses)?(?P<m>(?: (?:a|au|chez|en|dans le))? (?:biocoop|drive|intermarche|inter))?(?: (?:de|en|dans les|pour les) courses)?"),
    ("dernier_drive", 1, r"(?:(?:j ai|on a) (?:achete|pris|commande) quoi|il y avait quoi|qu est ce (?:que j ai|qu on a) (?:achete|pris|commande)|c est quoi|combien (?:a coute|coutait))(?: au| dans le| sur le| le)? dernier (?P<m>drive|biocoop|ticket)|(?:le |mon )?dernier (?P<m2>drive|ticket(?: (?:de |a |du )?biocoop)?|biocoop|passage a biocoop)(?: (?:il )?(?:a coute|coutait|etait a|c etait) combien| (?:il y avait|avait) quoi| c etait quand)?"),
    ("promos", 1, r"(?:(?:c est quoi|quelles sont|il y a quoi comme|il y a|y a|montre|donne moi) )?(?:t il )?(?:les |des )?promos?(?: (?:au|du|de|en ce moment|cette semaine|drive|intermarche|le))*(?: (?:sur |pour )?(?:la |le |les |l |du |des )?" + X + r")?"),
    ("achat", 1, r"(?:c est quand )?(?:la )?derniere fois (?:que |qu )?(?:j ai|on a) (?:achete|pris|commande)(?: du| de la| des| de l| un| une| le| la| les)? " + X + r"(?: c etait quand)?"),
    ("achat", 1, r"(?:j ai|on a) (?:achete|pris|commande)(?: du| de la| des| de l| un| une| le| la| les)? " + X + r" quand|quand (?:est ce qu |est ce que )?(?:on a|j ai) (?:achete|pris|commande)(?: du| de la| des| de l| un| une| le| la| les)? (?P<x2>.+)"),
    ("moins_cher", 0, r"(?:c est |ou est ce que c est |on trouve )?moins cher ou(?: pour)?(?: la| le| les| l)? " + X + r"|(?:la |le |les |l )?(?P<x2>.+?) (?:c est |est |sont )?(?:moins cher|le moins cher) (?:ou|a quel endroit)|ou (?:est|sont) (?:la |le |les |l )?(?P<x3>.+?) (?:le |les )?moins cher(?:s)?"),
    ("prix", 0, r"(?:(?:ca|c) )?(?:est |coute |coutent )?combien(?: ca)?(?: coute| coutent)? (?:un |une |des |du |de la |de l |la |le |les |l )?" + X + r"(?P<m> (?:a|au|chez) (?:biocoop|drive|intermarche))?"),
    ("prix", 0, r"(?:c est quoi |quel est )?(?:le |les )?prix (?:du kilo |au kilo )?(?:du |de la |de l |des |d |de |d un |d une )?" + X + r"(?P<m> (?:a|au|chez) (?:biocoop|drive|intermarche))?"),
    ("prix", 0, r"(?:la |le |les |l )?" + X + r" (?:(?:est|sont) a|c est|ca coute|coutent|coute) combien(?P<m> (?:a|au|chez) (?:biocoop|drive|intermarche))?"),
    ("racheter", 0, r"(?:quand (?:est ce qu |est ce que )?(?:il faut|je dois|on doit|faudra)|il faut|je dois|on doit) racheter(?: du| de la| des| de l| un| une| le| la| les)? " + X + r"(?: quand)?|(?:on a|j ai|il (?:nous |me )?reste)(?: t on)? (?:encore |toujours |assez )?(?:du|de la|des|de l|de|d) (?P<x2>.+)"),
    ("habituel", 0, r"(?:c est quoi |quel est |quelle est )?(?:mon|ma|notre|nos|mes|le|la|les) " + X + r" (?:habituel(?:le)?s?|d habitude)|(?:je prends|on prend|on achete) quoi comme (?P<x2>.+?)(?: d habitude)?|quelle marque (?:de |d )(?P<x3>.+)"),
    ("rayon", 1, r"(?:la |le |les |l )?" + X + r" (?:c est |ca va |je (?:la |le |les )?mets |on (?:la |le |les )?(?:prend|met) )?(?:au drive ou (?:a )?biocoop|a biocoop ou (?:au )?drive|drive ou biocoop|biocoop ou drive)"),
    ("rayon", 0, r"(?:la |le |les |l )?" + X + r" (?:c est ou|c est a (?:biocoop|drive) ou au drive|c est drive ou biocoop|on (?:la |le |les |l )?(?:prend|achete) ou|je (?:la |le |les |l )?(?:prends|achete) ou|ca s achete ou)|(?:on|je) (?:achete|prends?) ou (?:la |le |les |l |du |des |de la )?(?P<x2>.+)|ou (?:est ce qu |est ce que )?(?:on|je) (?:achete|prends?) (?:la |le |les |l |du |des |de la )?(?P<x3>.+)"),
    # -- colis (avant les mails : « le yoyo est arrivé »)
    ("colis_jour", 1, r"(?:quels? colis|qu est ce qui|il y a quoi qui|c est quoi qui|quoi)(?: (?:est ce que je|je))?(?: (?:arrive(?:nt)?|est|sont|va|vont|a ete|ont ete|recois|dois recevoir|etre|livres?|livree?|arrives?))+|(?:mes |les |des )?(?:colis|livraisons)(?: (?:livres|qui arrivent|qui est arrive|prevus))?|(?:j ai|on a) (?:recu quoi comme colis|des colis|un colis)|(?:j|on) attends? (?:combien de |quels? |quoi comme )colis|(?:mon|mes|le|les) colis (?:arrive(?:nt)?|arriveront|est|sont|c est)(?: (?:quand|ou|arrives?|livres?))*|il y a quoi dans (?:mes|les|mon|le) colis"),
    # -- gens et règles dites
    ("qui", 0, r"(?:c est qui|qui est|c est quoi)(?: deja)? (?:le |la |l |ce |cette )?" + X),
    ("goutes", 1, r"(?P<p>on|je|\w+) (?:n |ne )?aimes? pas quoi(?: comme (?P<f>\w+))?|qu est ce qu(?:e|on)? ?(?P<p2>je|on|\w+)? (?:n |ne )?aimes? pas"),
    ("aime", 1, r"(?P<p>je|j|on|\w+) aimes? (?:pas )?(?:la |le |les |l |du |des )?" + X),
    ("sais", 1, r"(?:tu sais quoi|qu est ce que tu sais|tu as quoi|tu as note quoi) (?:sur|de|du|a propos de)(?: la| le| les| l)? " + X + r"|(?:c est quoi |quelle est )?(?:la |ma |notre |les )?regles? (?:pour|de|du|sur)(?: la| le| les| l)? (?P<x2>.+)"),
    ("gardes", 1, r"(?:tu (?:me )?gardes quoi|qu est ce que tu (?:me )?gardes|(?:montre |affiche )?ce que tu (?:me )?gardes)(?: pour (?:moi|nous))?"),
    ("dit", 1, r"(?:qu est ce que je t ai|je t ai) (?:demande|dit|note|ecrit)(?: quoi)?|(?:c est quoi |montre )?mes (?:dernieres )?demandes"),
    # -- mails
    ("mails_jour", 1, r"(?:qui (?:est ce qui )?m a ecrit|(?:j ai )?(?:recu quoi|quoi) comme mails?|j ai (?:recu|eu)(?: quoi comme| des| quels| combien de)? mails?(?: (?P<i>importants?|a traiter|interessants?))?|(?:quels |les |mes |des )mails?(?: (?P<i2>importants?|a traiter))?(?: (?:recus|recu|arrives))?|il y a (?:eu )?(?:quoi comme|des) mails?(?: (?P<i3>importants?))?)"),
    ("mails", 1, r"(?:j ai |il y a |on a )?(?:recu |eu )?(?:un |des |le |les |mes |ce |quels )?(?:derniers? |nouveaux? )?(?:mails?|messages?|courriers?) (?:de|du|des|d|avec|sur|chez|venant de)(?: la| le| les| l)? " + X + r"(?: (?:il )?(?:disait|dit|disaient) quoi)?"),
    ("mails", 1, r"(?:il disait quoi|ca disait quoi|il dit quoi|elle disait quoi|cherche|trouve|retrouve|montre|ouvre|affiche|lis)(?: moi)?(?: (?:le|un|les|des|mon|mes))?(?: derniers?)? (?:mails?|messages?)(?: (?:de|du|des|d|avec|sur|chez|venant de)(?: la| le| les| l)?)? " + X),
    ("repondu", 1, X + r" (?:(?:m|nous|t) )?a (?:repondu|ecrit|reecrit|rappele|envoye (?:un mail|quelque chose))(?: quoi)?|(?:j ai|on a) (?:une |la )?reponse (?:de|du|des)(?: la| le| les| l)? (?P<x2>.+)"),
    # -- les rappels et les jours
    ("mis_au", 1, r"(?:(?:tu as|t as|on a|j ai) (?:mis|note|prevu|garde|pose|laisse) quoi|qu est ce que (?:tu as|t as|j ai) (?:mis|note|prevu|garde|pose)|(?:tu as|t as) quoi)(?: (?:au|pour|a|le|la))*(?: (?P<j>[0-3]?\d))?"),
    ("bien_mis", 1, r"(?:est ce que )?(?:tu as|t as|c est|tu m as) (?:bien |toujours |encore )*(?:mis|note|garde|laisse|prevu|pose)(?: bien)? (?:le |la |les |l |mon |ma )?" + X + r"(?: (?:le|au|pour le) (?P<j>[0-3]?\d))?"),
    ("neuf", 1, r"quoi de neuf|(?:qu est ce qui est|c est quoi|il y a quoi|quoi)(?: de| d)?(?: plus)? (?:urgent|important|presse|prioritaire)|(?:mes |les )(?:urgences|priorites)|je (?:dois )?commence(?:r)? par quoi|par quoi (?:je )?(?:dois je )?commence(?:r)?"),
    ("rdvs", 1, r"(?:c est quoi |quels sont |j ai quoi comme |j ai des |il y a des )?(?:mes |les |nos )?(?:prochains? )?(?:rendez vous|rdv)(?: (?:a venir|prevus|medicaux|du mois))?"),
    ("quand", 1, r"(?:c est (?:quand|quoi) |quand est )?(?:mon |ma |le |la |les )?(?:prochain |prochains |prochaine )?(?:rendez vous|rdv) (?:de |d |du |chez |avec |pour |des )?(?:le |la |l )?" + X),
    ("quand", 1, r"(?:j ai|on a) (?:un )?(?:rendez vous|rdv) quand (?:a |au |chez |avec |pour )?" + X + r"|(?:j ai|on a) (?:un )?(?:rendez vous|rdv) (?:a |au |chez |avec |pour )?(?P<x2>.+) quand"),
    ("quand", 1, r"(?:je|on) (?:dois|doit|vais|va|passe) (?:aller )?(?:a|au|aux|chez) " + X + r" " + Q),
    ("commande", 1, r"(?:(?:je (?:dois )?|on (?:doit )?|il faut )(?:passe[rs]?|fai[ts]|faire) (?:la |ma )?commande(?: (?:au |du |le )?(?:drive|intermarche))?(?: (?:quand|avant quand))?(?: (?:au |du |le )?(?:drive|intermarche))?|(?:c est )?quand (?:est )?(?:la |ma |le )?(?:prochaine? )?(?:commande|drive)|(?:le |mon )?prochain drive(?: c est quand)?|(?:j ai|on a) jusqu a quand pour (?:le drive|commander|la commande))"),
    ("retard", 1, r"(?:qu est ce que j ai|j ai quoi|c est quoi|il y a quoi|quoi)(?: de| d)?(?: en| qui est en)? retard|qu est ce qui est en retard"),
    ("combien_rappels", 1, r"(?:il (?:me |m en )?reste|j ai|on a|il y a) combien (?:de |d )?(?P<k>rappels|choses a faire|trucs a faire|routines)(?: a faire)?|combien (?:de |d )(?P<k2>rappels|choses a faire|routines)(?: (?:il me reste|j ai|a faire))?"),
    ("libre", 1, r"(?:je suis|on est|nous sommes|tu es|suis je)(?: (?:libre|libres|dispo|dispos|disponible|disponibles|pris|occupe|occupes))|(?:j ai|on a|il y a)(?: t il)? (?:rien|quelque chose|un truc|des choses|un trou|du temps)(?: (?:de prevu|a faire|prevu))?"),
    ("jour", 1, r"(?:(?:je (?:dois )?(?:fais|faire)|on (?:doit )?(?:fait|faire)|j ai|on a|il y a|c est) quoi|qu est ce (?:que j ai|qu on a|qu il y a|que je fais|qu on fait|que je dois faire|qu on doit faire|qu il se passe)|(?:c est quoi )?(?:mon |le |ma |notre )?(?:programme|planning|agenda|journee)|(?:c est quoi |quels sont |montre moi )?(?:tous )?(?:mes|les) (?:rappels|choses a faire|trucs a faire)|ce que j ai|un truc a faire|des trucs a faire|quoi)(?: (?:de prevu|a faire|prevu|au programme|de beau|(?:en|comme|dans) (?:mes |les )?rappels?|rappels?))*"),
    ("rappels_sur", 1, r"(?:j ai |il y a |on a |tu as |c etait quoi |c est quoi |montre |quels sont )?(?:deja )?(?:un |une |le |mon |mes |les |des )?rappels?(?: deja)? (?:qui (?:parle(?:nt)?|concerne(?:nt)?) (?:de |du |d )?|pour |sur |de |du |des |d |avec |chez )(?:la |le |les |l )?" + X),
    ("quand", 0, r"(?:c est|c etait|ce sera|est ce que c est)? ?" + Q + r"(?: est ce que?)?(?: (?:est|sont|c est|sera|a lieu))? " + X),
    ("quand", 0, X + r" (?:(?:c |il |elle |ils |elles )?(?:est|sont|sera|etait|c est) )?(?:prevue?s? )?(?:pour )?" + Q),
    ("ou", 0, r"(?:c est|ca se passe|on va|je dois aller) ou " + X + r"|ou (?:est|se trouve|a lieu|se passe) (?P<x2>.+)|(?P<x3>.+?) (?:c est|ca se passe|a lieu|sont|est) ou"),
    ("arrive", 0, r"(?:est ce que )?" + X + r" (?:est|sont) (?:bien )?(?:arrivee?s?|livree?s?|la)|(?:j ai|on a) (?:bien )?recu (?P<x2>.+)"),
    # -- petites écritures
    ("fait", 0, r"(?:j ai|on a|je viens de?|c est bon j ai) (?P<x>(?:appel|relanc|envoy|pay|command|recuper|ecri|termin|regl|valid|telecharg|rendu|depos|pris|nettoy|chang|rempli|poste|rappel)\w* .+)"),
    ("nombre", 1, r"(?:finalement |en fait |du coup )?(?:on (?:sera|est|va etre)|nous serons) (?:finalement )?(?P<n>\d{1,2})(?: a table| en tout| personnes)?"),
    ("heure_ev", 0, r"(?:finalement |en fait )?" + X + r" (?:arrive(?:nt)?|viennent|vient|arrivera|arriveront|commence) (?:plutot |finalement )?a (?P<h>\d{1,2} ?h(?:eures?)? ?(?:\d{2})?)(?: finalement| plutot)?"),
    ("annuler_ev", 1, r"(?:annule|supprime|enleve|retire)(?: la visite de| la venue de| la reception de| la sortie)? " + X),
    ("idee", 1, r"(?:(?:note |ajoute |garde )?(?:une |l )?idee (?:de )?cadeau)(?: pour)? (?P<p>\w+)(?: :| ,)? (?P<x>.+)"),
    ("idee_libre", 1, r"(?:garde|note|retiens)(?: moi)? (?:l |une )?idee (?:de |d |:)?(?P<x>.+)"),
    # -- depuis ce qu'il a sous les yeux
    ("ici_quand", 1, r"(?:c est (?:prevu )?|ca commence |ca arrive |il est |elle est )?" + Q + r"(?: (?:deja|ca|exactement))?|quand (?:c est|est ce que c est)"),
    ("ici_point", 1, r"(?:ca|ou ca|on|ou on) en est(?: ou)?|ou en est on|ca avance|ca donne quoi|du nouveau|resume(?: moi)?(?: ca)?|(?:fais (?:moi )?)?(?:le |un )?(?:point|resume)|et (?:ensuite|apres)"),
    ("ici_ou", 1, r"(?:c est ou|ou (?:c est|est ce que c est)|(?:c est quoi )?l adresse)(?: deja)?"),
    ("bien", 1, r"(?:c est |tout )?(?:vu|parfait|super|genial|top|nickel|enorme|note)|(?:comme ca |la )c est (?:parfait|super|genial|top|nickel|enorme|tres bien)|bien vu|bien joue"),
    # -- la maison, dite autrement
    ("en_route", 1, r"(?P<p>(?!est\b)\w+) (?:est )?(?:elle |il |t elle |t il )?(?:est )?(?:bientot )?(?:en route|en chemin|sur la route|sur le retour)|est (?P<p2>elle|il) (?:en route|en chemin|sur la route)"),
    ("position", 1, r"(?:tu as |tu connais |donne moi |c est quoi )?(?:la )?(?:position|localisation)(?: gps)? (?:de |d )(?P<p>\w+)"),
    ("tous_volets", 1, r"(?P<a>.*\b)?les (?P<n>\d{1,2}) volets(?P<b> .+)?"),
    # -- la règle qu'il a dite répond mot pour mot
    ("dit_un_jour", 1, X + r" a quelle heure|a quelle heure (?P<x2>.+)"),
]
TOURNURES = [(n, bool(t), re.compile("^(?:" + e + ")$")) for n, t, e in TOURNURES]
SEULS = {"sujets", "dorment", "attentes", "magasins", "liste", "total", "gardes", "goutes", "ajouter_sujet", "lier", "noter_sujet", "attendre", "sujet_fini", "idee", "idee_libre", "fait", "qui", "habituel", "rayon", "moins_cher", "aime"}
ECRIT = {"ajouter_sujet", "lier", "noter_sujet", "idee", "idee_libre"}  # ce qu'il dicte se garde tel quel : un jour dedans n'est pas un moment
PARTIE = {"matin": (0, 12), "matinee": (0, 12), "midi": (11, 14), "apres midi": (12, 18), "soir": (18, 24), "soiree": (18, 24)}


class Local:
    def __init__(self, c, log=print):
        self.c, self.log, self.av = c, log, None

    # ------------------------------------------------------------ l'entrée
    def repondre(self, texte, n, tot, ctx=None):
        """→ une réponse toute faite, « Autrement » (la même demande, dite autrement), « Gestes », ou None. tot : avant que la maison essaie."""
        P = self.c.pont
        if not P.actif() or not P.s or "\n" in texte or len(texte) > 200:
            return None
        with P.v:
            P.suivre()
            self.b, self.sav, self.n, self.auj, self.ctx = P.s.base, P.s.savoirs, n, n.date(), ctx
            self.lots, self.brut = P.s.lots, texte
            return self._lire(plat(texte), tot)

    def _lire(self, t, tot):
        t = FIN.sub("", POLI.sub("", t + " ").strip()).strip()
        t = re.sub(r"^qu est ce que (?:c est (?:que )?)?quoi ", "c est quoi ", t)
        if not t:
            return None
        s = self._suite(t) if tot else None
        for x in [s] if s else [t]:
            D, facon, reste, partie = self.moment(x)
            r = re.sub(r"^(?:et|pour|de|du|le|la|l|#) (?=#|$)", "", re.sub(r"\s+", " ", reste)).strip()
            sans = re.sub(r"\s+", " ", re.sub(r"(?:\b(?:pour|de|du|d|le|la|ce|cette|en) )?#", " ", r)).strip()
            for nom, tard, e in TOURNURES:
                if tard != bool(tot):
                    continue
                m = e.match(x) if nom in ECRIT else e.match(sans if D else x) or e.match(re.sub(r"^(?:re)?(?:donne|montre|affiche|dis)(?: moi)? ", "", sans if D else x))
                if not m:
                    continue
                g = {k: v for k, v in m.groupdict().items() if v}
                g["x"] = (g.get("x") or g.get("x2") or g.get("x3") or "").strip()
                if D and nom in SEULS - ECRIT - {"fait"}:
                    continue
                try:
                    y = getattr(self, "i_" + nom)(g, D, facon, partie)
                except Exception as ex:  # une réponse ratée ici n'empêche jamais Claude de répondre
                    self.log(f"local : {nom} :", type(ex).__name__, ex)
                    continue
                if y is not None:
                    self.quoi = nom
                    if not isinstance(y, Gestes):
                        self.av = {"t": x, "x": g["x"], "q": self.dit_q, "le": self.n, "brut": plat(self.brut)}
                    return y
        return None

    def _suite(self, t):
        """« et jeudi », « et pour la clim », « et à Biocoop » : la même question, sur autre chose. Seulement si c'est ce fichier qui vient de répondre."""
        a = self.av
        der = (self.c.etat.get("echanges") or [{}])[-1]
        if not a or plat(der.get("question")) != a["brut"] or (self.n - a["le"]).total_seconds() > SUITE_S or not re.match(r"^et\b", plat(self.brut)) or len(t.split()) > 6:
            return None
        D, _, reste, partie = self.moment(t)
        r = re.sub(r"[# ]+", " ", reste).strip()
        if D and not r and a["q"]:
            return a["t"].replace(a["q"], self.dit_q)
        if D and not r:
            return a["t"] + " " + self.dit_q
        x = re.sub(r"^(?:pour|avec|sur|chez|de|du|des|la|le|les|l) ", "", re.sub(r"^(?:pour|avec|sur|chez|de|du|des) ", "", r))
        return a["t"].replace(a["x"], x) if x and a["x"] and not D else None

    # ------------------------------------------------------------ les moments
    def moment(self, t):
        """→ (jours, façon, phrase avec # à la place du moment, partie du jour). self.dit_q : le moment tel qu'il l'a dit."""
        a, D, f, partie, mots = self.auj, [], "", None, []
        for x, d in ((r"(?:au |pour le |le |du )?(?:nouvel an|jour de l an|reveillon(?: du nouvel an)?|31 decembre)", None), (r"(?:ce |en |au |du |de ce |le )?mois(?: ci| en cours)?(?= |$)(?! (?:dernier|prochain|d))", "mois"), (r"(?:le |du |au )?mois dernier", "avant"), (r"(?:le |du |au )?mois prochain", "apres"),
                     (r"(?<!\d )(?<!er )(?:en |de |d |au mois de |au mois d )?(" + "|".join(M2) + r")(?: \d{4})?", "nom"), (r"(?:cette|la) semaine derniere|la semaine passee", "semp"), (r"hier(?: soir| matin)?", "hier"), (r"ces (?:jours|temps) ci|en ce moment|bientot|prochainement", "bientot")):
            m = re.search(r"\b" + x + r"\b", t)
            if not m:
                continue
            if d == "mois" and not re.search(r"\b(?:ce|du|de ce) mois\b", m[0]):
                continue
            if d is None:
                s = dt.date(a.year, 12, 31)
                D, f = [s, s + dt.timedelta(days=1)] if "31" not in m[0] else [s], "suite"
            elif d in ("mois", "avant", "apres", "nom"):
                y, k = a.year, a.month
                if d == "avant":
                    y, k = (y - 1, 12) if k == 1 else (y, k - 1)
                elif d == "apres":
                    y, k = (y + 1, 1) if k == 12 else (y, k + 1)
                elif d == "nom":
                    k = M2.index(m[1]) + 1
                    y = y if k >= a.month else y + 1
                p, z = dt.date(y, k, 1), dt.date(y + (k == 12), k % 12 + 1, 1)
                D, f = [p + dt.timedelta(days=i) for i in range((z - p).days)], "mois"
            elif d == "semp":
                l = a - dt.timedelta(days=a.weekday() + 7)
                D, f = [l + dt.timedelta(days=i) for i in range(7)], "sem"
            elif d == "hier":
                D, f = [a - dt.timedelta(days=1)], "jours"
            else:
                D, f = [a + dt.timedelta(days=i) for i in range(8)], "sem"
            mots, t = [m[0]], t[:m.start()] + "#" + t[m.end():]
            break
        if not D:
            t0 = t
            D, f, r = agenda.dates(t, a, self.n.hour)
            if f == "tous":
                D = []
            if D:
                k = t0.split()
                y = r.split()
                i = next((i for i, w in enumerate(y) if w == "#"), 0)
                z = len(y) - 1 - next((i for i, w in enumerate(reversed(y)) if w == "#"), 0)
                mots, t = [" ".join(k[i:len(k) - (len(y) - 1 - z)])], r
        m = re.search(r"\b(?:# )?(?:dans l |l |au |dans la |le |en |ce |cet )?(apres midi|matinee|matin|soiree|soir|midi)\b", t) if D else re.search(r"\bce (matin|soir)\b", t)
        if m and (D or m[0].startswith("ce ")):
            partie = m[1]
            t = t[:m.start()] + "#" + t[m.end():]
            D = D or [a]
            f = f or "jours"
            if mots and partie not in mots[0]:
                mots[0] += " " + m[0].replace("# ", "")
            mots = mots or [m[0]]
        self.dit_q = mots[0].strip() if mots else ""
        return D, f, re.sub(r"\s+", " ", re.sub(r"#(?: #)+", "#", t)).strip(), partie

    def periode(self, D, f, partie=None):
        if not D:
            return ""
        if f == "mois":
            return ("ce mois-ci" if (D[0].year, D[0].month) == (self.auj.year, self.auj.month) else "en " + MOIS[D[0].month - 1])
        if f == "sem":
            return "la semaine dernière" if D[-1] < self.auj else "cette semaine" if D[0] <= self.auj or (D[-1] - self.auj).days < 7 - self.auj.weekday() else "la semaine prochaine" if (D[0] - self.auj).days < 8 else "sur ces jours"
        if f == "wk":
            return "ce week-end"
        if len(D) > 1:
            z = lambda d: "1er" if d.day == 1 else str(d.day)
            return f"du {z(D[0])}{' ' + MOIS[D[0].month - 1] if D[0].month != D[-1].month else ''} au {z(D[-1])} {MOIS[D[-1].month - 1]}"
        j = self.jour(D[0])
        if partie and D[0] == self.auj:
            return {"matin": "ce matin", "matinee": "ce matin", "midi": "ce midi", "apres midi": "cet après-midi"}.get(partie, "ce soir")
        return (re.sub(r" (?:\d+|1er)$", "", j) if partie else j) + (" " + {"apres midi": "après-midi", "matinee": "matin", "soiree": "soir"}.get(partie, partie) if partie else "")

    def jour(self, d):
        e = (d - self.auj).days
        x = {0: "aujourd'hui", 1: "demain", 2: "après-demain", -1: "hier"}.get(e)
        return x or f"{JOURS[d.weekday()]} {'1er' if d.day == 1 else d.day}" + ("" if 0 < e < 7 else f" {MOIS[d.month - 1]}" + ("" if d.year == self.auj.year or 0 < e < 300 else f" {d.year}"))

    def date(self, c):
        """Le début d'une chose, à l'heure de la maison ; l'heure est vide si elle n'est pas dite."""
        q = c.get("debut")
        if not q:
            return None, ""
        if len(q) <= 10:
            return dt.date.fromisoformat(q), ""
        d = self.b.local(dt.datetime.fromisoformat(q))
        return d.date(), f"{d:%H:%M}"

    def quand(self, c):
        d, h = self.date(c)
        return "" if not d else self.jour(d) + (f" à {h}" if h else "")

    def court(self, c):
        """« jeu. 31 10:00 », comme les autres lignes de SkyOS."""
        d, h = self.date(c)
        if not d:
            return ""
        e = (d - self.auj).days
        return (f"{ {0: 'auj.', 1: 'demain', -1: 'hier'}.get(e) or (JOURS[d.weekday()][:3] + '. ' + str(d.day) if 1 < e < 21 else d.strftime('%d/%m')) } {h}").strip()

    # ------------------------------------------------------------ les choses
    @staticmethod
    def nom(c):
        return maj(re.sub(r"^!\s*", "", c["titre"]).strip(" :"))

    def ligne(self, c, quoi=None):
        l = {"quand": self.court(c), "quoi": quoi or self.nom(c)}
        if c["source"] == "rappels":
            l.update(cible=c["ref"], genre="rappel")
        elif c["source"] == "mails":
            l.update(cible=c["ref"], genre="mail")
        return l

    def mots_de(self, c, large=False):
        L = [c["titre"], c.get("qui"), c["plus"].get("alias")]
        if large:
            L += [c.get("lieu"), c["plus"].get("note"), c["plus"].get("but"), c["plus"].get("infos"), " ".join(str(x) for x in c["plus"].get("savoir") or []), c["plus"].get("objet"), c["plus"].get("bref"), c["plus"].get("detail")]
        return set(plat(" ".join(str(x) for x in L if x)).split())

    def viser(self, x, sortes, etats=OUVERTS, verbes=False, large=False, si=None):
        """Les choses que nomment TOUS les mots utiles de x. Vide si un mot ne correspond à rien."""
        M = utiles(x, verbes)
        if not M:
            return []
        L = [c for c in self.b.choses(sortes, etats, n=4000) if (not si or si(c)) and all(va_avec(m, self._sac(c, large)) for m in M)]
        exact = [c for c in L if all(m in self._sac(c, False) for m in M)]
        return exact or L

    def _sac(self, c, large):
        return self.mots_de(c, large)

    def sujet(self, x):
        """Le sujet dont il parle : par son nom d'abord, sinon par ce qu'il contient. → [sujets]."""
        if not x or re.fullmatch(r"(?:ca|celui ci|celui la|ce (?:sujet|dossier)|le sujet|cela)", x):
            c = self.ctx
            if c and c["sorte"] not in ("sujet", "suivi", "evenement"):
                p = self.b.lies(c["id"], "dans")
                c = p[0] if p else c
            return [c] if c else []
        M = utiles(x)
        L = self.viser(x, "sujet")
        if L or not M:
            return L
        S = []
        for s in self.b.choses("sujet"):
            sac = set(self.mots_de(s, True))
            for c in self.b.lies(s["id"], "dans", "de"):
                if c["etat"] != "retire":
                    sac |= self.mots_de(c)
            if all(va_avec(m, sac) for m in M):
                S.append(s)
        if len(S) > 1:  # « le maçon » : cité comme quelqu'un d'ici, ou « pas dedans » dans l'autre
            T = [s for s in S if not any("pas dedans" in plat(str(y[0])) and any(va_avec(m, set(plat(str(y[1])).split())) for m in M) for y in s["plus"].get("savoir") or [] if len(y) > 1)]
            S = T or S
        return S

    def contenu(self, s):
        L = [c for c in self.b.lies(s["id"], "dans", "de") if c["etat"] in OUVERTS]
        return {"rappels": [c for c in L if c["sorte"] in ("rappel", "routine")], "attentes": [c for c in L if c["sorte"] == "attente"], "achats": [c for c in L if c["sorte"] == "achat"], "etapes": [c for c in L if c["sorte"] == "etape"],
                "apres": [c for c in L if c["sorte"] == "apres"], "notes": [c for c in L if c["sorte"] == "note"], "mails": [c for c in self.b.lies(s["id"], "dans", "de") if c["sorte"] == "mail"]}

    def affaire(self, s):
        """Où on en est, déjà écrit par SkyOS pour cette affaire. Pas quand deux sujets partagent la même."""
        i = s["plus"].get("affaire")
        try:
            a = (self.c.affaires.d.get("affaires") or {}).get(i) if i else None
        except AttributeError:
            return ""
        if not a or sum(x["plus"].get("affaire") == i for x in self.b.choses("sujet")) > 1:
            return ""
        return str(a.get("resume") or "")

    def lequel(self, L, phrase):
        return rep("Lequel ?", "", [{"quand": "", "quoi": self.nom(c)} for c in L[:4]], "Tes sujets", choix=[(self.nom(c), phrase.format(plat(c["titre"]))) for c in L])

    # ------------------------------------------------------------ intentions : les sujets
    def i_point(self, g, D, f, p):
        S = self.sujet(g["x"])
        if not S or D and f not in ("sem",):
            return None
        if len(S) > 1:
            return self.lequel(S, "ou en est {}")
        s = S[0]
        if s["sorte"] == "evenement":
            return self.i_manque({"x": ""}, [], "", None, s)
        C, res = self.contenu(s), self.affaire(s)
        R, A = C["rappels"], C["attentes"]
        ess = f"{self.nom(s)} : {self._bas(self._sans(R[0], s))}, {self.quand(R[0])}" if R else f"{self.nom(s)} : on attend {self._qui(A[0])}" if A else f"{self.nom(s)} : rien de prévu pour l'instant"
        L = [self.ligne(c) for c in R[1:4]]
        L += [{"quand": "On attend", "quoi": self._attente(c)} for c in A[:3]] if R else []
        L += [{"quand": "À acheter", "quoi": ", ".join(self.nom(c) for c in C["achats"][:6])}] if C["achats"] else []
        L += [{"quand": "Ensuite", "quoi": self.nom(c)} for c in C["apres"][:3]]
        L += [{"quand": str(y[0]), "quoi": str(y[1])[:180]} for y in (s["plus"].get("savoir") or [])[:3] if len(y) > 1 and plat(y[0]) != "pas dedans"]
        if C["mails"] and (m := max(C["mails"], key=lambda c: c["debut"] or "")):
            L.append(self.ligne(m, f"Dernier mail, {m['qui'] or ''} : {m['titre']}"))
        fin = s["plus"].get("fini_quand")
        return rep(ess, res, L + ([{"quand": "Fini quand", "quoi": fin}] if fin else []), "Ton sujet", self.nom(s))

    @staticmethod
    def _bas(t):
        """Minuscule au début, sauf un sigle ou un nom propre."""
        return t[:1].lower() + t[1:] if re.match(r"[A-ZÀ-Ü][a-zà-ü']+(?:er|ir|re|oir)\b", t) else t

    def _sans(self, c, s):
        """« CA Auto Bank : vérifier… » dans le sujet CA Auto Bank : le nom n'est dit qu'une fois."""
        t, k = self.nom(c), self.nom(s)
        return maj(t[len(k):].lstrip(" :,–-")) if plat(t).startswith(plat(k) + " ") else t

    def _qui(self, c):
        q = c.get("qui") or self.nom(c)
        return q[:1].lower() + q[1:] if re.match(r"(?:La|Le|Les|Un|Une|L['’])\b", q) else q

    def _attente(self, c):
        a = self.nom(c)
        r = c["plus"].get("relance")
        x = self.b.par_ref("rappels", r) if r else None
        return a + (f", relance {self.quand(x)}" if x and x["etat"] in OUVERTS else "")

    def i_etape(self, g, D, f, p):
        if D:
            return None
        S = self.sujet(g["x"]) if g["x"] or self.ctx else []
        if not S:
            return None
        if len(S) > 1:
            return self.lequel(S, "prochaine etape pour {}")
        return self.i_point(dict(g, x=plat(S[0]["titre"]) if S[0] is not self.ctx else ""), [], "", None)

    def i_attend_sujet(self, g, D, f, p):
        if not g["x"] and not self.ctx:
            return self.i_attentes(g, D, f, p)
        S = self.sujet(g["x"])
        if len(S) != 1 or D:
            return None
        A = self.contenu(S[0])["attentes"]
        return rep(f"On attend {self._qui(A[0])}", self.nom(S[0]), [{"quand": "", "quoi": self._attente(c)} for c in A], "Ton sujet") if A else rep(f"On n'attend personne pour {self.nom(S[0])}", "", [self.ligne(c) for c in self.contenu(S[0])["rappels"][:3]], "Ton sujet")

    def i_attentes(self, g, D, f, p):
        if self.ctx and self.sujet(""):
            return self.i_attend_sujet({"x": ""}, D, f, p)
        A = self.b.choses("attente")
        L = []
        for c in A:
            s = self.b.lies(c["id"], "dans")
            L.append({"quand": self.nom(s[0]) if s else "", "quoi": self._attente(c)})
        return rep(f"{pl(len(A), 'réponse')} attendue{'s' if len(A) > 1 else ''} : {liste([self._qui(c) for c in A])}" if A else "Tu n'attends la réponse de personne", "", L, "Tes sujets")

    def i_sujets(self, g, D, f, p):
        S = self.b.choses("sujet")
        L = []
        for s in S:
            C = self.contenu(s)
            r = C["rappels"][0] if C["rappels"] else None
            L.append(((r or {}).get("debut") or "9", {"quand": self.court(r) if r else "", "quoi": self.nom(s) + (f" : {self._bas(self._sans(r, s))}" if r and cle(r["titre"]) != cle(s["titre"]) else f" : on attend {self._qui(C['attentes'][0])}" if C["attentes"] and not r else "")}))
        return rep(f"{pl(len(S), 'sujet')} en cours" if S else "Aucun sujet en cours", "", [x for _, x in sorted(L, key=lambda y: y[0])], "Tes sujets")

    def i_dorment(self, g, D, f, p):
        lim = (self.n + dt.timedelta(days=14)).isoformat()
        S = [s for s in self.b.choses("sujet") if not any(self.b.local(dt.datetime.fromisoformat(c["debut"])).isoformat() < lim for c in self.contenu(s)["rappels"] if c["debut"])]
        L = []
        for s in S:
            C = self.contenu(s)
            L.append({"quand": self.court(C["rappels"][0]) if C["rappels"] else "", "quoi": self.nom(s) + (" : rien avant" if C["rappels"] else " : rien de prévu")})
        return rep(f"{pl(len(S), 'sujet')} sans rien de prévu d'ici deux semaines" if S else "Tous tes sujets ont quelque chose de prévu d'ici deux semaines", "", L, "Tes sujets")

    def _textes(self, x):
        """Tout ce qui parle de x : ses sujets et leur contenu, ses rappels, ses mails, du plus sûr au moins sûr."""
        C = {c["id"]: c for s in self.sujet(x)[:1] for c in [s] + self.b.lies(s["id"], "dans", "de")}
        C.update({c["id"]: c for c in self.viser(x, ("rappel", "routine", "evenement", "suivi"), large=True)})
        if not C:
            C = {c["id"]: c for c in self.viser(x, "mail", None)}
        return [(c, " ".join(str(v) for v in [c["titre"], c["plus"].get("note"), c["plus"].get("savoir"), c["plus"].get("numero"), c["plus"].get("bref")] if v)) for c in C.values() if c["etat"] != "retire"]

    def i_numero(self, g, D, f, p):
        if D or not utiles(g["x"]):
            return None
        V = {}
        for c, t in self._textes(g["x"]):
            for m in re.finditer(r"(dossier|contrat|commande|client|r[ée]f(?:érence|\.)?(?: \w+)?|n°)[\s:]*((?:\w{2,4} )?#?\d[\dA-Z/-]{4,})(?! ?€)", t, re.I):
                if not re.fullmatch(r"\d{1,2}/\d{1,2}(?:/\d{2,4})?", m[2]):
                    V.setdefault(m[2], maj(m[1].strip(". ")))
        if not V:
            return None
        L = list(V.items())[:4]
        return rep(f"{L[0][1]} {L[0][0]}" if len(L) == 1 else f"{len(L)} numéros notés", "", [{"quand": k, "quoi": v} for v, k in L] if len(L) > 1 else [], "Tes sujets et rappels", copier=[(k, v.lstrip("#")) for v, k in L])

    def i_montant(self, g, D, f, p):
        if D:
            return None
        V = collections.Counter(re.sub(r"\s", "", m) for _, t in self._textes(g["x"]) for m in re.findall(r"(\d[\d\s]*(?:,\d{1,2})?) ?€", t))
        if len(V) != 1:
            return None
        S = self.sujet(g["x"])
        R = self.contenu(S[0])["rappels"] if len(S) == 1 else []
        return rep(f"{next(iter(V))} €", f"{self.nom(R[0])}, {self.quand(R[0])}" if R else "", (), "Tes sujets et rappels")

    def i_devis(self, g, D, f, p):
        for s in self.sujet(g["x"]):
            for y in s["plus"].get("savoir") or []:
                if len(y) > 1 and "devis" in plat(y[0]):
                    return rep(str(y[1]).split(". ")[0].rstrip("."), ". ".join(str(y[1]).split(". ")[1:]), (), "Ton sujet", self.nom(s))
        return None

    # ------------------------------------------------------------ magasins
    def i_magasins(self, g, D, f, p):
        M = self.b.choses("magasin")
        return rep(f"{pl(len(M), 'magasin')} gardé{'s' if len(M) > 1 else ''}", "", [{"quand": self.nom(c), "quoi": " · ".join(x for x in (c["lieu"], self._ouvert(c, self.auj)) if x)} for c in M], "Tes magasins") if M else None

    def _plages(self, c, d):
        """Les horaires d'un jour, d'après ce qui est noté ; une exception datée passe avant. None : pas noté."""
        for bloc in re.split(r"\.\s*", c["plus"].get("exception") or ""):
            m = re.search(r"\b(\d{1,2})(?:er)? (" + "|".join(M2) + r")\b", plat(bloc))
            if m and (int(m[1]), M2.index(m[2]) + 1) == (d.day, d.month):
                return re.findall(r"(\d\d:\d\d)-(\d\d:\d\d)", bloc)
        t = c["plus"].get("horaires") or ""
        if not t:
            return None
        for bloc in re.split(r"\.\s*", t):
            b, k = plat(bloc), set()
            m = re.match(r"(" + "|".join(J2) + r") (?:a|au) (" + "|".join(J2) + r")\b", b)
            if m:
                i, z = J2.index(m[1]), J2.index(m[2])
                k = {(i + x) % 7 for x in range((z - i) % 7 + 1)}
            else:
                k = {J2.index(j) for j in re.findall(r"\b(" + "|".join(J2) + r")\b", b)}
            if d.weekday() in k:
                return re.findall(r"(\d\d:\d\d)-(\d\d:\d\d)", bloc)
        return []

    def _ouvert(self, c, d):
        P = self._plages(c, d)
        return "" if P is None else ("fermé" if not P else "ouvert " + " et ".join(f"de {a} à {b}" for a, b in P)) + " " + self.jour(d)

    def _magasin(self, x):
        M = self.viser(x, "magasin")
        if not M and {"drive", "intermarche", "inter"} & set(utiles(x)):
            M = [c for c in self.b.choses("magasin") if "drive" in plat(c["titre"])]
        return M

    def i_horaires(self, g, D, f, p):
        M = self._magasin(g["x"])
        if len(M) != 1:
            return None
        c = M[0]
        if not c["plus"].get("horaires"):
            return rep(f"Je n'ai pas les horaires de {self.nom(c)}", "", (), "Tes magasins")
        if len(D) > 2:
            D = D[:7]
        v = c["plus"].get("verifie")
        sous = f"Horaires vérifiés le {v[8:10]}/{v[5:7]}" if v else ""
        for d in D[:7] if D else [self.auj]:
            if (d.day, d.month) in ((24, 12), (31, 12)) and f"{d.day} {M2[d.month - 1]}" not in plat(c["plus"].get("exception")):
                sous = "Veille de fête : ça peut fermer plus tôt, je n'ai que les horaires habituels"
        if D:
            L = [maj(self._ouvert(c, d)) for d in D]
            return rep(f"{self.nom(c)} : {L[0][:1].lower() + L[0][1:]}", sous, [{"quand": "", "quoi": x} for x in L[1:]], "Tes magasins")
        P = self._plages(c, self.auj)
        h = f"{self.n:%H:%M}"
        la = next((b for a, b in P if a <= h < b), None)
        apres = next((a for a, b in P if a > h), None)
        suiv = next(((d, x) for k in range(1, 8) if (d := self.auj + dt.timedelta(days=k)) and (x := self._plages(c, d))), None)
        ess = f"{self.nom(c)} : ouvert jusqu'à {la}" if la else f"{self.nom(c)} : fermé, rouvre à {apres}" if apres else f"{self.nom(c)} : fermé, rouvre {self.jour(suiv[0])} à {suiv[1][0][0]}" if suiv else f"{self.nom(c)} : fermé"
        return rep(ess, sous, [{"quand": "", "quoi": x.strip()} for x in re.split(r"\.\s*", c["plus"]["horaires"]) if x.strip()] + [{"quand": "À savoir", "quoi": x} for x in re.split(r"\.\s*", c["plus"].get("exception") or "") if x], "Tes magasins")

    def _lieu(self, x):
        L = self._magasin(x) if x else [self.ctx] if self.ctx else []
        la = lambda c: bool(c.get("lieu"))
        L = [c for c in L if la(c)]
        return L or (self.viser(x, ("suivi", "evenement"), verbes=True, si=la) or self.viser(x, "rappel", verbes=True, si=la) or self.viser(x, ("suivi", "evenement"), verbes=True, large=True, si=la) if x else [])

    def i_adresse(self, g, D, f, p):
        L = self._lieu(g["x"])
        if not L:
            return None
        c = L[0]
        inf = c["plus"].get("infos") or []
        r = c["plus"].get("route")
        return rep(c["lieu"], ", ".join(x for x in (f"{r} min de route" if r else "", self.quand(c)) if x), [{"quand": "Sur place", "quoi": ", ".join(inf)}] if inf else [], "Tes magasins et rendez-vous", self.nom(c), copier=[("Adresse", c["lieu"])])

    def i_ou(self, g, D, f, p):
        r = self.i_adresse(g, D, f, p)
        if r:
            return r
        return self._colis(g["x"]) or self.i_rayon(g, D, f, p) if not D else None

    # ------------------------------------------------------------ agenda du foyer
    def _evs(self, D=None, genres="r"):
        return [c for c in self.b.choses("evenement") if (c["plus"].get("genre") in genres) and (self.date(c)[0] in D if D else (c["fin"] if c["fin"] and len(c["fin"]) > 10 else (c["fin"] or c["debut"])[:10] + "T23:59")[:16] >= f"{self.n:%Y-%m-%dT%H:%M}")]

    def _ev(self, x, D, genres="rvs"):
        if self.ctx and self.ctx["sorte"] == "evenement" and not x and not D:
            return self.ctx
        L = self._evs(D, genres) if D or not x else [c for c in self.viser(x, "evenement", verbes=True) if self.date(c)[0] >= self.auj]
        if x and D:
            L = [c for c in L if all(va_avec(m, self.mots_de(c)) for m in utiles(x, True))]
        return L[0] if len(L) == 1 or L and x else None

    def _table(self, c):
        ag = self.c.lire_agenda(self.n, False)
        i = c["plus"].get("invites") or 0
        return (ag.foyer if ag else 0) + i if i else 0

    def _detail_table(self, c):
        a, e = c["plus"].get("adultes") or 0, c["plus"].get("enfants") or 0
        ag = self.c.lire_agenda(self.n, False)
        return liste([pl(a, "adulte") if a else "", pl(e, "enfant") if e else ""]) + (f" invité{'s' if a + e > 1 else ''}, plus vous {ag.foyer}" if ag else "")

    def i_a_table(self, g, D, f, p):
        c = self._ev("", D, "r")
        if not c:
            return None
        k = self._table(c)
        return rep(f"{k} à table {self.periode([self.date(c)[0]], '')}" if k else f"{self.nom(c)} : le nombre d'invités n'est pas noté", self._detail_table(c) if k else "Dis « on sera 8 dimanche » et je le note", (), "Ton agenda", self.nom(c))

    def i_invites(self, g, D, f, p):
        L = self._evs(D or None, "r")
        if len(D) > 1:
            L = [c for c in L if c in self._evs(None, "r")]
        if not L:
            return rep(f"Rien de noté {self.periode(D, f)}" if D else "Aucune réception de notée", "", (), "Ton agenda")
        dit = lambda c: f"{self.nom(c)}" + (f", {self._table(c)} à table" if self._table(c) else "")
        d = self.quand(L[0])
        return rep(f"{maj(d)}, {dit(L[0])[:1].lower() + dit(L[0])[1:]}", "", [self.ligne(c, dit(c)) for c in L[1:6]], "Ton agenda")

    def i_repas(self, g, D, f, p):
        c = self._ev(g["x"], D, "r") if D or g["x"] or self.ctx else None
        if not c:
            return Autrement("on mange quoi") if D and D[0] >= self.auj and not g["x"] else None
        C = self.contenu(c)
        R = c["plus"].get("repas") or []
        ess = f"{liste([str(x) for x in R])}" if R else (c["plus"].get("note") or "Le repas n'est pas encore choisi").split("\n")[0]
        A = [a for a in self.b.choses("article") if any(cle(z) in cle(c["titre"]) or cle(c["titre"]) in cle(z) for z in a["plus"].get("pour") or [])]
        return rep(maj(ess), f"{self.nom(c)}, {self.quand(c)}" + (f", {self._table(c)} à table" if self._table(c) else ""), ([{"quand": "", "quoi": "Le repas reste à choisir"}] if not R and C["etapes"] else []) + ([{"quand": "Dans ta liste", "quoi": ", ".join(self.nom(a) for a in A[:15])}] if A else []), "Ton agenda")

    def i_manque(self, g, D, f, p, c=None):
        if not c and not D and not g["x"] and self.ctx and self.ctx["sorte"] != "evenement":
            return self.i_point({"x": ""}, D, f, p)
        c = c or self._ev(g["x"], D, "rvs")
        if not c or not (D or g["x"] or self.ctx):
            return None
        C = self.contenu(c)
        if re.search(r"\b(?:repas|menu)\b.*:", plat_note := (c["plus"].get("note") or "").split("\n")[-1].lower()) and "idee" not in plat(plat_note) or any(x["sorte"] == "prete" and x["plus"].get("genre") == "liste" for x in self.b.lies(c["id"], "dans", "de")):
            C["etapes"] = [e for e in C["etapes"] if e["plus"].get("etape") != "repas"]  # 0.66.0 : le repas est dit, ou ses courses sont prêtes : il est choisi
        reste = [self.nom(e) for e in C["etapes"]] + [self.nom(x) for x in C["apres"]]
        L = [{"quand": "À faire", "quoi": x} for x in reste] + [self.ligne(x) for x in C["rappels"] if cle(x["titre"]) != cle(c["titre"]) and not plat(x["titre"]).startswith("sortie")] + [{"quand": "On attend", "quoi": self._attente(x)} for x in C["attentes"]] + [{"quand": "À acheter", "quoi": self.nom(x)} for x in C["achats"]] + [{"quand": "Noté", "quoi": self.nom(x)} for x in C["notes"]]
        k = len(L) - len(C["notes"])
        n = c["plus"].get("note")
        return rep(f"{self.nom(c)}, {self.quand(c)} : " + (f"il reste {pl(k, 'chose')} à régler" if k else "rien ne manque"), (n or "").replace("\n", ". "), L, "Ton agenda")

    def i_planning(self, g, D, f, p):
        ag = self.c.lire_agenda(self.n, False)
        if not ag:
            return None
        q, v = g.get("p") or "je", g.get("v") or ""
        P = "K" if q in ("je", "tu") else "A" if q in ("elle", plat(ag.noms["A"])) else None
        if not P:
            return None
        if "conge" in v and not D:
            return None  # 0.69.0 : « quand est-ce que je suis en congés ? » : l'agenda répond, en périodes
        demande = re.search(r"\bquand\b|\bjours\b|\bjournees\b|^est ce qu", plat(self.brut)) or "?" in self.brut
        if not demande and not (v in ("travaille", "bosse") and len(D) == 1 and P == "K"):
            return None  # « jeudi je suis au bureau » se note, ça ne se demande pas
        S = {"travaille": "btw", "bosse": "btw"}.get(v) or ("t" if "teletravail" in v else "o" if re.search(r"off|conge|repos", v) else "bw")
        dit = {"b": "au bureau", "t": "en télétravail", "w": "au boulot", "o": "en repos"}
        nom = "toi" if P == "K" else ag.noms["A"]
        if len(D) == 1:
            k = agenda.cle(D[0])
            x = "absent" if ag.absent(k) else "en vacances" if ag.conge(k, P) else dit[ag.val(k, P)]
            return rep(f"{('Oui' if ag.val(k, P) in S and not ag.absent(k) else 'Non') if demande else maj(self.jour(D[0]))}, {nom} {x}" + (f" {self.jour(D[0])}" if demande else ""), "", (), "Ton agenda")
        D = [d for d in (D or [self.auj + dt.timedelta(days=i) for i in range(14)]) if d >= self.auj][:14]
        O = [d for d in D if ag.val(agenda.cle(d), P) in S and not ag.absent(agenda.cle(d))]
        L = [{"quand": f"{JOURS[d.weekday()][:3]}. {d.day}", "quoi": "En vacances" if ag.conge(agenda.cle(d), P) else maj(dit[ag.val(agenda.cle(d), P)])} for d in O]
        quoi = {"btw": "travail", "t": "télétravail", "o": "repos"}.get(S, "bureau")
        return rep(f"{pl(len(O), 'jour')} de {quoi} {self.periode(D, f) if f in ('sem', 'mois', 'wk') else 'sur deux semaines'}" if O else f"Pas de {quoi} {self.periode(D, f) if f in ('sem', 'mois', 'wk') else 'sur deux semaines'}", "", L, "Ton agenda")

    # ------------------------------------------------------------ courses
    def i_liste(self, g, D, f, p):
        return Autrement("il y a quoi dans la liste de courses")

    def _mag(self, g):
        m = g.get("m") or g.get("m2") or ""
        return "B" if "biocoop" in m or "ticket" in m else "D" if m else ""

    def i_total(self, g, D, f, p):
        A = [a for a in self.b.choses("article", ("valide",)) if a["plus"].get("_l") == "todo.maison"]
        if not A:
            return rep("Ta liste de courses est vide", "", (), "Ta liste")
        T, sans = 0, []
        reg = self.c.pont.s.registre.pour("article")
        for a in A:
            k = a["plus"].get("nombre") or (a["quantite"] if not a["unite"] else None)
            x = self.sav.prix(a["titre"], a["quantite"] if a["unite"] else k, a["unite"], reg.habituel(a["titre"]) or "") or {}
            if x.get("prix") is None:
                sans.append(self.nom(a))
            else:
                T += x["prix"]
        if not T:
            return rep(f"Je n'ai aucun prix pour ces {pl(len(A), 'article')}", ", ".join(sans), (), "Ta liste")
        return rep(f"Environ {euros(T)} pour {pl(len(A) - len(sans), 'article')}" + (f" sur {len(A)}" if sans else ""), "Sans prix connu : " + ", ".join(sans[:8]) if sans else "D'après tes derniers achats", (), "Ta liste et tes tickets")

    def _passages(self, m):
        L = []
        for x in self.b.faits("magasin:" + m, "passage"):
            v = x["valeur"]
            k = re.search(r"(\d+(?:[.,]\d+)?)", str(v.get("total") or "").replace("\u202f", "").replace(" ", ""))
            d = str(v.get("retrait") or v.get("commande") or "")[:10]
            if k and d:
                L.append((d, float(k[1].replace(",", ".")), v))
        return sorted({(d, t): (d, t, v) for d, t, v in L}.values(), key=lambda y: y[:2])

    def i_depense(self, g, D, f, p):
        m = self._mag(g)
        if not m and "course" not in self.brut.lower():
            return None
        if D and (D[-1] < self.auj - dt.timedelta(days=60) or f not in ("mois", "sem", "suite", "wk", "jours")):
            return None
        P, tout = {}, 0
        for k in (m or "DB"):
            L = [x for x in self._passages(k) if not D or D[0].isoformat() <= x[0] <= D[-1].isoformat()]
            P[k] = L
            tout += sum(x[1] for x in L)
        if not any(P.values()):
            return rep(f"Aucun achat noté {self.periode(D, f) if D else ''} {MAG[m] if m else ''}".strip(), "", (), "Tes tickets et commandes")
        d0 = min(x[0] for L in P.values() for x in L)
        nb = lambda k, L: pl(len(L), "commande") if k == "D" else pl(len(L), "ticket")
        quand = f" {self.periode(D, f)}" if D else f" depuis le {d0[8:10]}/{d0[5:7]}"
        return rep(f"{euros(tout)}{' ' + MAG[m] if m else ' de courses'}{quand}", nb(m, P[m]) if m else "", [] if m else [{"quand": maj(MAG[k]), "quoi": f"{euros(sum(x[1] for x in L))}, {nb(k, L)}"} for k, L in P.items() if L], "Tes tickets et commandes")

    def i_dernier_drive(self, g, D, f, p):
        m = self._mag(g) or "D"
        P = self._passages(m)
        if not P or D:
            return None
        d, t, v = P[-1]
        A = [x for x in self.b.faits(attribut="achat") if x["valeur"].get("ou") == m and x["valeur"].get("le") == str(v.get("commande") or "")[:10]] if m == "D" else []
        N = [self._nom_produit(x["sur"]) + (f" ×{x['valeur']['q']}" if x["valeur"]["q"] > 1 else "") for x in A]
        return rep(f"{euros(t)} le {self.jour(dt.date.fromisoformat(d)) if (self.auj - dt.date.fromisoformat(d)).days > 1 else self.jour(dt.date.fromisoformat(d))}".replace("le hier", "hier").replace("le aujourd'hui", "aujourd'hui"), pl(len(N), "produit") if N else "", [{"quand": "", "quoi": x} for x in N[:12]], "Tes commandes" if m == "D" else "Tes tickets")

    def i_commande(self, g, D, f, p):
        T = self.sav.tournee("D")
        if D or not T:
            return None
        q = lambda x: self.jour(dt.date.fromisoformat(x[:10])) + f" à {x[11:16]}"
        return rep(f"À passer {self.jour(dt.date.fromisoformat(T['limite'][:10]))}" + (f", dès {T['debut'][11:16]}" if T.get("debut") else "") if T.get("limite") else "Pas de jour de commande noté", f"Retrait habituel {q(T['retrait'])}" if T.get("retrait") else "", (), "Tes rappels et commandes")

    def _nom_produit(self, sur):
        v = self.b.sait(sur, "prix")
        return (v or {}).get("nom") or sur[8:]

    def _produits(self, x):
        """Les produits achetés ou vus que nomme x."""
        M = cle(x).split()
        if not M:
            return []
        S = {}
        for k in self.sav._cles(x):
            for y in self.b.faits("produit:" + k, "prix"):
                S.setdefault("produit:" + k, []).append(y)
        for r in self.b.lire("SELECT DISTINCT sur FROM fait WHERE attribut IN ('prix','achat') AND sur LIKE ?", f"%{M[0]}%"):
            F = self.b.faits(r["sur"], "prix")
            if r["sur"] not in S and F and self.sav._meme(M, F[0]["valeur"]["nom"]):
                S[r["sur"]] = F
        return S

    def i_achat(self, g, D, f, p):
        x = g["x"]
        if D or not utiles(x):
            return None
        L = []
        for s, F in dict(self._produits(x)).items():
            for a in self.b.faits(s, "achat"):
                L.append((a["valeur"]["le"], a["valeur"].get("ou") or "D", self._nom_produit(s), a["valeur"].get("q") or 1))
            L += [(y["vu"][:10], "B", y["valeur"]["nom"], 1) for y in F if y["source"] == "tickets"]
        if not L:
            r = self.b.sait("produit:" + cle(x), "rythme") or {}
            if r.get("dernier"):
                return rep(f"Dernier achat noté : le {r['dernier']}", "", (), "Tes achats")
            return None
        L = sorted(set(L), reverse=True)
        d, m, nom, q = L[0]
        return rep(f"{maj(self.jour(dt.date.fromisoformat(d)))} {MAG[m]}", nom + (f" ×{q}" if q > 1 else ""), [{"quand": f"{a[8:10]}/{a[5:7]}", "quoi": f"{c} {MAG[b]}"} for a, b, c, _ in L[1:4]], "Tes achats")

    def i_prix(self, g, D, f, p):
        x, m = g["x"], self._mag(g)
        if D or not utiles(x) or re.search(r"\b(?:voiture|recharge|chauffage|electricite|facture|skynet|abonnement|drive|kwh)\b", x):
            return None
        P = {k: y for k in (m or "DB") if (y := self.sav.prix(x, None, None, k)) and y.get("prix") is not None}
        if not P:  # au poids : le prix au kilo se dit tel quel
            for s, F in dict(self._produits(x)).items():
                for y in F:
                    k = y["valeur"].get("ou") or "D"
                    if (not m or k == m) and k not in P:
                        P[k] = {"prix": y["valeur"]["p"], "produit": y["valeur"]["nom"], "format": ("le kilo" if self.b.sait(s, "au_poids") else y["valeur"].get("f") or ""), "le": y["vu"][:10]}
        if not P:
            return None
        L = [f"{y['prix']:.2f} €".replace(".", ",") + (" le kilo" if y.get("format") in ("1 kg", "le kilo") and self.b.sait("produit:" + cle(y["produit"]), "au_poids") else f" ({y['format']})" if y.get("format") else "") + f" {MAG[k]}" for k, y in P.items()]
        return rep(L[0], " · ".join(f"{y['produit']}, vu le {y['le'][8:10]}/{y['le'][5:7]}" for y in P.values()), [{"quand": "", "quoi": z} for z in L[1:]], "Tes tickets et commandes")

    def i_moins_cher(self, g, D, f, p):
        P = {k: y for k in "DB" if (y := self.sav.prix(g["x"], None, None, k)) and y.get("prix") is not None}
        if len(P) < 2:
            if not P:
                return None
            k = next(iter(P))
            return rep(f"Je n'ai que le prix {MAG[k]} : {euros(P[k]['prix'])}", P[k]["produit"], (), "Tes tickets et commandes")
        from socle.savoirs import contenance
        U = {k: contenance(y.get("format") or "") for k, y in P.items()}
        L = [{"quand": maj(MAG[k]), "quoi": f"{euros(y['prix'])}, {y['produit']}" + (f" ({y['format']})" if y.get("format") else "")} for k, y in P.items()]
        if all(U.values()) and U["D"][1] == U["B"][1]:
            k = {a: P[a]["prix"] / U[a][0] for a in P}
            a = min(k, key=k.get)
            ec = round((1 - k[a] / k["B" if a == "D" else "D"]) * 100)
            return rep(f"Moins cher {MAG[a]}, de {ec} % à quantité égale" if ec >= 3 else "Presque le même prix", "Pas forcément la même qualité", L, "Tes tickets et commandes")
        return rep("Pas comparable au même format", "", L, "Tes tickets et commandes")

    def i_promos(self, g, D, f, p):
        F = [y for y in self.b.faits(attribut="prix") if y["source"] == "promos" and y["valeur"].get("promo")]
        if not F:
            return None
        d = max(y["vu"][:10] for y in F)
        F = [y for y in F if y["vu"][:10] == d]
        x = re.sub(r"^(?:au |le |la )?(?:drive|intermarche)$", "", g["x"])
        if x:
            M = cle(x).split()
            alias = {y["valeur"] for y in self.b.faits("produit:" + cle(x), "est")}
            F = [y for y in F if y["sur"][8:] in alias or all(va_avec(m, set(cle(y["valeur"]["nom"]).split())) for m in M)]
        le = f"relevé du {d[8:10]}/{d[5:7]}"
        if not F:
            return rep(f"Pas de promo vue sur {x}", maj(le), (), "Promos du Drive")
        return rep(f"{pl(len(F), 'promo')} au Drive", f"{maj(le)}, la prochaine commande peut en avoir d'autres", [{"quand": f"{y['valeur']['p']:.2f} €".replace(".", ","), "quoi": f"{y['valeur']['nom']} : {y['valeur']['promo']}"} for y in F[:12]], "Promos du Drive")

    def i_racheter(self, g, D, f, p):
        r = self.b.sait("produit:" + cle(g["x"]), "rythme")
        if D or not r or not (r.get("prevision") or r.get("dernier")):
            return None
        a = next((c for c in self.b.choses("article", ("valide",)) if cle(c["titre"]) == cle(g["x"])), None)
        v = str(r.get("prevision") or "")
        return rep("Déjà dans ta liste" if a else v if re.match(r"(?:Pas avant|Récent|À (?:prendre|racheter))", v) else f"Dernier achat le {r['dernier']}" if r.get("dernier") else "Pas de rythme connu", ", ".join(x for x in (f"dernier achat le {r['dernier']}" if r.get("dernier") and re.match(r"(?:Pas avant|Récent|À)", v) else "", f"en général tous les {r['delai']} jours" if r.get("delai") else "", "je ne vois pas le placard") if x).capitalize(), (), "Tes achats")

    def i_habituel(self, g, D, f, p):
        S = dict(self._produits(g["x"]))
        C = collections.Counter({s: sum(1 for _ in self.b.faits(s, "achat")) for s in S})
        L = [(s, k) for s, k in C.most_common(4) if k]
        if not L:
            return None
        return rep(self._nom_produit(L[0][0]), f"Pris {pl(L[0][1], 'fois', '')} sur tes dernières commandes", [{"quand": f"{k} fois", "quoi": self._nom_produit(s)} for s, k in L[1:]], "Tes commandes")

    def i_rayon(self, g, D, f, p):
        x = g["x"]
        if not utiles(x):
            return None
        a = next((c for c in self.b.choses("article", ("valide",)) if cle(c["titre"]) == cle(x)), None)
        connu = a or self.b.faits("produit:" + cle(x)) or self._produits(x)
        if not connu:
            return None
        reg = self.c.pont.s.registre.pour("article")
        k = reg.magasin(a["titre"] if a else x, self.c.pont.s.maison.etat(["todo.maison"])) if a else reg.habituel(x) or "D"
        return rep(maj(MAG.get(k, "au Drive")), "Déjà dans ta liste" if a else "", (), "Tes courses")

    # ------------------------------------------------------------ la maison, dite autrement
    def _gens(self, p):
        """(ligne de la table, état) de quelqu'un du foyer, lui excepté."""
        S = self.c.savoir
        T = S.table() or {}
        G = [x for x in (T.get("personnes") or [])[1:] if plat(x[1]) == p or p == "elle" and x[3] == "f" or p == "il" and x[3] == "m"]
        if len(G) != 1:
            return None
        S.lire(self.n)
        return G[0], S.E.get(G[0][0]) or {}, S

    def i_en_route(self, g, D, f, p):
        x = self._gens(g.get("p") or g.get("p2") or "")
        if not x or D:
            return None
        G, e, S = x
        elle, ee = ("elle", "e") if G[3] == "f" else ("il", "")
        d = S.depuis(S.dep(G[0]))
        if e.get("state") == "home":
            return rep(f"Non, {G[1]} est à la maison", maj(d), (), "La maison")
        a, dp = S.q(S.s("arrivee_prevue")), S.q(S.s("depart_travail"))
        if a and dp and dp.date() == self.auj and a > self.n - dt.timedelta(minutes=5) and (self.n - dp).total_seconds() < 7200:
            return rep(f"Oui, arrivée vers {a:%H:%M}", f"Parti{ee} du travail à {dp:%H:%M}", (), "La maison")
        z = e.get("state") or ""
        if z not in ("not_home", "", "unknown", "unavailable"):
            return rep(f"Pas encore, {elle} est " + ("au travail" if plat(z).startswith("travail") else f"à {z}"), maj(d), (), "La maison")
        return rep(f"{G[1]} est sorti{ee} {d}", "Je ne connais que la route de son travail : je ne peux pas dire si " + elle + " rentre", (), "La maison")

    def i_position(self, g, D, f, p):
        x = self._gens(g["p"])
        return Autrement(f"où est {x[0][1]}") if x and not D else None

    def i_tous_volets(self, g, D, f, p):
        V = (self.c.savoir.table() or {}).get("volets") or []
        if len(V) != int(g["n"]):
            return None
        return Autrement(re.sub(r"\b" + g["n"] + r"\s+", "", self.brut, count=1))

    # ------------------------------------------------------------ colis
    ETAT = {"route": "en route", "livre": "livré", "pris": "récupéré", "retrait": "à retirer", "prepa": "en préparation", "rate": "livraison ratée"}

    def _dit_colis(self, c):
        e = c["plus"].get("ou_en_est") or ""
        d, _ = self.date(c)
        if e == "livre" and c["lieu"] == "bal":
            x = "livré dans la boîte aux lettres"
        else:
            x = self.ETAT.get(e, e or "en route")
        return x + (f", {'prévu ' if d >= self.auj else 'attendu '}{self.jour(d)}" if d and e in ("route", "prepa", "") else "")

    def _art(self, c):
        P = [x.strip() for x in re.split(r" [-–|·] |, ", re.sub(r"\s+", " ", c["titre"])) if x.strip()]
        return (P[0] if len(P[0]) >= 12 or len(P) < 2 else f"{P[1]}, {P[0]}")[:70]

    def _colis(self, x):
        L = self.viser(x, "colis", None, verbes=True)
        L = [c for c in L if c["etat"] != "retire"]
        O = [c for c in L if c["etat"] in OUVERTS]
        L = O or sorted(L, key=lambda c: c["maj"], reverse=True)
        if not L:
            return None
        return rep(maj(self._dit_colis(L[0])), self._art(L[0]) + (f", {L[0]['qui']}" if L[0]["qui"] else ""), [{"quand": "", "quoi": f"{self._art(c)} : {self._dit_colis(c)}"} for c in L[1:4]], "Tes colis")

    def i_colis_jour(self, g, D, f, p):
        t = plat(self.brut)
        if not re.search(r"\b(?:colis|livr\w+|livraisons?)\b", t):
            return None
        fini = not (D and D[-1] > self.auj) and bool(re.search(r"\b(?:livres?|livree?s?|(?:est|sont) arrivee?s?|recu)\b", t)) or bool(D) and D[-1] < self.auj
        if fini and not re.search(r"\bquand\b", t):
            L = [c for c in self.b.choses("colis", None) if c["plus"].get("ou_en_est") in ("livre", "pris")]
            H = {c["id"]: self._livre_le(c) for c in L}
            L = [c for c in L if H[c["id"]] and (not D and (self.auj - H[c["id"]]).days < 3 or H[c["id"]] in D)]
            return rep(f"{pl(len(L), 'colis', '')} livré{'s' if len(L) > 1 else ''} {self.periode(D, f) if D else 'ces trois derniers jours'}" if L else f"Aucun colis livré {self.periode(D, f) if D else 'ces trois derniers jours'}", "", [{"quand": self.jour(H[c["id"]]) if len(D) != 1 else "", "quoi": self._art(c)} for c in L], "Tes colis")
        L = [c for c in self.b.choses("colis") if not D or self.date(c)[0] in D]
        if not L:
            return rep(f"Aucun colis attendu {self.periode(D, f)}".strip(), "", (), "Tes colis")
        return rep(f"{pl(len(L), 'colis', '')} {'prévu' + ('s' if len(L) > 1 else '') + ' ' + self.periode(D, f) if D else 'en route'}", "", [{"quand": self.court(c), "quoi": self._art(c)} for c in L], "Tes colis")

    def _livre_le(self, c):
        x = c["plus"].get("le")
        return dt.date.fromisoformat(x[:10]) if x else None

    def i_arrive(self, g, D, f, p):
        return None if D or not utiles(g["x"]) else self._colis(g["x"])

    # ------------------------------------------------------------ gens, goûts, règles
    def _savoirs(self, x):
        return [c["titre"] for c in self.viser(x, "savoir") if c["plus"].get("theme") != "stop"]

    def i_qui(self, g, D, f, p):
        x = g["x"]
        if not utiles(x) or re.search(r"\b(?:ca|quoi|le mieux|programme)\b", x):
            return None
        S = [y for y in self._savoirs(x) if re.search(r"\b(?:est|sont|s appelle|c est)\b", plat(y))]
        T = self.c.savoir.table() or {}
        P = [y.strip() for l in T.get("pour_claude") or [] for y in re.split(r"(?<=\.) ", str(l)) if re.search(r"\b" + re.escape(plat(x)) + r"\b", plat(y).split(" est ")[0] if " est " in plat(y) else plat(y)) and "=" in y]
        if S or P:
            y = (S + P)[0]
            return rep(y.rstrip("."), "", [{"quand": "", "quoi": z} for z in (S + P)[1:4]], "Ce que je sais de toi")
        L = self.viser(x, ("rappel", "evenement", "suivi", "attente", "contact"))
        L += [c for c in self.sujet(x) if c["id"] not in {y["id"] for y in L}]
        if not L:
            return None
        x = " ".join(self._reste(x).split()[:len(x.split())])
        return rep(f"Tu ne m'as pas dit qui c'est, mais {'ça apparaît' if len(L) > 1 else 'je le vois'} ici", f"Dis « retiens que {x if x[:1].isupper() else 'le ' + x} est… » et je le saurai", [self.ligne(c) for c in L[:5]], "Tes rappels et sujets")

    def _personne(self, p):
        T = (self.c.savoir.table() or {}).get("agenda") or {}
        if p in ("je", "j", "moi", None, ""):
            return T.get("moi") or ""
        if p == plat(T.get("autre")):
            return T["autre"]
        return next((f["a_qui"] for f in self.b.faits("foyer", "aime_pas") if plat(f["a_qui"]) == p), None) if p != "on" else ""

    def i_goutes(self, g, D, f, p):
        q = g.get("p") or g.get("p2") or "on"
        qui = self._personne(q)
        if qui is None or D or g.get("f") and g["f"] not in ("legumes", "legume", "aliments", "plats", "fruits", "nourriture", "ingredients"):
            return None
        V = collections.OrderedDict()
        for y in self.b.faits("foyer", "aime_pas"):
            if not qui or plat(y["a_qui"]) == plat(qui):
                V.setdefault(y["a_qui"], []).append(y["valeur"]["dit"])
        J = [y["valeur"]["dit"] for y in self.b.faits("foyer", "jamais")]
        S = [c["titre"] for c in self.b.choses("savoir") if re.search(r"\b(?:aimes?|aiment) (?:ni|pas)\b", plat(c["titre"]))]
        if not V and not S and not J and not qui:
            return None
        if qui:
            L = V.get(qui) or []
            return rep(liste(L) if L else S[0] if S and q in ("je", "j") else f"Rien de noté pour {qui}", "", [{"quand": "", "quoi": s} for s in (S if L and q in ("je", "j") else [])], "Tes goûts")
        return rep("Voici ce que vous n'aimez pas", "", [{"quand": k, "quoi": liste(L)} for k, L in V.items()] + [{"quand": "", "quoi": s} for s in S] + ([{"quand": "Jamais", "quoi": liste(J)}] if J else []), "Tes goûts")

    def i_aime(self, g, D, f, p):
        qui = self._personne(g["p"])
        k = set(cle(g["x"]).split())
        if qui is None or not k or not re.search(r"\best ce qu|\?$", plat(self.brut) + self.brut.strip()[-1:]) and g["p"] not in ("je", "j"):
            return None
        for y in self.b.faits("foyer", "aime_pas"):
            if k <= set(cle(y["valeur"]["dit"]).split()) and (not qui or plat(y["a_qui"]) == plat(qui)):
                return rep(f"Non, {y['a_qui']} n'aime pas : {y['valeur']['dit']}", "", (), "Tes goûts")
        S = [c["titre"] for c in self.b.choses("savoir") if re.search(r"\baimes? (?:ni|pas)\b", plat(c["titre"])) and k <= set(cle(c["titre"]).split())]
        return rep(S[0], "", (), "Ce que je sais de toi") if S and g["p"] in ("je", "j", "on") else None

    def i_sais(self, g, D, f, p):
        if D or g["x"] in ("moi", "nous", ""):
            return None
        M = utiles(g["x"])
        S = self._savoirs(g["x"]) + [c["titre"] for c in self.viser(g["x"], "regle", None)]
        return rep(S[0], "", [{"quand": "", "quoi": s} for s in S[1:6]], "Ce que je sais de toi") if M and S else None

    def i_dit_un_jour(self, g, D, f, p):
        """« l'école finit à quelle heure » : la phrase qu'il a dite lui-même, si elle contient une heure ou un nombre et tous ses mots."""
        if D or len(utiles(g["x"])) < 2:
            return None
        S = [s for s in self._savoirs(g["x"]) if re.search(r"\d{1,2} ?[h:]", s)]
        return rep(S[0], "", (), "Ce que je sais de toi") if len(S) == 1 else None

    def i_gardes(self, g, D, f, p):
        L = self.c.pont.garde()
        return rep(f"{pl(len(L), 'chose')} gardée{'s' if len(L) > 1 else ''}" if L else "Je ne garde rien de spécial pour l'instant", "" if L else "Idées cadeaux, contacts, garanties : dis-les-moi, je les range ici", [{"quand": "", "quoi": x["t"] + (f" : {x['s']}" if x.get("s") else "")} for x in L[:12]])

    def i_dit(self, g, D, f, p):
        if f == "mois":
            return None
        D = D or [self.auj]
        a, b = PARTIE.get(p, (0, 24))
        L = []
        for x in self.c.mes_demandes():
            q = dt.datetime.fromisoformat(x["le"])
            if q.date() in D and a <= q.hour < b and (self.n - q).total_seconds() > 5:
                L.append({"quand": f"{q:%H:%M}" if len(D) == 1 else f"{JOURS[q.weekday()][:3]}. {q:%H:%M}", "quoi": x["question"][:90]})
        return rep(f"{pl(len(L), 'demande')} {self.periode(D, f, p)}" if L else f"Aucune demande {self.periode(D, f, p)}", "", L[-12:], "Nos échanges")

    # ------------------------------------------------------------ mails
    def _mail(self, c):
        d, h = self.date(c)
        return self.ligne(c, f"{c['qui'] or ''} : {c['titre']}".strip(" :"))

    def _depuis(self):
        r = self.b.un("SELECT min(debut) AS d FROM chose WHERE sorte='mail' AND debut IS NOT NULL")
        return f"{int(r['d'][8:10])} {MOIS[int(r['d'][5:7]) - 1]}" if r and r["d"] else ""

    def _mails_de(self, x, seul_qui=False):
        M = utiles(x)
        T = self.b.choses("mail", None, n=6000)
        if not M:
            return []
        L = [c for c in T if all(va_avec(m, set(plat(c["qui"] or "").split())) for m in M)]
        if not L and not seul_qui:
            L = [c for c in T if all(va_avec(m, self.mots_de(c, True)) for m in M)]
        return sorted((c for c in L if c["etat"] != "retire"), key=lambda c: c["debut"] or "", reverse=True)

    def i_mails(self, g, D, f, p):
        if re.search(r"\b(?:code|mot de passe|hier|aujourd|jour)\b", g["x"]):
            return None
        L = self._mails_de(g["x"])
        if D:
            L = [c for c in L if self.date(c)[0] in D]
        if not L:
            return None  # un mail peut être plus ancien que la base : Claude cherche dans toute la boîte
        c = L[0]
        return rep(f"{pl(len(L), 'mail')}, le dernier {self.quand(c)}", (c["plus"].get("bref") or "")[:240], [self._mail(y) for y in L[:6]], "Tes mails", f"Depuis le {self._depuis()}")

    def i_repondu(self, g, D, f, p):
        x = g["x"]
        if re.search(r"\b(?:tu|on|je|j|qui)\b", x) or not utiles(x):
            return None
        L = [c for c in self._mails_de(x, True) if c["plus"].get("tas") != "pub"]
        A = [c for c in self.b.choses("attente") if all(va_avec(m, self.mots_de(c)) for m in utiles(x))]
        if A and L:
            return rep(f"Dans tes sujets, on attend toujours {self._qui(A[0])}", self._attente(A[0]), [dict(self._mail(y), quand="Dernier mail reçu" if y is L[0] else self.court(y)) for y in L[:3]], "Tes sujets et tes mails")
        if L:
            c = L[0]
            return rep(f"Dernier mail {self.quand(c)}", f"{c['qui']} : {c['titre']}" + (f". {c['plus']['bref']}" if c["plus"].get("bref") else ""), [self._mail(y) for y in L[1:4]], "Tes mails")
        if A or any(set(utiles(x)) <= set(plat(z["titre"]).split()) for z in self.sujet(x)):  # « le maçon » n'est pas un nom d'expéditeur : Claude cherche
            if not self._depuis():
                return None
            return rep(f"Je ne vois pas de mail à ce nom depuis le {self._depuis()}", "Un courrier, un appel ou un autre expéditeur, je ne le saurais pas", [{"quand": "On attend", "quoi": self._attente(c)} for c in A[:3]], "Tes mails")
        return None

    def i_mails_jour(self, g, D, f, p):
        if not D:
            return None
        L = [c for c in self.b.choses("mail", None, n=6000) if c["debut"] and self.date(c)[0] in D and c["etat"] != "retire"]
        if p:
            a, b = PARTIE.get(p, (0, 24))
            L = [c for c in L if a <= int(self.date(c)[1][:2]) < b]
        imp = g.get("i") or g.get("i2") or g.get("i3")
        T = {k: [c for c in L if (c["plus"].get("tas") or "info") == k] for k in ("traiter", "info", "pub")}
        per = self.periode(D, f, p)
        if imp:
            V = T["traiter"]
            return rep(f"{pl(len(V), 'mail')} à traiter {per}" if V else f"Rien d'important {per}", f"{pl(len(T['info']), 'info')} et {pl(len(T['pub']), 'pub')} à côté", [self._mail(c) for c in V], "Tes mails")
        V = T["traiter"] + T["info"]
        return rep(f"{pl(len(L), 'mail')} {per}" if L else f"Aucun mail {per}", f"{len(T['traiter'])} à traiter, {pl(len(T['info']), 'info')}, {pl(len(T['pub']), 'pub')}" if L else "", [self._mail(c) for c in V[:10]], "Tes mails")

    # ------------------------------------------------------------ les rappels et les jours
    def _du(self, D, partie=None, routines=False):
        a, b = PARTIE.get(partie, (0, 24))
        L = []
        for c in self.b.choses(("rappel", "routine", "anniversaire", "evenement", "suivi")):
            d, h = self.date(c)
            if not d or d not in D or c["sorte"] == "suivi" and c["source"] != "sujets":
                continue
            r = c["sorte"] == "routine" or "routine" in (c["plus"].get("tags") or [])
            if r and not routines or h and not a <= int(h[:2]) < b or c["sorte"] == "evenement" and c["plus"].get("genre") == "a":
                continue
            L.append(c)
        U, vus = [], set()  # le même rendez-vous, noté comme rappel et comme suivi ou agenda : une seule fois
        for c in sorted(L, key=lambda c: (self.date(c)[0], self.date(c)[1] or "24", c["source"] == "rappels")):
            k = (self.date(c), )
            M = {m for m in plat(c["titre"]).split() if len(m) > 3}
            if any(k == k2 and len(M & M2_) >= max(1, min(len(M), len(M2_)) - 1) for k2, M2_ in vus):
                continue
            vus.add((k, frozenset(M)))
            U.append(c)
        return U

    def _routines(self, D, p):
        k = len(self._du(D, p, True)) - len(self._du(D, p))
        return pl(k, "routine") if k > 0 else ""

    def i_jour(self, g, D, f, p):
        if not D:
            return Autrement("programme d'aujourd'hui") if re.search(r"\b(?:prevu|a faire|programme)\b", plat(self.brut)) else None
        if D[-1] < self.auj:
            return None
        mot = plat(self.brut)
        if f == "mois":
            L = [c for c in self._du([d for d in D if d >= self.auj])]
            return rep(f"{pl(len(L), 'chose')} {self.periode(D, f)}, hors routines" if L else f"Rien de noté {self.periode(D, f)}, hors routines", "", [self.ligne(c) for c in L[:12]], "Tes rappels et ton agenda")
        if len(D) == 1 and not p:
            e = (D[0] - self.auj).days
            if e in (0, 1):
                return Autrement("programme d'aujourd'hui" if e == 0 else "programme de demain")
        if p == "soir" and D == [self.auj]:
            return Autrement("programme de ce soir")
        if f == "sem" and D[0] > self.auj:
            L = self._du(D)
            return rep(f"{maj(self.periode(D, f))} : {pl(len(L), 'chose') if L else 'rien de noté'}, hors routines", "", [self.ligne(c) for c in L], "Tes rappels et ton agenda")
        if not p and f != "suite" or len(D) > 7:
            x = {"wk": "on fait quoi ce week-end", "sem": "programme de la semaine"}.get(f) or "on fait quoi " + " et ".join(f"le {d.day} {MOIS[d.month - 1]}" for d in D[:3])
            return Autrement(x) if plat(x) != mot else None
        L = self._du(D, p)
        ag = self.c.lire_agenda(self.n, False)
        if p and len(D) == 1:
            return self._moment_du_jour(D, f, p, L, maj(ag.resume(agenda.cle(D[0]))) if ag and "rappel" not in mot else "", "rappel" if "rappel" in mot else "chose")
        return rep(f"{maj(self.periode(D, f, p))} : {pl(len(L), 'chose') if L else 'rien de noté'}", ". ".join(z for z in (maj(ag.resume(agenda.cle(D[0]))) if ag and len(D) == 1 else "", self._routines(D, p)) if z), [self.ligne(c) if len(D) > 1 else dict(self.ligne(c), quand=self.date(c)[1]) for c in L], "Tes rappels et ton agenda")

    @staticmethod
    def titre(t):
        """Le nom d'une chose dans une liste : « Banque : vérifier la réponse, sinon… » → « Banque »."""
        t = maj(re.sub(r"^(?:pr[ée]voir|penser) (?:de |d'|[àa] )", "", t, flags=re.I))
        return t.split(" : ")[0] if len(t) > 44 and " : " in t[:44] else t

    def _moment_du_jour(self, D, f, p, L, sous, mot):
        """0.76.0 : « j'ai quoi en rappel ce matin ? » : le compte, ce qui est à faire une chose par ligne, les routines dessous, et le bouton qui ouvre ses rappels."""
        R = [c for c in self._du(D, p, True) if c not in L]
        tard = sum(1 for c in L if c["sorte"] == "rappel" and D[0] == self.auj and self.date(c)[1] and self.date(c)[1] < f"{self.n:%H:%M}")
        ess = f"{maj(self.periode(D, f, p))} : " + (pl(len(L), mot) + (f", dont {tard} en retard" if 0 < tard < len(L) else ", en retard" if tard else "") if L else "seulement tes routines" if R else "rien de noté")
        j = [dict({"heure": self.date(c)[1], "quoi": self.titre(self.nom(c)), "cible": c["ref"] if c["source"] == "rappels" else ""}, **({"routine": True} if c in R else {})) for c in L + R]
        r = rep(ess, sous, [{"quand": x["heure"], "quoi": x["quoi"]} for x in j if not x.get("routine")], "Tes rappels et ton agenda")
        d = D[0]
        if j:
            r.update(jours=[{"date": d.isoformat(), "jour": JOURS[d.weekday()][:3].upper(), "num": str(d.day), "lignes": j, "pastilles": []}], lignes=[])
        if any(x["cible"] for x in j):
            r.update(bouton=OUVRIR, action={"type": "ouvrir_rappels", "titre": "Ouvrir les rappels", "quand": "", "cible": ""})
        return r

    def i_libre(self, g, D, f, p):
        if not D or D[-1] < self.auj or len(D) > 7:
            return None
        L = self._du(D, p)
        ag = self.c.lire_agenda(self.n, False)
        ici = ". ".join(z for z in (maj(ag.resume(agenda.cle(D[0]))) if ag and len(D) == 1 else "", self._routines(D, p)) if z)
        return rep(f"{maj(self.periode(D, f, p))} : {pl(len(L), 'chose')} de noté" + ("es" if len(L) > 1 else "e") if L else f"Rien de noté {self.periode(D, f, p)}", ici, [self.ligne(c) if len(D) > 1 else dict(self.ligne(c), quand=self.date(c)[1]) for c in L[:8]], "Tes rappels et ton agenda")

    def i_retard(self, g, D, f, p):
        return Autrement("mes rappels en retard") if not D else None

    def i_combien_rappels(self, g, D, f, p):
        D = D or None
        R = [c for c in self.b.choses(("rappel", "routine", "anniversaire")) if c["debut"] and (not D or self.date(c)[0] in D)]
        r = [c for c in R if c["sorte"] == "routine"]
        v = [c for c in R if c["sorte"] != "routine"]
        per = f" {self.periode(D, f, p)}" if D else " en tout"
        if (g.get("k") or g.get("k2") or "").startswith("routine"):
            return rep(f"{pl(len(r), 'routine')}{per}", "", [self.ligne(c) for c in r[:8]] if D else [], "Tes rappels")
        return rep(f"{pl(len(v), 'chose')} à faire{per}" if v else f"Plus rien à faire{per}", f"Et {pl(len(r), 'routine')}" if r else "", [self.ligne(c) for c in v[:8]] if D else [], "Tes rappels")

    def i_rdvs(self, g, D, f, p):
        L = [c for c in self.b.choses("suivi") if c["debut"] and self.date(c)[0] >= self.auj] 
        T = {self.date(c) for c in L}
        L += [c for c in self.b.choses("rappel") if re.match(r"^(?:rdv|rendez vous)\b", plat(c["titre"])) and self.date(c) not in T and self.date(c)[0] and self.date(c)[0] >= self.auj]
        L = sorted((c for c in L if not D or self.date(c)[0] in D), key=lambda c: (self.date(c)[0], self.date(c)[1]))
        return rep(f"{pl(len(L), 'rendez-vous', '')} {self.periode(D, f) if D else 'à venir'}".strip() if L else f"Aucun rendez-vous {self.periode(D, f) if D else 'à venir'}", "", [self.ligne(c, re.sub(r" · \d\d/\d\d$", "", self.nom(c))) for c in L[:8]], "Tes rendez-vous")

    def i_rappels_sur(self, g, D, f, p):
        if not utiles(g["x"]) or re.search(r"\b(?:semaine|jour|journee|mois|soir|matin|demain|aujourd|retard|week|routines?)\b", g["x"]):
            return None
        L = self.viser(g["x"], ("rappel", "routine", "anniversaire"), verbes=True) or self.viser(g["x"], ("rappel", "routine"), verbes=True, large=True)
        S = self.sujet(g["x"])
        L = L or [c for s in S[:1] for c in self.contenu(s)["rappels"]]
        if D:
            L = [c for c in L if self.date(c)[0] in D]
        if not L:
            return rep(f"Aucun rappel ouvert pour « {g['x']} »", "", (), "Tes rappels")
        L = sorted(L, key=lambda c: c["debut"] or "9")
        return rep(f"{self.nom(L[0])}, {self.quand(L[0])}" if len(L) == 1 else f"{pl(len(L), 'rappel')} pour « {g['x']} »", "", [self.ligne(c) for c in L[:8]] if len(L) > 1 else [], "Tes rappels")

    def i_quand(self, g, D, f, p):
        x = g["x"]
        if D or not utiles(x, True) or all(dr._MAISON_L.search(m) for m in utiles(x, True)):  # « le robot arrive quand » : la maison, pas un rappel qui en parle
            return None
        if self._magasin(x) and re.search(r"\bouvert|\bferme", x):
            return None
        L = []
        la = lambda c: bool(c["debut"]) and self.date(c)[0] >= self.auj - dt.timedelta(days=30)
        O = [(("suivi", "evenement"), False), (("rappel", "anniversaire", "routine"), False), (("suivi", "evenement"), True)]
        rdv = bool(re.search(r"\b(?:rendez vous|rdv)\b", plat(self.brut)))
        for so, large in ([O[0], O[2], O[1]] if rdv else O):
            L = self.viser(x, so, verbes=True, large=large, si=la)
            if L:
                break
        if not L:
            k = self._colis(x)
            if k:
                return k
            S = self.viser(x, "sujet")  # nommé lui-même, pas seulement quelqu'un qui en fait partie
            L = self.contenu(S[0])["rappels"] if len(S) == 1 else []
        if not L:
            return None
        L.sort(key=lambda c: (self.date(c)[0] < self.auj, c["debut"]))
        c = L[0]
        r = c["plus"].get("route")
        lieu = c.get("lieu")
        fin = ""
        if c["sorte"] == "evenement" and c["fin"] and "T" in c["fin"] and c["fin"][:10] == c["debut"][:10]:
            fin = f", jusqu'à {c['fin'][11:16]}"
        return rep(maj(self.quand(c)) + fin, re.sub(r" · \d\d/\d\d$", "", self.nom(c)) + (f", {lieu}" if lieu and plat(lieu) not in plat(c["titre"]) else "") + (f", {r} min de route" if r else ""), [self.ligne(y) for y in L[1:4]], "Tes rappels et ton agenda")

    def _numero(self, g, D):
        """« au 9 » : le prochain 9."""
        if D or not g.get("j"):
            return D
        return [d for i in range(62) if (d := self.auj + dt.timedelta(days=i)).day == int(g["j"])][:1]

    def i_mis_au(self, g, D, f, p):
        """0.68.0 : « tu as mis quoi au 9 ? » : le jour dit, tel qu'il est noté."""
        D = self._numero(g, D)
        if not D or len(D) > 1 or D[0] < self.auj:
            return None
        L = self._du(D, p)
        return rep(f"{maj(self.periode(D, f or 'jours', p))} : {pl(len(L), 'chose') if L else 'rien de noté'}", "", [dict(self.ligne(c), quand=self.date(c)[1]) for c in L], "Tes rappels et ton agenda")

    def i_bien_mis(self, g, D, f, p):
        """« tu as gardé le goûter le 16 ? » : oui ou non, avec ce qui est noté. Un doute sur la chose : Claude reprend."""
        x, D = g["x"], self._numero(g, D)
        if len(D) != 1 or not utiles(x, True):
            return None
        L = [c for c in self.viser(x, ("evenement", "suivi", "rappel"), verbes=True, si=lambda c: bool(c["debut"]) and self.date(c)[0] >= self.auj)]
        ici = [c for c in L if self.date(c)[0] == D[0]]
        if not L or not ici and len(L) > 1:
            return None
        c = (ici or L)[0]
        return rep(("Oui, " if ici else "Non, ") + self.quand(c), self.nom(c), [self.ligne(y) for y in ici[1:4]], "Tes rappels et ton agenda")

    def i_ici_quand(self, g, D, f, p):
        c = self.ctx
        if not c or D:
            return None
        if not c.get("debut"):
            R = self.contenu(c)["rappels"]
            return rep(maj(self.quand(R[0])), self.nom(R[0]), [self.ligne(x) for x in R[1:3]], "Ce sujet") if R else None
        return rep(maj(self.quand(c)), self.nom(c), (), "Tes rappels et ton agenda")

    def i_ici_point(self, g, D, f, p):
        return self.i_point({"x": ""}, D, f, p) if self.ctx else None

    def i_bien(self, g, D, f, p):
        if re.search(r"\bnotes?\b", self.brut, re.I):  # 0.65.1 : « ok note » demande de noter ; seul « noté » veut dire « vu »
            return None
        return rep("Ça marche") if not D and "?" not in self.brut else None

    def i_ici_ou(self, g, D, f, p):
        return self.i_adresse({"x": ""}, D, f, p) if self.ctx and self.ctx.get("lieu") else None

    def i_neuf(self, g, D, f, p):
        if D and (D[-1] < self.auj or f == "mois"):
            return None
        lim = max(D) if D else self.auj + dt.timedelta(days=2)
        L = []
        R = [c for c in self.b.choses("rappel") if c["debut"]]
        for c in R:
            d, h = self.date(c)
            if D and d not in D:
                continue
            if self.b.local(dt.datetime.fromisoformat(c["debut"])) < self.n:
                L.append((0, dict(self.ligne(c), quand="En retard")))
            elif d <= lim and (c["titre"].startswith("!") or not D and d <= self.auj + dt.timedelta(days=1) or D and "important" not in plat(self.brut)):
                L.append((1, self.ligne(c)))
        for c in self.b.choses("mail"):
            if c["plus"].get("tas") == "traiter":
                L.append((2, dict(self.ligne(c, f"{c['qui'] or ''} : {c['titre']}"), quand="Mail")))
        for c in self.b.choses("evenement"):
            if self.date(c)[0] and self.auj <= self.date(c)[0] <= lim and (not D or self.date(c)[0] in D) and (not c["fin"] or len(c["fin"]) <= 10 or c["fin"][:16] > f"{self.n:%Y-%m-%dT%H:%M}"):
                L.append((3, self.ligne(c)))
                for e in self.contenu(c)["etapes"]:
                    if e["plus"].get("etape") == "repas":
                        L.append((3, {"quand": "Reste", "quoi": f"{self.nom(e)} pour {self.jour(self.date(c)[0])}"}))
        K = [c for c in self.b.choses("colis") if self.date(c)[0] and self.date(c)[0] <= lim]
        if K:
            L.append((4, {"quand": "Colis", "quoi": f"{pl(len(K), 'colis', '')} d'ici {self.jour(lim)}"}))
        L.sort(key=lambda y: y[0])
        return rep(f"{pl(len(L), 'chose')} à voir {self.periode(D, f) if D else 'd’ici ' + self.jour(lim)}" if L else "Rien d'urgent", "", [x for _, x in L[:10]], "Tes rappels, mails, agenda et colis")

    # ------------------------------------------------------------ petites écritures : toujours par le chemin unique
    def _reste(self, y):
        """Ses mots à lui, avec majuscules et accents, à partir du début de y."""
        t = self.brut.replace("’", "'").strip(" .!?")
        M = [(plat(m[0]), m.start()) for m in re.finditer(r"[^\W_]+", t)]
        w = y.split()
        for i in range(len(M) - len(w), -1, -1):
            if [a for a, _ in M[i:i + len(w)]] == w:
                return t[M[i][1]:]
        return y

    def i_ajouter_sujet(self, g, D, f, p):
        t = maj(self._reste(g["x"]))
        if self.sujet(g["x"]):
            return None
        return Gestes([{"verbe": "ajouter", "sorte": "sujet", "titre": t}], f"Je crée le sujet « {t} ».", True)

    def i_lier(self, g, D, f, p):
        S, R = self.sujet(g["y"]), self.viser(g["x"], ("rappel", "routine"), verbes=True)
        if len(S) != 1 or len(R) != 1:
            return None
        return Gestes([{"verbe": "lier", "id": R[0]["id"], "vers": S[0]["id"]}], f"Je lie « {self.nom(R[0])} » au sujet {self.nom(S[0])}.", True)

    def i_noter_sujet(self, g, D, f, p):
        S = self.sujet(g["x"])
        if len(S) != 1:
            return None
        t = maj(self._reste(g["y"]))
        return Gestes([{"verbe": "ajouter", "sorte": "note", "titre": t, "vers": S[0]["id"]}], f"Noté dans {self.nom(S[0])}.", True)

    def i_attendre(self, g, D, f, p):
        S = self.sujet(g["x"])
        if len(S) != 1 or D:
            return None
        i = re.search(r"\b(" + re.escape(g["y"].split()[0]) + r")\w*", plat(self.brut))
        qui = " ".join(self._reste(g["y"] + " pour " + g["x"]).split()[:len(g["y"].split())]) if i else g["y"]
        qui = maj(qui)
        return Gestes([{"verbe": "ajouter", "sorte": "attente", "titre": f"{qui} répond", "qui": qui, "vers": S[0]["id"]}], f"J'attends {qui} avec toi, dans {self.nom(S[0])}.", True)

    def i_sujet_fini(self, g, D, f, p):
        S = self.viser(g["x"], "sujet")
        if len(S) != 1 or D:
            return None
        R = self.contenu(S[0])["rappels"]
        return Gestes([{"verbe": "cocher", "id": S[0]["id"]}] + [{"verbe": "cocher", "id": c["id"]} for c in R], f"Je ferme le sujet {self.nom(S[0])}" + (f" et je coche {pl(len(R), 'rappel')}." if R else "."), False)

    def i_fait(self, g, D, f, p):
        if D and D[-1] > self.auj:
            return None
        M = utiles(g["x"], True)
        L = [c for c in self.b.choses(("rappel", "routine")) if len(M) >= 2 and all(va_avec(m, self.mots_de(c)) for m in M)]
        if len(L) != 1:
            return None
        c = L[0]
        return Gestes([{"verbe": "cocher", "id": c["id"]}], f"Je coche « {self.nom(c)} », prévu {self.quand(c)} ?", False)

    def i_nombre(self, g, D, f, p):
        c = self._ev("", D, "r") if D or self.ctx else None
        ag = self.c.lire_agenda(self.n, False)
        if not c or not ag:
            return None
        e = c["plus"].get("enfants") or 0
        a = int(g["n"]) - ag.foyer - e
        if a < 0 or a + e == 0:
            return None
        return Gestes([{"verbe": "changer", "id": c["id"], "adultes": a, "enfants": e}], f"{g['n']} à table {self.jour(self.date(c)[0])} : {liste([pl(a, 'adulte') if a else '', pl(e, 'enfant') if e else ''])} invités, plus vous {ag.foyer}.", False)

    def i_heure_ev(self, g, D, f, p):
        c = self._ev(g["x"], D, "rvs")
        h = re.match(r"(\d{1,2}) ?h(?:eures?)? ?(\d{2})?$", g["h"])
        if not c or not h or int(h[1]) > 23:
            return None
        q = f"{c['debut'][:10]}T{int(h[1]):02d}:{h[2] or '00'}"
        return Gestes([{"verbe": "changer", "id": c["id"], "quand": q}], f"{self.nom(c)} : {int(h[1])}:{h[2] or '00'} au lieu de {c['debut'][11:16] or 'pas d’heure'}.", False)

    def i_annuler_ev(self, g, D, f, p):
        if not utiles(g["x"]) or re.search(r"\b(?:rappel|minuteur|reveil|recharge|colis|liste|article|courses)\b", g["x"]):
            return None
        c = self._ev(g["x"], D, "rvsa")
        return Gestes([{"verbe": "retirer", "id": c["id"]}], f"J'enlève de l'agenda : {self.nom(c)}, {self.quand(c)}.", False) if c else None

    def i_idee(self, g, D, f, p):
        x, q = maj(self._reste(g["x"])), self._reste(g["p"] + " " + g["x"]).split()[0].strip(" :,")
        return Gestes([{"verbe": "ajouter", "sorte": "idee_cadeau", "titre": x, "qui": maj(q), "detail": f"Idée cadeau pour {maj(q)}"}], f"Gardé : idée cadeau pour {maj(q)}, {x[:1].lower() + x[1:]}.", True)

    def i_idee_libre(self, g, D, f, p):
        x = maj(self._reste(g["x"]))
        return Gestes([{"verbe": "ajouter", "sorte": "idee", "titre": x}], f"Gardé : {x[:1].lower() + x[1:]}.", True)


__all__ = ["Local", "Autrement", "Gestes"]
