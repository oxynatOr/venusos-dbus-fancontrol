#!/bin/bash
# gui-v1.sh - hooks the "Fan" page into the classic GUI (gui-v1)
#
#   gui-v1.sh install   copy the pages, add the main menu entry, restart the GUI
#   gui-v1.sh remove    undo everything
#   gui-v1.sh status    shows whether the entry is present
#
# Repeatable: if everything is already in place, install changes nothing (and
# does not restart the GUI). A Venus OS update replaces /opt/victronenergy, so
# /data/rc.local or the SetupHelper package calls "install" again after every
# start or update.
#
# Environment variables (for tests):
#   VENTUS_GUI_QML     directory of the gui-v1 QML files
#   VENTUS_NO_RESTART  1 = do not restart the GUI, do not switch the file system

set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
QML="${VENTUS_GUI_QML:-/opt/victronenergy/gui/qml}"
MAIN="$QML/PageMain.qml"
PAGES="PageVentus.qml PageVentusSettings.qml PageVentusCurve.qml PageVentusPid.qml PageVentusTimes.qml"
BEGIN="//// Ventus begin"
END="//// Ventus end"
ANCHOR="id: menuNotifications"
GUILOG="${VENTUS_GUI_LOG:-/var/log/gui/current}"
FAILED="${VENTUS_FAILED_FILE:-$HERE/.gui-v1-failed}"
RESTARTED=0
GUILOG_START=0
changed=false

log() { echo "gui-v1: $*"; }

remount_rw() {
	[ "${VENTUS_NO_RESTART:-0}" = 1 ] && return 0
	# the root file system is read-only on Venus OS
	if [ -x /opt/victronenergy/swupdate-scripts/remount-rw.sh ]; then
		/opt/victronenergy/swupdate-scripts/remount-rw.sh >/dev/null 2>&1
	else
		mount -o remount,rw / 2>/dev/null
	fi
	return 0
}

restart_gui() {
	RESTARTED=0
	[ "${VENTUS_NO_RESTART:-0}" = 1 ] && return 0
	GUILOG_START=$(wc -l < "$GUILOG" 2>/dev/null || echo 0)
	if [ -n "${VENTUS_GUI_RESTART_CMD:-}" ]; then
		# for tests only
		sh -c "$VENTUS_GUI_RESTART_CMD"
		RESTARTED=1
	elif [ -e /service/gui ]; then
		log "restarting GUI v1 (/service/gui)"
		svc -t /service/gui
		RESTARTED=1
	elif [ -e /service/start-gui ]; then
		# only restart when gui-v2 is not running
		local v
		v="$(dbus -y com.victronenergy.settings /Settings/Gui/RunningVersion GetValue 2>/dev/null)"
		if [ "$v" != "2" ]; then
			log "restarting GUI v1 (/service/start-gui)"
			svc -t /service/start-gui
			RESTARTED=1
		else
			log "gui-v2 active: the page appears as soon as gui-v1 (classic) runs"
		fi
	fi
}

# After the restart, waits for "loading QML files ..." in the GUI log.
# Returns 1 only if the GUI definitely failed to load.
gui_loaded_ok() {
	[ "$RESTARTED" = 1 ] && [ -f "$GUILOG" ] || return 0
	local i=0 start new
	while [ $i -lt "${VENTUS_GUI_WAIT:-90}" ]; do
		start=$GUILOG_START
		[ "$(wc -l < "$GUILOG")" -lt "$start" ] && start=0   # log rotated
		new="$(tail -n +"$((start + 1))" "$GUILOG" | grep -m1 'loading QML files')"
		case "$new" in
			*succeeded*) log "GUI loaded the pages"; return 0 ;;
			*failed*)
				log "ERROR: GUI could not load the pages:"
				tail -n +"$((start + 1))" "$GUILOG" | grep -i -E 'Ventus|unavailable|not installed|error' \
					| tail -n 6 | sed 's/^/gui-v1:   /'
				return 1 ;;
		esac
		sleep 1
		i=$((i + 1))
	done
	log "Note: no result in the GUI log after ${VENTUS_GUI_WAIT:-90} s"
	return 0
}

fingerprint() {
	{ cat "$MAIN.orig-Ventus" 2>/dev/null || cat "$MAIN"; for p in $PAGES; do cat "$HERE/$p"; done; } \
		| md5sum | cut -d' ' -f1
}

# Write the page with the import lines of the existing PageMain.qml
# (gui-v1 up to v3.6x: QtQuick 1.1 / Qt4, newer versions: Qt5)
page_for_device() {
	local qt velib
	qt="$(grep -m1 -E '^import QtQuick [0-9.]+[[:space:]]*$' "$MAIN")"
	velib="$(grep -m1 -E '^import com\.victron\.velib ' "$MAIN")"
	VENTUS_QT="$qt" VENTUS_VELIB="$velib" awk '
		/^import QtQuick [0-9.]+[ \t]*$/ && ENVIRON["VENTUS_QT"] != "" { print ENVIRON["VENTUS_QT"]; next }
		/^import com\.victron\.velib / && ENVIRON["VENTUS_VELIB"] != "" { print ENVIRON["VENTUS_VELIB"]; next }
		{ print }' "$HERE/$1"
}

menu_block() {
	cat <<'EOF'
			//// Ventus begin
			MbSubMenu {
				id: menuVentus
				description: "Fan"
				item: VBusItem { value: menuVentus.subpage.summary }
				subpage: PageVentus { }
			}
			//// Ventus end

EOF
}

has_block() { grep -qF "$BEGIN" "$MAIN"; }

insert_block() {
	# Insert the block before the "MbSubMenu {" line that is followed by "id: menuNotifications"
	local tmp="$MAIN.ventus-tmp" block
	block="$(menu_block)"
	if ! VENTUS_BLOCK="$block" awk -v anchor="$ANCHOR" '
		{ lines[NR] = $0 }
		$0 ~ anchor && !done { if (NR > 1 && lines[NR-1] ~ /MbSubMenu[ \t]*\{/) { at = NR - 1; done = 1 } }
		END {
			if (!done) exit 3
			for (i = 1; i <= NR; i++) { if (i == at) print ENVIRON["VENTUS_BLOCK"]; print lines[i] }
		}' "$MAIN" > "$tmp"; then
		rm -f "$tmp"
		return 1
	fi
	replace_main "$tmp"
}

# Replace PageMain.qml atomically (rename on the same filesystem), keeping
# its permissions. A power loss then never leaves a truncated file.
replace_main() {
	local tmp="$1" mode
	mode="$(stat -c %a "$MAIN" 2>/dev/null)"
	chmod "${mode:-644}" "$tmp" && mv "$tmp" "$MAIN"
}

remove_block() {
	local tmp="$MAIN.ventus-tmp"
	# Remove the block together with the blank line after it
	awk -v b="$BEGIN" -v e="$END" '
		index($0, b) { skip = 1; next }
		skip && index($0, e) { skip = 0; eat = 1; next }
		skip { next }
		eat && /^[ \t]*$/ { eat = 0; next }
		{ eat = 0; print }' "$MAIN" > "$tmp" && replace_main "$tmp"
}

unhook() {
	has_block && remove_block
	local p
	for p in $PAGES; do rm -f "$QML/$p"; done
	rm -f "$MAIN.orig-Ventus"
}

do_install() {
	if [ ! -f "$MAIN" ]; then
		log "no classic GUI found ($MAIN) - skipped"
		return 0
	fi
	if ! has_block && ! grep -qF "$ANCHOR" "$MAIN"; then
		log "ERROR: hook point '$ANCHOR' not in $MAIN - unknown GUI version"
		return 1
	fi
	# If exactly this combination has failed before, do not try again
	# (otherwise the GUI restarts twice at every system start)
	if [ -f "$FAILED" ] && [ "$(cat "$FAILED")" = "$(fingerprint)" ]; then
		log "skipped: this version of the page did not run on this GUI (rm $FAILED to force)"
		return 1
	fi
	remount_rw
	local p tmp
	for p in $PAGES; do
		tmp="$QML/$p.ventus-tmp"
		page_for_device "$p" > "$tmp" || { rm -f "$tmp"; return 1; }
		if cmp -s "$tmp" "$QML/$p"; then
			rm -f "$tmp"
		else
			mv "$tmp" "$QML/$p" || return 1
			changed=true
		fi
	done
	if ! has_block; then
		[ -f "$MAIN.orig-Ventus" ] || cp "$MAIN" "$MAIN.orig-Ventus"
		insert_block || { log "ERROR: entry could not be inserted"; return 1; }
		changed=true
	fi
	$changed || return 0
	log "Fan page hooked in"
	restart_gui
	if ! gui_loaded_ok; then
		fingerprint > "$FAILED"
		unhook
		log "Page removed again, restarting the GUI with the original"
		restart_gui
		return 1
	fi
	rm -f "$FAILED"
	return 0
}

do_remove() {
	[ -f "$MAIN" ] || return 0
	local p any=false
	has_block && any=true
	for p in $PAGES; do [ -e "$QML/$p" ] && any=true; done
	$any || return 0
	remount_rw
	unhook
	log "Fan page removed"
	restart_gui
	return 0
}

case "${1:-}" in
	install) do_install ;;
	remove|uninstall) rm -f "$FAILED"; do_remove ;;
	status)
		if [ -f "$MAIN" ] && has_block; then echo "hooked in"; else echo "not hooked in"; fi ;;
	*) echo "Usage: $0 install|remove|status" >&2; exit 2 ;;
esac
