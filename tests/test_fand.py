# -*- coding: utf-8 -*-
"""Tests for ventus-fand with a simulated sysfs. Run: python3 -m unittest -v"""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "daemon", "ventus-fand.py")


def load_module(root):
    os.environ["VENTUS_SYSFS_ROOT"] = root
    spec = importlib.util.spec_from_file_location("fand", SRC)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def mkfile(path, content=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def read(path):
    with open(path) as f:
        return f.read().strip()


class FakeSysfs(object):
    def __init__(self, temp_milli=42000, with_pwm0=True):
        self.root = tempfile.mkdtemp(prefix="fakesys")
        mkfile(self.root + "/sys/class/thermal/thermal_zone0/temp", str(temp_milli))
        chip = self.root + "/sys/class/pwm/pwmchip0"
        mkfile(chip + "/export")
        if with_pwm0:
            for f, v in (("period", "0"), ("duty_cycle", "0"), ("enable", "0")):
                mkfile(chip + "/pwm0/" + f, v)

    def p(self, rel):
        return self.root + rel

    def set_temp(self, milli):
        mkfile(self.p("/sys/class/thermal/thermal_zone0/temp"), str(milli))

    def cleanup(self):
        shutil.rmtree(self.root)


class PureFunctions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module("")

    def test_parse_curve(self):
        self.assertEqual(self.m.parse_curve("50:40, 40:20"), [(40.0, 20.0), (50.0, 40.0)])
        self.assertRaises(ValueError, self.m.parse_curve, "40:120")
        self.assertRaises(ValueError, self.m.parse_curve, " ")

    def test_curve_percent(self):
        c = self.m.parse_curve("40:20, 50:40, 65:100")
        self.assertEqual(self.m.curve_percent(c, 20), 20)
        self.assertEqual(self.m.curve_percent(c, 40), 20)
        self.assertAlmostEqual(self.m.curve_percent(c, 45), 30)
        self.assertAlmostEqual(self.m.curve_percent(c, 57.5), 70)
        self.assertEqual(self.m.curve_percent(c, 80), 100)

    def test_hysteresis(self):
        h = self.m.Hysteresis(3)
        self.assertEqual(h.update(50), 50)
        self.assertEqual(h.update(55), 55)      # rises immediately
        self.assertEqual(h.update(53), 55)      # holds within 3 C
        self.assertEqual(h.update(52), 55)
        self.assertEqual(h.update(51), 54)      # falls with a 3 C gap
        self.assertEqual(h.update(56), 56)

    def test_rpm(self):
        # 5000 rpm, 2 pulses -> 166.67 Hz -> 6 ms spacing
        times = [i * 0.006 for i in range(167)]
        self.assertEqual(self.m.rpm_from_edges(times, 2), 5000)
        # 1200 rpm -> 40 Hz -> 25 ms
        times = [i * 0.025 for i in range(41)]
        self.assertEqual(self.m.rpm_from_edges(times, 2), 1200)
        self.assertEqual(self.m.rpm_from_edges([1.0], 2), 0)
        self.assertEqual(self.m.rpm_from_edges([], 2), 0)


class DaemonWithFakeSysfs(unittest.TestCase):
    def setUp(self):
        self.fs = FakeSysfs()
        self.m = load_module(self.fs.root)
        self.conf = self.fs.p("/test.conf")
        self.status = self.fs.p("/run/status.json")
        self.control = self.fs.p("/run/control.json")
        mkfile(self.conf, "\n".join([
            "[tach]", "enabled = no",
            "[control]", "curve = 40:20, 50:40, 65:100", "hysteresis_c = 3",
            "[paths]", "status = " + self.status, "control = " + self.control,
        ]))

    def test_control_file_manual_off_and_invalid(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(45000)
        mkfile(self.control, json.dumps({"mode": "manual", "percent": 60, "on": True}))
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "24000")
        mkfile(self.control, json.dumps({"mode": "manual", "percent": 60, "on": False}))
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "0")
        self.assertEqual(self.status_json()["mode"], "off")
        mkfile(self.control, '{"mode": "turbo"')                  # broken -> conf (auto)
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "12000")
        os.remove(self.control)
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "12000")

    def test_emergency(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        mkfile(self.control, json.dumps({"mode": "manual", "percent": 20, "on": False}))
        self.fs.set_temp(76000)
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "40000")
        self.assertEqual(self.status_json()["mode"], "emergency")

    def tearDown(self):
        self.fs.cleanup()

    def pwm(self, name):
        return read(self.fs.p("/sys/class/pwm/pwmchip0/pwm0/" + name))

    def test_once_sets_pwm_and_status(self):
        self.fs.set_temp(45000)
        rc = self.m.main(["-c", self.conf, "--once"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.pwm("period"), "40000")
        self.assertEqual(self.pwm("enable"), "1")
        self.assertEqual(self.pwm("duty_cycle"), "12000")   # 30 % of 40000
        s = self.status_json()
        self.assertEqual(s["percent"], 30.0)
        self.assertEqual(s["mode"], "curve")
        self.assertIsNone(s["rpm"])

    def test_regulation_with_hysteresis(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        for milli, expect in ((45000, 12000), (60000, 32000), (58000, 32000), (50000, 20800)):
            self.fs.set_temp(milli)
            d.step()
            self.assertEqual(self.pwm("duty_cycle"), str(expect), milli)

    def test_fixed_mode_and_reload(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        mkfile(self.conf, "\n".join(["[tach]", "enabled = no", "[control]", "mode = fixed",
                                     "fixed_percent = 75", "[paths]", "status = " + self.status]))
        d.load_config()
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "30000")

    def test_temperature_failure_goes_full(self):
        os.remove(self.fs.p("/sys/class/thermal/thermal_zone0/temp"))
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "40000")

    def test_shutdown_leaves_fan_running(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(30000)
        d.step()
        self.assertEqual(self.pwm("duty_cycle"), "8000")     # 20 %
        d.shutdown(once=False)
        self.assertEqual(self.pwm("duty_cycle"), "40000")    # exit_percent 100
        self.assertEqual(self.pwm("enable"), "1")

    def test_period_change_with_high_duty(self):
        mkfile(self.fs.p("/sys/class/pwm/pwmchip0/pwm0/duty_cycle"), "900000")
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.assertEqual(self.pwm("period"), "40000")

    def test_bad_reload_keeps_old_config(self):
        d = self.m.FanDaemon(self.conf)
        mkfile(self.conf, "[control]\nmode = fixed\ncurve = broken\n")
        self.assertRaises(ValueError, d.load_config)
        self.assertEqual(d.mode, "curve")                    # nothing half applied
        self.assertEqual(d.curve, [(40.0, 20.0), (50.0, 40.0), (65.0, 100.0)])


    # -- Modes ---------------------------------------------------
    def ctrl(self, **kw):
        c = {"mode": "curve", "percent": 50, "on": True}
        c.update(kw)
        mkfile(self.control, json.dumps(c))

    def status_json(self):
        with open(self.status) as f:
            return json.load(f)

    def test_pid_regulates_towards_target(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        st = {"pid_target_c": 50, "pid_kp": 5, "pid_ki": 0.5, "pid_kd": 0,
              "pid_min_percent": 20, "pid_max_percent": 100}
        self.ctrl(mode="pid", settings=st)
        self.fs.set_temp(30000)                      # cold -> minimum
        d.step(now=1000)
        self.assertEqual(self.status_json()["mode"], "pid")
        self.assertEqual(self.pwm("duty_cycle"), "8000")
        self.fs.set_temp(54000)                      # 4 K too warm: rises steadily
        values = []
        for i in range(1, 5):
            d.step(now=1000 + 5 * i)
            values.append(self.status_json()["percent"])
        self.assertTrue(all(b > a for a, b in zip(values, values[1:])), values)
        self.fs.set_temp(90000 - 30000)              # 60 C: runs into the limit
        for i in range(5, 40):
            d.step(now=1000 + 5 * i)
        self.assertEqual(self.status_json()["percent"], 100.0)
        self.fs.set_temp(45000)                      # anti-windup: falls immediately
        d.step(now=1000 + 5 * 41)
        self.assertLess(self.status_json()["percent"], 100.0)

    def test_pid_start_is_bumpless(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.ctrl(mode="fixed", percent=60)
        self.fs.set_temp(50000)
        d.step(now=0)
        self.ctrl(mode="pid", settings={"pid_target_c": 50, "pid_kp": 5})
        d.step(now=5)
        self.assertAlmostEqual(self.status_json()["percent"], 60.0, delta=0.5)

    def test_boost_and_expiry(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(45000)
        self.ctrl(boost_until=1600)
        d.step(now=1000)
        s = self.status_json()
        self.assertEqual((s["mode"], s["percent"], s["boost_remaining_s"]), ("boost", 100.0, 600))
        d.step(now=1601)
        s = self.status_json()
        self.assertEqual((s["mode"], s["percent"], s["boost_remaining_s"]), ("curve", 30.0, 0))

    def test_boost_not_when_off(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.ctrl(on=False, boost_until=5000)
        d.step(now=1000)
        self.assertEqual(self.status_json()["mode"], "off")

    def test_quiet_caps_curve_not_fixed(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        st = {"quiet_enabled": True, "quiet_start_h": 22, "quiet_end_h": 7,
              "quiet_max_percent": 40}
        self.fs.set_temp(60000)                      # curve: 80 %
        self.ctrl(settings=st)
        d.step(now=0, hour=23)
        s = self.status_json()
        self.assertEqual((s["mode"], s["percent"], s["quiet_active"]), ("quiet", 40.0, True))
        d.step(now=5, hour=12)                       # outside: curve
        self.assertEqual(self.status_json()["percent"], 80.0)
        self.ctrl(mode="fixed", percent=90, settings=st)
        d.step(now=10, hour=2)                       # Static is not limited
        self.assertEqual(self.status_json()["percent"], 90.0)
        self.fs.set_temp(80000)                      # emergency beats quiet
        self.ctrl(settings=st)
        d.step(now=15, hour=2)
        self.assertEqual(self.status_json()["mode"], "emergency")

    def test_ui_curve_and_invalid_settings(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(45000)
        self.ctrl(settings={"curve": [[40, 50], [50, 70]]})
        d.step(now=0)
        self.assertEqual(self.status_json()["percent"], 60.0)
        # invalid: temperatures not ascending -> conf curve, the rest applies
        self.ctrl(settings={"curve": [[50, 50], [40, 70]], "emergency_c": 44})
        d.step(now=5)
        s = self.status_json()
        self.assertEqual(s["mode"], "curve")
        self.assertEqual(s["percent"], 30.0)
        self.ctrl(settings={"emergency_c": 60, "hysteresis_c": "x", "pid_min_percent": 90,
                            "pid_max_percent": 50, "unknown": 1})
        d.step(now=10)
        s = self.status_json()["settings"]
        self.assertEqual((s["emergency_c"], s["hysteresis_c"]), (60.0, 3.0))
        self.assertEqual((s["pid_min_percent"], s["pid_max_percent"]), (20.0, 100.0))

    def test_stall_only_when_fan_should_run(self):
        class Tach(object):
            def measure(self, window):
                return 0
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        d.tach, d.tach_conf = Tach(), (17, 2, 0, 0.0)
        self.fs.set_temp(45000)
        self.ctrl(on=False)                          # 0 %: standing still is intended
        for i in range(5):
            d.step(now=i)
        self.assertTrue(self.status_json()["fan_ok"])
        self.ctrl(mode="fixed", percent=50)          # 50 % and 0 rpm: fault
        for i in range(5, 10):
            d.step(now=i)
        self.assertFalse(self.status_json()["fan_ok"])

    def test_old_control_format_still_works(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(45000)
        mkfile(self.control, json.dumps({"mode": "auto", "percent": 60, "on": True}))
        d.step()
        self.assertEqual(self.status_json()["mode"], "curve")

    # -- Robustness --------------------------------------------------
    def test_nonfinite_control_values_are_ignored(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(45000)
        for raw in ('{"mode": "curve", "percent": 50, "on": true, "boost_until": Infinity}',
                    '{"mode": "fixed", "percent": NaN, "on": true}',
                    '{"mode": "curve", "percent": 50, "on": true, '
                    '"settings": {"quiet_start_h": Infinity, "pid_kp": NaN}}'):
            mkfile(self.control, raw)
            d.step()                                   # must not raise
            self.assertEqual(self.status_json()["mode"], "curve")

    def test_pid_state_is_dropped_when_pid_does_not_run(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()
        self.fs.set_temp(52000)
        self.ctrl(mode="pid", settings={"pid_target_c": 50})
        d.step(now=0)
        self.assertIsNotNone(d.pid.i_term)
        self.ctrl(mode="pid", boost_until=900, settings={"pid_target_c": 50})
        d.step(now=5)
        self.assertEqual(self.status_json()["mode"], "boost")
        self.assertIsNone(d.pid.i_term)                # no huge dt afterwards

    def test_invalid_conf_at_start_uses_defaults(self):
        mkfile(self.conf, "\n".join([
            "[tach]", "enabled = no",
            "[control]", "pid_min_percent = 80", "pid_max_percent = 30",
            "[paths]", "status = " + self.status, "control = " + self.control,
        ]))
        d = self.m.FanDaemon(self.conf)                # must not raise
        d.setup_hardware()
        d.step()
        self.assertEqual(self.status_json()["mode"], "curve")

    def test_pwm_write_error_does_not_stop_the_daemon(self):
        d = self.m.FanDaemon(self.conf)
        d.setup_hardware()

        def broken(percent):
            raise OSError("no space")
        d.pwm.set_percent = broken
        d.step()                                       # must not raise


class NewPureFunctions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module("")

    def test_quiet_window(self):
        q = self.m.in_quiet_window
        self.assertTrue(q(23, 22, 7) and q(0, 22, 7) and q(6, 22, 7))
        self.assertFalse(q(7, 22, 7) or q(12, 22, 7) or q(21, 22, 7))
        self.assertTrue(q(13, 12, 14) and not q(14, 12, 14))
        self.assertFalse(q(5, 5, 5))

    def test_pid_limits_and_derivative(self):
        p = self.m.Pid()
        out = p.update(50, 0, 50, 5, 0.1, 0, 20, 100, None)
        self.assertEqual(out, 20)                   # starts at the minimum
        out = p.update(52, 10, 50, 5, 0.1, 0, 20, 100, None)
        self.assertAlmostEqual(out, 20 + 10 + 2.0)  # P 10 + I 0.1*2*10
        p2 = self.m.Pid()
        p2.update(50, 0, 50, 0, 0, 10, 0, 100, 50)
        out = p2.update(51, 1, 50, 0, 0, 10, 0, 100, None)
        self.assertAlmostEqual(out, 60)             # D: 10 * 1 K/s

    def test_pid_start_out_of_range_follows_p(self):
        # start 20 %, error +10 K, kp 5: I is limited, the first output follows P
        p = self.m.Pid()
        out = p.update(60, 0, 50, 5, 0.1, 0, 20, 100, 20)
        self.assertAlmostEqual(out, 70.0)


if __name__ == "__main__":
    unittest.main()
