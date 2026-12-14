# SweetMTL: the Metal driver on the J7 Prime's Mali-T830

`tools/sweetmtl` is the Metal driver: Metal of iOS 16 finds the GPU through the kernel's
`IOAcceleratorES` service (`xnu/patches/0411`), loads `SweetMTLDriver.bundle` from
`/System/Library/Extensions`, and every Metal client on the phone (CoreAnimation in backboardd,
SpringBoard, Safari) then draws through it.  It is adapted from
[viva-gpu](https://github.com/Nik300/viva-gpu), the Metal driver for Mali-G57 on the Redmi Note 11
Pro 4G, which does exactly this on the same XNU generation.

## What is vendored and what is this port's

| Path | Origin | Change here |
| --- | --- | --- |
| `driver/metal/` | viva-gpu | none (Metal plug-in classes: device, queue, encoders, resources) |
| `driver/vmg*.c`, `driver/isa/` | viva-gpu | none (Gallium back-end, AIR -> NIR, AIR -> ISA) |
| `mesa/` | viva-gpu | none (Mesa 26.2 clone + the six XNU patches + the iOS cross file) |
| `libdrm-xnu/`, `uapi/`, `vgpu/` | viva-gpu | `vgpu/vgpu_j7.c` added, backend default changed |
| `vgpu/vgpu_j7.c` | this port | new: the vgpu contract on the J7 kernel client |
| `j7_drm_xnu.c` | this port | new: `drmMap`/`drmUnmap` and fence snapshots on the J7 DRM layer |
| `build.sh`, `ios/Info.plist` | this port | new build script; bundle name `SweetMTLDriver` |

The vendored files are GPL-3.0 (`LICENSE-GPL-3.0`), as is viva-gpu itself.  `vgpu/vgpu_j7.c`,
`j7_drm_xnu.c`, `build.sh` and the kernel patch are this port's work under the same terms.

## Why the back-end is new

The vendored driver expects a kernel service named `VivaGPUAccelerator` (patch `0100` of ios-viva)
with 23 selectors modelled on `DRM_PANFROST_*`.  This phone has no such service.  It has
`A5XELTEGPU` with the `J7MaliUserClient` (patches `0310`, `0311`), and
`tools/sweetgl-mali/sweet_drm_mali.c` already answers the Panfrost DRM ioctls on it: that is the
code that runs the Mali in the OpenGL path today.  So `vgpu_j7.c` translates each vgpu selector into
the DRM call `sweet_drm_mali.c` implements, and the vendored driver, Mesa's Panfrost and its fence
code run unchanged.

Behaviours that come from the J7 client itself and are therefore emulated, not faked:

- `SUBMIT` runs the job chain to completion before it returns, so `out_sync` is signalled by then and
  `WAIT_BO` has nothing to wait for.  Fences need no extra state.
- There is no dma-buf.  An IOSurface becomes a BO by mapping the surface's own pages into the GPU
  (`sweet_drm_surface_reserve`) and taking that mapping as the BO of the allocation made immediately
  after (`CREATE_BO`); nothing is copied.
- There is no sync-file and no cross-process surface promise: `SYNCOBJ_TRANSFER` copies the signalled
  flag, `SURFACE_PROMISE` and `IMPORT_USERPTR` answer `-ENOTSUP` and the driver falls back to its copy
  path.

## Build

On a macOS runner (`.github/workflows/sweetmtl-build.yml`):

```sh
cd tools/sweetmtl
bash mesa/build.sh macos-nosmoke   # host tools and headers (Homebrew llvm, spirv tools)
bash build.sh mesa                 # Mesa 26.2 Panfrost for iOS 16 arm64
bash build.sh driver               # out/SweetMTLDriver.bundle
```

## Install on the phone

1. Copy `SweetMTLDriver.bundle` to `/System/Library/Extensions/` on the iOS root (the kernel log
   path and the bundle directory are on the same read-write root the port already uses).
2. Boot with `j7gpu=7` (the job manager serving user clients).  The kernel log must show
   `J7 G3D: serving user clients` and the service must carry `MetalPluginName SweetMTLDriver`.
3. `launchctl` restart `backboardd`; the driver logs `vmg: device ready: Mali-T830 (panfrost)`.

## Limits

- Mali-T830 is Midgard v5.  The vendored AIR -> ISA compiler targets Valhall v9 only, so on this GPU
  every shader takes the AIR -> NIR -> Panfrost Midgard path.  That path is the one viva-gpu calls
  "complete and always available".
- The Metal feature profile is Apple3, as viva-gpu reports for a Valhall GPU; Apple4 would promise
  tile shading and imageblocks, which Midgard lacks too.
- The CPU copy in `AppleCLCD::present()` stays as the fallback.
