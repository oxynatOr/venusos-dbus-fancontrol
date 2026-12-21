---
title: Installation
nav_order: 2
---

# Installation on Venus OS

[← Home](index.md)

There are two ways. The **SetupHelper package** is recommended: SetupHelper (kwindrem) reinstalls it automatically after every Venus OS update. SetupHelper must be installed first for this.

## A. SetupHelper package `Ventus` (recommended)

1. Download `Ventus-v0.1.0.tar.gz` from the [Releases page](https://github.com/oxynatOr/venusos-dbus-fancontrol/releases) (or build it yourself, see [Development](development.md)), copy it to the Pi and unpack it into `/data`:
   ```
   scp Ventus-v0.1.0.tar.gz root@<venus-ip>:/data/
   ssh root@<venus-ip> "tar -xzf /data/Ventus-v0.1.0.tar.gz -C /data && rm /data/Ventus-v0.1.0.tar.gz"
   ```
   Please use the archive and do not copy the unpacked folder around on its own: only the archive keeps the execute permissions.
2. Install, in one of two ways:
   - in Venus OS: *Settings → PackageManager → Active packages → Ventus → Install*. PackageManager finds the package in `/data` by itself. This can take a minute or two.
   - on the console, in an interactive session (`ssh -t root@<venus-ip>`): `/data/Ventus/setup`, then choose `i`. At the end the script asks about the reboot. The prompt needs a terminal; a plain `ssh host command` without `-t` does not work.
3. Check after the reboot:
   ```
   sh /data/Ventus/check.sh
   sh /data/Ventus/status.sh -w
   ```

What the package does:
- Install `/u-boot/overlays/ventus-pwm.dtbo`.
- Add a block `#### Ventus begin … end` with `dtoverlay=ventus-pwm` to `/u-boot/config.txt`. The file is backed up as `config.txt.bak-Ventus` beforehand.
- Comment out an old `dtoverlay=pwm,…`.
- Set up the services `Ventus` (control) and `VentusDbus` (display).
- Hook the page "Fan" into the classic GUI (`gui-v1/gui-v1.sh`, also after every Venus OS update).
- Clean up leftovers of an installation with `install.sh`: remove the `/data/rc.local` lines and `/service/ventus*`. It takes over the configuration and UI state; `/data/ventus` stays.

Settings are in `/data/setupOptions/Ventus/`. They are kept across updates and uninstall:

| File | Content |
|---|---|
| `ventus.conf` | configuration |
| `ventus.conf.default` | template of the current package version |
| `ui-state.json` | values chosen in Venus OS |

Control: `svc -d|-u|-h /service/Ventus`, display `/service/VentusDbus`. After a change to the conf restart both: `svc -t /service/Ventus /service/VentusDbus` (`svc -h` reloads only the control service; the display reads the conf only at start).
Log: `tail -f /var/log/Ventus/current | tai64nlocal` and `/var/log/VentusDbus/current`.
Remove: *Uninstall* in PackageManager or `/data/Ventus/setup uninstall`, then reboot.

> **Venus OS update:** SetupHelper reinstalls the package at the first start afterwards. If the update replaced `config.txt`, the package adds the overlay again and reports "reboot needed". Until this reboot the fan runs without control, usually at full speed.

## B. Manually with `install.sh` (without SetupHelper)

1. Download `Ventus-manual-v0.1.0.tar.gz` from the [Releases page](https://github.com/oxynatOr/venusos-dbus-fancontrol/releases) (or build it with `sh tools/build-manual.sh`), copy it to the Pi, unpack it and run the installer:
   ```
   scp Ventus-manual-v0.1.0.tar.gz root@<venus-ip>:~/
   ssh root@<venus-ip> "tar -xzf Ventus-manual-v0.1.0.tar.gz"
   ssh root@<venus-ip> "cd ventus-manual && sh check.sh && sh install.sh && reboot"
   ```
   `install.sh` does the same as the package, just without SetupHelper:
   - copies everything to `/data/ventus`; an existing `ventus.conf` is kept
   - backs up `config.txt` as `.bak-ventus-<time>` and adds `dtoverlay=ventus-pwm`
   - sets up the autostart via `/data/rc.local`
   - hooks the page "Fan" into the classic GUI (again after every start via `/data/rc.local`, in case an update removed it)
   If the package is installed, `install.sh` refuses to work.
2. Check: `sh /data/ventus/check.sh` and `sh /data/ventus/status.sh -w`
3. Services: `/service/ventus` and `/service/ventus-dbus`, logs under `/var/log/ventus*/`
4. Remove: `sh /data/ventus/uninstall.sh && reboot`

After a Venus OS update, `sh /data/ventus/install.sh` and `reboot` have to be repeated by hand if the update replaced `config.txt` (`check.sh` shows it).
