#include "draw.h"

extern const uint8_t fonts[], art[];

static int abs_i(int a) { return a < 0 ? -a : a; }

void box(int x, int y, int w, int h, int shade) {
    if (x < 0) {
        w += x;
        x = 0;
    }
    if (y < 0) {
        h += y;
        y = 0;
    }
    if (x + w > WIDTH) w = WIDTH - x;
    if (y + h > HEIGHT) h = HEIGHT - y;
    for (int j = 0; j < h; j++)
        for (int i = 0; i < w; i++)
            FRAME[(y + j) * WIDTH + x + i] = shade;
}

void dot(int x, int y, int r, int shade) {
    for (int j = -r; j <= r; j++) {
        int i = r;
        while (i * i + j * j > r * r)
            i--;
        box(x - i, y + j, 2 * i + 1, 1, shade);
    }
}

void stroke(int x, int y, int u, int v, int r, int shade) {
    int dx = abs_i(u - x), dy = abs_i(v - y), steps = dx > dy ? dx : dy;
    int step = r > 3 ? r / 3 : 1;
    for (int i = 0; i < steps; i += step)
        dot(x + (u - x) * i / steps, y + (v - y) * i / steps, r, shade);
    dot(u, v, r, shade);
}

void picture(int id, int x, int y) {
    int w = id ? COVER_W : BANNER_W, h = id ? COVER_H : BANNER_H;
    const uint8_t *p = art + (id ? BANNER_W * BANNER_H + (id - 1) * COVER_W * COVER_H : 0);
    int r = id ? 6 : 34;
    for (int j = 0; j < h; j++) {
        int a = 0, b = j < r ? r - j : j >= h - r ? j - h + r + 1 : 0;
        while ((a - r) * (a - r) + b * b > r * r)
            a++;
        for (int i = a; i < w - a; i++)
            FRAME[(j + y) * WIDTH + x + i] = p[j * w + i];
    }
}

static const Glyph *glyph(int f, char c) {
    if (c < ' ' || c >= ' ' + GLYPHS_PER_FACE) c = '?';
    return (const Glyph *)fonts + GLYPHS_PER_FACE * f + (c - ' ');
}

static int length(int f, const char *s) {
    int w = 0;
    while (*s)
        w += glyph(f, *s++)->advance;
    return w;
}

void text(int f, int x, int y, const char *s, int shade) {
    while (*s) {
        const Glyph *g = glyph(f, *s++);
        const uint8_t *mask = fonts + g->offset;
        for (int j = 0; j < g->height; j++) {
            int v = y + g->top + j;
            for (int i = 0; i < g->width; i++) {
                int u = x + g->left + i, a = *mask++;
                if (a && (unsigned)u < WIDTH && (unsigned)v < HEIGHT) {
                    uint8_t *p = FRAME + v * WIDTH + u;
                    *p = (*p * (255 - a) + shade * a + 127) / 255;
                }
            }
        }
        x += g->advance;
    }
}

void center(int f, int x, int y, const char *s, int c) { text(f, x - length(f, s) / 2, y, s, c); }

void right(int f, int x, int y, const char *s, int c) { text(f, x - length(f, s), y, s, c); }

// Word wrap the bundled short stories. Coordinates for text are baselines.
void paragraph(int f, int y, const char *s, int c) {
    int line_height = f == BODY ? 96 : 120;
    while (*s) {
        int n = 0, space = 0, w = 0;
        char line[96];
        while (s[n] && n < 95 && (w += glyph(f, s[n])->advance) <= WIDTH - 272) {
            if (s[n] == ' ') space = n;
            line[n] = s[n];
            n++;
        }
        if (s[n] && space) n = space;
        line[n] = 0;
        text(f, 136, y, line, c);
        y += line_height;
        s += n;
        while (*s == ' ')
            s++;
    }
}

void icon(int id, int x, int y, int c) {
#define L(a, b, u, v) stroke(x + (a), y + (b), x + (u), y + (v), 5, c)
    switch (id) {
    case HOUSE:
        L(-42, -3, 0, -40);
        L(0, -40, 42, -3);
        L(-32, -8, -32, 37);
        L(32, -8, 32, 37);
        L(-32, 37, -10, 37);
        L(10, 37, 32, 37);
        L(-10, 37, -10, 10);
        L(10, 37, 10, 10);
        L(-10, 10, 10, 10);
        break;
    case BOOKS:
        L(-35, -36, -35, 36);
        L(-12, -36, -12, 36);
        L(9, -35, 35, 35);
        break;
    case NOTE:
        L(-31, -39, 31, -39);
        L(-31, 39, 31, 39);
        L(-31, -39, -31, 39);
        L(31, -39, 31, 39);
        for (int i = -23; i <= 23; i += 23)
            L(-40, i, -22, i);
        L(-5, -15, 14, -15);
        break;
    case GRID:
        for (int a = -22; a <= 22; a += 44)
            for (int b = -22; b <= 22; b += 44) {
                L(a - 13, b - 13, a + 13, b - 13);
                L(a - 13, b + 13, a + 13, b + 13);
                L(a - 13, b - 13, a - 13, b + 13);
                L(a + 13, b - 13, a + 13, b + 13);
            }
        break;
    case SLIDERS:
        for (int i = -1; i <= 1; i += 2) {
            L(-44, i * 20, 44, i * 20);
            dot(x - i * 18, y + i * 20, 17, c);
            dot(x - i * 18, y + i * 20, 8, WHITE);
        }
        break;
    case LEFT:
    case RIGHT: {
        int d = id == LEFT ? -1 : 1;
        L(-34 * d, 0, 34 * d, 0);
        L(9 * d, -25, 34 * d, 0);
        L(9 * d, 25, 34 * d, 0);
        break;
    }
    case PEN:
        L(-34, 34, -27, 9);
        L(-34, 34, -9, 27);
        L(-27, 9, 19, -37);
        L(-9, 27, 37, -19);
        L(19, -37, 37, -19);
        L(7, -25, 25, -7);
        break;
    case ERASER:
        L(-38, 10, 8, -36);
        L(-38, 10, -16, 32);
        L(-16, 32, 38, 32);
        L(8, -36, 38, -6);
        L(38, -6, 0, 32);
        L(-20, -8, 10, 22);
        break;
    case UNDO:
        L(-35, 0, -10, -25);
        L(-35, 0, -10, 25);
        L(-35, 0, 19, 0);
        L(19, 0, 31, 12);
        L(31, 12, 31, 30);
        break;
    }
#undef L
}
