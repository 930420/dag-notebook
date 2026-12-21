# Reflection — Graph-Based Experimenters’ Notebook

Group 3 · Option B · Dec 21, 2026

## Overview

We delivered all six core use cases (UC-01 to UC-06) of the DAG experiment notebook as a NiceGUI application backed by Markdown + YAML files. The final build passes 77 automated tests, matches the class diagram one to one (35 classes), and survived a mutation guard check. Our main lesson: a strict design freeze kept the domain stable, while manual end-to-end testing found four interface defects that no automated test could see.

## Process and git checkpoints

We followed the four-phase schedule and marked each phase in git, so every stage can be inspected separately.

| Phase | Git marker | What it contains |
| --- | --- | --- |
| 1 Requirements | commit “M1: Problem brief, Use Cases, CRC” | Interview record, problem brief, six use cases, CRC cards |
| 2 Design | tag `m2-design-freeze` | Class, state and sequence diagrams, test plan, AGENTS.md, revised after the Plan Mode audit |
| 3 Domain | tag `m3-domain-verified` | `src/domain/`, `MarkdownNotebookRepository`, domain and adapter tests |
| 4 Delivery | tag `m4-final-submission` | NiceGUI interface, Test.md, demo video, slides, this reflection |

Running `git diff m2-design-freeze m3-domain-verified -- design/` shows no changes: the design was not edited after the freeze.

## Design audit before the freeze

The OpenCode Plan Mode audit found no conflicts between the documents, but it flagged four ambiguities. We resolved each one with a note in `04_class_diagram.puml` before tagging the freeze, so the code generator had nothing left to guess.

| Ambiguity | Decision recorded in the class diagram |
| --- | --- |
| Deferred history methods (`versions`, `preview_version`, `restore_version`, `diff_projects`) were declared but out of scope | Declared for deferred D6 only; omitted from core implementations and fakes (AGENTS rule 11) |
| Could callers change the graph through `NodeDetails.node`? | It is a deep, detached copy; changing it never affects the graph or saved files (TC-44) |
| What happens if `create_project` reuses an ID that is loaded or isolated? | Raises `PersistenceError`; isolated IDs stay reserved and damaged files are never written (BR-12, TC-48) |
| Could a `Patch` change units without results? | `draft_units` is valid only with `draft_results` in the same patch; a units-only patch raises `InvalidInputError` |

A second audit repeated the same four items although the notes were already saved. We checked the file ourselves and moved on, which taught us to verify an LLM’s findings rather than accept them.

## UML-to-code fidelity

Every class in the diagram exists in `src/domain/`, and no unmodeled class was added. We listed all classes with `Select-String -Path src\domain\*.py -Pattern "^class "` and compared them with the diagram: 6 core classes, 1 repository port, 5 enumerations, 15 dataclasses and 8 exceptions, 35 in total. The only class outside the domain is `MarkdownNotebookRepository` in `src/infrastructure/`, the adapter the class diagram notes require. The interface in `src/ui/` calls only public `NotebookService` methods and holds no business rules.

## Verification: tests and mutation check

The suite has 77 tests: 63 domain tests that use an in-memory fake and never touch files, and 14 adapter tests that read and write real files under pytest’s `tmp_path`. Each test names the row it verifies (“Verifies TC-15”), and Test.md maps all 46 in-scope TC rows and 9 TI rows to their tests. TC-37, TC-38 and TI-06 belong to deferred feature D6 and were not implemented.

Coverage was not complete on the first attempt. The first generated suite had 55 tests and missed ten TC rows (TC-02 to 05, 07, 08, 14, 33, 35 and 46). We found the gap by listing the TC numbers in the test docstrings and asked for the missing tests, which brought the domain suite to 62.

For the mutation guard check we replaced `raise CycleDetectedError(...)` on line 143 of `src/domain/graph.py` with `pass`. The run then reported 1 failed, 61 passed: `test_add_link_rejects_cycle_self_duplicate_and_missing` failed with “DID NOT RAISE CycleDetectedError”. Restoring the line with `git checkout` returned every test to passing, which shows the tests check behaviour rather than only running the code.

## Problems found by manual UI testing

While rehearsing the demo against the end-to-end acceptance example, we found four defects that all 75 tests at the time had passed. None was in the domain layer, so `src/domain/` stayed unchanged after `m3-domain-verified`.

| Defect | Cause | Fix |
| --- | --- | --- |
| Files saved in `data/<project_id>/` instead of `data/projects/<project_id>/` | Our own UI prompt wired the adapter to `Path("data")` | Wired to `Path("data") / "projects"` (AGENTS rule 6) |
| Node files contained YAML aliases (`&id001`, `*id001`) when two timestamps were equal | `yaml.safe_dump` reuses equal objects | A dumper that never emits aliases, plus an adapter test |
| Search unit dropdown stayed empty after typing a result key | Options changed but the NiceGUI element was never refreshed | Call `update()` after setting the options from `suggest_units` |
| Compare kept only one target; a second dropdown appeared | The dialog appended new elements on each refresh | One multi-select for targets; only the table is rebuilt |

The last defect needed two attempts: the first fix changed code that the dialog did not use. Describing exactly what we saw on screen produced the correct fix. The alias test and a new BR-20 test for unit suggestions brought the total to 77.

## Use of AI tools

We used AI with the instructor’s permission and want to state its role clearly. The design documents (V1.8: problem brief, use cases, CRC cards, diagrams, test plan and AGENTS.md) are our group’s work. OpenCode with the Big Pickle model audited the design in Plan Mode and generated the domain code, adapter, interface and tests in Build Mode. A chat assistant (Claude) helped us write prompts, read error messages, check the generated classes against the diagram, and prepare the slides. We ran every test, check and demo step ourselves and accepted a change only after seeing the result.

## Lessons learned

1. **Precise rules make precise tests.** Because every guard (G1–G4) and business rule named its exception, each test could assert one exact outcome, and the mutation check failed exactly where expected.
2. **Resolve ambiguity before generating code.** The four notes added after the audit meant the generated code needed no design changes later.
3. **Automated tests do not cover the wiring.** All four defects lived between the interface, the adapter and the browser. A written end-to-end demo script found them in one rehearsal, so next time we would run it before tagging each milestone, not only before the demo.
4. **Verify AI output against the source.** The audit repeated fixed issues, the first suite missed ten rows, and one fix changed the wrong code. Checking class lists, TC numbers and the screen ourselves caught all three.
