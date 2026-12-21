#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ventus-dbus - shows the fan in Venus OS as a switch device.

D-Bus service  com.victronenergy.switch.ventus
  "Fan" card in the Switches pane (group freely selectable)
    /SwitchableOutput/fan     type 2 (dimmable): on/off + slider 0..100 %
    /SwitchableOutput/mode    type 6 (dropdown): Curve | PID | Static
    /SwitchableOutput/boost   type 1 (toggle): Boost, 100 % for boost_minutes
    /GenericInput/rpm         speed in rpm
    /GenericInput/temp        CPU temperature
  Settings cards (fixed groups "Fan Curve", "Fan PID", "Fan Times")
    /SwitchableOutput/<id>    type 8 (number) or type 1 (Quiet hours on/off)
  /Fan/...                    raw values for Node-RED, MQTT, VRM and the gui-v2 plugin

This service does not control anything itself. It reads /run/ventus/status.json
from the control service ventus-fand and writes settings to
/run/ventus/control.json. If it fails, ventus-fand keeps controlling with the
last settings.

Operating logic
  Move the slider         -> mode Static with that value
  Mode Curve / PID        -> automatic control, the slider shows the actual value
  Select mode Static      -> fixed value = current actual value (no jump)
  Boost on                -> 100 % for the boost duration, then off again
  Fan off                 -> 0 %
  Above "Emergency at" (75 C) the fan always runs at 100 %.
"""

import argparse
import configparser
import importlib.util
import json
import logging
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = "0.1.0"

for _p in (os.environ.get("VELIB_PYTHON", ""),
           "/opt/victronenergy/dbus-systemcalc-py/ext/velib_python",
           "/data/velib_python",
           os.path.join(HERE, "ext", "velib_python")):
    if _p and os.path.isfile(os.path.join(_p, "vedbus.py")):
        sys.path.insert(1, _p)
        break

import dbus  # noqa: E402
from dbus.mainloop.glib import DBusGMainLoop  # noqa: E402
from gi.repository import GLib  # noqa: E402
from vedbus import VeDbusService  # noqa: E402

log = logging.getLogger("ventus-dbus")

SERVICE_NAME = "com.victronenergy.switch.ventus"
SO = "/SwitchableOutput/"
FAN = SO + "fan"
MODE = SO + "mode"
BOOST = SO + "boost"
RPM = "/GenericInput/rpm"
TEMP = "/GenericInput/temp"

TYPE_TOGGLE = 1
TYPE_DIMMABLE = 2
TYPE_DROPDOWN = 6
TYPE_NUMERIC = 8
INPUT_VALUE = 1
INPUT_TEMPERATURE = 3
STATUS_OFF = 0x00
STATUS_ON = 0x09
STATUS_FAULT = 0x08
DEVICE_CONNECTED = 0x100
STALE_S = 30

MODES = ["curve", "pid", "fixed"]
MODE_LABELS = ["Curve", "PID", "Static"]

G_CURVE = "Fan Curve"
G_PID = "Fan PID"
G_TIME = "Fan Times"
CURVE_POINTS = 5

# Numeric settings: (id, key, name, group, unit, min, max, step, decimals)
# Key ("curve", i, 0|1) = temperature|percent of curve point i.
# Unit "/Temperature" makes gui-v2 convert to the selected temperature unit.
NUMERIC_SETTINGS = [("c_hyst", "hysteresis_c", "Hysteresis", G_CURVE, "K", 0, 10, 0.5, 1)]
for _i in range(CURVE_POINTS):
    NUMERIC_SETTINGS += [
        ("c%d_t" % (_i + 1), ("curve", _i, 0), "P%d Temperature" % (_i + 1), G_CURVE,
         "/Temperature", 20, 90, 1, 0),
        ("c%d_p" % (_i + 1), ("curve", _i, 1), "P%d Value" % (_i + 1), G_CURVE,
         "%", 0, 100, 1, 0),
    ]
NUMERIC_SETTINGS += [
    ("pid_target", "pid_target_c", "Target temperature", G_PID, "/Temperature", 30, 80, 1, 0),
    ("pid_kp", "pid_kp", "Kp", G_PID, "%/K", 0, 50, 0.5, 1),
    ("pid_ki", "pid_ki", "Ki", G_PID, "%/Ks", 0, 5, 0.05, 2),
    ("pid_kd", "pid_kd", "Kd", G_PID, "%s/K", 0, 100, 1, 0),
    ("pid_min", "pid_min_percent", "Minimum", G_PID, "%", 0, 100, 1, 0),
    ("pid_max", "pid_max_percent", "Maximum", G_PID, "%", 0, 100, 1, 0),
    ("boost_min", "boost_minutes", "Boost duration", G_TIME, "min", 1, 120, 1, 0),
    ("quiet_start", "quiet_start_h", "Quiet from", G_TIME, "h", 0, 23, 1, 0),
    ("quiet_end", "quiet_end_h", "Quiet until", G_TIME, "h", 0, 23, 1, 0),
    ("quiet_max", "quiet_max_percent", "Quiet max.", G_TIME, "%", 0, 100, 1, 0),
    ("emergency", "emergency_c", "Emergency at", G_TIME, "/Temperature", 50, 90, 1, 0),
]
QUIET_ON = SO + "quiet_on"
SETTINGS_BY_PATH = {SO + s[0] + "/Dimming": s for s in NUMERIC_SETTINGS}
SETTING_OUTPUTS = [SO + s[0] for s in NUMERIC_SETTINGS] + [QUIET_ON]
# One card per setting; show Curve and PID only in the matching mode, Times always
SETTING_GROUP = dict([(SO + s[0], s[3]) for s in NUMERIC_SETTINGS] + [(QUIET_ON, G_TIME)])
GROUP_MODE = {G_CURVE: "curve", G_PID: "pid"}
SHOWSET = SO + "settings"
MAIN_OUTPUTS = [FAN, MODE, BOOST, SHOWSET]
INT_KEYS = ("quiet_start_h", "quiet_end_h", "boost_minutes")


def fmt_text(pattern):
    """gettextcallback for numeric values. Also tolerates text such as "100",
    which e.g. the 'dbus' command line tool sends instead of a number."""
    def cb(path, value):
        if value is None:
            return ""
        try:
            return pattern % float(value)
        except (TypeError, ValueError):
            return str(value)
    return cb


def load_fand_module():
    """Reuse ventus-fand.py: defaults and validation from a single source."""
    path = os.path.join(HERE, "ventus-fand.py")
    spec = importlib.util.spec_from_file_location("ventus_fand", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_json_atomic(path, data):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.rename(tmp, path)


def read_json(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def to_number(value, as_int=False):
    """Number from a D-Bus value (also text "60" from the 'dbus' tool). Not a bool."""
    if isinstance(value, bool):
        raise ValueError("boolean instead of number")
    v = float(value)
    if v != v:                      # NaN
        raise ValueError("NaN")
    if as_int:
        if v != int(v):
            raise ValueError("not an integer")
        return int(v)
    return v


def five_points(curve, fand):
    """Bring the curve to exactly 5 points for display (the conf may have more
    or fewer). Unchanged when it has 5 points."""
    pts = [(float(t), float(p)) for t, p in curve]
    if len(pts) == CURVE_POINTS:
        return [list(p) for p in pts]
    t0, t1 = pts[0][0], pts[-1][0]
    if t1 - t0 < CURVE_POINTS - 1:
        t1 = t0 + CURVE_POINTS - 1
    out = []
    for i in range(CURVE_POINTS):
        t = round(t0 + (t1 - t0) * i / (CURVE_POINTS - 1))
        out.append([float(t), round(fand.curve_percent(pts, t))])
    return out


class UiState(object):
    """What the user set in the GUI; survives restarts."""

    DEFAULTS = {
        "mode": "curve",         # curve | pid | fixed
        "percent": 50.0,         # value for Static
        "on": True,
        "boost_until": 0.0,
        "boost_minutes": None,   # None = from the conf
        "settings": {},          # overrides for ventus-fand
        "custom_name": "",
        "names": {},             # custom names of the main outputs
        "group": "",
        "show_ui": 1,
        "show_settings": 0,       # settings cards in the Switches pane
    }

    def __init__(self, path, custom_name_default, mode_default="curve",
                 percent_default=50.0):
        self.path = path
        self.data = json.loads(json.dumps(self.DEFAULTS))
        self.data["custom_name"] = custom_name_default
        # until something is changed in the GUI the conf values apply
        self.data["mode"] = mode_default
        self.data["percent"] = percent_default
        saved = read_json(path)
        if isinstance(saved, dict):
            for k, v in saved.items():
                if k not in self.data:
                    continue
                if isinstance(v, float) and not math.isfinite(v):
                    continue
                d = self.DEFAULTS[k]
                if d is None and (v is None or isinstance(v, int)) \
                        or isinstance(d, float) and isinstance(v, (int, float)) \
                        and not isinstance(v, bool) \
                        or d is not None and type(v) == type(d):
                    self.data[k] = v
        if self.data["mode"] not in MODES:
            self.data["mode"] = "curve"
        self.data["percent"] = float(max(0.0, min(100.0, self.data["percent"])))

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self):
        try:
            write_json_atomic(self.path, self.data)
        except OSError as e:
            log.error("GUI state not saveable (%s): %s", self.path, e)


class FanDbusBridge(object):
    def __init__(self, conf_path, bus=None):
        self.fand = load_fand_module()
        cp = configparser.ConfigParser()
        cp.read_dict(self.fand.DEFAULT_CONF)
        if conf_path and not cp.read(conf_path, encoding="utf-8"):
            log.warning("Configuration %s not readable, using defaults", conf_path)
        d = cp["dbus"]
        c = cp["control"]
        self.status_path = cp["paths"].get("status")
        self.control_path = cp["paths"].get("control")
        self.device_instance = d.getint("device_instance")
        self.product_name = d.get("product_name")
        try:
            self.base = self.fand.read_base_settings(c)
        except ValueError as e:
            log.error("%s - using default values", e)
            dc = configparser.ConfigParser()
            dc.read_dict(self.fand.DEFAULT_CONF)
            self.base = self.fand.read_base_settings(dc["control"])
        self.base_boost_minutes = max(1, min(120, c.getint("boost_minutes")))
        conf_mode = c.get("mode").strip().lower()
        conf_mode = self.fand.MODE_ALIASES.get(conf_mode, conf_mode)
        try:
            conf_percent = self.fand.clamp_percent(c.getfloat("fixed_percent"))
        except ValueError:
            conf_percent = 50.0
        self.stale_s = max(STALE_S, 4.0 * max(1.0, c.getfloat("interval_s")))
        self.ui = UiState(d.get("state_file"), d.get("custom_name"),
                          conf_mode if conf_mode in MODES else "curve",
                          conf_percent)
        self._drop_invalid_settings()
        self.last_status_time = None
        self.status = {}

        self.bus = bus or self._default_bus()
        self.svc = self._create_service()
        self.write_control()

    # -- Settings -------------------------------------------------------
    def effective(self):
        """Base values from the conf, overridden by the GUI values."""
        eff, _ = self.fand.validate_settings(self.ui["settings"], self.base)
        eff["curve"] = five_points(eff["curve"], self.fand)
        return eff

    def boost_minutes(self):
        m = self.ui["boost_minutes"]
        return m if isinstance(m, int) else self.base_boost_minutes

    def _drop_invalid_settings(self):
        s = self.ui["settings"]
        if not isinstance(s, dict):
            self.ui["settings"] = {}
            return
        _, errors = self.fand.validate_settings(s, self.base)
        for err in errors:
            key = err.split(":")[0]
            if key in s:
                log.warning("Discarded saved setting: %s", err)
                del s[key]

    def setting_value(self, spec, eff):
        key = spec[1]
        if key == "boost_minutes":
            return float(self.boost_minutes())
        if isinstance(key, tuple):
            return float(eff["curve"][key[1]][key[2]])
        return float(eff[key])

    # -- D-Bus ---------------------------------------------------------------
    @staticmethod
    def _default_bus():
        if "DBUS_SESSION_BUS_ADDRESS" in os.environ:
            return dbus.bus.BusConnection(os.environ["DBUS_SESSION_BUS_ADDRESS"])
        return dbus.bus.BusConnection(dbus.bus.BusConnection.TYPE_SYSTEM)

    def _create_service(self):
        try:
            svc = VeDbusService(SERVICE_NAME, bus=self.bus, register=False)
            late_register = True
        except TypeError:   # older velib_python without the register parameter
            svc = VeDbusService(SERVICE_NAME, bus=self.bus)
            late_register = False

        cb = self._on_change
        ui = self.ui
        eff = self.effective()
        names = ui["names"]

        # general device paths
        svc.add_path("/Mgmt/ProcessName", os.path.basename(__file__))
        svc.add_path("/Mgmt/ProcessVersion", VERSION)
        svc.add_path("/Mgmt/Connection", "GPIO18 PWM / GPIO17 tach")
        svc.add_path("/DeviceInstance", self.device_instance)
        svc.add_path("/ProductId", 0xFFFF)
        svc.add_path("/ProductName", self.product_name)
        svc.add_path("/CustomName", ui["custom_name"], writeable=True,
                     onchangecallback=cb)
        svc.add_path("/FirmwareVersion", VERSION)
        svc.add_path("/HardwareVersion", "Raspberry Pi 4")
        svc.add_path("/Serial", "ventus")
        svc.add_path("/Connected", 1)
        svc.add_path("/State", DEVICE_CONNECTED)
        svc.add_path("/SwitchableOutput/Capabilities", 0x01)

        def common(base, name, typ, group, writable_meta, show):
            svc.add_path(base + "/Name", name)
            svc.add_path(base + "/Settings/Type", typ, writeable=True,
                         onchangecallback=cb)
            svc.add_path(base + "/Settings/ValidTypes", 1 << typ)
            out_id = base.rsplit("/", 1)[1]
            svc.add_path(base + "/Settings/CustomName",
                         names.get(out_id, "") if writable_meta else name,
                         writeable=writable_meta, onchangecallback=cb)
            svc.add_path(base + "/Settings/Group", group,
                         writeable=writable_meta, onchangecallback=cb)
            svc.add_path(base + "/Settings/ShowUIControl", show,
                         writeable=True, onchangecallback=cb)

        # Main card: Fan (dimmable)
        common(FAN, "Fan", TYPE_DIMMABLE, ui["group"], True, ui["show_ui"])
        svc.add_path(FAN + "/State", 1 if ui["on"] else 0, writeable=True,
                     onchangecallback=cb)
        svc.add_path(FAN + "/Dimming", ui["percent"], writeable=True,
                     onchangecallback=cb, gettextcallback=fmt_text("%.0f %%"))
        svc.add_path(FAN + "/Status", STATUS_ON if ui["on"] else STATUS_OFF)
        svc.add_path(FAN + "/Measurement", None,
                     gettextcallback=fmt_text("%d rpm"))
        svc.add_path(FAN + "/Settings/DimmingMin", 0.0)
        svc.add_path(FAN + "/Settings/DimmingMax", 100.0)
        svc.add_path(FAN + "/Settings/StepSize", 1.0)
        svc.add_path(FAN + "/Settings/Decimals", 0)

        # Main card: Mode (dropdown)
        common(MODE, "Mode", TYPE_DROPDOWN, ui["group"], True, ui["show_ui"])
        svc.add_path(MODE + "/Dimming", MODES.index(ui["mode"]), writeable=True,
                     onchangecallback=cb,
                     gettextcallback=lambda p, v: self._mode_text(v))
        svc.add_path(MODE + "/Settings/Labels", MODE_LABELS)
        svc.add_path(MODE + "/Status", STATUS_ON)

        # Main card: Boost (toggle)
        boost_on = ui["boost_until"] > time.time()
        common(BOOST, "Boost", TYPE_TOGGLE, ui["group"], True, ui["show_ui"])
        svc.add_path(BOOST + "/State", 1 if boost_on else 0, writeable=True,
                     onchangecallback=cb)
        svc.add_path(BOOST + "/Status", STATUS_ON if boost_on else STATUS_OFF)

        # Main card: show/hide the settings cards ("subpage")
        common(SHOWSET, "Settings", TYPE_TOGGLE, ui["group"], True, ui["show_ui"])
        svc.add_path(SHOWSET + "/State", 1 if ui["show_settings"] else 0,
                     writeable=True, onchangecallback=cb)
        svc.add_path(SHOWSET + "/Status",
                     STATUS_ON if ui["show_settings"] else STATUS_OFF)

        # Main card: speed and temperature (display)
        for path, name, typ, unit, fmt in (
                (RPM, "Speed", INPUT_VALUE, "rpm", "%d rpm"),
                (TEMP, "Temperature", INPUT_TEMPERATURE, "/Temperature", "%.1f °C")):
            svc.add_path(path + "/Name", name)
            svc.add_path(path + "/Value", None, gettextcallback=fmt_text(fmt))
            svc.add_path(path + "/Status", 0)
            svc.add_path(path + "/Settings/Type", typ)
            svc.add_path(path + "/Settings/ValidTypes", 1 << typ)
            svc.add_path(path + "/Settings/Unit", unit)
            svc.add_path(path + "/Settings/Decimals", 0 if typ == INPUT_VALUE else 1)
            svc.add_path(path + "/Settings/CustomName", "")
            svc.add_path(path + "/Settings/Group", ui["group"])
            svc.add_path(path + "/Settings/ShowUIInput", 6)

        # Settings cards: numbers
        for spec in NUMERIC_SETTINGS:
            out_id, _, name, group, unit, lo, hi, step, dec = spec
            base = SO + out_id
            common(base, name, TYPE_NUMERIC, group, False, self.setting_show(base))
            svc.add_path(base + "/Dimming", self.setting_value(spec, eff),
                         writeable=True, onchangecallback=cb)
            svc.add_path(base + "/Settings/DimmingMin", float(lo))
            svc.add_path(base + "/Settings/DimmingMax", float(hi))
            svc.add_path(base + "/Settings/StepSize", float(step))
            svc.add_path(base + "/Settings/Decimals", dec)
            svc.add_path(base + "/Settings/Unit", unit)
            svc.add_path(base + "/Status", STATUS_ON)

        # Settings card: Quiet hours on/off
        common(QUIET_ON, "Quiet hours", TYPE_TOGGLE, G_TIME, False, self.setting_show(QUIET_ON))
        svc.add_path(QUIET_ON + "/State", 1 if eff["quiet_enabled"] else 0,
                     writeable=True, onchangecallback=cb)
        svc.add_path(QUIET_ON + "/Status",
                     STATUS_ON if eff["quiet_enabled"] else STATUS_OFF)

        # Raw values
        for p in ("/Fan/Percent", "/Fan/Rpm", "/Fan/CpuTemperature", "/Fan/Mode",
                  "/Fan/Ok", "/Fan/BoostRemaining", "/Fan/QuietActive"):
            svc.add_path(p, None)

        if late_register:
            svc.register()
        log.info("%s registered (DeviceInstance %d)", SERVICE_NAME,
                 self.device_instance)
        return svc

    @staticmethod
    def _mode_text(v):
        try:
            return MODE_LABELS[int(float(v))]
        except (TypeError, ValueError, IndexError):
            return ""

    # -- Operation from the GUI ----------------------------------------
    def _on_change(self, path, value):
        """Return True = accept the value, False = reject it."""
        try:
            result = self._handle_change(path, value)
        except (TypeError, ValueError, IndexError) as e:
            log.warning("Invalid value for %s: %r (%s)", path, value, e)
            return False
        if result is False:
            return False
        if result is not True:
            # velib stores the raw value after this callback (e.g. text "60");
            # replace it afterwards with the validated number
            GLib.idle_add(self._store_value, path, result)
        self.ui.save()
        self.write_control()
        return True

    def _store_value(self, path, value):
        self.svc[path] = value
        return False   # run only once

    def _handle_change(self, path, value):
        """True/False or the validated value that should be stored."""
        ui = self.ui
        svc = self.svc
        if path.endswith("/Settings/Type"):
            want = svc[path.rsplit("/Settings/", 1)[0] + "/Settings/ValidTypes"]
            return to_number(value, True) == want.bit_length() - 1 and True or False

        if path == FAN + "/Dimming":
            v = to_number(value)
            if not 0 <= v <= 100:
                return False
            ui["percent"] = v
            if ui["mode"] != "fixed":
                ui["mode"] = "fixed"
                svc[MODE + "/Dimming"] = MODES.index("fixed")
                self._apply_visibility()
            log.info("GUI: Static %.0f %%", v)
            return v
        if path == FAN + "/State":
            v = to_number(value, True)
            if v not in (0, 1):
                return False
            ui["on"] = bool(v)
            svc[FAN + "/Status"] = STATUS_ON if v else STATUS_OFF
            log.info("GUI: Fan %s", "on" if v else "off")
            return v
        if path == MODE + "/Dimming":
            v = to_number(value)
            if v != int(v) or not 0 <= v < len(MODES):
                return False
            mode = MODES[int(v)]
            if mode == "fixed" and ui["mode"] != "fixed":
                # without a jump: take the current actual value as the fixed value
                cur = self.status.get("percent")
                if isinstance(cur, (int, float)) and not isinstance(cur, bool):
                    ui["percent"] = float(cur)
                svc[FAN + "/Dimming"] = ui["percent"]
            ui["mode"] = mode
            self._apply_visibility()
            log.info("GUI: Mode %s", MODE_LABELS[int(v)])
            return int(v)
        if path == BOOST + "/State":
            v = to_number(value, True)
            if v not in (0, 1):
                return False
            ui["boost_until"] = time.time() + 60 * self.boost_minutes() if v else 0.0
            svc[BOOST + "/Status"] = STATUS_ON if v else STATUS_OFF
            log.info("GUI: Boost %s", "on (%d min)" % self.boost_minutes()
                     if v else "off")
            return v
        if path == QUIET_ON + "/State":
            v = to_number(value, True)
            if v not in (0, 1):
                return False
            if not self._set_setting("quiet_enabled", bool(v)):
                return False
            svc[QUIET_ON + "/Status"] = STATUS_ON if v else STATUS_OFF
            return v
        if path == SHOWSET + "/State":
            v = to_number(value, True)
            if v not in (0, 1):
                return False
            self._show_settings(1 if v else 0, skip=SHOWSET)
            log.info("GUI: Settings cards %s", "on" if v else "off")
            return v
        if path in SETTINGS_BY_PATH:
            return self._handle_setting(SETTINGS_BY_PATH[path], value)

        if path == "/CustomName":
            ui["custom_name"] = self._text(value)
            return True
        if path.endswith("/Settings/CustomName") and \
                path.rsplit("/Settings/", 1)[0] in MAIN_OUTPUTS:
            out_id = path.split("/")[2]
            ui["names"][out_id] = self._text(value)
            return True
        if path.endswith("/Settings/Group"):
            ui["group"] = self._text(value)
            for p in MAIN_OUTPUTS + [RPM, TEMP]:
                if p + "/Settings/Group" != path:
                    svc[p + "/Settings/Group"] = ui["group"]
            return True
        if path.endswith("/Settings/ShowUIControl"):
            v = to_number(value, True)
            if not 0 <= v <= 0xF:
                return False
            owner = path.rsplit("/Settings/", 1)[0]
            if owner in MAIN_OUTPUTS:
                ui["show_ui"] = v
                for p in MAIN_OUTPUTS:
                    if p != owner:
                        svc[p + "/Settings/ShowUIControl"] = v
            else:
                # on a settings tile: applies to all; then correct depending on
                # the mode (velib stores the raw value only after us)
                self._show_settings(v, skip=owner)
                GLib.idle_add(self._apply_visibility_once)
                return True
            return v
        log.debug("Path %s not writable", path)
        return False

    def setting_show(self, path):
        """ShowUIControl of a settings tile: off when the settings are hidden
        or the card does not belong to the selected mode."""
        v = self.ui["show_settings"]
        want = GROUP_MODE.get(SETTING_GROUP[path])
        return v if want is None or want == self.ui["mode"] else 0

    def _apply_visibility(self, skip=None):
        for p in SETTING_OUTPUTS:
            if p != skip:
                self.svc[p + "/Settings/ShowUIControl"] = self.setting_show(p)

    def _apply_visibility_once(self):
        self._apply_visibility()
        return False   # GLib: only once

    def _show_settings(self, v, skip=None):
        """Show (v != 0) or hide the settings cards in the Switches pane."""
        self.ui["show_settings"] = v
        self._apply_visibility(skip)
        if skip != SHOWSET:
            self.svc[SHOWSET + "/State"] = 1 if v else 0
        self.svc[SHOWSET + "/Status"] = STATUS_ON if v else STATUS_OFF

    def _handle_setting(self, spec, value):
        out_id, key, name, group, unit, lo, hi, step, dec = spec
        as_int = key in INT_KEYS
        v = to_number(value, as_int)
        if not lo <= v <= hi:
            return False
        if key == "boost_minutes":
            self.ui["boost_minutes"] = v
            log.info("GUI: Boost duration %d min", v)
            return float(v)
        if isinstance(key, tuple):
            curve = self.effective()["curve"]
            curve[key[1]][key[2]] = float(v)
            if not self._set_setting("curve", curve):
                return False
        elif not self._set_setting(key, v):
            return False
        log.info("GUI: %s = %s", name, v)
        return float(v)

    def _set_setting(self, key, value):
        """Validate a setting (like ventus-fand) and apply it."""
        trial = dict(self.ui["settings"])
        trial[key] = value
        _, errors = self.fand.validate_settings(trial, self.base)
        if errors:
            log.warning("Setting rejected: %s", "; ".join(errors))
            return False
        self.ui["settings"] = trial
        return True

    @staticmethod
    def _text(value):
        s = str(value)
        if len(s.encode("utf-8")) > 32:
            raise ValueError("max. 32 bytes")
        return s

    def write_control(self):
        try:
            write_json_atomic(self.control_path, {
                "mode": self.ui["mode"],
                "percent": self.ui["percent"],
                "on": self.ui["on"],
                "boost_until": self.ui["boost_until"],
                "settings": self.ui["settings"],
                "time": int(time.time()),
            })
        except OSError as e:
            log.error("Control file not writable (%s): %s", self.control_path, e)

    # -- Update the display ------------------------------------------------
    def update(self):
        # an exception must not stop the GLib timer for good
        try:
            return self._update()
        except Exception:
            log.exception("Display update failed")
            return True

    def _update(self):
        now = time.time()
        ui = self.ui
        # Boost expired: reset the switch
        if ui["boost_until"] and ui["boost_until"] <= now:
            ui["boost_until"] = 0.0
            ui.save()
            self.write_control()
            log.info("Boost ended")
        s = read_json(self.status_path)
        st = s.get("time") if isinstance(s, dict) else None
        if isinstance(st, (int, float)) and not isinstance(st, bool) \
                and abs(now - st) < self.stale_s:
            self.status = s
            fresh = True
        else:
            fresh = False

        with self.svc as svc:
            boost_on = ui["boost_until"] > now
            svc[BOOST + "/State"] = 1 if boost_on else 0
            svc[BOOST + "/Status"] = STATUS_ON if boost_on else STATUS_OFF
            if not fresh:
                if self.last_status_time is not False:
                    log.warning("No current status from ventus-fand (%s)",
                                self.status_path)
                self.last_status_time = False
                svc[FAN + "/Status"] = STATUS_FAULT
                svc[FAN + "/Measurement"] = None
                for p in (RPM, TEMP):
                    svc[p + "/Value"] = None
                    svc[p + "/Status"] = 1
                svc["/Fan/Ok"] = 0
                return True
            if self.last_status_time is False:
                log.info("Status from ventus-fand is back")
            self.last_status_time = s.get("time")

            percent = s.get("percent")
            rpm = s.get("rpm")
            fan_ok = s.get("fan_ok")
            mode = s.get("mode")

            # Slider: in Static the set value, otherwise the actual value
            if ui["mode"] == "fixed" and mode == "fixed":
                svc[FAN + "/Dimming"] = ui["percent"]
            elif ui["on"] and isinstance(percent, (int, float)):
                svc[FAN + "/Dimming"] = float(percent)

            if fan_ok is False:
                svc[FAN + "/Status"] = STATUS_FAULT
            else:
                svc[FAN + "/Status"] = STATUS_ON if ui["on"] else STATUS_OFF
            svc[FAN + "/Measurement"] = rpm
            svc[RPM + "/Value"] = rpm
            svc[RPM + "/Status"] = 1 if fan_ok is False else 0
            svc[TEMP + "/Value"] = s.get("cpu_temp_c")
            svc[TEMP + "/Status"] = 0 if s.get("cpu_temp_c") is not None else 1
            svc["/Fan/Percent"] = percent
            svc["/Fan/Rpm"] = rpm
            svc["/Fan/CpuTemperature"] = s.get("cpu_temp_c")
            svc["/Fan/Mode"] = mode
            svc["/Fan/Ok"] = None if fan_ok is None else int(bool(fan_ok))
            svc["/Fan/BoostRemaining"] = s.get("boost_remaining_s")
            qa = s.get("quiet_active")
            svc["/Fan/QuietActive"] = None if qa is None else int(bool(qa))
        return True   # keep the GLib timer running


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ventus fan as a Venus OS switch")
    ap.add_argument("-c", "--config", default="/data/ventus/ventus.conf")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s", stream=sys.stdout)
    log.info("ventus-dbus %s starting", VERSION)

    cp = configparser.ConfigParser()
    cp.read_dict({"dbus": {"enabled": "yes"}})
    cp.read(args.config, encoding="utf-8")
    if not cp["dbus"].getboolean("enabled"):
        # just keep sleeping so daemontools does not restart it constantly
        log.info("[dbus] enabled = no - no display in Venus OS")
        while True:
            time.sleep(3600)

    DBusGMainLoop(set_as_default=True)
    bridge = FanDbusBridge(args.config)
    bridge.update()
    GLib.timeout_add(1000, bridge.update)
    GLib.MainLoop().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
