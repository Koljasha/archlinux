"""Identities, event codes and virtual device markers for the Expert remap."""

from __future__ import annotations

from evdev import ecodes

# Physical Kensington Expert Mouse (trackball).
EXPERT_VENDOR_ID: int = 0x047D
EXPERT_PRODUCT_ID: int = 0x1020
EXPERT_NAME: str = "Kensington Expert Mouse"

# evdev button codes (from the physical device; BTN_RIGHT is configured as
# scroll_button in the window manager).
BTN_LEFT: int = ecodes.BTN_LEFT  # 272
BTN_RIGHT: int = ecodes.BTN_RIGHT  # 273
BTN_MIDDLE: int = ecodes.BTN_MIDDLE  # 274
BTN_SIDE: int = ecodes.BTN_SIDE  # 275
BTN_EXTRA: int = ecodes.BTN_EXTRA  # 276
SCROLL_BUTTON: int = BTN_RIGHT

# Mirror keeps the physical identity so existing WM scroll config still applies.
MIRROR_NAME: str = EXPERT_NAME
MIRROR_PHYS: str = "evdev-remap:mirror"

# Chord helper has a distinct identity so BTN_RIGHT is a resize button there.
CHORD_NAME: str = "evdev-remap chord helper"
CHORD_PHYS: str = "evdev-remap:chord"
CHORD_VENDOR_ID: int = 0x1234
CHORD_PRODUCT_ID: int = 0x0001
CHORD_VERSION: int = 0x0001
CHORD_BUSTYPE: int = ecodes.BUS_USB

PHYS_MARKER_PREFIX: str = "evdev-remap:"
VIRTUAL_NAMES: frozenset[str] = frozenset({MIRROR_NAME, CHORD_NAME})

# Modifier key groups used for chord eligibility.
SUPER_KEYS: frozenset[int] = frozenset({ecodes.KEY_LEFTMETA, ecodes.KEY_RIGHTMETA})
SHIFT_KEYS: frozenset[int] = frozenset({ecodes.KEY_LEFTSHIFT, ecodes.KEY_RIGHTSHIFT})
CTRL_KEYS: frozenset[int] = frozenset({ecodes.KEY_LEFTCTRL, ecodes.KEY_RIGHTCTRL})
ALT_KEYS: frozenset[int] = frozenset({ecodes.KEY_LEFTALT, ecodes.KEY_RIGHTALT})
MODIFIER_KEYS: frozenset[int] = SUPER_KEYS | SHIFT_KEYS | CTRL_KEYS | ALT_KEYS

# Pointer motion codes allowed through while a chord is active.
MOTION_CODES: frozenset[int] = frozenset({ecodes.REL_X, ecodes.REL_Y})

# Capabilities guaranteed on the mirror uinput device.
DEFAULT_REL_CODES: frozenset[int] = frozenset(
    {
        ecodes.REL_X,
        ecodes.REL_Y,
        ecodes.REL_WHEEL,
        ecodes.REL_WHEEL_HI_RES,
    }
)
DEFAULT_BTN_CODES: frozenset[int] = frozenset(
    {
        BTN_LEFT,
        BTN_RIGHT,
        BTN_MIDDLE,
        BTN_SIDE,
        BTN_EXTRA,
    }
)

LOCK_NAME: str = "evdev-remap.lock"
