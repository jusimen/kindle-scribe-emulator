/* Minimal portrait X11 window manager for the virtual display. The firmware's
 * awesome extension expects a physical EPDC. KPP still draws every window,
 * including its chrome and dialogs, and handles all input and navigation.
 */
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/Xatom.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { WIDTH = 1860, HEIGHT = 2480, STATUS = 101 };
static Display *d;
static Window root;
static Window status, search, tools, task;
static int show_bars;

/* Keep focus with the text owner while the keyboard moves under the
 * pointer. X's PointerRoot fallback would focus the keyboard itself,
 * blurring the field and repeatedly hiding and reopening the keyboard. */
struct client {
    Window window;
    struct client *previous;
};
static struct client *focused;

static int unlink_client(Window w) {
    struct client **link = &focused;
    while (*link && (*link)->window != w) link = &(*link)->previous;
    if (!*link) return 0;
    struct client *old = *link;
    *link = old->previous;
    free(old);
    return link == &focused;
}

static void focus_client(Window w) {
    /* Multiple MapRequests can be queued before the first is handled. */
    unlink_client(w);
    struct client *c = malloc(sizeof(*c));
    if (!c) {
        perror("focus history");
        exit(1);
    }
    *c = (struct client){w, focused};
    focused = c;
    XSetInputFocus(d, w, RevertToNone, CurrentTime);
}

static void forget_client(Window w) {
    if (!unlink_client(w)) return;

    /* A whole group of dialogs may have gone away in one event batch. */
    for (struct client *c = focused; c; c = c->previous) {
        XWindowAttributes a;
        if (XGetWindowAttributes(d, c->window, &a) && a.map_state == IsViewable) {
            XSetInputFocus(d, c->window, RevertToNone, CurrentTime);
            break;
        }
    }
}

static int report(Display *unused, XErrorEvent *e) {
    (void)unused;
    if (e->error_code == BadAccess && e->request_code == 2) {
        fprintf(stderr, "Another window manager is active\n");
        exit(1);
    }
    if (e->error_code != BadWindow && e->error_code != BadMatch)
        fprintf(stderr, "X request %u failed, error %u\n", e->request_code, e->error_code);
    return 0;
}

/* Let GTK finish asynchronous resizes even when its requested geometry
 * is constrained by the portrait layout. */
static void confirm_geometry(Window w) {
    XWindowAttributes a;
    if (!XGetWindowAttributes(d, w, &a)) return;
    XEvent msg = {0};
    msg.xconfigure = (XConfigureEvent) {
        .type = ConfigureNotify, .display = d, .event = w, .window = w,
        .x = a.x, .y = a.y, .width = a.width, .height = a.height,
        .border_width = a.border_width, .above = None
    };
    XSendEvent(d, w, False, StructureNotifyMask, &msg);
}

static int position(Window w, int map) {
    XWindowAttributes a;
    if (!XGetWindowAttributes(d, w, &a) || a.override_redirect || a.class != InputOutput)
        return 0;
    char *s = NULL;
    XFetchName(d, w, &s);
    int reading = s && (strstr(s, "_ID:com.lab126.krpp") ||
                        strstr(s, "_A:NotebookWindow"));
    int known = 1, top = 0;
    int x = 0, y = 0, width = WIDTH, height = a.height;
    if (s && strstr(s, "L:A_N:application_A:KPPMainApp")) {
        y = STATUS;
        height = HEIGHT - STATUS;
    } else if (s && strstr(s, "L:KB_N:keyboard")) {
        /* The native keyboard remains mapped while its state is hidden. */
        y = strstr(s, "_KBS:H") ? HEIGHT : HEIGHT - a.height;
        top = 1;
        if (y < HEIGHT) XRaiseWindow(d, w);
    } else if (reading) {
        if (map || a.map_state == IsViewable) {
            task = w;
            show_bars = strstr(s, "_PC:TS") != NULL;
        }
        height = HEIGHT;
        top = 1;
    } else if (s && strstr(s, "L:C_N:appToolBar")) {
        tools = w;
        top = 1;
        y = HEIGHT;
    } else if (s && strstr(s, "L:C_N:bottomBar")) {
        y = HEIGHT - a.height;
        top = 1;
    } else if (s && strstr(s, "L:C_N:searchBar")) {
        search = w;
        y = task && show_bars ? STATUS : HEIGHT;
        top = 1;
    } else if (s && strstr(s, "L:C_N:titleBar")) {
        status = w;
        height = STATUS;
        top = 1;
    } else {
        known = 0;
    }
    if (known) {
        if (x != a.x || y != a.y || width != a.width || height != a.height)
            XMoveResizeWindow(d, w, x, y, width, height);
        if (!top) XLowerWindow(d, w);
    } else if (map && a.x == 0 && a.y == 0 && s && strstr(s, "L:D_") &&
               !strstr(s, "QuickSettings") && a.width < WIDTH && a.height < HEIGHT) {
        XMoveWindow(d, w, (WIDTH - a.width)/2, (HEIGHT - a.height)/2);
    }
    if (map) {
        XSelectInput(d, w, PropertyChangeMask);
        XMapWindow(d, w);
        if (!top || reading) focus_client(w);
    }
    /* PC:N uses the whole screen. PC:TS requests the native title and
       search/back bars above the reader. appToolBar is a separate layer. */
    if (w == task || w == tools) {
        if (tools) XMoveWindow(d, tools, 0, HEIGHT);
        if (search) XMoveWindow(d, search, 0, task && show_bars ? STATUS : HEIGHT);
        if (task && !show_bars) XRaiseWindow(d, task);
        if (task && show_bars) {
            if (status) XRaiseWindow(d, status);
            if (search) XRaiseWindow(d, search);
        }
    }
    if (known && s && (map || a.map_state == IsViewable)) {
        const char *tag = strstr(s, "APPID:KPP-");
        static char previous[64];
        if (tag) {
            char current[64] = {0};
            size_t len = strspn(tag, "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789:-");
            if (len < sizeof(current)) {
                memcpy(current, tag, len);
                if (strcmp(current, previous)) {
                    printf("Mapped %s\n", current);
                    fflush(stdout);
                    strcpy(previous, current);
                }
            }
        }
    }
    if (s) XFree(s);
    return known;
}

int main(void) {
    d = XOpenDisplay(NULL);
    if (!d) return 1;
    XSetErrorHandler(report);
    root = DefaultRootWindow(d);
    XSelectInput(d, root, SubstructureRedirectMask | SubstructureNotifyMask);
    XSync(d, False);
    puts("Window manager ready");
    fflush(stdout);
    for (;;) {
        XEvent e;
        XNextEvent(d, &e);
        if (e.type == MapRequest) {
            position(e.xmaprequest.window, 1);
        } else if (e.type == ConfigureRequest) {
            XConfigureRequestEvent *r = &e.xconfigurerequest;
            XWindowChanges v = {r->x,r->y,r->width,r->height,r->border_width,r->above,r->detail};
            if (position(r->window, 0)) confirm_geometry(r->window);
            else XConfigureWindow(d, r->window, r->value_mask, &v);
        } else if (e.type == ConfigureNotify && e.xconfigure.window == search) {
            int y = task && show_bars ? STATUS : HEIGHT;
            if (e.xconfigure.y != y) XMoveWindow(d, search, 0, y);
        } else if (e.type == PropertyNotify && e.xproperty.atom == XA_WM_NAME) {
            position(e.xproperty.window, 0);
        } else if (e.type == UnmapNotify || e.type == DestroyNotify) {
            Window w = e.type == UnmapNotify ? e.xunmap.window : e.xdestroywindow.window;
            forget_client(w);
            if (task == w) {
                task = None;
                if (search) XMoveWindow(d, search, 0, HEIGHT);
            }
            if (tools == w) tools = None;
            if (status == w) status = None;
            if (search == w) search = None;
        }
    }
}
