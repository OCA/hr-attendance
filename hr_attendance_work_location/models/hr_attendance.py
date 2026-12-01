# Copyright 2026 Binhex
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

import math

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

# 1 degree of latitude ≈ 111,320 meters (varies slightly with latitude)
_METERS_PER_DEGREE = 111_320.0


class HrAttendance(models.Model):
    _inherit = "hr.attendance"

    company_id = fields.Many2one(
        "res.company",
        related="employee_id.company_id",
        store=True,
        depends=["employee_id"],
    )

    in_work_location_id = fields.Many2one(
        "hr.work.location",
        string="Check-in Work Location",
        help="Work location at check-in time",
        compute="_compute_work_locations",
        store=True,
        readonly=False,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )

    out_work_location_id = fields.Many2one(
        "hr.work.location",
        string="Check-out Work Location",
        help="Work location at check-out time",
        compute="_compute_work_locations",
        store=True,
        readonly=False,
        domain="[('company_id', '=', company_id)]",
        tracking=True,
    )

    @api.constrains("employee_id", "in_work_location_id", "out_work_location_id")
    def _check_work_locations(self):
        for attendance in self:
            if (
                attendance.in_work_location_id
                and attendance.in_work_location_id.company_id != attendance.company_id
            ):
                raise ValidationError(
                    _(
                        "Check-in work location must belong to the same company "
                        "as the employee."
                    )
                )
            if (
                attendance.out_work_location_id
                and attendance.out_work_location_id.company_id != attendance.company_id
            ):
                raise ValidationError(
                    _(
                        "Check-out work location must belong to the same company "
                        "as the employee."
                    )
                )

    def _find_work_location_by_coords(
        self, work_locations, latitude, longitude, tolerance_meters
    ):
        """Return the id of the closest location within *tolerance_meters*.

        Distances use the equirectangular approximation, in meters:
        ``d² = (Δlat · M)² + (Δlon · M · cos(lat))²``.
        """
        if not tolerance_meters:
            return False
        cos_lat = math.cos(math.radians(latitude))
        closest, closest_distance = False, None
        for location in work_locations:
            address = location.address_id
            dlat = (address.partner_latitude - latitude) * _METERS_PER_DEGREE
            dlon = (
                (address.partner_longitude - longitude) * _METERS_PER_DEGREE * cos_lat
            )
            distance = math.hypot(dlat, dlon)
            if distance > tolerance_meters:
                continue
            if closest_distance is None or distance < closest_distance:
                closest, closest_distance = location, distance
        return closest.id if closest else False

    @api.depends("in_latitude", "in_longitude", "out_latitude", "out_longitude")
    def _compute_work_locations(self):
        available_work_locations = self.env["hr.work.location"].search(
            [("exclude_from_attendance", "=", False)]
        )
        for attendance in self:
            company = attendance.company_id
            if (
                company.work_location_mode != "automatic"
                or not company.geo_tolerance_meters
            ):
                continue
            company_work_locations = available_work_locations.filtered(
                lambda loc, att=attendance: loc.company_id == att.company_id
            )
            tolerance_meters = company.geo_tolerance_meters
            if (
                not attendance.in_work_location_id
                and attendance.in_latitude
                and attendance.in_longitude
            ):
                attendance.in_work_location_id = self._find_work_location_by_coords(
                    company_work_locations,
                    attendance.in_latitude,
                    attendance.in_longitude,
                    tolerance_meters,
                )
            if (
                attendance.check_out
                and not attendance.out_work_location_id
                and attendance.out_latitude
                and attendance.out_longitude
            ):
                attendance.out_work_location_id = self._find_work_location_by_coords(
                    company_work_locations,
                    attendance.out_latitude,
                    attendance.out_longitude,
                    tolerance_meters,
                )
