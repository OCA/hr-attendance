# Copyright 2026 Jan-Marten Veddeler
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    attendance_min_daily_rest = fields.Float(
        related="company_id.attendance_min_daily_rest", readonly=False
    )
    attendance_max_break = fields.Float(
        related="company_id.attendance_max_break", readonly=False
    )
