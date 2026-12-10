# Copyright 2024 Moduon Team S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain


def _overtime_key(line):
    # Odoo can split one attendance by both day and applied overtime rules.
    return (
        line.employee_id.id,
        line.date,
        line.time_start,
        line.time_stop,
        frozenset(line.rule_ids.ids),
    )


def _overtime_correction(line):
    values = {}
    if line.manual_duration_is_corrected or line.manual_duration != line.duration:
        values["manual_duration"] = line.manual_duration
    # Odoo never refuses a line automatically. It does not record whether
    # an approval came from a manager or an earlier company setting.
    if values or line.status == "refused":
        values["status"] = line.status
    return values


class HrContract(models.Model):
    _inherit = "hr.version"

    def _get_attendances(self):
        self.ensure_one()
        self.check_access("read")
        tz = self.employee_id._get_tz() or "UTC"
        # Read private dates only for the internal boundary calculation.
        start_date = self.sudo().date_start
        end_date = self.sudo().date_end or fields.Date.context_today(
            self.with_context(tz=tz)
        )
        # Calendar changes do not recompute the attendance's stored Odoo date.
        return self.employee_id.attendance_ids.filtered(
            lambda att: start_date <= att.date <= end_date
            and self.employee_id._get_version(att.date) == self
        )

    def _recalculate_overtime(self, batches):
        # Keep each version's native date range. Combining the attendances
        # first would also rebuild days between nonconsecutive versions.
        updates = [
            (batch, batch._get_overtimes_to_update_domain()) for batch in batches
        ]
        domain = Domain.OR([scope for _, scope in updates])
        attendance = self.env["hr.attendance"]
        line_domain = attendance._get_overtime_domain_from_attendance_domain(domain)
        overtime = self.env["hr.attendance.overtime.line"]
        corrections = {}
        for key, lines in overtime.search(line_domain).grouped(_overtime_key).items():
            values = [_overtime_correction(line) for line in lines]
            if not any(values):
                continue
            if len(lines) != 1:
                raise UserError(
                    self.env._(
                        "Several overtime lines match a manual correction. "
                        "Review the original lines before updating overtime."
                    )
                )
            corrections[key] = values[0]

        # Weekly scopes can overlap. Restore once, even when an intermediate
        # calculation equals the entered hours and hides the correction.
        for attendances, scope in updates:
            attendances._update_overtime(attendance_domain=scope)
        if not corrections:
            return
        recalculated = overtime.search(line_domain).grouped(_overtime_key)
        for key, values in corrections.items():
            matches = recalculated.get(key)
            if not matches or len(matches) != 1:
                raise UserError(
                    self.env._(
                        "A manual correction has no unique match after recalculation. "
                        "Review the attendance and overtime rules. "
                        "No overtime was updated."
                    )
                )
            # A decision alone must not freeze the automatically calculated hours.
            matches.write(values)
            if "manual_duration" in values:
                # Restoration must retain provenance when both amounts now agree.
                matches.write({"manual_duration_is_corrected": True})

    def action_update_overtime(self):
        self.check_access("write")
        if not self.env.su and not self.env.user.has_group(
            "hr_attendance.group_hr_attendance_officer"
        ):
            raise AccessError(
                self.env._("Only attendance officers can update overtime.")
            )
        if not self.env.su and not self.env.user.has_group(
            "hr_attendance.group_hr_attendance_user"
        ):
            for employee in self.employee_id:
                if employee.attendance_manager_id != self.env.user:
                    raise AccessError(
                        self.env._(
                            "You can only update overtime for employees you manage."
                        )
                    )
        # Roll back the whole selection even if the caller catches UserError.
        with self.env.cr.savepoint():
            batches = {}
            for record in self:
                if not record.active or not record.employee_id:
                    continue
                if not record.sudo().contract_date_start:
                    continue
                attendances = record._get_attendances()
                attendances.check_access("write")
                batches[record] = attendances
            if not batches:
                return
            self._recalculate_overtime(batches.values())
            for record in batches:
                record.message_post(
                    body=self.env._("Overtime updated"),
                    subtype_xmlid="mail.mt_note",
                    message_type="comment",
                    author_id=self.env.user.partner_id.id,
                )
