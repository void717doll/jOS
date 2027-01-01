static Atom netwmicon;
static Client *tasks;
static Window pressedtask;
static int pressx;

/* task order is independent of both tiling and focus history. */
static int
sametask(Client *a, Client *b)
{
	return a == b || (a->mon == b->mon && a->group && a->group == b->group);
}

static void
addtask(Client *c)
{
	Client **link = &tasks;
	while (*link && !sametask(*link, c))
		link = &(*link)->tasknext;
	if (!*link)
		link = &tasks;
	c->tasknext = *link;
	*link = c;
}

static void
removetask(Client *c)
{
	Client **link = &tasks;
	while (*link && *link != c)
		link = &(*link)->tasknext;
	if (*link)
		*link = c->tasknext;
	if (pressedtask == c->win)
		pressedtask = None;
}

/* earlier restart files end after the last tab group. */
static int
savetasks(FILE *file)
{
	int end = 0;
	if (fwrite(&end, sizeof end, 1, file) != 1)
		return 0;
	for (Client *c = tasks; c; c = c->tasknext)
		if (fwrite(&c->win, sizeof c->win, 1, file) != 1)
			return 0;
	return 1;
}

static void
restoretasks(FILE *file)
{
	Window id;
	Client **next = &tasks;

	while (*next && fread(&id, sizeof id, 1, file) == 1) {
		Client **link = next;
		while (*link && (*link)->win != id)
			link = &(*link)->tasknext;
		if (!*link)
			continue;
		Client *c = *link;
		*link = c->tasknext;
		c->tasknext = *next;
		*next = c;
		next = &c->tasknext;
	}
}

static Window hoverclient, previewwin;
static Window previewitems[4];
static int previewcount, previewwidth;
static long long hoverdeadline;

static int
tagwidth(int i)
{
	return drw_fontset_getwidth(drw, tags[i]) + 2 * barpad;
}

static Client *
taskat(Monitor *m, int x)
{
	for (Client *c = m->clients; c; c = c->next)
		if (x >= c->titlex && x < c->titlex + c->titlew)
			return c;
	return NULL;
}

/* xlib returns one long per argb pixel, even on 64-bit systems. */
static void
loadicon(Client *c)
{
	Atom type;
	int format, size = MAX(1, bh - 2 * barpad);
	unsigned long n, left, *best = NULL;
	unsigned char *data = NULL;

	if (c->icon)
		XRenderFreePicture(dpy, c->icon);
	c->icon = None;
	if (XGetWindowProperty(dpy, c->win, netwmicon, 0, 1024 * 1024, False,
	                       XA_CARDINAL, &type, &format, &n, &left, &data) != Success)
		return;
	if (format == 32 && type == XA_CARDINAL) {
		unsigned long *p = (unsigned long *)data;
		while (n >= 2) {
			unsigned long w = p[0], h = p[1];
			if (!w || !h || w > (n - 2) / h)
				break;
			if (!best || (best[0] < size ? w > best[0] : w >= size && w < best[0]))
				best = p;
			p += 2 + w * h;
			n -= 2 + w * h;
		}
	}
	if (best) {
		Pixmap pix = XCreatePixmap(dpy, root, size, size, 32);
		GC gc = XCreateGC(dpy, pix, 0, NULL);
		XImage *image = XCreateImage(dpy, DefaultVisual(dpy, screen), 32, ZPixmap,
		                            0, NULL, size, size, 32, 0);
		image->data = ecalloc(size, image->bytes_per_line);
		for (int y = 0; y < size; y++)
			for (int x = 0; x < size; x++) {
				unsigned long pixel = best[2 + y * best[1] / size * best[0] + x * best[0] / size];
				unsigned int a = (pixel >> 24) & 255;
				unsigned int color = a << 24;
				for (int shift = 0; shift <= 16; shift += 8)
					color |= ((pixel >> shift & 255) * a / 255) << shift;
				XPutPixel(image, x, y, color);
			}
		XPutImage(dpy, pix, gc, image, 0, 0, 0, 0, size, size);
		c->icon = XRenderCreatePicture(dpy, pix, XRenderFindStandardFormat(dpy, PictStandardARGB32), 0, NULL);
		XDestroyImage(image);
		XFreeGC(dpy, gc);
		XFreePixmap(dpy, pix);
	}
	XFree(data);
}

static void
drawtask(Client *c, int x, int w)
{
	int size = MAX(1, bh - 2 * barpad);
	int selected = c->mon == selmon && c == selmon->sel;
	int labelx = bh + barpad;

	c->titlex = x;
	c->titlew = w;
	drw_setscheme(drw, scheme[SchemeNorm]);
	if (w < bh)
		return;
	if (c->icon) {
		XRenderComposite(dpy, PictOpOver, c->icon, None, drw_picture(drw), 0, 0, 0, 0,
		                 x + barpad, barpad, size, size);
	} else {
		const char *name = c->appclass ? XrmQuarkToString(c->appclass) : "";
		const char *symbol = "";
		if (c->scratch || !strcmp(name, "St"))
			symbol = "";
		else if (c->group == XrmStringToQuark("dolphin"))
			symbol = "";
		else if (c->ismpv)
			symbol = "";
		drw_text(drw, x, 0, bh, bh, MAX(0, (bh - (int)drw_fontset_getwidth(drw, symbol)) / 2), symbol, 0);
	}
	if (w > labelx + barpad)
		drw_text(drw, x + labelx, 0, w - labelx - barpad, bh, 0, c->barlabel, 0);
	if (selected) {
		drw_setscheme(drw, scheme[SchemeSel]);
		drw_rect(drw, x + barpad, bh - 2, w - 2 * barpad, 2, 1, 1);
	} else if (c->ishidden)
		drw_rect(drw, x + barpad, bh - 2, size, 1, 1, 0);
}

static void
drawtasks(Monitor *m, Client *first, int count, int x, int space)
{
	int slot = bh + barpad;
	int capacity = count;
	int more = 0;
	Window focused = m->sel ? m->sel->win : None;

	if (space / slot < count && count > 1) {
		more = MIN(space / 2, 2 * bh);
		capacity = MAX(1, (space - more) / slot);
		m->pages = (count + capacity - 1) / capacity;
		m->morex = x + space - more;
		space -= more;
	}
	if (m->barfocus != focused || m->taskpage >= m->pages) {
		int i = 0;
		m->taskpage = 0;
		for (Client *c = first; c; c = c->barnext, i++)
			if (c == m->sel)
				m->taskpage = i / capacity;
		m->barfocus = focused;
	}
	if (m->pages > 1) {
		char page[32];
		snprintf(page, sizeof page, "%d/%d", m->taskpage + 1, m->pages);
		drw_text(drw, m->morex, 0, more, bh, barpad, page, 0);
	}
	int skip = m->taskpage * capacity;
	for (int i = 0; i < skip; i++)
		first = first->barnext;
	int visible = MIN(capacity, count - skip);
	int share = space / visible, spare = 0, longlabels = 0;
	Client *c = first;
	for (int i = 0; i < visible; i++, c = c->barnext) {
		c->titlew = bh + 3 * barpad + drw_fontset_getwidth(drw, c->barlabel);
		if (c->titlew < share)
			spare += share - c->titlew;
		else
			longlabels++;
	}
	if (longlabels)
		share += spare / longlabels;
	c = first;
	for (int i = 0; i < visible; i++, c = c->barnext) {
		int width = MIN(c->titlew, share);
		if (share < 3 * bh)
			width = MIN(slot, share);
		drawtask(c, x, width);
		x += width;
	}
}

static void
hidepreview(void)
{
	if (previewwin)
		XDestroyWindow(dpy, previewwin);
	previewwin = hoverclient = None;
	hoverdeadline = 0;
}

static void
focustask(Client *c)
{
	c->ishidden = 0;
	c->mon->showdesktop = 0;
	setclientstate(c, NormalState);
	focus(c);
	arrange(c->mon);
}

static void
taskrelease(XEvent *e)
{
	XButtonEvent *ev = &e->xbutton;
	if (!pressedtask || ev->button != Button1)
		return;
	Client *c = wintoclient(pressedtask);
	pressedtask = None;
	if (!c || ev->window != c->mon->barwin || ev->y < 0 || ev->y >= bh)
		return;
	Client *target = taskat(c->mon, ev->x);
	if (!target)
		return;
	if (sametask(c, target)) {
		if (abs(ev->x - pressx) <= 5)
			focustask(c == selmon->sel && c->groupcount > 1 ? nextingroup(c) : c);
		return;
	}

	Client *moved = NULL, **tail = &moved, **link = &tasks;
	while (*link) {
		Client *item = *link;
		if (!sametask(c, item)) {
			link = &item->tasknext;
			continue;
		}
		*link = item->tasknext;
		*tail = item;
		tail = &item->tasknext;
	}
	for (link = &tasks; *link && !sametask(*link, target); link = &(*link)->tasknext);
	if (ev->x > pressx)
		while (*link && sametask(*link, target))
			link = &(*link)->tasknext;
	*tail = *link;
	*link = moved;
	drawbar(c->mon);
}

static void
previewclick(XButtonEvent *ev)
{
	/* the group order can change while the thumbnails are frozen. */
	int index = ev->x / previewwidth;
	Client *c = ev->x >= 0 && index < previewcount ? wintoclient(previewitems[index]) : NULL;

	hidepreview();
	if (!c || !ISTAGVISIBLE(c))
		return;
	if (ev->button == Button1)
		focustask(c);
	else if (ev->button == Button2)
		sendevent(c->win, wmatom[WMDelete], NoEventMask, wmatom[WMDelete], CurrentTime, 0, 0, 0);
}

static long long
milliseconds(void)
{
	struct timespec now;
	clock_gettime(CLOCK_MONOTONIC, &now);
	return now.tv_sec * 1000LL + now.tv_nsec / 1000000;
}

static void
hoverbar(Monitor *m, XMotionEvent *ev)
{
	if (ev->window != m->barwin)
		return;
	Client *c = taskat(m, ev->x);
	if (c && hoverclient == c->win) {
		if (previewwin)
			hoverdeadline = 0;
		return;
	}
	hidepreview();
	if (c && !(ev->state & (Button1Mask|Button2Mask|Button3Mask))) {
		hoverclient = c->win;
		hoverdeadline = milliseconds() + 250;
	}
}

static void
showpreview(void)
{
	Client *c = wintoclient(hoverclient);
	hoverdeadline = 0;
	if (!c || !c->titlew || !c->mon->showbar) {
		hidepreview();
		return;
	}
	Monitor *m = c->mon;
	int count = MIN(c->groupcount, (int)LENGTH(previewitems));
	int cell = MIN(240, (m->ww - 2) / count);
	if (cell <= 2 * barpad)
		return;
	previewcount = count;
	previewwidth = cell;
	int w = cell * count, h = cell * 9 / 16 + bh + barpad;
	int x = m->wx + c->titlex + (c->titlew - w) / 2;
	int y = m->topbar ? m->by + bh + barpad : m->by - h - barpad - 2;
	x = MAX(m->wx, MIN(x, m->wx + m->ww - w - 2));
	Drw canvas = *drw;
	canvas.drawable = XCreatePixmap(dpy, root, w, h, DefaultDepth(dpy, screen));
	drw_setscheme(&canvas, scheme[SchemeNorm]);
	drw_rect(&canvas, 0, 0, w, h, 1, 1);
	Picture dst = XRenderCreatePicture(dpy, canvas.drawable,
	              XRenderFindVisualFormat(dpy, DefaultVisual(dpy, screen)), 0, NULL);

	/* a client can disappear between querying its visual and capturing it. */
	XSetErrorHandler(xerrordummy);
	for (int i = 0; i < count; i++, c = nextingroup(c)) {
		XWindowAttributes wa;
		int start = i * cell;
		previewitems[i] = c->win;
		drw_text(&canvas, start, h - bh, cell - barpad, bh, barpad, c->name, 0);
		if (!XGetWindowAttributes(dpy, c->win, &wa) || wa.map_state != IsViewable)
			continue;
		double scale = MAX(1.0, MAX((double)wa.width / (cell - 2 * barpad),
		                           (double)wa.height / (h - bh - barpad)));
		int pw = MAX(1, wa.width / scale), ph = MAX(1, wa.height / scale);
		drw_snapshot(dpy, c->win, XRenderFindVisualFormat(dpy, wa.visual), dst,
		             start + (cell - pw) / 2, (h - bh + barpad - ph) / 2, pw, ph, scale);
	}
	XSync(dpy, False);
	XSetErrorHandler(xerror);
	XRenderFreePicture(dpy, dst);
	XSetWindowAttributes attrs = {.override_redirect = True, .background_pixmap = canvas.drawable,
	                             .event_mask = ButtonPressMask|EnterWindowMask|LeaveWindowMask,
	                             .border_pixel = scheme[SchemeNorm][ColBorder].pixel};
	previewwin = XCreateWindow(dpy, root, x, y, w, h, 1, CopyFromParent, InputOutput,
	                           CopyFromParent, CWOverrideRedirect|CWBackPixmap|CWBorderPixel|CWEventMask, &attrs);
	XFreePixmap(dpy, canvas.drawable);
	XSetClassHint(dpy, previewwin, &(XClassHint){"dwm-preview", "dwm-preview"});
	XMapRaised(dpy, previewwin);
}
