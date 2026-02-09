"""DMX Universe - manages a single DMX512 universe of up to 512 channels."""


class Universe:
    """A single DMX512 universe.

    Manages a buffer of channel values and sends them via a transport backend.
    """

    def __init__(self, transport, universe_length=512, rate=30):
        self._transport = transport
        self._universe_length = universe_length
        self._rate = rate
        self._running = False
        # Channel data buffer: slot 0 is the start code (0x00),
        # slots 1..universe_length are the channel values.
        self._data = bytearray(universe_length + 1)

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
        """
        if len(args) == 2:
            channel, value = args
            if isinstance(value, (list, tuple)):
                for i, v in enumerate(value):
                    self._set_channel(channel + i, v)
            else:
                self._set_channel(channel, value)
        elif len(args) == 1:
            pairs = args[0]
            if not isinstance(pairs, (list, tuple)):
                raise ValueError("expected a list of [channel, value] pairs")
            for pair in pairs:
                if not isinstance(pair, (list, tuple)) or len(pair) != 2:
                    raise ValueError("each entry must be [channel, value]")
                self._set_channel(pair[0], pair[1])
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
        if not 1 <= channel <= self._universe_length:
            raise ValueError(
                "channel must be between 1 and {}".format(self._universe_length)
            )
        if count is None:
            return self._data[channel]
        if not 1 <= channel + count - 1 <= self._universe_length:
            raise ValueError("range exceeds universe length")
        return list(self._data[channel:channel + count])

    def __getitem__(self, key):
        """Subscript read: universe[1] or universe[1:4]."""
        if isinstance(key, slice):
            start, stop, step = key.indices(self._universe_length + 1)
            if start < 1:
                start = 1
            return list(self._data[start:stop:step])
        return self.get(key)

    def __setitem__(self, key, value):
        """Subscript write: universe[1] = 255 or universe[1:4] = [255, 128, 0]."""
        if isinstance(key, slice):
            start, stop, step = key.indices(self._universe_length + 1)
            if start < 1:
                start = 1
            if isinstance(value, int):
                for i in range(start, stop, step):
                    self._set_channel(i, value)
            else:
                idx = start
                for v in value:
                    self._set_channel(idx, v)
                    idx += step
        else:
            self._set_channel(key, value)

    def _set_channel(self, channel, value):
        """Set a single channel value with bounds checking."""
        if not 1 <= channel <= self._universe_length:
            raise ValueError(
                "channel must be between 1 and {}".format(self._universe_length)
            )
        if not 0 <= value <= 255:
            raise ValueError("value must be between 0 and 255")
        self._data[channel] = value

    # ----------------------------------------------------------------
    # Scene / snapshot
    # ----------------------------------------------------------------

    def snapshot(self):
        """Return a copy of all current channel values as a bytearray.

        The returned bytearray is 1-indexed to match DMX convention:
        index 0 is unused, indices 1..length are channel values.
        """
        return bytearray(self._data[:self._universe_length + 1])

    def load(self, data):
        """Load an entire frame of channel data at once.

        Args:
            data: A bytearray, bytes, or list of channel values.
                  If length is universe_length, values map to channels 1..N.
                  If length is universe_length+1, index 0 is treated as the
                  start code and indices 1..N are channel values.
        """
        if len(data) == self._universe_length:
            for i in range(self._universe_length):
                self._data[i + 1] = data[i]
        elif len(data) == self._universe_length + 1:
            for i in range(self._universe_length + 1):
                self._data[i] = data[i]
        else:
            raise ValueError(
                "data length must be {} or {}".format(
                    self._universe_length, self._universe_length + 1
                )
            )

    # ----------------------------------------------------------------
    # Control
    # ----------------------------------------------------------------

    def clear(self, value=0):
        """Set all channels to the specified value (default 0)."""
        if not 0 <= value <= 255:
            raise ValueError("value must be between 0 and 255")
        for i in range(1, self._universe_length + 1):
            self._data[i] = value

    def blackout(self):
        """Set all channels to 0. Alias for clear(0)."""
        self.clear(0)

    def _frame_data(self):
        """Return the transmit buffer, truncated to current length."""
        return memoryview(self._data)[:self._universe_length + 1]

    def start(self):
        """Start transmitting DMX data."""
        if not self._running:
            self._running = True
            self._transport.start(self._frame_data(), self._rate)

    def stop(self):
        """Stop transmitting DMX data."""
        if self._running:
            self._running = False
            self._transport.stop()

    def poll(self):
        """Send a single DMX frame.

        Use this on platforms that cannot use DMA or background sending
        (e.g. CircuitPython without PIO). Call this in your main loop.
        """
        if self._running:
            self._transport.send_frame(self._frame_data())

    # ----------------------------------------------------------------
    # Configuration
    # ----------------------------------------------------------------

    def length(self, value=None):
        """Get or set the number of channels transmitted per frame.

        When called with no argument, returns the current length.
        When called with a value (1-512), changes the frame length.
        Shorter frames mean faster refresh rates since the DMX break
        comes sooner. Any channels beyond the new length are preserved
        in the buffer — they just won't be transmitted.

        Args:
            value: New frame length (1-512), or None to read.

        Returns:
            Current frame length (when called with no argument).
        """
        if value is None:
            return self._universe_length

        if not 1 <= value <= 512:
            raise ValueError("length must be between 1 and 512")

        self._universe_length = value

        # Grow the buffer if needed (start code + channels)
        if value + 1 > len(self._data):
            new_data = bytearray(value + 1)
            new_data[:len(self._data)] = self._data
            self._data = new_data

        # Restart transport if running so it picks up the new frame size
        if self._running:
            self._transport.stop()
            self._transport.start(
                memoryview(self._data)[:value + 1], self._rate
            )

    def rate(self, value=None):
        """Get or set the target refresh rate in Hz.

        Args:
            value: New rate in Hz, or None to read.

        Returns:
            Current rate (when called with no argument).
        """
        if value is None:
            return self._rate

        if value < 1:
            raise ValueError("rate must be >= 1")
        self._rate = value

        if self._running:
            self._transport.stop()
            self._transport.start(self._frame_data(), self._rate)

    # ----------------------------------------------------------------
    # Status
    # ----------------------------------------------------------------

    def is_running(self):
        """Return True if the universe is currently transmitting."""
        return self._running

    def has_pio(self):
        """Return True if this universe is using PIO background transmission."""
        return getattr(self._transport, '_use_pio', False)

    # ----------------------------------------------------------------
    # Lifecycle
    # ----------------------------------------------------------------

    def deinit(self):
        """Release hardware resources."""
        self.stop()
        self._transport.deinit()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.deinit()
        return False
