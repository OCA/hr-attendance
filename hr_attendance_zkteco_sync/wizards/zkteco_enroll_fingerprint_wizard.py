# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging

from odoo import _, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ZktecoEnrollFingerprintWizard(models.TransientModel):
    _name = "zkteco.enroll.fingerprint.wizard"
    _description = "Enroll Fingerprint on Biometric Device"

    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        required=True,
        ondelete="cascade",
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Device",
        required=True,
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        required=True,
    )
    hand = fields.Selection(
        selection=[
            ("left", "Left"),
            ("right", "Right"),
        ],
        default="left",
        required=True,
    )
    finger = fields.Selection(
        selection=[
            ("thumb", "Thumb Finger"),
            ("index", "Index Finger"),
            ("middle", "Middle Finger"),
            ("ring", "Ring Finger"),
            ("little", "Little Finger"),
        ],
        default="thumb",
        required=True,
    )

    def action_confirm_enroll(self):
        self.ensure_one()
        fid = self.env["zkteco.fingerprint.template"]._hand_finger_to_fid(
            self.hand, self.finger
        )
        device = self.device_id
        pin = self.biometric_user_id

        if device.is_adms:
            cmd_payload = f"ENROLL_FP PIN={pin}\tFID={fid}\tRETRY=3\tOVERWRITE=1"
            cmd = self.env["zkteco.device.command"].create(
                {
                    "device_id": device.id,
                    "device_user_id": self.device_user_id.id,
                    "name": "ENROLL_FP",
                    "pin": pin,
                    "command_payload": cmd_payload,
                    "state": "pending",
                }
            )
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Fingerprint Enrollment Queued"),
                    "message": _(
                        "Enrollment command (#%(cmd_id)s) created for PIN %(pin)s "
                        "(FID %(fid)s) on '%(device)s'."
                    )
                    % {
                        "cmd_id": cmd.id,
                        "pin": pin,
                        "fid": fid,
                        "device": device.name,
                    },
                    "type": "success",
                    "sticky": False,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }

        # Direct TCP/IP mode
        zk = device._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            uid_int = self.device_user_id.uid or (int(pin) if pin.isdigit() else 1)
            conn.enroll_user(uid=uid_int, temp_id=fid, user_id=str(pin))
            return {
                "type": "ir.actions.client",
                "tag": "display_notification",
                "params": {
                    "title": _("Fingerprint Enrollment Triggered"),
                    "message": _(
                        "Please place finger on biometric device '%s' "
                        "to complete enrollment."
                    )
                    % device.name,
                    "type": "success",
                    "sticky": False,
                    "next": {"type": "ir.actions.act_window_close"},
                },
            }
        except Exception as exc:
            raise UserError(
                _("Failed to start fingerprint enrollment on '%(name)s':\n%(error)s")
                % {"name": device.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.enable_device()
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug("Disconnect cleanup error: %s", exc)
