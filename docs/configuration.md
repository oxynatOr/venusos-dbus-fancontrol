---
title: Configuration
nav_order: 4
---

# Configuration and control modes

[← Home](index.md)

Base values are in `ventus.conf` (package: `/data/setupOptions/Ventus/`, manual: `/data/ventus/`); changes made in the GUI take precedence. Modes:

| Mode | Behaviour | Settings |
|---|---|---|
| `curve` (Curve) | characteristic curve CPU temperature → power, linear in between | `curve`, `hysteresis_c` |
| `pid` | PID controller holds `pid_target_c`; bumpless start from the current value, anti-windup | `pid_target_c`, `pid_kp`, `pid_ki`, `pid_kd`, `pid_min_percent`, `pid_max_percent` |
| `fixed` (Static) | fixed value | `fixed_percent` |

On top of these: **off** (0 %) and **boost** (100 % for `boost_minutes`) override the mode. **Quiet hours** (`quiet_enabled`, `quiet_start_h`–`quiet_end_h`, at most `quiet_max_percent`) cap Curve and PID only, not Static and Boost. **Emergency** from `emergency_c` is applied last and overrides everything: 100 %.

The mode and static value from `ventus.conf` apply until something is changed in the Venus OS GUI; after that the GUI values (stored in `ui-state.json`) win.

Default curve:

| CPU | 40 °C | 50 °C | 55 °C | 60 °C | 65 °C |
|---|---|---|---|---|---|
| PWM | 20 % | 40 % | 60 % | 80 % | 100 % |

- **Hysteresis 3 °C** (Curve only): when the temperature rises, the service ramps up immediately. When it falls, it only ramps down after 3 °C.
- **PID start values** (Kp 5, Ki 0.1, Kd 0, target 50 °C): Kp in % per kelvin of deviation, Ki removes a remaining deviation, Kd damps fast changes.
- If the temperature cannot be read, the fan runs at **100 %**.
- **If the service is stopped or crashes**, the PWM stays on. On a regular stop the service sets the fan to `exit_percent` (default 100 %).
- If the tacho shows 0 rpm in 3 measurements in a row, a warning is written to the log.

Apply changes to the conf without a reboot: restart both services, `svc -t /service/Ventus /service/VentusDbus` (package) or `svc -t /service/ventus /service/ventus-dbus` (manual). A plain `svc -h` reloads only the control service, not the display, and does not apply changes to `[pwm]`, `[tach]` and `[paths]`; those need a restart.
