#pragma once
#include <stdint.h>

// Virtual Scribe interface. Keep in sync with machine.py.
#define WIDTH 1860
#define HEIGHT 2480
#define MAX_POINTS 1024
#define FRAME ((uint8_t *)0x42000000)
#define INPUT ((const Event *)0x41f00000)
#define SAVE ((void *)0x42800000)

typedef struct {
    uint16_t x, y, pressure;
} Point;

typedef struct {
    uint16_t kind, count, hour, minute, store;
    Point points[MAX_POINTS];
} Event;

enum { BOOT, TAP, INK, HOME, BACK, POWER, NEXT, PREV, REFRESH, TICK };
