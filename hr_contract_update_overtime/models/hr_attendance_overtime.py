# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)
from odoo import api, fields, models


class HrAttendanceOvertimeLine(models.Model):
    _inherit = "hr.attendance.overtime.line"

    manual_duration_is_corrected = fields.Boolean(
        string="Manual hours correction",
        default=False,
        copy=False,
        readonly=True,
        help="Keep entered hours through Update Overtime, even when an intermediate "
        "calculation equals them. Use calculated hours to clear the correction.",
    )

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [
            dict(vals, manual_duration_is_corrected=False) for vals in vals_list
        ]
        lines = super().create(vals_list)
        lines.filtered(lambda line: line.manual_duration != line.duration).write(
            {"manual_duration_is_corrected": True}
        )
        return lines

    def write(self, vals):
        if "manual_duration" in vals:
            # Validate the whole selection before any grouped write can change it.
            self.check_access("write")
            entered = self._fields["manual_duration"].convert_to_cache(
                vals["manual_duration"], self
            )
            duration = (
                self._fields["duration"].convert_to_cache(vals["duration"], self)
                if "duration" in vals
                else None
            )
            groups = self.grouped(
                lambda line: entered
                != (line.duration if duration is None else duration)
            )
            with self.env.cr.savepoint():
                for corrected, lines in groups.items():
                    super(HrAttendanceOvertimeLine, lines).write(
                        dict(vals, manual_duration_is_corrected=corrected)
                    )
            return True
        if "duration" in vals:
            # Native duration changes recompute entered hours automatically.
            vals = dict(vals, manual_duration_is_corrected=False)
        return super().write(vals)

    def action_reset_manual_duration(self):
        self.check_access("write")
        with self.env.cr.savepoint():
            for duration, lines in self.grouped("duration").items():
                lines.write({"manual_duration": duration})
        return True
