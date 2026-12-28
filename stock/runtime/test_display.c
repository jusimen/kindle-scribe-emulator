/* Exercise real XDamage, the shared XWD mapping, and the serial protocol
   with disposable files in the offline test container. */
#define main bridge_main
#include "display.c"
#undef main
#include <assert.h>

static void check_reply(Display *d, FILE *port, const char *cmd, char tag, size_t size) {
    assert(lseek(fileno(port), 0, SEEK_SET) == 0);
    XSync(d, False);
    request(fileno(port), d, cmd);
    off_t sent = lseek(fileno(port), 0, SEEK_CUR);
    assert(lseek(fileno(port), 0, SEEK_SET) == 0);
    int reply = fgetc(port);
    if (reply != tag || sent != (off_t)size)
        fprintf(stderr, "%s: expected %c (%zu), received %c (%ld)\n", cmd, tag, size, reply, (long)sent);
    assert(reply == tag && sent == (off_t)size);
}

int main(void) {
    Display *d = XOpenDisplay(NULL);
    assert(d);
    int fd = open("panel", O_CREAT | O_EXCL | O_RDWR, 0600);
    assert(fd >= 0 && ftruncate(fd, WIDTH * HEIGHT) == 0);
    close(fd);
    FILE *port = tmpfile();
    assert(port && panel_open(d, "panel") && x_pixels);
    setbuf(port, NULL);
    Window root = DefaultRootWindow(d);
    Window app = XCreateSimpleWindow(d, root, 0, 0, WIDTH, HEIGHT, 0, 0, 0);
    XClassHint cls = { "KPPMainApp", "KPPMainApp" };
    XSetClassHint(d, app, &cls);
    XMapWindow(d, app);
    check_reply(d, port, "frame", 'F', 1 + WIDTH * HEIGHT);
    check_reply(d, port, "poll", '=', 1);
    GC gc = XCreateGC(d, app, 0, NULL);
    XSetForeground(d, gc, WhitePixel(d, DefaultScreen(d)));
    XFillRectangle(d, app, gc, 41, 500, 60, 40);
    check_reply(d, port, "poll", 'R', 5 + WIDTH * 40);
    assert(fgetc(port) == 1 && fgetc(port) == 244);
    assert(fgetc(port) == 0 && fgetc(port) == 40);
    assert(fseek(port, 5 + 41, SEEK_SET) == 0 && fgetc(port) == 255);
    assert(panel[WIDTH * 500 + 40] == 0);
    /* A WetInk update bypasses the X server, including on the last poll. */
    panel[100] = 77;
    ink_sample(0);
    ink_until = now_ms() + 1500;
    check_reply(d, port, "poll", 'R', 5 + WIDTH * 97);
    assert(fseek(port, 5 + 100, SEEK_SET) == 0 && fgetc(port) == 77);
    ink_sample(HEIGHT-1);
    check_reply(d, port, "poll", 'F', 1 + WIDTH * HEIGHT);
    ink_until = now_ms() - 1;
    check_reply(d, port, "poll", 'F', 1 + WIDTH * HEIGHT);
    assert(fseek(port, 1 + 100, SEEK_SET) == 0 && fgetc(port) == 77);
    check_reply(d, port, "poll", '=', 1);
    fclose(port);
    XCloseDisplay(d);
    puts("PASS: Full, partial, unchanged and final pen frames");
    return 0;
}
