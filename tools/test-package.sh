#!/bin/bash
# test-package.sh - tests the SetupHelper package Ventus in a simulated
# Venus OS environment (container ventus-pkg-test, as root). Expects:
#   /opt/SetupHelper          kwindrem/SetupHelper
#   /pkg/Ventus-v*.tar.gz      built package (read-only)
# Cases: fresh install, reinstall, Venus OS update, uninstall,
#        takeover of a manual installation.
set -u
# this script deletes /data, /u-boot, /service ... : only inside the test container
if [ ! -f /.dockerenv ] && [ ! -f /run/.containerenv ]; then
	echo "This script must run in the test container (see docs/development.md)"
	exit 1
fi
FAILS=0
pass() { echo "  ok   $*"; }
fail() { echo "  FAIL $*"; FAILS=$((FAILS+1)); }
check() { local d="$1"; shift; if "$@"; then pass "$d"; else fail "$d"; fi; }

CFG=/u-boot/config.txt
SETUP=/data/Ventus/setup
OPT=/data/setupOptions/Ventus

fresh_venus() {
	pkill svscan 2>/dev/null; pkill supervise 2>/dev/null; pkill multilog 2>/dev/null
	sleep 0.5
	rm -rf /data /u-boot /service /opt/victronenergy /etc/venus /var/log/Ventus* /run/ventus
	mkdir -p /data /u-boot/overlays /service /opt/victronenergy/service /etc/venus
	printf 'v3.60\n202505010000\n' > /opt/victronenergy/version
	mkdir -p /opt/victronenergy/gui/qml
	cp /pkg/PageMain.qml.test /opt/victronenergy/gui/qml/PageMain.qml
	echo raspberrypi4 > /etc/venus/machine
	cp -R /opt/SetupHelper /data/SetupHelper
	# SetupHelper v9 ships ARM programs for patch: replace them with GNU patch on x86
	for p in /data/SetupHelper/patch /data/SetupHelper/patchBookworm; do
		[ -e "$p" ] && printf '#!/bin/sh\nexec /usr/bin/patch "$@"\n' > "$p" && chmod 755 "$p"
	done
	tar -xzf /pkg/Ventus-v*.tar.gz -C /data
	cat > "$CFG" <<-'EOF'
	# Venus OS config.txt (test)
	[pi4]
	arm_boost=1
	dtoverlay=vc4-kms-v3d
	[all]
	enable_uart=1
	dtoverlay=pwm,pin=18,func=2
	EOF
	cp "$CFG" /tmp/config.orig
	(svscan /service > /tmp/svscan.log 2>&1 &)
	sleep 1
}

run_setup() {   # $@ = arguments, sets RC
	"$SETUP" "$@" > /tmp/setup.out 2>&1
	RC=$?
	sed 's/^/       | /' /tmp/setup.out
}

count() { grep -c "$1" "$2" 2>/dev/null || true; }

echo "SetupHelper $(cat /opt/SetupHelper/version), package $(cat /data/Ventus/version 2>/dev/null || tar -xzOf /pkg/Ventus-v*.tar.gz Ventus/version)"

echo
echo "== 1. Fresh installation"
fresh_venus
check "setup is executable" test -x "$SETUP"
run_setup install auto deferReboot
check "exit 123 (reboot needed), was $RC" test "$RC" -eq 123
check "exactly one dtoverlay=ventus-pwm" test "$(count '^dtoverlay=ventus-pwm$' $CFG)" -eq 1
check "Ventus block present" grep -q '^#### Ventus begin' $CFG
check "dtoverlay=pwm commented out" grep -q '^# (ventus) dtoverlay=pwm,pin=18,func=2$' $CFG
check "no active dtoverlay=pwm" test "$(count '^dtoverlay=pwm' $CFG)" -eq 0
check "[pi4] section unchanged" grep -q '^arm_boost=1$' $CFG
check "backup config.txt.bak-Ventus" cmp -s /tmp/config.orig $CFG.bak-Ventus
check "overlay in /u-boot/overlays" cmp -s /data/Ventus/FileSets/VersionIndependent/ventus-pwm.dtbo /u-boot/overlays/ventus-pwm.dtbo
check "overlay marked NO_ORIG" test -e /u-boot/overlays/ventus-pwm.dtbo.NO_ORIG
for s in Ventus VentusDbus; do
	check "service $s in /opt/victronenergy/service" test -x /opt/victronenergy/service/$s/run
	check "service $s in /service" test -x /service/$s/run
done
check "conf in setupOptions" test -f $OPT/ventus.conf
check "conf.default in setupOptions" test -f $OPT/ventus.conf.default
check "state_file points to setupOptions" grep -q "^state_file = $OPT/ui-state.json" $OPT/ventus.conf
check "installedVersion $(cat /data/Ventus/version)" grep -qx "$(cat /data/Ventus/version)" /etc/venus/installedVersion-Ventus
GUIQ=/opt/victronenergy/gui/qml
check "gui-v1: entry in the main menu" test "$(count 'Ventus begin' $GUIQ/PageMain.qml)" -eq 1
check "gui-v1: pages copied" test -f $GUIQ/PageVentus.qml -a -f $GUIQ/PageVentusTimes.qml
sleep 3
check "control service is started by svscan" test -s /var/log/Ventus/current
echo "       Log Ventus (without real sysfs, errors expected):"
head -n3 /var/log/Ventus/current 2>/dev/null | sed 's/^/       | /'
check "control service reads conf from setupOptions" \
	sh -c "ps | grep -v grep | grep -q 'ventus-fand.py -c $OPT/ventus.conf' || grep -q 'ventus' /var/log/Ventus/current"

echo
echo "== 2. Reinstall, nothing changed"
cp $CFG /tmp/config.after1
echo "# own change" >> $OPT/ventus.conf
run_setup install auto deferReboot
check "exit 0 (no reboot), was $RC" test "$RC" -eq 0
check "config.txt unchanged" cmp -s /tmp/config.after1 $CFG
check "own conf is kept" grep -q '^# own change' $OPT/ventus.conf
check "gui-v1: entry still exactly once" test "$(count 'Ventus begin' $GUIQ/PageMain.qml)" -eq 1

echo
echo "== 3. Venus OS update (new rootfs, config.txt and overlays replaced)"
pkill svscan; pkill supervise; pkill multilog; sleep 0.5
rm -rf /opt/victronenergy/service/* /service/* /etc/venus/installedVersion-* /etc/venus/installedModifications
cp /tmp/config.orig $CFG
rm -f /u-boot/overlays/ventus-pwm.dtbo
cp /pkg/PageMain.qml.test $GUIQ/PageMain.qml; rm -f $GUIQ/PageVentus*.qml
(svscan /service > /tmp/svscan.log 2>&1 &)
sleep 1
run_setup reinstall auto deferReboot
check "exit 123 (reboot needed), was $RC" test "$RC" -eq 123
check "dtoverlay=ventus-pwm added again" test "$(count '^dtoverlay=ventus-pwm$' $CFG)" -eq 1
check "overlay back" test -f /u-boot/overlays/ventus-pwm.dtbo
check "services back" test -x /service/Ventus/run -a -x /service/VentusDbus/run
check "gui-v1: hooked in again after the update" sh -c "grep -q 'Ventus begin' $GUIQ/PageMain.qml && test -f $GUIQ/PageVentus.qml"
check "own conf survives" grep -q '^# own change' $OPT/ventus.conf
run_setup reinstall auto deferReboot
check "reinstall with the same version does nothing (exit 0), was $RC" test "$RC" -eq 0

echo
echo "== 4. Uninstall"
run_setup uninstall auto deferReboot
check "exit 123 (reboot needed), was $RC" test "$RC" -eq 123
check "no ventus left active in config.txt" test "$(count '^dtoverlay=ventus' $CFG)" -eq 0
check "block removed" test "$(count 'Ventus' $CFG)" -eq 0
check "old pwm stays commented out" grep -q '^# (ventus) dtoverlay=pwm' $CFG
check "overlay removed" test ! -e /u-boot/overlays/ventus-pwm.dtbo
for s in Ventus VentusDbus; do
	check "service $s removed" test ! -e /service/$s -a ! -e /opt/victronenergy/service/$s
done
check "installedVersion removed" test ! -e /etc/venus/installedVersion-Ventus
check "gui-v1: PageMain.qml back to the original" cmp -s /pkg/PageMain.qml.test $GUIQ/PageMain.qml
check "gui-v1: pages removed" sh -c "! ls $GUIQ/PageVentus*.qml 2>/dev/null | grep -q ."
check "conf is kept" test -f $OPT/ventus.conf
sleep 1
check "no processes left" sh -c "! ps | grep -v grep | grep -q 'ventus'"
run_setup install auto deferReboot
check "fresh install after uninstall (exit 123), was $RC" test "$RC" -eq 123
check "overlay and entry back" sh -c "test -f /u-boot/overlays/ventus-pwm.dtbo && grep -q '^dtoverlay=ventus-pwm$' $CFG"
run_setup uninstall auto deferReboot
check "overlay gone after the second uninstall" test ! -e /u-boot/overlays/ventus-pwm.dtbo

echo
echo "== 5. Takeover of a manual installation (install.sh)"
fresh_venus
mkdir -p /data/ventus/service /data/ventus/service-dbus
cat > /data/ventus/ventus.conf <<-'EOF'
	[control]
	curve = 35:30, 60:100
	[dbus]
	state_file = /data/ventus/ui-state.json
	EOF
echo '{"mode": "manual", "percent": 42}' > /data/ventus/ui-state.json
printf '#!/bin/sh\nsleep 3600\n' > /data/ventus/service/run
printf '#!/bin/sh\nsleep 3600\n' > /data/ventus/service-dbus/run
chmod 755 /data/ventus/service/run /data/ventus/service-dbus/run
cat > /data/rc.local <<-'EOF'
	#!/bin/sh
	echo other line
	ln -sfn /data/ventus/service /service/ventus # ventus
	ln -sfn /data/ventus/service-dbus /service/ventus-dbus # ventus
	EOF
sh /data/rc.local > /dev/null
sed -i 's/^dtoverlay=pwm,pin=18,func=2$/# (ventus) dtoverlay=pwm,pin=18,func=2/' $CFG
printf '[all]\n# ventus: fan NF-A4x10 5V PWM, GPIO18 PWM / GPIO17 tacho\ndtoverlay=ventus-pwm\n' >> $CFG
echo "alt" > /u-boot/overlays/ventus-pwm.dtbo
sleep 6
check "manual service is running beforehand" sh -c "svstat /service/ventus | grep -q ' up '"
run_setup install auto deferReboot
check "exit 123, was $RC" test "$RC" -eq 123
check "rc.local without ventus" test "$(count 'ventus' /data/rc.local)" -eq 0
check "other rc.local line is kept" grep -q '^echo other line' /data/rc.local
check "/service/ventus removed" test ! -e /service/ventus -a ! -e /service/ventus-dbus
check "old comment line removed" test "$(count '^# ventus: fan' $CFG)" -eq 0
check "exactly one dtoverlay=ventus-pwm" test "$(count '^dtoverlay=ventus-pwm$' $CFG)" -eq 1
check "new overlay instead of the old one" cmp -s /data/Ventus/FileSets/VersionIndependent/ventus-pwm.dtbo /u-boot/overlays/ventus-pwm.dtbo
check "no .orig of the old overlay" test ! -e /u-boot/overlays/ventus-pwm.dtbo.orig
check "curve taken over" grep -q '^curve = 35:30, 60:100' $OPT/ventus.conf
check "state_file switched" grep -q "^state_file = $OPT/ui-state.json" $OPT/ventus.conf
check "ui-state taken over" grep -q '"percent": 42' $OPT/ui-state.json
check "/data/ventus stays" test -f /data/ventus/ventus.conf
check "package service runs instead of the manual one" test -x /service/Ventus/run

echo
echo "== 6. Platform lock"
fresh_venus
echo einstein > /etc/venus/machine
run_setup install auto deferReboot
check "install on a non-Pi is refused (exit 253), was $RC" test "$RC" -eq 253
check "config.txt unchanged" cmp -s /tmp/config.orig $CFG

pkill svscan; pkill supervise; pkill multilog
echo
if [ "$FAILS" -eq 0 ]; then echo "ALL TESTS OK"; else echo "$FAILS TEST(S) FAILED"; fi
exit "$FAILS"
