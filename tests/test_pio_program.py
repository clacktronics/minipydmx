import unittest

import helpers  # noqa: F401  (sets sys.path)
import pio_sim
from minipydmx import transport_pio as tp


def make_buf(slots, rate, data):
    buf = bytearray(tp.HEADER_BYTES + slots)
    tp.write_header(buf, slots, rate)
    buf[tp.HEADER_BYTES:tp.HEADER_BYTES + len(data)] = bytes(data)
    return buf


class PIOProgramTest(unittest.TestCase):
    def test_fits_in_instruction_memory(self):
        instrs, _, _, _ = pio_sim.assemble(tp.PROGRAM)
        self.assertLessEqual(len(instrs), 32)

    def test_waveform_and_data(self):
        data = [0x00, 0x01, 0x80, 0xFF, 0x55, 0xAA, 0x7E]
        slots = len(data)
        buf = make_buf(slots, 200, data)
        trace = pio_sim.run(tp.PROGRAM, buf, 20000)
        frames = pio_sim.decode(trace)
        self.assertGreaterEqual(len(frames), 3)
        for f in frames[:3]:
            # Every frame (not just the first) starts with a break + MAB.
            self.assertGreaterEqual(f["break"], 88)
            self.assertGreaterEqual(f["mab"], 8)
            self.assertEqual(f["slots"], data)

    def test_rate(self):
        slots = 25
        buf = make_buf(slots, 100, [0] * slots)
        frames = pio_sim.decode(pio_sim.run(tp.PROGRAM, buf, 60000))
        period = frames[2]["start"] - frames[1]["start"]
        self.assertAlmostEqual(period, 10000, delta=10)

    def test_live_buffer_update(self):
        slots = 4
        buf = make_buf(slots, 500, [0, 1, 2, 3])
        # Mutating the buffer is what Universe.set() does; the sim re-reads
        # the buffer on every loop, like the DMA does.
        frames = pio_sim.decode(pio_sim.run(tp.PROGRAM, buf, 6000))
        self.assertEqual(frames[0]["slots"], [0, 1, 2, 3])
        buf[tp.HEADER_BYTES + 2] = 200
        frames = pio_sim.decode(pio_sim.run(tp.PROGRAM, buf, 6000))
        self.assertEqual(frames[0]["slots"], [0, 1, 200, 3])

    def test_full_universe_timing(self):
        slots = 513
        self.assertEqual(tp.idle_count_for(slots, 44), 0)  # wire-limited
        buf = make_buf(slots, 44, list(range(256)) * 2 + [9])
        frames = pio_sim.decode(pio_sim.run(tp.PROGRAM, buf, 60000))
        self.assertEqual(len(frames[0]["slots"]), 513)
        self.assertEqual(frames[0]["slots"][-1], 9)
        period = frames[1]["start"] - frames[0]["start"]
        self.assertEqual(period, tp.frame_time_us(slots))

    def test_idle_clamped(self):
        self.assertEqual(tp.idle_count_for(2, 1), 0xFFFF)


if __name__ == "__main__":
    unittest.main()
