# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

from odoo.addons.base.tests.common import BaseCommon


class TestZktecoSyncCommon(BaseCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.biometric_minimal_attendance = False
        cls.company.biometric_auto_sync_attendance = False

        cls.calendar = cls.env["resource.calendar"].create(
            {
                "name": "Standard 40h Schedule",
                "tz": "UTC",
                "attendance_ids": [
                    (
                        0,
                        0,
                        {
                            "name": "Morning",
                            "dayofweek": str(day),
                            "hour_from": 8.0,
                            "hour_to": 12.0,
                            "day_period": "morning",
                        },
                    )
                    for day in range(5)
                ]
                + [
                    (
                        0,
                        0,
                        {
                            "name": "Afternoon",
                            "dayofweek": str(day),
                            "hour_from": 13.0,
                            "hour_to": 17.0,
                            "day_period": "afternoon",
                        },
                    )
                    for day in range(5)
                ],
            }
        )

        cls.employee_1 = cls.env["hr.employee"].create(
            {
                "name": "Employee Biometric One",
                "company_id": cls.company.id,
                "resource_calendar_id": cls.calendar.id,
                "barcode": "10001",
            }
        )
        cls.employee_2 = cls.env["hr.employee"].create(
            {
                "name": "Employee Biometric Two",
                "company_id": cls.company.id,
                "resource_calendar_id": cls.calendar.id,
                "barcode": "10002",
            }
        )

        cls.device_tcp = cls.env["zkteco.device"].create(
            {
                "name": "ZKTeco F18 Entrance",
                "is_adms": False,
                "ip_address": "192.168.1.201",
                "port": 4370,
                "tz": "UTC",
                "usage_type": "both",
                "company_id": cls.company.id,
            }
        )
        cls.device_adms = cls.env["zkteco.device"].create(
            {
                "name": "ZKTeco SpeedFace ADMS",
                "is_adms": True,
                "serial_number": "ZKTECO_SN_001",
                "tz": "UTC",
                "usage_type": "both",
                "company_id": cls.company.id,
            }
        )

        cls.env["hr.employee.biometric.line"].create(
            [
                {
                    "employee_id": cls.employee_1.id,
                    "device_id": cls.device_tcp.id,
                    "biometric_user_id": "101",
                },
                {
                    "employee_id": cls.employee_1.id,
                    "device_id": cls.device_adms.id,
                    "biometric_user_id": "101",
                },
                {
                    "employee_id": cls.employee_2.id,
                    "device_id": cls.device_adms.id,
                    "biometric_user_id": "102",
                },
            ]
        )
