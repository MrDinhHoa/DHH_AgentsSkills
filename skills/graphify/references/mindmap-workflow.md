# graphify reference: Mindmap and Code Workflow exports

Load this when the user invokes `--mindmap`, `/graphify mindmap`, `--workflow`, or `/graphify workflow`.

Both scripts live in `scripts/` inside this same `graphify` skill directory (beside `SKILL.md`) and use Python 3 standard library only — no extra pip packages or internet connection required.

## Prerequisite: `graphify-out/graph.json`

- If `graphify-out/graph.json` already exists (and the user did not ask to rebuild/update), use it directly.
- Otherwise run the normal pipeline (or `--update`) first to build `graphify-out/graph.json`, then generate mindmap / workflow outputs before or right after Step 9.
- On PowerShell, resolve Python via `& (Get-Content graphify-out\.graphify_python)` (or fall back to `python` / `py -3` if `.graphify_python` is absent).

---

## 1. Mindmap (`--mindmap` / `/graphify mindmap`)

Generates two files in `graphify-out/`:
- `graphify-out/mindmap.html` — interactive offline SVG mindmap (Community mode + Folder/File mode, Lv1/Lv2/All expand, search with auto-expand, external stub filter, Inspector panel with rationale & clickable neighbors, Light/Dark theme).
- `graphify-out/mindmap.md` — hierarchical Markdown outline (`# Project` → `## Community` → `### File` → `- Symbol`) for Markmap, Obsidian Mind Map, or XMind.

Run `scripts/export_mindmap.py` (using the path to the `graphify` skill directory you loaded `SKILL.md` from):

```powershell
$py = if (Test-Path graphify-out\.graphify_python) { (Get-Content graphify-out\.graphify_python).Trim() } else { "python" }
& $py "<GRAPHIFY_SKILL_DIR>\scripts\export_mindmap.py" --graph graphify-out\graph.json --out-dir graphify-out
```

---

## 2. Code Workflow — Class & Method Call Graph (`--workflow` / `/graphify workflow`)

Extracts classes, methods/members, and their `calls`, `inherits`, `implements`, and `references` links directly from AST nodes in `graphify-out/graph.json` (no extra LLM pass or manual spec file required).

Generates two files in `graphify-out/`:
- `graphify-out/workflow.html` — interactive offline SVG flowchart with two views:
  1. **Class & Method Flow**: layered Class cards ordered by call-graph depth; expand any card (or all cards) to see individual Methods with `calls`, `inherits/implements`, and `references` arrows attached directly between caller and callee methods, plus isolate-chain mode and a right-side Inspector.
  2. **Trace Call-Tree**: select any Entrypoint or Method to trace its Downstream (`Gọi đi`) or Upstream (`Ai gọi nó`) method-to-method call flowchart with loop detection.
- `graphify-out/workflow.md` — Mermaid `flowchart LR` of Class → Class links, indented Entrypoint call trees (depth ≤ 3), and a full Class → Methods → Calls directory.

Run `scripts/export_workflow.py` (using the path to the `graphify` skill directory you loaded `SKILL.md` from):

```powershell
$py = if (Test-Path graphify-out\.graphify_python) { (Get-Content graphify-out\.graphify_python).Trim() } else { "python" }
& $py "<GRAPHIFY_SKILL_DIR>\scripts\export_workflow.py" --graph graphify-out\graph.json --out-dir graphify-out
```

Present clickable links to `graphify-out/workflow.html` and `graphify-out/workflow.md` (and optionally highlight the top entrypoints / class call chains found).
