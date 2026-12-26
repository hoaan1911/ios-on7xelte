# A5XELTE port progress

This file tracks work on the Samsung SM-A510F (a5xelte, Exynos7580). `NOTES.md` is the original SWEET donor's history. A local build, an observation from the phone, and a working iOS feature are different milestones.

## 2026-10-19 — first XNU entry on the phone

- **Device observation:** The Cortex-A53 reported `ID_AA64MMFR0_EL1=0x1122` from EL1. Its 16 KiB translation granule is unsupported. A separate 4 KiB MMU probe completed on the phone and left `A5XNU001` in the recovery log.
- **Local build:** Xcode 27.1 built a 4 KiB arm64 XNU kernel with the initial entry patch. That first binary still used `MACHINE_CONFIG=SWEET`; it is an entry experiment, not the final a5xelte board target. Kernel SHA-256: `f093a6bc0d8f9c060f6dc4429810f768e00ec3f093ca624f1cd2694bd9a9b444`.
- **Device observation:** The 19,990,544-byte Samsung BOOT candidate (SHA-256 `8dff262ad0934b71396900eefef2ce34b681f0574e5e37ba065fc7482cff5921`) was written to BOOT p10 in TWRP and read back with the same hash. After reboot the user saw the Samsung logo. The subsequent TWRP `/proc/last_kmsg` contained loader marker `A5XNU002` and XNU-owned entry marker `XNUELTE1` at the expected `+0x100` offset. This proves that execution entered XNU's `start_first_cpu`; it does not prove MMU setup, a kernel console, iOS userland, or a usable screen.
- **Partition scope:** The test wrote BOOT p10 only. Recovery, EFS and USERDATA were not written. The phone returned to TWRP. The working Linux BOOT checkpoint remains available separately; it was not restored at the user's request.

## Current A5XELTE build work

- Patches `0085`–`0088` introduce `MACHINE_CONFIG=A5XELTE`, a dedicated board header and ADT identity, GICv2 interrupt handling, virtual timer INTID 27, and guards around SWEET-only framebuffer and sampler code. The port temporarily shares donor `SWEET` compile-time facilities. This compatibility definition must not be taken as hardware equivalence.
- The first A5XELTE link exposed donor-only symbols from the framebuffer and sampler; patch `0088` excludes those paths. The next build **linked** `kernel.development.a5xelte.unstripped` (19 MB, SHA-256 `609163d2bded8bd3a4364ad067dd1a068fb9e4ecf833318bcf0b87fc696013c2`). The full install target then failed in `dsymutil` because the local shell could not open its `/dev/fd/62` process substitution (`Operation not permitted`). This is a packaging/debug-symbol failure after linking, not a successful end-to-end build.
- **Second BOOT attempt:** The linked A5XELTE Mach-O was packaged with a 3,604-byte a5xelte ADT, containing the GICv2 node, and the same Samsung loader. Candidate size: 19,820,560 bytes; SHA-256: `1943b7747f060e74c757f42ff5b8fa646c957773fb904ddcb6daab3d9f094d59`. TWRP wrote only BOOT p10; readback over the entire candidate matched that hash. The user saw the Samsung logo and returned to TWRP. The recovered 2 MiB `/proc/last_kmsg` (SHA-256 `7c19efd088589addfab0d0ecbc00276cece8aedf32e44d4aefdb0f748ef255da`) contains `A5XNU002` at offset `0x7f41` and XNU-owned `XNUELTE1` at `0x8041`, again exactly `+0x100`. Loader state is 5, with entry PA `0x8141a488`, ten segments and boot args PA `0x823cd000`. **The A5XELTE-named kernel reached its XNU entry on the phone.** No later MMU, interrupt or console checkpoint was observed.
- **Early screen test:** A temporary loader wrote text to the `s3cfb.bootloaderfb=0x67000000` RAM address and a temporary XNU entry routine wrote a green rectangle. The BOOT candidate was 19,822,608 bytes, SHA-256 `3333be3a95d87f44faed4079b52ee6e67d641c389cfc1f7e78f553a4b75c55a4`; BOOT p10 readback matched. The user saw **only the Samsung logo**. TWRP's recovery log (SHA-256 `3be3f1cae0b2204c01a8f57642da748eb647f22f7e444d23c2493ac554a4059d`) still contains `A5XNU002` and `XNUELTE1` at offsets `0x19b1e1` and `0x19b2e1`. The direct RAM writes did not produce visible output. This temporary code was removed from the working source; see `docs/a5xelte-screen-console.md` for the Linux-driver comparison.
- **DECON screen milestone:** The loader now follows the Exynos7580 Linux driver's bounded DECON/DSIM handoff and scans out a new buffer at `0x67000000`. Patch `0089` adds a green XNU entry block and a blue block after 4 KiB MMU enable. The 19,824,656-byte BOOT candidate (SHA-256 `82c6556a0216f841dc103e815072bcc0f40f53c0ccce8274b2fff40477afa981`) was written only to BOOT p10 and read back exactly. **The user saw all four loader labels and both green and blue XNU blocks.** This proves the physical display path and XNU instructions after MMU enable. It does not establish `arm_init` or general console output. TWRP `/proc/last_kmsg` (SHA-256 `4e32198cbb98b8fae915fb6927f77136b69d730b61ed9c5ed9993b482786a40c`) contains `A5XNU002` at `0x137ec4`, `XNUELTE1` at `0x137fc4`, display state `5`, power status `0x3000f`, post-handoff DECON status `0x8010010f` and FB_START `0x67000000`.
- **First text-console candidate:** A 4 KiB A5XELTE XNU with early `arm_init` stage text and an ADT-backed `a5xelte-fbcon` serial console linked (Mach-O SHA-256 `f02bbff37c0c7aefb7eb8199060be5168827de4ed4797b150c313e9556e35c19`). Its 19,824,656-byte BOOT candidate (SHA-256 `33371f5628cf82d14d31d997b58424e8e886d12252ecbb312bdef8e58d8d37a0`) was written to BOOT p10 and exact bytes read back. **The user still saw only the four loader lines and two XNU blocks.** No `arm_init` stage or `kprintf` text was visible.
- **Assembly stage diagnostic:** An updated 19,824,656-byte BOOT image (SHA-256 `351f915f10a18217b5617a9cafe3dcf92f19617349a6b6b1b32a88b1c9f5d8c9`) added loader labels and XNU-owned status blocks after enabling FP at EL1, after CPU tunables, and immediately before `ret` to `arm_init`. BOOT p10 readback matched. **The user reported five total blocks**, so all three new assembly checkpoints executed after the original green entry and blue post-MMU blocks. No `A5 XNU STAGE` C text was reported. This narrows the remaining problem to the branch/C entry or early framebuffer text path; it does not establish execution inside `arm_init`.
- **First XNU-owned screen text:** Patch `0092` adds an assembly renderer using XNU's `iso_font`, with no C runtime or stack, at XNU entry and after MMU enable. The linked Mach-O SHA-256 is `54e29e2a1d91e7e790e32792e6556a8dbf1af75b4682db3dac39b035bd2842f4`; the BOOT candidate is 19,824,656 bytes, SHA-256 `3d3594a3d92f333878c2238a47786440e7d8711876b72a2dfed099851489a5c6`. TWRP wrote only BOOT p10, and exact candidate bytes read back with the same hash. **The user saw both XNU-rendered messages, `XNU ENTRY` and `XNU MMU ON`, on the phone.** This is XNU-owned text before C startup; it is not `kprintf` or an iOS console. No `A5 XNU STAGE` C text has been reported.
- **39-bit kernel VA and C startup:** Patch `0093` replaces the macOS `ARM_LARGE_MEMORY` kernel link address (`0xfffffe0007004000`, outside the A5's configured 39-bit TTBR1 range) with `0xfffffff007004000` for A5XELTE only. The new linked Mach-O SHA-256 is `0bad1b43983dc8aa14976cc81593f00d51ffd48778f60a9bdd9d978b1b0ff51b`. The 19,709,968-byte BOOT candidate SHA-256 is `a8eafe99fa19dc5f7848df02194af251f3bbfa42af07241abedcdf3a2df2fdcf`; TWRP wrote BOOT p10 only and the exact image read back with the same hash. **The user's screen photo shows XNU C startup stages 1–4: `arm_init`, `PE_init_platform`, `ml_parse_cpu_topology`, and `cpu_bootstrap` completed.** XNU then printed `Undefined kernel instruction: pc=0xfffffff0072a92c4 instr=b8280028 @sleh.c:951`. This is a kernel panic, not a completed XNU boot or iOS startup.
- **Instruction diagnosis and A53 rebuild:** Disassembly of that exact linked Mach-O maps `0xfffffff0072a92c4` to `ldadd w8, w8, [x1]` in `lck_grp_reference`, generated from `os_atomic_inc(cnt, relaxed)`. Cortex-A53 implements ARMv8.0 and cannot execute this ARMv8.1 LSE instruction. A local compiler reproduction showed Apple's arm64 default CPU (`apple-m1`) emits `ldadd` even with `-march=armv8-a+crypto`, while `-mcpu=cortex-a53 -march=armv8-a+crypto` emits an ARMv8.0 `ldxr`/`stxr` loop. Patch `0094` selects Cortex-A53 code generation. Patch `0095` disables the board's unsupported PAN register path. Patch `0096` replaces two `casa` instructions in the commpage trylocks with one-attempt LL/SC sequences, preserving their non-blocking behavior. REA's binary inspection could not start because its provider process did not have Ghidra/Java configured; this diagnosis uses the local Mach-O disassembler and source.
- **External archive check:** The first A53 XNU link still contained 22 LSE instructions in firehose functions. They came from the separately built `libfirehose_kernel` archive, not the board XNU compiler flags. The archive was rebuilt for Cortex-A53 from the staged libdispatch source (repeatable with `tools/a5xelte-build-firehose.sh`) and XNU was relinked. The new Mach-O SHA-256 is `3be8b30a251ecda0a61ad3e7ffc3e13765b232e2221833a786ad4c8d36b5162b`; a full disassembly scan found no `cas`, `ldadd`, `ldclr`, `ldeor`, `ldset`, or `swp` LSE mnemonics. `lck_grp_reference` now has `ldxr`/`stxr`. The final `dsymutil` step still fails on local `/dev/fd` permissions after the kernel link; the tested input is the linked unstripped Mach-O.
- **A53 BOOT trial and native panic text:** A 20,127,760-byte BOOT image was packaged from that Mach-O and the same display loader, SHA-256 `1de5bf676720a7a94884611816d5792ded8d891ae1b1e124c1cdd9007f2e3b1d`. TWRP reported `omni_a5xelte`; the image was written only to BOOT p10 and read back with the exact same hash. **The user's screen photo shows `kprintf initialized`, `pmap_startup`, `vm_page_bootstrap` (119857 free pages), VM bootstrap, and a native XNU panic:** `kmem_range_init: vm_map_locate_space failing for claim zones @vm_kern.c:3645`. It also reports `pe_arm_map_interrupt_controller: failed to find the interrupt-controller`; that ADT issue is a separate pending item. This is progress through VM bootstrap, not a complete XNU boot.
- **Zone VA correction:** `zalloc.c` selects a fixed 128 GiB zone VA claim for `XNU_PLATFORM_MacOSX`. The A5XELTE non-large 4 KiB kernel uses a compact address layout with roughly 48 GiB of heap VA, so the 128 GiB claim cannot fit. Patch `0097` selects the existing 24 GiB zone VA size for this board while leaving other Mac targets unchanged. The corrected Mach-O linked (SHA-256 `c05856182eec7a33bf22cc6c5a52f599a10b378c5ee87bf8f031520426066805`); the final `dsymutil` operation still hit the local `/dev/fd` error. The 20,127,760-byte BOOT image SHA-256 is `a0535c2125c41524a1087e57f7aba14b8260051fc80cf83434a06a5276cc79d1`; TWRP wrote only BOOT p10, full-size readback matched, and the phone rebooted. The user screen photo verified it progressed beyond this `zones` failure.
- **Zone trial screen result:** The user's next screen photo shows XNU progressed beyond zone allocation into IOKit platform initialization, then panicked with `Kernel data abort` at PC `0xfffffff00793cd94`, FAR `0x28`, LR `0xfffffff0079abe38`. The exact Mach-O maps this to `SHA1Init` called from `IOPlatformExpertDevice::generatePlatformUUID()`. The load at PC dereferences `g_crypto_funcs->ccsha1_di`; the register dump shows that pointer was zero. The donor's portable SHA-1 path is guarded by `ARM64_BOARD_CONFIG_SWEET`, while A5XELTE has its own board flag and no corecrypto kext. This is a confirmed null dereference, not an ARM instruction trap.
- **Portable crypto and interrupt setup candidate:** Patch `0098` enables the existing portable SHA-1, SHA-2, AES and MD5 sources for A5XELTE without defining the SWEET board globally. Disassembly of the newly linked SHA-1 function calls `br_sha1_init` instead of dereferencing `g_crypto_funcs`. The previous screen had also reported `pe_arm_map_interrupt_controller: failed to find the interrupt-controller`; XNU searches the ADT property value `master`, while the A5 node had an empty boolean. The ADT now supplies `master`. Patch `0099` allows Exynos7580's architected virtual timer (GIC PPI 27) without inventing an MMIO timer register range. The new Mach-O SHA-256 is `a1a489b2f5132720b28de566da7a254830ea2f6c5f4f18ffabf39aade2e87a3b`; the final `dsymutil` step still fails on local `/dev/fd` access after linking. The 20,152,336-byte BOOT image SHA-256 is `33d89b37112264182d8be439b6547ea746bee8af0e8ef5f193ed6389d4e2442e`; TWRP wrote only BOOT p10, exact readback matched, and the phone rebooted. **The user's screen photo shows it reached zone map creation, IOKit memory ownership, OSLog/Firehose, scheduler and IPC pthread initialization, then panicked on a recount assertion:** `(snap->rsn_time_mach & RCT_PR_IDLING) == 0` at `recount.c:964`. This is a later runtime stop, not proof that interrupt delivery or iOS userland works.
- **Counter epoch device result:** `recount_snapshot()` reads `ml_get_speculative_timebase()`, which adds `cpu_base_timebase` to `CNTVCT_EL0`. `recount_processor_run()` reserves bit 63 of that result as `RCT_PR_IDLING`; the earlier assertion therefore means the sampled Mach time carried that bit. The 4 KiB probe measured `CNTFRQ_EL0=0`, but did not capture `CNTVCT_EL0`, so the exact hardware counter epoch remains unmeasured. Patch `0100` starts the A5XELTE boot CPU's Mach time at one tick by setting a software offset after `cpu_data_init()`; it does not mask the recount assertion or write timer registers. Xcode linked the Mach-O (SHA-256 `440475624fa9c0dde00afb6e7fbc53e47e9030dd962b1746728d04eb65757bfe`); `dsymutil` again failed afterward on `/dev/fd/62`. The 20,152,336-byte BOOT candidate has SHA-256 `11463c70b363690c2f5bbbc2f14cc02443d96ed714d0f6b95383d826120e885d`. TWRP identified `a5xelte`; VM, device file, and BOOT p10 readback hashes all matched. Only BOOT p10 was written. **The user's new screen photos show `recount` passed, SGI1 self-IPI reported OK, one CPU initialized, HFS registered, and `mbinit` completed.** The next panic is `pthread kernel extension not loaded (function table is NULL)` at `pthread_shims.c:318`.
- **A5XELTE pthread device result:** The donor's built-in libpthread sources existed, but `sweet_pthread_init.c`, `sweet_pthread_support.c`, `sweet_pthread_synch.c`, and the related `ksyn_waitq_element` layout were guarded only by `ARM64_BOARD_CONFIG_SWEET`. On the prior A5 build, `sweet_pthread_init.o` had no symbols and no registration startup entry; this explains the null function table. Patch `0102` enables the same paired Apple libpthread-514.100.2 provider for `ARM64_BOARD_CONFIG_A5XELTE`, and its staging script now accepts A5XELTE. Patch `0101` gives the active boot CPU its Cortex-A53 name, restricts the A5 topology to the tested CPU0, and labels CPU logs A5XELTE; the donor class/source remains shared pending a separate structural migration. The linked Mach-O SHA-256 is `7a3166988a8ae5d757e5d1f07bead92ced43f31c05da1d01e19ebfde483fae04`. Its symbol table contains the `EARLY_BOOT` registration entry, `pthread_internal_functions`, and `sweet_pthread_start`; final `dsymutil` again failed on `/dev/fd/62`. The 20,197,392-byte BOOT candidate SHA-256 is `d69b3fe71dbc9918b7efbbb90162cff6d07ebd2f49e1d0b687668499b596ebca`. TWRP identified `a5xelte`; VM file, TWRP file, and BOOT p10 exact-size readback all matched that hash. Only BOOT p10 was written. **The user's screen photos show `A5XELTE pthread: libpthread-514.100.2 registered`, CPU0 SGI1 success, HFS registration, network kernel threads running, and passing Skywalk self-tests.** It then waits for an `IOMedia` service with `Content=Apple_HFS` because no RAM disk was included and the A5 eMMC XNU path is absent. `Failed to write boot-picker-bringup-reason to NVRAM` appears later; this is a separate, nonfatal diagnostic.
- **HFS RAM disk device result:** Alpine VM `hfsprogs` formatted an 8 MiB temporary HFS+ image (SHA-256 `c34463255f2311874df78ec0b48e2bedb22de1d162ec39b3989cf2f39daea471`, HFS+ signature `48 2b` at byte 1024). `mkpayload.py --ramdisk` placed it at physical `0x82428000` and added `/chosen/memory-map/RAMDisk`; the boot line selects `rd=md0`. The same linked XNU is used. The 28,586,000-byte BOOT candidate SHA-256 is `bb49e25bd61a15199d6e370d2cea7642438bc46cf08e9b22e9767276b59bbc53`, below BOOT p10's 32 MiB size. TWRP identified `a5xelte`; VM file, device file and exact-size BOOT p10 readback all matched that hash. Only BOOT p10 was written. **The user's screen photos show `Added memory device md0/rmd0`, `BSD root: md0`, then a panic at `IOService.cpp:5200`: `IOBlockStorageDriverClass` assertion failed.** The RAM disk reached the BSD root selection path; HFS mount and iOS userland have not been demonstrated. The image is empty and contains no userland.
- **A5XELTE RAM disk mount result:** The earlier panic was in `IOService::setRootMedia()`. The donor code already tolerates absent `IOBlockStorageDriverClass` and `IOMedia` on its SWEET RAM disk path; A5XELTE selected the other branch and asserted. Patch `0103` extends those two guards to A5XELTE, without adding an eMMC driver or changing partitions. The rebuilt Mach-O SHA-256 is `2f6fdfa557d7f670982c53ed7ea5a628992a5d4cda23acf3cce252c134c4ea1d`; the link completed, followed by the known local `dsymutil` `/dev/fd/62` failure. The 28,586,000-byte BOOT candidate SHA-256 is `0b8c2d7d6ff705f70a04afed1690eb4a65b4f5205b4d51bed33524795c1db8dd`. TWRP identified `a5xelte`; Mac file, VM file, TWRP file and exact-size BOOT p10 readback all matched. Only BOOT p10 was written. **The user's screen photo shows `hfs: mounted A5XNU on device ... (st: 0)`, followed by an attempt to execute `/sbin/launchd`.** The empty 8 MiB volume has no such file, so process 1 panics with `errno 2` at `kern_exec.c:6929`. This proves HFS+ root mount and the transition to userland launch, not a running iOS process.
- Exynos eMMC, an XNU display service, touch, buttons, SMP and iOS root remain unimplemented or unverified in XNU.

## 2026-10-20 — local iPhone 8 Plus IPSW inventory

- The user-provided `iPhone_5.5_P3_16.7.16_20H392_Restore.ipsw` was **moved**, not copied, from Downloads into ignored `research/ipsw/`. No IPSW content is tracked by Git. The ZIP manifest is readable: iOS 16.7.16 (20H392), supported products `iPhone10,5` and `iPhone10,2`, and install identities `d211ap` and `d21ap` (erase and upgrade variants).
- Both device classes name `087-86694-044.dmg` as OS (4,723,392,522 bytes), `087-86588-047.dmg` as `Cryptex1,SystemOS` (2,743,074,816 bytes), and `087-86715-047.dmg` as `Cryptex1,AppOS` (10,485,760 bytes). The DeviceTree members differ: `Firmware/all_flash/DeviceTree.d211ap.im4p` or `DeviceTree.d21ap.im4p`. These are archive member sizes, **not** the installed HFS root size or available eMMC space. The inspector now resolves the `Cryptex1,` manifest keys instead of reporting both cryptexes absent.
- No Apple image was extracted, root image built, device identity changed, or partition written during this inventory. The active A5XELTE ADT still retains donor userland identity fields. A read-only Exynos eMMC XNU path and verified root size remain prerequisites for an on-device system disk.

## 2026-10-20 — read-only eMMC GPT probe candidate

- Patch `0104` adds an A5XELTE-only, boot-arg-gated (`emmcprobe=1`) Exynos7580 DesignWare eMMC probe. Its register window comes from the A5XELTE ADT (`0x13540000`, `0x2000`) and the working Linux device tree. It checks the enabled clock and host FIFO width, preserves bootloader bus timing, disables DMA for polled PIO, sends only CMD17 for LBA1, and tests for `EFI PART`. The FIFO offset and data width follow the downstream `dw_mmc` source; the timeout field uses the verified native Linux encoding. It has no write command, block device registration or partition mutation path. `rd=md0` remains the boot root.
- **Local build:** The A5XELTE Mach-O linked with `a5xelte_emmc_probe` and `emmc_read_gpt_header` symbols; SHA-256 `ea89bf404fb5656906ea72fc16286558c322597fe236b0ef9c890ec0f36d04ff`. Final `dsymutil` again failed at `/dev/fd/62` after the kernel link. The 28,586,000-byte Samsung BOOT candidate SHA-256 is `406c3ee31fce571f922fad5503c13859ccce9fac4e80b88a8f158ccfaba8aa45`.
- **First flash/readback and phone result:** TWRP identified `a5xelte` and BOOT p10 as a 65,536-sector (32 MiB) partition. The Mac image, temporary transfer copies and exact-size BOOT p10 readback had the same SHA-256. Only BOOT p10 was written. The user's screen photo shows `A5XELTE eMMC: host ctrl=10 status=8906 clk=1 hcon=8e42541`, then `CMD17 timeout rint=424 words=64/64`. Software performed 64 FIFO reads, but `0x424` includes host-timeout bit 10 and lacks data-over bit 3; the later counter capture shows only 256 actual bytes transferred. The sector is **not yet accepted as valid GPT**. XNU continued to mount `md0` and reached the expected missing `/sbin/launchd` panic. The next revision acknowledged RXDR after FIFO drain, treated host timeout as an error, used the Linux-verified timeout value, and printed the first word and transfer counts. The user requested direct Mac ADB for subsequent transfers instead of the VM USB route used in the first attempt.
- **Second local build, flash and phone result:** The RXDR/timeout diagnostic revision linked as Mach-O SHA-256 `dbe480eec211a1392523922c56d0836d021e97024bf437468612092418970eb2`; final `dsymutil` failed at `/dev/fd/62` after link. The 28,586,000-byte BOOT candidate SHA-256 is `753d9d2b254fef0196b5c44decbb4ae09a045828baf665046d0dc64188107acd`. Direct Mac ADB identified `a5xelte` TWRP, pushed this exact image, wrote only BOOT p10, and read back the exact image length with matching SHA-256. The user's next screen photo shows `CMD17 error rint=424 status=808d09 words=64/64 first=2049464520494645 tcbc=256 tbbc=0` (line wraps on screen). The first word is the low 32-bit `EFI ` fragment duplicated, and the controller transferred only 256 of 512 bytes. The working Linux port sets `CONFIG_MMC_DW_FORCE_32BIT_SFR_RW=y`: each 64-bit FIFO unit must be read as two 32-bit SFR accesses at `DATA` and `DATA+4`. The XNU probe is being corrected accordingly. GPT validity is still unverified.
- **Third local build, flash and phone result:** The paired 32-bit FIFO access variant linked as Mach-O SHA-256 `79d2906efb9c58f95beac838791542ae5f70b0e8c3869f3da969222423328dfd` and packaged as a 28,586,000-byte BOOT image SHA-256 `1a15ada941a86dbf6cd0ab65d1ba0706e36f1d0ce61953e3f38916f62ae510a4`. Final `dsymutil` again failed on `/dev/fd/62` after link. Mac ADB transferred the image to `a5xelte` TWRP, wrote only BOOT p10 and obtained an exact-size readback with the same SHA-256. The user's screen photo shows `A5XELTE eMMC: read-only GPT LBA1 OK, entries=128, ver=270a, fifo=64-bit`; the paired 32-bit FIFO reads now yield a valid GPT signature on the physical phone. XNU still selected the HFS `md0` RAM disk and reached the expected missing `/sbin/launchd` panic. A GPT read is not yet a block device or disk root mount.

## 2026-10-20 — SYSTEM HFS root transition

- The user explicitly authorized erasing all of Linux SYSTEM p20 for a dedicated HFS+ root and declined another backup. The earlier Linux-port notes record a full 3,145,728,000-byte SYSTEM backup on the private VM, but its current availability could not be rechecked over SSH. Recovery p11, EFS p3 and USERDATA p23 remain outside this change.
- **Read-only device inventory:** Mac ADB in TWRP identified `a5xelte`; `SYSTEM` resolves to `/dev/block/mmcblk0p20` and measures exactly 3,145,728,000 bytes. A private read of GPT sectors 0–33 shows Samsung's 512-byte GPT header (rather than the usual 92 bytes). Its CRC and the 128-entry table CRC both match. The `SYSTEM` entry is LBA 507904–6651903, exactly 6,144,000 sectors, the same size as p20.
- **Local XNU build:** Patch `0104` now extends the proven CMD17 reader into a read-only BSD disk named `emmcroot0`; it accepts only the GPT named `SYSTEM` after both CRCs pass, range-checks every request, and has no eMMC write command. `rd=emmcroot0` selects it as BSD root. The 20,139,792-byte XNU Mach-O linked; as before, the subsequent local `dsymutil` step failed on `/dev/fd/62`. The 20,199,440-byte Samsung BOOT candidate has SHA-256 `484283b0ad9e815bb06725bc46c8fd187ced1be2a6033016ed2e47d82e7afa8e`. Device boot and HFS mount from p20 remain unverified until the phone test.
- **HFS image, write and readback:** Mac `hdiutil` produced a raw 3,145,728,000-byte journaled HFS+ volume `A5XNU` with 4 KiB allocation blocks and both primary and alternate HFS headers. Its SHA-256 is `5001611ce3f9b9ee4526c763d8877738547e8e59618487158106fdf2b5918ab5`. ADB's binary stream was first tested against TWRP `/tmp` with matching hashes. The full image was then written to **SYSTEM p20 only**; `sha256sum /dev/block/mmcblk0p20` returned the exact image SHA-256, and the device reported the expected 3,145,728,000-byte size. It is an empty filesystem: there is no `/sbin/launchd` or iOS userland yet. The raw file stays in private `/tmp`, outside Git.
- **First disk-root BOOT and phone result:** Mac ADB identified `a5xelte` TWRP, checked the BOOT by-name path as `/dev/block/mmcblk0p10`, checked the 20,199,440-byte candidate file and SHA-256, then wrote only BOOT p10. Exact-size readback SHA-256 matched `484283b0ad9e815bb06725bc46c8fd187ced1be2a6033016ed2e47d82e7afa8e`. The user's screen photo shows `GPT SYSTEM first=507904 sectors=6144000 read-only`, `/dev/emmcroot0 ready`, `BSD root: emmcroot0, major 1, minor 0`, and `hfs: mounted A5XNU on device b(1, 0)`. **The physical phone has now mounted HFS+ from the persistent SYSTEM p20.** The next panic is `rootvp not authenticated after mounting @bsd_init.c:947`: an unsealed HFS root has no Image4/AMFI authentication chain on this lab phone.
- **Unsealed-root fix and second phone result:** Patch `0105` follows the donor's existing unsigned-root path but reports A5XELTE separately. It does not alter eMMC reads or add writes. The new 20,199,440-byte BOOT image SHA-256 is `5823cf2ff0c08a4d13f53f0e806a59c9e1345425d15986edd6b58642e9b69ddb`. Mac ADB TWRP transfer and exact-size BOOT p10 readback matched. The user's next screen photo shows `BSD root: emmcroot0`, `hfs: mounted A5XNU on device b(1, 0)`, `A5XELTE: root volume is not authenticated (error 25); continuing unsealed`, `devfs_kernel_mount: kernel_mount failed: 2`, then attempts to load `/usr/appleinternal/sbin/launchd.development` and `/sbin/launchd`. The empty HFS volume has neither file, so process 1 panics with `errno 2` at `kern_exec.c:6929`. The persistent SYSTEM HFS+ root and transition to userland exec are **device verified**; no iOS userland is installed or running.

## Next verified milestone

Stage the iPhone 8 Plus userland in an exact-size HFSX USERDATA image, select it with `emmcroot=USERDATA`, and observe the first on-device launchd attempt. The persistent SYSTEM p20 HFS+ root mount, unsealed-root continuation and attempted process 1 exec already have screen evidence. Persistent NVRAM, writable XNU eMMC, device identity, the display service and running SpringBoard remain later milestones. See `docs/a5xelte-bringup.md`, `docs/a5xelte-screen-console.md` and `docs/a5xelte-migration-map.md`.

## 2026-10-20 — USERDATA root preparation

- The user authorized complete erasure of USERDATA p23 if the iOS root would not fit in SYSTEM and asked to prioritize SpringBoard over stock applications. Existing GPT reports USERDATA LBA 7,184,384–30,769,151, or exactly 12,075,401,216 bytes (11.25 GiB).
- The local iPhone 8 Plus OS, SystemOS and AppOS images were extracted to private `/tmp` and mounted read-only with actual UID/GID ownership. Their apparent file totals are about 7.49 GiB, 3.13 GiB and 8 MiB respectively. The OS plus cryptexes leave too little space in USERDATA without selection. The new `tools/a5xelte-stage-ios-root.sh` retains launchd, SpringBoard, frameworks and dyld cache while omitting stock apps and large optional assets. Staging and phone execution still require verification.
- A private, case-sensitive HFSX sparse image of the exact USERDATA byte length was staged. It uses 8.7 GiB and leaves 2.6 GiB free. Mac `diskutil verifyVolume` reported a journaled, case-sensitive HFS+ volume with a clean catalog and exit code 0. `/sbin/launchd` and SpringBoard retain UID/GID 0:0, while the dyld shared cache retains 0:80. The donor's generic launchd, Setup and SpringBoard first-boot tweaks were applied; no mobileactivationd data ark was found to seed.
- Patch `0104` now accepts `emmcroot=USERDATA` while retaining `SYSTEM` as the default and keeping the eMMC device strictly read-only. The XNU Mach-O linked with this selector (SHA-256 `5d6346c4c153b9247ff0067cca80b22ada54ba7ce98694d15b139e76ffdac943`); final `dsymutil` again failed on `/dev/fd/62` after link. The 20,199,440-byte BOOT candidate contains `rd=emmcroot0 emmcroot=USERDATA` plus the donor's early userland boot arguments.
- **First USERDATA and BOOT write:** Mac ADB identified `a5xelte` in TWRP, `/dev/block/mmcblk0p23` measured exactly 12,075,401,216 bytes, and BOOT p10 measured 33,554,432 bytes. A read-only virtual device for the staged HFSX image also measured exactly 12,075,401,216 bytes. The full source stream and TWRP `dd` each reported exactly 12,075,401,216 bytes written to p23. The user explicitly asked to skip the full-device hash comparison, so this is a transfer-length check, not a content readback verification. The 20,199,440-byte BOOT candidate was written to p10 and its first eight bytes read back as `ANDROID!`; no full BOOT hash readback was done.
- **USERDATA phone result:** The user's screen photo shows `hfs: mounted A5IOSROOT on device b(1, 0)` and XNU continuing to the first `/sbin/launchd` exec. It then panics on a kernel data abort at `pc=0xfffffff0077ef060`, `far=0x1a0`. The local linked Mach-O symbolicates this to `accelerate_entitlement_queries + 32`, called from `ubc_cs_blob_add`. The AMFI interface pointer is NULL because donor registration is guarded for SWEET only. The populated persistent HFS root is device-verified; launchd has not yet run.
- **A5XELTE AMFI bridge trial:** Patch `0106` enables the donor's built-in AMFI and XML-entitlements interface on A5XELTE and gives its runtime messages an A5XELTE label. The user does not require a production code-integrity chain for this lab bring-up. The revised Mach-O linked, SHA-256 `1af902f3524f288b6452e52356c862bfdd641b9ea4fd057e70b412cb7424abff`; the usual `dsymutil` `/dev/fd/62` failure occurred after link. The 20,219,920-byte BOOT candidate has SHA-256 `f833bffb4baafc1e64e9b309f32511887bd38f0a2cfbcd25a90a3a0a9498bca9`. Mac ADB identified TWRP `a5xelte`, wrote this candidate only to BOOT p10 and read back `ANDROID!` from p10 before reboot. USERDATA p23 was not rewritten for this kernel-only change.
- **launchd executes:** The user's next phone photo shows libignition running inside PID 1, opening `/System/Library/Caches/com.apple.dyld`, and dyld attempting the shared cache. The kernel rejects its CodeDirectory page shift 14 (16 KiB), so dyld reports `code signature registration for shared cache failed`, cannot load `libSystem.B.dylib`, and PID 1 exits. `ignition_level=1` also reports that some cryptex paths require level 2 or 3, but the immediate fatal error is the shared cache registration. This is device proof that launchd began executing, not that it started its jobs or SpringBoard.
- **4 KiB unsigned shared-cache trial:** Patch `0107` lets A5XELTE record a 16 KiB CodeDirectory without trying to hash 16 KiB from a 4 KiB VM page, and disables code-signing enforcement in the shared region for this lab port. The BOOT command line includes `cs_enforcement_disable=1`. The linked Mach-O SHA-256 is `57e7bf2e8d5ebb47a778356a95be6ad499915d6dc037661c0f72d085abc6ab09`; the subsequent `dsymutil` step failed on `/dev/fd/62`. The 20,217,872-byte BOOT candidate SHA-256 is `a7fa97ece6c84ee97925a4dabdf60c1462025f2ca9f20e137d9ddaa0e2985a9c`. Mac ADB wrote only BOOT p10, read its `ANDROID!` header and rebooted. USERDATA was not retransferred.
- **PID 1 boot tasks:** The next phone photo shows launchd's `Bootstrapped Version 7.0.0`, on-demand mode, `fsck`, and `mount-phase-1`. The `mount` task reports `GetMasterBlock: Error 16 opening /dev/emmcroot0`, `mount_hfs: Read-only file system`, then exits status 1 and causes the launchd `mount[3] exited` panic. The 16 KiB dyld cache registration blocker was passed. SpringBoard has not started.
- **USERDATA write trial:** Patch `0108` adds polled CMD24 single-sector writes, using the working Linux driver's paired 32-bit FIFO accesses and a 64-entry FIFO depth from the a5xelte downstream device tree. A boot argument `emmcwrite=1` enables writes only when GPT selected `USERDATA`; SYSTEM remains read-only. The strategy path still checks every request against the selected partition range, supports read-modify-write for partial sectors, and serializes access. The Mach-O linked with SHA-256 `ce378a376e43c889cc7ec703309d7bed32ca4c762492f7e01b4a3b449049293f`; the later `dsymutil` step failed on `/dev/fd/62`. The 20,217,872-byte BOOT candidate SHA-256 is `d913f9483adc57d68906532a7987a16e0cf8badab3cc5e53759edcba31529f81`. Mac ADB wrote only BOOT p10, read `ANDROID!` and rebooted. On-device writable mount and USERDATA writes remain unverified pending the phone screen result.
- **Later boot progress reported from the phone:** The user first reported that the writable candidate passed `system boot started`, then supplied a screen photo showing launchd allowing spawns of `amsaccountsd`, `xpcproxy`, `axassetsd`, `passd`, `bluetoothuserd`, `cloudpaird`, `accessoryupdaterd`, `familynotificationd`, `peopled`, `navd`, `askpermissiond`, `contextstored`, `tccd`, `atc`, `OTACrashCopier`, and `biomed`. The screen also warns that `logd_helper[92]` used more than 50% CPU over 180 seconds (83% recently). There is no panic in this photo. This proves launchd advanced beyond the earlier `mount-phase-1` panic and is attempting more userland jobs; it does not prove each spawned service remained alive, a completed HFS write, SpringBoard process start, or rendered graphics. Leave this slow first boot running until a later log, panic, or visible UI gives a clearer endpoint.
- **Additional live screen evidence:** The next photo shows repeated `xpcproxy` spawn messages, `ACCHWComponentAuthService`, `mobileassetd`, `com.apple.datamigrator`, `lsd`, `MobileGestaltHelper`, and `PowerUIAgent`. It also shows `A5XELTE Sandbox: containermanager op 16` and `op 15`. The `SWEET AKS: powerd ...` lines are donor compatibility labels, not evidence of SWEET hardware. These messages show more launchd activity; repeated `xpcproxy` requests may indicate restarts, and the photo does not show SpringBoard or an iOS frame.
- **Continued runtime:** Another screen photo shows `bluetoothd`, `contactsd`, `assistantd`, `sharingd`, `remindd`, and repeated `xpcproxy` spawn requests. `SWEET AKS` reports successful selector responses for these processes. No SpringBoard name, GUI frame, or panic is visible in this capture; the current phone boot remains a userland-service milestone.
- **Display bridge candidate, local only:** The Linux Exynos7580 DECON handoff and Samsung loader already scan out physical `0x67000000` as 1080×1920 XRGB8888, which the early XNU text proves on-device. The A5 build previously excluded the donor `AppleCLCD`, omitted `/arm-io/disp0`, and left `boot_args.Video` empty. Patch `0109` enables the existing software IOSurface/IOMobileFramebuffer service for A5XELTE, supplies the exact DECON scanout geometry directly, keeps the A5 logical canvas at 1080×1920, and adds a matching `disp0` ADT node. It does not perform cold panel init or add a GPU driver. The active phone is still running the previous BOOT; the candidate has not been flashed or shown on-device.
- **Repeated service attempts:** A further phone photo shows many `bluetoothd` and `xpcproxy` "Allowing spawn" messages, plus `A5XELTE Sandbox: symptomsd privilege 1002 denied`. The message confirms spawn authorization, not process survival. Sustained repetition is consistent with a service restart loop but its exact exit reason is not yet captured. No SpringBoard record is visible.
- **Display candidate build/package:** The first build exposed an A5-only missing `sweet_console_muted` symbol; patch `0109` now includes the console mute hook and preserves panic output. The second local XNU link succeeded with `AppleCLCD` and `IOMobileFramebuffer` symbols, Mach-O SHA-256 `48e127fc38422cd3c573c781b36e49d92bfe951f9139b9ac5d0c06ef2307b18b`; the usual `dsymutil` `/dev/fd/62` step failed after link. The ADT parser confirms `disp0` compatible `samsung,a5xelte-display`. The 20,252,688-byte Samsung BOOT candidate SHA-256 is `ad90032bdf22f06507b4d9a4f20048b937e17b2be66f20a327e99e9ad06e93ab`, with `ANDROID!` header, `emmcroot=USERDATA emmcwrite=1`, and `a5fb_noconsole=1` so the text console mutes after the first software-presented frame. It is a local build and package check only; device graphics are unverified.
- **Display BOOT trial started:** Mac ADB identified TWRP `a5xelte`, confirmed BOOT p10 at `/dev/block/mmcblk0p10` and 33,554,432 bytes, transferred the 20,252,688-byte candidate, wrote exactly that count to p10, read back its `ANDROID!` first eight bytes, and rebooted. USERDATA was not retransferred. Physical display-service registration, frame presentation and SpringBoard remain unverified until the new phone screen result.
- **Later service log:** The user reported `A5XELTE Sandbox: tccd op 5` and continuing console output from that trial. This proves the tccd sandbox hook was reached; the line alone gives neither its result nor evidence of SpringBoard or an iOS frame. The boot remains the display-bridge trial until a later device observation settles it.
- **Persistent boot-log candidate build:** Patch `0110` ports the donor's RAM console ring and periodic flush to A5XELTE's eMMC. `_cnputs` appends without locking or device I/O, including after framebuffer console mute. The logger is opt-in with `a5log=1`, requires the writable USERDATA root, and writes only the first 8,193 sectors (4 MiB + 512 bytes) of the separate GPT-verified SYSTEM p20. Both the root and log sector writer check LBA bounds. This overwrites the former unused `A5XNU` HFS test volume's beginning, which the user authorized erasing; USERDATA remains the iOS root. Recovery p11 and EFS p3 are outside the write ranges. The Mach-O linked with SHA-256 `f4f0ea80a991abfae163f6854e32f7241504687bffca14c48e374e9d401daf63`; the known local `dsymutil` `/dev/fd/62` failure followed the link. The 20,252,688-byte BOOT candidate SHA-256 is `d4f59ca6c5826b4654b6aa9696472a867fb6fb8a9d73418fe4c7799d67904e2a`. Device logging and recovery readback are not yet verified. `tools/a5xelte-log-pull.sh` and `tools/a5xelte-log.py` read and decode the private log after returning to TWRP.
- **Boot-log BOOT trial started:** Mac ADB identified `omni_a5xelte` TWRP and confirmed `BOOT -> /dev/block/mmcblk0p10` and `SYSTEM -> /dev/block/mmcblk0p20` through the platform by-name links. The BOOT and SYSTEM sizes were 33,554,432 and 3,145,728,000 bytes. The 20,252,688-byte candidate was pushed to TWRP, written only to BOOT p10, and its `ANDROID!` header was read back before reboot. This is a transfer/header check, not a full hash readback; the user requested skipping full partition hashes. No device proof of a successful SYSTEM log flush yet.
- **Frame service screen evidence:** On the boot-log trial, the user's phone photo shows `SWEET FB: AppleCLCD 1080x1920 stride 4320 at 0x67000000` below the A5XELTE CPU and platform lines. This confirms AppleCLCD registration with A5XELTE's physical scanout address and geometry on the phone. `SWEET FB` is still a donor label. The photo does not show a presented iOS frame, SpringBoard, or a successful persistent log flush. The user is leaving the device running for five minutes before returning to TWRP for the first log readback.
- **Persistent log recovered from the phone:** After that run, TWRP read the reserved SYSTEM log area. The `A5XLOG1` decoder recovered flush #329 and 234,303 console bytes. The record contains `Early boot complete. Continuing system boot.`, ten SpringBoard spawn authorizations, nineteen backboardd authorizations, 308 bluetoothd authorizations, and eleven fairplayd.H2 authorizations. It contains AppleCLCD registration but no framebuffer swap/present record. Spawn authorization alone does not show whether those processes survived. Two CMD17 errors also occurred; their relation to the missing GUI is unproven. Raw device logs remain private and are not committed.
- **Crash diagnostics and two-core candidate:** Patch `0111` enables the donor's bounded exit/crash diagnostics on A5XELTE and shortens repetitive spawn messages. Patch `0112` prepares CPU0 plus same-cluster CPU1 using the actual Exynos7580 MPIDR IDs 0 and 1, PSCI CPU_ON, banked GICv2 per-CPU initialization and target-mask IPIs. It uses the physical counter for kernel time and blocks direct user-space use of the inconsistent virtual counter, following the verified Linux SMP port. The ADT now describes CPU1; the trial boot argument selects `cpus=2`. This is source preparation, not yet device proof that CPU1 started or that SpringBoard drew a frame.
- **First SMP phone result:** The `0111`/`0112` Mach-O linked (SHA-256 `1ed976ab4739f2086fd3a5b877dccbccf1beacd011f47d3b475e4bfe9c26bb49`); final `dsymutil` failed after link. Mac ADB wrote the 20,252,688-byte BOOT candidate to p10 and read back its `ANDROID!` header. The user's screen photo proves PSCI `CPU_ON rc=0` for MPIDR 1 and shows CPU1 executing `arm_cpu_init()` and `initCPU()` at EL1. It then reports `IRQs=0`, CPU1 not alive after five seconds, and `startup timeout (reset/MMU/GIC/SGI) @SweetCPU.cpp:183`. This is a secondary CPU startup failure, not verified SMP scheduling.
- **SGI-service candidate:** Patch `0113` briefly unmasks CPU1 interrupts inside `initCPU()` to service its queued self-SGI before returning to XNU's startup continuation, then restores the previous mask. It prints banked GIC group, enable, pending, CPU-interface control, priority-mask, and highest-pending state around that step. The revised Mach-O linked (SHA-256 `1992418de65f990750853554c38aeebdf1e34fbb526f9c6d72c9d946584e8e7b`); final `dsymutil` again failed after link. The 20,254,736-byte BOOT candidate SHA-256 is `4d41d9feeaa57d8f9ac2f65869fcfdf5d1e468a7cef8249ce3ecbfecf65bd195`. Mac ADB identified `a5xelte` TWRP, wrote only BOOT p10, read back its `ANDROID!` header, and rebooted. Device result pending.
- **SGI-service phone result and INTID fix:** The user's next photo shows CPU1's own SGI pending (`pending=00000002`, `hppir=00000401`), then consumed (`pending=0`, `hppir=000003ff`) after the brief unmask. `cpu=1 ... NOT alive after 5s` still panics. The GICv2 IAR/HPPIR lower ten bits are the INTID; bits 10–12 encode the sending CPU for SGIs. The shared IRQ handler instead compared the entire `0x401` against `<16`, classifying SGI1 from CPU1 as an ordinary interrupt and never clearing XNU's `SIGPdisabled` flag. Patch `0114` masks the GICv2 IAR with `0x3ff`, preserving the unmasked value for EOI. This is consistent with Arm Trusted Firmware's GICv2 `INT_ID_MASK`. The corrected Mach-O linked (SHA-256 `833ac90d2de1d44e0657ea020c4bf9400df10df70670301c882e52bccb7933bd`); final `dsymutil` still failed after link. The 20,254,736-byte BOOT candidate SHA-256 is `5aa2a060845d719ceddb89a40f0a4438e59151ca5890a52279116273b4d270a8`.
- **Two-core phone result:** Mac ADB identified `a5xelte` TWRP, confirmed BOOT p10 is 32 MiB, wrote the `0114` BOOT image only to p10, checked its `ANDROID!` header, and rebooted. The user reports seeing `A5XELTE CPU: 2/2 CPUs initialized, SGI1 verified` near the start of boot and says the previous CPU1 startup panic no longer occurs. This is user-verified two-core initialization and SGI delivery. Sustained multi-core operation under iOS userland load and an actual SpringBoard frame are still unverified.
- **Two-core runtime log and backboardd crash:** TWRP read flush #62 of the reserved SYSTEM log area: 59,842 console bytes. It confirms `2/2 CPUs initialized, SGI1 verified`, AppleCLCD registration, `exec SpringBoard`, and two `backboardd` launches followed by `NSInvalidArgumentException`: `-[NSURL initFileURLWithPath:]: nil string parameter`. The backboardd crashes are recorded for PIDs 57 and 158. `installcoordinationd` also reports `Failed to fetch system container URL`. `exec SpringBoard` proves an exec event, not successful process survival or a rendered frame. The raw log stays private in `/tmp`.
- **Eight-core source preparation:** The Exynos7580 Linux device tree describes two clusters of four Cortex-A53 cores, with MPIDRs `0`–`3` and `0x100`–`0x103`. Patch `0115` expands the A5XELTE board to eight CPUs and two topology clusters; the ADT generator supplies those seven secondary nodes. `cpus=N` continues to select a prefix. Build and phone verification are separate milestones below.
- **SMP scope narrowed after device tests:** The eight-core trial reached CPU1 but panicked on CPU0 with an unexpectedly owned ticket lock while registering the second physical cluster. Selecting `cpus=4` on the same eight-core-capable source instead produced a user-visible `4/4 CPUs initialized, SGI1 verified`. TWRP recovered flush #181 of the reserved SYSTEM console area (77,413 bytes). That four-core log shows `exec SpringBoard`, repeated `backboardd` SIGABRT crashes with `NSInvalidArgumentException: -[NSURL initFileURLWithPath:]: nil string parameter`, and `installcoordinationd: Failed to fetch system container URL`. It does not show a rendered iOS frame. Raw logs and Apple binaries remain private outside git.
- **Backboardd crash localization:** Symbolication of the stock iPhone 8 Plus iOS 16.7.16 `backboardd` and dyld shared cache maps the failing path to `-[BSSystemContainerForCurrentProcessPathProvider libraryPath]` / `cachesPath`. `backboardd` obtains that provider from `BSPathProviderFactory`; BaseBoard asks `container_system_path_for_identifier` for the system shared directory and passes the resulting string to `NSURL fileURLWithPath:`. The observed `nil` parameter establishes a missing system-container path as the immediate failure. Whether the underlying cause is missing entitlements, containermanagerd failure, or unsupported filesystem/persona behavior remains unproven. The stock `backboardd` carries `com.apple.security.system-container=true`; the local HFS image has the expected `/private/var/containers` parent directories.
- **Container entitlement diagnostic trial:** Patch `0116` adds bounded boot-console traces for the parsed XML entitlement count and `com.apple.security.system-container` value of `com.apple.backboardd` and `com.apple.containermanagerd`. The A5XELTE Mach-O linked with these strings; the known `dsymutil` `/dev/fd/62` error followed the link. A 20,258,832-byte BOOT candidate selects `cpus=4`, USERDATA root and `a5log=1`. Mac ADB identified `a5xelte` in TWRP, confirmed BOOT p10 at `/dev/block/mmcblk0p10` with size 33,554,432 bytes, wrote exactly 20,258,832 bytes to p10, read back its `ANDROID!` header and rebooted. This is a header check, not a full partition hash comparison. Runtime trace and crash outcome await the next TWRP log pull. SYSTEM and USERDATA images were not retransferred.
- **Entitlement trace and other crashes:** TWRP recovered flush #31 (51,708 bytes) from that trial. Four cores again initialized with SGI1. The kernel parsed 80 XML entitlements for `com.apple.backboardd` and found `com.apple.security.system-container=1`; therefore the immediate missing system-container path is not explained by absent backboardd XML entitlement. `com.apple.containermanagerd` had 17 parsed entitlements and `system-container=0`, matching its stock binary, which instead has `com.apple.private.security.container-manager`. The log records one `backboardd` SIGABRT with the same `nil` URL exception and one `lsd` SIGABRT. Symbolication places the `lsd` trace in CoreServices' `-[_LSDefaults systemGroupContainerURL]` lazy initialization; its exact abort reason was not printed. Neither crash is an illegal ARM instruction trap. `launchd` executed `xpcproxy` 144 times and `bluetoothd` 11 times in the recovered window; repeated exec lines alone cannot prove those processes crashed. `usermanagerd` repeatedly failed atomic writes of `usersession.kb` and `persona.kb` with ENOTSUP (45), while `securityd` received an unsupported AKS selector result and the sandbox denied one `logd` and one `rapportd` privilege. No kernel panic appears in the recovered window. Raw logs remain private.
- **A5XELTE HFS atomic-write candidate:** The donor's existing HFS `RENAME_SWAP` fallback (`0052`, `VNOP_EXCHANGE` for two regular files on the same volume) was compiled only with `ARM64_BOARD_CONFIG_SWEET`. Patch `0117` enables that same fallback for A5XELTE. This matches the observed `usermanagerd` ENOTSUP but is a hypothesis for improving the system-container lookup; the next phone log must confirm whether the atomic-write errors and service crashes change. The A5XELTE Mach-O linked, followed by the known `dsymutil` `/dev/fd/62` error. The 20,258,832-byte four-core candidate was written only to BOOT p10 by Mac ADB after checking the 32 MiB partition; the `ANDROID!` header was read back and the phone rebooted. USERDATA and SYSTEM were not retransferred. Runtime result pending.
- **0117 physical screen observation:** The user photographed a white Apple logo near the centre of the Samsung display with console text still visible along the bottom (`SK[0]: __nexus_register` and `rapportd(83): nxprov_create:`). This proves pixels beyond the prior text-only console are being drawn in this boot. It does not yet prove SpringBoard rendered a frame, completed its startup, or reached an interactive home screen. The persistent log from this boot has not been recovered yet; in particular the hypothesized reduction in `usermanagerd` ENOTSUP and container crashes remains unverified.
- **SWEET-only guard audit after 0117 (source inspection, not a device result):** `bsd/kern/kern_mib.c` selects the macOS arm64 compatibility branch for A5XELTE and returns hardcoded `iPad8,6` as `hw.machine` to iOS processes, while the current A5 ADT inherits `iPhone10,3`/`D22AP` from the SWEET donor. Both identities also differ from the installed iPhone 8 Plus IPSW (`iPhone10,2`/`iPhone10,5`): resolve the identity consistently before changing this guard. Syscall 435 `pid_hibernate` is `nosys` on A5XELTE because `syscalls.master` and `bsd/vm/vm_unix.c` include SWEET but not A5XELTE; the donor observed that SpringBoard calls this when an app leaves the foreground, so it is a later navigation blocker. `bsd/kern/kern_core.c` defaults full process core dumps on for A5, unlike SWEET; large daemon crashes may therefore consume time and root space. The SWEET `/dev/null` console tee in `bsd/dev/mem.c` and bounded IOKit open/match diagnostics in `IOUserClient.cpp` are also absent on A5, limiting crash analysis. SWEET-only HFS dirty non-journaled root overrides and Qualcomm UFS, USB, touch, keys, SPMI, RPMh and battery drivers are hardware-specific and should not be enabled wholesale on Exynos. None of these source guards establishes the cause of the current Apple-logo state; inspect this boot's log before making another trial image.
- **0117 recovered log:** TWRP recovered flush #71 (72,322 console bytes) into a private local file. It records `4/4 CPUs initialized`, one `exec SpringBoard`, one `exec backboardd`, `SWEET FB: display on`, five BGRA swaps, then `SWEET FB: display off`. No kernel panic, `NSInvalidArgumentException`, or `usermanagerd` ENOTSUP line occurs in this saved window. The observed Apple logo fading is consistent with the explicit display-off request; this does not prove SpringBoard rendered an interactive frame. `PosterBoard` is missing from the staged minimal root. The log is not committed.
- **0118 Home/HID and touch diagnostic BOOT:** Patch `0118` enables the donor HID buttons and touch provider on A5XELTE, sets the logical touch area to 1080×1920, adds a mechanical Home button to the generated ADT, polls the Linux-documented Exynos7580 GPA2-5 Home GPIO with debounce and routes its edges to the HID provider. Its touch component is currently a **read-only register probe**, not a functioning ZT7538 touch driver: it records interrupt/pin-mux/I²C clock state before PMIC power and I²C implementation. The patch also enables A5's `pid_hibernate` syscall, defaults core dumps off, and adds `a5fb_keep_on=1` to ignore display-off requests for this test. The A5 Mach-O linked; final `dsymutil` failed after link on local `/dev/fd/62` permissions. The 20,258,832-byte BOOT candidate SHA-256 is `ed6b8af5610cc4d390cddf7665fd720aaa65badea219d88486f07f0e1edfff8f`. Mac ADB identified `a5xelte` in TWRP, confirmed BOOT p10 at 33,554,432 bytes, saved the current 32 MiB BOOT contents locally, wrote only the candidate's 20,258,832 bytes to p10, read back its `ANDROID!` header, and rebooted. SYSTEM and USERDATA were not written. Home event, touch probe, display behaviour and iOS runtime results still require phone observation and a later TWRP log pull.
- **0118 phone observation before log recovery:** The user reports that a clock and then the iOS home screen became visible. The interface is extremely slow. Volume buttons responded, and the user subsequently confirmed that the physical Home button also works. The initial lack of Home response was therefore transient or an observation made before the interface responded; its cause is unknown. Touch still did not respond: no touchscreen contacts can be expected from this image because it has no ZT7538 event driver. The runtime bottleneck and touch controller state require the persistent log after a return to TWRP. The visible home screen and working physical keys are user verified; touch and smooth interaction are not.
- **0118 recovered log:** TWRP recovered 127,448 decoded console bytes into a private local file, excluded from Git. It records `4/4 CPUs initialized, SGI1 verified`, one `exec SpringBoard`, one `exec backboardd`, the HID buttons and touch providers opening, and Home, Power and volume GPIO edges reaching HID clients. The touch probe observed GPC3 `con=0` and `pud=0x55`; the I2C2 peripheral clock gate was on, while the PMIC HSI2C3 gate was on but its GPM0 pins were not in the Linux touch power profile. I2C2 itself read `con=0xa stat=0` before initialization. These observations explain why merely registering a touch HID provider does not produce contacts. The repeated `xpcproxy` and `bluetoothd` exec lines do not alone establish crash or restart causes.
- **0119 ZT7538 identity trial:** The working native Linux port identifies a ZT7538 at I2C2 address `0x20` and reads chip code `0xe538` from register `0xcc00`; it powers AVDD through S2MPU03 LDO33. Patch `0119` adds an opt-in, bounded S3C2440 I2C2 transfer that temporarily selects Linux's GPC3 function and pull settings, sends the register pointer, reads two chip-code bytes, logs the result and restores GPC3. It does not configure the PMIC, run touchscreen initialization, alter NVM or report contacts. The A5 Mach-O linked; final `dsymutil` again failed on local `/dev/fd/62` permissions after link. The 20,258,832-byte BOOT candidate has `a5touchbus=1` and SHA-256 `a738982a9b8e80d8de78ddd7058ac844c5c842417b3a2c4415e9c568d44014f8f`. Mac ADB identified TWRP `a5xelte`, saved all 32 MiB of the previous BOOT p10 locally, wrote only p10, read back its `ANDROID!` header and rebooted. Device I2C result and touch events are not yet verified. SYSTEM and USERDATA were not written.
- **0119 recovered log:** TWRP recovered flush #106 (108,419 decoded console bytes) into a private local file. The early I2C2 probe reached the ZT7538 address but logged `address NACK stat=0xf1`; no chip-code bytes were received. The same boot reached `4/4 CPUs initialized`, `exec SpringBoard`, `exec backboardd` and display-on logs. This is consistent with Linux's separate LDO33 touch supply being off, though a bus setup fault remains possible. It does not establish a failed touchscreen IC.
- **0120 early touch text trial:** Patch `0120` adds an opt-in Exynos7580 HSI2C3 PMIC transfer, checks the S2MPU03 ID and the existing LDO33 voltage selector, enables only LDO33 at 3.3 V, then follows the native ZT7538 power-on sequence. It requires chip code `0xe538`, firmware checksum `0x55aa` and readable geometry before enabling mode-0 contact reports. A bounded early kernel thread polls the interrupt GPIO, acknowledges packets and logs up to 256 coordinate lines. It does not yet feed coordinates to iOS HID and does not program touchscreen NVM. Each failed stage logs and aborts touch setup without blocking boot. The A5 Mach-O linked without warnings in the new touch source; final local `dsymutil` failed after link on `/dev/fd/62` permissions. The 20,260,880-byte BOOT candidate has `a5touchlog=1` and SHA-256 `d800007cbca1499aa6652e47bac2db6d9346d75a55845a7b5a1e90d396c6dfdd`. Mac ADB identified `a5xelte` TWRP, saved all 32 MiB of the previous BOOT p10 locally, wrote only p10, read back `ANDROID!` and rebooted. The PMIC, ZT7538 and contact logger runtime outcomes remain unverified until the next screen observation or TWRP log pull. SYSTEM and USERDATA were not written.
- **0120 phone result:** TWRP recovered flush #21 (36,330 decoded bytes) from the reserved SYSTEM diagnostic area. Four CPUs initialized, SpringBoard executed, and physical key events reached HID clients. The PMIC probe stopped at `HSI2C error status=0x20005 irq=0 fifo=0x1000001` and never read the S2MPU03 identity. The status includes `NO_DEV_ACK`; therefore no LDO33 write, ZT7538 initialization or contact polling happened. This does not establish a defective touchscreen. In recovery Linux, `/sys/bus/i2c/devices/3-a066/name` identifies `s2mpu03-pmic`; the `a` in `3-a066` records a ten-bit client registration. The native Linux port previously read ID `0x02` through its standard seven-bit driver, so the address mode on XNU requires a bounded physical test rather than an assumption. Raw boot logs remain outside Git.
- **0121 PMIC address diagnostic trial:** Patch `0121` first tries the existing seven-bit PMIC identity read and, if that fails, resets HSI2C3 and retries in ten-bit controller mode. It logs mode, direction, byte count and controller status. LDO33 can only be enabled after PMIC ID `0x02`, the expected existing voltage selector, and write readback; other partitions and touch NVM are untouched. The A5 Mach-O linked; the known final `dsymutil` `/dev/fd/62` error occurred after link. The 20,260,880-byte BOOT candidate SHA-256 is `9ce9054cace3d907ec6fb1bc7bf63db52662447e32c29d2702dd85dbcb1beb80`. Mac ADB verified `a5xelte` in TWRP and the 32 MiB BOOT p10, saved the entire previous BOOT locally, wrote only p10, read back its `ANDROID!` header and rebooted. The user has not yet reported a phone result or returned to TWRP for the diagnostic log. SYSTEM and USERDATA were not written.
- **0121 recovered PMIC result:** TWRP recovered flush #5 (30,799 decoded bytes). Four CPUs initialized and SpringBoard executed. Both the seven-bit and ten-bit attempts failed in the **read phase** with `status=0x20005` (`NO_DEV_ACK`); the write phase produced no error record. No PMIC identity or LDO33 readback was obtained, and no touch contacts were logged. The ten-bit registration observed in recovery is therefore not by itself a fix. Physical Home/volume events still appear in the log.
- **0122 Linux HSI2C transfer alignment trial:** The working native Linux controller initializes `HSI2C_CTL` with `FUNC_MODE_I2C | MASTER`, while the previous XNU probe used `MASTER` alone. Patch `0122` adds the I2C function bit, uses Linux's 400 kHz timing values for this 100 MHz source, seven-bit address `0x66`, per-message FIFO triggers, and the Linux register programming order. XNU still polls boundedly because it has no HSI2C IRQ handler. PMIC identity and LDO33 voltage checks remain required before any regulator write; no touch NVM operation was added. The A5 Mach-O linked; final `dsymutil` failed after link on `/dev/fd/62`. The BOOT candidate is 20,260,880 bytes, SHA-256 `e08cca903ae37ed7329e6db27eb0d1352cc72eda2e8413a6b792f241f67de49e`. Mac ADB identified `a5xelte` TWRP and 32 MiB BOOT p10, saved the complete previous BOOT locally, wrote only p10, read back its `ANDROID!` header and rebooted. Runtime PMIC, ZT7538 and contact results are not yet established. SYSTEM and USERDATA were not written.
- **0122 recovered result:** TWRP recovered diagnostic flush #76 (79,468 decoded bytes). Four CPUs initialized and SpringBoard executed. The old HSI2C code reported the PMIC register-address write as complete at `status=0x20001`, then stopped the read phase on `status=0x20002`, `irq=0`. On Exynos7, the low nibble of `TRANS_STATUS` is the master state machine; the old XNU code mistook state `1` for completion and state `2` for an Exynos5 abort. No S2MPU03 identity, LDO33 enable, ZT7538 initialization or contact event was observed in this boot.
- **0123 integrated touch candidate and device observation:** Patch `0123` uses the Exynos7 `INT_STATUS` completion/error flags for HSI2C3 and polls the transfer FIFO, with bounded retries and stop/idle handling. It preserves the S2MPU03 ID `0x02`, LDO33 3.3 V selector and readback gates. It also carries the Linux ZT7538 send retry, mode-0 status/slot rules, heartbeat handling, contact release and bounded power-cycle recovery into XNU, and forwards live contacts to `sweet_hid_touch`. No touch NVM programming was introduced. The A5 Mach-O linked; local `dsymutil` still failed after link on `/dev/fd/62`. The 20,260,880-byte BOOT candidate SHA-256 is `b738b00c4fe0c30db58816ea482956ef40abc2df18a98d1c6500f269142e5085`. Mac ADB confirmed `a5xelte` TWRP and 32 MiB BOOT p10, saved the complete prior BOOT privately, wrote only p10, and rebooted. At the user's request, no post-write readback/hash comparison was performed. The user reports both touch log lines and an iOS UI response when touching an on-screen item. Contact reporting and basic iOS touch input are therefore device verified; sustained operation, multitouch and wake behavior remain untested. SYSTEM and USERDATA were not written.
- **0123 performance baseline recovered in TWRP:** A read-only pull of the reserved SYSTEM console area yielded flush #160 and 172,849 bytes. This boot reports `4/4 CPUs initialized, SGI1 verified`, one `exec SpringBoard`, one `exec backboardd`, AppleCLCD at 1080×1920 and working touch/HID events; no `panic(` occurs in the recovered window. It also records 368 `exec xpcproxy`, 45 `exec bluetoothd` and 44 `exec fairplayd.H2` lines. These counts suggest additional service churn but do not establish their exit reasons or CPU cost. The inherited framebuffer code limits A5 to 10 Hz unless overridden and copies presented surfaces on the CPU; this is source evidence, not a measured frame rate. The private raw log remains outside Git. See `docs/a5xelte-gpu-port.md` for the distinct Mali bring-up requirements.
- **0124 display-pacing trial started:** A5XELTE now defaults to a 30 Hz panel-copy cap, retains the donor's 10 Hz default, and logs aggregate actual frames per second, copied bytes and average/maximum CPU copy time every 300 vsync callbacks. This changes CPU presentation only; it does not render with Mali. The Mach-O linked; the usual local `dsymutil` `/dev/fd/62` failure happened after link. A 20,260,880-byte BOOT candidate with `a5fb_hz=30 a5fb_perf=1 a5touchlog=0` was packaged (SHA-256 `aad4a4409d2b2931e872eafae3a5b657e2a398effb57165c008c16791b510ec3`). Mac ADB verified `a5xelte`, BOOT p10 at 33,554,432 bytes and its by-name link, then saved the full current BOOT privately, wrote only p10 and rebooted. Per the user's request, no post-write hash comparison was performed. Actual iOS frame rate, responsiveness and GPU status await physical observation and a later TWRP log pull.
- **0125 GPU resource foundation, not device tested:** A5XELTE ADT now describes the Exynos7580 G3D, CMU and PMU ranges and JOB/MMU/GPU SPIs. The opt-in `A5XELTEGPU` service (`a5gpu=1`) publishes these resources without powering, mapping or submitting work to Mali. The A5 Mach-O linked with its `start()` symbol; the local `dsymutil` `/dev/fd/62` restriction again caused the final build command to exit 2 after link. No 0125 BOOT image has been flashed, no GPU ID has been read and no acceleration is claimed. The 0124 phone trial should establish the display baseline before an active G3D test.
- **0126 passive GPU status trial started:** An explicit `a5gpu=2` mode reads G3D PMU status, checks both native CMU gate banks only if the power domain is already on, and reads Mali `GPU_ID` only if those gates are enabled. It changes no regulator, PMU, clock or GPU register and submits no GPU job. The A5 Mach-O linked with the probe code; the known local `dsymutil` `/dev/fd/62` restriction caused exit 2 after link. A fresh ADT differed from the 0124 one only by the new `/arm-io/gpu` node. A 20,283,408-byte BOOT candidate was packaged (SHA-256 `b41607e5f5ce5d75987b6ac5ebd435afabd7871f95fbabde8905a589554f2c57`). Mac ADB confirmed `a5xelte` TWRP and 32 MiB BOOT p10, saved the full previous BOOT privately, wrote only p10 and rebooted. The user-requested post-write hash comparison was omitted. Device probe result is pending. Missing coordinated BUCK4 and TOP/MIF/INT clock providers still prevent safe active GPU power-on; even a successful ID probe would not establish GPU acceleration.
- **0124 phone performance result:** A read-only TWRP pull of the reserved SYSTEM console area recovered flush #102 (107,493 bytes). `A5XELTE FB` confirms the requested and effective cap were both 30 Hz. Twelve consecutive ~5.3-second metric windows total 23 present calls in 63.857 seconds, about 0.36/s; three windows copied zero bytes. Maximum recorded copy time was 11,589 µs and typical full-frame copies were about 5–6 ms. The cap and memcpy duration therefore do not explain the extremely low present rate in this observed interval. The log shows one SpringBoard and one backboardd exec, 323 xpcproxy execs, 22 bluetoothd execs, 34 fairplayd.H2 execs, 38 `SWEET AKS: SpringBoard sel 8` failures with code `0xe00002c7`, and no `panic(`. Those counts do not establish process CPU usage or exact restart causes. The user reports the GUI is still equally slow.
- **0126 device results and ADT correction:** The first 0126 BOOT printed repeated `IODeviceTreeSupport.cpp:579 unexpected`, because the new `gpu` ADT node advertised interrupts without a parent `#interrupt-cells` description; the early display visibly flickered. The existing SYSTEM ring did not update beyond the 0124 flush. Removing the unused interrupt cells from the ADT left IRQ numbers only as resource-service properties. In the second 0126 BOOT trial, the phone screen showed the service registering and a passive `GPU_ID=07201000`, product `0720` read: the G3D domain and checked CMU gates were already active at that point. Immediately afterward XNU panicked in `vm_map_delete` while `ml_io_unmap` tried to remove a permanent map created by `ml_io_map`. This proves a readable Mali-T720 register, not job execution or iOS acceleration. The second BOOT candidate SHA-256 was `cc583907b6a4a40b279a45e8a61bf11f334612859fd986308aba7ac5831a0f8c`; only BOOT p10 was written, with the working 0124 BOOT backup retained privately.
- **0127 mapping-lifecycle fix trial started:** XNU `osfmk/arm/io_map.c` allocates `ml_io_map` mappings as permanent; `ml_io_unmap` frees through `kernel_map` and therefore panics on them. Patch `0127` uses `ml_io_map_unmappable(..., VM_WIMG_IO)` for the PMU, CMU and GPU register pages before the existing unmaps. This preserves the passive read-only probe and keeps the CPU display fallback. The A5 Mach-O linked; the known local `dsymutil` `/dev/fd/62` restriction again caused exit 2 after link. The 20,283,408-byte BOOT candidate SHA-256 is `7439dd3967b0f90f09d0cdfb53d678317a364c162b3b99582154dac105983ae4`. Mac ADB reconfirmed `a5xelte` TWRP and BOOT p10 size, wrote only p10 and rebooted. Per the user's preference, no post-write hash comparison was performed. Phone runtime outcome is pending.
- **0127 phone result:** The SYSTEM ring pulled in TWRP after the 0127 trial recorded the `A5XELTE G3D` resource service, passive `GPU_ID=07201000` / product `0720`, `exec SpringBoard`, and `exec backboardd`. It recorded no repeat of the `vm_map_delete` panic. The framebuffer reported 30 Hz requested/effective but only 2 presents over 5330 ms in one window (0.3/s); a full 8,294,400-byte copy took about 5.3 ms. This is CPU display evidence, not Mali rendering or an iOS GPU API.
- **0128 offscreen GPU job trial started:** `a5gpu=3` gates on live shader/L2 resources, idle JS1 and unused AS0, maps only a private 16 KiB Mali VA range, and submits one Midgard `WRITE_VALUE` job to zero a sentinel word. Finite polling records completion, fault state and output. The candidate A5XELTE Mach-O linked, while the final `dsymutil` step hit the known `/dev/fd/62` restriction. The private 20,283,408-byte BOOT candidate has SHA-256 `2f2e648930d759794dee9ad7c51c5e6ec064d66b96fa5d3e521a0bdfa941834c`. Mac ADB confirmed a5xelte TWRP and BOOT p10 (32 MiB), saved the previous BOOT privately, wrote only p10, and rebooted. No post-write hash comparison was run at the user's request. Runtime result is pending; this cannot accelerate SpringBoard until a graphics userland contract is implemented.
- **0128 phone result:** Read-only TWRP pull recovered SYSTEM flush #56 (60,286 bytes). GPU ID was `07201000`, AS0 and JS1 were idle and present, but shader/L2 ready masks were zero, so the 0128 job was correctly skipped. SpringBoard and backboardd executed; no panic was recorded. TWRP's own regulator sysfs reported `vdd_g3d 787500 disabled`, which describes recovery, not XNU boot. No Mali execution or iOS acceleration is established.
- **0129 BUCK4 and core power trial started:** Patch `0129` reuses the early touch HSI2C3 PMIC path before touch takes ownership, verifies S2MPU03 ID and BUCK4 control, writes only BUCK4's selector to the Linux-verified 900 mV OPP if needed, and checks readback. It requires inherited TOP mux and a core divider of at least three before powering L2, shader and tiler in Panfrost's order with finite polls. The private `WRITE_VALUE` job remains gated by these checks. The XNU Mach-O linked; final `dsymutil` again failed at `/dev/fd/62` after link. The 20,283,408-byte BOOT candidate SHA-256 is `17291b355097dd3a8525828e8f506ad488f457fda5deaa42f5742f983a0d3d7c`. Mac ADB verified TWRP `a5xelte` and BOOT p10 (32 MiB), wrote only p10 and rebooted; the user-requested post-write hash comparison was omitted. GPU core, job and iOS runtime results await the next device observation and TWRP log pull. This is not yet a graphics renderer.
- **0129 phone result:** TWRP pulled SYSTEM flush #39 (47,531 bytes). The G3D ID and present masks were correct (`shader=3`, `tiler=1`, `l2=1`), but `mux=0` and divider register `0x30` were outside the conservative TOP/3 gate. No BUCK4 write, Mali core power-on or job submission happened. XNU showed 4/4 CPUs, SpringBoard and backboardd, with no recorded panic. This isolated the inherited clock selection as the next prerequisite.
- **0130 safe-clock trial started:** Patch `0130` first verifies BUCK4 at 900 mV, then, only with GPU cores off, mirrors native Exynos7580 CCF: set both dividers to eight, switch the core mux to TOP with bounded status polling, set core /3 and peripheral /4, verify register readback, power L2/shader/tiler, and attempt the same private `WRITE_VALUE` job. It also requires the PMIC check even if firmware left cores already ready. The A5XELTE Mach-O linked; final `dsymutil` failed at `/dev/fd/62` after link. The 20,283,408-byte BOOT image SHA-256 is `ca4e0a223725c6e91863192357ab84766a2e1a79f80ac0cd72169aa7b34a17dd`. Mac ADB verified `a5xelte` TWRP and BOOT p10, wrote only p10 and rebooted; no post-write hash comparison was run. Core/job outcome awaits physical boot and a later TWRP log pull. iOS graphics remain on the CPU path.
- **0130 phone result: first Mali job verified:** A read-only TWRP pull of SYSTEM flush #10 recovered 30,302 bytes. S2MPU03 BUCK4 moved from selector `0x3e` (787500 uV) to readback 900000 uV with enable control unchanged. The clock settled at TOP mux `1`, divider `0x32`, status `0x2/0`; L2 mask `1`, shader mask `3`, and tiler mask `1` all became ready. The one private Midgard `WRITE_VALUE` job completed with job IRQ `0x2`, MMU IRQ `0`, AS fault `0`, and the 64-bit sentinel changed to zero. Four CPUs initialized, SpringBoard and backboardd executed, and no `panic(` was recorded. This proves GPU execution in an isolated buffer, not fragment rendering, framebuffer compositing, or iOS UI acceleration.
- **0131 offscreen fragment-clear trial started:** `a5gpu=4` submits a Mesa 26.2.4 Panfrost v4-style Mali-T720 fragment job on JS0 to clear a private 16×16 RGBA8 buffer and checks all 256 pixels. The existing `a5gpu=3` write-value mode remains available. The A5XELTE Mach-O linked; the final `dsymutil` `/dev/fd/62` restriction still exits after link. The 20,283,408-byte BOOT image SHA-256 is `743ce9330abdf0bcd3630de81033e900a43f88475084deee434ef67ed27b5a04`. Mac ADB confirmed `a5xelte`, BOOT p10 and its 32 MiB size, saved the full working 0130 BOOT privately, wrote exactly 20,283,408 bytes only to p10, and rebooted. No post-write hash comparison was run at the user's request. Fragment completion, pixel output and iOS boot remain unverified until the next TWRP log pull; the test does not accelerate SpringBoard.
- **0131 phone result:** The read-only TWRP pull recovered SYSTEM flush #10 (30,121 bytes). BUCK4, TOP clock, L2/shader/tiler power and Mali ID checks passed. The fragment job reported JS0 IRQ `0x10000`, status `0x58` (`DATA_INVALID_FAULT`), MMU IRQ `0`, AS fault `0`, and `0/256` red pixels; first and last pixels retained the sentinel `0x5a5a5a5a`. SpringBoard and backboardd executed. The GPU did not render this image.
- **0132 page-aligned polygon-list trial started:** Mesa allocates the polygon list in a separate page-aligned BO. Patch `0132` moves the private Mali polygon list from VA `+0x300` to `+0x1000` and the pixel target to `+0x2000`, reserving a full page for each. It adds job-header exception/fault-pointer and GPU fault-register logging. The Mach-O linked; the known `dsymutil` `/dev/fd/62` error followed link. The 20,283,408-byte BOOT candidate SHA-256 is `36319730a577276a07b00617b13292e4a8d80b191d4f1d82ba4c60436638f23b`. Mac ADB confirmed a5xelte TWRP and BOOT p10, wrote exactly that count only to p10, and rebooted. No post-write hash comparison was run. Physical fragment and boot results await the next TWRP log.
- **0132 phone result: first Mali-rendered pixels verified:** TWRP recovered SYSTEM flush #13 (30,922 bytes). JS0 fragment completion IRQ was `0x1`; job header exception was `0x1` (DONE), MMU IRQ, AS fault and GPU fault were zero, and all 256 private target pixels changed from the sentinel to opaque red `0xff0000ff`. SpringBoard and backboardd executed. This proves isolated fragment rendering on the phone, not display scanout or iOS UI acceleration.
- **0133 direct-scanout trial started:** `a5gpu=5` maps 16 pages of the loader's physical DECON scanout buffer into Mali AS0 and submits a one-shot 16×16 opaque-green clear at `(528,944)` with 4320-byte row stride. `a5gpu=4` still tests only private memory. The A5XELTE Mach-O linked; the known `dsymutil` `/dev/fd/62` error followed link. The 20,283,408-byte BOOT candidate SHA-256 is `2b9cff9ee4d52e289e5eb54c732a2eb3fa341c338212da3f3de4090fe830f8e3`. Mac ADB confirmed a5xelte TWRP and BOOT p10, saved the full working 0132 BOOT privately, wrote exactly that count only to p10, and rebooted. No post-write hash comparison was run.
- **0133 phone result: Mali pixels reached the panel:** The user saw the green square. A read-only TWRP pull recovered SYSTEM flush #1 (12,109 bytes): fragment job-header exception `1` (DONE), JS0 IRQ `1`, MMU IRQ `0`, AS fault `0`, and GPU fault `0`. This establishes one GPU-produced visible patch, not CoreAnimation or SpringBoard acceleration. The captured early log does not show later userland boot.

## 2026-11-08 — J7 Prime: first iOS 16 boot with the GPU service up (logo, no lock screen)
- Boot args `j7gpu=7 sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334`. The backboardd crash patch `0320` targets is gone: no
  `IOSurface+0x4ffc` / `_platform_memmove` fault anywhere in the boot (it was 11 per boot before), `sel 6` now reads
  `SWEET SURF: backboardd wrap sel 6 refused: scalars 0 [0x0 0x0] struct in 32, out 2664`, and `0321` copies the client's
  pixels: `SWEET SURF: pixels of 120x120 taken from client address 0x110938000 -> 0` for surfaces 4-11.
- The panel shows the Apple logo and never the lock screen. The log has two independent faults, neither yet fixed:
  1. **Every** GPU submit fails, from frame 1: `submit jc=… slot=1 failed status=-3 js=8` then
     `panfrost_batch_submit failed: 5`. `-3` is the driver's "MMU fault" and `js=8` is the same JS_STATUS the kernel's own
     intentional-fault round prints (`client round 1 (fault) … status=-3 js=00000008`), while its good rounds pass
     (`client selftest PASSED`). So the job manager and AS0 work for kernel memory and no user-space chain has ever run;
     the logo on screen is the one iBoot drew, not a GPU frame.
  2. ~6 minutes in, `MESA: error: DRM_IOCTL_PANFROST_CREATE_BO failed (err=12)` starts and backboardd dies:
     `crash: far=48 pc=sweetgl.dylib+6b71b4 submit_batch+f4`, `f0 0 panfrost_batch_submit+5cc`,
     `f02 panfrost_ptr_unmap+234`, `f03 u_default_texture_subdata+9c`, `f08 surface_to_texture+c8c`,
     `f09 my_texImageIOSurface+35c`. Mesa dereferences the NULL BO that our failed ioctl returned. The kernel table was
     `J7M_MAX_BOS 64` and CoreAnimation maps a BO per IOSurface (textures up to 76 by then), so the slots ran out.
- Patch `0322`: `J7M_MAX_BOS` 64 -> 512, plus the two facts the log did not have - `J7 G3D: fault at <address> in bo N of M
  (… KiB mapped, tables used/total): faultstatus=… mmu_irq=… job_irq=… js_status=…` for the first four faults (AS0+0x1c/
  0x20/0x24, the address matched against the live BO table), and `J7 G3D: client map refused: <why>` naming which of the
  four mapping steps ran out instead of a bare ENOMEM in user space.
- New boot-log diagnosis: the `CREATE_BO failed (err=12)` lines and the backboardd NULL-BO crash are gone; there is no `crash: sig=` line. The selftest still passes its good rounds (`client round 0/2 (good) status=0 js=00000000`) and rejects its deliberate fault (`status=-3 js=00000008`); unowned-VA submit is rejected and client unmap succeeds. The four observed faults decode as translation faults, not permission faults: low status byte `0xc2`/`0xc3` is translation fault at level 2/3; access bits identify READ/WRITE and bits 31:16 identify source `0x7c10`/`0x7c20`. One fault VA `0x38e2440` is exactly the job-chain head, within BO 11 (`0x38e2000`, 64 KiB); another, `0x3d45000`, is BO 18's first page. The faults recur at the first head while every GPU submit remains `status=-3 js=8` from frame 1; frames 1–3 each report GL work but zero draws in place. There is one `serving user clients` / page-table-pool initialization. The log still shows the Apple logo and no lock screen. This locates the issue in GPU translation/page-table visibility or root selection, but does not establish which one.
- Patch `0323` adds fault-status words, AS0 TRANSTAB readback vs. `gJ7M.root`, a pool-bounded walk printing `ent/l2/l3/leaf`, and a 16-entry map/free event ring (`recent` lines) to distinguish stale/missing mappings from a wrong root or VA. It is generated from the reconstructed source; its `git apply --check` validation passes against the 0322 reconstruction. No source-level cause is claimed yet.
- **Device observation (later 0322 boot):** With 21 BOs and 50,640 KiB live, the same three client faults recur — `0x38e2440` and `0x38e2dc0` (`7c1002c2`, translation level 2, read) inside the 64 KiB job-chain BO, and `0x3d45000` (`7c2003c3`, level 3, write) at a BO start — while the deliberate client fault reports `7c2003c1` (level 1). Every submit still returns `status=-3 js=8`, and the recovered console has no `J7 G3D: walk` or `recent` line, so that kernel was built with `0322` only: `xnu/patches/0323-j7-g3d-fault-walk.patch` on `main` is the exported format-patch, not the kernel diff.
- Not established: a GPU-rendered frame, the lock screen, or why the GPU walker faults. The next boot log should include `J7 G3D: walk transtab=...` and `J7 G3D: recent ...` lines; those will distinguish a wrong root/table from a missing leaf or BO lifetime issue.
- Patch `0324` (`xnu/patches/0324-j7prime-g3d-mmu-ready-guard.patch`) is the same kernel diff, generated from the reconstructed tree and byte-verified end to end: `17ab0a1` -> apply `0323` -> apply `0324` -> result matches the committed 0323+A+B+C target. It adds `bool mmuReady;` to `gJ7M`, sets `gJ7M.mmuReady = true;` in `j7m_serve_start` after `j7m_mmu_enable()` succeeds, and refuses selector-2 submit with `kIOReturnNotReady` when `!gJ7M.mmuReady` before `j7m_cache`+`j7m_submit`. It is one file, `iokit/Kernel/arm/A5XELTEGPU.cpp`, 33 lines. It is a hypothesis (first submit faults because AS0/MMU is not yet ready), to be confirmed or refuted by the next boot's `walk`/`recent` lines; if the fault is a wrong root or stale leaf, revert this guard and fix the real cause.

# 2026-11-09 — J7 G3D: verify every BO page before submit (0328-gpu)

- 0327 boots to lock screen/home screen with GPU acceleration but is painfully slow:
  checking only a 4096-page slice per submit left whole BOs unmapped, the job slot faulted
  and every frame waited out the client's five second timeout (`frames=1 elapsed_ms=5250`,
  `fps=0.1`). 0328 therefore verifies every page of every live BO before each submit, against
  PAs cached at map time — a full pass is a table walk (no descriptor walks) and one flush
  per submit instead of per-BO.  A BO that still loses leaves prints one line
  (`submit verify: bo=.. gva=.. pages=.. filled=.. first=.. unknown=.. tables=..`), and a
  clean pass prints a heartbeat every 240 submits, so the next log says whether holes appear
  between map and submit.

- Core change: each BO now keeps `uint64_t *pas`, one PA per page, filled at map time.
  `j7m_bo_page()` answers from `pas` via a pure table walk. `j7m_verify_as()` walks every
  page of every live BO, issues a single `j7m_pool_sync()` + `j7m_mmu_flush()` for the
  changed range. `j7m_bo_new` allocates `pas` with `IOMalloc`/`bzero`; `j7m_bo_free` frees it
  before `bzero(bo, sizeof(*bo))`.

- Expected effect: the 5-second wait timeout per frame disappears, frame rate should improve
  from ~0.1 fps to a much higher rate. Remaining slowness may be Mesa/CPU side.

- Note: the console mute patch (`a5fb_noconsole=1` stopping log text on panel) is deferred
  to future work — it targets `osfmk/console/serial_console.c` which is not in this repo.
  The panel text issue remains as known known in 0327.
# 2026-11-10 — J7 G3D: 0328 device result, panel console mute (0329), pool recycle (0330)

- **Device observation:** 0328 (the aggressive every-page verification that the build actually
  applied) boots on the J7 Prime without a panic and the lock-screen clock is GPU-rendered (white,
  not the CPU path's red). It is still very slow and the screen glitches.
- **Boot log evidence:** `frames=1 elapsed_ms=5321` per present; `client map refused ... 512 of 512
  page tables`; `fault at 4fcac00 ... translation level 2 execute`; `submit ... failed status=-3
  js=8`; `CRASH backboardd ... submit_batch`. The 5 s stalls are page-table pool exhaustion
  (2 MiB, 512 tables, nothing ever returned), not the cost of verification.
- **0329** mutes `_cnputc` for every console op, not only `VC_CONS_OPS`: on this board
  `cons_ops_index` stays on `SERIAL_CONS_OPS` and `serial_putc_options` falls back to
  `fbcon_putc()`, which is what painted the panel, so 0328's gate never fired.
- **0330** asks for a 16 MiB pool (4096 tables, halving until a contiguous block exists), recycles an
  L3 table when its whole 2 MiB window is empty, and syncs only the tables that exist.
- `0328-j7-g3d-verify-every-page.patch` was never applied (build log: `Skipping patch`); it is
  removed so `0328-j7-g3d-verify-every-page-and-mute-console.patch` is the single 0328 again.
# 2026-11-17 — J7: 0373 panicked, 0374 refuses the job at spawn time

- **Device result:** the image built from 0370–0373 (kernel run `43977272777`, boot run
  `43980361019`, sha256 `2058edb1…38b71e`) **panicked at boot**:
  `kern_exec.c:7713 Assertion failed: signature_failure_reason != OS_REASON_NULL`
  — "handshake structure not initialized". Cause: 0373 returned `ENOENT` from the exec-time
  refusal inside `process_signature()`, and that function's common exit tail asserts that any
  failure leaving it carries an `os_reason`. The refusal cannot be quiet there: the same
  reason is what produces the crash report, so dropping it trips the assert.
- **0374** (`xnu/patches/0374-j7-refuse-spawn-before-it-is-built.patch`, commit `8f82f3b` on
  `main`) refuses the listed names at the top of `posix_spawn()`, matched against the path
  launchd passes (basename, exact, from `j7nospawn=`), returning `ENOENT` before `__spawn_data`,
  before the task and before any reason exists. The old exec-time branch is restored to
  `EPERM` + `EXEC_EXIT_REASON_SECURITY_POLICY` as a backstop.
- **Build:** kernel run `44017738607` success, no `037x` skipped, `refused spawn` string present
  (kernel 17,689,896 bytes). Boot run `44018785107` success.
- Image `artifacts/j7-boot-44018785107/j7-xnu-boot.img`, 17,162,256 bytes,
  sha256 `ab23b11459b76a45c29bd4985722952e431abb512f22db8da7b6ca9e17af147f`. Not yet flashed
  when this entry was written: the panic is fixed by inspection and by the restored assert
  contract, not yet by device evidence.
# 2026-11-17 — J7: the 5.3 s frame was the job trace, and why no wallpaper

- **Device result (0374 image, sha256 `ab23b114…af147f`):** no panic, boot completes.
  `A5XELTE CLK: G3D 900 MHz -> M=900 P=13 S=1 CON0 a1570d01 -> a3840d01` and
  `G3D reads back … 900000 kHz` — the GPU PLL fix works. `j7nospawn: refused spawn
  xpcproxy (ENOENT)` (the caller is xpcproxy; the refused *path* is bluetoothd/fairplayd.H2)
  and the corpse spam is gone.
- **Still 5.3 s per frame** (`frames=1 elapsed_ms=5332`), with `submits` 20–58 per present and
  `avg_copy_us` 33 ms: the copy is not the cost. The console carries `J7 G3D client: t: …`
  lines — `tools/sweetgl-mali/sweet_trace.c` sets `PAN_MESA_DEBUG=trace`, so panfrost's
  pandecode decodes **every job chain, for the life of the process**, and each line is pushed
  through the kernel log. `sweet_trace_start()` honours `SWEET_TRACE=0`, and `sweetenv=`
  accepts several `VAR=VAL` per name, so the boot cmdline now carries
  `sweetenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib,SWEET_TRACE=0`.
  No kernel change; expect the boot log to lose the trace and `SWEET ENV: backboardd += SWEET_TRACE=0`
  to appear.
- **Wallpaper:** the picture loads (`no wallpaper at /var/mobile/j7wall.raw, using the built-in
  picture` — 25 % of the 375x667 RGB565 image is black letterbox, mean RGB 105/96/74, so the
  data is sound). `scaledCopy()` substitutes background pixels with it, but the test was an
  exact `v == 0xff000000u`: iOS paints a near-black, so nothing was ever replaced. 0375 accepts
  any opaque colour with `max(r,g,b) <= 0x14` and a run of 32+ pixels, and logs
  `A5XELTE FB: wall 750x1334 px0=… mid=… took N background pixels last frame` six times.
- Image `artifacts/j7-boot-44033362935/j7-xnu-boot.img`, 17,164,304 bytes,
  sha256 `b321d008992783669e247da315d53b6d05b140472520380a867927fdf20b1506`. Not yet flashed.
# 2026-11-17 — J7 speed: the 33 ms was a whole-panel dcache clean

- Trace off worked: fps went from 0.1–0.3 to a sustained 5–10 (`frames=80 elapsed_ms=8033
  fps=9.9`), so the pandecode decode was most of the old 5.3 s frame.
- `avg_copy_us` stayed pinned at 33 ms while `build_us` was 1–2 ms per frame and
  `store_us` 0.07 ms, i.e. the time was in neither the row build nor the stores. It was the
  single `flush_dcache64` over the whole scanout at the end of `scaledCopy()`: 8.29 MB per
  present regardless of content. 0376 flushes each 4-row band (17 KB, 64-byte aligned) as it
  is stored and drops the whole-panel clean; a skipped row is already clean in memory.
- Image `artifacts/j7-boot-44075613366/j7-xnu-boot.img`, 17,164,304 bytes,
  sha256 `97d2b17ed3a255b46d17f50e07c8eb48e6a1481ee2fefb8681b9dd76a04ccaeb`. Not yet flashed.
# 2026-11-18 — J7: the CPU at 1.6 GHz, a background found by its own colour

- **Device result (0376 image, sha256 `97d2b17e…4ccaeb`):** still 10 fps and still no wallpaper.
  Every perf line reads `cpu_mhz=900`, and `A5XELTE FB: wall … took 0 background pixels last
  frame` — the near-black test replaced nothing, so the fixed colour is the wrong idea.
- **CPU clock (0377).** The vendor pwrcal source for this SoC (S5E7870) documents the cluster
  blocks: CMU_CPUCL0 0x10900000, CMU_CPUCL1 0x10800000, PLL_CON0 +0x100 (M 16:25, P 8:13,
  S 0:2, enable 31, locked 29), ARMCLK mux +0x208 bit 12 with its status at +0x608, dividers
  +0x400/+0x404, and in CMU_MIF the switch gate +0x858/+0x85c and its divider +0x458/+0x45c.
  The DVFS table puts 1586 MHz at the same 900 mV as the 902 MHz the bootloader leaves, so no
  PMIC write is needed. ARMCLK moves to the 800 MHz switch input, the dividers go to /1, the
  PLL is written (M=244 P=4 S=0) and polled for lock, then ARMCLK comes back. `j7cpu=<kHz>`
  overrides, 0 disables; every wait is bounded and a PLL that never locks leaves the cores on
  the switch clock instead of hanging. First device evidence will be `A5XELTE CPU: CPUCL0 …`
  and `cpu_mhz=` in the next perf window.
- **Wallpaper (0378).** The report line named the bug: no pixel was ever classified as
  background, because each screen paints its own dark colour. The layer that covers the display
  is sampled once per present (every 8th pixel), its most common colour bucket is taken when it
  covers a fifth of the samples and is dark, and runs of 32+ pixels near it (or near-black) are
  replaced with the picture. A white app page produces no background colour and is left alone.
- **Gauge (0379).** Nothing answered at 0x3b on any of the six S3C controllers, and the
  charger/FG part is an S2MU005 — the same part family as the PMIC at 0x66 — so the probe now
  asks 0x3b, 0x66 and 0x1b and keeps the pair that ACKs. RSOC is read in whichever of the two
  vendor layouts the value fits (hundredths of a percent, or 1/16384 of full) instead of
  assuming the first, which is why the percentage never matched.
- Image `artifacts/j7-boot-44238348399/j7-xnu-boot.img`, 17,164,304 bytes,
  sha256 `7aac66ad8a9a44f41f1b1264396d704f632048d03ce072ae016364bd14778bf2`. Not yet flashed.

## 2026-11-18 — the clock never ran, and the panel is now double buffered

The 2026-11-18 boot log of the 0377/0378/0379 image says, one line after the DECON dump:

    A5XELTE CPU: 1586 kHz is outside the PLL range

0377 handed the MHz figure to a function that takes kHz, the multiplier came out as 0, and the
whole clock change returned early. `j7m_cpu_mhz()` still measured 900 in every perf window, which
is the bootloader's 902 MHz operating point. 0380 takes a small `j7cpu` value as MHz, defaults to
1794 MHz (`cl0_max_support_idx`, the highest step the vendor table allows), falls back to 1586 MHz
if that PLL will not lock, and reads the rate back out of the programmed PLL and dividers.

The same log has `avg_copy_us=35000` on 8.29 MB frames: 15 cycles per 4-byte store, which is store
latency on the write-combining panel map, not bandwidth. Every one of those stores also landed
under the live scanout — that is the tearing. 0381 allocates two contiguous scanout buffers in
ordinary cacheable memory, paints the one the panel is not scanning, cleans it once, and points
DECON window 0 (0x14830000 + 0x880, base 0x67000000, WHOLE 1080x1920 from the dump) at the
finished one. `j7fb_flip=0` keeps the loader's single buffer. The row-shadow skip is disabled
while flipping because the back buffer is two frames old.

0382: `wall ... took 0 background pixels` on every frame. The near-black test allowed 0x14; the
home screen paints 0xff1c1c1e. Up to 0x28 now, the transparent path counts its pixels too, and
the log carries the dominant colour.

0383: every gauge probe logged `stat=0xf0 con=0xe3` — exactly the bytes written to IICSTAT/IICCON,
read back. Those addresses (0x13860000 and up) are the Exynos high-speed I2C, not the S3C2440
controller the touch driver answers on, and the S2MPU05/S2MU005 pair sits on it at 0x66/0x3b. The
patch adds the high-speed sequence and scans 0x13860000-0x138c0000 as well.

Expected in the next log: `A5XELTE CPU: CPUCL0 ... -> 1794000 kHz` (or 1586000), `cpu_mhz=1794`
in the perf windows, `A5XELTE FB: double buffer on, scanout 0x... and 0x...`, a copy time far
below 35 ms, and `A5XELTE FG: gauge on 0x... (hsi2c) at 0x3b`.

## 2026-11-18 — the 38 MHz boot: the clock write and the unlatched flip

The device booted the 0380–0383 image and reported a black panel and 900 MHz. The log says
something worse than that, and it explains both complaints:

    A5XELTE FB: submits=2 ... cpu_mhz=38
    A5XELTE FB: frames=1 elapsed_ms=8175 fps=0.1 avg_copy_us=2369996
    A5XELTE FB: copy split build_us=2212965 store_us=63823

`cpu_mhz` is measured by `j7m_cpu_mhz()` (a timed add loop), not read from a table, so the machine
really was running at 38 MHz: a present took 2.4 s (10 s in the first window) and a touch waited
half a minute. 0380 never reprogrammed the PLL — the log has `CPUCL0 did not leave the PLL, left
along` and the PLL_CON0 readback is still `a15b0501` (M=347 P=5 S=1, 902 MHz) — but it had already
written the switch gate and divider at CMU_MIF +0x858/+0x458, which are not where this tree
believed. 0384 removes every write: `j7_cpu_clock()` reads PLL_CON0 and the ARMCLK dividers,
logs the rate, and leaves the tree as the bootloader set it. 902 MHz is slow; 38 MHz is unusable.

The black panel is the other half:

    A5XELTE FB: double buffer on, scanout 0x87c58000 and 0x885a8000, ADD0 now 87c58000
    A5XELTE DECON: OSDA=00000000 OSDB=0086e77f ADD0=87c58000 UPDATE=00000001 TRIGCON=00000040

ADD0 holds the new address and UPDATE still reads 1 a second later, so the update request was
never consumed: window 0 is protected by SHADOWCON bit 8 (0x701 in the same dump) and the base
stayed in its shadow register. The controller kept scanning 0x67000000, which the `a5fb_noconsole`
mute had already cleared — a black panel that no wake can change. The verified loader
(`shim/a5xelte/display_console.c`) clears SHADOWCON bit 8, writes FB_START, then requests the
update; 0385 does exactly that in `j7_decon_scanout()`, used by the first scanout and every flip,
and copies the first finished frame to the loader's buffer once so a controller that still refuses
the base shows a frame instead of black.

0386: `wall … took 0 background pixels` was never about the colour test. Both wallpaper paths
required the swap layer to be exactly the picture's size (750x1334); a layer of another size
matched neither path, and the frame's dominant colour being black proves the background was there.
The picture is now sampled at the layer's own pixel position.

Expected in the next log: `cpu_mhz=900` again, `avg_copy_us` back near 35 ms, `double buffer on,
scanout … SHADOWCON 00000601` (bit 8 clear), and a non-zero `took N background pixels`.

## 2026-11-19 — 9 fps, no tearing, and a wallpaper that still would not paint

The 0384–0386 boot worked: the panel is up, tearing is gone, and the clock is where the
bootloader left it.

    A5XELTE FB: frames=147 elapsed_ms=15962 fps=9.3 avg_copy_us=71090 max_copy_us=71792
    A5XELTE FB: copy split build_us=9866386 store_us=268052      (147 frames)
    A5XELTE FB: wall 750x1334 px0=ff000000 mid=ff4a4939 bg=ff000000 took 0 background pixels

`cpu_mhz=891` (measured, not a table), so the machine is back at the bootloader's 902 MHz and the
copy is back to 71 ms. Of that, `build_us` is 65 ms per frame — 45 ns per source pixel, which is
one uncached read of the client's surface each — and `store_us` is 1.8 ms. 0387 stages each source
row in cacheable memory once and builds every output pixel from that copy.

The wallpaper: `bg=ff000000` (the frame's dominant colour is black) and still `took 0`. The paint
required a run of 32 consecutive output pixels of the same colour, but at the panel's 1.44x scale
one source pixel covers one or two output pixels, so no run is ever longer than two and that test
could never match. The only pixels the picture ever replaced were the 4320 fully transparent ones
(`took 4320`), which is the transparency path, not the background path. 0387 paints every dark
opaque pixel with the picture, sampled through a column table built once per present.

The gauge still answered on nothing:

    A5XELTE FG: nothing on 0x13830000, stat=0xf0 con=0xe3            (S3C layout, unclocked)
    A5XELTE FG: nothing on 0x13860000 (hsi2c), istat=0 ctl=0x9      (same for 0x1387-0x1389)
    A5XELTE FG: nothing on 0x138a0000 (hsi2c), istat=0x7fffffff     (nothing mapped there)

`istat=0` on eight high-speed buses and `0x7fffffff` on the blocks that are not there is a block
that is clocked and reached, and 0383 was reading and writing the wrong words of it: the Exynos
HSI2C has `I2C_INT_ENABLE` at 0x20 and `I2C_INT_STATUS` at 0x24 (the map in
drivers/i2c/busses/i2c-exynos5.c), not 0x10/0x14, and the FIFOs at 0x34/0x38, not 0x1c/0x20.
0388 drives the block in its auto mode — `I2C_CTL` for master and direction, `I2C_ADDR` for the
target, `I2C_AUTO_CONF` for length/read/stop/run, `I2C_INT_STATUS` for the result — and leaves the
timing registers alone because the bootloader already read this gauge.

Expected in the next log: `build_us` near 10 ms per 147 frames and `fps` 20–30, a `wall … took N
background pixels` with N in the hundreds of thousands, and either
`A5XELTE FG: gauge on 0x... (hsi2c) at 0x3b, RSOC=...` or a `hsi2c read of 2 byte(s) failed` line
carrying the real `stat`, `ts` and `conf`.

## 2026-11-19 — the wallpaper paints, and where the 70 ms actually goes

Image `44518516504` (patches 0384–0388) on the phone. The wallpaper is on screen — the user's
photo of the phone shows the built-in picture behind the Apple logo — and the log says so:

    A5XELTE FB: wall 750x1334 px0=ff000000 mid=ff4a4939 bg=ff000000 took 1422150 background pixels last frame
    A5XELTE FB: copy split build_us=70045 store_us=1925
    A5XELTE FB: frames=1 elapsed_ms=5385 fps=0.1 bytes=8294400 avg_copy_us=78487 max_copy_us=78487

So `sweet_fb_dominant()` and the per-dark-pixel paint both work. Three things follow from the
numbers, and the user reports all three: the wallpaper is a little too early, the frame is still
70 ms of build, and the gauge still answers on nothing.

**The build is not the paint.** `build_us=70045` for a 78 ms present, with 1.4 M pixels painted in
it, is 47 µs per source row (1334 rows). Painting a row is 750 table lookups; reading it is
3000 bytes out of the client's surface, which is cache-inhibited in this kernel, so the 0387
`memcpy` into cacheable memory is itself a 32-bit load per bus transaction — the same cost as the
gather it replaced, which is why build_us barely moved from 65 ms. 0389 loads the row two pixels at
a time, four loads in flight, and does the picture decision once per *source* pixel on the staged
copy instead of once per output pixel. The copy split line gains `src_us` so the read and the
paint are separated in the next log.

**Too early.** The picture is painted on the boot logo screen, so the Apple sits on the wallpaper
instead of on black. There is no userspace hook here, but the kernel sees the right moment itself:
`kern_exec.c` already prints `exec SpringBoard`, and SpringBoard's spawn is the last step before
the lock screen. 0390 sets `sweet_fb_wall_ready` there, and `scaledCopy()` paints nothing until it
is set.

**The gauge never got its 100 µs.** 0388's completion poll gave up after 100 µs. A two-byte read at
100 kHz is about 300 µs, and `drivers/i2c/busses/i2c-exynos5.c` waits 100 ms, so every transfer was
abandoned while it was still running, which is exactly `istat=0` on all eight high-speed buses.
0391 waits 5 ms, pushes the command bytes into the transmit FIFO *before* the run bit (an empty
FIFO at start reads as an underrun), clears `I2C_AUTO_CONF` after a failed message, and keeps the
scan's addresses in 7-bit form — `I2C_ADDR` takes bits [19:10] (`HSI2C_SLV_ADDR_MAS`) and `IICDS`
takes `addr << 1`, and 0388 wrote the same byte-form value into both, which is a different device
on the S3C controller and only landed in the right HSI2C field by accident for 0x76.

Expected in the next log: `src_us` and `build_us` together well under the 70 ms, `fps` 20–30 on a
frame that changes, `wall … took N` only *after* `exec SpringBoard`, and either
`A5XELTE FG: gauge on 0x... (hsi2c) at 0x3b, RSOC=...` or
`nothing on 0x... (hsi2c), istat=… ts=… ctl=…` with a `ts` value that says whether the bus ACKed.

## 2026-11-20 — the row read is fixed, the picture is gone, and why every bus said 0x2000c

Device log for image `44577466397` (17,180,688 bytes, sha256
`3f67dcab730229296d116085c1c6841dad4a887b78ae333e27c853a4ed6e5877`). The user reports it as
faster and more responsive, still not finished, and compares it to a 3GS on iOS 9.

**0389 worked.** `copy split build_us=64635 src_us=2968 store_us=1898` for 8 frames is 0.37 ms of
row read per frame instead of the 47 µs per row (≈65 ms) of 0387. The uncached gather is gone; the
`src_us` share of `build_us` is now under 1 %.

**The present is still 55–72 ms.** `avg_copy_us` in the interaction windows is 55–73 ms
(`fps=9.3` in the 16 s window with 600 presents) and in the idle windows `fps` is 0.1–2 because
almost nothing presents. `build_us` over those windows is 60 % of wall time (≈16 ms per frame), so
the remaining 40 ms is not in `scaledCopy`'s two measured sections. That is the next thing to
measure, not to guess at.

**The picture had holes because it is not the desktop's wallpaper.** It is one half-size RGB565
photograph painted where the client painted background, so every dark part of the photograph stayed
greyed and the tile showed black blocks. 0392 removes it from the kernel entirely: no
`j7wall_data.h`, no embedded expansion. A raw file at `/var/mobile/j7wall.raw` (or `j7wall=<path>`)
is still honoured, and that path now opens the file before allocating and frees the buffer when the
read fails.

**"Add New Wallpaper" is empty because the gallery is not in the kernel.** The gallery tiles are
PosterBoard's poster extensions and the app-provided poster plug-ins, both under `/Applications`,
and this root was staged with `/Applications/***` excluded and then narrowed to six bundles
(`docs/a5xelte-root-application-omission.md`). Evidence in this boot: PosterBoard runs
(`exec PosterBoard`, and its `sel 17` calls answer), while `PaperBoard` — the wallpaper gallery
service, `paperboard.wallpaper-service` — never appears in the log at all, not as an exec and not in
a launchd message. That is a staged-root gap, not something a patch can add: the bundles are Apple
payload and stay out of Git.

**Every high-speed bus logged the same `ts=0x2000c`, and that is a leftover.** Bit 17 of
`I2C_TRANS_STATUS` is the stop phase. 0388/0391 never waited for a stop to finish and never reset
the block, so the first failed message left the controller stopping and every bus probed after it
reported the same inherited word — which is why three unrelated blocks produced one identical value.
0393 drops the hand-rolled sequence for the one that is device verified on this IP in the A5XELTE
PMIC path (`bsd/dev/a5xelte_touch.c`): reset through `I2C_CTL` bit 31, Linux's 400 kHz timing
registers, the byte count in the FIFO trigger the controller expects, both FIFOs serviced while the
transfer runs, `INT_STATUS` polled and cleared bit by bit, success only after `TRANS_STATUS` bit 17
clears, and a reset after a failed message. The scan asks 0x36 (MAX77854, as the S7 uses next to
its 0x66 PMIC) instead of 0x0d, which is not a fuel gauge on any Samsung board.

Expected in the next log: a `wall` report line only when a picture file exists (there is none, so
the desktop keeps its graded background and no photograph at all), and either
`A5XELTE FG: gauge on 0x... (hsi2c) at 0x3b, RSOC=...` or `hsi2c read of 2 byte(s) failed
irq=… ts=… fifo=…` with an `irq` from the transfer itself instead of an inherited `0x2000c`.

## 2026-11-20 — restoring the wallpaper gallery without a reflash

**Why the gallery is empty is answered; getting the bundles in is the new step.** The tiles
behind Settings > Wallpaper > Add New Wallpaper come from `PaperBoard`
(`paperboard.wallpaper-service`) and `PosterBoard`'s poster extensions, and `PaperBoard` is a
`/Applications` bundle this root was staged without. That is Apple payload, not a kernel
behaviour, so no patch can add it and it cannot live in Git.

**`tools/j7-root-extras.py` does it in place.** TWRP's kernel has no hfsplus driver and iOS has
no shell, so the HFSX volume is edited on the PC, not on the phone:

- `stage` takes the bundles out of the IPSW (`--ipsw`, mounted with apfs-fuse; `--os` for an
  already-mounted OS image; `--tar` for the release asset) and writes
  `device/j7-root-extras.tar` — gzip-free tar, numeric owners from the image, `device/` is
  git-ignored so nothing Apple reaches the repository. Default set is the same six bundles
  `tools/a5xelte-stage-ios-root.sh` stages, plus any `*Poster*` bundle under
  `System/Library/ExtensionKit/Extensions`; `--all-apps` takes all of `/Applications`.
- `push` (phone in TWRP, no Data mounted) pulls USERDATA once to
  `device/USERDATA-before.img`, copies it, `fsck.hfsplus -fy`, loop-mounts it read-write,
  prints what `/Applications` already has, extracts only the missing bundles with
  `tar --numeric-owner`, checks each executable is root:wheel and executable, unmounts, repairs,
  then writes only the 4 KiB runs that differ with `dd conv=fsync` — each run read back and
  compared by SHA-256 — and records them in `device/USERDATA-changed.txt`.
- `restore` writes those same runs back from the pre-change image, with the same comparison.

Neither path touches BOOT: the kernel, ADT and boot arguments are unchanged, and because
USERDATA keeps its existing contents there is no data migration and no hour-long first boot.
The changed delta is normally a few hundred KiB of HFS metadata plus ~1.5 MiB of bundle data;
`--max-changed-mib 512` refuses anything that looks like a wrong image instead of a bundle
install. Resource forks are not carried by tar (the six audited bundles have none).

`.github/workflows/j7-root-extras.yml` packs the same tar straight out of the IPSW on a macOS
runner and attaches it to a private release, so the laptop does not need a 6 GB IPSW download.

Not device-verified: no bundle has been pushed to the phone yet, so "the gallery lists its
posters" is the expected result of this step, not an observation. The evidence to collect is
the next boot log: `PaperBoard` must appear as an `exec` where it has never appeared before.

## 2026-11-20 — the CI packer's mount path, and where widgets come from

**The first `j7-root-extras` run (4468486141) failed on a path that does not exist on macOS.**
`hdiutil attach` mounts the OS image's system volume *at the mount point itself*, so
`Applications/` is `/Volumes/SydneyUpdate20H392.D21D211OS/Applications`. Only `apfs-fuse`, the
laptop's route, presents that same tree under `root/`, which is why `tools/j7-root-extras.py`
probes both. The workflow now does the same, prints the tree it chose, and fails with a listing of
the mount instead of a bare "no /Applications" if neither has it. That check failing was not a
missing-bundle finding.

**Widgets are the same kind of gap.** A widget is a `widgetkit-extension` appex embedded in its
app's `PlugIns` folder (or under `System/Library/ExtensionKit/Extensions`) that `chronod` hosts and
renders once the app is installed. A root staged down to six `/Applications` bundles has no widget
extensions for Calendar, Clock, Weather and so on, and what is left on the screen is the empty
black/grey host tile. `j7-root-extras` therefore packs all of `/Applications` by default now
(~215 MiB, the same in-place push, no reflash): the gallery bundles and the widget extensions
travel together. `all_apps=0` still selects the six display bundles alone.

Not device-verified: no bundle has been pushed yet. The distinguishing evidence in the next boot
log is `PaperBoard` as an `exec`, and `chronod` starting a `widgetkit-extension` process when a
widget is added. If a widget is still grey with its extension present, the remaining problem is in
the render path, not in the bundle set.

## 2026-11-20 — the extras tool on Windows

`tools/j7-root-extras.py` crashed on Windows before doing anything: `os.geteuid()` does not exist
there, so the module-level `SUDO` line raised `AttributeError`. The crash was the first thing the
user hit, not a tar problem.

Only `stage --tar` can work on Windows (it copies and owner-checks the tar; no mounting). `push`
and `restore` loop-mount the HFS+ USERDATA image read-write, and `stage --os/--ipsw` mounts an APFS
image, so all three are Linux-only. WSL2 is not a workaround: Microsoft's kernel is built without
`CONFIG_HFSPLUS_FS`, and adb over USB needs `usbipd-win` on top. The tool now computes `SUDO`
without `geteuid` and these three steps exit with one sentence saying so and pointing at the Linux
machine, instead of a traceback. Verified by loading the module with `os.name = 'nt'` and calling
each mode: `stage --tar` runs, the other three exit cleanly. Nothing was pushed to the phone.

### macOS as the push host

macOS can write HFS+ natively and macOS 26 still supports it, so the tool grew a second mount path:
`hdiutil attach -imagekey diskimage-class=CRawDiskImage -nomount -readwrite` gives the image a
`/dev/diskN` node, `fsck_hfs -fy` runs on that node (advisory; the phone never unmounts cleanly) and
`mount -t hfs` mounts it read-write, `hdiutil detach` releases it. Registers as a check that the
volume is actually writable before anything is touched — a dirty HFS+ volume can come up read-only,
and macOS 26.4 betas had a `fsck_hfs`/auto-mount bug with exactly that symptom.

Two space changes make 30 GB of free space enough: the pull skips all-zero 4 KiB blocks, so the
14-16 GiB partition lands as roughly the volume's used size, and the working copy is an APFS clone
(`cp -c`) instead of a second full file. Ownership is re-applied with `chown -R 0:0`
after extraction because bsdtar does not promise numeric owners, and the executable check uses
`os.stat` instead of GNU `stat -c`, which macOS lacks.

Verified only on Linux: a fake adb stream (1 MiB data, 2 MiB zeros, 1 MiB data) produced a 4 MiB
sparse image with 2 MiB holes and a change run at the expected block, and the Darwin code path with
`run()` stubbed produced hdiutil attach, fsck_hfs on /dev/disk9, mount -t hfs, umount and hdiutil
detach in that order. No mounting, pulling or writing was done on a Mac or on the phone.

The hackintosh reached this step first, and hit a host problem rather than a device one: adb 37.0.1
on Darwin 25.6 stops the daemon right after `usb_osx.cpp:323 reported max packet size for …`, so
`adb devices` prints `ADB server didn't ACK` / `failed to start daemon` and nothing can be pushed.
That is the legacy USB backend 37.x brought back for macOS; `ADB_LIBUSB=1` selects libusb instead,
and platform-tools 35.0.1 is libusb by default. The tool now prints that hint when `adb devices`
returns an error, and `docs/j7-root-extras-push.md` has an "ADB server didn't ACK on macOS" section.
Nothing was run against the phone or an HFS+ image on the Mac yet.

### macOS reached the phone, and the J7's USERDATA does not end on a block boundary

adb 37.0.1 on that Mac keeps the daemon down in its legacy USB backend until `ADB_LIBUSB=1` is on the
command that starts the server; with libusb the J7 appears as `52103bedfa51642f  recovery` and every
later step works. The first real device fact from it: `blockdev --getsize64` reports USERDATA as
**23,531,077,120 bytes**, i.e. 4096 x 5,744,891 plus 3,584 — a 32 GB handset, and a partition that is
not a whole number of 4 KiB blocks, which the tool refused outright.

That refusal was wrong: the alternate HFS+ volume header sits in the last 1024 bytes of the volume, so
the short last block has to travel too. The pull, the 4 KiB change comparison and the write now all
carry a short final block at its real length (`ceil` blocks, `min(n*BLOCK, size - off*BLOCK)`, read-back
truncated to the written length), and the by-name lookup walks every `/dev/block/*/by-name/{USERDATA,
userdata}` layout before falling back to `mmcblk0p25`. A signature check reads the first 8 KiB for
`H+`/`HX` before the pull, so a wrong `--dev` costs 8 KiB instead of 22 GiB.

Verified with a fake adb and a 3 MiB + 3,584-byte "partition": the pull keeps the exact size and the
tail bytes, stays sparse over 1 MiB of zeros, the comparison finds the edited middle block and the short
last block as separate runs, and the write reproduces the edited image byte for byte on a fake device —
while a corrupted write is still caught by the read-back. Not verified: no real HFS+ volume was mounted
and nothing has been written to the phone yet.

### "already on the phone" was a bundle-name check, and widgets need files inside those bundles

The first successful dry run against the real J7 reported **174 bundles already in /Applications** and
then `nothing to install` — because `install()` tested only whether `Applications/X.app` existed. A
phone that was pushed once with an app-only tar has every bundle *by name* and still no
`PlugIns/*.appex`, which is exactly the state that draws empty grey widget tiles, so that run would
have written nothing at all.

`install()` now builds the tar's member list per install unit and compares it against the image file by
file: a present-but-incomplete unit is reported as `incomplete, N file(s) missing` with a sample, and
only those members are extracted (`tar -T`, names reversed so a directory follows its own children —
GNU tar recurses into a named directory and then calls the later child names "not found in archive").
A tar carrying zero `.appex` now says so out loud, because such a tar cannot supply a widget extension
however many app bundles it has.

Verified with a synthetic phone tree plus tar: an app present without its `PlugIns/W.appex` is reported
incomplete, the appex and its executable land with mode 755 while the existing executable is untouched,
a second run reports every unit complete, `--replace` still re-extracts whole units, and the owner check
still refuses an executable that is not root-owned. Not verified: the real tar's contents, which is the
next thing to look at.

### Every unit in the tar is already complete on the phone

`tar -tf device/j7-root-extras.tar | grep -c '\.appex'` gives 3782 lines, i.e. 130 `.appex` bundles
inside 140 install units — the tar does carry the extensions. The member-by-member dry run against the
real image then reported **all 140 units complete**: the phone already holds every file this tar has,
extensions included. So the grey tiles are not a missing-bundle problem on this phone, and no push
will change them; the next question is the render path or resources outside `/Applications`.

Added `inspect` so the pulled image can be read without a pull or a write: it attaches
`device/USERDATA-before.img` read-only (no fsck, `-o rdonly`, `hdiutil -readonly`), walks one path and
prints sizes, optionally filtered by `--glob`. Verified against a fake mount: read-only flag reaches
`attach_image`, listing and globbing are correct, and a missing image exits instead of mounting.
Not verified: a real HFS+ mount of the image (no macOS here).

### macOS will not mount a dirty HFS+ journal read-only, so `inspect` repairs a clone

The first `inspect` runs on the hackintosh failed before listing anything:

```
command failed: sudo mount -t hfs -o rdonly /dev/disk6 /var/folders/.../j7look-et221l1c
mount_hfs: Invalid argument
mount: /private/var/.../j7look-et221l1c failed with 1
```

`hdiutil -readonly` attached the image fine; the mount is what fails. That is the journal, not the
image: a USERDATA pulled from TWRP was never unmounted, so the HFS+ journal is dirty, and macOS
refuses to mount a dirty journal read-only at all (`hfs: early journal init: volume on disk6 is
read-only and journal is dirty. Can not mount volume.` / `hfs_mountfs: ... failed, erroring out` /
`hfs_mount: hfs_mountfs returned error=22`), which the mount_hfs wrapper prints as EINVAL. The
read-write path never hit it because it runs `fsck_hfs -fy` first.

`attach_image` now returns `(handle, clone)`: it tries the read-only mount, and when that is refused
it copies the image to `<image>.look` (an APFS clone: no extra space), runs `fsck_hfs -fy` on the
copy, attaches that and mounts it, and `inspect` deletes the copy when it exits. The pulled image is
never repaired, because it is the baseline the next `push` diffs against the device. Verified with
stubbed `run`/`copy_image` on Darwin: the failing read-only mount, the detach, the clone, the fsck,
the second attach and the final mount all happen in that order, and the clone is removed; the
read-write path and the Linux path are unchanged. Not verified: a real dirty HFS+ volume on macOS (no
Mac here) — that run is the user's next step.

## 2026-11-21 — the purple is our own gradient, and ExtensionKit is not on the root at all

Two answers came out of the same evening: one from the boot log, one from the phone image.

**The log says where the 50 ms goes.** In the interaction windows of the 2026-11-20 image the
present is still 44–62 ms and the row build is nearly all of it:

    A5XELTE FB: frames=2 elapsed_ms=5412 fps=0.3 bytes=16588800 avg_copy_us=61933 max_copy_us=65934
    A5XELTE FB: copy split build_us=100134 src_us=6279 store_us=3662      (2 frames)
    A5XELTE FB: frames=9 elapsed_ms=11156 fps=0.8 avg_copy_us=44558
    A5XELTE FB: copy split build_us=341784 src_us=22100 store_us=12844      (9 frames)

So of a 58 ms present, 50 ms is `build_us`, 3 ms is the source read (0389's two-pixel row copy,
working) and 2 ms is the panel store. The build is still two passes over every pixel: 0389 moved the
picture decision to one per *source* pixel but left the run-length expansion below it, which scans
the output row for equal neighbours before writing it. 1334 rows × (750 decisions + 1080 run scans)
at `cpu_mhz=908` is the 50 ms.

**The purple is this driver.** With no picture file, every wide run of near-black pixels was
replaced by `bg`, a vertical gradient built from the row index:

    const uint32_t bg = 0xff000000u | ((12u + (ramp * 40u >> 8)) << 16) |
        ((16u + (ramp * 26u >> 8)) << 8) | (40u + (ramp * 70u >> 8));

12/16/40 at the top of the panel and 52/42/110 at the bottom: blue with a red lift, i.e. purple,
painted exactly where the desktop draws its dark background. The picture that gradient existed for
was removed in 0392, so on this image it replaced the desktop's own near-black for nothing.

**Patch 0394 removes both.** The gradient, its ramp and the whole per-source-pixel pass that looked
for dark runs are gone: with no picture file the client's row is handed to the panel unchanged, so
the desktop's black arrives as black. The expansion is a flat `row[x] = in[column[x]]` over the
output row instead of a run scan, and the shadow row is only copied when the unchanged-row skip can
actually read it (`fFlip` is on, so it never did — 4 MB of cached stores per frame were dead).
Expected in the next log: `copy split build_us` well under the current 50 ms per frame and `fps` up
from the user's 7–9 in an interaction window.

**The gallery and the widgets have one missing tree.** `tools/j7-root-extras.py inspect` on
`device/USERDATA-before.img` now works on the hackintosh (the dirty-journal clone repair from
`aba1e89`), and its two answers were:

    System/Library/ExtensionKit/Extensions is not on this image
    d 1564 Applications/PaperBoard.app/PlugIns/LegacyPoster.appex

The root was staged without `System/Library/ExtensionKit`, so the phone has no ExtensionKit
framework and no extension directory at all. That is one cause for both remaining symptoms: a
`widgetkit-extension` is started by ExtensionKit, and the wallpaper gallery's poster extensions are
ExtensionKit extensions, so `chronod` has nothing to host (grey widget tiles) and `PaperBoard` has
nothing to list (empty gallery) even though its app bundle is on the volume.

`stage` therefore packs `System/Library/ExtensionKit/Extensions` and
`System/Library/Frameworks/ExtensionKit.framework` out of the OS image with the app bundles, and
`install_unit()` no longer treats a bare directory as an install unit (a `System/Library` unit would
have been reported incomplete on every run). `j7-root-extras.yml` packs the same two trees.
Not verified: nothing has been pushed since, so "PaperBoard execs and the gallery lists posters" is
still the expected result of the push, not an observation. `docs/j7-root-extras-push.md` has the
three commands.

## 2026-11-21 — the 38 MHz boot explained: OSCCLK, not the switch

The 0380 boot that came up at 38 MHz is now fully explained by Samsung's own clock source, and the
CPU can be raised properly. The vendor kernel (`drivers/soc/samsung/pwrcal/S5E7870`) has:

    CLK_MUX(CPUCL0_MUX_CLK_CPUCL0, cpucl0_mux_clk_cpucl0_p, CLK_CON_MUX_CLK_CPUCL0, 12, 1, ...)
    cpucl0_mux_clk_cpucl0_p[] = { CLK(CPUCL0_MUX_CPUCL0_PLL), CLK(CPUCL0_MUX_CLKCMU_CPUCL0_SWITCH_USER) };
    cpucl0_mux_clkcmu_cpucl0_switch_user_p[] = { CLK(OSCCLK), CLK(MIF_GATE_CLKCMU_CPUCL0_SWITCH) };

so +0x208 bit 12 does move ARMCLK to the switch — but only if the switch-source mux at **+0x204
bit 12** has first selected the MIF switch (bit 27 = 0 takes it out of hardware control). 0380 never
wrote +0x204, so the "switch" input was OSCCLK at 26 MHz; that is the 38 MHz.  Two further facts
from `pwrcal-cmu.c` and `pwrcal-dfs.c`:

- `pwrcal_mux_set_src()` waits for `status == (1 << src)`, i.e. **2** when selecting the switch and
  **1** when selecting the PLL. 0380 waited for 1 both times, so it timed out after the move had
  already happened and returned with the PLL never programmed.
- the PLL write is more than M/P/S: `_clk_pll141xx_set_pms()` writes the lock time at +0x000 as
  `P * 150`, clears bit 26 and sets bit 5 of PLL_CON0, and only polls the lock bit 29 when the
  PLL is enabled.

The CPU DFS table in `exynos7870.dtsi` (a6lte, same SoC) carries 1794 MHz at **900 mV**, the same
voltage as the 902 MHz bootloader step, and `cl0_max_support_idx = 2` points at that row — so the
top step needs no PMIC write, and 1794 is the ceiling rather than 1586. `asv` caps a non-fused part
at 1586, so 1586 stays the fallback if 1794 does not lock. The table's divider members are not in
the DFS table (it has switches and a PLL only), which is why ARMCLK is the PLL output and the
+0x400/+0x404 dividers are reported, not written.

`xnu/patches/0395` implements exactly that sequence: gate and source mux, switch divider to its
800 MHz step, ARMCLK onto the switch and status polled for 2, lock time + PLL_CON0 and polled for
29, ARMCLK back and status polled for 1, source mux/divider/gate restored. A cluster whose switch
never reports is untouched, and a PLL that never locks gets its old CON0 back and the cores
returned to it, so the worst case is the 902 MHz the bootloader left. Expected in the next log:
`A5XELTE CPU: CPUCL0 ... asked for 1794000` followed by `... -> 1794000 kHz`, and `cpu_mhz=1794` in
the perf windows; the operating point is not verified until a boot log reports it.

Image `artifacts/j7-boot-44879118860/j7-xnu-boot.img`, 16,674,832 bytes,
sha256 `a29ced6edf2eec2dcb6e342d755a9ecf081f3b310e66f10d815cf142cd1b5f8f` (xnu run 44878722876,
0395 built and the image carries its log strings). Not yet flashed.

## 2026-11-21 — the 1794 MHz image stopped before the logo: the switch is not a clock

The 0395 image (`a29ced6e…5b8f`) showed no Apple logo and produced no new log: the log the user
pulled was the previous boot's. That is what a stopped CPU clock looks like from the outside. The
raise runs in `AppleCLCD::start`, before the logo is handed to the panel and before the kernel
flushes its ring to storage, so a core that stops inside `j7_cpu_clock()` writes nothing anywhere
and leaves the old log in place.

**Why 0395 stopped.** It switched the cores to the MIF switch *before* touching the PLL and wrote
CMU_MIF `+0x858`/`+0x458`. The status it polled at `+0x608` bits 12:13 is the mux's selection,
`1 << src`, not a clock-present signal: it reads 2 as soon as the mux has selected that input,
whether or not the switch is running. Unlike 0380's failure (cores on OSCCLK at 26 MHz, machine
alive, `cpu_mhz=38`) this one produced nothing at all, which fits the cores being parked on a dead
input rather than on the always-running oscillator.

**The transition that is known to run here is OSCCLK.** 0380 never wrote `+0x204`, so the switch
input's 0 source was OSCCLK, and the boot survived at 26 MHz: it only failed because it waited for
status `1` where the switch reads `2` and returned before programming the PLL. Patch **0396** keeps
exactly that detour and drops all CMU_MIF access: ARMCLK to the switch input (`+0x208` bit 12),
poll `+0x608` for 2, write lock time `P*150` and `PLL_CON0` (M 276 / P 4 / S 0 = 1794 MHz), poll
lock 29, move back and poll 1. The polls use `IODelay`, not `IOSleep`, because at 26 MHz a
scheduling sleep is an eternity; a mux that does not move is put back and a PLL that never locks
gets its old CON0 back with the cores returned to it.

**GPU: the 900 MHz step was never on in these boots.** The GPU PLL only moved when `j7gpuclk=900`
was in the boot args, and the last cmdline did not carry it, so G3D stayed at the bootloader's
343 MHz. The herolte branch reaches its speed with Mesa's Panfrost on the Mali-T880 (its own
`gpu/eagl` + `hakios-gl`, and AIR→NIR for Metal); this port already runs the same Panfrost stack
through `sweetgl.dylib` on the T830, so the GPU clock is the whole of the available GPU-side gain
without writing a Metal driver. Patch **0397** defaults `j7gpuclk` to 900 MHz, the rate the 0374
boot read back, so every boot gets it.

Expected in the next log: `A5XELTE CPU: CPUCL0 … asked for 1794000`, `… -> 1794000 kHz`,
`cpu_mhz=1794`, and `A5XELTE CLK: G3D 900 MHz -> … reads back … 900000 kHz`. If 1794 does not
lock, the same image logs `PLL never locked` and stays at 902; `j7cpu=1586` is the rated step.

Image `artifacts/j7-boot-44902100379/j7-xnu-boot.img`, 16,674,832 bytes, sha256
`439b0baeca049cc42e3c52b2983e6e1757445f73b6980e656fcbc2bbdf7d115c`, sha1
`52e397b27ecdb397fee726b8a6a544e275361c79`, md5 `9aa3b0a9702c405e60e805a70e8f1131`
(xnu run 44901664589 with 0396+0397, boot run 44902100379). The image carries
`did not take the oscillator`, `PLL never locked at` and `G3D reads back`, and no longer carries
0395's `did not move to the switch`; cmdline is the same as the previous boot, so the only change
on the phone is the kernel. Not flashed or booted here.

## 2026-11-21 — the OSCCLK image was silent too, and the 900 MHz GPU step was dead code

The 0396 image (`439b0baec…d115c`) showed the same thing as 0395: no Apple logo, no new log. Two
different ARMCLK transitions, the same silence. That is the answer to "which part of the move is
wrong": it is not the switch versus the oscillator, because both of them stop the machine in
`AppleCLCD::start`, before the panel is handed a frame and before the persistent ring is ever
flushed to storage. 0380's `cpu_mhz=38` boot remains the only measured evidence of an ARMCLK move
on this phone, and it is equally consistent with "the mux never moved and something else slowed
down" as with the cores reaching 26 MHz. Until the vendor ARMCLK mux register is confirmed at
`+0x208` bit 12 - and `+0x608` as its status - every boot that asks for the top step buys a black
screen. Patch **0398** makes `j7cpu` default to 0, so the clock is left at the bootloader's 902 MHz
operating point, which is the state every log so far was recorded in. `j7cpu=1794` is still there
for an explicit test.

**The GPU never reached 900 MHz either, for a plain code reason.** 0397 changed the `j7gpuclk`
default, but the whole CMU_G3D block - the readback, the M/P/S write and the `G3D reads back` line -
was nested inside the `j7clk` gate, and `j7clk` is the CMU_MIF dump, off by default and absent from
the phone's cmdline. So the "900 MHz by default" image still ran the T830 at the bootloader's
343 MHz: the default was dead code. Patch **0399** moves the CMU_G3D block out of the gate so it
runs on every boot, keeps CMU_MIF behind `j7clk`, and leaves the 0374-verified sequence alone
(900 MHz, `j7gpuclk=0` keeps the loader rate, readback logged). The GPU is a separate clock domain,
so this cannot take the CPU down with it the way the ARMCLK move does.

**Checked while looking for a second cause:** the ADT grew from 9,864 to 12,464 bytes at the first
black-screen image, because that is when the private-repository `/product` fetch started producing
Apple's node (the older tree has none). The new tree parses, has no duplicate top-level names, and
re-serialises byte-identically, so it is not malformed; it is `product` with 61 properties and no
children. If this image is silent as well, that node is the next thing to remove - the workflow's
private-only fetch is the switch for it.

Image `artifacts/j7-boot-44906332073/j7-xnu-boot.img`, 16,674,832 bytes, sha256
`e9a44e43e4d73a8e2c1b77616784bee37e4f3da5f18efc9408ef34b2fd3651de`, sha1
`089d50ff5af87408315bcffcd34fa3d54ba568e0`, md5 `ef989823df8192ec6fbe6790dc8ffb78`
(xnu run 44905960778 with 0396+0397+0398+0399, boot run 44906332073, `iphone8=false`). It carries
`G3D reads back` and `did not take the oscillator` (dead code now), and the cmdline is unchanged
from the last boot. Not flashed or booted here.

Expected in the next log: `SWEET FB: AppleCLCD 1080x1920`, `A5XELTE CLK: G3D 900 MHz -> M=900 P=13
S=1` then `G3D reads back … 900000 kHz`, `cpu_mhz=902` (unchanged, by design), and a boot that
reaches userland. `j7gpuclk=0` in the same image reverts the GPU to 343 MHz without a rebuild.

## 2026-11-21 — the same silence again, so the /product node comes out

The 0398+0399 image was silent too: no Apple logo and no new log line. That is three images in a
row (0395, 0396+0397, 0398+0399) that fail in the same place, and the kernel side now has no
clock code that runs by default - `j7cpu` is 0 and the GPU block only touches CMU_G3D, a separate
domain. The one thing all three black-screen images share and none of the working boots had is the
ADT: they carried the 12,464-byte tree with Apple's `/product` node from the private-repo IPSW
fetch, while every boot that reached `sweet-progress` used the 9,864-byte entry-only tree. The node
parses and round-trips, so this is not a proof that it is the cause, but it is the last single
variable that changed between "draws" and "silent".

So the fetch is now opt-in: a `product_node` workflow input, default **off**. With it off the
"Fetch the iPhone device tree" step is skipped entirely, `tools/mkadt_j7prime.py` warns and builds
the entry-only ADT, and nothing from the IPSW enters the image. Turn it back on with
`-f product_node=true` once the phone boots again; the repository's visibility itself is unchanged
(still private, so the old behaviour is one input away).

New image: `artifacts/j7-boot-44911576305/j7-xnu-boot.img`, 16,672,784 bytes, sha256
`05efad31793b63d114aef2028025efd6d9ce1027626525e70b619e0034e9eb50`, sha1
`f3309437710d16707740f9d18e9d8108017676d9`, md5 `2a855201da3f1487c4a09c242b8d0684` (xnu run
44905960778 = 0398+0399, boot run 44911576305, `board=d21ap`, `iphone8=false`,
`product_node=false`; ADT 9,864 bytes, top level chosen/defaults/cpus/arm-io/buttons/
a5xelte-fbcon/a5xelte-emmc, no `product`). The cmdline is byte-identical to the last boot, so this
is the ADT alone. `G3D reads back` is still in the image. Not flashed or booted here.

Expected in the next log if the node was the problem: `SWEET FB: AppleCLCD 1080x1920`, then
`A5XELTE CLK: G3D 900 MHz -> M=900 P=13 S=1` and `G3D reads back … 900000 kHz`, `cpu_mhz=902`,
and userland. If it is silent again the ADT is cleared and the next step is the panel handoff in
`AppleCLCD::start` itself - the one function every failing boot dies inside.

## 2026-11-21 — the /product node is not it: two images, two candidate causes

The entry-only ADT (9,864 bytes, no `product`) booted exactly as silently as the 12,464-byte one,
so the Apple node is ruled out. With the ADT and the cmdline back to the values every working boot
used, the only remaining difference between the last boot that drew and these is the kernel:
patches 0394-0399. Two kernels were built to split that range without another guess:

**A - does the GPU write stop it?** Patch 0399 moved the CMU_G3D block out of the `j7clk` gate, so
the 900 MHz PLL write now runs on every boot inside `AppleCLCD::start`, and it is the only clock
*write* left in that path (the CPU block is skipped at `j7cpu=0`). 0374 read 900 MHz back once, but
this tree never raises BUCK4 with it, so it is a higher clock at the bootloader's GPU voltage. That
is testable with no rebuild: the same kernel with `j7gpuclk=0` in the cmdline skips the write and
only logs the registers.

- `artifacts/j7-boot-44915548052/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `617fa1c16b851c1bb8298b0106a64de1b4706a01d94b1c833b15ce7223792d11`, sha1
  `5d89758410ea7587f6089b05f43b726cf57738c8`, md5 `a0aca4c5d048fdf7e918de4a43c7f391`
  (xnu run 44905960778 = 0394-0399, boot run 44915548052, `product_node=false`, cmdline as the
  last boot plus `j7gpuclk=0`).

**B - is it any of those patches at all?** The last kernel that drew anything was the 0393 series,
so tag `j7-0393` points at that commit (`ad84bc6`) and it was rebuilt through today's workflow:
`did not take the oscillator` and `did not move to the switch` are absent, `G3D reads back` is
still there from 0374's gated block. Packed with the same ADT and cmdline as the last boot.

- `artifacts/j7-boot-44916011653/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `86138fe4e13d10831d3e1133e2d2ba3d2e5e284d86e56f4dcb7e6ddfa2151604`, sha1
  `a5626d53e047d4fb7b6116e747dec66860e1dab6`, md5 `af58c4bfb11d159c77ba0b710af207b2`
  (xnu run 44915658764 on tag `j7-0393`, boot run 44916011653).

Decision tree, one flash at a time: **A boots** -> the 900 MHz GPU write is the killer, and 0399
goes back behind a boot argument with the voltage raise as the next question. **A silent, B boots**
-> the GPU is cleared and the difference left in that range is 0394, the row build that runs in
`scaledCopy` on the first present. **Both silent** -> the regression is not in these patches, and
the next thing to compare is the kernel build itself against the run that last drew. Neither image
is flashed or booted here.

## 2026-11-21 — both bisect images silent: the cmdline lost its second half

Both A and B came up black with no log, and image B was the 0393 kernel rebuilt, which cleared the
patches. The cause is in the images, not in the phone, not in macOS and not in the kernel: every
image from `44879118860` onward was packed with a **188-character** boot argument string instead of
the 522-character one every booting image used. The payload's `cmdline[608]` is where this is filed:

    44678509937 (booting, 2026-11-20)  530 chars
    44879118860 / 44902100379 / 44906332073 / 44911576305 / 44915548052 / 44916011653  188-199 chars

The truncated string stops after `sweetfb_lh=1334` and drops exactly the switches that make a boot
visible:

    rd=emmcroot0 emmcroot=USERDATA emmcwrite=1 a5log=1 rootrw=1 a5fb_noconsole=1
    cs_enforcement_disable=1 unentitled_ios_sim_launch=1 ignition_level=1 launchd_unsecure_cache=1
    wdt=-1 -wdt_no_pmu wdt_test=no_user_checkin j7nospawn=bluetoothd,fairplayd.H2
    j7clk=1 j7gpuclk=900 j7fb_flip=1 j7cpu=1794

Without `a5log=1` nothing writes the persistent log, so "no log" was literal and not a hang in the
logger; without `rd=emmcroot0` there is no root device and no `ignition`; with the watchdog left on
(`wdt=-1 -wdt_no_pmu` gone) the boot is reset instead of dying where it was; `a5fb_noconsole=1` and
`j7fb_flip=1` are gone too, so the panel is never handed over. A boot with those missing can produce
exactly what was reported: black, silent, no new log, every time, with any kernel.

**Not macOS.** The two kernel builds that straddle the change ran on the same image and toolchain:
`44574976269` (booting) and `44677377375` (first silent) both print `ProductVersion: 15.8.2`,
`BuildVersion: 24H232`, `Xcode 16.0`, `MacOSX15.0.sdk`, and neither log shows a runner update. The
`__TEXT` segment did shrink by 507,904 bytes between the two, but that is 0392 removing the embedded
wallpaper picture and is harmless: the smaller `__TEXT` is the one that booted on 2026-11-20.

The fix is a repack, no kernel change:

- `artifacts/j7-boot-44928291250/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `b052b9fdd3282cd377b3b90faac8cc5ee2b645ce1e3472f0f65b63ecf9165ccf`, sha1
  `611c8e07dfbdfddf8131b7f564dc511c05b83b81`, md5 `55fe0dd50167c15702f29f3d69ceabee`
  (xnu run 44905960778 = 0394-0399, boot run 44928291250, entry-only 9,864-byte ADT,
  `product_node=false`). Its ten kernel segments hash identically to image A, so this is A's kernel
  with the working cmdline.

The two unproven clock writes stay off while the boot is being re-established: `j7cpu=0` keeps
0395's OSCCLK sequence behind its `if (cpu > 0 && cpu < 100000)` gate and `j7gpuclk=0` keeps 0399's
CMU_G3D block to the readback. `j7clk=1` is kept because the G3D block is outside that gate now and
the log line is the evidence for the next step.

Exact dispatch, copied so it is not retyped shortened:

    gh workflow run j7-boot.yml --ref main -f kernel_run_id=44905960778 -f board=d21ap \
      -f ios_version=16.7.16 -f iphone8=false -f product_node=false -f cmdline='debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress j7hw=1 j7gpu=7 sweetenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib,SWEET_TRACE=0 rd=emmcroot0 emmcroot=USERDATA emmcwrite=1 a5log=1 rootrw=1 a5fb_noconsole=1 cs_enforcement_disable=1 unentitled_ios_sim_launch=1 ignition_level=1 launchd_unsecure_cache=1 wdt=-1 -wdt_no_pmu wdt_test=no_user_checkin j7nospawn=bluetoothd,fairplayd.H2 j7clk=1 j7gpuclk=0 j7fb_flip=1 j7cpu=0 sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334'

Before flashing any image, read its payload at `0x48` and check that `a5log=1`, `rd=emmcroot0` and
`wdt=-1` are in it. Nothing was flashed or booted here.

## 2026-11-22 — it was never the kernel: the ADT canvas stopped matching the boot args

The corrected cmdline was flashed and the phone was still black with no new log, so the truncation
was only half the story. Two things came out of comparing the artifacts instead of guessing.

**The kernel has never been shown to be at fault.** The image that booted on 2026-11-20,
`44678509937`, was repacked here from the three candidate kernel artifacts with `tools/mkpayload.py`
and its ten segments hash **identically** to run `44677377375` - the run the earlier notes called
"the first silent kernel". Same bytes, one booted and one did not, so nothing about 0392, 0393 or
the toolchain is implicated by that comparison.

**The ADT canvas changed at `44906332073` and never came back.** Every boot image that ever drew a
frame carries `disp0/canvas-width 750`, `canvas-height 1334`, `chosen/display-scale 2` - the iPhone 8
internal canvas, from `-f iphone8=true`. From `44906332073` onward every image was dispatched with
`iphone8=false`, so `mkadt_j7prime.py` wrote the native panel instead:

    44678509937 (booted)   ADT 9,864   canvas 750x1334   scale 2
    44879118860            ADT 12,464  canvas 750x1334   scale 2   188-char cmdline
    44902100379            ADT 12,464  canvas 750x1334   scale 2   188-char cmdline
    44906332073            ADT 12,464  canvas 1080x1920  scale 3   188-char cmdline
    44911576305            ADT  9,864  canvas 1080x1920  scale 3   188-char cmdline
    44915548052            ADT  9,864  canvas 1080x1920  scale 3   199-char cmdline
    44916011653            ADT  9,864  canvas 1080x1920  scale 3   188-char cmdline
    44928291250            ADT  9,864  canvas 1080x1920  scale 3   478-char cmdline

Every one of those images still carried `sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334` in the boot
args, because that tail was typed into the `cmdline` input as well as appended by `iphone8`. The
kernel was therefore told to render and scale a 750x1334 canvas while the device tree it reads
described a 1080x1920 one. The two numbers the framebuffer derives its geometry from disagreed, and
`AppleCLCD::start` is where the phone died - before the logo and before the ring is flushed, which
is exactly the reported symptom: black frame and yesterday's log. `44928291250` is the first image
to carry a correct cmdline *and* the mismatched canvas, which is why fixing the cmdline alone changed
nothing.

Nothing else moved: `shim/`, `tools/mkpayload.py`, `tools/mkadt_j7prime.py`, `tools/mkj7img.py` and
`device/` are unchanged since `ad84bc6` (the commit the booting image was built from), and
`xnu/patches/` only gained 0394-0399 (+783 lines, no deletions).

Rebuilt as a single variable against the flash that just failed - the same kernel segments, the same
478-char cmdline, only the canvas restored to the one every working boot used:

- `artifacts/j7-boot-44994592514/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `b58ac11608de48bf205f5742d3ef9f794c92a3b8be6e168baaf08eee66a97b44`
  (xnu run 44905960778 = 0394-0399, boot run 44994592514, `board=d21ap`, `iphone8=true`,
  `product_node=false`; ADT 9,864 bytes, canvas 750x1334, display-scale 2; cmdline 478 chars with
  `a5log=1`, `rd=emmcroot0`, `emmcroot=USERDATA`, `wdt=-1 -wdt_no_pmu`, `a5fb_noconsole=1`,
  `j7fb_flip=1`, `j7clk=1`, `j7cpu=0`, `j7gpuclk=0` and one `sweetfb_scale/lw/lh` tail).

If it boots: the canvas was the whole black-screen cause, the clock work was never the problem, and
`j7gpuclk=900` becomes the next single variable. If it is still silent, the only difference left
against a booting image is the kernel, and `j7-0394` (tag at `bf85592`, xnu run 44994311506) is
building a 0394-only kernel to split that range - pack it with the same `iphone8=true` dispatch.

Rule for the next dispatch: the ADT canvas and the `sweetfb_*` boot args are one setting. Either
`-f iphone8=true` and no `sweetfb_*` in the `cmdline` input, or `-f iphone8=false` and no
`sweetfb_*` tail at all. Never one without the other.

## 2026-11-22 — it reaches the lock screen

`j7-xnu-boot.img` (xnu run 44905960778 = patches 0394-0399, boot run 44994592514, `board=d21ap`,
`iphone8=true`, `product_node=false`, ADT 9,864 bytes, canvas 750x1334, display-scale 2, 478-char
cmdline with `j7clk=1 j7cpu=0 j7gpuclk=0`) was flashed and the phone booted: Apple logo on black
with no purple, then a second logo, then the lock screen. The user reports the whole boot takes a
long time but completes.

This is the first image on this phone to draw iOS userspace, and it closes every question the
2016-11 runs were opened with:

- `A5XELTE CPU: 8/8 CPUs initialized`, all eight timer tests pass, `cpus=8` boot arg honoured.
- `SWEET FB: AppleCLCD 1080x1920 stride 4320 at 0x67000000, default surface 1, presented as
  750x1334`; `SWEET FB: canvas surface id 2 750x1334 stride 3008`; double buffering on
  (`0x87ba8000` / `0x88518000`); `requested 30 Hz, effective 30 Hz`; `DECON` programmed
  `VIDCON0=00000007 WINCON0=0001e001 WHOLE 1080x1920`. The ADT canvas and the `sweetfb_*` boot
  args agree, so `AppleCLCD::start` no longer dies there.
- `hfs: mounted IOSROOT`, `exec launchd`, `ignition_level=1`, the fleet spawns, `exec SpringBoard`,
  `SWEET SURF: SpringBoard create id 4 184x124 fmt 0x42475241`, `SWEET SURF: SpringBoard trap 0`
  and `1`, `exec Spotlight`, `SWEET FB: display off` / `display on` around the sleep, key and touch
  events reach `SWEET HID`.
- The only crash in the whole log is `CRASH driverkitd reason ns 1 code 0x7`. No `CRASH SpringBoard`
  and no `CRASH backboardd`.

### Why it is slow, in the log's own numbers

| what | value |
|---|---|
| `A5XELTE FB: submits=..., cpu_mhz=` | 900 (bootloader operating point; `j7cpu=0`) |
| `A5XELTE CLK: G3D PLL_CON0=a1570d01 M=343 P=13 S=1` | 343 MHz (`j7gpuclk=0` in the cmdline) |
| `avg_copy_us` per 750x1334 frame | 13,700-14,700 |
| `copy split build_us / src_us / store_us` | 5,900-36,200 / 3,000-19,400 / 1,900-12,200 |
| `frames=N elapsed_ms=5,3xx fps=` | 0.1-1.8 |

The 5.3 s perf window counts frames the client actually submitted, so `fps=0.3` means SpringBoard
and backboardd are producing about one frame every three seconds during the boot, not that one
frame takes three seconds. The per-frame cost underneath it is the copy: 14 ms of CPU memcpy per
frame plus 6-36 ms of row building, at 900 MHz, with the GPU at 343 MHz.

So the next image changes exactly one clock: `j7gpuclk=900` in the cmdline, the rate 0374 read back
on this phone. 0399 already moved the CMU_G3D block out of the `j7clk` gate, so the value reaches
the register on this cmdline, which the log above cannot prove because it asked for 0. The CPU
clock stays at 0: 0395 and 0396 both stopped before the logo, and both of them ran the raise in
`AppleCLCD::start`, before the ring is flushed, so neither left a log to explain itself.

### The fuel gauge: the scan was asking the wrong controllers

```
A5XELTE FG: CMU_PERI gates 0x3fffffff -> 0x3fffffff -> 0x3fffffff
A5XELTE FG: nothing on 0x13830000, stat=0xf0 con=0xe3
A5XELTE FG: nothing on 0x13840000, stat=0xf0 con=0xe3
A5XELTE FG: nothing on 0x13850000, stat=0xf0 con=0xe3
A5XELTE FG: nothing on 0x13860000 (hsi2c), istat=0 ts=0 ctl=0x9
...
A5XELTE FG: nothing on 0x138c0000 (hsi2c), istat=0 ts=0x2000c ctl=0
A5XELTE FG: no gauge answered on any I2C bus
SWEET BATTERY: static fallback, 100% 4200mV external=1 charging=0
```

Three things are established by those lines and the Exynos 7870 device tree, and none of them were
known when 0369-0393 were written:

1. **The clock gates were never the problem.** `CMU_PERI` `0x0810` already reads `0x3fffffff`, every
   bit set, before and after the patch writes it.
2. **The S3C probe never moves a byte.** `0x13840000` is `i2c1`, and the touch controller that this
   kernel already talks to is `syna,rmi4-i2c` at `0x70` on exactly that bus. The probe reports
   `stat=0xf0` there. `0xf0` is the value it wrote to `IICSTAT` (master transmit, start); it never
   advanced, which is what a controller whose pins are not muxed looks like. Every S3C result in
   every log so far is therefore meaningless.
3. **Half the bus table drives the wrong register map.** `0x13830000`-`0x13890000` are the S3C2440
   controllers (`i2c0`-`i2c5`), `0x138a0000`-`0x138c0000` are `hsi2c1`-`hsi2c3`, `0x138d0000` and
   `0x138e0000` are `i2c7`/`i2c8`, `0x138f0000`, `0x13950000` and `0x13960000` are `hsi2c4`-`hsi2c6`
   - and `hsi2c0`, the bus the PMIC sits on, is `0x10510000`, in the MIF domain. The table marked
   `0x13860000`-`0x13890000` (four S3C controllers) as high-speed and never asked `0x10510000` at
   all. That is why those four read back the `ctl=0x9` the driver had just written to `IICCON`, and
   why the three real high-speed ones read `ctl=0` - they are `hsi2c1`-`hsi2c3`, off, never used by
   the bootloader.

Patch 0400 fixes the table and the address form: `IICDS` gets `fg_addr << 1` (0393 left the 7-bit
value there, so the S3C path has been addressing `0x3b` instead of `0x76`), `HSI2C_ADDR` keeps the
7-bit value in bits 19:10, both controller kinds are listed with their own map, and `hsi2c0`
(`0x10510000`) is asked first because it is the one bus the bootloader is known to have left
clocked and pinmuxed.

Next image: patches 0394-0400, same ADT and board, cmdline as above with `j7gpuclk=900`.

That image is `artifacts/j7-boot-45006943434/j7-xnu-boot.img` - 16,672,784 bytes, sha256
`f639e6a26cc6f4b411fc27f04fca3e021f3ed9fc4583f67cd604799f55b3873e`, built from xnu run
45006156845 (0394-0400, the run log lists 0400 among the patches) and boot run 45006943434.
ADT 9,864 bytes, canvas 750x1334 / display-scale 2, cmdline 480 chars: the same one as the
lock-screen boot with `j7gpuclk=900` in place of `j7gpuclk=0`, one `sweetfb_scale/lw/lh` tail.

## 2026-11-22 — the 900 MHz GPU image boots black, and 0400 never reached the kernel

`j7-xnu-boot.img` from boot run 45006943434 was flashed and the phone stayed black: no first logo,
no second logo, no lock screen. The captured log is 140,680 bytes and it is **not** a broken boot —
the system is up and interactive on a panel that is being fed black:

- `A5XELTE CLK: G3D 900 MHz -> M=900 P=13 S=1 CON0 a1570d01 -> a3840d01 (VCO 1800000 kHz)` then
  `G3D reads back a3840d01 -> 900000 kHz`. The raise took effect, on every boot, as 0399 intended.
- `8/8 CPUs`, `A5XELTE FB: double buffer on, scanout 0x87b88000 and 0x88518000`, DECON
  `WINCON0=0001e001`, `SWEET FB: AppleCLCD ... presented as 750x1334`.
- `exec backboardd` -> `SWEET SURF: backboardd create id 3 750x1334`, swaps 1-11, then
  `exec SpringBoard` -> `SWEET SURF: SpringBoard create id 4 184x124` and `SpringBoard trap 0`.
- `SWEET FB: display on` / `display off` both appear, and the tail of the log is the user pressing
  the power key and touching the panel: the phone is alive, only the picture is missing.
- The one damning line: `A5XELTE FB: frames=3 elapsed_ms=450605 fps=0.0 bytes=0` — seven and a half
  minutes in which backboardd posted three swaps with **no bytes to copy**, i.e. the client's
  surface is empty. The kernel keeps copying to the panel; the content never arrives.

### The single variable was the GPU clock

0400 was in the tree but the build log says it was skipped:

    [warning] Skipping patch .../0400-j7-ask-the-gauge-where-the-bus-map-says-it-is.patch ...
    error: patch failed: bsd/dev/a5xelte_battery.c

and the log proves it, because the scan printed the old table again (`0x13830000`-`0x13850000`
as S3C, `0x13860000`-`0x13890000` as hsi2c, no `0x10510000`). 0400 had asked to add
`fg_addr << 1` to the S3C path, which 0391 already did, so the first hunk failed and `patch`
dropped the patch whole. The kernel in `45006943434` is therefore 0394-0399, byte for byte the one
that reached the lock screen, and the only difference from that boot is one boot argument:
`j7gpuclk=900` instead of `j7gpuclk=0`.

So the ARM's 900 MHz is fine and the G3D raise at 343 -> 900 is what kills the picture. The write
happens in `AppleCLCD::start`, *after* `A5XELTEGPU` has already brought the GPU out of reset and
run its job tests, so it is a live clock change to a running Mali block at the bootloader's 343 MHz
voltage. Samsung's own 7870 GPU table (a6lte `gpu_cooling_table`) lists the real operating points:
1001000, 845000, 728000, 545000, 343000 — 900 is not one of them, and the top two need the G3D
buck raised with them. Frequency alone is not enough on this part; the rail is set by the PMIC on
hsi2c0, which is the same bus the gauge needs.

### This image

- `xnu/patches/0400-...patch` rewritten against the tree as it really is: the address-form hunk is
  gone (0391 owns it), only the bus table remains. Validated with `patch -p1 --dry-run` against the
  `a5xelte_battery.c` from xnu run 45006156845's `xnu-peek` artifact, and applied for real to that
  copy to confirm the result is the table 0400 describes.
- Next boot: patches 0394-0400, the same ADT/board, `j7gpuclk=0` restored, so the display comes
  back and the one new thing in the kernel is the gauge bus table. CPU clock untouched.
- GPU speed is not abandoned, it moves: raise 343 -> 845/1001 MHz *before* `A5XELTEGPU` starts
  (which is where the GPU is reset anyway), and only with the G3D buck set to the matching step.
  That needs the PMIC path 0400 is opening.

That image is `artifacts/j7-boot-45037628074/j7-xnu-boot.img` - 16,672,784 bytes, sha256
`5dc4703ea18e8cdf8a92efbfca39d018d76daf9a674486deb2d0fa8b84d295e4`, built from xnu run
45036778529 (the run's `xnu-peek` artifact carries the new table at `0x10510000`/`0x138f0000` and
`skipped-patches.txt` no longer lists 0400) and boot run 45037628074.

ADT 9,864 bytes and, apart from mkadt's 64-byte random seed, byte-identical to the lock-screen
image's ADT; cmdline 478 chars with `j7gpuclk=0`, `j7cpu=0`, `j7clk=1` and one `sweetfb_scale/lw/lh`
tail - the same string the lock-screen boot used. What to look for in the next log:
`A5XELTE FG: nothing on 0x10510000 ...` or, if the PMIC bus answers, a
`gauge on 0x10510000 (hsi2c) at 0x.., RSOC=..` line and a `SWEET BATTERY` that is no longer the
static 100%.

## 2026-11-22 — the GPU cache passes can skip the buffers the CPU never touches (0401)

A different assistant proposed a GPU speed patch in plain text instead of a `.patch` file; it is
now `xnu/patches/0401-j7-leave-gpu-only-buffers-out-of-the-cache-passes.patch`, regenerated from
`iokit/Kernel/arm/A5XELTEGPU.cpp` as the tree actually has it (the text patch's first hunk also
carried a `bo->md = NULL` context the real file does not have at that spot, so it would not have
applied). `patch -p1 --dry-run` and a real apply against the `xnu-peek` copy succeed, and the
applied result was diffed against the intended file.

What it changes:

- `j7m_now_us()` used to return 0 when `CNTFRQ_EL0` reads 0, which is what S-Boot leaves here, so
  the `store_us`/`flush_us`/`wait_us` counters in the framebuffer's perf line were always 0 and the
  cache-pass cost was never measured. 0401 falls back to the ADT's 26 MHz timebase, which is the
  rate `CNTVCT_EL0` counts at on this SoC.
- `struct J7MaliBo` grows a `gpuOnly` flag, and `j7m_cache()` skips those BOs at submit and wait
  instead of running a cache operation over their whole length. A new user-client **selector 20**
  (`in: gpu va, 0/1`) sets it for a BO the CPU never maps — Mesa's `INVISIBLE` heap, polygon list
  and GPU-only targets.
- The map selector (case 0) flushes each freshly mapped BO once, so the dirty lines the CPU left
  behind reach DRAM before the GPU writes there and before the BO can drop out of later passes.

Two limits worth stating before a boot is spent on it:

- Selector 20 only finds BOs with `owner == this`, i.e. client memory. The 32 MiB tiler heap and
  the other kernel-allocated BOs have `owner = NULL` and stay in the cache passes; if that is where
  the cost is, they need to be marked at allocation instead.
- Nothing in this tree sends selector 20 yet: the client is `sweetgl.dylib`
  (`tools/sweetgl-mali/sweet_drm_mali.c`), built by the separate `mesa-build` workflow, not part of
  a boot image. Until the user-space half sends it, 0401 only makes the timing counters real.

Also: `j7m_cache()` runs on `kIOMemoryIncoherentIOStore` at submit and the matching flush at wait,
so a wrong `gpuOnly` on a BO the CPU does write turns into stale GPU reads, not a panic. The flag is
cleared on unmap (`bzero(bo, ...)` in `j7m_bo_free`) and set to 0 by every map.

That image is `artifacts/j7-boot-45044194430/j7-xnu-boot.img` - 16,672,784 bytes, sha256
`e0a835f8a2d0ad34d68c30cf9343eb6d2067ddde316f9b3927b3876186d9fb29`, built from xnu run
45043321404 (its `xnu-peek` carries `case 20` at line 1971, `gpuOnly` in `j7m_cache` and
`26000000u` in `j7m_now_us`, and `skipped-patches.txt` lists only the four donor patches) and boot
run 45044194430. Cmdline is the lock-screen string with `j7gpuclk=0`, `j7cpu=0`, `j7clk=1`, so the
display comes back and the only new kernel code is 0401; payload sha256
`b0e8853b6409896b008371b6cc09f1d4326284fdbedc0c32c8f6649e5929b8a9` (the previous image's was
`0370702...`).

### The client side of 0401: every new BO starts GPU-only

`tools/sweetgl-mali/sweet_drm_mali.c` now carries the version written against the kernel patch, as
supplied and kept byte-for-byte (24,663 bytes): `bo_create()` calls selector 20 with `(gpu va, 1)`
as soon as the kernel has mapped the BO, and `sweet_drm_bo_map()` calls it with 0 the first time Mesa
maps that BO on the CPU - the same point at which 0401's map path flushes the descriptor once. A
kernel without selector 20 answers `kIOReturnBadArgument` and the shim ignores the failure, so this
library is safe to push on the image that has 0401 and a no-op on one that does not.

mesa-build run 45121604916 succeeded and its `sweetgl-gpu-dylib` artifact holds a 17,043,568-byte
`out/sweetgl.dylib` padded to 64 MiB, sha256 `d7c5343778310adc9354fbe5e59326ea91b7f9c11caa56a2fcb9de3e4d8d5346`;
the shim's strings are in it (`sweet_drm: heap BO of`, `submit jc=%llx slot`), and the EAGL bridge
step linked 1,296 exported `gl*` entry points. First attempt, run 45120133228, got through 956 of
1,180 targets and failed only on Mesa's flex-generated `program/lex.yy.c`: on the iOS 18.5 SDK that
one TU reached `util/u_endian.h` without the `__BYTE_ORDER__` branch it derives the endianness from
("UTIL_ARCH_LITTLE_ENDIAN and/or UTIL_ARCH_BIG_ENDIAN were unset"), while every other file with the
same flags compiled. `tools/sweetgl-mali/ios-cross.txt.in` now states the target's endianness
(`-DUTIL_ARCH_LITTLE_ENDIAN=1 -DUTIL_ARCH_BIG_ENDIAN=0`) instead of relying on that header chain.

Build result only, nothing observed on the phone yet. The kernel side is the image already recorded
above (boot run 45044194430, selector 20 matching `(gpu va, 0/1)` by GPU address and owner), so the
test is: push this library over the reserved `/usr/lib/sweetgl.dylib` blocks from TWRP with
`python tools\j7-push-lib.py sweetgl.dylib sweetgl-extents.txt`, boot the 0401 image, and read
`store_us=` / `flush_us=` / `wait_us=` in the `A5XELTE FB:` line - they should be non-zero now - next
to `frames=` and the frame rate.

## 2026-11-23 — the client boots userspace and the render server stops on the second logo

The 0401 image (`45044194430`) plus the pushed `sweetgl.dylib` (`d7c53437…d5346`) was flashed and
booted; 107,854 bytes of console were recovered. It is not a boot failure:

- `SWEET ENV: backboardd += DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib` and
  `sweet_drm: heap BO of 131072 KiB is 32768 KiB`, `sweet_hw: Panfrost screen created`: the library
  loaded and made a Panfrost screen.
- The GPU path runs and completes: 12 submits, `J7 G3D: wait slot=1 rc=0 after 40 us`, `slot=0 …
  960 us`, `10 us`, `20 us`, `100 us`, all with `mmu_irq=00000000`, and no fault line at all.
- boot tasks, `exec backboardd`, `exec SpringBoard`, the whole daemon fleet, HID key and touch
  events, `SWEET FB: display on/off`: the system is up and interactive behind the picture.
- The picture is what stops: `frames=2 elapsed_ms=5998`, swaps 1-2, then `SpringBoard create id 4
  184x124`, `SpringBoard trap 0`, `sel 35` and after that not one `SWEET SURF` line, no swap, no
  present for the rest of the run — `frames=3 elapsed_ms=371147 fps=0.0` on the last window. No
  `CRASH backboardd`, no `CRASH SpringBoard`, no panic.

So the panel keeps the last frame backboardd did present: the second Apple logo. The one variable
against the lock-screen boot (`44994592514`) is that the library now really loads — AMFI allows
failed insertions on purpose (`sweet_amfi.c`: "a bad dylib must not kill backboardd"), so the
placeholder in `/usr/lib/sweetgl.dylib` never did.

Unchanged from the 0401 note: `wait_us=0 store_us=0 flush_us=0` in every window, so the 26 MHz
timebase fallback did not make those counters real; the cache-pass cost is still unmeasured, and
that is not what stalls the presents.

**The gauge: 0400 applied, and the bus it names is dead.** The scan now asks the MIF-domain
controller first, as designed, and gets nothing:

    A5XELTE FG: nothing on 0x10510000 (hsi2c), istat=0 ts=0x2000c ctl=0
    A5XELTE FG: nothing on 0x138a0000 (hsi2c), istat=0 ts=0x2000c ctl=0
    ...
    A5XELTE FG: nothing on 0x138d0000, stat=0xf0 con=0xe3
    A5XELTE FG: nothing on 0x138e0000, stat=0xf0 con=0xe3
    A5XELTE FG: no gauge answered on any I2C bus
    SWEET BATTERY: static fallback, 100% 4200mV external=1 charging=0

`ctl=0` after the driver wrote `0x2000c` is a controller with no clock, not a gauge that did not
ACK; `hsi2c0` needs its gate and pinmux brought up before any address on it can answer. More
addresses on the old table cannot fix this.

### Two control images, one variable each

Both from xnu run `45043321404` (0394-0401, same kernel as the flashed image), `board=d21ap`,
`iphone8=true`, `product_node=false`, 9,864-byte ADT, canvas 750x1334, one `sweetfb_scale/lw/lh`
tail:

- `artifacts/j7-boot-45160938680/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `341b96fdeada409d136db8fcd98c0935d01aeeb428f2ceafbd3ad4f8135a5506`, payload
  `adc6eca3886f777b740e2db3163ffd9ce4c4dc69bdcde7e5c6c265e61eb9e9e2`: **no `sweetenv` at all**, so
  the library is not inserted. If this reaches the lock screen, the kernel is innocent and the
  client is the stall.
- `artifacts/j7-boot-45160953910/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `ab43e209ff698d471ecbc96d512072e24b1e93947247bd6a1c779edf3415cc5e`, payload
  `3bcd35148d024c6702b2406cb71457fb1b24f7143d652f75e86354584d121a24`: same `sweetenv` as the
  flashed image plus `SWEET_GPU=0`, so the library loads and `sweet_hw` keeps softpipe. If this
  reaches the lock screen, the bridge is fine and the Panfrost/BO path in it is what hangs
  backboardd; if it stops at the same place, the hang is in the EAGL bridge itself.

Not yet flashed. Nothing about frames, the lock screen, the gallery or widgets is established by
these two images.

## 2026-11-23 — the boot without the client draws, and Samsung's tree names the gauge bus

Image `artifacts/j7-boot-45160938680/j7-xnu-boot.img` (no `sweetenv`, so `/usr/lib/sweetgl.dylib`
is not inserted) was flashed. It reaches userland with the panel alive: the log has
`SWEET FB: AppleCLCD 1080x1920 … presented as 750x1334`, the wallpaper pass, swap lines, touch
down/up events, and perf windows such as
`frames=116 elapsed_ms=6917 fps=16.7 bytes=962150400 avg_copy_us=14043 max_copy_us=16638`,
`swap_ends=777 swap_waits=225 avg_swapwait_us=15769`, later `frames=95 … fps=14.3` after a
full-screen surface. Every window still says `cpu_mhz=900`, and the GPU is at the loader's rate
(`A5XELTE CLK: G3D PLL_CON0=a1570d01 M=343`). Build success, kernel markers, physical screen and
iOS runtime are now four separate claims that all hold for this image; the interface animates but
is still slow enough to feel unresponsive, which matches a 902 MHz CPU doing a 14 ms CPU copy per
frame.

So the stall recorded in the previous section is the pushed client, not the kernel: with the
library out of backboardd the same kernel presents for the whole run, while with the library
loaded it stops presenting after three frames.

**The GPU clock needs no kernel change on this image.** 0399 moved the CMU_G3D block out of the
`j7clk` gate, and this log proves it runs (it printed the PLL and MUX words), so `j7gpuclk=900` in
the cmdline is enough to move the T830 from 343 to 900 MHz.

**The CPU clock code was dividing twice.** Samsung's clock tree in `drivers/soc/samsung/pwrcal/
S5E7870` registers `CPUCL0_MUX_CLK_CPUCL0 -> CPUCL0_DIV_CLK_CPUCL0_1 -> CPUCL0_DIV_CLK_CPUCL0_2`,
three bits each at `CMU_CPUCL0 +0x400` and `+0x404`, 0-based. The bootloader leaves the PLL at
1800 MHz with a divide-by-two, which is the measured 900 MHz. 0396 only wrote M/P/S, so a request
for 1586000 would have programmed a 1586 MHz PLL and delivered 793 MHz - slower than the boot -
while the log printed the undivided PLL rate. Patch **0402** clears both divider fields in the
same oscillator window as the PLL write, only after the lock bit reads back, and the closing line
now reports the PLL divided by the read-back fields.

**The fuel gauge is not on the PMIC bus.** The Linux source the user pointed at
(`th1nhhdk/on7xelte-latest-kernel-source`, Samsung's own SM-G610F tree) settles it:

- `arch/arm64/boot/dts/exynos7870-on7xelte_swa_open_battery_00.dtsi` (and `_01`) put
  `s2mu005-fuelgauge@34` with `reg = <0x3B>` on `i2c@13830000`.
- `exynos7870.dtsi` labels that node `i2c_4: i2c@13830000` with the comment `I2C_FUELGAUGE`, clock
  id 114 and `pinctrl-0 = <&i2c4_bus>`; the pin group is `gpc4-0`/`gpc4-1`, function 2, pull-up.
- `S5E7870-cmu.c` gates its PCLK with `CLK_ENABLE_CLK_PERI_BUS0` bit 21, i.e. CMU_PERI `+0x0810`
  bit 21 - the register and bit the driver already sets, and the log shows it read back all ones.
- `s2mu005_fuelgauge.h` has RSOC `0x08`, RVBAT `0x04`, RCUR_CC `0x06`, RBATCAP `0x0E`, exactly the
  map `a5xelte_battery.c` reads.

`i2c@13830000` logged `stat=0xf0 con=0xe3`: IICCON took the written value, so the block is clocked,
and IICSTAT stayed at the master-TX start byte, so the transfer never left the controller. That is
the pinmux, not the gate and not the address. Pin-controller 6 (TOP) is `0x139b0000`; `gpc4` is the
bank at `0x060` and `bank_type_4` puts CON at bank `+0x00` and PUD at `+0x08`. Patch **0403** sets
`gpc4-0`/`gpc4-1` to function 2 with pull-ups, logs both words, and asks `0x13830000` at `0x3b`
first instead of last. hsi2c0 keeps its probe, but it is the PMIC bus and only carries the charger.

### Two images from kernel run 45184841888 (0394-0403)

xnu run `45184841888` succeeded; `skipped-patches.txt` lists only the four donor patches
(`iobuffermemd_monterey`, `skywalk_sonoma`, `syntax_checker_sonoma`, `TrustCache`), and `xnu-peek`
carries the divider log and `fg_pins()`. Both images are `board=d21ap`, `iphone8=true`,
`product_node=false`, 9,864-byte ADT, one `sweetfb_scale/lw/lh` tail, no `sweetenv` (the library
is what stalls the presents):

- `artifacts/j7-boot-45186947154/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `bfe118c74069a447cfb48c99039604447cf03fc798c0b8472368af5ae2ad24b4`, payload
  `b83af3074def320e0af0fe451d62446361284f936d163d687c52c6df696e46ea`: `j7gpuclk=900 j7cpu=1586`.
  Flash this first. Expected log: `A5XELTE CPU: CPUCL0 PLL_CON0=… asked for 1586000`, then
  `dividers d1/d2 -> 0/0`, `on PLL_CON0=… div 0/0 -> 1586000 kHz`, `cpu_mhz=1586` in the perf
  windows, `A5XELTE CLK: G3D 900 MHz … reads back … 900000 kHz`, and `A5XELTE FG: gpc4 con …` on
  the way to a gauge line.
- `artifacts/j7-boot-45186965326/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `ad235df9f03690caff8a676c42417fc0265f1f9683d8062be30cf4b7a91053f4`, payload
  `9a3bef1e86498349398ee912aa82520404507ee9ec3c2f97299306ca44124e18`: `j7gpuclk=900 j7cpu=0`.
  Fallback: if the first image shows no logo and no new log, this one leaves ARMCLK at the
  bootloader's 902 MHz and still carries the GPU clock and both battery changes.

Neither image is flashed or booted here, so the CPU rate, the gauge answer and the responsiveness
are all still expected results, not observations.

### The 3.4 fps log is the pre-clock image, not the new one

The boot log attached after the clock images were delivered carries the cmdline
`... j7nospawn=bluetoothd,fairplayd.H2 j7clk=1 j7gpuclk=0 j7fb_flip=1 j7cpu=0 ...`, which is
`artifacts/j7-boot-45160938680` (xnu run `45043321404`, no `sweetenv`) - not either image from
`45184841888`. Three lines settle it without guessing:

- `A5XELTE CLK: G3D PLL_CON0=a1570d01 M=343 P=13 S=1 en=1 -> 343000 kHz` and
  `G3D MUX=00200000 DIV_BUS=00000000 DIV_APB=00000003 -> 343000 kHz`: the GPU is still at the
  loader's 343 MHz, i.e. `j7gpuclk=0` was honoured and no 900 MHz write ran.
- No `A5XELTE FG: gpc4 con ...` line at all. 0403 logs that unconditionally at gauge init, so the
  kernel predates 0403 and the gauge pins were never muxed in this boot.
- No `A5XELTE CPU: ... dividers ...` line, consistent with `j7cpu=0`: 0402 only runs inside
  `j7_cpu_clock()`, which 0398 does not call unless `j7cpu` is nonzero. **0402 is inert in this
  image; there is no clock change of mine in it to revert.**

What that image did measure: perf windows at `frames=19 elapsed_ms=5550 fps=3.4
avg_copy_us=14025` with `SWEET SURF: backboardd wrap sel 6 refused` still recurring, two long
stretches where the panel presented almost nothing (`frames=2 elapsed_ms=471884`,
`frames=3 elapsed_ms=953371`), and `no wallpaper at /var/mobile/j7wall.raw, keeping the plain
background` - unlike the 16.7 fps boot of this same image, which ran the wallpaper pass. The copy
cost is unchanged at ~14 ms/frame, so the per-frame work did not regress; the presents stopped.

Both clock images from run `45184841888` are still unflashed: `45186947154`
(`j7gpuclk=900 j7cpu=1586`) and `45186965326` (`j7gpuclk=900 j7cpu=0`). The second is the one to
try first if the CPU divider step is to be kept out of the picture: it moves only the GPU (343 ->
900 MHz) and carries the 0403 gauge pinmux.

## 2026-11-24 — the logo is back at `j7cpu=0`, so the CPU raise is the thing that stops it

The user flashed both clock images: `artifacts/j7-boot-45186965326` (`j7gpuclk=900 j7cpu=0`)
draws the Apple logo, and the same kernel with `j7cpu=1586` (`45186947154`) shows nothing. Same
ADT, same cmdline except that one word, so the ARMCLK move is the difference - not the GPU write
at 900 MHz, which is now device-verified to boot. That also unburies the earlier "silent" images:
0395, 0396 and 0398 were all flashed in the stretch where the cmdline was truncated to 188
characters (no `a5log`, no `rd=emmcroot0`), so their silence says nothing about any clock code.
The only valid clock observations are 0380's real 38 MHz boot and this one.

The transition in the tree moves ARMCLK to **OSCCLK, 26 MHz**, for the whole PLL retune. The boot
cluster's four cores drop to 26 MHz while the other four keep running XNU at 902 MHz, which is why
nothing reaches the panel: the logo is drawn after `AppleCLCD::start`, where this runs. Samsung's
own clock tree has a second input for exactly this window - the MIF switch - and it is not the
dead end 0395's note assumed. Verified against `pwrcal/S5E7870` (`S5E7870-cmusfr.h`):

- `CPUCL0_MUX_CLK_CPUCL0` = CMU_CPUCL0 + 0x208, bit 12, status CMU_CPUCL0 + 0x608 bits 13:12,
  which reads `1 << src` (2 for the switch);
- `CPUCL0_MUX_CLKCMU_CPUCL0_SWITCH_USER` = + 0x204, bit 12 selects the switch, bit 27 = 0 takes the
  selection out of hardware control;
- `CPUCL0_DIV_CLK_CPUCL0_1/_2` = + 0x400/+0x404, bits 0:2, ratio - 1;
- `MIF_GATE_CLKCMU_CPUCL0_SWITCH` = CMU_MIF 0x10460000 + 0x858 bit 0 (CPUCL1 + 0x85c), and
  `MIF_DIV_CLKCMU_CPUCL0_SWITCH` = + 0x458/+0x45c, two bits; its parent is `BUS_PLL / 2`, so
  ratio 1 is a clock that is running and far above the oscillator. 0395 had these offsets right.

So the retune now runs the cores on that switch instead of the oscillator, in the vendor's order,
and puts the gate, divider and source mux back afterwards. A cluster whose mux never reports the
switch is restored and left at the bootloader's rate; a PLL that never locks gets its old CON0
back, so the worst case is still a boot at 902 MHz.

### The 14 ms panel copy and the long present gaps

Two more patches, both independent of the clock:

- **0404** — with `j7fb_flip=1` the destination is the cacheable back buffer, but `scaledCopy()`
  still staged every row in `row[]` and memcpy()ed 4,320 bytes to where it belongs: a second pass
  over 5.7 MB per frame. Scale straight into the back buffer when `fFlip` is on; the staging row
  stays for the write-combined panel path. The duplicate-row skip is unaffected - the row it
  reuses was written into this same buffer moments earlier.
- **0405** — the vsync callback allocated 1,132 bytes with `IOMallocData()` and freed them for
  every present. That allocation may sleep in the VM, which is the shape of the two windows that
  count two presents in 471 s and three in 953 s next to a normal 3.4 fps window: the timer
  cannot tick while the presenter is inside the allocator. Allocate the record once in `start()`.
  The same callback also reset its timeout *after* present(), so the tick period was 16.7 ms plus
  the copy (~30 ms at 14 ms/frame); subtract the time already spent so SwapWait is paced at 60 Hz.

Patches `0404`, `0405`, `0406` were diffed against the post-0403 source that xnu run 45184841888
built and dry-run applied in sequence with `patch -p1`; the result is byte-identical to the edited
file. Nothing has been compiled, built, flashed or observed on the phone yet, and `avg_copy_us`
after 0404 is an expectation, not a measurement.

### Two images from xnu run 45342963879 (0394-0406)

xnu run `45342963879` (commit `9480e2d`) succeeded with `0404`-`0406` applied; the kernel image
carries `did not take the switch` and no longer carries `did not take the oscillator`, which is
0406's own string. Both images are `board=d21ap`, `iphone8=true`, `product_node=false`, 9,864-byte
ADT, no `sweetenv` (the client is what stalls the presents), and 16,672,784 bytes:

- `artifacts/j7-boot-45343760504/j7-xnu-boot.img` — sha256
  `5e0c9978ac0b6b7b3516daeeed9f49ed3e8e91d6cfa2db46c89aa91276bebb37`: `j7gpuclk=900 j7cpu=1586`.
  The CPU raise on the switch clock. Expected: `A5XELTE CPU: CPUCL0 … asked for 1586000`, then
  `on PLL_CON0=…, mux 1, div 0/0 -> 1586000 kHz`, `cpu_mhz=1586` in the perf windows, and a logo.
  If the switch never reports, the same boot logs `did not take the switch` and stays at 902 MHz.
- `artifacts/j7-boot-45343770522/j7-xnu-boot.img` — sha256
  `c8596ccc84a6215caf38cbae971af384f9812737fb91ebbe0b0a15109d07a86c`: `j7gpuclk=900 j7cpu=0`.
  Same kernel, CPU untouched: the fallback if the switch transition does not boot.

The cmdline in both payloads repeats the `sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334` tail
twice (the workflow appends it when `iphone8=true` and the dispatch string already had it); PE
takes the first match, so the value is the same and the string is 468 of 608 bytes.

What the log should settle, in this order: a logo at `j7cpu=1586`; `mux 1, div 0/0` and
`cpu_mhz=1586`; `avg_copy_us` below 14,000 with `copy split build_us` lower (`0404`); and no perf
window whose `elapsed_ms` is seconds per present, with `avg_swapwait_us` near 16 ms (`0405`).
Neither image is flashed or booted here, so all four are expectations.

### 2026-11-24 — the 900 MHz boot where "the GPU refused to work" (ad235df9)

The boot log from `ad235df9…` (`j7gpuclk=900 j7cpu=0`, the image that draws the logo) has no
GPU failure anywhere in it:

- `J7 G3D: passive GPU_ID=08300010 product=0830`, every feature register reads a plausible value,
  `cores on, AS0 up, page-table pool 16384 tables`.
- `A5XELTE CLK: G3D 900 MHz -> … CON0 a1570d01 -> a3840d01 (VCO 1800000 kHz)`, then
  `reads back a3840d01 -> 900000 kHz`. The PLL holds 900 the whole boot.
- The kernel client runs three rounds at that clock: `round 0 (good)`, `round 1 (fault)` — the
  deliberate unmapped-page test at `7ff00000`, answered by `faultstatus=7c2003c1` and
  `wait rc=-3` — `round 2 (good)`, the unowned-VA submit answered `e00002c2`, and
  `client selftest PASSED`.

The only line that says "refused" is `GPU_STATUS refused ret=e00002c2`, and it is a negative test,
not a failure: `A5XELTEGPU.cpp` asserts `refused == kIOReturnBadArgument` on purpose (selector 6
is not allowed to return `GPU_STATUS`), which is why the selftest passes on the next line. It is
in the 343 MHz boots as well.

What is true is that the GPU does no work in this boot: every perf window reports `submits=0`
while `cores on`, and there is not one `AGX` or Metal line in the log, so no userspace client ever
hands the G3D a job. The display is scaled by the CPU (`sweetfb_scale=1`), which is why the GPU
clock cannot move the frame rate either way — 343 and 900 measure the same.

Steady state in this boot is `frames=62 elapsed_ms=6162 fps=10.0 avg_copy_us=13741` with
`swap_waits=61 avg_swapwait_us=0`, i.e. 99 ms per presented frame against a 13.7 ms copy and a
30 Hz request. The cadence is 60 Hz timer × `fFlushTicks=2` for 30 Hz, re-armed with
`setTimeoutUS()` *after* the copy, so a present waits on two stretched ticks. That is the number
0404 and 0405 are meant to move; `a5fb_hz=60` would also drop the ×2, at the cost of another
cmdline variable.

The early `frames=1 elapsed_ms=5309` and `frames=3 elapsed_ms=418980` windows are not per-present
stalls: `fPerfWindowStart` is set in `start()`, so the first windows span boot with almost nothing
dirty. The multi-minute windows in the older 3.4 fps log are the same shape — they are boot-time
windows, not presents that blocked for minutes. The honest steady-state figures are the 10.0 fps
above and the 3.4 fps of `avg_copy_us=14025 frames=19 elapsed_ms=5550`.

### 2026-11-24 — putting the GPU back in front of the render server

The GPU on this port is only reachable through code we write: iOS's own renderer is Metal, the
G3D is Midland/Midgard (product 0830), and there is no Metal driver for it, so `sweetgl.dylib`
(Mesa's Panfrost on top of `J7MaliUserClient`) is the GPU path. It is not vapour: the 0401 boot
showed `sweet_hw: Panfrost screen created`, then 12 completed submits
(`J7 G3D: wait slot=1 rc=0 after 40 us`, `slot=0 … 960 us`, `10 us`, `20 us`, `100 us`, every one
`mmu_irq=00000000`, no fault line), and then the presents stopped - `frames=3 elapsed_ms=371147`
and not one `SWEET SURF` after `SpringBoard create id 4`. No crash, no panic, so the render server
is wedged, not dead. That is the one open bug between "the GPU does work" and "the GPU draws the
UI".

The shim and the kernel agree on the protocol (`selectors 0/1/2/3/5/20`), the clock is at 900 MHz
and reads back, and the CPU copy fix and the timer fix are in the same kernel, so the next step is
one boot that separates the two candidates:

- `artifacts/j7-boot-45386406511/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `a2e8a3350e7070aa59e531388a854486b1542d9e33a8afa0941c3bf686f09893`: the current kernel
  (0404-0406) with `sweetenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib,SWEET_TRACE=0`.
  The GPU really runs here. If it wedges the presents again, the last `J7 G3D:` line before the
  silence is the answer, and `submits=` in the FB windows should finally be non-zero.
- `artifacts/j7-boot-45386421933/j7-xnu-boot.img` — 16,672,784 bytes, sha256
  `b5a775fde0a462b6511db4ce320452b5d65f5b53218aff191f204c80eb1c1a6a`: identical cmdline plus
  `SWEET_GPU=0`, so the library loads and the EAGL bridge runs with softpipe. If this one reaches
  the lock screen, the bridge is innocent and Panfrost's BO/submit path is the wedge; if it stops
  in the same place, the bridge is the wedge.

Both cmdlines are single-tail (480 and 492 bytes of the 608-byte field), `j7gpuclk=900 j7cpu=0`,
no `j7cpu` raise, so the CPU-side risk of the earlier black boot is out of the picture. The library
has to be on the root: `python tools/j7-push-lib.py sweetgl.dylib sweetgl-extents.txt` over
`/usr/lib/sweetgl.dylib` (the root image reserves that block), otherwise `SWEET ENV` will say the
insert failed.

WHAT IS NOT CLAIMED: that the UI is GPU-rendered. Nothing here accelerates SpringBoard's own Metal
output; the GPU work is the GL bridge's, and until the wedge is gone it does not survive the second
logo. The only panel path that exists today is the CPU copy this tree does at 13.7 ms a frame.

## 2026-11-24 - patch 0407: the GPU submit path can no longer go quiet

Patch `0407-j7-never-refuse-a-gpu-submit-the-compositor-needs.patch` changes only the user-client end
of the Panfrost bridge. The GPU-on boot (`ad235df9...`, `j7gpuclk=900`, 900 MHz read back, 12 submits
all `rc=0`) stopped drawing the moment a chain was refused, and the three ways a refusal can become
permanent are all removed:

- in-flight is a bit per job slot (`inflightMask`) instead of one global flag, so a chain on slot 1 no
  longer refuses slot 0; `j7m_wait` covers every slot with a chain, and a refused submit drains that
  slot for up to 5 ms and retries once;
- a `JS_COMMAND_NEXT` START the job manager never took is cleared and retried instead of refusing
  that slot for the rest of the session;
- a failed `j7m_recover()` no longer sets `gJ7MServing = false` (which returned `kIOReturnNotReady` to
  every later submit); the next submit retries the reset, core power and AS0 program.

New log lines to look for, in order: `AS0/MMU reprogrammed for a client submit` (only if the MMU had
to be retried), `submit refused after draining slot` (only if a slot is still busy after the drain),
`recovery failed; the next submit retries it` (only after four bad chains or an MMU fault). A healthy
session keeps printing `wait slot=N rc=0` and nothing else.

Not claimed: that the render server's composition left the CPU. The GPU path is still Mesa Panfrost
through `sweetgl.dylib`; this patch keeps the bridge answering so that path can keep running.

### The two images built from 0407 (kernel run 45396931948)

Both are 16,672,784 bytes, one boot-args tail, `sweetenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib,SWEET_TRACE=0`, `j7gpuclk=900`, `j7gpu=7`, new `a5fb_hz=60` (present on every 60 Hz tick instead of every second one).

| artifact | j7cpu | sha256 |
| --- | --- | --- |
| `artifacts/j7-boot-45398506463/j7-xnu-boot.img` | 1586 | `52160cb4a789a55081892b0f8a4f369654d5613a98e48ef2d393761024784654` |
| `artifacts/j7-boot-45398524028/j7-xnu-boot.img` | 0 | `67f41d0947f0df46b9565e4a76f535192187291559dabe008941c81acfcd6886` |

The three 0407 format strings are in the kernel image (`submit refused after draining slot`,
`recovery failed; the next submit retries it`, `AS0/MMU reprogrammed for a client submit`), so the
patch is compiled in; nothing about it is device-verified yet.

Both still need `sweetgl.dylib` pushed to `/usr/lib/sweetgl.dylib` on the device
(`python tools/j7-push-lib.py sweetgl.dylib sweetgl-extents.txt`).

## 2026-11-24 - the 900 MHz boot log: what actually costs the frame

The log from the 0407 kernel at `j7cpu=0` (the image that boots) is the first one with the GPU
submitting and the panel presenting at the same time, and it says the panel copy is not the
bottleneck people thought it was, and where it really goes:

- `cpu_mhz=900` in every perf window. That number is measured, not read from a register
  (`j7m_cpu_mhz()` times an add chain against `mach_absolute_time`), so both clusters really are
  at the 900 MHz the bootloader leaves them on, against a rated 1586.
- `copy split build_us=40381 src_us=13686 store_us=330` over seven frames: 5.8 ms a frame
  **building** the 1920 panel rows from the column-index gather, 2.0 ms reading the client's row
  out of its surface, and 0.05 ms storing. The old note about "34 ms of stores into
  write-combined memory" no longer applies to this path: with the double buffer the destination
  is cacheable and the cost is entirely the single-core build.
- `avg_copy_us=10282 max_copy_us=17170`. The copy runs on the vsync timer's own thread, and the
  timer is what paces `SwapWait`, so a 10-17 ms copy sits directly in the frame interval the
  render server is waiting on.
- The GPU is working: `submits=132` and `wrap=39` in a 5.4 s window, every `wait slot=N rc=0`.
  Nothing in that window shows a refused submit. The GPU is not the thing that is slow here;
  it is waiting for the same 1.5 fps the rest of the system is.
- `frames=7 elapsed_ms=5414 fps=1.3` is a frame rate, not a copy rate: seven presents in five
  seconds is the UI asking for seven frames, so the copy is 4-5% of wall time at idle. It
  becomes the limiting cost exactly when the UI is moving, which is when the user sees it.

### Two bugs the log exposed

1. The copy is single-core with seven cores idle.
2. 0404 wrote the scaled row straight into the back buffer but kept the duplicate-row skip from
   the single-buffer path. 1334 logical rows into 1920 panel rows means 586 panel rows per frame
   were never written at all, so the back buffer kept presenting what it held two frames earlier
   in those rows - two-frame-old horizontal bands, most obvious while scrolling.

## 2026-11-24 - patch 0408: one present across four cores

`0408-j7-copy-the-panel-across-every-core.patch` splits the panel range into bands, one per core,
with helper threads sleeping on a generation counter; band 0 is the vsync timer's own and it
returns when the last band finishes. Each band gets its own staged source row (`srcrow[]` was one
static, so two threads would have trampled each other) and copies the duplicate rows from the row
it just wrote, which fixes both bugs above at once. `j7fb_bands=<n>` picks the band count (default
4, `1` keeps the old single-core path).

Expected in the next log: `avg_copy_us` well under 10 ms with `build_us` down with it. Not
claimed: that this raises the frame rate on its own - it shortens the frame interval the render
server waits on, and how much of the 1.3 fps that explains is what the next log measures.

## 2026-11-24 - patch 0409: the CPU step now leaves a corpse to look at

`j7cpu=1586` has stopped the phone before the logo three times (0395, 0396, 0406) and every one
of those boots left no log at all, because the retune ran inside `AppleCLCD::start`, before the
logo and before the kernel log reaches the persistent log. `0409-j7-ask-for-the-cpu-step-after-the-first-frame-window.patch`
runs the same retune from the first perf window instead - about five seconds in, display up, log
already flowing - so the last line in the log names the step that stopped the phone: the switch
mux, the PLL lock, or the dividers. `j7m_cpu_mhz_reset()` is added so the perf line reports the
rate the cores ended up at instead of the cached boot rate.

### The two images built from 0408 + 0409 (kernel run 45435896253)

Both 16,672,784 bytes, one boot-args tail, `j7gpuclk=900 j7gpu=7 j7fb_flip=1 a5fb_hz=60`,
`sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334`, `sweetenv=backboardd:DYLD_INSERT_LIBRARIES=/usr/lib/sweetgl.dylib,SWEET_TRACE=0`.
The three new format strings are in the kernel image (`panel copy across %u cores`, `retuning both
clusters to %u kHz now`, `will be asked for after the first frame window`), so both patches are
compiled in.

| artifact | j7cpu | sha256 |
| --- | --- | --- |
| `artifacts/j7-boot-45439583818/j7-xnu-boot.img` | 0 | `c0922c6902bd027866d6cb9acebcfcbb6b2f0654fa676de6fcfdc96d8b7ddeb1` |
| `artifacts/j7-boot-45439609732/j7-xnu-boot.img` | 1248 | `a219a292ade3f2c5394c5adfa6491250d0d77cf19d93e046e28f241d7362d7bc` |

Flash the `j7cpu=0` one first: it is the same CPU behaviour as the image that boots today, with the
parallel panel copy and the duplicate-row fix. What the next log has to show:

- `A5XELTE FB: panel copy across 4 cores` near the start (or `on this core only` if the helper
  threads could not be started, which is the old behaviour).
- `avg_copy_us` well below the 10-16 ms of the 900 MHz boot, with `build_us` down with it.
- `submits=` still climbing and `wait slot=N rc=0` continuing: the GPU path must not regress.

`j7cpu=1248` is the CPU experiment, and it is the same kernel: 1248 MHz is M 192 / P 4 / S 0, an
exact step of this PLL, 39% above the 900 MHz both clusters boot at and a much smaller move than
the 1586 that stopped three boots. The retune now runs about five seconds in, after the first perf
window, so if it stops the phone the persistent log still names the step it died in
(`retuning both clusters to 1248 kHz now`, then the per-cluster `PLL_CON0=... asked for 1248`, then
`did not take the switch` / `PLL never locked` / `dividers a/b -> c/d`). If it boots, the next perf
line's `cpu_mhz=` shows 1248 where it used to show 900, because `j7m_cpu_mhz_reset()` drops the
cached measurement after the retune.

## 2026-12-10 — the Arcturus engine cannot drive this GPU

The repository asked about is `graphics/arcturus` in `oosexgang/hakios-xnu-kernel` (branch
`common`, MIT). It is a Metal-level engine that writes **Adreno** command streams, and this phone
has a **Mali** GPU. The evidence is in the files themselves:

- `src/iokit_transport.cpp` opens the kernel service `HakiosGPU` and says it is "the same as
  hakios's tools/mesa/hakios-drm/hakios.drm.c does for freedreno".
- `src/compiler.cpp` is `air_to_nir()` followed by `ir3_get_compiler_options()`, and it refuses
  with `ir3 has no compiler for chip 0x06030500`. `arcturus_engine_open()` accepts only that chip
  id, which is an Adreno 6xx/7xx row.
- `NOTICE` names its sources: `src/freedreno/registers/adreno/*.xml`, `freedreno_pm4.h`,
  `freedreno_devices.py` and `computerator/a6xx.cc`. Its README describes PM4 packets, UBWC and
  `fdl6_layout`.

The G3D in this phone is a Mali-T830 (product `0830`, Midgard). Midgard is programmed with MFBD
job descriptors and its own instruction set, not with PM4, not through ir3, and it has no UBWC.
The port reaches it today through Mesa **Panfrost** over the kernel's `J7MaliUserClient`
(`sweetgl.dylib`, `tools/sweetgl-mali/`). So no file of Arcturus can run on this hardware, and its
register numbers cannot be transplanted.

The one hardware-neutral part is the front end (`air_to_nir`), but its output is only worth
something with an adopter on the other side; Panfrost already owns NIR-to-Midgard, and this port
has no Metal entry point to hand shaders to. It is not a shortcut to a faster UI.

**What Arcturus does confirm is the shape of what this port is missing.** It draws into the
compositor's own buffer (`arcturus_engine_texture_new_iosurface`) instead of reading a finished
frame back. Our tree marks the same hole "not ported": `hakios_gl_surface_texture()` in
`tools/sweetgl-mali/eagl/gl_sweet.c` returns 0, so `eagl.c` fills and reads back every IOSurface
with OpenGL ES calls, and the kernel then scales that result into the panel. That readback plus
the present copy (`avg_copy_us` 10-17 ms) is where the frame time goes; it is not the GPU's own
drawing, which the 0407 log showed completing (`submits=132`, every `wait slot=N rc=0`).

Next change, not started: make an IOSurface's memory a Panfrost texture and render target (one
entry point added by `patch-osmesa.py`, plus a BO made from IOSurface memory in
`sweet_drm_mali.c`), so CoreAnimation's frames stay on the GPU and the panel path has nothing
left to copy. Nothing of it is written, built or flashed, and no frame rate is claimed here.

Still unflashed: `artifacts/j7-boot-45439583818/j7-xnu-boot.img` (0408 + 0409, `j7cpu=0`) and
`artifacts/j7-boot-45439609732/j7-xnu-boot.img` (`j7cpu=1248`). Their expected log lines are in
the sections above.

## 2026-12-11 — CoreAnimation draws into its own surface (no readback)

The EAGL layer already had the whole zero-copy design and asked for it: `hakios_gl_surface_texture()`
in `eagl.c` (both `surface_shared()`, a surface that is shown, and `surface_mirrored()`, the mirror a
frame is blitted into by the GPU at the frame's end). What it got back was "not done"
(`gl_sweet.c: return 0`), so every frame was read back with the CPU and written into the surface, and
the kernel copied that into the panel. That function is now written, on Panfrost:

- `tools/sweetgl-mali/sweet_drm_mali.c` — an IOSurface's memory becomes a buffer object the way every
  BO does: selector 0 maps it into the GPU, and the next allocation takes that mapping instead of
  fresh memory (`sweet_drm_surface_reserve`/`_gva`/`_taken`/`_drop`). A surfaced BO is never
  `munmap`ed, and it is left out of the "GPU only" cache policy, because the display reads it.
- `tools/sweetgl-mali/patch-mesa.py` — appends `panfrost_resource_from_sweet_memory()` to
  `pan_resource.c` (a linear texture of the surface's pitch over that BO; this is
  `panfrost_resource_from_handle()` without the dma-buf import) and
  `sweet_st_bind_surface_texture()` to `st_cb_eglimage.c` (points the bound `GL_TEXTURE_2D` at it, the
  same steps `st_bind_egl_image()` takes for an EGL image). The BO cache is evicted first, or the
  allocation would come back from it instead of the surface; the result is checked and thrown away if
  it is not the surface's memory.
- `tools/sweetgl-mali/sweet_surface.c` — the glue (`OSMesaSweetSurfaceTexture()`), compiled into
  libOSMesa by `patch-osmesa.py`.
- `tools/sweetgl-mali/eagl/{eagl.c,gl_sweet.c,hakios.gl.h}` — the surface's base, size and pitch are
  handed over, and the mirror texture gets storage first (`glTexImage2D`), because only a texture
  that has storage can be made to be the surface's memory.
- `sweet_hw.c` — `sweet_hw_screen()`, so the glue can tell Panfrost from softpipe.

Every step can refuse, and refusal is the old path: softpipe, a surface the GPU cannot address, a
pitch Panfrost will not take, a texture with no storage. Then eagl.c copies as before.

### Builds

- **Library:** `mesa-build` run `48681036390` (branch `j7main`, head `c82fd62`) **succeeded** on the
  first retry: the first run (`48679964231`) stopped on six `-Wmissing-prototypes` errors and nothing
  else. Artifact `sweetgl-gpu-dylib`: `artifacts/sweetgl-48681036390/sweetgl.dylib`, 67,108,864 bytes
  (the padded 64 MiB block), sha256 `8afd027772b6658bd9e5ee4cd8a02057788e4b0864afd66681cde8a8cf304c63`.
  The four new symbols are in it (`_OSMesaSweetSurfaceTexture`, `_sweet_st_bind_surface_texture`,
  `_panfrost_resource_from_sweet_memory`, `_sweet_drm_surface_reserve`).
- **Kernel:** unchanged. The image is built from the same run as 0408/0409 (`45435896253`), because
  the whole change is in the library. `j7-boot` run `48680211631`, branch `j7main`:
  `artifacts/j7-boot-48680211631/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `9a16611366ff7dacd37fee634e22a51f2a8e33545b7fa90b54c0d252aa69caac`. Same boot args as
  `45439583818`, byte for byte (`j7cpu=0`, `j7gpuclk=900`, `a5fb_hz=60`, `sweetenv=…sweetgl.dylib`),
  and the kernel payload is identical except a 64-byte trailer at the end of `embedded-kernel.Image`;
  `panel copy across %u cores` and `retuning both clusters` are both in it.

### How to try it, and what to read

1. `python tools/j7-push-lib.py sweetgl.dylib sweetgl-extents.txt` with
   `artifacts/sweetgl-48681036390/sweetgl.dylib` — the zero-copy path is in the library, not the
   boot image.
2. Flash `artifacts/j7-boot-48680211631/j7-xnu-boot.img` to BOOT only.
3. In the log: `sweet_drm: IOSurface <n> KiB as a BO at <gva>` means the surface's memory is the
   texture's and the CPU readback is gone. `sweet_drm: the surface was not taken by a BO (cache hit);
   copying as before` means the old path, and the `avg_copy_us` in the `A5XELTE FB` windows stays
   where it was. `sweet_hw: Panfrost screen created` must still be there.
4. `glblit=0` in the cmdline is not needed: the mirror path is the default, and it is the one that
   avoids the missing-content frames recorded at `blit_targets` in eagl.c.

NOT CLAIMED: that anything here works on the phone. It compiles and links on the runner; it has not
been run, flashed or measured. The GPU still does not render the system UI — this removes the CPU
readback between the GL bridge and the surface, and that is all.

## 2026-12-11 — the GPU is the renderer, the CPU copy is the emergency path

The zero-copy entry point above is now unconditional on the library's side: every IOSurface that
CoreAnimation hands over is offered to the GPU first (its own memory as the texture, or a mirror
texture the GPU blits the frame into at the frame's end). A surface only goes to the CPU when the
GPU cannot take it, and the library now says which ones, why, and what the split is, instead of
leaving that to guesswork:

- `tools/sweetgl-mali/eagl/eagl.c` tracks `gpu_surfaces` (shared + mirrored) and `cpu_surfaces`
  (the copies `surface_to_texture()` makes). Every 64th frame it writes
  `hakios-gl: frame N: X IOSurface textures drawn on the GPU (P%), Y copied by the CPU`, and the
  exit `summary()` line repeats it.
- The first 24 fallbacks are named with the reason
  (`hakios-gl: surface N (texture T, W x H) goes to the CPU: the GPU did not take its memory` /
  `it is drawn upside down` / `its pixels are opacity first` / `its size is not the texture's`).
  `glgpu=0` in the boot arguments silences the per-surface lines; the counters stay.
- No boot argument change is needed: the report is on by default.

What is still CPU and is *not* changed here: the kernel's `present()` scales the 750x1334 canvas
into the 1080x1920 panel with `scaledCopy()` (`avg_copy_us`, 10-17 ms in the 0407 log). That is the
panel scan-out copy, not the compositor's drawing; making it a GPU job needs the panel memory in
the GPU's address space and a kernel-side submit, which is a separate change.

### Builds

- `mesa-build` run `48692736248` (branch `j7main`, head `bf09b98`) **succeeded**.
  `artifacts/sweetgl-48692736248/sweetgl.dylib`, 67,108,864 bytes, sha256
  `e8310e3fb0699eb6887dc73a7e4c0f076bdb7bf71a227afef1668557a16ace0b`. It carries
  `_OSMesaSweetSurfaceTexture` and the report strings (`drawn on the GPU`, `goes to the CPU`,
  `did not take its memory`).
- Kernel unchanged, so the boot image is still `artifacts/j7-boot-48680211631/j7-xnu-boot.img`
  (sha256 `9a16611366ff7dacd37fee634e22a51f2a8e33545b7fa90b54c0d252aa69caac`). Push the new dylib
  with `python tools/j7-push-lib.py sweetgl.dylib sweetgl-extents.txt`; flash BOOT only if the
  phone is not already on that image.
- To read: `hakios-gl: frame 64: …` tells the split; a low percentage plus the named reasons says
  which surface class still needs the CPU, and the `sweet_drm: IOSurface … as a BO` line says
  whether the GPU took the surface's memory at all.

NOT CLAIMED: any runtime result. Nothing was flashed or run; the dylib compiles and links on the
runner, and the percentages this section describes exist only as code until a device log shows them.

## 2026-12-11 — the panel present runs on the GPU (patch 0410, dylib pending)

The compositor now scales the display's canvas into the panel's own memory on the GPU, and the
kernel's CPU copy stands down while that is fresh. Everything here is code plus a build request;
nothing has been flashed or run.

### Kernel (`xnu/patches/0410-j7-present-the-panel-on-the-gpu.patch`, on top of 0409)

- `A5XELTEGPU.cpp`, new selector 21: map the panel's physical memory (`A5XELTE_FB_PA`, 4320 x 1920,
  8.3 MB, 2025 pages) into AS0 once, as a BO in the driver's own table, and answer
  (gpu va, stride, width, height). Log: `J7 G3D: panel 1080x1920 stride 4320 is a BO at gva=…`.
- Selector 22: the compositor says the GPU has just written the panel. Log every 256th call:
  `J7 G3D: GPU panel present 256 (the CPU copy is idle)`.
- `a5x_panel_gpu_ready()`: true only while the last GPU panel write is younger than 250 ms.
- `SweetFramebuffer.cpp`, `scaledCopy()`: returns at once while `a5x_panel_gpu_ready()`. That is the
  whole change to the framebuffer, so the CPU path (0404/0408 row build and bands) is untouched and
  is still what runs before the compositor starts, after it stops, and on any frame it did not
  present.
- The panel is the buffer the DECON scans only with **`j7fb_flip=0`**: with the flip on, present()
  paints kernel back buffers and a GPU write to `A5XELTE_FB_PA` would never be shown. The next boot
  image therefore drops `j7fb_flip=1` and takes the tearing the GPU path implies instead.
- Boot: the GPU client selftest (three jobs: map, submit, wait, fault, recover) no longer runs on
  every boot. `j7gpuselftest=1` asks for it again; the default start logs
  `J7 G3D: client selftest skipped (j7gpuselftest=1 runs it)`.

### Dylib (`tools/sweetgl-mali`)

- `sweet_drm_mali.c`: `sweet_drm_panel_open` (selector 21), `sweet_drm_panel_reserve` (that GPU VA
  as the next BO allocation's memory, `sweet_drm_surface_reserve` without an IOSurface), and
  `sweet_drm_panel_present` (selector 22).
- `sweet_surface.c`: `OSMesaSweetPanelTexture(gva, pitch, w, h)` — the same linear Panfrost texture
  and `st_cb_eglimage` binding the IOSurface path uses, over the panel's mapping.
- `gl_sweet.c`: `hakios_gl_panel_begin` finds the panel (selector 21) and the display's canvas
  (IOMobileFramebuffer selector 3, size from selector 8), makes the panel texture; and
  `hakios_gl_panel_present` blits the frame's canvas texture into it, scaled and flipped, and tells
  the kernel (selector 22).
- `eagl.c`: on the first frame, `hakios_gl_panel_begin`; per frame, the canvas image only
  (`IOSurfaceGetID(image->surface) == panel_surface`) is blitted to the panel. Log lines:
  `hakios-gl: the panel present runs on the GPU: canvas surface N into the 1080x1920 panel` or
  `hakios-gl: the panel present stays on the CPU (no panel mapping or no canvas)`, and
  `hakios-gl: N of M frames put on the panel by the GPU` every 64 frames.

### What to look for in the next log

1. `J7 G3D: panel 1080x1920 stride 4320 is a BO at gva=…` — the kernel mapped the panel; without it
   nothing else can happen.
2. `hakios-gl: the panel present runs on the GPU` — the compositor took the panel; otherwise the
   line names the missing half (panel mapping, or the canvas surface).
3. `J7 G3D: GPU panel present 256` and `A5XELTE FB: … avg_copy_us=` near zero — the CPU copy is
   idle while the UI is used. A large `avg_copy_us` with those lines present means the freshness
   window (250 ms) is being missed, not that the copy was refused.
4. `hakios-gl: N of M frames put on the panel by the GPU` — if N is far below M, the canvas surface
   is not the one being drawn into and the CPU copy is presenting.

NOT CLAIMED: no build has been run yet for this change, nothing was flashed, and no frame rate,
boot time or visual result was observed. Tearing on the panel is expected with the flip off and has
not been looked at.

### Builds

- Kernel `xnu` run `48702271285` (branch `j7main`, head `2a84020`) **succeeded** with 0410.
- Boot image `j7-boot` run `48704335603` (kernel run above, board d21ap, iphone8=true)
  **succeeded**: `artifacts/j7-boot-48704335603/j7-xnu-boot.img`, 16,672,784 bytes, sha256
  `38f8f3e890f5823b20facc801a276da22f6af603b3d6ad863fa3a8ce934afdd2`. Its boot arguments are the
  previous set with `j7fb_flip=0` (and the workflow's `sweetfb_scale=1 sweetfb_lw=750
  sweetfb_lh=1334`), and it carries the 0410 strings (`panel %ux%u stride`, `GPU panel present`,
  `client selftest skipped`).
- Dylib `mesa-build` run `48702268817` (head `2a84020`) **succeeded**:
  `artifacts/sweetgl-48702268817/sweetgl.dylib`, 67,108,864 bytes, sha256
  `81e1700a96162d28e1816e6f301bd2a2c9ba23b731fc164e1561c7eed121006e`; it carries
  `OSMesaSweetPanelTexture`, `the panel present runs on the GPU` and `put on the panel by the GPU`.
- Two earlier runs failed on the code and were fixed: `48700745940` (`IOSurface/IOSurface.h` is not
  in the SDK; the bridge uses `IOSurfaceRef.h`) and `48700748652` (`extern "C"` cannot appear in a
  C++ block scope, so the declaration moved to file scope in SweetFramebuffer.cpp).

To try it: push the dylib with `python tools/j7-push-lib.py sweetgl.dylib sweetgl-extents.txt`
and flash `j7-xnu-boot.img` to BOOT only. The first log lines that matter are
`J7 G3D: panel 1080x1920 stride 4320 is a BO at gva=`, `hakios-gl: the panel present runs on the
GPU` and `A5XELTE FB: … avg_copy_us=`.

NOT CLAIMED: the phone has not been flashed or booted with either build. Frame rate, tearing,
average copy time and boot time are unmeasured; the GPU panel present is unproven until a device
log shows those lines.

## 2026-12-11 — the first 0410 boot panicked; the panel map is off until a log names the cause

**Device result:** the boot image from run `48704335603` (patch 0410, `j7fb_flip=0`) panics on the
phone. The screen shows:

```
panic(cpu 2 caller 0xfffffff0073c5318): vm_page_insert_internal:
(page=0xfffffff039c8b990,obj=0xfffffff040e0f000,off=0x3e9000,size=0x3e9000)
Inserted at offset past object bounds @vm_resident.c:1809
handshake structure not initialized
```

- `off == size == 0x3e9000` (1001 pages, 4,100,096 bytes): a page is put into an internal VM object
  exactly one page past its end. The second line is the coredump path failing (same as the
  2026-11-12 panic), not a second fault.
- **This driver does not insert VM pages.** `j7m_panel_map()` writes Mali page-table entries in its
  own IOBufferMemoryDescriptor pool; selector 21, selector 22 and `a5x_panel_gpu_ready()` touch no VM
  object. So the page insert is in someone else's mapping, and the log is what would say whose.
- A guess, not evidence: 0x3e9000 is exactly `round_page(3072 * 1334)`, the shape of a 750-wide
  canvas IOSurface padded to a 3072-byte row; the compositor side (`hakios_gl_panel_begin`,
  `sweet_drm_panel_reserve`) is the new code that hands such surfaces to the GPU.
- The image differs from the last booting one (0407) in three ways that shipped together - 0408
  (banded copy, inert while `j7fb_flip=0`), 0409 (CPU retune deferral, inert with `j7cpu=0`) and
  0410 (this change) - so the panic cannot be pinned to one of them from the picture alone.

**Change now:** selector 21 is behind `j7panelgpu=1` and is off by default
(`J7 G3D: panel map off (j7panelgpu=1 asks for it)`), so a boot without the argument runs the CPU
copy exactly as before 0410, and the dylib's panel path cannot start (`sweet_drm_panel_open` fails,
`hakios-gl: the panel present stays on the CPU`). The next boot image also returns to
`j7fb_flip=1`, which is what the phone booted with before.

**What the next log must show:** the last `A5XELTE FB` / `hakios-gl` / `J7 G3D` line before the
panic, and whether the panic survives with the panel map off. If it does, 0410 is not the cause and
0408/0409 or something older is; if it does not, `j7panelgpu=1` reproduces it on demand.

NOT CLAIMED: that the panic is caused by 0410, that the gate fixes it, or any runtime result. No
build, flash or boot of this change has happened yet.

**Build:** kernel `xnu` run `48792058109` (head `48518bc`) **succeeded** with the gate; boot image
`j7-boot` run `48793767918` (kernel run above, board d21ap, iphone8=true) **succeeded**:
`artifacts/j7-boot-48793767918/j7-xnu-boot.img`, 16,672,784 bytes, sha256
`e1e7801837bd69a2974e70b7c847cdc46152abd70ddfb147186fcfde80dd5d89`. Its cmdline is the 0410 one
with `j7fb_flip=1` and no `j7panelgpu`; the kernel carries `j7panelgpu`, `panel map off`, `GPU panel
present` and `client selftest skipped`. (The first dispatch, run `48789306539`, was cancelled by the
service before it ran - no log, no failure of the code - and was re-dispatched.)

NOT CLAIMED: the phone has not been flashed or booted with this image. Whether the panic is gone,
what the last log line before it is, and whether `J7 G3D: panel map off` appears are unobserved.

## 2026-12-11 — root cause of the 0x3e9000 panic found; GPU panel path re-enabled

**Cause (code, not device):** `tools/sweetgl-mali/sweet_drm_mali.c` rounded every surface's size
up to `GPU_PAGE` (16 KiB) before asking the kernel to map it (`sweet_drm_surface_reserve`,
selector 0). A canvas IOSurface is `round_page(3072 * 1334)` = 0x3e9000 bytes (1001 pages), which is
not a multiple of 16 KiB, so the mapped length grew to the next 16 KiB boundary (0x3ec000) and the
kernel's `IOMemoryDescriptor::withAddressRange` wired three pages past the IOSurface's object; the
first of them hit `vm_page_insert_internal` with `off == size == 0x3e9000` and panicked. The panel
path itself (`sweet_drm_panel_reserve`) already used the exact size, so it was not the trigger.

**Fix:** `GPU_PAGE` is now 4 KiB (`J7M_PAGE`), matching the kernel's page size and the IOSurface's
page alignment, so no surface is rounded past its own allocation and the reservation still matches
the allocation's size.

**Kernel:** patch 0410 no longer gates selector 21 behind `j7panelgpu`; `j7m_panel_map()` runs on
every boot, and the CPU copy stays as the fallback (`a5x_panel_gpu_ready()`). Rebuild + boot image
needed with `j7fb_flip=0` and no `j7panelgpu` arg.

NOT CLAIMED: the phone has not been flashed or booted with this; the fix is reasoned from the
size match, not from a device log, and frame rate / boot time remain unmeasured.

**Build (this change):** kernel `xnu` run `48804008722` (head `4879657`) **succeeded**; boot image
`j7-boot` run `48807116818` (board d21ap, iphone8=true) **succeeded**:
`artifacts/j7-boot-48807116818/j7-xnu-boot.img`, 16,672,784 bytes, sha256
`4399b18b99df1fe79bb814a8a57a318c003b7a0381425dd82b0057a1cf9c9bd8`. Its cmdline carries
`j7fb_flip=0` and no `j7panelgpu` (panel map on by default); `sweetfb_scale=1 sweetfb_lw=750
sweetfb_lh=1334`. The dylib rebuild (`mesa-build`) is dispatched and still running; push the
resulting `sweetgl.dylib` with `python tools/j7-push-lib.py` once it finishes.

NOT CLAIMED: the phone has not been flashed or booted with this image, and the dylib is not
built yet. Frame rate, boot time and whether the panic is gone remain unmeasured.

## 2026-12-14 — Metal driver brought in from viva-gpu, with a J7 back-end and the accelerator service

**What changed (code, not device).** The OpenGL bridge could only ever reach the last copy: CoreAnimation
still composites on the CPU because Metal of iOS 16 finds no GPU. `tools/sweetmtl/` now carries the Metal
driver from [viva-gpu](https://github.com/Nik300/viva-gpu) (GPL-3.0, see `tools/sweetmtl/NOTICE.md`): the
Metal plug-in classes (`driver/metal/`), the Gallium back-end and AIR -> NIR translator (`driver/vmg*.c`),
Mesa 26.2's Panfrost for iOS with the six XNU patches (`mesa/`), and the `uapi`/`libdrm-xnu` contract.

The vendored driver expects Viva's kernel service; this phone has `A5XELTEGPU`. New in this port:

- `tools/sweetmtl/vgpu/vgpu_j7.c` — a vgpu back-end that turns each selector into the DRM call
  `tools/sweetgl-mali/sweet_drm_mali.c` already implements on the J7 client (`j7gpu=7`).  BOs, submits and
  fences are the same ones the OpenGL path uses; an IOSurface becomes a BO by mapping its own pages
  (`sweet_drm_surface_reserve`) and taking that mapping as the next allocation.  No kernel UAPI change.
- `tools/sweetmtl/j7_drm_xnu.c` — `drmMap`/`drmUnmap` and the fence snapshots the driver calls, over the
  same DRM layer (Viva's `xf86drm_xnu.c` cannot be linked with `sweet_drm_mali.c`: both define `drmIoctl`
  and the `drmSyncobj*` calls).
- `xnu/patches/0411-j7-publish-the-metal-accelerator.patch` — defines `IOAcceleratorES` (an `IOService`
  subclass, as viva-gpu's kernel patch does on the same XNU generation), derives `A5XELTEGPU` from it, and
  when the job manager serves user clients sets `MetalPluginName = SweetMTLDriver` and
  `MetalPluginClassName = VMDevice`.  The client, the BOs, the page tables and the CPU copy are untouched.
- `.github/workflows/sweetmtl-build.yml` — macOS runner: Mesa host tools, Mesa 26.2 Panfrost for iOS,
  `SweetMTLDriver.bundle`.

Midgard, not Valhall: the vendored AIR -> ISA compiler targets Valhall v9 only, so every shader on the
T830 takes AIR -> NIR -> Panfrost Midgard (the path viva-gpu documents as complete).  The Metal feature
profile is Apple3.

NOT CLAIMED: nothing here is built yet, the bundle is not on the phone, Metal does not run, and no frame
rate is measured.  The bundle also cannot work until it is installed in /System/Library/Extensions and the
phone boots the 0411 kernel with `j7gpu=7`.

**Build (this change):** kernel `xnu` run `49198342879` (head `1b74ce4`) **succeeded**: the image carries
`IOAcceleratorES`, `MetalPluginName`, `SweetMTLDriver` and `VMDevice`.  Metal driver `sweetmtl-build` run
`49202337399` (head `b4f491d`) **succeeded**: `artifacts/sweetmtl-49202337399/dist/SweetMTLDriver.bundle`
(`SweetMTLDriver` 14,930,992 bytes; `Info.plist` names `VMDevice`; Mesa 26.2 Panfrost for iOS, 61 archives).
Boot image `j7-boot` run `49203041753` (kernel run above, board d21ap) **succeeded**:
`artifacts/j7-boot-49203041753/j7-xnu-boot.img`, 16,676,880 bytes, sha256
`28de6a304fee4103ac9348846433d61a32d850b411811d47bb7629f86b06a5b5`; its cmdline is the previous one
(`j7gpu=7`, `j7fb_flip=0`, `j7cpu=0`, sweetgl insert into backboardd).

**To try it on the phone:** boot TWRP, then
`python tools/j7-install-bundle.py artifacts/sweetmtl-49202337399/dist/SweetMTLDriver.bundle` (mounts the
HFS+ root in USERDATA read-write, copies the bundle to `/System/Library/Extensions`, unmounts), flash
`artifacts/j7-boot-49203041753/j7-xnu-boot.img` to BOOT only, and boot.  The log must show
`J7 G3D: serving user clients`, then from Metal `vmg: device ready: Mali-T830 (panfrost)` and, in
backboardd, the driver's command buffers instead of the CPU compositor.

NOT CLAIMED: the bundle has not been installed, the kernel image has not been flashed, Metal has not
loaded the plug-in, and no frame rate is measured.  The Midgard shader path (AIR -> NIR -> Panfrost) and
IOSurface import through the surface fds are unexercised on the device; the first boot may well fail in
the driver, and the log from it is what decides the next fix.

## 2026-12-14 — the Metal bundle install meets TWRP's missing hfsplus driver

**The installer reached the phone and stopped at the mount.** On the Windows PC,
`python tools/j7-install-bundle.py artifacts/sweetmtl-49202337399/dist/SweetMTLDriver.bundle` found adb
(after the script learned to search for `adb.exe` and to read the state column, since the old
`'device' in adb devices` test always passed on the header line), reported
`device = … (recovery)` and `USERDATA = /dev/block/mmcblk0p25`, then `mount -t hfsplus -o rw` exited 1
with no further text.  Nothing was written.  That is the same limit the gallery push recorded: this
recovery kernel cannot mount HFSX at all, and `/proc/filesystems` on the phone is what decides whether
the driver is absent or the volume is merely dirty.

The installer now reads `/proc/filesystems`, retries `hfsplus` and `hfs` with `-o rw` and `-o rw,force`,
and reports which case it met; a refused mount no longer ends in one line.  Because the phone cannot
mount that volume, the bundle travels the gallery's route instead:
`--make-tar` packs it as `System/Library/Extensions/SweetMTLDriver.bundle` with `root:root` owners and
`tools/j7-root-extras.py push --tar` writes only the changed 4 KiB blocks from a PC that mounts HFS+
(macOS is native for it).  That push was checked locally: the tar is accepted as one install unit, the
files land with 0755/0644, and a second run reports the unit complete and writes nothing.

NOT CLAIMED: no bundle has been written to the phone by either route, the kernel image is not flashed,
Metal has not loaded the plug-in, and no frame rate is measured.  Both installers were exercised with a
simulated adb only; the phone's `/proc/filesystems` and the macOS pull are unmeasured.

**2026-12-14 follow-up — macOS cannot fsck this phone's HFSX catalog.** On the Hackintosh,
`fsck_hfs -fy` (and `-r`/`-R`) report `Invalid node structure` in the catalog B-tree and refuse to
repair it, so the read-write mount fails with `EINVAL` even after fsck. The read-only mount
(`mount -t hfs -o rdonly`) succeeds and the files look right.  `tools/j7-root-extras.py` now falls
back to `mount_hfs -j` (ignore the journal) for the read-write mount and refreshes the journal with
disable/enable before writing, so the image ends with a clean journal.  Pushed as commit `7b64ef0`.
Still unverified on the real image: no bundle written yet.

## 2026-12-15 — the Metal bundle is on the phone and its devices are created; the log it writes goes nowhere

**What the phone did (boot log `boot-log (9).txt`, one boot of the 0411 image with the bundle installed
by `push --tar`: 15 runs, 17.9 MiB written and read back identical).** The kernel side is up:
`J7 G3D: serving user clients (gpu_id=08300010, cores on, AS0 up, page-table pool 16384 tables)`, and
seven `J7 G3D: user client opened` lines follow. Five of those clients do only one thing after the open:
`J7 G3D client: sweet_drm: heap BO of 131072 KiB is 32768 KiB`. That line is Panfrost's tiler heap
(`bo_create` with `PANFROST_BO_HEAP`), so each of them ran a Panfrost screen creation and submitted
nothing. Read as a hint, not proof: if those opens are the Metal plug-in (the OpenGL bridge is inserted
into backboardd only), then Metal found `IOAcceleratorES` with `MetalPluginName`, loaded
`SweetMTLDriver.bundle` and `VMDevice` reached the GPU. The two clients that map their 32 MiB heap and
then IOSurfaces (8160 KiB, 1080x1920 and 750x1334) carry the compositor's set. The new process names in
`0412` are what turn this from a hint into a fact.

**What the log cannot show.** The driver logs through `os_log` (subsystem `com.terascale.mtlshim`) and
stderr; backboardd, SpringBoard and the media server write stderr to `/dev/null`, so none of it reached
the console. The log says nothing about `vmg: device ready` — that string is not evidence the plug-in
failed, it is evidence the log path is missing. The display still comes from the CPU: the framebuffer
perf window reads `frames=2 elapsed_ms=5343 fps=0.3`, `submits=0`. The frame is black.

**mediaserverd.** It aborts every 20-40 s: `sig 6 code 0x0`, the same `pc 0x20de57198`,
`lr 0x21d3e65f8` and ten-frame dyld-cache backtrace each time, and the exit reason is namespace
`SIGNAL` (2), code 6 — a plain SIGABRT with no payload string, so the log cannot name the assert.
It runs one of the five Metal devices, so a driver-side assert is as likely as an audio one; the
driver's own errors now reach the console and will say which. Not fixed in this change.

**What changed (code, not device).**
- `tools/sweetmtl/driver/metal/VMCommon.m` appends warnings and errors (and every line with
  `TSMTL_LOG=1`) to `/dev/console` as `vmg[<process>:<pid>]: ...`; `os_log` and stderr are unchanged.
- `tools/sweetmtl/driver/vmg_screen.c` accepts `VMG_STDERR=console` (reopen stderr on `/dev/console`)
  and re-reads `TSMTL_LOG` after `vmg.env`, which is read at device creation, after the bundle's
  constructors ran.
- `tools/sweetmtl/ios/vmg.env` (`TSMTL_LOG=1`, `VMG_STDERR=console`) is copied into the bundle by
  `build.sh`, so the next bundle logs from its first device without a phone-side edit.
- `xnu/patches/0412-j7-name-the-gpu-client-process.patch` prints the process name and pid on each
  `J7 G3D: user client opened`, and the first six submits of every client (slot, job chain, sequence,
  total submits). Now the log says which process owns each device and whether it submits work.

NOT CLAIMED: nothing here is built, pushed, flashed or booted. Whether Metal composites the frame,
whether the black frame comes from a failed AIR -> NIR translation, and what aborts mediaserverd are
all unobserved. The next log must show `vmg[backboardd:<pid>]: device ready: Mali-T830 (panfrost)`,
the `J7 G3D: submit by backboardd ...` lines, and any `vmg[...]: error:` line from the driver.

**Build (this change):** the files are on `main` (merge commit `71acd1f`; `j7main` at `238fde2`).
The `xnu` workflow triggers on push to `main` only (not `j7main`), so the merge is what built the kernel.
- `xnu` run `49436534291` (push, `main`) **succeeded**: the kernel carries `user client opened by %s (pid %d)`
  and `submit by %s slot=%u jc=%llx seq=%u total=%llu`.
- `j7-boot` run `49440459403` (kernel run above, board d21ap, iphone8=false, same cmdline as the previous
  boot) **succeeded**: `artifacts/j7-boot-49440459403/j7-xnu-boot.img`, 16,676,880 bytes, sha256
  `d58bcdba5abb642ea6d6b6cd0d41793ddf6d1696ef28fcc2cd52f300343a458f`; the cmdline in `payload.bin` is
  unchanged (`j7gpu=7 j7gpuclk=900 j7fb_flip=0 a5fb_hz=60 j7cpu=0 sweetfb_scale=1 sweetfb_lw=750 sweetfb_lh=1334`).
- `sweetmtl-build` run `49441900131` (dispatch, `main`) **succeeded**:
  `artifacts/sweetmtl-49441900131/dist/SweetMTLDriver.bundle` has `vmg.env` (481 bytes, `TSMTL_LOG=1`,
  `VMG_STDERR=console`) and `vmg[%s:%d]: %s%s` in the binary; tar
  `device/sweetmtl.tar` (6 members, 14,940,160 bytes) made by `j7-install-bundle.py --make-tar`.

A rerun (`49436263692`) of an earlier dispatch built from the commit pinned when that run was created
(`ab5df34`, before `vmg.env` existed), so its bundle had no `vmg.env`; the fresh dispatch on `main` is
the one that ships it. Two earlier attempts (`49436263692`, `49436534291`) were cancelled while queued
("The job was not acquired by Runner of type hosted") and succeeded on rerun.

NOT CLAIMED: the new BOOT image is not flashed, the new bundle is not pushed to the phone, and the
phone is not booted with either. Whether Metal composites on the GPU, whether the black frame comes
from the driver, and what aborts mediaserverd are still unobserved; the next boot log decides them. The
log now has to show `vmg[<process>:<pid>]: ...` lines from `/dev/console` and `J7 G3D: user client
opened by <name> (pid N)` / `submit by <name>` lines.

## 2026-12-15 — panic on the 0412 boot: proc ref leak in the GPU client log

**Device report (user photo of the screen).** The " + "`j7-xnu-boot.img` from run `49440459403` panics on boot:
`panic(cpu 0 caller 0xfffffff0077b95f4): Unexpected non zero uu_proc_refcount = 1 (0xffffff53c51fe18) @kern_proc.c:497`.
The same screen also showed `handshake structure not initialized` and `XNU MMU ON` (an earlier panic
path on this port); not investigated here.

**Cause (code).** `0412` called `proc_pid(proc_self())` in `J7MaliUserClient::init` and in the submit
log line. `proc_self()` takes a reference on the current process (`proc_ref_try_fast`); `proc_pid()`
does not drop it. Each client open and each of the first six submits leaked one `uu_proc_refcount`.
At syscall return `uthread_assert_zero_proc_refcount` saw 1 and panicked (count 1 = a client that
opened once and did not submit). The diagnostic patch caused the panic, not the GPU driver.

**Fix.** `xnu/patches/0412-j7-name-the-gpu-client-process.patch` now uses `proc_pid(current_proc())`,
which takes no reference. No other change.

**Build (this fix).** `xnu` run `49468072299` (push `bd38540` on `main`) **succeeded**; the log shows
`0412-j7-name-the-gpu-client-process.patch` applied and no skip for it. `j7-boot` run `49469366365`
(kernel run above, board d21ap, iphone8=false, same cmdline) **succeeded**:
`artifacts/j7-boot-49469366365/j7-xnu-boot.img`, 16,676,880 bytes, sha256
`83c8d9bb019c645c87f4b0083bfca5783d934d8af28c7c50933ba2af78a45fb3`; `payload.bin` has the same
491-byte cmdline as run `49440459403` and both `J7 G3D: user client opened by` / `submit by` strings.

NOT CLAIMED: the fixed BOOT image is not flashed and not booted. Whether the panic is gone is for the
next device boot to show.

## 2026-12-15 — the panic is gone, the driver logs land on the console, and every GPU submit returns ENOTTY

**Boot (`boot-log.txt`, one boot of the BOOT image from run `49469366365`, sha256 `83c8d9bb…a45fb3`,
with the `49441900131` bundle).** No panic. The system reaches SpringBoard. The 0412 patch does what it
says: `J7 G3D: user client opened by mediaserverd (pid 29)`, `… by backboardd (pid 57)`, then the driver's
console lines `[TSMtl] device ready: Mali-T830 MC1 (Panfrost) (panfrost)` for both processes and
`vmg[backboardd:57]: …`. Both processes load the Metal plug-in and create a device on the Mali-T830.

**Why nothing renders.**
- Not one `J7 G3D: submit by …` line: the kernel's submit selector is never called.
- Twice: `MESA: error: panfrost_batch_submit failed: 25`. Error 25 is `ENOTTY` from `drmIoctl()`.
- Mesa 26.2's `panfrost_drm.h` defines a 48-byte `struct drm_panfrost_submit` (`jm_ctx_handle`, `pad`),
  but `tools/sweetgl-mali/sweet_drm_mali.c` is compiled with the older 40-byte header from
  `tools/sweetgl-mali/test/include/drm-uapi/panfrost_drm.h`. `DRM_IOCTL_PANFROST_SUBMIT` encodes the
  struct size, so `drmIoctl()`'s switch did not match the request and fell to `default` → `-ENOTTY`.
  All other Panfrost ioctls have the same struct size in both headers, which is why device creation,
  BO allocation and surface import worked. Fix: dispatch on the DRM command (type + number, low 16 bits
  of the request) and log an unknown request once.
- The CPU framebuffer path is still the only one that shows frames: `A5XELTE FB: frames=1 … fps=0.1`,
  `submits=0`, `SWEET FB: swap …`. The screen is black.

**mediaserverd abort (cause found).** Every 20-40 s it dies with an uncaught
`NSInvalidArgumentException`: `-[CMMTLCommandQueue setBackgroundGPUPriority:]: unrecognized selector sent
to instance …`. `CMMTLCommandQueue` is CoreMedia's wrapper command queue (mediaserverd); that SPI is
answered by the real driver queue class on stock iOS, not here. Fix: `VMCommandQueue` now implements
`setGPUPriority:`, `setBackgroundGPUPriority:` and `setCompletionQueue:` as no-ops, and
`VMInstallCMQueueMethods()` adds no-op versions of those three selectors to any loaded `CMMTL*` class
that lacks them (called at device creation and at `newCommandQueue`). The unknown-request log above
and the no-op priority methods are the only diagnostics added; no kernel change.

**Build (this change).** Commit `bc73231` on `j7main`, fast-forwarded to `main`. `sweetmtl-build` run
`49517140893` (workflow_dispatch, `main`) **succeeded**: `artifacts/sweetmtl-49517140893/dist/SweetMTLDriver.bundle`
(`SweetMTLDriver` 14,931,984 bytes, sha256 `588819d46b53c77ff0eb85ecce9ae8757015ddffff26934c2af34ed0d7dba73e`,
`vmg.env` has `TSMTL_LOG=1` and `VMG_STDERR=console`); `device/sweetmtl.tar` rebuilt, 14,940,160 bytes,
sha256 `9d43fc8ce5311e9530d321c549f4cb6edaf6ac1bce0fd94df6ea0828fc29a9bc`. The BOOT image is unchanged
(`83c8d9bb…a45fb3`).

NOT CLAIMED: the new bundle is not installed on the phone and not booted. GPU rendering, frame rate and
the end of the mediaserverd restart loop are unobserved. Next boot log must show `J7 G3D: submit by
backboardd …` (or another client), no `panfrost_batch_submit failed`, and no `CMMTLCommandQueue`
exception.

**To test on the phone (driver only, no BOOT reflash).** On macOS:
`python3 tools/j7-install-bundle.py artifacts/sweetmtl-49517140893/dist/SweetMTLDriver.bundle --make-tar device/sweetmtl.tar`
(already built above) then `sudo python3 tools/j7-root-extras.py push --tar device/sweetmtl.tar`.

## 2026-12-15 — the "boot panic" after the new bundle is keybagd: `/private/var` is missing, and MACH Reboot has no halt path

**Device report.** The user pushed only `device/sweetmtl.tar` (the `49517140893` bundle, same BOOT image
`83c8d9bb…a45fb3`), booted, and got a panic screen right at boot, before the home screen:
`panic(cpu 3 caller 0xfffffff887b21c7c): Halt/Restart Timed Out @IOPlatformExpert.cpp:884`, with
`handshake structure not initialized` below it.

**What the persistent log says (`boot-log.txt`, this boot).** The panic is the second event. The log
ends at:

```
exec keybagd
MKB_INIT: Statfs failed due to:No such file or directory on  (/private/var/)
MKB_INIT: Could not open /private/var/keybags/systembag.kb: No such file or directory
MKB_INIT: FATAL KEYBAG ERROR: kb_load
MKB_INIT: Rebooting...
FATAL KEYBAG ERROR: kb_load
REBOOTING INTO RECOVERY MODE.
...
MACH Reboot
```

- The last good boot (same BOOT image, `49441900131` bundle) had
  `MKB_INIT: mount is with NO CPROTECT:0x1480d000 on  (/private/var/)` then `System Keybag loaded`
  and `****** DONE MKB_INIT ****`. The SWEET kernel has no data volume (`0031`): `/private/var` is a
  directory on the HFS root. In this boot that path does not resolve on the root.
- `Halt/Restart Timed Out` comes after `MACH Reboot`: `PEHaltRestart` never finishes on this port, so
  `IOShutdownNotificationsTimedOut` panics 30 s after the reboot request. `handshake structure not
  initialized` is the coredump line, not a cause.
- **The driver bundle did not cause this.** No backboardd, mediaserverd or Metal line appears before
  the restart. The bundle is only loaded by processes that link Metal (backboardd through
  `DYLD_INSERT_LIBRARIES`); none of them starts before keybagd fails at 00:00:42.
- The write side is the likely culprit. On 2026-12-14 `fsck_hfs` on the Mac reported `Invalid node
  structure` in the catalog B-tree of this volume, and the last good boot logged
  `hfs_mark_inconsistent: Runtime corruption detected on IOSROOT`. The host-side push of the tar
  (macOS HFS mount, `mount_hfs -j` and journal refresh) is the only write between the good boot and
  this one. This is the working conclusion, not proof: the log shows the missing path, not the write.

**Split test not built.** The requested two-bundle split (ioctl submit fix alone / CMMTL no-op install
alone) was dropped: the driver never executes in this boot, so neither bundle can change the panic.

**Recovery to try first (undo).** `tools/j7-root-extras.py push` pulls the pre-push image to
`device/USERDATA-before.img`; `sudo python3 tools/j7-root-extras.py restore --before device/USERDATA-before.img`
writes back only the changed 4 KiB ranges. That should bring `/private/var` back and boot the previous
bundle again.

NOT CLAIMED: the undo is not run; the phone is not booted. Whether the restore fixes the keybag boot is
for the next boot log to show. The driver paths (submit ioctl, CMMTL methods) remain unobserved, as
before: the `49517140893` bundle has still not run.

## 2026-12-15 — the changed-block restore did not fix the keybag boot; add a full-image write

**Device result (`boot-log.txt`, the boot after `restore --before device/USERDATA-before.img`).** The
same failure: `MKB_INIT: Statfs failed due to:No such file or directory on  (/private/var/)`,
`Could not open /private/var/keybags/systembag.kb: No such file or directory`, `FATAL KEYBAG ERROR:
kb_load`, `REBOOTING INTO RECOVERY MODE.`, `MACH Reboot`, then the 30 s `Halt/Restart Timed Out`
panic. `tears in rain... Time to die` is keybagd's own Blade Runner line; it is printed whenever the
keybag cannot be loaded, including on SWEET on 2026-10-16.

- The restore did write: mount now says `hfs: Removed 4 orphaned / unlinked files and 13 directories`
  (the good boot: `1 orphaned / unlinked files and 0 directories`).
- Journal replay on this boot: `jnl: b(1, 0): replay_journal: from: 3092480 to: 4637184`; the first
  failed boot the same; the good boot `from: 7337472 to: 8090624`.
- Why restore cannot fix it: `restore` writes back only the blocks the push changed. The failed boots
  mount the root read-write and replay the journal, which writes catalog blocks of its own that the
  push never touched. Those blocks are not in `device/USERDATA-changed.txt`, so they stay changed.
  A full write of the pre-push image resets them too.

**Change (tool only).** `tools/j7-root-extras.py` has a new `write` mode: it writes a whole pulled
image back to USERDATA through TWRP (`blockdev` size check, HFS+ signature check, 32 MiB chunks, zero
chunks skipped as free space, every written chunk read back and SHA-256 compared, state file
`device/USERDATA-write.state` for resume, `--diff` to skip chunks that already match). Checked offline
with a fake adb against a file: the loop wrote the two non-zero chunks, skipped the zero one, the
final partial chunk included, and a second run skipped everything from the state file.

**To try on the phone.** First check the saved image still has the keybag file (it must be the pull
from before the `49517140893` push; a later `push` would have overwritten it):
`python3 tools/j7-root-extras.py inspect --path private/var/keybags --image device/USERDATA-before.img`.
If it lists `systembag.kb`, run `python3 tools/j7-root-extras.py write --image device/USERDATA-before.img`
in TWRP, then boot.

NOT CLAIMED: `write` has not run on the phone. Whether the saved image still has `/private/var`, and
whether a full write fixes the keybag boot, are unobserved.

## 2026-12-15 — the saved image cannot be inspected on macOS; build a fresh root in a new private repo

**Device-side check (`inspect` on the saved `device/USERDATA-before.img`).** macOS refused the dirty
image: `could not mount the repaired copy device/USERDATA-before.img.look either: nothing was written
to device/USERDATA-before.img`. The clone's `fsck_hfs` cannot repair the catalog (`Invalid node
structure`), so neither the image nor the phone can be checked or repaired from the Mac. The user
chose a fresh root image instead of more repair attempts.

**New private repository.** `hoaan1911/j7-ios-root` (private, created 2026-12-15) carries the existing
`ios-root.yml` workflow and its four tools (`a5xelte-stage-ios-root.sh`, `herolte-tune-ios-root.sh`,
`hfs-file-extents.py`, `remotezip.py`); the public `ios-on7xelte` repository and its forks are not
touched. Workflow run `49527754688` (workflow_dispatch: size_mb 20480, ipsw_device iPhone10,2,
board d21ap, ios_version 16.7.16) was dispatched; it publishes `root.img.gz.part*`, `d21ap.adt`,
`sweetgl-extents.txt` and `SHA256SUMS` to a release of the private repo.

**Flash tool (code, not device).** `tools/j7-root-extras.py` has a new `flash` mode for that image:
`flash root.img.gz.part00 root.img.gz.part01 ...` streams the gzip parts, cuts 64 MiB chunks, clears
all-zero chunks on the phone from `/dev/zero`, gzip-pushes the others to `/tmp`, writes them with `dd`
and compares the SHA-256 readback; state file `device/USERDATA-flash.state` resumes an interrupted
run. Checked offline with a fake adb against a file with two gz parts, a zero chunk and a partial
last chunk: the device copy matched the image and a second run wrote nothing.

**Build result.** Run `49527754688` on `hoaan1911/j7-ios-root` (macos-15) **succeeded**. Private release
`ios-root-16.7.16-49527754688` (not a draft) holds: `root.img.gz.part00` 1,992,294,400 bytes (sha256
`92cdb0c4…d678`), `root.img.gz.part01` 1,992,294,400 bytes (sha256 `10be10f6…33d5`), `root.img.gz.part02`
796,273,669 bytes (sha256 `68d4c9b4…32fd`), `d21ap.adt` 185,432 bytes, `sweetgl-extents.txt`
(`1811430 16384`, the 64 MiB placeholder), `SHA256SUMS`. The volume is 20480 MiB (20 GiB), iPhone 8
Plus (d21ap) userland, iOS 16.7.16. The extents file is 14 bytes and names one 16384-block extent for
`/usr/lib/sweetgl.dylib`, so `j7-push-lib.py` must use this release's extents file, not an older one.

NOT CLAIMED: the image is not downloaded, flashed or booted here. The flash tool has not run on the
phone. The first boot of a fresh root is the long one (the old root's first boot took hours); a
log comes after that.

**on7xelte port: private root and boot image built (no phone result yet).** Following the working
`furkan-karapinar/ios-on7xelte` recipe (its own workflow runners were cancelled after 15 minutes
queued, so the builds ran from `hoaan1911/ios-on7xelte` and `hoaan1911/j7-ios-root` on `macos-15`):

- **Root (built 2026-12-26, private).** Private run `on7-root` `51960545733` **succeeded**:
  upstream `mkiosroot-staged.sh` (iPhone X D22AP, iOS 16.7.16 20H392, 20 GiB, `TRIM=on7xelte`,
  `TWEAKS=sweet`) then `sweet-root-tweaks.py` (RedwoodAudio HAL, BCM43430A1 Wi-Fi firmware,
  `on7wifid`) with fsck OK. Private release `on7-root-16.7.16-51960545733` holds
  `ios-root.img.gz.part00`–`part02` (1,992,294,400 bytes each), `part03` (41,750,942 bytes) and
  `SHA256SUMS`. The first run failed only on an extra check in the workflow (the second tweak pass
  warns that `bluetoothd`/`fairplayd.H2` were already disabled by `TWEAKS=sweet`); that check was
  dropped. The root was not downloaded to this machine.
- **Kernel and GPU payload (built 2026-12-26).** Public run `upstream-xnu` `51960555283` **succeeded**:
  kernel `xnu-8796.141.3` with the upstream on7xelte patches plus the two fork commits (GPU payload
  generation `0201`, `0200` mkdirs patch). Artifact kernel 20,480,944 bytes (!), SHA-256
  `fd7a1021cb62e8186cd59fb28784879e4cc93234dd9c9a25acb26f09cc339420`; strings contain `ON7 PUT`,
  `DYLD_INSERT_LIBRARIES=/usr/local/bin/libon7gl.dylib` and `/usr/lib/libOSMesa.8.dylib`.
- **Boot candidate.** Packed with the 9,652-byte upstream `up.adt` (D22AP, a5xelte/exynos7580, wlan;
  sha256 `ae454fa3…e972`) and the upstream shim; cmdline `debug=0xc serial=3 cpus=8 keepsyms=1
  -enable_kprintf_spam -noprogress rd=emmcroot0 emmcroot=USERDATA rootrw=1 emmcwrite=1 sweetfb_hz=60
  on7mali=1 on7malistep=8 on7put=1 on7gl=1 a5gpufreq=1001`. `device/on7xelte-boot.img` is
  20,027,408 bytes, SHA-256 `058da9cbba8c0f0bc2e96a256b7ad46162d5d96afe1f28acbf74f7618058bc93`;
  header bytes read `ANDROID!`, payload starts with `SWEETXNU` at kernel+0x10000. Also in public
  release `on7xelte-boot-20261226` of `hoaan1911/ios-on7xelte`.

NOT CLAIMED: nothing here was flashed or booted. The new root, the boot image and the embedded GPU
payload are unverified on the phone; the old D21AP root on USERDATA has not been touched.

**on7xelte port: first phone boot of the new root and boot image (panic, then fixed candidate).**
User flashed the private root (new flash tool without `conv=fsync`; TWRP toybox `dd` rejects
`conv=`, the first attempt wrote nothing) and the `on7xelte-boot-20261226` image to BOOT p10.
The root booted on the phone: the screen shows `A5XELTE eMMC: GPT USERDATA ... writable`,
`/dev/emmcroot0 ready`, `hfs: mounted IOSRoot on device b(1, 0)`,
`A5XELTE: root volume is not authenticated (error 25); continuing unsealed`,
`ON7 PUT: payload on7gpu-c0bf117, 2 files` (the embedded GPU payload ran), then
`load_init_program: attempting to load /usr/appleinternal/sbin/launchd.development` and the panic
`unexpected SIGKILL of launchd (CS_KILLED) with reason --- namespace 9 code 0xe` (exit status 0x0
after 3 ms). Namespace 9 code 0xe is `EXEC_EXIT_REASON_WRONG_PLATFORM` (`bsd/sys/reason.h`): the
macOS-config kernel refuses iOS binaries unless the DEVELOPMENT boot-arg
`unentitled_ios_sim_launch=1` is set (upstream hit the same panic at xnu5 and fixed it at xnu6
with that boot-arg). Our boot args lacked it.

- **Fixed boot candidate.** Same kernel (`fd7a1021...`) and same `up.adt` (`ae454fa3...`), same
  shim; only `unentitled_ios_sim_launch=1` added after `keepsyms=1`. Payload `payload-fix1.bin`
  sha256 `9924eb8dc3c55344caecdf1be992da881440dcefa1769f66e991234038c24576`;
  `device/on7xelte-boot.img` 20,027,408 bytes, sha256
  `73f26621a8fe1a2657de32df247012669da4b2afa7886e7b26ae5cc70d407854`; first 20,025,344 bytes
  sha256 `5bf15cc1ba18b13a64ef0987217739453868ca10524ed3bfc5f6c1e1b7210b47`. Published as
  release `on7xelte-boot-20261226b` (`on7xelte-boot.img`, `on7xelte.adt`). Repacking the old
  payload with the same reference boot reproduced the old hash `058da9cb...` exactly.
- **Tools.** `tools/j7-root-extras.py` and `tools/herolte-flash-root.py`: removed `conv=fsync`
  from the phone-side `dd` calls (TWRP toybox `dd` has `conv=` disabled and exits without
  writing); `README.md` and `docs/herolte-howto.md` boot commands fixed the same way (commit
  `b812945`).

NOT CLAIMED: the fixed image is not flashed or booted yet. Nothing after launchd (GPU, Wi-Fi,
display) has been seen on the new root yet.

**on7xelte port: launchd runs on the new root; launchd_cache_loader AMFI panic; fixed candidate c.**
User flashed `on7xelte-boot-20261226b`. The screen now shows Apple launchd logging boot tasks:
`com.apple.xpc.launchd ... Doing boot task`, `tzinit` ("Invalid current symlinks; resetting to
system partition: No such file or directory", exit 0), `FinishRestoreFromBackup`, `finish_demo_restore`,
`sysstatuscheck`, `prng_seedctl` (`failed to load kernel prng seed`, `failed to load virtual random
(-147)`, exit 0xdb), then `exec launchd_cache_loader pid 22`. It reads
`/System/Library/xpc/launchd.plist` (`Sig: /System/Library/xpc/launchd.plist.sig`, "Found valid
port: 2307 Valid: 1", "Using default cache paths") and prints `abort: Unable to find AMFI`, exit
reason namespace 7 subcode 0x1, `Failed to generate core file for pid: 22: error 14`, then
`panic(cpu 0 caller 0xfffffff007e0a7fc): launchd_cache_loader[22] exited -- exit reason namespace 7
subcode 0x1 description: Unable to find AMFI`. That is the donor's known AMFI wall: the loader
asks for the AppleMobileFileIntegrity IOService, which this kernel does not have, and its
`launchd_unsecure_cache=1` boot-arg skips that check. Our boot args lacked it (and the other
standard donor boot args).

- **Fixed boot candidate c.** Same kernel (`fd7a1021...`) and `up.adt` (`ae454fa3...`); boot args
  now match the upstream working base: `debug=0xc serial=3 cpus=8 keepsyms=1
  unentitled_ios_sim_launch=1 ignition_level=1 launchd_unsecure_cache=1 wdt=-1
  wdt_test=no_user_checkin -enable_kprintf_spam -noprogress rd=emmcroot0 emmcroot=USERDATA
  rootrw=1 emmcwrite=1 sweetfb_hz=60 on7mali=1 on7malistep=8 on7put=1 on7gl=1 a5gpufreq=1001`.
  Payload sha256 `7a0aa351ca25ff4ad86da3121642b335371dc43ef41364e5c4ba2a77408573ed`;
  `device/on7xelte-boot.img` 20,027,408 bytes, sha256
  `f65f860cd145f200968f5f0772cad462b50c814055eb4df228e71b70a4dbeda9`; first 20,025,344 bytes
  sha256 `480000a9256ba6fa09d343536af201bcf0cc3ab3fac5e212801db81d6f59531e`. Published as
  release `on7xelte-boot-20261226c` (`on7xelte-boot.img`, `on7xelte.adt`).

NOT CLAIMED: candidate c is not flashed or booted yet. launchd and the early boot tasks are
phone-verified on the new root; nothing past launchd_cache_loader is.

**on7xelte port: iOS 16.7.16 BOOTS to the home screen (user photos, 2026-12-26).**
User flashed `on7xelte-boot-20261226c`. User reports it "booted and buttery smooth". Two phone
photos: (1) Settings open with an "Enter the password for "Thao Anh"" Wi-Fi join sheet and a
"Password" field; (2) SpringBoard home screen ("iPhone" status bar, 9:14 PM, battery icon, Photos,
App Store, Settings, Phone, Safari, Messages icons, two "Waiting..." apps). So launchd, SpringBoard,
backboardd, touch input, Wi-Fi UI and GL rendering are running past the AMFI wall. The only reported
problem: kernel console text (`IO slow matld(168) read 32 KB at block ...`) keeps printing over the
iOS screen after boot. That is the kernel console drawing on the framebuffer; not a crash.
NOT CLAIMED: GPU acceleration (not measured here), Wi-Fi association, speed (user's word only).

- **Boot image d (console mute).** Same kernel (`fd7a1021...`) and `up.adt` (`ae454fa3...`); only
  added boot-arg `a5fb_noconsole=1` (the A5XELTE name for `sweetfb_noconsole=1`, patch 0109: on the
  first GUI present, `sweet_console_muted = 1` stops console drawing; panics still print; the eMMC
  log buffer still gets console text). Payload
  `628c24a928a9e1b527cd2498620171a05c52a91ead818e1b8e8c8461b842ba13`; `device/on7xelte-boot.img`
  20,027,408 bytes, sha256 `9ad979cae619bd6cb60941c96e494cd4a77d2a4b5d0b84b849655cf5fdf7b426`;
  first 20,025,344 bytes sha256 `c384cde6a53c1f2eb60d196f7766d86253afe027753f814a4c251dea66ae06d0`.
  Published as release `on7xelte-boot-20261226d`. NOT flashed or booted yet.
