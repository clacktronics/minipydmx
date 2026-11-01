"""A tiny emulator for the subset of RP2040 PIO used by transport_pio.PROGRAM.

It runs the real program text against a looping DMA byte buffer and records
the pin level every cycle (1 cycle = 1 us at the 1 MHz state machine clock),
so the tests can check the actual DMX waveform.
"""

import re


def assemble(text):
    """Return (instructions, labels, wrap_target, wrap)."""
    instrs, labels = [], {}
    wrap_target, wrap = 0, None
    for raw in text.splitlines():
        line = raw.split(";")[0].strip()
        if not line or line.startswith(".program"):
            continue
        if line == ".wrap_target":
            wrap_target = len(instrs)
            continue
        if line == ".wrap":
            wrap = len(instrs) - 1
            continue
        if line.startswith("."):
            raise ValueError("unsupported directive: " + line)
        if line.endswith(":"):
            labels[line[:-1]] = len(instrs)
            continue
        delay = 0
        m = re.search(r"\[(\d+)\]$", line)
        if m:
            delay = int(m.group(1))
            line = line[:m.start()].strip()
        op, _, rest = line.partition(" ")
        if op == "jmp":
            args = rest.split()
        else:
            args = [a.strip() for a in rest.split(",")] if rest else []
        instrs.append((op, args, delay))
    if wrap is None:
        wrap = len(instrs) - 1
    if len(instrs) > 32:
        raise ValueError("program has {} instructions; PIO allows 32".format(len(instrs)))
    return instrs, labels, wrap_target, wrap


def run(text, buf, cycles, pin=1):
    """Run the program for ``cycles`` cycles; return a list of pin levels."""
    instrs, labels, wrap_target, wrap = assemble(text)
    pc = 0
    x = y = isr = osr = 0
    feed = 0
    trace = []

    def fifo():
        nonlocal feed
        v = buf[feed % len(buf)]
        feed += 1
        return v

    while len(trace) < cycles:
        op, args, delay = instrs[pc]
        nxt = wrap_target if pc == wrap else pc + 1
        if op == "mov":
            dst, src = args
            val = {"null": 0, "isr": isr, "osr": osr, "x": x, "y": y}[src]
            if dst == "isr":
                isr = val
            elif dst == "x":
                x = val
            elif dst == "y":
                y = val
            else:
                raise ValueError(dst)
        elif op == "pull":
            assert args == ["block"]
            osr = fifo()  # DMA never underruns in the sim
        elif op == "in":
            src, n = args[0], int(args[1])
            assert src == "osr"
            isr = ((isr << n) | (osr & ((1 << n) - 1))) & 0xFFFFFFFF
        elif op == "out":
            dst, n = args[0], int(args[1])
            val = osr & ((1 << n) - 1)
            osr >>= n  # out_shift_right=True
            if dst == "pins":
                pin = val & 1
            else:
                raise ValueError(dst)
        elif op == "set":
            dst, val = args[0], int(args[1])
            if dst == "pins":
                pin = val & 1
            elif dst == "x":
                x = val
            elif dst == "y":
                y = val
            else:
                raise ValueError(dst)
        elif op == "jmp":
            cond, target = (args[0], args[1]) if len(args) == 2 else (None, args[0])
            if cond == "x--":
                taken = x != 0
                x = (x - 1) & 0xFFFFFFFF
            elif cond == "y--":
                taken = y != 0
                y = (y - 1) & 0xFFFFFFFF
            elif cond is None:
                taken = True
            else:
                raise ValueError(cond)
            if taken:
                nxt = labels[target]
        else:
            raise ValueError("unsupported op: " + op)
        trace.extend([pin] * (1 + delay))
        pc = nxt
    return trace[:cycles]


def decode(trace, bit_us=4):
    """Decode a DMX pin trace into frames.

    Returns a list of dicts: {"break": us, "mab": us, "slots": [...],
    "start": index of the break}. Only complete frames are returned.
    """
    frames = []
    i, n = 0, len(trace)
    while i < n:
        # find a low run of >= 88 us (break)
        while i < n and trace[i] == 1:
            i += 1
        j = i
        while j < n and trace[j] == 0:
            j += 1
        if j >= n:
            break
        low = j - i
        if low < 88:
            i = j
            continue
        frame = {"start": i, "break": low, "slots": []}
        k = j
        while k < n and trace[k] == 1:
            k += 1
        frame["mab"] = k - j
        # decode UART bytes until the next break
        while k < n:
            # trace[k] is the falling edge of a start bit (or the next break)
            end = k
            while end < n and trace[end] == 0:
                end += 1
            if end - k >= 88 or end >= n:
                break
            if k + 11 * bit_us >= n:
                break
            assert trace[k + bit_us // 2] == 0, "bad start bit"
            byte = 0
            for b in range(8):
                byte |= trace[k + bit_us * (1 + b) + bit_us // 2] << b
            for s in (9, 10):
                assert trace[k + bit_us * s + bit_us // 2] == 1, "bad stop bit"
            frame["slots"].append(byte)
            k += 11 * bit_us
            while k < n and trace[k] == 1:
                k += 1
        else:
            break
        frames.append(frame)
        i = k
    return frames
