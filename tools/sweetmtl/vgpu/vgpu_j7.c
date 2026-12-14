// SweetMTL: the vgpu back-end that runs the Metal driver on the J7 Prime's own kernel driver.
//
// The vendored Viva Metal driver talks to the kernel through the vgpu contract (uapi/viva_gpu_uapi.h);
// libdrm-xnu turns Panfrost's DRM ioctls into vgpu selectors.  This phone has no VivaGPUAccelerator: its
// kernel publishes A5XELTEGPU with a J7MaliUserClient, and tools/sweetgl-mali/sweet_drm_mali.c already answers
// the Panfrost DRM ioctls on that client (it is what runs the Mali in the OpenGL path).  So this back-end is a
// thin translation: every vgpu selector becomes the DRM call that sweet_drm_mali.c implements, and the Metal
// driver, Mesa's Panfrost and its fence code run unchanged on the J7.
//
// What the J7 client gives and what is therefore emulated here:
//   * SUBMIT runs the job chain to completion before it returns, so every out_sync is signalled by then and
//     WAIT_BO has nothing to wait for.  Fences therefore need no extra state.
//   * There is no dma-buf: an IOSurface is imported by mapping the surface's own memory into the GPU
//     (sweet_drm_surface_reserve) and taking that mapping as the BO of the next allocation (CREATE_BO).
//   * There is no sync-file: SYNCOBJ_TRANSFER copies the signalled flag, as sweet_drm_mali.c already does.
//   * SURFACE_PROMISE and IMPORT_USERPTR do not exist.  The driver treats -ENOTSUP as "not available" and
//     falls back (copy instead of alias, no promise).
#define _GNU_SOURCE
#include "vgpu.h"

#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <TargetConditionals.h>
#include <stdio.h>
#include <sys/mman.h>
#include <unistd.h>
#include <CoreFoundation/CoreFoundation.h>

#if TARGET_OS_IPHONE
#include <IOSurface/IOSurface.h>
#endif

#include <xf86drm.h>
#include <drm-uapi/panfrost_drm.h>

#include "sweet_drm_mali.h"

#define J7_MAX_HANDLES 4096

typedef struct {
    int fd;                             // the fd sweet_drm_mali.c uses (a dup of /dev/null)
    pthread_mutex_t lock;
    uint8_t imported[J7_MAX_HANDLES];   // handle -> IOSurface-backed (sweet_drm_surface_reserve)
#if TARGET_OS_IPHONE
    IOSurfaceRef surfaces[J7_MAX_HANDLES];  // kept alive while the handle exists
#endif
} J7Conn;

static int j7_drm(int fd, unsigned long req, void *arg)
{
    if (drmIoctl(fd, req, arg) == 0) return 0;
    return errno ? -errno : -EIO;
}

static int j7_open(void **out)
{
    int fd = sweet_drm_open();
    if (fd < 0) return -ENODEV;
    J7Conn *c = calloc(1, sizeof *c);
    if (!c) { close(fd); return -ENOMEM; }
    c->fd = fd;
    pthread_mutex_init(&c->lock, NULL);
    *out = c;
    return 0;
}

static void j7_close(void *conn)
{
    J7Conn *c = conn;
    if (!c) return;
#if TARGET_OS_IPHONE
    for (uint32_t i = 0; i < J7_MAX_HANDLES; i++)
        if (c->surfaces[i]) { CFRelease(c->surfaces[i]); c->surfaces[i] = NULL; }
#endif
    close(c->fd);
    pthread_mutex_destroy(&c->lock);
    free(c);
}

// ---- IOSurface import -----------------------------------------------------------------------------------

#if TARGET_OS_IPHONE
// The surface's plane as a BO: the kernel maps the surface's own pages into the GPU and the next BO
// allocation takes that mapping.  The allocation is made here, right after the reservation is armed, so the
// one-shot reservation cannot be taken by another allocation of the same process.
static int j7_import_iosurface(J7Conn *c, struct vgpu_import_iosurface *v)
{
    IOSurfaceRef surface = IOSurfaceLookup(v->surface_id);
    if (!surface) return -ENOENT;
    if (v->plane >= IOSurfaceGetPlaneCount(surface) && v->plane != 0) { CFRelease(surface); return -EINVAL; }

    void *base = IOSurfaceGetBaseAddressOfPlane(surface, v->plane);
    size_t bpr = IOSurfaceGetBytesPerRowOfPlane(surface, v->plane);
    size_t width = IOSurfaceGetWidthOfPlane(surface, v->plane);
    size_t height = IOSurfaceGetHeightOfPlane(surface, v->plane);
    uint32_t fmt = IOSurfaceGetPixelFormat(surface);
    size_t size = height ? bpr * height : IOSurfaceGetAllocSize(surface);

    if (!base || !size || ((uintptr_t)base & 0xfff)) { CFRelease(surface); return -EINVAL; }
    if (!sweet_drm_surface_reserve(base, size)) { CFRelease(surface); return -ENOMEM; }

    struct drm_panfrost_create_bo create = { .size = (uint32_t)size, .flags = 0 };
    int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_CREATE_BO, &create);
    if (r || !sweet_drm_surface_taken()) {
        if (!r) sweet_drm_surface_drop();       // Panfrost served the allocation from its cache
        else sweet_drm_surface_drop();
        CFRelease(surface);
        return r ? r : -EAGAIN;
    }

    uint32_t h = create.handle;
    if (h < 1 || h > J7_MAX_HANDLES) { CFRelease(surface); return -ENOMEM; }
    pthread_mutex_lock(&c->lock);
    c->imported[h - 1] = 1;
    c->surfaces[h - 1] = surface;               // ownership moves to the handle
    pthread_mutex_unlock(&c->lock);

    v->handle = h;
    v->offset = create.offset;
    v->size = size;
    v->bytes_per_row = (uint32_t)bpr;
    v->pixel_format = fmt;
    v->width = (uint32_t)width;
    v->height = (uint32_t)height;
    return 0;
}
#endif

// ---- selectors ------------------------------------------------------------------------------------------

static int j7_ioctl(void *conn, enum vgpu_selector sel, void *arg, size_t size)
{
    J7Conn *c = conn;
    (void)size;
    if (!c || !arg) return -EINVAL;

    switch (sel) {
    case VGPU_SEL_GET_VERSION: {
        struct vgpu_version *v = arg;
        uint64_t prod = 0;
        struct drm_panfrost_get_param gp = { .param = DRM_PANFROST_PARAM_GPU_PROD_ID };
        if (j7_drm(c->fd, DRM_IOCTL_PANFROST_GET_PARAM, &gp) == 0) prod = gp.value;
        memset(v, 0, sizeof *v);
        v->major = VGPU_UAPI_MAJOR;
        v->minor = VGPU_UAPI_MINOR;
        v->gpu_id = (uint32_t)(prod << 16);
        v->page_size = 4096;
        snprintf(v->name, sizeof v->name, "Mali-T830");
        return 0;
    }
    case VGPU_SEL_GET_PARAM: {
        struct vgpu_get_param *v = arg;
        struct drm_panfrost_get_param gp = { .param = v->param };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_GET_PARAM, &gp);
        if (r) return r;
        v->value = gp.value;
        return 0;
    }
    case VGPU_SEL_CREATE_BO: {
        struct vgpu_create_bo *v = arg;
        struct drm_panfrost_create_bo create = { .size = v->size, .flags = v->flags };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_CREATE_BO, &create);
        if (r) return r;
        v->handle = create.handle;
        v->offset = create.offset;
        v->size = create.size;
        if (v->handle >= 1 && v->handle <= J7_MAX_HANDLES) {
            pthread_mutex_lock(&c->lock);
            c->imported[v->handle - 1] = 0;
            pthread_mutex_unlock(&c->lock);
        }
        return 0;
    }
    case VGPU_SEL_MMAP_BO: {
        struct vgpu_mmap_bo *v = arg;
        struct drm_panfrost_mmap_bo m = { .handle = v->handle, .flags = v->flags };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_MMAP_BO, &m);
        if (r) return r;
        v->offset = m.offset;
        return 0;
    }
    case VGPU_SEL_GET_BO_OFFSET: {
        struct vgpu_get_bo_offset *v = arg;
        struct drm_panfrost_get_bo_offset g = { .handle = v->handle };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_GET_BO_OFFSET, &g);
        if (r) return r;
        v->offset = g.offset;
        return 0;
    }
    case VGPU_SEL_GEM_CLOSE: {
        struct vgpu_gem_close *v = arg;
#if TARGET_OS_IPHONE
        IOSurfaceRef surface = NULL;
#endif
        if (v->handle >= 1 && v->handle <= J7_MAX_HANDLES) {
            pthread_mutex_lock(&c->lock);
#if TARGET_OS_IPHONE
            surface = c->surfaces[v->handle - 1];
            c->surfaces[v->handle - 1] = NULL;
#endif
            c->imported[v->handle - 1] = 0;
            pthread_mutex_unlock(&c->lock);
        }
        drmCloseBufferHandle(c->fd, v->handle);
#if TARGET_OS_IPHONE
        if (surface) CFRelease(surface);
#endif
        return 0;
    }
    case VGPU_SEL_SUBMIT: {
        struct vgpu_submit *v = arg;
        struct drm_panfrost_submit s = {
            .jc = v->jc,
            .in_syncs = v->in_syncs,
            .in_sync_count = v->in_sync_count,
            .out_sync = v->out_sync,
            .bo_handles = v->bo_handles,
            .bo_handle_count = v->bo_handle_count,
            .requirements = v->requirements,
        };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_SUBMIT, &s);
        v->seq = 0;     // the chain has already finished: the completion page would already count it
        return r;
    }
    case VGPU_SEL_SUBMIT_BATCH: {
        struct vgpu_submit_batch *b = arg;
        struct vgpu_submit *submits = (struct vgpu_submit *)(uintptr_t)b->submits;
        uint32_t done = 0;
        int r = 0;
        if (!submits || b->stride != sizeof(struct vgpu_submit) || b->count > 64) return -EINVAL;
        for (; done < b->count; done++) {
            if ((r = j7_ioctl(conn, VGPU_SEL_SUBMIT, &submits[done], sizeof submits[done]))) break;
        }
        b->done = done;
        return r;
    }
    case VGPU_SEL_WAIT_BO: {
        struct vgpu_wait_bo *v = arg;
        struct drm_panfrost_wait_bo w = { .handle = v->handle, .timeout_ns = v->timeout_ns };
        return j7_drm(c->fd, DRM_IOCTL_PANFROST_WAIT_BO, &w);
    }
    case VGPU_SEL_MADVISE: {
        struct vgpu_madvise *v = arg;
        struct drm_panfrost_madvise m = { .handle = v->handle, .madv = v->madv };
        int r = j7_drm(c->fd, DRM_IOCTL_PANFROST_MADVISE, &m);
        if (r) return r;
        v->retained = m.retained;
        return 0;
    }
    case VGPU_SEL_SYNCOBJ_CREATE: {
        struct vgpu_syncobj_create *v = arg;
        return drmSyncobjCreate(c->fd, v->flags, &v->handle) ? -errno : 0;
    }
    case VGPU_SEL_SYNCOBJ_DESTROY: {
        struct vgpu_syncobj_destroy *v = arg;
        return drmSyncobjDestroy(c->fd, v->handle) ? -errno : 0;
    }
    case VGPU_SEL_SYNCOBJ_WAIT: {
        struct vgpu_syncobj_wait *v = arg;
        uint32_t first = 0;
        int r = drmSyncobjWait(c->fd, (uint32_t *)(uintptr_t)v->handles, v->count_handles, v->timeout_nsec,
                               v->flags, &first);
        if (r) return -errno;
        v->first_signaled = first;
        return 0;
    }
    case VGPU_SEL_SYNCOBJ_RESET: {
        struct vgpu_syncobj_array *v = arg;
        return drmSyncobjReset(c->fd, (const uint32_t *)(uintptr_t)v->handles, v->count_handles) ? -errno : 0;
    }
    case VGPU_SEL_SYNCOBJ_SIGNAL: {
        struct vgpu_syncobj_array *v = arg;
        return drmSyncobjSignal(c->fd, (const uint32_t *)(uintptr_t)v->handles, v->count_handles) ? -errno : 0;
    }
    case VGPU_SEL_SYNCOBJ_TRANSFER: {
        struct vgpu_syncobj_transfer *v = arg;
        return drmSyncobjTransfer(c->fd, v->dst, 0, v->src, 0, 0) ? -errno : 0;
    }
    case VGPU_SEL_IMPORT_IOSURFACE:
#if TARGET_OS_IPHONE
        return j7_import_iosurface(c, arg);
#else
        return -ENOTSUP;
#endif
    case VGPU_SEL_SYNC_BO:
        // The kernel's cache passes run around every submit and wait (sweet_drm_mali.c's contract).
        return 0;
    case VGPU_SEL_QUERY_BO_INFO: {
        struct vgpu_query_bo_info *v = arg;
        v->extra_flags = 0;
        v->create_flags = 0;
        if (v->handle >= 1 && v->handle <= J7_MAX_HANDLES) {
            pthread_mutex_lock(&c->lock);
            if (c->imported[v->handle - 1]) { v->extra_flags |= VGPU_BO_IS_IMPORTED; v->create_flags |= VGPU_BO_WB_MMAP; }
            pthread_mutex_unlock(&c->lock);
        }
        return 0;
    }
    case VGPU_SEL_JM_CTX_CREATE: {
        struct vgpu_jm_ctx *v = arg;
        v->handle = 1;      // one job manager context per connection, as the driver expects
        return 0;
    }
    case VGPU_SEL_JM_CTX_DESTROY:
        return 0;
    case VGPU_SEL_IMPORT_USERPTR:
    case VGPU_SEL_SURFACE_PROMISE:
        return -ENOTSUP;
    default:
        return -EINVAL;
    }
}

static void *j7_mmap(void *conn, uint64_t token, size_t size)
{
    J7Conn *c = conn;
    (void)size;
    // MMAP_BO answered handle << 32; sweet_drm_bo_map turns that back into the BO's memory.
    void *p = sweet_drm_bo_map(c->fd, token);
    if (p == MAP_FAILED) { errno = ENOMEM; return NULL; }
    return p;
}

static int j7_munmap(void *conn, void *addr, size_t size)
{
    (void)conn;
    return sweet_drm_bo_unmap(addr, size);
}

// drmPrimeFDToHandle path (j7_drm_xnu.c): the surface as a BO, on the one connection this process uses.
int
sweet_j7_surface_import(uint32_t surface_id, unsigned plane, uint32_t *handle)
{
    static J7Conn *shared;
    if (!shared) {
        void *conn = NULL;
        if (j7_open(&conn)) return -ENODEV;
        shared = conn;
    }
    struct vgpu_import_iosurface v = { .surface_id = surface_id, .plane = plane };
    int r = j7_import_iosurface(shared, &v);
    if (r) return r;
    *handle = v.handle;
    return 0;
}

const struct vgpu_backend vgpu_backend_j7 = { "j7", j7_open, j7_close, j7_ioctl, j7_mmap, j7_munmap };
