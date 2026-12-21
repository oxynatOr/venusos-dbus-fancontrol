#!/bin/sh
# build-package.sh - assembles the SetupHelper package dist/Ventus
# and packs it as dist/Ventus-<version>.tar.gz.
# Run in the project folder:  sh tools/build-package.sh
# Overlay source: dist/ventus-pwm.dtbo (from tools/build-and-test.sh)
set -eu
cd "$(dirname "$0")/.."

SRC=package/Ventus
OUT=dist/Ventus
VERSION=$(cat "$SRC/version")

for f in dist/ventus-pwm.dtbo daemon/ventus-fand.py daemon/ventus-dbus.py \
         daemon/ventus.conf scripts/check.sh scripts/status.sh gui-v1/gui-v1.sh gui-v1/PageVentus.qml; do
	[ -f "$f" ] || { echo "File missing: $f"; exit 1; }
done

rm -rf "$OUT"
mkdir -p "$OUT/FileSets/VersionIndependent"
cp -R "$SRC/." "$OUT/"
cp daemon/ventus-fand.py daemon/ventus-dbus.py scripts/check.sh scripts/status.sh "$OUT/"
cp dist/ventus-pwm.dtbo "$OUT/FileSets/VersionIndependent/"
mkdir -p "$OUT/gui-v1"
cp gui-v1/*.qml gui-v1/gui-v1.sh "$OUT/gui-v1/"
# keep the UI state in the setupOptions folder (survives package updates)
sed -e 's#/data/ventus/ui-state.json#/data/setupOptions/Ventus/ui-state.json#' \
	daemon/ventus.conf > "$OUT/ventus.conf"
grep -q '/data/setupOptions/Ventus/ui-state.json' "$OUT/ventus.conf" \
	|| { echo "state_file in ventus.conf not replaced"; exit 1; }

chmod 755 "$OUT/setup" "$OUT/gui-v1/gui-v1.sh" "$OUT"/*.py "$OUT"/*.sh "$OUT"/services/*/run "$OUT"/services/*/log/run
chmod 644 "$OUT/version" "$OUT/ventus.conf" "$OUT/FileSets/VersionIndependent/ventus-pwm.dtbo"

tar -C dist --owner=0 --group=0 -czf "dist/Ventus-$VERSION.tar.gz" Ventus
echo "Package: $OUT  ($VERSION)"
echo "Archive: dist/Ventus-$VERSION.tar.gz"
