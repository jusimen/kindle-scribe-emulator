#pragma once
#include <stdint.h>

enum { SMALL, LABEL, BOLD, MEDIUM, BODY, SERIF, TITLE, DISPLAY, ITALIC };
enum { GLYPHS_PER_FACE = 95 }; // Printable ASCII, starting at space.

// The Mac host and ARM guest both use little-endian integers.
typedef struct {
    uint32_t offset;
    uint16_t width, height;
    int16_t left, top;
    uint16_t advance, reserved;
} Glyph;

_Static_assert(sizeof(Glyph) == 16, "Unexpected glyph layout");
