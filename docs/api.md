# API Reference

## Module: `minipydmx`

### `minipydmx.newuniverse(port, type, universe_length, rate)`

Create a new DMX universe and begin transmitting.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `port` | pin / int / tuple | *required* | Hardware pin for DMX output. On CircuitPython: a `board` pin (e.g. `board.GP4`). On MicroPython RP2040: a pin number (e.g. `4`) or `machine.Pin`. On MicroPython ESP32/STM32: a `(uart_id, pin_number)` tuple. |
| `type` | str | `"uart"` | Transport type: `"uart"` or `"pio"`. `"artnet"`, `"sacn"` and `"rdm"` are reserved for future versions. |
| `universe_length` | int | `512` | Number of DMX channels (1-512). |
| `rate` | int / float | `30` | Target refresh rate in Hz (> 0, up to 1000). |

**Returns:** A `Universe` instance. Transmission starts immediately.

**Raises:**
- `ValueError` if `type` is not recognised.
- `ValueError` if `universe_length` is not 1-512.
- `ValueError` if `port` is `None`.
- `NotImplementedError` for `"artnet"`, `"sacn"` and `"rdm"`, or `"pio"` on MicroPython.
- `RuntimeError` for `"pio"` when `rp2pio`/`adafruit_pioasm` aren't available.

If starting the transport fails, its hardware is released before the error is raised.

---

## Class: `Universe`

Returned by `minipydmx.newuniverse()`. Manages a buffer of channel values and sends them via a transport backend.

### Channel Access

#### `universe.set(channel, value)`

Set a single channel.

| Parameter | Type | Description |
|---|---|---|
| `channel` | int | Channel number (1-512). |
| `value` | int | Value (0-255). |

#### `universe.set(channel, values)`

Set a block of consecutive channels.

| Parameter | Type | Description |
|---|---|---|
| `channel` | int | Starting channel number. |
| `values` | list | List of values (0-255). |

#### `universe.set(pairs)`

Set multiple individual channels.

| Parameter | Type | Description |
|---|---|---|
| `pairs` | list | List of `[channel, value]` pairs. |

All channels and values are checked before anything is written. Values must be ints (`TypeError` otherwise) from 0 to 255 (`ValueError` otherwise); channels must be within `length()`.

```python
universe.set(1, 255)                          # single
universe.set(1, [255, 128, 0])                # block
universe.set([[1, 255], [5, 128], [9, 64]])   # multi
```

---

#### `universe.get(channel, count=None)`

Read channel value(s) from the buffer.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `channel` | int | *required* | Channel number (1-based). |
| `count` | int | `None` | Number of consecutive channels to read. |

**Returns:** A single `int` (0-255) if `count` is `None`, or a `list` of ints.

```python
val = universe.get(1)        # 255
vals = universe.get(1, 3)    # [255, 128, 0]
```

---

#### `universe[channel]` / `universe[channel] = value`

Subscript access for reading and writing single channels.

```python
universe[1] = 255
val = universe[1]
```

#### `universe[start:stop]` / `universe[start:stop] = values`

Slice access for reading and writing ranges. Slices use channel numbers, so `universe[1:4]` is channels 1, 2 and 3. Negative indices count back from the last channel and negative steps are supported.

Assigning a sequence requires exactly one value per channel in the slice (`ValueError` otherwise). Assigning an int fills the slice.

```python
universe[1:4] = [255, 128, 0]
vals = universe[1:4]           # [255, 128, 0]
universe[1:9] = 0              # fill channels 1-8
tail = universe[-3:]           # last three channels
backwards = universe[3:0:-1]   # [ch3, ch2, ch1]
```

---

### Scene / Snapshot

#### `universe.snapshot()`

Return a copy of the current channel data as a `bytearray`.

The returned bytearray is 1-indexed: index 0 is the start code (0x00), indices 1 through `length()` are channel values.

**Returns:** `bytearray`

---

#### `universe.load(data)`

Load an entire frame of channel data at once.

| Parameter | Type | Description |
|---|---|---|
| `data` | bytearray / bytes / list | Channel values. If length equals `universe_length`, values map to channels 1..N. If length equals `universe_length + 1`, index 0 is the start code. |

**Raises:** `ValueError` if data length doesn't match.

```python
# Load 512 channel values
universe.load(bytearray(512))

# Restore a snapshot
saved = universe.snapshot()
universe.load(saved)
```

---

### Control

#### `universe.clear(value=0)`

Set all channels to the specified value. Transmission continues.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `value` | int | `0` | Value to set all channels to (0-255). |

---

#### `universe.blackout()`

Set all channels to 0. Alias for `clear(0)`. Transmission continues — fixtures receive zeros.

---

#### `universe.start()`

Start transmitting DMX data. Called automatically by `newuniverse()`.

---

#### `universe.stop()`

Stop transmitting DMX data. The channel buffer is preserved. Fixtures will lose signal and behaviour depends on the fixture (some hold last look, some go to a default state).

---

#### `universe.poll()`

Send a DMX frame if one is due. Required on CircuitPython boards without PIO; call it in your main loop.

`poll()` is rate-limited: it only sends when the rate period has passed and the previous frame has finished, so calling it in a tight loop is fine. On platforms with background sending (MicroPython timer, CircuitPython PIO) it does nothing.

**Returns:** `True` if a frame was sent.

```python
while True:
    universe.poll()
    # ... other work ...
```

---

### Configuration

#### `universe.length(value=None)`

Get or set the number of channels transmitted per frame.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `value` | int | `None` | New frame length (1-512), or `None` to read. |

**Returns:** Current frame length when called with no argument.

Shorter frames mean faster refresh rates. A 24-channel frame takes ~1.2ms vs ~22.7ms for 512 channels. Channel values beyond the current length are preserved in the buffer — they just aren't transmitted.

If the universe is running, the transport picks up the new frame size immediately (the PIO state machine is restarted, which causes one short glitch).

```python
universe.length()       # 512
universe.length(24)     # now sends 24 channels per frame
universe.length()       # 24
```

---

#### `universe.rate(value=None)`

Get or set the target refresh rate in Hz.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `value` | int | `None` | New rate in Hz, or `None` to read. |

**Returns:** Current rate when called with no argument.

If the universe is running, the new rate takes effect on the next frame (on PIO, without restarting the state machine).

Note: the rate is a *target*. A frame is never sent faster than its wire time, so a full 512-channel frame can't exceed ~44 Hz. On PIO the idle time between frames is limited to about 262 ms, so rates below ~4 Hz run at ~4 Hz.

```python
universe.rate()       # 30
universe.rate(40)     # change to 40 Hz
```

---

### Status

#### `universe.is_running()`

**Returns:** `True` if the universe is currently transmitting.

---

#### `universe.has_pio()`

**Returns:** `True` if the universe is using PIO-based background DMA transmission (CircuitPython on RP2040/RP2350 only).

---

#### `universe.is_background()`

**Returns:** `True` if frames are sent automatically and `poll()` is not needed.

---

#### `len(universe)` / `repr(universe)`

`len()` returns the current frame length. `repr()` shows length, rate, running state and PIO use.

---

### Lifecycle

#### `universe.deinit()`

Stop transmitting and release all hardware resources (UART, PIO state machine, timer).

---

#### Context manager

```python
with minipydmx.newuniverse(port=board.GP4, type="uart") as universe:
    universe.set(1, 255)
    # ... use universe ...
# automatically calls deinit() on exit
```

---

## Transport types

All transports implement the same internal interface. The `type` parameter in `newuniverse()` selects which one to use.

| Type | Status | Background | Description |
|---|---|---|---|
| `"uart"` | **Implemented** | Yes* | UART + RS-485. Auto-uses PIO on CircuitPython RP2040/RP2350. |
| `"pio"` | **Implemented** | Yes | Forces PIO + DMA (CircuitPython RP2040/RP2350). |
| `"artnet"` | Planned | — | Art-Net (DMX over UDP/IP). |
| `"sacn"` | Planned | — | sACN / E1.31 (DMX over multicast UDP). |
| `"rdm"` | Planned | — | RDM / E1.20 (bidirectional DMX). |

*\* Background sending depends on platform. See [Platform behaviour](#platform-behaviour).*

### Platform behaviour

| Platform | UART transport behaviour |
|---|---|
| CircuitPython + RP2040/RP2350 | PIO generates break, MAB and slots; DMA loops over the channel buffer, so changes go out on the next frame with no CPU use. |
| CircuitPython + other boards | `busio.UART`. Call `universe.poll()` in your loop. |
| MicroPython (all boards) | A `machine.Timer` schedules frames via `micropython.schedule` (safe with hard-IRQ timers). The UART is opened once; the break is made by briefly dropping to 90 kbaud and sending 0x00. Errors raised in the background are stored on `universe._transport.last_error`. |

---

## DMX512 channel numbering

Channels are **1-indexed** (1-512), matching DMX convention. The universe buffer holds the DMX start code (always 0x00 for standard lighting data) followed by channels 1-512. On PIO, four header bytes in front of the start code tell the state machine the idle time and slot count; DMA loops over header + frame.

## Timing reference

| Channels | PIO frame time | Max rate |
|---|---|---|
| 512 | ~23.8 ms | ~42 Hz |
| 256 | ~12.1 ms | ~83 Hz |
| 128 | ~6.2 ms | ~161 Hz |
| 64 | ~3.2 ms | ~314 Hz |
| 24 | ~1.4 ms | ~727 Hz |
| 1 | ~0.3 ms | ~3,100 Hz |

PIO frame time = break (194 µs) + MAB (23 µs) + (channels + 1) × 46 µs per slot (11 bits plus a 2 µs mark between slots). The UART transports use a 100 µs break, 22 µs MAB and 44 µs per slot; their max rate is also limited by CPU and timer resolution.

## Writing a transport

A transport subclasses `minipydmx.transport.Transport` and implements `start(buf, slots, rate)`, `stop()`, and optionally `reconfigure(slots, rate)`, `send_frame()` and `deinit()`. Set `HEADER_BYTES` to reserve bytes in front of the start code, `background = True` if frames are sent without `poll()`, and `uses_pio` as appropriate. `buf` is the universe's own buffer and is updated in place.
