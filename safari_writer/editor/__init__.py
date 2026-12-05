"""Safari Writer's editor core.

- ``codes``: inline formatting codes and their on-screen glyphs.
- ``document``: editing operations on ``AppState.buffer`` (no Textual).
- ``undo``: grouped undo/redo (no Textual).
- ``layout``: logical lines to screen rows: soft wrap, tabs, wide chars (no Textual).
- ``commands``: the key map.
- ``view``: ``EditorArea``, the Textual widget.

Kept free of imports so ``safari_writer.state`` can import ``editor.undo``
without pulling in Textual widgets.
"""
