#pragma once
#include "device.h"
#include "../font/atlas.h"

enum { BLACK = 25, MUTED = 88, RULE = 191, WHITE = 249 };

enum { BANNER_W = 1660, BANNER_H = 780, COVER_W = 496, COVER_H = 680 };

enum { HOUSE, BOOKS, NOTE, GRID, SLIDERS, LEFT, RIGHT, PEN, ERASER, UNDO };

void box(int x, int y, int w, int h, int shade);
void dot(int x, int y, int radius, int shade);
void stroke(int x, int y, int u, int v, int radius, int shade);
void icon(int id, int x, int y, int shade);
void picture(int id, int x, int y);
void text(int font, int x, int y, const char *s, int shade);
void center(int font, int x, int y, const char *s, int shade);
void right(int font, int x, int y, const char *s, int shade);
void paragraph(int font, int y, const char *s, int shade);
