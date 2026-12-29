# Copied from safari_framework by scripts/sync_safari_basic.py. Do not edit here.
"""The computer that runs BASIC: 64K of memory, variables, channels and a clock.

Nothing here waits. ``run(seconds)`` does as much as an Atari would have done in that time
and returns; ``state`` says whether the program goes on, waits for keys, or has ended.
"""

from __future__ import annotations

import fnmatch
import math
import random
import re
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from safari_basic.engine.assembler import AssemblyError, assemble
from safari_basic.engine.atascii import EOL, read_listing
from safari_basic.engine.blocks import (
    NOTHING,
    Structure,
    Trouble,
    is_modern,
    outline,
    resolve,
)
from safari_basic.engine.cpu import CLOCK, CPU
from safari_basic.engine.language import (
    ARITHMETIC_ERRORS,
    Line,
    Part,
    Statement,
    Text,
    compile_line,
)
from safari_basic.engine.modern import ModernParser, compile_modern
from safari_basic.engine.numbers import ZERO, BasicError, MixedTypes, to_int, trim
from safari_basic.engine.screen import Screen
from safari_basic.engine.tokens import is_saved, read_saved
from safari_basic.engine.values import FreeText, Scope, as_number, as_text

__all__ = ["Disk", "Machine", "MemoryDisk", "number_lines"]

VARIABLES, TOP = 0x2000, 0x8000  # where strings live
JIFFY = 1 / 60
DEEPEST = 500  # functions that have called each other and are not done
_NUMBERED = re.compile(r"\s*(\d+)\s?(.*)$", re.DOTALL)


class Waiting(Exception):
    """The statement needs keys that have not been pressed. It will be run again."""


class Disk(Protocol):
    """Where D: files are. Names are like ``SCORES.DAT``."""

    def read(self, name: str) -> bytes | None: ...

    def write(self, name: str, data: bytes) -> None: ...

    def delete(self, name: str) -> None: ...

    def names(self) -> list[str]: ...


class MemoryDisk:
    """A disk that is forgotten afterwards."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def read(self, name: str) -> bytes | None:
        return self.files.get(name)

    def write(self, name: str, data: bytes) -> None:
        self.files[name] = data

    def delete(self, name: str) -> None:
        self.files.pop(name, None)

    def names(self) -> list[str]:
        return sorted(self.files)


class TextVariable:
    """A string: a place in memory, a size that was asked for, and a length."""

    def __init__(self, memory: bytearray, address: int, size: int) -> None:
        self.memory = memory
        self.address = address
        self.size = size
        self.length = 0

    def read(self, first: int = 0, last: int = 0) -> str:
        """All of it, or from first to last, or from first on."""
        if not first:
            first, last = 1, self.length
        elif first > self.length or last > self.length:
            raise BasicError(5)
        start = self.address + first - 1
        end = self.address + (last or self.length)
        return self.memory[start:end].decode("latin-1")

    def write(self, first: int, last: int, text: str, whole: bool) -> None:
        """Put text at first. ``whole``: whatever came after it is cut off."""
        if first > self.size or last > self.size:
            raise BasicError(5)
        room = (last or self.size) - first + 1
        data = text[:room].encode("latin-1", "replace")
        start = self.address + first - 1
        self.memory[start : start + len(data)] = data
        self._grown(first, len(data), whole)

    def copy_within(
        self, first: int, last: int, source: int, size: int, whole: bool
    ) -> None:
        """Copy letter by letter, so A$(2)=A$ spreads the first one, as it did."""
        if first > self.size or last > self.size:
            raise BasicError(5)
        size = min(size, (last or self.size) - first + 1)
        to = self.address + first - 1
        for step in range(size):
            self.memory[to + step] = self.memory[source + step]
        self._grown(first, size, whole)

    def _grown(self, first: int, size: int, whole: bool) -> None:
        end = first - 1 + size
        self.length = end if whole else max(self.length, end) if size else self.length


class Array:
    """Numbers with one or two indexes, counted from 0."""

    def __init__(self, first: int, second: int | None) -> None:
        self.first, self.second = first, second
        self.values = [ZERO] * ((first + 1) * ((second or 0) + 1))

    def _place(self, first: int, second: int | None) -> int:
        if first > self.first or (second or 0) > (self.second or 0):
            raise BasicError(9)
        return first * ((self.second or 0) + 1) + (second or 0)

    def read(self, first: int, second: int | None) -> Decimal:
        return self.values[self._place(first, second)]

    def write(self, first: int, second: int | None, value: Decimal) -> None:
        self.values[self._place(first, second)] = value


@dataclass
class Loop:
    name: str
    end: Decimal
    step: Decimal
    back: int


@dataclass
class ItemLoop:
    """FOR EACH."""

    name: str
    items: list[Any]
    put: Callable[[Machine, Any], None]
    back: int
    at: int = 0


@dataclass
class Frame:
    """A function that was called: where to go back to, and what the caller had."""

    name: str
    back: int
    slot: int
    numbers: dict[str, Any]
    texts: dict[str, Any]
    arrays: dict[str, Any]
    stack: list[Loop | ItemLoop | int]
    temps: dict[int, Any]


@dataclass
class Channel:
    """An open file or device."""

    device: str
    mode: int = 12
    name: str = ""
    data: bytearray | None = None
    at: int = 0


class Machine:
    """One Atari, with BASIC."""

    angle: float
    parser: type[ModernParser] = ModernParser
    always_modern = False
    """Whether programs need no OPTION MODERN. For hosts that never knew the old rules."""

    def __init__(
        self, disk: Disk | None = None, shape: Callable[[str], bytes] | None = None
    ) -> None:
        self.memory = bytearray(65536)
        self.disk = disk or MemoryDisk()
        self.printed: list[str] = []
        """What went to the printer."""
        self.lines: dict[int, Line] = {}
        self.saved: list[str] = []
        """The program as it was last loaded or saved, to tell whether it has changed."""
        self.code: list[Statement] = []
        self.owners: list[int] = []
        """The line number of each statement."""
        self.starts: dict[int, int] = {}
        self.ends: list[int] = []
        """For each statement, where the next line begins."""
        self.state = "ready"
        """ready, run, line (waits for a line), key (waits for a key), or left."""
        self.clock = 0.0
        self.angle = 1.0
        self.clock_in_code = -1
        self._frame = 0
        self.cpu = CPU(self)
        self.fast = False
        self.voices: list[tuple[int, int, int]] = [(0, 0, 0)] * 4
        """(pitch, distortion, volume) of each."""
        self.keys: deque[int] = deque(maxlen=64)
        self.typed: list[str] = []
        self.entry = ""
        """The line being typed."""
        self._ahead: list[int] = []
        self.prompted = False
        self.greeted = False
        self._clock_from = 0.0
        self._changed = True
        self.outline = NOTHING
        """What the program is made of, if it is a modern one."""
        self.structure = Structure()
        self.trouble: list[Trouble] = []
        """What must be put right before a modern program can run."""
        self.codes: dict[str, int] = {}
        """Where in memory the ASM blocks are."""
        self.frames: list[Frame] = []
        self.temps: dict[int, Any] = {}
        """Results of functions that the current statement called."""
        self.error: BasicError | None = None
        self.stopped_line = 0
        """Where the last error was, for the editor."""
        self.watch: Callable[[int], None] | None = None
        """Called before each statement, for a trace or a time limit."""
        self._pause: float | None = None
        self._direct_depth = 0
        self.message = ""
        self.running_program = False
        self.screen = Screen(self.memory, shape)
        self._constants_at = 0
        self.clear_variables()
        self.channels: dict[int, Channel] = {0: Channel("E")}
        self.pc = 0
        self.trap: int | None = None
        self._stopped_at: int | None = None
        self._power_on()

    def _power_on(self) -> None:
        memory = self.memory
        memory[106] = 160
        memory[82], memory[83] = 2, 39
        memory[201] = 10
        memory[764] = 255
        memory[53279] = 7
        for at in range(632, 636):
            memory[at] = 15
        for at in range(644, 648):
            memory[at] = 1
        for at in range(624, 632):
            memory[at] = 228
        for at in range(636, 644):
            memory[at] = 1
        self.graphics(0)

    # -- memory ----------------------------------------------------------

    def peek(self, at: int) -> int:
        if 18 <= at <= 20:
            ticks = int((self._now() - self._clock_from) / JIFFY)
            return ticks >> 8 * (20 - at) & 255
        if at == 53770:  # the sound chip's noise
            return random.randrange(256)
        if at == 54283:  # the line the beam is on, halved
            return int(self._now() * 60 * 131) % 131
        return self.memory[at]

    def _now(self) -> float:
        """The time, also in the middle of machine code."""
        if self.clock_in_code < 0:
            return self.clock
        return self.clock + (self.cpu.cycles - self.clock_in_code) / CLOCK

    def poke(self, at: int, value: int) -> None:
        if 18 <= at <= 20:
            now = [self.peek(18), self.peek(19), self.peek(20)]
            now[at - 18] = value
            ticks = now[0] * 65536 + now[1] * 256 + now[2]
            self._clock_from = self._now() - (ticks + 0.5) * JIFFY
            return
        if at == 764 and value == 255:
            self.keys.clear()
        if 53760 <= at <= 53767:
            self._poke_sound(at - 53760, value)
        if 53248 <= at < 53280 or at == 53279:
            self.screen.write_hardware(at, value)
            return
        self.memory[at] = value
        if at in (756, 559, 54279, 53277):
            self.screen.changed = True

    def free_memory(self) -> int:
        lowest = self.screen.lowest()
        return max(lowest - self._next_free - 1000, 0)

    def machine_code(self, values: list[int]) -> int:
        """USR: put the values on the stack, as BASIC did, and run it."""
        address, *rest = values
        given = bytes([len(rest)]) + b"".join(v.to_bytes(2, "big") for v in rest)
        self._run_code(address, 10.0, given)
        return self.memory[212] + 256 * self.memory[213]

    def _run_code(self, address: int, seconds: float, given: bytes = b"") -> None:
        cpu = self.cpu
        before = cpu.cycles
        kept, self.clock_in_code = self.clock_in_code, cpu.cycles
        stack = cpu.s
        try:
            came_back = cpu.call(address, int(seconds * CLOCK), given)
        except ValueError as error:
            cpu.s = 0xFF
            raise BasicError(17, f"Machine code went wrong: {error}") from error
        finally:
            self.clock_in_code = kept
            self.clock += (cpu.cycles - before) / CLOCK
        if not came_back:
            cpu.s = stack
            raise BasicError(17, "Machine code did not come back")

    def system(self, at: int, cpu: CPU) -> bool:
        """The parts of the operating system that small programs call."""
        if at == 0xE45C:  # SETVBV: run this routine 60 times a second, or set a timer
            if cpu.a in (6, 7):
                place = 0x222 if cpu.a == 6 else 0x224
                self.memory[place], self.memory[place + 1] = cpu.y, cpu.x
            return True
        if at in (0xE45F, 0xE462):  # the usual end of such a routine
            return True
        if at == 0xE456:  # CIOV: channels
            self._system_channel(cpu)
            return True
        if at >= 0xE400 and not self.memory[at]:
            return True  # something else of the system's: do nothing, politely
        return at >= 0xE400

    def _system_channel(self, cpu: CPU) -> None:
        """Reading and writing through a control block at 832, 16 bytes for each channel."""
        number, block = cpu.x >> 4 & 7, 832 + (cpu.x & 0x70)
        memory = self.memory
        what = memory[block + 2]
        at = memory[block + 4] + 256 * memory[block + 5]
        size = memory[block + 8] + 256 * memory[block + 9]
        result = 1
        try:
            if what in (9, 11):
                data = bytes(memory[at : at + size]) if size else bytes([cpu.a])
                if what == 9 and b"\x9b" in data:
                    data = data[: data.index(b"\x9b") + 1]
                self.write(number, data.decode("latin-1"))
            elif what in (5, 7):
                for step in range(size or 1):
                    byte = self.read_byte(number)
                    if not size:
                        cpu.a = byte
                        break
                    memory[at + step] = byte
                    if what == 5 and byte == 0x9B:
                        break
            elif what == 3:
                name = bytes(memory[at : at + 20]).split(b"\x9b")[0].decode("latin-1")
                self.open(number, memory[block + 10], memory[block + 11], name)
            elif what == 12:
                self.close(number)
        except BasicError as error:
            result = error.number
        except Waiting:
            self.state, result = "run", 136  # code cannot wait here for a key
        cpu.y = memory[block + 3] = result
        cpu.p = cpu.p & 127 | result & 128

    def _every_frame(self) -> None:
        """What the program asked to be run 60 times a second."""
        for place in (0x222, 0x224):
            address = self.memory[place] + 256 * self.memory[place + 1]
            if address:
                clock = self.clock
                try:
                    self._run_code(address, 0.05)
                except BasicError:
                    self.memory[place] = self.memory[place + 1] = 0
                self.clock = clock  # it happens beside the program

    def put_constant(self, words: str) -> int:
        """A place in memory for a string constant whose address was asked for."""
        at = self._reserve(max(len(words), 1))
        self.memory[at : at + len(words)] = words.encode("latin-1", "replace")
        return at

    def holds(self, at: int, words: str) -> bool:
        data = words.encode("latin-1", "replace")
        return at < self._next_free and self.memory[at : at + len(data)] == data

    # -- variables -------------------------------------------------------

    def clear_variables(self) -> None:
        self.numbers: dict[str, Any] = {}
        """Also lists and dictionaries, in a modern program."""
        self.texts: dict[str, TextVariable | FreeText] = {}
        self.arrays: dict[str, Array] = {}
        self._next_free = VARIABLES
        self.stack: list[Loop | ItemLoop | int] = []
        self.frames.clear()
        self.temps = {}
        self._install_codes()
        self.set_degrees(False)
        self.restore(0)

    def set_degrees(self, on: bool) -> None:
        self.angle = math.pi / 180 if on else 1.0

    def _reserve(self, size: int) -> int:
        at = self._next_free
        if at + size > min(self.screen.lowest(), 0x9C00):
            raise BasicError(2)
        self._next_free += size
        return at

    def dim_text(self, name: str, size: int) -> None:
        if not size:
            raise BasicError(9)
        self.texts[name] = TextVariable(self.memory, self._reserve(size), size)

    def dim(self, name: str, first: int, second: int | None) -> None:
        cells = (first + 1) * ((second or 0) + 1)
        if cells * 6 > 40000:
            raise BasicError(2)
        self.arrays[name] = Array(first, second)

    def text(self, name: str) -> TextVariable | FreeText:
        found = self.texts.get(name)
        if found is None:
            if self.outline.modern:
                return FreeText(self)  # not kept: nothing was put into it
            raise BasicError(9)
        return found

    def _text_to_change(self, name: str) -> TextVariable | FreeText:
        """In a function that is its own variable, unless GLOBAL says otherwise."""
        if not self.outline.modern:
            return self.text(name)
        texts = self.texts
        own = texts.own(name) if isinstance(texts, Scope) else texts.get(name)
        if own is None:
            own = texts[name] = FreeText(self, self.text(name).read())
        return own

    def array(self, name: str) -> Array:
        found = self.arrays.get(name)
        if found is None:
            raise BasicError(9)
        return found

    def assign(self, part: Part, words: Text, source: Part | None) -> None:
        to = self._text_to_change(part.name)
        first, last = part.bounds(self)
        whole = part.last is None
        if (
            source is not None
            and source.name == part.name
            and isinstance(to, TextVariable)
        ):
            start, _ = source.bounds(self)
            size = len(source.read(self))
            to.copy_within(first, last, to.address + start - 1, size, whole)
        else:
            to.write(first, last, words(self), whole)

    @staticmethod
    def _checked(name: str, value: Any) -> Any:
        """A value for a name: strings go with $, everything else without."""
        if name.endswith("$"):
            return as_text(value)
        if isinstance(value, str):
            raise MixedTypes(f"{name} cannot hold a string, but {name}$ can")
        return value

    def put_words(self, put: Callable[[Machine, Any], None], words: str) -> None:
        """READ into an item of a list, which takes strings as well."""
        put(self, words)

    # -- functions -------------------------------------------------------

    def call_function(self, name: str, values: Sequence[Any], slot: int) -> None:
        if len(self.frames) >= DEEPEST:
            raise BasicError(2, f"{name} calls itself too often")
        function = self.structure.functions[name]
        numbers, texts = Scope(self._main(0)), Scope(self._main(1))
        for wanted, value in zip(function.parameters, values, strict=True):
            value = self._checked(wanted, value)
            if wanted.endswith("$"):
                texts[wanted] = FreeText(self, value)
            else:
                numbers[wanted] = value
        frame = Frame(
            name, self.pc, slot, self.numbers, self.texts, self.arrays, self.stack,
            self.temps,
        )  # fmt: skip
        arrays = Scope(self._main(2))
        self.frames.append(frame)
        self.numbers, self.texts, self.arrays = numbers, texts, arrays
        self.stack, self.temps = [], {}
        self.pc = function.start

    def _main(self, which: int) -> dict[str, Any]:
        """The numbers, strings or arrays of the main program."""
        top: Frame | Machine = self.frames[0] if self.frames else self
        kinds: tuple[dict[str, Any], ...] = (top.numbers, top.texts, top.arrays)
        return kinds[which]

    def leave_function(self, value: Any = None) -> None:
        if not self.frames:
            raise BasicError(16, "RETURN with a value belongs in a FUNC")
        name = self.frames[-1].name
        if value is None:
            value = "" if name.endswith("$") else ZERO
        value = self._checked(name, value)
        frame = self._pop_frame()
        self.temps[frame.slot] = value
        self.pc = frame.back

    def _pop_frame(self) -> Frame:
        frame = self.frames.pop()
        self.numbers, self.texts, self.arrays = frame.numbers, frame.texts, frame.arrays
        self.stack, self.temps = frame.stack, frame.temps
        return frame

    def _unwind(self, depth: int) -> None:
        while len(self.frames) > depth:
            self._pop_frame()

    def share(self, names: Sequence[str]) -> None:
        """GLOBAL: in this function, these are the main program's."""
        for name in names:
            for scope in (self.numbers, self.texts, self.arrays):
                if isinstance(scope, Scope):
                    scope.shared.add(name)

    def key_now(self) -> str:
        """INKEY$: a key if one was pressed, without waiting."""
        if not self.keys:
            return ""
        self.memory[764] = 255
        return chr(self.keys.popleft())

    def pause(self, ticks: Decimal) -> None:
        """Wait for so many sixtieths of a second, by running this statement again."""
        if self._pause is None:
            self._pause = self.clock + float(ticks) * JIFFY
        if self.clock < self._pause:
            self.pc -= 1
        else:
            self._pause = None

    def _install_codes(self) -> None:
        self.codes = {}
        for name, numbers in self.outline.codes:
            lines = [(n, self.lines[n].text) for n in numbers if n in self.lines]
            try:
                made = assemble(lines, self._next_free, self.codes)
            except AssemblyError as error:
                self.trouble.append(Trouble(error.line, error.detail))
                continue
            here = self._next_free
            size = 0
            while here + size in made.code:
                size += 1
            self._reserve(size)
            for at, value in made.code.items():
                self.memory[at] = value
            self.codes[name] = made.start

    # -- data ------------------------------------------------------------

    def restore(self, line: int) -> None:
        """READ goes on from the first DATA at this line or after it."""
        self._data_line = line
        self._data: list[str] = []

    def next_data(self) -> str:
        while not self._data:
            later = [n for n in sorted(self.lines) if n >= self._data_line]
            for number in later:
                self._data_line = number + 1
                found = [s for s in self.lines[number].statements if s.name == "DATA"]
                if found:
                    self._data = found[0].data.split(",")
                    break
            else:
                raise BasicError(6)
        return self._data.pop(0)

    # -- where to go next ------------------------------------------------

    def link(self) -> None:
        """Put all lines in a row, ready to run."""
        if not self._changed:
            return
        texts = [(number, self.lines[number].text) for number in sorted(self.lines)]
        first = next((text for _, text in texts if text.strip(" ")), "")
        modern = self.always_modern or is_modern(first)
        found = outline(texts) if modern else NOTHING
        if found != self.outline:  # it may change how every line is read
            self.outline = found
            for number, text in texts:
                self._keep(number, text, self.lines[number].numbered)
        self.code, self.owners, self.starts, self.ends = [], [], {}, []
        for number in sorted(self.lines):
            self._append(self.lines[number])
        self._append(Line(32768, "", [Statement("END", lambda m: m.end(), 0.1)]))
        self._changed = False
        self.structure, self.trouble = Structure(), []
        if self.outline.modern:
            self.structure = resolve(self.code, self.owners)
            self.trouble = [
                Trouble(number, self.lines[number].statements[0].label)
                for number, _ in texts
                if self.lines[number].wrong
            ]
            # A line that cannot be read may have been the start of a block.
            self.trouble = self.trouble or self.structure.trouble

    def _keep(self, number: int, text: str, numbered: bool = True) -> Line:
        if self.outline.modern:
            line = compile_modern(number, text, self.outline, self.parser)
        else:
            line = compile_line(number, text)
        line.numbered = numbered
        self.lines[number] = line
        return line

    def _append(self, line: Line) -> None:
        self.starts[line.number] = len(self.code)
        end = len(self.code) + len(line.statements)
        for statement in line.statements:
            self.code.append(statement)
            self.owners.append(line.number)
            self.ends.append(end)

    def goto(self, line: Decimal) -> None:
        number = to_int(line)
        if number not in self.lines:
            raise BasicError(12, f"There is no line {number}")
        if self.outline.modern:
            if self.owners[self.pc - 1] > 32768:  # typed at READY
                self._unwind(0)
            elif self.structure.body(self.pc - 1) != self.structure.body(
                self.starts[number]
            ):
                raise BasicError(12, "GOTO and GOSUB stay inside their function")
        self.pc = self.starts[number]
        if not self.running_program:
            self.running_program = True

    def skip_line(self) -> None:
        self.pc = self.ends[self.pc - 1]

    def push_return(self) -> None:
        if len(self.stack) > 4000:
            raise BasicError(2, "Too many GOSUBs without RETURN")
        self.stack.append(self.pc)

    def return_(self) -> None:
        while self.stack:
            top = self.stack.pop()
            if isinstance(top, int):
                self.pc = top
                return
        if self.frames:
            self.leave_function()
            return
        raise BasicError(16)

    def pop(self) -> None:
        if self.stack:
            self.stack.pop()

    def push_loop(self, name: str, end: Decimal, step: Decimal) -> None:
        """Starting a loop again forgets the first time, and loops inside it."""
        self.drop_loop(name)
        self.stack.append(Loop(name, end, step, self.pc))

    def push_items(
        self, name: str, items: list[Any], put: Callable[[Machine, Any], None]
    ) -> None:
        self.drop_loop(name)
        self.stack.append(ItemLoop(name, items, put, self.pc))

    def drop_loop(self, name: str) -> None:
        for at in range(len(self.stack) - 1, -1, -1):
            entry = self.stack[at]
            if isinstance(entry, int):
                break
            if entry.name == name:
                del self.stack[at:]
                break

    def next_loop(self, name: str) -> None:
        while self.stack:
            loop = self.stack[-1]
            if isinstance(loop, int):
                break
            if name and loop.name != name:
                self.stack.pop()
                continue
            if isinstance(loop, ItemLoop):
                loop.at += 1
                if loop.at < len(loop.items):
                    loop.put(self, loop.items[loop.at])
                    self.pc = loop.back
                else:
                    self.stack.pop()
                return
            value = trim(as_number(self.numbers.get(loop.name, ZERO)) + loop.step)
            self.numbers[loop.name] = value
            if value >= loop.end if loop.step < 0 else value <= loop.end:
                self.pc = loop.back
            else:
                self.stack.pop()
            return
        raise BasicError(13)

    # -- running ---------------------------------------------------------

    def run(self, seconds: float) -> None:
        """Run for this much Atari time, or until the program waits or ends."""
        until = self.clock + seconds
        while self.state == "run" and self.clock < until:
            at = self.pc
            statement = self.code[at]
            if self.watch:
                self.watch(at)
            self.pc = at + 1
            self.clock += statement.cost / 1000
            if (frame := int(self.clock * 60)) != self._frame:
                self._frame = frame
                if any(self.memory[0x222:0x226]):
                    self._every_frame()
            try:
                statement.run(self)
            except Waiting:
                self.pc = at
                return
            except BasicError as error:
                self._failed(error, at)
            except ARITHMETIC_ERRORS:
                self._failed(BasicError(11), at)
            except RecursionError:  # a list with itself in it
                self._failed(BasicError(2, "Lists inside each other without end"), at)
        if self.state != "run":
            self.clock = max(self.clock, until)

    def _failed(self, error: BasicError, at: int) -> None:
        line = self.owners[at]
        self.memory[195] = error.number
        self.memory[186], self.memory[187] = line & 255, line >> 8
        self.error = error
        self._pause = None
        if self._caught(at):
            return
        trap, self.trap = self.trap, None
        if trap is not None and trap in self.starts:
            self.running_program = True
            body = self.structure.body(self.starts[trap])
            while self.frames and self.frames[-1].name != body:
                self._pop_frame()
            self.pc = self.starts[trap]
            return
        self._note_stop()
        self._halt()
        self.report(error, line if line < 32768 else 0)

    def report(self, error: BasicError, line: int) -> None:
        """Say what went wrong, and in which line. 0 is one that was typed at READY."""
        where = f" AT LINE {line}" if line else ""
        self.stopped_line = line
        self._say(f"ERROR-   {error.number}{where}")
        if self.outline.modern:
            self._say(error.detail)
        self.message = f"{error.detail} (error {error.number}{where.lower()})"

    def _caught(self, at: int) -> bool:
        """Go to the CATCH of the nearest TRY, here or in what called this function."""
        for depth in range(len(self.frames), -1, -1):
            around = [
                catch for first, catch in self.structure.tries if first < at < catch
            ]
            if around:
                self._unwind(depth)
                self.pc = min(around) + 1
                return True
            if depth:
                at = self.frames[depth - 1].back - 1
        return False

    def _note_stop(self) -> None:
        """Remember the place for CONT, if it was in the program."""
        if self.pc <= self.starts[32768]:
            self._stopped_at = self.pc

    def _halt(self) -> None:
        """Back to READY."""
        if not self.running_program:
            self._unwind(self._direct_depth)
        self.running_program = False
        self._pause = None
        self.state = "ready"
        self.greeted = False
        self.entry = ""
        self.prompted = False
        self.typed.clear()

    def _say(self, words: str) -> None:
        if self.screen.text_rows() == 0:
            self.graphics(0)
        if self.screen.column() != self.memory[82]:
            self.write(0, EOL)
        self.write(0, words + EOL)

    def end(self) -> None:
        """The program is over. After a direct line, sounds and channels stay."""
        if self.running_program:
            for number in list(self.channels):
                if number:
                    self.close(number)
            self.voices = [(0, 0, 0)] * 4
            self._unwind(0)
        self._note_stop()
        self._halt()

    def stop(self) -> None:
        line = self.owners[self.pc - 1]
        self._note_stop()
        self._halt()
        self._say(f"STOPPED AT LINE {line}" if line < 32768 else "STOPPED")

    def break_key(self) -> None:
        """The user wants it to stop."""
        if self.state == "ready":
            return
        line = self.owners[min(self.pc, len(self.owners) - 1)]
        self._note_stop()
        self.voices = [(0, 0, 0)] * 4
        self._halt()
        self._say(f"STOPPED AT LINE {line}" if line < 32768 else "STOPPED")

    def continue_(self) -> None:
        """CONT goes on with the line after the one that stopped."""
        at = self._stopped_at
        if at is None or not 0 < at <= self.starts[32768]:
            return
        self.pc = self.ends[at - 1]
        self.running_program = True

    def run_command(self, name: str | None = None) -> None:
        if name is not None:
            self.load_program(name)
        self.link()
        self.clear_variables()
        self.stopped_line = 0
        if self.trouble:
            self.explain(self.trouble[0])
            return
        for number in list(self.channels):
            if number:
                self.close(number)
        self.trap = None
        self.memory[0x222:0x226] = bytes(4)
        self.pc = 0
        self.running_program = True
        self.state = "run"

    def explain(self, trouble: Trouble) -> None:
        """Why the program does not start."""
        self._halt()
        self.report(BasicError(17, trouble.detail), trouble.line)

    def leave(self) -> None:
        self._halt()
        self.state = "left"

    def direct(self, text: str) -> None:
        """A line that was typed: part of the program, or something to do now."""
        text = text.strip(" ")
        digits = len(text) - len(text.lstrip("0123456789"))
        if is_modern(text):  # it belongs in the program, before everything else
            text, digits = f"0 {text}", 1
        if digits:
            self._typed_line(text)
            return
        if not text:
            return
        self.link()
        if self.outline.modern:
            line = compile_modern(32769, text, self.outline, self.parser)
        else:
            line = compile_line(32769, text)
        if line.wrong:
            self.refuse(text, line.statements[0].label)
            return
        # It goes after the end of the program, and has an end of its own.
        after = self.starts[32768] + 1
        del self.code[after:], self.owners[after:], self.ends[after:]
        self.pc = after
        self._append(line)
        self._append(Line(32770, "", [Statement("END", lambda m: m.end(), 0.1)]))
        if self.outline.modern:
            found = resolve(self.code, self.owners, after, self.structure.functions)
            if found.trouble:
                self.refuse(found.trouble[0].detail, found.trouble[0].detail)
                return
        self._direct_depth = len(self.frames)
        self.running_program = False
        self.state = "run"

    def refuse(self, shown: str, detail: str) -> None:
        """A line typed at READY that makes no sense. ``detail`` says why."""
        self._say(f"ERROR-   {shown}")

    # -- the program -----------------------------------------------------

    def _typed_line(self, text: str) -> None:
        """As on the Atari, abbreviations are written out, and a wrong line is kept."""
        line = self.enter_line(text)
        if line is None:
            return
        self.link()
        line = self.lines[line.number]
        if line.wrong:
            self._say(f"{line.number} ERROR-   {line.text}")
        elif line.full != line.text:
            line.text = line.full
            self._changed = True

    def new(self) -> None:
        self.lines.clear()
        self.saved = []
        self._changed = True
        self._stopped_at = None
        self.link()
        self.clear_variables()
        self._halt()

    def enter_line(self, text: str) -> Line | None:
        """Add, replace or (without words) remove a line."""
        digits = len(text) - len(text.lstrip("0123456789"))
        number, words = int(text[:digits]), text[digits:].strip(" ")
        self._changed = True
        if number > 32767:
            raise BasicError(17, "Line numbers go up to 32767")
        if not words:
            self.lines.pop(number, None)
            return None
        old = self.lines.get(number)
        bare = any(not line.numbered for line in self.lines.values())
        return self._keep(number, words, old.numbered if old else not bare)

    def load(self, raw: bytes) -> list[Line]:
        """Take a program from a file of either kind. Returns the lines it cannot read."""
        try:
            lines = read_saved(raw) if is_saved(raw) else read_listing(raw)
        except ValueError as error:
            raise BasicError(21, str(error)) from error
        self.take(lines)
        self.saved = self.listing()
        return [line for line in self.lines.values() if line.wrong]

    def take(self, lines: Sequence[str]) -> None:
        """A whole program, in place of the old one."""
        first = next((line for line in lines if line.strip(" ")), "")
        modern = is_modern(_NUMBERED.sub(r"\2", first))
        found = number_lines(lines) if modern else []  # may fail: the old one stays
        self.lines.clear()
        self.outline = NOTHING
        if modern:
            for number, text, numbered in found:
                self.lines[number] = Line(number, text, numbered=numbered)
        else:
            for line in lines:
                if line.strip(" ")[:1].isdigit():
                    self.enter_line(line.strip(" "))
        self._changed = True
        self._stopped_at = None
        self.link()
        self.clear_variables()

    def listing(
        self, first: int = 0, last: int = 32767, bare: bool = True
    ) -> list[str]:
        """``bare``: numbers that are only ours, in a modern program, are left out."""
        return [
            f"{number} {line.text}" if line.numbered or not bare else line.text
            for number, line in sorted(self.lines.items())
            if first <= number <= last and (bare or line.text)
        ]

    def list_program(self, name: str | None, first: int, last: int) -> None:
        lines = self.listing(first, last)
        if name is None:
            for line in self.listing(first, last, bare=False):
                self.write(0, line + EOL)
        elif name.upper().startswith("P"):
            self.printed += [line + EOL for line in lines]
        else:
            data = "".join(line + EOL for line in lines).encode("latin-1", "replace")
            self.disk.write(self._file_name(name), data)
            if lines == self.listing():
                self.saved = lines

    def save_program(self, name: str) -> None:
        """Kept as a listing, which our LOAD understands as well."""
        self.list_program(
            name if not name.startswith("C") else "D:CASSETTE.BAS", 0, 32767
        )

    def _program_file(self, name: str) -> bytes:
        wanted = "D:CASSETTE.BAS" if name.startswith("C") else name
        found = self.disk.read(self._file_name(wanted))
        if found is None:
            raise BasicError(170)
        return found

    def load_program(self, name: str) -> None:
        was_running = self.running_program
        self.load(self._program_file(name))
        if not was_running:
            self._halt()

    def enter_program(self, name: str) -> None:
        lines = read_listing(self._program_file(name))
        if lines and is_modern(lines[0]):
            self.take(lines)
        for line in lines:
            if line.strip(" ")[:1].isdigit():
                self.enter_line(line.strip(" "))
        self.link()
        self._halt()

    # -- keys ------------------------------------------------------------

    def greet(self) -> None:
        """Say READY, once, when there is nothing else to do."""
        if self.state != "ready" or self.greeted:
            return
        self.greeted = True
        if self.screen.text_rows() == 0:
            self.graphics(0)
        if self.screen.column() != self.memory[82]:
            self.write(0, EOL)
        self.write(0, EOL + "READY" + EOL)
        self.entry = ""
        ahead, self._ahead = self._ahead, []
        for code in ahead:
            self.press(code)

    def press(self, code: int, scan: int = 255) -> None:
        """A key: its ATASCII code, and its number in the keyboard for PEEK(764)."""
        if self.state in ("line", "ready"):
            self._type(code)
            return
        if not self.running_program and self.state == "run":
            self._ahead.append(code)  # typed before the last command was done
            return
        self.memory[764] = scan
        self.keys.append(code)
        if self.state == "key":
            self.state = "run"

    def _type(self, code: int) -> None:
        """Typing an answer to INPUT."""
        if code == 0x9B:
            self.write(0, EOL)
            line, self.entry = self.entry, ""
            if self.state == "line":
                self.typed.append(line)
                self.state = "run"
                return
            quiet = line.strip(" ")[:1].isdigit() or not line.strip(" ")
            self.direct(line)
            if self.state == "ready" and not quiet:
                self.greeted = False
        elif code == 126:
            if self.entry:
                self.entry = self.entry[:-1]
                self.write(0, chr(126))
        elif len(self.entry) < 120:
            self.entry += chr(code)
            self.write(0, chr(27) + chr(code))

    # -- channels --------------------------------------------------------

    def _open_channel(self, number: int) -> Channel:
        number &= 15  # so that 16 is 0, which programs use to read without a "?"
        if number > 7:
            raise BasicError(134, "Channels are numbered 0 to 7")
        found = self.channels.get(number)
        if found is None:
            raise BasicError(133)
        return found

    @staticmethod
    def _file_name(name: str) -> str:
        """``D1:Scores.Dat`` is SCORES.DAT. Nothing leads out of the folder."""
        plain = name.rstrip(EOL).strip(" ").upper()
        device, colon, rest = plain.partition(":")
        if not colon or device.rstrip("0123456789") not in ("D", "H", "C"):
            raise BasicError(130)
        stem, dot, ending = rest.partition(".")
        allowed = (stem + ending).replace("_", "").replace("*", "").replace("?", "")
        if not stem or not allowed.isalnum() and allowed or not allowed.isascii():
            raise BasicError(165)
        return stem[:8] + (dot + ending[:3] if ending else "")

    def open(self, number: int, mode: int, extra: int, name: str) -> None:
        if not 1 <= number <= 7:
            raise BasicError(134, "Channels are numbered 1 to 7")
        if number in self.channels:
            raise BasicError(129)
        device = name.strip(" ")[:1].upper()
        if device in ("E", "K", "P"):
            self.channels[number] = Channel(device, mode)
            return
        if device == "S":
            self.graphics(extra & 15 | mode & 0x30 ^ 0x10)
            self.channels[number] = Channel("S", mode)
            return
        if device == "C":
            name = "D:CASSETTE.DAT"
        file = self._file_name(name)
        channel = Channel("D", mode, file, bytearray())
        kind = mode & 15
        if kind in (6, 7):
            channel.data = bytearray(self._directory(file))
        elif kind != 8:
            match = next(
                (n for n in self.disk.names() if fnmatch.fnmatch(n, file)), None
            )
            old = self.disk.read(match) if match else None
            if old is None and kind != 9:
                raise BasicError(170)
            channel.data = bytearray(old or b"")
            channel.name = match or file
            channel.at = len(channel.data) if kind == 9 else 0
        elif "*" in file or "?" in file:
            raise BasicError(165)
        self.channels[number] = channel

    def _directory(self, pattern: str) -> bytes:
        rows = []
        for name in self.disk.names():
            if fnmatch.fnmatch(name, pattern) or pattern in ("*", "*.*"):
                stem, _, ending = name.partition(".")
                sectors = (len(self.disk.read(name) or b"") + 124) // 125
                rows.append(f"  {stem:<8}{ending:<3} {sectors:03}{EOL}")
        rows.append(f"707 FREE SECTORS{EOL}")
        return "".join(rows).encode("latin-1", "replace")

    def close(self, number: int) -> None:
        if number > 7:
            raise BasicError(134, "Channels are numbered 0 to 7")
        channel = self.channels.get(number)
        if number and channel:
            del self.channels[number]
            if channel.device == "D" and channel.mode & 8 and channel.data is not None:
                self.disk.write(channel.name, bytes(channel.data))

    def write(self, number: int, words: str) -> None:
        if number == -1:
            self.printed.append(words)
            return
        channel = self._open_channel(number)
        if channel.device == "E":
            self.clock += 0.0008 * len(words) + 0.006 * words.count(EOL)
            self.screen.write_text(words)
        elif channel.device == "S":
            self.clock += 0.0005 * len(words)
            self.screen.write_picture(words)
        elif channel.device == "P":
            self.printed.append(words)
        elif channel.device == "K" or not channel.mode & 8:
            raise BasicError(135)
        elif channel.data is not None:
            data = words.encode("latin-1", "replace")
            channel.data[channel.at : channel.at + len(data)] = data
            channel.at += len(data)

    def read_byte(self, number: int) -> int:
        channel = self._open_channel(number)
        if channel.device == "S":
            return self.screen.locate()
        if channel.device in ("K", "E"):
            if not self.keys:
                self.state = "key"
                raise Waiting
            self.memory[764] = 255
            code = self.keys.popleft()
            if channel.device == "E":
                self.write(0, chr(code))
            return code
        if channel.device != "D" or not channel.mode & 4 or channel.data is None:
            raise BasicError(131)
        if channel.at >= len(channel.data):
            raise BasicError(136)
        channel.at += 1
        return channel.data[channel.at - 1]

    def read_line(self, number: int, skip: int = 0) -> str:
        """A line for INPUT. ``skip`` lines were read already by this statement."""
        source = 0 if number == 16 else number
        channel = self._open_channel(source)
        if channel.device in ("E", "K"):
            if len(self.typed) > skip:
                self.prompted = False
                return self.typed[skip]
            if not self.prompted:
                if number != 16:
                    self.write(0, "?")
                self.prompted = True
                self.entry = ""
            self.state = "line"
            raise Waiting
        letters = []
        while (code := self.read_byte(source)) != 0x9B:
            letters.append(chr(code))
        return "".join(letters)

    def lines_used(self) -> None:
        self.typed.clear()

    def status(self, number: int) -> int:
        return 1 if number in self.channels else 133

    def place_in_file(self, number: int) -> int:
        return self._open_channel(number).at

    def go_in_file(self, number: int, at: int) -> None:
        self._open_channel(number).at = at

    def xio(self, what: int, number: int, one: int, two: int, name: str) -> None:
        if what == 17:
            self.screen.draw_to(
                self.memory[85] + 256 * self.memory[86], self.memory[84]
            )
        elif what == 18:
            self.screen.fill()
        elif what == 33:
            wanted = self._file_name(name)
            found = [n for n in self.disk.names() if fnmatch.fnmatch(n, wanted)]
            if not found:
                raise BasicError(170)
            for file in found:
                self.disk.delete(file)
        elif what == 32:
            old, _, new = name.partition(",")
            file = self._file_name(old)
            data = self.disk.read(file)
            if data is None:
                raise BasicError(170)
            self.disk.write(self._file_name("D:" + new), data)
            self.disk.delete(file)
        elif what == 254:
            raise BasicError(144, "Formatting disks is not something we do")

    # -- screen and sound ------------------------------------------------

    def graphics(self, mode: int) -> None:
        self.channels = {**getattr(self, "channels", {}), 0: Channel("E")}
        self.channels.pop(6, None)
        self.screen.graphics(mode)
        if mode & 15:
            self.channels[6] = Channel("S")

    def draw_to(self, x: int, y: int) -> None:
        self.clock += 0.0001 * self.screen.draw_to(x, y)

    def set_color(self, which: int, hue: int, light: int) -> None:
        if which > 4:
            raise BasicError(3)
        self.memory[708 + which] = (hue * 16 + light) & 255

    def sound(self, voice: int, pitch: int, shape: int, volume: int) -> None:
        if voice > 3:
            raise BasicError(3)
        self.voices[voice] = (pitch & 255, shape & 15, volume & 15)

    def _poke_sound(self, at: int, value: int) -> None:
        voice = at // 2
        pitch, shape, volume = self.voices[voice]
        if at % 2:
            shape, volume = value >> 4, value & 15
        else:
            pitch = value
        self.voices[voice] = (pitch, shape, volume)


def number_lines(lines: Sequence[str]) -> list[tuple[int, str, bool]]:
    """Give the lines of a modern program that have no number one.

    10, 20, 30, or closer together where there is less room before the next number.
    """
    found: list[tuple[int, str, bool]] = []
    waiting: list[str] = []
    last = 0

    def place(until: int) -> None:
        step = min(10, (until - last) // (len(waiting) + 1))
        if waiting and step < 1:
            raise BasicError(17, f"No room for the lines after {last}")
        for count, text in enumerate(waiting, 1):
            found.append((last + count * step, text, False))
        waiting.clear()

    for line in lines:
        match = _NUMBERED.match(line)
        if match is None:
            waiting.append(line.rstrip(" "))
            continue
        number = int(match[1])
        if number > 32767:
            raise BasicError(17, "Line numbers go up to 32767")
        place(number)
        if match[2].strip(" "):
            found.append((number, match[2].rstrip(" "), True))
        last = number
    place(32768)
    return found
