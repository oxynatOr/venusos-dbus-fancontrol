---
title: Display and control
nav_order: 3
---

# Display and control in Venus OS

[← Home](index.md)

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

## Classic GUI (gui-v1)

gui-v1 has no plugin interface. Therefore `gui-v1/gui-v1.sh install` copies the pages `PageVentus*.qml` to `/opt/victronenergy/gui/qml/` and adds a block `//// Ventus begin … end` before "Notifications" in `PageMain.qml` (backup: `PageMain.qml.orig-Ventus`). `remove` restores the file. A Venus OS update replaces `/opt/victronenergy`; the package, or the autostart in `/data/rc.local`, hooks the page in again afterwards by itself. The script takes the `import` lines from the device's `PageMain.qml` (Qt4 up to v3.6x, Qt5 after that). After the GUI restart it reads `/var/log/gui/current`: if the GUI reports `loading QML files failed`, it removes the page again immediately, restarts the GUI with the original and does not try the same combination again (marker `gui-v1/.gui-v1-failed`). If it does not find the anchor point, it changes nothing. The control runs independently of all this in any case.

## gui-v2 plugin (from Venus OS v3.90)

Sources are in `gui-v2-plugin/`, compiled with the official `gui-v2-plugin-compiler.py` from gui-v2 v1.4.9 (`tools/Dockerfile.guiplugin`) to `dist/gui-v2-plugin/Ventus.FanControl.json`. It needs `Victron.GuiPlugins` 1.0, i.e. gui-v2 from v1.4.1.

On the device gui-v2 only loads plugins from apps (`.gx-app`) installed by venus-extension-manager (*Settings → Integrations → Manage apps*). The tool `gx-app-build` for packaging is not public yet; therefore only the compiled plugin file is provided here. As soon as `gx-app-build` is available: run `gx-app-build` with `Ventus.FanControl.json`, then `vam add Ventus.gx-app`, `vam enable Ventus`. The pages are checked against the plugin API but have not been viewed on a device yet.
