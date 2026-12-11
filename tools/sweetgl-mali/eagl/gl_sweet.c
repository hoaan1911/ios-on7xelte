// SPDX-License-Identifier: MIT
// J7 Prime port: the OpenGL ES library behind HakiOS's eagl.c (hakios.gl.h): our libOSMesa, which is Mesa
// with Panfrost on the Mali-T830 over the kernel's GPU service (tools/sweetgl-mali: sweet_hw.c,
// sweet_drm_mali.c) or softpipe when there is none. Adapted from the Galaxy S7 port's gl_hero.c
// (ios-a5xelte-herolte, gpu/hakios-gl/src/gl_hero.c), which replaces HakiOS's gl_osmesa.c.
//
// The zero-copy path (the S7's OSMesaSweet*, here sweet_surface.c in the OSMesa library): the memory
// of a CoreAnimation surface becomes the texture's, so a frame is never read back by the CPU. It
// needs the kernel's GPU mapping of that memory (sweet_drm_mali.c), a linear Panfrost texture of it
// (pan_resource.c), and the GL texture pointed at it (st_cb_eglimage.c); the last two are appended to
// Mesa by patch-mesa.py. Where any of that refuses -- softpipe, a surface the GPU cannot address, a
// texture with no storage -- 0 comes back and eagl.c fills and reads back with OpenGL ES calls, as
// with glcopy=1.
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

#include "hakios.gl.h"

#define OSMESA_RGBA                     0x1908
#define OSMESA_FORMAT                   0x22
#define OSMESA_DEPTH_BITS               0x30
#define OSMESA_STENCIL_BITS             0x31
#define OSMESA_PROFILE                  0x33
#define OSMESA_CONTEXT_MAJOR_VERSION    0x36
#define OSMESA_CONTEXT_MINOR_VERSION    0x37
#define OSMESA_ES_PROFILE_SWEET         0x36    /* tools/sweetgl-mali/patch-osmesa.py */
#define GL_UNSIGNED_BYTE                0x1401

typedef struct osmesa_context *OSMesaContext;
extern OSMesaContext OSMesaCreateContextAttribs(const int *attributes, OSMesaContext share);
extern unsigned char OSMesaMakeCurrent(OSMesaContext context, void *buffer, unsigned type, int width, int height);
extern void OSMesaDestroyContext(OSMesaContext context);
extern int sweet_hw_active(void);       /* sweet_hw.c: the Panfrost screen is the one in use */
/* sweet_surface.c: the bound GL_TEXTURE_2D is made of BASE's memory; 1 when it is */
extern int OSMesaSweetSurfaceTexture(void *base, unsigned long long size, unsigned pitch, unsigned width,
	unsigned height);
extern void glFlush(void);              /* the library's own, in this dylib */

#define WINDOW  16

struct hakios_gl {
	OSMesaContext context;
	unsigned char window[WINDOW * WINDOW * 4];
};

struct hakios_gl *
hakios_gl_create(int version)
{
	const int attributes[] = {
		OSMESA_FORMAT, OSMESA_RGBA, OSMESA_DEPTH_BITS, 24, OSMESA_STENCIL_BITS, 8,
		OSMESA_PROFILE, OSMESA_ES_PROFILE_SWEET, OSMESA_CONTEXT_MAJOR_VERSION, version, OSMESA_CONTEXT_MINOR_VERSION, 0,
		0
	};
	struct hakios_gl *gl = calloc(1, sizeof(*gl));

	if (gl != NULL && (gl->context = OSMesaCreateContextAttribs(attributes, NULL)) == NULL) {
		free(gl);
		gl = NULL;
	}
	return gl;
}

int
hakios_gl_make_current(struct hakios_gl *gl)
{
	if (gl == NULL) {
		return OSMesaMakeCurrent(NULL, NULL, 0, 0, 0);
	}
	return OSMesaMakeCurrent(gl->context, gl->window, GL_UNSIGNED_BYTE, WINDOW, WINDOW);
}

void
hakios_gl_destroy(struct hakios_gl *gl)
{
	OSMesaDestroyContext(gl->context);
	free(gl);
}

const char *
hakios_gl_library(void)
{
	return sweet_hw_active() ? "Mesa Panfrost on the Mali-T830 (OSMesa, sweet_drm_mali)"
	                         : "Mesa softpipe (OSMesa), no GPU service";
}

int
hakios_gl_surface_texture(struct hakios_gl *gl, uint32_t surface, void *base, unsigned long long size,
    unsigned pitch, unsigned width, unsigned height)
{
	(void)surface;
	if (gl == NULL || base == NULL) {
		return 0;
	}
	return OSMesaSweetSurfaceTexture(base, size, pitch, width, height);
}

/* The GPU has drawn into that surface's memory: out of its caches for the CPU and the display (the
 * submit is what runs that, and the kernel does it for memories the CPU reads). */
void
hakios_gl_surface_written(struct hakios_gl *gl, uint32_t surface)
{
	(void)surface;
	if (gl != NULL) {
		glFlush();
	}
}
