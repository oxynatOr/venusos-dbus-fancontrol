# Ventus (Repo: venusos-dbus-fancontrol)

**PWM fan control for Venus OS (Raspberry Pi 4)** – Repository: <https://github.com/oxynatOr/venusos-dbus-fancontrol>

Noctua **NF-A4x10 5V PWM** on a Raspberry Pi 4 running Venus OS (kernel 5.10).

The Venus OS kernel has no `pwm-fan` fan driver, but it does have the PWM driver `pwm-bcm2835`. Therefore there are three parts:

1. **Overlay `ventus-pwm`**: enables the hardware PWM on GPIO18 (→ `/sys/class/pwm/pwmchip0/pwm0`) and sets the pull-up on the tacho pin GPIO17.
2. **Service `ventus-fand`**: Python 3, standard library only. It controls the fan via sysfs by CPU temperature at 25 kHz and measures the speed by GPIO interrupt. It runs as a daemontools service like the Victron services.
3. **Service `ventus-dbus`**: shows the fan in Venus OS as a switch device and makes it controllable there (see below). It does not control anything itself. If it fails, `ventus-fand` keeps controlling with the last setpoint.

```
 Venus OS GUI ──D-Bus──> ventus-dbus ──control.json──> ventus-fand ──sysfs──> PWM GPIO18
              <────────                <──status.json───             <──GPIO17── tacho
```

## Display and control in Venus OS

D-Bus service `com.victronenergy.switch.ventus`, device instance 150. There are three user interfaces; all of them operate the same values:

| Interface | Where | What |
|---|---|---|
| **new GUI (gui-v2)**, e.g. v3.86 | Switch pane (icon at the top left) | Card **Fan**: on/off with slider, mode, boost, speed, temperature and the switch **Settings**. It shows and hides the settings cards (default: off). What is shown depends on the mode: Curve → **Fan Curve** + **Fan Times**, PID → **Fan PID** + **Fan Times**, Static → only **Fan Times**. |
| **gui-v2 plugin, from v3.90** | own page **Fan** in the navigation bar | Overview as cards (State, Power, CPU, Speed, Controls) and subpages *Curve* (with a preview of the characteristic curve), *PID controller* and *Quiet hours, Boost, Protection* |
| **classic GUI (gui-v1)** | Main menu → **Fan** | **State** and **Mode** at the top, directly below them the setting for the mode: Curve → *Edit curve*, PID → *Target temperature* and *Edit PID controller*, Static → *Static value*. Then values, on/off, boost and **All settings** (curve, PID controller, quiet hours/boost/protection). |
| Node-RED/MQTT/VRM | D-Bus | `/Fan/Percent`, `/Fan/Rpm`, `/Fan/CpuTemperature`, `/Fan/Mode`, `/Fan/Ok`, `/Fan/BoostRemaining`, `/Fan/QuietActive` |

Operation:
- **Mode**: *Curve* (characteristic curve), *PID* (holds a target temperature) or *Static* (fixed value).
- **Moving the slider** → mode Static with this value. In Curve and PID the slider shows the actual value.
- **Selecting Static** → fixed value = the current value, without a jump.
- **Boost** → 100 % for the boost duration (default 15 min), after that the switch turns off by itself.
- **Quiet hours** → within the time window (e.g. 22–7 h) at most *Quiet max.* percent. Applies to Curve and PID, not to Static and Boost.
- **Fan off** → 0 %. The NF-A4x10 then stands still (measured: 0 rpm); this is not treated as a fault.
- **Protection:** From *Emergency at* (default 75 °C) the fan always runs at 100 %, also in Static, quiet hours or "off".
- Invalid input (e.g. curve temperatures not ascending, PID minimum above maximum) is rejected by the service; the old value stays.
- If the values from the control service are missing for more than 30 s, the output shows a fault (status "Output fault").

What is set in the GUI is remembered by the service in `ui-state.json` (package: `/data/setupOptions/Ventus/`, manual: `/data/ventus/`). It takes precedence over `ventus.conf`; the conf provides the base values.

The settings cards in the switch pane are hidden at first. To show them: switch **Settings** on the card "Fan", in the plugin under *Quiet hours, Boost, Protection → Display*, or in the classic GUI under *Fan → All settings*. Switch it off again afterwards to keep the switch pane tidy.

Switching off the display: in `ventus.conf` set `[dbus] enabled = no`, then `svc -t /service/VentusDbus` (manual: `/service/ventus-dbus`).

### Classic GUI (gui-v1)

gui-v1 has no plugin interface. Therefore `gui-v1/gui-v1.sh install` copies the pages `PageVentus*.qml` to `/opt/victronenergy/gui/qml/` and adds a block `//// Ventus begin … end` before "Notifications" in `PageMain.qml` (backup: `PageMain.qml.orig-Ventus`). `remove` restores the file. A Venus OS update replaces `/opt/victronenergy`; the package, or the autostart in `/data/rc.local`, hooks the page in again afterwards by itself. The script takes the `import` lines from the device's `PageMain.qml` (Qt4 up to v3.6x, Qt5 after that). After the GUI restart it reads `/var/log/gui/current`: if the GUI reports `loading QML files failed`, it removes the page again immediately, restarts the GUI with the original and does not try the same combination again (marker `gui-v1/.gui-v1-failed`). If it does not find the anchor point, it changes nothing. The control runs independently of all this in any case.

### gui-v2 plugin (from Venus OS v3.90)

Sources are in `gui-v2-plugin/`, compiled with the official `gui-v2-plugin-compiler.py` from gui-v2 v1.4.9 (`tools/Dockerfile.guiplugin`) to `dist/gui-v2-plugin/Ventus.FanControl.json`. It needs `Victron.GuiPlugins` 1.0, i.e. gui-v2 from v1.4.1.

On the device gui-v2 only loads plugins from apps (`.gx-app`) installed by venus-extension-manager (*Settings → Integrations → Manage apps*). The tool `gx-app-build` for packaging is not public yet; therefore only the compiled plugin file is provided here. As soon as `gx-app-build` is available: run `gx-app-build` with `Ventus.FanControl.json`, then `vam add Ventus.gx-app`, `vam enable Ventus`. The pages are checked against the plugin API but have not been viewed on a device yet.

## Wiring

| Noctua wire | Function | Raspberry Pi 4 |
|---|---|---|
| Black | GND | Pin 6 (GND) |
| Yellow | +5 V | Pin 4 (5 V) |
| **Blue** | PWM input | **Pin 12 = GPIO18**, direct, without a resistor |
| **Green** | Tacho (open collector) | **Pin 11 = GPIO17**, with 10 kΩ to **3.3 V** (pin 1) |

> ⚠️ **Never pull the tacho up to 5 V.** The GPIOs only tolerate 3.3 V.
>
> ⚠️ Some guides say "PWM = green, tacho = blue". On the Noctua it is the other way round: **blue = PWM, green = tacho**. Please check at the cable.

Measured on this Pi: 0 % → standstill, 20 % → about 700 rpm, 50 % → about 2500 rpm, 100 % → about 4800 rpm.

## Control

Base values are in `ventus.conf` (package: `/data/setupOptions/Ventus/`, manual: `/data/ventus/`); changes made in the GUI take precedence. Modes:

| Mode | Behaviour | Settings |
|---|---|---|
| `curve` (Curve) | characteristic curve CPU temperature → power, linear in between | `curve`, `hysteresis_c` |
| `pid` | PID controller holds `pid_target_c`; bumpless start from the current value, anti-windup | `pid_target_c`, `pid_kp`, `pid_ki`, `pid_kd`, `pid_min_percent`, `pid_max_percent` |
| `fixed` (Static) | fixed value | `fixed_percent` |

On top of these, in this order: **emergency** from `emergency_c` (100 %), **off** (0 %), **boost** (100 % for `boost_minutes`), **quiet hours** (`quiet_enabled`, `quiet_start_h`–`quiet_end_h`, at most `quiet_max_percent`, only for Curve and PID).

Default curve:

| CPU | 40 °C | 50 °C | 55 °C | 60 °C | 65 °C |
|---|---|---|---|---|---|
| PWM | 20 % | 40 % | 60 % | 80 % | 100 % |

- **Hysteresis 3 °C** (Curve only): when the temperature rises, the service ramps up immediately. When it falls, it only ramps down after 3 °C.
- **PID start values** (Kp 5, Ki 0.1, Kd 0, target 50 °C): Kp in % per kelvin of deviation, Ki removes a remaining deviation, Kd damps fast changes.
- If the temperature cannot be read, the fan runs at **100 %**.
- **If the service is stopped or crashes**, the PWM stays on. On a regular stop the service sets the fan to `exit_percent` (default 100 %).
- If the tacho shows 0 rpm in 3 measurements in a row, a warning is written to the log.

Apply changes to the conf without a reboot: `svc -h /service/Ventus` (package) or `svc -h /service/ventus` (manual). Afterwards restart the display as well (`svc -t …Dbus`) so that it shows the new base values.

## Installation on Venus OS

There are two ways. The **SetupHelper package** is recommended: SetupHelper (kwindrem) reinstalls it automatically after every Venus OS update. SetupHelper must be installed first for this.

### A. SetupHelper package `Ventus` (recommended)

1. Copy the archive to the Pi and unpack it into `/data`:
   ```
   scp dist/Ventus-v0.1.0.tar.gz root@<venus-ip>:/data/
   ssh root@<venus-ip> "tar -xzf /data/Ventus-v0.1.0.tar.gz -C /data && rm /data/Ventus-v0.1.0.tar.gz"
   ```
   Please use the archive and do not copy the folder `dist/Ventus` on its own: only this way the execute permissions are kept.
2. Install, in one of two ways:
   - in Venus OS: *Settings → PackageManager → Active packages → Ventus → Install*. PackageManager finds the package in `/data` by itself. This can take a minute or two.
   - on the console: `/data/Ventus/setup`, then choose `i`. At the end the script asks about the reboot.
3. Check after the reboot:
   ```
   sh /data/Ventus/check.sh
   sh /data/Ventus/status.sh -w
   ```

What the package does:
- Install `/u-boot/overlays/ventus-pwm.dtbo`.
- Add a block `#### Ventus begin … end` with `dtoverlay=ventus-pwm` to `/u-boot/config.txt`. The file is backed up as `config.txt.bak-Ventus` beforehand.
- Comment out an old `dtoverlay=pwm,…`.
- Set up the services `Ventus` (control) and `VentusDbus` (display).
- Hook the page "Fan" into the classic GUI (`gui-v1/gui-v1.sh`, also after every Venus OS update).
- Clean up leftovers of an installation with `install.sh`: remove the `/data/rc.local` lines and `/service/ventus*`. It takes over the configuration and UI state; `/data/ventus` stays.

Settings are in `/data/setupOptions/Ventus/`. They are kept across updates and uninstall:

| File | Content |
|---|---|
| `ventus.conf` | configuration |
| `ventus.conf.default` | template of the current package version |
| `ui-state.json` | values chosen in Venus OS |

Control: `svc -d|-u|-h /service/Ventus`, display `/service/VentusDbus`. After a change to the conf restart both: `svc -t /service/Ventus /service/VentusDbus`.
Log: `tail -f /var/log/Ventus/current | tai64nlocal` and `/var/log/VentusDbus/current`.
Remove: *Uninstall* in PackageManager or `/data/Ventus/setup uninstall`, then reboot.

> **Venus OS update:** SetupHelper reinstalls the package at the first start afterwards. If the update replaced `config.txt`, the package adds the overlay again and reports "reboot needed". Until this reboot the fan runs without control, usually at full speed.

### B. Manually with `install.sh` (without SetupHelper)

1. Copy the single files from `dist/` to the Pi (everything except `Ventus*`), e.g. to `~/fan-pwm`, then:
   ```
   cd ~/fan-pwm && sh check.sh && sh install.sh && reboot
   ```
   `install.sh` does the same as the package, just without SetupHelper:
   - copies everything to `/data/ventus`; an existing `ventus.conf` is kept
   - backs up `config.txt` as `.bak-ventus-<time>` and adds `dtoverlay=ventus-pwm`
   - sets up the autostart via `/data/rc.local`
   - hooks the page "Fan" into the classic GUI (again after every start via `/data/rc.local`, in case an update removed it)
   If the package is installed, `install.sh` refuses to work.
2. Check: `sh /data/ventus/check.sh` and `sh /data/ventus/status.sh -w`
3. Services: `/service/ventus` and `/service/ventus-dbus`, logs under `/var/log/ventus*/`
4. Remove: `sh /data/ventus/uninstall.sh && reboot`

After a Venus OS update, `sh /data/ventus/install.sh` and `reboot` have to be repeated by hand if the update replaced `config.txt` (`check.sh` shows it).

## Status for other programs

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

## Layout

```
overlay/ventus-pwm-overlay.dts   overlay in use (pins only)
overlay/ventus-fan-overlay.dts   variant for kernels WITH pwm-fan (not Venus OS 5.10)
daemon/                          ventus-fand.py (control), ventus-dbus.py (Venus OS), ventus.conf, service/ + service-dbus/ (daemontools)
scripts/                         check / install / uninstall / status (detect the package or the manual installation)
package/Ventus/                  SetupHelper package: setup, version, services/, FileSets/ (the rest is added at build time)
gui-v1/                          pages for the classic GUI and gui-v1.sh (hook in/remove)
gui-v2-plugin/                   QML sources of the gui-v2 plugin (overview + subpages)
tests/test_fand.py               tests of the control with a simulated sysfs
tests/test_dbus.py               end to end: real D-Bus, both services, operated like from the GUI
tools/                           build and test in a container (Docker VM), build-package.sh, test-package.sh
dist/                            ready for the Pi: Ventus-v0.1.0.tar.gz (package) and single files (manual)
```

Build and test on a Docker VM (any Docker host works; here the folder is copied to `~/work/ventus` on the VM):

```
tar -c -C Ventus --exclude=dist . | ssh docker-vm "rm -rf ~/work/ventus; mkdir -p ~/work/ventus ~/work/ventus-out; tar -x -C ~/work/ventus"
ssh docker-vm "cd ~/work/ventus && docker build -t fan-dtc tools/ && docker run --rm -v ~/work/ventus:/src:ro -v ~/work/ventus-out:/out -v fan-dtc-cache:/cache fan-dtc sh /src/tools/build-and-test.sh"
ssh docker-vm "docker run --rm -v ~/work/ventus:/src:ro -w /src/tests python:3.8-alpine python3 -m unittest -v test_fand"
ssh docker-vm "cd ~/work/ventus && docker build -t fan-dbus-test -f tools/Dockerfile.dbustest tools/ && docker run --rm -v ~/work/ventus:/src:ro -w /src/tests fan-dbus-test python3 -m unittest -v test_dbus"
scp docker-vm:work/ventus-out/ventus-pwm.dtbo dist/
```

Build the package and test it with a real SetupHelper (v8.24 as used on the Pi, v9.7 as the newest version). The test needs a real gui-v1 `PageMain.qml` as `~/work/ventus-pkg-out/PageMain.qml.test` (from `/opt/victronenergy/gui/qml/` of a Venus OS device):

```
ssh docker-vm "cd ~/work/ventus && mkdir -p ~/work/ventus-pkg-out && docker build -t fan-pkg-test:v8.24 -f tools/Dockerfile.pkgtest tools/ && docker build --build-arg SH_TAG=v9.7 -t fan-pkg-test:v9.7 -f tools/Dockerfile.pkgtest tools/"
ssh docker-vm "docker run --rm --user \$(id -u):\$(id -g) -v ~/work/ventus:/src:ro -v ~/work/ventus-pkg-out:/out fan-pkg-test:v8.24 bash -c 'cp -r /src /tmp/b && cd /tmp/b && sh tools/build-package.sh && cp dist/Ventus-*.tar.gz /out/'"
ssh docker-vm "for t in v8.24 v9.7; do docker run --rm -v ~/work/ventus:/src:ro -v ~/work/ventus-pkg-out:/pkg:ro fan-pkg-test:\$t bash /src/tools/test-package.sh; done"
scp docker-vm:work/ventus-pkg-out/Ventus-v0.1.0.tar.gz dist/
```

The tests cover fresh installation, reinstallation without changes, Venus OS update (new rootfs, `config.txt`, overlays and gui-v1), uninstall and reinstall (afterwards `PageMain.qml` is byte-identical again), takeover of an `install.sh` installation, and the lock on non-Pi devices.

Compile the gui-v2 plugin (official compiler from gui-v2 v1.4.9, Qt6 rcc/lupdate/lrelease):

```
ssh docker-vm "cd ~/work/ventus && docker build -t fan-guiplugin -f tools/Dockerfile.guiplugin tools/ && rm -rf ~/work/ventus-plugin-out && cp -r gui-v2-plugin ~/work/ventus-plugin-out"
ssh docker-vm "docker run --rm --user \$(id -u):\$(id -g) -v ~/work/ventus-plugin-out:/work fan-guiplugin python3 /opt/gui-v2/tools/gui-v2-plugin-compiler.py --appid Ventus --pluginname FanControl --plugintitle Fan --version 0.1.0 --min-required-version v1.4.1 --navigation FanControlPage.qml fan.svg Fan BeforeSettings"
scp docker-vm:work/ventus-plugin-out/Ventus.FanControl.json dist/gui-v2-plugin/
```

## License

MIT, see [LICENSE](LICENSE).
