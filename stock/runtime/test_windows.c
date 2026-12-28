/* A dismissed dialog must return focus to Settings even over the keyboard. */
#include <X11/Xlib.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include "offline.h"

static Display *d;
static Window root;

static Window show(const char *name, int width, int height) {
    Window w = XCreateSimpleWindow(d, root, 0, 0, width, height, 0, 0, 0);
    XStoreName(d, w, name);
    XMapWindow(d, w);
    return w;
}

static void check(const char *step, Window target, Window under_pointer) {
    Window focus, child, r;
    int revert, x, y, rx, ry;
    unsigned mask;
    for (int i = 0; i < 150; i++) {
        XGetInputFocus(d, &focus, &revert);
        XQueryPointer(d, root, &r, &child, &rx, &ry, &x, &y, &mask);
        if (focus == target && (!under_pointer || child == under_pointer)) return;
        usleep(10000);
    }
    fprintf(stderr, "%s: focus 0x%lx (expected 0x%lx), pointer over 0x%lx (expected 0x%lx)\n",
            step, focus, target, child, under_pointer);
    exit(1);
}

int main(void) {
    d = XOpenDisplay(NULL);
    if (!d) return 1;
    root = DefaultRootWindow(d);
    Window app = show("L:A_N:application_A:KPPMainApp_ID:com.lab126.KPPMainApp_APPID:KPP-SETTINGS",
                      1860, 2379);
    check("Settings", app, None);
    Window dialog = show("L:D_N:dialog_M:dismissible", 900, 600);
    check("dialog", dialog, None);
    Window kb = show("L:KB_N:keyboard_KBS:S", 1860, 820);
    XWarpPointer(d, None, root, 0, 0, 0, 0, 320, 1996);
    check("keyboard", dialog, kb);
    XUnmapWindow(d, dialog);
    check("dismiss dialog", app, kb);
    XStoreName(d, kb, "L:KB_N:keyboard_KBS:H");
    check("hide keyboard", app, app);
    XStoreName(d, kb, "L:KB_N:keyboard_KBS:S");
    check("reopen keyboard", app, kb);

    /* A nested dialog should return to its parent, then back to the app. */
    XMapWindow(d, dialog);
    check("remap dialog", dialog, kb);
    Window nested = show("L:D_N:dialog_M:dismissible", 600, 400);
    check("nested dialog", nested, kb);
    XDestroyWindow(d, nested);
    check("destroy nested dialog", dialog, kb);
    XDestroyWindow(d, dialog);
    check("destroy parent dialog", app, kb);

    /* Closing a window behind the active dialog must not steal focus. */
    dialog = show("L:D_N:dialog_M:dismissible", 900, 600);
    check("parent", dialog, kb);
    nested = show("L:D_N:dialog_M:dismissible", 600, 400);
    check("child", nested, kb);
    XDestroyWindow(d, dialog);
    XStoreName(d, kb, "L:KB_N:keyboard_KBS:H");
    check("close inactive parent", nested, app);
    XDestroyWindow(d, nested);
    check("close child", app, app);

    Window bar = show("L:C_N:bottomBar_A:kppBottomChrome_ID:system", 1860, 162);
    XWarpPointer(d, None, root, 0, 0, 0, 0, 1180, 2400);
    check("bottom bar", app, bar);
    if (!local_notebooks(d, 1180, 2400) || local_notebooks(d, 610, 2400) ||
        local_notebooks(d, 1180, 2300) || local_notebooks(d, 1600, 2400)) {
        fputs("Incorrect Notebooks tab bounds\n", stderr);
        return 1;
    }
    XStoreName(d, kb, "L:KB_N:keyboard_KBS:S");
    check("keyboard over bottom bar", app, kb);
    if (local_notebooks(d, 1180, 2400)) return 1;
    XStoreName(d, kb, "L:KB_N:keyboard_KBS:H");
    check("bar restored", app, bar);
    dialog = show("L:D_N:overlay_A:Modal Window_owner:com.lab126.KPPMainApp_AKB:true", 1049, 432);
    check("modal over app", dialog, bar);
    static char other_dialog[1860*2480];
    if (local_notebooks(d, 1180, 2400) || registration_prompt(other_dialog) ||
        decline_registration(d, LIBRARY_PROMPT, other_dialog, None)) return 1;
    XDestroyWindow(d, dialog);
    check("dialog dismissed", app, bar);
    if (!local_notebooks(d, 1180, 2400)) return 1;
    Window reader = show("L:A_N:application_A:NotebookWindow", 1860, 2480);
    check("notebook page", reader, reader);
    if (local_notebooks(d, 1180, 2400)) return 1;
    XDestroyWindow(d, reader);
    XStoreName(d, app, "L:A_N:application_A:KPPMainApp_APPID:KPP-LIBRARY_WT:true");
    check("Library", app, bar);
    if (!local_notebooks(d, 1665, 151) || local_notebooks(d, 1790, 151) ||
        local_notebooks(d, 1250, 151)) return 1;
    XCloseDisplay(d);
    puts("PASS: Keyboard focus and offline Notebooks tab routing");
    return 0;
}
