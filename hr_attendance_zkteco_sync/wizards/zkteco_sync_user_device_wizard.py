# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ZktecoSyncUserDeviceWizard(models.TransientModel):
    _name = "zkteco.sync.user.device.wizard"
    _description = "Sync Biometric User with Another Device"

    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        required=True,
        ondelete="cascade",
    )
    source_device_id = fields.Many2one(
        "zkteco.device",
        string="Source Device",
        required=True,
    )
    target_device_id = fields.Many2one(
        "zkteco.device",
        string="Biometric Device",
        required=True,
        domain="[('id', '!=', source_device_id)]",
    )
    biometric_user_id = fields.Char(
        string="User ID",
        required=True,
    )

    @api.onchange("target_device_id")
    def _onchange_target_device_id(self):
        if self.device_user_id and self.target_device_id:
            emp = self.device_user_id.employee_id
            if emp:
                line = emp.biometric_device_line_ids.filtered(
                    lambda bl: bl.device_id == self.target_device_id
                )[:1]
                if line:
                    self.biometric_user_id = line.biometric_user_id
                    return
            self.biometric_user_id = self.device_user_id.biometric_user_id

    def action_sync_user(self):
        self.ensure_one()
        src_user = self.device_user_id
        target = self.target_device_id
        pin = str(self.biometric_user_id).strip()

        # 1. Create or update user and templates in Odoo for target device
        target_user = target._upsert_device_user(
            biometric_user_id=pin,
            name=src_user.name,
            employee=src_user.employee_id,
            card_number=src_user.card_number,
            privilege=src_user.privilege,
            password=src_user.password,
        )
        for fp in src_user.fingerprint_ids:
            target._upsert_fingerprint_template(
                biometric_user_id=pin,
                fid=fp.fid,
                template_data=fp.template_data,
                valid=1 if fp.valid else 0,
            )
        for face in src_user.face_template_ids:
            target._upsert_face_template(
                biometric_user_id=pin,
                fid=face.face_index,
                template_data=face.template_data,
                size=face.size,
                valid=1 if face.valid else 0,
            )

        # 2. Push to physical target device
        if target.is_adms:
            card = src_user.card_number or ""
            priv = src_user.privilege or "0"
            passwd = src_user.password or ""
            user_cmd = (
                f"DATA UPDATE USERINFO PIN={pin}\tName={(src_user.name or '')[:24]}\t"
                f"Pri={priv}\tPasswd={passwd}\tCard={card}\tGrp=1\tTZ=0000000100000000"
            )
            self.env["zkteco.device.command"].create(
                {
                    "device_id": target.id,
                    "device_user_id": target_user.id,
                    "name": "DATA UPDATE USERINFO",
                    "pin": pin,
                    "command_payload": user_cmd,
                    "state": "pending",
                }
            )
            for fp in src_user.fingerprint_ids:
                fp_size = len(fp.template_data or "")
                fp_cmd = (
                    f"DATA UPDATE FINGERTMP PIN={pin}\tFID={fp.fid}\t"
                    f"Size={fp_size}\tValid=1\tTMP={fp.template_data}"
                )
                self.env["zkteco.device.command"].create(
                    {
                        "device_id": target.id,
                        "device_user_id": target_user.id,
                        "name": "DATA UPDATE FINGERTMP",
                        "pin": pin,
                        "command_payload": fp_cmd,
                        "state": "pending",
                    }
                )
            for face in src_user.face_template_ids:
                face_size = face.size or len(face.template_data or "")
                face_cmd = (
                    f"DATA UPDATE FACE PIN={pin}\tFID={face.face_index}\t"
                    f"Size={face_size}\tValid=1\tTMP={face.template_data}"
                )
                self.env["zkteco.device.command"].create(
                    {
                        "device_id": target.id,
                        "device_user_id": target_user.id,
                        "name": "DATA UPDATE FACE",
                        "pin": pin,
                        "command_payload": face_cmd,
                        "state": "pending",
                    }
                )
        else:
            zk = target._get_zk_instance()
            conn = None
            try:
                conn = zk.connect()
                conn.disable_device()
                uid_int = int(pin) if pin.isdigit() else target_user.id
                conn.set_user(
                    uid=uid_int,
                    name=(src_user.name or "")[:24],
                    privilege=int(src_user.privilege or 0),
                    password=src_user.password or "",
                    group_id="",
                    user_id=str(pin),
                    card=int(src_user.card_number)
                    if (src_user.card_number and src_user.card_number.isdigit())
                    else 0,
                )
            except Exception as exc:
                raise UserError(
                    _("Failed to transfer user to device '%(name)s':\n%(error)s")
                    % {"name": target.name, "error": str(exc)}
                ) from exc
            finally:
                if conn:
                    try:
                        conn.enable_device()
                        conn.disconnect()
                    except Exception as exc:
                        _logger.debug("Disconnect cleanup error: %s", exc)

        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("User Synchronized"),
                "message": _(
                    "User '%(user)s' (PIN %(pin)s) has been synchronized "
                    "to device '%(device)s'."
                )
                % {"user": src_user.name, "pin": pin, "device": target.name},
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
