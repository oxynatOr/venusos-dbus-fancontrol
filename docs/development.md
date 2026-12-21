---
title: Development
nav_order: 6
---

# Development

[← Home](index.md)

## Layout

```
overlay/ventus-pwm-overlay.dts   overlay in use (pins only)
overlay/ventus-fan-overlay.dts   variant for kernels WITH pwm-fan (not Venus OS 5.10)
daemon/                          ventus-fand.py (control), ventus-dbus.py (Venus OS), ventus.conf, service/ + service-dbus/ (daemontools)
scripts/                         check / install / uninstall / status (detect the package or the manual installation)
package/Ventus/                  SetupHelper package: setup, version, services/, FileSets/ (the rest is added at build time)
gui-v1/                          pages for the classic GUI and gui-v1.sh (hook in/remove)
gui-v2-plugin/                   QML sources of the gui-v2 plugin (overview + subpages)
tests/test_fand.py               tests of the control with a simulated sysfs
tests/test_dbus.py               end to end: real D-Bus, both services, operated like from the GUI
tools/                           build and test in a container (Docker VM), build-package.sh, build-manual.sh, test-package.sh
dist/                            build output (not in git; the release assets): Ventus-<version>.tar.gz (package), Ventus-manual-<version>.tar.gz, ventus-pwm.dtbo
```

Build and test on a Docker VM (any Docker host works; here the folder is copied to `~/work/ventus` on the VM):

```
tar -c -C Ventus --exclude=dist . | ssh docker-vm "rm -rf ~/work/ventus; mkdir -p ~/work/ventus ~/work/ventus-out; tar -x -C ~/work/ventus"
ssh docker-vm "cd ~/work/ventus && docker build -t ventus-dtc tools/ && docker run --rm -v ~/work/ventus:/src:ro -v ~/work/ventus-out:/out -v ventus-dtc-cache:/cache ventus-dtc sh /src/tools/build-and-test.sh"
ssh docker-vm "docker run --rm -v ~/work/ventus:/src:ro -w /src/tests python:3.8-alpine python3 -m unittest -v test_fand"
ssh docker-vm "cd ~/work/ventus && docker build -t ventus-dbus-test -f tools/Dockerfile.dbustest tools/ && docker run --rm -v ~/work/ventus:/src:ro -w /src/tests ventus-dbus-test python3 -m unittest -v test_dbus"
scp docker-vm:work/ventus-out/ventus-pwm.dtbo dist/
```

Build the package and test it with a real SetupHelper (v8.24 as used on the Pi, v9.7 as the newest version). The test needs a real gui-v1 `PageMain.qml` as `~/work/ventus-pkg-out/PageMain.qml.test` (from `/opt/victronenergy/gui/qml/` of a Venus OS device):

```
ssh docker-vm "cd ~/work/ventus && mkdir -p ~/work/ventus-pkg-out && docker build -t ventus-pkg-test:v8.24 -f tools/Dockerfile.pkgtest tools/ && docker build --build-arg SH_TAG=v9.7 -t ventus-pkg-test:v9.7 -f tools/Dockerfile.pkgtest tools/"
ssh docker-vm "docker run --rm --user \$(id -u):\$(id -g) -v ~/work/ventus:/src:ro -v ~/work/ventus-pkg-out:/out ventus-pkg-test:v8.24 bash -c 'cp -r /src /tmp/b && cd /tmp/b && sh tools/build-package.sh && cp dist/Ventus-*.tar.gz /out/'"
ssh docker-vm "for t in v8.24 v9.7; do docker run --rm -v ~/work/ventus:/src:ro -v ~/work/ventus-pkg-out:/pkg:ro ventus-pkg-test:\$t bash /src/tools/test-package.sh; done"
scp docker-vm:work/ventus-pkg-out/Ventus-v0.1.0.tar.gz dist/
```

The tests cover fresh installation, reinstallation without changes, Venus OS update (new rootfs, `config.txt`, overlays and gui-v1), uninstall and reinstall (afterwards `PageMain.qml` is byte-identical again), takeover of an `install.sh` installation, and the lock on non-Pi devices.

Compile the gui-v2 plugin (official compiler from gui-v2 v1.4.9, Qt6 rcc/lupdate/lrelease):

```
ssh docker-vm "cd ~/work/ventus && docker build -t ventus-guiplugin -f tools/Dockerfile.guiplugin tools/ && rm -rf ~/work/ventus-plugin-out && cp -r gui-v2-plugin ~/work/ventus-plugin-out"
ssh docker-vm "docker run --rm --user \$(id -u):\$(id -g) -v ~/work/ventus-plugin-out:/work ventus-guiplugin python3 /opt/gui-v2/tools/gui-v2-plugin-compiler.py --appid Ventus --pluginname FanControl --plugintitle Fan --version 0.1.0 --min-required-version v1.4.1 --navigation FanControlPage.qml fan.svg Fan BeforeSettings"
scp docker-vm:work/ventus-plugin-out/Ventus.FanControl.json dist/gui-v2-plugin/
```
