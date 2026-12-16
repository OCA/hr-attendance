# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import fields, models


class ZktecoDeviceCommand(models.Model):
    _name = "zkteco.device.command"
    _description = "Biometric Device ADMS Command"
    _order = "id desc"

    device_id = fields.Many2one(
        "zkteco.device",
        string="Device",
        required=True,
        ondelete="cascade",
        index=True,
    )
    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        ondelete="set null",
    )
    name = fields.Char(
        string="Command Name",
        required=True,
    )
    pin = fields.Char(
        string="PIN",
        help="Biometric User ID targeted by this command.",
    )
    command_payload = fields.Text(
        required=True,
        help="Raw ADMS command line sent to the terminal via /iclock/getrequest.",
    )
    state = fields.Selection(
        selection=[
            ("pending", "Pending"),
            ("sent", "Sent"),
            ("success", "Executed"),
            ("failed", "Failed"),
        ],
        string="Status",
        default="pending",
        required=True,
        index=True,
    )
    return_code = fields.Char(
        readonly=True,
    )
    sent_date = fields.Datetime(
        string="Sent At",
        readonly=True,
    )
    executed_date = fields.Datetime(
        string="Executed At",
        readonly=True,
    )
