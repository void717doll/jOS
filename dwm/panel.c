/* included by menu.c to share its window, font and palette */
enum { PanelRows = 12, PanelCols = 7 };
typedef struct {
	char *action, *text;
	int highlight;
} Cell;

static Cell cells[PanelRows][PanelCols];
static int columns[PanelRows];
static char *rows[PanelRows];

static int
readpanel(void)
{
	char *line = NULL, *field, *rest;
	size_t size = 0;
	int i, j;
	Cell *cell;

	for (i = 0; getline(&line, &size, stdin) >= 0; i++) {
		line[strcspn(line, "\n")] = 0;
		if (!*line)
			break;
		if (i == PanelRows)
			die("too many panel rows");
		free(rows[i]);
		rest = rows[i] = line;
		line = NULL;
		size = 0;
		for (j = 0; (field = strsep(&rest, "\t")); j++) {
			if (j == PanelCols || !*field)
				die("invalid panel cell");
			cell = &cells[i][j];
			cell->highlight = *field++ == '*';
			cell->action = strsep(&field, ":");
			if (!field)
				die("missing panel label");
			cell->text = field;
		}
		columns[i] = j;
	}
	free(line);
	return i;
}

static void
drawpanel(void)
{
	int i, j, x, w, pad;
	Cell *cell;

	drw_setscheme(drw, normal);
	drw_rect(drw, 0, 0, width, drw->h, 1, 1);
	for (i = 0; i < count; i++) {
		for (j = 0; j < columns[i]; j++) {
			cell = &cells[i][j];
			x = width * j / columns[i];
			w = width * (j + 1) / columns[i] - x;
			pad = Pad;
			if (columns[i] > 1)
				pad = MAX(Pad, (w - (int)drw_fontset_getwidth(drw, cell->text)) / 2);
			drw_setscheme(drw, cell->highlight ? selected : normal);
			drw_text(drw, x, i * row, w, row, pad, cell->text, 0);
		}
	}
	drw_map(drw, win, 0, 0, width, drw->h);
}

static void
runpanel(Atom delete)
{
	Display *dpy = drw->dpy;
	struct pollfd fds[] = { { ConnectionNumber(dpy), POLLIN, 0 }, { STDIN_FILENO, POLLIN, 0 } };
	XEvent ev;
	int i, j, height;
	const char *action;

	drawpanel();
	for (;;) {
		if (!XPending(dpy)) {
			if (poll(fds, LENGTH(fds), -1) < 0) {
				if (errno == EINTR)
					continue;
				die("poll:");
			}
			if (fds[1].revents) {
				if (!(count = readpanel()))
					return;
				height = count * row;
				if (height != drw->h) {
					drw_resize(drw, width, height);
					XResizeWindow(dpy, win, width, height);
				}
				drawpanel();
			}
			continue;
		}
		XNextEvent(dpy, &ev);
		action = NULL;
		switch (ev.type) {
		case ClientMessage:
			if (ev.xclient.data.l[0] == delete)
				return;
			break;
		case FocusOut:
			if (ev.xfocus.mode == NotifyNormal && ev.xfocus.detail != NotifyPointer)
				return;
			break;
		case Expose:
			if (!ev.xexpose.count)
				drw_map(drw, win, 0, 0, width, drw->h);
			break;
		case KeyPress:
			action = XKeysymToString(XLookupKeysym(&ev.xkey, 0));
			if (action && (!strcmp(action, "Escape") || !strcmp(action, "q")))
				return;
			break;
		case ButtonPress:
			if (ev.xbutton.button == Button3)
				return;
			if (ev.xbutton.button == Button4 || ev.xbutton.button == Button5)
				action = ev.xbutton.button == Button4 ? "Up" : "Down";
			i = ev.xbutton.y / row;
			if (ev.xbutton.button == Button1 && i >= 0 && i < count &&
			    ev.xbutton.x >= 0 && ev.xbutton.x < width) {
				j = ev.xbutton.x * columns[i] / width;
				action = cells[i][j].action;
			}
			break;
		}
		if (action && *action) {
			puts(action);
			fflush(stdout);
		}
	}
}
