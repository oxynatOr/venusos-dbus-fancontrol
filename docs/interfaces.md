---
title: Status for other programs
nav_order: 5
---

# Status for other programs

[← Home](index.md)

`/run/ventus/status.json`, rewritten on every cycle (shortened):

```json
{"version": "0.1.0", "time": 1766221234, "mode": "curve", "source": "ui",
 "requested_mode": "curve", "on": true, "boost_remaining_s": 0, "quiet_active": false,
 "cpu_temp_c": 52.1, "percent": 48.4, "duty_ns": 19360, "period_ns": 40000,
 "rpm": 2650, "fan_ok": true, "settings": {"curve": [[40, 20], [50, 40]], "...": "..."}}
```

`mode` is what actually applies right now: `curve`, `pid`, `fixed`, `boost`, `quiet`, `off`, `emergency` or `fail`. `source` tells where the setpoint comes from: `ui` for Venus OS, `conf` for the configuration. `settings` are the effective settings.

External setpoints are accepted by the service via `/run/ventus/control.json`. This is normally written by `ventus-dbus`:

```json
{"mode": "pid", "percent": 60, "on": true, "boost_until": 0,
 "settings": {"pid_target_c": 48, "quiet_enabled": true}}
```

`mode` is also accepted as `auto`/`manual` (old names). Invalid entries in `settings` are ignored individually by the service and a warning is written to the log.
