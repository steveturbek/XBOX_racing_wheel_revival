# hub_read.py: read the hub board's chip (U1) over I2C and show which bits
# change when you press buttons.
#
# Wiring: Pico GND to a black wire, yellow (clock) to GP4, green (data) to GP5.
# White isn't used. Hub on its supply (3.0 V) before you start.
# Run: 12V off. In the serial console, Ctrl+C, then:  import hub_read
# Ctrl+C stops it; Ctrl+D restarts code.py.
#
# U1 keeps a pointer to the next byte it sends, which moves on with each byte
# read. So each read first writes 0, the register to start from (the usual
# I2C pattern), then reads 256 bytes: the same stretch every time.
#
# 1. Hands off: reads for a few seconds, then prints the 256 bytes as 16 rows
#    of 16, -- for any byte that changed by itself, and the bytes as text.
# 2. Buttons: prints only the bits that change in bytes that were steady,
#    one line per change.

import time
import board
import bitbangio

ADDRESS = 0x2C  # found by hub_scan.py
LENGTH = 256
QUIET_SECONDS = 3

buffer = bytearray(LENGTH)


def read(i2c):
    i2c.writeto_then_readfrom(ADDRESS, bytes([0]), buffer)
    return bytes(buffer)


def dump(data, varying):
    """16 rows: the row's first register, 16 bytes (-- if it changed by
    itself), and the bytes as text (. for anything that isn't a letter,
    digit or symbol)."""
    for row in range(0, LENGTH, 16):
        cells = []
        text = ""
        for i in range(row, row + 16):
            cells.append("--" if i in varying else f"{data[i]:02x}")
            text += chr(data[i]) if 32 <= data[i] < 127 else "."
        print(f"{row:02x}:  " + " ".join(cells) + "  " + text)


print("Hands off the wheel for", QUIET_SECONDS, "seconds.")
with bitbangio.I2C(board.GP4, board.GP5, frequency=100000) as i2c:  # clock, data
    while not i2c.try_lock():
        pass
    try:
        first = read(i2c)
        varying = set()
        end = time.monotonic() + QUIET_SECONDS
        while time.monotonic() < end:
            current = read(i2c)
            for i in range(LENGTH):
                if current[i] != first[i]:
                    varying.add(i)
        dump(first, varying)
        print(len(varying), "bytes changed by themselves; not watched.")
        print("Press one button at a time. Ctrl+C stops.")

        start = time.monotonic()
        previous = first
        while True:
            try:
                current = read(i2c)
            except OSError as error:
                print("read failed:", error)
                time.sleep(0.5)
                continue
            for i in range(LENGTH):
                if i not in varying and current[i] != previous[i]:
                    elapsed = time.monotonic() - start
                    print(f"{elapsed:7.2f}s  register {i:02x}: {previous[i]:08b} -> {current[i]:08b}")
            previous = current
    finally:
        i2c.unlock()
