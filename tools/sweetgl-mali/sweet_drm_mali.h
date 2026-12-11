/* tools/sweetgl-mali: Panfrost DRM emulation (sweet_drm_mali.c) over the J7 Mali user client. */
#ifndef SWEET_DRM_MALI_H
#define SWEET_DRM_MALI_H

#include <stddef.h>
#include <stdint.h>

/* A "DRM fd" to hand to Mesa (a dup of /dev/null), or -1 without the kernel's GPU service. */
int sweet_drm_open(void);

/* Replaces Panfrost's mmap of a BO (the BO memory already exists in user space): the BO behind a
 * MMAP_BO offset, or MAP_FAILED. */
void *sweet_drm_bo_map(int fd, uint64_t offset);

/* Replaces Panfrost's munmap of a BO mapping: the memory belongs to the BO until it is closed. */
int sweet_drm_bo_unmap(void *addr, size_t len);

/* An IOSurface's memory as the BO the next allocation makes (sweet_surface.c): the kernel maps MEM
 * (page-aligned, SIZE bytes) into the GPU and the allocation takes that mapping instead of fresh
 * memory. 1 when it is reserved. */
int sweet_drm_surface_reserve(void *mem, unsigned long long size);
/* That mapping's GPU address, whether an allocation took it, and "throw it away" (no allocation
 * did: Panfrost served one from its BO cache). */
uint64_t sweet_drm_surface_gva(void);
int sweet_drm_surface_taken(void);
void sweet_drm_surface_drop(void);

/* The panel's own memory as a BO (the GPU driver's selector 21): the GPU address, its size and the
 * stride, width and height the display scans. 1 when the kernel mapped it.  The compositor draws
 * into the panel through this, so the CPU copy in AppleCLCD::present() is only the fallback. */
int sweet_drm_panel_open(uint64_t *gva, uint64_t *size, unsigned *stride, unsigned *width, unsigned *height);

/* That memory as the BO the next allocation makes: the same one-shot contract as
 * sweet_drm_surface_reserve, for memory the GPU already has rather than an IOSurface's. */
int sweet_drm_panel_reserve(uint64_t gva, uint64_t size);

/* The GPU has written the panel for this frame (selector 22): the kernel's CPU copy stands down
 * for a quarter of a second, after which it takes over again on its own. */
void sweet_drm_panel_present(void);

/* printf-style line to the kernel log (selector 5; reaches the persistent log). */
void sweet_drm_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

#endif
