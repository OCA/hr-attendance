# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import logging
from datetime import timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.base.models.res_partner import _tz_get

_logger = logging.getLogger(__name__)

try:
    from zk import ZK
except ImportError:
    ZK = None


class ZktecoDevice(models.Model):
    _name = "zkteco.device"
    _description = "ZKTeco Biometric Terminal"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "name, id"

    name = fields.Char(
        string="Terminal Name",
        required=True,
        tracking=True,
    )
    active = fields.Boolean(
        default=True,
        tracking=True,
    )
    ip_address = fields.Char(
        string="Host / IP Address",
        tracking=True,
        help="IP address or hostname of the ZKTeco terminal "
        "for direct TCP/UDP connection.",
    )
    port = fields.Integer(
        string="TCP/UDP Port",
        default=4370,
        tracking=True,
        help="Network port used by the terminal (4370 by default).",
    )
    serial_number = fields.Char(
        index=True,
        tracking=True,
        help="Unique hardware serial number used by the ADMS push protocol.",
    )
    is_adms = fields.Boolean(
        string="Use ADMS Push Protocol",
        default=False,
        tracking=True,
        help="Receive attendance logs and send commands over HTTP (/iclock/cdata).",
    )
    is_password_set = fields.Boolean(
        string="Use Comm Key",
        default=False,
    )
    device_password = fields.Integer(
        string="Comm Key",
        default=0,
        help="Numeric communication password configured "
        "in the terminal network settings.",
    )
    tz = fields.Selection(
        _tz_get,
        string="Terminal Timezone",
        required=True,
        default=lambda self: self.env.user.tz or "Europe/Madrid",
        help="Local timezone configured on the biometric hardware clock.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    last_connection = fields.Datetime(
        string="Last Heartbeat / Sync",
        readonly=True,
    )
    usage_type = fields.Selection(
        selection=[
            ("both", "Auto / Alternating (In & Out)"),
            ("in", "Check-In Only"),
            ("out", "Check-Out Only"),
        ],
        string="Punch Direction Mode",
        default="both",
        required=True,
        tracking=True,
        help="Defines how raw punches from this terminal are interpreted:\n"
        "- Auto / Alternating: Alternates Check-In and Check-Out "
        "(or uses Punch Code Mapping).\n"
        "- Check-In Only: Every punch is recorded as a Check-In.\n"
        "- Check-Out Only: Every punch is recorded as a Check-Out.",
    )
    is_status_code_based = fields.Boolean(
        string="Map by Terminal Punch Code",
        default=False,
        help="Use the Punch Code Mapping table to classify "
        "Check-In and Check-Out events.",
    )
    state = fields.Selection(
        selection=[
            ("not_connected", "Offline"),
            ("connected", "Online"),
        ],
        string="Connection Status",
        default="not_connected",
        tracking=True,
    )

    # ADMS Protocol Settings
    adms_delay = fields.Integer(
        string="Heartbeat Delay (s)",
        default=10,
        help="Seconds between normal polling requests from the terminal.",
    )
    adms_error_delay = fields.Integer(
        string="Retry Delay on Error (s)",
        default=30,
        help="Seconds to wait before retrying after a transmission error.",
    )
    adms_realtime = fields.Boolean(
        string="Real-Time Push",
        default=True,
        help="Push attendance events immediately when an employee punches.",
    )
    adms_trans_interval = fields.Integer(
        string="Transmission Interval (min)",
        default=2,
        help="Minutes between periodic data synchronization checks.",
    )
    adms_trans_times = fields.Char(
        string="Scheduled Sync Times",
        default="00:00;14:05",
        help="Semicolon-separated HH:MM schedule for batch synchronization.",
    )

    # Date range filter for downloading attendance logs
    start_time = fields.Datetime(
        string="Sync From",
        help="Optional start timestamp when querying or filtering punch logs.",
    )
    end_time = fields.Datetime(
        string="Sync To",
        help="Optional end timestamp when querying or filtering punch logs.",
    )
    clear_logs_after_sync = fields.Boolean(
        string="Clear Terminal Logs After Sync",
        default=False,
        tracking=True,
        help="If enabled, attendance logs are cleared from the ZKTeco terminal memory "
        "after a full TCP/IP download. Disabled by default so the terminal preserves "
        "all historical records and Odoo only imports new punches.",
    )
    adms_attlog_stamp = fields.Char(
        string="Last ADMS ATTLOG Stamp",
        readonly=True,
        copy=False,
        help="Watermark stamp reported by the ADMS terminal "
        "so only new attendance logs are pushed.",
    )
    adms_operlog_stamp = fields.Char(
        string="Last ADMS OPERLOG Stamp",
        readonly=True,
        copy=False,
        help="Watermark stamp reported by the ADMS terminal "
        "so only new user/template operations are pushed.",
    )

    # Relational tabs
    status_code_ids = fields.One2many(
        "zkteco.device.status.code",
        "device_id",
        string="Punch Code Mapping",
    )
    log_ids = fields.One2many(
        "zkteco.attendance.log",
        "device_id",
        string="Punch Logs",
    )
    command_ids = fields.One2many(
        "zkteco.device.command",
        "device_id",
        string="ADMS Command Queue",
    )
    device_user_ids = fields.One2many(
        "zkteco.device.user",
        "device_id",
        string="Terminal Users",
    )
    fingerprint_ids = fields.One2many(
        "zkteco.fingerprint.template",
        "device_id",
        string="Fingerprint Templates",
    )
    face_template_ids = fields.One2many(
        "zkteco.face.template",
        "device_id",
        string="Facial Templates",
    )

    device_user_count = fields.Integer(
        compute="_compute_counts",
        string="Enrolled Users",
    )
    fingerprint_count = fields.Integer(
        compute="_compute_counts",
        string="Fingerprints",
    )
    face_template_count = fields.Integer(
        compute="_compute_counts",
        string="Face Templates",
    )
    log_count = fields.Integer(
        compute="_compute_counts",
        string="Punch Logs Count",
    )
    command_count = fields.Integer(
        compute="_compute_counts",
        string="Queued Commands",
    )

    _sql_constraints = [
        (
            "serial_number_uniq",
            "unique(serial_number)",
            "The Serial Number of the ZKTeco terminal must be unique!",
        ),
    ]

    @api.depends(
        "device_user_ids",
        "fingerprint_ids",
        "face_template_ids",
        "log_ids",
        "command_ids",
    )
    def _compute_counts(self):
        for device in self:
            device.device_user_count = len(device.device_user_ids)
            device.fingerprint_count = len(device.fingerprint_ids)
            device.face_template_count = len(device.face_template_ids)
            device.log_count = len(device.log_ids)
            device.command_count = len(device.command_ids)

    @api.constrains("is_adms", "serial_number", "ip_address", "port")
    def _check_connection_params(self):
        for device in self:
            if device.is_adms and not device.serial_number:
                raise ValidationError(
                    _("Serial Number is required when ADMS Push Protocol is enabled.")
                )
            if not device.is_adms and (not device.ip_address or not device.port):
                raise ValidationError(
                    _(
                        "Host / IP Address and Port are required "
                        "for direct TCP/UDP mode."
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        devices = super().create(vals_list)
        for device in devices:
            if not device.status_code_ids:
                device._create_default_status_codes()
        return devices

    def _create_default_status_codes(self):
        self.ensure_one()
        default_codes = [
            {"status_code": "0", "status_type": "in", "description": _("Check-In")},
            {"status_code": "1", "status_type": "out", "description": _("Check-Out")},
            {"status_code": "2", "status_type": "out", "description": _("Break Out")},
            {"status_code": "3", "status_type": "in", "description": _("Break In")},
            {"status_code": "4", "status_type": "in", "description": _("Overtime In")},
            {
                "status_code": "5",
                "status_type": "out",
                "description": _("Overtime Out"),
            },
        ]
        self.env["zkteco.device.status.code"].create(
            [{**vals, "device_id": self.id} for vals in default_codes]
        )

    # -------------------------------------------------------------------------
    # Direct TCP/IP Connection Helpers (pyzk)
    # -------------------------------------------------------------------------
    def _get_zk_instance(self):
        self.ensure_one()
        if ZK is None:
            raise UserError(
                _(
                    "The Python library 'pyzk' is required for direct TCP/IP "
                    "connections. Install it with 'pip install pyzk' or switch "
                    "the terminal to ADMS mode."
                )
            )
        password = self.device_password if self.is_password_set else 0
        return ZK(
            self.ip_address,
            port=self.port,
            timeout=15,
            password=password,
            force_udp=False,
            ommit_ping=True,
        )

    def _device_tz_to_utc(self, naive_dt):
        """Convert naive datetime in terminal timezone to naive UTC datetime."""
        self.ensure_one()
        if not naive_dt:
            return False
        tz_name = self.tz or self.env.user.tz or "UTC"
        try:
            local_tz = pytz.timezone(tz_name)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC
        local_dt = local_tz.localize(naive_dt, is_dst=None)
        return local_dt.astimezone(pytz.UTC).replace(tzinfo=None)

    def _utc_to_device_tz(self, utc_dt):
        """Convert naive UTC datetime to naive datetime in terminal timezone."""
        self.ensure_one()
        if not utc_dt:
            return False
        tz_name = self.tz or self.env.user.tz or "UTC"
        try:
            local_tz = pytz.timezone(tz_name)
        except pytz.UnknownTimeZoneError:
            local_tz = pytz.UTC
        aware_utc = pytz.UTC.localize(utc_dt)
        return aware_utc.astimezone(local_tz).replace(tzinfo=None)

    # -------------------------------------------------------------------------
    # Terminal Action Buttons
    # -------------------------------------------------------------------------
    def action_test_connection(self):
        """Verify terminal connectivity (Direct TCP/UDP or ADMS heartbeat status)."""
        self.ensure_one()
        if self.is_adms:
            if self.last_connection and (
                fields.Datetime.now() - self.last_connection
            ) <= timedelta(minutes=15):
                self.state = "connected"
                return self._notify_user(
                    _("Terminal Online"),
                    _(
                        "ADMS terminal '%(name)s' (SN: %(sn)s) is online. "
                        "Last heartbeat: %(last)s."
                    )
                    % {
                        "name": self.name,
                        "sn": self.serial_number,
                        "last": self.last_connection,
                    },
                    "success",
                )
            self._queue_adms_command("INFO", "INFO")
            return self._notify_user(
                _("Awaiting ADMS Heartbeat"),
                _(
                    "Queued INFO check for terminal '%(name)s' (SN: %(sn)s). "
                    "Verify that Cloud Server settings on the terminal "
                    "point to this Odoo URL."
                )
                % {"name": self.name, "sn": self.serial_number},
                "warning",
            )

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            serial = (conn.get_serialnumber() or "").replace("\x00", "").strip()
            vals = {
                "state": "connected",
                "last_connection": fields.Datetime.now(),
            }
            if serial and not self.serial_number:
                vals["serial_number"] = serial
            self.write(vals)
            return self._notify_user(
                _("Connection Verified"),
                _("Connected to ZKTeco terminal '%(name)s' (%(ip)s:%(port)s).")
                % {"name": self.name, "ip": self.ip_address, "port": self.port},
                "success",
            )
        except Exception as exc:
            self.write({"state": "not_connected"})
            raise UserError(
                _("Could not reach terminal '%(name)s' (%(ip)s:%(port)s):\n%(error)s")
                % {
                    "name": self.name,
                    "ip": self.ip_address,
                    "port": self.port,
                    "error": str(exc),
                }
            ) from exc
        finally:
            if conn:
                try:
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def action_refresh(self):
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_restart_device(self):
        """Send a reboot instruction to the terminal."""
        self.ensure_one()
        if self.is_adms:
            self._queue_adms_command("REBOOT", "REBOOT")
            return self._notify_user(
                _("Reboot Queued"),
                _("A REBOOT command has been queued for terminal '%s'.") % self.name,
                "info",
            )

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            conn.restart()
            conn = None
            return self._notify_user(
                _("Terminal Rebooting"),
                _("Reboot signal sent to '%s'.") % self.name,
                "success",
            )
        except Exception as exc:
            raise UserError(
                _("Unable to reboot terminal '%(name)s':\n%(error)s")
                % {"name": self.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def _queue_adms_command(self, name, payload, pin=False, device_user=False):
        """Enqueue a pending ADMS command for the terminal."""
        self.ensure_one()
        return self.env["zkteco.device.command"].create(
            {
                "device_id": self.id,
                "device_user_id": device_user.id if device_user else False,
                "name": name,
                "pin": str(pin) if pin else False,
                "command_payload": payload or name,
                "state": "pending",
            }
        )

    # -------------------------------------------------------------------------
    # User & Employee Synchronization
    # -------------------------------------------------------------------------
    def action_download_device_users(self):
        """Pull users and biometric templates from the terminal into Odoo."""
        self.ensure_one()
        if self.is_adms:
            self._queue_adms_command("DATA QUERY USERINFO", "DATA QUERY USERINFO")
            return self._notify_user(
                _("User Query Queued"),
                _("Command 'DATA QUERY USERINFO' queued for terminal '%s'.")
                % self.name,
                "info",
            )

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            conn.disable_device()
            users = conn.get_users() or []
            templates = []
            try:
                templates = conn.get_templates() or []
            except Exception as exc:
                _logger.warning("Could not fetch fingerprint templates: %s", exc)

            synced_count = 0
            for zk_user in users:
                pin = str(zk_user.user_id or zk_user.uid)
                self._upsert_device_user(
                    biometric_user_id=pin,
                    name=zk_user.name or pin,
                    card_number=str(zk_user.card)
                    if getattr(zk_user, "card", 0)
                    else False,
                    privilege=str(getattr(zk_user, "privilege", 0)),
                    password=getattr(zk_user, "password", "") or "",
                    uid=getattr(zk_user, "uid", 0),
                )
                synced_count += 1

            uid_to_pin = {
                getattr(u, "uid", 0): str(u.user_id or u.uid)
                .replace("\x00", "")
                .strip()
                for u in users
            }
            for tpl in templates:
                pin = uid_to_pin.get(getattr(tpl, "uid", 0))
                if not pin:
                    continue
                fid = getattr(tpl, "fid", 0)
                raw_tpl = getattr(tpl, "template", b"")
                if not raw_tpl:
                    continue
                tpl_b64 = (
                    base64.b64encode(raw_tpl).decode("ascii")
                    if isinstance(raw_tpl, bytes)
                    else str(raw_tpl).replace("\x00", "").strip()
                )
                if not tpl_b64:
                    continue
                self._upsert_fingerprint_template(
                    biometric_user_id=pin,
                    fid=fid,
                    template_data=tpl_b64,
                )

            self.write(
                {
                    "state": "connected",
                    "last_connection": fields.Datetime.now(),
                }
            )
            return self._notify_user(
                _("Users Imported"),
                _("%(count)s terminal user(s) synchronized from '%(name)s'.")
                % {"count": synced_count, "name": self.name},
                "success",
            )
        except Exception as exc:
            raise UserError(
                _("Failed to pull users from '%(name)s':\n%(error)s")
                % {"name": self.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.enable_device()
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def action_sync_employees(self):
        """Push and synchronize Odoo employees with the terminal."""
        self.ensure_one()
        if self.is_adms:
            return self.action_export_employees()

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            conn.disable_device()
            zk_users = conn.get_users() or []
            for zk_user in zk_users:
                pin = str(zk_user.user_id or zk_user.uid)
                self._upsert_device_user(
                    biometric_user_id=pin,
                    name=zk_user.name or pin,
                    card_number=str(zk_user.card)
                    if getattr(zk_user, "card", 0)
                    else False,
                    privilege=str(getattr(zk_user, "privilege", 0)),
                    password=getattr(zk_user, "password", "") or "",
                    uid=getattr(zk_user, "uid", 0),
                )

            employees = self.env["hr.employee"].search(
                [("company_id", "in", [self.company_id.id, False])]
            )
            pushed = 0
            for emp in employees:
                bio_line = emp.biometric_device_line_ids.filtered(
                    lambda line: line.device_id == self
                )[:1]
                pin = bio_line.biometric_user_id if bio_line else str(emp.id)
                if not bio_line:
                    self.env["hr.employee.biometric.line"].create(
                        {
                            "employee_id": emp.id,
                            "device_id": self.id,
                            "biometric_user_id": pin,
                        }
                    )
                self._upsert_device_user(
                    biometric_user_id=pin,
                    name=emp.name,
                    employee=emp,
                )
                uid_int = int(pin) if pin.isdigit() else emp.id
                conn.set_user(
                    uid=uid_int,
                    name=(emp.name or "")[:24],
                    privilege=0,
                    password="",
                    group_id="",
                    user_id=str(pin),
                    card=int(emp.barcode)
                    if (emp.barcode and emp.barcode.isdigit())
                    else 0,
                )
                pushed += 1

            self.write(
                {
                    "state": "connected",
                    "last_connection": fields.Datetime.now(),
                }
            )
            return self._notify_user(
                _("Employees Synchronized"),
                _("%(count)s employee profile(s) synchronized with '%(name)s'.")
                % {"count": pushed, "name": self.name},
                "success",
            )
        except Exception as exc:
            raise UserError(
                _("Employee synchronization failed on '%(name)s':\n%(error)s")
                % {"name": self.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.enable_device()
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def action_export_employees(self):
        """Queue ADMS DATA UPDATE USERINFO commands for company employees."""
        self.ensure_one()
        employees = self.env["hr.employee"].search(
            [("company_id", "in", [self.company_id.id, False])]
        )
        exported_count = 0
        for emp in employees:
            bio_line = emp.biometric_device_line_ids.filtered(
                lambda line: line.device_id == self
            )[:1]
            pin = bio_line.biometric_user_id if bio_line else str(emp.id)
            if not bio_line:
                self.env["hr.employee.biometric.line"].create(
                    {
                        "employee_id": emp.id,
                        "device_id": self.id,
                        "biometric_user_id": pin,
                    }
                )
            dev_user = self._upsert_device_user(
                biometric_user_id=pin,
                name=emp.name,
                employee=emp,
            )
            card = emp.barcode if (emp.barcode and emp.barcode.isdigit()) else ""
            cmd_payload = (
                f"DATA UPDATE USERINFO PIN={pin}\tName={(emp.name or '')[:24]}\t"
                f"Pri=0\tPasswd=\tCard={card}\tGrp=1\tTZ=0000000100000000"
            )
            self._queue_adms_command("DATA", cmd_payload, pin=pin, device_user=dev_user)
            exported_count += 1

        return self._notify_user(
            _("Employees Queued for ADMS Push"),
            _("%(count)s user update command(s) queued for terminal '%(name)s'.")
            % {"count": exported_count, "name": self.name},
            "success",
        )

    def _upsert_device_user(
        self,
        biometric_user_id,
        name=None,
        employee=None,
        card_number=False,
        privilege="0",
        password="",
        uid=0,
    ):
        """Create or update a zkteco.device.user record and link to hr.employee."""
        self.ensure_one()

        def _clean(val):
            return str(val).replace("\x00", "").strip() if val else ""

        pin = _clean(biometric_user_id)
        clean_name = _clean(name)
        clean_card = _clean(card_number) or False
        clean_password = _clean(password)
        DeviceUser = self.env["zkteco.device.user"]
        BioLine = self.env["hr.employee.biometric.line"]

        dev_user = DeviceUser.search(
            [
                ("device_id", "=", self.id),
                ("biometric_user_id", "=", pin),
            ],
            limit=1,
        )

        if not employee:
            bio_line = BioLine.search(
                [
                    ("device_id", "=", self.id),
                    ("biometric_user_id", "=", pin),
                ],
                limit=1,
            )
            if bio_line:
                employee = bio_line.employee_id
            elif clean_name:
                employee = self.env["hr.employee"].search(
                    [
                        ("name", "=ilike", clean_name),
                        ("company_id", "in", [self.company_id.id, False]),
                    ],
                    limit=1,
                )

        vals = {
            "device_id": self.id,
            "biometric_user_id": pin,
        }
        if clean_name:
            vals["name"] = clean_name
        elif not dev_user:
            vals["name"] = employee.name if employee else pin
        if employee:
            vals["employee_id"] = employee.id
        if clean_card:
            vals["card_number"] = clean_card
        if privilege is not None:
            vals["privilege"] = DeviceUser._normalize_privilege(privilege)
        if clean_password:
            vals["password"] = clean_password
        if uid:
            vals["uid"] = uid

        if dev_user:
            dev_user.write(vals)
        else:
            dev_user = DeviceUser.create(vals)

        if dev_user.employee_id:
            existing_line = BioLine.search(
                [
                    ("device_id", "=", self.id),
                    ("biometric_user_id", "=", pin),
                ],
                limit=1,
            )
            if not existing_line:
                BioLine.create(
                    {
                        "employee_id": dev_user.employee_id.id,
                        "device_id": self.id,
                        "biometric_user_id": pin,
                    }
                )
        return dev_user

    def _upsert_fingerprint_template(
        self, biometric_user_id, fid, template_data, valid=1
    ):
        self.ensure_one()
        pin = str(biometric_user_id).strip()
        dev_user = self._upsert_device_user(biometric_user_id=pin)
        FpTemplate = self.env["zkteco.fingerprint.template"]
        hand, finger = FpTemplate._fid_to_hand_finger(int(fid))
        existing = FpTemplate.search(
            [
                ("device_id", "=", self.id),
                ("biometric_user_id", "=", pin),
                ("fid", "=", int(fid)),
            ],
            limit=1,
        )
        vals = {
            "device_id": self.id,
            "device_user_id": dev_user.id,
            "employee_id": dev_user.employee_id.id if dev_user.employee_id else False,
            "biometric_user_id": pin,
            "fid": int(fid),
            "hand": hand,
            "finger": finger,
            "template_data": template_data,
            "valid": bool(int(valid)),
        }
        if existing:
            existing.write(vals)
            return existing
        return FpTemplate.create(vals)

    def _upsert_face_template(
        self, biometric_user_id, fid, template_data, size=0, valid=1
    ):
        self.ensure_one()
        pin = str(biometric_user_id).strip()
        dev_user = self._upsert_device_user(biometric_user_id=pin)
        FaceTemplate = self.env["zkteco.face.template"]
        existing = FaceTemplate.search(
            [
                ("device_id", "=", self.id),
                ("biometric_user_id", "=", pin),
                ("face_index", "=", int(fid)),
            ],
            limit=1,
        )
        vals = {
            "device_id": self.id,
            "device_user_id": dev_user.id,
            "employee_id": dev_user.employee_id.id if dev_user.employee_id else False,
            "biometric_user_id": pin,
            "face_index": int(fid),
            "template_data": template_data,
            "size": int(size or len(template_data or "")),
            "valid": bool(int(valid)),
        }
        if existing:
            existing.write(vals)
            return existing
        return FaceTemplate.create(vals)

    # -------------------------------------------------------------------------
    # Attendance Log Download & Processing
    # -------------------------------------------------------------------------
    def action_download_attendance(self):
        """Fetch punch logs from the terminal (Direct TCP/UDP or ADMS query)."""
        self.ensure_one()
        if self.is_adms:
            start_dt = self.start_time or (fields.Datetime.now() - timedelta(days=7))
            end_dt = self.end_time or fields.Datetime.now()
            start_local = self._utc_to_device_tz(start_dt).strftime("%Y-%m-%d %H:%M:%S")
            end_local = self._utc_to_device_tz(end_dt).strftime("%Y-%m-%d %H:%M:%S")
            cmd = f"DATA QUERY ATTLOG StartTime={start_local}\tEndTime={end_local}"
            self._queue_adms_command("DATA QUERY ATTLOG", cmd)
            return self._notify_user(
                _("Attendance Query Queued"),
                _(
                    "Queued ATTLOG query (%(start)s to %(end)s) "
                    "for ADMS terminal '%(name)s'."
                )
                % {"start": start_local, "end": end_local, "name": self.name},
                "success",
            )

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            conn.disable_device()
            attendances = conn.get_attendance() or []

            # Pre-convert and filter candidate punches in memory
            candidates = []
            for att in attendances:
                pin = str(att.user_id or att.uid).replace("\x00", "").strip()
                punch_utc = self._device_tz_to_utc(att.timestamp)
                if not pin or not punch_utc:
                    continue
                if self.start_time and punch_utc < self.start_time:
                    continue
                if self.end_time and punch_utc > self.end_time:
                    continue
                status_code = str(getattr(att, "punch", getattr(att, "status", 0)))
                candidates.append((pin, punch_utc, status_code))

            # Pre-fetch existing (biometric_user_id, punching_time) in a single query
            # so only genuinely new punches are processed when logs are not cleared
            existing_keys = set()
            if candidates:
                min_dt = min(item[1] for item in candidates)
                max_dt = max(item[1] for item in candidates)
                existing_rows = self.env["zkteco.attendance.log"].search_read(
                    [
                        ("device_id", "=", self.id),
                        ("punching_time", ">=", min_dt),
                        ("punching_time", "<=", max_dt),
                    ],
                    ["biometric_user_id", "punching_time"],
                )
                existing_keys = {
                    (row["biometric_user_id"], row["punching_time"])
                    for row in existing_rows
                }

            created_count = 0
            for pin, punch_utc, status_code in candidates:
                if (pin, punch_utc) in existing_keys:
                    continue
                log = self._process_raw_punch(
                    biometric_user_id=pin,
                    punch_dt_utc=punch_utc,
                    raw_status_code=status_code,
                )
                if log:
                    existing_keys.add((pin, punch_utc))
                    created_count += 1

            # Optional log clearing on the physical terminal (disabled by default,
            # skipped if partial date filters are active to preserve filtered logs)
            cleared = False
            if self.clear_logs_after_sync and not self.start_time and not self.end_time:
                conn.clear_attendance()
                cleared = True

            self.write(
                {
                    "state": "connected",
                    "last_connection": fields.Datetime.now(),
                }
            )
            if self.company_id.biometric_auto_sync_attendance:
                self.env["zkteco.attendance.log"].action_calculate_attendances(
                    company=self.company_id
                )

            msg = _("%(count)s new punch log(s) fetched from '%(name)s'.") % {
                "count": created_count,
                "name": self.name,
            }
            if cleared:
                msg = _(
                    "%(count)s new punch log(s) fetched and terminal memory "
                    "cleared on '%(name)s'."
                ) % {"count": created_count, "name": self.name}

            return self._notify_user(
                _("Punch Logs Imported"),
                msg,
                "success",
            )
        except Exception as exc:
            raise UserError(
                _("Failed to fetch punch logs from '%(name)s':\n%(error)s")
                % {"name": self.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.enable_device()
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def action_clear_attendance_logs(self):
        """Clear logs from ZKTeco terminal memory (keeps Odoo records intact)."""
        self.ensure_one()
        if self.is_adms:
            self._queue_adms_command("CLEAR LOG", "CLEAR LOG")
            self.adms_attlog_stamp = False
            return self._notify_user(
                _("Clear Logs Queued"),
                _(
                    "Command 'CLEAR LOG' queued for ADMS terminal '%s'. "
                    "Records already imported in Odoo are preserved."
                )
                % self.name,
                "warning",
            )

        zk = self._get_zk_instance()
        conn = None
        try:
            conn = zk.connect()
            conn.disable_device()
            conn.clear_attendance()
            self.write(
                {
                    "state": "connected",
                    "last_connection": fields.Datetime.now(),
                }
            )
            return self._notify_user(
                _("Terminal Logs Cleared"),
                _(
                    "Attendance logs have been cleared from terminal '%s'. "
                    "Records already imported in Odoo are preserved."
                )
                % self.name,
                "success",
            )
        except Exception as exc:
            raise UserError(
                _("Failed to clear attendance logs on '%(name)s':\n%(error)s")
                % {"name": self.name, "error": str(exc)}
            ) from exc
        finally:
            if conn:
                try:
                    conn.enable_device()
                    conn.disconnect()
                except Exception as exc:
                    _logger.debug(
                        "Disconnect cleanup error on '%s': %s", self.name, exc
                    )

    def _resolve_punch_type(self, employee, punch_dt_utc, raw_status_code=None):
        """Classify a punch as 'in' or 'out' according to terminal rules."""
        self.ensure_one()
        if self.usage_type == "in":
            return "in"
        if self.usage_type == "out":
            return "out"

        if self.is_status_code_based and raw_status_code is not None:
            matched_code = self.status_code_ids.filtered(
                lambda c: c.status_code.strip() == str(raw_status_code).strip()
            )[:1]
            if matched_code:
                return matched_code.status_type

        if employee:
            prev_log = self.env["zkteco.attendance.log"].search(
                [
                    ("employee_id", "=", employee.id),
                    ("punching_time", "<", punch_dt_utc),
                ],
                order="punching_time desc, id desc",
                limit=1,
            )
            if prev_log and prev_log.punch_type == "in":
                return "out"
        return "in"

    def _process_raw_punch(
        self, biometric_user_id, punch_dt_utc, raw_status_code=None, verify_type=None
    ):
        """Record a zkteco.attendance.log entry if not already registered."""
        self.ensure_one()
        pin = str(biometric_user_id).replace("\x00", "").strip()
        if not pin or not punch_dt_utc:
            return False

        AttLog = self.env["zkteco.attendance.log"]
        existing = AttLog.search(
            [
                ("device_id", "=", self.id),
                ("biometric_user_id", "=", pin),
                ("punching_time", "=", punch_dt_utc),
            ],
            limit=1,
        )
        if existing:
            return False

        dev_user = self._upsert_device_user(biometric_user_id=pin)
        employee = dev_user.employee_id
        punch_type = self._resolve_punch_type(
            employee=employee,
            punch_dt_utc=punch_dt_utc,
            raw_status_code=raw_status_code,
        )
        return AttLog.create(
            {
                "device_id": self.id,
                "device_user_id": dev_user.id,
                "employee_id": employee.id if employee else False,
                "biometric_user_id": pin,
                "punching_time": punch_dt_utc,
                "punch_type": punch_type,
                "status_code": str(raw_status_code)
                if raw_status_code is not None
                else False,
                "verify_type": str(verify_type) if verify_type is not None else False,
                "company_id": self.company_id.id,
            }
        )

    # -------------------------------------------------------------------------
    # Smart Button Actions & Helpers
    # -------------------------------------------------------------------------
    def action_view_users(self):
        self.ensure_one()
        return {
            "name": _("Terminal Users"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.device.user",
            "view_mode": "list,form",
            "domain": [("device_id", "=", self.id)],
            "context": {"default_device_id": self.id},
        }

    def action_view_fingerprints(self):
        self.ensure_one()
        return {
            "name": _("Fingerprint Templates"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.fingerprint.template",
            "view_mode": "list,form",
            "domain": [("device_id", "=", self.id)],
            "context": {"default_device_id": self.id},
        }

    def action_view_face_templates(self):
        self.ensure_one()
        return {
            "name": _("Facial Templates"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.face.template",
            "view_mode": "list,form",
            "domain": [("device_id", "=", self.id)],
            "context": {"default_device_id": self.id},
        }

    def action_view_logs(self):
        self.ensure_one()
        return {
            "name": _("Punch Logs"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.attendance.log",
            "view_mode": "list,form",
            "domain": [("device_id", "=", self.id)],
            "context": {"default_device_id": self.id},
        }

    def action_view_commands(self):
        self.ensure_one()
        return {
            "name": _("ADMS Command Queue"),
            "type": "ir.actions.act_window",
            "res_model": "zkteco.device.command",
            "view_mode": "list,form",
            "domain": [("device_id", "=", self.id)],
            "context": {"default_device_id": self.id},
        }

    def _notify_user(self, title, message, notif_type="info"):
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": title,
                "message": message,
                "type": notif_type,
                "sticky": False,
            },
        }

    @api.model
    def _cron_sync_biometric_attendances(self):
        """Poll direct TCP/IP terminals and process pending punch logs."""
        devices = self.search([("active", "=", True), ("is_adms", "=", False)])
        for device in devices:
            try:
                device.action_download_attendance()
            except Exception as exc:
                _logger.warning(
                    "Scheduled ZKTeco sync failed for terminal '%s': %s",
                    device.name,
                    exc,
                )
        self.env["zkteco.attendance.log"].action_calculate_attendances()
