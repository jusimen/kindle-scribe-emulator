.section .rodata
.balign 4
.global fonts
fonts:
.incbin "build/font.bin"
.global art
art:
.incbin "build/art.bin"
