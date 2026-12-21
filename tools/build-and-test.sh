#!/bin/sh
# Runs in the container ventus-dtc. /src = project (read-only), /out = result, /cache = Pi DTB.
# Compiles both overlays and applies them to the real Pi 4 base DTB.
set -eu

OUT=/out
BASE=/cache/bcm2711-rpi-4-b.dtb
BASE_URL=https://github.com/raspberrypi/firmware/raw/master/boot/bcm2711-rpi-4-b.dtb
[ -s "$BASE" ] || curl -fsSL -o "$BASE" "$BASE_URL"

build() {
	name=$1
	echo "== $name: compile"
	dtc -@ -Wno-unit_address_vs_reg -I dts -O dtb -o "$OUT/$name.dtbo" "/src/overlay/$name-overlay.dts"
	echo "== $name: apply to bcm2711-rpi-4-b.dtb"
	fdtoverlay -i "$BASE" -o "$OUT/test-$name.dtb" "$OUT/$name.dtbo"
}

# Plan B (Venus OS, kernel without pwm-fan)
build ventus-pwm
M="$OUT/test-ventus-pwm.dtb"
PWMP=$(fdtget "$BASE" /__symbols__ pwm)
GPIOP=$(fdtget "$BASE" /__symbols__ gpio)
echo "  pwm status   : $(fdtget "$M" "$PWMP" status)"
echo "  pwm pinctrl-0: $(fdtget "$M" "$PWMP" pinctrl-0)"
echo "  pwm-pins ph  : $(fdtget "$M" "$GPIOP/nf_pwm_pins" phandle)  pins=$(fdtget "$M" "$GPIOP/nf_pwm_pins" brcm,pins) func=$(fdtget "$M" "$GPIOP/nf_pwm_pins" brcm,function)"
echo "  tach-pins ph : $(fdtget "$M" "$GPIOP/nf_tach_pins" phandle)  pins=$(fdtget "$M" "$GPIOP/nf_tach_pins" brcm,pins) pull=$(fdtget "$M" "$GPIOP/nf_tach_pins" brcm,pull)"
fdtget "$OUT/ventus-pwm.dtbo" /__overrides__ tach_pin >/dev/null && echo "  override tach_pin ok"

# Variant for kernels with pwm-fan (not Venus OS 5.10)
build ventus-fan
echo "  fan compat   : $(fdtget "$OUT/test-ventus-fan.dtb" /ventus compatible)"
echo "== done"
