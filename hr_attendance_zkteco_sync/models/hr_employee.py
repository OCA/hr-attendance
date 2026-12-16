# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models


class HrEmployeeBiometricLine(models.Model):
    _name = "hr.employee.biometric.line"
    _description = "Employee Biometric Device Mapping"
    _order = "device_id, id"

    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        required=True,
        ondelete="cascade",
        index=True,
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        required=True,
        index=True,
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Biometric Attendance Device",
        required=True,
        ondelete="cascade",
        index=True,
    )

    _sql_constraints = [
        (
            "device_biometric_user_id_uniq",
            "unique(device_id, biometric_user_id)",
            "This Biometric User ID is already assigned "
            "on the selected Biometric Device!",
        ),
        (
            "employee_device_uniq",
            "unique(employee_id, device_id)",
            "An employee can only have one Biometric User ID per Biometric Device!",
        ),
    ]


class HrEmployee(models.Model):
    _inherit = "hr.employee"

    biometric_device_line_ids = fields.One2many(
        "hr.employee.biometric.line",
        "employee_id",
        string="Biometric Devices",
    )

    def action_scan_with_biometric(self):
        return self._open_biometric_action_wizard("scan")

    def action_update_with_biometric(self):
        return self._open_biometric_action_wizard("update")

    def action_remove_from_biometric(self):
        return self._open_biometric_action_wizard("remove")

    def _open_biometric_action_wizard(self, action_type):
        titles = {
            "scan": _("Scan with Biometric"),
            "update": _("Update with Biometric"),
            "remove": _("Remove from Biometric"),
        }
        return {
            "name": titles.get(action_type, _("Biometric Action")),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.employee.action.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_employee_ids": [(6, 0, self.ids)],
                "default_action_type": action_type,
            },
        }
