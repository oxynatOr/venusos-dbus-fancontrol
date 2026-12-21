<h1 align="center">🌬️ Ventus</h1>

<p align="center">
  <b>Quiet, smart PWM fan control for Victron Venus OS on the Raspberry Pi 4</b><br>
  Temperature curve or PID control · boost · quiet hours · tacho feedback · full control from the Venus OS GUI
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <img alt="Version 0.1.0" src="https://img.shields.io/badge/version-0.1.0-blue">
  <img alt="Venus OS" src="https://img.shields.io/badge/Venus%20OS-Raspberry%20Pi%204-orange">
  <img alt="Python 3, stdlib only" src="https://img.shields.io/badge/python-3%20(stdlib%20only)-yellow">
</p>

> Repository: [`venusos-dbus-fancontrol`](https://github.com/oxynatOr/venusos-dbus-fancontrol) · Project name: **Ventus** (Latin for "wind") · 📖 [Documentation site](https://oxynator.github.io/venusos-dbus-fancontrol/)

## Highlights

- 🔇 **Silent by design:** hardware PWM at 25 kHz on GPIO18, no audible whine. Developed and measured with the Noctua **NF-A4x10 5V PWM**; other 4-pin 5 V PWM fans should work in principle but are untested.
- 🌡️ **Three modes:** temperature *curve* (with hysteresis), *PID* controller holding a target temperature, or a *static* value.
- 🌙 **Quiet hours, boost and protection:** cap the speed at night, give the fan 100 % for a while, and a hard emergency limit that always wins.
- ⚙️ **Native in Venus OS:** shows up as a switch device (`com.victronenergy.switch.ventus`) with cards in the new GUI, a page in the classic GUI and a gui-v2 plugin.
- 🔌 **Open interfaces:** D-Bus paths (`/Fan/Percent`, `/Fan/Rpm`, …) for Node-RED, MQTT and VRM, plus a JSON status file for scripts.
- 🛡️ **Fail-safe:** if the CPU temperature cannot be read, the fan runs at 100 %; if the control service crashes, the PWM output simply stays at its last value.
- 📦 **Installs like a Victron add-on:** SetupHelper package that survives Venus OS updates, or a plain shell installer.

## Contents

[How it works](#how-it-works) · [Wiring](#wiring) · [Documentation](#documentation) · [Credits](#credits) · [License](#license)

## Quick start

1. **Wire** the fan: PWM → GPIO18 (pin 12), tacho → GPIO17 (pin 11) with a 1 kΩ pull-up to **3.3 V**, see [Wiring](#wiring).
2. **Install** the package (SetupHelper must be installed first). Download `Ventus-v0.1.0.tar.gz` from the [Releases page](https://github.com/oxynatOr/venusos-dbus-fancontrol/releases), then:
   ```
   scp Ventus-v0.1.0.tar.gz root@<venus-ip>:/data/
   ssh root@<venus-ip> "tar -xzf /data/Ventus-v0.1.0.tar.gz -C /data && rm /data/Ventus-v0.1.0.tar.gz"
   ssh -t root@<venus-ip> /data/Ventus/setup
   ```
   Choose `i`, then reboot (or install it in *Settings → PackageManager*). No SetupHelper? See [Manual installation](docs/installation.md#b-manually-with-installsh-without-setuphelper).
3. **Check:** `sh /data/Ventus/check.sh`, then open the **Fan** card in the Venus OS Switch pane.

> **Status:** version 0.1.0, tested on a Raspberry Pi 4 with Venus OS (kernel 5.10) and in containers. The gui-v2 plugin has not been viewed on a device yet. Use at your own risk; the MIT license applies.

## How it works

The Venus OS kernel has no `pwm-fan` fan driver, but it does have the PWM driver `pwm-bcm2835`. Therefore there are three parts:

1. **Overlay `ventus-pwm`**: enables the hardware PWM on GPIO18 (→ `/sys/class/pwm/pwmchip0/pwm0`) and sets the pull-up on the tacho pin GPIO17.
2. **Service `ventus-fand`**: Python 3, standard library only. It controls the fan via sysfs by CPU temperature at 25 kHz and measures the speed by GPIO interrupt. It runs as a daemontools service like the Victron services.
3. **Service `ventus-dbus`**: shows the fan in Venus OS as a switch device and makes it controllable there (see [Display and control](docs/venus-os-gui.md)). It does not control anything itself. If it fails, `ventus-fand` keeps controlling with the last setpoint.

```
 Venus OS GUI ──D-Bus──> ventus-dbus ──control.json──> ventus-fand ──sysfs──> PWM GPIO18
              <────────                <──status.json───             <──GPIO17── tacho
```

## Wiring

| Noctua wire | Function | Raspberry Pi 4 |
|---|---|---|
| Black | GND | Pin 6 (GND) |
| Yellow | +5 V | Pin 4 (5 V) |
| **Blue** | PWM input | **Pin 12 = GPIO18**, direct, without a resistor |
| **Green** | Tacho (open collector) | **Pin 11 = GPIO17**, with 1 kΩ to **3.3 V** (pin 1) |

> ⚠️ **Never pull the tacho up to 5 V.** The GPIOs only tolerate 3.3 V.
>
> **Pull-up value:** the tacho output may sink at most 5 mA (Noctua specification), so the resistor must be at least 3.3 V / 5 mA = 660 Ω. 1 kΩ (about 3.3 mA) is the value used and measured here; other values are untested.
>
> ⚠️ Some guides say "PWM = green, tacho = blue". On the Noctua it is the other way round: **blue = PWM, green = tacho**. Please check at the cable.

Measured on this Pi: 0 % → standstill, 20 % → about 700 rpm, 50 % → about 2500 rpm, 100 % → about 4800 rpm.

## Documentation

| Topic | What is in it |
|---|---|
| [Display and control in Venus OS](docs/venus-os-gui.md) | the three user interfaces (new GUI, gui-v2 plugin, classic GUI), operation, how the pages are hooked in |
| [Configuration and control modes](docs/configuration.md) | Curve, PID and Static, boost, quiet hours, protection, all settings in `ventus.conf` |
| [Installation](docs/installation.md) | SetupHelper package, manual installation, update and removal |
| [Status for other programs](docs/interfaces.md) | D-Bus paths, `status.json` and `control.json` for Node-RED, MQTT, scripts |
| [Development](docs/development.md) | repository layout, build and test setup (Docker), plugin compiler |

## Credits

Ventus stands on the shoulders of others:

- **[Victron Energy](https://github.com/victronenergy)**: Venus OS, the D-Bus switch service model, [`velib_python`](https://github.com/victronenergy/velib_python) (used at runtime from the Venus OS image) and [gui-v2](https://github.com/victronenergy/gui-v2) with its plugin compiler.
- **[kwindrem / SetupHelper](https://github.com/kwindrem/SetupHelper)**: the package mechanism that makes Ventus survive Venus OS updates.
- **[Noctua](https://noctua.at/en/support/faqs/microcontroller-guide-pwm-setup-and-rpm-monitoring)**: the PWM and tacho behaviour of the NF-A4x10 follows Noctua's microcontroller guide.
- **[Raspberry Pi](https://github.com/raspberrypi/firmware)**: the Pi 4 base device tree used to test the overlays, and the `pwm-bcm2835` driver.
- **[DriftKingTW / Raspberry-Pi-PWM-Fan-Control](https://github.com/DriftKingTW/Raspberry-Pi-PWM-Fan-Control)**: helped with getting PWM fan control on the Raspberry Pi going.
- Other open-source Raspberry Pi fan projects for inspiration, for example [PiFan](https://github.com/Nadahar/PiFan) and [raspberry-pi-pwm-fan-control](https://github.com/tedsluis/raspberry-pi-pwm-fan-control).
- Written with the help of [Claude](https://claude.com/claude-code) (Anthropic), which is also credited as co-author in the commit history.

*Ventus is an independent community project and is not affiliated with or endorsed by Victron Energy, Noctua or the Raspberry Pi Foundation. Victron, Venus OS, Noctua and Raspberry Pi are trademarks of their respective owners.*

## License

MIT, see [LICENSE](LICENSE).
