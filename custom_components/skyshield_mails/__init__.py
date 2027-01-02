"""SkyShield, dans Home Assistant : ce qui est à Kevin reste à Kevin.

1. Les commandes de la boîte mail (imap.*) : administrateur et automatisations de la maison seulement.
2. Ses listes, capteurs et scripts SkyOS : invisibles pour les comptes simples (prive.py).
3. Ce que SkyOS range pour toute la maison (prix et idées de courses) : recopié dans un capteur à part, que tous peuvent lire.
Le désactiver remet tout de suite comme avant."""
import logging

from homeassistant.const import EVENT_SERVICE_REGISTERED
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.service import async_extract_entity_ids

from .prive import fermer, prive

DOMAIN, BOITE = "skyshield_mails", "imap"
CERVEAU, COMMUN = "sensor.skynet_cerveau", "sensor.courses_partage"
_LOGGER = logging.getLogger(__name__)


@callback
def partager(hass: HomeAssistant):
    """La carte Courses est commune : elle garde ses prix sans voir le reste. Une panne du cerveau laisse les derniers prix connus."""

    @callback
    def copier(_=None):
        s = hass.states.get(CERVEAU)
        c = s.attributes.get("courses") if s else None
        if isinstance(c, dict):
            hass.states.async_set(COMMUN, str(len((c.get("prix_biocoop") or {}).get("mots") or {})), {"friendly_name": "Courses – partagé", "icon": "mdi:cart", "courses": {k: c.get(k) for k in ("propositions", "prix_biocoop")}})

    copier()
    arreter = async_track_state_change_event(hass, CERVEAU, copier)

    @callback
    def retirer():
        arreter()
        hass.states.async_remove(COMMUN)

    return retirer


async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
    avant, faits = {}, {}

    def ici(domaine, nom):
        return hass.services.async_services_for_domain(domaine).get(nom)

    def poser(domaine, nom, s, cible):
        hass.services.async_register(domaine, nom, cible, s.schema, supports_response=s.supports_response, description_placeholders=s.description_placeholders)

    @callback
    def garder(domaine, nom):
        """Une commande de la boîte mail, ou un script qui parle des affaires de Kevin. Une automatisation n'a pas de compte : elle passe."""
        marche = domaine == "script" and nom in ("turn_on", "turn_off", "toggle")  # allumer un script : refusé seulement si la cible est privée
        if not (domaine == BOITE or marche or domaine == "script" and prive("script." + nom)):
            return
        s = ici(domaine, nom)
        if s is None or faits.get((domaine, nom)) is s:
            return
        vrai = s.job.target

        async def gardee(call):
            if call.context.user_id is not None:
                u = await hass.auth.async_get_user(call.context.user_id)
                if (u is None or not u.is_admin) and (not marche or call.data.get("entity_id") == "all" or any(prive(e) for e in await async_extract_entity_ids(call))):
                    _LOGGER.warning("%s refusé au compte « %s » (%s)", "Boîte mail" if domaine == BOITE else "Script de SkyOS", u.name if u else "?", nom)
                    raise Unauthorized(context=call.context)
            r = vrai(call)
            return await r if hasattr(r, "__await__") else r

        avant[domaine, nom] = s
        poser(domaine, nom, s, gardee)
        faits[domaine, nom] = ici(domaine, nom)

    @callback
    def rendre():
        for (domaine, nom), s in avant.items():
            if ici(domaine, nom) is faits[domaine, nom]:
                poser(domaine, nom, s, s.job.target)

    for d in (BOITE, "script"):
        for n in list(hass.services.async_services_for_domain(d)):
            garder(d, n)
    entry.async_on_unload(rendre)
    entry.async_on_unload(hass.bus.async_listen(EVENT_SERVICE_REGISTERED, callback(lambda e: garder(e.data["domain"], e.data["service"]))))
    entry.async_on_unload(fermer(hass))
    entry.async_on_unload(partager(hass))
    return True


async def async_unload_entry(hass: HomeAssistant, entry) -> bool:
    return True
