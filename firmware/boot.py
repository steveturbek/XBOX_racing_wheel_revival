# Runs once at power-up, before code.py.
# Changes here only take effect after unplugging and replugging the Pico
# (saving a file re-runs code.py, not boot.py).
import usb_cdc

# console: the REPL and print() debug output
# data: a second serial port, used only for wheel <-> browser messages
usb_cdc.enable(console=True, data=True)
