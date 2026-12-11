/*
 * An IOSurface's own memory as a GL texture: the zero-copy path CoreAnimation needs, on Panfrost
 * over the kernel's J7 Mali user client (sweet_drm_mali.c).
 *
 * eagl.c asks for this exactly where a CoreAnimation frame would otherwise be read back with the
 * CPU and written into the surface (tools/sweetgl-mali/eagl/gl_sweet.c: hakios_gl_surface_texture):
 * once for a surface that is shown (the texture is to BE the surface: sampling it reads the
 * surface), and once for a surface that is drawn into (a mirror texture the frame is blitted into
 * by the GPU at the frame's end). Either way the texture's storage must be the surface's memory,
 * which is what this file makes it.
 *
 * How: the surface's base address and pitch go to Panfrost as a linear texture (appended to Mesa's
 * pan_resource.c by patch-mesa.py), and the buffer object behind that texture is the surface's
 * memory: the kernel maps it into the GPU (selector 0, the same call every BO goes through) instead
 * of allocating fresh memory for it (sweet_drm_mali.c: sweet_drm_surface_reserve). The GL texture
 * object is then pointed at it the way glEGLImageTargetTexture2DOES points one at an EGL image
 * (appended to Mesa's st_cb_eglimage.c by patch-mesa.py).
 *
 * Every step can refuse, and refusal is the normal state of a software screen or of a surface the
 * GPU cannot address: 0 comes back and eagl.c copies frame and surface with OpenGL ES calls as
 * before. Nothing here allocates, copies or frees a frame.
 */
#include <stddef.h>
#include <stdint.h>
#include <string.h>

#include "pipe/p_screen.h"
#include "pipe/p_defines.h"
#include "util/u_inlines.h"

struct gl_context;
struct pipe_resource;

/* sweet_hw.c: the Panfrost screen, or NULL when this is softpipe. */
struct pipe_screen *sweet_hw_screen(void);
/* sweet_drm_mali.c: the GPU's mapping of MEM as the buffer object the next allocation returns. */
int sweet_drm_surface_reserve(void *mem, unsigned long long size);
void sweet_drm_surface_drop(void);
/* pan_resource.c (patch-mesa.py): a linear texture whose storage the next BO allocation is. */
struct pipe_resource *panfrost_resource_from_sweet_memory(struct pipe_screen *screen,
    const struct pipe_resource *templ, unsigned pitch);
/* st_cb_eglimage.c (patch-mesa.py): the bound GL_TEXTURE_2D becomes RES's memory. */
struct gl_context *_mesa_get_current_context(void);
int sweet_st_bind_surface_texture(struct gl_context *ctx, struct pipe_resource *res);

int OSMesaSweetSurfaceTexture(void *base, unsigned long long size, unsigned pitch, unsigned width,
    unsigned height);
/* sweet_drm_mali.c: the panel's memory (already a GPU BO) as the next allocation's. */
int sweet_drm_panel_reserve(uint64_t gva, uint64_t size);

int OSMesaSweetPanelTexture(unsigned long long gva, unsigned pitch, unsigned width, unsigned height);

/*
 * The texture bound to GL_TEXTURE_2D is to be the panel's own memory, which the kernel has already
 * mapped into the GPU at GVA: WIDTH x HEIGHT blue-first pixels, PITCH bytes a row.  This is
 * OSMesaSweetSurfaceTexture without a reservation of the caller's memory - the memory is the
 * display's and the GPU address exists already - and it is what the GPU panel present draws into.
 * 1 when it is, 0 when it is not (and the caller keeps the CPU copy).
 */
int
OSMesaSweetPanelTexture(unsigned long long gva, unsigned pitch, unsigned width, unsigned height)
{
   struct pipe_resource templ;
   struct pipe_screen *screen;
   struct pipe_resource *res;
   struct gl_context *ctx;
   int bound;

   if (gva == 0 || width == 0 || height == 0 || pitch < width * 4u)
      return 0;
   screen = sweet_hw_screen();
   if (screen == NULL)
      return 0;
   ctx = _mesa_get_current_context();
   if (ctx == NULL)
      return 0;

   if (!sweet_drm_panel_reserve(gva, (uint64_t)pitch * height))
      return 0;

   memset(&templ, 0, sizeof(templ));
   templ.target = PIPE_TEXTURE_2D;
   templ.format = PIPE_FORMAT_B8G8R8A8_UNORM;
   templ.width0 = width;
   templ.height0 = height;
   templ.depth0 = 1;
   templ.array_size = 1;
   templ.last_level = 0;
   templ.usage = PIPE_USAGE_DEFAULT;
   templ.bind = PIPE_BIND_SAMPLER_VIEW | PIPE_BIND_RENDER_TARGET | PIPE_BIND_LINEAR;

   res = panfrost_resource_from_sweet_memory(screen, &templ, pitch);
   if (res == NULL) {
      sweet_drm_surface_drop();          /* the BO allocation did not take the panel after all */
      return 0;
   }
   bound = sweet_st_bind_surface_texture(ctx, res);
   pipe_resource_reference(&res, NULL);
   return bound ? 1 : 0;
}

/*
 * The texture bound to GL_TEXTURE_2D is to be the memory at BASE: WIDTH x HEIGHT blue-first pixels,
 * PITCH bytes a row, SIZE bytes in all. 1 when it is, 0 when it is not (and the caller copies).
 */
int
OSMesaSweetSurfaceTexture(void *base, unsigned long long size, unsigned pitch, unsigned width, unsigned height)
{
   struct pipe_resource templ;
   struct pipe_screen *screen;
   struct pipe_resource *res;
   struct gl_context *ctx;
   int bound;

   if (base == NULL || width == 0 || height == 0 || pitch < width * 4u)
      return 0;
   screen = sweet_hw_screen();
   if (screen == NULL)
      return 0;                 /* softpipe: there is no GPU to draw into the surface with */
   ctx = _mesa_get_current_context();
   if (ctx == NULL)
      return 0;

   if (!sweet_drm_surface_reserve(base, size))
      return 0;

   memset(&templ, 0, sizeof(templ));
   templ.target = PIPE_TEXTURE_2D;
   templ.format = PIPE_FORMAT_B8G8R8A8_UNORM;
   templ.width0 = width;
   templ.height0 = height;
   templ.depth0 = 1;
   templ.array_size = 1;
   templ.last_level = 0;
   templ.usage = PIPE_USAGE_DEFAULT;
   /* sampled (written into for the mirror's blit) and never tiled: the surface's rows are its own */
   templ.bind = PIPE_BIND_SAMPLER_VIEW | PIPE_BIND_RENDER_TARGET | PIPE_BIND_LINEAR;

   res = panfrost_resource_from_sweet_memory(screen, &templ, pitch);
   if (res == NULL) {
      sweet_drm_surface_drop();          /* the BO allocation did not take the surface after all */
      return 0;
   }
   bound = sweet_st_bind_surface_texture(ctx, res);
   pipe_resource_reference(&res, NULL);  /* the texture holds the one that matters */
   if (!bound)
      return 0;
   return 1;
}
