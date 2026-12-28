/* X11 bridge for the dedicated stock KPP display inside the ARM guest.
   The host sends a line per request. '-' means unavailable, '+' acknowledges
   input, 'N' opens local notebooks, '=' signals an unchanged poll, 'F' precedes WIDTH*HEIGHT bytes
   of 8-bit static gray. On polls 'R' precedes a big-endian uint16 row index
   and row count, then that many full-width rows of pixels. */
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/XWDFile.h>
#include <X11/extensions/XTest.h>
#include <X11/extensions/Xdamage.h>
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "offline.h"

enum { WIDTH = 1860, HEIGHT = 2480, MAX_SAMPLES = 32, IDLE_MS = 5000 };
static int held;
static int notebook_press;
static int native_tabs;
static int64_t deadline;
static int digitizer = -1;
static char *panel;
static const char *x_pixels;
static Damage damage;
static XserverRegion dirty;
static int damage_event, damaged = 1, check_windows = 1;
static int first_row = HEIGHT, end_row;
static int ink_first = HEIGHT, ink_end;
static int64_t ink_until;

/* Xvfb owns this private tmpfs file for the lifetime of the guest. Map just
   the XWD screen read-only so a 20px button repaint doesn't require a 4.6MB
   X11 socket round trip. Fall back to XGetImage on an unfamiliar layout. */
static const char *xwd_pixels(void) {
    int fd = open("/run/virtual-screen/Xvfb_screen0", O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0) return NULL;
    struct stat st;
    XWDFileHeader h;
    const char *pixels = NULL;
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && read(fd, &h, sizeof(h)) == sizeof(h) &&
        ntohl(h.file_version) == XWD_FILE_VERSION && ntohl(h.pixmap_format) == ZPixmap &&
        ntohl(h.pixmap_width) == WIDTH && ntohl(h.pixmap_height) == HEIGHT &&
        ntohl(h.bits_per_pixel) == 8 && ntohl(h.bytes_per_line) == WIDTH &&
        ntohl(h.header_size) >= sizeof(h) && ntohl(h.header_size) <= 4096 &&
        ntohl(h.ncolors) <= 256) {
        size_t offset = ntohl(h.header_size) + ntohl(h.ncolors) * sz_XWDColor;
        size_t size = offset + WIDTH * HEIGHT;
        if (st.st_size >= (off_t)size) {
            const char *data = mmap(NULL, size, PROT_READ, MAP_SHARED, fd, 0);
            if (data != MAP_FAILED) pixels = data + offset;
        }
    }
    close(fd);
    return pixels;
}

/* The physical X server shares the panel memory with WetInkHandler.
   Xvfb has private storage, so transfer only its repainted rectangles.
   The untouched pixels include the actual live strokes drawn by WetInk. */
static int panel_open(Display *d, const char *device) {
    int error;
    if (!XDamageQueryExtension(d, &damage_event, &error)) return 0;
    int fd = open(device, O_RDWR | O_CLOEXEC);
    if (fd < 0) return 0;
    panel = mmap(NULL, WIDTH*HEIGHT, PROT_READ|PROT_WRITE, MAP_SHARED, fd, 0);
    close(fd);
    if (panel == MAP_FAILED) return 0;
    x_pixels = xwd_pixels();
    fprintf(stderr, "Display capture: %s\n", x_pixels ? "shared Xvfb" : "XGetImage");
    /* The browser supplies the cursor. Xvfb also draws one into its file. */
    XFixesHideCursor(d, DefaultRootWindow(d));
    dirty = XFixesCreateRegion(d, NULL, 0);
    XSelectInput(d, DefaultRootWindow(d), SubstructureNotifyMask);
    damage = XDamageCreate(d, DefaultRootWindow(d), XDamageReportNonEmpty);
    XFlush(d);
    return 1;
}

static void events(Display *d) {
    while (XPending(d)) {
        XEvent event;
        XNextEvent(d, &event);
        if (event.type == damage_event + XDamageNotify) damaged = 1;
        if (event.type == MapNotify || event.type == UnmapNotify ||
            event.type == DestroyNotify || event.type == ConfigureNotify) check_windows = 1;
    }
}

static int repaint(Display *d) {
    damaged = 0;
    XDamageSubtract(d, damage, None, dirty);
    int count = 0;
    XRectangle *areas = XFixesFetchRegion(d, dirty, &count);
    if (!count) {
        XFree(areas);
        return 1;
    }
    XImage *img = NULL;
    const char *pixels = x_pixels;
    if (!pixels) {
        img = XGetImage(d, DefaultRootWindow(d), 0, 0, WIDTH, HEIGHT, AllPlanes, ZPixmap);
        if (img && img->bits_per_pixel == 8 && img->bytes_per_line == WIDTH) pixels = img->data;
    }
    int ok = pixels != NULL;
    for (int i = 0; ok && i < count; ++i) {
        XRectangle r = areas[i];
        if (r.x < 0 || r.y < 0 || r.x+r.width > WIDTH || r.y+r.height > HEIGHT) continue;
        if (r.y < first_row) first_row = r.y;
        if (r.y + r.height > end_row) end_row = r.y + r.height;
        for (int y = r.y; y < r.y+r.height; ++y) {
            int offset = y * WIDTH + r.x;
            memcpy(panel+offset, pixels+offset, r.width);
        }
    }
    XFree(areas);
    if (img) XDestroyImage(img);
    return ok;
}

static int xerror(Display *d, XErrorEvent *e) {
    /* A window can disappear between XQueryTree and XGetClassHint. */
    if (e->error_code != BadWindow)
        fprintf(stderr, "X request %u failed, error %u\n", e->request_code, e->error_code);
    (void)d;
    return 0;
}

static int kpp(const char *s) {
    return s && (!strcasecmp(s, "KPPMainApp") || !strcasecmp(s, "KPPMainAppV2") ||
                 !strcasecmp(s, "kfxreader"));
}

static int mapped(Display *d) {
    /* No synchronous window queries while the mapped window set is stable. */
    events(d);
    if (!check_windows) return 1;
    Window root, parent, *children = NULL;
    unsigned n;
    if (!XQueryTree(d, DefaultRootWindow(d), &root, &parent, &children, &n)) return 0;
    int found = 0;
    for (unsigned i = n; i-- > 0 && !found;) {
        XWindowAttributes attr;
        XClassHint cls = {0};
        if (XGetWindowAttributes(d, children[i], &attr) && attr.map_state == IsViewable &&
            attr.width == WIDTH && attr.height > HEIGHT / 2 &&
            attr.class == InputOutput && XGetClassHint(d, children[i], &cls)) {
            found = kpp(cls.res_name) || kpp(cls.res_class);
            XFree(cls.res_name);
            XFree(cls.res_class);
        }
    }
    XFree(children);
    check_windows = !found;
    return found;
}

static int send_all(int fd, const char *data, size_t n) {
    while (n) {
        ssize_t sent = write(fd, data, n);
        if (sent < 0 && errno == EINTR) continue;
        if (sent < 0 && errno == EAGAIN) { usleep(10000); continue; }
        if (sent <= 0) return 0;
        data += sent;
        n -= sent;
    }
    return 1;
}

static int inside(int x, int y) {
    return x >= 0 && x < WIDTH && y >= 0 && y < HEIGHT;
}

static int64_t now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

static int capture(Display *d) {
    if (!repaint(d)) return 0;
    /* Library's cloud prompt can still appear after closing a local book.
       Keep the exact-dialog Cancel check independent of native tab routing. */
    if (held) return 1;
    /* Wait for the message to actually leave the panel. KPP may repaint the
       pressed button after unmapping, or uncover another copy on return from
       the editor. Bound the total wait even if the guest stops responding. */
    int top = registration_prompt(panel);
    if (!top) return 1;
    Window closing = None;
    int64_t until = now_ms() + 2000;
    do {
        closing = decline_registration(d, top, panel, closing);
        events(d);
        while (!damaged && !check_windows && now_ms() < until) {
            struct pollfd display = { .fd = ConnectionNumber(d), .events = POLLIN };
            poll(&display, 1, 50);
            events(d);
        }
        if (check_windows && !mapped(d)) return 0;
        if (!repaint(d)) return 0;
        top = registration_prompt(panel);
    } while (top && now_ms() < until);
    return 1;
}

/* The digitizer may still be consuming samples from earlier in a stroke.
   Keep the union of recent paths, including room for wide brushes. */
static void ink_sample(int y) {
    const int margin = 96;
    if (y - margin < ink_first) ink_first = y < margin ? 0 : y - margin;
    if (y + margin + 1 > ink_end) ink_end = y + margin >= HEIGHT ? HEIGHT : y + margin + 1;
}

static int sample(const char *event, int x, int y) {
    ink_sample(y);
    char msg[64];
    int n = snprintf(msg, sizeof(msg), "%s %d %d\n", event, x, y);
    return write(digitizer, msg, n) == n;
}

static int release(Display *d) {
    if (!held) return 1;
    held = 0;
    if (notebook_press) {
        notebook_press = 0;
        return 1;
    }
    if (digitizer >= 0) {
        ink_until = now_ms() + 1500;
        int ok = write(digitizer, "cancel\n", 7) == 7;
        close(digitizer);
        digitizer = -1;
        return ok;
    }
    int ok = XTestFakeButtonEvent(d, 1, False, 0);
    XFlush(d);
    return ok;
}

/* Preserve the browser's sampled path. XTest sends ordinary pointer motion,
   not digitizer pressure. An id keeps late events from ending another stroke. */
static int stream(Display *d, const char *line) {
    char kind[8];
    int id, offset;
    if (sscanf(line, "%7s %d%n", kind, &id, &offset) != 2 || id <= 0) return 0;
    if (!strcmp(kind, "cancel")) return id != held || release(d);
    int pen = !strcmp(kind, "pen");
    int press = pen || !strcmp(kind, "press"), up = !strcmp(kind, "release");
    if (!press && (id != held || (!up && strcmp(kind, "move")))) return 0;
    int x[MAX_SAMPLES], y[MAX_SAMPLES], n = 0;
    line += offset;
    while (*line) {
        if (n == MAX_SAMPLES || sscanf(line, " %d %d%n", &x[n], &y[n], &offset) != 2 ||
            !inside(x[n], y[n])) return 0;
        line += offset;
        n++;
    }
    if (!n || ((press || up) && n != 1)) return 0;
    if (press) {
        release(d);
        if (!mapped(d)) return 0;
        if (!native_tabs && !pen && local_notebooks(d, x[0], y[0])) {
            notebook_press = 1;
            held = id;
        } else if (pen) {
            if (!repaint(d)) return 0;
            digitizer = open("/tmp/pen.fifo", O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
            if (digitizer < 0) return 0;
            held = id;
        }
    }
    if (notebook_press) {
        deadline = now_ms() + IDLE_MS;
        if (!up) return 1;
        release(d);
        return local_notebooks(d, x[0], y[0]) ? 'N' : 1;
    }
    int ok = 1;
    if (digitizer >= 0) {
        for (int i = 0; i < n && ok; ++i)
            ok = sample(pen ? "press" : kind, x[i], y[i]);
        deadline = now_ms() + IDLE_MS;
        ink_until = now_ms() + 1500;
        if (!ok) release(d);
        else if (up) {
            close(digitizer);
            digitizer = -1;
            held = 0;
        }
        return ok;
    }
    for (int i = 0; i < n; ++i)
        ok &= XTestFakeMotionEvent(d, DefaultScreen(d), x[i], y[i], i ? 1 : 0);
    if (press && ok) {
        ok = XTestFakeButtonEvent(d, 1, True, 0);
        if (ok) held = id;
    }
    deadline = now_ms() + IDLE_MS;
    if (up || !ok) ok &= release(d);
    XFlush(d);
    return ok;
}

/* Only pass a generated identifier, a known template and a short title
   through to the local launcher. Never pass arbitrary commands or paths. */
static int launcher(const char *msg) {
    int pipe = open("/tmp/notebooks.fifo", O_WRONLY | O_NONBLOCK | O_CLOEXEC | O_NOFOLLOW);
    if (pipe < 0) return 0;
    ssize_t n = strlen(msg);
    int ok = write(pipe, msg, n) == n;
    close(pipe);
    return ok;
}

static int notebook(const char *data) {
    char id[37], paper[40], name[37], extra;
    if (sscanf(data, "%36[0-9a-f-] %39[a-z0-9_] %36[a-zA-Z0-9+-]%c",
               id, paper, name, &extra) != 3 || strlen(id) != 36) return 0;
    if (strcmp(paper, "medium_rule_1860x2480") && strcmp(paper, "graph_1860x2480") &&
        strcmp(paper, "dotted_1860x2480") && strcmp(paper, "plain")) return 0;
    char msg[128];
    snprintf(msg, sizeof(msg), "%s %s %s\n", id, paper, name);
    return launcher(msg);
}

static void request(int fd, Display *d, const char *line) {
    /* A timed-out client can leave a frame in the virtio buffers. Echo
       the next client's fixed-size marker after draining older commands. */
    if (!strncmp(line, "sync ", 5) && strlen(line + 5) == 32 &&
        strspn(line + 5, "0123456789abcdef") == 32) {
        release(d);
        send_all(fd, line, 37);
        return;
    }
    if (!strcmp(line, "back")) {
        release(d);
        send_all(fd, mapped(d) && launcher("back\n") ? "+" : "-", 1);
        return;
    }
    if (!strncmp(line, "notebook ", 9)) {
        release(d);
        send_all(fd, !native_tabs && mapped(d) && notebook(line + 9) ? "+" : "-", 1);
        return;
    }
    int poll_frame = !strcmp(line, "poll");
    int frame = poll_frame || !strcmp(line, "frame");
    if (!frame && strncmp(line, "tap ", 4) && strncmp(line, "drag ", 5)) {
        int result = stream(d, line);
        if (!send_all(fd, result == 'N' ? "N" : result ? "+" : "-", 1)) release(d);
        return;
    }
    if (!frame) release(d);
    if (!mapped(d)) { release(d); send_all(fd, "-", 1); return; }
    if (frame) {
        if ((!poll_frame || damaged) && !capture(d)) {
            send_all(fd, "-", 1);
            return;
        }
        /* WetInk writes directly into fb0. Sample its rows even when X11
           is idle and reconcile the entire panel once the FIFO settles. */
        int settled = ink_until && digitizer < 0 && now_ms() >= ink_until;
        if (settled) {
            ink_until = 0;
            ink_first = HEIGHT;
            ink_end = 0;
        }
        int start = first_row < ink_first ? first_row : ink_first;
        int rows = (end_row > ink_end ? end_row : ink_end) - start;
        /* Include repaints from pen-down and dialog dismissal since the
           previous request. They may have cleared the XDamage region. */
        first_row = HEIGHT;
        end_row = 0;
        if (!poll_frame || settled || rows >= HEIGHT * 3 / 4) {
            if (send_all(fd, "F", 1)) send_all(fd, panel, WIDTH * HEIGHT);
        } else if (rows > 0) {
            /* One contiguous payload avoids packing rectangles in ARM code. */
            char header[5] = { 'R', start >> 8, start & 255, rows >> 8, rows & 255 };
            if (send_all(fd, header, sizeof(header)))
                send_all(fd, panel + start * WIDTH, rows * WIDTH);
        } else {
            send_all(fd, "=", 1);
        }
        return;
    }
    int x, y, u, v;
    int drag = sscanf(line, "drag %d %d %d %d", &x, &y, &u, &v) == 4;
    if ((!drag && sscanf(line, "tap %d %d", &x, &y) != 2) ||
        !inside(x, y) || (drag && !inside(u, v))) {
        send_all(fd, "-", 1);
        return;
    }
    int screen = DefaultScreen(d);
    if (!native_tabs && !drag && local_notebooks(d, x, y)) {
        send_all(fd, "N", 1);
        return;
    }
    int ok = XTestFakeMotionEvent(d, screen, x, y, 0) && XTestFakeButtonEvent(d, 1, True, 0);
    if (drag && ok) {
        for (int i = 1; i <= 16; ++i)
            ok &= XTestFakeMotionEvent(d, screen, x + (u-x)*i/16, y + (v-y)*i/16, 12);
    }
    ok &= XTestFakeButtonEvent(d, 1, False, 20);
    XSync(d, False);
    send_all(fd, ok ? "+" : "-", 1);
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    native_tabs = access("/reader.lua", F_OK) == 0;
    signal(SIGPIPE, SIG_IGN);
    Display *d = XOpenDisplay(NULL);
    if (!d) { fprintf(stderr, "Cannot open KPP display\n"); return 1; }
    int s = DefaultScreen(d);
    if (DisplayWidth(d, s) != WIDTH || DisplayHeight(d, s) != HEIGHT ||
        DefaultDepth(d, s) != 8 || DefaultVisual(d, s)->class != StaticGray) {
        fprintf(stderr, "Expected 1860x2480x8 StaticGray display\n");
        return 1;
    }
    XSetErrorHandler(xerror);
    if (!panel_open(d, "/dev/fb0")) { fprintf(stderr, "Cannot map guest display\n"); return 1; }
    int fd = open(argv[1], O_RDWR);
    if (fd < 0) { perror(argv[1]); return 1; }
    char line[512], buf[512];
    size_t used = 0;
    for (;;) {
        if (held) {
            /* Still release the button if a tab vanishes while the viewer
               keeps this port open. Frame requests do not extend the hold. */
            int64_t delay = deadline - now_ms();
            struct pollfd port = { .fd = fd, .events = POLLIN };
            if (delay <= 0 || poll(&port, 1, (int)delay) == 0) {
                release(d);
                continue;
            }
            if (!port.revents) continue;
        }
        ssize_t n = read(fd, buf, sizeof(buf));
        if (n < 0 && errno == EINTR) continue;
        if (n < 0 && errno == EAGAIN) { usleep(10000); continue; }
        if (n <= 0) {
            /* A disconnected virtio-serial port can stay at EOF until the
               Mac viewer reconnects. Drop any incomplete request. */
            release(d);
            used = 0;
            usleep(100000);
        }
        for (ssize_t i = 0; i < n; ++i) {
            if (buf[i] == '\n') {
                if (used == sizeof(line)) send_all(fd, "-", 1);
                else {
                    line[used] = 0;
                    request(fd, d, line);
                }
                used = 0;
            } else if (used < sizeof(line)) {
                line[used++] = buf[i];
            }
        }
    }
}
