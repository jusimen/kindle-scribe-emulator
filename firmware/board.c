#include "board.h"
#include <stdint.h>

// QEMU virt with GICv2 and the first PL011 (SPI 1, interrupt ID 33).
#define REG32(addr) (*(volatile uint32_t *)(addr))
#define REG8(addr) (*(volatile uint8_t *)(addr))
#define GICD 0x08000000
#define GICC 0x08010000
#define UART 0x09000000
#define UART_IRQ 33
#define UART_DR REG32(UART + 0x00)
#define UART_FR REG32(UART + 0x18)

void board_init(void) {
    REG32(UART + 0x2c) = 3 << 5; // 8-bit words, FIFO disabled
    REG32(UART + 0x30) = 0x301;  // UART, TX and RX enabled
    REG32(UART + 0x38) = 1 << 4; // RX interrupt on a single byte

    REG8(GICD + 0x400 + UART_IRQ) = 0x80; // interrupt priority
    REG8(GICD + 0x800 + UART_IRQ) = 1;    // deliver to CPU 0
    REG32(GICD + 0x104) = 1 << (UART_IRQ - 32);
    REG32(GICD) = 1;
    REG32(GICC + 4) = 0xff; // accept all priorities
    REG32(GICC) = 1;
}

void board_send(char c) {
    __asm__ volatile("dmb sy" ::: "memory");
    while (UART_FR & (1 << 5)) {
    } // TX full
    UART_DR = (unsigned char)c;
}

void board_wait(void) {
    // IRQs stay masked in CPSR. The level-sensitive interrupt wakes WFI
    // without entering an IRQ handler. Reading DR deasserts the interrupt.
    while (UART_FR & (1 << 4)) { // RX empty
        __asm__ volatile("dsb sy\n\twfi" ::: "memory");
    }
    (void)UART_DR;
    __asm__ volatile("dmb sy" ::: "memory");
}
