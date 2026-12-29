"""Safari BASIC for programs that print: macros, the REPL, and .BAS files.

The language is that of ``engine``: Atari BASIC, with everything that OPTION MODERN adds
always there. This module gives it streams in place of a television. What a program
prints goes to ``out_stream``, INPUT reads ``in_stream``, and files are real files.
"""

from __future__ import annotations

import io
import re
import sys
import time
from collections import deque
from collections.abc import Iterable
from decimal import Decimal
from typing import TextIO, cast

from safari_basic.engine.atascii import EOL
from safari_basic.engine.blocks import NOTHING
from safari_basic.engine.language import Line
from safari_basic.engine.machine import Channel, Machine, MemoryDisk, number_lines
from safari_basic.engine.numbers import BasicError as EngineError
from safari_basic.engine.numbers import MixedTypes
from safari_basic.engine.values import MOST, FreeText, Value, show_value
from safari_basic.words import HostParser

__all__ = ["BasicError", "SafariBasic"]

_NUMBERED = re.compile(r"\s*(\d+)\s*(.*?)\s*$", re.DOTALL)
_DEVICE = re.compile(r"\s*([A-Z])\d?:(?![\\/])", re.IGNORECASE)  # but C:\ is a folder
_UNDO_LEVELS = 100


class BasicError(Exception):
    """What went wrong, in words, with the line."""


class _SizedText(FreeText):
    """A string with a DIM: what does not fit is cut off."""

    def __init__(self, machine: Machine, size: int) -> None:
        super().__init__(machine)
        self.size = size

    def write(self, first: int, last: int, text: str, whole: bool) -> None:
        super().write(first, last, text, whole)
        self.words = self.words[: self.size]


class _File(Channel):
    """An open file, as text, so that every letter there is can go into it."""

    def __init__(self, stream: TextIO, mode: int) -> None:
        super().__init__("D", mode)
        self.stream = stream


class _TextMachine(Machine):
    """The machine with streams. ``GRAPHICS`` and ``SOUND`` do nothing you can see."""

    parser = HostParser
    always_modern = True

    def __init__(self, host: SafariBasic) -> None:
        self.host = host
        self.given: dict[str, float | str | list[str]] = {}
        """Variables from outside, which RUN does not clear."""
        super().__init__(MemoryDisk())

    # -- variables -------------------------------------------------------

    def clear_variables(self) -> None:
        super().clear_variables()
        for name, value in self.given.items():
            self.give(name, value)

    def give(self, name: str, value: float | str | list[str]) -> None:
        if isinstance(value, str):
            self.texts[name] = FreeText(self, value[:MOST])
        elif isinstance(value, list):
            lines: list[Value] = [line[:MOST] for line in value[:MOST]]
            self.numbers[name] = lines
        else:
            self.numbers[name] = Decimal(str(value))

    def dim_text(self, name: str, size: int) -> None:
        if not size:
            raise EngineError(9)
        self.texts[name] = _SizedText(self, size)

    # -- output ----------------------------------------------------------

    def write(self, number: int, words: str) -> None:
        channel = self.channels.get(number & 15) if number >= 0 else None
        if number == -1 or (channel and channel.device in ("E", "P")):
            self.host.write(words.replace(EOL, "\n"))
        elif isinstance(channel, _File):
            if not channel.mode & 8:
                raise EngineError(135)
            channel.stream.write(words.replace(EOL, "\n"))
        else:
            super().write(number, words)

    def _say(self, words: str) -> None:
        self.host.fresh_line()
        self.host.write(words + "\n")

    def report(self, error: EngineError, line: int) -> None:
        detail = error.detail
        if isinstance(error, MixedTypes):
            detail = f"Type mismatch. {detail}"
        where = f" AT LINE {line}" if line else ""
        self._say(f"ERROR-   {error.number}{where}: {detail}")
        self.host.problem = f"{detail} (error {error.number}){where}"
        self.stopped_line = line
        self.close_files()

    def refuse(self, shown: str, detail: str) -> None:
        self.report(EngineError(17, detail), 0)

    # -- files -----------------------------------------------------------

    def open(self, number: int, mode: int, extra: int, name: str) -> None:
        device = _DEVICE.match(name)
        if device and device[1].upper() in ("E", "K", "P", "S"):
            super().open(number, mode, extra, name)
            return
        if not 1 <= number <= 7:
            raise EngineError(134, "Channels are numbered 1 to 7")
        if number in self.channels:
            raise EngineError(129)
        kind = {4: "r", 8: "w", 9: "a"}.get(mode & 15)
        path = name[device.end() :] if device else name
        if kind is None or not path.strip():
            raise EngineError(165 if kind else 144)
        try:
            # CLOSE closes it, or the end of the program.
            stream = cast(TextIO, open(path, kind, encoding="utf-8"))
        except FileNotFoundError:
            raise EngineError(170, f"There is no file {path}") from None
        except OSError as error:
            raise EngineError(144, f"{path}: {error.strerror}") from error
        self.channels[number] = _File(stream, mode)

    def close(self, number: int) -> None:
        channel = self.channels.get(number)
        if isinstance(channel, _File):
            channel.stream.close()
        super().close(number)

    def close_files(self) -> None:
        for number in [n for n in self.channels if n]:
            self.close(number)

    def read_byte(self, number: int) -> int:
        channel = self.channels.get(number & 15)
        if not isinstance(channel, _File):
            return super().read_byte(number)
        if not channel.mode & 4:
            raise EngineError(131)
        letter = channel.stream.read(1)
        if not letter:
            raise EngineError(136)
        return ord(EOL if letter == "\n" else letter)

    # -- stopping and following ------------------------------------------

    def stop(self) -> None:
        super().stop()
        self.host.stopped = True

    def follow(self, on: bool, variables: bool) -> None:
        """TRON and TROFF."""
        self.host.follow(on, variables)


class SafariBasic:
    """A program and the machine that runs it.

    ``lines`` is the program, and may be changed directly: number and text.
    """

    def __init__(
        self, out_stream: TextIO | None = None, in_stream: TextIO | None = None
    ) -> None:
        self.out_stream: TextIO = out_stream or sys.stdout
        self.in_stream: TextIO | None = in_stream or sys.stdin
        """None: INPUT stops the program with ``waiting``, until ``answer`` is called."""
        self.patience: float | None = None
        """Seconds after which a program is stopped, or None to let it run."""
        self.reset()

    def reset(self) -> None:
        """NEW: an empty machine."""
        self.lines: dict[int, str] = {}
        self._loaded: dict[int, str] | None = None
        self._undo: deque[dict[int, str]] = deque(maxlen=_UNDO_LEVELS)
        self._redo: list[dict[int, str]] = []
        self.tracing = self.trace_vars = False
        self._traced = 0
        self._known: dict[str, str] = {}
        self.stopped = False
        self.problem = ""
        self._paused = False
        self._column = 0
        if old := getattr(self, "machine", None):
            old.close_files()
        self.machine = _TextMachine(self)

    # -- the program -----------------------------------------------------

    @property
    def line_order(self) -> list[int]:
        return sorted(self.lines)

    def add_program_line(self, raw_line: str) -> None:
        """Add, replace or remove one line. Without a number, it goes at the end."""
        if not raw_line.strip():
            return
        if match := _NUMBERED.match(raw_line):
            number, text = int(match[1]), match[2]
            if number > 32767:
                raise BasicError("Line numbers go up to 32767")
            if text:
                self.lines[number] = text
            else:
                self.lines.pop(number, None)
        else:
            self.lines[max(self.lines, default=0) + 10] = raw_line.rstrip()

    def load_source(self, code: str) -> None:
        """A whole program in place of the old one, with or without line numbers."""
        try:
            found = number_lines([line for line in code.splitlines() if line.strip()])
        except EngineError as error:
            raise BasicError(error.detail) from error
        self.lines = {number: text for number, text, _ in found if text.strip()}

    def check(self, number: int) -> str:
        """Why a line cannot be read, or "". Abbreviations in it are written out."""
        self._bring_over()
        line = self.machine.lines[number]
        if line.wrong:
            return line.statements[0].label
        self.lines[number] = line.full
        return ""

    def remember(self) -> None:
        """Call this before changing ``lines``, so that it can be undone."""
        self._undo.append(dict(self.lines))
        self._redo.clear()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(dict(self.lines))
        self.lines = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(dict(self.lines))
        self.lines = self._redo.pop()
        return True

    def renumber(self, start: int = 10, step: int = 10, from_line: int = 0) -> int:
        """New numbers for the lines from ``from_line`` on. Returns how many."""
        moving = [number for number in self.line_order if number >= from_line]
        kept = [number for number in self.line_order if number < from_line]
        last = start + step * (len(moving) - 1)
        if step < 1 or start < 0 or last > 32767 or (kept and start <= kept[-1]):
            raise BasicError("There is no room for these numbers")
        new = {number: start + step * at for at, number in enumerate(moving)}
        self.remember()
        self.lines = {
            new.get(number, number): _point_to(self.lines[number], new)
            for number in self.line_order
        }
        return len(moving)

    # -- running ---------------------------------------------------------

    def _bring_over(self) -> None:
        """Give the machine the program, if it has changed."""
        if self.lines == self._loaded:
            return
        machine = self.machine
        machine.lines = {n: Line(n, text) for n, text in self.lines.items()}
        machine.outline = NOTHING  # so that every line is read again
        machine._changed = True
        machine.link()
        self._loaded = dict(self.lines)

    def run_program(self, start_line: int | None = None) -> None:
        """Run until it ends, stops or waits. Raises BasicError if it fails."""
        self._bring_over()
        machine = self.machine
        self._begin()
        machine.run_command()
        if start_line is not None and not self.problem:
            if start_line not in machine.starts:
                machine._halt()
                machine.report(EngineError(12, f"There is no line {start_line}"), 0)
            else:
                machine.pc = machine.starts[start_line]
        self._go()

    def execute_immediate(self, raw_line: str) -> None:
        """Do something now, without storing it."""
        line = raw_line.strip()
        if line.upper() == "RUN":
            self.run_program()
            return
        self._bring_over()
        if self._paused:  # another command gives up the place of a stopped program
            self.machine._halt()
        self._begin()
        self.machine.direct(line)
        self._go()

    def execute_repl_line(self, raw_line: str) -> None:
        """A numbered line is stored, and anything else is done now."""
        if _NUMBERED.match(raw_line):
            self.add_program_line(raw_line)
        else:
            self.execute_immediate(raw_line)

    def execute_code(self, code: str) -> None:
        """Run a whole program. Raises BasicError if it fails."""
        self.reset()
        self.load_source(code)
        self.run_program()

    def run_and_capture(self, code: str) -> str:
        """What a program prints, with the error if there was one."""
        kept, self.out_stream = self.out_stream, io.StringIO()
        try:
            self.execute_code(code)
        except BasicError as error:
            if not self.problem:  # it did not get as far as running
                self.write(f"ERROR- {error}\n")
        finally:
            captured, self.out_stream = self.out_stream, kept
        assert isinstance(captured, io.StringIO)
        return captured.getvalue()

    def cont(self) -> bool:
        """CONT. False if there is nothing to go on with."""
        machine = self.machine
        self._bring_over()
        if self._paused:
            self._begin()
            self._go()
            return True
        if not self.stopped:
            return False
        self._begin()
        machine.direct("CONT")
        self._go()
        return True

    @property
    def waiting(self) -> bool:
        """The program wants an answer to INPUT."""
        return self.in_stream is None and self.machine.state in ("line", "key")

    def answer(self, words: str) -> None:
        """What was typed at an INPUT."""
        self._reply(words)
        self.write("\n")
        self._begin()
        self._go()

    def _begin(self) -> None:
        self.stopped = self._paused = False
        self.problem = ""
        self._traced = 0
        self.machine.watch = self._watch

    def _go(self) -> None:
        machine = self.machine
        until = time.monotonic() + self.patience if self.patience else None
        try:
            while machine.state not in ("ready", "left"):
                machine.run(0.5)
                if machine.state in ("line", "key"):
                    if self.in_stream is None:
                        return
                    self._read_answer(self.in_stream)
                elif until and machine.state == "run" and time.monotonic() > until:
                    self._paused = True
                    self.fresh_line()
                    raise BasicError(f"Still running after {self.patience:g} seconds")
        except KeyboardInterrupt:
            self._paused = machine.state == "run"
            raise
        self._show_changes()
        self.out_stream.flush()
        if self.problem:
            raise BasicError(self.problem)

    def _read_answer(self, stream: TextIO) -> None:
        self.out_stream.flush()
        line = stream.readline()
        if line:
            self._reply(line.rstrip("\r\n"))
        else:
            self.machine.state = "run"
            self.machine._failed(EngineError(136, "No more input"), self.machine.pc)
        if not stream.isatty():
            self.write("\n")  # nobody pressed RETURN where the output goes
        self._column = 0

    def _reply(self, words: str) -> None:
        machine = self.machine
        if machine.state == "line":
            machine.typed.append(words)
        else:
            machine.keys.extend(ord(letter) for letter in words + EOL)
        machine.state = "run"

    # -- output ----------------------------------------------------------

    def write(self, words: str) -> None:
        self.out_stream.write(words)
        if words:
            self._column = len(words) - words.rfind("\n") - 1

    def print_out(self, text: str, end: str = "\n") -> None:
        self.write(text + end)
        self.out_stream.flush()

    def fresh_line(self) -> None:
        if self._column:
            self.write("\n")

    # -- variables and tracing -------------------------------------------

    def inject_variable(self, name: str, value: float | str | list[str]) -> None:
        """A variable from outside. It is there after RUN as well."""
        self.machine.given[name.upper()] = value
        self.machine.give(name.upper(), value)

    def clear(self) -> None:
        """CLR."""
        self.machine.given.clear()
        self.machine.clear_variables()

    def variables(self) -> list[tuple[str, str]]:
        """Names and values, as they would be typed."""
        machine = self.machine
        found = [(name, show_value(v, 1)) for name, v in machine.numbers.items()]
        found += [(name, show_value(t.read(), 1)) for name, t in machine.texts.items()]
        return sorted(found)

    def arrays(self) -> list[tuple[str, str]]:
        """Names and sizes."""
        return [
            (name, f"{array.first}" + (f",{array.second}" if array.second else ""))
            for name, array in sorted(self.machine.arrays.items())
        ]

    def follow(self, on: bool, variables: bool) -> None:
        if not on:
            self._show_changes()
        self.tracing, self.trace_vars = on, variables
        self._known = dict(self.variables()) if variables else {}

    def _watch(self, at: int) -> None:
        if not self.tracing:
            return
        self._show_changes()
        line = self.machine.owners[at]
        if line != self._traced and line < 32768:
            self._traced = line
            self.fresh_line()
            self.write(f"[{line}]\n")

    def _show_changes(self) -> None:
        if not self.trace_vars:
            return
        now = dict(self.variables())
        for name, value in _changed(self._known, now):
            self.fresh_line()
            self.write(f"  {name} = {value}\n")
        self._known = now


def _changed(old: dict[str, str], new: dict[str, str]) -> Iterable[tuple[str, str]]:
    return ((name, value) for name, value in new.items() if old.get(name) != value)


_TARGETS = re.compile(
    r"\b(GOTO|GO TO|GOSUB|THEN|ELSE|RESTORE|TRAP|RUN|G\.|GOS\.|RES\.|T\.)"
    r"(\s*)(\d+(?:\s*,\s*\d+)*)(?![\d.]|\s*[-+*/^])",
    re.IGNORECASE,
)


def _point_to(text: str, new: dict[int, int]) -> str:
    """The line with the numbers it jumps to changed. Strings and comments stay."""

    def change(match: re.Match[str]) -> str:
        targets = re.sub(r"\d+", lambda n: str(new.get(int(n[0]), int(n[0]))), match[3])
        return match[1] + match[2] + targets

    made, rest = "", text
    while rest:
        code, quote, after = rest.partition('"')
        comment = re.search(r"(?:^|:)\s*(?:REM\b|DATA\b|\.)|'", code, re.IGNORECASE)
        if comment:
            return (
                made
                + _TARGETS.sub(change, code[: comment.start()])
                + rest[comment.start() :]
            )
        made += _TARGETS.sub(change, code)
        if quote:
            words, end, after = after.partition('"')
            made += quote + words + end
        rest = after
    return made
