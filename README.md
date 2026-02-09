# minipydmx

A DMX512 library for CircuitPython and MicroPython.

Send DMX lighting data from microcontrollers using a UART pin and an RS-485 transceiver. On RP2040/RP2350 boards, PIO is used automatically for true background DMA transmission with zero CPU overhead.

## Supported platforms

| Platform | Background sending | Notes |
|---|---|---|
| CircuitPython + RP2040/RP2350 | Yes (PIO + DMA) | Fully automatic, no polling needed |
| CircuitPython + other boards | No | Call `universe.poll()` in your main loop |
| MicroPython + RP2040 | Yes (Timer) | Timer-driven background sending |
| MicroPython + ESP32/STM32 | Yes (Timer) | Pass port as `(uart_id, pin_number)` tuple |

## Hardware

You need an RS-485 transceiver (e.g. MAX485, SN75176) connected to a UART TX pin. The transceiver converts the 3.3V UART signal to the differential RS-485 signal used by DMX512.

```
Microcontroller          RS-485 Transceiver          DMX Output
┌──────────┐            ┌──────────────┐            ┌─────────┐
│      TX ─┼───────────►│ DI        A ─┼───────────►│ Data +  │
│          │            │              │            │         │
│     3.3V─┼───────────►│ DE        B ─┼───────────►│ Data -  │
│          │            │           GND┼───────────►│ GND     │
│      GND─┼───────────►│ GND         │            └─────────┘
└──────────┘            └──────────────┘             XLR 5-pin
```

Tie the DE (Driver Enable) pin HIGH to keep the transceiver in transmit mode.

## Installation

Copy the `minipydmx` folder to your board's `lib/` directory.

```
CIRCUITPY/
└── lib/
    └── minipydmx/
        ├── __init__.py
        ├── universe.py
        ├── transport.py
        └── transport_uart.py
```

On CircuitPython RP2040/RP2350 boards, also install the `adafruit_pioasm` library from the [Adafruit CircuitPython Bundle](https://circuitpython.org/libraries) for automatic PIO support.

## Quick start

```python
import board
import minipydmx

# Create a universe — transmission starts immediately
universe = minipydmx.newuniverse(port=board.GP4, type="uart")

# Set a single channel
universe.set(1, 255)

# Set multiple channels at once
universe.set(1, [255, 128, 64])  # ch1=255, ch2=128, ch3=64

# On boards without background sending, poll in your loop
while True:
    universe.poll()
```

## Usage

### Creating a universe

```python
import minipydmx

# Defaults: 512 channels, 30 Hz refresh rate
universe = minipydmx.newuniverse(port=board.GP4, type="uart")

# Custom length and rate
universe = minipydmx.newuniverse(
    port=board.GP4,
    type="uart",
    universe_length=128,
    rate=40,
)

# Multiple universes
universes = [
    minipydmx.newuniverse(port=board.GP4, type="uart"),
    minipydmx.newuniverse(port=board.GP8, type="uart"),
]
```

**MicroPython on non-RP2040 boards** — pass port as a `(uart_id, pin_number)` tuple:

```python
# ESP32 example
universe = minipydmx.newuniverse(port=(2, 17), type="uart")
```

### Setting channel values

```python
# Single channel
universe.set(1, 255)

# Block of consecutive channels
universe.set(10, [255, 128, 0])  # ch10=255, ch11=128, ch12=0

# Multiple individual channels
universe.set([[1, 255], [5, 128], [9, 64]])

# Subscript access
universe[1] = 255
universe[1:4] = [255, 128, 0]
```

### Reading channel values

```python
# Single channel
val = universe.get(1)        # returns int
val = universe[1]            # same thing

# Range of channels
vals = universe.get(1, 3)    # returns [ch1, ch2, ch3]
vals = universe[1:4]         # same thing
```

### Scenes and snapshots

```python
# Save current state
saved = universe.snapshot()

# Load a full frame
universe.load(bytearray(512))              # 512 values → channels 1-512
universe.load(saved)                        # restore a snapshot
```

### Control

```python
# Blackout (all channels to 0, keeps transmitting)
universe.blackout()

# Clear to a specific value
universe.clear(value=128)

# Stop transmitting (fixtures may hold last look or go to default)
universe.stop()

# Resume transmitting
universe.start()
```

### Configuration

```python
# Frame length — truncate to send fewer channels (faster refresh)
universe.length()       # read: returns 512
universe.length(24)     # set: now only 24 channels per frame

# Refresh rate
universe.rate()         # read: returns 30
universe.rate(40)       # set: change to 40 Hz
```

Shorter frames mean faster refresh rates. A 24-channel frame takes ~1.2ms on the wire, allowing rates well above 44 Hz.

### Status

```python
universe.is_running()   # True if transmitting
universe.has_pio()      # True if using PIO background mode
```

### Cleanup

```python
# Release hardware
universe.deinit()

# Or use as context manager
with minipydmx.newuniverse(port=board.GP4, type="uart") as universe:
    universe.set(1, 255)
```

## Transport types

| Type | Status | Description |
|---|---|---|
| `"uart"` | Implemented | UART + RS-485 transceiver. Auto-detects PIO on RP2040/RP2350. |
| `"pio"` | Stub | Dedicated PIO transport (for advanced use). |
| `"artnet"` | Stub | Art-Net — DMX over UDP/IP. |
| `"sacn"` | Stub | sACN (E1.31) — DMX over multicast UDP. Open standard. |
| `"rdm"` | Stub | RDM (E1.20) — bidirectional DMX for device management. |

## DMX512 basics

- 512 channels per universe, values 0-255
- Channels are 1-indexed (1-512)
- Data is sent as a continuous stream of frames: Break → Mark After Break → Start Code → Channel Data
- Frame rate depends on how many channels you send:
  - 512 channels: ~22.7ms per frame → 44 Hz max
  - 24 channels: ~1.2ms per frame → hundreds of Hz possible
- An RS-485 transceiver converts UART to the differential signal on the DMX cable

## License

This project is licensed under the GNU General Public License v3.0 — see [LICENSE](LICENSE) for details.
