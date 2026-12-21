#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ventus-fand - fan control for the Raspberry Pi 4 on Venus OS.

Drives a 4-pin PWM fan (Noctua NF-A4x10 5V PWM) through the kernel PWM sysfs
(/sys/class/pwm, driver pwm-bcm2835) based on the CPU temperature and
measures the speed from the tach signal (sysfs GPIO, edge interrupt).

Python standard library only, runs on Python 3.5 and later.

  ventus-fand.py -c ventus.conf            service
  ventus-fand.py -c ventus.conf --once     one control pass (test)

Control modes
  curve   curve through temperature points, linear, with hysteresis
  pid     PID controller for a target temperature
  fixed   fixed PWM value (Static)
On top of that
  Boost   100 % until a point in time (set from the GUI)
  Quiet   upper limit in a daily time window (curve/pid only)
  Emergency at emergency_c: always 100 %, overrides everything

Status for other programs (status.sh, Venus OS):
  /run/ventus/status.json
Settings from the GUI (ventus-dbus):
  /run/ventus/control.json
Reload the configuration: kill -HUP <pid>   (or svc -h /service/ventus)
"""

import argparse
import configparser
import json
import logging
import math
import os
import select
import signal
import sys
import time

VERSION = "0.1.0"

# For tests: look up all sysfs paths below this directory
ROOT = os.environ.get("VENTUS_SYSFS_ROOT", "")

DEFAULT_CONF = {
    "pwm": {
        "chip": "0",
        "channel": "0",
        "frequency_hz": "25000",
    },
    "tach": {
        "enabled": "yes",
        "gpio": "17",
        "pulses_per_rev": "2",
        "window_s": "1.0",
    },
    "control": {
        "mode": "curve",
        "fixed_percent": "50",
        "curve": "40:20, 50:40, 55:60, 60:80, 65:100",
        "hysteresis_c": "3",
        "interval_s": "5",
        "fail_percent": "100",
        "exit_percent": "100",
        "stall_check": "yes",
        "emergency_c": "75",
        "pid_target_c": "50",
        "pid_kp": "5",
        "pid_ki": "0.1",
        "pid_kd": "0",
        "pid_min_percent": "20",
        "pid_max_percent": "100",
        "quiet_enabled": "no",
        "quiet_start_h": "22",
        "quiet_end_h": "7",
        "quiet_max_percent": "40",
        "boost_minutes": "15",
    },
    "paths": {
        "temperature": "/sys/class/thermal/thermal_zone0/temp",
        "status": "/run/ventus/status.json",
        "control": "/run/ventus/control.json",
    },
    "dbus": {
        "enabled": "yes",
        "device_instance": "150",
        "product_name": "Noctua NF-A4x10 5V PWM",
        "custom_name": "Fan",
        "state_file": "/data/ventus/ui-state.json",
    },
}

log = logging.getLogger("ventus-fand")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def sysfs(path):
    return ROOT + path


def write_file(path, value):
    with open(path, "w") as f:
        f.write(str(value))


def read_file(path):
    with open(path) as f:
        return f.read().strip()


def wait_for(path, timeout=3.0):
    """After export the kernel/udev creates the directory with a slight delay."""
    end = time.monotonic() + timeout
    while not os.path.exists(path):
        if time.monotonic() > end:
            return False
        time.sleep(0.05)
    return True


def parse_curve(text):
    """'40:20, 50:40' -> [(40.0, 20.0), (50.0, 40.0)], sorted and validated."""
    points = []
    for part in text.replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        t, p = part.split(":")
        t, p = float(t), float(p)
        if not 0 <= p <= 100:
            raise ValueError("percentage outside 0..100: %s" % part)
        points.append((t, p))
    if not points:
        raise ValueError("curve is empty")
    points.sort()
    return points


def curve_percent(points, temp):
    """Linear interpolation; outside the curve the edge value applies."""
    if temp <= points[0][0]:
        return points[0][1]
    if temp >= points[-1][0]:
        return points[-1][1]
    for (t0, p0), (t1, p1) in zip(points, points[1:]):
        if t0 <= temp <= t1:
            if t1 == t0:
                return max(p0, p1)
            return p0 + (p1 - p0) * (temp - t0) / (t1 - t0)
    return points[-1][1]


class Hysteresis:
    """When the temperature rises, the value follows at once. When it falls,
    only once it is more than 'band' degrees below the held value."""

    def __init__(self, band):
        self.band = band
        self.value = None

    def update(self, temp):
        if self.value is None or temp >= self.value:
            self.value = temp
        elif temp + self.band < self.value:
            self.value = temp + self.band
        return self.value


class Pid:
    """PID controller for a target temperature. Output in percent.

    Error = temperature - target (too warm -> more air). The I term is kept
    directly in percent, so the output stays continuous when Ki changes.
    The D term acts on the measurement (no jump when the target changes).
    Anti-windup: the I term stays within [lo, hi] and stops growing while
    the output sits at the limit in the direction of the error.
    On the first call it starts bumplessly from the last value."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.i_term = None
        self.last_temp = None
        self.last_time = None

    def update(self, temp, now, target, kp, ki, kd, lo, hi, start_percent):
        err = temp - target
        p_term = kp * err
        dt = 0.0 if self.last_time is None else max(0.0, now - self.last_time)
        d_term = 0.0
        if self.last_temp is not None and dt > 0:
            d_term = kd * (temp - self.last_temp) / dt
        if self.i_term is None:
            start = start_percent if start_percent is not None else lo
            start = min(hi, max(lo, start))
            i_term = start - p_term - d_term
            if not lo <= i_term <= hi:
                # start - P - D is out of range: I is limited to the range,
                # so the first output follows P and may step away from start
                # (towards more cooling when hot, less when cool)
                i_term = start
        else:
            i_term = self.i_term + ki * err * dt
            unsat = p_term + i_term + d_term
            if (unsat > hi and err > 0) or (unsat < lo and err < 0):
                i_term = self.i_term          # conditional integration
        self.i_term = min(hi, max(lo, i_term))
        out = min(hi, max(lo, p_term + self.i_term + d_term))
        self.last_temp = temp
        self.last_time = now
        return out


def in_quiet_window(hour, start_h, end_h):
    """Is the hour within the window [start, end)? Wrapping past midnight is
    allowed (22..7). start == end means: no window."""
    if start_h == end_h:
        return False
    if start_h < end_h:
        return start_h <= hour < end_h
    return hour >= start_h or hour < end_h


# Settings the GUI may override: name -> (min, max)
TUNABLE_RANGES = {
    "hysteresis_c": (0.0, 10.0),
    "emergency_c": (50.0, 90.0),
    "pid_target_c": (30.0, 80.0),
    "pid_kp": (0.0, 50.0),
    "pid_ki": (0.0, 5.0),
    "pid_kd": (0.0, 100.0),
    "pid_min_percent": (0.0, 100.0),
    "pid_max_percent": (0.0, 100.0),
    "quiet_start_h": (0, 23),
    "quiet_end_h": (0, 23),
    "quiet_max_percent": (0.0, 100.0),
}


def validate_settings(raw, base):
    """Check overrides from control.json and merge them with base.
    Returns (result, error list); invalid entries are ignored, the rest
    applies."""
    out = dict(base)
    errors = []
    if not isinstance(raw, dict):
        return out, (["settings is not an object"] if raw is not None else [])
    for key, value in raw.items():
        try:
            if key == "curve":
                pts = [(float(t), float(p)) for t, p in value]
                if any(not (math.isfinite(t) and math.isfinite(p))
                       for t, p in pts):
                    raise ValueError("not a finite number")
                if not pts or any(not 0 <= p <= 100 for _, p in pts):
                    raise ValueError("percent outside 0..100")
                if any(t1 <= t0 for (t0, _), (t1, _) in zip(pts, pts[1:])):
                    raise ValueError("temperatures not ascending")
                out["curve"] = pts
            elif key == "quiet_enabled":
                if not isinstance(value, bool):
                    raise ValueError("not a boolean")
                out[key] = value
            elif key in TUNABLE_RANGES:
                if isinstance(value, bool):
                    raise ValueError("not a number")
                lo, hi = TUNABLE_RANGES[key]
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError("not a finite number")
                v = int(value) if isinstance(lo, int) else float(value)
                if not lo <= v <= hi:
                    raise ValueError("outside %s..%s" % (lo, hi))
                out[key] = v
            else:
                raise ValueError("unknown")
        except (TypeError, ValueError, OverflowError) as e:
            errors.append("%s: %s" % (key, e))
    if out["pid_min_percent"] > out["pid_max_percent"]:
        errors.append("pid_min_percent > pid_max_percent")
        out["pid_min_percent"] = base["pid_min_percent"]
        out["pid_max_percent"] = base["pid_max_percent"]
    return out, errors


MODE_ALIASES = {"auto": "curve", "manual": "fixed", "static": "fixed"}


def clamp_percent(value):
    if not math.isfinite(value):
        raise ValueError("percent is not a finite number")
    return min(100.0, max(0.0, value))


def read_base_settings(c):
    """Read and validate the adjustable values from the [control] section.
    Also used by ventus-dbus. Raises ValueError for invalid values."""
    base = {
        "curve": parse_curve(c.get("curve")),
        "hysteresis_c": c.getfloat("hysteresis_c"),
        "emergency_c": c.getfloat("emergency_c"),
        "pid_target_c": c.getfloat("pid_target_c"),
        "pid_kp": c.getfloat("pid_kp"),
        "pid_ki": c.getfloat("pid_ki"),
        "pid_kd": c.getfloat("pid_kd"),
        "pid_min_percent": c.getfloat("pid_min_percent"),
        "pid_max_percent": c.getfloat("pid_max_percent"),
        "quiet_enabled": c.getboolean("quiet_enabled"),
        "quiet_start_h": c.getint("quiet_start_h"),
        "quiet_end_h": c.getint("quiet_end_h"),
        "quiet_max_percent": c.getfloat("quiet_max_percent"),
    }
    raw = dict(base, curve=[list(p) for p in base["curve"]])
    checked, errors = validate_settings(raw, base)
    if errors:
        raise ValueError("invalid values in [control]: " + "; ".join(errors))
    return checked


def rpm_from_edges(times, pulses_per_rev):
    """Speed from timestamps of falling edges (seconds)."""
    if len(times) < 2 or pulses_per_rev <= 0:
        return 0
    span = times[-1] - times[0]
    if span <= 0:
        return 0
    return int(round((len(times) - 1) / span / pulses_per_rev * 60.0))


# --------------------------------------------------------------------------
# Hardware
# --------------------------------------------------------------------------

class Pwm:
    def __init__(self, chip, channel, frequency_hz):
        self.chip_dir = sysfs("/sys/class/pwm/pwmchip%d" % chip)
        self.channel = channel
        self.dir = "%s/pwm%d" % (self.chip_dir, channel)
        self.period = int(round(1e9 / frequency_hz))
        self.percent = None

    def available(self):
        return os.path.isdir(self.chip_dir)

    def setup(self):
        if not os.path.isdir(self.dir):
            write_file(self.chip_dir + "/export", self.channel)
            if not wait_for(self.dir + "/enable"):
                raise RuntimeError("PWM channel %s does not appear" % self.dir)
        # the period must not become smaller than the current duty cycle
        try:
            if int(read_file(self.dir + "/duty_cycle")) > self.period:
                write_file(self.dir + "/duty_cycle", 0)
        except (OSError, ValueError):
            pass
        write_file(self.dir + "/period", self.period)
        write_file(self.dir + "/enable", 1)
        log.info("PWM %s: period %d ns (%.1f kHz)", self.dir, self.period,
                 1e6 / self.period)

    def set_percent(self, percent):
        percent = max(0.0, min(100.0, float(percent)))
        duty = int(round(self.period * percent / 100.0))
        write_file(self.dir + "/duty_cycle", duty)
        self.percent = percent


class Tach:
    MIN_GAP_S = 0.0015   # discard glitches shorter than 1.5 ms (> 20000 rpm)

    def __init__(self, gpio, pulses_per_rev):
        self.gpio = gpio
        self.ppr = pulses_per_rev
        self.dir = sysfs("/sys/class/gpio/gpio%d" % gpio)
        self.fd = None
        self.poller = None

    def setup(self):
        if not os.path.isdir(self.dir):
            write_file(sysfs("/sys/class/gpio/export"), self.gpio)
            if not wait_for(self.dir + "/edge"):
                raise RuntimeError("GPIO %d does not appear" % self.gpio)
        write_file(self.dir + "/direction", "in")
        write_file(self.dir + "/edge", "falling")
        self.fd = os.open(self.dir + "/value", os.O_RDONLY | os.O_NONBLOCK)
        self.poller = select.poll()
        self.poller.register(self.fd, select.POLLPRI | select.POLLERR)
        self._ack()
        log.info("Tach GPIO%d, %d pulses/revolution", self.gpio, self.ppr)

    def _ack(self):
        os.lseek(self.fd, 0, os.SEEK_SET)
        os.read(self.fd, 8)

    def measure(self, window_s):
        self._ack()   # discard an old edge that is already pending
        times = []
        end = time.monotonic() + window_s
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            if self.poller.poll(max(1, int(remaining * 1000))):
                now = time.monotonic()
                self._ack()
                if not times or now - times[-1] >= self.MIN_GAP_S:
                    times.append(now)
        return rpm_from_edges(times, self.ppr)

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


# --------------------------------------------------------------------------
# Service
# --------------------------------------------------------------------------

class FanDaemon:
    def __init__(self, conf_path):
        self.conf_path = conf_path
        self.running = True
        self.reload_requested = False
        self.pwm = None
        self.tach = None
        self.stall_count = 0
        self.pid = Pid()
        self.last_reason = None
        self._settings_errors = None
        try:
            self.load_config()
        except (ValueError, configparser.Error) as e:
            # a broken conf must not keep the fan from being controlled
            log.error("Configuration invalid (%s), using defaults", e)
            self.load_config(defaults_only=True)

    # -- Configuration -----------------------------------------------------
    def load_config(self, defaults_only=False):
        cp = configparser.ConfigParser()
        cp.read_dict(DEFAULT_CONF)
        if self.conf_path:
            try:
                if not cp.read(self.conf_path, encoding="utf-8"):
                    log.warning("Configuration %s not readable, using defaults",
                                self.conf_path)
            except configparser.Error:
                if not defaults_only:
                    raise
                cp = configparser.ConfigParser()    # unreadable: all defaults
                cp.read_dict(DEFAULT_CONF)
        if defaults_only:
            # fallback after an invalid conf: default control/pwm/tach values,
            # the [paths] and [dbus] entries of the conf are kept
            for sec in ("control", "pwm", "tach"):
                cp.remove_section(sec)
            cp.read_dict({sec: DEFAULT_CONF[sec]
                          for sec in ("control", "pwm", "tach")})
        # read and validate everything first, then apply it in one go
        c = cp["control"]
        t = cp["tach"]
        mode = c.get("mode").strip().lower()
        mode = MODE_ALIASES.get(mode, mode)
        checked = read_base_settings(c)
        new = {
            "mode": mode,
            "fixed_percent": clamp_percent(c.getfloat("fixed_percent")),
            "base_settings": checked,
            "curve": checked["curve"],
            "hyst": Hysteresis(checked["hysteresis_c"]),
            "interval": max(1.0, c.getfloat("interval_s")),
            "fail_percent": clamp_percent(c.getfloat("fail_percent")),
            "exit_percent": clamp_percent(c.getfloat("exit_percent")),
            "stall_check": c.getboolean("stall_check"),
            "pwm_conf": (cp["pwm"].getint("chip"), cp["pwm"].getint("channel"),
                         cp["pwm"].getfloat("frequency_hz")),
            "tach_conf": (t.getboolean("enabled"), t.getint("gpio"),
                          t.getint("pulses_per_rev"), t.getfloat("window_s")),
            "emergency_c": checked["emergency_c"],
            "temp_path": sysfs(cp["paths"].get("temperature")),
            "status_path": cp["paths"].get("status"),
            "control_path": cp["paths"].get("control"),
        }
        if not new["pwm_conf"][2] > 0:
            raise ValueError("frequency_hz must be greater than 0")
        if new["mode"] not in ("curve", "pid", "fixed"):
            log.warning("Unknown mode '%s', using curve", new["mode"])
            new["mode"] = "curve"
        self.__dict__.update(new)
        log.info("Mode %s, curve %s, hysteresis %.1f C, interval %.0f s",
                 self.mode, self.curve, self.hyst.band, self.interval)

    # -- Hardware ----------------------------------------------------------
    def setup_hardware(self):
        self.pwm = Pwm(*self.pwm_conf)
        while self.running and not self.pwm.available():
            log.error("%s missing - is the ventus-pwm overlay loaded? Retrying "
                      "in 30 s", self.pwm.chip_dir)
            self.sleep(30)
        if not self.running:
            return
        self.pwm.setup()
        enabled, gpio, ppr, _ = self.tach_conf
        if enabled:
            try:
                self.tach = Tach(gpio, ppr)
                self.tach.setup()
            except (OSError, RuntimeError) as e:
                log.warning("Tach not usable (%s), speed will not be "
                            "measured", e)
                self.tach = None

    # -- Control ----------------------------------------------------------
    def read_temperature(self):
        return int(read_file(self.temp_path)) / 1000.0

    def step(self, now=None, hour=None):
        """One control pass. now/hour only for tests (otherwise the clock)."""
        now = time.time() if now is None else now
        hour = time.localtime(now).tm_hour if hour is None else hour
        temp = None
        eff = None
        try:
            temp = self.read_temperature()
        except (OSError, ValueError) as e:
            log.error("Temperature not readable (%s), fan at %.0f %%",
                      e, self.fail_percent)

        # settings from the GUI (ventus-dbus) take precedence over the conf
        mode, fixed, on, source = self.mode, self.fixed_percent, True, "conf"
        boost_until = 0
        s = self.base_settings
        ctrl = self.read_control()
        if ctrl is not None:
            mode = ctrl["mode"]
            fixed = ctrl["percent"]
            on = ctrl["on"]
            boost_until = ctrl["boost_until"]
            source = "ui"
            s, errors = validate_settings(ctrl["settings"], self.base_settings)
            msg = "; ".join(errors) or None
            if msg != self._settings_errors:
                if msg:
                    log.warning("Settings from the GUI partly "
                                "invalid, using conf for those: %s", msg)
                self._settings_errors = msg
        self.hyst.band = s["hysteresis_c"]
        boost_left = max(0, int(round(boost_until - now)))
        quiet = s["quiet_enabled"] and in_quiet_window(
            hour, s["quiet_start_h"], s["quiet_end_h"])

        pid_ran = False
        if temp is None:
            percent, reason = self.fail_percent, "fail"
        else:
            eff = self.hyst.update(temp)
            if not on:
                percent, reason = 0.0, "off"
            elif boost_left > 0:
                percent, reason = 100.0, "boost"
            elif mode == "fixed":
                percent, reason = fixed, "fixed"
            elif mode == "pid":
                percent = self.pid.update(
                    temp, now, s["pid_target_c"], s["pid_kp"], s["pid_ki"],
                    s["pid_kd"], s["pid_min_percent"], s["pid_max_percent"],
                    self.pwm.percent)
                reason = "pid"
                pid_ran = True
            else:
                percent, reason = curve_percent(s["curve"], eff), "curve"
            # (PID state is dropped below when it did not run this pass)
            # Quiet: limits curve and PID, not Static and Boost
            if quiet and reason in ("curve", "pid") \
                    and percent > s["quiet_max_percent"]:
                percent, reason = s["quiet_max_percent"], "quiet"
            # Protection: at high temperature always full power, whatever is set
            if temp >= s["emergency_c"] and percent < 100:
                if self.last_reason != "emergency":
                    log.warning("CPU %.1f C >= %.1f C: emergency 100 %%",
                                temp, s["emergency_c"])
                percent, reason = 100.0, "emergency"

        if not pid_ran:
            # fail, off, boost, curve, fixed: a stale PID timestamp would
            # give the integral a huge dt later
            self.pid.reset()
        percent = round(min(100.0, max(0.0, percent)), 1)
        if percent != self.pwm.percent or reason != self.last_reason:
            log.info("CPU %s C -> %.1f %% (%s, %s)", "?" if temp is None else
                     "%.1f" % temp, percent, reason, source)
        self.last_reason = reason
        try:
            self.pwm.set_percent(percent)
        except OSError as e:
            log.error("PWM not writable: %s", e)

        rpm = None
        fan_ok = None
        if self.tach:
            try:
                rpm = self.tach.measure(self.tach_conf[3])
            except OSError as e:
                log.warning("Tach measurement failed: %s", e)
            if rpm is not None and self.stall_check:
                if rpm == 0 and percent <= 0:
                    # at 0 % the fan may stand still (the NF-A4x10 stops then)
                    self.stall_count = 0
                elif rpm == 0:
                    self.stall_count += 1
                    if self.stall_count == 3:
                        log.error("Fan stalled or tach not connected "
                                  "(0 rpm at %.0f %%)", percent)
                else:
                    if self.stall_count >= 3:
                        log.info("Fan spinning again: %d rpm", rpm)
                    self.stall_count = 0
                fan_ok = self.stall_count < 3

        self.write_status({
            "version": VERSION,
            "time": int(now),
            "mode": reason,
            "source": source,
            "requested_mode": mode,
            "on": on,
            "boost_remaining_s": boost_left,
            "quiet_active": bool(quiet),
            "cpu_temp_c": temp,
            "effective_temp_c": eff,
            "percent": percent,
            "duty_ns": int(round(self.pwm.period * percent / 100.0)),
            "period_ns": self.pwm.period,
            "rpm": rpm,
            "fan_ok": fan_ok,
            "settings": dict(s, curve=[list(p) for p in s["curve"]]),
        })

    def control_mtime(self):
        try:
            return os.stat(self.control_path).st_mtime
        except OSError:
            return None

    def read_control(self):
        """Read the control file written by the GUI. If it is missing or broken,
        the conf applies. Format:
        {"mode": "curve"|"pid"|"fixed", "percent": 0..100, "on": true|false,
         "boost_until": Unix time or 0, "settings": {...overrides}}
        The aliases "auto"/"manual" for mode are still understood."""
        self._ctrl_mtime = self.control_mtime()
        if not self.control_path or not os.path.exists(self.control_path):
            self._control_error = None
            return None
        try:
            with open(self.control_path) as f:
                c = json.load(f)
            mode = str(c.get("mode", "curve"))
            mode = MODE_ALIASES.get(mode, mode)
            if mode not in ("curve", "pid", "fixed"):
                raise ValueError("mode %r" % mode)
            percent = float(c.get("percent", self.fixed_percent))
            if not math.isfinite(percent) or not 0 <= percent <= 100:
                raise ValueError("percent %r" % percent)
            on = c.get("on", True)
            if not isinstance(on, bool):
                raise ValueError("on %r" % on)
            boost_until = float(c.get("boost_until", 0) or 0)
            if not math.isfinite(boost_until):
                raise ValueError("boost_until %r" % boost_until)
            self._control_error = None
            return {"mode": mode, "percent": percent, "on": on,
                    "boost_until": boost_until,
                    "settings": c.get("settings", {})}
        except (OSError, ValueError, TypeError, AttributeError,
                OverflowError) as e:
            if getattr(self, "_control_error", None) != str(e):
                log.warning("Control file %s invalid (%s), using conf",
                            self.control_path, e)
                self._control_error = str(e)
            return None

    def write_status(self, data):
        try:
            d = os.path.dirname(self.status_path)
            if d and not os.path.isdir(d):
                os.makedirs(d)
            tmp = self.status_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(data, f)
            os.rename(tmp, self.status_path)
        except OSError as e:
            log.debug("Status not writable: %s", e)

    # -- Run loop ------------------------------------------------------------
    def sleep(self, seconds):
        """Wait; wake up early when the GUI changes something."""
        end = time.monotonic() + seconds
        # compare with the mtime from the last read_control(), so that a
        # change during the tach measurement is not missed
        mtime = getattr(self, "_ctrl_mtime", None)
        if mtime is None and self.control_path:
            mtime = self.control_mtime()
        while self.running and not self.reload_requested:
            remaining = end - time.monotonic()
            if remaining <= 0:
                break
            time.sleep(min(0.3, remaining))
            if self.control_path and self.control_mtime() != mtime:
                break

    def run(self, once=False):
        self.setup_hardware()
        try:
            while self.running:
                if self.reload_requested:
                    self.reload_requested = False
                    log.info("Reloading configuration")
                    try:
                        self.load_config()
                    except (ValueError, configparser.Error) as e:
                        log.error("New configuration is faulty, keeping "
                                  "the old one: %s", e)
                start = time.monotonic()
                self.step()
                if once:
                    break
                self.sleep(self.interval - (time.monotonic() - start))
        finally:
            self.shutdown(once)

    def shutdown(self, once):
        if self.tach:
            self.tach.close()
        if self.pwm and self.pwm.percent is not None and not once:
            # PWM stays on: the fan keeps running safely, even without the service
            try:
                self.pwm.set_percent(self.exit_percent)
                log.info("Stopped, fan stays at %.0f %%",
                         self.exit_percent)
            except OSError:
                pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ventus fan control (sysfs)")
    ap.add_argument("-c", "--config", default="/data/ventus/ventus.conf")
    ap.add_argument("--once", action="store_true", help="one pass, then exit")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--version", action="version", version=VERSION)
    args = ap.parse_args(argv)

    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(levelname)s %(message)s", stream=sys.stdout)
    log.info("ventus-fand %s starting", VERSION)

    daemon = FanDaemon(args.config)

    def stop(signum, frame):
        daemon.running = False

    def reload_(signum, frame):
        daemon.reload_requested = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGHUP, reload_)
    daemon.run(once=args.once)
    return 0


if __name__ == "__main__":
    sys.exit(main())
