"""minipydmx - DMX512 library for CircuitPython and MicroPython."""

import sys

from .universe import Universe

__version__ = "0.2.0"

TYPES = ("uart", "pio", "artnet", "sacn", "rdm")
IMPLEMENTED_TYPES = ("uart", "pio")


def newuniverse(port=None, type="uart", universe_length=512, rate=30):
    """Create a new DMX universe and start transmitting.

    Args:
        port: The hardware port/pin for DMX output. Required for uart/pio.
        type: Transport type - "uart" or "pio". ("artnet", "sacn" and "rdm"
              are reserved for future versions and raise NotImplementedError.)
        universe_length: Number of DMX channels (1-512). Defaults to 512.
        rate: Target refresh rate in Hz. Defaults to 30.

    Returns:
        A Universe instance that is already transmitting.
    """
    kind = type
    if kind not in TYPES:
        raise ValueError("type must be one of: " + ", ".join(repr(t) for t in TYPES))
    if kind not in IMPLEMENTED_TYPES:
        raise NotImplementedError("the {!r} transport is not implemented yet".format(kind))
    if not 1 <= universe_length <= 512:
        raise ValueError("universe_length must be between 1 and 512")
    if port is None:
        raise ValueError("port is required for uart and pio transports")

    transport = _create_transport(kind, port)
    universe = Universe(transport, universe_length, rate)
    try:
        universe.start()
    except BaseException:
        transport.deinit()
        raise
    return universe


def _create_transport(kind, port):
    """Create the appropriate transport backend."""
    is_circuitpython = sys.implementation.name != "micropython"

    if kind == "pio":
        if not is_circuitpython:
            raise NotImplementedError(
                "the 'pio' transport needs CircuitPython; on MicroPython use 'uart'"
            )
        from .transport_pio import PIOTransport
        return PIOTransport(port)

    # "uart": prefer PIO + DMA on CircuitPython RP2040/RP2350 boards.
    if is_circuitpython:
        from . import transport_pio
        if transport_pio.AVAILABLE:
            return transport_pio.PIOTransport(port)

    from .transport_uart import UARTTransport
    return UARTTransport(port)
