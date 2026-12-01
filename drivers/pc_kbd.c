/*
 * Copyright (C) 2003, 2004 Stefan Reinauer
 *
 * See the file "COPYING" for further information about
 * the copyright and warranty status of this work.
 */

#include "config.h"
#include "libopenbios/bindings.h"
#include "kernel/kernel.h"
#include "drivers/drivers.h"
#include "libc/vsprintf.h"

/* ******************************************************************
 *          simple polling video/keyboard console functions
 * ****************************************************************** */

#define SER_SIZE 8
#define KBD_POLL_LIMIT 100000U

/*
 * Explicit build-time selection for a board exposing the AT&T UPI-41
 * data/status interface. The default remains the PC i8042 driver.
 */
#ifdef CONFIG_DRIVER_ATT_KBD
#define KBD_CONTROLLER_NAME "upi41"
#else
#define KBD_CONTROLLER_NAME "8042"
#endif

/*
 *  keyboard driver
 */

static const char normal[] = {
	0x0, 0x1b, '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '-',
	'=', '\b', '\t', 'q', 'w', 'e', 'r', 't', 'y', 'u', 'i', 'o',
	'p', '[', ']', 0xa, 0x0, 'a', 's', 'd', 'f', 'g', 'h', 'j',
	'k', 'l', ';', 0x27, 0x60, 0x0, 0x5c, 'z', 'x', 'c', 'v', 'b',
	'n', 'm', ',', '.', '/', 0x0, '*', 0x0, ' ', 0x0, 0x0, 0x0,
	0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0,
	0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, '0', 0x7f
};

static const char shifted[] = {
	0x0, 0x1b, '!', '@', '#', '$', '%', '^', '&', '*', '(', ')', '_',
	'+', '\b', '\t', 'Q', 'W', 'E', 'R', 'T', 'Y', 'U', 'I', 'O',
	'P', '{', '}', 0xa, 0x0, 'A', 'S', 'D', 'F', 'G', 'H', 'J',
	'K', 'L', ':', 0x22, '~', 0x0, '|', 'Z', 'X', 'C', 'V', 'B',
	'N', 'M', '<', '>', '?', 0x0, '*', 0x0, ' ', 0x0, 0x0, 0x0,
	0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, 0x0, '7', '8',
	'9', 0x0, '4', '5', '6', 0x0, '1', '2', '3', '0', 0x7f
};

static int key_ext;
static int key_lshift = 0, key_rshift = 0, key_caps = 0;

static char last_key;

#ifndef CONFIG_DRIVER_ATT_KBD
/* Bound initialization and LED transactions even if the device is absent. */
static int pc_kbd_wait_input(const char *phase, unsigned char val,
			     unsigned int port)
{
	unsigned int i, status = 0;

	for (i = 0; i < KBD_POLL_LIMIT; i++) {
		status = inb(0x64);
		if (!(status & 2))
			return 1;
	}
	printk("pc_kbd: ERROR: %s write 0x%02x to port 0x%02x: "
	       "IBF still set (status port 0x64 = 0x%02x, %u polls)\n",
	       phase, (unsigned int)val, port, status, KBD_POLL_LIMIT);
	return 0;
}

static int pc_kbd_write(unsigned char val, unsigned int port)
{
	if (!pc_kbd_wait_input("before", val, port))
		return 0;
	outb(val, port);
	return pc_kbd_wait_input("after", val, port);
}

static int pc_kbd_cmd(unsigned char cmd, unsigned char val)
{
	return pc_kbd_write(cmd, 0x60) && pc_kbd_write(val, 0x60);
}

static int pc_kbd_controller_cmd(unsigned char cmd, unsigned char val)
{
	return pc_kbd_write(cmd, 0x64) && pc_kbd_write(val, 0x60);
}

/* Wait for actual output before reading a reset response. */
static int pc_kbd_wait_response(unsigned char expected)
{
	unsigned int i, status = 0, actual;

	for (i = 0; i < KBD_POLL_LIMIT; i++) {
		status = inb(0x64);
		if (status & 1) {
			actual = inb(0x60);
			if (actual == expected)
				return 1;
			printk("pc_kbd: ERROR: reset response mismatch: "
			       "port 0x60 = 0x%02x, expected 0x%02x "
			       "(status 0x%02x)\n",
			       actual, (unsigned int)expected, status);
			return 0;
		}
	}
	printk("pc_kbd: ERROR: reset response timeout: expected 0x%02x "
	       "(status port 0x64 = 0x%02x, %u polls)\n",
	       (unsigned int)expected, status, KBD_POLL_LIMIT);
	return 0;
}
#endif

static char pc_kbd_poll(void)
{
	unsigned int c;
	if (inb(0x64) & 1) {
		c = inb(0x60);
		switch (c) {
		case 0xe0:
			key_ext = 1;
			return 0;
		case 0x2a:
			key_lshift = 1;
			return 0;
		case 0x36:
			key_rshift = 1;
			return 0;
		case 0xaa:
			key_lshift = 0;
			return 0;
		case 0xb6:
			key_rshift = 0;
			return 0;
		case 0x3a:
			key_caps = !key_caps;
#ifndef CONFIG_DRIVER_ATT_KBD
			pc_kbd_cmd(0xed, key_caps ? 4 : 0);
#endif
			return 0;
		}

		if (key_ext) {
			// void printk(const char *format, ...);
			printk("extended keycode: %x\n", c);

			key_ext = 0;
			return 0;
		}

		if (c & 0x80)	/* unhandled key release */
			return 0;

		/* Unknown scan codes must not index outside either table. */
		if (c >= sizeof(normal) || c >= sizeof(shifted))
			return 0;

		if (key_lshift || key_rshift)
			return key_caps ? normal[c] : shifted[c];
		else
			return key_caps ? shifted[c] : normal[c];
	}
	return 0;
}

int pc_kbd_dataready(void)
{
	if (last_key)
		return 1;

	last_key = pc_kbd_poll();

	return (last_key != 0);
}

unsigned char pc_kbd_readdata(void)
{
	char tmp;
	while (!pc_kbd_dataready());
	tmp = last_key;
	last_key = 0;
	return tmp;
}

static void
pc_kbd_reset(void)
{
	key_ext = key_lshift = key_rshift = key_caps = 0;
	last_key = 0;
#ifndef CONFIG_DRIVER_ATT_KBD
	if (!pc_kbd_write(0xae, 0x64) ||
	    !pc_kbd_controller_cmd(0x60, 0x40) ||
	    !pc_kbd_write(0xff, 0x60) ||
	    !pc_kbd_wait_response(0xfa) ||
	    !pc_kbd_wait_response(0xaa))
		printk("pc_kbd: WARNING: i8042 initialization incomplete; "
		       "keyboard input may be unavailable\n");
#else
	/*
	 * AT&T mode only reads the provisional scan-byte interface.
	 * Do not send i8042 reset, translation, or keyboard LED commands
	 * to an original UPI-41 controller.
	 */
	printk("pc_kbd: WARNING: UPI-41 polling mode: no reset or LED "
	       "commands; serial input depends on the emulated controller\n");
#endif
}

/* ( addr len -- actual ) */
static void
pc_kbd_read(void)
{
    unsigned char *addr;
    int len;

    len = POP();
    addr = (unsigned char *)POP();

    if (len != 1)
        printk("pc_kbd_read: bad len, addr %lx len %x\n", (unsigned long)addr, len);

    if (pc_kbd_dataready()) {
        *addr = pc_kbd_readdata();
        PUSH(1);
    } else {
        PUSH(0);
    }
}

static void
pc_kbd_close(void)
{
}

static void
pc_kbd_open(unsigned long *address)
{
    PUSH(find_ih_method("address", my_self()));
    fword("execute");
    *address = POP();

    RET ( -1 );
}

DECLARE_UNNAMED_NODE(pc_kbd, 0, sizeof(unsigned long));

NODE_METHODS(pc_kbd) = {
    { "open",               pc_kbd_open              },
    { "close",              pc_kbd_close             },
    { "read",               pc_kbd_read              },
};

void
ob_pc_kbd_init(const char *path, const char *kdev_name, const char *mdev_name,
               uint64_t base, uint64_t offset, int kintr, int mintr)
{
    phandle_t chosen, aliases;
    char nodebuff[128];

    printk("pc_kbd: controller %s, parent %s, keyboard %s, "
           "reg base 0x%llx, offset 0x%llx, IRQ %d\n",
           KBD_CONTROLLER_NAME, path, kdev_name,
           (unsigned long long)base, (unsigned long long)offset, kintr);

#ifdef CONFIG_DRIVER_ATT_KBD
    mdev_name = NULL;
#endif
    fword("new-device");
    
    push_str(KBD_CONTROLLER_NAME);
    fword("device-type");

    push_str(KBD_CONTROLLER_NAME);
    fword("device-name");

    /* Make openable */
    fword("is-open");

    PUSH((base + offset) >> 32);
    fword("encode-int");
    PUSH((base + offset) & 0xffffffff);
    fword("encode-int");
    fword("encode+");
    PUSH(SER_SIZE);
    fword("encode-int");
    fword("encode+");
    
    if (mdev_name != NULL) {
        PUSH((base + offset) >> 32);
        fword("encode-int");
        fword("encode+");
        PUSH((base + offset) & 0xffffffff);
        fword("encode-int");
        fword("encode+");
        PUSH(SER_SIZE);
        fword("encode-int");
        fword("encode+");
    }
    
    push_str("reg");
    fword("property");    

    chosen = get_cur_dev();
    set_int_property(chosen, "#address-cells", 1);
    set_int_property(chosen, "#size-cells", 0);
    
    PUSH(kintr);
    fword("encode-int");

    if (mdev_name != NULL) {
        PUSH(mintr);
        fword("encode-int");
        fword("encode+");
    }

    push_str("interrupts");
    fword("property");

    /* Keyboard */
    fword("new-device");

    push_str(kdev_name);
    fword("device-name");

    push_str("serial");
    fword("device-type");

    PUSH(0);
    fword("encode-int");
    push_str("reg");
    fword("property");
    
    PUSH(-1);
    fword("encode-int");
    push_str("keyboard");
    fword("property");

    PUSH(offset);
    fword("encode-int");
    push_str("address");
    fword("property");

    BIND_NODE_METHODS(get_cur_dev(), pc_kbd);

    PUSH(offset);
    feval("value address");

    fword("finish-device");

    snprintf(nodebuff, sizeof(nodebuff), "%s/%s/%s", path,
             KBD_CONTROLLER_NAME, kdev_name);
    chosen = find_dev("/chosen");
    push_str(nodebuff);
    fword("open-dev");
    set_int_property(chosen, "keyboard", POP());

    aliases = find_dev("/aliases");
    set_property(aliases, "keyboard", nodebuff, strlen(nodebuff) + 1);

    pc_kbd_reset();

    /* Mouse (optional, i8042 only). */
    if (mdev_name != NULL) {
        fword("new-device");

        push_str(mdev_name);
        fword("device-name");

        push_str("mouse");
        fword("device-type");

        PUSH(1);
        fword("encode-int");
        push_str("reg");
        fword("property");

        PUSH(-1);
        fword("encode-int");
        push_str("mouse");
        fword("property");
    
        PUSH(offset);
        fword("encode-int");
        push_str("address");
        fword("property");

        fword("finish-device");
    }

    fword("finish-device");
}
