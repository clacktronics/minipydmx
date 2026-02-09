"""sACN (E1.31) DMX512 transport (not yet implemented)."""

from .transport import Transport


class SACNTransport(Transport):
    """DMX512 transport over sACN / E1.31 (multicast UDP).

    Not yet implemented. Placeholder for future development.
    """

    def __init__(self, port):
        self._port = port

    def start(self, data, rate):
        raise NotImplementedError("sACN transport not yet implemented")

    def stop(self):
        raise NotImplementedError("sACN transport not yet implemented")

    def send_frame(self, data):
        raise NotImplementedError("sACN transport not yet implemented")

    def deinit(self):
        pass
