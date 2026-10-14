# Copyright 2026 Binhex
# License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

from odoo import _
from odoo.exceptions import UserError
from odoo.http import request, route
from odoo.tools.func import filter_kwargs

from odoo.addons.hr_attendance.controllers.main import HrAttendance as CoreHrAttendance


class HrAttendance(CoreHrAttendance):
    def _assign_work_location(self, attendance, work_location_id):
        if not work_location_id:
            return
        field = (
            "out_work_location_id" if attendance.check_out else "in_work_location_id"
        )
        attendance[field] = work_location_id

    def _validate_work_location(self, company, work_location_id):
        # Only the manual mode has a selection to require; automatic mode
        # resolves it from GPS after the punch.
        if not work_location_id:
            if (
                company.work_location_mode == "manual"
                and company.work_location_required
            ):
                return {
                    "error": "work_location_required",
                    "message": _("Work location is required."),
                }
            return False
        # A deleted, excluded or foreign location must not be dropped silently
        # after a successful punch.
        location = request.env["hr.work.location"].sudo().browse(work_location_id)
        if (
            not location.exists()
            or location.company_id != company
            or location.exclude_from_attendance
        ):
            return {
                "error": "invalid_work_location",
                "message": _("The selected work location is not available."),
            }
        return False

    @route(
        "/hr_attendance_work_location/attendance_preflight", type="json", auth="public"
    )
    def attendance_preflight(
        self, token, barcode=None, employee_id=None, pin_code=None
    ):
        company = self._get_company(token)
        if not company:
            return {}
        if company.work_location_mode != "manual":
            return {}
        employee = None
        if barcode:
            employee = (
                request.env["hr.employee"]
                .sudo()
                .search(
                    [("barcode", "=", barcode), ("company_id", "=", company.id)],
                    limit=1,
                )
            )
        elif employee_id:
            employee = request.env["hr.employee"].sudo().browse(employee_id)
            if employee.company_id != company:
                employee = None
            elif company.attendance_kiosk_use_pin and employee.pin != pin_code:
                # The kiosk opens the location step after the PIN pad from this
                # answer, so a wrong PIN must get nothing, as on the core route.
                employee = None
        if not employee:
            return {}
        return {
            "employee_id": employee.id,
            "employee_name": employee.name,
            "attendance_state": employee.attendance_state,
            "work_locations": [
                {"id": loc.id, "name": loc.name}
                for loc in request.env["hr.work.location"]
                .sudo()
                .search(
                    [
                        ("company_id", "=", company.id),
                        ("exclude_from_attendance", "=", False),
                    ]
                )
            ],
            "work_location_required": company.work_location_required,
            "default_work_location_id": company.manual_work_location_id.id or False,
        }

    @route(
        "/hr_attendance_work_location/kiosk_location_settings",
        type="json",
        auth="public",
    )
    def kiosk_location_settings(self, token):
        company = self._get_company(token)
        if not company:
            return {}
        return {
            "work_location_mode": company.work_location_mode,
            "work_location_required": company.work_location_required,
            "default_work_location_id": company.manual_work_location_id.id or False,
            "work_locations": [
                {"id": loc.id, "name": loc.name}
                for loc in request.env["hr.work.location"]
                .sudo()
                .search(
                    [
                        ("company_id", "=", company.id),
                        ("exclude_from_attendance", "=", False),
                    ]
                )
            ],
        }

    @route("/hr_attendance/manual_selection", type="json", auth="public")
    def manual_selection_with_geolocation(
        self,
        token,
        employee_id,
        pin_code,
        latitude=False,
        longitude=False,
        work_location_id=False,
        **kwargs,
    ):
        # Additive override: consume only our kwarg and delegate the rest, so a
        # sibling module's override still runs whatever the load order.
        company = self._get_company(token)
        if company:
            error = self._validate_work_location(company, work_location_id)
            if error:
                return error
        # Forward the unknown kwargs the next override accepts, nothing else.
        forwarded = filter_kwargs(super().manual_selection_with_geolocation, kwargs)
        response = super().manual_selection_with_geolocation(
            token,
            employee_id,
            pin_code,
            latitude=latitude,
            longitude=longitude,
            **forwarded,
        )
        if work_location_id and response and not response.get("error"):
            employee = request.env["hr.employee"].sudo().browse(employee_id)
            self._assign_work_location(employee.last_attendance_id, work_location_id)
            response = self._get_employee_info_response(employee)
        return response

    @route("/hr_attendance/attendance_barcode_scanned", type="json", auth="public")
    def scan_barcode(self, token, barcode, work_location_id=False, **kwargs):
        # Same additive contract as the manual route, so a kiosk screen can
        # collect the location before the badge punch.
        company = self._get_company(token)
        if company:
            error = self._validate_work_location(company, work_location_id)
            if error:
                return error
        forwarded = filter_kwargs(super().scan_barcode, kwargs)
        response = super().scan_barcode(token, barcode, **forwarded)
        if work_location_id and response and not response.get("error"):
            employee = (
                request.env["hr.employee"]
                .sudo()
                .search(
                    [("barcode", "=", barcode), ("company_id", "=", company.id)],
                    limit=1,
                )
            )
            if employee:
                self._assign_work_location(
                    employee.last_attendance_id, work_location_id
                )
                response = self._get_employee_info_response(employee)
        return response

    @route("/hr_attendance/systray_check_in_out", type="json", auth="user")
    def systray_attendance(
        self, latitude=False, longitude=False, work_location_id=False
    ):
        # The systray client ignores the response, so a refused punch must
        # raise to reach the RPC error dialog.
        employee = request.env.user.with_company(
            self._get_active_company(request)
        ).employee_id
        company = employee.company_id
        error = self._validate_work_location(company, work_location_id)
        if error:
            raise UserError(error["message"])
        response = super().systray_attendance(latitude=latitude, longitude=longitude)
        if work_location_id and response and not response.get("error"):
            self._assign_work_location(employee.last_attendance_id, work_location_id)
            response = self._get_employee_info_response(employee)
        return response

    def _get_employee_info_response(self, employee):
        response = super()._get_employee_info_response(employee)
        if employee.attendance_state == "checked_in":
            attendance = employee.last_attendance_id.sudo()
            if attendance and attendance.in_work_location_id:
                response["in_work_location_id"] = attendance.in_work_location_id.id
                response["in_work_location_name"] = attendance.in_work_location_id.name
        return response

    def _get_user_attendance_data(self, employee):
        response = super()._get_user_attendance_data(employee)
        if employee and employee.attendance_state == "checked_in":
            attendance = employee.last_attendance_id.sudo()
            if attendance and attendance.in_work_location_id:
                response["in_work_location_id"] = attendance.in_work_location_id.id
                response["in_work_location_name"] = attendance.in_work_location_id.name
        return response
