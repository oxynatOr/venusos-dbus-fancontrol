#!/bin/sh
# build-manual.sh - packs the single files for the manual installation
# (install.sh, without SetupHelper) as dist/Ventus-manual-<version>.tar.gz.
# Run in the project folder:  sh tools/build-manual.sh
# Needs dist/ventus-pwm.dtbo (from tools/build-and-test.sh).
set -eu
cd "$(dirname "$0")/.."

VERSION=$(cat package/Ventus/version)
OUT=dist/ventus-manual

[ -f dist/ventus-pwm.dtbo ] || { echo "File missing: dist/ventus-pwm.dtbo"; exit 1; }

rm -rf "$OUT"
mkdir -p "$OUT/gui-v1"
cp daemon/ventus-fand.py daemon/ventus-dbus.py daemon/ventus.conf "$OUT/"
cp scripts/check.sh scripts/install.sh scripts/uninstall.sh scripts/status.sh "$OUT/"
cp dist/ventus-pwm.dtbo "$OUT/"
cp gui-v1/*.qml gui-v1/gui-v1.sh "$OUT/gui-v1/"
cp -R daemon/service daemon/service-dbus "$OUT/"
chmod 755 "$OUT"/*.py "$OUT"/*.sh "$OUT/gui-v1/gui-v1.sh" \
	"$OUT"/service/run "$OUT"/service/log/run "$OUT"/service-dbus/run "$OUT"/service-dbus/log/run

tar -C dist --owner=0 --group=0 -czf "dist/Ventus-manual-$VERSION.tar.gz" ventus-manual
echo "Archive: dist/Ventus-manual-$VERSION.tar.gz"
