/* The virtual Scribe's digitizer. Only run inside the isolated ARM guest.
   The reader consumes strokes via the stock WetInk service, separately
   from the X11 pointer used by the rest of the interface. */
#include <errno.h>
#include <fcntl.h>
#include <linux/uinput.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>

/* One FIFO line per sample: press/move x y [pressure], release x y, or cancel.
   Coordinates are display pixels. */
#define PEN_FIFO "/tmp/pen.fifo"
enum { WIDTH = 1860, HEIGHT = 2480, MAX_X = 15624, MAX_Y = 20832, PEN_MAX_PRESSURE = 4095 };

static void fail(const char *what) {
    perror(what);
    exit(1);
}

static int pen_open(void) {
    /* Axis ranges from the WetInkHandler test digitizer profile. */
    struct uinput_user_dev device = {
        .name = "WacomDigitizer",
        .id = { .bustype = BUS_I2C, .vendor = 0x056a, .version = 1 },
        .absmax = { [ABS_X] = MAX_X, [ABS_Y] = MAX_Y, [ABS_PRESSURE] = PEN_MAX_PRESSURE,
                    [ABS_DISTANCE] = 255, [ABS_TILT_X] = 9000, [ABS_TILT_Y] = 9000 },
        .absmin = { [ABS_TILT_X] = -9000, [ABS_TILT_Y] = -9000 }
    };
    const int keys[] = { BTN_TOOL_PEN, BTN_TOOL_RUBBER, BTN_TOUCH, BTN_STYLUS, BTN_STYLUS2 };
    const int axes[] = { ABS_X, ABS_Y, ABS_PRESSURE, ABS_DISTANCE, ABS_TILT_X, ABS_TILT_Y };
    int fd = open("/dev/uinput", O_WRONLY);
    if (fd < 0) fail("open /dev/uinput");
    if (ioctl(fd, UI_SET_EVBIT, EV_KEY) || ioctl(fd, UI_SET_EVBIT, EV_ABS) ||
        ioctl(fd, UI_SET_PROPBIT, INPUT_PROP_DIRECT)) fail("digitizer capabilities");
    for (size_t i = 0; i < sizeof(keys)/sizeof(*keys); ++i)
        if (ioctl(fd, UI_SET_KEYBIT, keys[i])) fail("digitizer key");
    for (size_t i = 0; i < sizeof(axes)/sizeof(*axes); ++i)
        if (ioctl(fd, UI_SET_ABSBIT, axes[i])) fail("digitizer axis");
    if (write(fd, &device, sizeof(device)) != sizeof(device) ||
        ioctl(fd, UI_DEV_CREATE)) fail("create WacomDigitizer");
    return fd;
}

static void sample(int fd, int x, int y, int pressure, int proximity) {
    /* Follow the Scribe Wacom driver's event order. One SYN_REPORT per sample.
       The kernel suppresses unchanged values between samples. */
    struct input_event events[] = {
        { .type = EV_KEY, .code = BTN_TOUCH, .value = pressure > 0 },
        { .type = EV_KEY, .code = BTN_TOOL_PEN, .value = proximity },
        { .type = EV_ABS, .code = ABS_X, .value = (x * MAX_X + WIDTH/2) / WIDTH },
        { .type = EV_ABS, .code = ABS_Y, .value = (y * MAX_Y + HEIGHT/2) / HEIGHT },
        { .type = EV_ABS, .code = ABS_PRESSURE, .value = pressure },
        { .type = EV_ABS, .code = ABS_DISTANCE, .value = pressure ? 0 : 1 },
        { .type = EV_SYN, .code = SYN_REPORT }
    };
    if (write(fd, events, sizeof(events)) != sizeof(events)) fail("digitizer sample");
    // Pace coalesced browser events to avoid overflowing the evdev queue.
    usleep(3000);
}

static void command(int fd, const char *line) {
    static int touching, last_x, last_y;
    char kind[8];
    int x, y, pressure = 2048;
    int fields = sscanf(line, "%7s %d %d %d", kind, &x, &y, &pressure);
    if (fields < 1) return;
    int cancel = !strcmp(kind, "cancel");
    int press = !strcmp(kind, "press");
    int release = !strcmp(kind, "release");
    if (!cancel && (fields < 3 || (unsigned)x >= WIDTH || (unsigned)y >= HEIGHT)) return;
    if (touching && (release || cancel || press)) {
        if (release) { last_x = x; last_y = y; }
        sample(fd, last_x, last_y, 0, 1);
        sample(fd, last_x, last_y, 0, 0);
        touching = 0;
    }
    if (!press && (!touching || strcmp(kind, "move"))) return;
    if (pressure < 1 || pressure > PEN_MAX_PRESSURE) return;
    if (press) sample(fd, x, y, 0, 1);  // Enter proximity before contact.
    sample(fd, x, y, pressure, 1);
    touching = 1;
    last_x = x;
    last_y = y;
}

int main(void) {
    int fd = pen_open();
    if (mkfifo(PEN_FIFO, 0600)) fail("create " PEN_FIFO);
    int fifo = open(PEN_FIFO, O_RDWR);
    if (fifo < 0) fail("open " PEN_FIFO);
    char line[64], buf[512];
    size_t used = 0;
    for (;;) {
        struct pollfd p = { .fd = fifo, .events = POLLIN };
        int ready = poll(&p, 1, 6000);
        if (ready < 0 && errno == EINTR) continue;
        if (ready < 0) fail("pen poll");
        if (!ready) {
            command(fd, "cancel");
            used = 0;
            continue;
        }
        ssize_t n = read(fifo, buf, sizeof(buf));
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) fail("pen read");
        for (ssize_t i = 0; i < n; ++i) {
            if (buf[i] == '\n') {
                if (used < sizeof(line)) {
                    line[used] = 0;
                    command(fd, line);
                }
                used = 0;
            } else if (used < sizeof(line)) line[used++] = buf[i];
        }
    }
}
