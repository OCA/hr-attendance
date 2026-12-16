# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import date, datetime
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError, ValidationError

from ..wizards import zkteco_attendance_report_wizard
from .common import TestZktecoSyncCommon


class TestZktecoWizards(TestZktecoSyncCommon):
    def test_enroll_and_sync_user_wizards(self):
        """Test fingerprint enrollment wizard and cross-device user transfer wizard."""
        dev_user = self.device_adms._upsert_device_user(
            biometric_user_id="101",
            name=self.employee_1.name,
            employee=self.employee_1,
        )
        self.device_adms._upsert_fingerprint_template(
            biometric_user_id="101",
            fid=4,
            template_data="FP_TEMPLATE_101",
        )
        self.device_adms._upsert_face_template(
            biometric_user_id="101",
            fid=0,
            template_data="FACE_TEMPLATE_101",
            size=17,
        )

        enroll_wiz = self.env["zkteco.enroll.fingerprint.wizard"].create(
            {
                "device_user_id": dev_user.id,
                "device_id": self.device_adms.id,
                "biometric_user_id": "101",
                "hand": "left",
                "finger": "thumb",
            }
        )
        res = enroll_wiz.action_confirm_enroll()
        self.assertEqual(res["params"]["type"], "success")
        enroll_cmd = self.device_adms.command_ids.filtered(
            lambda c: c.name == "ENROLL_FP" and c.pin == "101"
        )
        self.assertTrue(enroll_cmd)
        self.assertIn("FID=4", enroll_cmd[0].command_payload)

        # Create a second ADMS device and transfer user + templates to it
        second_adms = self.env["zkteco.device"].create(
            {
                "name": "ZKTeco Secondary ADMS",
                "is_adms": True,
                "serial_number": "ZKTECO_SN_002",
                "tz": "UTC",
                "usage_type": "both",
                "company_id": self.company.id,
            }
        )
        sync_wiz = self.env["zkteco.sync.user.device.wizard"].create(
            {
                "device_user_id": dev_user.id,
                "source_device_id": self.device_adms.id,
                "target_device_id": second_adms.id,
                "biometric_user_id": "101",
            }
        )
        sync_wiz._onchange_target_device_id()
        sync_wiz.action_sync_user()

        target_user = self.env["zkteco.device.user"].search(
            [
                ("device_id", "=", second_adms.id),
                ("biometric_user_id", "=", "101"),
            ]
        )
        self.assertTrue(target_user)
        self.assertEqual(len(target_user.fingerprint_ids), 1)
        self.assertTrue(
            second_adms.command_ids.filtered(
                lambda c: c.name == "DATA UPDATE FINGERTMP"
            )
        )
        self.assertTrue(
            second_adms.command_ids.filtered(lambda c: c.name == "DATA UPDATE FACE")
        )

        # Direct TCP branches for enroll_fingerprint and sync_user_device wizards
        mock_conn = MagicMock()
        mock_zk = MagicMock()
        mock_zk.connect.return_value = mock_conn
        with patch.object(
            type(self.device_tcp), "_get_zk_instance", return_value=mock_zk
        ):
            tcp_enroll = self.env["zkteco.enroll.fingerprint.wizard"].create(
                {
                    "device_user_id": dev_user.id,
                    "device_id": self.device_tcp.id,
                    "biometric_user_id": "101",
                    "hand": "right",
                    "finger": "index",
                }
            )
            res_tcp = tcp_enroll.action_confirm_enroll()
            self.assertEqual(res_tcp["params"]["type"], "success")
            mock_conn.enroll_user.assert_called_once()

            mock_conn.disconnect.side_effect = RuntimeError("Disconnect err")
            mock_conn.enroll_user.side_effect = RuntimeError("Enroll failed")
            with self.assertRaises(UserError):
                tcp_enroll.action_confirm_enroll()
            mock_conn.enroll_user.side_effect = None

            tcp_sync = self.env["zkteco.sync.user.device.wizard"].create(
                {
                    "device_user_id": dev_user.id,
                    "source_device_id": self.device_adms.id,
                    "target_device_id": self.device_tcp.id,
                    "biometric_user_id": "101",
                }
            )
            tcp_sync._onchange_target_device_id()
            res_sync = tcp_sync.action_sync_user()
            self.assertEqual(res_sync["params"]["type"], "success")
            mock_conn.set_user.assert_called_once()

            mock_conn.set_user.side_effect = RuntimeError("Transfer failed")
            with self.assertRaises(UserError):
                tcp_sync.action_sync_user()

    def test_employee_action_wizard(self):
        """Test employee biometric actions (Scan, Update, Remove) on ADMS device."""
        self.assertEqual(
            self.employee_1.action_scan_with_biometric()["res_model"],
            "zkteco.employee.action.wizard",
        )
        self.assertEqual(
            self.employee_1.action_update_with_biometric()["res_model"],
            "zkteco.employee.action.wizard",
        )
        self.assertEqual(
            self.employee_1.action_remove_from_biometric()["res_model"],
            "zkteco.employee.action.wizard",
        )
        wiz_scan = self.env["zkteco.employee.action.wizard"].create(
            {
                "employee_ids": [(6, 0, [self.employee_1.id])],
                "device_id": self.device_adms.id,
                "action_type": "scan",
                "biometric_user_id": "101",
                "hand": "right",
                "finger": "index",
            }
        )
        wiz_scan.action_confirm()
        self.assertTrue(
            self.device_adms.command_ids.filtered(
                lambda c: c.name == "ENROLL_FP" and c.pin == "101"
            )
        )

        wiz_remove = self.env["zkteco.employee.action.wizard"].create(
            {
                "employee_ids": [(6, 0, [self.employee_1.id])],
                "device_id": self.device_adms.id,
                "action_type": "remove",
                "biometric_user_id": "101",
            }
        )
        wiz_remove.action_confirm()
        self.assertTrue(
            self.device_adms.command_ids.filtered(
                lambda c: c.name == "DATA DELETE USERINFO" and c.pin == "101"
            )
        )

        # Direct TCP scan/update/remove + onchange + error handling
        mock_conn = MagicMock()
        mock_zk = MagicMock()
        mock_zk.connect.return_value = mock_conn
        with patch.object(
            type(self.device_tcp), "_get_zk_instance", return_value=mock_zk
        ):
            wiz_tcp_scan = self.env["zkteco.employee.action.wizard"].create(
                {
                    "employee_ids": [(6, 0, [self.employee_2.id])],
                    "device_id": self.device_tcp.id,
                    "action_type": "scan",
                    "hand": "right",
                    "finger": "index",
                }
            )
            wiz_tcp_scan._onchange_device_employee()
            wiz_tcp_scan.action_confirm()
            mock_conn.set_user.assert_called_once()
            mock_conn.enroll_user.assert_called_once()

            mock_conn.disconnect.side_effect = RuntimeError("Close err")
            mock_conn.set_user.side_effect = RuntimeError("Set user err")
            with self.assertRaises(UserError):
                wiz_tcp_scan.action_confirm()
            mock_conn.set_user.side_effect = None

            wiz_tcp_rm = self.env["zkteco.employee.action.wizard"].create(
                {
                    "employee_ids": [(6, 0, [self.employee_2.id])],
                    "device_id": self.device_tcp.id,
                    "action_type": "remove",
                }
            )
            wiz_tcp_rm.action_confirm()
            mock_conn.delete_user.assert_called_once()

            mock_conn.delete_user.side_effect = RuntimeError("Delete err")
            with self.assertRaises(UserError):
                wiz_tcp_rm.action_confirm()

    def test_calculate_and_report_wizards(self):
        """Test Calculate Attendance wizard and all 4 Report categories + Dashboard."""
        self.device_adms._process_raw_punch(
            "101", datetime(2026, 4, 6, 9, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "101", datetime(2026, 4, 6, 17, 0, 0), raw_status_code="1"
        )

        calc_wiz = self.env["zkteco.calculate.attendance.wizard"].create(
            {
                "date_from": datetime(2026, 4, 6, 0, 0, 0),
                "date_to": datetime(2026, 4, 6, 23, 59, 59),
                "employee_ids": [(6, 0, [self.employee_1.id])],
            }
        )
        calc_wiz.action_calculate()

        # 1. Attendance Report & Log Report
        for rtype in ("attendance", "attendance_log"):
            rep_wiz = self.env["zkteco.attendance.report.wizard"].create(
                {
                    "report_category": "attendance",
                    "attendance_report_type": rtype,
                    "date_from": date(2026, 4, 1),
                    "date_to": date(2026, 4, 10),
                }
            )
            url_act = rep_wiz.action_export_excel()
            self.assertEqual(url_act["type"], "ir.actions.act_url")
            self.assertTrue(rep_wiz.file_data)

        # 2. Daily Summary & Daily Attendance Report
        daily_wiz = self.env["zkteco.attendance.report.wizard"].create(
            {
                "report_category": "daily_attendance",
                "report_date": date(2026, 4, 6),
            }
        )
        view_act = daily_wiz.action_view_daily_attendance()
        self.assertEqual(view_act["res_model"], "zkteco.daily.attendance.line")
        daily_wiz.action_export_excel()
        self.assertTrue(daily_wiz.file_data)

        # 3. Absence Report
        abs_wiz = self.env["zkteco.attendance.report.wizard"].create(
            {
                "report_category": "absence",
                "date_from": date(2026, 4, 6),
                "date_to": date(2026, 4, 7),
            }
        )
        abs_wiz.action_export_excel()
        self.assertTrue(abs_wiz.file_data)

        # 4. Today Dashboard server action
        dash_act = self.env[
            "zkteco.daily.attendance.line"
        ].action_open_today_dashboard()
        self.assertEqual(dash_act["res_model"], "zkteco.daily.attendance.line")

        # 5. Daily summary, early leave, CSV fallback, weekend absence, and date errors
        self.env.user.tz = "UTC"
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 4, 6, 8, 0, 0), raw_status_code="0"
        )
        self.device_adms._process_raw_punch(
            "102", datetime(2026, 4, 6, 15, 30, 0), raw_status_code="1"
        )
        self.env["zkteco.attendance.log"].action_calculate_attendances(
            company=self.company
        )
        sum_wiz = self.env["zkteco.attendance.report.wizard"].create(
            {
                "report_category": "daily_summary",
                "report_date": date(2026, 4, 6),
                "employee_ids": [(6, 0, [self.employee_1.id, self.employee_2.id])],
            }
        )
        with patch.object(zkteco_attendance_report_wizard, "xlsxwriter", None):
            sum_wiz.action_export_excel()
            self.assertTrue(sum_wiz.file_name.endswith(".csv"))

        # Absence spanning weekend (2026-04-04 is Saturday, 2026-04-06 is Monday)
        weekend_abs = self.env["zkteco.attendance.report.wizard"].create(
            {
                "report_category": "absence",
                "date_from": date(2026, 4, 4),
                "date_to": date(2026, 4, 6),
            }
        )
        weekend_abs.action_export_excel()

        with self.assertRaises(ValidationError):
            self.env["zkteco.attendance.report.wizard"].create(
                {
                    "report_category": "attendance",
                    "date_from": date(2026, 4, 10),
                    "date_to": date(2026, 4, 1),
                }
            )
        with self.assertRaises(ValidationError):
            self.env["zkteco.attendance.report.wizard"].create(
                {
                    "report_category": "attendance",
                    "date_from": False,
                    "date_to": False,
                }
            )
        with self.assertRaises(ValidationError):
            self.env["zkteco.attendance.report.wizard"].create(
                {
                    "report_category": "daily_summary",
                    "report_date": False,
                }
            )
