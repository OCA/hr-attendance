# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class ZktecoDeviceStatusCode(models.Model):
    _name = "zkteco.device.status.code"
    _description = "Biometric Device Status Code Mapping"
    _order = "status_code, id"

    device_id = fields.Many2one(
        "zkteco.device",
        string="Biometric Device",
        required=True,
        ondelete="cascade",
    )
    status_code = fields.Char(
        required=True,
        help="Numeric or alphanumeric status code sent by the biometric "
        "machine (e.g. 0, 1, 2, 3, 4, 5).",
    )
    status_type = fields.Selection(
        selection=[
            ("in", "Check-In"),
            ("out", "Check-Out"),
        ],
        string="Attendance State",
        required=True,
        default="in",
    )
    description = fields.Char()

    _sql_constraints = [
        (
            "device_status_code_uniq",
            "unique(device_id, status_code)",
            "Each Status Code must be unique per Biometric Device!",
        ),
    ]
