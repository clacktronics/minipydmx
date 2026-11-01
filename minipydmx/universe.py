"""DMX Universe - manages a single DMX512 universe of up to 512 channels."""

MAX_CHANNELS = 512
MAX_RATE = 1000


def _check_value(value):
    if not isinstance(value, int):
        raise TypeError("value must be an int 0-255, got {!r}".format(value))
    if not 0 <= value <= 255:
        raise ValueError("value must be between 0 and 255, got {}".format(value))


def _check_rate(value):
    if not 0 < value <= MAX_RATE:
        raise ValueError("rate must be > 0 and <= {} Hz".format(MAX_RATE))


class Universe:
    """A single DMX512 universe.

    Holds the channel values and hands them to a transport backend. The
    buffer is shared with the transport, so background transports (PIO,
    MicroPython timer) always send the latest values.

    Args:
        transport: A Transport instance.
        universe_length: Number of channels sent per frame (1-512).
        rate: Target refresh rate in Hz.
    """

    def __init__(self, transport, universe_length=512, rate=30):
        if not 1 <= universe_length <= MAX_CHANNELS:
            raise ValueError("universe_length must be between 1 and 512")
        _check_rate(rate)
        self._transport = transport
        self._length = universe_length
        self._rate = rate
        self._running = False
        # Offset of the start code inside the buffer. Bytes before it are
        # reserved for the transport (e.g. the PIO frame header).
        self._o = transport.HEADER_BYTES
        # Start code (0x00) followed by all 512 channels. Always full size so
        # length() changes never reallocate the buffer the transport is using.
        self._buf = bytearray(self._o + 1 + MAX_CHANNELS)

    def __repr__(self):
        return "Universe(length={}, rate={}, running={}, pio={})".format(
            self._length, self._rate, self._running, self.has_pio()
        )

    def __len__(self):
        return self._length

    # ----------------------------------------------------------------
    # Channel access
    # ----------------------------------------------------------------

    def set(self, *args):
        """Set channel value(s).

        Supports three calling conventions:
            universe.set(channel, value)
                Set a single channel to a value.

            universe.set(channel, [v1, v2, v3, ...])
                Set a block of consecutive channels starting at channel.

            universe.set([[ch, val], [ch, val], ...])
                Set multiple individual channels at once.

        All channels and values are validated before anything is written, so
        an invalid call leaves the universe unchanged.
        """
        if len(args) == 2:
            channel, value = args
            if isinstance(value, (list, tuple, bytes, bytearray)):
                self._check_range(channel, len(value))
                for v in value:
                    _check_value(v)
                o = self._o + channel
                for i, v in enumerate(value):
                    self._buf[o + i] = v
            else:
                self._check_channel(channel)
                _check_value(value)
                self._buf[self._o + channel] = value
        elif len(args) == 1:
            pairs = args[0]
            if not isinstance(pairs, (list, tuple)):
                raise ValueError("expected a list of [channel, value] pairs")
            for pair in pairs:
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    raise ValueError("each entry must be [channel, value]")
                self._check_channel(pair[0])
                _check_value(pair[1])
            for ch, v in pairs:
                self._buf[self._o + ch] = v
        else:
            raise ValueError("set() takes 1 or 2 arguments")

    def get(self, channel, count=None):
        """Read channel value(s) from the buffer.

        Args:
            channel: Channel number (1-based).
            count: If provided, return a list of count consecutive values.

        Returns:
            A single int (0-255) or a list of ints.
        """
        if count is None:
            self._check_channel(channel)
            return self._buf[self._o + channel]
        self._check_range(channel, count)
        o = self._o + channel
        return list(self._buf[o:o + count])

    def __getitem__(self, key):
        """Subscript read: universe[1] or universe[1:4]."""
        if isinstance(key, slice):
            o = self._o
            return [self._buf[o + ch] for ch in self._slice_channels(key)]
        return self.get(key)

    def __setitem__(self, key, value):
        """Subscript write: universe[1] = 255 or universe[1:4] = [255, 128, 0].

        Assigning an int to a slice fills every channel in it. Assigning a
        sequence requires exactly one value per channel in the slice.
        """
        if not isinstance(key, slice):
            self.set(key, value)
            return
        channels = self._slice_channels(key)
        if isinstance(value, int):
            _check_value(value)
            values = [value] * len(channels)
        else:
            values = list(value)
            if len(values) != len(channels):
                raise ValueError(
                    "slice has {} channels but {} values were given".format(
                        len(channels), len(values)
                    )
                )
            for v in values:
                _check_value(v)
        o = self._o
        for ch, v in zip(channels, values):
            self._buf[o + ch] = v

    def _slice_channels(self, key):
        """Map a slice to channel numbers. Negative indices count from the end."""
        n = self._length
        step = 1 if key.step is None else key.step
        if step == 0:
            raise ValueError("slice step cannot be zero")

        def norm(v, default):
            if v is None:
                return default
            if v < 0:
                v += n + 1
            return v

        if step > 0:
            start = max(norm(key.start, 1), 1)
            stop = min(norm(key.stop, n + 1), n + 1)
        else:
            start = min(norm(key.start, n), n)
            stop = max(norm(key.stop, 0), 0)
        return range(start, stop, step)

    def _check_channel(self, channel):
        if not isinstance(channel, int) or not 1 <= channel <= self._length:
            raise ValueError(
                "channel must be between 1 and {}, got {!r}".format(
                    self._length, channel
                )
            )

    def _check_range(self, channel, count):
        self._check_channel(channel)
        if count < 1 or channel + count - 1 > self._length:
            raise ValueError(
                "channels {}-{} exceed universe length {}".format(
                    channel, channel + count - 1, self._length
                )
            )

    # ----------------------------------------------------------------
    # Scene / snapshot
    # ----------------------------------------------------------------

    def snapshot(self):
        """Return a copy of the current frame as a bytearray.

        Index 0 is the start code (0x00); indices 1..length() are the channel
        values, matching DMX numbering. Pass it to load() to restore.
        """
        o = self._o
        return bytearray(self._buf[o:o + self._length + 1])

    def load(self, data):
        """Load an entire frame of channel data at once.

        Args:
            data: A bytearray, bytes, or list of channel values.
                  If length is length(), values map to channels 1..N.
                  If length is length()+1, index 0 is the start code and
                  indices 1..N are channel values (e.g. from snapshot()).
        """
        n = self._length
        if len(data) == n:
            start = self._o + 1
        elif len(data) == n + 1:
            start = self._o
        else:
            raise ValueError("data length must be {} or {}".format(n, n + 1))
        values = bytearray(data)  # validates 0-255
        self._buf[start:start + len(values)] = values

    # ----------------------------------------------------------------
    # Control
    # ----------------------------------------------------------------

    def clear(self, value=0):
        """Set all channels to the specified value (default 0)."""
        _check_value(value)
        o = self._o + 1
        self._buf[o:o + self._length] = bytes((value,)) * self._length

    def blackout(self):
        """Set all channels to 0. Alias for clear(0)."""
        self.clear(0)

    def start(self):
        """Start transmitting DMX data."""
        if not self._running:
            self._transport.start(self._buf, self._length + 1, self._rate)
            self._running = True

    def stop(self):
        """Stop transmitting DMX data. Channel values are kept."""
        if self._running:
            self._running = False
            self._transport.stop()

    def poll(self):
        """Send a DMX frame if one is due.

        Needed only on platforms without background sending (CircuitPython
        boards without PIO). Call it as often as you like from your main
        loop; frames are sent at the configured rate. On background
        transports this does nothing.

        Returns:
            True if a frame was sent.
        """
        if self._running and not self._transport.background:
            return self._transport.send_frame()
        return False

    # ----------------------------------------------------------------
    # Configuration
    # ----------------------------------------------------------------

    def length(self, value=None):
        """Get or set the number of channels transmitted per frame.

        Shorter frames allow faster refresh rates. Channels beyond the new
        length keep their values — they just aren't transmitted.

        Args:
            value: New frame length (1-512), or None to read.

        Returns:
            Current frame length (when called with no argument).
        """
        if value is None:
            return self._length
        if not 1 <= value <= MAX_CHANNELS:
            raise ValueError("length must be between 1 and 512")
        self._length = value
        if self._running:
            self._transport.reconfigure(value + 1, self._rate)

    def rate(self, value=None):
        """Get or set the target refresh rate in Hz.

        The rate is a target: a frame can't be sent faster than it takes on
        the wire (about 44 Hz for 512 channels).

        Args:
            value: New rate in Hz, or None to read.

        Returns:
            Current rate (when called with no argument).
        """
        if value is None:
            return self._rate
        _check_rate(value)
        self._rate = value
        if self._running:
            self._transport.reconfigure(self._length + 1, value)

    # ----------------------------------------------------------------
    # Status
    # ----------------------------------------------------------------

    def is_running(self):
        """Return True if the universe is currently transmitting."""
        return self._running

    def has_pio(self):
        """Return True if this universe is using PIO background transmission."""
        return self._transport.uses_pio

    def is_background(self):
        """Return True if frames are sent automatically (no poll() needed)."""
        return self._transport.background

    # ----------------------------------------------------------------
    # Lifecycle
    # ----------------------------------------------------------------

    def deinit(self):
        """Stop transmitting and release hardware resources."""
        self.stop()
        self._transport.deinit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deinit()
        return False
