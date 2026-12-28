// Original one-channel artwork, generated once on the Mac at build time.
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

#define W 1660
#define H 780
#define CW 496
#define CH 680
static uint8_t canvas[W * H];
static int width, height;

static double rnd(void) {
    static uint32_t seed = 41;
    seed = seed * 1664525u + 1013904223u;
    return (double)(seed >> 8) / 16777216;
}

static void put(int x, int y, int c) {
    if ((unsigned)x < (unsigned)width && (unsigned)y < (unsigned)height)
        canvas[y * width + x] = c < 0 ? 0 : c > 255 ? 255 : c;
}

static void disk(int x, int y, int r, int color) {
    for (int j = -r; j <= r; ++j) {
        int a = sqrt(r * r - j * j);
        for (int i = -a; i <= a; ++i)
            put(x + i, y + j, color);
    }
}

static void line(double x, double y, double u, double v, int r, int shade) {
    int steps = 1 + fmax(fabs(x - u), fabs(y - v));
    for (int i = 0; i <= steps; ++i)
        disk(x + (u - x) * i / steps, y + (v - y) * i / steps, r, shade);
}

static void pine(int x, int base, double h, int shade) {
    line(x, base, x, base - h, h / 130, shade);
    for (double d = 3; d < h * .96; d += 1 + rnd() * h / 50) {
        int y = base - h + d;
        for (int side = -1; side <= 1; side += 2) {
            double b = (.06 + .16 * rnd()) * d;
            double drop = b * (.13 + .45 * rnd());
            for (double t = 0; t <= b; ++t) {
                int xx = x + side * t, yy = y + drop * t / b;
                double n = rnd() * (b - t) * .65 + 1;
                line(xx, yy - 1, xx + side * n * .6, yy + n, 1, shade);
            }
        }
    }
}

// Midpoint displacement adds finer ridges down to individual pixels.
static void ridge(double *ys, int left, int right, double roughness) {
    if (right - left < 2) return;
    int m = (left + right) / 2;
    ys[m] = (ys[left] + ys[right]) / 2 + (rnd() - .5) * roughness;
    ridge(ys, left, m, roughness * .58);
    ridge(ys, m, right, roughness * .58);
}

static void mountains(void) {
    for (int x = 0; x < W; x++)
        for (int y = 0; y < H; y++)
            put(x, y, 235 - 32. * x / W + 13. * y / H);
    disk(1252, 217, 129, 250);
    double ys[W];
    int const peaks[][9] = {{438, 508, 485, 454, 364, 230, 320, 181, 137},
                            {540, 560, 584, 511, 466, 364, 286, 377, 295},
                            {566, 635, 610, 567, 540, 458, 420, 325, 300},
                            {627, 684, 685, 648, 604, 553, 512, 447, 401},
                            {707, 689, 709, 711, 683, 650, 590, 564, 515},
                            {702, 719, 756, 773, 780, 741, 719, 680, 639}};
    int const colors[] = {167, 139, 112, 82, 52, 29};
    for (int l = 0; l < 6; l++) {
        for (int i = 0; i < 9; i++)
            ys[i * (W - 1) / 8] = peaks[l][i];
        for (int i = 0; i < 8; i++)
            ridge(ys, i * (W - 1) / 8, (i + 1) * (W - 1) / 8, l < 3 ? 74 : 36);
        for (int x = 0; x < W; x++) {
            for (int y = ys[x]; y < H; y++) {
                double fog = fmin(1, (y - ys[x]) / 135.);
                put(x, y, colors[l] + fog * (l < 4 ? 47 : 9));
            }
            if (l >= 2 && rnd() < .5)
                pine(x, ys[x] + 6, 6 + rnd() * ((1 << (l - 1)) * 6), colors[l] - 3);
        }
    }
    for (int i = 0; i < 52; i++) {
        int x = 980 + rnd() * 710;
        pine(x, 802, 50 + (x - 900) * (.12 + rnd() * .41), 26 + rnd() * 14);
    }
    pine(1517, 812, 597, 25);
    pine(1605, 813, 490, 30);
    pine(1352, 793, 399, 23);
    for (int i = 0; i < 4; i++) {
        int x = 917 + i * 59, y = 134 + (i % 3) * 23 - i * 15, s = 12 + rnd() * 10;
        line(x - s, y - 6, x - 5, y - 5, 2, 63);
        line(x - 5, y - 5, x, y, 2, 63);
        line(x, y, x + s / 2, y - 9, 2, 63);
        line(x + s / 2, y - 9, x + s, y - 10, 1, 63);
    }
}

// An engraved seascape, the moon, its reflection and a small sail.
static void tide(void) {
    for (int x = 0; x < CW; x++)
        for (int y = 0; y < CH; y++)
            put(x, y, 22 + y / 9);
    for (int i = 0; i < 135; i++)
        disk(rnd() * CW, rnd() * 419, rnd() * 2, 190);
    disk(260, 315, 88, 232);
    for (int y = 362; y < CH + 50; y += 8) {
        for (int x = 0; x < CW; x++) {
            double a = sin(.034 * x + .041 * y) * 5 + sin(x * .012 - y * .078) * 16;
            int k = y + a * (y - 360) / 170;
            int shade = abs(x - 260) < (30 + 60 * rnd()) && y < 535 ? 207 : 122;
            for (int j = 0; j < 12; j++)
                put(x, k + j, j < 2 ? shade : 24);
        }
    }
    for (int i = 0; i < 50; i++)
        line(106, 424 - i, 106 + i * .57, 424, 1, 231);
    line(98, 428, 143, 428, 2, 210);
}

// A geometric print.
static void form(void) {
    for (int y = 0; y < CH; y++)
        for (int x = 0; x < CW; x++) {
            int shade = 226;
            if (y > 207) {
                int dx = x - 247, dy = y - 444;
                if (dx < 0 && dy < 0) shade = dx * dx + dy * dy < 57000 ? 28 : 226;
                if (dx >= 0 && dy < 0) shade = (dx + dy + 480) % 28 < 13 ? 46 : 226;
                if (dx < 0 && dy >= 0) shade = abs(dx + dy) % 28 < 13 ? 46 : 226;
                if (dx >= 0 && dy >= 0) shade = dx * dx + dy * dy < 57000 ? 106 : 28;
            }
            put(x, y, shade);
        }
    disk(247, 444, 107, 225);
    disk(247, 444, 84, 20);
}

// Curved, tapered leaves with a pale centre vein.
static void leaf(double x, double y, double angle, double length, int c) {
    double ca = cos(angle), sa = sin(angle);
    for (double t = 0; t < length; t += .65) {
        double w = length * .198 * sin(M_PI * t / length);
        for (double v = -w; v < w; v += .62) {
            double u = v + .1 * t * t / length;
            put(x + t * ca - u * sa, y + t * sa + u * ca, fabs(v) < 1.3 ? 27 : c);
        }
    }
}

static void orchard(void) {
    for (int i = 0; i < CW * CH; i++)
        canvas[i] = 29;
    for (int j = 0; j < 10; j++)
        for (int i = 0; i < 7; i++) {
            int x = i * 82 + (j % 2) * 37 - 21, y = j * 76;
            double a = 2 * M_PI * rnd();
            for (int k = 0; k < 4; k++)
                leaf(x, y, a + k * 1.57, 31 + 34 * rnd(), 122 + 104 * rnd());
            if (rnd() < .6) {
                disk(x, y, 15, 28);
                disk(x, y, 11, 220);
            }
        }
    for (int y = 158; y < 525; y++)
        for (int x = 44; x < CW - 44; x++) {
            int b = fmin(fmin(x - 44, CW - 45 - x), fmin(y - 158, 524 - y));
            put(x, y, b < 5 || (b >= 14 && b <= 17) ? 29 : 235);
        }
}

static void save(FILE *f) {
    for (int y = 0; y < height; y++)
        for (int x = 0; x < width; x++) {
            int v = canvas[y * width + x];
            put(x, y, v + (rnd() + rnd() - 1) * 16);
        }
    if (fwrite(canvas, width, height, f) != (size_t)height) exit(1);
}

int main(int argc, char **argv) {
    if (argc != 2) return 1;
    FILE *f = fopen(argv[1], "wb");
    if (!f) return 1;
    width = W;
    height = H;
    mountains();
    save(f);
    width = CW;
    height = CH;
    tide();
    save(f);
    form();
    save(f);
    orchard();
    save(f);
    return fclose(f) != 0;
}
