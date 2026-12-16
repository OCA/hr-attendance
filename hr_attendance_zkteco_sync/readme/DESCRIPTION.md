This module integrates **ZKTeco** and **eSSL** biometric attendance terminals with Odoo's standard **HR Attendance** (`hr_attendance`) application.

It supports both:
- **Direct TCP/IP & UDP Connections** (using `pyzk`) for local or VPN-reachable biometric terminals.
- **Cloud / ADMS (iClock Push Protocol)** over HTTP (`/iclock/cdata`, `/iclock/getrequest`, `/iclock/devicecmd`) for dynamic IP setups without requiring port forwarding or static IP addresses.

