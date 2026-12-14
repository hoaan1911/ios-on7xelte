#!/usr/bin/env python3
"""Install SweetMTLDriver.bundle into the iOS root in USERDATA, from TWRP through adb.

  python tools/j7-install-bundle.py SweetMTLDriver.bundle [--adb adb] [--dev /dev/block/by-name/USERDATA]

The iOS root is the HFS+ volume in USERDATA, so this mounts that volume read-write in the recovery, copies
the bundle into System/Library/Extensions (replacing an older one), checks the two files, syncs and unmounts.
It refuses to touch anything unless System/Library/CoreServices/SystemVersion.plist is on the volume, so a
wrong device or a different partition cannot be written.

Booting after this needs the kernel with patch 0411 (the IOAcceleratorES service) and j7gpu=7; Metal then
loads the bundle and the driver logs `vmg: device ready: Mali-T830 (panfrost)`.
"""
import argparse
import os
import shutil
import subprocess
import sys

MOUNT = '/tmp/j7iosroot'


def find_adb():
    """Return the adb program, looking on PATH and in the usual SDK and platform-tools folders."""
    names = ('adb.exe', 'adb') if os.name == 'nt' else ('adb',)
    for name in names:
        hit = shutil.which(name)
        if hit:
            return hit

    home = os.path.expanduser('~')
    dirs = [os.getcwd(), os.path.join(os.getcwd(), 'platform-tools')]
    for root in (os.environ.get('ANDROID_HOME'), os.environ.get('ANDROID_SDK_ROOT')):
        if root:
            dirs += [root, os.path.join(root, 'platform-tools')]
    local = os.environ.get('LOCALAPPDATA')
    if local:
        dirs.append(os.path.join(local, 'Android', 'Sdk', 'platform-tools'))
    dirs += [
        os.path.join(home, 'AppData', 'Local', 'Android', 'Sdk', 'platform-tools'),
        os.path.join(home, 'Downloads', 'platform-tools'),
        os.path.join(home, 'Downloads', 'platform-tools-latest-windows', 'platform-tools'),
        os.path.join(home, 'platform-tools'),
        os.path.join(os.sep, 'platform-tools'),
    ]
    for d in dirs:
        for name in names:
            path = os.path.join(d, name)
            if os.path.isfile(path):
                return path
    return None


def pick_device(listing):
    """Return (serial, state) from `adb devices` output, or (None, message)."""
    found = []
    for line in listing.splitlines():
        line = line.strip()
        if not line or line.startswith('List of devices') or line.startswith('*'):
            continue
        parts = line.split()
        if len(parts) >= 2:
            found.append((parts[0], parts[1]))
    # TWRP reports its state as "recovery", a booted Android as "device".
    usable = [(s, st) for s, st in found if st in ('device', 'recovery')]
    if usable:
        return usable
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bundle', help='SweetMTLDriver.bundle directory from the sweetmtl-build artifact')
    ap.add_argument('--adb', default=None, help='path to adb (default: find it on PATH and in the SDK folders)')
    ap.add_argument('--dev', default='/dev/block/by-name/USERDATA')
    args = ap.parse_args()

    if not os.path.isdir(args.bundle) or not os.path.isfile(os.path.join(args.bundle, 'SweetMTLDriver')):
        sys.exit(f'{args.bundle} is not a SweetMTLDriver.bundle (no SweetMTLDriver binary)')

    adb_path = args.adb or find_adb()
    if not adb_path:
        sys.exit('cannot find adb. Download platform-tools, then run this again with\n'
                 '  python tools/j7-install-bundle.py <bundle> --adb "C:\\platform-tools\\adb.exe"')
    print(f'adb = {adb_path}')

    serial = None

    def adb(*a, check=True):
        cmd = [adb_path, *a] if serial is None else [adb_path, '-s', serial, *a]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True)
        except OSError as e:
            sys.exit(f'cannot run {adb_path}: {e}')
        if check and r.returncode != 0:
            sys.exit(f'adb {" ".join(a)} failed: {r.stderr.strip() or r.stdout.strip()}')
        return r.stdout

    devices = pick_device(adb('devices'))
    usable = [d for d in devices if d[1] in ('device', 'recovery')]
    if not usable:
        if not devices:
            sys.exit('no adb device: boot TWRP, plug the phone in, then run "adb devices"')
        sys.exit('no usable adb device: ' + ', '.join(f'{s} is {st}' for s, st in devices) +
                 ' (accept the prompt on the phone, or turn on USB debugging)')
    serial = usable[0][0]
    if len(usable) > 1:
        print('more than one device: using ' + serial + ' (unplug the others to be sure)')
    print(f'device = {serial} ({usable[0][1]})')

    if ' /data ' in adb('shell', 'mount', check=False):
        sys.exit('/data is mounted: unmount it in TWRP first (USERDATA must not be in use)')

    dev = adb('shell', f'readlink -f {args.dev}').strip()
    if not dev.startswith('/dev/block/'):
        sys.exit(f'cannot resolve {args.dev}: {dev!r}')
    print(f'USERDATA = {dev}')

    adb('shell', f'mkdir -p {MOUNT}')
    r = adb('shell', f'mount -t hfsplus -o rw {dev} {MOUNT}; echo RC=$?', check=False)
    if 'RC=0' not in r:
        sys.exit('the recovery cannot mount USERDATA as HFS+ (no hfsplus support): output was\n' + r.strip())

    try:
        if 'SystemVersion.plist' not in adb('shell', f'ls {MOUNT}/System/Library/CoreServices/SystemVersion.plist', check=False):
            sys.exit('SystemVersion.plist is not on that volume: this is not the iOS root, nothing was written')
        if 'MobileCoreServices' in adb('shell', f'ls {MOUNT}/System/Library/Extensions | head -1', check=False):
            sys.exit('System/Library/Extensions is missing from the volume, nothing was written')

        adb('shell', f'rm -rf {MOUNT}/System/Library/Extensions/SweetMTLDriver.bundle')
        adb('push', args.bundle, f'{MOUNT}/System/Library/Extensions/')
        adb('shell', f'chmod 755 {MOUNT}/System/Library/Extensions/SweetMTLDriver.bundle/SweetMTLDriver')
        have = adb('shell', f'ls -l {MOUNT}/System/Library/Extensions/SweetMTLDriver.bundle')
        print(have.strip())
        if 'SweetMTLDriver' not in have or 'Info.plist' not in have:
            sys.exit('the copy is incomplete (see the listing above)')
        adb('shell', 'sync', check=False)
        print('installed: /System/Library/Extensions/SweetMTLDriver.bundle')
    finally:
        adb('shell', f'sync; umount {MOUNT}', check=False)
        print('USERDATA unmounted')


if __name__ == '__main__':
    main()
