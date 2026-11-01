"""Named colour presets for DMX lighting.

Each colour is a dictionary with keys matching channel names
(r, g, b, w, a, uv, lime, ww, cw). Not all keys are present in every colour,
only the relevant ones. When a preset is passed to ``Light.set()``, any colour
channel the preset doesn't mention is set to 0, and RGB values are translated
to the fixture's native channels (white/amber extraction, HSI/HSL/HSV, CMY).

Presets are plain dicts and are shared, so copy one before modifying it:
    my_red = dict(RED, b=20)

Import with:
    from minipydmx.colours import RED, BLUE, WARM_WHITE, ...
"""

# --- Primary colours ---
RED = {"r": 255, "g": 0, "b": 0}
GREEN = {"r": 0, "g": 255, "b": 0}
BLUE = {"r": 0, "g": 0, "b": 255}

# --- Secondary colours ---
CYAN = {"r": 0, "g": 255, "b": 255}
MAGENTA = {"r": 255, "g": 0, "b": 255}
YELLOW = {"r": 255, "g": 255, "b": 0}

# --- Whites ---
WHITE = {"r": 255, "g": 255, "b": 255}
WARM_WHITE = {"r": 255, "g": 199, "b": 142}
COOL_WHITE = {"r": 245, "g": 254, "b": 255}

# --- Pinks ---
PINK = {"r": 255, "g": 192, "b": 203}
HOT_PINK = {"r": 255, "g": 105, "b": 180}
CORAL = {"r": 255, "g": 127, "b": 80}
SALMON = {"r": 250, "g": 128, "b": 114}

# --- Oranges / Ambers ---
AMBER = {"r": 255, "g": 191, "b": 0}
ORANGE = {"r": 255, "g": 90, "b": 0}
GOLD = {"r": 255, "g": 215, "b": 0}
FIRE = {"r": 255, "g": 40, "b": 0}

# --- Purples ---
LAVENDER = {"r": 230, "g": 230, "b": 250}
MAUVE = {"r": 224, "g": 176, "b": 255}
INDIGO = {"r": 75, "g": 0, "b": 130}
UV = {"r": 75, "g": 0, "b": 130, "uv": 255}  # UV LED on UV-capable fixtures

# --- Blues ---
CONGO_BLUE = {"r": 0, "g": 0, "b": 80}
TURQUOISE = {"r": 64, "g": 224, "b": 208}
LIGHT_BLUE = {"r": 0, "g": 64, "b": 255}

# --- Greens ---
LIME = {"r": 128, "g": 255, "b": 0}

# --- Colour temperatures (RGB approximations) ---
CANDLE = {"r": 255, "g": 131, "b": 22}
TUNGSTEN = {"r": 255, "g": 211, "b": 104}
HALOGEN = {"r": 255, "g": 180, "b": 92}
DAYLIGHT = {"r": 237, "g": 234, "b": 255}
OVERCAST = {"r": 220, "g": 225, "b": 255}

# --- Utility ---
OFF = {"r": 0, "g": 0, "b": 0}
FULL = {
    "r": 255, "g": 255, "b": 255, "w": 255, "a": 255,
    "uv": 255, "lime": 255, "ww": 255, "cw": 255,
}
