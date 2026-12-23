# hub_watch.py: listen to the steering wheel hub board's three signal wires.
#
# Wiring: Pico GND to a black wire, yellow to GP4, green to GP5, white to GP6.
# Red goes to the bench supply (3.0 V, output off at the start), not the Pico.
#
# Run: 12V off (nothing holds the L298N's ENA low while this runs).
# In the serial console, Ctrl+C stops code.py, then type:  import hub_watch
# Ctrl+D restarts code.py.
#
# The Pico only listens: every pin here is an input, never an output.
# The one exception is white's pull resistor (about 50k), too weak to harm
# a chip pin that's driving the line.

import time
import board
import digitalio
import pulseio

WIRES = {"yellow": board.GP4, "green": board.GP5, "white": board.GP6}
# Yellow and green rest high (the hub's 10k pull-ups); white read 0 V
IDLE = {"yellow": True, "green": True, "white": False}


def watch(names, seconds):
    """Once a second, print how many pulses each line had, and the shortest
    and longest in microseconds. 200 pulses means the buffer filled and
    more were missed."""
    lines = {name: pulseio.PulseIn(WIRES[name], maxlen=200, idle_state=IDLE[name]) for name in names}
    for second in range(seconds):
        time.sleep(1)
        report = []
        for name, line in lines.items():
            count = len(line)
            if count:
                pulses = [line[i] for i in range(count)]
                report.append(f"{name} {count} pulses, {min(pulses)}-{max(pulses)} us")
                line.clear()
        print(f"{second + 1:3d}s  " + ("; ".join(report) if report else "quiet"))
    for line in lines.values():
        line.deinit()


def level(name, pull=None):
    """Read a line once, with the Pico's pull resistor set as given."""
    with digitalio.DigitalInOut(WIRES[name]) as line:
        line.pull = pull
        time.sleep(0.01)
        return int(line.value)


print("Turn the hub's supply on now. Watching 10 s for anything U1 sends at power-on.")
print("(A pulse in the first second can be the lines rising as power comes on.)")
watch(WIRES, 10)

print("Levels, no pull:", {name: level(name) for name in WIRES})

up = level("white", digitalio.Pull.UP)
down = level("white", digitalio.Pull.DOWN)
if up and not down:
    print("white follows the Pico's pull: nothing drives it (an input to U1, or unused)")
elif not up and not down:
    print("white stays low against the pull-up: U1 holds it low")
else:
    print(f"white: {up} with pull-up, {down} with pull-down")

print("Press buttons, then hold the Xbox button. Watching 20 s.")
watch(WIRES, 20)

print("White pulled high by the Pico, in case it's U1's wake line. Watching 10 s.")
with digitalio.DigitalInOut(WIRES["white"]) as white:
    white.pull = digitalio.Pull.UP
    watch(["yellow", "green"], 10)

print("Done. Ctrl+D restarts code.py.")
