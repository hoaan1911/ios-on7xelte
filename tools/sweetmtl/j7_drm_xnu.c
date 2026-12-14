// SweetMTL: the few libdrm extensions Viva Metal uses on XNU, over this port's DRM layer.
//
// The vendored driver (and the Mesa patch that maps Panfrost BOs) calls drmMap/drmUnmap and the fence
// snapshots that libdrm-xnu added.  Viva's libdrm-xnu (src/xf86drm_xnu.c) implements them on top of the
// vgpu client, and tools/sweetgl-mali/sweet_drm_mali.c implements the rest of libdrm on the J7 kernel
// client; the two cannot both be linked (they define drmIoctl and the drmSyncobj* calls).  So the DRM calls
// Panfrost makes come from sweet_drm_mali.c and only the additions live here.
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>

#include <xf86drm.h>

#include "vgpu.h"

// ---- BO mappings (drmMap/drmUnmap): the driver's handle is the MMAP_BO token -------------------------

#define J7_MAX_MAPS 512
static struct { drmAddress addr; uint32_t fd; } g_maps[J7_MAX_MAPS];
static pthread_mutex_t g_maps_lock = PTHREAD_MUTEX_INITIALIZER;

int drmMap(int fd, drm_handle_t handle, drmSize size, drmAddress *addr)
{
    if (!addr) { errno = EINVAL; return -1; }
    void *p = vgpu_mmap(fd, (uint64_t)handle, size);
    if (!p) return -1;
    pthread_mutex_lock(&g_maps_lock);
    for (int i = 0; i < J7_MAX_MAPS; i++) {
        if (!g_maps[i].addr) { g_maps[i].addr = p; g_maps[i].fd = (uint32_t)fd; break; }
    }
    pthread_mutex_unlock(&g_maps_lock);
    *addr = p;
    return 0;
}

int drmUnmap(drmAddress address, drmSize size)
{
    uint32_t fd = 0;
    pthread_mutex_lock(&g_maps_lock);
    for (int i = 0; i < J7_MAX_MAPS; i++) {
        if (g_maps[i].addr == address) { fd = g_maps[i].fd; g_maps[i] = (typeof(g_maps[0])){0, 0}; break; }
    }
    pthread_mutex_unlock(&g_maps_lock);
    if (!fd) { errno = EINVAL; return -1; }
    return vgpu_munmap((int)fd, address, size);
}

// ---- fences: a snapshot is a syncobj holding src's current (already signalled) state ------------------

int drmSyncobjSnapshotXNU(int fd, uint32_t src, uint32_t *handle)
{
    uint32_t h = 0;
    if (drmSyncobjCreate(fd, 0, &h)) return -1;
    if (drmSyncobjTransfer(fd, h, 0, src, 0, 0)) {
        drmSyncobjDestroy(fd, h);
        return -1;
    }
    *handle = h;
    return 0;
}

int drmSyncobjReleaseXNU(int fd, uint32_t handle) { return drmSyncobjDestroy(fd, handle); }

int drmSyncobjCopyXNU(int fd, uint32_t dst, uint32_t src) { return drmSyncobjTransfer(fd, dst, 0, src, 0, 0); }

// No cross-process promise on this kernel: the driver keeps copying surfaces instead (vmg_exec.c treats a
// failure here as "promise not available").
int drmSurfacePromiseXNU(int fd, const uint32_t *surface_ids, uint32_t count, uint32_t timeout_ms, uint32_t *handle)
{
    (void)fd; (void)surface_ids; (void)count; (void)timeout_ms; (void)handle;
    errno = ENOTSUP;
    return -ENOTSUP;
}
