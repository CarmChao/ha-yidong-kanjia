"""Mobile app QR authorization. No phone number or password input."""

import hashlib
from time import monotonic

import probatio
from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow
from homeassistant.helpers import selector

from . import DOMAIN, api


class YdFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        return await self.async_step_scan()

    async def async_step_reauth(self, entry_data):
        return await self.async_step_scan()

    async def async_step_scan(self, user_input=None):
        error = {}
        if (
            user_input is not None
            and monotonic() < self.deadline
            and not user_input.get("refresh")
        ):
            try:
                session = await self.hass.async_add_executor_job(
                    api.confirm, self.device, self.token
                )
                if session:
                    uid = hashlib.sha256(session["phone"].encode()).hexdigest()
                    await self.async_set_unique_id(uid)
                    if self.source == SOURCE_REAUTH:
                        self._abort_if_unique_id_mismatch(reason="wrong_account")
                        return self.async_update_reload_and_abort(
                            self._get_reauth_entry(), data=session
                        )
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title="移动看家 · " + uid[:6], data=session
                    )
                error = {"base": "pending"}
            except api.Problem:
                error = {"base": "expired"}
            except api.CLIENT_ERRORS:
                error = {"base": "cannot_connect"}
        if not error or error.get("base") == "expired":
            try:
                (
                    self.device,
                    self.qr,
                    self.token,
                ) = await self.hass.async_add_executor_job(api.new_qr)
                self.deadline = monotonic() + 180
            except api.CLIENT_ERRORS:
                return self.async_abort(reason="cannot_connect")
        return self.async_show_form(
            step_id="scan",
            data_schema=probatio.Schema(
                {
                    probatio.Optional("qr"): selector.QrCodeSelector(
                        config=selector.QrCodeSelectorConfig(data=self.qr, scale=5)
                    ),
                    probatio.Optional("refresh", default=False): bool,
                }
            ),
            errors=error,
        )
