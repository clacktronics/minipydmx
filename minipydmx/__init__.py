"""minipydmx - DMX512 library for CircuitPython and MicroPython."""

from .universe import Universe

_universes = []


def newuniverse(port=None, type="uart", universe_length=512, rate=30):
    """Create a new DMX universe.

    Args:
        port: The hardware port/pin for DMX output. Required for uart/pio types.
        type: Transport type - "uart", "pio", "artnet", "sacn", or "rdm".
        universe_length: Number of DMX channels (1-512). Defaults to 512.
        rate: Target refresh rate in Hz. Defaults to 30.

    Returns:
        A Universe instance that immediately begins transmitting.
    """
    if type not in ("uart", "pio", "artnet", "sacn", "rdm"):
        raise ValueError("type must be 'uart', 'pio', 'artnet', 'sacn', or 'rdm'")

    if not 1 <= universe_length <= 512:
        raise ValueError("universe_length must be between 1 and 512")

    if type in ("uart", "pio") and port is None:
        raise ValueError("port is required for uart and pio transports")

    transport = _create_transport(type, port)
    universe = Universe(transport, universe_length, rate)
    _universes.append(universe)
    universe.start()
    return universe


def _create_transport(type, port):
    """Create the appropriate transport backend."""
    if type == "uart":
        from .transport_uart import UARTTransport
        return UARTTransport(port)
    elif type == "pio":
        from .transport_pio import PIOTransport
        return PIOTransport(port)
    elif type == "artnet":
        from .transport_artnet import ArtNetTransport
        return ArtNetTransport(port)
    elif type == "sacn":
        from .transport_sacn import SACNTransport
        return SACNTransport(port)
    elif type == "rdm":
        from .transport_rdm import RDMTransport
        return RDMTransport(port)
