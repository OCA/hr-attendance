# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    biometric_device_id = fields.Many2one(
        "zkteco.device",
        string="Biometric Device",
        ondelete="set null",
        readonly=True,
    )
    is_biometric = fields.Boolean(
        string="From Biometric Device",
        default=False,
        readonly=True,
    )
