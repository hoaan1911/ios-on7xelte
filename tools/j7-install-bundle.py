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
import subprocess
import sys

MOUNT = '/tmp/j7iosroot'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bundle', help='SweetMTLDriver.bundle directory from the sweetmtl-build artifact')
    ap.add_argument('--adb', default='adb')
    ap.add_argument('--dev', default='/dev/block/by-name/USERDATA')
    args = ap.parse_args()

    if not os.path.isdir(args.bundle) or not os.path.isfile(os.path.join(args.bundle, 'SweetMTLDriver')):
        sys.exit(f'{args.bundle} is not a SweetMTLDriver.bundle (no SweetMTLDriver binary)')

    def adb(*a, check=True):
        r = subprocess.run([args.adb, *a], capture_output=True, text=True)
        if check and r.returncode != 0:
            sys.exit(f'adb {" ".join(a)} failed: {r.stderr.strip() or r.stdout.strip()}')
        return r.stdout

    if 'device' not in adb('devices'):
        sys.exit('no adb device (boot TWRP and plug the phone in)')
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
