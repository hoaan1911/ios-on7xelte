#!/usr/bin/env python3
"""Source edits Mesa 24.3 needs for this port: Panfrost over sweet_drm_mali.c, and the IOSurface
zero-copy path of tools/sweetgl-mali/sweet_surface.c.

  patch-mesa.py MESA_DIR        (before patch-osmesa.py)

Every edit asserts what it expects to find and fails loudly if Mesa moved.

1) pan_kmod.h: Panfrost mmap()s a BO by the offset MMAP_BO returned; here the BO memory is ordinary
   user memory the kernel has already mapped into the GPU, so that becomes sweet_drm_bo_map.
2) pan_bo.c: the munmap() of a BO must not unmap memory the GPU still maps: sweet_drm_bo_unmap.
3) pan_resource.c, appended: `panfrost_resource_from_sweet_memory()`, a linear texture whose storage
   is an IOSurface's memory. It is panfrost_resource_from_handle() with the layout linear and an
   explicit row stride (the surface's pitch), and the buffer object taken from panfrost_bo_create()
   instead of a dma-buf import, because the kernel mapped that memory already (sweet_drm_mali.c:
   sweet_drm_surface_reserve). What the allocation got is checked afterwards: if Panfrost served it
   from its BO cache, the resource is thrown away and the caller copies as it always did.
4) st_cb_eglimage.c, appended: `sweet_st_bind_surface_texture()`, which points the bound
   GL_TEXTURE_2D at such a resource, the same steps st_bind_eglimage() takes for an EGL image.

The two appends are whole functions after a marker, so a second run does nothing.
"""
import re
import sys
from pathlib import Path

mesa = Path(sys.argv[1])


def read(rel):
    p = mesa / rel
    if not p.is_file():
        sys.exit(f'{rel}: not found in {mesa}')
    return p, p.read_text()


# 1) pan_kmod.h: os_mmap of a BO -> sweet_drm_bo_map (placed before pan_kmod_bo_mmap's return-type line)
p, s = read('src/panfrost/lib/kmod/pan_kmod.h')
if 'sweet_drm_bo_map' not in s:
    m = re.search(r'(?m)^pan_kmod_bo_mmap\(', s)
    if not m:
        sys.exit('pan_kmod.h: pan_kmod_bo_mmap( not found')
    prev = s.rfind('\n', 0, m.start() - 1) + 1          # start of the return-type line above it
    if not re.search(r'static|inline|void', s[prev:m.start()]):
        sys.exit('pan_kmod.h: unexpected text above pan_kmod_bo_mmap: ' + repr(s[prev:m.start()]))
    if 'os_mmap(' not in s[m.start():m.start() + 1500]:
        sys.exit('pan_kmod.h: os_mmap( not used by pan_kmod_bo_mmap')
    hook = ('#ifdef __APPLE__\n'
            'void *sweet_drm_bo_map(int fd, uint64_t offset);\n'
            '#undef os_mmap\n'
            '#define os_mmap(addr, length, prot, flags, fd, offset) sweet_drm_bo_map(fd, offset)\n'
            '#endif\n\n')
    p.write_text(s[:prev] + hook + s[prev:])
    print('patched pan_kmod.h')

# 2) pan_bo.c (gallium): os_munmap of a BO must not unmap the memory behind a GPU mapping
p, s = read('src/gallium/drivers/panfrost/pan_bo.c')
if 'sweet_drm_bo_unmap' not in s:
    if 'os_munmap(' not in s:
        sys.exit('pan_bo.c: os_munmap( not found')
    inc = list(re.finditer(r'(?m)^#include .*\n', s[:6000]))
    if not inc:
        sys.exit('pan_bo.c: no #include lines near the top')
    at = inc[-1].end()
    hook = ('\n#ifdef __APPLE__\n'
            'int sweet_drm_bo_unmap(void *addr, size_t len);\n'
            '#undef os_munmap\n'
            '#define os_munmap(addr, length) sweet_drm_bo_unmap(addr, length)\n'
            '#endif\n')
    p.write_text(s[:at] + hook + s[at:])
    print('patched pan_bo.c')

# 3) pan_resource.c: an IOSurface's memory as a linear texture
PAN_RESOURCE = r'''

#ifdef __APPLE__
/* sweet_surface.c / sweet_drm_mali.c: the IOSurface waiting to be a BO, and whether it was taken. */
uint64_t sweet_drm_surface_gva(void);
int sweet_drm_surface_taken(void);
void sweet_drm_surface_drop(void);
struct pipe_resource *panfrost_resource_from_sweet_memory(struct pipe_screen *pscreen,
                                                          const struct pipe_resource *templat,
                                                          unsigned pitch);

/*
 * A linear texture of PITCH-byte rows whose storage is the memory sweet_drm_surface_reserve() was
 * given: the next BO allocation is that memory, mapped into the GPU by the kernel. This is
 * panfrost_resource_from_handle() without the dma-buf import; NULL when the surface cannot be the
 * texture's storage, and the caller then copies a frame in as it always did.
 */
struct pipe_resource *
panfrost_resource_from_sweet_memory(struct pipe_screen *pscreen,
                                    const struct pipe_resource *templat,
                                    unsigned pitch)
{
   struct panfrost_device *dev = pan_device(pscreen);
   struct panfrost_resource *rsc;
   struct pipe_resource *prsc;

   rsc = CALLOC_STRUCT(panfrost_resource);
   if (!rsc)
      return NULL;

   prsc = &rsc->base;

   *prsc = *templat;

   pipe_reference_init(&prsc->reference, 1);
   prsc->screen = pscreen;

   enum mali_texture_dimension dim =
      panfrost_translate_texture_dimension(templat->target);
   struct pan_image_explicit_layout explicit_layout = {
      .offset = 0,
      .row_stride = pitch,
   };

   rsc->image.layout = (struct pan_image_layout){
      .modifier = DRM_FORMAT_MOD_LINEAR,
      .format = templat->format,
      .dim = dim,
      .width = prsc->width0,
      .height = prsc->height0,
      .depth = prsc->depth0,
      .array_size = prsc->array_size,
      .nr_samples = MAX2(prsc->nr_samples, 1),
      .nr_slices = 1,
   };

   if (!pan_image_layout_init(dev->arch, &rsc->image.layout, &explicit_layout)) {
      FREE(rsc);
      return NULL;
   }

   /* The BO cache would hand back an ordinary buffer of this size instead of the surface's memory
    * (and panfrost_bo_create() looks there first), so the cache goes first: it only holds buffers
    * nothing refers to any more. */
   panfrost_bo_cache_evict_all(dev);

   rsc->bo = panfrost_bo_create(dev, rsc->image.layout.data_size, 0,
                                "sweet IOSurface");
   if (!rsc->bo || !sweet_drm_surface_taken() ||
       rsc->bo->ptr.gpu != sweet_drm_surface_gva()) {
      /* not the surface's memory (a BO from the cache, or another address): not this texture */
      if (rsc->bo)
         panfrost_bo_unreference(rsc->bo);
      sweet_drm_surface_drop();
      FREE(rsc);
      return NULL;
   }

   rsc->image.data.base = rsc->bo->ptr.gpu;
   rsc->modifier_constant = true;

   BITSET_SET(rsc->valid.data, 0);
   panfrost_resource_set_damage_region(pscreen, &rsc->base, 0, NULL);

   return prsc;
}
#endif  /* __APPLE__ */
'''

p, s = read('src/gallium/drivers/panfrost/pan_resource.c')
if 'panfrost_resource_from_sweet_memory' not in s:
    if 'panfrost_resource_from_handle(struct pipe_screen' not in s:
        sys.exit('pan_resource.c: panfrost_resource_from_handle not found')
    p.write_text(s + PAN_RESOURCE)
    print('patched pan_resource.c')

# 4) st_cb_eglimage.c: the bound texture becomes that resource
ST_EGLIMAGE = r'''

#ifdef __APPLE__
int sweet_st_bind_surface_texture(struct gl_context *ctx, struct pipe_resource *res);

/**
 * sweet_surface.c: make the texture bound to GL_TEXTURE_2D be RES's memory, so that what is drawn
 * into it is in the IOSurface and nothing is copied. The same steps st_bind_eglimage() takes for an
 * EGL image (Mesa 24.3 keeps a texture's storage on the object itself: texObj->pt).
 */
int
sweet_st_bind_surface_texture(struct gl_context *ctx, struct pipe_resource *res)
{
   struct st_context *st = st_context(ctx);
   struct gl_texture_object *texObj;
   struct gl_texture_image *texImage;
   mesa_format texFormat;

   if (st == NULL || res == NULL || st->screen != res->screen ||
       res->target != PIPE_TEXTURE_2D)
      return 0;

   texFormat = st_pipe_format_to_mesa_format(res->format);
   if (texFormat == MESA_FORMAT_NONE)
      return 0;

   texObj = _mesa_get_current_tex_object(ctx, GL_TEXTURE_2D);
   if (texObj == NULL || texObj->Target != GL_TEXTURE_2D)
      return 0;

   /* switch to surface based, as an EGL image does */
   if (!texObj->surface_based) {
      _mesa_clear_texture_object(ctx, texObj, NULL);
      texObj->surface_based = GL_TRUE;
   }

   texImage = texObj->Image[0][0];
   if (texImage == NULL)
      return 0;                 /* the caller gives the texture storage first (glTexImage2D) */

   _mesa_init_teximage_fields(ctx, texImage, res->width0, res->height0,
                              1, 0, GL_RGBA, texFormat);
   pipe_resource_reference(&texObj->pt, res);
   st_texture_release_all_sampler_views(st, texObj);
   pipe_resource_reference(&texImage->pt, texObj->pt);
   if (st->screen->resource_changed)
      st->screen->resource_changed(st->screen, texImage->pt);

   texObj->surface_format = res->format;
   texObj->level_override = 0;
   texObj->layer_override = 0;
   _mesa_update_texture_object_swizzle(ctx, texObj);

   _mesa_dirty_texobj(ctx, texObj);
   return 1;
}
#endif  /* __APPLE__ */
'''

p, s = read('src/mesa/state_tracker/st_cb_eglimage.c')
if 'sweet_st_bind_surface_texture' not in s:
    if 'st_bind_egl_image(struct gl_context *ctx' not in s:
        sys.exit('st_cb_eglimage.c: st_bind_egl_image not found')
    p.write_text(s + ST_EGLIMAGE)
    print('patched st_cb_eglimage.c')
