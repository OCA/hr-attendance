# Copyright 2026 Binhex
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

import math

from psycopg2 import IntegrityError

from odoo.tools import mute_logger

from odoo.addons.base.tests.common import BaseCommon

_LAT = 41.38694
_LON = 2.16992
_METERS_PER_DEGREE = 111_320.0


class TestHrAttendanceWorkLocation(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee = cls.env["hr.employee"].create({"name": "WL Employee"})
        address = cls.env["res.partner"].create(
            {
                "name": "WL Office Address",
                "partner_latitude": _LAT,
                "partner_longitude": _LON,
            }
        )
        cls.location = cls.env["hr.work.location"].create(
            {
                "name": "WL Office",
                "company_id": cls.env.company.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )

    def _attendance(self, **extra):
        vals = {
            "employee_id": self.employee.id,
            "check_in": "2026-03-26 08:00:00",
        }
        vals.update(extra)
        return self.env["hr.attendance"].create(vals)

    def test_check_in_and_check_out_resolve_the_location(self):
        attendance = self._attendance(
            in_latitude=_LAT,
            in_longitude=_LON,
            check_out="2026-03-26 17:00:00",
            out_latitude=_LAT,
            out_longitude=_LON,
        )
        self.assertEqual(attendance.in_work_location_id, self.location)
        self.assertEqual(attendance.out_work_location_id, self.location)

    def test_no_coordinates_leave_the_fields_empty(self):
        attendance = self._attendance()
        self.assertFalse(attendance.in_work_location_id)
        self.assertFalse(attendance.out_work_location_id)

    def test_coordinates_outside_the_tolerance_do_not_match(self):
        attendance = self._attendance(in_latitude=_LAT + 0.05, in_longitude=_LON + 0.05)
        self.assertFalse(attendance.in_work_location_id)

    def test_the_closest_location_wins(self):
        address = self.env["res.partner"].create(
            {
                "name": "WL Near Address",
                "partner_latitude": _LAT + 0.0004,
                "partner_longitude": _LON + 0.0004,
            }
        )
        self.env["hr.work.location"].create(
            {
                "name": "WL Near",
                "company_id": self.env.company.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )
        attendance = self._attendance(in_latitude=_LAT, in_longitude=_LON)
        self.assertEqual(attendance.in_work_location_id, self.location)

    def test_longitude_distance_is_measured_in_meters(self):
        offset = 40.0 / (_METERS_PER_DEGREE * math.cos(math.radians(_LAT)))
        address = self.env["res.partner"].create(
            {
                "name": "WL East Address",
                "partner_latitude": _LAT,
                "partner_longitude": _LON + offset,
            }
        )
        east = self.env["hr.work.location"].create(
            {
                "name": "WL East",
                "company_id": self.env.company.id,
                "address_id": address.id,
                "location_type": "office",
            }
        )
        finder = self.env["hr.attendance"]._find_work_location_by_coords
        self.assertEqual(finder(east, _LAT, _LON, 50.0), east.id)
        self.assertFalse(finder(east, _LAT, _LON, 30.0))

    def test_excluded_location_is_not_matched(self):
        self.location.exclude_from_attendance = True
        try:
            attendance = self._attendance(in_latitude=_LAT, in_longitude=_LON)
            self.assertFalse(attendance.in_work_location_id)
        finally:
            self.location.exclude_from_attendance = False

    def test_manual_mode_does_not_assign_from_gps(self):
        self.env.company.work_location_mode = "manual"
        try:
            attendance = self._attendance(in_latitude=_LAT, in_longitude=_LON)
            self.assertFalse(attendance.in_work_location_id)
        finally:
            self.env.company.work_location_mode = "automatic"

    def test_manual_selection_is_preserved(self):
        attendance = self._attendance(in_work_location_id=self.location.id)
        attendance.write({"in_latitude": _LAT + 0.05, "in_longitude": _LON + 0.05})
        self.assertEqual(attendance.in_work_location_id, self.location)

    def test_zero_tolerance_disables_matching(self):
        self.env.company.geo_tolerance_meters = 0.0
        try:
            attendance = self._attendance(in_latitude=_LAT, in_longitude=_LON)
            self.assertFalse(attendance.in_work_location_id)
        finally:
            self.env.company.geo_tolerance_meters = 111.0

    @mute_logger("odoo.sql_db")
    def test_sql_constraint_rejects_a_negative_tolerance(self):
        with self.assertRaises(IntegrityError):
            self.env.company.geo_tolerance_meters = -1.0
            self.env.company.flush_recordset()
