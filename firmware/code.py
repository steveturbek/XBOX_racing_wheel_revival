# Xbox 360 wheel revival: Pico firmware (CircuitPython)
#
# Stage 2: steering pot on GP26 (red -> 3V3, black -> AGND, yellow -> GP26)
# - sends steering to the browser, 100 times a second
# - receives force commands; the onboard LED stands in for the FFB motor
#   (brighter = stronger force)
#
# Messages are one JSON object per line, on the data serial port (see boot.py)
#   Pico -> browser: {"steer":-412,"raw":21000}  steer: -1000 (full left) to 1000 (full right)
#                                                raw: the pot's reading, for calibration
#   browser -> Pico: {"force":-300}              -1000 (full left) to 1000 (full right)

import json
import time

import analogio
import board
import pwmio
import usb_cdc

# ---- Settings ----
SEND_EVERY_MS = 10  # 100 messages per second
WATCHDOG_MS = 200  # motor off if no force command arrives for this long
# Cap on motor power, 0 to 1. The motor draws under 1A when stalled, so this limits
# force and motor heat, not current. Bench feel: 0.6 = firm but gentle, 0.9 = strong.
# Start low; raise once the wheel's pull feels safe
MAX_POWER = 0.3

# ---- Steering calibration ----
# Raw readings (0 to 65535) at full left, center and full right, like the min/mid/max in
# the submarine's Thunderstick code. To recalibrate: turn the wheel, watch "raw" on the
# test page, and update these.
# Measured on the test page: full left 4032, center 31735, full right 59790.
# The ends are set slightly inside those, so full lock always reaches -1000 / 1000.
# Works with a backwards-wired pot too (left higher than right).
STEER_LEFT_RAW = 4300
STEER_CENTER_RAW = 31735
STEER_RIGHT_RAW = 59500
STEER_DEADZONE = 0.02  # ignore wobble near center, as a share of each half

# ---- Setup ----
serial = usb_cdc.data  # second serial port, enabled in boot.py
if serial is None:
    raise RuntimeError("No data serial port. Copy boot.py to CIRCUITPY, then unplug and replug the Pico")
serial.timeout = 0  # never wait for incoming data
serial.write_timeout = 0  # never wait to send: a stuck browser must not freeze the safety checks

# Onboard LED stands in for the motor. Later: L298N ENA on GP13, IN1/IN2 on GP14/GP15
motor_power = pwmio.PWMOut(board.LED, frequency=20000, duty_cycle=0)

steering_pot = analogio.AnalogIn(board.GP26)

force = 0  # last force command from the browser, -1000 to 1000
last_command_ms = 0
last_send_ms = 0
incoming = b""


def now_ms():
    return time.monotonic_ns() // 1000000


def read_commands():
    """Read complete lines from the browser and update the force."""
    global incoming, force, last_command_ms
    if serial.in_waiting:
        incoming += serial.read(serial.in_waiting)
    if len(incoming) > 1000:
        incoming = b""  # no newline in a long time: garbage, start over
    while b"\n" in incoming:
        line, incoming = incoming.split(b"\n", 1)
        try:
            message = json.loads(line)
            force = max(-1000, min(1000, int(message["force"])))
            last_command_ms = now_ms()
        except (ValueError, TypeError, KeyError):
            pass  # garbled, cut-off or unknown message: drop it


def apply_force():
    """Turn the last force command into motor power, enforcing the safety rules."""
    if now_ms() - last_command_ms > WATCHDOG_MS:
        power = 0  # watchdog: the browser went quiet, motor off
    else:
        power = abs(force) / 1000 * MAX_POWER
    motor_power.duty_cycle = int(power * 65535)
    # Later: set IN1/IN2 from the sign of force, and block force into an end stop


def read_raw_steering():
    """Middle of 5 readings: throws away the spikes a dirty pot produces."""
    readings = sorted(steering_pot.value for _ in range(5))
    return readings[2]


def remap_with_center(raw, left, center, right):
    """Map a raw reading to -1000..1000, scaling the left and right halves separately,
    like RemapAnalogReadingWithCenterToSerialString in the submarine project."""
    if (raw - center) * (left - center) > 0:  # raw is on the left side of center
        amount = -(raw - center) / (left - center)
    else:
        amount = (raw - center) / (right - center)
    amount = max(-1.0, min(1.0, amount))  # past a calibrated end counts as full lock
    if abs(amount) < STEER_DEADZONE:
        return 0
    return int(amount * 1000)


def send_state():
    if not serial.connected:
        return  # no browser listening
    raw = read_raw_steering()
    steer = remap_with_center(raw, STEER_LEFT_RAW, STEER_CENTER_RAW, STEER_RIGHT_RAW)
    message = {"steer": steer, "raw": raw}
    serial.write((json.dumps(message) + "\n").encode())


print("Wheel firmware running. Wheel messages are on the data serial port.")

while True:
    read_commands()
    apply_force()
    if now_ms() - last_send_ms >= SEND_EVERY_MS:
        last_send_ms = now_ms()
        send_state()
