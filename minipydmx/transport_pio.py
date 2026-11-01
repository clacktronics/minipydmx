"""PIO + DMA DMX512 transport for CircuitPython on RP2040 / RP2350.

A PIO state machine generates the complete DMX waveform (idle, break, MAB and
8N2 slots at 250 kbaud) while DMA continuously loops over the universe buffer.
Channel changes are picked up on the next frame with no CPU involvement and
no ``poll()`` call.

Requires CircuitPython's ``rp2pio`` module and the ``adafruit_pioasm`` library.
"""

from .transport import Transport

try:
    import rp2pio
    import adafruit_pioasm
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

# The state machine runs at 1 MHz, so 1 cycle = 1 us and 1 DMX bit = 4 cycles.
#
# The DMA loop feeds one byte per FIFO word (8-bit transfers; the byte lands in
# the low bits of the word). Each loop pass over the buffer is one frame:
#
#   byte 0-1: idle time before the break, in 4 us units (big-endian)
#   byte 2-3: number of slots - 1, including the start code (big-endian)
#   byte 4+:  start code, then channel data
#
# The break (194 us) and MAB (~23 us) are fixed in the program. Each slot is
# start bit (4 us) + 8 data bits LSB first (32 us) + stop/mark (10 us) = 46 us.
# If DMA ever falls behind, ``pull block`` stalls with the line HIGH (mark),
# which is always legal DMX.
PROGRAM = """
.program dmx_tx
.wrap_target
    mov isr, null
    pull block
    in osr, 8
    pull block
    in osr, 8
    mov x, isr              ; x = idle count (4 us units)
idle:
    jmp x-- idle [3]        ; line is already HIGH (mark before break)
    set pins, 0             ; BREAK
    set x, 31
brk:
    jmp x-- brk [5]         ; 32 x 6 us
    set pins, 1 [15]        ; MAB
    mov isr, null
    pull block
    in osr, 8
    pull block
    in osr, 8
    mov y, isr              ; y = slots - 1
slot:
    pull block
    set pins, 0 [2]         ; start bit (4 us including the next instruction)
    set x, 7
bit:
    out pins, 1 [2]         ; data bit, LSB first (4 us per bit with the jmp)
    jmp x-- bit
    set pins, 1 [7]         ; two stop bits (+2 us mark after slot)
    jmp y-- slot
.wrap
"""

HEADER_BYTES = 4

# Fixed timing of the program above, in microseconds.
BREAK_US = 194
SLOT_US = 46
_FIXED_US = 6 + 4 + BREAK_US + 22   # header read + min idle + break + MAB
_IDLE_MAX = 0xFFFF


def frame_time_us(slots, idle_count=0):
    """Wire time of one frame produced by the program, in microseconds."""
    return _FIXED_US + 4 * idle_count + SLOT_US * slots


def idle_count_for(slots, rate):
    """Idle count (4 us units) that makes frames repeat at ``rate`` Hz.

    Clamped to the program's 16-bit counter, so very low rates are limited
    to roughly 1 frame every 262 ms (~4 Hz) plus the frame itself.
    """
    spare = 1000000 / rate - frame_time_us(slots)
    if spare <= 0:
        return 0
    return min(int(spare // 4), _IDLE_MAX)


def write_header(buf, slots, rate):
    """Write the frame header for ``slots`` slots at ``rate`` Hz into ``buf``."""
    idle = idle_count_for(slots, rate)
    n = slots - 1
    buf[0] = idle >> 8
    buf[1] = idle & 0xFF
    buf[2] = n >> 8
    buf[3] = n & 0xFF


class PIOTransport(Transport):
    """DMX512 transport using an RP2040/RP2350 PIO state machine and DMA.

    Args:
        port: The ``board`` pin connected to the RS-485 transceiver's DI input.
    """

    HEADER_BYTES = HEADER_BYTES
    background = True
    uses_pio = True

    def __init__(self, port):
        if not AVAILABLE:
            raise RuntimeError(
                "PIO transport needs CircuitPython on RP2040/RP2350 with the "
                "adafruit_pioasm library installed"
            )
        self._pin = port
        self._sm = None
        self._buf = None
        self._slots = 0
        self._program = None

    def start(self, buf, slots, rate):
        self.stop()
        self._buf = buf
        self._slots = slots
        write_header(buf, slots, rate)

        if self._program is None:
            self._program = adafruit_pioasm.Program(PROGRAM)

        self._sm = rp2pio.StateMachine(
            self._program.assembled,
            frequency=1000000,
            first_out_pin=self._pin,
            out_pin_count=1,
            initial_out_pin_state=1,
            initial_out_pin_direction=1,
            first_set_pin=self._pin,
            set_pin_count=1,
            initial_set_pin_state=1,
            initial_set_pin_direction=1,
            auto_pull=False,
            out_shift_right=True,
            auto_push=False,
            in_shift_right=False,
            **self._program.pio_kwargs
        )
        self._sm.background_write(loop=memoryview(buf)[:HEADER_BYTES + slots])

    def reconfigure(self, slots, rate):
        if self._sm is not None and slots == self._slots:
            # Only the idle time changes; the state machine reads it fresh at
            # the start of every frame, so no restart is needed.
            write_header(self._buf, slots, rate)
        else:
            self.start(self._buf, slots, rate)

    def stop(self):
        if self._sm is not None:
            self._sm.deinit()
            self._sm = None

    def deinit(self):
        self.stop()
