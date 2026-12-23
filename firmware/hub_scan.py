# hub_scan.py: ask the hub board's chip (U1) to answer on the two-wire bus (I2C).
#
# Same wiring as hub_watch.py: Pico GND to a black wire, yellow to GP4,
# green to GP5, white to GP6. Hub on its supply (3.0 V) before you start.
# Run: 12V off. In the serial console, Ctrl+C, then:  import hub_scan
# Ctrl+D restarts code.py.
#
# The Pico calls each address from 0x08 to 0x77. A chip at that address
# answers by pulling the data line low ("acknowledge"). The Pico only pulls
# lines low; the hub's 10k pull-ups raise them.
# We don't know which wire is the clock, so it tries both orders. White is
# set low and then high with the Pico's weak pull resistor, since nothing
# drives it and it may be U1's reset or wake input.

import time
import board
import bitbangio
import digitalio

YELLOW, GREEN, WHITE = board.GP4, board.GP5, board.GP6
ORDERS = [("yellow", YELLOW, "green", GREEN), ("green", GREEN, "yellow", YELLOW)]

for white_level, pull in (("low", digitalio.Pull.DOWN), ("high", digitalio.Pull.UP)):
    with digitalio.DigitalInOut(WHITE) as white:
        white.pull = pull
        time.sleep(0.1)  # time for U1 to wake, if white is its reset or wake line
        for data_name, data, clock_name, clock in ORDERS:
            label = f"white {white_level}, data {data_name}, clock {clock_name}:"
            try:
                with bitbangio.I2C(clock, data, frequency=100000) as i2c:
                    while not i2c.try_lock():
                        pass
                    found = i2c.scan()
                    i2c.unlock()
                print(label, [hex(address) for address in found] if found else "no answer")
            except Exception as error:
                print(label, error)

print("Done. Ctrl+D restarts code.py.")
