# Xbox 360 Wireless Racing Wheel — Reverse Engineering & DIY Hack Notes

Revive a 2006 XBOX 360 racing wheel (WRW01 or WRW02, not confirmed) as a game controller with force-feedback and haptics with a demonstration web Chrome game with haptics over Web Serial. Original control PCBs are discarded, keeping bare steering potentiometer and force feedback motor. If possible, activate in-wheel PCB with haptic/rumble motors, original built-in buttons. There are no foot pedals, potentially could 3D print models.

Control logic via **Raspberry Pi Pico** (RP2040) running CircuitPython, talking to a Chrome web game over Web Serial (USB gamepad mode later, if it matters). Power device with 12v wall plug, control motor with L298N H bridge

<img src="images/xbox_steering_wheel.jpg" width="400" alt="Xbox 360 Wireless Racing Wheel">

_The wheel (reference photo)_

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

- **Button presses show in U1's registers** (`firmware/hub_read.py`): U1 keeps a pointer to the next byte it sends, which moves on with each byte read, so plain reads return a different stretch every time (random-looking bytes, blocks of 00 and ff, the text "701"). Writing 0 first, the register to start from, then reading 256 bytes returns the same stretch each time. Holding a button sets a bit in register 10 or 11, and the same bit in register 13. Registers 9a–9f flicker for one read (about 60 ms) while a press is handled, sometimes holding a copy of a button bit: likely U1's working memory, so U1 may be a small microcontroller whose memory the bus can read. Next, `firmware/hub_map.py` names each button in turn and records its register and bit
- **Hub board answers on I2C at address 0x2C**: powered at 3.0 V from the bench supply (draw under the supply's 10 mA display step, no LEDs). Listening with `firmware/hub_watch.py`: U1 sends nothing on its own, even with buttons pressed; it waits to be asked. `firmware/hub_scan.py` (software I2C, 100 kHz) found it at 0x2C with yellow as clock and green as data, white low or high. On the way: a 0 V reading on green was taken with the hub off (the pull-ups need the hub's power), and a wire connected at one end only picks up 60 Hz hum (pulses up to about 8.5 ms, half a cycle)
- **Steering wheel hub board, J3 mapped** with the multimeter, harness plugged into J3 (the base board is gone): red is power, yellow and green a two-wire bus with 10 kΩ pull-ups, white a chip signal, both blacks ground. The rumble motors run off red, switched to ground by Q1/Q2. The button board has four LEDs on a shared + side and three buttons. Details under [Steering wheel hub board](#steering-wheel-hub-board). Two early readings were wrong: a probe that missed pin 6's contact (OL, so the blacks looked separate), and J3's pins counted from the wrong end. Naming wires by color avoids the second
- **Steering curve** (`steerCurve` 0.6 in `drift.html`): the car spun out too easily. The wheel turns 270° lock to lock and the front wheels ±35°, about 4× quicker than a real car near center. In the logged spin, 33° of wheel at 55 km/h turned the front wheels 8.4° (a real car: about 2°), more than the tires could grip, and with full gas the rear gave up first. The curve turns the front wheels less over the first part of the wheel's travel (40% as much near center) and keeps full lock for counter-steer. Replaying the logged steering and gas: rear slip 3° instead of 22°, no spin. It also lowers the force when the wheel moves near center, from about 840% spring to 350%. Other changes that stopped the spin in the replay: rear grip 1.3, engine 3000 N, or gas at 60%, the last two mostly by going slower
- **In a spin the wheel pulls to full counter-lock**: accurate. In a slide the front wheels steer themselves toward where the car is going; in a spin that's past the 35° lock, so the wheel goes to full lock, as in a real car. In the log: steering right at 50 km/h with full gas, the rear slid out and force −700 pulled the wheel to −829. When the rear gripped again the car snapped back and the force flipped to +1142
- **Force lost in a spin and at low speed** (first game log): in the spin the force dropped from 809 to a flat 350, because only 35% of the twist stayed once the front slid, about what a real car keeps. Crawling at 3.5 km/h the force was about 5 and the wheel stayed at −223: at low speed the tires barely push back. Two sliders added: **Weight in slides** (default 70%) and **Low-speed centering** (default 100%), a spring toward center that fades out by 30 km/h so it doesn't fight the counter-steer pull in a drift. Replaying the log: 700 in the spin, 200 back toward center when crawling
- **Game log**: a Save log button in `drift.html` writes the last 60 seconds to Downloads as CSV, one row per frame: speed, steering, pedals, tire slip, drift angle, force sent, motor power. The Pico now also sends `power`, what the motor got after the deadband, damper and limits
- **Hands-off rocking, damper on the Pico**: in the game, with the wheel centered and not held, it rocked side to side, loudly, the force jumping about ±100. When the wheel moves, the game's force jumps right away, like a centering spring at about 825% (3× the test page's strongest, 300%), and reaches the Pico 30–50ms late, so the wheel overshoots. `DAMPING` 0.2 in `code.py`: the motor pushes against the wheel's speed, measured over 50ms; 0.2 power at 1000 units a second (about 135°/s); speeds under 150 count as 0 (jitter). Added as power after `MIN_POWER`, so slow turns feel a light drag, not a kick. On the Pico because it sees the wheel move within 10ms. After syncing with the deadband below: no chatter
- **Low-speed chatter, force deadband**: at 1–3 km/h the motor chattered. The steering jitter (±1–3) made the game send tiny forces (±2 to ±17) that flipped direction, and `MIN_POWER` turned each into a 27% kick. `FORCE_DEADBAND` 40 in `code.py`: smaller forces count as 0 (coast). On the test page the centering spring now stops within ±40 of center at 100%
- **Drift game, first version** (`web/drift.html`, see [Drift game](#drift-game-webdrifthtml)). Physics checked by simulation in JavaScriptCore, the JavaScript engine built into macOS (no Node on this Mac). First tuning spun out too easily and slid at the rear when coasting, because front and rear hit their grip limits together. With the rear given 15% more grip: stable at the limit (the front slides first), slides can be caught by counter-steering, and in a slide the force points toward the counter-steer. Not yet tried with the wheel
- **Switched to the Netgear 12V 2.5A adapter**, with the inline switch on the red wire as kill switch. The spring feels much stronger than on the bench supply, likely because the bench supply's 1A limit was capping the current at 300% spring. Check motor heat after longer sessions
- **Centering spring** on the test page: force = −steer × strength, added to the constant force, then raised to a minimum force. Spring 100%, minimum force 0: from full lock the wheel returns only to steering −400 (from the left) and +450 (from the right), where the spring's force (400–450) no longer overcomes friction. That's higher than the 330 the fade test suggested, so friction varies with direction and position. With minimum force 400 and spring 44%: from the left the wheel creeps back to center; from the right it stops at steering 120, where the force sent is 400 + 53 × 0.6 ≈ 432. At spring 100% it reaches center from both sides. The right side needs more force, about 450. **Minimum force 450**: at spring 44% the wheel reaches center from both sides
- **More power, minimum moved to the Pico**: the spring felt weak even at 300% (full force a third of the way to full lock), so `MAX_POWER` went from 0.6 to 0.9. The minimum force was set on the test page in force units, so it would have changed with `MAX_POWER`. It now lives in `code.py` as `MIN_POWER` 0.27 (the 450 found above × 0.6): any non-zero force gets MIN_POWER to MAX_POWER. The end fade applies after it, so the wheel still stops short of the end stops. At spring 117%: better strength and feel, the same both ways; the bench supply read 0.8A while holding against it (1A limit). At 300%: feels good, 0.9A
- **Steering noise**: with the wheel still, steering kept changing. Two fixes in `code.py`: GP23 (`board.SMPS_MODE`) high, which switches the Pico's 3.3V regulator to its lower-ripple mode (from the Pico datasheet), and each reading is now the average of 16 samples with the 4 highest and 4 lowest dropped. Now steady within about ±1–3 (1 steering unit ≈ 28 raw counts; the ADC's smallest step is 16)
- **Chrome remembers the Pico as one device**: after picking one of its two serial ports, `getPorts()` returns both, and `forget()` on one drops permission for both, closing the open one ("The device has been lost"). Likely because both ports share the Pico's USB IDs and serial number (observed, not documented). The test page never calls `forget()`; on load it tries each remembered port and keeps the one that sends wheel messages
- **Breakaway and fade stop** (`MAX_POWER` 0.6): the wheel starts moving at force 400. At full slider it stops at steering about 950, where the faded force is 1000 × 50/150 ≈ 330. So it takes 400 to start and about 330 to keep going: static friction is higher than sliding friction. Terms under [Force terms](#force-terms)
- **Motor safety checks** (`MAX_POWER` 0.3): the end fade works; at full slider the wheel stops at about ±900–910, where the faded force meets gear friction, and turning by hand still reaches the end. The watchdog stops the motor when the page stops sending. 0.3 feels very gentle, so `MAX_POWER` is now 0.6
- **First L298N motor test**: PWM on ENA (20kHz, 30% power) didn't move the motor; supply current rose only 10–20mA. Between pulses ENA switches the outputs off and the motor's current is pushed back into the supply through the diodes, so it never builds up (fast decay). Changed to ENA on, PWM on IN1 or IN2 with the other low: between pulses the motor's wires are shorted and its current keeps flowing (slow decay), so power follows the slider. While force is on, turning the wheel by hand feels slightly heavier, as on the bench supply; zero force still coasts. After the change the motor turns the wheel, and positive force turns it clockwise (right), so `MOTOR_REVERSED` stays False
- **L298N on hand**: BOJACK 4-pack, the common red module: L298 chip, 78M05 5V regulator (on when its jumper is in place), ENA/ENB jumpers that tie enable to 5V for full speed. One drives the FFB motor; its second channel (OUT3/OUT4) could drive the rumble motors; three spares. Powered at 12V from the bench supply, motor connected, ENA jumper off, Pico not connected: power LED on, motor still, 0.019A (the board's own draw)
- **Steering pot on the Pico** (Dupont jumpers, GP26): raw full left 4032, center 31735, full right 59790. Nearly symmetric (27,703 counts left of center, 28,055 right). Calibration in `code.py` sets the ends slightly inside these so full lock always reads ±1000
- **12V supply on hand**: Netgear AD2067F10, 12V 2.5A. Enough for the motor (stall under 1A). Polarity checked: +12.19V with no load, red wire positive (the L298N may have no reverse-polarity protection). First motor tests on the bench supply (12V, 1A limit); switch to the Netgear once the wiring is proven. An 8V 0.225A adapter is too weak except for gentle tests
- **FFB motor measured**: 27–29Ω on the multimeter, but on the bench supply (0.5A limit) the stalled motor pulled the supply down to 7V at 0.5A, so it's about 14Ω in practice. Stall current at 12V is about 0.7–0.85A, still well under the L298N's and JST PH's ~2A. The L298N is enough; use a 12V adapter rated 1.5A or more. Unknown: the motor's rated voltage, so check its temperature during long full-force holds
- **FFB feel on the bench**: 6V firm but gentle, 9V pretty strong, 12V stronger. Through the L298N (max ~10V), `MAX_POWER` 0.6 ≈ the 6V feel and 0.9 ≈ the 9V feel. Full force in short bursts; long holds nearer 0.6 to limit motor heat
- **Steering pot measured** at its plug. Red to black (the ends): 10.06kΩ. Black to yellow (the wiper): full left ~0.83kΩ, 90° left 2kΩ, center 5.5kΩ, 90° right 10kΩ, full right unstable (13–22kΩ and OL). Readings above 10kΩ meant the wiper was losing contact at the right end. **After cleaning** with isopropyl alcohol (per the iFixit guide): full left 0.8kΩ to full right 9.4kΩ, inside the track with margin at both ends. Wiring: red → 3V3, black → AGND, yellow → GP26. The firmware takes the middle of 5 readings and treats anything past the calibrated ends as full lock
- added added adafruit-circuitpython-raspberry_pi_pico-en_US-11.0.0.uf2
- Original Pico (RP2040, silkscreen "©2020", no wireless). Verified working: BOOTSEL mounts the `RPI-RP2` drive (UF2 Bootloader v3.0) and the official blink UF2 runs
- **Why the Pico**: it's the only board on hand with native USB, which is required to show up as a USB gamepad. The others (Uno R3, Nano clone, ESP8266, ESP32) only have USB-to-serial chips
- **Programming**: CircuitPython, edited in VS Code. The `CIRCUITPY` drive reloads on save; the source of truth is `firmware/` in this repo, copied to the drive
- **Serial console** (the REPL, where `print()` goes): `ls /dev/tty.usbmodem*` lists two ports; the console is the lower number. `screen /dev/tty.usbmodem2101 115200`, Ctrl+C stops `code.py`, Ctrl+D restarts it; leave `screen` with Ctrl+A, K, Y. Test scripts in `firmware/` run from there with `import`, e.g. `import hub_scan`. `sync.sh` copies every `.py`
- **3.3V logic**: power the pots from `3V3(OUT)`, never 5V. 5V on an input pin can damage the RP2040

- **Bluetooth later**: port to the Adafruit ESP32 Feather V2 (Bluetooth LE gamepad, built-in LiPo charger) or a Pico 2 W. Keep the firmware split into a hardware layer (inputs, motors) and a connection layer (Web Serial now, USB gamepad or Bluetooth later) so a port only swaps the connection layer

### Pin plan

| Signal                         | Connects to                                   |
| ------------------------------ | --------------------------------------------- |
| Steering pot wiper (yellow)    | GP26_A0 (pin 31)                              |
| Gas pedal wiper                | GP27_A1 (pin 32)                              |
| Brake pedal wiper              | GP28_A2 (pin 34)                              |
| Pot high ends (steering: red)  | 3V3(OUT) (pin 36)                             |
| Pot low ends (steering: black) | AGND (pin 33)                                 |
| Buttons                        | any free GPIO, other side to GND, `Pull.UP`   |
| L298N ENA (motor on/off)       | GP13 (pin 17); remove the ENA jumper          |
| L298N GND                      | Pico GND (pin 18), shared with the 12V supply |
| L298N IN1 (direction, force)   | GP14 (pin 19), PWM                            |
| L298N IN2 (direction, force)   | GP15 (pin 20), PWM                            |
| FFB motor power wires          | L298N OUT1 / OUT2                             |
| FFB motor case (green wire)    | L298N GND, not the Pico's AGND                |
| Hub board I2C clock (yellow)   | GP4 (pin 6)                                   |
| Hub board I2C data (green)     | GP5 (pin 7)                                   |
| Hub board ground (black)       | GND (pin 8)                                   |
| Hub board power (red)          | bench supply 3.0 V, current limit on          |
| Rumble motors                  | on the hub board, switched by U1 (Q1/Q2)      |
| Onboard LED                    | GP25                                          |

The hub test scripts use software I2C (`bitbangio`), because the Pico's hardware I2C on these pins needs data on GP4 and clock on GP5, the reverse of the wiring. For the final firmware, swap the two wires and use `busio.I2C(board.GP5, board.GP4)` (clock, data).

The three pots use all three usable analog pins, so there's no spare. Anything else analog (e.g. motor current sensing) would need an external ADC.

Optional 100kΩ resistor from GP26 to 3V3: if the steering pot's wiper loses contact at the right end, the reading goes to full right instead of random noise.

Leave the L298N's 5V terminal unconnected; the Pico is powered over USB. Set PWM to 20kHz so the motor doesn't whine.

L298N jumpers: keep the jumper labeled "onboard 5V enable" (the 5V regulator), which powers the L298N's own logic from the 12V. Remove only the ENA jumper. Its two pins are 5V and ENA. On this board the pin nearer the edge is ENA (GP13 goes here) and the inner pin is 5V, checked with continuity to the 5V screw terminal. On another board, check the same way before connecting GP13 (power off, continuity mode: the pin that beeps to the 5V terminal is 5V). 5V on a Pico pin can damage it.

Power switch goes on the red (+12V) wire, never the ground: the ground is shared with the USB-powered Pico, so cutting it can push motor current through the Pico. Use a switch rated for DC (12V, 3A+). It doubles as a hardware motor kill switch that doesn't depend on the code. Installed: an inline switch on the red wire of the 12V supply's lead.

## Wheel ↔ browser messages (Web Serial)

Same pattern as the [Tangible Submarine](https://github.com/steveturbek/Tangible-Interfaces-Submarine-Design-Project) project: the Pico calibrates and normalizes, the browser runs the game. Changes from the submarine: messages go both ways, about 100 per second, as JSON.

- One JSON object per line, ending in `\n`. A line that fails `JSON.parse` is dropped, so no start marker or field count is needed
- Calibration (min/center/max per pot) is set at the top of `code.py`, as in the submarine's micro:bit code
- Uses CircuitPython's second serial port (`usb_cdc.data`), so `print()` debug output stays on the console port
- **Pico → browser**, about 100 per second: `{"steer":-412,"gas":0,"brake":873}`
  - `steer`: −1000 (full left) to 1000 (full right); pedals 0 to 1000
  - `power`: what the motor got, −1 to 1 (+ = pulling right), after the Pico's deadband, damper and limits. For logs: it shows what the game's force turned into
  - Buttons are added as named fields once wired, e.g. `"a":1`
- **Browser → Pico**: `{"force":-300}`, −1000 (full left) to 1000 (full right). Sent whenever the force changes, and at least every 100ms
  - Later: rumble, e.g. `{"rumble":[200,0]}`

**Safety lives on the Pico, not the browser**, because a crashed tab can't be trusted to stop a motor:

- Motor off if no command arrives for 200ms
- A maximum-power cap, `MAX_POWER` in `code.py`: started at 0.3, now 0.9
- Force toward an end fades to zero over the last 15% of travel, so the motor never drives the wheel into its end stop. A hard cutoff at one point would make the wheel buzz there
- **Zero force means coast**: the motor is switched off (ENA low), so the wheel turns freely apart from gear friction. The motor is geared to the wheel, so turning the wheel spins the motor. The alternative, brake (IN1 and IN2 both low with ENA on), connects the motor's wires together so it resists turning, more strongly the faster you turn. Brake is a possible later effect (e.g. a heavier wheel at low speed), never the safe "off" state

### Force terms

Force is the value the slider or game sends, −1000 to 1000. Power is force × `MAX_POWER`. Measured at `MAX_POWER` 0.6:

| Term              | Meaning                                                                                        | Value                   |
| ----------------- | ---------------------------------------------------------------------------------------------- | ----------------------- |
| Breakaway force   | Least force that starts the wheel moving from rest (static friction)                           | 400 (power 0.24)        |
| Keep-moving force | Least force that keeps a turning wheel moving (sliding friction); lower than breakaway at the same spot | about 330–450 (power 0.20–0.27); varies by test, see Log |
| Minimum power     | Any non-zero force gets at least this, so small effects get past friction; full force still gets `MAX_POWER` | `MIN_POWER` 0.27 in `code.py` (force 450 at `MAX_POWER` 0.6): centers from both sides |
| Fade start        | Steering position where force toward an end starts fading                                     | 850 (`END_FADE_START`)  |
| Fade stop         | Steering position where the faded force drops below the keep-moving force and the wheel stops  | about 950               |
| End stop          | The wheel's mechanical limit                                                                   | ±1000                   |
| Deadband          | Forces smaller than this count as 0 (coast), so steering jitter doesn't become `MIN_POWER` kicks | `FORCE_DEADBAND` 40; the jitter alone makes up to about ±30 |
| Damper            | Power against the wheel's speed, so a wheel that's let go settles instead of rocking. Added after `MIN_POWER`; off when the watchdog stops the motor | `DAMPING` 0.2 at 1000 units/s (about 135°/s); speeds under 150 count as 0 |

Note breakaway and keep-moving as power, since their force values change with `MAX_POWER`. The minimum force sits just above the highest keep-moving force, so the wheel keeps moving everywhere.

## Drift game (`web/drift.html`)

Open in Chrome (double-clicking the file works). An original top-down drift game: a fenced lot with cones, a donut circle and a slalom. Steering and force feedback come from the wheel. Gas and brake are on the keyboard until the pedals are wired: ↑ or W gas, ↓ or S brake then reverse, Space handbrake, R back to start. Without the wheel, ← → steer.

- **Physics**: a "bicycle model", one front and one rear tire. Each tire's sideways force grows with its slip angle (the angle between where it points and where it's going) up to a limit, grip × the weight on it, then it slides at the limit. The rear tire shares its limit between pushing the car and holding it sideways (the friction circle), so throttle makes the rear slide out: that's the drift. The rear grips a little more than the front, so off the throttle the front slides first and the car stays stable
- **Steering curve**: the first part of the wheel's travel turns the front wheels less (40% as much near center), full lock is still 35°. A straight line from this 270° wheel steers about 4× quicker than a real car and spins the car too easily
- **Force feedback** comes from the front tire, as in a real car: its sideways force twists the steering back toward the way the front wheels are travelling. Part of that twist fades as the front tire slides, so the wheel goes light at the grip limit. The rest (from caster) stays, so in a drift the wheel pulls into the counter-steer, and in a spin to full counter-lock. How much stays is the **Weight in slides** slider (default 70%; a real car keeps about 35%, which felt dead in a spin). At low speed the tires barely push back, so **Low-speed centering** (default 100%) adds a spring toward center that fades out by 30 km/h
- The Pico's deadband and damper (see [Force terms](#force-terms)) apply on top, on every page
- **Tuning**: the `CAR` and force feedback settings at the top of the script, and the sliders on the page
- **Save log**: writes the last 60 seconds to Downloads as CSV, one row per frame, with the force the game sent next to the power the motor got. For checking the force feedback after a run
- `web/wheel-serial.js` holds the Web Serial connection (auto-reconnect, port check, sending force), for any page that uses the wheel

## Original hardware facts

- **Steering sensor**: 10k-ohm potentiometer (confirmed via iFixit repair guide), geared down from the wheel shaft — not a direct-drive encoder
- **Pedal unit**: two ALPS potentiometers with limited rotation, 4-wire interface (power, ground, two wiper signals for gas/brake)
- **Main PCB**: three large ICs — two Microsoft-marked chips (National Semiconductor LMX420CL for wireless RF, SC14470C mixed-signal) and an Atmel AT91SAM7S32 ARM microcontroller, which handles the FFB motor control computation
- **Force feedback**: real hardware feature — a dedicated FFB motor/gearbox on the steering shaft, separate from two corner-mounted rumble weights
- **Important caveat**: Force feedback / active resistance only works on external AC power — disabled when running wirelessly on AA batteries
- **Connectivity**: proprietary 2.4GHz wireless (same family as Xbox 360 controller RF) — irrelevant to this build since the wireless chipset is being discarded
- **Internal connectors**: JST PH 2.0 (2.0mm pitch). Mating pigtails let the original harnesses (pot, motor, buttons) plug into the new electronics without cutting wires. PH contacts are rated about 2A, the same limit as the L298N, which matters for the FFB motor's stall current

## Steering wheel hub board

The board in the wheel's hub: D-pad, ABXY, the rumble motors, and a ribbon to the center buttons. It reaches the base through a 6-wire harness in the steering shaft, plugged into J3. The base board is gone (it never powered on), so the hub board can only be tested from J3.

<img src="images/steering_wheel_board.jpeg" width="400" alt="Hub board, front"> <img src="images/steering_wheel_board_back.jpeg" width="400" alt="Hub board, back">

_Hub board, front and back_

<img src="images/base_board.jpeg" width="400" alt="The original base board"> <img src="images/base_unit_without_wheel.jpeg" width="400" alt="The base without the wheel">

_The original base board (now gone), and the base without the wheel, with the harness plug coming out of the steering shaft_

- **U1**: a 28-pin Microsoft custom chip marked "XBOX X8131930030743KM18" (part X813193; 0743 is likely a date code, late 2007). No public datasheet
- **Buttons**: carbon pads K1–K9 on the back (the D-pad and ABXY diamonds); tact switches SW1/SW2, possibly the paddle shifters (not checked)
- **Rumble**: motor connectors J2/J4, transistors Q1/Q2, diodes D7/D8, resistors R1–R4
- **Test pads** TP1–TP6 behind J3, one per J3 line

### J3 pinout

Fluke 77 at the harness's free end, harness plugged into J3, diode test unless noted. Pin 1 is the end next to L1.

<img src="images/j3_pins.jpg" width="500" alt="J3 with pins 1–6 labeled by wire color and role">

_J3, pin 1 (red, power) next to L1. The silkscreen marks 6 and 1_

| Pin | Color  | Role                                | Readings |
| --- | ------ | ----------------------------------- | -------- |
| 1   | Red    | Power, for U1 and the rumble motors | Next to L1, a ferrite feeding C10/C11. From ground 0.38–0.47 V, the other way 1.6 V. Wired straight to the + pin of J2 and J4 |
| 2   | Yellow | I2C clock (SCL), 10 kΩ pull-up to red | 10 kΩ to red both ways (Ω mode). 0.68 V from ground, no diode into red |
| 3   | Green  | I2C data (SDA), 10 kΩ pull-up to red  | Same as yellow |
| 4   | White  | Input to U1, purpose unknown        | 0.68 V from ground, 0.79 V into red. Powered: nothing drives it, and U1 answers on I2C with it low or high |
| 5   | Black  | Ground                              | 0.68 V into yellow, green and white |
| 6   | Black  | Ground, joined to pin 5             | Beeps to pin 5; same readings to red as pin 5 |

- **Reading the diode test**: the red probe is +. Each chip pin has a protection diode from ground up to the pin and another from the pin up to power, so from ground each chip pin reads one diode drop (0.4–0.8 V) and from power the reverse. A chip's ground to its power reads low one way (an internal diode) and higher the other (the meter partly powers the chip). A resistor reads the same both ways. OL can also mean the probe isn't touching: before trusting an OL, touch a point you know is connected
- **Yellow and green look like a two-wire bus**, clock and data. They're "open drain" lines: either chip pulls the line low, and a resistor pulls it back high. A diode from ground, none into power, and a pull-up is that pattern. Confirmed I2C: U1 answers at address 0x2C, yellow the clock, green the data. R13/R14 near J3 may be the pull-ups
- **Rumble**: each motor's + side (right pin of J2/J4, red motor wire) is on pin 1. The − side (black motor wire) goes to Q1 or Q2, which switch it to ground, with D7 or D8 back to pin 1. The motor is a coil, and when the switch turns off the diode carries its current instead of a voltage spike. U1 probably drives Q1/Q2, so rumble commands would come over the bus, and button states the other way
- **Supply voltage**: not known for certain. Pin 1 feeds U1 and the motors, and the wheel ran on AA batteries, so likely about 3 V. Runs at 3.0 V from the bench supply, drawing under 10 mA with the LEDs off. The Pico's 3V3 could power U1 and the LEDs, but not the rumble motors, which share pin 1: with the motors plugged in, power the hub from the bench supply with the current limit on

### Button board (10-wire ribbon)

The center buttons (BACK, Xbox, START, pads K1–K3) and the four player lights D1–D4 around the Xbox button. Measured with the ribbon connected to the hub board.

<img src="images/XBOX_buttons_PCB.jpg" width="400" alt="Button board, front: pads K1–K3, LEDs D1–D4"> <img src="images/XBOX_bUttons_board.jpeg" width="400" alt="Button board, back">

_Button board, front (pads K1–K3, LEDs D1–D4, test pads TP1–TP10) and back (PCB# X812819-001, © 2007 Microsoft)_

| Ribbon pin | Role                    | Readings |
| ---------- | ----------------------- | -------- |
| 1          | LEDs' shared + side     | Red probe here lights one LED for each of pins 2–5; probes swapped, OL. 1.9 V to pin 10, no light. Not wired straight to red: about 0.8 V from red and 0.2 V the other way, both drifting, so a part sits between. Powered, with the LEDs off: 2.9 V, the same as red, so the LEDs' power is on. U1 lights an LED by pulling its − side low |
| 2–5        | One LED each, − side    | |
| 6          | Start                   | Pads on 6 and 10; 0.01 with the pads bridged |
| 7          | Xbox                    | Pads on 7 and 10 |
| 8          | Back                    | Pads on 8 and 9 |
| 9          | Back's other side       | Beeps only to one side of the Back pad: not ground, not a J3 wire. Likely a U1 pin, so Back sits between two chip pins (a matrix: U1 drives one side low and reads the other) |
| 10         | Ground                  | Beeps to both J3 grounds; 0.67 V to yellow, green and white, 0.47 V to red |

### Open

- Whether SW1/SW2 are the paddle shifters
- **Map the buttons** (`firmware/hub_map.py`): names each button in turn and records its register and bit. Then the LEDs and rumble, which need writes. Turn the 12V off while test scripts run, since they don't hold the L298N's ENA low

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
3. Open wheel, identify and probe steering pot's 3 legs, pedal pots, and button pads with a multimeter. Steering pot and FFB motor ✓ done
4. Probe the FFB motor breakout board's output pins (with wheel on AC power, paired to a console running an FFB-supported game) to characterize the drive signal before removing the original boards
5. Wire pot wipers → GP26–28 (pots powered from 3V3, see pin plan); buttons → GPIO with internal pull-ups
6. Read the pots and buttons in `code.py`, calibrate, and send them as JSON lines; the test page shows live steering. Steering ✓ done: calibrated, reads −1000 / 0 / 1000
7. Design/build a separate motor driver circuit (H-bridge for FFB motor, simple transistor driver for haptics) informed by the X360TrueWireless protocol notes
8. Add browser → Pico force commands with the safety rules (watchdog, power cap, end stops); build the drift game and its force feedback. Force commands and safety rules ✓ done on the test page. Drift game: `web/drift.html`, tried with the wheel; force feel and steering tuned from game logs
9. Buttons: the wheel's buttons go through the hub board's chip (U1) and a 6-wire harness, too few wires for one per button, so the Pico reads U1 over I2C instead. J3 pinout ✓ done; U1 answers at 0x2C ✓; button presses show in registers 10 and 11 ✓; next, map each button. See [Steering wheel hub board](#steering-wheel-hub-board)
