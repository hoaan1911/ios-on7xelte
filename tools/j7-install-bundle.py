#!/usr/bin/env python3
"""Install SweetMTLDriver.bundle into the iOS root in USERDATA, from TWRP through adb.

  python tools/j7-install-bundle.py SweetMTLDriver.bundle [--adb adb] [--dev /dev/block/by-name/USERDATA]

The iOS root is the HFS+ volume in USERDATA, so this mounts that volume read-write in the recovery, copies
the bundle into System/Library/Extensions (replacing an older one), checks the two files, syncs and unmounts.
It refuses to touch anything unless System/Library/CoreServices/SystemVersion.plist is on the volume, so a
wrong device or a different partition cannot be written.

Booting after this needs the kernel with patch 0411 (the IOAcceleratorES service) and j7gpu=7; Metal then
loads the bundle and the driver logs `vmg: device ready: Mali-T830 (panfrost)`.

When the recovery has no hfsplus driver, the bundle cannot be copied on the phone. The fallback is to
edit the volume on a PC that can mount HFS+ (macOS or Linux):

  python tools/j7-install-bundle.py SweetMTLDriver.bundle --make-tar device/sweetmtl.tar
  sudo python3 tools/j7-root-extras.py push --tar device/sweetmtl.tar

`--make-tar` needs no phone and no HFS+ support, so it also runs on Windows.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tarfile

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


def make_tar(bundle, out):
    """Pack the bundle for `tools/j7-root-extras.py push --tar`, which edits the volume on the PC.

    Member paths must start at System/ so the tar lands in the real root, and owners must be
    root:root so the iOS root keeps its ownership.
    """
    name = os.path.basename(os.path.normpath(bundle))

    def root_owner(info):
        info.uid = info.gid = 0
        info.uname = info.gname = 'root'
        return info

    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    with tarfile.open(out, 'w', format=tarfile.GNU_FORMAT) as t:
        t.add(bundle, arcname=f'System/Library/Extensions/{name}', filter=root_owner)
    with tarfile.open(out) as t:
        names = t.getnames()
    bad = [n for n in names if not n.startswith(f'System/Library/Extensions/{name}')]
    if bad:
        sys.exit(f'{out} has members outside the bundle: {bad[:3]}')
    print(f'{out}: {len(names)} members, {os.path.getsize(out)} bytes')
    mono = os.path.join(bundle, os.path.splitext(name)[0])
    if os.path.isfile(mono):
        print(f'executable in the tar: System/Library/Extensions/{name}/' + os.path.basename(mono))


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
    ap.add_argument('--make-tar', metavar='FILE',
                    help='only pack the bundle into FILE (tar for j7-root-extras.py push); no phone')
    args = ap.parse_args()

    if not os.path.isdir(args.bundle) or not os.path.isfile(os.path.join(args.bundle, 'SweetMTLDriver')):
        sys.exit(f'{args.bundle} is not a SweetMTLDriver.bundle (no SweetMTLDriver binary)')

    if args.make_tar:
        make_tar(args.bundle, args.make_tar)
        return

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

    def volume_signature(dev):
        cmd = [adb_path, *(['-s', serial] if serial else []), 'exec-out',
               f'dd if={dev} bs=1024 count=8 2>/dev/null']
        try:
            head = subprocess.run(cmd, capture_output=True).stdout
        except OSError:
            return None
        hits = [pos for pos in (head.find(b'H+'), head.find(b'HX')) if pos >= 0]
        if not hits:
            return None
        return 'HFS+' if head[min(hits):min(hits) + 2] == b'H+' else 'HFSX'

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
    # Linux calls the driver hfsplus; some recovery kernels register only the Apple-style name
    # hfs. Ask the kernel which names exist instead of guessing, then retry with force.
    filesystems = adb('shell', 'cat /proc/filesystems', check=False)
    kinds = [k for k in ('hfsplus', 'hfs') if k in filesystems.split()]
    tried, mounted = [], False
    for kind in kinds:
        for opts in ('rw', 'rw,force'):
            out = adb('shell', f'mount -t {kind} -o {opts} {dev} {MOUNT} 2>&1; echo RC=$?', check=False)
            tried.append(f'  mount -t {kind} -o {opts}: {" ".join(out.split())}')
            if 'RC=0' in out:
                print(f'mounted USERDATA read-write as {kind} ({opts})')
                mounted = True
                break
        if mounted:
            break
    r = '\n'.join(tried)
    if not mounted:
        sig = volume_signature(dev)
        if not kinds:
            sys.exit(
                f'{dev} holds an HFS+ or HFSX volume, but this recovery kernel\n'
                f'has no hfsplus driver (/proc/filesystems lists neither hfsplus nor hfs), so the\n'
                f'phone cannot mount it. That is a limit of TWRP on this phone, not of the bundle.\n'
                f'The PC must edit the volume instead, from macOS or Linux:\n'
                f'  1. on this PC:  python tools/j7-install-bundle.py "{args.bundle}" --make-tar device/sweetmtl.tar\n'
                f'  2. on macOS or Linux, in this repo:  sudo python3 tools/j7-root-extras.py push --tar device/sweetmtl.tar\n'
                f'See docs/j7-root-extras-push.md. Nothing was written to the phone.')
        if not sig:
            sys.exit(f'there is no HFS+ signature in the first 8 KiB of {dev}, so this is not the iOS\n'
                     f'root: nothing was written. Mount output was\n' + r)
        sys.exit(f'{dev} is an HFS+ volume and this kernel has the driver, but it refused every mount\n'
                 f'option. The volume is probably dirty or journaled in a way this recovery cannot\n'
                 f'repair; the PC route writes it without mounting it on the phone:\n'
                 f'  python tools/j7-install-bundle.py "{args.bundle}" --make-tar device/sweetmtl.tar\n'
                 f'  sudo python3 tools/j7-root-extras.py push --tar device/sweetmtl.tar\n'
                 f'Nothing was written to the phone. Mount output was\n' + r)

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
