"""Art-Net DMX512 transport (not yet implemented)."""

from .transport import Transport


class ArtNetTransport(Transport):
    """DMX512 transport over Art-Net (UDP/IP).

    Not yet implemented. Placeholder for future development.
    """

    def __init__(self, port):
        self._port = port

    def start(self, buf, slots, rate):
        raise NotImplementedError("Art-Net transport not yet implemented")

    def stop(self):
        pass

    def send_frame(self):
        return False

    def deinit(self):
        pass
