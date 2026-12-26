# Copyright 2026 Jan-Marten Veddeler
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.base.tests.common import BaseCommon


class TestDailyRest(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(cls.env, "rest-user", groups="base.group_user")
        cls.employee = cls.env["hr.employee"].create(
            {"name": "Employee", "user_id": cls.user.id}
        )
        cls.env["hr.employee"].create(
            {
                "name": "Other employee",
                "attendance_ids": [
                    Command.create(
                        {
                            "check_in": "2026-03-02 18:00:00",
                            "check_out": "2026-03-03 04:00:00",
                        }
                    )
                ],
            }
        )

    def _create_attendance(self, check_in, check_out, **vals):
        return self.env["hr.attendance"].create(
            {
                "employee_id": self.employee.id,
                "check_in": check_in,
                "check_out": check_out,
                **vals,
            }
        )

    def _search_short(self, value=True):
        return self.env["hr.attendance"].search(
            [
                ("employee_id", "=", self.employee.id),
                ("is_short_daily_rest", "=", value),
            ]
        )

    def test_daily_rest(self):
        morning = self._create_attendance("2026-03-02 07:00:00", "2026-03-02 11:00:00")
        late = self._create_attendance("2026-03-02 12:00:00", "2026-03-02 21:00:40")
        early = self._create_attendance("2026-03-03 06:00:00", "2026-03-03 14:00:50")
        normal = self._create_attendance("2026-03-04 01:00:10", "2026-03-04 09:00:00")
        attendances = morning | late | early | normal
        self.assertEqual(attendances.mapped("daily_rest_hours"), [0, 1, 9, 11])
        self.assertEqual(attendances.filtered("is_short_daily_rest"), early)
        self.assertEqual(self._search_short(), early)
        self.assertEqual(self._search_short(False), attendances - early)
        self.assertTrue(early.with_user(self.user).is_short_daily_rest)
        # Correcting the previous attendance corrects the rest
        late.check_out = "2026-03-02 19:00:00"
        self.assertFalse(self._search_short())
        self.employee.company_id.attendance_min_daily_rest = 12
        self.assertEqual(self._search_short(), early | normal)

    def test_technical_attendance(self):
        self._create_attendance("2026-03-02 07:00:00", "2026-03-02 15:00:00")
        self._create_attendance(
            "2026-03-03 11:00:00",
            "2026-03-03 11:00:01",
            in_mode="technical",
            out_mode="technical",
        )
        attendance = self._create_attendance(
            "2026-03-03 20:00:00", "2026-03-03 23:00:00"
        )
        self.assertEqual(attendance.daily_rest_hours, 29)
        self.assertFalse(self._search_short())
