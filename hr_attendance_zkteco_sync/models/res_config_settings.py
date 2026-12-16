# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    biometric_minimal_attendance = fields.Boolean(
        string="Minimal Attendance",
        default=False,
        help="When enabled, calculates a single attendance entry per employee per day "
        "using the first punch as Check-In and the last punch as Check-Out.",
    )
    biometric_auto_sync_attendance = fields.Boolean(
        string="Auto Process Biometric Logs into Attendances",
        default=True,
        help="Automatically process raw biometric punch logs into "
        "HR Attendance records when downloaded or pushed via ADMS.",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    biometric_minimal_attendance = fields.Boolean(
        related="company_id.biometric_minimal_attendance",
        readonly=False,
        string="Minimal Attendance",
    )
    biometric_auto_sync_attendance = fields.Boolean(
        related="company_id.biometric_auto_sync_attendance",
        readonly=False,
        string="Auto Process Biometric Logs",
    )
