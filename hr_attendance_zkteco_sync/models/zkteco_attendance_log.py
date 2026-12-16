# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging
from collections import defaultdict

import pytz

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class ZktecoAttendanceLog(models.Model):
    _name = "zkteco.attendance.log"
    _description = "Biometric Attendance Log"
    _order = "punching_time desc, id desc"

    employee_id = fields.Many2one(
        "hr.employee",
        string="Employee",
        index=True,
        ondelete="set null",
    )
    device_user_id = fields.Many2one(
        "zkteco.device.user",
        string="Device User",
        ondelete="set null",
    )
    biometric_user_id = fields.Char(
        string="Biometric User ID",
        required=True,
        index=True,
    )
    punching_time = fields.Datetime(
        required=True,
        index=True,
    )
    punch_type = fields.Selection(
        selection=[
            ("in", "Check In"),
            ("out", "Check Out"),
        ],
        string="Status",
        required=True,
        default="in",
    )
    status_code = fields.Char(
        help="Raw punch state code received from the biometric terminal.",
    )
    verify_type = fields.Char(
        string="Verification Mode",
        help="Biometric verification method code "
        "(e.g., 1=Fingerprint, 4=Card, 15=Face).",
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
        string="Company",
        required=True,
        default=lambda self: self.env.company,
        index=True,
    )
    processed = fields.Boolean(
        default=False,
        index=True,
        help="Indicates whether this raw punch log has been processed "
        "into HR Attendance.",
    )
    attendance_id = fields.Many2one(
        "hr.attendance",
        string="HR Attendance",
        ondelete="set null",
    )

    _sql_constraints = [
        (
            "device_pin_time_uniq",
            "unique(device_id, biometric_user_id, punching_time)",
            "Duplicate biometric punch log for the same device, user, and timestamp!",
        ),
    ]

    @api.model
    def action_calculate_attendances(
        self, date_from=None, date_to=None, employee_ids=None, company=None
    ):
        """Process raw biometric logs into standard Odoo hr.attendance records.

        Supports two modes based on company settings (`biometric_minimal_attendance`):
        1. Standard mode (Minimal Attendance = False):
           Processes Check-In and Check-Out logs sequentially to build
           attendance intervals.
        2. Minimal Attendance mode (Minimal Attendance = True):
           Groups logs by employee and local date, taking the earliest punch of the day
           as Check-In and the latest punch of the day (if >1 punch) as Check-Out.
        """
        company = company or self.env.company
        domain = [
            ("employee_id", "!=", False),
            ("processed", "=", False),
        ]
        if company:
            domain.append(("company_id", "=", company.id))
        if date_from:
            domain.append(("punching_time", ">=", date_from))
        if date_to:
            domain.append(("punching_time", "<=", date_to))
        if employee_ids:
            domain.append(("employee_id", "in", employee_ids))

        # First attempt to link any unmapped logs that now have an employee mapping
        unmapped_domain = [("employee_id", "=", False), ("processed", "=", False)]
        for unmapped in self.search(unmapped_domain):
            bio_line = self.env["hr.employee.biometric.line"].search(
                [
                    ("device_id", "=", unmapped.device_id.id),
                    ("biometric_user_id", "=", unmapped.biometric_user_id),
                ],
                limit=1,
            )
            if bio_line and bio_line.employee_id:
                unmapped.employee_id = bio_line.employee_id.id

        logs = self.search(domain, order="employee_id, punching_time asc, id asc")
        if not logs:
            return 0

        if company.biometric_minimal_attendance:
            return self._calculate_minimal_attendance(logs)
        return self._calculate_sequential_attendance(logs)

    def _calculate_minimal_attendance(self, logs):
        """Group logs by employee and local day (first in, last out)."""
        Attendance = self.env["hr.attendance"]
        grouped = defaultdict(lambda: self.env["zkteco.attendance.log"])

        for log in logs:
            tz_name = (
                log.device_id.tz or log.employee_id.tz or self.env.user.tz or "UTC"
            )
            try:
                local_tz = pytz.timezone(tz_name)
            except pytz.UnknownTimeZoneError:
                local_tz = pytz.UTC
            local_date = (
                pytz.UTC.localize(log.punching_time).astimezone(local_tz).date()
            )
            grouped[(log.employee_id, local_date)] |= log

        processed_count = 0
        for (employee, local_date), day_logs in grouped.items():
            # Include already-processed logs of that day for accurate bounds
            first_log = day_logs[0]
            last_log = day_logs[-1]
            check_in_dt = first_log.punching_time
            check_out_dt = (
                last_log.punching_time
                if len(day_logs) > 1 and last_log.punching_time > check_in_dt
                else False
            )

            existing_att = Attendance.search(
                [
                    ("employee_id", "=", employee.id),
                    ("check_in", ">=", check_in_dt.replace(hour=0, minute=0, second=0)),
                    (
                        "check_in",
                        "<=",
                        check_in_dt.replace(hour=23, minute=59, second=59),
                    ),
                ],
                order="check_in asc",
                limit=1,
            )
            try:
                if existing_att:
                    vals = {}
                    if check_in_dt < existing_att.check_in:
                        vals["check_in"] = check_in_dt
                    if check_out_dt and (
                        not existing_att.check_out
                        or check_out_dt > existing_att.check_out
                    ):
                        vals["check_out"] = check_out_dt
                    elif not check_out_dt and check_in_dt > existing_att.check_in:
                        vals["check_out"] = check_in_dt
                    if vals:
                        existing_att.write(vals)
                    att = existing_att
                else:
                    att = Attendance.create(
                        {
                            "employee_id": employee.id,
                            "check_in": check_in_dt,
                            "check_out": check_out_dt,
                            "biometric_device_id": first_log.device_id.id,
                            "is_biometric": True,
                        }
                    )
                day_logs.write({"processed": True, "attendance_id": att.id})
                processed_count += len(day_logs)
            except Exception as exc:
                _logger.warning(
                    "Could not process minimal attendance for employee %s on %s: %s",
                    employee.name,
                    local_date,
                    exc,
                )
        return processed_count

    def _calculate_sequential_attendance(self, logs):
        """Process logs sequentially per employee by Check-In/Out punch_type."""
        Attendance = self.env["hr.attendance"]
        processed_count = 0

        by_employee = defaultdict(lambda: self.env["zkteco.attendance.log"])
        for log in logs:
            by_employee[log.employee_id] |= log

        for employee, emp_logs in by_employee.items():
            for log in emp_logs:
                try:
                    open_att = Attendance.search(
                        [
                            ("employee_id", "=", employee.id),
                            ("check_out", "=", False),
                        ],
                        order="check_in desc",
                        limit=1,
                    )
                    if log.punch_type == "in":
                        if open_att:
                            # If an open attendance is from earlier on the same day
                            # and device is 'both' without explicit status codes,
                            # close it; otherwise close previous or skip duplicate.
                            if log.punching_time == open_att.check_in:
                                log.write(
                                    {"processed": True, "attendance_id": open_att.id}
                                )
                                processed_count += 1
                                continue
                            if (
                                not log.device_id.is_status_code_based
                                and log.device_id.usage_type == "both"
                                and log.punching_time > open_att.check_in
                            ):
                                open_att.write({"check_out": log.punching_time})
                                log.write(
                                    {
                                        "punch_type": "out",
                                        "processed": True,
                                        "attendance_id": open_att.id,
                                    }
                                )
                                processed_count += 1
                                continue
                            if (
                                not log.device_id.is_status_code_based
                                and log.device_id.usage_type == "both"
                                and log.punching_time < open_att.check_in
                            ):
                                open_att.write(
                                    {
                                        "check_in": log.punching_time,
                                        "check_out": open_att.check_in,
                                    }
                                )
                                log.write(
                                    {"processed": True, "attendance_id": open_att.id}
                                )
                                processed_count += 1
                                continue
                            # Close stale open attendance before creating a new check-in
                            if log.punching_time > open_att.check_in:
                                open_att.write({"check_out": log.punching_time})

                        # Check if identical check_in already exists
                        dup_att = Attendance.search(
                            [
                                ("employee_id", "=", employee.id),
                                ("check_in", "=", log.punching_time),
                            ],
                            limit=1,
                        )
                        if dup_att:
                            log.write({"processed": True, "attendance_id": dup_att.id})
                        else:
                            new_att = Attendance.create(
                                {
                                    "employee_id": employee.id,
                                    "check_in": log.punching_time,
                                    "biometric_device_id": log.device_id.id,
                                    "is_biometric": True,
                                }
                            )
                            log.write({"processed": True, "attendance_id": new_att.id})
                        processed_count += 1
                    else:
                        # punch_type == 'out'
                        if open_att and log.punching_time >= open_att.check_in:
                            open_att.write({"check_out": log.punching_time})
                            log.write({"processed": True, "attendance_id": open_att.id})
                            processed_count += 1
                        else:
                            # Find latest attendance before punch_time on the same day
                            prev_att = Attendance.search(
                                [
                                    ("employee_id", "=", employee.id),
                                    ("check_in", "<=", log.punching_time),
                                ],
                                order="check_in desc",
                                limit=1,
                            )
                            if prev_att and (
                                not prev_att.check_out
                                or log.punching_time > prev_att.check_out
                            ):
                                prev_att.write({"check_out": log.punching_time})
                                log.write(
                                    {"processed": True, "attendance_id": prev_att.id}
                                )
                                processed_count += 1
                except Exception as exc:
                    _logger.warning(
                        "Failed to process biometric log %s for %s: %s",
                        log.id,
                        employee.name,
                        exc,
                    )
        return processed_count
