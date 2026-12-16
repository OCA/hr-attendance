# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo import _, api, fields, models


class ZktecoDeviceUser(models.Model):
    _name = "zkteco.device.user"
    _description = "Biometric Device User"
    _order = "device_id, biometric_user_id, id"

    name = fields.Char(
        string="Device User Name",
        required=True,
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
    uid = fields.Integer(
        string="Internal UID",
        default=0,
    )
    device_id = fields.Many2one(
        "zkteco.device",
        string="Device",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        "res.company",
        related="device_id.company_id",
        store=True,
        readonly=True,
    )
    card_number = fields.Char(
        help="RFID Card Number associated with this user on the biometric terminal.",
    )
    PRIVILEGE_SELECTION = [
        ("0", "Regular User"),
        ("1", "Enroller / Restricted"),
        ("2", "Enroller"),
        ("3", "Supervisor"),
        ("4", "Custom Role"),
        ("6", "Manager"),
        ("7", "Restricted Manager"),
        ("8", "Custom Supervisor"),
        ("10", "Custom Administrator"),
        ("12", "System Manager"),
        ("14", "Administrator"),
        ("15", "Restricted Administrator"),
    ]

    privilege = fields.Selection(
        selection=PRIVILEGE_SELECTION,
        default="0",
    )

    @api.model
    def _normalize_privilege(self, privilege):
        """Normalize raw ZKTeco firmware privilege byte to a valid selection key."""
        valid_keys = {key for key, _label in self.PRIVILEGE_SELECTION}
        raw_str = (
            str(privilege if privilege is not None else "0").replace("\x00", "").strip()
        )
        if raw_str in valid_keys:
            return raw_str
        try:
            val = int(raw_str)
        except (TypeError, ValueError):
            return "0"
        masked = val & 0xE
        if masked >= 14:
            return "14"
        if masked >= 6:
            return "6"
        if masked >= 2:
            return "2"
        return "1" if (val & 1) else "0"

    password = fields.Char()
    fingerprint_ids = fields.One2many(
        "zkteco.fingerprint.template",
        "device_user_id",
        string="Finger Prints",
    )
    face_template_ids = fields.One2many(
        "zkteco.face.template",
        "device_user_id",
        string="Face Templates",
    )
    command_ids = fields.One2many(
        "zkteco.device.command",
        "device_user_id",
        string="User Commands",
    )
    command_count = fields.Integer(
        compute="_compute_command_count",
        string="User Commands Count",
    )

    _sql_constraints = [
        (
            "device_biometric_user_uniq",
            "unique(device_id, biometric_user_id)",
            "Biometric User ID must be unique per device!",
        ),
    ]

    @api.depends("command_ids", "device_id.command_ids")
    def _compute_command_count(self):
        Command = self.env["zkteco.device.command"]
        for rec in self:
            rec.command_count = Command.search_count(
                [
                    ("device_id", "=", rec.device_id.id),
                    ("pin", "=", rec.biometric_user_id),
                ]
            )

    def write(self, vals):
        res = super().write(vals)
        if "employee_id" in vals:
            BioLine = self.env["hr.employee.biometric.line"]
            for rec in self:
                if rec.employee_id:
                    conflict_emp_line = BioLine.search(
                        [
                            ("device_id", "=", rec.device_id.id),
                            ("employee_id", "=", rec.employee_id.id),
                            ("biometric_user_id", "!=", rec.biometric_user_id),
                        ]
                    )
                    if conflict_emp_line:
                        conflict_emp_line.unlink()
                    existing = BioLine.search(
                        [
                            ("device_id", "=", rec.device_id.id),
                            ("biometric_user_id", "=", rec.biometric_user_id),
                        ],
                        limit=1,
                    )
                    if existing:
                        existing.employee_id = rec.employee_id.id
                    else:
                        BioLine.create(
                            {
                                "employee_id": rec.employee_id.id,
                                "device_id": rec.device_id.id,
                                "biometric_user_id": rec.biometric_user_id,
                            }
                        )
                    rec.fingerprint_ids.write({"employee_id": rec.employee_id.id})
                    rec.face_template_ids.write({"employee_id": rec.employee_id.id})
                    self.env["zkteco.attendance.log"].search(
                        [
                            ("device_id", "=", rec.device_id.id),
                            ("biometric_user_id", "=", rec.biometric_user_id),
                            ("employee_id", "=", False),
                        ]
                    ).write({"employee_id": rec.employee_id.id})
        return res

    def action_enroll_fingerprint(self):
        """Open wizard to choose hand and finger for fingerprint enrollment."""
        self.ensure_one()
        return {
            "name": _("Enroll Finger Print"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.enroll.fingerprint.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_device_user_id": self.id,
                "default_device_id": self.device_id.id,
                "default_biometric_user_id": self.biometric_user_id,
            },
        }

    def action_enroll_face(self):
        """Trigger face enrollment on the biometric terminal."""
        self.ensure_one()
        cmd_payload = (
            f"ENROLL_BIO TYPE=9\tPIN={self.biometric_user_id}\t"
            f"FID=0\tRETRY=3\tOVERWRITE=1"
        )
        cmd = self.env["zkteco.device.command"].create(
            {
                "device_id": self.device_id.id,
                "device_user_id": self.id,
                "name": "ENROLL_BIO",
                "pin": self.biometric_user_id,
                "command_payload": cmd_payload,
                "state": "pending",
            }
        )
        return self.device_id._notify_user(
            _("Face Enrollment Requested"),
            _(
                "Enrollment command (#%(cmd_id)s) created for user '%(user)s' "
                "(PIN %(pin)s) on '%(device)s'."
            )
            % {
                "cmd_id": cmd.id,
                "user": self.name,
                "pin": self.biometric_user_id,
                "device": self.device_id.name,
            },
            "success",
        )

    def action_sync_other_device(self):
        """Open wizard to transfer user and biometric templates to another device."""
        self.ensure_one()
        return {
            "name": _("Sync with Other Device"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.sync.user.device.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_device_user_id": self.id,
                "default_source_device_id": self.device_id.id,
                "default_biometric_user_id": self.biometric_user_id,
            },
        }

    def action_view_user_commands(self):
        self.ensure_one()
        return {
            "name": _("User Commands"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.device.command",
            "view_mode": "list,form",
            "domain": [
                ("device_id", "=", self.device_id.id),
                ("pin", "=", self.biometric_user_id),
            ],
            "context": {
                "default_device_id": self.device_id.id,
                "default_device_user_id": self.id,
                "default_pin": self.biometric_user_id,
            },
        }
