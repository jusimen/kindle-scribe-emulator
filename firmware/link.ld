ENTRY(_start)

/* QEMU virt RAM starts at 0x40000000. Leave 1 MiB for the stack
   below _stack_top, with the host mailbox at 0x41f00000. */
_stack_top = 0x41e00000;
PHDRS {
    code PT_LOAD FLAGS(5);
    data PT_LOAD FLAGS(6);
}
SECTIONS {
    . = 0x40010000;
    .text : { KEEP(*(.text.boot)) *(.text*) } :code
    .rodata : { *(.rodata*) } :code
    .ARM.exidx : { *(.ARM.exidx*) } :code

    .data : { *(.data*) } :data
    .bss (NOLOAD) : ALIGN(4) {
        _bss_start = .;
        *(.bss*) *(COMMON)
        . = ALIGN(4);
        _bss_end = .;
    } :data
    ASSERT(. <= _stack_top - 0x100000, "Firmware overlaps stack")
}
