# iOS 16 on the Samsung Galaxy J7 Prime (SM-G610F, Exynos 7870) — `on7xelte`

**Apple's open-source XNU kernel (xnu-8796.141.3) and the stock iPhone X iOS 16.7.16 (20H392)
userland on the Galaxy J7 Prime.**

> **Status, 2026-12-26. Work in progress.** The working recipe for this phone is the
> [furkan-karapinar/ios-on7xelte](https://github.com/furkan-karapinar/ios-on7xelte) port (paused
> 2026-11-15). It boots on all 8 cores, runs `launchd`, backboardd and SpringBoard, and draws
> CoreAnimation on the Mali-T830 GPU through Mesa panfrost. This repository carries that recipe
> (by furkan-karapinar, with the mkdirs patch from Andeveloperlab) and our own build and flash
> tools. The new root, kernel (with GPU payload) and boot
> image were built on 2026-12-26 and are **being tested on the phone now**; the results are
> recorded in [A5XELTE_PROGRESS.md](A5XELTE_PROGRESS.md).

## Photos

No photos of our own phone are in this repository yet. I will add our photos here after the new
build boots. Upstream photos of the same port are in
[furkan-karapinar/ios-on7xelte](https://github.com/furkan-karapinar/ios-on7xelte).

## Device

| | |
| --- | --- |
| Model | Samsung Galaxy J7 Prime, SM-G610F (`on7xelte`) |
| SoC | Exynos 7870: 8x Cortex-A53, ARMv8.0 |
| GPU | Mali-T830 MP1 (Midgard): our kernel backend + Mesa panfrost in user space |
| Storage | eMMC; BOOT = `mmcblk0p10`, iOS root in `userdata` (`mmcblk0p25`), GPT unchanged |
| Display | 1080x1920 panel; bootloader scan-out buffer at `0x67000000` |
| Interrupts | GIC-400 (GICv2) |
| USB | adb / TWRP for flashing, USB ACM serial line for the kernel log |

Android is gone from `userdata`. Bootloader, TWRP recovery, modem, EFS/persist and the partition
backups are kept.

## What works (upstream on7xelte, same hardware)

| Area | State |
| --- | --- |
| Kernel | XNU boots through the shim, 4 KiB pages, GICv2, generic timer, 8-core SMP, CPU DVFS |
| Storage | eMMC driver, read/write HFS+ root in `userdata` |
| Userland | `launchd`, backboardd, SpringBoard and system daemons from the iPhone X iOS 16.7 root |
| Display | iPhone X panel (1125x2436 @3x), scaled to 1080x1920 and copied at 60 Hz by CPU threads |
| Input | Touchscreen, hardware keys, on-screen keyboard |
| Power | Battery level, brightness, sleep, RTC |
| Wi-Fi | BCM43430A1 over SDIO with our driver (`on7wifid`): scan, WPA2 join, DHCP, auto-join; Safari browses |
| GPU | Mali-T830 power, MMU, job IRQs; Mesa panfrost through `libon7gl.dylib` (EAGLContext on Mesa) with zero-copy IOSurfaces |

## What does not work or is limited

- **Not yet verified on our phone for the new build (2026-12-26).** The new D22AP root, kernel and
  boot image are built, not yet booted. Only the older D21AP root (iPhone 8 Plus identity) ran on
  our phone before: lock screen and home screen, very slow, CPU rendering only.
- **No Metal.** Apps that need Metal do not run; the GPU path is OpenGL ES on Mesa.
- **No cellular, Bluetooth, camera or sensors.**
- **Audio** codec/speaker path is experimental.
- **Display** refresh is 60 Hz; frames take about 20–80 ms in 3x mode. `sweetfb_2x=1` gives a
  828x1472 mode that is about twice as fast, but upstream's last working setup does not use it.
- **Speed:** first boot of a fresh root is long.
- **Security is off:** permissive code signing, no data protection, stub keybag. Do not put
  personal data on it.

## What we are doing now (December 2026)

We moved from the older A5XELTE-derived J7 bring-up (our `03xx` patches, D21AP root, software
rendering) to the upstream `on7xelte` recipe, with no changes except where the build needed them:

1. **Fork of upstream patches.** [hoaan1911/ios-on7xelte-upstream](https://github.com/hoaan1911/ios-on7xelte-upstream)
   holds the upstream `xnu/patches/0190`–`0199` (Mali backend, `on7put`, GL injection, 2x mode),
   the `0200` mkdirs patch from Andeveloperlab and `0201-on7put-gpu-payload.sh`.
   The script embeds `libon7gl.dylib` and `libOSMesa.8.dylib` into the kernel (`on7put=1`).
   `.github/workflows/upstream-xnu.yml` builds that kernel here on `macos-15`.
   Run `51960555283` succeeded: kernel 20,480,944 bytes, sha256
   `fd7a1021cb62e8186cd59fb28784879e4cc93234dd9c9a25acb26f09cc339420`.
2. **Boot image.** [Release `on7xelte-boot-20261226d`](https://github.com/hoaan1911/ios-on7xelte/releases/tag/on7xelte-boot-20261226d):
   `on7xelte-boot.img`, 20,027,408 bytes, sha256
   `9ad979cae619bd6cb60941c96e494cd4a77d2a4b5d0b84b849655cf5fdf7b426`. It packs the upstream
   shim, the D22AP ADT (`up.adt`, iPhone10,3) and the kernel above with these boot args:
   `debug=0xc serial=3 cpus=8 keepsyms=1 unentitled_ios_sim_launch=1 ignition_level=1 launchd_unsecure_cache=1 wdt=-1 wdt_test=no_user_checkin -enable_kprintf_spam -noprogress rd=emmcroot0 emmcroot=USERDATA rootrw=1 emmcwrite=1 sweetfb_hz=60 on7mali=1 on7malistep=8 on7put=1 on7gl=1 a5gpufreq=1001 a5fb_noconsole=1`.
   `a5fb_noconsole=1` stops the kernel console from drawing over the screen once the GUI
   presents; panics are still shown (and the console log still goes to the eMMC log buffer).
   `unentitled_ios_sim_launch=1` is required: without it the macOS-config kernel kills launchd
   (`SIGKILL`, `CS_KILLED`, namespace 9 code 0xe = wrong platform). `launchd_unsecure_cache=1` is
   required: without it launchd_cache_loader aborts with `Unable to find AMFI` (it asks for the
   AppleMobileFileIntegrity service, which this kernel does not have). The 20261226 and 20261226b
   images lack these args. `on7xelte-boot-20261226c` (same without `a5fb_noconsole=1`) booted
   to the iOS home screen on the phone.
3. **Private iOS root.** Apple files cannot be in this public repo, so the root lives in the
   private [hoaan1911/j7-ios-root](https://github.com/hoaan1911/j7-ios-root). Workflow `on7-root.yml`
   ran the upstream `mkiosroot-staged.sh` (iPhone X, iOS 16.7.16, 20 GiB, `TRIM=on7xelte`,
   `TWEAKS=sweet`) and `sweet-root-tweaks.py` (RedwoodAudio HAL, BCM43430A1 Wi-Fi firmware,
   `on7wifid`). Release `on7-root-16.7.16-51960545733` holds `ios-root.img.gz.part00`–`part03`
   and `SHA256SUMS`.
4. **Next:** flash the new root and boot image, check the USB log for `ON7 PUT: payload on7gpu-…,
   2 files`, `ON7 MALI: HakiosMali registered`, `hakios-gl: 8 of 8 methods`, `drawn in place`, and
   record the result in [A5XELTE_PROGRESS.md](A5XELTE_PROGRESS.md). Then test Wi-Fi, touch and speed.

## Flash commands

Root (in TWRP, Data unmounted, from the repository root; needs `gh auth login` as the owner):

```sh
mkdir -p device/on7-root && cd device/on7-root
gh release download on7-root-16.7.16-51960545733 -R hoaan1911/j7-ios-root
shasum -a 256 -c SHA256SUMS
cd ../..
rm -f device/USERDATA-flash.state
python3 tools/j7-root-extras.py flash --diff \
  device/on7-root/ios-root.img.gz.part00 device/on7-root/ios-root.img.gz.part01 \
  device/on7-root/ios-root.img.gz.part02 device/on7-root/ios-root.img.gz.part03
```

Boot image (BOOT p10 only):

```sh
curl -L -o device/on7xelte-boot.img \
  https://github.com/hoaan1911/ios-on7xelte/releases/download/on7xelte-boot-20261226d/on7xelte-boot.img
shasum -a 256 device/on7xelte-boot.img   # 9ad979ca...7b426
adb push device/on7xelte-boot.img /tmp/on7xelte-boot.img
adb shell "sha256sum /tmp/on7xelte-boot.img"
adb shell "dd if=/tmp/on7xelte-boot.img of=/dev/block/mmcblk0p10 bs=4096"
adb shell "sync"
adb exec-out "dd if=/dev/block/mmcblk0p10 bs=4096 count=4889 2>/dev/null" | shasum -a 256
head -c 20025344 device/on7xelte-boot.img | shasum -a 256
# both must be c384cde6a53c1f2eb60d196f7766d86253afe027753f814a4c251dea66ae06d0
adb reboot
```

The first boot of a fresh root is long. Do not write other partitions. The old D21AP root and
ADT are not used with this build.

## Files in this repository

| Path | What |
| --- | --- |
| `.github/workflows/upstream-xnu.yml` | Builds the on7xelte kernel from the upstream fork on `macos-15` |
| `tools/j7-root-extras.py` | Root flash tool (`flash --diff`) for the private root parts |
| `tools/on7xelte-mkadt.py`, `tools/on7xelte-mkpayload.py`, `tools/on7xelte-pack-probe.py` | ADT, payload and boot packers used for the on7xelte image (same tools as upstream) |
| `tools/on7put-payload.py`, `tools/on7xelte-usb-log.py` | Helper for the embedded GPU payload and the USB serial log |
| `device/on7xelte-boot.img`, `device/on7xelte.adt` | Local copies of the boot image and ADT |
| `A5XELTE_PROGRESS.md` | Engineering log of this fork and the phone results |
| `xnu/patches/`, `shim/`, `tools/` | The older A5XELTE-based J7 work and the A5/S7 ports below |

## Credits

- [furkan-karapinar/ios-on7xelte](https://github.com/furkan-karapinar/ios-on7xelte): the working
  on7xelte XNU port and its patches (`0190`–`0199`).
- Andeveloperlab: the `0200` mkdirs patch for the `on7put` payload.
- Apple open-source XNU, Mesa panfrost, blacktop/darwin-xnu-build.

## Other ports in this repository

- **[HEROLTE_PROGRESS.md](HEROLTE_PROGRESS.md) / [docs/herolte-howto.md](docs/herolte-howto.md):**
  Galaxy S7 (SM-G930F, Exynos 8890). XNU boots the iPhone X iOS 16.7.16 userland to the "Hello"
  screen; touch and all four buttons work. No GPU (CPU rendering, about 19 fps), no Wi-Fi,
  audio or sensors. The working kernel patches are `0200`–`0217` and
  `MACHINE_CONFIG=HEROLTE`.
- **[A5XELTE_PROGRESS.md](A5XELTE_PROGRESS.md) / [docs/a5xelte-bringup.md](docs/a5xelte-bringup.md):**
  Galaxy A5 2016 (SM-A510F, Exynos 7580). XNU boots, prints to the screen, mounts HFS+ from
  SYSTEM p20 and reaches process 1; the volume is still empty. This port is the base for the
  older J7 work and the donor for the S7 port.

---

# ios-a5xelte (SM-A510F experimental port)

This fork targets the Samsung Galaxy A5 (2016), `a5xelte` / Exynos7580. The original `ios-sweet` README remains below as a **donor reference**. Its iOS home-screen claim, Xiaomi boot commands, 16 KiB pages, UFS root, Qualcomm drivers and `userdata` flashing instructions do **not** describe the Samsung port.

**A5XELTE status, 2026-10-20:** A 4 KiB, A5XELTE-configured XNU 8796 kernel enters on the physical SM-A510F. The Samsung BOOT loader hands off the firmware display through Exynos7580 DECON/DSIM. The user has verified XNU-owned assembly text and dynamic C/`kprintf` output through VM bootstrap, CPU0 self-IPI, pthread registration, scheduled network workers and passing Skywalk self-tests. An 8 MiB HFS+ RAM disk was mounted earlier. The new Exynos7580 read-only eMMC driver identifies GPT `SYSTEM` p20 as `/dev/emmcroot0`; the phone screen confirms `BSD root: emmcroot0` and `hfs: mounted A5XNU on device b(1, 0)`. The A5XELTE unsigned-root exception passes the next check, and XNU attempts process 1. The HFS volume is empty, so `/sbin/launchd` is missing and iOS userland is not running.

The A5XELTE path uses `shim/a5xelte/`, `tools/mkadt_a5xelte.py`, `tools/a5xelte-pack-probe.py` and XNU patches `0082` onward. BOOT p10 carries the test XNU; the user also explicitly authorized replacing Linux SYSTEM p20 with a dedicated HFS+ root. Recovery p11, EFS p3 and USERDATA p23 are preserved. Device and build evidence is in [A5XELTE_PROGRESS.md](A5XELTE_PROGRESS.md), with technical setup in [docs/a5xelte-bringup.md](docs/a5xelte-bringup.md). [docs/a5xelte-migration-map.md](docs/a5xelte-migration-map.md) tracks which donor components can be reused and when SWEET-specific code can be retired.

## Original ios-sweet README (donor reference)

# ios-sweet

**Apple's iOS 16 running on a Redmi Note 10 Pro.**

This project ports Apple's open-source XNU kernel (xnu-8796, the iOS 16 generation) to the Xiaomi Redmi Note 10 Pro (`sweet`, Qualcomm SM7150 / Snapdragon 732G). On top of it runs the **unmodified iOS 16.7.16 (20H392) userland of the iPhone X**: launchd, the system daemons, backboardd, SpringBoard and the stock apps.

As of **2026-10-18** the phone boots to the **iOS home screen**. You can unlock it, open Settings, pull down Control Center and the notification center, and use the touchscreen and the hardware buttons. Rendering runs entirely on the CPU; there is no GPU driver.

> Experimental bring-up, not a usable phone OS. Many things are missing or stubbed (see below), and Apple's security model is mostly switched off. It installs into the `userdata` partition and so **erases Android's user data**.

## What works

| Area | State |
| --- | --- |
| Boot | Stock Xiaomi bootloader → `fastboot boot` of our shim → XNU. Nothing is flashed to the boot partitions |
| CPU | 6 of the 8 cores (the six Cortex-A55s) via PSCI, 16K pages, GICv3 interrupts, timers |
| Memory | About 3.95 GiB of the upper DDR bank |
| Storage | Own UFS host driver; the iOS root is a journaled HFS+ volume in `userdata`, read/write |
| iOS userland | Real iPhone X 16.7.16 root filesystem and shared cache; launchd and the system daemons run |
| Display | Kernel IOSurface + IOMobileFramebuffer (`AppleCLCD`) services; CoreAnimation renders in software; frames are copied into the bootloader's framebuffer. Presented to iOS as an iPhone X panel (1125×2436) |
| GUI | backboardd, SpringBoard, lock screen, home screen, Control Center, notification center, Settings |
| Touch | Goodix GT9896 over I²C (GENI), rail enabled through RPMh, delivered as HID digitizer events |
| Buttons | Power, volume up/down (PMIC through SPMI) as HID consumer keys; lock/wake works |
| Battery | IOPMPowerSource service (static 100 %, charging icon; real fuel-gauge readout prepared) |
| Device identity | iPhone X (`iPhone10,3` / `D22AP`): no Home button, gesture UI |
| Activation | Native "Hactivation" path of mobileactivationd, chosen through device-tree security status. No Apple servers involved |

## What does not work (yet)

- **Navigation:** you cannot leave an app (the home gesture and AssistiveTouch Home do nothing yet).
- **No Wi-Fi, Bluetooth, cellular, audio, camera, sensors, GPS or SEP / Face ID.** Daemons for them start and fail or keep relaunching.
- **No GPU.** Everything is drawn by the CPU at roughly 20–30 fps. The two Cortex-A76 cores are not used yet.
- **Few apps.** The image has only what is on the system volume. There is no App Store, no Apple ID, and some Settings pages are empty.
- **Slow boot:** about 4 minutes on the Apple logo.
- **Security is off:** permissive code signing (AMFI) and sandbox policies, a stub AppleKeyStore, no data protection. Do not put anything personal on it.

## How it boots

```
ABL (stock Xiaomi bootloader, unlocked)
  -> fastboot boot shim-boot.img              (temporary; nothing is flashed to boot)
     -> shim: own MMU setup, reads the live FDT, loads the payload from the ramdisk
        -> XNU Mach-O + generated Apple Device Tree (ADT) + boot-args
           -> XNU -> UFS driver -> HFS+ root in the userdata partition
              -> dyld + shared cache -> launchd -> daemons -> backboardd + SpringBoard
```

There is no serial port (the debug UART is wired as SPI on this board). The kernel draws its console into the framebuffer that ABL leaves at `0x9c000000`, and keeps a persistent 4 MiB log ring at the end of `userdata`. You read that log from OrangeFox recovery with `tools/sweet-log-pull.sh`, so you don't have to film the screen.

## How to do it yourself

You need a Redmi Note 10 Pro (`sweet`, global or Indian variant, SM7150) with an **unlocked bootloader**, a Linux PC, and a GitHub account for the kernel build. This is the exact path used for the screenshots above; other variants or firmware may need changes. **Everything on `userdata` is lost.** Bootloaders, recovery, modem and persist partitions are never touched.

### 0. Back up the phone

Boot OrangeFox (or any recovery with adb root) temporarily and pull at least `persist`, `modemst1`, `modemst2`, `fsg`, `fsc` and `boot`, `dtbo`, `vbmeta`. They contain per-device calibration data. Keep them off git; `.gitignore` already excludes `backup/`, `dtb/` and `recovery/`.

The shim needs the stock DTB. Unpack your phone's stock `boot.img`:

```sh
python3 tools/unpack_bootv2.py backup/boot.img dtb/boot_unpacked   # -> dtb/boot_unpacked/dtb
```

### 1. Build the kernel

The kernel builds on GitHub's macOS runners with [blacktop/darwin-xnu-build](https://github.com/blacktop/darwin-xnu-build). The workflow fetches xnu-8796, applies `xnu/patches/` in order, and also stages the pinned open-source libpthread, HFS and BearSSL sources it needs. Fork the repo (public repos get free macOS minutes) and run:

```sh
gh workflow run xnu.yml -R YOU/ios-sweet
gh run download RUN_ID -R YOU/ios-sweet -n xnu-kernel -D xnu/out
```

To check a patch locally before spending a CI run, `tools/xnu-cc.py` replays the compile commands of a previous CI log for single files.

### 2. Build the iOS root image

Download the iPhone X (iPhone10,3) iOS 16.7.16 (20H392) IPSW from Apple. Then, on Linux, with `apfs-fuse`, `hfsprogs` and sudo:

```sh
# OS, SystemOS and AppOS disk images from the IPSW (see BuildManifest.plist for their names)
tools/mkiosroot.sh OS.dmg SystemOS.dmg AppOS.dmg ios16-root.img 16G
sudo fsck.hfsplus -fy ios16-root.img
sudo mount -t hfsplus -o loop,force ios16-root.img /mnt/iosroot
sudo python3 tools/sweet-root-tweaks.py /mnt/iosroot
sudo umount /mnt/iosroot
img2simg ios16-root.img ios16-root.simg
```

`mkiosroot.sh` copies the OS volume and both cryptexes into one case-sensitive journaled HFS+ volume. It adds the dyld cache links, the plain system keybag and the log directories the daemons expect. `sweet-root-tweaks.py` applies the bring-up changes: it skips Setup, seeds the activation state, removes the baseband daemon, disables the watchdogs that kill slow apps and the crash-looping media paths, and so on. The script's header explains each change.

The device tree builder copies `/product` from the real iPhone X device tree, which MobileGestalt needs. Extract it once, without downloading the whole IPSW:

```sh
python3 tools/remotezip.py IPSW_URL DeviceTree.d22ap.im4p research/ipsw-x/dt
ipsw img4 im4p extract research/ipsw-x/dt/Firmware/all_flash/DeviceTree.d22ap.im4p -o research/ipsw-x/d22ap.adt
```

### 3. Build the boot image

Needs `aarch64-linux-gnu-gcc` and `mkbootimg`.

```sh
python3 tools/mkadt.py shim/out/sweet.adt --highmem
python3 tools/mkpayload.py xnu/out/kernel.development.sweet shim/out/sweet.adt shim/out/payload.bin \
    --cmdline 'debug=0xc serial=3 cpus=6 keepsyms=1 -enable_kprintf_spam -noprogress rd=ufsroot0 unentitled_ios_sim_launch=1 ignition_level=1 wdt_test=no_user_checkin ufsrw=1 rootrw=1 launchd_unsecure_cache=1 wdt=-1 sweetfb_noconsole=1 sweetfb_hz=30'
shim/build.sh ../shim/out/payload.bin      # -> shim/out/shim-boot.img
```

What the less obvious boot-args do:

| Boot-arg | Effect |
| --- | --- |
| `rd=ufsroot0 ufsrw=1 rootrw=1` | Root on the `userdata` partition, writable |
| `cpus=6` | Start the six A55 cores; `cpus=1` is the safe fallback |
| `launchd_unsecure_cache=1` | launchd accepts its job cache without AMFI |
| `wdt=-1 wdt_test=no_user_checkin` | No hardware watchdog |
| `sweetfb_noconsole=1` | Stop drawing kernel text over the GUI. It still goes to the persistent log; panics are drawn |
| `sweetfb_hz=30` | Panel refresh rate of the CPU copy |
| `sweettouch=0`, `sweetkeys=0` | Disable the touch or button driver |

### 4. Flash the root and boot

```sh
fastboot -S 512M flash userdata ios16-root.simg   # ~7 minutes; do not unplug
# Xiaomi's fastboot often hangs after a large flash: re-enter fastboot with Power + Volume down
fastboot boot shim/out/shim-boot.img
```

The first boot takes about 4–5 minutes on the Apple logo, then the lock screen appears. Swipe up to unlock. To get back to fastboot, hold Power + Volume down.

### 5. Read the kernel log

```sh
fastboot boot recovery/recovery.img        # OrangeFox, temporary
tools/sweet-log-pull.sh logs/boot.txt      # 4 MiB console ring from the end of userdata
adb reboot bootloader
```

The log contains crash reports with backtraces (`CRASH name ...`), IOKit traces of backboardd and SpringBoard, and the drivers' `SWEET ...` lines. `tools/sweet-crash.py` symbolicates them against the shared cache.

### QEMU

`tools/qemu-sweet.py` boots the same kernel on QEMU `virt` with a test RAM-disk root. It is useful for kernel-only changes; see `NOTES.md`.

## Repository layout

| Path | What |
| --- | --- |
| `shim/` | Bare-metal boot shim (C + asm) packed as an Android boot.img v2 |
| `xnu/patches/` | The XNU patch series (applied in order by CI), plus staging scripts for libpthread, HFS and BearSSL |
| `.github/workflows/xnu.yml` | Kernel CI build |
| `tools/mkadt.py` | Generates the Apple Device Tree from sweet's MMIO layout and the iPhone X identity |
| `tools/mkpayload.py` | Packs kernel + ADT + boot-args into the shim payload |
| `tools/mkiosroot.sh` | Builds the HFS+ iOS root from the IPSW images |
| `tools/sweet-root-tweaks.py` | Bring-up changes to the root (Setup skip, activation, daemons) |
| `tools/sweet-log-pull.sh`, `sweet-log.py` | Read the persistent kernel log from recovery |
| `tools/sweet-crash.py` | Symbolicate console crash reports |
| `tools/xnu-cc.py` | Local single-file compile check from a CI log |
| `tools/qemu-sweet.py` | QEMU test boots with framebuffer text decoding |
| `tools/adt.py`, `remotezip.py`, `unpack_bootv2.py`, `sparsediff.py` | Helpers |
| `NOTES.md` | Detailed engineering log: every boot, crash and decision, plus hardware facts |

Not in git: partition backups, live device trees, recovery images, Apple firmware and root images, and downloaded or generated build trees. They contain device serials and calibration data, or Apple's copyrighted files.

## Kernel patches

| # | What |
| --- | --- |
| 0001–0009 | Toolchain compatibility, SWEET machine config, non-PAC arm64, stubs for Apple-internal pieces |
| 0010–0018 | Early framebuffer console, physmap fix, PRNG without corecrypto, device-tree platform expert, timer PPI, boot CPU driver |
| 0019–0020 | Apple open-source libpthread kernel provider; BearSSL AES |
| 0021–0027 | RAM-disk root, mockfs, SHA-256, minimal AMFI, Apple open-source HFS+, MD5 |
| 0028–0034 | UFS host driver and root device, read/write root, DMA above 4 GiB |
| 0035–0045 | Entitlements, bindfs, AppleKeyStore stub, IOWatchdog, console crash reports |
| 0046 | IOSurface (IOCoreSurfaceRoot) and IOMobileFramebuffer (AppleCLCD) services |
| 0047–0055 | Diagnostics: persistent log, /dev/null tee, IOKit trace, heap strings and user stack sampler on crash; permissive Sandbox policy; HFS rename-swap; AppleKeyStore selectors |
| 0056–0057 | Throttled panel copy; no external identity resolver |
| 0058 | HID event services. Apple's IOHIDFamily-1915.140.3 user client and event queue, matching the iOS 16.7 userland |
| 0059 | iPhone X identity (`hw.product` / `hw.target` from the device tree) |
| 0060 | Power and volume keys over SPMI; touch over GENI I²C |
| 0061 | Present the display as 1125×2436 |
| 0062 | RPMh regulator vote for the touch rail; battery power source |
| 0063 | GENI FIFO packing fix and the Goodix GT9896 protocol |
| 0064 | Grant PRIV_WORK_INTERVAL (UIKit's CoreAnimation work interval) |
| 0065 | SMP: secondary A55 cores via PSCI CPU_ON |
| 0066–0067 | Fault-region crash info; console mute |
| 0068 | IOSurface lookup semantics for already-mapped surfaces |
| 0069 | Batched persistent-log flushes |

## Key hardware facts

- RAM: payloads use the upper bank, `0x100000000` + `0xfcc00000` (about 3.95 GiB), above Qualcomm's protected carve-outs.
- GICv3 with security extensions: the timer goes through Group 1 IRQ (virtual timer INTID 19), not FIQ as on Apple silicon.
- PSCI through `smc`, 19.2 MHz timer, ARMv8.2 without pointer authentication. MPIDR uses Aff1 for the core number.
- Panel: 1080×2400 DSC video mode, continuous splash from ABL, no refresh kick needed.
- Touch: Goodix GT9896 at I²C `0x5d` on QUP SE7 (`0xa84000`), powered by PM6150L LDO11 through RPMh.
- Buttons: power and volume down on the PM6150 PON block, volume up on PM6150L GPIO2 (SPMI SID 4).

More in [`NOTES.md`](NOTES.md).

## Credits

Built on Apple's open-source releases (xnu, IOHIDFamily, libpthread, hfs), [BearSSL](https://bearssl.org), [blacktop/darwin-xnu-build](https://github.com/blacktop/darwin-xnu-build), [ipsw](https://github.com/blacktop/ipsw), Qualcomm/Xiaomi's published Linux kernel sources for the hardware details, and [OrangeFox Recovery](https://orangefox.download). iOS itself is Apple's and is not distributed here.
