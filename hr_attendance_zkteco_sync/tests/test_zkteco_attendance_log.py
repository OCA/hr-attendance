# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import datetime

from .common import TestZktecoSyncCommon


class TestZktecoAttendanceLog(TestZktecoSyncCommon):
    def test_punch_classification_modes(self):
        """Test Check-In/Out classification for Both, Status Code, In, and Out."""
        # 1. Alternating ('both' with is_status_code_based = False)
        self.device_adms.usage_type = "both"
        self.device_adms.is_status_code_based = False

        log1 = self.device_adms._process_raw_punch(
            biometric_user_id="101",
            punch_dt_utc=datetime(2026, 2, 10, 8, 0, 0),
        )
        log2 = self.device_adms._process_raw_punch(
            biometric_user_id="101",
            punch_dt_utc=datetime(2026, 2, 10, 17, 0, 0),
        )
        self.assertEqual(log1.punch_type, "in")
        self.assertEqual(log2.punch_type, "out")

        # Duplicate punch at exact same timestamp should be ignored
        dup = self.device_adms._process_raw_punch(
            biometric_user_id="101",
            punch_dt_utc=datetime(2026, 2, 10, 8, 0, 0),
        )
        self.assertFalse(dup)

        # 2. Status Code Based
        self.device_adms.is_status_code_based = True
        log_out = self.device_adms._process_raw_punch(
            biometric_user_id="102",
            punch_dt_utc=datetime(2026, 2, 10, 12, 0, 0),
            raw_status_code="1",
        )
        log_in = self.device_adms._process_raw_punch(
            biometric_user_id="102",
            punch_dt_utc=datetime(2026, 2, 10, 13, 0, 0),
            raw_status_code="0",
        )
        self.assertEqual(log_out.punch_type, "out")
        self.assertEqual(log_in.punch_type, "in")

        # 3. Check-In Only & Check-Out Only
        self.device_tcp.usage_type = "in"
        log_forced_in = self.device_tcp._process_raw_punch(
            biometric_user_id="101",
            punch_dt_utc=datetime(2026, 2, 11, 8, 0, 0),
            raw_status_code="1",
        )
        self.assertEqual(log_forced_in.punch_type, "in")

        self.device_tcp.usage_type = "out"
        log_forced_out = self.device_tcp._process_raw_punch(
            biometric_user_id="101",
            punch_dt_utc=datetime(2026, 2, 11, 17, 0, 0),
            raw_status_code="0",
        )
        self.assertEqual(log_forced_out.punch_type, "out")

    def test_calculate_sequential_attendance(self):
        """Test sequential calculation of raw logs into hr.attendance."""
        self.company.biometric_minimal_attendance = False
        self.device_adms.usage_type = "both"
        self.device_adms.is_status_code_based = True

        self.device_adms._process_raw_punch(
            "101", datetime(2026, 3, 2, 8, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "101", datetime(2026, 3, 2, 12, 0, 0), raw_status_code="1"
        )
        self.device_adms._process_raw_punch(
            "101", datetime(2026, 3, 2, 13, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "101", datetime(2026, 3, 2, 17, 0, 0), raw_status_code="1"
        )

        count = self.env["zkteco.attendance.log"].action_calculate_attendances(
            employee_ids=[self.employee_1.id],
            company=self.company,
        )
        self.assertEqual(count, 4)

        attendances = self.env["hr.attendance"].search(
            [
                ("employee_id", "=", self.employee_1.id),
                ("check_in", ">=", datetime(2026, 3, 2, 0, 0, 0)),
                ("check_in", "<=", datetime(2026, 3, 2, 23, 59, 59)),
            ],
            order="check_in asc",
        )
        self.assertEqual(len(attendances), 2)
        self.assertEqual(attendances[0].worked_hours, 4.0)
        self.assertEqual(attendances[1].worked_hours, 4.0)
        self.assertTrue(all(attendances.mapped("is_biometric")))

    def test_calculate_minimal_attendance(self):
        """Test Minimal Attendance mode (first punch = in, last punch = out/day)."""
        self.company.biometric_minimal_attendance = True
        self.device_adms.usage_type = "both"
        self.device_adms.is_status_code_based = True

        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 8, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 12, 0, 0), raw_status_code="1"
        )
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 13, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 17, 0, 0), raw_status_code="1"
        )

        count = self.env["zkteco.attendance.log"].action_calculate_attendances(
            employee_ids=[self.employee_2.id],
            company=self.company,
        )
        self.assertEqual(count, 4)

        attendances = self.env["hr.attendance"].search(
            [
                ("employee_id", "=", self.employee_2.id),
                ("check_in", ">=", datetime(2026, 3, 3, 0, 0, 0)),
                ("check_in", "<=", datetime(2026, 3, 3, 23, 59, 59)),
            ]
        )
        self.assertEqual(len(attendances), 1)
        self.assertEqual(attendances.check_in, datetime(2026, 3, 3, 8, 0, 0))
        self.assertEqual(attendances.check_out, datetime(2026, 3, 3, 17, 0, 0))
        self.assertEqual(attendances.worked_hours, 9.0)

        # Updating existing minimal attendance with earlier punch and later punch
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 7, 30, 0), raw_status_code="0"
        )
        self.env["zkteco.attendance.log"].action_calculate_attendances(
            employee_ids=[self.employee_2.id], company=self.company
        )
        self.assertEqual(attendances.check_in, datetime(2026, 3, 3, 7, 30, 0))

        self.device_adms._process_raw_punch(
            "102", datetime(2026, 3, 3, 19, 0, 0), raw_status_code="1"
        )
        self.env["zkteco.attendance.log"].action_calculate_attendances(
            employee_ids=[self.employee_2.id], company=self.company
        )
        self.assertEqual(attendances.check_out, datetime(2026, 3, 3, 19, 0, 0))

    def test_unmapped_autolink_and_sequential_edge_cases(self):
        """Test unmapped log linking and sequential attendance edge cases."""
        AttLog = self.env["zkteco.attendance.log"]
        self.company.biometric_minimal_attendance = False

        # Empty call returns 0
        self.assertEqual(
            AttLog.action_calculate_attendances(
                date_from=datetime(2020, 1, 1, 0, 0, 0),
                date_to=datetime(2020, 1, 2, 0, 0, 0),
                company=self.company,
            ),
            0,
        )

        # Unmapped punch linked once hr.employee.biometric.line is created
        unmapped = self.device_tcp._process_raw_punch(
            "909", datetime(2026, 3, 5, 8, 0, 0)
        )
        self.assertFalse(unmapped.employee_id)
        self.env["hr.employee.biometric.line"].create(
            {
                "employee_id": self.employee_2.id,
                "device_id": self.device_tcp.id,
                "biometric_user_id": "909",
            }
        )

        # Alternating device ('both', not status_code_based):
        # duplicate check_in + second 'in' closing open_att + late 'out'
        self.device_tcp.write({"usage_type": "both", "is_status_code_based": False})
        AttLog.create(
            [
                {
                    "device_id": self.device_tcp.id,
                    "employee_id": self.employee_2.id,
                    "biometric_user_id": "909",
                    "punching_time": datetime(2026, 3, 5, 8, 0, 1),
                    "punch_type": "in",
                    "company_id": self.company.id,
                },
                {
                    "device_id": self.device_tcp.id,
                    "employee_id": self.employee_2.id,
                    "biometric_user_id": "909",
                    "punching_time": datetime(2026, 3, 5, 17, 30, 0),
                    "punch_type": "out",
                    "company_id": self.company.id,
                },
            ]
        )
        processed = AttLog.action_calculate_attendances(
            employee_ids=[self.employee_2.id], company=self.company
        )
        self.assertEqual(processed, 3)

        # Status-code-based consecutive check-ins auto-close stale open attendance
        self.device_adms.write({"usage_type": "both", "is_status_code_based": True})
        AttLog.create(
            [
                {
                    "device_id": self.device_adms.id,
                    "employee_id": self.employee_1.id,
                    "biometric_user_id": "101",
                    "punching_time": datetime(2026, 3, 6, 8, 0, 0),
                    "punch_type": "in",
                    "company_id": self.company.id,
                },
                {
                    "device_id": self.device_adms.id,
                    "employee_id": self.employee_1.id,
                    "biometric_user_id": "101",
                    "punching_time": datetime(2026, 3, 6, 13, 0, 0),
                    "punch_type": "in",
                    "company_id": self.company.id,
                },
                {
                    "device_id": self.device_adms.id,
                    "employee_id": self.employee_1.id,
                    "biometric_user_id": "101",
                    "punching_time": datetime(2026, 3, 6, 17, 0, 0),
                    "punch_type": "out",
                    "company_id": self.company.id,
                },
            ]
        )
        self.assertEqual(
            AttLog.action_calculate_attendances(
                employee_ids=[self.employee_1.id], company=self.company
            ),
            3,
        )
