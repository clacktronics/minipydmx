# API Reference

## Module: `minipydmx`

### `minipydmx.newuniverse(port, type, universe_length, rate)`

Create a new DMX universe and begin transmitting.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `port` | pin / int / tuple | *required* | Hardware pin for DMX output. On CircuitPython: a `board` pin (e.g. `board.GP4`). On MicroPython RP2040: a pin number (e.g. `4`) or `machine.Pin`. On MicroPython ESP32/STM32: a `(uart_id, pin_number)` tuple. |
| `type` | str | `"uart"` | Transport type: `"uart"`, `"pio"`, `"artnet"`, `"sacn"`, or `"rdm"`. |
| `universe_length` | int | `512` | Number of DMX channels (1-512). |
| `rate` | int | `30` | Target refresh rate in Hz. |

**Returns:** A `Universe` instance. Transmission starts immediately.

**Raises:**
- `ValueError` if `type` is not recognised.
- `ValueError` if `universe_length` is not 1-512.
- `ValueError` if `port` is `None` for uart/pio types.
- `NotImplementedError` if the selected transport is not yet implemented.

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

Slice access for reading and writing ranges.

```python
universe[1:4] = [255, 128, 0]
vals = universe[1:4]           # [255, 128, 0]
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

Send a single DMX frame manually. Required on CircuitPython boards without PIO. Call this in your main loop.

On platforms with background sending (MicroPython with Timer, CircuitPython with PIO), calling `poll()` is unnecessary but harmless — it will send an extra frame.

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

If the universe is running, the transport is automatically restarted with the new frame size.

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

If the universe is running, the transport is automatically restarted with the new rate.

Note: the rate is a *target*. The actual achievable rate depends on the frame length. A full 512-channel frame cannot physically exceed ~44 Hz.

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
| `"uart"` | **Implemented** | Yes* | UART + RS-485. Auto-uses PIO on RP2040/RP2350. |
| `"pio"` | Stub | — | Dedicated PIO transport. |
| `"artnet"` | Stub | — | Art-Net (DMX over UDP/IP). |
| `"sacn"` | Stub | — | sACN / E1.31 (DMX over multicast UDP). |
| `"rdm"` | Stub | — | RDM / E1.20 (bidirectional DMX). |

*\* Background sending depends on platform. See [Platform behaviour](#platform-behaviour).*

### Platform behaviour

| Platform | UART transport behaviour |
|---|---|
| CircuitPython + RP2040/RP2350 | PIO + DMA background write. No polling needed. |
| CircuitPython + other boards | Manual only. Call `universe.poll()` in your loop. |
| MicroPython (all boards) | `machine.Timer` drives background sending automatically. |

---

## DMX512 channel numbering

Channels are **1-indexed** (1-512), matching DMX convention. Internally, `_data[0]` holds the DMX start code (always 0x00 for standard lighting data), and `_data[1]` through `_data[512]` hold channel values.

## Timing reference

| Channels | Frame time | Max rate |
|---|---|---|
| 512 | ~22.7 ms | ~44 Hz |
| 256 | ~11.4 ms | ~87 Hz |
| 128 | ~5.8 ms | ~172 Hz |
| 64 | ~3.0 ms | ~333 Hz |
| 24 | ~1.2 ms | ~833 Hz |
| 1 | ~0.3 ms | ~3,333 Hz |

Frame time = break (176us) + MAB (16us) + (channels + 1) × 44us per slot.
