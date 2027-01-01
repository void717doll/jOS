/* tabs share one layout position. each application stays a top-level x11 client. */
static Client *
activetab(Tabs *t)
{
	return t->items[t->selected];
}

static void
tabrange(Client *c, int *first, int *count)
{
	Tabs *t = c->tabs;

	*count = MIN(t->count, MAX(1, c->w / 100));
	*first = MIN(t->count - *count, MAX(0, t->selected - *count / 2));
}

static void
drawtabs(Client *c, int selected)
{
	int first, count;
	Tabs *t = c->tabs;

	tabrange(c, &first, &count);
	if (drw->w < (unsigned int)c->w || drw->h < titlebarheight)
		drw_resize(drw, MAX(drw->w, c->w), MAX(drw->h, titlebarheight));
	for (int i = 0; i < count; i++) {
		int x = i * c->w / count, w = (i + 1) * c->w / count - x;
		Client *tab = t->items[first + i];
		drw_setscheme(drw, titlescheme[tab == c && selected]);
		drw_text(drw, x, 0, w, titlebarheight, MIN(w / 4, 2 * barpad), tab->name, 0);
		if (tab->isurgent || (tab == c && !selected)) {
			drw_setscheme(drw, titlescheme[1]);
			drw_rect(drw, x, titlebarheight - 2, w, 2, 1, 1);
		}
	}
	drw_map(drw, c->titlebar, 0, 0, c->w, titlebarheight);
	c->tabwidth = c->w;
}

static const struct {
	unsigned int mask;
	KeySym key;
	int step;
} tabkeys[] = {
	{ ControlMask, XK_Tab, 1 }, { ControlMask|ShiftMask, XK_Tab, -1 },
	{ ControlMask, XK_Page_Down, 1 }, { ControlMask, XK_Page_Up, -1 },
	{ Mod4Mask|ShiftMask, XK_Right, 1 }, { Mod4Mask|ShiftMask, XK_Left, -1 },
	{ ControlMask|ShiftMask, XK_l, 1 }, { ControlMask|ShiftMask, XK_h, -1 },
	{ ControlMask|ShiftMask, XK_k, 1 }, { ControlMask|ShiftMask, XK_j, -1 },
	{ ControlMask|ShiftMask, XK_w, 0 }, { ControlMask, XK_F4, 0 },
	{ ControlMask, XK_1, 0 }, { ControlMask, XK_2, 0 }, { ControlMask, XK_3, 0 },
	{ ControlMask, XK_4, 0 }, { ControlMask, XK_5, 0 }, { ControlMask, XK_6, 0 },
	{ ControlMask, XK_7, 0 }, { ControlMask, XK_8, 0 }, { ControlMask, XK_9, 0 },
	{ ControlMask, XK_0, 0 },
};

static void
grabtabkeys(Client *c)
{
	unsigned int locks[] = {0, LockMask, numlockmask, numlockmask|LockMask};

	XUngrabKey(dpy, AnyKey, AnyModifier, c->win);
	if (!HASTABS(c))
		return;
	for (size_t i = 0; i < LENGTH(tabkeys); i++) {
		KeyCode code = XKeysymToKeycode(dpy, tabkeys[i].key);
		if (code)
			for (size_t j = 0; j < LENGTH(locks); j++)
				XGrabKey(dpy, code, tabkeys[i].mask | locks[j], c->win,
				         False, GrabModeAsync, GrabModeAsync);
	}
}

static void
addtab(Tabs *t, Client *c)
{
	Client **items = realloc(t->items, (t->count + 1) * sizeof *items);
	if (!items)
		die("dwm: allocating tabs:");
	t->items = items;
	t->items[t->count++] = c;
	c->tabs = t;
	c->tabwidth = 0;
	grabtabkeys(c);
}

/* keep the position and split weight of a tile when its visible window changes. */
static void
swaptiles(Client *c, Client *other)
{
	Client **a, **b, *next;
	float weight = c->tileweight;

	for (a = &c->mon->clients; *a != c; a = &(*a)->next);
	for (b = &c->mon->clients; *b != other; b = &(*b)->next);
	*a = other;
	*b = c;
	next = c->next;
	c->next = other->next;
	other->next = next;
	c->tileweight = other->tileweight;
	other->tileweight = weight;
}

static void
selecttab(Tabs *t, int index)
{
	Client *old = activetab(t), *c = t->items[index];

	if (old == c)
		return;
	swaptiles(old, c);
	t->selected = index;
	c->isfloating = old->isfullscreen ? old->oldstate : old->isfloating;
	c->x = old->isfullscreen ? old->fsx : old->x;
	c->y = old->isfullscreen ? old->fsy : old->y;
	c->w = old->isfullscreen ? old->fsw : old->w;
	c->h = old->isfullscreen ? old->fsh : old->h;
	c->floatvalid = old->floatvalid;
	c->floatx = old->floatx; c->floaty = old->floaty;
	c->floatw = old->floatw; c->floath = old->floath;
	c->snapmode = old->snapmode;
	c->savedfloating = old->savedfloating;
	c->savedx = old->savedx; c->savedy = old->savedy;
	c->savedw = old->savedw; c->savedh = old->savedh;
	c->tabwidth = 0;
	updateframe(c);
}

static void
removetab(Client *c, int destroyed)
{
	Tabs *t = c->tabs;
	int i = 0;

	while (t->items[i] != c)
		i++;
	if (i == t->selected) {
		selecttab(t, (i + 1) % t->count);
		Client *next = activetab(t);
		if (c == c->mon->sel) {
			detachstack(next);
			attachstack(next);
		}
		if (c->ishidden) {
			next->ishidden = 1;
			setclientstate(next, IconicState);
		}
	}
	if (i < t->selected)
		t->selected--;
	t->count--;
	memmove(t->items + i, t->items + i + 1, (t->count - i) * sizeof *t->items);
	c->tabs = NULL;
	c->paintedheight = 0;
	if (!destroyed)
		grabtabkeys(c);
	Client *remaining = activetab(t);
	remaining->tabwidth = 0;
	if (t->count == 1) {
		remaining->tabs = NULL;
		remaining->paintedheight = 0;
		grabtabkeys(remaining);
		free(t->items);
		free(t);
	}
}

static Client *
swallowingterminal(Client *c)
{
#ifdef __linux__
	Client *term = c->mon->sel;
	XrmQuark st = XrmStringToQuark("St");

	if (!term || term->appclass != st || term->tabs || term->isfullscreen ||
	    !ISVISIBLE(term) || c->appclass == st || c->dialog || c->scratch || c->isfullscreen)
		return NULL;

	unsigned long parent = getatomprop(term, netwmpid);
	unsigned long pid = getatomprop(c, netwmpid);
	if (parent <= 1 || pid == parent)
		return NULL;
	for (int depth = 0; pid > 1 && depth < 64; depth++) {
		char path[64], line[256];
		snprintf(path, sizeof path, "/proc/%lu/status", pid);
		FILE *file = fopen(path, "r");
		if (!file)
			break;
		pid = 0;
		while (fgets(line, sizeof line, file))
			if (sscanf(line, "PPid: %lu", &pid) == 1)
				break;
		fclose(file);
		if (pid == parent)
			return term;
	}
#endif
	return NULL;
}

static void
jointab(Client *target, Client *c, int activate)
{
	Tabs *t = target->tabs;

	if (!t) {
		t = ecalloc(1, sizeof *t);
		addtab(t, target);
	}
	addtab(t, c);
	updateclientdesktop(target);
	target->tabwidth = 0;
	if (activate)
		selecttab(t, t->count - 1);
	focus(activetab(t));
	arrange(c->mon);
}

static void
grouptabs(const Arg *arg)
{
	Client *c = selmon->sel, *other;
	if (!c || c->isfullscreen || c->dialog || c->scratch || SWALLOWED(c))
		return;
	other = c;
	do {
		other = other->next ? other->next : selmon->clients;
		if (other == c)
			return;
	} while (!ISVISIBLE(other) || other->isfullscreen || other->dialog || other->scratch || SWALLOWED(other) ||
	         (c->tabs && other->tabs) ||
	         (!c->isfloating && selmon->lt[selmon->sellt]->arrange && other->isfloating));

	if (other->tabs)
		jointab(other, c, 1);
	else
		jointab(c, other, 0);
}

static void
ungrouptab(const Arg *arg)
{
	Client *c = selmon->sel;
	if (!c || !c->tabs || c->isfullscreen)
		return;
	removetab(c, 0);
	if (c->isfloating || !selmon->lt[selmon->sellt]->arrange)
		resizefloatingclient(c, c->x + titleheight(c), c->y + titleheight(c), c->w, c->h);
	focus(c);
	arrange(selmon);
}

static int
tabindexat(Client *c, int x)
{
	int first, count;

	tabrange(c, &first, &count);
	return first + ((x + 1) * count - 1) / c->w;
}

static void
movetab(Client *c, int index)
{
	Tabs *t = c->tabs;
	int from = t->selected;

	if (index < from)
		memmove(t->items + index + 1, t->items + index, (from - index) * sizeof *t->items);
	else if (index > from)
		memmove(t->items + from, t->items + from + 1, (index - from) * sizeof *t->items);
	t->items[index] = c;
	t->selected = index;
	c->tabwidth = 0;
	drawtitlebar(c);
}

static int
droptab(Client *c, int x, int y)
{
	Monitor *m = c->mon;

	if (c->dialog || c->scratch || SWALLOWED(c))
		return 0;
	for (Client *target = m->stack; target; target = target->snext) {
		if (!ISVISIBLE(target) || (target == c && !c->tabs))
			continue;
		int dx = x - target->x - target->bw;
		if (dx < 0 || dx >= target->w || y < target->y || y >= target->y + HEIGHT(target))
			continue;
		if (!target->titlemapped || target->dialog || target->scratch || SWALLOWED(target) || y >= target->y + titleheight(target))
			break;
		if (target == c) {
			movetab(c, tabindexat(c, dx));
		} else {
			if (c->tabs)
				removetab(c, 0);
			jointab(target, c, 1);
		}
		return 1;
	}
	if (!c->tabs)
		return 0;
	removetab(c, 0);
	if (c->isfloating || !m->lt[m->sellt]->arrange) {
		c->snapmode = 0;
		resizefloatingclient(c, MIN(x - c->w / 2, m->wx + m->ww - WIDTH(c)),
		                     MIN(y - titleheight(c) / 2, m->wy + m->wh - HEIGHT(c)), c->w, c->h);
	}
	focus(c);
	arrange(m);
	return 1;
}

static int
tabkey(Client *c, KeySym key, unsigned int mask)
{
	Tabs *t = c->tabs;
	for (size_t i = 0; i < LENGTH(tabkeys); i++) {
		if (key != tabkeys[i].key || mask != tabkeys[i].mask)
			continue;
		int index = (t->selected + tabkeys[i].step + t->count) % t->count;
		if (key == XK_w || key == XK_F4) {
			killclient(NULL);
		} else if (key == XK_j || key == XK_k) {
			movetab(c, index);
		} else {
			if (key >= XK_0 && key <= XK_9)
				index = key == XK_0 ? 9 : key - XK_1;
			if (index < t->count)
				focus(t->items[index]);
		}
		return 1;
	}
	return 0;
}

static int
tabclick(Client *c, XButtonEvent *ev)
{
	Tabs *t = c->tabs;
	int index;

	if (ev->x < 0 || ev->x >= c->w)
		return 1;
	index = tabindexat(c, ev->x);
	if (ev->button == Button4 || ev->button == Button5)
		index = (t->selected + (ev->button == Button4 ? -1 : 1) + t->count) % t->count;
	else if (ev->button == Button2) {
		sendevent(t->items[index]->win, wmatom[WMDelete], NoEventMask, wmatom[WMDelete], CurrentTime, 0, 0, 0);
		return 1;
	} else if (ev->button == Button3) {
		focus(t->items[index]);
		ungrouptab(NULL);
		return 1;
	} else if (ev->button == Button1) {
		focus(t->items[index]);
		movemouse(&(Arg){.v = ev});
		return 1;
	} else
		return 0;
	focus(t->items[index]);
	return 1;
}

/* append groups after the monitor records so older sessions can still restart. */
static int
savetabs(FILE *file)
{
	SavedMonitor end = {.count = -1};

	if (fwrite(&end, sizeof end, 1, file) != 1)
		return 0;
	for (Monitor *m = mons; m; m = m->next)
		for (Client *c = m->clients; c; c = c->next) {
			Tabs *t = c->tabs;
			if (!t || c != activetab(t))
				continue;
			/* a negative pair keeps app shortcuts intact across restart. */
			int count = t->swallowed ? -2 : t->count;
			if (fwrite(&count, sizeof count, 1, file) != 1 ||
			    fwrite(&c->win, sizeof c->win, 1, file) != 1)
				return 0;
			for (int i = 0; i < t->count; i++)
				if (fwrite(&t->items[i]->win, sizeof(Window), 1, file) != 1)
					return 0;
		}
	return 1;
}

static void
restoretabs(FILE *file)
{
	int n;
	Window active, id;

	while (fread(&n, sizeof n, 1, file) == 1 && (n == -2 || (n >= 2 && n <= 65535)) &&
	       fread(&active, sizeof active, 1, file) == 1) {
		Tabs *t = ecalloc(1, sizeof *t);
		if (n == -2) {
			t->swallowed = 1;
			n = 2;
		}
		for (int i = 0; i < n; i++) {
			if (fread(&id, sizeof id, 1, file) != 1)
				break;
			Client *c = wintoclient(id);
			if (!c || c->tabs || (t->count && c->mon != t->items[0]->mon))
				continue;
			if (id == active)
				t->selected = t->count;
			addtab(t, c);
		}
		if (t->count < 2) {
			if (t->count) {
				t->items[0]->tabs = NULL;
				grabtabkeys(t->items[0]);
			}
			free(t->items);
			free(t);
		}
	}
}
