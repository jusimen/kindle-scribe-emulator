// Disposable initramfs test built from scratch, independent of any stock files.
#include <errno.h>
#include <fcntl.h>
#include <linux/futex.h>
#include <linux/uinput.h>
#include <sys/syscall.h>
#include <linux/fb.h>
#include <string.h>
#include <sys/mman.h>
#include <linux/android/binder.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/reboot.h>
#include <unistd.h>

static int input_test(void) {
    int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK);
    struct uinput_setup pen = {.name = "Scribe probe pen", .id.bustype = BUS_VIRTUAL};
    struct uinput_abs_setup pressure = {.code = ABS_PRESSURE, .absinfo.maximum = 4095};
    if (fd < 0 || ioctl(fd, UI_SET_EVBIT, EV_ABS) ||
        ioctl(fd, UI_SET_ABSBIT, ABS_PRESSURE) ||
        ioctl(fd, UI_ABS_SETUP, &pressure) || ioctl(fd, UI_DEV_SETUP, &pen) ||
        ioctl(fd, UI_DEV_CREATE))
        return 0;
    int ok = 0;
    for (int i = 0; i < 16 && !ok; ++i) {
        char path[40], name[UINPUT_MAX_NAME_SIZE];
        snprintf(path, sizeof path, "/dev/input/event%d", i);
        int event = open(path, O_RDONLY | O_NONBLOCK);
        if (event < 0) continue;
        if (ioctl(event, EVIOCGNAME(sizeof name), name) > 0 && !strcmp(name, pen.name)) {
            struct input_event sent[] = {
                {.type = EV_ABS, .code = ABS_PRESSURE, .value = 721},
                {.type = EV_SYN, .code = SYN_REPORT}
            }, received;
            ok = write(fd, sent, sizeof sent) == sizeof sent &&
                 read(event, &received, sizeof received) == sizeof received &&
                 received.type == EV_ABS && received.code == ABS_PRESSURE &&
                 received.value == 721;
        }
        close(event);
    }
    ioctl(fd, UI_DEV_DESTROY);
    close(fd);
    return ok;
}

static int match(const char *file, const char *target) {
    char value[32] = {0};
    int fd = open(file, O_RDONLY);
    if (fd < 0) return 0;
    ssize_t bytes = read(fd, value, sizeof value - 1);
    close(fd);
    return bytes == (ssize_t)strlen(target) && !strcmp(value, target);
}

static int board_test(void) {
    struct stat attr;
    struct fb_var_screeninfo var;
    struct fb_fix_screeninfo fix;
    if (mount("proc", "/proc", "proc", 0, NULL) < 0 ||
        stat("/proc/usid", &attr) || (attr.st_mode & 0777) != 0444 ||
        !match("/proc/usid", "EMU0000000000000") ||
        !match("/proc/board_id", "P002WS0100000000") ||
        !match("/proc/device_type_id", "A12KI9K1KHHBVF"))
        return 0;
    puts("Synthetic read-only usid probe passed");
    int fd = open("/dev/fb0", O_RDWR);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &var) < 0 ||
        ioctl(fd, FBIOGET_FSCREENINFO, &fix) < 0)
        return 0;
    printf("fb0 %ux%ux%u %ux%u mm, stride %u, %u bytes\n",
           var.xres, var.yres, var.bits_per_pixel, var.width, var.height,
           fix.line_length, fix.smem_len);
    if (var.xres != 1860 || var.yres != 2480 || var.bits_per_pixel != 8 ||
        var.width != 157 || var.height != 210 || fix.line_length != 1860 ||
        fix.smem_len < 1860 * 2480)
        return 0;
    unsigned char *buf = mmap(NULL, fix.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (buf == MAP_FAILED) return 0;
    buf[fix.smem_len-1] = 123;
    unsigned char last = 0;
    return pread(fd, &last, 1, fix.smem_len-1) == 1 && last == 123;
}

int main(void) {
    struct binder_version v = {0};
    setbuf(stdout, NULL);
    if (mount("devtmpfs", "/dev", "devtmpfs", 0, NULL) < 0)
        perror("devtmpfs");
    int fd = open("/dev/binder", O_RDWR);
    if (fd < 0 || ioctl(fd, BINDER_VERSION, &v) < 0) {
        perror("binder");
    } else {
        printf("Binder ABI %d, BINDER_WRITE_READ %#lx\n", v.protocol_version,
               (unsigned long) BINDER_WRITE_READ);
        struct binder_write_read request = {0};
        if (ioctl(fd, BINDER_WRITE_READ, &request) == 0 && v.protocol_version == 7)
            puts("Binder v7 write/read probe passed");
        else
            perror("binder_write_read");
    }
    int word = 0;
    if (syscall(SYS_futex, &word, FUTEX_WAKE_PRIVATE, 1, NULL, NULL, 0) == 0 &&
        syscall(SYS_utimensat, AT_FDCWD, "/no-such-file", NULL, 0) < 0 && errno == ENOENT)
        puts("32-bit time compatibility probe passed");
    if (board_test()) puts("Synthetic board probe passed");
    if (input_test()) puts("/dev/uinput to evdev pressure probe passed");
    reboot(RB_POWER_OFF);
    for (;;) pause();
}
