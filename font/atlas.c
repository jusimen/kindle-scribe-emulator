// Build the firmware's grayscale glyph masks using the Mac's installed fonts.
#include <CoreGraphics/CoreGraphics.h>
#include <CoreText/CoreText.h>
#include <err.h>
#include <math.h>
#include <stdio.h>
#include "atlas.h"

// One point maps to one framebuffer pixel.
static const struct {
    const char *name;
    int size;
} faces[] = {
    [SMALL] = {"HelveticaNeue-Medium", 44},
    [LABEL] = {"HelveticaNeue", 52},
    [BOLD] = {"HelveticaNeue-Bold", 54},
    [MEDIUM] = {"HelveticaNeue-Medium", 62},
    [BODY] = {"Georgia", 60},
    [SERIF] = {"Georgia", 80},
    [TITLE] = {"Georgia", 108},
    [DISPLAY] = {"Georgia", 134},
    [ITALIC] = {"Georgia-Italic", 56},
};

static Glyph table[sizeof faces / sizeof *faces][GLYPHS_PER_FACE];

static void render(CTFontRef font, UniChar ch, Glyph *out, CGColorSpaceRef gray,
                   CFMutableDataRef pixels) {
    CGGlyph id;
    if (!CTFontGetGlyphsForCharacters(font, &ch, &id, 1)) errx(1, "Missing glyph for U+%04X", ch);
    out->offset = sizeof table + CFDataGetLength(pixels);
    out->advance =
        lround(CTFontGetAdvancesForGlyphs(font, kCTFontOrientationHorizontal, &id, NULL, 1));
    if (ch == ' ') return;

    // Quartz bounds are y-up relative to the baseline. Round outwards and
    // leave one extra pixel for antialiasing. Bitmap rows are already top-down.
    CGRect box = CTFontGetBoundingRectsForGlyphs(font, kCTFontOrientationHorizontal, &id, NULL, 1);
    out->left = floor(CGRectGetMinX(box)) - 1;
    out->top = -ceil(CGRectGetMaxY(box)) - 1;
    out->width = ceil(CGRectGetMaxX(box)) + 1 - out->left;
    out->height = -floor(CGRectGetMinY(box)) + 1 - out->top;
    CGContextRef ctx = CGBitmapContextCreate(NULL, out->width, out->height, 8, out->width, gray,
                                             kCGImageAlphaNone);
    if (!ctx) errx(1, "Cannot create glyph bitmap");
    CGContextSetShouldSmoothFonts(ctx, false);
    CGContextSetGrayFillColor(ctx, 0, 1);
    CGContextFillRect(ctx, CGRectMake(0, 0, out->width, out->height));
    CGContextSetGrayFillColor(ctx, 1, 1);
    CGPoint pen = CGPointMake(-out->left, out->height + out->top);
    CTFontDrawGlyphs(font, &id, &pen, 1, ctx);
    CFDataAppendBytes(pixels, CGBitmapContextGetData(ctx), out->width * out->height);
    CGContextRelease(ctx);
}

int main(int argc, char **argv) {
    if (argc != 2) errx(1, "Usage: %s output.bin", argv[0]);
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    CFMutableDataRef pixels = CFDataCreateMutable(NULL, 0);
    for (size_t i = 0; i < sizeof faces / sizeof *faces; ++i) {
        CFStringRef name = CFStringCreateWithCString(NULL, faces[i].name, kCFStringEncodingASCII);
        CTFontRef font = CTFontCreateWithName(name, faces[i].size, NULL);
        CFStringRef actual = CTFontCopyPostScriptName(font);
        if (!CFEqual(name, actual)) errx(1, "Missing font: %s", faces[i].name);
        for (int j = 0; j < GLYPHS_PER_FACE; ++j)
            render(font, ' ' + j, &table[i][j], gray, pixels);
        CFRelease(actual);
        CFRelease(font);
        CFRelease(name);
    }
    CGColorSpaceRelease(gray);

    FILE *file = fopen(argv[1], "wb");
    if (!file || fwrite(table, sizeof table, 1, file) != 1 ||
        fwrite(CFDataGetBytePtr(pixels), CFDataGetLength(pixels), 1, file) != 1 ||
        fclose(file) != 0)
        err(1, "%s", argv[1]);
    CFRelease(pixels);
    return 0;
}
