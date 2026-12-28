// Copy this file to examples/myreader.c and run make run APP=myreader.
#include "board.h"
#include "device.h"

void main(void) {
    int x = WIDTH / 2, y = HEIGHT / 2;
    board_init();
    board_send('!');
    for (;;) {
        board_wait();
        if (INPUT->kind == TAP) {
            x = INPUT->points[0].x;
            y = INPUT->points[0].y;
        }
        // Draw a crosshair over 16 gray bands. Every pixel belongs to the guest.
        for (int row = 0; row < HEIGHT; ++row) {
            int gray = row * 16 / HEIGHT * 17;
            for (int col = 0; col < WIDTH; ++col) {
                int line = (col >= x - 3 && col <= x + 3) || (row >= y - 3 && row <= y + 3);
                FRAME[row * WIDTH + col] = line ? 255 - gray : gray;
            }
        }
        board_send('X');
    }
}
