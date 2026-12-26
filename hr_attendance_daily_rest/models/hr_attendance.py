# Copyright 2026 Jan-Marten Veddeler
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.tools import SQL


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    daily_rest_hours = fields.Float(
        string="Rest Before",
        compute="_compute_daily_rest",
        help="Time since the previous check-out of the employee",
    )
    is_short_daily_rest = fields.Boolean(
        string="Short Daily Rest",
        compute="_compute_daily_rest",
        search="_search_is_short_daily_rest",
        help="The employee checked in before the minimum daily rest was over",
    )

    # Not stored: the values depend on the previous attendance, which can be
    # changed, added or deleted at any time.
    @api.depends("employee_id", "check_in")
    def _compute_daily_rest(self):
        rows = self.env.execute_query_dict(
            SQL(
                "SELECT * FROM (%s) rest WHERE employee_id IN %s AND id IN %s",
                self._get_daily_rest_sql(),
                tuple(self.employee_id.ids) or (None,),
                tuple(self.ids) or (None,),
            )
        )
        rest = {row["id"]: row for row in rows}
        for attendance in self:
            row = rest.get(attendance._origin.id, {})
            attendance.daily_rest_hours = row.get("hours")
            attendance.is_short_daily_rest = row.get("is_short")

    @api.model
    def _search_is_short_daily_rest(self, operator, value):
        query = SQL(
            "(SELECT id FROM (%s) rest WHERE is_short)", self._get_daily_rest_sql()
        )
        return [("id", "in" if (operator == "=") == value else "not in", query)]

    @api.model
    def _get_daily_rest_sql(self):
        """Return the query for the rest before each attendance.

        Seconds are ignored, as they are not shown to the user. The technical
        attendances that Odoo creates for absences are no work.
        """
        self.flush_model(["employee_id", "check_in", "check_out", "in_mode"])
        self.env["hr.employee"].flush_model(["company_id"])
        self.env["res.company"].flush_model(
            ["attendance_min_daily_rest", "attendance_max_break"]
        )
        return SQL(
            """
            SELECT gap.id,
                   gap.employee_id,
                   gap.minutes / 60 AS hours,
                   gap.minutes > company.attendance_max_break * 60
                   AND gap.minutes < company.attendance_min_daily_rest * 60 AS is_short
              FROM (
                    SELECT id,
                           employee_id,
                           EXTRACT(EPOCH FROM
                               DATE_TRUNC('minute', check_in)
                               - DATE_TRUNC('minute', LAG(check_out) OVER (
                                   PARTITION BY employee_id ORDER BY check_in
                               ))
                           ) / 60 AS minutes
                      FROM hr_attendance
                     WHERE in_mode IS DISTINCT FROM 'technical'
                   ) gap
              JOIN hr_employee employee ON employee.id = gap.employee_id
              JOIN res_company company ON company.id = employee.company_id
            """
        )
