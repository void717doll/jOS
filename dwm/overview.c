#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <X11/Xatom.h>
#include <X11/Xft/Xft.h>
#include <X11/Xutil.h>
#include <X11/extensions/Xinerama.h>
#include <X11/extensions/Xrender.h>

#include "drw.h"
#include "util.h"

enum { Page = 12, Gap = 16, Header = 64, Caption = 36 };
typedef struct {
	Window win;
	Picture source;
	int w, h;
	char label[512];
} Preview;

static Display *dpy;
static Window root, overlay;
static Atom clients, title, desktop, active, protocols, deletewin;
static int searchwidth;
static Drw *drw;
static Picture buffer;
static Clr *normal, *selected;
static Preview *items;
static int count, current, width, height, columns, cellw, cellh;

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

	for (int i = 0; i < count; i++)
		XRenderFreePicture(dpy, items[i].source);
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
draw(void)
{
	int first = current / Page * Page;
	int visible = MIN(Page, count - first);
	char heading[160];

	columns = 1;
	while (columns * columns < visible)
		columns++;
	cellw = (width - Gap) / columns;
	cellh = (height - Header) / ((visible + columns - 1) / columns);
	drw_setscheme(drw, normal);
	drw_rect(drw, 0, 0, width, height, 1, 1);
	snprintf(heading, sizeof heading, "%d window%s     page %d / %d     esc  back",
	         count, count == 1 ? "" : "s", first / Page + 1, (count + Page - 1) / Page);
	drw_text(drw, 0, 0, width - searchwidth, Header, Gap, heading, 0);
	drw_text(drw, width - searchwidth, 0, searchwidth, Header, 0, "ctrl+f  search", 0);
	for (int i = 0; i < visible; i++) {
		Preview *p = &items[first + i];
		int x = Gap + i % columns * cellw, y = Header + i / columns * cellh;
		int w = cellw - Gap, h = cellh - Gap - Caption;
		double scale = MAX((double)p->w / (w - 8), (double)p->h / (h - 8));
		int pw = MAX(1, p->w / scale), ph = MAX(1, p->h / scale);
		XTransform transform = {{{XDoubleToFixed(scale), 0, 0},
		                         {0, XDoubleToFixed(scale), 0},
		                         {0, 0, XDoubleToFixed(1)}}};

		drw_setscheme(drw, first + i == current ? selected : normal);
		if (first + i == current)
			drw_rect(drw, x, y, w, h + Caption, 0, 1);
		XRenderSetPictureTransform(dpy, p->source, &transform);
		XRenderComposite(dpy, PictOpOver, p->source, None, buffer, 0, 0, 0, 0,
		                 x + (w - pw) / 2, y + (h - ph) / 2, pw, ph);
		drw_text(drw, x, y + h, w - Caption, Caption, 10, p->label, 0);
		drw_text(drw, x + w - Caption, y + h, Caption, Caption, 11, "×", 0);
	}
	drw_map(drw, overlay, 0, 0, width, height);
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
	struct pollfd fd = {.fd = ConnectionNumber(dpy), .events = POLLIN};
	int reload = 1;

	for (;;) {
		if (reload) {
			if (!loadwindows())
				return 0;
			reload = 0;
		}
		draw();
		/* avoid repainting at the mouse reporting rate. */
		nanosleep(&(struct timespec){.tv_nsec = 25000000}, NULL);
		if (!XPending(dpy))
			poll(&fd, 1, 100);
		while (XPending(dpy)) {
			XEvent e;
			XNextEvent(dpy, &e);
			if (e.type == DestroyNotify || e.type == ConfigureNotify ||
			    (e.type == PropertyNotify && e.xproperty.atom == clients)) {
				reload = 1;
			} else if (e.type == PropertyNotify && !reload &&
			           (e.xproperty.atom == title || e.xproperty.atom == desktop)) {
				for (int i = 0; i < count; i++)
					if (items[i].win == e.xproperty.window)
						setlabel(&items[i]);
			} else if (e.type == KeyPress) {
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
			} else if (e.type == ButtonPress || e.type == MotionNotify) {
				int x = (e.type == MotionNotify ? e.xmotion.x : e.xbutton.x) - Gap;
				int y = (e.type == MotionNotify ? e.xmotion.y : e.xbutton.y) - Header;
				int button = e.type == ButtonPress ? e.xbutton.button : 0;
				int index = current / Page * Page + y / cellh * columns + x / cellw;
				if (button == Button1 && y < 0 && x >= width - searchwidth - Gap && x < width - Gap)
					return 1;
				if (button == Button4 || button == Button5) {
					current = button == Button4 ? MAX(0, current - Page) : MIN(count - 1, current + Page);
					continue;
				}
				if (x < 0 || y < 0 || x / cellw >= columns || x % cellw >= cellw - Gap ||
				    y % cellh >= cellh - Gap || index >= count || index / Page != current / Page) {
					if (button == Button1)
						return 0;
					continue;
				}
				current = index;
				if (button == Button2 || (button == Button1 && x % cellw >= cellw - Gap - Caption &&
				    y % cellh >= cellh - Gap - Caption))
					request(1);
				else if (button == Button1) {
					request(0);
					return 0;
				}
			}
		}
	}
}

int
main(int argc, char **argv)
{
	const char *fonts[] = {"monospace:size=12"};
	const char *colors[] = {"#c7cbd1", "#17191d"};
	const char *highlight[] = {"#17191d", "#b7d6fa"};
	XSetWindowAttributes attrs = {.override_redirect = True,
		.event_mask = ExposureMask | ButtonPressMask | PointerMotionMask | KeyPressMask};
	int screen, x = 0, y = 0, n;
	char manager[64];

	if (!(dpy = XOpenDisplay(NULL)))
		return 1;
	screen = DefaultScreen(dpy);
	root = RootWindow(dpy, screen);
	snprintf(manager, sizeof manager, "_NET_WM_CM_S%d", screen);
	if (!XGetSelectionOwner(dpy, XInternAtom(dpy, manager, False)))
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
	if (width < 400 || height < 300)
		return 1;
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
	searchwidth = drw_fontset_getwidth(drw, "ctrl+f  search") + Gap;
	normal = drw_scm_create(drw, colors, LENGTH(colors));
	selected = drw_scm_create(drw, highlight, LENGTH(highlight));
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
	drw_scm_free(drw, normal, LENGTH(colors));
	drw_scm_free(drw, selected, LENGTH(highlight));
	drw_free(drw);
	XCloseDisplay(dpy);
	return result;
}
