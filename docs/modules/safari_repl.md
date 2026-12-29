# Safari REPL

Safari REPL is a small Atari BASIC environment built for quick experiments, loading `.BAS` files, and handing code back to Safari Writer when you want to edit it as text.

## Starting Safari REPL

Launch the standalone REPL directly:

```bash
safari-repl
```

Load a BASIC program on startup:

```bash
safari-repl demo.bas
```

You can also open it inside Safari Writer from the main menu or with:

```bash
safari-writer tui safari-repl --file demo.bas
```

## Main Menu

- **R** - Run the interactive REPL.
- **L** - Load a `.BAS` file.
- **H / F1** - Open the help screen.
- **Q / Esc** - Return to the previous menu or quit.

## REPL Workflow

Safari REPL supports the classic immediate-mode workflow:

- Enter a numbered line such as `10 PRINT "HELLO"` to store it.
- Enter an unnumbered line to run it immediately.
- **F2** runs `LIST`.
- **F5** runs `RUN`.
- When a program asks for something with `INPUT`, type the answer at the prompt.
- A program that is still running after five seconds is stopped. `CONT` goes on with it.
- Abbreviations such as `GR.` and `F.` are written out when you `LIST`.
- Typing `BYE`, `EXIT`, or `QUIT` returns to the main menu.

## REPL Screen Shortcuts

- **Esc** - Return to the Safari REPL menu.
- **F2** - Run `LIST`.
- **F5** - Run `RUN`.
- **F9** - Open the loaded `.BAS` file in Safari Writer.

## Writer Handoff

When a file is loaded, press **F9** from the REPL screen to open that `.BAS` source in Safari Writer's editor. This is useful when you want to edit the program as plain text, save it elsewhere, or use Safari Writer features on the source file.
