#ifndef USB_H
#define USB_H

int ob_usb_ohci_init(const char *path, uint32_t addr);
void ob_usb_hid_add_keyboard(const char *path);
int usb_exit(void);

enum usb_startup_action {
    USB_STARTUP_NONE,
    USB_STARTUP_CD,
    USB_STARTUP_OF,
};
enum usb_startup_action ob_usb_startup_keys(void);

#endif /* USB_H */
