"""RDM (E1.20) transport (not yet implemented)."""

from .transport import Transport


class RDMTransport(Transport):
    """DMX512 with RDM (Remote Device Management) over RS-485.

    Extends standard DMX512 with bidirectional communication for
    device discovery, configuration, and monitoring.

    Not yet implemented. Placeholder for future development.
    """

    def __init__(self, port):
        self._port = port

    def start(self, buf, slots, rate):
        raise NotImplementedError("RDM transport not yet implemented")

    def stop(self):
        pass

    def send_frame(self):
        return False

    def deinit(self):
        pass
