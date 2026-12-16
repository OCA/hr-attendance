# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class ZktecoEmployeeActionWizard(models.TransientModel):
    _name = "zkteco.employee.action.wizard"
    _description = "Employee Biometric Device Operation Wizard"

    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        required=True,
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Biometric Device",
        required=True,
        default=lambda self: self.env["zkteco.device"].search([], limit=1),
    )
    action_type = fields.Selection(
        selection=[
            ("scan", "Scan with Biometric"),
            ("update", "Update with Biometric"),
            ("remove", "Remove from Biometric"),
        ],
        string="Operation",
        required=True,
        default="update",
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        help="Optional custom Biometric PIN (when operating on a single employee).",
    )
    hand = fields.Selection(
        selection=[
            ("left", "Left"),
            ("right", "Right"),
        ],
        default="right",
    )
    finger = fields.Selection(
        selection=[
            ("thumb", "Thumb Finger"),
            ("index", "Index Finger"),
            ("middle", "Middle Finger"),
            ("ring", "Ring Finger"),
            ("little", "Little Finger"),
        ],
        default="index",
    )

    @api.onchange("device_id", "employee_ids")
    def _onchange_device_employee(self):
        if len(self.employee_ids) == 1 and self.device_id:
            emp = self.employee_ids[0]
            line = emp.biometric_device_line_ids.filtered(
                lambda bl: bl.device_id == self.device_id
            )[:1]
            self.biometric_user_id = line.biometric_user_id if line else str(emp.id)

    def action_confirm(self):
        self.ensure_one()
        device = self.device_id
        BioLine = self.env["hr.employee.biometric.line"]

        for emp in self.employee_ids:
            line = emp.biometric_device_line_ids.filtered(
                lambda bl: bl.device_id == device
            )[:1]
            pin = (
                self.biometric_user_id
                if (len(self.employee_ids) == 1 and self.biometric_user_id)
                else (line.biometric_user_id if line else str(emp.id))
            )

            if self.action_type in ("scan", "update"):
                if line:
                    line.biometric_user_id = pin
                else:
                    line = BioLine.create(
                        {
                            "employee_id": emp.id,
                            "device_id": device.id,
                            "biometric_user_id": pin,
                        }
                    )
                dev_user = device._upsert_device_user(
                    biometric_user_id=pin,
                    name=emp.name,
                    employee=emp,
                    card_number=emp.barcode
                    if (emp.barcode and emp.barcode.isdigit())
                    else False,
                )

                if device.is_adms:
                    card = (
                        emp.barcode if (emp.barcode and emp.barcode.isdigit()) else ""
                    )
                    emp_name = (emp.name or "")[:24]
                    cmd_payload = (
                        f"DATA UPDATE USERINFO PIN={pin}\tName={emp_name}\t"
                        f"Pri=0\tPasswd=\tCard={card}\tGrp=1\tTZ=0000000100000000"
                    )
                    device._queue_adms_command(
                        "DATA", cmd_payload, pin=pin, device_user=dev_user
                    )
                    if self.action_type == "scan":
                        fid = self.env[
                            "zkteco.fingerprint.template"
                        ]._hand_finger_to_fid(self.hand, self.finger)
                        enroll_payload = (
                            f"ENROLL_FP PIN={pin}\tFID={fid}\tRETRY=3\tOVERWRITE=1"
                        )
                        self.env["zkteco.device.command"].create(
                            {
                                "device_id": device.id,
                                "device_user_id": dev_user.id,
                                "name": "ENROLL_FP",
                                "pin": pin,
                                "command_payload": enroll_payload,
                                "state": "pending",
                            }
                        )
                else:
                    zk = device._get_zk_instance()
                    conn = None
                    try:
                        conn = zk.connect()
                        conn.disable_device()
                        uid_int = int(pin) if pin.isdigit() else emp.id
                        conn.set_user(
                            uid=uid_int,
                            name=(emp.name or "")[:24],
                            privilege=0,
                            password="",
                            group_id="",
                            user_id=str(pin),
                            card=int(emp.barcode)
                            if (emp.barcode and emp.barcode.isdigit())
                            else 0,
                        )
                        if self.action_type == "scan":
                            fid = self.env[
                                "zkteco.fingerprint.template"
                            ]._hand_finger_to_fid(self.hand, self.finger)
                            conn.enroll_user(uid=uid_int, temp_id=fid, user_id=str(pin))
                    except Exception as exc:
                        raise UserError(
                            _("Biometric operation failed on '%(name)s':\n%(error)s")
                            % {"name": device.name, "error": str(exc)}
                        ) from exc
                    finally:
                        if conn:
                            try:
                                conn.enable_device()
                                conn.disconnect()
                            except Exception as exc:
                                _logger.debug("Disconnect cleanup error: %s", exc)

            elif self.action_type == "remove":
                if device.is_adms:
                    del_payload = f"DATA DELETE USERINFO PIN={pin}"
                    device._queue_adms_command(
                        "DATA DELETE USERINFO", del_payload, pin=pin
                    )
                else:
                    zk = device._get_zk_instance()
                    conn = None
                    try:
                        conn = zk.connect()
                        conn.disable_device()
                        conn.delete_user(user_id=str(pin))
                    except Exception as exc:
                        raise UserError(
                            _(
                                "Failed to remove employee from "
                                "'%(name)s':\n%(error)s"
                            )
                            % {"name": device.name, "error": str(exc)}
                        ) from exc
                    finally:
                        if conn:
                            try:
                                conn.enable_device()
                                conn.disconnect()
                            except Exception as exc:
                                _logger.debug("Disconnect cleanup error: %s", exc)

                self.env["zkteco.device.user"].search(
                    [("device_id", "=", device.id), ("biometric_user_id", "=", pin)]
                ).unlink()
                if line:
                    line.unlink()

        msg_map = {
            "scan": _("Employee enrollment triggered on '%s'.") % device.name,
            "update": _("Employee details updated on '%s'.") % device.name,
            "remove": _("Employee removed from '%s'.") % device.name,
        }
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Biometric Operation Completed"),
                "message": msg_map.get(self.action_type),
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
