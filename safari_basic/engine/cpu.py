# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""The 6502, for the machine code that BASIC programs carry in strings and DATA lines.

All documented instructions, with decimal mode. ``Bus`` is how it sees the computer. Calls to
the operating system are not run but handed to ``Bus.system``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

__all__ = ["CLOCK", "CPU", "MODES", "Bus"]

CLOCK = 1_789_773  # steps of the clock in a second
_HOME = 0xFFF0  # the address that a routine returns to when it is done
_N, _V, _B, _D, _I, _Z, _C = 128, 64, 16, 8, 4, 2, 1


class Bus(Protocol):
    def peek(self, at: int) -> int: ...

    def poke(self, at: int, value: int) -> None: ...

    def system(self, at: int, cpu: CPU) -> bool:
        """An operating system routine was called. True if it is one we have."""


# Each letter pair is a way to find the value: a accumulator, # immediate, z zero page,
# zx and zy with an index, m memory, mx and my with an index, ix (zp,X), iy (zp),Y.
MODES = {
    "ADC": "69# 65z 75zx 6Dm 7Dmx 79my 61ix 71iy",
    "AND": "29# 25z 35zx 2Dm 3Dmx 39my 21ix 31iy",
    "ASL": "0Aa 06z 16zx 0Em 1Emx",
    "BIT": "24z 2Cm",
    "CMP": "C9# C5z D5zx CDm DDmx D9my C1ix D1iy",
    "CPX": "E0# E4z ECm",
    "CPY": "C0# C4z CCm",
    "DEC": "C6z D6zx CEm DEmx",
    "EOR": "49# 45z 55zx 4Dm 5Dmx 59my 41ix 51iy",
    "INC": "E6z F6zx EEm FEmx",
    "LDA": "A9# A5z B5zx ADm BDmx B9my A1ix B1iy",
    "LDX": "A2# A6z B6zy AEm BEmy",
    "LDY": "A0# A4z B4zx ACm BCmx",
    "LSR": "4Aa 46z 56zx 4Em 5Emx",
    "ORA": "09# 05z 15zx 0Dm 1Dmx 19my 01ix 11iy",
    "ROL": "2Aa 26z 36zx 2Em 3Emx",
    "ROR": "6Aa 66z 76zx 6Em 7Emx",
    "SBC": "E9# E5z F5zx EDm FDmx F9my E1ix F1iy",
    "STA": "85z 95zx 8Dm 9Dmx 99my 81ix 91iy",
    "STX": "86z 96zy 8Em",
    "STY": "84z 94zx 8Cm",
}
_BRANCHES = {
    0x10: (_N, 0), 0x30: (_N, _N), 0x50: (_V, 0), 0x70: (_V, _V),
    0x90: (_C, 0), 0xB0: (_C, _C), 0xD0: (_Z, 0), 0xF0: (_Z, _Z),
}  # fmt: skip
_FLAGS = {
    0x18: (_C, 0), 0x38: (_C, _C), 0x58: (_I, 0), 0x78: (_I, _I),
    0xB8: (_V, 0), 0xD8: (_D, 0), 0xF8: (_D, _D),
}  # fmt: skip
_CYCLES = {
    "a": 2,
    "#": 2,
    "z": 3,
    "zx": 4,
    "zy": 4,
    "m": 4,
    "mx": 4,
    "my": 4,
    "ix": 6,
    "iy": 5,
}
_CHANGES = {"ASL", "LSR", "ROL", "ROR", "INC", "DEC"}


class CPU:
    def __init__(self, bus: Bus) -> None:
        self.bus = bus
        self.a = self.x = self.y = 0
        self.s = 0xFF
        self.p = 32
        self.pc = 0
        self.cycles = 0
        self._table: dict[int, Callable[[], None]] = {}
        for name, ways in MODES.items():
            for way in ways.split():
                self._table[int(way[:2], 16)] = self._made(name, way[2:])
        for code, (flag, wanted) in _BRANCHES.items():
            self._table[code] = self._branch(flag, wanted)
        for code, (flag, value) in _FLAGS.items():
            self._table[code] = self._flag(flag, value)
        self._table |= {
            0xAA: lambda: self._move("x", self.a),
            0xA8: lambda: self._move("y", self.a),
            0x8A: lambda: self._move("a", self.x),
            0x98: lambda: self._move("a", self.y),
            0xBA: lambda: self._move("x", self.s),
            0x9A: self._txs,
            0xE8: lambda: self._move("x", self.x + 1 & 255),
            0xCA: lambda: self._move("x", self.x - 1 & 255),
            0xC8: lambda: self._move("y", self.y + 1 & 255),
            0x88: lambda: self._move("y", self.y - 1 & 255),
            0xEA: self._nop,
            0x48: lambda: self._push(self.a, 3),
            0x08: lambda: self._push(self.p | _B | 32, 3),
            0x68: lambda: self._move("a", self._pull(), 4),
            0x28: self._plp,
            0x20: self._jsr,
            0x60: self._rts,
            0x40: self._rti,
            0x4C: self._jmp,
            0x6C: self._jmp_through,
        }

    # -- running ---------------------------------------------------------

    def call(self, at: int, most: int, given: bytes = b"") -> bool:
        """Run a routine until it returns. False if it did not within ``most`` cycles.

        ``given`` is on the stack when it starts, the first byte on top.
        """
        self._push(_HOME - 1 >> 8)
        self._push(_HOME - 1 & 255)
        for value in reversed(given):
            self._push(value)
        self.pc = at
        until = self.cycles + most
        table, bus = self._table, self.bus
        while self.pc != _HOME:
            if self.cycles > until:
                return False
            if self.pc >= 0xD800 and bus.system(self.pc, self):
                self._rts()
                continue
            code = bus.peek(self.pc)
            self.pc = self.pc + 1 & 0xFFFF
            step = table.get(code)
            if step is None:
                raise ValueError(
                    f"no such instruction: {code:02X} at {self.pc - 1:04X}"
                )
            step()
        return True

    # -- finding values --------------------------------------------------

    def _byte(self) -> int:
        value = self.bus.peek(self.pc)
        self.pc = self.pc + 1 & 0xFFFF
        return value

    def _word(self) -> int:
        return self._byte() | self._byte() << 8

    def _pair(self, at: int) -> int:
        """Two bytes in the first page, which goes round."""
        return self.bus.peek(at & 255) | self.bus.peek(at + 1 & 255) << 8

    def _finder(self, way: str) -> Callable[[], int]:
        return {
            "z": self._byte,
            "zx": lambda: self._byte() + self.x & 255,
            "zy": lambda: self._byte() + self.y & 255,
            "m": self._word,
            "mx": lambda: self._word() + self.x & 0xFFFF,
            "my": lambda: self._word() + self.y & 0xFFFF,
            "ix": lambda: self._pair(self._byte() + self.x),
            "iy": lambda: self._pair(self._byte()) + self.y & 0xFFFF,
        }[way]

    def _made(self, name: str, way: str) -> Callable[[], None]:
        """The function that does one instruction in one of its forms."""
        cost, bus = _CYCLES[way], self.bus
        act: Callable[[int], int | None] = getattr(self, f"_{name.lower()}")
        if way == "a":

            def on_a() -> None:
                self.cycles += cost
                self.a = act(self.a) or 0

            return on_a
        if way == "#":

            def with_value() -> None:
                self.cycles += cost
                act(self._byte())

            return with_value
        find = self._finder(way)
        if name.startswith("ST"):
            which = name[2].lower()

            def store() -> None:
                self.cycles += cost
                bus.poke(find(), getattr(self, which))

            return store
        if name in _CHANGES:

            def change() -> None:
                self.cycles += cost + 2
                at = find()
                bus.poke(at, act(bus.peek(at)) or 0)

            return change

        def use() -> None:
            self.cycles += cost
            act(bus.peek(find()))

        return use

    # -- flags and small moves -------------------------------------------

    def _nz(self, value: int) -> int:
        self.p = self.p & ~(_N | _Z) | value & _N | (0 if value else _Z)
        return value

    def _set(self, flag: int, on: object) -> None:
        self.p = self.p | flag if on else self.p & ~flag

    def _move(self, to: str, value: int, cost: int = 2) -> None:
        self.cycles += cost
        setattr(self, to, self._nz(value))

    def _txs(self) -> None:
        self.cycles += 2
        self.s = self.x

    def _nop(self) -> None:
        self.cycles += 2

    def _flag(self, flag: int, value: int) -> Callable[[], None]:
        def act() -> None:
            self.cycles += 2
            self.p = self.p & ~flag | value

        return act

    def _branch(self, flag: int, wanted: int) -> Callable[[], None]:
        def act() -> None:
            self.cycles += 2
            far = self._byte()
            if self.p & flag == wanted:
                self.cycles += 1
                self.pc = self.pc + (far - 256 if far > 127 else far) & 0xFFFF

        return act

    def _push(self, value: int, cost: int = 0) -> None:
        self.cycles += cost
        self.bus.poke(256 + self.s, value)
        self.s = self.s - 1 & 255

    def _pull(self) -> int:
        self.s = self.s + 1 & 255
        return self.bus.peek(256 + self.s)

    def _plp(self) -> None:
        self.cycles += 4
        self.p = self._pull() & ~_B | 32

    # -- jumps -----------------------------------------------------------

    def _jsr(self) -> None:
        self.cycles += 6
        to = self._word()
        back = self.pc - 1 & 0xFFFF
        self._push(back >> 8)
        self._push(back & 255)
        self.pc = to

    def _rts(self) -> None:
        self.cycles += 6
        self.pc = (self._pull() | self._pull() << 8) + 1 & 0xFFFF

    def _rti(self) -> None:
        self.cycles += 6
        self.p = self._pull() & ~_B | 32
        self.pc = self._pull() | self._pull() << 8

    def _jmp(self) -> None:
        self.cycles += 3
        self.pc = self._word()

    def _jmp_through(self) -> None:
        """With the famous fault: the address cannot cross a page."""
        self.cycles += 5
        at = self._word()
        high = at & 0xFF00 | at + 1 & 255
        self.pc = self.bus.peek(at) | self.bus.peek(high) << 8

    # -- arithmetic ------------------------------------------------------

    def _lda(self, value: int) -> None:
        self.a = self._nz(value)

    def _ldx(self, value: int) -> None:
        self.x = self._nz(value)

    def _ldy(self, value: int) -> None:
        self.y = self._nz(value)

    def _sta(self, value: int) -> None: ...

    def _stx(self, value: int) -> None: ...

    def _sty(self, value: int) -> None: ...

    def _and(self, value: int) -> None:
        self.a = self._nz(self.a & value)

    def _ora(self, value: int) -> None:
        self.a = self._nz(self.a | value)

    def _eor(self, value: int) -> None:
        self.a = self._nz(self.a ^ value)

    def _bit(self, value: int) -> None:
        self.p = self.p & ~(_N | _V | _Z) | value & (_N | _V)
        self._set(_Z, not self.a & value)

    def _compare(self, have: int, value: int) -> None:
        self._set(_C, have >= value)
        self._nz(have - value & 255)

    def _cmp(self, value: int) -> None:
        self._compare(self.a, value)

    def _cpx(self, value: int) -> None:
        self._compare(self.x, value)

    def _cpy(self, value: int) -> None:
        self._compare(self.y, value)

    def _inc(self, value: int) -> int:
        return self._nz(value + 1 & 255)

    def _dec(self, value: int) -> int:
        return self._nz(value - 1 & 255)

    def _asl(self, value: int) -> int:
        self._set(_C, value & 128)
        return self._nz(value << 1 & 255)

    def _lsr(self, value: int) -> int:
        self._set(_C, value & 1)
        return self._nz(value >> 1)

    def _rol(self, value: int) -> int:
        carried = self.p & _C
        self._set(_C, value & 128)
        return self._nz(value << 1 & 255 | carried)

    def _ror(self, value: int) -> int:
        carried = self.p & _C
        self._set(_C, value & 1)
        return self._nz(value >> 1 | carried << 7)

    def _adc(self, value: int) -> None:
        carried = self.p & _C
        total = self.a + value + carried
        self._nz(total & 255)
        if self.p & _D:
            # The sign and overflow come from a sum that is only half corrected. Really.
            low = (self.a & 15) + (value & 15) + carried
            low = low if low < 10 else (low + 6 & 15) + 16
            total = (self.a & 240) + (value & 240) + low
            self._set(_N, total & 128)
        self._set(_V, ~(self.a ^ value) & (self.a ^ total) & 128)
        if self.p & _D and total >= 0xA0:
            total += 0x60
        self._set(_C, total > 255)
        self.a = total & 255

    def _sbc(self, value: int) -> None:
        borrow = 1 - (self.p & _C)
        total = self.a - value - borrow
        self._nz(total & 255)
        self._set(_V, (self.a ^ value) & (self.a ^ total) & 128)
        self._set(_C, total >= 0)
        if self.p & _D:
            low = (self.a & 15) - (value & 15) - borrow
            high = (self.a >> 4) - (value >> 4) - (low < 0)
            total = (high % 10) << 4 | low % 10
        self.a = total & 255
