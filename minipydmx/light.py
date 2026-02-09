"""High-level light fixture helper for minipydmx.

Not imported by default. Use:
    from minipydmx.light import Light, bank

Provides a friendly abstraction over raw DMX channels, letting you
work with named colour parameters instead of channel numbers.

Example:
    from minipydmx.light import Light, bank
    from minipydmx.colours import RED, WARM_WHITE

    par = Light("rgbw", universe=u, start=1)
    par.set(RED)
    par.set(r=255, g=0, b=128, w=64)
    par.set(WARM_WHITE, dimmer=200)
    par.off()

    # Create a bank of 8 identical RGBW pars starting at address 1
    # start addresses: 1, 5, 9, 13, 17, 21, 25, 29
    pars = bank("rgbw", 8, universe=u, start=1)
    pars.set(RED)          # all red
    pars[0].set(BLUE)      # first one blue
    pars.off()             # all off
"""

import math


# ----------------------------------------------------------------
# Fixture type definitions
# ----------------------------------------------------------------
# Each type maps channel names to their offset from the start address.
# The offset is 0-based (added to the fixture's start address).

FIXTURE_TYPES = {
    # --- Dimmer only ---
    "d": {"dimmer": 0},

    # --- RGB variants ---
    "rgb": {"r": 0, "g": 1, "b": 2},
    "drgb": {"dimmer": 0, "r": 1, "g": 2, "b": 3},
    "grb": {"g": 0, "r": 1, "b": 2},

    # --- RGBW variants ---
    "rgbw": {"r": 0, "g": 1, "b": 2, "w": 3},
    "drgbw": {"dimmer": 0, "r": 1, "g": 2, "b": 3, "w": 4},

    # --- Amber variants ---
    "rgba": {"r": 0, "g": 1, "b": 2, "a": 3},
    "rgbwa": {"r": 0, "g": 1, "b": 2, "w": 3, "a": 4},

    # --- Warm/Cool white ---
    "rgbww": {"r": 0, "g": 1, "b": 2, "ww": 3, "cw": 4},
    "rgbcw": {"r": 0, "g": 1, "b": 2, "cw": 3, "ww": 4},

    # --- UV variants ---
    "rgbwau": {"r": 0, "g": 1, "b": 2, "w": 3, "a": 4, "uv": 5},
    "drgbwau": {"dimmer": 0, "strobe": 1, "r": 2, "g": 3, "b": 4, "w": 5, "a": 6, "uv": 7},

    # --- Lime variants ---
    "rgbwaul": {"r": 0, "g": 1, "b": 2, "w": 3, "a": 4, "uv": 5, "l": 6},

    # --- HSI / HSL / HSV ---
    "hsi": {"h": 0, "s": 1, "i": 2},
    "hsl": {"h": 0, "s": 1, "l": 2},
    "hsv": {"h": 0, "s": 1, "v": 2},

    # --- CMY (subtractive, moving heads) ---
    "cmy": {"c": 0, "m": 1, "y": 2},

    # --- Colour temperature ---
    "cct": {"ww": 0, "cw": 1},
    "dcct": {"dimmer": 0, "ww": 1, "cw": 2},
}


class Light:
    """A single lighting fixture mapped to DMX channels.

    Args:
        fixture_type: A string key from FIXTURE_TYPES (e.g. "rgbw", "drgbwau"),
                      or a dict mapping channel names to offsets for custom types.
        universe: The Universe instance this light is patched to.
        start: The DMX start address (1-512) of the fixture.
        default: Default channel values as a dict (e.g. {"r": 0, "g": 0, "b": 0}).
                 If None, all channels default to 0.
    """

    def __init__(self, fixture_type, universe, start, default=None):
        if isinstance(fixture_type, dict):
            self._channels = fixture_type
        elif fixture_type.lower() in FIXTURE_TYPES:
            self._channels = FIXTURE_TYPES[fixture_type.lower()]
        else:
            raise ValueError(
                "unknown fixture type '{}'. Use one of: {} or pass a custom dict".format(
                    fixture_type, ", ".join(sorted(FIXTURE_TYPES.keys()))
                )
            )

        self._universe = universe
        self._start = start
        self._default = default or {}

        # Apply defaults on creation
        if self._default:
            self.set(self._default)

    # ----------------------------------------------------------------
    # Core API
    # ----------------------------------------------------------------

    def set(self, colour=None, **kwargs):
        """Set the light's colour/state.

        Can be called with:
            light.set(RED)                          # colour dict preset
            light.set(r=255, g=0, b=128)            # keyword args
            light.set(RED, dimmer=200)               # preset + overrides
            light.set({"r": 255, "g": 128, "b": 0}) # inline dict

        When the colour only contains RGB values and the fixture has
        extra channels (w, a, etc.), automatic extraction is applied:
            WHITE {"r":255,"g":255,"b":255} on RGBW → r=0, g=0, b=0, w=255
            PINK  {"r":255,"g":192,"b":203} on RGBW → r=63, g=0, b=11, w=192

        To bypass auto-extraction, pass the channel values explicitly:
            light.set(r=0, g=0, b=0, w=255)

        Args:
            colour: A colour dict (e.g. from colours.py) or None.
            **kwargs: Channel name=value pairs. Override or extend colour.
        """
        values = {}
        if colour is not None:
            values.update(colour)
        values.update(kwargs)

        values = self._auto_extract(values)

        for name, val in values.items():
            if name in self._channels:
                ch = self._start + self._channels[name]
                self._universe.set(ch, self._clamp(val))

    def off(self):
        """Turn the light off (all channels to 0)."""
        for name, offset in self._channels.items():
            self._universe.set(self._start + offset, 0)

    def full(self):
        """Turn the light to full on all channels."""
        for name, offset in self._channels.items():
            self._universe.set(self._start + offset, 255)

    def dimmer(self, value):
        """Set the master dimmer channel.

        Only works on fixture types that have a dimmer channel
        (e.g. drgb, drgbw, drgbwau).

        Args:
            value: Dimmer level (0-255).
        """
        if "dimmer" not in self._channels:
            raise ValueError("this fixture type has no dimmer channel")
        ch = self._start + self._channels["dimmer"]
        self._universe.set(ch, self._clamp(value))

    def get(self):
        """Read back the current channel values as a dict."""
        result = {}
        for name, offset in self._channels.items():
            result[name] = self._universe.get(self._start + offset)
        return result

    # ----------------------------------------------------------------
    # Colour space helpers
    # ----------------------------------------------------------------

    def rgb(self, r, g, b):
        """Set RGB values directly."""
        self.set(r=r, g=g, b=b)

    def hsv(self, h, s, v):
        """Set colour from HSV values and convert to the fixture's channels.

        Args:
            h: Hue (0-360 degrees).
            s: Saturation (0.0-1.0).
            v: Value/brightness (0.0-1.0).
        """
        r, g, b = _hsv_to_rgb(h, s, v)
        if self._is_hsx_native():
            self.set(h=int(h * 255 / 360), s=int(s * 255), v=int(v * 255))
        else:
            self.set(r=r, g=g, b=b)

    def hsl(self, h, s, l):
        """Set colour from HSL values and convert to the fixture's channels.

        Args:
            h: Hue (0-360 degrees).
            s: Saturation (0.0-1.0).
            l: Lightness (0.0-1.0).
        """
        r, g, b = _hsl_to_rgb(h, s, l)
        if self._is_hsx_native():
            self.set(h=int(h * 255 / 360), s=int(s * 255), l=int(l * 255))
        else:
            self.set(r=r, g=g, b=b)

    # ----------------------------------------------------------------
    # Info
    # ----------------------------------------------------------------

    def __repr__(self):
        ch_names = ", ".join(sorted(self._channels.keys()))
        return "Light(address={}-{}, channels={})".format(
            self._start, self.end_address(), ch_names
        )

    def channels(self):
        """Return the channel mapping dict."""
        return dict(self._channels)

    def channel_count(self):
        """Return the number of DMX channels this fixture uses."""
        return len(self._channels)

    def start_address(self):
        """Return the DMX start address."""
        return self._start

    def end_address(self):
        """Return the last DMX address used by this fixture."""
        return self._start + max(self._channels.values())

    # ----------------------------------------------------------------
    # Internals
    # ----------------------------------------------------------------

    def _auto_extract(self, values):
        """Extract white/amber from RGB when the fixture has those channels.

        Only runs when the input values are RGB-only (no explicit w, a, etc.)
        and the fixture has the corresponding extra channel.

        Extraction formula:
            w  = min(r, g, b)        → white component
            a  = min(r', g')         → amber component (from leftover r, g)
            r, g, b are reduced by the extracted amounts.

        Examples on an RGBW fixture:
            WHITE (255,255,255) → r=0, g=0, b=0, w=255
            PINK  (255,192,203) → r=63, g=0, b=11, w=192
            RED   (255,0,0)     → r=255, g=0, b=0, w=0  (no change)
        """
        has_rgb = "r" in values and "g" in values and "b" in values
        if not has_rgb:
            return values

        r = values["r"]
        g = values["g"]
        b = values["b"]

        result = dict(values)

        # Extract white: the minimum of r, g, b
        if "w" in self._channels and "w" not in values:
            w = min(r, g, b)
            r -= w
            g -= w
            b -= w
            result["w"] = w

        # Extract amber: amber ≈ red + half green, so extract from
        # the leftover r and g after white extraction
        if "a" in self._channels and "a" not in values:
            a = min(r, g * 2) if g > 0 else 0
            if a > 0:
                r -= a
                g -= a // 2
            result["a"] = a

        result["r"] = r
        result["g"] = g
        result["b"] = b

        return result

    def _is_hsx_native(self):
        """Check if this fixture natively uses HSI/HSL/HSV channels."""
        return "h" in self._channels and "s" in self._channels

    @staticmethod
    def _clamp(value):
        """Clamp a value to 0-255."""
        if value < 0:
            return 0
        if value > 255:
            return 255
        return int(value)


# ----------------------------------------------------------------
# Bank — a group of identical fixtures
# ----------------------------------------------------------------

def bank(fixture_type, count, universe, start=1, spacing=None, default=None):
    """Create a bank of identical light fixtures with auto-addressing.

    Args:
        fixture_type: A string key from FIXTURE_TYPES or a custom dict.
        count: Number of fixtures to create.
        universe: The Universe instance.
        start: DMX start address of the first fixture (1-512).
        spacing: Distance between each fixture's start address.
                 Defaults to the fixture's channel count (back-to-back).
                 e.g. spacing=6 on an RGBW fixture means addresses
                 1, 7, 13, 19 ... (with 2 unused channels between each).
        default: Default channel values applied to every fixture.

    Returns:
        A Bank instance containing all the fixtures.

    Example:
        # 8 RGBW pars, back-to-back from address 1
        # start addresses: 1, 5, 9, 13, 17, 21, 25, 29
        pars = bank("rgbw", 8, universe=u, start=1)

        # 4 RGBW fixtures spaced every 6 channels
        # start addresses: 1, 7, 13, 19
        pars = bank("rgbw", 4, universe=u, start=1, spacing=6)

        # Easy to calculate: start + (index * spacing)
        # Light 0 = 1, Light 1 = 7, Light 2 = 13, Light 3 = 19
    """
    # Resolve channel count for auto-addressing
    if isinstance(fixture_type, dict):
        channels_per_fixture = max(fixture_type.values()) + 1
    elif fixture_type.lower() in FIXTURE_TYPES:
        channels_per_fixture = max(FIXTURE_TYPES[fixture_type.lower()].values()) + 1
    else:
        raise ValueError("unknown fixture type '{}'".format(fixture_type))

    if spacing is None:
        spacing = channels_per_fixture

    if spacing < channels_per_fixture:
        raise ValueError(
            "spacing ({}) is less than channels per fixture ({}), addresses would overlap".format(
                spacing, channels_per_fixture
            )
        )

    lights = []

    for i in range(count):
        addr = start + (i * spacing)
        lights.append(Light(fixture_type, universe, addr, default=default))

    return Bank(lights)


class Bank:
    """A group of Light fixtures that can be controlled individually or together.

    Supports subscript access for individual lights and group operations
    that apply to all lights at once.
    """

    def __init__(self, lights):
        self._lights = lights

    def __getitem__(self, key):
        """Access individual light(s) by index or slice."""
        if isinstance(key, slice):
            return Bank(self._lights[key])
        return self._lights[key]

    def __len__(self):
        return len(self._lights)

    def __iter__(self):
        return iter(self._lights)

    def __repr__(self):
        lines = ["Bank ({} lights):".format(len(self._lights))]
        for i, light in enumerate(self._lights):
            channels = light.channels()
            ch_names = ", ".join(sorted(channels.keys()))
            lines.append("  [{}] address {}-{} ({})".format(
                i, light.start_address(), light.end_address(), ch_names
            ))
        return "\n".join(lines)

    def addresses(self):
        """Return a list of start addresses for all fixtures.

        Example:
            pars = bank("rgbw", 4, universe=u, start=1)
            print(pars.addresses())  # [1, 5, 9, 13]
        """
        return [light.start_address() for light in self._lights]

    def set(self, colour=None, **kwargs):
        """Set all lights in the bank to the same colour."""
        for light in self._lights:
            light.set(colour, **kwargs)

    def off(self):
        """Turn off all lights in the bank."""
        for light in self._lights:
            light.off()

    def full(self):
        """Turn all lights in the bank to full."""
        for light in self._lights:
            light.full()

    def dimmer(self, value):
        """Set master dimmer on all lights in the bank."""
        for light in self._lights:
            light.dimmer(value)

    def each(self, func):
        """Call a function on each light with its index.

        Args:
            func: A function(index, light) called for each fixture.

        Example:
            # Gradient across 8 lights
            pars.each(lambda i, l: l.set(r=int(255 * i / 7), g=0, b=0))
        """
        for i, light in enumerate(self._lights):
            func(i, light)


# ----------------------------------------------------------------
# Colour space conversion (pure functions)
# ----------------------------------------------------------------

def _hsv_to_rgb(h, s, v):
    """Convert HSV to RGB (0-255 each).

    Args:
        h: Hue (0-360).
        s: Saturation (0.0-1.0).
        v: Value (0.0-1.0).

    Returns:
        Tuple of (r, g, b) each 0-255.
    """
    h = h % 360
    c = v * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = v - c

    if h < 60:
        rp, gp, bp = c, x, 0
    elif h < 120:
        rp, gp, bp = x, c, 0
    elif h < 180:
        rp, gp, bp = 0, c, x
    elif h < 240:
        rp, gp, bp = 0, x, c
    elif h < 300:
        rp, gp, bp = x, 0, c
    else:
        rp, gp, bp = c, 0, x

    return (
        int((rp + m) * 255 + 0.5),
        int((gp + m) * 255 + 0.5),
        int((bp + m) * 255 + 0.5),
    )


def _hsl_to_rgb(h, s, l):
    """Convert HSL to RGB (0-255 each).

    Args:
        h: Hue (0-360).
        s: Saturation (0.0-1.0).
        l: Lightness (0.0-1.0).

    Returns:
        Tuple of (r, g, b) each 0-255.
    """
    h = h % 360
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = l - c / 2

    if h < 60:
        rp, gp, bp = c, x, 0
    elif h < 120:
        rp, gp, bp = x, c, 0
    elif h < 180:
        rp, gp, bp = 0, c, x
    elif h < 240:
        rp, gp, bp = 0, x, c
    elif h < 300:
        rp, gp, bp = x, 0, c
    else:
        rp, gp, bp = c, 0, x

    return (
        int((rp + m) * 255 + 0.5),
        int((gp + m) * 255 + 0.5),
        int((bp + m) * 255 + 0.5),
    )
