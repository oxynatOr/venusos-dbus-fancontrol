#!/bin/sh
# install.sh - installs ventus (overlay + service) on Venus OS, Raspberry Pi 4.
# Run in the unpacked dist folder:  sh install.sh
# Afterwards: reboot
#
#   /data/ventus/                       service, configuration, scripts
#   /u-boot/overlays/ventus-pwm.dtbo    overlay (PWM on GPIO18, pull-up on GPIO17)
#   /u-boot/config.txt                  + dtoverlay=ventus-pwm  (a backup is made)
#   /data/rc.local                      + autostart of both services
#   Services: ventus (control), ventus-dbus (display in Venus OS)
#   /opt/victronenergy/gui/qml          + page "Fan" (classic GUI)

set -e
HERE=$(cd "$(dirname "$0")" && pwd)
DEST=/data/ventus
BOOT=/u-boot
CFG="$BOOT/config.txt"
RCLOCAL=/data/rc.local
MARK="# ventus"

for f in ventus-pwm.dtbo ventus-fand.py ventus-dbus.py ventus.conf \
         service/run service/log/run service-dbus/run service-dbus/log/run; do
	[ -f "$HERE/$f" ] || { echo "File missing: $HERE/$f"; exit 1; }
done
[ -f "$CFG" ] || { echo "$CFG not found"; exit 1; }
if [ -f /etc/venus/installedVersion-Ventus ]; then
	echo "The SetupHelper package Ventus is installed. Please use the package"
	echo "(PackageManager in Venus OS or: /data/Ventus/setup), not install.sh."
	exit 1
fi

echo "== Files to $DEST"
mkdir -p "$DEST/service/log" "$DEST/service-dbus/log"
if [ "$HERE" != "$DEST" ]; then
	cp "$HERE/ventus-fand.py" "$HERE/ventus-dbus.py" "$HERE/ventus-pwm.dtbo" "$DEST/"
	for s in check.sh install.sh uninstall.sh status.sh; do
		[ -f "$HERE/$s" ] && cp "$HERE/$s" "$DEST/"
	done
	if [ -d "$HERE/gui-v1" ]; then
		mkdir -p "$DEST/gui-v1"
		cp "$HERE"/gui-v1/* "$DEST/gui-v1/"
	fi
	for d in service service-dbus; do
		cp "$HERE/$d/run" "$DEST/$d/run"
		cp "$HERE/$d/log/run" "$DEST/$d/log/run"
	done
	if [ -f "$DEST/ventus.conf" ]; then
		cp "$HERE/ventus.conf" "$DEST/ventus.conf.new"
		echo "   existing ventus.conf is kept, new template: ventus.conf.new"
		grep -q '^\[dbus\]' "$DEST/ventus.conf" || \
			echo "   Note: [dbus] is missing in your conf, the defaults apply (see .new)"
	else
		cp "$HERE/ventus.conf" "$DEST/"
	fi
fi
chmod 755 "$DEST/ventus-fand.py" "$DEST/ventus-dbus.py" "$DEST"/*.sh \
	"$DEST/service/run" "$DEST/service/log/run" "$DEST/service-dbus/run" "$DEST/service-dbus/log/run"

echo "== Overlay and config.txt"
REMOUNTED=0
if ! touch "$BOOT/.rwtest" 2>/dev/null; then
	mount -o remount,rw "$BOOT"
	REMOUNTED=1
fi
rm -f "$BOOT/.rwtest"
cleanup() { sync; [ "$REMOUNTED" -eq 1 ] && mount -o remount,ro "$BOOT" || true; }
trap cleanup EXIT

STAMP=$(date +%Y%m%d-%H%M%S)
cp "$CFG" "$CFG.bak-ventus-$STAMP"
echo "   Backup: $CFG.bak-ventus-$STAMP"
cp "$DEST/ventus-pwm.dtbo" "$BOOT/overlays/ventus-pwm.dtbo"
rm -f "$BOOT/overlays/ventus-fan.dtbo"

TMP="$CFG.tmp-ventus"
# comment out an old pwm overlay, remove own old entries
sed -e 's/^\([[:space:]]*dtoverlay=pwm\(-2chan\)\{0,1\}\(,.*\)\{0,1\}\)$/# (ventus) \1/' \
    -e '/^[[:space:]]*dtoverlay=ventus/d' \
    -e '/^[[:space:]]*dtoverlay=ventus-pwm/d' \
    -e '/^# ventus: fan/d' \
    "$CFG" > "$TMP"
{
	cat "$TMP"
	[ -n "$(tail -c1 "$TMP")" ] && echo
	echo "[all]"
	echo "# ventus: fan NF-A4x10 5V PWM, GPIO18 PWM / GPIO17 tacho"
	echo "dtoverlay=ventus-pwm"
} > "$TMP.2"
awk 'NR>1 && $0=="[all]" && prev=="[all]" {next} {print; prev=$0}' "$TMP.2" > "$TMP.3"
grep -q '^dtoverlay=ventus-pwm$' "$TMP.3" || { rm -f "$TMP" "$TMP.2" "$TMP.3"; echo "Error, config.txt unchanged"; exit 1; }
mv "$TMP.3" "$CFG"
rm -f "$TMP" "$TMP.2"
grep -nE 'dtoverlay=(pwm|ventus)' "$CFG" | sed 's/^/   /'

echo "== Autostart in $RCLOCAL"
if [ ! -f "$RCLOCAL" ]; then
	printf '#!/bin/sh\n' > "$RCLOCAL"
fi
sed -i "/$MARK/d" "$RCLOCAL"
echo "ln -sfn $DEST/service /service/ventus $MARK" >> "$RCLOCAL"
echo "ln -sfn $DEST/service-dbus /service/ventus-dbus $MARK" >> "$RCLOCAL"
if [ -f "$DEST/gui-v1/gui-v1.sh" ]; then
	# in the background: waiting for the GUI must not delay the rest of rc.local
	echo "sh $DEST/gui-v1/gui-v1.sh install >/dev/null 2>&1 & $MARK" >> "$RCLOCAL"
fi
chmod 755 "$RCLOCAL"
grep -n "$MARK" "$RCLOCAL" | sed 's/^/   /'

echo "== Classic GUI (gui-v1)"
if [ -f "$DEST/gui-v1/gui-v1.sh" ]; then
	sh "$DEST/gui-v1/gui-v1.sh" install || echo "   Note: page not hooked in, control keeps running anyway"
fi

# on an update, restart running services with the new files
for s in ventus ventus-dbus; do
	if [ -e "/service/$s" ] && command -v svc >/dev/null 2>&1; then
		svc -t "/service/$s" && echo "   /service/$s restarted"
	fi
done

echo
echo "Done. On the first install, reboot: reboot"
echo "Then check:  sh $DEST/check.sh  and  sh $DEST/status.sh -w"
