# Copyright 2026 Binhex
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from odoo import http
from odoo.exceptions import UserError
from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon
from odoo.addons.hr_attendance.controllers.main import HrAttendance as CoreHrAttendance
from odoo.addons.hr_attendance_work_location.controllers.main import (
    HrAttendance as WorkLocationHrAttendance,
)

_TOKEN = "wl-controller-token"


@contextmanager
def _http_request(env, cookies=None):
    fake = SimpleNamespace(
        env=env,
        params={},
        httprequest=SimpleNamespace(
            cookies=cookies or {}, user_agent=SimpleNamespace(browser="test")
        ),
        geoip=SimpleNamespace(
            city=SimpleNamespace(name="TestCity"),
            country=SimpleNamespace(name="TestCountry"),
            continent=SimpleNamespace(name="TestContinent"),
            location=SimpleNamespace(latitude=0.0, longitude=0.0),
            ip="127.0.0.1",
        ),
    )
    http._request_stack.push(fake)
    try:
        yield fake
    finally:
        http._request_stack.pop()


class _Sibling(CoreHrAttendance):
    """A sibling override that owns ``sibling_flag``."""

    seen = None

    def manual_selection_with_geolocation(
        self,
        token,
        employee_id,
        pin_code,
        latitude=False,
        longitude=False,
        sibling_flag=False,
        work_location_id=False,
    ):
        _Sibling.seen = sibling_flag
        call = {"work_location_id": work_location_id} if work_location_id else {}
        return super().manual_selection_with_geolocation(
            token, employee_id, pin_code, latitude=latitude, longitude=longitude, **call
        )


# Keep the stub out of the routing map.
_Sibling.__module__ = "hr_attendance_work_location_test_stub"


class TestWorkLocationController(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write(
            {
                "attendance_kiosk_key": _TOKEN,
                "work_location_mode": "manual",
                "work_location_required": False,
                "attendance_kiosk_use_pin": False,
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "WL Employee",
                "company_id": cls.company.id,
                "barcode": "WLCTRL01",
                "user_id": cls.env.user.id,
            }
        )
        address = cls.env["res.partner"].create({"name": "WL Address"})
        cls.location = cls.env["hr.work.location"].create(
            {
                "name": "WL Office",
                "company_id": cls.company.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )
        cls.excluded = cls.env["hr.work.location"].create(
            {
                "name": "WL Excluded",
                "company_id": cls.company.id,
                "address_id": address.id,
                "location_type": "other",
                "exclude_from_attendance": True,
            }
        )

    def test_manual_selection_records_the_location(self):
        with _http_request(self.env):
            response = WorkLocationHrAttendance().manual_selection_with_geolocation(
                _TOKEN, self.employee.id, False, work_location_id=self.location.id
            )
        self.assertEqual(response["employee_name"], self.employee.name)
        self.assertEqual(
            self.employee.sudo().last_attendance_id.in_work_location_id, self.location
        )

    def test_badge_records_the_location(self):
        with _http_request(self.env):
            response = WorkLocationHrAttendance().scan_barcode(
                _TOKEN, "WLCTRL01", work_location_id=self.location.id
            )
        self.assertEqual(response["employee_name"], self.employee.name)
        self.assertEqual(
            self.employee.sudo().last_attendance_id.in_work_location_id, self.location
        )

    def test_requirement_only_applies_to_manual_mode(self):
        self.company.work_location_required = True
        try:
            with _http_request(self.env):
                manual = WorkLocationHrAttendance().manual_selection_with_geolocation(
                    _TOKEN, self.employee.id, False
                )
                badge = WorkLocationHrAttendance().scan_barcode(_TOKEN, "WLCTRL01")
            self.company.work_location_mode = "automatic"
            with _http_request(self.env):
                automatic = (
                    WorkLocationHrAttendance().manual_selection_with_geolocation(
                        _TOKEN, self.employee.id, False
                    )
                )
        finally:
            self.company.write(
                {"work_location_mode": "manual", "work_location_required": False}
            )
        self.assertEqual(manual["error"], "work_location_required")
        self.assertEqual(badge["error"], "work_location_required")
        self.assertNotIn("error", automatic)

    def test_unavailable_location_is_rejected(self):
        other = self.env["res.company"].create({"name": "WL Other"})
        address = self.env["res.partner"].create({"name": "WL Other Address"})
        foreign = self.env["hr.work.location"].create(
            {
                "name": "WL Foreign",
                "company_id": other.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )
        for location_id in (self.excluded.id, foreign.id, self.location.id + 1_000_000):
            with _http_request(self.env):
                response = WorkLocationHrAttendance().scan_barcode(
                    _TOKEN, "WLCTRL01", work_location_id=location_id
                )
            self.assertEqual(response["error"], "invalid_work_location")

    @mute_logger("odoo.http")
    def test_systray_raises_when_the_location_is_required(self):
        self.company.work_location_required = True
        try:
            with patch.object(
                CoreHrAttendance, "systray_attendance", autospec=True
            ) as core_method:
                with _http_request(self.env):
                    with self.assertRaises(UserError):
                        WorkLocationHrAttendance().systray_attendance()
            core_method.assert_not_called()
        finally:
            self.company.work_location_required = False

    @mute_logger("odoo.http")
    def test_systray_uses_the_active_company_employee(self):
        active = self.env["res.company"].create(
            {
                "name": "WL Active",
                "work_location_mode": "manual",
                "work_location_required": True,
            }
        )
        self.env["hr.employee"].create(
            {
                "name": "WL Active Employee",
                "company_id": active.id,
                "user_id": self.env.user.id,
            }
        )
        with patch.object(
            CoreHrAttendance, "systray_attendance", autospec=True
        ) as core_method:
            with _http_request(self.env, cookies={"cids": str(active.id)}):
                with self.assertRaises(UserError):
                    WorkLocationHrAttendance().systray_attendance()
        core_method.assert_not_called()

    def test_sibling_override_still_runs(self):
        _Sibling.seen = None
        controller = type("Merged", (WorkLocationHrAttendance, _Sibling), {})
        controller.__module__ = "hr_attendance_work_location_test_stub"
        with _http_request(self.env):
            controller().manual_selection_with_geolocation(
                _TOKEN,
                self.employee.id,
                False,
                sibling_flag="kept",
                work_location_id=self.location.id,
            )
        self.assertEqual(_Sibling.seen, "kept")
        self.assertEqual(
            self.employee.sudo().last_attendance_id.in_work_location_id, self.location
        )
