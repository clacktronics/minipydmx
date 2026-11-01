"""Basic minipydmx usage (CircuitPython).

Wiring: board.GP4 -> RS-485 transceiver DI, transceiver DE tied high.
On MicroPython use a pin number instead, e.g. port=4 on a Pico.
"""

import time

import board
import minipydmx

# Create a universe: 512 channels at 30 Hz. Transmission starts immediately.
universe = minipydmx.newuniverse(port=board.GP4, type="uart", universe_length=512, rate=30)
print(universe)  # Universe(length=512, rate=30, running=True, pio=True)

# Set a single channel
universe.set(1, 255)             # channel 1 to full

# Set a block of consecutive channels starting at channel 10
universe.set(10, [255, 128, 0])  # ch10=255, ch11=128, ch12=0

# Set multiple individual channels at once
universe.set([[1, 255], [5, 128], [9, 64]])

# Subscript access
universe[20] = 100
universe[21:24] = [1, 2, 3]
print(universe[20:24])           # [100, 1, 2, 3]

# Read info
print("Channels:", universe.length())          # 512
print("Rate:", universe.rate())                # 30
print("Background:", universe.is_background())  # True on PIO / MicroPython

# Save and restore a look
saved = universe.snapshot()
universe.clear(value=128)
universe.load(saved)

# Only send the channels you use: a short frame refreshes much faster
universe.length(24)
universe.rate(100)

# Chase channel 1 up and down. poll() keeps frames flowing on boards
# without background sending; elsewhere it does nothing, so the same code
# runs everywhere.
level = 0
step = 5
deadline = time.monotonic() + 10
while time.monotonic() < deadline:
    universe.set(1, level)
    level += step
    if level in (0, 255):
        step = -step
    universe.poll()
    time.sleep(0.01)

universe.blackout()
universe.deinit()
