"""High-level light fixture helper for minipydmx.

Not imported by default. Use:
    from minipydmx.light import Light, bank

Provides a friendly abstraction over raw DMX channels, letting you
work with named colour parameters instead of channel numbers.

Example:
    from minipydmx.light import Light, bank
    from minipydmx.colours import RED, BLUE, WARM_WHITE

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
    "rgbwaul": {"r": 0, "g": 1, "b": 2, "w": 3, "a": 4, "uv": 5, "lime": 6},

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

# Channels that add light: 255 is brightest.
ADDITIVE = ("r", "g", "b", "w", "a", "uv", "lime", "ww", "cw")
# Subtractive colour flags: 0 is open (white), 255 is full colour.
SUBTRACTIVE = ("c", "m", "y")
# Native hue/saturation models and their brightness channel.
HSX = ("i", "l", "v")
# Every channel that describes colour. A colour preset sets all of these.
COLOUR_CHANNELS = ADDITIVE + SUBTRACTIVE + ("h", "s") + HSX
# Every channel name the helper understands. Unknown keyword arguments that
# aren't in this list and aren't patched on the fixture are treated as typos.
KNOWN_CHANNELS = COLOUR_CHANNELS + ("dimmer", "strobe")


def _resolve_fixture(fixture_type):
    """Return a validated copy of the channel map for ``fixture_type``."""
    if isinstance(fixture_type, dict):
        channels = dict(fixture_type)
        if not channels:
            raise ValueError("custom fixture dict must not be empty")
        for name, offset in channels.items():
            if not isinstance(offset, int) or offset < 0:
                raise ValueError(
                    "offset for channel {!r} must be an int >= 0".format(name)
                )
        return channels
    if isinstance(fixture_type, str) and fixture_type.lower() in FIXTURE_TYPES:
        return dict(FIXTURE_TYPES[fixture_type.lower()])
    raise ValueError(
        "unknown fixture type {!r}. Use one of: {} or pass a custom dict".format(
            fixture_type, ", ".join(sorted(FIXTURE_TYPES.keys()))
        )
    )


def _byte(x):
    """Scale 0.0-1.0 to 0-255."""
    if x <= 0:
        return 0
    if x >= 1:
        return 255
    return int(x * 255 + 0.5)


def _hue_byte(h):
    """Scale a hue in degrees to 0-255 (0 and 360 both map to 0)."""
    return int((h % 360) * 256 / 360) & 0xFF


def _unit(x):
    if x < 0:
        return 0.0
    if x > 1:
        return 1.0
    return float(x)


class Light:
    """A single lighting fixture mapped to DMX channels.

    Args:
        fixture_type: A string key from FIXTURE_TYPES (e.g. "rgbw", "drgbwau"),
                      or a dict mapping channel names to offsets for custom types.
        universe: The Universe instance this light is patched to.
        start: The DMX start address (1-512) of the fixture.
        default: Default channel values as a dict (e.g. {"r": 0, "g": 0, "b": 0}).
                 Applied on creation and by reset().

    Fixtures with a ``dimmer`` channel open it to 255 automatically the first
    time a colour is set, and again after off(), so ``Light("drgb", ...)
    .set(RED)`` lights up without an extra ``dimmer()`` call. Once you set the
    dimmer yourself (``dimmer()`` or ``set(dimmer=...)``) it is left alone.
    """

    def __init__(self, fixture_type, universe, start, default=None):
        self._channels = _resolve_fixture(fixture_type)
        span = max(self._channels.values()) + 1
        if not isinstance(start, int) or start < 1 or start + span - 1 > 512:
            raise ValueError(
                "start address {!r} is invalid: a {}-channel fixture must start "
                "between 1 and {}".format(start, span, 513 - span)
            )
        self._universe = universe
        self._start = start
        self._span = span
        self._default = dict(default or {})
        self._auto_dimmer = "dimmer" in self._channels

        if self._default:
            self.set(**self._default)

    # ----------------------------------------------------------------
    # Core API
    # ----------------------------------------------------------------

    def set(self, colour=None, **kwargs):
        """Set the light's colour/state.

        Can be called with:
            light.set(RED)                          # colour preset
            light.set(r=255, g=0, b=128)            # keyword args
            light.set(RED, dimmer=200)              # preset + overrides
            light.set({"r": 255, "g": 128, "b": 0}) # inline dict

        A colour preset (the positional argument) describes the whole look:
        colour channels the preset doesn't mention are set to 0, so
        ``set(UV)`` followed by ``set(RED)`` doesn't leave the UV LED on.
        Keyword-only calls change just the channels you name.

        RGB values are translated to the fixture's own channels:
            * white/amber are extracted on fixtures that have them
              (WHITE on RGBW -> r=0, g=0, b=0, w=255)
            * HSI/HSL/HSV fixtures get the equivalent hue/saturation/level
            * CMY fixtures get c=255-r, m=255-g, y=255-b
        Pass the fixture's channels explicitly to bypass this, e.g.
        ``light.set(r=0, g=0, b=0, w=255)``.

        Args:
            colour: A colour dict (e.g. from colours.py) or None.
            **kwargs: Channel name=value pairs. Override or extend colour.

        Raises:
            ValueError: for a keyword that isn't a channel of this fixture or
                a known colour channel (catches typos like ``red=255``).
        """
        for name in kwargs:
            if name not in self._channels and name not in KNOWN_CHANNELS:
                raise ValueError(
                    "fixture has no channel {!r} (channels: {})".format(
                        name, ", ".join(sorted(self._channels))
                    )
                )
        values = {}
        if colour is not None:
            if not isinstance(colour, dict):
                raise TypeError("colour must be a dict, e.g. colours.RED")
            values.update(colour)
        values.update(kwargs)
        self._apply(values, preset=colour is not None)

    def rgb(self, r, g, b):
        """Set a colour from RGB values (0-255), as a complete look."""
        self._apply({"r": r, "g": g, "b": b}, preset=True)

    def hsv(self, h, s, v):
        """Set a colour from HSV values.

        Args:
            h: Hue (0-360 degrees).
            s: Saturation (0.0-1.0).
            v: Value/brightness (0.0-1.0).
        """
        s, v = _unit(s), _unit(v)
        self._apply_float_rgb(h, _hsv_to_rgbf(h, s, v))

    def hsl(self, h, s, l):
        """Set a colour from HSL values.

        Args:
            h: Hue (0-360 degrees).
            s: Saturation (0.0-1.0).
            l: Lightness (0.0-1.0).
        """
        s, l = _unit(s), _unit(l)
        self._apply_float_rgb(h, _hsl_to_rgbf(h, s, l))

    def off(self):
        """Make the light dark.

        Sets the dimmer, strobe and every colour channel to its dark value
        (CMY flags to 255). Other channels, such as pan/tilt on a custom
        fixture, are left where they are.
        """
        values = {}
        for name in self._channels:
            if name in SUBTRACTIVE:
                values[name] = 255
            elif name in KNOWN_CHANNELS:
                values[name] = 0
        self._write(values)
        self._auto_dimmer = "dimmer" in self._channels

    def full(self):
        """Full-intensity white: dimmer and additive channels to 255.

        CMY flags and saturation are set to 0 (open/white). Strobe and any
        other non-colour channels are left untouched.
        """
        values = {}
        for name in self._channels:
            if name in ADDITIVE or name in HSX or name == "dimmer":
                values[name] = 255
            elif name in SUBTRACTIVE or name in ("h", "s"):
                values[name] = 0
        self._write(values)
        self._auto_dimmer = False

    def dimmer(self, value):
        """Set the master dimmer channel.

        Only works on fixture types that have a dimmer channel
        (e.g. d, drgb, drgbw, drgbwau, dcct).

        Args:
            value: Dimmer level (0-255).
        """
        if "dimmer" not in self._channels:
            raise ValueError("this fixture type has no dimmer channel")
        self._write({"dimmer": value})
        self._auto_dimmer = False

    def reset(self):
        """Re-apply the ``default`` values given at creation."""
        if self._default:
            self.set(**self._default)

    def get(self):
        """Read back the current channel values as a dict."""
        result = {}
        for name, offset in self._channels.items():
            result[name] = self._universe.get(self._start + offset)
        return result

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
        """Return the number of DMX addresses this fixture occupies."""
        return self._span

    def start_address(self):
        """Return the DMX start address."""
        return self._start

    def end_address(self):
        """Return the last DMX address used by this fixture."""
        return self._start + self._span - 1

    # ----------------------------------------------------------------
    # Internals
    # ----------------------------------------------------------------

    def _apply(self, values, preset):
        values = self._translate(values)
        ch = self._channels

        if preset:
            for name in ch:
                if name in COLOUR_CHANNELS and name not in values:
                    values[name] = 0

        if "dimmer" in values:
            self._auto_dimmer = False
        elif self._auto_dimmer:
            if any(name in COLOUR_CHANNELS and name in ch for name in values):
                if self._universe.get(self._start + ch["dimmer"]) == 0:
                    values["dimmer"] = 255
                self._auto_dimmer = False

        self._write(values)

    def _write(self, values):
        ch = self._channels
        for name, val in values.items():
            if name in ch:
                self._universe.set(self._start + ch[name], self._clamp(val))

    def _translate(self, values):
        """Convert RGB input to the fixture's native channels."""
        ch = self._channels
        if not ("r" in values and "g" in values and "b" in values):
            return dict(values)
        if "r" in ch and "g" in ch and "b" in ch:
            return self._auto_extract(values)

        result = dict(values)
        r, g, b = values["r"], values["g"], values["b"]
        model = self._native_model()
        if model and not any(k in values for k in ("h", "s") + HSX):
            rf, gf, bf = _unit(r / 255), _unit(g / 255), _unit(b / 255)
            result.update(self._native_values(_rgbf_hue(rf, gf, bf), rf, gf, bf, model))
        if "c" in ch and not any(k in values for k in SUBTRACTIVE):
            result["c"] = 255 - self._clamp(r)
            result["m"] = 255 - self._clamp(g)
            result["y"] = 255 - self._clamp(b)
        return result

    def _apply_float_rgb(self, h, rgbf):
        model = self._native_model()
        if model:
            values = self._native_values(h, rgbf[0], rgbf[1], rgbf[2], model)
        else:
            values = {"r": _byte(rgbf[0]), "g": _byte(rgbf[1]), "b": _byte(rgbf[2])}
        self._apply(values, preset=True)

    @staticmethod
    def _native_values(h, r, g, b, model):
        """h/s/level channel values for a native HSI/HSL/HSV fixture."""
        s, x = _rgbf_to_model(r, g, b, model)
        return {"h": _hue_byte(h), "s": _byte(s), model: _byte(x)}

    def _auto_extract(self, values):
        """Extract white/amber from RGB when the fixture has those channels.

        Only runs for channels the input doesn't set explicitly.

        Extraction formula:
            w  = min(r, g, b)        -> white component
            a  = min(r', 2 * g')     -> amber component (from leftover r, g)
            r, g, b are reduced by the extracted amounts.

        Examples on an RGBW fixture:
            WHITE (255,255,255) -> r=0, g=0, b=0, w=255
            PINK  (255,192,203) -> r=63, g=0, b=11, w=192
            RED   (255,0,0)     -> r=255, g=0, b=0, w=0  (no change)
        """
        r = self._clamp(values["r"])
        g = self._clamp(values["g"])
        b = self._clamp(values["b"])
        result = dict(values)

        if "w" in self._channels and "w" not in values:
            w = min(r, g, b)
            r -= w
            g -= w
            b -= w
            result["w"] = w

        # Amber is roughly red + half green.
        if "a" in self._channels and "a" not in values:
            a = min(r, g * 2)
            r -= a
            g -= a // 2
            result["a"] = a

        result["r"] = r
        result["g"] = g
        result["b"] = b
        return result

    def _native_model(self):
        """Return "i", "l" or "v" for native HSI/HSL/HSV fixtures, else None."""
        ch = self._channels
        if "h" in ch and "s" in ch:
            for model in HSX:
                if model in ch:
                    return model
        return None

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
    """
    if not isinstance(count, int) or count < 1:
        raise ValueError("count must be an int >= 1")
    channels_per_fixture = max(_resolve_fixture(fixture_type).values()) + 1

    if spacing is None:
        spacing = channels_per_fixture
    if spacing < channels_per_fixture:
        raise ValueError(
            "spacing ({}) is less than channels per fixture ({}), addresses would overlap".format(
                spacing, channels_per_fixture
            )
        )
    last_end = start + (count - 1) * spacing + channels_per_fixture - 1
    if last_end > 512:
        raise ValueError(
            "{} fixtures from address {} would end at {}, past channel 512".format(
                count, start, last_end
            )
        )

    return Bank([
        Light(fixture_type, universe, start + i * spacing, default=default)
        for i in range(count)
    ])


class Bank:
    """A group of Light fixtures that can be controlled individually or together.

    Supports subscript access for individual lights and group operations
    that apply to all lights at once.
    """

    def __init__(self, lights):
        self._lights = list(lights)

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
            ch_names = ", ".join(sorted(light.channels().keys()))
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

    def rgb(self, r, g, b):
        """Set all lights from RGB values."""
        for light in self._lights:
            light.rgb(r, g, b)

    def hsv(self, h, s, v):
        """Set all lights from HSV values."""
        for light in self._lights:
            light.hsv(h, s, v)

    def hsl(self, h, s, l):
        """Set all lights from HSL values."""
        for light in self._lights:
            light.hsl(h, s, l)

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

    def get(self):
        """Return a list of each light's current channel values."""
        return [light.get() for light in self._lights]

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

def _hexcone(h, c, x):
    h = h % 360
    if h < 60:
        return c, x, 0.0
    if h < 120:
        return x, c, 0.0
    if h < 180:
        return 0.0, c, x
    if h < 240:
        return 0.0, x, c
    if h < 300:
        return x, 0.0, c
    return c, 0.0, x


def _hsv_to_rgbf(h, s, v):
    """HSV (h 0-360, s/v 0-1) to RGB floats 0-1."""
    c = v * s
    x = c * (1 - abs(((h % 360) / 60) % 2 - 1))
    m = v - c
    rp, gp, bp = _hexcone(h, c, x)
    return rp + m, gp + m, bp + m


def _hsl_to_rgbf(h, s, l):
    """HSL (h 0-360, s/l 0-1) to RGB floats 0-1."""
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs(((h % 360) / 60) % 2 - 1))
    m = l - c / 2
    rp, gp, bp = _hexcone(h, c, x)
    return rp + m, gp + m, bp + m


def _hsv_to_rgb(h, s, v):
    """Convert HSV to RGB (0-255 each)."""
    return tuple(_byte(c) for c in _hsv_to_rgbf(h, s, v))


def _hsl_to_rgb(h, s, l):
    """Convert HSL to RGB (0-255 each)."""
    return tuple(_byte(c) for c in _hsl_to_rgbf(h, s, l))


def _rgbf_hue(r, g, b):
    """Hue in degrees (0-360) of RGB floats 0-1. Grey returns 0."""
    mx = max(r, g, b)
    mn = min(r, g, b)
    d = mx - mn
    if d == 0:
        return 0.0
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60


def _rgbf_to_model(r, g, b, model):
    """Saturation and level (0-1) of RGB floats in HSI ("i"), HSL ("l") or HSV ("v")."""
    mx = max(r, g, b)
    mn = min(r, g, b)
    if model == "v":
        return (0.0 if mx == 0 else (mx - mn) / mx), mx
    if model == "l":
        l = (mx + mn) / 2
        if l <= 0 or l >= 1:
            return 0.0, l
        return (mx - mn) / (1 - abs(2 * l - 1)), l
    i = (r + g + b) / 3
    return (0.0 if i == 0 else 1 - mn / i), i
