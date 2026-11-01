"""Light and Bank helpers (CircuitPython).

Patches 8 RGBW pars from address 1 and a dimmer+RGB fixture after them,
then runs a rainbow chase.
"""

import time

import board
import minipydmx
from minipydmx.colours import BLUE, RED, WARM_WHITE
from minipydmx.light import Light, bank

universe = minipydmx.newuniverse(port=board.GP4, universe_length=40, rate=40)

pars = bank("rgbw", 8, universe=universe, start=1)  # addresses 1, 5, ... 29
wash = Light("drgb", universe=universe, start=33)   # addresses 33-36
print(pars)

pars.set(RED)          # all red
pars[0].set(BLUE)      # first one blue
wash.set(WARM_WHITE)   # dimmer opens automatically
universe.poll()
time.sleep(1)

# Rainbow chase across the bank
hue = 0
while hue < 720:
    pars.each(lambda i, light: light.hsv(hue + i * 45, 1.0, 1.0))
    universe.poll()  # no-op on boards with background sending
    hue += 3
    time.sleep(0.02)

pars.off()
wash.off()
universe.deinit()
