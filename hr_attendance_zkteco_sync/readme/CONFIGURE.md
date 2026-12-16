To configure biometric devices in Odoo, you need **Attendance Administrator** (`hr_attendance.group_hr_attendance_manager`) permissions.

## Direct TCP/IP Device Configuration

1. Go to *Attendances > Biometric Device Config* and click *New*.
2. Enter the **Name**, **Device IP**, **Port** (default `4370`), and **Timezone**.
3. If a communication key is set on the terminal, enable **Is Password Set** and enter the **Communication Password**.
4. Select how punches are handled in **Used For**:
   - **Both**: Single terminal used for both Check-In and Check-Out (alternating sequence or **Status Code Based**).
   - **Check-In**: Dedicated Check-In terminal.
   - **Check-Out**: Dedicated Check-Out terminal.
5. Click **Test Connection** to verify connectivity with the device.

## Cloud / ADMS Device Configuration

1. Go to *Attendances > Biometric Device Config* and enable **ADMS**.
2. Enter the **Serial Number** of the biometric terminal and configure the parameters under the **Adms Settings** tab (*Delay*, *Error Delay*, *Real Time*, *Trans Interval*).
3. On the physical ZKTeco / eSSL terminal, navigate to *Comm > Cloud Server Settings* and set the **Server Address** and **Server Port** to point to your Odoo instance.
4. Once the terminal sends its heartbeat to `/iclock/cdata`, the device status automatically switches to **Connected**.

## Attendance Calculation Mode

Go to *Attendances > Configuration* under **Biometric Attendance Settings**:
- **Minimal Attendance**: Calculate a single attendance record per employee per day using the earliest punch as Check-In and the latest punch as Check-Out.
- **Auto Process Biometric Logs**: Automatically generate `hr.attendance` records when biometric logs are downloaded or received via ADMS.

