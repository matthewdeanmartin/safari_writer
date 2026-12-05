# spec/ — roadmap, sprints, specs

Start here, whether you are a person or an agent picking the work back up.

1. **[ROADMAP.md](ROADMAP.md)**: the current epic, the sprint order, and what is frozen.
2. **[sprints/](sprints/)**: one file per sprint. Each is written to be **handoff-ready**: someone with no memory of earlier sessions can resume from the file alone. The sprint's *Status log* section says where work stopped.
3. **Feature specs** (numbered files below): what each module should do. Each spec may end with:
   - **As-built notes**: where the implementation knowingly differs from the spec.
   - **Open items**: what the spec describes that is not built yet.

   Record drift and gaps in those sections. Do **not** create `_v2.md` or `_TODO.md` side files; the old ones were merged in on 2026-12-05.
4. **[learnings/](learnings/)**: traps already found the hard way (Textual, terminals). Read them before touching the editor or key bindings.
5. **[BACKLOG.md](BACKLOG.md)**: known bugs and loose items not yet assigned to a sprint.

Recurring procedures (upgrades, releases, audits) are in [`ops/`](../ops/README.md). User documentation is in [`docs/`](../docs/).

## Module status

| Status | Meaning |
|---|---|
| **Active** | In scope for the current epic. Change freely. |
| **Needs design** | Do not write feature code until an analysis and design document is reviewed by the maintainer. |
| **Frozen** | Kept and valued, but not evolving right now. Only make mechanical changes needed to keep it building and passing tests (e.g. import paths during the package reorganization). No new features. |

| Spec | Module | Status |
|---|---|---|
| [01_safari_writer.md](01_safari_writer.md) | Safari Writer (word processor) | Active |
| [02_keyboard.md](02_keyboard.md) | Writer keyboard map | Active |
| [03_global_format.md](03_global_format.md) | Global Format screen | Active |
| [04_inline_format.md](04_inline_format.md) | Inline formatting codes | Active |
| [05_proofreader.md](05_proofreader.md) | Proofreader | Active |
| [06_mail_merge.md](06_mail_merge.md), [06_b_mail_merge_implementation_guide.md](06_b_mail_merge_implementation_guide.md) | Mail Merge | Active |
| [07_file_format_and_print.md](07_file_format_and_print.md) | File format, print, export | Active |
| [08_cli_interface.md](08_cli_interface.md) | CLI | Active |
| [09_safari_dos.md](09_safari_dos.md) | Safari DOS (file manager) | Active |
| [09_demo_mode.md](09_demo_mode.md) | Writer demo mode | Active |
| [10_file_type_awareness.md](10_file_type_awareness.md) | File types, syntax highlighting | Active |
| [13_safari_dos_preview_and_archives.md](13_safari_dos_preview_and_archives.md) | DOS preview and archives | Active |
| [16_internationalization.md](16_internationalization.md) | i18n | Active |
| [12_safari_base.md](12_safari_base.md), [12_b_safari_base_screens.md](12_b_safari_base_screens.md), [12_c_safari_base_gap_analysis.md](12_c_safari_base_gap_analysis.md) | Safari Base (admin) and Safari File (card file) over `.dbf` tables | Active (Epic 2; sprints 04-06 supersede these where they differ) |
| [18_safari_base_language.md](18_safari_base_language.md) | Safari Base language interpreter | Active as the admin command line; `.prg` programs out of scope for now |
| [11_ai_chat.md](11_ai_chat.md) | Safari Chat | Frozen |
| [14_safari_fed.md](14_safari_fed.md), [90_rss_reader.md](90_rss_reader.md) | Safari Fed (Mastodon, feeds) | Frozen; Mastodon thaws in Epic 3 (sprint 08), feeds in Epic 4 (sprint 13) |
| [15_safari_basic.md](15_safari_basic.md), [19_basic_gets_functions.md](19_basic_gets_functions.md) | Safari BASIC and REPL | Frozen |
| [17_reader.md](17_reader.md) | Safari Reader | Frozen; thaws in Epic 4 (sprint 12) |
| [20_safari_asm.md](20_safari_asm.md) | Safari ASM | Frozen |
| [50_safari_view.md](50_safari_view.md) | Safari View (images) | Frozen |
| [60_slides.md](60_slides.md), [61_slides_more.md](61_slides_more.md) | Safari Slides | Frozen |

Reference material: [PRIOR_ART.md](PRIOR_ART.md) (AtariWriter manuals, file formats, related products).
