# Xbox 360 wheel revival: Pico firmware (CircuitPython)
#
# Stage 1 test, no wiring needed:
# - sends fake steering to the browser, 100 times a second
# - receives force commands; the onboard LED stands in for the FFB motor
#   (brighter = stronger force)
#
# Messages are one JSON object per line, on the data serial port (see boot.py)
#   Pico -> browser: {"steer":-412}   -1000 (full left) to 1000 (full right)
#   browser -> Pico: {"force":-300}   -1000 (full left) to 1000 (full right)

import json
import math
import time

import board
import pwmio
import usb_cdc

# ---- Settings ----
SEND_EVERY_MS = 10  # 100 messages per second
WATCHDOG_MS = 200  # motor off if no force command arrives for this long
MAX_POWER = 0.3  # cap on motor power, 0 to 1. Raise carefully once the motor is wired

# ---- Setup ----
serial = usb_cdc.data  # second serial port, enabled in boot.py
if serial is None:
    raise RuntimeError("No data serial port. Copy boot.py to CIRCUITPY, then unplug and replug the Pico")
serial.timeout = 0  # never wait for incoming data
serial.write_timeout = 0  # never wait to send: a stuck browser must not freeze the safety checks

# Onboard LED stands in for the motor. Later: L298N ENA on GP13, IN1/IN2 on GP14/GP15
motor_power = pwmio.PWMOut(board.LED, frequency=20000, duty_cycle=0)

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


def read_steering():
    """Fake steering: sweeps left and right about every 6 seconds. Replaced by the pot later."""
    return int(math.sin(now_ms() / 1000) * 1000)


def send_state():
    if not serial.connected:
        return  # no browser listening
    message = {"steer": read_steering()}
    serial.write((json.dumps(message) + "\n").encode())


print("Wheel firmware running. Wheel messages are on the data serial port.")

while True:
    read_commands()
    apply_force()
    if now_ms() - last_send_ms >= SEND_EVERY_MS:
        last_send_ms = now_ms()
        send_state()
