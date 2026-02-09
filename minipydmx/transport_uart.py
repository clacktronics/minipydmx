"""UART-based DMX512 transport.

Works on both CircuitPython and MicroPython.

On CircuitPython with an RP2040/RP2350 board, PIO is used automatically
for true background DMA-driven transmission — no polling needed.
On CircuitPython without PIO, falls back to busio.UART with manual polling.
On MicroPython, a machine.Timer provides background sending.
"""

import sys
import time

from .transport import Transport

_IS_MICROPYTHON = sys.implementation.name == "micropython"

# Detect CircuitPython PIO support (RP2040 / RP2350)
_HAS_PIO = False
if not _IS_MICROPYTHON:
    try:
        import rp2pio
        import adafruit_pioasm
        _HAS_PIO = True
    except ImportError:
        pass

# PIO program for DMX512 TX — handles break, MAB, and UART framing entirely
# in hardware. Runs at 1 MHz (1 cycle = 1 us). Each UART bit = 4 cycles.
#
# The program expects a stream of 32-bit words from the FIFO:
#   Word 0: [31:16] = break duration (us), [15:0] = MAB duration (us)
#   Word 1: [31:16] = unused, [15:0] = number of data slots - 1
#   Words 2+: [7:0] = slot data byte (start code then channels)
#
# After all slots are sent, the SM stalls on the final pull, holding
# the line idle (HIGH). Writing new frame data restarts transmission.
_DMX_PIO_PROGRAM = """
.program dmx_uart_tx
.side_set 1

; --- Read timing config from FIFO ---
    pull block          side 1      ; Get word 0: break/MAB durations
    out x, 16           side 1      ; x = MAB duration (lower 16 bits)
    mov y, x            side 1      ; y = MAB duration (save for later)
    out x, 16           side 1      ; x = break duration (upper 16 bits)

; --- BREAK: drive low ---
break_loop:
    jmp x-- break_loop  side 0      ; Count down break duration

; --- MAB: drive high ---
    mov x, y            side 1      ; Restore MAB duration
mab_loop:
    jmp x-- mab_loop    side 1      ; Count down MAB duration

; --- Read slot count ---
    pull block          side 1      ; Get word 1: slot count
    out y, 16           side 1      ; y = number of slots - 1

; --- UART data loop: 8N2 at 250kbaud ---
.wrap_target
data_byte:
    pull block          side 1      ; Get data byte (stalls HIGH = idle)
    nop                 side 0 [3]  ; Start bit: LOW for 4 us
    set x, 7            side 0      ; 8 data bits
bit_loop:
    out pins, 1         side 0 [2]  ; Output 1 bit, hold for 3 cycles
    jmp x-- bit_loop    side 0      ; Loop (4 cycles per bit total)
    nop                 side 1 [7]  ; Stop bit 1 + stop bit 2 (8 us HIGH)
    jmp y-- data_byte   side 1      ; Next slot
.wrap
"""


class UARTTransport(Transport):
    """DMX512 transport using UART with RS-485 transceiver.

    Automatically uses PIO on CircuitPython RP2040/RP2350 boards for
    background DMA transmission. Falls back to software UART otherwise.
    """

    def __init__(self, port):
        self._port = port
        self._uart = None
        self._data = None
        self._rate = 30
        self._running = False
        self._timer = None
        self._sm = None           # PIO state machine (CircuitPython RP2)
        self._pio_buf = None      # Pre-allocated PIO frame buffer
        self._use_pio = False

        if _IS_MICROPYTHON:
            self._tx_pin_id, self._uart_id = self._resolve_mp_pin(port)
        else:
            self._tx_pin = port
            self._use_pio = _HAS_PIO

    # ----------------------------------------------------------------
    # Transport interface
    # ----------------------------------------------------------------

    def start(self, data, rate):
        self._data = data
        self._rate = rate
        self._running = True

        if self._use_pio:
            self._start_pio()
        elif _IS_MICROPYTHON:
            self._start_timer()
        # CircuitPython without PIO: user must call poll()

    def stop(self):
        self._running = False
        if self._sm is not None:
            self._sm.stop()
            self._sm.deinit()
            self._sm = None
        if self._timer is not None:
            self._timer.deinit()
            self._timer = None
        if self._uart is not None:
            self._uart.deinit()
            self._uart = None

    def send_frame(self, data):
        """Send one complete DMX512 frame.

        On PIO, this rebuilds the DMA buffer and restarts background_write.
        On UART, this sends break + MAB + data synchronously.
        """
        if self._use_pio:
            self._send_frame_pio(data)
        elif _IS_MICROPYTHON:
            self._send_frame_mp(data)
        else:
            self._send_frame_cp(data)

    def deinit(self):
        self.stop()

    # ----------------------------------------------------------------
    # CircuitPython PIO implementation (RP2040 / RP2350)
    # ----------------------------------------------------------------

    def _start_pio(self):
        """Set up PIO state machine and begin background DMA transmission."""
        import array

        program = adafruit_pioasm.Program(_DMX_PIO_PROGRAM)

        self._sm = rp2pio.StateMachine(
            program.assembled,
            frequency=1_000_000,
            first_out_pin=self._tx_pin,
            out_pin_count=1,
            initial_out_pin_state=1,
            initial_out_pin_direction=1,
            first_sideset_pin=self._tx_pin,
            auto_pull=False,
            pull_threshold=32,
            out_shift_right=True,
            **program.pio_kwargs,
        )

        self._build_pio_buffer(self._data)
        self._sm.background_write(loop=self._pio_buf)

    def _build_pio_buffer(self, data):
        """Build the PIO frame buffer from channel data.

        Layout (32-bit words):
            [0]: break_us (upper 16) | mab_us (lower 16)
            [1]: slot_count - 1 (lower 16)
            [2+]: one word per slot (byte value in lower 8 bits)
        """
        import array

        num_slots = len(data)  # includes start code at data[0]
        # break=176us, MAB=16us
        break_us = 176
        mab_us = 16

        buf = array.array("I", [0] * (2 + num_slots))
        buf[0] = (break_us << 16) | mab_us
        buf[1] = num_slots - 1
        for i in range(num_slots):
            buf[2 + i] = data[i]

        self._pio_buf = buf

    def _send_frame_pio(self, data):
        """Update the PIO buffer with current channel data and restart DMA."""
        # Update slot data in-place (skip the 2 header words)
        for i in range(len(data)):
            self._pio_buf[2 + i] = data[i]

        # Restart background write with updated data
        self._sm.background_write(loop=self._pio_buf)

    # ----------------------------------------------------------------
    # MicroPython implementation
    # ----------------------------------------------------------------

    def _resolve_mp_pin(self, port):
        """Determine the pin number and UART id from the port argument.

        port can be:
            - an int (pin number) — UART id guessed from RP2040 mapping
            - a machine.Pin object
            - a tuple (uart_id, pin_number)
        """
        from machine import Pin

        if isinstance(port, tuple):
            return port[1], port[0]
        if isinstance(port, int):
            pin_num = port
        elif isinstance(port, Pin):
            pin_str = str(port)
            pin_num = int("".join(
                c for c in pin_str.split("(")[1].split(",")[0] if c.isdigit()
            ))
        else:
            raise ValueError(
                "port must be an int, machine.Pin, or (uart_id, pin_num) tuple"
            )

        # RP2040 UART pin mapping
        if sys.platform == "rp2":
            if pin_num in (0, 12, 16):
                return pin_num, 0
            elif pin_num in (4, 8):
                return pin_num, 1
            else:
                raise ValueError(
                    "pin {} is not a valid UART TX pin on RP2040".format(pin_num)
                )
        else:
            raise ValueError(
                "on this platform, pass port as (uart_id, pin_number) tuple"
            )

    def _send_frame_mp(self, data):
        """Send a DMX frame using MicroPython UART + GPIO break."""
        from machine import Pin, UART

        tx = Pin(self._tx_pin_id, Pin.OUT)
        tx.value(0)
        time.sleep_us(100)

        tx.value(1)
        time.sleep_us(12)

        self._uart = UART(
            self._uart_id,
            baudrate=250000,
            bits=8,
            parity=None,
            stop=2,
            tx=Pin(self._tx_pin_id),
        )

        self._uart.write(data)
        self._uart.flush()

    def _start_timer(self):
        """Start a periodic timer for background DMX sending."""
        from machine import Timer

        period_ms = 1000 // self._rate

        self._timer = Timer(-1)
        self._timer.init(
            period=period_ms,
            mode=Timer.PERIODIC,
            callback=self._timer_callback,
        )

    def _timer_callback(self, t):
        if self._running and self._data is not None:
            self._send_frame_mp(self._data)

    # ----------------------------------------------------------------
    # CircuitPython UART fallback (no PIO)
    # ----------------------------------------------------------------

    def _send_frame_cp(self, data):
        """Send a DMX frame using CircuitPython busio.UART + digitalio break."""
        import digitalio

        pin = self._tx_pin

        dio = digitalio.DigitalInOut(pin)
        dio.switch_to_output(value=False)

        deadline = time.monotonic_ns() + 100_000
        while time.monotonic_ns() < deadline:
            pass

        dio.value = True
        deadline = time.monotonic_ns() + 12_000
        while time.monotonic_ns() < deadline:
            pass

        dio.deinit()

        import busio
        self._uart = busio.UART(
            tx=pin,
            rx=None,
            baudrate=250000,
            bits=8,
            parity=None,
            stop=2,
            timeout=0,
        )

        self._uart.write(data)

        byte_count = len(data)
        tx_time_us = byte_count * 44
        deadline = time.monotonic_ns() + (tx_time_us * 1000) + 500_000
        while time.monotonic_ns() < deadline:
            pass

        self._uart.deinit()
        self._uart = None
