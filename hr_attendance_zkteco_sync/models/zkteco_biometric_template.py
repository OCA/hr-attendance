# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import api, fields, models


class ZktecoFingerprintTemplate(models.Model):
    _name = "zkteco.fingerprint.template"
    _description = "Biometric Fingerprint Template"
    _order = "device_id, biometric_user_id, fid"

    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        ondelete="cascade",
        index=True,
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Device",
        required=True,
        ondelete="cascade",
        index=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        ondelete="set null",
        index=True,
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        required=True,
        index=True,
    )
    fid = fields.Integer(
        string="FID",
        default=0,
        required=True,
        help="Finger Index (0-9 according to ZKTeco standard).",
    )
    hand = fields.Selection(
        selection=[
            ("left", "Left"),
            ("right", "Right"),
        ],
    )
    finger = fields.Selection(
        selection=[
            ("little", "Little Finger"),
            ("ring", "Ring Finger"),
            ("middle", "Middle Finger"),
            ("index", "Index Finger"),
            ("thumb", "Thumb Finger"),
        ],
    )
    template_data = fields.Text(
        required=True,
    )
    valid = fields.Boolean(
        default=True,
    )

    @api.model
    def _fid_to_hand_finger(self, fid):
        """Map ZKTeco FID (0..9) to (hand, finger)."""
        mapping = {
            0: ("left", "little"),
            1: ("left", "ring"),
            2: ("left", "middle"),
            3: ("left", "index"),
            4: ("left", "thumb"),
            5: ("right", "thumb"),
            6: ("right", "index"),
            7: ("right", "middle"),
            8: ("right", "ring"),
            9: ("right", "little"),
        }
        return mapping.get(int(fid), ("right", "index"))

    @api.model
    def _hand_finger_to_fid(self, hand, finger):
        """Map (hand, finger) selection to ZKTeco FID (0..9)."""
        reverse_map = {
            ("left", "little"): 0,
            ("left", "ring"): 1,
            ("left", "middle"): 2,
            ("left", "index"): 3,
            ("left", "thumb"): 4,
            ("right", "thumb"): 5,
            ("right", "index"): 6,
            ("right", "middle"): 7,
            ("right", "ring"): 8,
            ("right", "little"): 9,
        }
        return reverse_map.get((hand, finger), 6)


class ZktecoFaceTemplate(models.Model):
    _name = "zkteco.face.template"
    _description = "Biometric Face Template"
    _order = "device_id, biometric_user_id, face_index"

    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        ondelete="cascade",
        index=True,
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Device",
        required=True,
        ondelete="cascade",
        index=True,
    )
    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        ondelete="set null",
        index=True,
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        required=True,
        index=True,
    )
    face_index = fields.Integer(
        string="Face ID",
        default=0,
    )
    size = fields.Integer()
    template_data = fields.Text(
        required=True,
    )
    valid = fields.Boolean(
        default=True,
    )
