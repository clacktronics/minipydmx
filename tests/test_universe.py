import unittest

from helpers import make_universe, FakeTransport
from minipydmx.universe import Universe


class UniverseTest(unittest.TestCase):
    def setUp(self):
        self.u, self.t = make_universe(16, header=4)

    def test_set_get_forms(self):
        u = self.u
        u.set(1, 255)
        u.set(10, [1, 2, 3])
        u.set([[5, 50], [6, 60]])
        self.assertEqual(u.get(1), 255)
        self.assertEqual(u.get(10, 3), [1, 2, 3])
        self.assertEqual(u[5:7], [50, 60])

    def test_buffer_is_shared_with_transport(self):
        self.u.set(1, 77)
        # header (4 bytes) + start code, then channel 1
        self.assertEqual(self.t._buf[5], 77)
        self.assertEqual(self.t._buf[4], 0)
        self.assertEqual(self.t.calls[0], ("start", 17, 30))

    def test_validation_is_atomic(self):
        u = self.u
        with self.assertRaises(ValueError):
            u.set(15, [1, 2, 3])  # runs past channel 16
        self.assertEqual(u.get(15), 0)
        with self.assertRaises(ValueError):
            u.set([[1, 10], [2, 300]])
        self.assertEqual(u.get(1), 0)
        with self.assertRaises(TypeError):
            u.set(1, 1.5)
        with self.assertRaises(ValueError):
            u.set(0, 1)
        with self.assertRaises(ValueError):
            u.get(17)

    def test_slices(self):
        u = self.u
        u[1:4] = [1, 2, 3]
        self.assertEqual(u[1:4], [1, 2, 3])
        self.assertEqual(len(u[:]), 16)
        self.assertEqual(u[3:0:-1], [3, 2, 1])
        u[-2:] = 9
        self.assertEqual(u[15:17], [9, 9])
        with self.assertRaises(ValueError):
            u[1:3] = [1, 2, 3, 4]  # length mismatch no longer overflows
        self.assertEqual(u.get(4), 0)

    def test_snapshot_load_clear(self):
        u = self.u
        u.set(1, [1, 2, 3])
        snap = u.snapshot()
        self.assertEqual(len(snap), 17)
        u.clear(100)
        self.assertEqual(u[1:17], [100] * 16)
        u.load(snap)
        self.assertEqual(u.get(1, 3), [1, 2, 3])
        u.load(bytearray(16))
        self.assertEqual(u.get(1), 0)
        with self.assertRaises(ValueError):
            u.load([1, 2])
        u.blackout()
        self.assertEqual(sum(u[:]), 0)

    def test_length_and_rate_reconfigure(self):
        u, t = self.u, self.t
        u.set(16, 5)
        u.length(8)
        self.assertEqual(t.calls[-1], ("reconfigure", 9, 30))
        with self.assertRaises(ValueError):
            u.get(16)
        u.length(16)
        self.assertEqual(u.get(16), 5)  # preserved
        u.rate(40)
        self.assertEqual(t.calls[-1], ("reconfigure", 17, 40))
        with self.assertRaises(ValueError):
            u.rate(0)
        with self.assertRaises(ValueError):
            u.length(513)

    def test_poll(self):
        self.assertTrue(self.u.poll())
        bg, t = make_universe(8, background=True)
        self.assertFalse(bg.poll())
        self.assertEqual(t.frames, 0)

    def test_lifecycle(self):
        u, t = self.u, self.t
        u.stop()
        self.assertFalse(u.is_running())
        self.assertFalse(u.poll())
        u.start()
        with u:
            pass
        self.assertIn(("deinit",), t.calls)

    def test_start_failure_leaves_stopped(self):
        class Broken(FakeTransport):
            def start(self, buf, slots, rate):
                raise RuntimeError("no hardware")
        u = Universe(Broken(), 8)
        with self.assertRaises(RuntimeError):
            u.start()
        self.assertFalse(u.is_running())


class NewUniverseTest(unittest.TestCase):
    def test_unimplemented_types(self):
        import minipydmx
        for kind in ("artnet", "sacn", "rdm"):
            with self.assertRaises(NotImplementedError):
                minipydmx.newuniverse(port=1, type=kind)
        with self.assertRaises(ValueError):
            minipydmx.newuniverse(port=1, type="bogus")
        with self.assertRaises(ValueError):
            minipydmx.newuniverse(type="uart")
        self.assertFalse(hasattr(minipydmx, "_universes"))


if __name__ == "__main__":
    unittest.main()
