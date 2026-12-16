# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

import logging
from datetime import datetime
from urllib.parse import parse_qs

from odoo import fields, http
from odoo.http import Response, request

_logger = logging.getLogger(__name__)


class ZktecoAdmsController(http.Controller):
    """HTTP Push Protocol (ADMS / iClock) endpoints for ZKTeco & eSSL terminals."""

    def _get_adms_device(self, serial_number):
        if not serial_number:
            return False
        device = (
            request.env["zkteco.device"]
            .sudo()
            .search(
                [
                    ("serial_number", "=", serial_number.strip()),
                    ("is_adms", "=", True),
                    ("active", "=", True),
                ],
                limit=1,
            )
        )
        if device:
            device.write(
                {
                    "state": "connected",
                    "last_connection": fields.Datetime.now(),
                }
            )
        return device

    def _text_response(self, body="OK", status=200):
        return Response(
            body,
            status=status,
            headers=[("Content-Type", "text/plain; charset=utf-8")],
        )

    @http.route(
        "/iclock/cdata",
        type="http",
        auth="none",
        methods=["GET", "POST"],
        csrf=False,
    )
    def iclock_cdata(self, **kwargs):
        sn = request.httprequest.args.get("SN") or kwargs.get("SN")
        device = self._get_adms_device(sn)
        if not device:
            _logger.warning("ADMS /iclock/cdata request from unknown SN: %s", sn)
            return self._text_response("OK")

        if request.httprequest.method == "GET":
            realtime = 1 if device.adms_realtime else 0
            delay = device.adms_delay or 10
            error_delay = device.adms_error_delay or 30
            trans_interval = device.adms_trans_interval or 2
            trans_times = device.adms_trans_times or "00:00;14:05"
            attlog_stamp = device.adms_attlog_stamp or "None"
            operlog_stamp = device.adms_operlog_stamp or "None"
            options_resp = (
                f"GET OPTION FROM: {sn}\r\n"
                f"ATTLOGStamp={attlog_stamp}\r\n"
                f"OPERLOGStamp={operlog_stamp}\r\n"
                f"ATTPHOTOStamp=None\r\n"
                f"ErrorDelay={error_delay}\r\n"
                f"Delay={delay}\r\n"
                f"TransTimes={trans_times}\r\n"
                f"TransInterval={trans_interval}\r\n"
                "TransFlag=TransData AttLog\tOpLog\tEnrollUser\tChgUser\t"
                "EnrollFP\tChgFP\tFACE\tBioData\r\n"
                f"Realtime={realtime}\r\n"
                f"Encrypt=None\r\n"
            )
            return self._text_response(options_resp)

        # POST data from terminal
        table = (
            request.httprequest.args.get("table") or kwargs.get("table") or ""
        ).upper()
        stamp = (
            request.httprequest.args.get("Stamp")
            or request.httprequest.args.get("OpStamp")
            or kwargs.get("Stamp")
            or kwargs.get("OpStamp")
        )
        raw_body = request.httprequest.get_data(as_text=True) or ""
        lines = [line.strip() for line in raw_body.splitlines() if line.strip()]

        if table == "ATTLOG":
            count = self._handle_attlog(device, lines)
            if stamp:
                device.write({"adms_attlog_stamp": str(stamp)})
            return self._text_response(f"OK: {count}")
        if table in ("OPERLOG", "BIODATA"):
            self._handle_operlog(device, lines)
            if stamp:
                device.write({"adms_operlog_stamp": str(stamp)})
            return self._text_response("OK")

        return self._text_response("OK")

    @http.route(
        "/iclock/getrequest",
        type="http",
        auth="none",
        methods=["GET"],
        csrf=False,
    )
    def iclock_getrequest(self, **kwargs):
        sn = request.httprequest.args.get("SN") or kwargs.get("SN")
        device = self._get_adms_device(sn)
        if not device:
            return self._text_response("OK")

        pending_cmds = (
            request.env["zkteco.device.command"]
            .sudo()
            .search(
                [
                    ("device_id", "=", device.id),
                    ("state", "=", "pending"),
                ],
                order="id asc",
                limit=10,
            )
        )
        if not pending_cmds:
            return self._text_response("OK")

        cmd_lines = []
        now = fields.Datetime.now()
        for cmd in pending_cmds:
            cmd_lines.append(f"C:{cmd.id}:{cmd.command_payload}")
            cmd.write({"state": "sent", "sent_date": now})

        return self._text_response("\r\n".join(cmd_lines))

    @http.route(
        "/iclock/devicecmd",
        type="http",
        auth="none",
        methods=["GET", "POST"],
        csrf=False,
    )
    def iclock_devicecmd(self, **kwargs):
        sn = request.httprequest.args.get("SN") or kwargs.get("SN")
        device = self._get_adms_device(sn)
        if not device:
            return self._text_response("OK")

        raw_body = request.httprequest.get_data(as_text=True) or ""
        Command = request.env["zkteco.device.command"].sudo()
        now = fields.Datetime.now()

        for line in raw_body.splitlines():
            line = line.strip()
            if not line:
                continue
            parsed = parse_qs(line, keep_blank_values=True)
            cmd_id_str = (parsed.get("ID") or [None])[0]
            ret_code = (parsed.get("Return") or [""])[0]
            if cmd_id_str and cmd_id_str.isdigit():
                cmd = Command.browse(int(cmd_id_str)).exists()
                if cmd and cmd.device_id == device:
                    cmd.write(
                        {
                            "state": "success" if ret_code == "0" else "failed",
                            "return_code": ret_code,
                            "executed_date": now,
                        }
                    )

        return self._text_response("OK")

    @http.route(
        ["/iclock/ping", "/iclock/fdata"],
        type="http",
        auth="none",
        methods=["GET", "POST"],
        csrf=False,
    )
    def iclock_ping(self, **kwargs):
        sn = request.httprequest.args.get("SN") or kwargs.get("SN")
        self._get_adms_device(sn)
        return self._text_response("OK")

    # -------------------------------------------------------------------------
    # Internal Parsers for ADMS Payloads
    # -------------------------------------------------------------------------
    def _handle_attlog(self, device, lines):
        created = 0
        for line in lines:
            parts = line.split("\t")
            if len(parts) < 2:
                parts = line.split()
            if len(parts) < 2:
                continue
            pin = parts[0].strip()
            ts_str = parts[1].strip()
            status_code = parts[2].strip() if len(parts) > 2 else "0"
            verify_type = parts[3].strip() if len(parts) > 3 else "1"
            try:
                naive_local = datetime.strptime(ts_str, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                _logger.warning(
                    "Invalid ATTLOG timestamp '%s' from SN %s",
                    ts_str,
                    device.serial_number,
                )
                continue

            punch_utc = device._device_tz_to_utc(naive_local)
            log = device._process_raw_punch(
                biometric_user_id=pin,
                punch_dt_utc=punch_utc,
                raw_status_code=status_code,
                verify_type=verify_type,
            )
            if log:
                created += 1

        if created and device.company_id.biometric_auto_sync_attendance:
            request.env["zkteco.attendance.log"].sudo().action_calculate_attendances(
                company=device.company_id
            )
        return created

    def _parse_kv_line(self, content):
        """Parse tab- or space-separated KEY=VAL pairs into a dictionary."""
        result = {}
        tokens = content.split("\t") if "\t" in content else content.split(" ")
        for token in tokens:
            if "=" in token:
                k, v = token.split("=", 1)
                result[k.strip()] = v.strip()
        return result

    def _handle_operlog(self, device, lines):
        for line in lines:
            if line.startswith("USER "):
                kv = self._parse_kv_line(line[5:].strip())
                pin = kv.get("PIN")
                if pin:
                    device._upsert_device_user(
                        biometric_user_id=pin,
                        name=kv.get("Name") or pin,
                        card_number=kv.get("Card") or False,
                        privilege=kv.get("Pri", "0"),
                        password=kv.get("Passwd", ""),
                    )
            elif line.startswith("FP "):
                kv = self._parse_kv_line(line[3:].strip())
                pin = kv.get("PIN")
                fid = kv.get("FID", "0")
                tmp = kv.get("TMP")
                valid = kv.get("Valid", "1")
                if pin and tmp:
                    device._upsert_fingerprint_template(
                        biometric_user_id=pin,
                        fid=int(fid) if fid.isdigit() else 0,
                        template_data=tmp,
                        valid=int(valid) if valid.isdigit() else 1,
                    )
            elif line.startswith("FACE "):
                kv = self._parse_kv_line(line[5:].strip())
                pin = kv.get("PIN")
                fid = kv.get("FID", "0")
                tmp = kv.get("TMP")
                size = kv.get("Size", "0")
                valid = kv.get("Valid", "1")
                if pin and tmp:
                    device._upsert_face_template(
                        biometric_user_id=pin,
                        fid=int(fid) if fid.isdigit() else 0,
                        template_data=tmp,
                        size=int(size) if size.isdigit() else 0,
                        valid=int(valid) if valid.isdigit() else 1,
                    )
            elif line.startswith("BIODATA "):
                kv = self._parse_kv_line(line[8:].strip())
                pin = kv.get("Pin") or kv.get("PIN")
                no = kv.get("No") or kv.get("Index") or "0"
                bio_type = kv.get("Type", "1")
                tmp = kv.get("Tmp") or kv.get("TMP")
                valid = kv.get("Valid", "1")
                if pin and tmp:
                    if bio_type in ("1", "2"):
                        device._upsert_fingerprint_template(
                            biometric_user_id=pin,
                            fid=int(no) if no.isdigit() else 0,
                            template_data=tmp,
                            valid=int(valid) if valid.isdigit() else 1,
                        )
                    else:
                        device._upsert_face_template(
                            biometric_user_id=pin,
                            fid=int(no) if no.isdigit() else 0,
                            template_data=tmp,
                            valid=int(valid) if valid.isdigit() else 1,
                        )
