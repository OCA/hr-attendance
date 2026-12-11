To use this module, follow the steps below:

- **To update a single contract:**
    1. Go to **Employees** > **Employees**
    2. Select an employee
    3. Click the **In Contract Since...** button
    4. Click the **⚙️ actions wheel** icon.
    5. Click **Update Overtime**

- **To update multiple contracts at once:**
    1. Go to **Employees** > **Contracts**
    2. Select the contracts you want to update
    3. Click the **⚙️ actions wheel** icon
    4. Click **Update Overtime**

Odoo 19 normally replaces overtime lines when it recalculates hours. This
action deliberately preserves manual corrections and their approval status.
It treats an entered value that differs from the calculated hours as a
correction, including a correction to zero. Automatic hours are recalculated
as usual. For example, if you reduced two calculated hours to one, the
entered value stays at one hour.

Once a numeric correction is preserved, later **Update Overtime** actions
keep it even if an intermediate calculation equals the entered hours.
To return a line to automatic hours, open an attendance's **Overtime Details**
and select **Use calculated hours**. This also works when the two amounts
are currently equal. It keeps the line's approval or refusal status.
Explicitly saving the calculated amount as the entered hours also clears
the numeric correction.

The action also keeps a refusal when the entered hours equal the calculated
hours. A refusal alone does not freeze the hours, which Odoo continues to
calculate from the attendance and rules. An approval without an hours
correction follows Odoo's normal recalculation. Odoo does not record whether
an approval came from a manager or an earlier automatic approval setting.

Each correction or decision must match exactly one line for the same employee,
day, check-in, check-out and overtime rules. Weekly rules can also affect days
outside the selected version. If a match is missing or ambiguous, the whole
update is cancelled. Review the attendance and rules before trying again.

Existing lines without saved correction information are treated as manual
when their entered and calculated hours differ. An older correction that
already equals the calculation cannot be identified retrospectively.
This protection applies to **Update Overtime**. Ordinary changes to attendance
records retain Odoo's native recalculation behavior.
