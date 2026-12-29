"""The interpreter as macros, the REPL and .BAS files see it.

What the language itself does is tested in safari_framework, against an emulated Atari.
"""

from __future__ import annotations

import ast
import io
import sys
from pathlib import Path

import pytest

from safari_basic.context import MacroContext
from safari_basic.interpreter import BasicError, SafariBasic
from safari_basic.repl import SafariREPL
from safari_basic.runner import run_macro

ROOT = Path(__file__).resolve().parents[2]
ENGINE = ROOT / "safari_basic" / "engine"
MACROS = sorted([*ROOT.glob("macros/*.bas"), *ROOT.glob("safari_core/macros/*.bas")])


def run(source: str, typed: str = "") -> str:
    out = io.StringIO()
    basic = SafariBasic(out, io.StringIO(typed))
    basic.load_source(source)
    basic.run_program()
    return out.getvalue()


# -- the language, as this host has it ---------------------------------------


@pytest.mark.parametrize(
    ("expression", "shown"),
    [
        ("0.1+0.2", "0.3"),  # decimal digits, as on the Atari
        ("1/3", "0.3333333333"),
        ("2^10", "1024"),
        ("TAN(0)", "0"),
        ("INT(TAN(1)*1000)", "1557"),
        ("INT(SIN(1)*1000)", "841"),
        ('LEFT$("SAFARI",3)+RIGHT$("SAFARI",2)', "SAFRI"),
        ('LEN("— Café")', "6"),
        ("[1,2][1]", "2"),
    ],
)
def test_values(expression: str, shown: str) -> None:
    assert run(f"10 PRINT {expression}") == f"{shown}\n"


def test_tangent_follows_deg() -> None:
    assert run("10 DEG\n20 PRINT INT(TAN(45)*1000+0.5)") == "1000\n"


def test_a_negative_seed_repeats_the_dice() -> None:
    first, second = run(
        "10 FOR I=1 TO 2:X=RND(-7):PRINT RND(0);RND(0):NEXT I"
    ).splitlines()
    assert first == second


def test_programs_need_no_line_numbers() -> None:
    source = """
FUNC GREET$(NAME$)
  RETURN "Hello, " + NAME$
ENDFUNC

' a comment
FOR EACH N$ IN ["Ann", "Bo"]
  PRINT GREET$(N$)
NEXT
"""
    assert run(source) == "Hello, Ann\nHello, Bo\n"


def test_abbreviations_work_too() -> None:
    assert run('10 F.I=1TO2:? I;:N.I:PR."!"') == "12!\n"


def test_letters_the_atari_did_not_have_survive() -> None:
    assert run('10 DIM A$(20):A$="— Café 漢":PRINT A$;ASC("é")') == "— Café 漢233\n"


def test_a_dimensioned_string_is_cut_off() -> None:
    assert run('10 DIM A$(3):A$="ABCDEF":PRINT A$;LEN(A$)') == "ABC3\n"


# -- input and files ---------------------------------------------------------


def test_input_reads_the_stream() -> None:
    source = '10 INPUT "AGE";A\n20 INPUT N$\n30 PRINT N$;A+1'
    assert run(source, "41\nAnn\n") == "AGE?\n?\nAnn42\n"


def test_the_end_of_the_input_is_an_error_that_can_be_caught() -> None:
    with pytest.raises(BasicError, match="No more input.*AT LINE 10"):
        run("10 INPUT A")
    source = "10 TRY\n20 INPUT A\n30 CATCH\n40 PRINT ERR\n50 ENDTRY"
    assert run(source).endswith("136\n")


def test_files(tmp_path: Path) -> None:
    name = tmp_path / "notes.txt"
    run(f'10 OPEN #1,"{name}","w":PRINT #1,"Café":PRINT #1,7:CLOSE #1')
    run(f'10 OPEN #1,"{name}","a":PRINT #1,"more"')  # the end closes it
    assert name.read_text(encoding="utf-8") == "Café\n7\nmore\n"
    read = f'10 OPEN #1,4,0,"{name}":INPUT #1,A$,N:PRINT A$;N+1:GET #1,B:PRINT CHR$(B)'
    assert run(read) == "Café8\nm\n"


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        ('OPEN #1,"{folder}/none.txt","r"', "There is no file"),
        ('OPEN #1,"{folder}","r"', "error 144"),
        ('OPEN #1,"x","q"', "The mode is"),
        ('OPEN #9,"x","r"', "numbered 1 to 7"),
        ("PRINT #3,1", "not open"),
        ('OPEN #1,8,0,"{folder}/a":INPUT #1,A', "for writing only"),
        ('OPEN #1,8,0,"{folder}/a":OPEN #1,8,0,"{folder}/b"', "open already"),
    ],
)
def test_file_mistakes(tmp_path: Path, line: str, problem: str) -> None:
    with pytest.raises(BasicError, match=problem):
        run("10 " + line.replace("{folder}", tmp_path.as_posix()))


def test_a_program_cannot_delete_files(tmp_path: Path) -> None:
    name = tmp_path / "precious.txt"
    name.write_text("x")
    with pytest.raises(BasicError):
        run(f'10 XIO 33,#1,0,0,"{name}"')
    assert name.exists()


# -- errors, stopping, going on ----------------------------------------------


def test_errors_look_like_the_ataris_and_say_more() -> None:
    out = io.StringIO()
    basic = SafariBasic(out)
    basic.load_source('10 PRINT "HI";\n20 PRINT 1/0')
    with pytest.raises(BasicError) as caught:
        basic.run_program()
    assert out.getvalue() == "HI\nERROR-   11 AT LINE 20: Division by zero\n"
    assert str(caught.value) == "Division by zero (error 11) AT LINE 20"


def test_a_line_that_makes_no_sense_stops_the_program_before_it_starts() -> None:
    with pytest.raises(BasicError, match="Cannot read this .* AT LINE 20"):
        run('10 PRINT "NEVER"\n20 FROB 7')


def test_running_and_capturing_never_raises() -> None:
    basic = SafariBasic()
    assert basic.run_and_capture("10 PRINT 5:PRINT 1/0") == (
        "5\nERROR-   11 AT LINE 10: Division by zero\n"
    )
    assert "No room" in basic.run_and_capture("5 X=1\nY=2\n6 Z=3")


def test_a_program_without_an_end_is_stopped_and_can_go_on() -> None:
    basic = SafariBasic(io.StringIO())
    basic.patience = 0.05
    basic.load_source("10 X=X+1\n20 GOTO 10")
    with pytest.raises(BasicError, match="Still running"):
        basic.run_program()
    before = dict(basic.variables())["X"]
    with pytest.raises(BasicError, match="Still running"):
        basic.cont()
    assert float(dict(basic.variables())["X"]) > float(before)


def test_stop_and_cont() -> None:
    out = io.StringIO()
    basic = SafariBasic(out)
    basic.load_source("10 PRINT 1\n20 STOP\n30 PRINT 3")
    basic.run_program()
    assert basic.cont()
    assert out.getvalue() == "1\nSTOPPED AT LINE 20\n3\n"
    assert not basic.cont()


def test_run_from_a_line() -> None:
    basic = SafariBasic(io.StringIO())
    basic.load_source("10 PRINT 1\n20 PRINT 2")
    basic.run_program(20)
    assert basic.out_stream.getvalue() == "2\n"  # type: ignore[attr-defined]
    with pytest.raises(BasicError, match="no line 15"):
        basic.run_program(15)


# -- variables from outside --------------------------------------------------


def test_given_variables_outlast_run() -> None:
    out = io.StringIO()
    basic = SafariBasic(out)
    basic.inject_variable("WHO$", "Ann")
    basic.inject_variable("N", 2)
    basic.add_program_line("10 PRINT WHO$;N")
    basic.run_program()
    basic.execute_repl_line("PRINT N*2")
    assert out.getvalue() == "Ann2\n4\n"
    assert basic.variables() == [("N", "2"), ("WHO$", '"Ann"')]


# -- renumbering -------------------------------------------------------------


def test_renumber_follows_every_jump() -> None:
    basic = SafariBasic()
    for line in (
        '1 ON X GOTO 2, 3:PRINT "GOTO 2":REM GOTO 2',
        "2 IF X THEN 3 ELSE 1",
        "3 GOSUB 2:RESTORE 5:TRAP 5:G.1",
        "5 DATA 1,GOTO 2",
        "6 GOTO 10*X",
    ):
        basic.add_program_line(line)
    assert basic.renumber(100, 10) == 5
    assert basic.lines == {
        100: 'ON X GOTO 110, 120:PRINT "GOTO 2":REM GOTO 2',
        110: "IF X THEN 120 ELSE 100",
        120: "GOSUB 110:RESTORE 130:TRAP 130:G.100",
        130: "DATA 1,GOTO 2",
        140: "GOTO 10*X",
    }
    basic.undo()
    assert sorted(basic.lines) == [1, 2, 3, 5, 6]
    with pytest.raises(BasicError, match="no room"):
        basic.renumber(2, 10, from_line=3)
    basic.renumber(20, 10, from_line=5)
    assert sorted(basic.lines) == [1, 2, 3, 20, 30]


# -- macros ------------------------------------------------------------------


class Post:
    author, handle, posted_at = "Ann", "@ann@example.social", "2026-12-29"
    content_lines = ("One — two", "three")
    tags, boosts, favourites = ("cats",), 1, 2


@pytest.mark.parametrize("path", MACROS, ids=lambda path: path.parent.name + path.name)
def test_every_macro_we_ship_runs(path: Path) -> None:
    context = MacroContext(
        ["Dear  Atari,", "", "thank you."], clipboard="clip", current_post=Post()
    )
    output, error = run_macro(path, context)
    assert not error
    assert output or "todo" in path.name
    if path.name == "word_count.bas":
        assert output == "Words: 4    Lines: 3"


def test_macros_see_the_document_as_a_list(tmp_path: Path) -> None:
    path = tmp_path / "m.bas"
    path.write_text("FOR EACH L$ IN SEL\n  PRINT UPPER$(L$)\nNEXT\nPRINT LEN(DOC)")
    context = MacroContext(["a", "b", "c"], 0, 0, (1, 0), (2, 1))
    assert run_macro(path, context) == ("B\nC\n3", "")


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        ("10 PRINT 1/0", "MACRO ERROR: Division by zero (error 11) AT LINE 10"),
        ("5 X=1\nY=2\n6 Z=3", "MACRO ERROR: No room"),
        ("10 INPUT A", "MACRO ERROR: No more input"),
    ],
)
def test_a_macro_that_fails_puts_nothing_in_the_document(
    tmp_path: Path, source: str, problem: str
) -> None:
    path = tmp_path / "m.bas"
    path.write_text(source)
    output, error = run_macro(path, MacroContext())
    assert output == ""
    assert error.startswith(problem)


# -- the REPL ----------------------------------------------------------------


def session(*lines: str) -> str:
    out = io.StringIO()
    repl = SafariREPL(out_stream=out)
    repl.interpreter.in_stream = None
    for line in lines:
        repl.process_line(line)
    return out.getvalue()


def test_the_repl_tells_about_a_wrong_line_at_once() -> None:
    shown = session("10 FROB", "LIST")
    assert shown.startswith("10 ERROR-   FROB\nCannot read this from letter 1 on\n")
    assert shown.endswith("10 FROB\n")


def test_the_repl_writes_abbreviations_out() -> None:
    assert session("10 GR.0:F.I=1TO3", "LIST") == "10 GRAPHICS 0:FOR I=1TO3\n"


def test_input_waits_for_the_next_line() -> None:
    shown = session('10 INPUT "WHO";N$', '20 PRINT "HI ";N$', "RUN", "Ann")
    assert shown == "WHO?\nHI Ann\n"


def test_vars_and_clr() -> None:
    shown = session("A=5", 'B$="X"', "DIM C(3)", "L=[1]", "VARS", "CLR", "VARS")
    assert shown == 'A = 5\nB$ = "X"\nL = [1]\nC(3) = [ARRAY]\nNO VARIABLES\n'


# -- where it comes from -----------------------------------------------------


def test_the_engine_needs_nothing_but_python() -> None:
    allowed = set(sys.stdlib_module_names)
    for path in ENGINE.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                own = name.startswith("safari_basic.engine")
                assert own or name.split(".")[0] in allowed, f"{path.name}: {name}"
