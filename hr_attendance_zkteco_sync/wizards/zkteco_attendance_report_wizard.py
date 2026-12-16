# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import base64
import csv
import io
from datetime import datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import xlsxwriter


class ZktecoDailyAttendanceLine(models.TransientModel):
    _name = "zkteco.daily.attendance.line"
    _description = "Daily Biometric Attendance Summary Line"
    _order = "status asc, employee_id asc"

    report_date = fields.Date(string="Date", required=True)
    employee_id = fields.Many2one("hr.employee", string="Employee", required=True)
    department_id = fields.Many2one(
        "hr.department",
        related="employee_id.department_id",
        string="Department",
        store=True,
    )
    job_id = fields.Many2one(
        "hr.job",
        related="employee_id.job_id",
        string="Job Position",
        store=True,
    )
    first_check_in = fields.Datetime(string="First Check-In")
    last_check_out = fields.Datetime(string="Last Check-Out")
    worked_hours = fields.Float()
    late_minutes = fields.Float(string="Late (Hours)")
    early_leave_minutes = fields.Float(string="Early Leave (Hours)")
    status = fields.Selection(
        selection=[
            ("present", "Present"),
            ("late", "Late Arrival"),
            ("early_leave", "Early Leaving"),
            ("absent", "Absent"),
        ],
        required=True,
        default="absent",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        default=lambda self: self.env.company,
    )

    @api.model
    def action_open_today_dashboard(self):
        """Generate today's attendance snapshot for active employees and open view."""
        today = fields.Date.context_today(self)
        wizard = self.env["zkteco.attendance.report.wizard"].create(
            {
                "report_category": "daily_attendance",
                "report_date": today,
            }
        )
        return wizard.action_view_daily_attendance()


class ZktecoAttendanceReportWizard(models.TransientModel):
    _name = "zkteco.attendance.report.wizard"
    _description = "Biometric Attendance Reports Wizard"

    report_category = fields.Selection(
        selection=[
            ("attendance", "Attendance Report"),
            ("daily_summary", "Daily Summary Report"),
            ("absence", "Absence Report"),
            ("daily_attendance", "Daily Attendance Report"),
        ],
        required=True,
        default="attendance",
    )
    attendance_report_type = fields.Selection(
        selection=[
            ("attendance", "Attendance Report"),
            ("attendance_log", "Attendance Log Report"),
        ],
        string="Report Type",
        default="attendance",
        required=True,
    )
    date_from = fields.Date(
        string="From Date",
        default=lambda self: fields.Date.context_today(self).replace(day=1),
    )
    date_to = fields.Date(
        string="To Date",
        default=fields.Date.context_today,
    )
    report_date = fields.Date(
        string="Date",
        default=fields.Date.context_today,
    )
    employee_ids = fields.Many2many(
        "hr.employee",
        string="Employees",
        help="Leave empty to include all active employees.",
    )
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        default=lambda self: self.env.company,
    )
    file_data = fields.Binary(string="Report File", readonly=True)
    file_name = fields.Char(readonly=True)

    @api.constrains("report_category", "date_from", "date_to", "report_date")
    def _check_dates(self):
        for rec in self:
            if rec.report_category in ("attendance", "absence"):
                if not rec.date_from or not rec.date_to:
                    raise ValidationError(
                        _("Both 'From Date' and 'To Date' are required.")
                    )
                if rec.date_from > rec.date_to:
                    raise ValidationError(
                        _("'From Date' cannot be later than 'To Date'.")
                    )
            else:
                if not rec.report_date:
                    raise ValidationError(_("Please select a Date."))

    def _get_target_employees(self):
        self.ensure_one()
        if self.employee_ids:
            return self.employee_ids
        return self.env["hr.employee"].search(
            [
                ("active", "=", True),
                ("company_id", "in", [self.company_id.id, False]),
            ],
            order="name asc",
        )

    def _date_bounds_utc(self, d_start, d_end):
        tz_name = self.env.user.tz or "Europe/Madrid"
        try:
            user_tz = pytz.timezone(tz_name)
        except pytz.UnknownTimeZoneError:
            user_tz = pytz.UTC
        dt_start = user_tz.localize(datetime.combine(d_start, time.min)).astimezone(
            pytz.UTC
        )
        dt_end = user_tz.localize(datetime.combine(d_end, time.max)).astimezone(
            pytz.UTC
        )
        return dt_start.replace(tzinfo=None), dt_end.replace(tzinfo=None)

    def _build_daily_lines_data(self, target_date):
        """Compute daily attendance status for each employee on target_date."""
        self.ensure_one()
        employees = self._get_target_employees()
        dt_start, dt_end = self._date_bounds_utc(target_date, target_date)
        attendances = self.env["hr.attendance"].search(
            [
                ("employee_id", "in", employees.ids),
                ("check_in", ">=", dt_start),
                ("check_in", "<=", dt_end),
            ],
            order="check_in asc",
        )
        att_by_emp = {}
        for att in attendances:
            att_by_emp.setdefault(att.employee_id.id, []).append(att)

        rows = []
        tz_name = self.env.user.tz or "Europe/Madrid"
        try:
            user_tz = pytz.timezone(tz_name)
        except pytz.UnknownTimeZoneError:
            user_tz = pytz.UTC

        weekday_str = str(target_date.weekday())
        for emp in employees:
            emp_atts = att_by_emp.get(emp.id, [])
            if not emp_atts:
                rows.append(
                    {
                        "report_date": target_date,
                        "employee_id": emp.id,
                        "employee_name": emp.name,
                        "department_name": emp.department_id.name or "",
                        "first_check_in": False,
                        "last_check_out": False,
                        "worked_hours": 0.0,
                        "late_minutes": 0.0,
                        "early_leave_minutes": 0.0,
                        "status": "absent",
                        "company_id": self.company_id.id,
                    }
                )
                continue

            first_in = emp_atts[0].check_in
            check_outs = [a.check_out for a in emp_atts if a.check_out]
            last_out = max(check_outs) if check_outs else False
            worked = sum(a.worked_hours for a in emp_atts)

            # Compare against employee calendar for late / early leave detection
            late_hrs = 0.0
            early_hrs = 0.0
            cal = emp.resource_calendar_id
            if cal:
                day_lines = cal.attendance_ids.filtered(
                    lambda a: a.dayofweek == weekday_str
                    and a.day_period in ("morning", "afternoon")
                )
                if day_lines:
                    sched_start = min(day_lines.mapped("hour_from"))
                    sched_end = max(day_lines.mapped("hour_to"))
                    local_in = pytz.UTC.localize(first_in).astimezone(user_tz)
                    actual_in_float = (
                        local_in.hour
                        + local_in.minute / 60.0
                        + local_in.second / 3600.0
                    )
                    if actual_in_float > sched_start + (5.0 / 60.0):
                        late_hrs = round(actual_in_float - sched_start, 2)
                    if last_out:
                        local_out = pytz.UTC.localize(last_out).astimezone(user_tz)
                        actual_out_float = (
                            local_out.hour
                            + local_out.minute / 60.0
                            + local_out.second / 3600.0
                        )
                        if actual_out_float < sched_end - (5.0 / 60.0):
                            early_hrs = round(sched_end - actual_out_float, 2)

            status = "present"
            if late_hrs > 0:
                status = "late"
            elif early_hrs > 0:
                status = "early_leave"

            rows.append(
                {
                    "report_date": target_date,
                    "employee_id": emp.id,
                    "employee_name": emp.name,
                    "department_name": emp.department_id.name or "",
                    "first_check_in": first_in,
                    "last_check_out": last_out,
                    "worked_hours": round(worked, 2),
                    "late_minutes": late_hrs,
                    "early_leave_minutes": early_hrs,
                    "status": status,
                    "company_id": self.company_id.id,
                }
            )
        return rows

    def action_view_daily_attendance(self):
        """Populate transient daily lines and open the interactive view / dashboard."""
        self.ensure_one()
        Line = self.env["zkteco.daily.attendance.line"]
        Line.search([("create_uid", "=", self.env.uid)]).unlink()
        rows = self._build_daily_lines_data(self.report_date)
        created_ids = []
        for row in rows:
            line = Line.create(
                {
                    "report_date": row["report_date"],
                    "employee_id": row["employee_id"],
                    "first_check_in": row["first_check_in"],
                    "last_check_out": row["last_check_out"],
                    "worked_hours": row["worked_hours"],
                    "late_minutes": row["late_minutes"],
                    "early_leave_minutes": row["early_leave_minutes"],
                    "status": row["status"],
                    "company_id": row["company_id"],
                }
            )
            created_ids.append(line.id)

        return {
            "name": _("Daily Attendance (%s)") % self.report_date,
            "type": "ir.actions.act_window",
            "res_model": "zkteco.daily.attendance.line",
            "view_mode": "kanban,list",
            "domain": [("id", "in", created_ids)],
            "context": {"search_default_group_by_status": 1},
        }

    def action_export_excel(self):
        """Generate Excel (.xlsx) or CSV report for the selected report_category."""
        self.ensure_one()
        title, headers, data_rows = self._prepare_report_table()

        if xlsxwriter is not None:
            output = io.BytesIO()
            workbook = xlsxwriter.Workbook(output, {"in_memory": True})
            sheet = workbook.add_worksheet(title[:31])
            header_fmt = workbook.add_format(
                {
                    "bold": True,
                    "bg_color": "#714B67",
                    "font_color": "#FFFFFF",
                    "border": 1,
                }
            )
            cell_fmt = workbook.add_format({"border": 1})

            for col_idx, col_title in enumerate(headers):
                sheet.write(0, col_idx, col_title, header_fmt)
                sheet.set_column(col_idx, col_idx, max(len(col_title) + 5, 18))

            for row_idx, row in enumerate(data_rows, start=1):
                for col_idx, val in enumerate(row):
                    sheet.write(
                        row_idx, col_idx, val if val is not False else "", cell_fmt
                    )

            workbook.close()
            raw_bytes = output.getvalue()
            ext = "xlsx"
        else:
            text_io = io.StringIO()
            writer = csv.writer(text_io)
            writer.writerow(headers)
            for row in data_rows:
                writer.writerow([val if val is not False else "" for val in row])
            raw_bytes = text_io.getvalue().encode("utf-8-sig")
            ext = "csv"

        safe_name = title.lower().replace(" ", "_")
        self.write(
            {
                "file_data": base64.b64encode(raw_bytes),
                "file_name": f"{safe_name}.{ext}",
            }
        )
        return {
            "type": "ir.actions.act_url",
            "url": (
                f"/web/content/?model={self._name}&id={self.id}"
                f"&field=file_data&filename_field=file_name&download=true"
            ),
            "target": "self",
        }

    def _prepare_report_table(self):
        self.ensure_one()
        employees = self._get_target_employees()

        if self.report_category == "attendance":
            dt_start, dt_end = self._date_bounds_utc(self.date_from, self.date_to)
            if self.attendance_report_type == "attendance_log":
                logs = self.env["zkteco.attendance.log"].search(
                    [
                        ("employee_id", "in", employees.ids),
                        ("punching_time", ">=", dt_start),
                        ("punching_time", "<=", dt_end),
                    ],
                    order="punching_time asc",
                )
                headers = [
                    _("Employee"),
                    _("Biometric User ID"),
                    _("Punching Time (UTC)"),
                    _("Status"),
                    _("Device"),
                    _("Company"),
                ]
                rows = [
                    [
                        log.employee_id.name or "",
                        log.biometric_user_id,
                        fields.Datetime.to_string(log.punching_time),
                        dict(log._fields["punch_type"].selection).get(
                            log.punch_type, ""
                        ),
                        log.device_id.name or "",
                        log.company_id.name or "",
                    ]
                    for log in logs
                ]
                return _("Biometric Attendance Log Report"), headers, rows

            attendances = self.env["hr.attendance"].search(
                [
                    ("employee_id", "in", employees.ids),
                    ("check_in", ">=", dt_start),
                    ("check_in", "<=", dt_end),
                ],
                order="check_in asc",
            )
            headers = [
                _("Employee"),
                _("Department"),
                _("Check In (UTC)"),
                _("Check Out (UTC)"),
                _("Worked Hours"),
                _("Extra Hours"),
                _("Biometric Device"),
            ]
            rows = [
                [
                    att.employee_id.name or "",
                    att.department_id.name or "",
                    fields.Datetime.to_string(att.check_in),
                    fields.Datetime.to_string(att.check_out) if att.check_out else "",
                    round(att.worked_hours, 2),
                    round(att.overtime_hours, 2),
                    att.biometric_device_id.name or "",
                ]
                for att in attendances
            ]
            return _("Attendance Report"), headers, rows

        if self.report_category in ("daily_summary", "daily_attendance"):
            lines = self._build_daily_lines_data(self.report_date)
            headers = [
                _("Date"),
                _("Employee"),
                _("Department"),
                _("First Check-In (UTC)"),
                _("Last Check-Out (UTC)"),
                _("Worked Hours"),
                _("Late (Hours)"),
                _("Early Leave (Hours)"),
                _("Status"),
            ]
            status_labels = {
                "present": _("Present"),
                "late": _("Late Arrival"),
                "early_leave": _("Early Leaving"),
                "absent": _("Absent"),
            }
            rows = [
                [
                    fields.Date.to_string(r["report_date"]),
                    r["employee_name"],
                    r["department_name"],
                    fields.Datetime.to_string(r["first_check_in"])
                    if r["first_check_in"]
                    else "",
                    fields.Datetime.to_string(r["last_check_out"])
                    if r["last_check_out"]
                    else "",
                    r["worked_hours"],
                    r["late_minutes"],
                    r["early_leave_minutes"],
                    status_labels.get(r["status"], r["status"]),
                ]
                for r in lines
            ]
            title = (
                _("Daily Summary Report")
                if self.report_category == "daily_summary"
                else _("Daily Attendance Report")
            )
            return title, headers, rows

        # Absence Report
        headers = [
            _("Date"),
            _("Employee"),
            _("Department"),
            _("Job Position"),
            _("Status"),
        ]
        rows = []
        cur_date = self.date_from
        while cur_date <= self.date_to:
            # Skip weekends by default if standard 5-day week
            if cur_date.weekday() < 5:
                day_lines = self._build_daily_lines_data(cur_date)
                for r in day_lines:
                    if r["status"] == "absent":
                        emp = self.env["hr.employee"].browse(r["employee_id"])
                        rows.append(
                            [
                                fields.Date.to_string(cur_date),
                                r["employee_name"],
                                r["department_name"],
                                emp.job_id.name or "",
                                _("Absent"),
                            ]
                        )
            cur_date += timedelta(days=1)
        return _("Absence Report"), headers, rows
