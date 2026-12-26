# Copyright 2026 Jan-Marten Veddeler
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
{
    "name": "HR Attendance Daily Rest",
    "summary": "Find attendances without the minimum daily rest before them",
    "version": "18.0.1.0.0",
    "category": "Human Resources/Attendances",
    "website": "https://github.com/OCA/hr-attendance",
    "author": "Jan-Marten Veddeler, Odoo Community Association (OCA)",
    "maintainers": ["smaddlsoft"],
    "license": "AGPL-3",
    "depends": ["hr_attendance"],
    "data": [
        "views/hr_attendance_views.xml",
        "views/res_config_settings_views.xml",
    ],
}
