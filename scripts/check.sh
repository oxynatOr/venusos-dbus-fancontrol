#!/bin/sh
# check.sh - checks on the Pi (Venus OS) whether everything needed for ventus is there.
# Changes nothing. Usage: sh check.sh  (usable before and after the installation)

ok()   { echo "  [OK]    $*"; }
warn() { echo "  [WARN]  $*"; }
bad()  { echo "  [MISSING] $*"; FAIL=1; }
FAIL=0
INSTALLED=0
[ -f /u-boot/overlays/ventus-pwm.dtbo ] && INSTALLED=1
# SetupHelper package (/data/Ventus) or manual installation (/data/ventus)
if [ -f /data/Ventus/setup ]; then
	PKG=1; SERVICES="Ventus VentusDbus"
else
	PKG=0; SERVICES="ventus ventus-dbus"
fi

echo "Kernel: $(uname -r)"
[ -f /opt/victronenergy/version ] && echo "Venus OS: $(head -n2 /opt/victronenergy/version | tr '\n' ' ')"
MODEL=$(tr -d '\0' < /proc/device-tree/model 2>/dev/null)
case "$MODEL" in
	*"Raspberry Pi 4"*) ok "Model: $MODEL" ;;
	*) warn "No Raspberry Pi 4 detected: $MODEL" ;;
esac

echo
echo "Kernel and sysfs:"
if [ -d /sys/module/pwm_bcm2835 ] || modinfo pwm_bcm2835 >/dev/null 2>&1; then
	ok "PWM driver pwm_bcm2835"
else
	bad "PWM driver pwm_bcm2835"
fi
if [ -d /sys/class/pwm/pwmchip0 ]; then
	ok "/sys/class/pwm/pwmchip0 present"
elif [ "$INSTALLED" -eq 1 ]; then
	bad "/sys/class/pwm/pwmchip0 missing despite the overlay - after a reboot? dmesg | grep -i pwm"
else
	echo "  [--]    /sys/class/pwm/pwmchip0 only appears with the overlay (after install + reboot)"
fi
[ -e /sys/class/gpio/export ] && ok "GPIO sysfs for the tacho" || bad "GPIO sysfs (/sys/class/gpio) missing, tacho cannot be measured"
[ -r /sys/class/thermal/thermal_zone0/temp ] \
	&& ok "CPU temperature: $(awk '{printf "%.1f C", $1/1000}' /sys/class/thermal/thermal_zone0/temp)" \
	|| bad "CPU temperature not readable"
SYM=/proc/device-tree/__symbols__
for s in gpio pwm; do
	[ -e "$SYM/$s" ] && ok "DT label $s" || bad "DT label $s missing"
done

echo
echo "Runtime:"
if command -v python3 >/dev/null 2>&1; then
	ok "$(python3 --version 2>&1)"
else
	bad "python3 missing"
fi
command -v multilog >/dev/null 2>&1 && ok "multilog" || warn "multilog missing (only logging affected)"
[ -d /service ] && ok "/service (daemontools)" || bad "/service missing"
if python3 -c "import dbus; from gi.repository import GLib" 2>/dev/null; then
	ok "python3-dbus and GLib (for the Venus OS display)"
else
	warn "python3-dbus/GLib missing: no display in Venus OS, control still works"
fi
VELIB=""
for p in /opt/victronenergy/dbus-systemcalc-py/ext/velib_python /data/velib_python; do
	[ -f "$p/vedbus.py" ] && { VELIB=$p; break; }
done
[ -n "$VELIB" ] && ok "velib_python: $VELIB" || warn "velib_python not found: no display in Venus OS"

echo
echo "Boot configuration (/u-boot/config.txt):"
CFG=/u-boot/config.txt
if [ -f "$CFG" ]; then
	grep -nE '^[[:space:]]*#?[[:space:]]*(\(ventus\) )?dtoverlay=(pwm|pwm-2chan|ventus-fan|ventus-pwm|gpio-fan)' "$CFG" | sed 's/^/    /'
	grep -qE '^[[:space:]]*dtoverlay=pwm(-2chan)?(,|$)' "$CFG" \
		&& warn "old 'dtoverlay=pwm' active, the installation comments it out"
	grep -qE '^[[:space:]]*dtoverlay=ventus-fan' "$CFG" \
		&& warn "'dtoverlay=ventus-fan' (needs pwm-fan) present, the installation removes it"
else
	bad "$CFG not found"
fi

echo
echo "Service:"
if [ "$INSTALLED" -eq 1 ]; then
	grep -q '^dtoverlay=ventus-pwm' "$CFG" && ok "dtoverlay=ventus-pwm present" || bad "dtoverlay=ventus-pwm missing in config.txt"
	if [ "$PKG" -eq 1 ]; then
		V=/etc/venus/installedVersion-Ventus
		[ -f "$V" ] && ok "SetupHelper package Ventus $(cat "$V") installed" \
			|| bad "Package Ventus is in /data but not installed (PackageManager or: /data/Ventus/setup install)"
		grep -q '# ventus' /data/rc.local 2>/dev/null \
			&& warn "/data/rc.local still starts the manual installation, reinstalling the package cleans this up"
	else
		grep -q 'ventus' /data/rc.local 2>/dev/null && ok "autostart in /data/rc.local" || bad "autostart in /data/rc.local missing"
	fi
	for s in $SERVICES; do
		if [ -e "/service/$s" ]; then
			ok "/service/$s: $(svstat "/service/$s" 2>/dev/null | cut -d' ' -f2-)"
		else
			warn "/service/$s missing (appears after installation or reboot)"
		fi
	done
	if command -v dbus >/dev/null 2>&1; then
		N=$(dbus -y com.victronenergy.switch.ventus /CustomName GetValue 2>/dev/null)
		[ -n "$N" ] && ok "D-Bus: com.victronenergy.switch.ventus ($N)" \
			|| warn "D-Bus service com.victronenergy.switch.ventus not reachable"
	fi
else
	echo "  [--]    not installed yet"
fi
OLD=$(ps | grep -iE 'RpiFanControl|pwm_sysfs|fan_control' | grep -v grep)
[ -n "$OLD" ] && { warn "old fan services are running:"; echo "$OLD" | sed 's/^/    /'; }

echo
if [ "$FAIL" -eq 0 ]; then
	echo "Result: everything is fine."
else
	echo "Result: something is missing, see [MISSING]."
fi
exit "$FAIL"
