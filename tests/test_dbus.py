# -*- coding: utf-8 -*-
"""
End-to-end test: real D-Bus (session bus), ventus-fand with a simulated sysfs
and ventus-dbus run as separate processes. The test replays the Venus OS
GUI (GetValue/SetValue via com.victronenergy.BusItem).

Run in the ventus-dbus-test container:  python3 -m unittest -v test_dbus
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import dbus

HERE = os.path.dirname(os.path.abspath(__file__))
DAEMON = os.path.join(HERE, "..", "daemon")
SERVICE = "com.victronenergy.switch.ventus"
FAN = "/SwitchableOutput/fan"
SO = "/SwitchableOutput/"
MODE = SO + "mode"
BOOST = SO + "boost"
TEMP = "/GenericInput/temp"


def mkfile(path, content=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(content)


def wait_until(fn, timeout=8.0, step=0.1):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = fn()
            if last:
                return last
        except Exception as e:  # noqa: BLE001 - in the test just keep waiting
            last = e
        time.sleep(step)
    raise AssertionError("Timeout, last: %r" % (last,))


class DbusEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="fan-e2e")
        out = subprocess.check_output(
            ["dbus-daemon", "--session", "--fork", "--print-address=1", "--print-pid=1"],
            universal_newlines=True).split()
        cls.bus_address, cls.bus_pid = out[0], int(out[1])
        cls.env = dict(os.environ, DBUS_SESSION_BUS_ADDRESS=cls.bus_address,
                       VENTUS_SYSFS_ROOT=cls.tmp + "/root", PYTHONUNBUFFERED="1")
        root = cls.tmp + "/root"
        mkfile(root + "/sys/class/thermal/thermal_zone0/temp", "45000")
        mkfile(root + "/sys/class/pwm/pwmchip0/export")
        for f in ("period", "duty_cycle", "enable"):
            mkfile(root + "/sys/class/pwm/pwmchip0/pwm0/" + f, "0")
        cls.conf = cls.tmp + "/ventus.conf"
        mkfile(cls.conf, "\n".join([
            "[tach]", "enabled = no",
            "[control]", "curve = 40:20, 50:40, 65:100", "hysteresis_c = 0",
            "interval_s = 1", "emergency_c = 75",
            "[paths]",
            "status = %s/run/status.json" % cls.tmp,
            "control = %s/run/control.json" % cls.tmp,
            "[dbus]", "device_instance = 150",
            "state_file = %s/data/ui-state.json" % cls.tmp,
        ]))
        cls.procs = {}
        cls.start("fand", "ventus-fand.py")
        cls.start("dbus", "ventus-dbus.py")
        cls.bus = dbus.bus.BusConnection(cls.bus_address)
        wait_until(lambda: SERVICE in cls.bus.list_names())

    @classmethod
    def start(cls, key, script):
        log = open("%s/%s.log" % (cls.tmp, key), "a")
        cls.procs[key] = subprocess.Popen(
            [sys.executable, os.path.join(DAEMON, script), "-c", cls.conf],
            env=cls.env, stdout=log, stderr=subprocess.STDOUT)
        log.close()   # the child process has the file open itself

    @classmethod
    def stop(cls, key):
        p = cls.procs.pop(key)
        p.terminate()
        p.wait(5)

    @classmethod
    def tearDownClass(cls):
        for k in list(cls.procs):
            cls.stop(k)
        os.kill(cls.bus_pid, 15)
        for k in ("fand", "dbus"):
            print("\n--- %s.log ---" % k)
            with open("%s/%s.log" % (cls.tmp, k)) as f:
                print(f.read()[-2500:])
        shutil.rmtree(cls.tmp)

    # -- Helpers --------------------------------------------------------------
    def get(self, path):
        obj = self.bus.get_object(SERVICE, path, introspect=False)
        return obj.GetValue(dbus_interface="com.victronenergy.BusItem")

    def set(self, path, value):
        obj = self.bus.get_object(SERVICE, path, introspect=False)
        return int(obj.SetValue(value, dbus_interface="com.victronenergy.BusItem"))

    def duty(self):
        with open(self.tmp + "/root/sys/class/pwm/pwmchip0/pwm0/duty_cycle") as f:
            return int(f.read().strip())

    def set_temp(self, c):
        mkfile(self.tmp + "/root/sys/class/thermal/thermal_zone0/temp", str(int(c * 1000)))

    def control(self):
        with open(self.tmp + "/run/control.json") as f:
            return json.load(f)

    def get_text(self, path):
        obj = self.bus.get_object(SERVICE, path, introspect=False)
        return obj.GetText(dbus_interface="com.victronenergy.BusItem")

    def fan_mode(self):
        return self.get("/Fan/Mode")

    # -- Tests (run in name order, build on each other) ----------
    def test_01_device_paths(self):
        self.assertEqual(self.get("/DeviceInstance"), 150)
        self.assertEqual(self.get("/ProductName"), "Noctua NF-A4x10 5V PWM")
        self.assertEqual(self.get("/CustomName"), "Fan")
        self.assertEqual(self.get("/State"), 0x100)
        self.assertEqual(self.get(FAN + "/Settings/Type"), 2)
        self.assertEqual(self.get(FAN + "/Settings/ValidTypes"), 4)
        self.assertEqual(self.get(MODE + "/Settings/Type"), 6)
        self.assertEqual(list(self.get(MODE + "/Settings/Labels")), ["Curve", "PID", "Static"])
        self.assertEqual(self.get(MODE + "/Dimming"), 0)
        self.assertEqual(self.get_text(MODE + "/Dimming"), "Curve")
        self.assertEqual(self.get(BOOST + "/Settings/Type"), 1)
        self.assertEqual(self.get(BOOST + "/State"), 0)
        self.assertEqual(self.get(TEMP + "/Settings/Type"), 3)
        self.assertEqual(self.get("/GenericInput/rpm/Settings/Unit"), "rpm")
        # Settings cards: a conf curve with 3 points is shown as 5 points
        self.assertEqual([self.get(SO + "c%d_t/Dimming" % i) for i in range(1, 6)],
                         [40, 46, 52, 59, 65])
        self.assertEqual([self.get(SO + "c%d_p/Dimming" % i) for i in range(1, 6)],
                         [20, 32, 48, 76, 100])
        self.assertEqual(self.get(SO + "c1_t/Settings/Type"), 8)
        self.assertEqual(self.get(SO + "c1_t/Settings/Unit"), "/Temperature")
        self.assertEqual(self.get(SO + "c1_t/Settings/Group"), "Fan Curve")
        self.assertEqual(self.get(SO + "pid_target/Dimming"), 50)
        self.assertEqual(self.get(SO + "pid_target/Settings/Group"), "Fan PID")
        self.assertEqual(self.get(SO + "boost_min/Dimming"), 15)
        self.assertEqual(self.get(SO + "quiet_on/State"), 0)
        self.assertEqual(self.get(SO + "quiet_on/Settings/Group"), "Fan Times")
        # tidy: valid status, own name, settings initially hidden
        self.assertEqual(self.get(MODE + "/Status"), 0x09)
        self.assertEqual(self.get(SO + "c1_t/Status"), 0x09)
        self.assertEqual(self.get(SO + "c1_t/Settings/CustomName"), "P1 Temperature")
        self.assertEqual(self.get(SO + "c1_t/Settings/ShowUIControl"), 0)
        self.assertEqual(self.get(SO + "settings/State"), 0)
        self.assertEqual(self.set(SO + "settings/State", 1), 0)
        self.assertEqual(self.get(SO + "quiet_on/Settings/ShowUIControl"), 1)
        # Cards per mode: Curve -> Curve + Times
        self.assertEqual(self.get(SO + "c1_t/Settings/ShowUIControl"), 1)
        self.assertEqual(self.get(SO + "pid_kd/Settings/ShowUIControl"), 0)
        self.assertEqual(self.set(MODE + "/Dimming", 1), 0)           # PID -> PID + Times
        self.assertEqual(self.get(SO + "pid_kd/Settings/ShowUIControl"), 1)
        self.assertEqual(self.get(SO + "c1_t/Settings/ShowUIControl"), 0)
        self.assertEqual(self.set(MODE + "/Dimming", 2), 0)           # Static -> Times only
        self.assertEqual(self.get(SO + "pid_kd/Settings/ShowUIControl"), 0)
        self.assertEqual(self.get(SO + "c1_t/Settings/ShowUIControl"), 0)
        self.assertEqual(self.get(SO + "emergency/Settings/ShowUIControl"), 1)
        self.assertEqual(self.set(MODE + "/Dimming", 0), 0)           # back to the curve
        self.assertEqual(self.get(SO + "c1_t/Settings/ShowUIControl"), 1)
        self.assertEqual(self.get(SO + "settings/Status"), 0x09)

    def test_02_curve_follows_temperature(self):
        self.set_temp(45)
        wait_until(lambda: self.duty() == 12000)                  # 30 %
        wait_until(lambda: abs(self.get(FAN + "/Dimming") - 30) < 0.01)
        self.assertEqual(self.fan_mode(), "curve")
        wait_until(lambda: abs(self.get(TEMP + "/Value") - 45.0) < 0.01)

    def test_03_slider_switches_to_static(self):
        t0 = time.time()
        self.assertEqual(self.set(FAN + "/Dimming", 70.0), 0)
        self.assertEqual(self.control()["mode"], "fixed")
        self.assertEqual(self.get(MODE + "/Dimming"), 2)
        wait_until(lambda: self.duty() == 28000)                  # 70 %
        self.assertLess(time.time() - t0, 3.0, "Reaction too slow")
        wait_until(lambda: self.fan_mode() == "fixed")

    def test_04_off_and_on(self):
        self.assertEqual(self.set(FAN + "/State", 0), 0)
        wait_until(lambda: self.duty() == 0)
        wait_until(lambda: self.fan_mode() == "off")
        self.assertEqual(self.get(FAN + "/Status"), 0x00)
        self.assertEqual(self.set(FAN + "/State", 1), 0)
        wait_until(lambda: self.duty() == 28000)
        self.assertEqual(self.get(FAN + "/Status"), 0x09)

    def test_05_emergency_overrides_static(self):
        self.set(FAN + "/Dimming", 30.0)
        wait_until(lambda: self.duty() == 12000)
        self.set_temp(80)
        wait_until(lambda: self.duty() == 40000)
        wait_until(lambda: self.fan_mode() == "emergency")
        wait_until(lambda: abs(self.get(FAN + "/Dimming") - 100) < 0.01)
        self.set_temp(45)
        wait_until(lambda: self.duty() == 12000)                  # back to 30 %

    def test_06_pid_mode(self):
        self.assertEqual(self.set(SO + "pid_target/Dimming", 40.0), 0)
        self.assertEqual(self.control()["settings"]["pid_target_c"], 40.0)
        self.assertEqual(self.set(MODE + "/Dimming", 1), 0)
        self.assertEqual(self.control()["mode"], "pid")
        wait_until(lambda: self.fan_mode() == "pid")
        # 5 K too warm: P term 25 %, bumpless start from 30 %, then rising
        wait_until(lambda: self.duty() >= 22000)                  # >= 55 %
        d1 = self.duty()
        wait_until(lambda: self.duty() > d1)
        self.assertEqual(self.set(MODE + "/Dimming", 0), 0)       # back to the curve
        wait_until(lambda: self.duty() == 12000)
        wait_until(lambda: self.fan_mode() == "curve")

    def test_07_static_takes_current_value(self):
        self.assertEqual(self.set(MODE + "/Dimming", 2), 0)
        self.assertAlmostEqual(self.control()["percent"], 30.0)
        self.set_temp(60)                                         # Static: stays at 30 %
        time.sleep(2.5)
        self.assertEqual(self.duty(), 12000)
        self.set_temp(45)
        self.assertEqual(self.set(MODE + "/Dimming", 0), 0)
        wait_until(lambda: self.fan_mode() == "curve")

    def test_08_boost(self):
        self.assertEqual(self.set(BOOST + "/State", 1), 0)
        wait_until(lambda: self.duty() == 40000)
        wait_until(lambda: self.fan_mode() == "boost")
        wait_until(lambda: 800 < self.get("/Fan/BoostRemaining") <= 900)
        self.assertEqual(self.get(BOOST + "/Status"), 0x09)
        self.assertEqual(self.set(BOOST + "/State", 0), 0)
        wait_until(lambda: self.duty() == 12000)
        self.assertEqual(self.control()["boost_until"], 0)

    def test_09_curve_points(self):
        self.assertEqual(self.set(SO + "c1_p/Dimming", 50.0), 0)
        self.assertEqual(self.control()["settings"]["curve"],
                         [[40, 50], [46, 32], [52, 48], [59, 76], [65, 100]])
        wait_until(lambda: self.duty() == 14000)                  # 45 C: 35 %
        self.assertNotEqual(self.set(SO + "c2_t/Dimming", 30.0), 0)   # not ascending
        self.assertNotEqual(self.set(SO + "c1_p/Dimming", 150.0), 0)  # outside
        self.assertEqual(self.get(SO + "c2_t/Dimming"), 46)

    def test_10_quiet_time(self):
        h = time.localtime().tm_hour
        self.assertEqual(self.set(SO + "quiet_start/Dimming", h), 0)
        self.assertEqual(self.set(SO + "quiet_end/Dimming", (h + 1) % 24), 0)
        self.assertEqual(self.set(SO + "quiet_max/Dimming", 25), 0)
        self.assertEqual(self.set(SO + "quiet_on/State", 1), 0)
        wait_until(lambda: self.duty() == 10000)                  # 35 % -> 25 %
        wait_until(lambda: self.fan_mode() == "quiet")
        self.assertEqual(self.get("/Fan/QuietActive"), 1)
        self.assertEqual(self.set(SO + "quiet_on/State", 0), 0)
        wait_until(lambda: self.duty() == 14000)

    def test_11_invalid_values_rejected(self):
        self.assertNotEqual(self.set(FAN + "/Dimming", 150.0), 0)
        self.assertNotEqual(self.set(FAN + "/Settings/Type", 1), 0)
        self.assertNotEqual(self.set("/CustomName", "x" * 40), 0)
        self.assertNotEqual(self.set(FAN + "/State", 5), 0)
        self.assertNotEqual(self.set("/ProductName", "new"), 0)   # not writable
        self.assertNotEqual(self.set(MODE + "/Dimming", 3), 0)
        self.assertNotEqual(self.set(MODE + "/Dimming", 0.5), 0)
        self.assertNotEqual(self.set(SO + "pid_max/Dimming", 10.0), 0)  # below minimum 20
        self.assertNotEqual(self.set(SO + "quiet_start/Dimming", 7.5), 0)
        self.assertNotEqual(self.set(SO + "c1_t/Settings/Group", "x"), 0)
        self.assertNotEqual(self.set(SO + "c1_t/Settings/CustomName", "x"), 0)
        time.sleep(1.5)
        self.assertEqual(self.duty(), 14000)

    def test_12_text_values_from_cli(self):
        # the 'dbus' tool on Venus OS sends numbers as text
        self.assertEqual(self.set(FAN + "/Dimming", "60"), 0)
        wait_until(lambda: self.duty() == 24000)                  # 60 %
        wait_until(lambda: isinstance(self.get(FAN + "/Dimming"), dbus.Double))
        self.assertEqual(self.get_text(FAN + "/Dimming"), "60 %")
        self.assertNotEqual(self.set(FAN + "/Dimming", "lots"), 0)
        self.assertEqual(self.set(MODE + "/Dimming", "0"), 0)
        wait_until(lambda: self.control()["mode"] == "curve")
        wait_until(lambda: isinstance(self.get(MODE + "/Dimming"), dbus.Int32))
        self.assertEqual(self.set(SO + "pid_kp/Dimming", "7.5"), 0)
        wait_until(lambda: isinstance(self.get(SO + "pid_kp/Dimming"), dbus.Double))
        wait_until(lambda: self.duty() == 14000)

    def test_13_settings_persist_across_restart(self):
        self.assertEqual(self.set("/CustomName", "Pi Fan"), 0)
        self.assertEqual(self.set(FAN + "/Settings/Group", "Technics"), 0)
        self.assertEqual(self.get(MODE + "/Settings/Group"), "Technics")
        self.assertEqual(self.get(TEMP + "/Settings/Group"), "Technics")
        self.assertEqual(self.get(SO + "pid_kp/Settings/Group"), "Fan PID")
        self.assertEqual(self.set(SO + "c1_p/Settings/ShowUIControl", 0), 0)   # visible tile
        self.assertEqual(self.get(SO + "c2_t/Settings/ShowUIControl"), 0)
        self.assertEqual(self.get(FAN + "/Settings/ShowUIControl"), 1)
        self.assertEqual(self.get(SO + "settings/State"), 0)            # toggle follows
        self.assertEqual(self.set(SO + "boost_min/Dimming", 5), 0)
        self.stop("dbus")
        wait_until(lambda: SERVICE not in self.bus.list_names())
        self.start("dbus", "ventus-dbus.py")
        wait_until(lambda: SERVICE in self.bus.list_names())
        self.assertEqual(self.get("/CustomName"), "Pi Fan")
        self.assertEqual(self.get(BOOST + "/Settings/Group"), "Technics")
        self.assertEqual(self.get(SO + "pid_target/Dimming"), 40)
        self.assertEqual(self.get(SO + "pid_kp/Dimming"), 7.5)
        self.assertEqual(self.get(SO + "c1_p/Dimming"), 50)
        self.assertEqual(self.get(SO + "boost_min/Dimming"), 5)
        self.assertEqual(self.get(SO + "quiet_max/Dimming"), 25)
        self.assertEqual(self.get(SO + "c3_t/Settings/ShowUIControl"), 0)
        self.assertEqual(self.get(MODE + "/Dimming"), 0)
        self.assertEqual(self.duty(), 14000)

    def test_14_bridge_down_fan_keeps_running(self):
        self.stop("dbus")
        self.set_temp(80)
        wait_until(lambda: self.duty() == 40000)                  # emergency without the bridge
        self.set_temp(45)
        wait_until(lambda: self.duty() == 14000)                  # GUI curve still applies
        self.start("dbus", "ventus-dbus.py")
        wait_until(lambda: SERVICE in self.bus.list_names())

    def test_15_stale_status_marks_fault(self):
        self.stop("fand")
        # artificially age the status
        path = self.tmp + "/run/status.json"
        with open(path) as f:
            s = json.load(f)
        s["time"] -= 120
        with open(path, "w") as f:
            json.dump(s, f)
        wait_until(lambda: self.get(FAN + "/Status") == 0x08)
        self.assertEqual(self.get("/Fan/Ok"), 0)
        self.start("fand", "ventus-fand.py")
        wait_until(lambda: self.get(FAN + "/Status") == 0x09)

    def test_gui_state_defaults_come_from_the_conf(self):
        code = ("import importlib.util, sys;"
                "s = importlib.util.spec_from_file_location('d', sys.argv[1]);"
                "m = importlib.util.module_from_spec(s); s.loader.exec_module(m);"
                "u = m.UiState('/nonexistent/ui-state.json', 'Fan', 'pid', 30.0);"
                "print(u['mode'], u['percent'])")
        out = subprocess.check_output(
            [sys.executable, "-c", code, os.path.join(DAEMON, "ventus-dbus.py")],
            env=self.env, universal_newlines=True).split()
        self.assertEqual(out, ["pid", "30.0"])


if __name__ == "__main__":
    unittest.main()
