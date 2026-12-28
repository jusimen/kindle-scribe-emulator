// SPDX-License-Identifier: GPL-2.0-only
// QEMU-only board information and linear RAM display for the Scribe lab.
// No hardware registers, device credentials or physical-panel operations.
#include <linux/fb.h>
#include <linux/init.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/vmalloc.h>

enum { WIDTH = 1860, HEIGHT = 2480, SIZE = WIDTH * HEIGHT };

static int board_id_show(struct seq_file *seq, void *data)
{
	seq_puts(seq, "P002WS0100000000");
	return 0;
}

static int device_type_show(struct seq_file *seq, void *data)
{
	seq_puts(seq, "A12KI9K1KHHBVF");
	return 0;
}

// Deliberately fictitious identifier for this offline, simulated board.
static int usid_show(struct seq_file *seq, void *data)
{
	seq_puts(seq, "EMU0000000000000");
	return 0;
}

static int scribe_mmap(struct fb_info *info, struct vm_area_struct *vma)
{
	return remap_vmalloc_range(vma, info->screen_buffer, vma->vm_pgoff);
}

static const struct fb_ops scribe_ops = {
	.owner = THIS_MODULE,
	.fb_read = fb_sys_read,
	.fb_write = fb_sys_write,
	.fb_mmap = scribe_mmap,
	.fb_fillrect = sys_fillrect,
	.fb_copyarea = sys_copyarea,
	.fb_imageblit = sys_imageblit,
};

static int __init scribe_init(void)
{
	struct fb_info *info = framebuffer_alloc(0, NULL);
	int ret, i;

	if (!info)
		return -ENOMEM;
	info->fbops = &scribe_ops;
	info->flags = FBINFO_DEFAULT | FBINFO_VIRTFB;
	info->fix = (struct fb_fix_screeninfo) {
		.id = "Scribe virtual",
		.type = FB_TYPE_PACKED_PIXELS,
		.visual = FB_VISUAL_STATIC_PSEUDOCOLOR,
		.smem_len = SIZE,
		.line_length = WIDTH,
	};
	info->var = (struct fb_var_screeninfo) {
		.xres = WIDTH, .xres_virtual = WIDTH,
		.yres = HEIGHT, .yres_virtual = HEIGHT,
		.width = 157, .height = 210, .bits_per_pixel = 8,
		.grayscale = 1, .red.length = 8, .green.length = 8, .blue.length = 8,
	};
	info->screen_size = SIZE;
	info->screen_buffer = vmalloc_user(PAGE_ALIGN(SIZE));
	if (!info->screen_buffer) {
		ret = -ENOMEM;
		goto release;
	}
	memset(info->screen_buffer, 0xff, SIZE);
	ret = fb_alloc_cmap(&info->cmap, 256, 0);
	if (ret)
		goto free_ram;
	for (i = 0; i < 256; i++)
		info->cmap.red[i] = info->cmap.green[i] = info->cmap.blue[i] = i * 257;
	ret = register_framebuffer(info);
	if (ret)
		goto free_cmap;
	if (!proc_create_single("board_id", 0444, NULL, board_id_show))
		goto remove_fb;
	if (!proc_create_single("device_type_id", 0444, NULL, device_type_show))
		goto remove_board;
	if (proc_create_single("usid", 0444, NULL, usid_show))
		return 0;
	remove_proc_entry("device_type_id", NULL);
remove_board:
	remove_proc_entry("board_id", NULL);
remove_fb:
	unregister_framebuffer(info);
	ret = -ENOMEM;
free_cmap:
	fb_dealloc_cmap(&info->cmap);
free_ram:
	vfree(info->screen_buffer);
release:
	framebuffer_release(info);
	return ret;
}
device_initcall(scribe_init);
MODULE_LICENSE("GPL");
