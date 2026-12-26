# Copyright 2026 Jan-Marten Veddeler
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    attendance_min_daily_rest = fields.Float(
        string="Minimum Daily Rest",
        default=11.0,
    )
    attendance_max_break = fields.Float(
        string="Longest Break",
        default=4.0,
    )
