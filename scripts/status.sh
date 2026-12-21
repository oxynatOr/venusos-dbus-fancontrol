#!/bin/sh
# status.sh - shows temperature, PWM and speed of the ventus-fand service.
# Usage: sh status.sh       once (with service and log info)
#        sh status.sh -w    continuously every 2 s (Ctrl+C quits)

STATUS=/run/ventus/status.json
# SetupHelper package (/data/Ventus) or manual installation (/data/ventus)
if [ -f /data/Ventus/setup ]; then
	SERVICES="Ventus VentusDbus"; LOG=/var/log/Ventus/current
else
	SERVICES="ventus ventus-dbus"; LOG=/var/log/ventus/current
fi

line() {
	if [ ! -f "$STATUS" ]; then
		echo "No status ($STATUS) - is the service running? svstat /service/${SERVICES%% *}"
		return 1
	fi
	python3 - "$STATUS" <<'EOF'
import json, sys, time
s = json.load(open(sys.argv[1]))
age = int(time.time()) - s.get("time", 0)
t = s.get("cpu_temp_c")
e = s.get("effective_temp_c")
rpm = s.get("rpm")
ok = s.get("fan_ok")
src = "/Venus OS" if s.get("source") == "ui" else ""
print("CPU %s C%s | %-17s | PWM %5.1f %% | %s rpm%s%s" % (
    "?" if t is None else "%.1f" % t,
    "" if e is None or t is None or abs(e - t) < 0.05 else " (holding %.1f)" % e,
    "%s%s" % (s.get("mode"), src), s.get("percent", 0),
    "-" if rpm is None else rpm,
    "" if ok is not False else "  !! FAN STOPPED?",
    "" if age < 30 else "  (status %d s old)" % age))
EOF
}

if [ "$1" = "-w" ]; then
	while :; do line; sleep 2; done
else
	for s in $SERVICES; do
		[ -e "/service/$s" ] && echo "$s: $(svstat "/service/$s" 2>/dev/null | cut -d' ' -f2-)"
	done
	P=/sys/class/pwm/pwmchip0/pwm0
	[ -d "$P" ] && echo "PWM:    period=$(cat $P/period) duty=$(cat $P/duty_cycle) enable=$(cat $P/enable)"
	line
	if [ -f "$LOG" ]; then
		echo "Log (last 5):"
		tail -n5 "$LOG" | (command -v tai64nlocal >/dev/null && tai64nlocal || cat) | sed 's/^/  /'
	fi
fi
