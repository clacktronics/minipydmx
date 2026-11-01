# Changelog

## 0.2.0

### Fixed
- **PIO transport now produces valid DMX.** The old program drove every data
  bit low (side-set overrode `out pins`), only sent a break before the first
  frame, and then transmitted the header words as channel data.
- **PIO picks up channel changes without `poll()`.** DMA now loops directly
  over the universe buffer, so `set()` reaches the wire on the next frame.
- PIO honours `rate` (idle time between frames) and the start bit is 4 µs
  instead of 5 µs.
- MicroPython: the UART is opened once instead of every frame; frames are
  handed to `micropython.schedule` so hard-IRQ timers no longer allocate; the
  timer period never drops below the frame's wire time.
- CircuitPython without PIO: the break no longer depends on `monotonic_ns()`
  resolution, the line no longer floats between break and data, and `poll()`
  is rate-limited.
- `poll()` no longer sends duplicate frames on background transports.
- RP2040 UART TX pins 20, 24 and 28 are accepted on MicroPython.
- `newuniverse()` raises `NotImplementedError` for planned transports before
  allocating anything, and releases hardware if starting fails.
- `hsv()`/`hsl()` on native HSI/HSL/HSV fixtures set the right brightness
  channel and convert between models.
- `full()` no longer sets the strobe channel to 255.
- The `UV` preset lights the UV channel.
- Colour presets set unmentioned colour channels to 0, as documented.
- Slice assignment requires one value per channel instead of writing past the
  slice; negative indices and steps work.
- Non-int channel values raise a clear `TypeError`; multi-channel writes are
  validated before anything is written.
- `channel_count()` includes gaps in custom fixture maps.

### Changed
- The lime channel on `rgbwaul` fixtures is now `lime` (was `l`, which
  clashed with HSL lightness).
- `off()` leaves pan/tilt and other non-colour channels alone.
- Dimmer fixtures open the dimmer automatically on the first colour set and
  after `off()`.
- `type="pio"` is now a working transport (CircuitPython RP2040/RP2350).
- New transport interface: `start(buf, slots, rate)`, `reconfigure()`,
  `send_frame()`, `HEADER_BYTES`, `background`, `uses_pio`.

### Added
- RGB → CMY and RGB → HSI/HSL/HSV translation for presets.
- `Universe.is_background()`, `len(universe)`, `repr(universe)`.
- `Light.reset()`, `Bank.rgb()/hsv()/hsl()/get()`.
- Unknown keyword channels in `Light.set()` raise `ValueError`.
- Unit tests, including a PIO emulator that decodes the generated waveform.
- `LICENSE` (GPL-3.0), `examples/light_usage.py`.

## 0.1.0

- Initial release.
