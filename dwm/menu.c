#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <locale.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <X11/Xft/Xft.h>
#include <X11/Xutil.h>
#include <X11/extensions/Xinerama.h>
#include "drw.h"
#include "util.h"
#include "appearance.h"

enum { Icon = 16, Pad = 6, MaxRows = 8 };
typedef struct {
	char *label, *terms, *target;
	unsigned char *pixels;
} Item;

static Item *items, **matches;
static int count, found, current, first, lines = MaxRows, row, width;
static int apps, insensitive, closable;
static char query[1024], *prompt = "";
static Drw *drw;
static Window win;
static Atom utf8;
static Clr *normal, *selected;
static XImage *icon;

static void
readitems(void)
{
	char *line = NULL, *fields;
	size_t size = 0;
	int capacity = 0;
	Item *item;

	while (getline(&line, &size, stdin) >= 0) {
		line[strcspn(line, "\r\n")] = 0;
		if (!*line)
			continue;
		if (count == capacity) {
			capacity = capacity ? capacity * 2 : 64;
			items = reallocarray(items, capacity, sizeof *items);
			if (!items)
				die("reallocarray:");
		}
		item = &items[count++];
		item->label = item->terms = strdup(line);
		if (!item->label)
			die("strdup:");
		if (apps) {
			fields = item->label;
			strsep(&fields, "\t");
			item->terms = strsep(&fields, "\t");
			item->target = fields;
			item->pixels = ecalloc(Icon * Icon, 4);
			if (!fields || fread(item->pixels, 4, Icon * Icon, stdin) != Icon * Icon)
				die("invalid launcher input");
		}
	}
	free(line);
	if (!count)
		exit(1);
	matches = ecalloc(count, sizeof *matches);
}

static void
filter(void)
{
	char copy[sizeof query], *words, *word;
	int i, n;
	Item *item;

	found = current = first = 0;
	if (apps && query[0] == '>')
		return;
	for (i = 0; i < count; i++)
		matches[found++] = &items[i];
	words = strcpy(copy, query);
	while ((word = strsep(&words, " \t"))) {
		if (!*word)
			continue;
		for (i = n = 0; i < found; i++) {
			item = matches[i];
			if (insensitive ? strcasestr(item->terms, word) : strstr(item->terms, word))
				matches[n++] = item;
		}
		found = n;
	}
	if (apps && *query) {
		for (i = n = 0; i < found; i++) {
			item = matches[i];
			if (strncasecmp(item->label, query, strlen(query)))
				continue;
			memmove(matches + n + 1, matches + n, (i - n) * sizeof *matches);
			matches[n++] = item;
			if (!strcasecmp(item->label, query))
				current = n - 1;
		}
	}
}

static void
drawicon(unsigned char *rgba, int y)
{
	XRenderColor bg = drw->scheme[ColBg].color;
	int channels[] = { bg.red >> 8, bg.green >> 8, bg.blue >> 8 };
	int i, j, alpha, pixel;

	for (i = 0; i < Icon * Icon; i++, rgba += 4) {
		alpha = rgba[3];
		for (j = pixel = 0; j < 3; j++)
			pixel = pixel * 256 + (rgba[j] * alpha + channels[j] * (255 - alpha)) / 255;
		XPutPixel(icon, i % Icon, i / Icon, pixel);
	}
	XPutImage(drw->dpy, drw->drawable, drw->gc, icon, 0, 0, Pad, y + (row - Icon) / 2, Icon, Icon);
}

static void
draw(void)
{
	int i, y;

	first = MAX(0, MIN(first, current));
	if (current >= first + lines)
		first = current - lines + 1;
	drw_setscheme(drw, normal);
	drw_rect(drw, 0, 0, width, drw->h, 1, 1);
	drw_text(drw, 0, 0, width - Pad, row, Pad, *query ? query : prompt, 0);
	XSetForeground(drw->dpy, drw->gc, normal[ColBorder].pixel);
	XDrawLine(drw->dpy, drw->drawable, drw->gc, 0, row - 1, width, row - 1);
	for (i = first; i < MIN(found, first + lines); i++) {
		y = (1 + i - first) * row;
		drw_setscheme(drw, i == current ? selected : normal);
		drw_text(drw, 0, y, width - (closable ? 26 : 0), row, apps ? Icon + 2 * Pad : Pad, matches[i]->label, 0);
		if (apps)
			drawicon(matches[i]->pixels, y);
		if (closable)
			drw_text(drw, width - 26, y, 26, row, 7, "×", 0);
	}
	drw_map(drw, win, 0, 0, width, drw->h);
}

static void
accept(int closeitem)
{
	char *target;

	if (apps && query[0] == '>' && query[1]) {
		XCloseDisplay(drw->dpy);
		execlp(getenv("SHELL") ? getenv("SHELL") : "/bin/sh", "sh", "-c", query + 1, (char *)NULL);
		die("shell:");
	}
	if (!found)
		return;
	if (!apps) {
		puts(matches[current]->label);
		exit(closeitem ? 2 : 0);
	}
	XCloseDisplay(drw->dpy);
	target = matches[current]->target;
	if (*target == '/')
		execlp("gio", "gio", "launch", target, (char *)NULL);
	else
		execlp(target, target, (char *)NULL);
	die("launch:");
}

static void
keypress(XKeyEvent *event, XIC input)
{
	char buf[64];
	int length = strlen(query), n;
	KeySym key;
	Status status;

	if (input) {
		n = Xutf8LookupString(input, event, buf, sizeof buf, &key, &status);
		if (status == XLookupChars)
			key = NoSymbol;
		if (status == XBufferOverflow || status == XLookupNone)
			return;
	} else
		n = XLookupString(event, buf, sizeof buf, &key, NULL);
	if (event->state & ControlMask) {
		switch (key) {
		case XK_BackSpace:
			while (length && strchr(" \t", query[length - 1]))
				length--;
			while (length && !strchr(" \t", query[length - 1]))
				length--;
			query[length] = 0;
			filter();
			return;
		case XK_v:
			XConvertSelection(drw->dpy, XInternAtom(drw->dpy, "CLIPBOARD", False),
			                  utf8, utf8, win, event->time);
			return;
		case XK_n: key = XK_Down; break;
		case XK_p: key = XK_Up; break;
		case XK_g: exit(1);
		case XK_q: if (closable) accept(1); return;
		case XK_u: query[0] = 0; filter(); return;
		default: return;
		}
	}
	switch (key) {
	case XK_Escape: case XK_Super_L: case XK_Super_R: exit(1);
	case XK_Return: case XK_KP_Enter: accept(0); return;
	case XK_Up: current--; break;
	case XK_Down: current++; break;
	case XK_Page_Up: current -= lines; break;
	case XK_Page_Down: current += lines; break;
	case XK_Tab:
		if (found && (!apps || matches[current]->label[0] != '>'))
			snprintf(query, sizeof query, "%s", matches[current]->label);
		filter();
		break;
	case XK_BackSpace:
		if (length) {
			do length--; while (length && (query[length] & 0xc0) == 0x80);
			query[length] = 0;
			filter();
		}
		break;
	default:
		if (n > 0 && (unsigned char)buf[0] >= 32 && length + n < sizeof query) {
			memcpy(query + length, buf, n);
			query[length + n] = 0;
			filter();
		}
	}
}

#include "panel.c"

int
main(int argc, char **argv)
{
	int i, screen, monitor = -1, screens, x = 0, y = 0, w, h, hit;
	char colors[5][8], instance[48];
	int panel = 0;
	const char *palette = getenv("DWM_PALETTE");
	const char *base[] = { colors[0], colors[1], colors[2] };
	const char *active[] = { colors[3], colors[4], colors[2] };
	Display *dpy;
	XineramaScreenInfo *areas;
	XClassHint hint = { "dusk-menu", "Dusk-menu" };
	XEvent ev;
	XIM im;
	XIC input = NULL;
	Atom delete;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-i"))
			insensitive = 1;
		else if (!strcmp(argv[i], "-close"))
			closable = 1;
		else if (!strcmp(argv[i], "--panel") && i + 1 < argc) {
			panel = 1;
			prompt = argv[++i];
			snprintf(instance, sizeof instance, "dwm-%s", prompt);
			hint = (XClassHint){ instance, instance };
		} else if (!strcmp(argv[i], "--apps")) {
			apps = insensitive = 1;
			prompt = "applications";
			hint = (XClassHint){ "dwm-launcher", "Dwm-launcher" };
		} else if (!strcmp(argv[i], "-p") && i + 1 < argc)
			prompt = argv[++i];
		else if (!strcmp(argv[i], "-m") && i + 1 < argc)
			monitor = atoi(argv[++i]);
		else if (!strcmp(argv[i], "-l") && i + 1 < argc)
			lines = atoi(argv[++i]);
		else
			die("usage: dusk-menu [-i] [-close] [-p prompt] [-m monitor] [-l lines]");
	}
	if (panel) {
		setvbuf(stdin, NULL, _IONBF, 0);
		if (apps || !(count = readpanel()))
			return 1;
	} else
		readitems();
	setlocale(LC_CTYPE, "");
	if (!(dpy = XOpenDisplay(NULL)))
		die("cannot open display");
	screen = DefaultScreen(dpy);
	w = DisplayWidth(dpy, screen);
	h = DisplayHeight(dpy, screen);
	areas = XineramaQueryScreens(dpy, &screens);
	if (areas) {
		if (monitor < 0 || monitor >= screens)
			monitor = 0;
		x = areas[monitor].x_org;
		y = areas[monitor].y_org;
		w = areas[monitor].width;
		h = areas[monitor].height;
		XFree(areas);
	}
	drw = drw_create(dpy, screen, RootWindow(dpy, screen), 1, 1);
	if (!drw_fontset_create(drw, fonts, 1))
		die("cannot load fonts");
	row = drw->fonts->h + 4;
	lines = MIN(lines, MaxRows);
	lines = MAX(1, MIN(lines, MIN(count, h / row - 2)));
	width = MIN(w, 420);
	if (panel) {
		lines = count - 1;
		if (!strcmp(prompt, "weather"))
			width = MIN(w, 560);
	}
	drw_resize(drw, width, (lines + 1) * row);
	if (palette && sscanf(palette, "%7s %7s %7s %7s %7s", colors[0], colors[1],
	                      colors[2], colors[3], colors[4]) == 5) {
		normal = drw_scm_create(drw, base, 3);
		selected = drw_scm_create(drw, active, 3);
	} else {
		normal = drw_scm_create(drw, titlecolors[0], 3);
		selected = drw_scm_create(drw, titlecolors[1], 3);
	}
	if (apps) {
		icon = XCreateImage(dpy, DefaultVisual(dpy, screen), DefaultDepth(dpy, screen),
		                    ZPixmap, 0, ecalloc(Icon * Icon, 4), Icon, Icon, 32, 0);
		if (!icon)
			die("cannot create launcher icon");
	}
	win = XCreateSimpleWindow(dpy, drw->root, x + (w - width) / 2, y + (h - (int)drw->h) / 2,
	                          width, drw->h, 0, normal[ColBorder].pixel, normal[ColBg].pixel);
	XSetClassHint(dpy, win, &hint);
	XStoreName(dpy, win, prompt);
	utf8 = XInternAtom(dpy, "UTF8_STRING", False);
	delete = XInternAtom(dpy, "WM_DELETE_WINDOW", False);
	XSetWMProtocols(dpy, win, &delete, 1);
	XSelectInput(dpy, win, ExposureMask | KeyPressMask | ButtonPressMask | PointerMotionMask | FocusChangeMask);
	if (panel) {
		XMapRaised(dpy, win);
		runpanel(delete);
		return 0;
	}
	im = XOpenIM(dpy, NULL, NULL, NULL);
	if (im)
		input = XCreateIC(im, XNInputStyle, XIMPreeditNothing | XIMStatusNothing, XNClientWindow, win, NULL);
	filter();
	XMapRaised(dpy, win);
	for (;;) {
		XNextEvent(dpy, &ev);
		if (XFilterEvent(&ev, None))
			continue;
		switch (ev.type) {
		case ClientMessage:
			if (ev.xclient.data.l[0] == delete)
				return 1;
			continue;
		case FocusOut:
			/* mapping under the pointer can send a synthetic focus transition. */
			if (ev.xfocus.mode == NotifyNormal && ev.xfocus.detail != NotifyPointer)
				return 1;
			continue;
		case Expose:
			if (ev.xexpose.count)
				continue;
			break;
		case SelectionNotify: {
			Atom type;
			int format;
			unsigned long size, rest;
			unsigned char *data;
			if (ev.xselection.property != utf8 ||
			    XGetWindowProperty(dpy, win, utf8, 0, sizeof query / 4, True, utf8,
			                       &type, &format, &size, &rest, &data) != Success)
				continue;
			if (type == utf8 && format == 8 && !rest && size + strlen(query) < sizeof query) {
				data[strcspn((char *)data, "\r\n")] = 0;
				strcat(query, (char *)data);
				filter();
			}
			XFree(data);
			break;
		}
		case KeyPress:
			keypress(&ev.xkey, input);
			break;
		case MotionNotify:
			hit = first + ev.xmotion.y / row - 1;
			if (hit < first || hit >= found || hit == current)
				continue;
			current = hit;
			break;
		case ButtonPress:
			if (ev.xbutton.button == Button3)
				return 1;
			if (ev.xbutton.button == Button4 || ev.xbutton.button == Button5) {
				current += ev.xbutton.button == Button4 ? -1 : 1;
				break;
			}
			hit = first + ev.xbutton.y / row - 1;
			if (hit >= first && hit < found) {
				current = hit;
				if (closable && (ev.xbutton.button == Button2 || ev.xbutton.x >= width - 26))
					accept(1);
				else if (ev.xbutton.button == Button1)
					accept(0);
			}
			break;
		default: continue;
		}
		current = MAX(0, MIN(current, found - 1));
		draw();
	}
}
