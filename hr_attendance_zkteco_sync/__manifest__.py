# Copyright 2026 Acysos S.L.
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0).

{
    "name": "HR Attendance ZKTeco Synchronization",
    "summary": (
        "Synchronize ZKTeco & eSSL Biometric Attendance Devices "
        "via Direct TCP/IP and Cloud ADMS"
    ),
    "version": "18.0.1.0.0",
    "category": "Human Resources/Attendances",
    "website": "https://github.com/OCA/hr-attendance",
    "author": "Acysos S.L., Odoo Community Association (OCA)",
    "license": "LGPL-3",
    "installable": True,
    "application": False,
    "depends": [
        "base",
        "hr",
        "hr_attendance",
        "mail",
    ],
    "external_dependencies": {
        "python": [
            "pyzk",
        ],
    },
    "data": [
        "security/zkteco_security.xml",
        "security/ir.model.access.csv",
        "data/ir_cron_data.xml",
        "wizards/zkteco_calculate_attendance_wizard_views.xml",
        "wizards/zkteco_enroll_fingerprint_wizard_views.xml",
        "wizards/zkteco_sync_user_device_wizard_views.xml",
        "wizards/zkteco_employee_action_wizard_views.xml",
        "wizards/zkteco_attendance_report_wizard_views.xml",
        "views/zkteco_device_views.xml",
        "views/zkteco_device_user_views.xml",
        "views/zkteco_biometric_template_views.xml",
        "views/zkteco_device_command_views.xml",
        "views/zkteco_attendance_log_views.xml",
        "views/hr_employee_views.xml",
        "views/hr_attendance_views.xml",
        "views/res_config_settings_views.xml",
        "views/zkteco_menus.xml",
    ],
}
