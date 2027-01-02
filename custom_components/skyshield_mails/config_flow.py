"""Une seule question : « Ajouter ? »."""
from homeassistant.config_entries import ConfigFlow

from . import DOMAIN


class Ajout(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Ce qui est à Kevin reste à Kevin", data={})
