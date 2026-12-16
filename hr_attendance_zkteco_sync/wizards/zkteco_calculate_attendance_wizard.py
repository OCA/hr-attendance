# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, fields, models


class ZktecoCalculateAttendanceWizard(models.TransientModel):
    _name = "zkteco.calculate.attendance.wizard"
    _description = "Calculate Attendance from Biometric Logs"

    date_from = fields.Datetime(
        string="From Date",
    )
    date_to = fields.Datetime(
        string="To Date",
    )
    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        help="Leave empty to calculate attendance for all employees.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    minimal_attendance = fields.Boolean(
        related="company_id.biometric_minimal_attendance",
        readonly=True,
        string="Minimal Attendance Mode",
    )

    def action_calculate(self):
        self.ensure_one()
        processed = self.env["zkteco.attendance.log"].action_calculate_attendances(
            date_from=self.date_from,
            date_to=self.date_to,
            employee_ids=self.employee_ids.ids if self.employee_ids else None,
            company=self.company_id,
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Attendance Calculated"),
                "message": _("%s biometric punch log(s) processed into HR Attendances.")
                % processed,
                "type": "success",
                "sticky": False,
                "next": {"type": "ir.actions.act_window_close"},
            },
        }
