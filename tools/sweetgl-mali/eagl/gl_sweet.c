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
#include <mach/mach.h>
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <IOSurface/IOSurfaceRef.h>

#include "hakios.gl.h"
#include "../sweet_drm_mali.h"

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
/* sweet_surface.c (in this library): the panel's memory, already a GPU BO, as the bound texture. */
extern int OSMesaSweetPanelTexture(unsigned long long gva, unsigned pitch, unsigned width, unsigned height);

#define WINDOW  16

struct hakios_gl {
	OSMesaContext context;
	unsigned char window[WINDOW * WINDOW * 4];
	unsigned panel;                 /* the panel's own memory as a texture (hakios_gl_panel_begin) */
	unsigned panel_fb;              /* ... the framebuffer that draws into it */
	unsigned panel_src_fb;          /* ... and the one the canvas is read through */
	unsigned panel_w, panel_h;
};

/* OpenGL ES calls the panel present makes; they are in this library like glFlush. */
#define GL_TEXTURE_2D           0x0DE1
#define GL_RGBA                 0x1908
#define GL_UNSIGNED_BYTE        0x1401
#define GL_READ_FRAMEBUFFER     0x8CA8
#define GL_DRAW_FRAMEBUFFER     0x8CA9
#define GL_COLOR_ATTACHMENT0    0x8CE0
#define GL_COLOR_BUFFER_BIT     0x4000
#define GL_LINEAR               0x2601
extern void glGenTextures(int n, unsigned *textures);
extern void glBindTexture(unsigned target, unsigned texture);
extern void glDeleteTextures(int n, const unsigned *textures);
extern void glTexImage2D(unsigned target, int level, int internalformat, int width, int height,
	int border, unsigned format, unsigned type, const void *pixels);
extern void glGenFramebuffers(int n, unsigned *ids);
extern void glDeleteFramebuffers(int n, const unsigned *ids);
extern void glBindFramebuffer(unsigned target, unsigned framebuffer);
extern void glFramebufferTexture2D(unsigned target, unsigned attachment, unsigned textarget,
	unsigned texture, int level);
extern void glGetIntegerv(unsigned pname, int *params);
extern void glBlitFramebuffer(int sx0, int sy0, int sx1, int sy1, int dx0, int dy0, int dx1, int dy1,
	unsigned mask, unsigned filter);
#define GL_READ_FRAMEBUFFER_BINDING 0x8CAA
#define GL_DRAW_FRAMEBUFFER_BINDING 0x8CA6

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

/*
 * The panel present (J7 Prime port).  The kernel used to scale the 750x1334 canvas into the
 * 1080x1920 panel on one CPU core: 8.3 MB a frame, 10-17 ms of every present, while the GPU that
 * drew the canvas idled.  The panel's memory is a BO in the GPU's address space already (the
 * kernel maps it and hands out its GPU address, sweet_drm_mali.c selector 21), so one blit a frame
 * puts the finished canvas into it, on the GPU, and the kernel's copy stands down (selector 22).
 *
 * The canvas is the surface the framebuffer hands out for drawing (IOMobileFramebuffer selector 3),
 * so only the display's own surface is taken; every other layer keeps the path it had.  Where any
 * step refuses - softpipe, no panel mapping, no canvas - begin answers 0 once and the CPU copy
 * presents as before.
 */

/* The display's canvas surface (selector 3) and the size it is drawn at (selector 8). */
static uint32_t
canvas_surface(unsigned *width, unsigned *height)
{
	io_service_t svc = IOServiceGetMatchingService(kIOMainPortDefault,
	    IOServiceMatching("IOMobileFramebuffer"));
	io_connect_t fb = 0;
	uint32_t id = 0;
	uint64_t out[2] = { 0, 0 };
	uint32_t n = 2;
	uint64_t name = 0;

	if (svc == 0) {
		return 0;
	}
	if (IOServiceOpen(svc, mach_task_self(), 0, &fb) != KERN_SUCCESS) {
		IOObjectRelease(svc);
		return 0;
	}
	IOObjectRelease(svc);
	if (IOConnectCallScalarMethod(fb, 8, NULL, 0, out, &n) == KERN_SUCCESS && n == 2) {
		*width = (unsigned)out[0];
		*height = (unsigned)out[1];
	}
	n = 1;
	if (IOConnectCallScalarMethod(fb, 3, NULL, 0, &name, &n) == KERN_SUCCESS && n == 1 && name) {
		IOSurfaceRef surface = IOSurfaceLookupFromMachPort((mach_port_t)name);

		if (surface != NULL) {
			id = IOSurfaceGetID(surface);
			CFRelease(surface);
		}
		mach_port_deallocate(mach_task_self(), (mach_port_t)name);
	}
	IOServiceClose(fb);
	return id;
}

int
hakios_gl_panel_begin(struct hakios_gl *gl, unsigned *width, unsigned *height, uint32_t *surface)
{
	unsigned long long gva = 0, size = 0;
	unsigned stride = 0, pw = 0, ph = 0, cw = 0, ch = 0;
	uint32_t canvas;

	if (gl == NULL) {
		return 0;
	}
	if (gl->panel != 0) {
		*width = gl->panel_w;
		*height = gl->panel_h;
		return 1;               /* (the caller keeps SURFACE from the first call) */
	}
	if (!sweet_drm_panel_open(&gva, &size, &stride, &pw, &ph)) {
		return 0;
	}
	canvas = canvas_surface(&cw, &ch);
	if (canvas == 0) {
		return 0;
	}
	glGenTextures(1, &gl->panel);
	glBindTexture(GL_TEXTURE_2D, gl->panel);
	glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, (int)pw, (int)ph, 0, GL_RGBA, GL_UNSIGNED_BYTE, NULL);
	if (!OSMesaSweetPanelTexture(gva, stride, pw, ph)) {
		glDeleteTextures(1, &gl->panel);
		gl->panel = 0;
		return 0;
	}
	glGenFramebuffers(1, &gl->panel_fb);
	glGenFramebuffers(1, &gl->panel_src_fb);
	gl->panel_w = pw;
	gl->panel_h = ph;
	*width = pw;
	*height = ph;
	*surface = canvas;
	return 1;
}

int
hakios_gl_panel_present(struct hakios_gl *gl, unsigned source_texture, int width, int height)
{
	int read = 0, draw = 0;

	if (gl == NULL || gl->panel == 0 || gl->panel_fb == 0 || gl->panel_src_fb == 0 ||
	    source_texture == 0 || width <= 0 || height <= 0) {
		return 0;
	}
	glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING, &read);
	glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING, &draw);
	glBindFramebuffer(GL_READ_FRAMEBUFFER, gl->panel_src_fb);
	glFramebufferTexture2D(GL_READ_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, source_texture, 0);
	glBindFramebuffer(GL_DRAW_FRAMEBUFFER, gl->panel_fb);
	glFramebufferTexture2D(GL_DRAW_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, gl->panel, 0);
	/* the canvas is drawn bottom row first, the panel's memory starts at its top row: flip while scaling */
	glBlitFramebuffer(0, 0, width, height, 0, (int)gl->panel_h, (int)gl->panel_w, 0,
	    GL_COLOR_BUFFER_BIT, GL_LINEAR);
	glBindFramebuffer(GL_READ_FRAMEBUFFER, (unsigned)read);
	glBindFramebuffer(GL_DRAW_FRAMEBUFFER, (unsigned)draw);
	glFlush();
	sweet_drm_panel_present();
	return 1;
}
