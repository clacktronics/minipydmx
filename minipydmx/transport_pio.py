"""PIO-based DMX512 transport for RP2040."""

from .transport import Transport


class PIOTransport(Transport):
    """DMX512 transport using RP2040 PIO state machines.

    Handles break, MAB, and data transmission entirely in hardware.
    Works on both CircuitPython (rp2pio) and MicroPython (rp2).
    """

    def __init__(self, port):
        self._port = port

    def start(self, data, rate):
        raise NotImplementedError("PIO transport not yet implemented")

    def stop(self):
        raise NotImplementedError("PIO transport not yet implemented")

    def send_frame(self, data):
        raise NotImplementedError("PIO transport not yet implemented")

    def deinit(self):
        pass
