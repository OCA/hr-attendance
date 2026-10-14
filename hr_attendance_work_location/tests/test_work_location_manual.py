# Copyright 2026 Binhex
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

import json

from odoo.tests.common import HttpCase, TransactionCase

_TOKEN = "wl-kiosk-token"


class TestKioskEndpoints(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write(
            {
                "attendance_kiosk_key": _TOKEN,
                "work_location_mode": "manual",
                "work_location_required": False,
                "manual_work_location_id": False,
            }
        )
        address = cls.env["res.partner"].create({"name": "WL Kiosk Address"})
        cls.location = cls.env["hr.work.location"].create(
            {
                "name": "WL Kiosk Office",
                "company_id": cls.company.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )
        cls.excluded = cls.env["hr.work.location"].create(
            {
                "name": "WL Kiosk Excluded",
                "company_id": cls.company.id,
                "address_id": address.id,
                "location_type": "other",
                "exclude_from_attendance": True,
            }
        )
        cls.employee = cls.env["hr.employee"].create(
            {
                "name": "WL Kiosk Employee",
                "company_id": cls.company.id,
                "barcode": "WLKIOSK01",
            }
        )

    def _call(self, route, **params):
        response = self.url_open(
            route,
            data=json.dumps(
                {
                    "jsonrpc": "2.0",
                    "method": "call",
                    "params": {"token": _TOKEN, **params},
                }
            ),
            headers={"Content-Type": "application/json"},
        )
        return response.json()["result"]

    def test_preflight_returns_state_and_locations(self):
        result = self._call(
            "/hr_attendance_work_location/attendance_preflight", barcode="WLKIOSK01"
        )
        self.assertEqual(result["attendance_state"], "checked_out")
        location_ids = [loc["id"] for loc in result["work_locations"]]
        self.assertIn(self.location.id, location_ids)
        self.assertNotIn(self.excluded.id, location_ids)

    def test_preflight_checks_the_pin(self):
        self.company.attendance_kiosk_use_pin = True
        self.employee.pin = "4321"
        try:
            wrong = self._call(
                "/hr_attendance_work_location/attendance_preflight",
                employee_id=self.employee.id,
                pin_code="0000",
            )
            right = self._call(
                "/hr_attendance_work_location/attendance_preflight",
                employee_id=self.employee.id,
                pin_code="4321",
            )
        finally:
            self.company.attendance_kiosk_use_pin = False
        self.assertEqual(wrong, {})
        self.assertEqual(right["employee_id"], self.employee.id)

    def test_kiosk_location_settings(self):
        result = self._call("/hr_attendance_work_location/kiosk_location_settings")
        self.assertEqual(result["work_location_mode"], "manual")
        self.assertFalse(result["work_location_required"])
        location_ids = [loc["id"] for loc in result["work_locations"]]
        self.assertNotIn(self.excluded.id, location_ids)


class TestSettingsBridge(TransactionCase):
    def test_settings_propagate_to_the_company(self):
        settings = self.env["res.config.settings"].create(
            {
                "work_location_mode": "manual",
                "work_location_required": True,
                "manual_work_location_id": False,
            }
        )
        settings.execute()
        self.assertEqual(self.env.company.work_location_mode, "manual")
        self.assertTrue(self.env.company.work_location_required)
