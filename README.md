# minipydmx

A DMX512 library for CircuitPython and MicroPython.

Send DMX lighting data from microcontrollers using a UART pin and an RS-485 transceiver. On CircuitPython RP2040/RP2350 boards a PIO state machine generates the whole DMX waveform while DMA streams straight from the channel buffer: once started, sending takes no CPU time.

## Supported platforms

| Platform | Background sending | How |
|---|---|---|
| CircuitPython + RP2040/RP2350 | Yes | PIO + DMA, reads the channel buffer live. No polling. |
| CircuitPython + other boards | No | Call `universe.poll()` in your main loop (it is rate-limited). |
| MicroPython + RP2040 | Yes | `machine.Timer` schedules frames on a hardware UART. |
| MicroPython + ESP32/STM32/others | Yes | Same, pass port as a `(uart_id, pin_number)` tuple. |

`poll()` is always safe to call: on background platforms it does nothing, so the same main loop works everywhere.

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

Tie the DE (Driver Enable) pin HIGH to keep the transceiver in transmit mode. A 5V part like the MAX485 needs a 5V supply; use a 3.3V transceiver (e.g. MAX3485) if you only have 3.3V.

## Installation

Copy the `minipydmx` folder to your board's `lib/` directory. Only the files you use are needed:

```
CIRCUITPY/
└── lib/
    └── minipydmx/
        ├── __init__.py
        ├── universe.py
        ├── transport.py
        ├── transport_uart.py   # MicroPython, CircuitPython without PIO
        ├── transport_pio.py    # CircuitPython RP2040/RP2350
        ├── light.py            # optional: fixture helper
        └── colours.py          # optional: colour presets
```

On CircuitPython RP2040/RP2350 boards, also install `adafruit_pioasm` from the [Adafruit CircuitPython Bundle](https://circuitpython.org/libraries). Without it the library falls back to `busio.UART` and `poll()`.

## Quick start

```python
import board
import minipydmx

# Create a universe. Transmission starts immediately.
universe = minipydmx.newuniverse(port=board.GP4, type="uart")

universe.set(1, 255)              # channel 1 to full
universe.set(1, [255, 128, 64])   # ch1=255, ch2=128, ch3=64

while True:
    universe.poll()   # needed only on boards without background sending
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

# Multiple universes, one pin each
universes = [
    minipydmx.newuniverse(port=board.GP4, type="uart"),
    minipydmx.newuniverse(port=board.GP8, type="uart"),
]
```

**MicroPython on a Pico** — pass the GPIO number (0, 4, 8, 12, 16, 20, 24 or 28):

```python
universe = minipydmx.newuniverse(port=4)
```

**MicroPython on other boards** — pass a `(uart_id, pin_number)` tuple:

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
universe[1:4] = [255, 128, 0]   # must be exactly one value per channel
universe[1:9] = 0               # an int fills the whole slice
```

Values must be ints from 0 to 255. Invalid calls raise before anything is written, so a bad value never leaves half a fixture updated.

### Reading channel values

```python
val = universe.get(1)        # returns int
val = universe[1]            # same thing

vals = universe.get(1, 3)    # returns [ch1, ch2, ch3]
vals = universe[1:4]         # same thing
vals = universe[-3:]         # last three channels
```

### Scenes and snapshots

```python
saved = universe.snapshot()     # save current state
universe.load(bytearray(512))   # load 512 values → channels 1-512
universe.load(saved)            # restore a snapshot
```

### Control

```python
universe.blackout()         # all channels to 0, keeps transmitting
universe.clear(value=128)   # all channels to a value
universe.stop()             # stop transmitting (fixtures may hold or go dark)
universe.start()            # resume
```

### Configuration

```python
universe.length()       # read: returns 512
universe.length(24)     # only send 24 channels per frame (faster refresh)

universe.rate()         # read: returns 30
universe.rate(40)       # change to 40 Hz
```

Shorter frames mean faster refresh. A 24-channel frame takes about 1.4 ms on the wire, so rates well above 44 Hz are possible. The rate is a target: a frame is never sent faster than it takes to transmit.

### Status

```python
universe.is_running()      # True if transmitting
universe.has_pio()         # True if using PIO background mode
universe.is_background()   # True if poll() isn't needed
print(universe)            # Universe(length=512, rate=30, running=True, pio=True)
```

### Cleanup

```python
universe.deinit()

# Or use as context manager
with minipydmx.newuniverse(port=board.GP4, type="uart") as universe:
    universe.set(1, 255)
```

## Fixtures and colours

`minipydmx.light` lets you address fixtures by colour instead of channel numbers. See [docs/light.md](docs/light.md).

```python
from minipydmx.light import Light, bank
from minipydmx.colours import RED, BLUE, WARM_WHITE

par = Light("rgbw", universe=universe, start=1)
par.set(WARM_WHITE)       # white is extracted onto the W channel
par.hsv(200, 1.0, 0.5)

pars = bank("rgbw", 8, universe=universe, start=10)
pars.set(RED)
pars[0].set(BLUE)
```

## Transport types

| Type | Status | Description |
|---|---|---|
| `"uart"` | Implemented | UART + RS-485. Uses PIO automatically on CircuitPython RP2040/RP2350. |
| `"pio"` | Implemented | Forces the PIO transport (CircuitPython RP2040/RP2350 only). |
| `"artnet"` | Planned | Art-Net — DMX over UDP/IP. Raises `NotImplementedError`. |
| `"sacn"` | Planned | sACN (E1.31) — DMX over multicast UDP. Raises `NotImplementedError`. |
| `"rdm"` | Planned | RDM (E1.20) — bidirectional DMX. Raises `NotImplementedError`. |

## DMX512 basics

- 512 channels per universe, values 0-255
- Channels are 1-indexed (1-512)
- Data is sent as a continuous stream of frames: Break → Mark After Break → Start Code → Channel Data
- Frame rate depends on how many channels you send:
  - 512 channels: ~23 ms per frame → ~44 Hz max
  - 24 channels: ~1.4 ms per frame → hundreds of Hz possible
- An RS-485 transceiver converts UART to the differential signal on the DMX cable

## Development

The pure-Python parts (universe, light helper, PIO waveform) are tested on desktop Python. The PIO test runs the real PIO program in a small emulator and decodes the DMX waveform it produces.

```
python3 -m unittest discover -s tests
```

## License

This project is licensed under the GNU General Public License v3.0 — see [LICENSE](LICENSE) for details.
