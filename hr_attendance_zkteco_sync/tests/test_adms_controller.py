# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from types import SimpleNamespace
from unittest.mock import patch

from odoo.tools import mute_logger

from ..controllers import adms_controller
from .common import TestZktecoSyncCommon


class TestZktecoAdmsController(TestZktecoSyncCommon):
    def _mock_req(self, method="GET", args=None, body=""):
        http_req = SimpleNamespace(
            method=method,
            args=args or {},
            get_data=lambda as_text=True: body,
        )
        return SimpleNamespace(env=self.env, httprequest=http_req)

    def test_adms_handshake_and_attlog_push(self):
        """Test ADMS /iclock/cdata handshake, unknown SN, and ATTLOG push."""
        ctrl = adms_controller.ZktecoAdmsController()

        # 1. Unknown or empty serial number
        with (
            mute_logger(
                "odoo.addons.hr_attendance_zkteco_sync.controllers.adms_controller"
            ),
            patch.object(adms_controller, "request", self._mock_req("GET", {"SN": ""})),
        ):
            self.assertFalse(ctrl._get_adms_device(""))
            resp_unknown = ctrl.iclock_cdata(SN="UNKNOWN_SN")
            self.assertEqual(resp_unknown.get_data(as_text=True), "OK")

        # 2. Initial GET handshake returns ATTLOGStamp=None
        with patch.object(
            adms_controller,
            "request",
            self._mock_req("GET", {"SN": "ZKTECO_SN_001"}),
        ):
            resp_get = ctrl.iclock_cdata()
            text_get = resp_get.get_data(as_text=True)
            self.assertIn("GET OPTION FROM: ZKTECO_SN_001", text_get)
            self.assertIn("ATTLOGStamp=None", text_get)

        # 3. POST ATTLOG with valid, space-separated, short, and invalid lines
        self.company.biometric_auto_sync_attendance = True
        attlog_body = (
            "101\t2026-05-04 08:00:00\t0\t1\n"
            "101 2026-05-04\n"
            "SHORTLINE\n"
            "101\tINVALID_TS\t0\t1\n"
            "101\t2026-05-04 17:00:00\t1\t1\n"
        )
        with (
            mute_logger(
                "odoo.addons.hr_attendance_zkteco_sync.controllers.adms_controller"
            ),
            patch.object(
                adms_controller,
                "request",
                self._mock_req(
                    "POST",
                    {"SN": "ZKTECO_SN_001", "table": "ATTLOG", "Stamp": "554433"},
                    body=attlog_body,
                ),
            ),
        ):
            resp_post = ctrl.iclock_cdata()
            self.assertEqual(resp_post.get_data(as_text=True), "OK: 2")
            self.assertEqual(self.device_adms.adms_attlog_stamp, "554433")

        # 4. Subsequent GET handshake returns updated ATTLOGStamp
        with patch.object(
            adms_controller,
            "request",
            self._mock_req("GET", {"SN": "ZKTECO_SN_001"}),
        ):
            resp_get2 = ctrl.iclock_cdata()
            self.assertIn("ATTLOGStamp=554433", resp_get2.get_data(as_text=True))

        # 5. Unknown table POST returns OK
        with patch.object(
            adms_controller,
            "request",
            self._mock_req(
                "POST",
                {"SN": "ZKTECO_SN_001", "table": "ATTPHOTO"},
                body="PHOTO_DATA",
            ),
        ):
            self.assertEqual(ctrl.iclock_cdata().get_data(as_text=True), "OK")

    def test_adms_operlog_biodata_and_commands(self):
        """Test OPERLOG/BIODATA parsing, getrequest queue, devicecmd, and ping."""
        ctrl = adms_controller.ZktecoAdmsController()
        operlog_body = (
            "USER PIN=101\tName=Emp One\tCard=10001\tPri=0\tPasswd=1234\n"
            "FP PIN=101\tFID=6\tValid=1\tTMP=FP_DATA_6\n"
            "FACE PIN=101\tFID=0\tSize=12\tValid=1\tTMP=FACE_DATA_0\n"
            "BIODATA Pin=101 No=2 Type=1 Valid=1 Tmp=BIO_FP_2\n"
            "BIODATA Pin=101\tNo=1\tType=9\tValid=1\tTmp=BIO_FACE_1\n"
        )
        with patch.object(
            adms_controller,
            "request",
            self._mock_req(
                "POST",
                {"SN": "ZKTECO_SN_001", "table": "OPERLOG", "OpStamp": "778899"},
                body=operlog_body,
            ),
        ):
            resp_op = ctrl.iclock_cdata()
            self.assertEqual(resp_op.get_data(as_text=True), "OK")
            self.assertEqual(self.device_adms.adms_operlog_stamp, "778899")
            self.assertEqual(self.device_adms.fingerprint_count, 2)
            self.assertEqual(self.device_adms.face_template_count, 2)

        # getrequest: unknown SN and empty queue
        with patch.object(
            adms_controller, "request", self._mock_req("GET", {"SN": "BAD_SN"})
        ):
            self.assertEqual(ctrl.iclock_getrequest().get_data(as_text=True), "OK")

        with patch.object(
            adms_controller,
            "request",
            self._mock_req("GET", {"SN": "ZKTECO_SN_001"}),
        ):
            self.assertEqual(ctrl.iclock_getrequest().get_data(as_text=True), "OK")

        # Enqueue 2 commands, poll via getrequest, and acknowledge via devicecmd
        cmd_ok = self.device_adms._queue_adms_command("INFO", "INFO")
        cmd_fail = self.device_adms._queue_adms_command("REBOOT", "REBOOT")

        with patch.object(
            adms_controller,
            "request",
            self._mock_req("GET", {"SN": "ZKTECO_SN_001"}),
        ):
            cmd_resp = ctrl.iclock_getrequest().get_data(as_text=True)
            self.assertIn(f"C:{cmd_ok.id}:INFO", cmd_resp)
            self.assertEqual(cmd_ok.state, "sent")

        with patch.object(
            adms_controller, "request", self._mock_req("POST", {"SN": "BAD_SN"})
        ):
            self.assertEqual(ctrl.iclock_devicecmd().get_data(as_text=True), "OK")

        ack_body = (
            f"\nID={cmd_ok.id}&Return=0&CMD=INFO\n"
            f"ID={cmd_fail.id}&Return=-1&CMD=REBOOT\n"
        )
        with patch.object(
            adms_controller,
            "request",
            self._mock_req("POST", {"SN": "ZKTECO_SN_001"}, body=ack_body),
        ):
            self.assertEqual(ctrl.iclock_devicecmd().get_data(as_text=True), "OK")
            self.assertEqual(cmd_ok.state, "success")
            self.assertEqual(cmd_fail.state, "failed")

        # iclock_ping
        with patch.object(
            adms_controller,
            "request",
            self._mock_req("GET", {"SN": "ZKTECO_SN_001"}),
        ):
            self.assertEqual(ctrl.iclock_ping().get_data(as_text=True), "OK")
