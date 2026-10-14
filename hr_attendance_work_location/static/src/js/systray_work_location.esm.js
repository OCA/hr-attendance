/** @odoo-module **/
// Copyright 2026 Binhex
// License AGPL-3 - See http://www.gnu.org/licenses/agpl-3.0.html

import {ActivityMenu} from "@hr_attendance/components/attendance_menu/attendance_menu";
import {patch} from "@web/core/utils/patch";
import {useService} from "@web/core/utils/hooks";
import {useState} from "@odoo/owl";

// Selected location for the NEXT punch: module state survives the dropdown.
let selectedWorkLocationId = false;

patch(ActivityMenu.prototype, {
    setup() {
        super.setup();
        const rpc = this.rpc;
        this.rpc = (route, params = {}, settings = {}) => {
            const callParams =
                route === "/hr_attendance/systray_check_in_out" &&
                selectedWorkLocationId
                    ? {...params, work_location_id: selectedWorkLocationId}
                    : params;
            return rpc(route, callParams, settings);
        };
        this.orm = useService("orm");
        this.company = useService("company");
        this.wlState = useState({
            mode: "automatic",
            locations: [],
            selectedId: false,
            defaultId: false,
        });
        this._loadWorkLocations();
    },

    async _loadWorkLocations() {
        const companyId = this.company.currentCompany.id;
        const [companyData] = await this.orm.read(
            "res.company",
            [companyId],
            ["work_location_mode", "manual_work_location_id"]
        );
        if (companyData) {
            this.wlState.mode = companyData.work_location_mode;
            this.wlState.defaultId = companyData.manual_work_location_id
                ? companyData.manual_work_location_id[0]
                : false;
            this.wlState.selectedId = this.wlState.defaultId;
        }
        if (this.wlState.mode === "manual") {
            this.wlState.locations = await this.orm.searchRead(
                "hr.work.location",
                [
                    ["company_id", "=", companyId],
                    ["exclude_from_attendance", "=", false],
                ],
                ["id", "name"]
            );
        }
        this._syncSelectedWorkLocation();
    },

    _syncSelectedWorkLocation() {
        // Only manual mode sends a location; a default in automatic mode would
        // land before GPS and never be overwritten.
        selectedWorkLocationId =
            this.wlState.mode === "manual" ? this.wlState.selectedId : false;
    },

    async searchReadEmployee() {
        await super.searchReadEmployee(...arguments);
        if (!this.wlState) {
            return;
        }
        if (
            this.state.checkedIn &&
            this.employee &&
            this.employee.in_work_location_id
        ) {
            this.wlState.selectedId = this.employee.in_work_location_id;
        } else if (!this.state.checkedIn) {
            this.wlState.selectedId = this.wlState.defaultId || false;
        }
        this._syncSelectedWorkLocation();
    },

    onWorkLocationChange(ev) {
        this.wlState.selectedId = ev.target.value
            ? parseInt(ev.target.value, 10)
            : false;
        this._syncSelectedWorkLocation();
    },
});
