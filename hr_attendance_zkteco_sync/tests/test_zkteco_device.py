# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from odoo import fields
from odoo.exceptions import UserError, ValidationError
from odoo.tools import mute_logger

from ..models import zkteco_device
from .common import TestZktecoSyncCommon


class TestZktecoDevice(TestZktecoSyncCommon):
    def test_device_default_status_codes_and_constraints(self):
        """Test default status code creation and connection parameter validation."""
        self.assertEqual(len(self.device_tcp.status_code_ids), 6)
        code_0 = self.device_tcp.status_code_ids.filtered(
            lambda c: c.status_code == "0"
        )
        code_1 = self.device_tcp.status_code_ids.filtered(
            lambda c: c.status_code == "1"
        )
        self.assertEqual(code_0.status_type, "in")
        self.assertEqual(code_1.status_type, "out")

        with self.assertRaises(ValidationError):
            self.env["zkteco.device"].create(
                {
                    "name": "Invalid ADMS Device",
                    "is_adms": True,
                    "serial_number": False,
                }
            )

        with self.assertRaises(ValidationError):
            self.env["zkteco.device"].create(
                {
                    "name": "Invalid TCP Device",
                    "is_adms": False,
                    "ip_address": False,
                }
            )

    def test_device_timezone_conversions(self):
        """Test conversion between device timezone and UTC."""
        self.device_adms.tz = "Europe/Madrid"
        naive_local = datetime(2026, 1, 15, 9, 0, 0)
        utc_dt = self.device_adms._device_tz_to_utc(naive_local)
        self.assertEqual(utc_dt, datetime(2026, 1, 15, 8, 0, 0))
        back_to_local = self.device_adms._utc_to_device_tz(utc_dt)
        self.assertEqual(back_to_local, naive_local)
        self.assertFalse(self.device_adms._device_tz_to_utc(False))
        self.assertFalse(self.device_adms._utc_to_device_tz(False))

    def test_upsert_user_and_templates(self):
        """Test creating and updating users, fingerprint, and face templates."""
        dev_user = self.device_adms._upsert_device_user(
            biometric_user_id="101",
            name="Employee Biometric One",
            card_number="10001",
            privilege="0",
        )
        self.assertEqual(dev_user.employee_id, self.employee_1)
        self.assertEqual(dev_user.card_number, "10001")

        # Test legacy privilege codes ('1', '3', '15', unknown bitmasks) & NUL bytes
        legacy_user = self.device_tcp._upsert_device_user(
            biometric_user_id="205\x00",
            name="Legacy Operator\x00\x00",
            privilege="1",
        )
        self.assertEqual(legacy_user.biometric_user_id, "205")
        self.assertEqual(legacy_user.name, "Legacy Operator")
        self.assertEqual(legacy_user.privilege, "1")

        fallback_user = self.device_tcp._upsert_device_user(
            biometric_user_id="206",
            name="Unknown Bitmask User",
            privilege="99",
        )
        self.assertIn(
            fallback_user.privilege,
            dict(self.env["zkteco.device.user"].PRIVILEGE_SELECTION),
        )

        fp = self.device_adms._upsert_fingerprint_template(
            biometric_user_id="101",
            fid=6,
            template_data="FINGERPRINT_BASE64_DATA",
        )
        self.assertEqual(fp.hand, "right")
        self.assertEqual(fp.finger, "index")
        self.assertEqual(fp.employee_id, self.employee_1)

        face = self.device_adms._upsert_face_template(
            biometric_user_id="101",
            fid=0,
            template_data="FACE_BASE64_DATA",
            size=16,
        )
        self.assertEqual(face.employee_id, self.employee_1)
        self.assertEqual(self.device_adms.device_user_count, 1)
        self.assertEqual(self.device_adms.fingerprint_count, 1)
        self.assertEqual(self.device_adms.face_template_count, 1)

    def test_adms_actions_and_commands(self):
        """Test ADMS command queueing for test, reboot, user pull, and export."""
        res_pending = self.device_adms.action_test_connection()
        self.assertEqual(res_pending["params"]["type"], "warning")

        self.device_adms.last_connection = fields.Datetime.now() - timedelta(minutes=2)
        res_ok = self.device_adms.action_test_connection()
        self.assertEqual(self.device_adms.state, "connected")
        self.assertEqual(res_ok["params"]["type"], "success")

        self.device_adms.action_restart_device()
        self.assertTrue(
            self.device_adms.command_ids.filtered(lambda c: c.name == "REBOOT")
        )

        self.device_adms.action_download_device_users()
        self.assertTrue(
            self.device_adms.command_ids.filtered(
                lambda c: c.name == "DATA QUERY USERINFO"
            )
        )

        self.device_adms.action_export_employees()
        export_cmds = self.device_adms.command_ids.filtered(
            lambda c: c.name == "DATA" and "USERINFO" in c.command_payload
        )
        self.assertTrue(len(export_cmds) >= 2)

        self.device_adms.start_time = datetime(2026, 1, 1, 0, 0, 0)
        self.device_adms.end_time = datetime(2026, 1, 2, 0, 0, 0)
        self.device_adms.action_download_attendance()
        self.assertTrue(
            self.device_adms.command_ids.filtered(
                lambda c: c.name == "DATA QUERY ATTLOG"
            )
        )

        # Default: clear_logs_after_sync is False (never deletes device logs)
        self.assertFalse(self.device_tcp.clear_logs_after_sync)
        self.assertFalse(self.device_adms.clear_logs_after_sync)

        # Optional manual clear on ADMS queues CLEAR LOG and resets stamp
        self.device_adms.adms_attlog_stamp = "987654"
        self.device_adms.action_clear_attendance_logs()
        self.assertFalse(self.device_adms.adms_attlog_stamp)
        self.assertTrue(
            self.device_adms.command_ids.filtered(lambda c: c.name == "CLEAR LOG")
        )

    def test_smart_button_actions(self):
        """Verify smart button actions return expected window dictionaries."""
        self.assertEqual(
            self.device_adms.action_view_users()["res_model"],
            "zkteco.device.user",
        )
        self.assertEqual(
            self.device_adms.action_view_fingerprints()["res_model"],
            "zkteco.fingerprint.template",
        )
        self.assertEqual(
            self.device_adms.action_view_face_templates()["res_model"],
            "zkteco.face.template",
        )
        self.assertEqual(
            self.device_adms.action_view_logs()["res_model"],
            "zkteco.attendance.log",
        )
        self.assertEqual(
            self.device_adms.action_view_commands()["res_model"],
            "zkteco.device.command",
        )
        self.assertEqual(self.device_adms.action_refresh()["tag"], "reload")

    def test_tcp_download_keeps_device_logs_by_default_and_optional_clear(self):
        """Verify TCP sync reads new punches without clearing logs by default."""
        mock_conn = MagicMock()
        punch_1 = SimpleNamespace(
            user_id="101", uid=1, timestamp=datetime(2026, 2, 10, 8, 0, 0), punch=0
        )
        punch_2 = SimpleNamespace(
            user_id="101", uid=1, timestamp=datetime(2026, 2, 10, 17, 0, 0), punch=1
        )
        mock_conn.get_attendance.return_value = [punch_1]

        mock_zk = MagicMock()
        mock_zk.connect.return_value = mock_conn

        with patch.object(
            type(self.device_tcp), "_get_zk_instance", return_value=mock_zk
        ):
            # 1. First sync (clear_logs_after_sync=False): imports 1 log, no clear
            self.assertFalse(self.device_tcp.clear_logs_after_sync)
            self.device_tcp.action_download_attendance()
            self.assertEqual(self.device_tcp.log_count, 1)
            mock_conn.clear_attendance.assert_not_called()

            # 2. Second sync (punch_1 + new punch_2): imports only punch_2, no clear
            mock_conn.get_attendance.return_value = [punch_1, punch_2]
            self.device_tcp.action_download_attendance()
            self.assertEqual(self.device_tcp.log_count, 2)
            mock_conn.clear_attendance.assert_not_called()

            # 3. Optional clear_logs_after_sync = True: clears device memory after sync
            self.device_tcp.clear_logs_after_sync = True
            self.device_tcp.action_download_attendance()
            mock_conn.clear_attendance.assert_called_once()

    def test_tcp_operations_and_error_handling(self):
        """Test pyzk TCP methods, error paths, cron job, and device user actions."""
        # 1. _get_zk_instance with ZK=None and mocked ZK class
        with patch.object(zkteco_device, "ZK", None):
            with self.assertRaises(UserError):
                self.device_tcp._get_zk_instance()

        fake_zk_cls = MagicMock()
        self.device_tcp.write({"is_password_set": True, "device_password": 1234})
        with patch.object(zkteco_device, "ZK", fake_zk_cls):
            self.device_tcp._get_zk_instance()
            fake_zk_cls.assert_called_once()

        # 2. TCP test connection, restart, user download, sync employees, clear logs
        mock_conn = MagicMock()
        mock_conn.get_serialnumber.return_value = "TCP_SN_777\x00"
        mock_conn.get_users.return_value = [
            SimpleNamespace(
                uid=1,
                user_id="101",
                name="Emp One",
                card=10001,
                privilege=0,
                password="99",
            ),
            SimpleNamespace(
                uid=2,
                user_id="303",
                name="Unmapped User",
                card=0,
                privilege=2,
                password="",
            ),
        ]
        mock_conn.get_templates.return_value = [
            SimpleNamespace(uid=1, fid=6, template=b"RAW_FP_BYTES"),
            SimpleNamespace(uid=2, fid=1, template="STR_FP_DATA"),
            SimpleNamespace(uid=2, fid=2, template=b""),
            SimpleNamespace(uid=999, fid=0, template=b"ORPHAN"),
        ]
        mock_zk = MagicMock()
        mock_zk.connect.return_value = mock_conn

        with patch.object(
            type(self.device_tcp), "_get_zk_instance", return_value=mock_zk
        ):
            self.device_tcp.action_test_connection()
            self.assertEqual(self.device_tcp.serial_number, "TCP_SN_777")
            self.assertEqual(self.device_tcp.state, "connected")

            self.device_tcp.action_restart_device()
            mock_conn.restart.assert_called_once()

            self.device_tcp.action_download_device_users()
            self.assertTrue(self.device_tcp.device_user_count >= 2)

            # Template exception fallback branch
            mock_conn.get_templates.side_effect = RuntimeError("No FP module")
            with mute_logger(
                "odoo.addons.hr_attendance_zkteco_sync.models.zkteco_device"
            ):
                self.device_tcp.action_download_device_users()
            mock_conn.get_templates.side_effect = None

            # Sync employees (TCP + ADMS)
            self.device_tcp.action_sync_employees()
            self.assertTrue(mock_conn.set_user.called)
            self.device_adms.action_sync_employees()

            # Attendance download with date filters and auto-sync
            self.company.biometric_auto_sync_attendance = True
            self.device_tcp.write(
                {
                    "start_time": datetime(2026, 2, 10, 9, 0, 0),
                    "end_time": datetime(2026, 2, 10, 18, 0, 0),
                }
            )
            mock_conn.get_attendance.return_value = [
                SimpleNamespace(
                    user_id="101",
                    uid=1,
                    timestamp=datetime(2026, 2, 10, 8, 0, 0),
                    punch=0,
                ),
                SimpleNamespace(
                    user_id="101",
                    uid=1,
                    timestamp=datetime(2026, 2, 10, 19, 0, 0),
                    punch=1,
                ),
                SimpleNamespace(
                    user_id="101",
                    uid=1,
                    timestamp=datetime(2026, 2, 10, 12, 0, 0),
                    punch=0,
                ),
            ]
            self.device_tcp.action_download_attendance()
            self.device_tcp.write({"start_time": False, "end_time": False})

            # Clear attendance logs TCP
            self.device_tcp.action_clear_attendance_logs()

            # Cron job (normal run)
            self.env["zkteco.device"]._cron_sync_biometric_attendances()

            # Error branches (connect/action failure + disconnect cleanup error)
            mock_conn.disconnect.side_effect = RuntimeError("Socket closed")
            mock_conn.get_serialnumber.side_effect = RuntimeError("Timeout")
            with self.assertRaises(UserError):
                self.device_tcp.action_test_connection()

            mock_conn.restart.side_effect = RuntimeError("Reboot error")
            with self.assertRaises(UserError):
                self.device_tcp.action_restart_device()

            mock_conn.get_users.side_effect = RuntimeError("Read users error")
            with self.assertRaises(UserError):
                self.device_tcp.action_download_device_users()
            with self.assertRaises(UserError):
                self.device_tcp.action_sync_employees()

            mock_conn.get_attendance.side_effect = RuntimeError("Read logs error")
            with self.assertRaises(UserError):
                self.device_tcp.action_download_attendance()

            mock_conn.clear_attendance.side_effect = RuntimeError("Clear error")
            with self.assertRaises(UserError):
                self.device_tcp.action_clear_attendance_logs()

            # Cron job catches terminal errors gracefully
            with mute_logger(
                "odoo.addons.hr_attendance_zkteco_sync.models.zkteco_device"
            ):
                self.env["zkteco.device"]._cron_sync_biometric_attendances()

        # 3. ZktecoDeviceUser privilege normalizer, employee linking, and actions
        DeviceUser = self.env["zkteco.device.user"]
        self.assertEqual(DeviceUser._normalize_privilege(None), "0")
        self.assertEqual(DeviceUser._normalize_privilege("bad"), "0")
        self.assertEqual(DeviceUser._normalize_privilege("31"), "14")
        self.assertEqual(DeviceUser._normalize_privilege("11"), "6")
        self.assertEqual(DeviceUser._normalize_privilege("5"), "2")
        self.assertEqual(DeviceUser._normalize_privilege("17"), "1")
        self.assertEqual(DeviceUser._normalize_privilege("16"), "0")

        unmapped_log = self.device_tcp._process_raw_punch(
            "303", datetime(2026, 2, 12, 8, 0, 0)
        )
        user_303 = DeviceUser.search(
            [
                ("device_id", "=", self.device_tcp.id),
                ("biometric_user_id", "=", "303"),
            ],
            limit=1,
        )
        user_303.write({"employee_id": self.employee_2.id})
        self.assertEqual(unmapped_log.employee_id, self.employee_2)
        user_303.write({"employee_id": self.employee_1.id})

        self.assertEqual(
            user_303.action_enroll_fingerprint()["res_model"],
            "zkteco.enroll.fingerprint.wizard",
        )
        self.assertEqual(
            user_303.action_sync_other_device()["res_model"],
            "zkteco.sync.user.device.wizard",
        )
        face_res = user_303.action_enroll_face()
        self.assertEqual(face_res["params"]["type"], "success")
        self.assertTrue(user_303.command_count >= 1)
        self.assertEqual(
            user_303.action_view_user_commands()["res_model"],
            "zkteco.device.command",
        )
