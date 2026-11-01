# Light Helper

The `Light` class is a high-level helper for controlling DMX fixtures by name rather than raw channel numbers. It is **not imported by default** — import it explicitly when you need it.

```python
from minipydmx.light import Light
from minipydmx.colours import RED, AMBER, WARM_WHITE
```

## Quick start

```python
import minipydmx
from minipydmx.light import Light
from minipydmx.colours import RED, BLUE, WARM_WHITE

universe = minipydmx.newuniverse(port=board.GP4, type="uart")

# Patch an RGBW par at address 1
par = Light("rgbw", universe=universe, start=1)
par.set(RED)
par.set(r=255, g=0, b=128, w=64)
par.set(WARM_WHITE)
par.off()
```

## Creating a Light

```python
Light(fixture_type, universe, start, default=None)
```

| Parameter | Type | Description |
|---|---|---|
| `fixture_type` | str or dict | A built-in type name (e.g. `"rgbw"`) or a custom channel mapping dict. |
| `universe` | Universe | The universe this light is patched to. |
| `start` | int | DMX start address (1-512). |
| `default` | dict | Optional default channel values, applied on creation and by `reset()`. |

`start` is checked against the fixture size: the whole fixture must fit in channels 1-512.

```python
# Built-in type
par = Light("rgbw", universe=u, start=1)

# With defaults
par = Light("rgbw", universe=u, start=1, default={"r": 0, "g": 0, "b": 0, "w": 128})

# Custom channel mapping for an unusual fixture
my_fixture = Light(
    {"dimmer": 0, "r": 1, "g": 2, "b": 3, "strobe": 4, "mode": 5},
    universe=u,
    start=1,
)
```

## Built-in fixture types

| Type | Channels | Mapping |
|---|---|---|
| `"d"` | 1 | dimmer |
| `"rgb"` | 3 | r, g, b |
| `"grb"` | 3 | g, r, b |
| `"drgb"` | 4 | dimmer, r, g, b |
| `"rgbw"` | 4 | r, g, b, w |
| `"drgbw"` | 5 | dimmer, r, g, b, w |
| `"rgba"` | 4 | r, g, b, a (amber) |
| `"rgbwa"` | 5 | r, g, b, w, a |
| `"rgbww"` | 5 | r, g, b, ww (warm white), cw (cool white) |
| `"rgbcw"` | 5 | r, g, b, cw (cool white), ww (warm white) |
| `"rgbwau"` | 6 | r, g, b, w, a, uv |
| `"drgbwau"` | 8 | dimmer, strobe, r, g, b, w, a, uv |
| `"rgbwaul"` | 7 | r, g, b, w, a, uv, lime |
| `"hsi"` | 3 | h (hue), s (saturation), i (intensity) |
| `"hsl"` | 3 | h, s, l (lightness) |
| `"hsv"` | 3 | h, s, v (value) |
| `"cmy"` | 3 | c (cyan), m (magenta), y (yellow) |
| `"cct"` | 2 | ww (warm white), cw (cool white) |
| `"dcct"` | 3 | dimmer, ww, cw |

### Custom fixture types

Pass a dict mapping channel names to offsets (0-based from the start address):

```python
# A moving head wash with dimmer, pan, tilt, and RGBW
mover = Light(
    {
        "pan": 0, "pan_fine": 1,
        "tilt": 2, "tilt_fine": 3,
        "dimmer": 4,
        "r": 5, "g": 6, "b": 7, "w": 8,
    },
    universe=u,
    start=20,
)

mover.set(r=255, g=0, b=255, dimmer=200, pan=128, tilt=64)
```

## Setting colours

### With colour presets

```python
from minipydmx.colours import RED, BLUE, PINK, AMBER, WARM_WHITE

par.set(RED)                        # apply a preset
par.set(WARM_WHITE, dimmer=200)     # preset + override
```

A preset describes the whole look: any colour channel the preset doesn't mention is set to 0. So `set(UV)` followed by `set(RED)` turns the UV LED off again. Dimmer, strobe and custom channels (pan, tilt, ...) are only changed if you name them.

### How RGB is translated

RGB values (from presets, `rgb()`, `hsv()` or `hsl()`) are mapped onto the fixture's own channels:

| Fixture has | Translation |
|---|---|
| `w` | white = min(r, g, b) moves onto `w`. `WHITE` on RGBW → r=0, g=0, b=0, w=255 |
| `a` | amber ≈ red + half green moves onto `a` (after white extraction) |
| `h`, `s` + `i`/`l`/`v` | converted to hue, saturation and intensity/lightness/value |
| `c`, `m`, `y` (no RGB) | c=255-r, m=255-g, y=255-b |
| `ww`/`cw` only (`cct`, `dcct`) | not translated — set `ww=` and `cw=` directly |

Pass the fixture's channels explicitly to skip translation, e.g. `par.set(r=0, g=0, b=0, w=255)`.

### Dimmer channels

On fixtures with a `dimmer` channel, the dimmer opens to 255 automatically the first time you set a colour, and again after `off()`. So this just works:

```python
wash = Light("drgb", universe=u, start=1)
wash.set(RED)        # dimmer → 255, red → 255
```

Once you set the dimmer yourself (`dimmer()` or `set(dimmer=...)`), it is left alone: `dimmer(0)` followed by `set(BLUE)` stays dark.

### With keyword arguments

```python
par.set(r=255, g=128, b=0)
par.set(r=255, g=128, b=0, w=64)
par.set(dimmer=200, r=255, g=0, b=0)
```

Keyword calls change only the channels you name. A keyword that is neither a channel of the fixture nor a known colour channel raises `ValueError`, which catches typos such as `red=255`. Known colour channels the fixture doesn't have (e.g. `w=` on an RGB par) are ignored, so the same code works across fixture types.

### With an inline dict

```python
par.set({"r": 255, "g": 0, "b": 128})
```

### Colour space helpers

```python
# Set via HSV (hue 0-360, saturation 0-1, value 0-1)
par.hsv(240, 1.0, 1.0)  # pure blue

# Set via HSL (hue 0-360, saturation 0-1, lightness 0-1)
par.hsl(0, 1.0, 0.5)    # pure red

# Set RGB directly
par.rgb(255, 128, 0)     # orange
```

On fixtures with native HSI/HSL/HSV channels the colour is converted to that fixture's model, so `hsv()` on an `"hsi"` fixture sets the correct intensity. Hue maps 0-360° to 0-255; saturation and level map 0.0-1.0 to 0-255.

## Control methods

```python
par.off()               # dark: dimmer, strobe and colour channels to 0 (CMY to 255)
par.full()              # full white: dimmer and additive channels to 255
par.dimmer(200)         # set master dimmer (fixtures with dimmer channel only)
par.reset()             # re-apply the default values
```

## Reading back values

```python
par.get()               # {"r": 255, "g": 0, "b": 128, "w": 64}
```

`off()` leaves pan, tilt and other non-colour channels where they are. `full()` never touches the strobe channel.

## Info methods

```python
par.channels()          # {"r": 0, "g": 1, "b": 2, "w": 3}
par.channel_count()     # 4
par.start_address()     # 1
par.end_address()       # 4
```

`channel_count()` is the number of addresses the fixture occupies, including unused gaps in a custom mapping.

## Banks

```python
from minipydmx.light import bank

pars = bank("rgbw", 8, universe=u, start=1)           # 1, 5, 9, ... 29
spaced = bank("rgbw", 4, universe=u, start=1, spacing=6)  # 1, 7, 13, 19

pars.set(RED)               # all
pars[0].set(BLUE)           # one
pars[2:4].off()             # a slice is a Bank
pars.hsv(120, 1, 1)         # rgb(), hsv(), hsl(), full(), dimmer() also work
pars.each(lambda i, l: l.hsv(i * 45, 1, 1))   # per-light
print(pars.addresses())     # [1, 5, 9, 13, 17, 21, 25, 29]
print(pars.get())           # list of each light's values
```

`bank()` raises `ValueError` if fixtures would overlap or run past channel 512.

## Available colour presets

Import from `minipydmx.colours`:

```python
from minipydmx.colours import RED, BLUE, WARM_WHITE
```

### Primary

| Name | R | G | B |
|---|---|---|---|
| `RED` | 255 | 0 | 0 |
| `GREEN` | 0 | 255 | 0 |
| `BLUE` | 0 | 0 | 255 |

### Secondary

| Name | R | G | B |
|---|---|---|---|
| `CYAN` | 0 | 255 | 255 |
| `MAGENTA` | 255 | 0 | 255 |
| `YELLOW` | 255 | 255 | 0 |

### Whites

| Name | R | G | B |
|---|---|---|---|
| `WHITE` | 255 | 255 | 255 |
| `WARM_WHITE` | 255 | 199 | 142 |
| `COOL_WHITE` | 245 | 254 | 255 |

### Pinks

| Name | R | G | B |
|---|---|---|---|
| `PINK` | 255 | 192 | 203 |
| `HOT_PINK` | 255 | 105 | 180 |
| `CORAL` | 255 | 127 | 80 |
| `SALMON` | 250 | 128 | 114 |

### Oranges / Ambers

| Name | R | G | B |
|---|---|---|---|
| `AMBER` | 255 | 191 | 0 |
| `ORANGE` | 255 | 90 | 0 |
| `GOLD` | 255 | 215 | 0 |
| `FIRE` | 255 | 40 | 0 |

### Purples

| Name | R | G | B |
|---|---|---|---|
| `LAVENDER` | 230 | 230 | 250 |
| `MAUVE` | 224 | 176 | 255 |
| `INDIGO` | 75 | 0 | 130 |
| `UV` | 75 | 0 | 130 |

`UV` also sets `uv` to 255, so UV-capable fixtures light their UV LED.

### Blues

| Name | R | G | B |
|---|---|---|---|
| `CONGO_BLUE` | 0 | 0 | 80 |
| `TURQUOISE` | 64 | 224 | 208 |
| `LIGHT_BLUE` | 0 | 64 | 255 |

### Greens

| Name | R | G | B |
|---|---|---|---|
| `LIME` | 128 | 255 | 0 |

### Colour temperatures

| Name | R | G | B | Approx |
|---|---|---|---|---|
| `CANDLE` | 255 | 131 | 22 | 1750K |
| `TUNGSTEN` | 255 | 211 | 104 | 3200K |
| `HALOGEN` | 255 | 180 | 92 | 3000K |
| `DAYLIGHT` | 237 | 234 | 255 | 5600K |
| `OVERCAST` | 220 | 225 | 255 | 6500K |

### Utility

| Name | Description |
|---|---|
| `OFF` | All zeros |
| `FULL` | Every additive channel 255 (r, g, b, w, a, uv, lime, ww, cw) |
