"""Ce qui est à Kevin seul (mails, rappels, échanges, affaires, agenda, colis) n'existe pas pour un compte simple.

Home Assistant ne sait pas refuser une entité à un compte. Ici, tant que le module est allumé, un compte qui n'est pas
administrateur ne voit ni l'état, ni l'historique, ni le contenu de ces listes, par aucun chemin connu. Rien n'est écrit
dans les comptes : l'éteindre remet tout de suite comme avant (écran à recharger)."""
from functools import lru_cache
import logging
import re

from homeassistant.auth.models import User
from homeassistant.auth.permissions import AbstractPermissions
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

_LOGGER = logging.getLogger(__name__)
PRIVE = re.compile(
    r"(todo|calendar|sensor|input_text|input_datetime)\.(skynet_|rappels_hors_routines$|la_poste_|amazon_|mondial_relay_|ups_|parcel_aggregator)"
    r"|script\.skynet_(?!guichet$|poser_rappel_voix$)"  # le guichet trie lui-même les comptes ; l'autre dit pourquoi il refuse
)
DOMAINES = {"todo", "calendar", "sensor", "input_text", "input_datetime"}


@lru_cache(8192)
def prive(entity_id: str) -> bool:
    return PRIVE.match(entity_id) is not None


class Droits(AbstractPermissions):
    """Les droits d'avant, moins ce qui est privé."""

    def __init__(self, avant):
        self.avant = avant

    def access_all_entities(self, key):
        return False

    def check_entity(self, entity_id, key):
        return not prive(entity_id) and self.avant.check_entity(entity_id, key)


def touche(ecoute) -> bool:
    """Un calcul dépend-il d'une chose privée, ou d'une famille entière qui en contient ?"""
    return bool(ecoute.get("all")) or bool(set(ecoute.get("domains") or ()) & DOMAINES) or any(prive(e) for e in ecoute.get("entities") or ())


class Tamis:
    """La connexion d'un compte simple pendant un calcul : le résultat est retenu s'il touche au privé, même plus tard."""

    def __init__(self, vraie):
        self.__dict__["vraie"] = vraie

    def __getattr__(self, nom):
        return getattr(self.vraie, nom)

    def send_message(self, m):
        if isinstance(m, dict) and m.get("type") == "event":
            ev = m.get("event") or {}
            if "error" in ev:  # le texte d'une erreur peut contenir la donnée elle-même
                m = websocket_api.event_message(m["id"], {"error": "Calcul impossible", "level": ev.get("level", "ERROR")})
            elif "listeners" not in ev or touche(ev["listeners"]):
                m = websocket_api.event_message(m["id"], {"error": "Réservé à Kevin", "level": "ERROR"})
        elif not isinstance(m, dict):
            return
        self.vraie.send_message(m)

    def send_error(self, msg_id, code, message, *a, **k):
        self.vraie.send_error(msg_id, code, "Calcul impossible")


@callback
def fermer(hass: HomeAssistant):
    """Pose la garde. Rend la fonction qui l'enlève."""
    defaire = []

    # 1. États, historique, agendas, commandes todo.* : Home Assistant y demande déjà les droits du compte.
    origine = User.__dict__["permissions"]

    def permissions(u):
        avant = origine.__get__(u, User)
        return avant if u.is_admin else Droits(avant)

    User.permissions = property(permissions)
    defaire.append(lambda: setattr(User, "permissions", origine))

    # 2. Les chemins où il ne demande rien.
    cmd = hass.data[websocket_api.DOMAIN]

    def envelopper(nom, faire):
        if nom not in cmd:
            _LOGGER.warning("Chemin absent, pas gardé : %s", nom)
            return
        avant = cmd[nom]
        neuf = (callback(lambda h, c, m: avant[0](h, c, m) if c.user.is_admin else faire(avant[0], h, c, m)), avant[1])
        cmd[nom] = neuf
        defaire.append(lambda: cmd.__setitem__(nom, avant) if cmd.get(nom) is neuf else None)

    def refuser(c, m):
        c.send_error(m["id"], websocket_api.ERR_UNAUTHORIZED, "Réservé à Kevin")

    def liste(vrai, h, c, m):
        return refuser(c, m) if prive(str(m.get("entity_id"))) else vrai(h, c, m)

    def journal(vrai, h, c, m):
        reg = er.async_get(h)
        if any(prive(e) for e in m.get("entity_ids") or ()) or any(prive(e.entity_id) for d in m.get("device_ids") or () for e in er.async_entries_for_device(reg, d, include_disabled_entities=True)):
            return refuser(c, m)
        if not m.get("entity_ids") and not m.get("device_ids"):
            m = {**m, "entity_ids": [e for e in h.states.async_entity_ids() if not prive(e)]}
        return vrai(h, c, m)

    for n in ("todo/item/list", "todo/item/subscribe", "todo/item/move"):
        envelopper(n, liste)
    for n in ("logbook/event_stream", "logbook/get_events"):
        envelopper(n, journal)
    envelopper("render_template", lambda vrai, h, c, m: vrai(h, Tamis(c), m))

    # 3. Le journal par son adresse.
    for route in hass.http.app.router.routes():
        if route.resource is not None and route.resource.canonical.startswith("/api/logbook"):
            vrai = route._handler  # noqa: SLF001

            async def garde(q, vrai=vrai):
                u = q.get("hass_user")
                noms = [x.strip() for x in q.query.get("entity", "").split(",") if x.strip()]
                if u is not None and not u.is_admin and (not noms or any(prive(e.lower()) for e in noms)):
                    from aiohttp import web

                    return web.Response(status=403)
                return await vrai(q)

            route._handler = garde  # noqa: SLF001
            defaire.append(lambda route=route, vrai=vrai: setattr(route, "_handler", vrai))

    # 4. Les calculs demandés par l'app d'un téléphone.
    try:
        from homeassistant.components.mobile_app.webhook import WEBHOOK_COMMANDS, webhook_response
        from homeassistant.helpers.template import Template
    except ImportError:
        WEBHOOK_COMMANDS = {}
    if (tel := WEBHOOK_COMMANDS.get("render_template")) is not None:

        async def calcul(h, entree, donnees):
            u = await h.auth.async_get_user(entree.data.get("user_id") or "")
            if u is None or not u.is_admin:
                for x in donnees.values() if isinstance(donnees, dict) else ():
                    try:
                        i = Template(x["template"], h).async_render_to_info(x.get("variables") or {})
                    except Exception:  # noqa: BLE001 : illisible, le vrai le dira
                        continue
                    if touche({"all": i.all_states or i.all_states_lifecycle, "domains": i.domains | i.domains_lifecycle, "entities": i.entities}):
                        return webhook_response({k: {"error": "Réservé à Kevin"} for k in donnees}, registration=entree.data)
            return await tel(h, entree, donnees)

        WEBHOOK_COMMANDS["render_template"] = calcul
        defaire.append(lambda: WEBHOOK_COMMANDS.__setitem__("render_template", tel) if WEBHOOK_COMMANDS.get("render_template") is calcul else None)

    def rouvrir():
        while defaire:
            defaire.pop()()

    return rouvrir
