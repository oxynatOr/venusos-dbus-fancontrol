#!/bin/sh
# uninstall.sh - stops the service and removes autostart, overlay and the config.txt entry.
# /data/ventus stays (configuration). Afterwards: reboot
set -e
BOOT=/u-boot
CFG="$BOOT/config.txt"

for s in ventus-dbus ventus; do
	if [ -e "/service/$s" ]; then
		svc -dx "/service/$s" "/service/$s/log" 2>/dev/null || true
		sleep 2
		rm -f "/service/$s"
		echo "Service $s stopped"
	fi
done
rm -rf /run/ventus
[ -f /data/ventus/gui-v1/gui-v1.sh ] && sh /data/ventus/gui-v1/gui-v1.sh remove
[ -f /data/rc.local ] && sed -i '/# ventus/d' /data/rc.local && echo "Autostart removed"

REMOUNTED=0
if ! touch "$BOOT/.rwtest" 2>/dev/null; then
	mount -o remount,rw "$BOOT"
	REMOUNTED=1
fi
rm -f "$BOOT/.rwtest"
cleanup() { sync; [ "$REMOUNTED" -eq 1 ] && mount -o remount,ro "$BOOT" || true; }
trap cleanup EXIT

cp "$CFG" "$CFG.bak-ventus-$(date +%Y%m%d-%H%M%S)"
sed -i -e '/^[[:space:]]*dtoverlay=ventus-pwm/d' -e '/^[[:space:]]*dtoverlay=ventus/d' \
       -e '/^# ventus: fan/d' "$CFG"
rm -f "$BOOT/overlays/ventus-pwm.dtbo" "$BOOT/overlays/ventus-fan.dtbo"
echo "Overlay removed. Commented-out old lines ('# (ventus) ...') are left in place."
echo "Configuration stays in /data/ventus (delete: rm -rf /data/ventus)"
echo "Now reboot: reboot"
