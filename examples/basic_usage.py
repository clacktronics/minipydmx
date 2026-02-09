"""Basic minipydmx usage example."""

import minipydmx

# -- Single universe --
# Create a universe on a UART pin, 512 channels at 30Hz.
# Transmission starts immediately.
universe = minipydmx.newuniverse(port=board.TX, type="uart", universe_length=512, rate=30)

# Set a single channel
universe.set(1, 255)           # channel 1 to full

# Set a block of consecutive channels starting at channel 10
universe.set(10, [255, 128, 0])  # ch10=255, ch11=128, ch12=0

# Set multiple individual channels at once
universe.set([[1, 255], [5, 128], [9, 64]])

# Read info
print("Channels:", universe.length())  # 512
print("Rate:", universe.rate())        # 30

# Clear all channels to 0
universe.clear()

# Clear all channels to a specific value
universe.clear(value=128)

# Stop / restart transmission
universe.stop()
universe.start()

# -- Multiple universes --
universes = [
    minipydmx.newuniverse(port=board.TX, type="uart"),
    minipydmx.newuniverse(port=board.RX, type="uart"),
]
universes[0].set(1, 255)
universes[1].set(1, 128)

# -- Polling mode (no DMA) --
# On platforms without background sending, call poll() in your main loop.
while True:
    universe.poll()

# -- Cleanup --
universe.deinit()
