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
#include <TargetConditionals.h>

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

// ---- IOSurface fds: the driver hands Panfrost a file descriptor that stands for a surface or a BO ------
//
// vmg_texture_create_iosurface makes one for a CoreAnimation surface and Panfrost imports it with
// drmPrimeFDToHandle, which lands in sweet_drm_mali.c and asks sweet_drm_surface_fd_import (below).  A BO fd
// (linear textures over MTLBuffers) imports as the BO's own handle.
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#if TARGET_OS_IPHONE
#include <IOSurface/IOSurfaceRef.h>
#endif

int sweet_j7_surface_import(uint32_t surface_id, unsigned plane, uint32_t *handle);

typedef struct { int fd; uint32_t surface, plane; int is_bo; uint32_t bo_handle; } J7SurfaceFd;
static J7SurfaceFd g_surf[256];
static pthread_mutex_t g_surf_lock = PTHREAD_MUTEX_INITIALIZER;

int vmg_drm_surface_fd(int device_fd, uint32_t surface_id, unsigned plane)
{
    (void)device_fd;
#if TARGET_OS_IPHONE
    IOSurfaceRef s = IOSurfaceLookup(surface_id);
    if (!s) return -1;
    size_t total = IOSurfaceGetAllocSize(s);
    size_t plane_off = IOSurfaceGetPlaneCount(s)
        ? (size_t)((uint8_t *)IOSurfaceGetBaseAddressOfPlane(s, plane) - (uint8_t *)IOSurfaceGetBaseAddress(s)) : 0;
    size_t size = total - plane_off;
    CFRelease(s);
#else
    (void)plane;
    size_t size = 0;
#endif
    const char *tmp = getenv("TMPDIR");
    char buf[1024];
    snprintf(buf, sizeof buf, "%s/sweetmtl-surface-XXXXXX", tmp ? tmp : "/tmp");
    int fd = mkstemp(buf);
    if (fd < 0) return -1;
    unlink(buf);
    if (ftruncate(fd, (off_t)size)) { close(fd); return -1; }
    pthread_mutex_lock(&g_surf_lock);
    for (unsigned i = 0; i < 256; i++)
        if (!g_surf[i].fd) { g_surf[i] = (J7SurfaceFd){ fd, surface_id, plane, 0, 0 }; break; }
    pthread_mutex_unlock(&g_surf_lock);
    return fd;
}

int vmg_drm_bo_fd(int device_fd, uint32_t handle)
{
    (void)device_fd;
    int fd = open("/dev/null", O_RDONLY | O_CLOEXEC);
    if (fd < 0) return -1;
    pthread_mutex_lock(&g_surf_lock);
    unsigned i = 0;
    for (; i < 256 && g_surf[i].fd; i++) { }
    if (i < 256) g_surf[i] = (J7SurfaceFd){ fd, 0, 0, 1, handle };
    pthread_mutex_unlock(&g_surf_lock);
    if (i == 256) { close(fd); return -1; }
    return fd;
}

void vmg_drm_surface_fd_close(int fd)
{
    pthread_mutex_lock(&g_surf_lock);
    for (unsigned i = 0; i < 256; i++) if (g_surf[i].fd == fd) g_surf[i].fd = 0;
    pthread_mutex_unlock(&g_surf_lock);
    if (fd >= 0) close(fd);
}

// Called by drmPrimeFDToHandle (sweet_drm_mali.c) with one of those fds.
int sweet_drm_surface_fd_import(int prime_fd, uint32_t *handle)
{
    J7SurfaceFd e = { 0 };
    pthread_mutex_lock(&g_surf_lock);
    for (unsigned i = 0; i < 256; i++)
        if (g_surf[i].fd == prime_fd && prime_fd >= 0) { e = g_surf[i]; break; }
    pthread_mutex_unlock(&g_surf_lock);
    if (!e.fd) { errno = ENOENT; return -1; }
    if (e.is_bo) { *handle = e.bo_handle; return 0; }
    int r = sweet_j7_surface_import(e.surface, e.plane, handle);
    if (r) { errno = -r; return -1; }
    return 0;
}

// No cross-process promise on this kernel: the driver keeps copying surfaces instead (vmg_exec.c treats a
// failure here as "promise not available").
int drmSurfacePromiseXNU(int fd, const uint32_t *surface_ids, uint32_t count, uint32_t timeout_ms, uint32_t *handle)
{
    (void)fd; (void)surface_ids; (void)count; (void)timeout_ms; (void)handle;
    errno = ENOTSUP;
    return -ENOTSUP;
}
