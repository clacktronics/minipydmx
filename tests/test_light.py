import unittest

from helpers import make_universe
from minipydmx import colours as C
from minipydmx.light import Light, bank, _hsv_to_rgb, _hsl_to_rgb


class LightTest(unittest.TestCase):
    def setUp(self):
        self.u, _ = make_universe(512)

    def test_white_extraction(self):
        par = Light("rgbw", self.u, 1)
        par.set(C.WHITE)
        self.assertEqual(par.get(), {"r": 0, "g": 0, "b": 0, "w": 255})
        par.set(C.PINK)
        self.assertEqual(par.get(), {"r": 63, "g": 0, "b": 11, "w": 192})
        par.set(r=0, g=0, b=0, w=10)  # explicit bypasses extraction
        self.assertEqual(par.get()["w"], 10)

    def test_preset_clears_other_colour_channels(self):
        par = Light("rgbwau", self.u, 1)
        par.set(C.UV)
        self.assertEqual(par.get()["uv"], 255)
        par.set(C.RED)
        self.assertEqual(par.get(), {"r": 255, "g": 0, "b": 0, "w": 0, "a": 0, "uv": 0})

    def test_kwargs_only_touch_named_channels(self):
        par = Light("rgbw", self.u, 1)
        par.set(r=0, g=0, b=0, w=200)
        par.set(w=100)
        self.assertEqual(par.get(), {"r": 0, "g": 0, "b": 0, "w": 100})

    def test_typo_kwarg_raises(self):
        par = Light("rgb", self.u, 1)
        with self.assertRaises(ValueError):
            par.set(red=255)
        par.set(w=255)  # known colour channel the fixture lacks: ignored

    def test_auto_dimmer(self):
        par = Light("drgb", self.u, 1)
        par.set(C.RED)
        self.assertEqual(par.get(), {"dimmer": 255, "r": 255, "g": 0, "b": 0})
        par.off()
        self.assertEqual(par.get()["dimmer"], 0)
        par.set(C.BLUE)
        self.assertEqual(par.get()["dimmer"], 255)
        par.dimmer(0)  # deliberate: stays at 0
        par.set(C.GREEN)
        self.assertEqual(par.get()["dimmer"], 0)
        par.set(C.GREEN, dimmer=80)
        self.assertEqual(par.get()["dimmer"], 80)

    def test_full_skips_strobe(self):
        par = Light("drgbwau", self.u, 1)
        par.full()
        got = par.get()
        self.assertEqual(got["strobe"], 0)
        self.assertEqual(got["dimmer"], 255)
        self.assertEqual(got["uv"], 255)

    def test_off_leaves_position_channels(self):
        mover = Light({"pan": 0, "tilt": 1, "dimmer": 2, "r": 3, "g": 4, "b": 5}, self.u, 1)
        mover.set(C.RED, pan=128, tilt=64)
        mover.off()
        got = mover.get()
        self.assertEqual((got["pan"], got["tilt"]), (128, 64))
        self.assertEqual((got["dimmer"], got["r"]), (0, 0))

    def test_native_hsx(self):
        hsi = Light("hsi", self.u, 1)
        hsi.hsv(120, 1, 1)
        self.assertEqual(hsi.get(), {"h": 85, "s": 255, "i": 85})  # pure green: I = 1/3
        hsl = Light("hsl", self.u, 4)
        hsl.hsv(0, 1, 1)
        self.assertEqual(hsl.get(), {"h": 0, "s": 255, "l": 128})
        hsv = Light("hsv", self.u, 7)
        hsv.hsl(240, 1, 0.5)
        self.assertEqual(hsv.get(), {"h": 170, "s": 255, "v": 255})
        hsv.set(C.WHITE)
        self.assertEqual(hsv.get(), {"h": 0, "s": 0, "v": 255})
        hsi.full()
        self.assertEqual(hsi.get(), {"h": 0, "s": 0, "i": 255})

    def test_cmy(self):
        cmy = Light("cmy", self.u, 1)
        cmy.set(C.RED)
        self.assertEqual(cmy.get(), {"c": 0, "m": 255, "y": 255})
        cmy.off()
        self.assertEqual(cmy.get(), {"c": 255, "m": 255, "y": 255})
        cmy.full()
        self.assertEqual(cmy.get(), {"c": 0, "m": 0, "y": 0})

    def test_lime_channel_name(self):
        par = Light("rgbwaul", self.u, 1)
        par.set(lime=200)
        self.assertEqual(par.get()["lime"], 200)

    def test_addresses_and_validation(self):
        par = Light({"r": 0, "g": 1, "b": 2, "mode": 5}, self.u, 10)
        self.assertEqual(par.channel_count(), 6)
        self.assertEqual(par.end_address(), 15)
        with self.assertRaises(ValueError):
            Light("rgbw", self.u, 510)
        with self.assertRaises(ValueError):
            Light("rgbw", self.u, 0)
        with self.assertRaises(ValueError):
            Light("nope", self.u, 1)

    def test_default_and_reset(self):
        par = Light("rgbw", self.u, 1, default={"w": 50})
        self.assertEqual(par.get()["w"], 50)
        par.set(w=0)
        par.reset()
        self.assertEqual(par.get()["w"], 50)

    def test_conversions(self):
        self.assertEqual(_hsv_to_rgb(0, 1, 1), (255, 0, 0))
        self.assertEqual(_hsv_to_rgb(240, 1, 1), (0, 0, 255))
        self.assertEqual(_hsl_to_rgb(120, 1, 0.5), (0, 255, 0))
        self.assertEqual(_hsl_to_rgb(0, 0, 1), (255, 255, 255))


class BankTest(unittest.TestCase):
    def setUp(self):
        self.u, _ = make_universe(512)

    def test_bank(self):
        pars = bank("rgbw", 4, self.u, start=1, spacing=6)
        self.assertEqual(pars.addresses(), [1, 7, 13, 19])
        pars.set(C.RED)
        pars[0].set(C.BLUE)
        self.assertEqual(pars.get()[1]["r"], 255)
        self.assertEqual(pars[0].get()["b"], 255)
        self.assertEqual(len(pars[1:3]), 2)
        pars.hsv(0, 1, 1)
        self.assertEqual(pars[3].get()["r"], 255)
        pars.off()
        self.assertEqual(sum(self.u[1:25]), 0)

    def test_bank_validation(self):
        with self.assertRaises(ValueError):
            bank("rgbw", 4, self.u, spacing=3)
        with self.assertRaises(ValueError):
            bank("rgbw", 200, self.u)
        with self.assertRaises(ValueError):
            bank("rgbw", 0, self.u)


if __name__ == "__main__":
    unittest.main()
