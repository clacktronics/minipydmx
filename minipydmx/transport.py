"""Base transport interface for DMX backends."""


class Transport:
    """Abstract base for DMX transport backends.

    Subclasses must implement start(), stop(), send_frame(), and deinit().
    """

    def start(self, data, rate):
        """Begin continuous DMX transmission.

        Args:
            data: bytearray of DMX data (start code + channels).
            rate: Target refresh rate in Hz.
        """
        raise NotImplementedError

    def stop(self):
        """Stop DMX transmission."""
        raise NotImplementedError

    def send_frame(self, data):
        """Send a single DMX frame. Used by poll()."""
        raise NotImplementedError

    def deinit(self):
        """Release hardware resources."""
        raise NotImplementedError
