# Xbox 360 wheel revival: Pico firmware (CircuitPython)
#
# Stage 3: steering pot on GP26 (red -> 3V3, black -> AGND, yellow -> GP26),
# FFB motor through the L298N
# - sends steering to the browser, 100 times a second
# - receives force commands and drives the motor: ENA on GP13 switches it on,
#   IN1/IN2 on GP14/GP15 set direction and power (PWM). The onboard LED mirrors motor power
#
# Messages are one JSON object per line, on the data serial port (see boot.py)
#   Pico -> browser: {"steer":-412,"raw":21000}  steer: -1000 (full left) to 1000 (full right)
#                                                raw: the pot's reading, for calibration
#   browser -> Pico: {"force":-300}              -1000 (full left) to 1000 (full right)

import json
import time

import analogio
import board
import digitalio
import pwmio
import usb_cdc

# ---- Settings ----
SEND_EVERY_MS = 10  # 100 messages per second
WATCHDOG_MS = 200  # motor off if no force command arrives for this long
# Cap on motor power, 0 to 1. The motor draws under 1A when stalled, so this limits
# force and motor heat, not current. Through the L298N, power x 10 is roughly the volts.
# Bench feel: 0.3 = very gentle, 0.6 = firm but gentle, 0.9 = strong.
# 0.9 because the centering spring felt weak at 0.6. Check motor heat during long holds
MAX_POWER = 0.9
# Least power that keeps the wheel moving against its gear friction, from the centering
# spring test (see README "Force terms"). Any non-zero force gets at least this, so small
# effects aren't lost in the friction; full force still gets MAX_POWER. A fact about this
# wheel, like the steering calibration, so it lives here rather than in the game
MIN_POWER = 0.27
# Positive force should pull the wheel right. If it pulls left, set this to True
# (same as swapping the motor wires on OUT1 and OUT2)
MOTOR_REVERSED = False
# Force toward an end fades to 0 between here and full lock (1000), so the motor never
# drives the wheel into its end stop. A hard cutoff at one point would make the wheel buzz there
END_FADE_START = 850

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

# L298N: ENA switches the motor on (ENA jumper removed); IN1/IN2 set direction and power.
# Power is PWM on one IN pin with the other low. Between pulses both are low, which shorts
# the motor, so its current keeps flowing and builds up (slow decay). PWM on ENA instead
# switches the outputs off between pulses, and the current dies each time (fast decay):
# tested at 20kHz, 30% power drew only 10-20mA and the motor didn't move
motor_enable = digitalio.DigitalInOut(board.GP13)
motor_enable.switch_to_output(value=False)
motor_in1 = pwmio.PWMOut(board.GP14, frequency=20000, duty_cycle=0)
motor_in2 = pwmio.PWMOut(board.GP15, frequency=20000, duty_cycle=0)
# Onboard LED mirrors motor power: if it lights but the motor doesn't turn, check the wiring
led = pwmio.PWMOut(board.LED, frequency=20000, duty_cycle=0)

steering_pot = analogio.AnalogIn(board.GP26)

# The Pico's 3.3V regulator saves power at light load (PFM mode), but its ripple shows up as
# ADC noise. Pulling GP23 (SMPS_MODE) high switches it to PWM mode: less ripple, steadier
# readings, slightly more power. From the Pico datasheet
smps_mode = digitalio.DigitalInOut(board.SMPS_MODE)
smps_mode.switch_to_output(value=True)

steer = 0  # latest steering, -1000 to 1000
raw = 0  # latest raw pot reading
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
    """Turn the last force command into motor direction and power, enforcing the safety rules."""
    push = force
    if now_ms() - last_command_ms > WATCHDOG_MS:
        push = 0  # watchdog: the browser went quiet, motor off
    if push == 0:
        power = 0
    else:
        # Force 1 to 1000 becomes power MIN_POWER to MAX_POWER
        power = MIN_POWER + abs(push) / 1000 * (MAX_POWER - MIN_POWER)
    # Near an end, fade out power that pushes further toward that end. After the minimum,
    # so the power can drop below the friction and the wheel stops short of the end stop
    if push > 0 and steer > END_FADE_START:
        power = power * (1000 - steer) / (1000 - END_FADE_START)
    elif push < 0 and steer < -END_FADE_START:
        power = power * (1000 + steer) / (1000 - END_FADE_START)

    to_right = push > 0
    if MOTOR_REVERSED:
        to_right = not to_right
    duty = int(power * 65535)
    # Zero force means coast: ENA low switches the L298N's outputs off
    motor_enable.value = duty > 0
    motor_in1.duty_cycle = duty if to_right else 0
    motor_in2.duty_cycle = 0 if to_right else duty
    led.duty_cycle = duty


def read_raw_steering():
    """Average of 16 readings, dropping the 4 highest and 4 lowest. Dropping them throws away
    the spikes a dirty pot produces; averaging the other 8 smooths out ADC noise."""
    readings = sorted(steering_pot.value for _ in range(16))
    middle = readings[4:12]
    return sum(middle) // len(middle)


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


def read_steering():
    """Update steer and raw from the pot."""
    global steer, raw
    raw = read_raw_steering()
    steer = remap_with_center(raw, STEER_LEFT_RAW, STEER_CENTER_RAW, STEER_RIGHT_RAW)


def send_state():
    if not serial.connected:
        return  # no browser listening
    message = {"steer": steer, "raw": raw}
    serial.write((json.dumps(message) + "\n").encode())


print("Wheel firmware running. Wheel messages are on the data serial port.")

while True:
    read_commands()
    if now_ms() - last_send_ms >= SEND_EVERY_MS:
        last_send_ms = now_ms()
        read_steering()  # the end-stop fade in apply_force uses this too
        send_state()
    apply_force()
