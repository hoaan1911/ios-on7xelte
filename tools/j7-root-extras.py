#!/usr/bin/env python3
"""Put the bundles the iOS root is missing (the wallpaper gallery) into the phone, no reflash.

Why two steps: TWRP's kernel has no hfsplus driver and iOS itself has no shell, so the HFSX
root cannot be edited from the phone. It is edited here, on the PC, and only the blocks that
changed travel over adb -- the phone keeps its first-boot state, so nothing takes an hour.

  stage   keep the bundles out of the IPSW, outside Git, as device/j7-root-extras.tar
          (choose one source):
            --ipsw FILE   the phone's .ipsw (its OS image is mounted with apfs-fuse)
            --os DIR      an already-mounted OS image, e.g.
                          /run/media/$USER/087-86698-044 (the tree that holds Applications/)
            --tar FILE    j7-root-extras.tar from the j7-root-extras workflow
          Default set: PosterBoard, PaperBoard, PreBoard, InputUI, MediaRemoteUI, ClockAngel
          (the same list tools/a5xelte-stage-ios-root.sh stages) plus
          System/Library/ExtensionKit/Extensions and ExtensionKit.framework: that tree is what
          hosts a widget extension and what the wallpaper gallery's poster extensions live in,
          and a root staged without it draws grey widget tiles and an empty gallery. --all-apps
          takes all of /Applications (about 215 MiB; check free space on the phone first).

  push    with the phone in TWRP and adb working:
            pulls USERDATA once to device/USERDATA-before.img (kept for undo),
            installs the tar into a local copy of that image,
            writes back only the changed 4 KiB blocks, read-back compared,
            saves the written ranges to device/USERDATA-changed.txt.

  restore undo a push: writes those same ranges back from device/USERDATA-before.img.

  write   write the whole pulled image back to USERDATA.  Use it when restore is not enough:
          a boot on the pushed root writes to the volume too (journal replay, orphan cleanup),
          so those blocks are not in the changed-range list.  All-zero chunks are skipped
          (they are free space in the HFS volume); every written chunk is read back and
          compared.  Interrupted runs resume from device/USERDATA-write.state.

  flash   write a fresh ios-root image (root.img.gz.part00, part01, ...) to USERDATA through
          TWRP adb.  The gzip stream is cut into 64 MiB chunks; zero chunks are cleared on
          the phone from /dev/zero, other chunks are gzip'd, pushed to /tmp, written with dd
          and read back for a SHA-256 comparison.  Resumes from device/USERDATA-flash.state.

  inspect list a path inside the pulled image, mounted read-only, without pulling anything again:
            python3 tools/j7-root-extras.py inspect --path Applications --glob '*.appex'
          A phone partition is never unmounted cleanly and macOS will not mount a dirty HFS+
          journal read-only, so inspect repairs a throw-away clone when the mount is refused;
          the pulled image is never modified (it is the baseline the next push diffs against).

Examples (Linux or macOS; root via sudo, so run `sudo -v` first):
  python3 tools/j7-root-extras.py push           # works on Linux and macOS
  python3 tools/j7-root-extras.py restore
  python3 tools/j7-root-extras.py stage --ipsw iPhone10,2_16.7.16_20H393_Restore.ipsw   # Linux only

Windows: only `stage --tar` runs there (it just copies and checks the tar). `stage --os/--ipsw`,
`push` and `restore` mount the HFS+ USERDATA image, which Windows cannot do, so they exit with a
message instead of a traceback.

macOS: `push` and `restore` work (HFS+ is native there: hdiutil attaches the raw image, mount_hfs
mounts it read-write, and the working copy is an APFS clone so it costs no space). `stage --ipsw`
does not: apfs-fuse is Linux-only.

Apple payload stays in device/j7-root-extras.tar and the pulled image; both are git-ignored.
The tool never touches BOOT: the kernel and the boot arguments are not part of this.
"""
import argparse
import fnmatch
import gzip
import hashlib
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

BLOCK = 4096
MIB = 1 << 20
# Same list as tools/a5xelte-stage-ios-root.sh: the display/lock-screen/wallpaper services.
UI_APPS = ('PosterBoard', 'PaperBoard', 'PreBoard', 'InputUI', 'MediaRemoteUI', 'ClockAngel')
EXT_DIR = 'System/Library/ExtensionKit/Extensions'
# ExtensionKit hosts widget extensions and owns the poster extensions the wallpaper gallery
# lists, so a root staged without it shows grey widgets and no gallery.
SYSTEM_DIRS = (EXT_DIR, 'System/Library/Frameworks/ExtensionKit.framework')
# os.geteuid does not exist on Windows, and nothing here needs root there: only the tar copy runs.
POSIX = os.name == 'posix'
DARWIN = POSIX and sys.platform == 'darwin'
IS_ROOT = POSIX and getattr(os, 'geteuid', lambda: 1)() == 0
SUDO = [] if IS_ROOT or not POSIX else ['sudo']


def run(cmd, check=True, capture=True, **kw):
    p = subprocess.run(cmd, capture_output=capture, text=True, **kw)
    if check and p.returncode:
        sys.exit(f'command failed: {" ".join(cmd)}\n{(p.stderr or p.stdout or "").strip()[-2000:]}')
    return p


def precheck_sudo():
    if SUDO and run([*SUDO, '-n', 'true'], check=False).returncode:
        sys.exit('this step mounts and repairs an HFS+ image as root: run "sudo -v" first')


def require_posix(step, how):
    """These steps mount the phone's HFS+ image; Windows cannot mount it at all."""
    if POSIX:
        return
    sys.exit(f'{step} does not run on {sys.platform}: it mounts the phone\'s HFS+ USERDATA\n'
             f'image read-write, which Windows cannot do.\n'
             f'On Windows you can still run:  python3 tools/j7-root-extras.py stage --tar ...\n'
             f'To {how}, run this on Linux or on macOS instead (both mount HFS+ natively).')


def human(n):
    return f'{n / MIB:.1f} MiB'


def fsck_cmd():
    """The HFS+ repair tool: fsck_hfs on macOS, hfsprogs' fsck.hfsplus on Linux."""
    for name in (('fsck_hfs', 'fsck.hfsplus') if DARWIN else ('fsck.hfsplus', 'fsck_hfs')):
        path = shutil.which(name)
        if path:
            return [*SUDO, path, '-fy']
    return None


def adb_hint(tool):
    """adb on macOS dies in its legacy USB backend on some USB controllers (hackintoshes)."""
    if not DARWIN:
        return ('Check for a stuck adb:  ps aux | grep adb   and   lsof -iTCP:5037\n'
                'then  adb kill-server  and try again.')
    return ('On macOS, adb 37.x uses its legacy USB backend by default and can crash on the first\n'
            'device it sees (this is the usb_osx.cpp line in the log above). Switch back to libusb:\n'
            f'  {tool} kill-server; ADB_LIBUSB=1 LIBUSB=1 {tool} devices\n'
            'and keep that variable set for every adb call, including this tool. If that also\n'
            'fails, the same works from platform-tools 35.0.1 (libusb by default):\n'
            '  curl -LO https://dl.google.com/android/repository/platform-tools_r35.0.1-darwin.zip')


class Phone:
    """adb in TWRP: shell text out, exec-out bytes out."""

    def __init__(self, tool):
        self.tool = tool
        p = run([tool, 'devices'], check=False)
        if p.returncode:
            sys.exit(f'adb could not start its server ({tool} devices):\n'
                     f'{(p.stderr or p.stdout or "").strip()[-1600:]}\n'
                     f'{adb_hint(tool)}')
        devices = p.stdout
        if not any(line.split('\t')[-1].strip() in ('device', 'recovery')
                   for line in devices.splitlines()[1:] if line.strip()):
            sys.exit(f'no adb device ({tool} devices). Boot TWRP and plug the phone in.')
        if self.sh('mount').find(' /data ') >= 0:
            sys.exit('/data is mounted: unmount Data in TWRP first (USERDATA must not be in use)')

    def sh(self, cmd, check=True):
        p = run([self.tool, 'shell', cmd], check=check)
        return p.stdout

    def push(self, local, remote):
        run([self.tool, 'push', local, remote])

    def bytes_out(self, cmd):
        p = subprocess.run([self.tool, 'exec-out', cmd], capture_output=True)
        if p.returncode:
            sys.exit(f'adb exec-out failed: {cmd}\n{p.stderr.decode(errors="replace")[-800:]}')
        return p.stdout

    def userdata(self, explicit=None):
        """Resolve the raw USERDATA block device: every by-name layout TWRP uses, then the J7's p25."""
        if explicit:
            return explicit
        names = ' '.join(f'/dev/block/{d}by-name/{n}' for d in
                         ('', 'bootdevice/', 'platform/*/', 'platform/*/*/')
                         for n in ('USERDATA', 'userdata'))
        got = self.sh(f'for p in {names}; do [ -e "$p" ] && readlink -f "$p" && break; '
                      f'done 2>/dev/null', check=False).strip()
        if got.startswith('/dev/block/'):
            return got
        print('no by-name USERDATA entry in TWRP: trying /dev/block/mmcblk0p25')
        return '/dev/block/mmcblk0p25'
        sys.exit('cannot find the USERDATA block device in TWRP; pass --dev')


# ---------------------------------------------------------------- stage

def os_root(mount):
    """The tree holding /Applications: apfs-fuse puts it under root/ on iOS 16 images."""
    return os.path.join(mount, 'root') if os.path.isdir(os.path.join(mount, 'root', 'Applications')) else mount


def collect(root, all_apps):
    targets, missing = [], []
    apps = os.path.join(root, 'Applications')
    names = sorted(os.listdir(apps)) if all_apps and os.path.isdir(apps) else \
        [f'{name}.app' for name in UI_APPS]
    for name in names:
        if os.path.isdir(os.path.join(apps, name)):
            targets.append(f'Applications/{name}')
        elif not all_apps:
            missing.append(name)
    # Everything under ExtensionKit, not only the names with Poster in them: the gallery's
    # tiles and the widget hosts both come from this tree.  The phone image has no
    # System/Library/ExtensionKit at all (inspect says "not on this image"), which is why the
    # gallery lists nothing and a widget draws an empty grey tile.
    for rel in SYSTEM_DIRS:
        if os.path.isdir(os.path.join(root, rel)):
            targets.append(rel)
    return targets, missing


def make_tar(root, targets, out):
    """Tar with the IPSW's numeric owners, then hand the file back to the user."""
    stage = tempfile.mkdtemp(prefix='j7extras-')
    try:
        run([*SUDO, 'rsync', '-aH', '--numeric-ids', '--relative', *targets, stage], cwd=root)
        tops = sorted(os.listdir(stage))
        run([*SUDO, 'tar', '--numeric-owner', '-cpf', out, '-C', stage, *tops])
    finally:
        run([*SUDO, 'rm', '-rf', stage], check=False)
    run([*SUDO, 'chown', f'{os.getuid()}:{os.getgid()}', out], check=False)
    return out


def stage_from_os(root, out, all_apps):
    targets, missing = collect(root, all_apps)
    if missing:
        print(f'not in this OS image: {", ".join(missing)}')
    if not targets:
        sys.exit(f'no bundles found under {root}/Applications')
    for target in targets:
        exe = os.path.join(root, target)
        print(f'  {target}')
        if not os.path.isdir(exe):
            sys.exit(f'{target} disappeared before packing')
    make_tar(root, targets, out)
    with tarfile.open(out) as t:
        members = t.getmembers()
    print(f'{out}: {len(members)} entries, {human(os.path.getsize(out))}, '
          f'{len(targets)} bundle(s)')
    print('Apple payload: keep this file local (device/ is git-ignored).')


def stage_from_ipsw(ipsw, board, out, all_apps):
    require_posix('stage --ipsw', 'mount an IPSW OS image')
    if not shutil.which('apfs-fuse'):
        sys.exit('apfs-fuse is missing: sudo pacman -S apfs-fuse (Arch), '
                 'sudo apt install apfs-fuse (Debian/Ubuntu)')
    precheck_sudo()
    work = tempfile.mkdtemp(prefix='j7ipsw-')
    mount = os.path.join(work, 'os')
    os.mkdir(mount)
    try:
        with zipfile.ZipFile(ipsw) as archive:
            manifest = plistlib.loads(archive.read('BuildManifest.plist'))
            idents = [i for i in manifest.get('BuildIdentities', [])
                      if i['Info'].get('DeviceClass', '').casefold() == board.casefold()]
            if not idents:
                sys.exit(f'{ipsw} has no build identity for board {board}')
            ident = next((i for i in idents if 'Erase' in i['Info'].get('Variant', '')), idents[0])
            member = ident['Manifest']['OS']['Info']['Path']
            print(f'member {member} from {os.path.basename(ipsw)}')
            dmg = os.path.join(work, 'os.dmg')  # apfs-fuse only parses UDIF by .dmg name
            with archive.open(member) as src, open(dmg, 'wb') as dst:
                shutil.copyfileobj(src, dst, 8 * MIB)
        print(f'mounted here: {mount} (the OS image is large, this can take a minute)')
        run([*SUDO, shutil.which('apfs-fuse'), dmg, mount])
        stage_from_os(os_root(mount), out, all_apps)
    finally:
        run([*SUDO, 'umount', mount], check=False)
        run([*SUDO, 'rm', '-rf', work], check=False)


def stage_from_tar(tar, out):
    """Re-pack: drop paths that are already what we want, and check owners survive."""
    with tarfile.open(tar) as t:
        members = t.getmembers()
    print(f'{tar}: {len(members)} entries, {human(os.path.getsize(tar))}')
    if os.path.abspath(tar) != os.path.abspath(out):
        shutil.copyfile(tar, out)
    owned = sum(1 for m in members if m.uid == 0)
    print(f'{owned} of {len(members)} entries are root-owned: ', end='')
    print('ok' if owned == len(members) else 'WARNING - re-run stage so owners come from the IPSW')


# ---------------------------------------------------------------- phone image

BUNDLE_SUFFIXES = ('.app', '.appex', '.bundle', '.framework')


def install_unit(name):
    """The bundle a tar member belongs to: Applications/X.app, .../Extensions/X.appex.
    A bare directory or loose file has no unit: installing one would report "System/Library
    incomplete" for a tree that only needs the bundles inside it."""
    parts = [p for p in name.strip('/').split('/') if p and p != '.']
    for index, part in enumerate(parts):
        if part.endswith(BUNDLE_SUFFIXES):
            return '/'.join(parts[:index + 1])
    return None


def tar_targets(tar):
    """Install units inside the tar (Applications/X.app, .../Extensions/X.appex)."""
    tops = set()
    with tarfile.open(tar) as t:
        for name in t.getnames():
            unit = install_unit(name)
            if unit:
                tops.add(unit)
    return sorted(tops)


def extract(mnt, tar, names):
    """Extract these exact members. bsdtar does not promise numeric owners, so macOS gets an
    explicit chown afterwards."""
    flags = ['-xpf'] if DARWIN else ['--numeric-owner', '-xpf']
    fd, listing = tempfile.mkstemp(prefix='j7list-')
    try:
        with os.fdopen(fd, 'w', newline='\n') as f:
            # Reverse order puts a directory after its own children: GNU tar recurses into a named
            # directory and then reports the later child names as "Not found in archive".
            f.write('\n'.join(sorted(names, reverse=True)) + '\n')
        run([*SUDO, 'tar', *flags, tar, '-C', mnt, '-T', listing])
    finally:
        os.unlink(listing)
    if DARWIN:
        for name in names if len(names) == 1 else sorted({install_unit(n) or n for n in names}):
            run([*SUDO, 'chown', '-R', '0:0', os.path.join(mnt, name)])


def install(mnt, tar, targets, replace):
    apps = os.path.join(mnt, 'Applications')
    present = set(os.listdir(apps)) if os.path.isdir(apps) else set()
    with tarfile.open(tar) as t:
        want = {}  # install unit -> its members, so a present-but-incomplete bundle is caught
        for member in t.getmembers():
            unit = install_unit(member.name)
            if unit:
                # A directory member is stored as 'X/' and tarfile hands it back without the
                # slash, so put it back: a -T lookup has to name the member exactly.
                want.setdefault(unit, []).append(member.name + ('/' if member.isdir() else ''))
    appexes = sum(1 for names in want.values() for name in names if name.endswith('.appex/'))
    print(f'{len(present)} bundle(s) already in /Applications on the phone; the tar carries '
          f'{len(targets)} unit(s), {appexes} of them .appex')
    if not appexes and any(target.endswith('.app') for target in targets):
        print('WARNING: this tar has no .appex at all, so it cannot supply a widget extension: '
              'rebuild it with "stage --os <mounted OS image> --all-apps"')
    todo, partial = [], {}
    for target in targets:
        here = os.path.join(mnt, target)
        if not os.path.lexists(here):
            print(f'  {target}: missing')
            todo.append(target)
        elif replace:
            print(f'  {target}: replacing')
            todo.append(target)
        else:
            gone = [name for name in want.get(target, []) if not os.path.lexists(os.path.join(mnt, name))]
            if gone:
                partial[target] = gone
                sample = ', '.join(gone[:2]) + (f' and {len(gone) - 2} more' if len(gone) > 2 else '')
                print(f'  {target}: incomplete, {len(gone)} file(s) missing ({sample})')
    if not todo and not partial:
        print(f'nothing to install: all {len(targets)} unit(s) in the tar are complete on the phone')
        return False
    for target in todo:
        extract(mnt, tar, [target])
    for target, gone in partial.items():
        extract(mnt, tar, gone)
    # The kernel's exec and early launchd care about the owners of the executables.
    for target in todo:
        if not target.endswith('.app'):
            continue
        exe = os.path.join(mnt, target, os.path.basename(target)[:-4])
        if not os.path.isfile(exe):
            sys.exit(f'{target} has no executable named {os.path.basename(exe)} after extraction')
        st = os.stat(exe)  # portable: GNU stat -c is not on macOS
        if st.st_uid or st.st_gid:
            sys.exit(f'{exe} is {st.st_uid}:{st.st_gid} after extraction: owners did not stick')
        if not st.st_mode & 0o111:
            sys.exit(f'{exe} is not executable (mode {oct(st.st_mode & 0o777)})')
    return True


def sparse_write(out, data):
    """Write a 4 KiB-aligned buffer, seeking over zero blocks so the image file stays sparse.

    Seek once per run of zero blocks, not once per block: a multi-gigabyte free area
    otherwise costs millions of seek syscalls and stalls the pull for minutes."""
    holes = 0
    start = None   # first block of the non-zero run being written
    hole = 0       # bytes of consecutive zero blocks waiting to be skipped
    total = len(data) // BLOCK
    for k in range(total + 1):
        is_zero = k < total and data[k * BLOCK:(k + 1) * BLOCK].count(0) == BLOCK
        if is_zero:
            if start is not None:
                out.write(data[start * BLOCK:k * BLOCK])
                start = None
            holes += BLOCK
            hole += BLOCK
            continue
        # non-zero block, or the sentinel past the last block: flush any pending hole
        if hole:
            out.seek(hole, os.SEEK_CUR)
            hole = 0
        if k < total and start is None:
            start = k
    if start is not None:
        out.write(data[start * BLOCK:total * BLOCK])
    if hole:
        out.seek(hole, os.SEEK_CUR)
    return holes


def hfs_offset(phone, dev):
    """Byte offset of the HFS+ volume header in the first 8 KiB, or None if there is none."""
    head = phone.bytes_out(f'dd if={dev} bs=1024 count=8 2>/dev/null')
    found = [head.find(m) for m in (b'H+', b'HX') if head.find(m) >= 0]
    return min(found) if found else None


def pull(phone, dev, image, force=False):
    """Pull the whole partition, skipping free (zero) blocks: a 24 GiB partition whose HFSX
    volume is half used lands as a ~12 GiB image, which is what makes a small free space work."""
    size = int(phone.sh(f'blockdev --getsize64 {dev}').strip())
    at = hfs_offset(phone, dev)
    if at is None and not force:
        sys.exit(f'no HFS+ volume signature in the first 8 KiB of {dev}: that is not the iOS root. '
                 f'Pass --dev with the right block device (or --force if you are sure).')
    if size % BLOCK:
        print(f'{dev} is {size} bytes: its last block is only {size % BLOCK} bytes, and it is kept '
              f'(the alternate HFS+ volume header sits in the last 1024 bytes of the volume)')
    print(f'USERDATA {dev}: {size >> 20} MiB -> {image} (this is the slow part: tens of minutes)')
    step = 8 * MIB
    holes = 0
    done = 0
    next_report = 256 * MIB
    with open(image, 'wb') as out:
        p = subprocess.Popen([phone.tool, 'exec-out', f'dd if={dev} bs=1048576 2>/dev/null'],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        pending = b''
        while True:
            chunk = p.stdout.read(step)  # a pipe returns what is ready, never more
            if not chunk:
                break
            pending += chunk
            done += len(chunk)
            cut = len(pending) - len(pending) % BLOCK
            if cut:
                holes += sparse_write(out, pending[:cut])
                pending = pending[cut:]
            if done >= next_report:
                print(f'  pulled {done >> 20} MiB of {size >> 20} MiB', flush=True)
                next_report += 256 * MIB
        if pending:
            out.write(pending)
        if p.wait():
            sys.exit(f'pulling {dev} failed')
        out.truncate(size)
    got = os.path.getsize(image)
    if got != size:
        sys.exit(f'{image} is {got} bytes, {dev} is {size}: the pull was interrupted')
    print(f'{human(size)} pulled, {human(holes)} of it was zero (not stored: the image is sparse)')
    return size


def changed_runs(before, after, gap_blocks):
    """4 KiB block runs that differ, merging gaps so one push covers nearby edits."""
    size = os.path.getsize(after)
    if os.path.getsize(before) != size:
        sys.exit('the two images are not the same size')
    total = -(-size // BLOCK)  # the last block of the partition can be shorter than 4 KiB
    step = (8 << 20) // BLOCK
    runs = []
    with open(before, 'rb') as fb, open(after, 'rb') as fa:
        base = 0
        while base < total:
            n = min(step, total - base)
            want = min(n * BLOCK, size - base * BLOCK)
            bb, ba = fb.read(want), fa.read(want)
            if len(bb) != want or len(ba) != want:
                sys.exit('an image ended early while comparing')
            if bb == ba:  # the common case: 8 MiB compared at once
                base += n
                continue

            def same(k):
                return bb[k * BLOCK:(k + 1) * BLOCK] == ba[k * BLOCK:(k + 1) * BLOCK]

            i = 0
            while i < n:
                if same(i):
                    i += 1
                    continue
                j = i + 1
                while j < n:
                    if not same(j):
                        j += 1
                        continue
                    k = j
                    while k < n and k - j < gap_blocks and same(k):
                        k += 1
                    if k < n and k - j < gap_blocks and not same(k):
                        j = k + 1
                        continue
                    break
                runs.append((base + i, j - i))
                i = j
            base += n
    return size, runs


def read_range(path, start, count):
    with open(path, 'rb') as f:
        f.seek(start * BLOCK)
        return f.read(count * BLOCK)


def write_runs(phone, dev, image, runs, tmpdir, limit):
    """Push and dd each run, then read it back and compare its SHA-256."""
    size = os.path.getsize(image)
    total = sum(c for _, c in runs)
    print(f'writing {len(runs)} run(s), {human(total * BLOCK)} over adb')
    written = 0
    for index, (start, count) in enumerate(runs, 1):
        off, left = start, count
        while left:
            n = min(left, limit)
            data = read_range(image, off, n)
            if len(data) != min(n * BLOCK, size - off * BLOCK):
                sys.exit(f'run {start}+{count} is past the end of {image}')
            local = os.path.join(tmpdir, 'j7blk')
            with open(local, 'wb') as f:
                f.write(data)
            phone.push(local, '/tmp/j7blk')
            got = phone.sh('wc -c < /tmp/j7blk').strip()
            if got != str(len(data)):
                sys.exit(f'the block file arrived as {got} of {len(data)} bytes (recovery /tmp full?)')
            phone.sh(f'dd if=/tmp/j7blk of={dev} bs={BLOCK} seek={off} count={n} || exit 1')
            phone.sh('sync', check=False)
            back = phone.bytes_out(f'dd if={dev} bs={BLOCK} skip={off} count={n} 2>/dev/null')
            back = back[:len(data)]  # the last block of the partition ends at its real size
            if hashlib.sha256(back).digest() != hashlib.sha256(data).digest():
                sys.exit(f'READ-BACK MISMATCH at block {off}+{n}: nothing further was written. '
                         f'The pre-change image is still at {image}')
            written += n
            off += n
            left -= n
        print(f'  run {index}/{len(runs)} at block {start}: {count} block(s) verified')
    phone.sh('rm -f /tmp/j7blk', check=False)
    phone.sh('sync')
    print(f'{human(written * BLOCK)} written and read back identical')


def copy_image(src, dst):
    """Second copy of the pulled image; a clone where the host can, so it costs no space."""
    p = run([*SUDO, 'cp', '-c' if DARWIN else '--reflink=auto', src, dst], check=False)
    if p.returncode or not os.path.isfile(dst) or os.path.getsize(dst) != os.path.getsize(src):
        shutil.copyfile(src, dst)
    return dst


def attach_image(image, mnt, readonly=False):
    """Mount the HFS+ image. macOS attaches it as a device first; Linux loops it.

    Returns (handle, clone). A read-only mount of a volume that was not unmounted cleanly is
    impossible on macOS: with a dirty journal hfs(5) answers "volume ... is read-only and journal
    is dirty" and mount_hfs exits with EINVAL. Then a clone is repaired and mounted instead, and
    `clone` is its path for the caller to delete. The image itself is never repaired: it is the
    pre-push baseline, and changing it would make the next push diff the wrong thing.
    """
    if not DARWIN:
        opts = 'loop,force' + (',ro' if readonly else '')
        run([*SUDO, 'mount', '-t', 'hfsplus', '-o', opts, image, mnt])
        return image, None

    def attach(path, mode):
        out = run([*SUDO, 'hdiutil', 'attach', '-imagekey', 'diskimage-class=CRawDiskImage',
                   '-nomount', mode, '-noverify', path]).stdout
        dev = next((line.split('\t')[0].strip() for line in out.splitlines()
                    if line.split('\t')[0].strip().startswith('/dev/disk')), None)
        if not dev:
            sys.exit(f'hdiutil did not attach {path}:\n{out.strip()[-1500:]}')
        return dev

    dev = attach(image, '-readonly' if readonly else '-readwrite')
    if not readonly:
        fsck = fsck_cmd()
        mount_hfs = shutil.which('mount_hfs') or '/sbin/mount_hfs'
        if fsck:
            run([*fsck, dev], check=False)  # the phone never unmounts cleanly

        def try_mount(d, ignore_journal=False):
            """Try a normal (or journal-ignored) mount. Refresh the journal after an
            ignored-journal mount so the image ends with a clean, empty journal."""
            if ignore_journal:
                r = run([*SUDO, mount_hfs, '-j', d, mnt], check=False)
            else:
                r = run([*SUDO, 'mount', '-t', 'hfs', d, mnt], check=False)
            if r.returncode:
                return False
            if ignore_journal:
                # Clear the stale on-disk journal and make a fresh one, so iOS cannot
                # replay old transactions over the blocks we are about to write.
                run([*SUDO, 'diskutil', 'disableJournal', mnt], check=False)
                run([*SUDO, 'diskutil', 'enableJournal', mnt], check=False)
            return True

        if try_mount(dev):
            return dev, None
        # A dirty journal can survive a device-level fsck on some hosts (macOS 26.4,
        # hackintoshes): re-attach and retry, then fall back to ignoring the journal.
        run([*SUDO, 'hdiutil', 'detach', dev], check=False)
        dev = attach(image, '-readwrite')
        if fsck:
            run([*fsck, dev], check=False)
        if try_mount(dev):
            return dev, None
        if try_mount(dev, ignore_journal=True):
            return dev, None
        run([*SUDO, 'hdiutil', 'detach', dev], check=False)
        sys.exit(f'could not mount {image} read-write, even ignoring the journal. '
                 f'Try: sudo mount_hfs -j <dev> <mnt>  by hand, or re-pull a fresh image.')
    if not run([*SUDO, 'mount', '-t', 'hfs', '-o', 'rdonly', dev, mnt], check=False).returncode:
        return dev, None

    print('the volume was not unmounted cleanly, and macOS cannot mount a dirty HFS+ journal\n'
          'read-only (that is the mount_hfs "Invalid argument"): repairing a clone for this look,\n'
          'the pulled image itself stays exactly as it came off the phone')
    run([*SUDO, 'hdiutil', 'detach', dev], check=False)
    clone = f'{image}.look'
    copy_image(image, clone)
    run([*SUDO, 'chown', f'{os.getuid()}:{os.getgid()}', clone], check=False)
    fsck = fsck_cmd()
    if not fsck:
        sys.exit(f'fsck_hfs is missing, so the dirty volume cannot be repaired: install it, or '
                 f'run inspect on {image} from Linux')
    run([*fsck, clone], check=False)
    dev = attach(clone, '-readwrite')
    for opts in (['-o', 'rdonly'], []):
        if not run([*SUDO, 'mount', '-t', 'hfs', *opts, dev, mnt], check=False).returncode:
            return dev, clone
    run([*SUDO, 'hdiutil', 'detach', dev], check=False)
    sys.exit(f'could not mount the repaired copy {clone} either: nothing was written to {image}')


def detach_image(handle, mnt):
    run([*SUDO, 'umount', mnt], check=False)
    if DARWIN and handle:
        run([*SUDO, 'hdiutil', 'detach', handle], check=False)


def writable(mnt):
    """The volume must be read-write: a dirty HFS+ volume can come up read-only."""
    probe = os.path.join(mnt, '.j7-write-test')
    if run([*SUDO, 'touch', probe], check=False).returncode:
        return False
    run([*SUDO, 'rm', '-f', probe], check=False)
    return True


def do_push(args):
    require_posix('push', 'install the bundles')
    if not os.path.isfile(args.tar):
        sys.exit(f'{args.tar} does not exist: run "stage" first (or download the '
                 f'j7-root-extras artifact)')
    precheck_sudo()
    phone = Phone(args.adb)
    dev = phone.userdata(args.dev)
    image = args.image
    if not image:
        image = args.before
        free = shutil.disk_usage(os.path.dirname(os.path.abspath(image)) or '.').free
        size = int(phone.sh(f'blockdev --getsize64 {dev}').strip())
        # macOS clones the working copy, so one image's worth is the ceiling; zero blocks are
        # skipped while pulling, so the real need is usually much smaller than this.
        need = size if DARWIN else 2 * size
        if not args.force and free < need + 512 * MIB:
            sys.exit(f'{image} needs about {need >> 20} MiB free on this PC '
                     f'({free >> 20} MiB free): free some, or pass --image with a fresh pull')
        pull(phone, dev, image, args.force)
    else:
        print(f'using {image} as the pre-change image (it must be a fresh pull of {dev})')

    work = args.work
    print(f'working copy {work}' + (' (an APFS clone: no extra space)' if DARWIN else ''))
    copy_image(image, work)
    run([*SUDO, 'chown', f'{os.getuid()}:{os.getgid()}', work], check=False)
    if not DARWIN:
        fsck = fsck_cmd()
        if fsck:
            run([*fsck, work], check=False)  # the phone never unmounts cleanly

    mnt = tempfile.mkdtemp(prefix='j7root-')
    handle = None
    try:
        handle, _ = attach_image(work, mnt)
        if not writable(mnt):
            sys.exit(f'{mnt} mounted read-only: the volume needs repairing first. Nothing was '
                     f'changed; on macOS attach {work} with hdiutil and run fsck_hfs -fy on it.')
        targets = tar_targets(args.tar)
        changed_tree = install(mnt, args.tar, targets, args.replace)
        if args.dry_run:
            print('--dry-run: nothing written to the phone')
            return 0
        if not changed_tree:
            print('the phone root already has every bundle: nothing written')
            return 0
        run([*SUDO, 'sync'])
        detach_image(handle, mnt)
        handle = None
    finally:
        if handle:
            detach_image(handle, mnt)
        run([*SUDO, 'rmdir', mnt], check=False)

    size, runs = changed_runs(image, work, args.merge_gap_mib * MIB // BLOCK)
    total = sum(c for _, c in runs)
    print(f'{len(runs)} changed run(s), {human(total * BLOCK)} of {size >> 20} MiB')
    if not runs:
        sys.exit('the installed image is identical to the phone: nothing to write')
    if total * BLOCK > args.max_changed_mib * MIB and not args.force:
        sys.exit(f'{human(total * BLOCK)} is more than --max-changed-mib '
                 f'{args.max_changed_mib}: that is not a bundle install, pass --force if sure')
    with open(args.runs, 'w', newline='\n') as f:
        for start, count in runs:
            f.write(f'{start} {count}\n')
    print(f'written ranges saved to {args.runs} (restore mode uses them)')

    with tempfile.TemporaryDirectory() as tmpdir:
        write_runs(phone, dev, work, runs, tmpdir, args.chunk_mib * MIB // BLOCK)
    if not args.keep_work:
        os.unlink(work)
    print(f'done. Reboot out of TWRP: the wallpaper gallery should list its posters now.\n'
          f'Before: {image}  undo with: python3 {sys.argv[0]} restore')
    return 0


def do_inspect(args):
    """List part of a pulled image read-only: the phone's own HFSX cannot be looked at over adb,
    and a read-only mount of the copy changes nothing."""
    require_posix('inspect', 'look inside the image')
    if not os.path.isfile(args.image):
        sys.exit(f'{args.image} does not exist: it is an image "push" pulled')
    precheck_sudo()
    mnt = tempfile.mkdtemp(prefix='j7look-')
    handle = clone = None
    try:
        handle, clone = attach_image(args.image, mnt, readonly=True)
        base = os.path.join(mnt, args.path.strip('/')) if args.path else mnt
        if not os.path.isdir(base):
            sys.exit(f'{args.path} is not on this image')
        total = shown = 0
        for root, dirs, files in os.walk(base):
            dirs.sort()
            for name in sorted(dirs) + sorted(files):
                full = os.path.join(root, name)
                rel = os.path.relpath(full, mnt)
                if args.glob and not (fnmatch.fnmatch(name, args.glob)
                                      or fnmatch.fnmatch(rel, args.glob)):
                    continue
                total += 1
                if shown < args.limit:
                    kind = 'd' if os.path.isdir(full) else 'f'
                    print(f'{kind} {os.lstat(full).st_size:>10} {rel}')
                    shown += 1
        print(f'{total} match(es)' + (f', first {shown} shown (--limit)' if total > shown else ''))
        if args.verbose:
            print('read-only: nothing here was written, and nothing reaches the phone')
        return 0
    finally:
        if handle:
            detach_image(handle, mnt)
        if clone:
            run([*SUDO, 'rm', '-f', clone], check=False)
        run([*SUDO, 'rmdir', mnt], check=False)


def do_restore(args):
    require_posix('restore', 'undo a push')
    if not os.path.isfile(args.runs):
        sys.exit(f'{args.runs} does not exist: nothing was pushed from here')
    if not os.path.isfile(args.before):
        sys.exit(f'{args.before} does not exist: it is the pre-change image, keep it for undo')
    runs = [tuple(int(x) for x in line.split()) for line in open(args.runs) if line.strip()]
    phone = Phone(args.adb)
    dev = phone.userdata(args.dev)
    print(f'undoing {len(runs)} run(s) from {args.before}')
    with tempfile.TemporaryDirectory() as tmpdir:
        write_runs(phone, dev, args.before, runs, tmpdir, args.chunk_mib * MIB // BLOCK)
    print('the phone root is back to the pre-change image (same check the push did)')
    return 0


def do_write(args):
    """Write a whole pulled image back to USERDATA: the full undo when restore is not enough.

    restore rewrites only the blocks the push changed.  A boot on the pushed root writes to the
    volume too (journal replay, orphan cleanup), so those blocks stay changed; writing the whole
    image resets them as well.  Zero chunks are skipped (free space), each written chunk is read
    back and compared, and the state file lets an interrupted run continue."""
    if not os.path.isfile(args.image):
        sys.exit(f'{args.image} does not exist: it is an image "push" pulled '
                 f'(device/USERDATA-before.img)')
    phone = Phone(args.adb)
    dev = phone.userdata(args.dev)
    size = int(phone.sh(f'blockdev --getsize64 {dev}').strip())
    have = os.path.getsize(args.image)
    if have != size:
        sys.exit(f'{args.image} is {have} bytes, {dev} is {size}: not an image of this partition')
    with open(args.image, 'rb') as f:
        head = f.read(8192)
    if b'H+' not in head and b'HX' not in head:
        sys.exit(f'{args.image} has no HFS+ volume signature in its first 8 KiB: not the iOS root')
    chunk = args.chunk_mib * MIB
    total = -(-size // chunk)
    done = set()
    if os.path.isfile(args.state):
        done = {int(x) for x in open(args.state).read().split()}
    state = open(args.state, 'a')
    zero = bytes(chunk)
    written = skipped = same = 0
    start = time.time()
    with tempfile.TemporaryDirectory() as tmp, open(args.image, 'rb') as f:
        local = os.path.join(tmp, 'chunk.img')
        for index in range(total):
            offset = index * chunk
            data = f.read(chunk)
            if not data:
                sys.exit(f'{args.image} ended at {offset} bytes, {dev} is {size}')
            if len(data) == chunk and data == zero:
                skipped += 1  # free space in the HFS volume: nothing to restore
                continue
            if index in done:
                same += 1
                continue
            off_mib = offset // MIB
            want = hashlib.sha256(data).hexdigest()
            count_mib = -(-len(data) // MIB)
            back_cmd = (f'dd if={dev} bs=1048576 skip={off_mib} count={count_mib} 2>/dev/null | '
                        f'head -c {len(data)} | sha256sum')
            if args.diff:
                back = phone.sh(back_cmd).split()[0]
                if back == want:
                    state.write(f'{index}\n')
                    state.flush()
                    done.add(index)
                    same += 1
                    continue
            with open(local, 'wb') as out:
                out.write(data)
            phone.push(local, '/tmp/j7chunk.img')
            out = phone.sh(f'dd if=/tmp/j7chunk.img of={dev} bs=1048576 seek={off_mib} '
                           f'2>&1; rm -f /tmp/j7chunk.img', check=False)
            back = phone.sh(back_cmd).split()[0]
            if back != want:
                sys.exit(f'chunk {index} readback mismatch: {back} != {want}\n{out}')
            state.write(f'{index}\n')
            state.flush()
            done.add(index)
            written += 1
            if (index + 1) % 16 == 0:
                rate = offset / MIB / max(time.time() - start, 1)
                print(f'{offset >> 20} MiB of {size >> 20} MiB: {written} chunks written, '
                      f'{same} already there, {skipped} zero chunks skipped, {rate:.0f} MiB/s',
                      flush=True)
    state.close()
    phone.sh('sync')
    print(f'done: {total} chunks, {written} written, {same} already there, {skipped} zero chunks '
          f'skipped. Reboot out of TWRP into the normal boot.')
    return 0


# ---------------------------------------------------------------- main

class _Parts:
    """File-like concatenation of split .gz parts."""

    def __init__(self, paths):
        self.files = [open(p, 'rb') for p in paths]

    def read(self, n=-1):
        out = b''
        while self.files and (n < 0 or len(out) < n):
            data = self.files[0].read(-1 if n < 0 else n - len(out))
            if not data:
                self.files.pop(0).close()
                continue
            out += data
        return out


def do_flash(args):
    """Write a split, gzipped ios-root image to USERDATA through TWRP adb.

    TWRP's adbd ignores exec-in and adb shell truncates binary stdin, so the decompressed stream
    travels as files: 64 MiB chunks; an all-zero chunk is written on the phone from /dev/zero,
    every other chunk is gzip'd, pushed to /tmp, written at its offset with dd and read back for
    a SHA-256 comparison.  The state file lets an interrupted run continue."""
    missing = [p for p in args.parts if not os.path.isfile(p)]
    if missing:
        sys.exit(f'missing part(s): {" ".join(missing)}')
    chunk = args.chunk_mib * MIB
    phone = Phone(args.adb)
    dev = phone.userdata(args.dev)
    size = int(phone.sh(f'blockdev --getsize64 {dev}').strip())
    done = set()
    if os.path.isfile(args.state):
        done = {int(x) for x in open(args.state).read().split()}
    state = open(args.state, 'a')
    stream = gzip.GzipFile(fileobj=_Parts(args.parts))
    zero = bytes(chunk)
    index = written = skipped = same = 0
    total = hashlib.sha256()
    start = time.time()
    zero_run = None

    def clear(first, end):
        n = (end - first) * chunk // MIB
        # No conv=fsync: TWRP's toybox dd has conv= disabled and fails without writing.
        phone.sh(f'dd if=/dev/zero of={dev} bs=1048576 seek={first * chunk // MIB} '
                 f'count={n} 2>/dev/null', check=False)
        for i in range(first, end):
            state.write(f'{i}\n')
        state.flush()

    with tempfile.TemporaryDirectory() as tmpdir:
        local = os.path.join(tmpdir, 'chunk.gz')
        while True:
            data = stream.read(chunk)
            if not data:
                break
            total.update(data)
            offset = index * chunk
            if offset + len(data) > size:
                sys.exit(f'image is larger than USERDATA ({size} bytes)')
            if len(data) == chunk and data == zero:
                if zero_run is None:
                    zero_run = index
                skipped += 1
                index += 1
                continue
            if zero_run is not None:
                clear(zero_run, index)
                zero_run = None
            if index in done and not args.diff:
                same += 1
                index += 1
                continue
            seek = offset // MIB
            count = -(-len(data) // MIB)
            want = hashlib.sha256(data).hexdigest()
            back_cmd = (f'dd if={dev} bs=1048576 skip={seek} count={count} 2>/dev/null | '
                        f'head -c {len(data)} | sha256sum')
            if args.diff:
                # --diff re-reads every non-zero chunk, including ones an earlier run wrote:
                # a boot can change blocks after the state file was saved.
                back = phone.sh(back_cmd).split()[0]
                if back == want:
                    if index not in done:
                        state.write(f'{index}\n')
                        state.flush()
                        done.add(index)
                    same += 1
                    index += 1
                    continue
            with gzip.open(local, 'wb', compresslevel=1) as f:
                f.write(data)
            phone.push(local, '/tmp/j7rootchunk.gz')
            # No conv=fsync: TWRP's toybox dd has conv= disabled and exits without writing
            # (that is the "dd: conv option disabled" / readback mismatch).
            out = phone.sh(f'gzip -dc /tmp/j7rootchunk.gz | dd of={dev} bs=1048576 seek={seek} '
                           f'2>&1; rm -f /tmp/j7rootchunk.gz', check=False)
            back = phone.sh(back_cmd).split()[0]
            if back != want:
                sys.exit(f'chunk {index} readback mismatch: {back} != {want}\n{out}')
            state.write(f'{index}\n')
            state.flush()
            done.add(index)
            written += 1
            index += 1
            if index % 8 == 0:
                rate = index * chunk / MIB / max(time.time() - start, 1)
                print(f'{index * chunk >> 20} MiB scanned, {written} chunks written, {same} already '
                      f'there, {skipped} zero chunks, {rate:.0f} MiB/s', flush=True)
        if zero_run is not None:
            clear(zero_run, index)
    state.close()
    phone.sh('sync')
    print(f'done: {index * chunk >> 20} MiB image, {written} chunks written now, '
          f'{len(done)} from earlier runs, {skipped} zero chunks cleared. '
          f'Image sha256 {total.hexdigest()}.')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='mode', required=True)

    st = sub.add_parser('stage', help='keep the bundles from the IPSW, outside Git')
    src = st.add_mutually_exclusive_group(required=True)
    src.add_argument('--ipsw', help='the phone IPSW; its OS image is mounted with apfs-fuse')
    src.add_argument('--os', help='an already-mounted OS image (the tree holding Applications/)')
    src.add_argument('--tar', help='an existing j7-root-extras.tar, re-checked')
    st.add_argument('--board', default='d21ap', help='BuildManifest board (default d21ap)')
    st.add_argument('--all-apps', action='store_true', help='every /Applications bundle (~215 MiB)')
    st.add_argument('--out', default=os.path.join('device', 'j7-root-extras.tar'))

    pu = sub.add_parser('push', help='install the tar into the phone root in place')
    pu.add_argument('--tar', default=os.path.join('device', 'j7-root-extras.tar'))
    pu.add_argument('--adb', default='adb')
    pu.add_argument('--dev', help='USERDATA block device in TWRP (default: resolve by name)')
    pu.add_argument('--image', help='reuse a fresh pull instead of pulling again')
    pu.add_argument('--before', default=os.path.join('device', 'USERDATA-before.img'))
    pu.add_argument('--work', default=os.path.join('device', 'USERDATA-work.img'))
    pu.add_argument('--runs', default=os.path.join('device', 'USERDATA-changed.txt'))
    pu.add_argument('--replace', action='store_true', help='overwrite bundles that are present')
    pu.add_argument('--dry-run', action='store_true', help='mount, install locally, write nothing')
    pu.add_argument('--merge-gap-mib', type=int, default=1,
                    help='merge changed runs closer than this (default 1)')
    pu.add_argument('--chunk-mib', type=int, default=32, help='bytes per adb push (default 32)')
    pu.add_argument('--max-changed-mib', type=int, default=512)
    pu.add_argument('--keep-work', action='store_true', help='keep the edited copy of the image')
    pu.add_argument('--force', action='store_true', help='ignore the size and space guards')

    ins = sub.add_parser('inspect', help='list a path in a pulled image, read-only, no pull')
    ins.add_argument('--image', default=os.path.join('device', 'USERDATA-before.img'))
    ins.add_argument('--path', default='',
                     help='path inside the root, e.g. System/Library/ExtensionKit/Extensions')
    ins.add_argument('--glob', default='', help='only names matching this, e.g. "*.appex"')
    ins.add_argument('--limit', type=int, default=100, help='entries to print (default 100)')
    ins.add_argument('-v', '--verbose', action='store_true')

    rs = sub.add_parser('restore', help='write the pre-change ranges back')
    rs.add_argument('--adb', default='adb')
    rs.add_argument('--dev')
    rs.add_argument('--before', default=os.path.join('device', 'USERDATA-before.img'))
    rs.add_argument('--runs', default=os.path.join('device', 'USERDATA-changed.txt'))
    rs.add_argument('--chunk-mib', type=int, default=32)

    fl = sub.add_parser('flash', help='write an ios-root root.img.gz.part* image to USERDATA')
    fl.add_argument('--adb', default='adb')
    fl.add_argument('--dev')
    fl.add_argument('--state', default=os.path.join('device', 'USERDATA-flash.state'))
    fl.add_argument('--chunk-mib', type=int, default=64, help='image bytes per chunk (default 64)')
    fl.add_argument('--diff', action='store_true',
                    help='read each chunk from the phone first and skip it when it already matches')
    fl.add_argument('parts', nargs='+', help='root.img.gz.part00 root.img.gz.part01 ...')

    wr = sub.add_parser('write', help='write a whole pulled image back to USERDATA')
    wr.add_argument('--adb', default='adb')
    wr.add_argument('--dev')
    wr.add_argument('--image', default=os.path.join('device', 'USERDATA-before.img'))
    wr.add_argument('--state', default=os.path.join('device', 'USERDATA-write.state'))
    wr.add_argument('--chunk-mib', type=int, default=32, help='bytes per adb push (default 32)')
    wr.add_argument('--diff', action='store_true',
                    help='read each chunk from the phone first and skip it when it already matches')

    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(
        getattr(a, 'out', None) or getattr(a, 'before', None) or 'device/x')), exist_ok=True)

    if a.mode == 'stage':
        if a.tar:
            stage_from_tar(a.tar, a.out)
        elif a.os:
            require_posix('stage --os', 'stage from a mounted OS image')
            if not os.path.isdir(a.os):
                sys.exit(f'{a.os} is not a directory')
            precheck_sudo()
            stage_from_os(os_root(a.os), a.out, a.all_apps)
        else:
            stage_from_ipsw(a.ipsw, a.board, a.out, a.all_apps)
        return 0
    if a.mode == 'push':
        return do_push(a)
    if a.mode == 'inspect':
        return do_inspect(a)
    if a.mode == 'write':
        return do_write(a)
    if a.mode == 'flash':
        return do_flash(a)
    # restore only writes ranges; nothing here needs the image mounted
    return do_restore(a)


if __name__ == '__main__':
    sys.exit(main())
