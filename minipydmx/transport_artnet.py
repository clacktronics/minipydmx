"""Art-Net DMX512 transport (not yet implemented)."""

from .transport import Transport


class ArtNetTransport(Transport):
    """DMX512 transport over Art-Net (UDP/IP).

    Not yet implemented. Placeholder for future development.
    """

    def __init__(self, port):
        self._port = port

    def start(self, data, rate):
        raise NotImplementedError("Art-Net transport not yet implemented")

    def stop(self):
        raise NotImplementedError("Art-Net transport not yet implemented")

    def send_frame(self, data):
        raise NotImplementedError("Art-Net transport not yet implemented")

    def deinit(self):
        pass
