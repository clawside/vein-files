#!/usr/bin/env python3
"""Minimal input helpers for the Vein Files benchmark harness.

Provides a uinput virtual mouse (button clicks only, no movement) and uses
`wtype` for keyboard shortcuts. /dev/uinput is writable by user clawside on the
benchmark laptop via ACL, so no root is needed.
"""
import fcntl
import os
import struct
import subprocess
import time

# linux/input-event-codes.h
EV_SYN = 0
EV_KEY = 1
EV_REL = 2
SYN_REPORT = 0
BTN_LEFT = 0x110
BTN_RIGHT = 0x111
REL_X = 0x00
REL_Y = 0x01
KEY_LEFTCTRL = 29
KEY_T = 20
KEY_W = 17
KEY_L = 38

# linux/input.h
BUS_USB = 0x03

# ioctl numbers for uinput (x86_64)
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_SETUP = 0x405C5503
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502


def _ev(t, c, v):
    return struct.pack("qqHHi", 0, 0, t, c, v)


class UinputMouse:
    def __init__(self, name="hermes-bench-mouse"):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for ev in (EV_SYN, EV_KEY, EV_REL):
            fcntl.ioctl(self.fd, UI_SET_EVBIT, ev)
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_LEFT)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_X)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_Y)
        # struct uinput_setup { input_id id; char name[80]; __u32 ff_effects_max; }
        setup = struct.pack("HHH", BUS_USB, 0x1234, 0x5678)
        setup += struct.pack("H", 1)
        setup += name.encode()[:79].ljust(80, b"\0")
        setup += struct.pack("I", 0)
        assert len(setup) == 92, len(setup)
        fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.35)  # let libinput/Hyprland pick up the device

    def _write(self, *events):
        for t, c, v in events:
            os.write(self.fd, _ev(t, c, v))

    def click(self, hold_s=0.04):
        self._write((EV_KEY, BTN_LEFT, 1), (EV_SYN, SYN_REPORT, 0))
        time.sleep(hold_s)
        self._write((EV_KEY, BTN_LEFT, 0), (EV_SYN, SYN_REPORT, 0))

    def close(self):
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        finally:
            os.close(self.fd)


class UinputKeyboard:
    def __init__(self, name="hermes-bench-keyboard"):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for ev in (EV_SYN, EV_KEY):
            fcntl.ioctl(self.fd, UI_SET_EVBIT, ev)
        for key in (KEY_LEFTCTRL, KEY_T, KEY_W, KEY_L):
            fcntl.ioctl(self.fd, UI_SET_KEYBIT, key)
        setup = struct.pack("HHH", BUS_USB, 0x1234, 0x5679)
        setup += struct.pack("H", 1)
        setup += name.encode()[:79].ljust(80, b"\0")
        setup += struct.pack("I", 0)
        fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        time.sleep(0.35)

    def _write(self, *events):
        for t, c, v in events:
            os.write(self.fd, _ev(t, c, v))

    def chord(self, modifier, key, hold_s=0.04):
        self._write((EV_KEY, modifier, 1), (EV_SYN, SYN_REPORT, 0))
        time.sleep(0.02)
        self._write((EV_KEY, key, 1), (EV_SYN, SYN_REPORT, 0))
        time.sleep(hold_s)
        self._write((EV_KEY, key, 0), (EV_SYN, SYN_REPORT, 0))
        time.sleep(0.02)
        self._write((EV_KEY, modifier, 0), (EV_SYN, SYN_REPORT, 0))

    def ctrl(self, key, hold_s=0.04):
        self.chord(KEY_LEFTCTRL, key, hold_s)

    def close(self):
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        finally:
            os.close(self.fd)


def wtype(keys, delay=0.02):
    """Send key chords via wtype, e.g. wtype(["-M", "ctrl", "-k", "t", "-m", "ctrl"])."""
    cmd = ["wtype"] + keys
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5)
    if r.returncode != 0:
        raise RuntimeError(f"wtype failed ({r.returncode}): {r.stderr.decode(errors='replace')}")
    time.sleep(delay)


def ctrl_key(key):
    wtype(["-M", "ctrl", "-k", key, "-m", "ctrl"])


if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 2 and sys.argv[1] == "click":
        x, y = int(sys.argv[2]), int(sys.argv[3])
        env = dict(os.environ)
        subprocess.run(
            ["hyprctl", "dispatch", f"hl.dsp.cursor.move({{x={x},y={y}}})"],
            check=True, stdout=subprocess.DEVNULL, env=env, timeout=5,
        )
        time.sleep(0.15)
        m = UinputMouse()
        m.click()
        time.sleep(0.2)
        m.close()
    elif len(sys.argv) >= 3 and sys.argv[1] == "ctrl":
        k = {"t": KEY_T, "w": KEY_W, "l": KEY_L}[sys.argv[2]]
        kb = UinputKeyboard()
        kb.ctrl(k)
        time.sleep(0.2)
        kb.close()
