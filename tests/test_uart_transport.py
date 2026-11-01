import sys
import time
import types
import unittest

from helpers import make_universe  # noqa: F401  (sets sys.path)
from minipydmx import transport_uart as tu
from minipydmx.universe import Universe


class FakeUART:
    def __init__(self, tx, rx, baudrate, bits, parity, stop, timeout):
        self.baudrate = baudrate
        self.log = []
        self.deinited = False

    def write(self, data):
        self.log.append((self.baudrate, bytes(data)))

    def deinit(self):
        self.deinited = True


class CircuitPythonUARTTest(unittest.TestCase):
    def setUp(self):
        sys.modules["busio"] = types.SimpleNamespace(UART=FakeUART)

    def tearDown(self):
        del sys.modules["busio"]

    def test_break_then_frame_and_rate_limit(self):
        t = tu.UARTTransport("TX")
        u = Universe(t, 8, rate=100)
        u.start()
        u.set(1, [1, 2, 3])
        self.assertTrue(u.poll())
        uart = t._uart
        self.assertEqual(uart.log[0], (tu.BREAK_BAUD, b"\x00"))
        self.assertEqual(uart.log[1], (tu.DMX_BAUD, bytes([0, 1, 2, 3, 0, 0, 0, 0, 0])))
        self.assertFalse(u.poll())  # within 10 ms of the last frame
        time.sleep(0.011)
        self.assertTrue(u.poll())
        self.assertEqual(len(uart.log), 4)
        u.deinit()
        self.assertTrue(uart.deinited)

    def test_period_never_below_wire_time(self):
        t = tu.UARTTransport("TX")
        Universe(t, 512, rate=1000).start()
        self.assertGreater(t._period_us, tu.frame_time_us(513))


class ResolvePortTest(unittest.TestCase):
    def test_rp2_pins(self):
        self.assertEqual(tu.resolve_mp_port(4, "rp2"), (4, 1))
        self.assertEqual(tu.resolve_mp_port(28, "rp2"), (28, 0))
        self.assertEqual(tu.resolve_mp_port((1, 20), "esp32"), (20, 1))
        with self.assertRaises(ValueError):
            tu.resolve_mp_port(5, "rp2")
        with self.assertRaises(ValueError):
            tu.resolve_mp_port(17, "esp32")

    def test_pin_object(self):
        class Pin:
            def __str__(self):
                return "Pin(GPIO12, mode=OUT, pull=PULL_DOWN)"
        self.assertEqual(tu.resolve_mp_port(Pin(), "rp2"), (12, 0))


if __name__ == "__main__":
    unittest.main()
