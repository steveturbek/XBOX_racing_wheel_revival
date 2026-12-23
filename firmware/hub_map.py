# hub_map.py: map each wheel button to a bit in U1's registers.
#
# Wiring: Pico GND to a black wire, yellow (clock) to GP4, green (data) to GP5.
# Hub on its supply (3.0 V) before you start.
# Run: 12V off. In the serial console, Ctrl+C, then:  import hub_map
# Ctrl+D restarts code.py.
#
# It names one button at a time: press and hold it until it reports, then let
# go. A button that shows no change within 8 seconds is skipped.
# Reads registers 00-7f, starting at 0 each time (see hub_read.py). 80-ff are
# left out: in hub_read they flickered for one read at a time while U1 worked.
# A change counts once it holds for two reads in a row.

import time
import board
import bitbangio

ADDRESS = 0x2C
LENGTH = 0x80
BUTTONS = [
    "A", "B", "X", "Y",
    "D-pad up", "D-pad down", "D-pad left", "D-pad right",
    "Back", "Start", "Xbox",
    "left paddle", "right paddle",
]

buffer = bytearray(LENGTH)


def read(i2c):
    i2c.writeto_then_readfrom(ADDRESS, bytes([0]), buffer)
    return bytes(buffer)


def changes(base, current, varying):
    return [(i, base[i], current[i]) for i in range(LENGTH)
            if i not in varying and current[i] != base[i]]


def describe(found):
    parts = []
    for register, old, new in found:
        for bit in range(8):
            if (old ^ new) >> bit & 1:
                direction = "0->1" if new >> bit & 1 else "1->0"
                parts.append(f"register {register:02x} bit {bit} ({direction})")
    return ", ".join(parts)


def wait_for_change(i2c, base, varying, seconds):
    """The changes once they hold for two reads in a row, or [] on timeout."""
    end = time.monotonic() + seconds
    last = []
    while time.monotonic() < end:
        found = changes(base, read(i2c), varying)
        if found and found == last:
            return found
        last = found
    return []


def wait_for_release(i2c, base, varying, seconds):
    """True once nothing differs from base for two reads in a row."""
    end = time.monotonic() + seconds
    clear = 0
    while time.monotonic() < end:
        clear = clear + 1 if not changes(base, read(i2c), varying) else 0
        if clear >= 2:
            return True
    return False


with bitbangio.I2C(board.GP4, board.GP5, frequency=100000) as i2c:  # clock, data
    while not i2c.try_lock():
        pass
    try:
        print("Hands off the wheel for 2 seconds.")
        base = read(i2c)
        varying = set()
        end = time.monotonic() + 2
        while time.monotonic() < end:
            varying.update(i for i, _, _ in changes(base, read(i2c), set()))
        print(len(varying), "registers changed by themselves; not watched.")

        results = []
        for name in BUTTONS:
            print(f"Press and hold: {name}")
            found = wait_for_change(i2c, base, varying, 8)
            result = describe(found) if found else "no change, skipped"
            print(f"  {name}: {result}")
            results.append((name, result))
            if found:
                print("  Let go.")
                if not wait_for_release(i2c, base, varying, 10):
                    print("  Still changed after 10 s; carrying on from here.")
                    base = read(i2c)
            time.sleep(0.5)

        print()
        print("Summary:")
        for name, result in results:
            print(f"  {name}: {result}")
    finally:
        i2c.unlock()
print("Done. Ctrl+D restarts code.py.")
