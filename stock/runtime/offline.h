/* Offline navigation for the stock 5.20.1 English Scribe layout. */
#ifndef SCRIBE_OFFLINE_H
#define SCRIBE_OFFLINE_H

#include <X11/Xlib.h>
#include <stdint.h>
#include <string.h>

static int local_notebooks(Display *d, int x, int y) {
    /* Third quarter of the four-tab bar, or the notebook next to Search. */
    int tab = x >= 930 && x < 1395 && y >= 2318 && y < 2480;
    int shortcut = x >= 1615 && x < 1730 && y >= 101 && y < 216;
    if (!tab && !shortcut) return 0;

    Window root = DefaultRootWindow(d), child, focus;
    int rx, ry, revert;
    if (!XTranslateCoordinates(d, root, root, x, y, &rx, &ry, &child) || !child) return 0;
    XGetInputFocus(d, &focus, &revert);
    if (focus == None || focus == PointerRoot) return 0;
    char *app = NULL, *bar = NULL;
    int launcher = XFetchName(d, focus, &app) && strstr(app, "L:A_N:application_A:KPPMainApp_");
    /* The bottom bar can remain mapped underneath a reader or keyboard.
       A modal takes focus even if it doesn't cover the tab itself. */
    int route = launcher && (tab ?
        (XFetchName(d, child, &bar) && strstr(bar, "L:C_N:bottomBar_") &&
         strstr(bar, "_A:kppBottomChrome_")) :
        (child == focus && (strstr(app, "_APPID:KPP-HOME_") ||
                            strstr(app, "_APPID:KPP-LIBRARY_"))));
    if (app) XFree(app);
    if (bar) XFree(bar);
    return route;
}

/* KPP gives unrelated dialogs the same WM_NAME, including destructive
   confirmations. Identify both the rendered message and the Cancel label
   before sending any event. Fingerprint only the interior, since antialiasing
   of the button's outer border depends on the underlying screen. */
static uint32_t fingerprint(const char *pixels, int x, int y, int width, int height) {
    uint32_t value = 2166136261u;
    for (int row = y; row < y + height; ++row)
        for (int col = x; col < x + width; ++col)
            value = (value ^ (unsigned char)pixels[row * 1860 + col]) * 16777619u;
    return value;
}

enum { LIBRARY_PROMPT = 1024, NOTEBOOK_PROMPT = 976 };

static int registration_prompt(const char *pixels) {
    /* Reject ordinary frames in constant time using the modal's two borders. */
    const unsigned char *row = (const unsigned char *)pixels + 1100 * 1860;
    if (row[405] || row[415] != 255 || row[1453]) return 0;
    if (fingerprint(pixels, 445, LIBRARY_PROMPT + 36, 965, 189) == 0x9c65822eu)
        return LIBRARY_PROMPT;
    if (fingerprint(pixels, 445, NOTEBOOK_PROMPT + 36, 965, 189) == 0x4615c91eu)
        return NOTEBOOK_PROMPT;
    return 0;
}

static Window decline_registration(Display *d, int top, const char *pixels, Window previous) {
    if (!top || fingerprint(pixels, 980, top + 330, 166, 55) !=
            (top == LIBRARY_PROMPT ? 0x0c977bb9u : 0xef7d13f2u)) return previous;
    /* KPP can restore focus to the application while leaving a stack of
       dialogs on top. Address only the visible window under Cancel. */
    Window w, root = DefaultRootWindow(d);
    int rx, ry, x = 657, y = 320;
    if (!XTranslateCoordinates(d, root, root, 405 + x, top + y, &rx, &ry, &w) ||
        !w || w == previous) return previous;
    XWindowAttributes a;
    if (!XGetWindowAttributes(d, w, &a) || a.map_state != IsViewable ||
        a.x != 405 || a.y != top || a.width != 1049 ||
        a.height != (top == LIBRARY_PROMPT ? 432 : 428)) return previous;
    char *name = NULL;
    if (!XFetchName(d, w, &name)) return previous;
    int modal = strstr(name, "L:D_N:overlay_") && strstr(name, "_A:Modal Window_") &&
                strstr(name, "_owner:com.lab126.KPPMainApp_");
    XFree(name);
    if (!modal) return previous;

    /* GTK needs the pointer inside the button. Address both events to this
       specific window so a late dismissal can't click through to a book. */
    XWarpPointer(d, None, w, 0, 0, 0, 0, x, y);
    XSync(d, False);
    XEvent msg = {0};
    msg.xbutton = (XButtonEvent){
        .type = ButtonPress, .display = d, .window = w, .root = DefaultRootWindow(d),
        .x = x, .y = y, .x_root = a.x + x, .y_root = a.y + y,
        .button = Button1, .same_screen = True
    };
    XSendEvent(d, w, False, ButtonPressMask, &msg);
    msg.xbutton.type = ButtonRelease;
    msg.xbutton.state = Button1Mask;
    XSendEvent(d, w, False, ButtonReleaseMask, &msg);
    XFlush(d);
    return w;
}
#endif
