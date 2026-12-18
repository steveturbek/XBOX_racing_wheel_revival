# Xbox 360 Wireless Racing Wheel — Reverse Engineering & DIY Hack Notes

Revive a 2006 XBOX 360 racing wheel (WRW01) as a game controller with force-feedback and haptics with a demonstration web Chrome game with haptics over Web Serial. Original control PCBs are discarded, keeping bare steering potentiometer and force feedback motor. If possible, activate in-wheel PCB with haptic/rumble motors, original built-in buttons. There are no foot pedals, potentially could 3D print models.

Control logic via **Raspberry Pi Pico** (RP2040) running CircuitPython, talking to a Chrome web game over Web Serial (USB gamepad mode later, if it matters). Power device with 12v wall plug, control motor with L298N H bridge

# Project PLan

- Evaluate parts, only proceed with parts on hand.
- test steering potentiometer, motor
- test motor voltage / current with desktop power supply
- wire pot to board, test output
- web game with steering, no force feedback
  - Genre reference: [Drift Hunters MAX](https://www.drifted.com/drift-hunters-max-2026/). The demo is an original drift game with similar mechanics (sliding physics, drift scoring) and its own cars, track and look
- web game with steering, and force feedback
- brake, accelerator pedals (potentially https://makerworld.com/en/models/1578870-sim-pedals?from=search#profileId-2657983)

## Log

- **Steering pot on the Pico** (Dupont jumpers, GP26): raw full left 4032, center 31735, full right 59790. Nearly symmetric (27,703 counts left of center, 28,055 right). Calibration in `code.py` sets the ends slightly inside these so full lock always reads ±1000
- **12V supply on hand**: Netgear AD2067F10, 12V 2.5A. Enough for the motor (stall under 1A). Polarity checked: +12.19V with no load, red wire positive (the L298N may have no reverse-polarity protection). First motor tests on the bench supply (12V, 1A limit); switch to the Netgear once the wiring is proven. An 8V 0.225A adapter is too weak except for gentle tests
- **FFB motor measured**: 27–29Ω on the multimeter, but on the bench supply (0.5A limit) the stalled motor pulled the supply down to 7V at 0.5A, so it's about 14Ω in practice. Stall current at 12V is about 0.7–0.85A, still well under the L298N's and JST PH's ~2A. The L298N is enough; use a 12V adapter rated 1.5A or more. Unknown: the motor's rated voltage, so check its temperature during long full-force holds
- **FFB feel on the bench**: 6V firm but gentle, 9V pretty strong, 12V stronger. Through the L298N (max ~10V), `MAX_POWER` 0.6 ≈ the 6V feel and 0.9 ≈ the 9V feel. Full force in short bursts; long holds nearer 0.6 to limit motor heat
- **Steering pot measured** at its plug. Red to black (the ends): 10.06kΩ. Black to yellow (the wiper): full left ~0.83kΩ, 90° left 2kΩ, center 5.5kΩ, 90° right 10kΩ, full right unstable (13–22kΩ and OL). Readings above 10kΩ meant the wiper was losing contact at the right end. **After cleaning** with isopropyl alcohol (per the iFixit guide): full left 0.8kΩ to full right 9.4kΩ, inside the track with margin at both ends. Wiring: red → 3V3, black → AGND, yellow → GP26. The firmware takes the middle of 5 readings and treats anything past the calibrated ends as full lock
- added added adafruit-circuitpython-raspberry_pi_pico-en_US-11.0.0.uf2
- Original Pico (RP2040, silkscreen "©2020", no wireless). Verified working: BOOTSEL mounts the `RPI-RP2` drive (UF2 Bootloader v3.0) and the official blink UF2 runs
- **Why the Pico**: it's the only board on hand with native USB, which is required to show up as a USB gamepad. The others (Uno R3, Nano clone, ESP8266, ESP32) only have USB-to-serial chips
- **Programming**: CircuitPython, edited in VS Code. The `CIRCUITPY` drive reloads on save; the source of truth is `firmware/` in this repo, copied to the drive
- **3.3V logic**: power the pots from `3V3(OUT)`, never 5V. 5V on an input pin can damage the RP2040

- **Bluetooth later**: port to the Adafruit ESP32 Feather V2 (Bluetooth LE gamepad, built-in LiPo charger) or a Pico 2 W. Keep the firmware split into a hardware layer (inputs, motors) and a connection layer (Web Serial now, USB gamepad or Bluetooth later) so a port only swaps the connection layer

### Pin plan

| Signal                      | Connects to                                     |
| --------------------------- | ----------------------------------------------- |
| Steering pot wiper (yellow) | GP26 / ADC0 (pin 31)                            |
| Gas pedal wiper             | GP27 / ADC1 (pin 32)                            |
| Brake pedal wiper           | GP28 / ADC2 (pin 34)                            |
| Pot high ends (steering: red) | 3V3(OUT) (pin 36)                             |
| Pot low ends (steering: black) | AGND (pin 33)                                |
| Buttons                     | any free GPIO, other side to GND, `Pull.UP`     |
| L298N ENA (FFB force)       | GP13 (pin 17), PWM; remove the ENA jumper       |
| L298N IN1 / IN2 (direction) | GP14 (pin 19) / GP15 (pin 20)                   |
| L298N GND                   | Pico GND (pin 18), shared with the 12V supply − |
| FFB motor power wires       | L298N OUT1 / OUT2                               |
| FFB motor case (green wire) | L298N GND, not the Pico's AGND                  |
| Rumble motors               | TBD                                             |
| Onboard LED                 | GP25                                            |

The three pots use all three usable analog pins, so there's no spare. Anything else analog (e.g. motor current sensing) would need an external ADC.

Optional 100kΩ resistor from GP26 to 3V3: if the steering pot's wiper loses contact at the right end, the reading goes to full right instead of random noise.

Leave the L298N's 5V terminal unconnected; the Pico is powered over USB. Set PWM to 20kHz so the motor doesn't whine.

Power switch goes on the red (+12V) wire, never the ground: the ground is shared with the USB-powered Pico, so cutting it can push motor current through the Pico. Use a switch rated for DC (12V, 3A+). It doubles as a hardware motor kill switch that doesn't depend on the code.

## Wheel ↔ browser messages (Web Serial)

Same pattern as the [Tangible Submarine](https://github.com/steveturbek/Tangible-Interfaces-Submarine-Design-Project) project: the Pico calibrates and normalizes, the browser runs the game. Changes from the submarine: messages go both ways, about 100 per second, as JSON.

- One JSON object per line, ending in `\n`. A line that fails `JSON.parse` is dropped, so no start marker or field count is needed
- Calibration (min/center/max per pot) is set at the top of `code.py`, as in the submarine's micro:bit code
- Uses CircuitPython's second serial port (`usb_cdc.data`), so `print()` debug output stays on the console port
- **Pico → browser**, about 100 per second: `{"steer":-412,"gas":0,"brake":873}`
  - `steer`: −1000 (full left) to 1000 (full right); pedals 0 to 1000
  - Buttons are added as named fields once wired, e.g. `"a":1`
- **Browser → Pico**: `{"force":-300}`, −1000 (full left) to 1000 (full right). Sent whenever the force changes, and at least every 100ms
  - Later: rumble, e.g. `{"rumble":[200,0]}`

**Safety lives on the Pico, not the browser**, because a crashed tab can't be trusted to stop a motor:

- Motor off if no command arrives for 200ms
- A maximum-power cap in `code.py`, starting around 30%
- No force further into an end stop when the steering is near either end
- **Zero force means coast**: the motor is switched off (ENA low), so the wheel turns freely apart from gear friction. The motor is geared to the wheel, so turning the wheel spins the motor. The alternative, brake (IN1 and IN2 both low with ENA on), connects the motor's wires together so it resists turning, more strongly the faster you turn. Brake is a possible later effect (e.g. a heavier wheel at low speed), never the safe "off" state

## Original hardware facts

- **Steering sensor**: 10k-ohm potentiometer (confirmed via iFixit repair guide), geared down from the wheel shaft — not a direct-drive encoder
- **Pedal unit**: two ALPS potentiometers with limited rotation, 4-wire interface (power, ground, two wiper signals for gas/brake)
- **Main PCB**: three large ICs — two Microsoft-marked chips (National Semiconductor LMX420CL for wireless RF, SC14470C mixed-signal) and an Atmel AT91SAM7S32 ARM microcontroller, which handles the FFB motor control computation
- **Force feedback**: real hardware feature — a dedicated FFB motor/gearbox on the steering shaft, separate from two corner-mounted rumble weights
- **Important caveat**: Force feedback / active resistance only works on external AC power — disabled when running wirelessly on AA batteries
- **Connectivity**: proprietary 2.4GHz wireless (same family as Xbox 360 controller RF) — irrelevant to this build since the wireless chipset is being discarded
- **Internal connectors**: JST PH 2.0 (2.0mm pitch). Mating pigtails let the original harnesses (pot, motor, buttons) plug into the new electronics without cutting wires. PH contacts are rated about 2A, the same limit as the L298N, which matters for the FFB motor's stall current

## Force feedback protocol — already reverse engineered

No need to reverse-engineer the Microsoft/Atmel chips from scratch — prior work exists:

- **`NewAbbreviations950/X360TrueWireless`** (Linux/Steam Deck user-space driver) — includes `docs/protocol.md` with a worked-out FFB protocol. Known findings:
  - `00 00 0b xx` controls the steering motor (02/04 = off/on)
  - `00 01 0f c0 kk ...` is the force-feedback channel (rumble = kk 00)
  - Register 5 reports device type (0x82 = wheel)
  - AC power required for force feedback to function
- **`nixxou/x360wheel-ffb`** (Windows/Python) — talks to the wheel over the original wireless receiver and forwards real FFB effects from games to the motor (the stock Windows driver only ever used it for rumble)
- **Use case for this project**: treat these as a reference for the motor's expected drive signal (appears to be simple on/off or coarse PWM switching, not fine torque control) rather than something to sniff live — since the proprietary boards are being discarded, the goal is to replicate the drive characteristics with your own H-bridge/motor driver (e.g. L298N, DRV8871-class), not reuse the original chips

## What's easy (well-trodden)

- Tapping the steering pot: 3 wires (ground, 3.3V, wiper) → Pico analog pin
- Tapping button pads: tact switches, probe with multimeter continuity mode, wire to digital pins with internal pull-ups
- Pedal pots: same 3-wire pattern per pedal
- Web Serial: CircuitPython provides a USB serial port with no extra code, and Chrome reads and writes it directly
- USB gamepad (later, if it matters): CircuitPython's `usb_hid` can add a gamepad alongside the serial port. The Pico then shows up in the OS as a generic game controller with no custom driver needed
- Games using generic DirectInput/HID gamepads will just work; Xbox/XInput-only games may need a wrapper like X360CE

## What's harder / open work

- **FFB motor driver**: needs your own H-bridge circuit since the proprietary driver board is being discarded; use the reverse-engineered protocol docs above to approximate expected drive characteristics
- **Where FFB commands come from**: Mac games, third-party web games and Chrome's Gamepad API won't send force feedback to a DIY wheel, so the demo game sends motor commands itself over Web Serial (see messages above)
- **Turning game physics into force**: deciding how hard the wheel should pull, e.g. toward center at speed, and going light when the car slides
- **Haptic/rumble motors**: simplest of the three — standard ERM vibration motors just need a transistor or small motor driver per motor, PWM-triggered

## Reference projects & sources

- [dreadscott87/xbox-360-wheel-driver](https://github.com/dreadscott87/xbox-360-wheel-driver) — Windows FFB bridge project (work in progress)
- [NewAbbreviations950/X360TrueWireless](https://github.com/NewAbbreviations950/X360TrueWireless) — Linux/Steam Deck driver with reverse-engineered FFB protocol docs
- [nixxou/x360wheel-ffb](https://github.com/nixxou/x360wheel-ffb) — Windows FFB forwarding app
- [ottoblep/diy-racing-wheel](https://github.com/ottoblep/diy-racing-wheel) — Arduino Micro + potentiometer + XInput library (closest existing analog to this project)
- [CircuitPython for Raspberry Pi Pico](https://circuitpython.org/board/raspberry_pi_pico/) — UF2 download
- [CircuitPython `usb_cdc`](https://docs.circuitpython.org/en/latest/shared-bindings/usb_cdc/) — enabling the second (data) serial port
- [Chrome Web Serial API](https://developer.chrome.com/docs/capabilities/serial) — reading and writing the Pico from the web game
- [earlephilhower/arduino-pico](https://github.com/earlephilhower/arduino-pico) — Arduino core for the Pico, if the firmware ever moves to C++
- [mheironimus — Add USB Game Controller to Arduino Leonardo/Micro](http://mheironimus.blogspot.com/2015/03/add-usb-game-controller-to-arduino.html) — generic HID gamepad firmware reference (ATmega32u4-specific code, but the HID concepts carry over)
- [gamelaster/ArduinoGamepad](https://github.com/gamelaster/ArduinoGamepad) — Gamepad HID library for ATmega32u4 boards (not usable on the Pico; reference only)
- [iFixit: Xbox 360 Racing Wheel - Fix variable resistance pot](https://www.ifixit.com/Guide/Xbox+360+Racing+Wheel+-+Fix+variable+resistance+pot/174501) — confirms 10k-ohm pot, teardown steps
- [newscrewdriver.com teardown](https://newscrewdriver.com/2018/12/01/xbox-360-steering-wheel-teardown/) — pedal unit teardown, confirms pots/wiring, FFB gearbox assembly
- [embedded.com: "Driving the Xbox 360 — with feedback"](https://www.embedded.com/driving-the-xbox-360-with-feedback/) — PCB-level teardown, IC identification
- [Wikipedia: Xbox 360 Wireless Racing Wheel](https://en.wikipedia.org/wiki/Xbox_360_Wireless_Racing_Wheel) — spec summary, AC-power FFB requirement, supported games list

## Suggested build sequence

1. ~~Verify the Pico works~~ ✓ done: BOOTSEL drive mounts, blink UF2 runs
2. ~~Install CircuitPython and test Web Serial both ways~~ ✓ done: CircuitPython 11.0.0; `web/wheel-test.html` receives fake steering at 100 messages a second; force commands set the onboard LED brightness; the watchdog turns it off within 0.2s when the page stops sending
3. Open wheel, identify and probe steering pot's 3 legs, pedal pots, and button pads with a multimeter
4. Probe the FFB motor breakout board's output pins (with wheel on AC power, paired to a console running an FFB-supported game) to characterize the drive signal before removing the original boards
5. Wire pot wipers → GP26–28 (pots powered from 3V3, see pin plan); buttons → GPIO with internal pull-ups
6. Read the pots and buttons in `code.py`, calibrate, and send them as JSON lines; the test page shows live steering
7. Design/build a separate motor driver circuit (H-bridge for FFB motor, simple transistor driver for haptics) informed by the X360TrueWireless protocol notes
8. Add browser → Pico force commands with the safety rules (watchdog, power cap, end stops); build the drift game and its force feedback
9. Re-terminate original buttons into the new digital inputs
