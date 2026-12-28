#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>
#include <unistd.h>
#include <X11/Xatom.h>
#include <X11/Xft/Xft.h>
#include <X11/Xutil.h>
#include <X11/extensions/Xinerama.h>
#include <X11/extensions/Xrender.h>

#include "drw.h"
#include "util.h"
#include "appearance.h"

enum { Page = 12 };
typedef struct {
	Window win;
	Picture source;
	XRenderPictFormat *format;
	char app[128];
	int w, h, tag;
	int x, y, width, height;
	char label[512];
} Preview;

static Display *dpy;
static Window root, overlay;
static Atom clients, title, desktop, active, protocols, deletewin;
static int searchy, searchx, searchwidth, bh, padding, searching;
static char query[128];
static Drw *drw;
static Fnt *numbers;
static Picture buffer;
static Pixmap wallpaper;
static int originx, originy;
static Preview *strip[10];
static int workspace, stripx, tilew, tileh;
static Clr *normal, *selected;
static Preview *windows, **items;
static int total;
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
	p->tag = tag && *tag < LENGTH(strip) - 1 ? *tag + 1 : 0;
	snprintf(p->label, sizeof p->label, "%d   %s", p->tag,
	         name ? name : "untitled");
	XFree(name);
	XFree(tag);
}

static int
matches(const char *text)
{
	size_t len = strlen(query);
	for (; *text; text++)
		if (!strncasecmp(text, query, len))
			return 1;
	return 0;
}

static void
filter(void)
{
	count = 0;
	for (int i = 0; i < total; i++) {
		Preview *p = &windows[i];
		if (p->win && (!workspace || workspace == p->tag) && (matches(p->label) || matches(p->app)))
			items[count++] = p;
	}
	current = MAX(0, MIN(current, count - 1));
}

static void
updatestrip(void)
{
	int n = 0;
	memset(strip, 0, sizeof strip);
	for (int i = 0; i < total; i++) {
		Preview *p = &windows[i];
		if (!p->win || !p->tag)
			continue;
		if (!strip[p->tag])
			n++;
		if (!strip[p->tag] || p->source)
			strip[p->tag] = p;
	}
	if (!strip[workspace])
		workspace = 0;
	tileh = MIN(height / 11, 90);
	searchy = tileh + 2 * padding;
	tilew = MIN(tileh * 16 / 9, width / MAX(n, 1) - padding);
	stripx = (width - n * (tilew + padding) + padding) / 2;
	filter();
}

static int
loadwindows(void)
{
	unsigned long n;
	Window *list = (Window *)property(root, clients, 32, &n);
	if (windows) {
		unsigned long remaining = 0;
		for (int i = 0; i < total; i++) {
			Preview *p = &windows[i];
			if (!p->win)
				continue;
			unsigned long j = 0;
			while (j < n && list[j] != p->win)
				j++;
			if (j < n)
				remaining++;
			else
				p->win = None;
		}
		XFree(list);
		/* release the keyboard for new windows, including save prompts. */
		if (!remaining || remaining != n)
			return 0;
		updatestrip();
		return 1;
	}

	windows = ecalloc(n + 1, sizeof *windows);
	items = ecalloc(n + 1, sizeof *items);
	for (unsigned long i = 0; i < n; i++) {
		Window win = list[i];
		XWindowAttributes attr;
		if (!XGetWindowAttributes(dpy, win, &attr) || attr.map_state != IsViewable)
			continue;
		Preview *p = &windows[total];
		p->format = XRenderFindVisualFormat(dpy, attr.visual);
		if (!p->format)
			continue;
		p->win = win;
		p->w = attr.width;
		p->h = attr.height;
		XClassHint hint = {0};
		if (XGetClassHint(dpy, win, &hint)) {
			if (hint.res_class)
				snprintf(p->app, sizeof p->app, "%s", hint.res_class);
			XFree(hint.res_class);
			XFree(hint.res_name);
		}
		setlabel(p);
		total++;
	}
	XFree(list);
	updatestrip();
	return total;
}

/* capture once on first display. keep only a thumbnail while the overview is open. */
static void
snapshot(Preview *p)
{
	int screen = DefaultScreen(dpy);
	double scale = MAX(1.0, MAX(p->w / 800.0, p->h / 600.0));
	XTransform transform = {{{XDoubleToFixed(scale), 0, 0},
	                         {0, XDoubleToFixed(scale), 0},
	                         {0, 0, XDoubleToFixed(1)}}};
	XRenderPictureAttributes pa = {.subwindow_mode = IncludeInferiors};
	Picture source = XRenderCreatePicture(dpy, p->win, p->format, CPSubwindowMode, &pa);
	p->w = MAX(1, p->w / scale);
	p->h = MAX(1, p->h / scale);
	Pixmap pixmap = XCreatePixmap(dpy, root, p->w, p->h, DefaultDepth(dpy, screen));
	p->source = XRenderCreatePicture(dpy, pixmap,
	            XRenderFindVisualFormat(dpy, DefaultVisual(dpy, screen)), 0, NULL);
	XFreePixmap(dpy, pixmap);
	XRenderSetPictureFilter(dpy, source, FilterBilinear, NULL, 0);
	XRenderSetPictureTransform(dpy, source, &transform);
	XRenderComposite(dpy, PictOpSrc, source, None, p->source, 0, 0, 0, 0, 0, 0, p->w, p->h);
	XRenderFreePicture(dpy, source);
	XRenderSetPictureFilter(dpy, p->source, FilterBilinear, NULL, 0);
}

static void
thumbnail(Preview *p, int x, int y, int w, int h)
{
	double scale = MAX((double)p->w / (w - 2), (double)p->h / (h - 2));
	int pw = MAX(1, p->w / scale), ph = MAX(1, p->h / scale);
	XTransform transform = {{{XDoubleToFixed(scale), 0, 0},
	                         {0, XDoubleToFixed(scale), 0},
	                         {0, 0, XDoubleToFixed(1)}}};
	XRenderSetPictureTransform(dpy, p->source, &transform);
	XRenderComposite(dpy, PictOpOver, p->source, None, buffer, 0, 0, 0, 0,
	                 x + (w - pw) / 2, y + (h - ph) / 2, pw, ph);
}

static int
workspaceat(int x, int y)
{
	if (y < padding || y >= padding + tileh)
		return 0;
	int left = stripx;
	for (int i = 1; i < LENGTH(strip); i++) {
		if (!strip[i])
			continue;
		if (x >= left && x < left + tilew)
			return i;
		left += tilew + padding;
	}
	return 0;
}

static void
drawstrip(void)
{
	int x = stripx;
	for (int i = 1; i < LENGTH(strip); i++) {
		if (!strip[i])
			continue;
		char number[] = { '0' + i, 0 };
		Clr *scheme = workspace == i ? selected : normal;
		drw_setscheme(drw, scheme);
		drw_rect(drw, x, padding, tilew, tileh, 1, 1);
		if (strip[i]->source)
			thumbnail(strip[i], x, padding, tilew, tileh);
		else
			drw_text(drw, x, padding, tilew, tileh / 2, padding / 2, strip[i]->app, 0);
		Fnt *regular = drw->fonts;
		drw_setfontset(drw, numbers);
		int size = MIN((int)numbers->h + 4, MIN(tilew, tileh));
		int digit = drw_fontset_getwidth(drw, number);
		drw_text(drw, x, padding + tileh - size, size, size, MAX(0, (size - digit) / 2), number, 0);
		drw_setfontset(drw, regular);
		XSetForeground(dpy, drw->gc, scheme[ColFg].pixel);
		XDrawRectangle(dpy, drw->drawable, drw->gc, x, padding, tilew - 1, tileh - 1);
		x += tilew + padding;
	}
}

static void
drawpreview(Preview *p, int focused, int full)
{
	int w = p->width, h = p->height - titlebarheight;
	int x = p->x, y = p->y;
	Clr *scheme = focused ? selected : normal;

	drw_setscheme(drw, scheme);
	int labelw = MIN(w, (int)drw_fontset_getwidth(drw, p->label) + 2 * padding);
	drw_text(drw, x + (w - labelw) / 2, y + h, labelw, titlebarheight, padding, p->label, 0);
	XSetForeground(dpy, drw->gc, scheme[ColBorder].pixel);
	XDrawRectangle(dpy, drw->drawable, drw->gc, x, p->y, w - 1, h - 1);
	if (full) {
		if (!p->source)
			snapshot(p);
		if (p->tag && !strip[p->tag]->source)
			strip[p->tag] = p;
		thumbnail(p, x, y, w, h);
	}
	drw_text(drw, x + w - titlebarheight, y, titlebarheight, titlebarheight,
	         (titlebarheight - drw_fontset_getwidth(drw, "×")) / 2, "×", 0);
}

/* try each row length and keep the layout with the most visible image area. */
static double
arrangegrid(int cols, int apply)
{
	int first = current / Page * Page;
	int visible = MIN(Page, count - first);
	int rows = (visible + cols - 1) / cols;
	int margin = width / 12;
	int gap = MIN(4 * gappx, height / 32);
	int top = searchy + bh + padding;
	int cellh = (height - top - bh) / rows;
	int imageh = cellh - gap - titlebarheight - 2;
	double area = 0;

	if (imageh < 24)
		return 0;
	for (int row = 0; row < rows; row++) {
		int start = first + row * cols;
		int n = MIN(cols, first + visible - start);
		int space = width - 2 * margin - (n - 1) * gap;
		int minimum = 3 * titlebarheight;
		if (space < n * minimum)
			return 0;
		double weights[Page], total = 0;
		int x = margin;

		for (int j = 0; j < n; j++) {
			Preview *p = items[start + j];
			double aspect = (double)p->w / p->h;
			weights[j] = MAX(0.5, MIN(aspect, 2.5));
			total += weights[j];
		}
		for (int j = 0; j < n; j++) {
			Preview *p = items[start + j];
			int w = j == n - 1 ? space : space * weights[j] / total + 0.5;
			w = MAX(minimum, MIN(w, space - (n - j - 1) * minimum));
			double scale = MIN((double)(w - 2) / p->w, (double)imageh / p->h);
			area += scale * p->w * scale * p->h;
			if (apply) {
				p->width = MAX(minimum, (int)(scale * p->w) + 2);
				p->height = MAX(1, (int)(scale * p->h)) + 2 + titlebarheight;
				p->x = x + (w - p->width) / 2;
				p->y = top + row * cellh + (cellh - p->height) / 2;
			}
			space -= w;
			x += w + gap;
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
	return !count || (best > 0 && arrangegrid(columns, 1) > 0);
}

static void
draw(int full, int previous)
{
	int first = current / Page * Page;
	char position[32];

	drw_setscheme(drw, normal);
	if (full) {
		drw_rect(drw, 0, 0, width, height, 1, 1);
		if (wallpaper) {
			XRenderColor shade = {0, 0, 0, 0x9999};
			XCopyArea(dpy, wallpaper, drw->drawable, drw->gc, originx, originy, width, height, 0, 0);
			XRenderFillRectangle(dpy, PictOpOver, buffer, &shade, 0, 0, width, height);
		}
		drw_setscheme(drw, selected);
		drw_text(drw, searchx, searchy, searchwidth, bh, padding,
		         *query ? query : searching ? "search…" : "search windows", 0);
		if (!count) {
			drw_setscheme(drw, normal);
			const char *empty = "no matching windows";
			drw_text(drw, 0, height / 2, width, bh,
			         (width - drw_fontset_getwidth(drw, empty)) / 2, empty, 0);
		}
	}
	if (full || previous != current) {
		snprintf(position, sizeof position, "%d/%d",
		         count ? current + 1 : 0, count);
		Fnt *regular = drw->fonts;
		drw_setfontset(drw, numbers);
		char longest[32];
		snprintf(longest, sizeof longest, "%d/%d", count, count);
		int w = drw_fontset_getwidth(drw, longest) + padding;
		int h = numbers->h + 4;
		int x = width - w - padding, y = height - h - padding;
		int inset = (w - drw_fontset_getwidth(drw, position)) / 2;
		drw_setscheme(drw, normal);
		drw_text(drw, x, y, w, h, inset, position, 0);
		drw_setfontset(drw, regular);
		if (!full)
			drw_map(drw, overlay, x, y, w, h);
	}
	for (int i = first; i < MIN(count, first + Page); i++) {
		Preview *p = items[i];
		int focuschanged = previous != current && (i == previous || i == current);
		if (!full && !focuschanged)
			continue;
		drawpreview(p, i == current, full);
		if (!full)
			drw_map(drw, overlay, p->x, p->y, p->width, p->height);
	}
	if (full) {
		drawstrip();
		drw_map(drw, overlay, 0, 0, width, height);
	}
}

static int
previewat(int x, int y)
{
	int first = current / Page * Page;
	for (int i = first; i < MIN(count, first + Page); i++) {
		Preview *p = items[i];
		if (x >= p->x && x < p->x + p->width && y >= p->y && y < p->y + p->height)
			return i;
	}
	return -1;
}

static void
request(int close)
{
	Window win = items[current]->win;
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

static void
stalled(int signal)
{
	/* closing the connection also releases the keyboard if rendering stalls. */
	_exit(0);
}

static int
run(void)
{
	struct pollfd fd = {.fd = ConnectionNumber(dpy), .events = POLLIN};
	int reload = 1, redraw = 0, previous = -1;

	for (;;) {
		if (reload) {
			if (!loadwindows())
				return 0;
			if (!layout())
				return 1;
		}
		draw(reload || redraw || previous / Page != current / Page, previous);
		previous = current;
		reload = redraw = 0;
		while (!XPending(dpy)) {
			alarm(0);
			if (poll(&fd, 1, -1) < 0)
				return 0;
			alarm(5);
		}
		do {
			XEvent e;
			XNextEvent(dpy, &e);
			if (e.type == Expose) {
				drw_map(drw, overlay, e.xexpose.x, e.xexpose.y, e.xexpose.width, e.xexpose.height);
			} else if (e.type == PropertyNotify && e.xproperty.atom == clients) {
				reload = 1;
			} else if (e.type == ButtonPress && e.xbutton.button == Button3) {
				return 0;
			} else if (e.type == KeyPress) {
				int page = current / Page;
				char text[32];
				KeySym key;
				int len = XLookupString(&e.xkey, text, sizeof text, &key, NULL);
				if (key == XK_w && (e.xkey.state & Mod4Mask))
					return 0;
				if (key == XK_Escape) {
					if (!*query)
						return 0;
					searching = 0;
					query[0] = 0;
				} else if (key == XK_f && (e.xkey.state & ControlMask)) {
					searching = 1;
				} else if (key == XK_BackSpace && searching) {
					size_t n = strlen(query);
					if (n)
						query[n - 1] = 0;
				} else if (len > 0 && !(e.xkey.state & (ControlMask|Mod1Mask|Mod4Mask)) &&
				           (unsigned char)text[0] >= 32 && text[0] != 127) {
					searching = 1;
					size_t n = strlen(query);
					if (n + len < sizeof query) {
						memcpy(query + n, text, len);
						query[n + len] = 0;
					}
				} else {
					if (!count)
						continue;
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
					continue;
				}
				current = 0;
				filter();
				if (!layout())
					return 1;
				redraw = 1;
			} else if (e.type == ButtonPress || e.type == MotionNotify) {
				int x = e.type == MotionNotify ? e.xmotion.x : e.xbutton.x;
				int y = e.type == MotionNotify ? e.xmotion.y : e.xbutton.y;
				int button = e.type == ButtonPress ? e.xbutton.button : 0;
				int index = previewat(x, y);
				int tag = workspaceat(x, y);
				if (button == Button1 && tag) {
					workspace = workspace == tag ? 0 : tag;
					current = 0;
					filter();
					if (!layout())
						return 1;
					redraw = 1;
					continue;
				}
				if (button == Button1 && y >= searchy && y < searchy + bh &&
				    x >= searchx && x < searchx + searchwidth) {
					searching = redraw = 1;
					continue;
				}
				if (!count)
					continue;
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
				Preview *p = items[current];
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
	originx = x;
	originy = y;
	unsigned long len;
	Pixmap *pixmap = (Pixmap *)property(root, XInternAtom(dpy, "_XROOTPMAP_ID", False), 32, &len);
	if (pixmap)
		wallpaper = *pixmap;
	XFree(pixmap);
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
	drw = drw_create(dpy, screen, root, width, height);
	const char *numberfonts[] = { "monospace:size=10:weight=regular" };
	numbers = drw_fontset_create(drw, numberfonts, LENGTH(numberfonts));
	if (!numbers || !drw_fontset_create(drw, fonts, LENGTH(fonts)))
		return 1;
	padding = drw->fonts->h / 2;
	bh = drw->fonts->h + 3 + padding;
	searchwidth = MIN(width - 2 * padding, 40 * padding);
	searchx = (width - searchwidth) / 2;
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
	signal(SIGALRM, stalled);
	alarm(5);
	XMapRaised(dpy, overlay);
	/* the shortcut can still own the keyboard until its key is released. */
	for (int attempt = 0; ; attempt++) {
		int status = XGrabKeyboard(dpy, overlay, False, GrabModeAsync, GrabModeAsync, CurrentTime);
		if (status == GrabSuccess)
			break;
		if (status != AlreadyGrabbed || attempt >= 30)
			return 0;
		nanosleep(&(struct timespec){.tv_nsec = 10000000}, NULL);
	}
	XSetClassHint(dpy, overlay, &hint);
	XSetErrorHandler(xerror);
	int result = run();
	XUngrabKeyboard(dpy, CurrentTime);
	XUnmapWindow(dpy, overlay);
	XFlush(dpy);
	free(items);
	free(windows);
	drw_scm_free(drw, normal, 3);
	drw_scm_free(drw, selected, 3);
	drw_fontset_free(numbers);
	drw_free(drw);
	XCloseDisplay(dpy);
	return result;
}
