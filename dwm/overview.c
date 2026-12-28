#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <X11/Xatom.h>
#include <X11/Xft/Xft.h>
#include <X11/Xutil.h>
#include <X11/extensions/Xdamage.h>
#include <X11/extensions/Xinerama.h>
#include <X11/extensions/Xrender.h>

#include "drw.h"
#include "util.h"
#include "appearance.h"

enum { Page = 12 };
typedef struct {
	Window win;
	Picture source;
	Damage damage;
	int dirty;
	int w, h;
	int x, y, width, height;
	char label[512];
} Preview;

static Display *dpy;
static Window root, overlay;
static Atom clients, title, desktop, active, protocols, deletewin;
static int searchwidth, bh, padding, damagebase;
static Drw *drw;
static Picture buffer;
static Clr *normal, *selected;
static Preview *items;
static int count, current, width, height, columns;

/* clients can disappear between reading the window list and drawing a frame. */
static int
xerror(Display *display, XErrorEvent *error)
{
	return 0;
}

static unsigned char *
property(Window win, Atom atom, int bits, unsigned long *length)
{
	Atom type;
	int format;
	unsigned long extra;
	unsigned char *value = NULL;

	if (XGetWindowProperty(dpy, win, atom, 0, 4096, False, AnyPropertyType,
	                       &type, &format, length, &extra, &value) == Success &&
	    format == bits && *length)
		return value;
	XFree(value);
	*length = 0;
	return NULL;
}

static void
setlabel(Preview *p)
{
	unsigned long len;
	char *name = (char *)property(p->win, title, 8, &len);
	if (!name)
		XFetchName(dpy, p->win, &name);
	unsigned long *tag = (unsigned long *)property(p->win, desktop, 32, &len);
	snprintf(p->label, sizeof p->label, "%lu   %s", tag && *tag < 99 ? *tag + 1 : 0,
	         name ? name : "untitled");
	XFree(name);
	XFree(tag);
}

static int
loadwindows(void)
{
	unsigned long n;
	Window *list = (Window *)property(root, clients, 32, &n);
	Window focus = count ? items[current].win : None;
	int oldcount = count;
	XWindowAttributes attr;

	for (int i = 0; i < count; i++) {
		XDamageDestroy(dpy, items[i].damage);
		XRenderFreePicture(dpy, items[i].source);
	}
	free(items);
	items = ecalloc(n + 1, sizeof *items);
	count = 0;
	for (unsigned long i = 0; i < n; i++) {
		Window win = list[i];
		if (!XGetWindowAttributes(dpy, win, &attr) || attr.map_state != IsViewable)
			continue;
		XRenderPictFormat *format = XRenderFindVisualFormat(dpy, attr.visual);
		if (!format)
			continue;
		Preview *p = &items[count];
		p->win = win;
		p->damage = XDamageCreate(dpy, win, XDamageReportNonEmpty);
		p->w = attr.width;
		p->h = attr.height;
		XRenderPictureAttributes pa = {.subwindow_mode = IncludeInferiors};
		p->source = XRenderCreatePicture(dpy, win, format, CPSubwindowMode, &pa);
		XRenderSetPictureFilter(dpy, p->source, FilterBilinear, NULL, 0);
		XSelectInput(dpy, win, StructureNotifyMask | PropertyChangeMask);
		setlabel(p);
		if (win == focus)
			current = count;
		count++;
	}
	XFree(list);
	current = MAX(0, MIN(current, count - 1));
	/* let a newly opened dialog receive input, including save prompts. */
	return count && (!oldcount || count <= oldcount);
}

static void
drawpreview(Preview *p, int focused)
{
	int w = p->width, h = p->height - titlebarheight;
	int x = p->x, y = p->y + titlebarheight;
	double scale = MAX((double)p->w / (w - 2), (double)p->h / (h - 2));
	int pw = MAX(1, p->w / scale), ph = MAX(1, p->h / scale);
	XTransform transform = {{{XDoubleToFixed(scale), 0, 0},
	                         {0, XDoubleToFixed(scale), 0},
	                         {0, 0, XDoubleToFixed(1)}}};
	Clr *scheme = focused ? selected : normal;

	XDamageSubtract(dpy, p->damage, None, None);
	p->dirty = 0;
	drw_setscheme(drw, normal);
	drw_rect(drw, x, y, w, h, 1, 1);
	drw_setscheme(drw, scheme);
	drw_text(drw, x, p->y, w - titlebarheight, titlebarheight, padding, p->label, 0);
	drw_text(drw, x + w - titlebarheight, p->y, titlebarheight, titlebarheight,
	         (titlebarheight - drw_fontset_getwidth(drw, "×")) / 2, "×", 0);
	XSetForeground(dpy, drw->gc, scheme[ColBorder].pixel);
	XDrawRectangle(dpy, drw->drawable, drw->gc, x, p->y, w - 1, p->height - 1);
	XRenderSetPictureTransform(dpy, p->source, &transform);
	XRenderComposite(dpy, PictOpOver, p->source, None, buffer, 0, 0, 0, 0,
	                 x + (w - pw) / 2, y + (h - ph) / 2, pw, ph);
}

/* try each row length and keep the layout with the most visible image area. */
static double
arrangegrid(int cols, int apply)
{
	int first = current / Page * Page;
	int visible = MIN(Page, count - first);
	int rows = (visible + cols - 1) / cols;
	int cellh = (height - bh - gappx) / rows;
	int imageh = cellh - gappx - titlebarheight - 2;
	double area = 0;

	if (imageh < 24)
		return 0;
	for (int row = 0; row < rows; row++) {
		int start = first + row * cols;
		int n = MIN(cols, first + visible - start);
		int space = width - (n + 1) * gappx;
		int minimum = 3 * titlebarheight;
		if (space < n * minimum)
			return 0;
		double weights[Page], total = 0;
		int x = gappx;

		for (int j = 0; j < n; j++) {
			Preview *p = &items[start + j];
			double aspect = (double)p->w / p->h;
			weights[j] = MAX(0.5, MIN(aspect, 2.5));
			total += weights[j];
		}
		for (int j = 0; j < n; j++) {
			Preview *p = &items[start + j];
			int w = j == n - 1 ? space : space * weights[j] / total + 0.5;
			w = MAX(minimum, MIN(w, space - (n - j - 1) * minimum));
			double scale = MIN((double)(w - 2) / p->w, (double)imageh / p->h);
			area += scale * p->w * scale * p->h;
			if (apply) {
				p->x = x;
				p->y = gappx + row * cellh;
				p->width = w;
				p->height = cellh - gappx;
			}
			space -= w;
			x += w + gappx;
			total -= weights[j];
		}
	}
	return area;
}

static int
layout(void)
{
	int visible = MIN(Page, count - current / Page * Page);
	double best = 0;

	for (int cols = 1; cols <= visible; cols++) {
		double area = arrangegrid(cols, 0);
		if (area > best) {
			best = area;
			columns = cols;
		}
	}
	return best > 0 && arrangegrid(columns, 1) > 0;
}

static void
draw(int full, int previous)
{
	int first = current / Page * Page;
	char position[32];

	drw_setscheme(drw, normal);
	if (full)
		drw_rect(drw, 0, 0, width, height, 1, 1);
	if (full || previous != current) {
		snprintf(position, sizeof position, "%d/%d", current + 1, count);
		drw_text(drw, 0, height - bh, width - searchwidth, bh, padding, position, 0);
		drw_text(drw, width - searchwidth, height - bh, searchwidth, bh, padding, "search", 0);
		if (!full)
			drw_map(drw, overlay, 0, height - bh, width, bh);
	}
	for (int i = first; i < MIN(count, first + Page); i++) {
		Preview *p = &items[i];
		int focuschanged = previous != current && (i == previous || i == current);
		if (!full && !p->dirty && !focuschanged)
			continue;
		drawpreview(p, i == current);
		if (!full)
			drw_map(drw, overlay, p->x, p->y, p->width, p->height);
	}
	if (full)
		drw_map(drw, overlay, 0, 0, width, height);
}

static int
previewat(int x, int y)
{
	int first = current / Page * Page;
	for (int i = first; i < MIN(count, first + Page); i++) {
		Preview *p = &items[i];
		if (x >= p->x && x < p->x + p->width && y >= p->y && y < p->y + p->height)
			return i;
	}
	return -1;
}

static void
request(int close)
{
	Window win = items[current].win;
	XEvent event = {0};
	if (close) {
		Atom *supported;
		int n, found = 0;
		if (!XGetWMProtocols(dpy, win, &supported, &n))
			return;
		for (int i = 0; i < n; i++)
			if (supported[i] == deletewin)
				found = 1;
		XFree(supported);
		if (!found)
			return;
	}
	event.xclient.type = ClientMessage;
	event.xclient.window = win;
	event.xclient.format = 32;
	event.xclient.message_type = close ? protocols : active;
	event.xclient.data.l[0] = close ? deletewin : 2;
	event.xclient.data.l[1] = CurrentTime;
	XSendEvent(dpy, close ? win : root, False,
	           close ? NoEventMask : SubstructureRedirectMask | SubstructureNotifyMask, &event);
	XFlush(dpy);
}

static int
run(void)
{
	int reload = 1, previous = -1;

	for (;;) {
		if (reload) {
			if (!loadwindows())
				return 0;
			if (!layout())
				return 1;
		}
		draw(reload || previous / Page != current / Page, previous);
		previous = current;
		reload = 0;
		do {
			XEvent e;
			XNextEvent(dpy, &e);
			if (e.type == damagebase + XDamageNotify) {
				XDamageNotifyEvent *damage = (XDamageNotifyEvent *)&e;
				for (int i = 0; i < count; i++)
					if (items[i].damage == damage->damage)
						items[i].dirty = 1;
			} else if (e.type == Expose) {
				drw_map(drw, overlay, e.xexpose.x, e.xexpose.y, e.xexpose.width, e.xexpose.height);
			} else if (e.type == DestroyNotify ||
			           (e.type == PropertyNotify && e.xproperty.atom == clients)) {
				reload = 1;
			} else if (e.type == ConfigureNotify) {
				for (int i = 0; i < count; i++)
					if (items[i].win == e.xconfigure.window &&
					    (items[i].w != e.xconfigure.width || items[i].h != e.xconfigure.height))
						reload = 1;
			} else if (e.type == PropertyNotify && !reload &&
			           (e.xproperty.atom == title || e.xproperty.atom == desktop)) {
				for (int i = 0; i < count; i++) {
					if (items[i].win == e.xproperty.window) {
						setlabel(&items[i]);
						items[i].dirty = 1;
					}
				}
			} else if (e.type == KeyPress) {
				int page = current / Page;
				KeySym key = XLookupKeysym(&e.xkey, 0);
				if (key == XK_Escape || (key == XK_w && (e.xkey.state & Mod4Mask)))
					return 0;
				if (key == XK_f && (e.xkey.state & ControlMask))
					return 1;
				if (key == XK_Return || key == XK_KP_Enter) {
					request(0);
					return 0;
				}
				if (key == XK_q && (e.xkey.state & ControlMask))
					request(1);
				if (key == XK_Right || key == XK_Tab) current++;
				if (key == XK_Left) current--;
				if (key == XK_Down) current += columns;
				if (key == XK_Up) current -= columns;
				if (key == XK_Next) current = MIN(count - 1, current + Page);
				if (key == XK_Prior) current = MAX(0, current - Page);
				current = (current + count) % count;
				if (current / Page != page && !layout())
					return 1;
			} else if (e.type == ButtonPress || e.type == MotionNotify) {
				int x = e.type == MotionNotify ? e.xmotion.x : e.xbutton.x;
				int y = e.type == MotionNotify ? e.xmotion.y : e.xbutton.y;
				int button = e.type == ButtonPress ? e.xbutton.button : 0;
				int index = previewat(x, y);
				if (button == Button1 && y >= height - bh && x >= width - searchwidth)
					return 1;
				if (button == Button4 || button == Button5) {
					current = button == Button4 ? MAX(0, current - Page) : MIN(count - 1, current + Page);
					if (!layout())
						return 1;
					continue;
				}
				if (index < 0) {
					if (button == Button1)
						return 0;
					continue;
				}
				current = index;
				Preview *p = &items[current];
				if (button == Button2 || (button == Button1 && y < p->y + (int)titlebarheight &&
				    x >= p->x + p->width - (int)titlebarheight))
					request(1);
				else if (button == Button1) {
					request(0);
					return 0;
				}
			}
		} while (XPending(dpy));
	}
}

int
main(int argc, char **argv)
{
	XSetWindowAttributes attrs = {.override_redirect = True,
		.event_mask = ExposureMask | ButtonPressMask | PointerMotionMask | KeyPressMask};
	int screen, x = 0, y = 0, n, damageerror;
	char manager[64];

	if (!(dpy = XOpenDisplay(NULL)))
		return 1;
	screen = DefaultScreen(dpy);
	root = RootWindow(dpy, screen);
	snprintf(manager, sizeof manager, "_NET_WM_CM_S%d", screen);
	if (!XGetSelectionOwner(dpy, XInternAtom(dpy, manager, False)) ||
	    !XDamageQueryExtension(dpy, &damagebase, &damageerror))
		return 1;
	width = DisplayWidth(dpy, screen);
	height = DisplayHeight(dpy, screen);
	if (XineramaIsActive(dpy)) {
		XineramaScreenInfo *screens = XineramaQueryScreens(dpy, &n);
		int m = argc > 1 ? atoi(argv[1]) : 0;
		if (screens && m >= 0 && m < n) {
			x = screens[m].x_org;
			y = screens[m].y_org;
			width = screens[m].width;
			height = screens[m].height;
		}
		XFree(screens);
	}
	clients = XInternAtom(dpy, "_NET_CLIENT_LIST", False);
	active = XInternAtom(dpy, "_NET_ACTIVE_WINDOW", False);
	desktop = XInternAtom(dpy, "_NET_WM_DESKTOP", False);
	title = XInternAtom(dpy, "_NET_WM_NAME", False);
	protocols = XInternAtom(dpy, "WM_PROTOCOLS", False);
	deletewin = XInternAtom(dpy, "WM_DELETE_WINDOW", False);
	XSelectInput(dpy, root, PropertyChangeMask);
	overlay = XCreateWindow(dpy, root, x, y, width, height, 0, CopyFromParent,
	                        InputOutput, CopyFromParent, CWOverrideRedirect | CWEventMask, &attrs);
	XClassHint hint = {"dwm-overview", "dwm-overview"};
	XSetClassHint(dpy, overlay, &hint);
	drw = drw_create(dpy, screen, root, width, height);
	if (!drw_fontset_create(drw, fonts, LENGTH(fonts)))
		return 1;
	bh = drw->fonts->h + 3;
	padding = drw->fonts->h / 2;
	searchwidth = drw_fontset_getwidth(drw, "search") + 2 * padding;
	for (size_t i = 0; i < LENGTH(titleresources); i++) {
		for (size_t j = 0; j < LENGTH(titleresources[i]); j++) {
			XColor parsed;
			const char *value = XGetDefault(dpy, "dwm", titleresources[i][j]);
			if (!value && i == 0 && j == ColBg)
				value = XGetDefault(dpy, "dwm", "background");
			if (value && XParseColor(dpy, DefaultColormap(dpy, screen), value, &parsed))
				titlecolors[i][j] = value;
		}
	}
	normal = drw_scm_create(drw, titlecolors[0], 3);
	selected = drw_scm_create(drw, titlecolors[1], 3);
	buffer = XRenderCreatePicture(dpy, drw->drawable,
	         XRenderFindVisualFormat(dpy, DefaultVisual(dpy, screen)), 0, NULL);
	XMapRaised(dpy, overlay);
	if (XGrabKeyboard(dpy, overlay, False, GrabModeAsync, GrabModeAsync, CurrentTime) != GrabSuccess ||
	    XGrabPointer(dpy, overlay, False, ButtonPressMask | PointerMotionMask,
	                 GrabModeAsync, GrabModeAsync, None, None, CurrentTime) != GrabSuccess)
		return 0;
	XSetErrorHandler(xerror);
	int result = run();
	free(items);
	drw_scm_free(drw, normal, 3);
	drw_scm_free(drw, selected, 3);
	drw_free(drw);
	XCloseDisplay(dpy);
	return result;
}
