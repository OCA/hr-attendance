# Copyright 2024 Moduon Team S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

from datetime import datetime, timedelta
from unittest.mock import ANY, patch

from freezegun import freeze_time

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import DEFAULT_SERVER_DATE_FORMAT, DEFAULT_SERVER_DATETIME_FORMAT


@freeze_time("2024-01-19")
class HRContractUpdateOvertime(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tz = "UTC"
        cls.env.user.tz = tz
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "Overtime Employee",
                "sex": "male",
                "country_id": cls.env.ref("base.es").id,
                "tz": tz,
            }
        )
        today = fields.Date.today()

        def make_dtt(days_before, h=0, m=0, to_date=False):
            dat = datetime.combine(
                today - timedelta(days=days_before), datetime.min.time()
            ).replace(hour=h, minute=m)
            if to_date:
                return dat.date().strftime(DEFAULT_SERVER_DATE_FORMAT)
            return dat.strftime(DEFAULT_SERVER_DATETIME_FORMAT)

        # Configure overtime
        company = cls.employee.company_id

        company.overtime_company_threshold = 0.0
        company.overtime_employee_threshold = 0.0
        company.absence_management = True
        company.resource_calendar_id.tz = tz
        # Create attendances

        cls.env["hr.attendance"].create(
            [
                {
                    "employee_id": cls.employee.id,
                    "check_in": make_dtt(4, h=8, m=30),
                    "check_out": make_dtt(4, h=9, m=30),
                },
                {
                    "employee_id": cls.employee.id,
                    "check_in": make_dtt(3, h=8, m=30),
                    "check_out": make_dtt(3, h=11, m=30),
                },
                {
                    "employee_id": cls.employee.id,
                    "check_in": make_dtt(2, h=8, m=30),
                    "check_out": make_dtt(2, h=15, m=30),
                },
            ]
        )
        # Create Resource Calendars
        rc_2h_day = cls.env["resource.calendar"].create(
            [
                {
                    "name": "Test Calendar: 10h week",
                    "company_id": company.id,
                    "tz": tz,
                    "two_weeks_calendar": False,
                    "attendance_ids": [(5, 0, 0)]
                    + [
                        (
                            0,
                            0,
                            {
                                "name": "Attendance",
                                "dayofweek": dayofweek,
                                "hour_from": hour_from,
                                "hour_to": hour_to,
                                "day_period": day_period,
                            },
                        )
                        for dayofweek, hour_from, hour_to, day_period in [
                            ("0", 8.0, 10.0, "morning"),
                            ("1", 8.0, 10.0, "morning"),
                            ("2", 8.0, 10.0, "morning"),
                            ("3", 8.0, 10.0, "morning"),
                            ("4", 8.0, 10.0, "morning"),
                        ]
                    ],
                }
            ]
        )
        rc_4h_day = cls.env["resource.calendar"].create(
            [
                {
                    "name": "Test Calendar: 20h week",
                    "company_id": company.id,
                    "tz": tz,
                    "two_weeks_calendar": False,
                    "attendance_ids": [(5, 0, 0)]
                    + [
                        (
                            0,
                            0,
                            {
                                "name": "Attendance",
                                "dayofweek": dayofweek,
                                "hour_from": hour_from,
                                "hour_to": hour_to,
                                "day_period": day_period,
                            },
                        )
                        for dayofweek, hour_from, hour_to, day_period in [
                            ("0", 8.0, 12.0, "morning"),
                            ("1", 8.0, 12.0, "morning"),
                            ("2", 8.0, 12.0, "morning"),
                            ("3", 8.0, 12.0, "morning"),
                            ("4", 8.0, 12.0, "morning"),
                        ]
                    ],
                }
            ]
        )
        rc_8h_day = cls.env["resource.calendar"].create(
            [
                {
                    "name": "Test Calendar: 40h week",
                    "company_id": company.id,
                    "tz": tz,
                    "two_weeks_calendar": False,
                    "attendance_ids": [(5, 0, 0)]
                    + [
                        (
                            0,
                            0,
                            {
                                "name": "Attendance",
                                "dayofweek": dayofweek,
                                "hour_from": hour_from,
                                "hour_to": hour_to,
                                "day_period": day_period,
                            },
                        )
                        for dayofweek, hour_from, hour_to, day_period in [
                            ("0", 8.0, 16.0, "morning"),
                            ("1", 8.0, 16.0, "morning"),
                            ("2", 8.0, 16.0, "morning"),
                            ("3", 8.0, 16.0, "morning"),
                            ("4", 8.0, 16.0, "morning"),
                        ]
                    ],
                }
            ]
        )
        # Create contract versions
        first_version = cls.employee.version_id
        first_version.write(
            {
                "name": "Contract 2h",
                "employee_id": cls.employee.id,
                "hr_responsible_id": cls.env.user.id,
                "resource_calendar_id": rc_2h_day.id,
                "wage": 1,
                "date_version": make_dtt(4, to_date=True),
                "contract_date_start": make_dtt(4, to_date=True),
                "contract_date_end": make_dtt(4, to_date=True),
            }
        )
        cls.employee.create_version(
            {
                "name": "Contract 4h",
                "hr_responsible_id": cls.env.user.id,
                "resource_calendar_id": rc_4h_day.id,
                "wage": 2,
                "date_version": make_dtt(3, to_date=True),
                "contract_date_start": make_dtt(3, to_date=True),
                "contract_date_end": make_dtt(3, to_date=True),
            }
        )
        cls.employee.create_version(
            {
                "name": "Contract 8h",
                "hr_responsible_id": cls.env.user.id,
                "resource_calendar_id": rc_8h_day.id,
                "wage": 4,
                "date_version": make_dtt(2, to_date=True),
                "contract_date_start": make_dtt(2, to_date=True),
            }
        )

        # Create all leaves on their respective contracts
        leaves = cls.env["resource.calendar.leaves"].create(
            [
                {
                    "name": "Test Leave 2h",
                    "date_from": make_dtt(4, h=8, m=0),
                    "date_to": make_dtt(4, h=8, m=30),
                    "resource_id": cls.employee.resource_id.id,
                    "calendar_id": rc_2h_day.id,
                    "company_id": company.id,
                },
                {
                    "name": "Test Leave 4h",
                    "date_from": make_dtt(3, h=8, m=0),
                    "date_to": make_dtt(3, h=8, m=30),
                    "resource_id": cls.employee.resource_id.id,
                    "calendar_id": rc_4h_day.id,
                    "company_id": company.id,
                },
                {
                    "name": "Test Leave 8h",
                    "date_from": make_dtt(2, h=8, m=0),
                    "date_to": make_dtt(2, h=8, m=30),
                    "resource_id": cls.employee.resource_id.id,
                    "calendar_id": rc_8h_day.id,
                    "company_id": company.id,
                },
            ]
        )

        # `hr_holidays_attendance` adds extra constrains when considering one
        # leave valid for an employee. It wouldn't be a problem, but it's
        # auto-installable. Thus, if you run this test at install time where
        # that module is included for installation, it will be on scope for the
        # test and break it. Therefore, we need to create the holiday request
        # if it's installed, even when we don't need that dependency normally.
        if "holiday_id" in leaves._fields:
            leave_type = cls.env["hr.leave.type"].create(
                {"name": "Beach 🏖️", "time_type": "leave"}
            )
            allocation = cls.env["hr.leave.allocation"].create(
                {
                    "name": "Test Allocation",
                    "employee_id": cls.employee.id,
                    "holiday_status_id": leave_type.id,
                    "number_of_days": 10,
                }
            )
            allocation.action_approve()
            for res_leave in leaves:
                res_leave.holiday_id = (
                    cls.env["hr.leave"]
                    .with_context(
                        leave_skip_state_check=True, leave_skip_date_check=True
                    )
                    .create(
                        {
                            "state": "validate",
                            "date_from": res_leave.date_from,
                            "date_to": res_leave.date_to,
                            "employee_id": cls.employee.id,
                            "holiday_status_id": leave_type.id,
                        }
                    )
                )

    def test_overtime(self):
        # Check if the employee has 3 contracts
        self.assertEqual(len(self.employee.version_ids), 3)

        # Execute the action to update overtime over the contracts
        self.employee.version_ids.action_update_overtime()

        # Check Overtime
        total_overtime = (
            self.env["hr.attendance.overtime.line"]
            .search(
                [
                    ("employee_id", "=", self.employee.id),
                ]
            )
            .mapped("duration")
        )
        self.assertEqual(sum(total_overtime), -1.5)

        # Check Leaves has been moved correctly
        for contract in self.employee.version_ids:
            self.assertEqual(len(contract.resource_calendar_id.leave_ids), 1)

    def test_get_attendances_uses_berlin_local_day(self):
        """Select attendances using the version's local calendar day."""
        calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Berlin boundary calendar", "tz": "Europe/Berlin"}
        )
        employee = self.env["hr.employee"].create(
            {"name": "Berlin boundary employee", "tz": "Europe/Berlin"}
        )
        version = employee.version_id
        version.write(
            {
                "resource_calendar_id": calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
                "contract_date_end": "2024-01-15",
            }
        )

        included, excluded = self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-14 23:30:00",
                    "check_out": "2024-01-14 23:45:00",
                },
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-15 23:30:00",
                    "check_out": "2024-01-15 23:45:00",
                },
            ]
        )

        self.assertEqual(version.date_start, fields.Date.to_date("2024-01-15"))
        self.assertEqual(version.date_end, fields.Date.to_date("2024-01-15"))
        self.assertEqual(included.date, fields.Date.to_date("2024-01-15"))
        self.assertEqual(excluded.date, fields.Date.to_date("2024-01-16"))
        self.assertEqual(
            version._get_attendances(),
            included,
            "Select only the attendance belonging to 15 January in Berlin.",
        )

    @freeze_time("2024-10-29")
    def test_get_attendances_respects_berlin_dst_boundaries(self):
        """Respect local midnight on both daylight-saving transition days."""
        cases = [
            ("2024-03-31", "2024-03-30 23:00:00", "2024-03-31 22:00:00"),
            ("2024-10-27", "2024-10-26 22:00:00", "2024-10-27 23:00:00"),
        ]
        for day, start_utc, end_utc in cases:
            with self.subTest(day=day):
                calendar = self.employee.company_id.resource_calendar_id.copy(
                    {"name": f"Berlin DST {day}", "tz": "Europe/Berlin"}
                )
                employee = self.env["hr.employee"].create(
                    {"name": f"DST employee {day}", "tz": "Europe/Berlin"}
                )
                version = employee.version_id
                version.write(
                    {
                        "resource_calendar_id": calendar.id,
                        "date_version": day,
                        "contract_date_start": day,
                        "contract_date_end": day,
                    }
                )

                start = datetime.fromisoformat(start_utc)
                end = datetime.fromisoformat(end_utc)
                check_ins = [
                    start - timedelta(minutes=15),
                    start,
                    end - timedelta(minutes=15),
                    end,
                ]
                attendances = self.env["hr.attendance"].create(
                    [
                        {
                            "employee_id": employee.id,
                            "check_in": check_in,
                            "check_out": check_in + timedelta(minutes=5),
                        }
                        for check_in in check_ins
                    ]
                )

                self.assertEqual(
                    set(version._get_attendances().ids),
                    set(attendances[1:3].ids),
                    f"Select only attendances inside the Berlin day {day}.",
                )

    def test_overnight_attendance_uses_check_in_version(self):
        """Keep an overnight attendance with its local check-in version."""
        calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Berlin overnight calendar", "tz": "Europe/Berlin"}
        )
        employee = self.env["hr.employee"].create(
            {"name": "Overnight employee", "tz": "Europe/Berlin"}
        )
        first_version = employee.version_id
        first_version.write(
            {
                "resource_calendar_id": calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
                "contract_date_end": "2024-01-15",
            }
        )
        next_version = employee.create_version(
            {
                "date_version": "2024-01-16",
                "contract_date_start": "2024-01-16",
                "contract_date_end": False,
                "resource_calendar_id": calendar.id,
            }
        )

        overnight, next_day = self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-15 22:30:00",
                    "check_out": "2024-01-16 01:30:00",
                },
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-16 07:00:00",
                    "check_out": "2024-01-16 08:00:00",
                },
            ]
        )

        self.assertEqual(overnight.date, fields.Date.to_date("2024-01-15"))
        self.assertEqual(employee._get_version(overnight.date), first_version)
        self.assertEqual(employee._get_version(next_day.date), next_version)
        self.assertEqual(first_version._get_attendances(), overnight)
        self.assertEqual(next_version._get_attendances(), next_day)

    def test_adjacent_versions_with_different_time_zones(self):
        """Select each attendance only for the version assigned by Odoo."""
        utc_calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Previous UTC calendar", "tz": "UTC"}
        )
        berlin_calendar = utc_calendar.copy(
            {"name": "Next Berlin calendar", "tz": "Europe/Berlin"}
        )
        employee = self.env["hr.employee"].create(
            {"name": "Changing time zone employee", "tz": "Europe/Berlin"}
        )
        previous_version = employee.version_id
        previous_version.write(
            {
                "resource_calendar_id": utc_calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
                "contract_date_end": "2024-01-15",
            }
        )
        next_version = employee.create_version(
            {
                "resource_calendar_id": berlin_calendar.id,
                "date_version": "2024-01-16",
                "contract_date_start": "2024-01-16",
                "contract_date_end": False,
            }
        )
        previous_attendance, boundary_attendance = self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-15 12:00:00",
                    "check_out": "2024-01-15 12:30:00",
                },
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-15 23:30:00",
                    "check_out": "2024-01-16 00:30:00",
                },
            ]
        )
        self.assertEqual(boundary_attendance.date, fields.Date.to_date("2024-01-16"))
        for version, attendance in (
            (previous_version, previous_attendance),
            (next_version, boundary_attendance),
        ):
            with self.subTest(version=version.name):
                self.assertEqual(employee._get_version(attendance.date), version)
                self.assertEqual(
                    version._get_attendances(),
                    attendance,
                    "Changing calendar time zones must not select another version's "
                    "attendance.",
                )

    def test_berlin_to_utc_versions_keep_native_attendance_owner(self):
        """A calendar change must not leave a native-owned attendance unselected."""
        berlin_calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Previous Berlin calendar", "tz": "Europe/Berlin"}
        )
        utc_calendar = berlin_calendar.copy({"name": "Next UTC calendar", "tz": "UTC"})
        employee = self.env["hr.employee"].create(
            {"name": "Berlin to UTC employee", "tz": "UTC"}
        )
        previous_version = employee.version_id
        previous_version.write(
            {
                "resource_calendar_id": berlin_calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
                "contract_date_end": "2024-01-15",
            }
        )
        next_version = employee.create_version(
            {
                "resource_calendar_id": utc_calendar.id,
                "date_version": "2024-01-16",
                "contract_date_start": "2024-01-16",
                "contract_date_end": False,
            }
        )
        boundary_attendance, next_attendance = self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-15 23:30:00",
                    "check_out": "2024-01-16 00:30:00",
                },
                {
                    "employee_id": employee.id,
                    "check_in": "2024-01-16 08:00:00",
                    "check_out": "2024-01-16 09:00:00",
                },
            ]
        )
        self.assertEqual(boundary_attendance.date, fields.Date.to_date("2024-01-15"))
        for version, attendance in (
            (previous_version, boundary_attendance),
            (next_version, next_attendance),
        ):
            self.assertEqual(employee._get_version(attendance.date), version)
            with self.subTest(version=version.date_version, check="selection"):
                self.assertEqual(
                    version._get_attendances(),
                    attendance,
                    "A version must select its native-owned attendance even when "
                    "the employee's calendar time zone changes.",
                )
            with self.subTest(version=version.date_version, check="action"):
                with patch.object(
                    type(attendance), "_update_overtime", autospec=True
                ) as update_overtime:
                    version.action_update_overtime()
                update_overtime.assert_called_once_with(
                    attendance, attendance_domain=ANY
                )

    def test_existing_attendance_keeps_stored_date_after_calendar_change(self):
        """Keep historical attendance selected by its persisted Odoo date."""
        for old_tz, new_tz, stored_date in (
            ("UTC", "Europe/Berlin", "2024-01-15"),
            ("Europe/Berlin", "UTC", "2024-01-16"),
        ):
            with self.subTest(old_tz=old_tz, new_tz=new_tz):
                old_calendar = self.employee.company_id.resource_calendar_id.copy(
                    {"name": f"Historical {old_tz} calendar", "tz": old_tz}
                )
                new_calendar = old_calendar.copy(
                    {"name": f"Current {new_tz} calendar", "tz": new_tz}
                )
                employee = self.env["hr.employee"].create(
                    {"name": f"Historical {old_tz} employee", "tz": old_tz}
                )
                old_version = employee.version_id
                old_version.write(
                    {
                        "resource_calendar_id": old_calendar.id,
                        "date_version": "2024-01-15",
                        "contract_date_start": "2024-01-15",
                        "contract_date_end": False,
                    }
                )
                attendance = self.env["hr.attendance"].create(
                    {
                        "employee_id": employee.id,
                        "check_in": "2024-01-15 23:30:00",
                        "check_out": "2024-01-16 00:30:00",
                    }
                )
                self.assertEqual(attendance.date, fields.Date.to_date(stored_date))
                self.assertEqual(employee._get_version(attendance.date), old_version)
                attendance.flush_recordset(["date"])
                old_version.contract_date_end = "2024-01-15"

                new_version = employee.create_version(
                    {
                        "resource_calendar_id": new_calendar.id,
                        "date_version": "2024-01-16",
                        "contract_date_start": "2024-01-16",
                        "contract_date_end": False,
                    }
                )
                attendance.invalidate_recordset(["date"])
                self.assertEqual(employee._get_tz(), new_tz)
                self.assertEqual(attendance.date, fields.Date.to_date(stored_date))
                owner = employee._get_version(attendance.date)
                self.assertEqual(owner, old_version if old_tz == "UTC" else new_version)
                for version in (old_version, new_version):
                    expected = attendance if version == owner else attendance.browse()
                    with self.subTest(version=version.date_version, check="selection"):
                        self.assertEqual(
                            version._get_attendances(),
                            expected,
                            "A later calendar change must not drop a stored-date "
                            "attendance from its native version.",
                        )
                    with self.subTest(version=version.date_version, check="action"):
                        with patch.object(
                            type(attendance),
                            "_update_overtime",
                            autospec=True,
                            side_effect=type(attendance)._update_overtime,
                        ) as update_overtime:
                            version.action_update_overtime()
                        update_overtime.assert_called_once_with(
                            expected, attendance_domain=ANY
                        )

    @freeze_time("2024-01-19 23:30:00")
    def test_open_ended_version_uses_local_today(self):
        """Use the employee's local today when no end date is set."""
        calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Berlin open-ended calendar", "tz": "Europe/Berlin"}
        )
        employee = self.env["hr.employee"].create(
            {"name": "Open-ended employee", "tz": "Europe/Berlin"}
        )
        version = employee.version_id
        version.write(
            {
                "resource_calendar_id": calendar.id,
                "date_version": "2024-01-19",
                "contract_date_start": "2024-01-19",
                "contract_date_end": False,
            }
        )

        self.assertFalse(version.date_end)
        self.assertEqual(
            fields.Date.context_today(version.with_context(tz="Europe/Berlin")),
            fields.Date.to_date("2024-01-20"),
        )

        attendances = self.env["hr.attendance"].create(
            [
                {
                    "employee_id": employee.id,
                    "check_in": check_in,
                    "check_out": check_out,
                }
                for check_in, check_out in [
                    ("2024-01-18 22:30:00", "2024-01-18 22:45:00"),
                    ("2024-01-19 23:15:00", "2024-01-19 23:20:00"),
                    ("2024-01-20 23:00:00", "2024-01-20 23:05:00"),
                ]
            ]
        )

        self.assertEqual(
            version._get_attendances(),
            attendances[1],
            "Include local today, excluding dates before the start or after today.",
        )

    def test_same_day_version_change_keeps_attendance_selection(self):
        """Keep the correct local-day selection after a calendar correction."""
        calendar = self.employee.company_id.resource_calendar_id.copy(
            {"name": "Berlin original calendar", "tz": "Europe/Berlin"}
        )
        employee = self.env["hr.employee"].create(
            {"name": "Same-day change employee", "tz": "Europe/Berlin"}
        )
        version = employee.version_id
        version.write(
            {
                "resource_calendar_id": calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
                "contract_date_end": "2024-01-15",
            }
        )
        attendance = self.env["hr.attendance"].create(
            {
                "employee_id": employee.id,
                "check_in": "2024-01-14 23:30:00",
                "check_out": "2024-01-14 23:45:00",
            }
        )
        self.assertEqual(version._get_attendances(), attendance)

        revised_calendar = calendar.copy(
            {
                "name": "Berlin revised calendar",
                "attendance_ids": [
                    (5, 0, 0),
                    (
                        0,
                        0,
                        {
                            "name": "Monday afternoon",
                            "dayofweek": "0",
                            "hour_from": 12.0,
                            "hour_to": 16.0,
                            "day_period": "afternoon",
                        },
                    ),
                ],
            }
        )
        revised_version = employee.create_version({"date_version": "2024-01-15"})
        revised_version.write({"resource_calendar_id": revised_calendar.id})

        self.assertEqual(revised_version, version)
        self.assertEqual(len(employee.version_ids), 1)
        self.assertEqual(version.resource_calendar_id, revised_calendar)
        self.assertEqual(version._get_attendances(), attendance)

    def test_repeated_recalculation_preserves_overtime(self):
        """Repeated recalculation must preserve overtime and attendance data."""
        versions = self.employee.version_ids
        versions.mapped("resource_calendar_id").write({"tz": "Europe/Berlin"})
        self.employee.tz = "Europe/Berlin"

        attendances = self.employee.attendance_ids
        attendance_fields = ["employee_id", "check_in", "check_out"]
        original_attendances = attendances.read(attendance_fields)

        def overtime_snapshot():
            lines = self.env["hr.attendance.overtime.line"].search(
                [("employee_id", "=", self.employee.id)]
            )
            return sorted(
                (
                    line.date,
                    line.duration,
                    line.manual_duration,
                    tuple(sorted(line.rule_ids.ids)),
                )
                for line in lines
            )

        versions.action_update_overtime()
        expected = overtime_snapshot()
        self.assertTrue(expected, "The fixture must produce overtime lines.")
        self.assertTrue(
            any(line[1] != 0 for line in expected),
            "The fixture must contain a nonzero overtime result.",
        )

        for attempt in range(2):
            with self.subTest(repeat=attempt + 1):
                versions.action_update_overtime()
                self.assertEqual(overtime_snapshot(), expected)

        self.assertEqual(
            attendances.read(attendance_fields),
            original_attendances,
            "Recalculation must preserve attendance ownership and timestamps.",
        )

    def _overtime_lines(self):
        return self.env["hr.attendance.overtime.line"].search(
            [("employee_id", "=", self.employee.id)], order="time_start, id"
        )

    def test_manual_correction_survives_repeated_recalculation(self):
        versions = self.employee.version_ids
        versions.action_update_overtime()
        lines = self._overtime_lines()
        corrected = lines.filtered("duration")[:1]
        automatic = (lines - corrected)[:1]
        self.assertTrue(corrected and automatic)
        start = corrected.time_start
        automatic_start = automatic.time_start
        expected = automatic.duration
        original = corrected.duration
        corrected.write({"manual_duration": 0.0, "status": "refused"})
        # Simulate a stale automatic result. It must be recomputed, not restored.
        automatic.duration = expected + 2
        self.assertEqual(automatic.manual_duration, automatic.duration)

        for attempt in range(2):
            with self.subTest(attempt=attempt):
                versions.action_update_overtime()
                current = self._overtime_lines()
                self.assertEqual(len(current), len(lines))
                manual = current.filtered_domain([("time_start", "=", start)])
                self.assertEqual(len(manual), 1)
                self.assertEqual(manual.duration, original)
                self.assertEqual(manual.manual_duration, 0.0)
                self.assertEqual(manual.status, "refused")
                auto = current.filtered_domain([("time_start", "=", automatic_start)])
                self.assertEqual(len(auto), 1)
                self.assertEqual(auto.duration, expected)
                self.assertEqual(auto.manual_duration, expected)

    def test_manual_correction_in_expanded_recalculation_period(self):
        versions = self.employee.version_ids
        versions.action_update_overtime()
        line = self._overtime_lines()[0]
        start = line.time_start
        hours = line.duration + 1.25
        line.manual_duration = hours
        other = versions - self.employee._get_version(line.date)
        attendances = self.employee.attendance_ids
        self.assertNotIn(start, other[:1]._get_attendances().mapped("check_in"))
        # Simulate a weekly rule extending the native deletion scope.
        with patch.object(
            type(attendances),
            "_get_overtimes_to_update_domain",
            return_value=attendances._get_overtimes_to_update_domain(),
        ):
            other[:1].action_update_overtime()
        restored = self._overtime_lines().filtered_domain([("time_start", "=", start)])
        self.assertEqual(len(restored), 1)
        self.assertNotEqual(restored.id, line.id)
        self.assertEqual(restored.manual_duration, hours)

    def _create_weekly_overtime(self):
        versions = self.employee.version_ids
        ruleset = self.env["hr.attendance.overtime.ruleset"].create(
            {"name": "Shared weekly rules"}
        )
        rule = self.env["hr.attendance.overtime.rule"].create(
            {
                "name": "Weekly threshold",
                "ruleset_id": ruleset.id,
                "quantity_period": "week",
                "expected_hours_from_contract": False,
                "expected_hours": 6.0,
            }
        )
        versions.ruleset_id = ruleset
        selected = versions[:2]
        selected.action_update_overtime()
        line = self._overtime_lines()
        self.assertEqual(len(line), 1)
        self.assertGreater(line.duration, 1.0)
        return selected, rule, line

    def test_refusal_survives_overlapping_weekly_updates(self):
        selected, rule, line = self._create_weekly_overtime()
        entered = line.duration - 1.0
        line.write({"manual_duration": entered, "status": "refused"})

        # Both versions rebuild this week. The new calculation now agrees
        # with the correction, but the original refusal must still stand.
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        restored = self._overtime_lines()
        self.assertEqual(len(restored), 1)
        self.assertNotEqual(restored.id, line.id)
        self.assertEqual(restored.rule_ids, rule)
        self.assertEqual(restored.duration, entered)
        self.assertEqual(restored.manual_duration, entered)
        self.assertEqual(restored.status, "refused")

    def test_refusal_without_hours_correction_is_preserved(self):
        self.employee.company_id.attendance_overtime_validation = "no_validation"
        selected, rule, line = self._create_weekly_overtime()
        original_hours = line.duration
        self.assertEqual(line.manual_duration, original_hours)
        line.action_refuse()
        rule.expected_hours = 7.0
        for attempt in range(2):
            with self.subTest(attempt=attempt):
                selected.action_update_overtime()
                restored = self._overtime_lines()
                self.assertEqual(len(restored), 1)
                self.assertEqual(restored.duration, original_hours - 1.0)
                self.assertEqual(restored.manual_duration, restored.duration)
                self.assertEqual(restored.status, "refused")

    def test_manual_correction_survives_equal_then_different_recalculation(self):
        selected, rule, line = self._create_weekly_overtime()
        original_hours = line.duration
        entered = original_hours - 1.0
        line.write({"manual_duration": entered, "status": "approved"})

        def correction_key(record):
            return (
                record.employee_id.id,
                record.date,
                record.time_start,
                record.time_stop,
                tuple(sorted(record.rule_ids.ids)),
            )

        original_key = correction_key(line)
        # Edit the same rule, retaining the employee, times and rule identity.
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        equal = self._overtime_lines()
        self.assertEqual(len(equal), 1)
        self.assertEqual(correction_key(equal), original_key)
        self.assertEqual(equal.duration, entered)
        self.assertEqual(equal.manual_duration, entered)
        self.assertTrue(equal.manual_duration_is_corrected)

        # A later recalculation must still retain the original entered hours.
        rule.expected_hours = 8.0
        selected.action_update_overtime()
        changed = self._overtime_lines()
        self.assertEqual(len(changed), 1)
        self.assertEqual(correction_key(changed), original_key)
        self.assertEqual(changed.duration, original_hours - 2.0)
        self.assertEqual(
            changed.manual_duration,
            entered,
            "A numeric correction must survive becoming equal to an intermediate "
            "automatic result before the next recalculation changes it again.",
        )
        self.assertTrue(changed.manual_duration_is_corrected)

    def test_reset_equal_correction_resumes_automatic_hours(self):
        selected, rule, line = self._create_weekly_overtime()
        entered = line.duration - 1.0
        line.write({"manual_duration": entered, "status": "refused"})
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        equal = self._overtime_lines()
        self.assertEqual(equal.manual_duration, equal.duration)
        self.assertTrue(equal.manual_duration_is_corrected)

        equal.action_reset_manual_duration()
        self.assertFalse(equal.manual_duration_is_corrected)
        self.assertEqual(equal.status, "refused")
        rule.expected_hours = 8.0
        selected.action_update_overtime()
        recalculated = self._overtime_lines()
        self.assertEqual(recalculated.manual_duration, entered - 1.0)
        self.assertEqual(recalculated.manual_duration, recalculated.duration)
        self.assertEqual(recalculated.status, "refused")
        self.assertFalse(recalculated.manual_duration_is_corrected)

    def test_explicit_calculated_hours_clear_numeric_correction(self):
        selected, rule, line = self._create_weekly_overtime()
        line.manual_duration = 0.0
        self.assertTrue(line.manual_duration_is_corrected)
        line.write({"manual_duration": str(line.duration)})
        self.assertFalse(line.manual_duration_is_corrected)
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        recalculated = self._overtime_lines()
        self.assertEqual(recalculated.manual_duration, recalculated.duration)
        self.assertFalse(recalculated.manual_duration_is_corrected)

    def test_zero_correction_remains_explicit_after_rule_changes(self):
        selected, rule, line = self._create_weekly_overtime()
        line.manual_duration = 0.0
        for expected_hours in (7.0, 8.0):
            rule.expected_hours = expected_hours
            selected.action_update_overtime()
            corrected = self._overtime_lines()
            self.assertGreater(corrected.duration, 0.0)
            self.assertEqual(corrected.manual_duration, 0.0)
            self.assertTrue(corrected.manual_duration_is_corrected)

    def test_refusal_only_keeps_native_hours_without_correction_marker(self):
        selected, rule, line = self._create_weekly_overtime()
        original_hours = line.duration
        line.action_refuse()
        self.assertFalse(line.manual_duration_is_corrected)
        for expected_hours in (7.0, 8.0):
            rule.expected_hours = expected_hours
            selected.action_update_overtime()
            refused = self._overtime_lines()
            self.assertEqual(refused.duration, original_hours + 6.0 - expected_hours)
            self.assertEqual(refused.manual_duration, refused.duration)
            self.assertEqual(refused.status, "refused")
            self.assertFalse(refused.manual_duration_is_corrected)

    def test_existing_unequal_hours_are_preserved_without_marker(self):
        selected, rule, line = self._create_weekly_overtime()
        entered = line.duration - 1.0
        line.manual_duration = entered
        # Existing installations have no provenance for their older lines.
        line.write({"manual_duration_is_corrected": False})
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        corrected = self._overtime_lines()
        self.assertEqual(corrected.manual_duration, entered)
        self.assertEqual(corrected.duration, entered)
        self.assertTrue(corrected.manual_duration_is_corrected)
        rule.expected_hours = 8.0
        selected.action_update_overtime()
        self.assertEqual(self._overtime_lines().manual_duration, entered)

    def test_unmarked_equal_hours_continue_native_calculation(self):
        selected, rule, line = self._create_weekly_overtime()
        original_hours = line.duration
        self.assertFalse(line.manual_duration_is_corrected)
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        automatic = self._overtime_lines()
        automatic.flush_recordset()
        automatic.invalidate_recordset()
        self.assertEqual(automatic.duration, original_hours - 1.0)
        self.assertEqual(automatic.manual_duration, automatic.duration)
        self.assertFalse(automatic.manual_duration_is_corrected)

    def test_correction_marker_create_and_copy_defaults(self):
        selected, rule, line = self._create_weekly_overtime()
        self.assertFalse(line.manual_duration_is_corrected)
        line.manual_duration = line.duration - 1.0
        self.assertTrue(line.manual_duration_is_corrected)
        rule.expected_hours = 7.0
        selected.action_update_overtime()
        line = self._overtime_lines()
        self.assertEqual(line.manual_duration, line.duration)
        self.assertTrue(line.manual_duration_is_corrected)

        # A copy keeps native values, but does not inherit hidden provenance.
        copied = line.copy()
        self.assertFalse(copied.manual_duration_is_corrected)
        self.assertEqual(copied.manual_duration, copied.duration)

        explicit = line.copy({"manual_duration": 0.0})
        self.assertEqual(explicit.manual_duration, 0.0)
        self.assertTrue(explicit.manual_duration_is_corrected)

    def test_mixed_hours_write_uses_each_lines_target_duration(self):
        _selected, _rule, line = self._create_weekly_overtime()
        entered = line.duration - 1.0
        other = line.copy({"duration": entered})
        lines = line | other
        lines.write({"manual_duration": str(entered)})
        self.assertTrue(line.manual_duration_is_corrected)
        self.assertFalse(other.manual_duration_is_corrected)

        lines.write({"duration": 2.0, "manual_duration": "2.0"})
        self.assertFalse(any(lines.mapped("manual_duration_is_corrected")))
        lines.write({"duration": 2.0, "manual_duration": 0.0})
        self.assertTrue(all(lines.mapped("manual_duration_is_corrected")))
        self.assertEqual(lines.mapped("manual_duration"), [0.0, 0.0])

    def test_native_duration_write_resets_hours_and_marker(self):
        _selected, _rule, line = self._create_weekly_overtime()
        line.manual_duration = 0.0
        self.assertTrue(line.manual_duration_is_corrected)
        line.duration = 2.0
        line.flush_recordset()
        line.invalidate_recordset()
        self.assertEqual(line.manual_duration, 2.0)
        self.assertFalse(line.manual_duration_is_corrected)

    def test_reset_and_batch_write_reject_unmanaged_lines_atomically(self):
        _selected, _rule, line = self._create_weekly_overtime()
        company = self.employee.company_id
        officer = new_test_user(
            self.env,
            login="hr_overtime_reset_officer",
            groups="hr.group_hr_user,hr_attendance.group_hr_attendance_officer",
            company_id=company.id,
            context={"no_reset_password": True},
        )
        self.employee.attendance_manager_id = officer
        other_employee = self.env["hr.employee"].create(
            {
                "name": "Unmanaged correction employee",
                "company_id": company.id,
                "attendance_manager_id": self.env.user.id,
            }
        )
        line.write({"manual_duration": 0.0, "status": "refused"})
        other = line.copy({"employee_id": other_employee.id, "manual_duration": 1.0})
        lines = line | other
        observed_fields = [
            "duration",
            "manual_duration",
            "manual_duration_is_corrected",
            "status",
        ]
        before = lines.read(observed_fields)
        restricted = lines.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        )

        for action in (
            restricted.action_reset_manual_duration,
            lambda: restricted.write({"manual_duration": 4.0}),
        ):
            denied = False
            try:
                action()
            except AccessError:
                denied = True
            self.assertTrue(
                denied, "A mixed selection must not modify unmanaged overtime"
            )
            self.assertEqual(lines.read(observed_fields), before)

        line.with_user(officer).action_reset_manual_duration()
        self.assertEqual(line.manual_duration, line.duration)
        self.assertFalse(line.manual_duration_is_corrected)
        self.assertEqual(line.status, "refused")
        self.assertEqual(other.read(observed_fields), [before[1]])

    def test_approvals_follow_native_recalculation(self):
        company = self.employee.company_id
        for before, approve, after, expected in (
            ("no_validation", False, "by_manager", "to_approve"),
            ("by_manager", False, "no_validation", "approved"),
            ("by_manager", True, "by_manager", "to_approve"),
        ):
            with self.subTest(before=before, approve=approve, after=after):
                company.attendance_overtime_validation = before
                selected, rule, line = self._create_weekly_overtime()
                original_hours = line.duration
                self.assertEqual(line.manual_duration, original_hours)
                if approve:
                    line.action_approve()
                company.attendance_overtime_validation = after
                replacement = rule.copy({"expected_hours": 7.0})
                rule.unlink()
                selected.action_update_overtime()
                restored = self._overtime_lines()
                self.assertEqual(len(restored), 1)
                self.assertEqual(restored.rule_ids, replacement)
                self.assertEqual(restored.duration, original_hours - 1.0)
                self.assertEqual(restored.manual_duration, restored.duration)
                self.assertEqual(restored.status, expected)

    def test_ambiguous_or_missing_manual_correction_rolls_back_selection(self):
        versions = self.employee.version_ids
        versions.action_update_overtime()
        line = self._overtime_lines()[0]
        line.manual_duration = line.duration + 0.75
        start = line.time_start
        fields_to_check = [
            "date",
            "duration",
            "manual_duration",
            "manual_duration_is_corrected",
            "status",
            "rule_ids",
        ]
        before = self._overtime_lines().read(fields_to_check)
        messages = versions.message_ids.ids
        attendance_model = type(self.employee.attendance_ids)
        native_update = attendance_model._update_overtime

        def rebuild(attendances, attendance_domain=None):
            native_update(attendances, attendance_domain=attendance_domain)
            if start not in attendances.mapped("check_in"):
                return
            target = self._overtime_lines().filtered_domain(
                [("time_start", "=", start)]
            )
            self.assertEqual(len(target), 1)
            if duplicate:
                target.copy({"rule_ids": [Command.set(target.rule_ids.ids)]})
            else:
                target.unlink()

        for duplicate in (False, True):
            with (
                self.subTest(duplicate=duplicate),
                patch.object(attendance_model, "_update_overtime", rebuild),
            ):
                # Catch the error inside the transaction to test the action's
                # own rollback, including earlier versions and chatter.
                try:
                    versions.action_update_overtime()
                except UserError as error:
                    self.assertIn("manual correction", str(error))
                else:
                    self.fail(
                        "An unmatched or ambiguous correction must stop the update"
                    )
                self.assertEqual(self._overtime_lines().read(fields_to_check), before)
                self.assertEqual(versions.message_ids.ids, messages)

    def test_duplicate_original_manual_correction_is_rejected(self):
        versions = self.employee.version_ids
        versions.action_update_overtime()
        line = self._overtime_lines()[0]
        line.manual_duration = line.duration + 1.0
        line.copy({"rule_ids": [Command.set(line.rule_ids.ids)]})
        with self.assertRaisesRegex(UserError, "Several overtime lines"):
            versions.action_update_overtime()

    def test_update_overtime_as_attendance_officer(self):
        """An allowed officer can recalculate without gaining private dates."""
        company = self.employee.company_id
        officer = new_test_user(
            self.env,
            login="hr_overtime_officer",
            context={"no_reset_password": True},
            groups="hr.group_hr_user,hr_attendance.group_hr_attendance_officer",
            company_id=company.id,
            tz="UTC",
        )
        self.employee.attendance_manager_id = officer

        self.assertTrue(officer.has_group("hr.group_hr_user"))
        self.assertTrue(officer.has_group("hr_attendance.group_hr_attendance_officer"))
        self.assertFalse(officer.has_group("hr.group_hr_manager"))

        versions = self.employee.version_ids.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        )
        self.assertFalse(versions.env.su)
        versions.check_access("read")
        self.employee.attendance_ids.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        ).check_access("write")

        with self.assertRaises(AccessError):
            _ = versions[:1].contract_date_start

        action = self.env.ref(
            "hr_contract_update_overtime.hr_contract_model_hr_contract"
        )
        self.assertIn(
            self.env.ref("hr_attendance.group_hr_attendance_officer"),
            action.group_ids,
        )

        try:
            action.with_user(officer).with_context(
                allowed_company_ids=[company.id],
                active_model="hr.version",
                active_id=versions[0].id,
                active_ids=versions.ids,
            ).run()
        except AccessError as error:
            self.fail(
                "The action allows this officer, but recalculation raised "
                f"an access error: {error}"
            )

        with self.assertRaises(AccessError):
            _ = versions[:1].contract_date_start

        overtime = (
            self.env["hr.attendance.overtime.line"]
            .with_user(officer)
            .search([("employee_id", "=", self.employee.id)])
        )
        self.assertTrue(overtime)
        self.assertAlmostEqual(sum(overtime.mapped("duration")), -1.5)

    def test_update_overtime_rejects_user_without_officer_rights(self):
        """Direct calls must require Attendance Officer rights."""
        company = self.employee.company_id
        user = new_test_user(
            self.env,
            login="hr_overtime_nonofficer",
            groups="hr.group_hr_user",
            company_id=company.id,
            lang="en_US",
            context={"no_reset_password": True},
        )
        self.assertFalse(user.has_group("hr_attendance.group_hr_attendance_officer"))
        self.assertFalse(user.has_group("hr.group_hr_manager"))

        versions = self.employee.version_ids.with_user(user).with_context(
            allowed_company_ids=[company.id]
        )
        self.assertFalse(versions.env.su)
        versions.check_access("write")

        with self.assertRaisesRegex(AccessError, "Only attendance officers"):
            versions.action_update_overtime()

    def test_update_overtime_rejects_unmanaged_employee(self):
        """An officer must not recalculate another manager's employee."""
        company = self.employee.company_id
        officer = new_test_user(
            self.env,
            login="hr_overtime_unassigned_officer",
            groups="hr.group_hr_user,hr_attendance.group_hr_attendance_officer",
            company_id=company.id,
            context={"no_reset_password": True},
        )
        self.employee.attendance_manager_id = self.env.user
        self.assertNotEqual(self.employee.attendance_manager_id, officer)
        self.assertFalse(officer.has_group("hr.group_hr_manager"))

        versions = self.employee.version_ids.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        )
        self.assertFalse(versions.env.su)
        versions.check_access("write")

        lines = self.env["hr.attendance.overtime.line"].search(
            [("employee_id", "=", self.employee.id)]
        )
        fields_to_check = ["date", "duration", "manual_duration"]
        before = lines.read(fields_to_check)

        with self.assertRaises(AccessError):
            versions.action_update_overtime()

        after = self.env["hr.attendance.overtime.line"].search(
            [("employee_id", "=", self.employee.id)]
        )
        self.assertEqual(after.read(fields_to_check), before)

    def test_update_overtime_respects_company_access(self):
        """Manage-all attendance rights must still respect company access."""
        company = self.employee.company_id
        other_company = self.env["res.company"].create(
            {
                "name": "Restricted overtime company",
                "absence_management": True,
                "overtime_company_threshold": 0.0,
                "overtime_employee_threshold": 0.0,
            }
        )
        calendar = self.employee.resource_calendar_id.copy(
            {"name": "Restricted company calendar", "company_id": other_company.id}
        )
        other_employee = (
            self.env["hr.employee"]
            .with_company(other_company)
            .create(
                {
                    "name": "Restricted company employee",
                    "company_id": other_company.id,
                    "tz": "UTC",
                }
            )
        )
        other_version = other_employee.version_id
        other_version.write(
            {
                "resource_calendar_id": calendar.id,
                "date_version": "2024-01-15",
                "contract_date_start": "2024-01-15",
            }
        )
        other_attendance = (
            self.env["hr.attendance"]
            .with_company(other_company)
            .create(
                {
                    "employee_id": other_employee.id,
                    "check_in": "2024-01-15 08:30:00",
                    "check_out": "2024-01-15 09:30:00",
                }
            )
        )
        other_attendance._update_overtime()
        overtime_model = self.env["hr.attendance.overtime.line"]
        domain = [("employee_id", "=", other_employee.id)]
        overtime_fields = ["employee_id", "date", "duration", "manual_duration"]
        before_overtime = overtime_model.search(domain, order="id").read(
            overtime_fields
        )
        self.assertTrue(before_overtime)
        attendance_fields = ["employee_id", "check_in", "check_out"]
        before_attendance = other_attendance.read(attendance_fields)

        officer = new_test_user(
            self.env,
            login="hr_overtime_company_officer",
            groups="hr.group_hr_user,hr_attendance.group_hr_attendance_user",
            company_id=company.id,
            company_ids=[(6, 0, [company.id])],
            tz="UTC",
            context={"no_reset_password": True},
        )
        versions = self.employee.version_ids.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        )
        self.assertFalse(versions.env.su)
        self.assertNotIn(other_company, officer.company_ids)
        versions.action_update_overtime()
        own_overtime = (
            overtime_model.with_user(officer)
            .with_context(allowed_company_ids=[company.id])
            .search([("employee_id", "=", self.employee.id)])
        )
        self.assertTrue(own_overtime)
        self.assertAlmostEqual(sum(own_overtime.mapped("duration")), -1.5)

        for records in (other_version, self.employee.version_ids | other_version):
            with self.subTest(version_ids=records.ids):
                with self.assertRaises(AccessError), self.cr.savepoint():
                    records.with_user(officer).with_context(
                        allowed_company_ids=[company.id]
                    ).action_update_overtime()
                self.assertEqual(
                    overtime_model.search(domain, order="id").read(overtime_fields),
                    before_overtime,
                )
                self.assertEqual(
                    other_attendance.read(attendance_fields), before_attendance
                )

    def test_update_overtime_as_all_attendances_officer(self):
        """The manage-all role can recalculate another manager's employee."""
        company = self.employee.company_id
        officer = new_test_user(
            self.env,
            login="hr_overtime_all_officer",
            groups="hr.group_hr_user,hr_attendance.group_hr_attendance_user",
            company_id=company.id,
            tz="UTC",
            context={"no_reset_password": True},
        )
        self.employee.attendance_manager_id = self.env.user
        self.assertNotEqual(self.employee.attendance_manager_id, officer)
        self.assertTrue(officer.has_group("hr_attendance.group_hr_attendance_user"))
        self.assertFalse(officer.has_group("hr.group_hr_manager"))

        versions = self.employee.version_ids.with_user(officer).with_context(
            allowed_company_ids=[company.id]
        )
        self.assertFalse(versions.env.su)
        with self.assertRaises(AccessError):
            _ = versions[:1].contract_date_start

        self.env.ref(
            "hr_contract_update_overtime.hr_contract_model_hr_contract"
        ).with_user(officer).with_context(
            allowed_company_ids=[company.id],
            active_model="hr.version",
            active_id=versions[0].id,
            active_ids=versions.ids,
        ).run()

        overtime = (
            self.env["hr.attendance.overtime.line"]
            .with_user(officer)
            .search([("employee_id", "=", self.employee.id)])
        )
        self.assertTrue(overtime)
        self.assertAlmostEqual(sum(overtime.mapped("duration")), -1.5)

        with self.assertRaises(AccessError):
            _ = versions[:1].contract_date_start
