"""Shared test helpers (CPython only)."""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from minipydmx.transport import Transport  # noqa: E402
from minipydmx.universe import Universe  # noqa: E402


class FakeTransport(Transport):
    """Records calls instead of touching hardware."""

    def __init__(self, header=0, background=False):
        self.HEADER_BYTES = header
        self.background = background
        self.calls = []
        self.frames = 0

    def start(self, buf, slots, rate):
        self._buf = buf
        self.calls.append(("start", slots, rate))

    def reconfigure(self, slots, rate):
        self.calls.append(("reconfigure", slots, rate))

    def stop(self):
        self.calls.append(("stop",))

    def send_frame(self):
        self.frames += 1
        return True

    def deinit(self):
        self.calls.append(("deinit",))


def make_universe(length=512, rate=30, header=0, background=False, start=True):
    t = FakeTransport(header, background)
    u = Universe(t, length, rate)
    if start:
        u.start()
    return u, t
