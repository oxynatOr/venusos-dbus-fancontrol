---
title: Home
nav_order: 1
permalink: /
---

# Ventus
{: .fs-9 }

Quiet, smart PWM fan control for Victron Venus OS on the Raspberry Pi 4.
{: .fs-6 .fw-300 }

[Get started](installation.md){: .btn .btn-primary .fs-5 .mb-4 .mb-md-0 .mr-2 }
[View on GitHub](https://github.com/oxynatOr/venusos-dbus-fancontrol){: .btn .fs-5 .mb-4 .mb-md-0 }

---

Temperature curve or PID control, boost, quiet hours, tacho feedback and full control from the Venus OS GUI. Developed and measured with the Noctua NF-A4x10 5V PWM; the project is MIT licensed.

| Topic | What is in it |
|---|---|
| [Installation](installation.md) | SetupHelper package, manual installation, update and removal |
| [Display and control in Venus OS](venus-os-gui.md) | the three user interfaces and how to operate them |
| [Configuration and control modes](configuration.md) | Curve, PID and Static, boost, quiet hours, protection |
| [Status for other programs](interfaces.md) | D-Bus paths, `status.json`, `control.json` |
| [Development](development.md) | layout, build and test setup |

The wiring diagram, safety notes and credits are in the [README](https://github.com/oxynatOr/venusos-dbus-fancontrol#wiring).
