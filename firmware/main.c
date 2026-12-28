#include "board.h"
#include "books.h"
#include "draw.h"

enum Screen {
    DASH = 'H',
    LIBRARY = 'L',
    READER = 'R',
    NOTEBOOK = 'N',
    APPS = 'A',
    SETTINGS = 'P',
    SLEEP = 'S',
    STORE = 'K'
};

enum { NAV_Y = 2190, PAD_TOP = 370, STROKES = 2048, POINTS = 65536 };

typedef struct {
    uint32_t first;
    uint16_t count, erase;
} Mark;

typedef struct {
    uint32_t magic;
    int current, page[BOOK_COUNT], large, clock12;
    int marks, points;
    Mark marks_list[STROKES];
    Point path[POINTS];
} Journal;

static Journal *const journal = SAVE;
static enum Screen scene = DASH, origin = DASH, suspended;
static int erasing, confirm_clear, full;

static const enum Screen tabs[] = {DASH, LIBRARY, NOTEBOOK, APPS};

static const char *const labels[] = {"Home", "Library", "Notebook", "Apps"};

static void status(void) {
    int hour = INPUT->hour, minute = INPUT->minute;
    char time[] = "00:00 AM";
    if (journal->clock12) {
        time[6] = hour < 12 ? 'A' : 'P';
        hour = (hour + 11) % 12 + 1;
    } else
        time[5] = 0;
    time[0] = '0' + hour / 10;
    time[1] = '0' + hour % 10;
    time[3] = '0' + minute / 10;
    time[4] = '0' + minute % 10;
    text(BOLD, 100, 103, time + (journal->clock12 && hour < 10), BLACK);
    // Simulated wireless and battery indicators.
    for (int a = -36; a <= 36; a++) {
        box(1452 + a, 53 + a * a / 80, 1, 8, BLACK);
        if (a >= -23 && a <= 23) box(1452 + a, 70 + a * a / 55, 1, 8, BLACK);
    }
    dot(1452, 96, 7, BLACK);
    right(SMALL, 1622, 96, "84%", BLACK);
    box(1650, 56, 99, 44, BLACK);
    box(1656, 62, 87, 32, WHITE);
    box(1660, 66, 67, 24, BLACK);
    box(1752, 69, 7, 18, BLACK);
}

static void heading(const char *s) {
    text(DISPLAY, 100, 302, s, BLACK);
    icon(SLIDERS, 1698, 256, BLACK);
}

static void nav(void) {
    box(0, NAV_Y, WIDTH, 3, RULE);
    for (int i = 0; i < 4; i++) {
        int x = WIDTH * (2 * i + 1) / 8, active = tabs[i] == scene;
        int color = active ? BLACK : MUTED;
        if (active) box(x - 108, NAV_Y, 216, 13, BLACK);
        icon(i, x, 2301, color);
        center(active ? BOLD : LABEL, x, 2420, labels[i], color);
    }
}

static void bar(int x, int y, int w, int index) {
    int p = journal->page[index] + 1;
    box(x, y, w, 16, 155);
    box(x, y, w * p / PAGES, 16, BLACK);
    const char *pct[] = {"25%", "50%", "75%", "100%"};
    text(BOLD, x + w + 44, y + 27, pct[p - 1], BLACK);
}

static int shelf(int slot) { return slot >= journal->current ? slot + 1 : slot; }

static void cover(int id, int x, int y) {
    int mid = x + COVER_W / 2;
    if (id == 0) {
        box(x, y, COVER_W, COVER_H, 210);
        center(BODY, mid, y + 120, "The Long", BLACK);
        center(TITLE, mid, y + 240, "Trail", BLACK);
        for (int i = 0; i < 5; i++) {
            int k = mid - 148 + i * 74;
            for (int j = 0; j < 212; j++)
                box(k - j / 4, y + 383 + j - ((i % 2) * 77), 1 + j / 2, 1, BLACK);
        }
        box(x, y + 594, COVER_W, 86, BLACK);
        center(SMALL, mid, y + 650, "CLARA WEST", WHITE);
    } else {
        picture(id, x, y);
        if (id == 1) {
            center(SERIF, mid, y + 121, "Low Tide", WHITE);
            center(SMALL, mid, y + 627, "ELIAS REED", WHITE);
        } else if (id == 2) {
            center(DISPLAY, mid, y + 134, "Forma", BLACK);
            center(SMALL, mid, y + 188, "NOA KLEIN", BLACK);
        } else {
            center(ITALIC, mid, y + 268, "The", BLACK);
            center(SERIF, mid, y + 366, "Orchard", BLACK);
            center(SMALL, mid, y + 456, "MARA VALE", BLACK);
        }
    }
}

static void home(void) {
    heading("Home");
    int id = journal->current;
    picture(0, 100, 385);
    text(SMALL, 176, 518, "C O N T I N U E   R E A D I N G", BLACK);
    text(TITLE, 172, 675, books[id].title, BLACK);
    text(MEDIUM, 178, 777, books[id].author, BLACK);
    bar(178, 881, 442, id);
    text(SERIF, 100, 1335, "My library", BLACK);
    right(LABEL, 1650, 1331, "View all", BLACK);
    icon(RIGHT, 1720, 1312, BLACK);
    for (int i = 0; i < 3; i++)
        cover(shelf(i), 100 + 582 * i, 1425);
    nav();
}

static void library(void) {
    heading("Library");
    for (int i = 0; i < BOOK_COUNT; i++) {
        int y = 400 + i * 430;
        box(100, y, 1660, 3, RULE);
        text(SERIF, 104, y + 141, books[i].title, BLACK);
        text(LABEL, 104, y + 237, books[i].author, MUTED);
        bar(106, y + 319, 450, i);
        icon(RIGHT, 1690, y + 206, BLACK);
    }
    nav();
}

static void reader(void) {
    int id = journal->current, p = journal->page[id];
    icon(LEFT, 142, 252, BLACK);
    text(LABEL, 230, 270, origin == LIBRARY ? "Library" : "Home", BLACK);
    right(SERIF, 1760, 278, "Aa", BLACK);
    box(100, 375, 1660, 3, RULE);
    text(TITLE, 133, 643, books[id].title, BLACK);
    text(ITALIC, 136, 760, books[id].author, MUTED);
    paragraph(journal->large ? SERIF : BODY, 994, books[id].pages[p], BLACK);
    box(100, NAV_Y, 1660, 3, RULE);
    char page[] = "Page 1 of 4";
    page[5] = '1' + p;
    center(LABEL, 930, 2355, page, MUTED);
    icon(LEFT, 150, 2334, p ? BLACK : RULE);
    if (p < PAGES - 1)
        icon(RIGHT, 1710, 2334, BLACK);
    else
        right(BOLD, 1750, 2355, "Done", BLACK);
}

static void row(int y, const char *title, const char *value) {
    box(100, y, 1660, 3, RULE);
    text(MEDIUM, 100, y + 140, title, BLACK);
    right(LABEL, 1760, y + 140, value, MUTED);
}

static void apps(void) {
    heading("Apps");
    row(411, "KPM Store", INPUT->store ? "Mac preview" : "Preview unavailable");
    row(641, "Notebook", "Open");
    row(871, "Settings", "Open");
    text(SERIF, 100, 1390, "Virtual device", BLACK);
    text(LABEL, 100, 1530, "QEMU virt   /   ARMv7   /   64 MiB", MUTED);
    text(LABEL, 100, 1630, "1860 x 2480   /   8-bit grayscale", MUTED);
    if (INPUT->store)
        text(SMALL, 100, 1810, "Package changes stay within the Store preview.", MUTED);
    else
        text(SMALL, 100, 1810, "Run make store on the Mac and refresh to enable the preview.",
             MUTED);
    nav();
}

static void settings(void) {
    icon(LEFT, 145, 258, BLACK);
    text(SERIF, 250, 284, "Settings", BLACK);
    row(411, "Reading text", journal->large ? "Large" : "Standard");
    row(641, "Clock", journal->clock12 ? "12 hour" : "24 hour");
    box(100, 871, 1660, 3, RULE);
    text(SERIF, 100, 1210, "Grayscale test", BLACK);
    for (int i = 0; i < 16; i++)
        box(100 + i * 104, 1310, 104, 300, i * 17);
    text(LABEL, 100, 1720, "Black", MUTED);
    right(LABEL, 1760, 1720, "White", MUTED);
}

static void notebook(void) {
    text(TITLE, 100, 293, "Notebook", BLACK);
    if (confirm_clear) {
        right(BOLD, 1380, 275, "Cancel", BLACK);
        right(BOLD, 1760, 275, "Clear all", BLACK);
    } else {
        icon(PEN, 1040, 254, erasing ? MUTED : BLACK);
        icon(ERASER, 1250, 254, erasing ? BLACK : MUTED);
        box((erasing ? 1250 : 1040) - 59, 330, 118, 10, BLACK);
        icon(UNDO, 1460, 250, journal->marks ? BLACK : RULE);
        right(LABEL, 1760, 275, "Clear", BLACK);
    }
    for (int i = 0; i < journal->marks; i++) {
        const Mark *m = journal->marks_list + i;
        const Point *p = journal->path + m->first;
        for (int j = 0; j < m->count; j++) {
            Point a = p[j ? j - 1 : 0], b = p[j];
            stroke(a.x, a.y, b.x, b.y, m->erase ? 38 : 4 + b.pressure / 100,
                   m->erase ? WHITE : BLACK);
        }
    }
    // Ruling belongs to the paper. An eraser removes only the ink.
    for (int y = 432; y < NAV_Y; y += 108) {
        for (int j = 0; j < 2; j++)
            for (int x = 72; x < 1788; x++) {
                uint8_t *p = FRAME + (y + j) * WIDTH + x;
                if (*p == WHITE) *p = 201;
            }
    }
    box(0, NAV_Y, WIDTH, 40, WHITE);
    if (full) {
        box(0, 2050, WIDTH, 140, WHITE);
        center(LABEL, 930, 2140, "Page full. Undo a stroke or clear the page.", BLACK);
    }
    nav();
}

static void save_ink(void) {
    int n = INPUT->count;
    if (!n || n > MAX_POINTS) return;
    if (journal->marks >= STROKES || journal->points + n > POINTS) {
        full = 1;
        return;
    }
    for (int i = 0; i < n; i++) {
        Point p = INPUT->points[i];
        if (p.y < PAD_TOP + 10) p.y = PAD_TOP + 10;
        if (p.y >= NAV_Y) p.y = NAV_Y - 1;
        journal->path[journal->points + i] = p;
    }
    journal->marks_list[journal->marks++] = (Mark){journal->points, n, erasing};
    journal->points += n;
}

static void notebook_tap(int x, int y) {
    if (confirm_clear) {
        if (y < PAD_TOP && x >= 1440) {
            journal->marks = 0;
            journal->points = 0;
            full = 0;
        }
        confirm_clear = 0;
    } else if (y >= PAD_TOP)
        save_ink();
    else if (x >= 1570)
        confirm_clear = 1;
    else if (x >= 1355 && journal->marks) {
        journal->points = journal->marks_list[--journal->marks].first;
        full = 0;
    } else if (x >= 930 && x < 1355)
        erasing = x >= 1145;
}

static void open_book(int id) {
    journal->current = id;
    origin = scene;
    scene = READER;
}

static void turn_page(int forward) {
    int *p = &journal->page[journal->current];
    if (forward) {
        if (*p == PAGES - 1)
            scene = origin;
        else
            (*p)++;
    } else if (*p)
        (*p)--;
}

static void tap(int x, int y) {
    if (y < 150) return;
    if (scene == SETTINGS) {
        if (y < 375 && x < 600) scene = origin;
        if (y >= 411 && y < 641) journal->large ^= 1;
        if (y >= 641 && y < 871) journal->clock12 ^= 1;
    } else if (scene == READER) {
        if (y >= 375)
            turn_page(x >= 930);
        else if (x < 680)
            scene = origin;
        else if (x >= 1450)
            journal->large ^= 1;
    } else if (y >= NAV_Y) {
        scene = tabs[x * 4 / WIDTH];
        confirm_clear = 0;
    } else if (scene == NOTEBOOK)
        notebook_tap(x, y);
    else if (x >= 1500 && y < 365) {
        origin = scene;
        scene = SETTINGS;
    } else if (scene == DASH) {
        if (y >= 385 && y < 1165) open_book(journal->current);
        if (y >= 1190 && y < 1400) scene = LIBRARY;
        if (y >= 1425 && y < 2105 && x >= 100 && x < 1760 && (x - 100) % 582 < COVER_W)
            open_book(shelf((x - 100) / 582));
    } else if (scene == LIBRARY && y >= 400 && y < 2120)
        open_book((y - 400) / 430);
    else if (scene == APPS) {
        if (y >= 411 && y < 641 && INPUT->store) scene = STORE;
        if (y >= 641 && y < 871) scene = NOTEBOOK;
        if (y >= 871 && y < 1101) {
            origin = APPS;
            scene = SETTINGS;
        }
    }
}

static void handle(void) {
    int k = INPUT->kind;
    if (scene == SLEEP) {
        if (k == POWER || k == TAP) scene = suspended;
    } else if (k == POWER) {
        suspended = scene;
        scene = SLEEP;
    } else if (k == HOME) {
        scene = DASH;
        confirm_clear = 0;
    } else if (k == BACK) {
        if (confirm_clear)
            confirm_clear = 0;
        else
            scene = (scene == READER || scene == SETTINGS) ? origin : DASH;
    } else if (k == TAP)
        tap(INPUT->points->x, INPUT->points->y);
    else if (k == INK && scene == NOTEBOOK && !confirm_clear)
        save_ink();
    else if ((k == NEXT || k == PREV) && scene == READER)
        turn_page(k == NEXT);
}

static void draw(void) {
    if (scene == STORE) return; // Mac preview owns this surface.
    box(0, 0, WIDTH, HEIGHT, WHITE);
    if (scene != SLEEP) status();
    switch (scene) {
    case DASH: home(); break;
    case LIBRARY: library(); break;
    case READER: reader(); break;
    case NOTEBOOK: notebook(); break;
    case SETTINGS: settings(); break;
    case APPS: apps(); break;
    case SLEEP:
        picture(0, 100, 709);
        center(SERIF, 930, 1680, "Sleeping", BLACK);
        center(LABEL, 930, 1810, "Tap to wake", MUTED);
        break;
    case STORE: break;
    }
}

void main(void) {
    board_init();
    if (journal->magic != 0x53435231) {
        for (unsigned i = 0; i < sizeof(*journal); i++)
            ((uint8_t *)journal)[i] = 0;
        journal->page[0] = 1;
        journal->magic = 0x53435231;
    }
    board_send('!');
    for (;;) {
        board_wait();
        handle();
        draw();
        board_send(scene == NOTEBOOK && erasing ? 'E' : scene);
    }
}
