#pragma once

void board_init(void);

// Bytes on the virtual serial port signal ownership of the shared buffers.
void board_send(char c);
void board_wait(void);
