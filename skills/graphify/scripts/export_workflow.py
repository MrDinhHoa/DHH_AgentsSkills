#!/usr/bin/env python3
"""Generate interactive code-level Class & Method workflow.html and workflow.md from graphify-out/graph.json."""

import argparse
import json
from collections import defaultdict, deque
from pathlib import Path


def resolve_project_title(graph_path: Path, out_dir: Path, explicit_title: str | None) -> str:
    if explicit_title and explicit_title.strip():
        return explicit_title.strip()
    root_marker = out_dir / ".graphify_root"
    if root_marker.is_file():
        raw = root_marker.read_text(encoding="utf-8-sig").strip()
        if raw:
            return Path(raw).name or raw
    parent = graph_path.resolve().parent
    if parent.name == "graphify-out" and parent.parent.name:
        return parent.parent.name
    return Path.cwd().name or "Project"


def folder_group(sf: str) -> str:
    norm = (sf or "").replace("\\", "/")
    if "/" not in norm:
        return "Root"
    seg = norm.split("/", 1)[0]
    if seg in (".", ".."):
        return "Shared"
    return seg


def extract_code_workflow(graph_data: dict, title: str) -> dict:
    raw_nodes = graph_data.get("nodes", [])
    raw_links = graph_data.get("links", [])
    nodes_by_id = {n["id"]: n for n in raw_nodes}

    # Internal AST nodes (exclude build/project manifest files like .csproj/.sln/.slnx)
    manifest_exts = (".csproj", ".vbproj", ".fsproj", ".sln", ".slnx", ".props", ".targets")
    internal_nodes = {
        n["id"]: n
        for n in raw_nodes
        if n.get("_origin") == "ast"
        and (n.get("source_file") or "").strip()
        and not (n.get("source_file") or "").lower().endswith(manifest_exts)
    }

    # Class nodes (_callable_class == True)
    classes: dict[str, dict] = {}
    for nid, n in internal_nodes.items():
        if n.get("_callable_class"):
            sf = n.get("source_file") or ""
            classes[nid] = {
                "id": nid,
                "label": n.get("label") or nid,
                "sf": sf,
                "sl": n.get("source_location") or "",
                "group": folder_group(sf),
                "cn": n.get("community_name") or "",
                "bases": [],
                "members": [],
            }

    # Ownership: method & defines edges from _callable_class -> member
    owner_of: dict[str, str] = {}
    member_kind: dict[str, str] = {}
    for e in raw_links:
        rel = e.get("relation")
        if rel in ("method", "defines"):
            src, tgt = e.get("source"), e.get("target")
            if src in classes and tgt in internal_nodes and tgt not in classes:
                # Prefer explicit 'method' relation over 'defines'
                if tgt not in owner_of or rel == "method":
                    owner_of[tgt] = src
                    member_kind[tgt] = "method" if (rel == "method" or internal_nodes[tgt].get("_callable")) else "member"

    # External base classes / interfaces (inherits / implements)
    base_seen: dict[str, set[str]] = defaultdict(set)
    for e in raw_links:
        if e.get("relation") in ("inherits", "implements"):
            src, tgt = e.get("source"), e.get("target")
            if src in classes and tgt in nodes_by_id:
                base_lbl = nodes_by_id[tgt].get("label") or tgt
                if base_lbl not in base_seen[src]:
                    base_seen[src].add(base_lbl)
                    classes[src]["bases"].append(base_lbl)

    # Fallback: attach unowned call/ref participants to their class (partial/companion files) or synthetic module card
    classes_by_file: dict[str, list[str]] = defaultdict(list)
    classes_by_dir_stem: dict[tuple[str, str], str] = {}
    for cid, c in classes.items():
        classes_by_file[c["sf"]].append(cid)
        p = Path(c["sf"])
        classes_by_dir_stem[(str(p.parent), c["label"].lower())] = cid

    relevant_rels = ("calls", "inherits", "implements", "references")
    active_members: set[str] = set()
    for nid, n in internal_nodes.items():
        if nid not in classes and n.get("_callable"):
            active_members.add(nid)
    for e in raw_links:
        if e.get("relation") in relevant_rels:
            s, t = e.get("source"), e.get("target")
            if s in internal_nodes and t in internal_nodes:
                if s not in classes:
                    active_members.add(s)
                if t not in classes:
                    active_members.add(t)

    for mid in sorted(active_members):
        if mid in owner_of:
            continue
        n = internal_nodes[mid]
        sf = n.get("source_file") or ""
        p = Path(sf)
        base_stem = p.name.split(".", 1)[0].lower()
        file_classes = classes_by_file.get(sf, [])
        if len(file_classes) == 1:
            owner_of[mid] = file_classes[0]
            member_kind[mid] = "method" if n.get("_callable") else "member"
        elif (str(p.parent), base_stem) in classes_by_dir_stem:
            owner_of[mid] = classes_by_dir_stem[(str(p.parent), base_stem)]
            member_kind[mid] = "method" if n.get("_callable") else "member"
        else:
            mod_id = f"module::{sf}"
            if mod_id not in classes:
                classes[mod_id] = {
                    "id": mod_id,
                    "label": p.stem or sf,
                    "sf": sf,
                    "sl": "",
                    "group": folder_group(sf),
                    "cn": n.get("community_name") or "",
                    "bases": [],
                    "members": [],
                }
            owner_of[mid] = mod_id
            member_kind[mid] = "method" if n.get("_callable") else "member"

    # Build member objects
    members: dict[str, dict] = {}
    for mid in active_members:
        n = internal_nodes[mid]
        cid = owner_of[mid]
        lbl = n.get("label") or mid
        # Strip redundant "ClassName." prefix for display inside the class card
        cls_prefix = classes[cid]["label"] + "."
        short_lbl = lbl[len(cls_prefix):] if lbl.startswith(cls_prefix) else lbl
        m_obj = {
            "id": mid,
            "label": lbl,
            "short": short_lbl,
            "cls": cid,
            "clsLabel": classes[cid]["label"],
            "kind": member_kind.get(mid, "method" if n.get("_callable") else "member"),
            "sf": n.get("source_file") or "",
            "sl": n.get("source_location") or "",
            "inCalls": 0,
            "outCalls": 0,
        }
        members[mid] = m_obj
        classes[cid]["members"].append(mid)

    # Extract internal edges among classes + active members
    valid_ids = set(classes.keys()) | set(members.keys())
    edge_dedup: dict[tuple[str, str, str], str] = {}
    for e in raw_links:
        rel = e.get("relation")
        if rel not in relevant_rels:
            continue
        s, t = e.get("source"), e.get("target")
        if s not in valid_ids or t not in valid_ids or s == t:
            continue
        key = (s, t, rel)
        if key not in edge_dedup:
            edge_dedup[key] = e.get("source_location") or ""

    member_edges = []
    class_pair_counts: dict[tuple[str, str, str], int] = defaultdict(int)
    class_pair_samples: dict[tuple[str, str, str], list[tuple[str, str]]] = defaultdict(list)

    call_out_adj: dict[str, list[str]] = defaultdict(list)
    for (s, t, rel), sl in sorted(edge_dedup.items()):
        sc = s if s in classes else owner_of[s]
        tc = t if t in classes else owner_of[t]
        member_edges.append({
            "s": s,
            "t": t,
            "sc": sc,
            "tc": tc,
            "rel": rel,
            "sl": sl,
        })
        if rel == "calls":
            if s in members:
                members[s]["outCalls"] += 1
            if t in members:
                members[t]["inCalls"] += 1
            if s != t:
                call_out_adj[s].append(t)
        if sc != tc:
            ck = (sc, tc, rel)
            class_pair_counts[ck] += 1
            if len(class_pair_samples[ck]) < 6:
                s_lbl = members[s]["short"] if s in members else classes[s]["label"]
                t_lbl = members[t]["short"] if t in members else classes[t]["label"]
                class_pair_samples[ck].append((s_lbl, t_lbl))

    # Sort each class's members: methods first, then by (outCalls + inCalls) desc, then name
    for cid, c in classes.items():
        c["members"].sort(
            key=lambda mid: (
                0 if members[mid]["kind"] == "method" else 1,
                -(members[mid]["outCalls"] + members[mid]["inCalls"]),
                members[mid]["short"].lower(),
            )
        )

    # Drop empty classes that have 0 members AND 0 class edges
    connected_classes = {sc for sc, _, _ in class_pair_counts} | {tc for _, tc, _ in class_pair_counts}
    kept_classes = {
        cid: c
        for cid, c in classes.items()
        if c["members"] or cid in connected_classes
    }

    class_edges = [
        {
            "s": sc,
            "t": tc,
            "rel": rel,
            "count": cnt,
            "samples": [f"{a} → {b}" for a, b in class_pair_samples[(sc, tc, rel)]],
        }
        for (sc, tc, rel), cnt in sorted(class_pair_counts.items(), key=lambda kv: (-kv[1], kv[0][0], kv[0][1]))
        if sc in kept_classes and tc in kept_classes
    ]

    # Rank candidate entrypoints / orchestrators for Trace Call-Tree
    def reach_size(start_id: str) -> int:
        seen = {start_id}
        q = deque([start_id])
        while q and len(seen) < 120:
            u = q.popleft()
            for v in call_out_adj.get(u, []):
                if v not in seen:
                    seen.add(v)
                    q.append(v)
        return len(seen) - 1

    entry_keywords = ("execute", "main", "run", "start", "build", "init", "nap", "lap", "xuat", "draw", "render")
    entrypoints = []
    for mid, m in members.items():
        if m["outCalls"] == 0:
            continue
        r = reach_size(mid)
        kw_bonus = 15 if any(k in m["short"].lower() for k in entry_keywords) else 0
        root_bonus = 60 if m["inCalls"] == 0 else 0
        score = root_bonus + kw_bonus + r * 2.0 + m["outCalls"] - m["inCalls"] * 0.5
        entrypoints.append((score, r, mid))
    entrypoints.sort(key=lambda x: (-x[0], -x[1], members[x[2]]["label"].lower()))

    return {
        "title": f"{title} — Code Workflow",
        "project": title,
        "stats": {
            "classes": len(kept_classes),
            "members": len(members),
            "methods": sum(1 for m in members.values() if m["kind"] == "method"),
            "calls": sum(1 for e in member_edges if e["rel"] == "calls"),
            "class_edges": len(class_edges),
        },
        "classes": list(kept_classes.values()),
        "members": list(members.values()),
        "member_edges": member_edges,
        "class_edges": class_edges,
        "entrypoints": [mid for _, _, mid in entrypoints[:30]],
    }


def sanitize_mermaid_id(sid: str) -> str:
    clean = "".join(ch if (ch.isalnum() or ch == "_") else "_" for ch in sid)
    return clean if clean and clean[0].isalpha() else f"c_{clean}"


def build_workflow_md(data: dict, out_path: Path) -> None:
    classes_by_id = {c["id"]: c for c in data["classes"]}
    members_by_id = {m["id"]: m for m in data["members"]}

    lines = [
        f"# {data['title']}",
        "",
        f"- **Tổng quan:** {data['stats']['classes']} classes/modules · {data['stats']['methods']} methods ({data['stats']['members']} members) · {data['stats']['calls']} internal `calls` edges · {data['stats']['class_edges']} class-to-class links.",
        "",
        "## 1. Sơ đồ liên kết Class → Class (Mermaid)",
        "",
        "```mermaid",
        "flowchart LR",
    ]

    # Pick top class edges (calls / inherits / implements) plus references for DTO/Enum classes with no calls
    call_edges = [
        e for e in data["class_edges"]
        if e["rel"] in ("calls", "inherits", "implements")
    ]
    call_connected = {e["s"] for e in call_edges} | {e["t"] for e in call_edges}
    dto_ref_edges = [
        e for e in data["class_edges"]
        if e["rel"] == "references" and (e["s"] not in call_connected or e["t"] not in call_connected)
    ]
    primary_edges = (call_edges + dto_ref_edges)[:90]
    shown_cids = {e["s"] for e in primary_edges} | {e["t"] for e in primary_edges}
    if not shown_cids:
        shown_cids = {c["id"] for c in data["classes"][:20]}

    id_map = {}
    for cid in sorted(shown_cids, key=lambda k: classes_by_id[k]["label"].lower()):
        c = classes_by_id[cid]
        mid = sanitize_mermaid_id(cid)
        id_map[cid] = mid
        lbl = c["label"].replace('"', "'")
        lines.append(f'    {mid}["{lbl}"]')

    for e in primary_edges:
        ms = id_map[e["s"]]
        mt = id_map[e["t"]]
        if e["rel"] in ("inherits", "implements"):
            lines.append(f'    {ms} -. "{e["rel"]}" .-> {mt}')
        else:
            lines.append(f'    {ms} -->|"{e["rel"]} x{e["count"]}"| {mt}')

    lines.extend(["```", ""])

    # Section 2: Top Entrypoint Call Trees
    call_adj: dict[str, list[str]] = defaultdict(list)
    for e in data["member_edges"]:
        if e["rel"] == "calls":
            call_adj[e["s"]].append(e["t"])

    lines.extend(["## 2. Chuỗi gọi hàm từ các Entrypoint chính (Depth ≤ 3)", ""])
    for ep_id in data["entrypoints"][:8]:
        ep = members_by_id.get(ep_id)
        if not ep:
            continue
        loc = f"{ep['sf']}:{ep['sl']}" if ep["sl"] else ep["sf"]
        lines.append(f"### `{ep['label']}` ({loc})")
        lines.append("")
        lines.append("```text")

        def walk_tree(nid: str, depth: int, path_seen: set[str], prefix: str) -> None:
            node_lbl = members_by_id[nid]["label"] if nid in members_by_id else classes_by_id[nid]["label"]
            n_sf = members_by_id[nid]["sf"] if nid in members_by_id else classes_by_id[nid]["sf"]
            n_sl = members_by_id[nid]["sl"] if nid in members_by_id else classes_by_id[nid]["sl"]
            loc_str = f" [{n_sf}:{n_sl}]" if n_sl else f" [{n_sf}]"
            lines.append(f"{prefix}{node_lbl}{loc_str}")
            if depth >= 3:
                return
            callees = call_adj.get(nid, [])
            for child in callees[:12]:
                if child in path_seen:
                    c_lbl = members_by_id[child]["label"] if child in members_by_id else classes_by_id[child]["label"]
                    lines.append(f"{prefix}  └─ {c_lbl} [loop]")
                else:
                    walk_tree(child, depth + 1, path_seen | {child}, prefix + "  └─ ")
            if len(callees) > 12:
                lines.append(f"{prefix}  └─ ... (+{len(callees) - 12} callees)")

        walk_tree(ep_id, 0, {ep_id}, "")
        lines.extend(["```", ""])

    # Section 3: Class -> Methods -> Calls directory
    lines.extend(["## 3. Danh mục Class → Methods & Calls", ""])
    for c in sorted(data["classes"], key=lambda x: (x["sf"], x["label"].lower())):
        bases_str = f" : {', '.join(c['bases'])}" if c["bases"] else ""
        lines.append(f"### `{c['label']}`{bases_str} — `{c['sf']}`")
        if not c["members"]:
            lines.append("- *(Không có method nội bộ được gọi/định nghĩa)*")
        for mid in c["members"]:
            m = members_by_id[mid]
            callees = [
                members_by_id[t]["label"] if t in members_by_id else classes_by_id[t]["label"]
                for t in call_adj.get(mid, [])
                if t in members_by_id or t in classes_by_id
            ]
            loc = f":{m['sl']}" if m["sl"] else ""
            if callees:
                shown = ", ".join(f"`{x}`" for x in callees[:8])
                extra = f" (+{len(callees) - 8})" if len(callees) > 8 else ""
                lines.append(f"- `{m['short']}` ({m['kind']}{loc}) → gọi {shown}{extra}")
            else:
                lines.append(f"- `{m['short']}` ({m['kind']}{loc}) *(in: {m['inCalls']})*")
        lines.append("")

    out_path.write_text("\n".join(lines), encoding="utf-8")


def escape_html_text(s: str) -> str:
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_workflow_html(data: dict, out_path: Path) -> None:
    json_str = json.dumps(data, ensure_ascii=False)
    json_str = json_str.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    html_template = r"""<!DOCTYPE html>
<html lang="vi" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__</title>
<style>
  :root[data-theme="dark"] {
    --bg: #0f141c;
    --bg-panel: #161d29;
    --bg-elev: #1e2736;
    --bg-hover: #263245;
    --border: #2a3547;
    --text: #e6edf7;
    --text-muted: #93a4bd;
    --accent: #58a6ff;
    --accent-soft: rgba(88, 166, 255, 0.16);
    --caller: #39c5cf;
    --callee: #3fb950;
    --card-bg: #17202e;
    --card-stroke: #32425b;
    --row-bg: #1d2738;
    --row-hover: #26344a;
    --edge-call: #5f7899;
    --edge-inh: #a371f7;
    --edge-ref: #526178;
    --edge-loop: #d29922;
    --lbl-bg: #121923;
    --match-bg: #453311;
    --match-stroke: #f0b429;
    --shadow: 0 8px 24px rgba(0, 0, 0, 0.45);
  }
  :root[data-theme="light"] {
    --bg: #f6f8fb;
    --bg-panel: #ffffff;
    --bg-elev: #eef2f7;
    --bg-hover: #e2e8f0;
    --border: #d5deea;
    --text: #172030;
    --text-muted: #5a6b82;
    --accent: #0969da;
    --accent-soft: rgba(9, 105, 218, 0.12);
    --caller: #0891b2;
    --callee: #16a34a;
    --card-bg: #ffffff;
    --card-stroke: #cbd5e1;
    --row-bg: #f8fafc;
    --row-hover: #e2e8f0;
    --edge-call: #64748b;
    --edge-inh: #7c3aed;
    --edge-ref: #94a3b8;
    --edge-loop: #d97706;
    --lbl-bg: #ffffff;
    --match-bg: #fff8db;
    --match-stroke: #d97706;
    --shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; width: 100%; height: 100%; overflow: hidden;
    background: var(--bg); color: var(--text);
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
  }
  .app { display: flex; flex-direction: column; width: 100%; height: 100%; }
  .toolbar {
    display: flex; flex-wrap: wrap; align-items: center; gap: 8px;
    padding: 8px 12px; background: var(--bg-panel); border-bottom: 1px solid var(--border);
    z-index: 10;
  }
  .brand { font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; margin-right: 2px; }
  .brand .dot { width: 9px; height: 9px; border-radius: 50%; background: var(--accent); display: inline-block; }
  .stats-pill {
    font-size: 11px; color: var(--text-muted); background: var(--bg-elev);
    border: 1px solid var(--border); border-radius: 999px; padding: 3px 9px;
  }
  .sep { width: 1px; height: 22px; background: var(--border); margin: 0 2px; }
  .seg {
    display: inline-flex; background: var(--bg-elev); border: 1px solid var(--border);
    border-radius: 6px; padding: 2px; gap: 2px;
  }
  .seg button, .btn {
    background: transparent; color: var(--text-muted); border: 1px solid transparent;
    border-radius: 5px; padding: 4px 9px; cursor: pointer; font-size: 12px; font-weight: 500;
  }
  .seg button.active { background: var(--accent); color: #ffffff; }
  .btn { background: var(--bg-elev); border-color: var(--border); color: var(--text); }
  .btn:hover, .seg button:not(.active):hover { background: var(--bg-hover); color: var(--text); }
  .btn.active-toggle { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  select.ctrl {
    background: var(--bg-elev); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 4px 8px; font-size: 12px; max-width: 310px; outline: none;
  }
  .search-wrap { position: relative; display: flex; align-items: center; }
  .search-wrap input {
    background: var(--bg-elev); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 5px 54px 5px 10px; width: 200px; font-size: 12px; outline: none;
  }
  .search-wrap input:focus { border-color: var(--accent); }
  .search-count { position: absolute; right: 8px; font-size: 11px; color: var(--text-muted); pointer-events: none; }
  label.chk {
    display: inline-flex; align-items: center; gap: 4px; font-size: 12px;
    color: var(--text-muted); cursor: pointer; user-select: none;
  }
  .hidden-ctrl { display: none !important; }
  .spacer { flex: 1; }

  .main { position: relative; flex: 1; display: flex; overflow: hidden; }
  #canvas-wrap { flex: 1; position: relative; overflow: hidden; cursor: grab; }
  #canvas-wrap.dragging { cursor: grabbing; }
  svg#wf-svg { width: 100%; height: 100%; display: block; user-select: none; }

  .edge-path { fill: none; stroke-width: 1.5; stroke-opacity: 0.55; transition: stroke-opacity 0.12s, stroke-width 0.12s; }
  .edge-path.calls { stroke: var(--edge-call); }
  .edge-path.inherits, .edge-path.implements { stroke: var(--edge-inh); stroke-dasharray: 5 3; }
  .edge-path.references { stroke: var(--edge-ref); stroke-dasharray: 2 3; stroke-opacity: 0.4; }
  .edge-path.loop { stroke: var(--edge-loop); stroke-dasharray: 5 3; stroke-opacity: 0.8; }
  .edge-path.hl-out { stroke: var(--callee); stroke-width: 2.3; stroke-opacity: 1; }
  .edge-path.hl-in { stroke: var(--caller); stroke-width: 2.3; stroke-opacity: 1; }
  .edge-path.dim { stroke-opacity: 0.08; }

  .edge-lbl-bg { fill: var(--lbl-bg); stroke: var(--border); stroke-width: 1; rx: 4; ry: 4; }
  .edge-lbl-txt { fill: var(--text-muted); font-size: 10px; text-anchor: middle; dominant-baseline: central; pointer-events: none; }

  .cls-card { cursor: pointer; }
  .cls-card .box { fill: var(--card-bg); stroke: var(--card-stroke); stroke-width: 1.4; rx: 8; ry: 8; }
  .cls-card:hover .box { stroke: var(--accent); }
  .cls-card.selected .box { stroke: var(--accent); stroke-width: 2.3; }
  .cls-card.hl-in .box { stroke: var(--caller); stroke-width: 2; }
  .cls-card.hl-out .box { stroke: var(--callee); stroke-width: 2; }
  .cls-card.matched .box { fill: var(--match-bg); stroke: var(--match-stroke); stroke-width: 2; }
  .cls-card.dim { opacity: 0.25; }
  .cls-title { fill: var(--text); font-size: 13px; font-weight: 700; dominant-baseline: central; pointer-events: none; }
  .cls-sub { fill: var(--text-muted); font-size: 10.5px; dominant-baseline: central; pointer-events: none; }
  .cls-toggle-bg { fill: var(--bg-elev); stroke: var(--border); stroke-width: 1; rx: 999; ry: 999; cursor: pointer; }
  .cls-toggle-bg:hover { stroke: var(--accent); }
  .cls-toggle-txt { fill: var(--text); font-size: 10px; font-weight: 600; text-anchor: middle; dominant-baseline: central; pointer-events: none; }

  .m-row { cursor: pointer; }
  .m-row .m-bg { fill: var(--row-bg); stroke: transparent; stroke-width: 1; rx: 4; ry: 4; }
  .m-row:hover .m-bg { fill: var(--row-hover); stroke: var(--accent); }
  .m-row.selected .m-bg { fill: var(--accent-soft); stroke: var(--accent); stroke-width: 1.5; }
  .m-row.hl-in .m-bg { stroke: var(--caller); stroke-width: 1.4; }
  .m-row.hl-out .m-bg { stroke: var(--callee); stroke-width: 1.4; }
  .m-row.matched .m-bg { fill: var(--match-bg); stroke: var(--match-stroke); stroke-width: 1.4; }
  .m-txt { fill: var(--text); font-size: 11px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; dominant-baseline: central; pointer-events: none; }
  .m-meta { fill: var(--text-muted); font-size: 9.5px; text-anchor: end; dominant-baseline: central; pointer-events: none; }

  .zoom-hud {
    position: absolute; left: 12px; bottom: 12px; display: flex; gap: 4px;
    background: var(--bg-panel); border: 1px solid var(--border); border-radius: 8px;
    padding: 4px; box-shadow: var(--shadow);
  }
  .zoom-hud button {
    width: 28px; height: 26px; background: var(--bg-elev); color: var(--text);
    border: 1px solid var(--border); border-radius: 5px; cursor: pointer; font-weight: 600;
  }
  .zoom-hud button:hover { background: var(--bg-hover); }
  .zoom-hud .fit-btn { width: auto; padding: 0 9px; font-size: 11px; }

  .inspector {
    width: 390px; max-width: 45vw; background: var(--bg-panel); border-left: 1px solid var(--border);
    display: flex; flex-direction: column; overflow: hidden; box-shadow: var(--shadow); z-index: 5;
  }
  .inspector.hidden { display: none; }
  .insp-head {
    padding: 12px 14px; border-bottom: 1px solid var(--border);
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
  }
  .insp-title { font-weight: 700; font-size: 14px; word-break: break-word; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; }
  .insp-close {
    background: transparent; border: none; color: var(--text-muted); font-size: 18px;
    line-height: 1; cursor: pointer; padding: 2px 6px; border-radius: 4px;
  }
  .insp-close:hover { background: var(--bg-hover); color: var(--text); }
  .insp-body { padding: 12px 14px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }
  .tag-row { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .tag {
    font-size: 11px; padding: 2px 8px; border-radius: 999px;
    background: var(--bg-elev); border: 1px solid var(--border); color: var(--text-muted);
  }
  .action-btn {
    background: var(--accent); color: #ffffff; border: none; border-radius: 6px;
    padding: 6px 10px; font-size: 12px; font-weight: 600; cursor: pointer; width: 100%;
  }
  .action-btn:hover { filter: brightness(1.08); }
  .kv { display: flex; flex-direction: column; gap: 5px; }
  .kv .k { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.4px; }
  .kv .v { font-size: 12px; color: var(--text); word-break: break-word; }
  .link-btn {
    display: flex; align-items: center; justify-content: space-between; gap: 8px; width: 100%;
    padding: 6px 8px; background: var(--bg-elev); border: 1px solid var(--border);
    border-radius: 6px; color: var(--text); cursor: pointer; text-align: left; font-size: 11.5px;
  }
  .link-btn:hover { border-color: var(--accent); background: var(--bg-hover); }
  .link-name { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .link-meta { font-size: 10px; padding: 2px 6px; border-radius: 4px; flex-shrink: 0; background: var(--accent-soft); color: var(--accent); }
  .link-meta.in { color: var(--caller); background: rgba(57, 197, 207, 0.14); }
  .link-meta.out { color: var(--callee); background: rgba(63, 185, 80, 0.14); }
</style>
</head>
<body>
<div class="app">
  <div class="toolbar">
    <div class="brand"><span class="dot"></span>__PAGE_TITLE__</div>
    <span class="stats-pill" id="stats-pill"></span>
    <div class="sep"></div>
    <div class="seg" role="group" aria-label="Chế độ xem">
      <button id="view-class" class="active">Class &amp; Method Flow</button>
      <button id="view-trace">Trace Call-Tree</button>
    </div>

    <div id="ctrl-class-group" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
      <button class="btn" id="btn-exp-all">Mở tất cả Method</button>
      <button class="btn" id="btn-col-all">Thu gọn Method</button>
      <label class="chk"><input type="checkbox" id="chk-calls" checked />calls</label>
      <label class="chk"><input type="checkbox" id="chk-inh" checked />inherits/impl</label>
      <label class="chk"><input type="checkbox" id="chk-refs" />references</label>
      <button class="btn" id="btn-isolate" title="Chỉ hiển thị chuỗi liên quan nút đang chọn">Chỉ hiện chuỗi đang chọn</button>
    </div>

    <div id="ctrl-trace-group" class="hidden-ctrl" style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
      <select class="ctrl" id="trace-root-select" title="Chọn method gốc"></select>
      <select class="ctrl" id="trace-dir-select" title="Hướng truy vết">
        <option value="out">Gọi đi (Downstream)</option>
        <option value="in">Ai gọi nó (Upstream)</option>
      </select>
      <select class="ctrl" id="trace-depth-select" title="Độ sâu tối đa">
        <option value="2">Depth 2</option>
        <option value="3">Depth 3</option>
        <option value="4" selected>Depth 4</option>
        <option value="5">Depth 5</option>
        <option value="6">Depth 6</option>
      </select>
    </div>

    <div class="search-wrap">
      <input id="search-input" type="text" placeholder="Tìm class, method, file..." />
      <span class="search-count" id="search-count"></span>
    </div>
    <div class="spacer"></div>
    <button class="btn" id="btn-theme">Sáng / Tối</button>
  </div>

  <div class="main">
    <div id="canvas-wrap">
      <svg id="wf-svg">
        <defs>
          <marker id="arr-call" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--edge-call)" />
          </marker>
          <marker id="arr-inh" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--edge-inh)" />
          </marker>
          <marker id="arr-ref" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5.5" markerHeight="5.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--edge-ref)" />
          </marker>
          <marker id="arr-in" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--caller)" />
          </marker>
          <marker id="arr-out" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--callee)" />
          </marker>
          <marker id="arr-loop" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="var(--edge-loop)" />
          </marker>
        </defs>
        <g id="viewport"></g>
      </svg>
      <div class="zoom-hud">
        <button id="zoom-out" title="Thu nhỏ">−</button>
        <button id="zoom-fit" class="fit-btn" title="Vừa màn hình">Fit</button>
        <button id="zoom-in" title="Phóng to">+</button>
      </div>
    </div>
    <aside class="inspector hidden" id="inspector">
      <div class="insp-head">
        <div class="insp-title" id="insp-title"></div>
        <button class="insp-close" id="insp-close" title="Đóng">×</button>
      </div>
      <div class="insp-body" id="insp-body"></div>
    </aside>
  </div>
</div>

<script id="workflow-data" type="application/json">__WORKFLOW_JSON__</script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById('workflow-data').textContent);
  const PALETTE = ['#58a6ff', '#3fb950', '#d29922', '#f778ba', '#a371f7', '#39c5cf', '#ffa657'];

  const clsMap = new Map(DATA.classes.map(c => [c.id, c]));
  const memMap = new Map(DATA.members.map(m => [m.id, m]));
  const groupColors = new Map();
  let gIdx = 0;
  for (const c of DATA.classes) {
    if (!groupColors.has(c.group)) groupColors.set(c.group, PALETTE[gIdx++ % PALETTE.length]);
  }

  // Adjacency indexes for fast lookup
  const memOut = new Map(DATA.members.map(m => [m.id, []]));
  const memIn = new Map(DATA.members.map(m => [m.id, []]));
  const clsOut = new Map(DATA.classes.map(c => [c.id, []]));
  const clsIn = new Map(DATA.classes.map(c => [c.id, []]));

  for (const e of DATA.member_edges) {
    if (memOut.has(e.s)) memOut.get(e.s).push(e);
    if (memIn.has(e.t)) memIn.get(e.t).push(e);
  }
  for (const e of DATA.class_edges) {
    if (clsOut.has(e.s)) clsOut.get(e.s).push(e);
    if (clsIn.has(e.t)) clsIn.get(e.t).push(e);
  }

  // Classes with at least one calls/inherits/implements edge; DTOs/Enums fall back to showing references
  const callConnected = new Set();
  for (const e of DATA.class_edges) {
    if (e.rel === 'calls' || e.rel === 'inherits' || e.rel === 'implements') {
      callConnected.add(e.s);
      callConnected.add(e.t);
    }
  }

  let state = {
    view: 'class', // 'class' | 'trace'
    expandedClasses: new Set(),
    showCalls: true,
    showInh: true,
    showRefs: false,
    isolate: false,
    selectedId: null, // class id or member id
    search: '',
    matchIds: new Set(),
    traceRoot: DATA.entrypoints[0] || (DATA.members[0] ? DATA.members[0].id : null),
    traceDir: 'out',
    traceDepth: 4,
    transform: { x: 40, y: 40, k: 1 },
  };

  const viewport = document.getElementById('viewport');
  const canvasWrap = document.getElementById('canvas-wrap');
  const statsPill = document.getElementById('stats-pill');
  const searchInput = document.getElementById('search-input');
  const searchCount = document.getElementById('search-count');
  const inspector = document.getElementById('inspector');
  const inspTitle = document.getElementById('insp-title');
  const inspBody = document.getElementById('insp-body');
  const traceSelect = document.getElementById('trace-root-select');

  statsPill.textContent = `${DATA.stats.classes} classes · ${DATA.stats.methods} methods · ${DATA.stats.calls} calls`;

  // Populate Trace selector: Entrypoints first, then remaining methods with calls
  (function initTraceSelect() {
    const epSet = new Set(DATA.entrypoints);
    const ordered = [
      ...DATA.entrypoints.map(id => memMap.get(id)).filter(Boolean),
      ...DATA.members.filter(m => !epSet.has(m.id) && (m.outCalls > 0 || m.inCalls > 0))
        .sort((a, b) => (b.outCalls + b.inCalls) - (a.outCalls + a.inCalls) || a.label.localeCompare(b.label)),
    ];
    for (const m of ordered) {
      const opt = document.createElement('option');
      opt.value = m.id;
      const prefix = epSet.has(m.id) ? '★ ' : '';
      opt.textContent = `${prefix}${m.label} (out:${m.outCalls} / in:${m.inCalls})`;
      if (m.id === state.traceRoot) opt.selected = true;
      traceSelect.appendChild(opt);
    }
  })();

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  }

  function applyTransform() {
    const { x, y, k } = state.transform;
    viewport.setAttribute('transform', `translate(${x},${y}) scale(${k})`);
  }

  function escapeHtml(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function trunc(s, n) {
    return s.length > n ? s.slice(0, n - 1) + '…' : s;
  }

  function edgeVisible(rel, sc, tc) {
    if (rel === 'calls') return state.showCalls;
    if (rel === 'inherits' || rel === 'implements') return state.showInh;
    if (rel === 'references') return state.showRefs || !callConnected.has(sc) || !callConnected.has(tc);
    return false;
  }

  function computeClassLayers() {
    const ids = DATA.classes.map(c => c.id);
    const adj = new Map(ids.map(id => [id, new Set()]));
    for (const e of DATA.class_edges) {
      const isDtoRef = e.rel === 'references' && (!callConnected.has(e.s) || !callConnected.has(e.t));
      if ((e.rel === 'calls' || isDtoRef) && adj.has(e.s) && adj.has(e.t)) {
        adj.get(e.s).add(e.t);
      }
    }
    // Break cycles via DFS state (0 unvisited, 1 visiting, 2 done)
    const color = new Map(ids.map(id => [id, 0]));
    const dagOut = new Map(ids.map(id => [id, []]));
    const indeg = new Map(ids.map(id => [id, 0]));

    const rootsFirst = [...ids].sort((a, b) => {
      const ca = clsMap.get(a), cb = clsMap.get(b);
      const inA = (clsIn.get(a) || []).filter(e => e.rel === 'calls').length;
      const inB = (clsIn.get(b) || []).filter(e => e.rel === 'calls').length;
      return inA - inB || ca.label.localeCompare(cb.label);
    });

    function dfs(u) {
      color.set(u, 1);
      for (const v of adj.get(u)) {
        if (color.get(v) === 1) continue; // skip back-edge
        dagOut.get(u).push(v);
        indeg.set(v, indeg.get(v) + 1);
        if (color.get(v) === 0) dfs(v);
      }
      color.set(u, 2);
    }
    for (const id of rootsFirst) if (color.get(id) === 0) dfs(id);

    const layer = new Map(ids.map(id => [id, 0]));
    const q = ids.filter(id => indeg.get(id) === 0);
    let head = 0;
    while (head < q.length) {
      const u = q[head++];
      for (const v of dagOut.get(u)) {
        layer.set(v, Math.max(layer.get(v), layer.get(u) + 1));
        indeg.set(v, indeg.get(v) - 1);
        if (indeg.get(v) === 0) q.push(v);
      }
    }
    return layer;
  }

  function renderClassView() {
    viewport.innerHTML = '';

    // Determine highlighted set when a class or method is selected
    const hlInNodes = new Set();
    const hlOutNodes = new Set();
    const activeSet = new Set();

    if (state.selectedId) {
      activeSet.add(state.selectedId);
      if (clsMap.has(state.selectedId)) {
        const cid = state.selectedId;
        for (const e of (clsIn.get(cid) || [])) if (edgeVisible(e.rel, e.s, e.t)) { hlInNodes.add(e.s); activeSet.add(e.s); }
        for (const e of (clsOut.get(cid) || [])) if (edgeVisible(e.rel, e.s, e.t)) { hlOutNodes.add(e.t); activeSet.add(e.t); }
      } else if (memMap.has(state.selectedId)) {
        const m = memMap.get(state.selectedId);
        activeSet.add(m.cls);
        for (const e of (memIn.get(m.id) || [])) if (edgeVisible(e.rel, e.sc, e.tc)) { hlInNodes.add(e.s); hlInNodes.add(e.sc); activeSet.add(e.s); activeSet.add(e.sc); }
        for (const e of (memOut.get(m.id) || [])) if (edgeVisible(e.rel, e.sc, e.tc)) { hlOutNodes.add(e.t); hlOutNodes.add(e.tc); activeSet.add(e.t); activeSet.add(e.tc); }
      }
    }

    const visibleClasses = DATA.classes.filter(c => !state.isolate || !state.selectedId || activeSet.has(c.id));
    const visClsIds = new Set(visibleClasses.map(c => c.id));
    const layers = computeClassLayers();
    const groups = new Map();
    for (const c of visibleClasses) {
      const l = layers.get(c.id) || 0;
      if (!groups.has(l)) groups.set(l, []);
      groups.get(l).push(c);
    }

    const CARD_W = 248;
    const HDR_H = 54;
    const ROW_H = 22;
    const PAD_BOT = 10;
    const GAP_X = 96;
    const GAP_Y = 24;

    const sortedLayers = Array.from(groups.keys()).sort((a, b) => a - b);
    const colHeights = new Map();
    for (const l of sortedLayers) {
      const arr = groups.get(l).sort((a, b) => a.group.localeCompare(b.group) || a.label.localeCompare(b.label));
      let hTotal = 0;
      for (const c of arr) {
        const isExp = state.expandedClasses.has(c.id);
        c._isExp = isExp;
        c._w = CARD_W;
        c._h = isExp && c.members.length > 0 ? HDR_H + c.members.length * ROW_H + PAD_BOT : HDR_H;
        hTotal += c._h;
      }
      hTotal += Math.max(0, arr.length - 1) * GAP_Y;
      colHeights.set(l, hTotal);
    }
    const maxColH = Math.max(...Array.from(colHeights.values()), 200);

    const anchorMap = new Map(); // id -> { xLeft, xRight, y, clsId }
    sortedLayers.forEach((l, colIdx) => {
      const arr = groups.get(l);
      let y = (maxColH - colHeights.get(l)) / 2;
      const x = colIdx * (CARD_W + GAP_X);
      for (const c of arr) {
        c._x = x;
        c._y = y;
        c._layer = l;
        anchorMap.set(c.id, { xLeft: x, xRight: x + CARD_W, y: y + HDR_H / 2, clsId: c.id });
        if (c._isExp) {
          c.members.forEach((mid, mi) => {
            const ry = y + HDR_H + mi * ROW_H + ROW_H / 2;
            anchorMap.set(mid, { xLeft: x + 8, xRight: x + CARD_W - 8, y: ry, clsId: c.id });
          });
        }
        y += c._h + GAP_Y;
      }
    });

    // Build edges to render:
    // If a member is selected OR both endpoint classes are expanded -> render member-level edges (calls/inh/ref);
    // Otherwise aggregate to class-level edges for clean overview.
    const edgesToDraw = [];
    const memberLevelMode = (state.selectedId && memMap.has(state.selectedId)) || state.expandedClasses.size > 0;
    const aggregatedSkipPairs = new Set();

    if (memberLevelMode) {
      for (const e of DATA.member_edges) {
        if (!edgeVisible(e.rel, e.sc, e.tc)) continue;
        if (!visClsIds.has(e.sc) || !visClsIds.has(e.tc)) continue;
        const sExp = state.expandedClasses.has(e.sc);
        const tExp = state.expandedClasses.has(e.tc);
        const touchesSelected = state.selectedId && (e.s === state.selectedId || e.t === state.selectedId || e.sc === state.selectedId || e.tc === state.selectedId);
        if (sExp || tExp || touchesSelected) {
          const sa = anchorMap.get(e.s) || anchorMap.get(e.sc);
          const ta = anchorMap.get(e.t) || anchorMap.get(e.tc);
          if (!sa || !ta) continue;
          const isOut = state.selectedId && (e.s === state.selectedId || (!memMap.has(state.selectedId) && e.sc === state.selectedId));
          const isIn = state.selectedId && (e.t === state.selectedId || (!memMap.has(state.selectedId) && e.tc === state.selectedId));
          edgesToDraw.push({
            sa, ta, sc: e.sc, tc: e.tc, rel: e.rel, label: '',
            hl: isOut ? 'hl-out' : (isIn ? 'hl-in' : ''),
          });
          aggregatedSkipPairs.add(`${e.sc}|${e.tc}|${e.rel}`);
        }
      }
    }

    for (const e of DATA.class_edges) {
      if (!edgeVisible(e.rel, e.s, e.t)) continue;
      if (!visClsIds.has(e.s) || !visClsIds.has(e.t)) continue;
      if (aggregatedSkipPairs.has(`${e.s}|${e.t}|${e.rel}`)) continue;
      const sa = anchorMap.get(e.s);
      const ta = anchorMap.get(e.t);
      if (!sa || !ta) continue;
      const isOut = state.selectedId === e.s || (memMap.has(state.selectedId) && memMap.get(state.selectedId).cls === e.s);
      const isIn = state.selectedId === e.t || (memMap.has(state.selectedId) && memMap.get(state.selectedId).cls === e.t);
      edgesToDraw.push({
        sa, ta, sc: e.s, tc: e.t, rel: e.rel,
        label: e.count > 1 ? `×${e.count}` : '',
        hl: isOut ? 'hl-out' : (isIn ? 'hl-in' : ''),
      });
    }

    // Draw edges
    const gEdges = svgEl('g');
    const gLabels = svgEl('g');
    let loopIdx = 0;

    for (const ed of edgesToDraw) {
      const sCls = clsMap.get(ed.sc);
      const tCls = clsMap.get(ed.tc);
      const sameCol = sCls === tCls || (sCls._x === tCls._x);
      const backward = sCls._x > tCls._x;

      let d, lx, ly;
      if (ed.sc === ed.tc) {
        // Intra-class method call arc on right edge
        const x = ed.sa.xRight;
        const y1 = ed.sa.y;
        const y2 = ed.ta.y;
        const arch = x + 36 + Math.min(48, Math.abs(y2 - y1) * 0.2);
        d = `M ${x} ${y1} C ${arch} ${y1}, ${arch} ${y2}, ${x} ${y2}`;
        lx = arch; ly = (y1 + y2) / 2;
      } else if (backward || sameCol) {
        const x1 = backward ? ed.sa.xLeft : ed.sa.xRight;
        const x2 = backward ? ed.ta.xRight : ed.ta.xRight;
        const y1 = ed.sa.y;
        const y2 = ed.ta.y;
        const sign = (loopIdx++ % 2 === 0) ? -1 : 1;
        const dx = sameCol ? 48 : Math.min(90, Math.abs(x1 - x2) * 0.35);
        const mx = (x1 + x2) / 2 + (sameCol ? dx : 0);
        const cy = (y1 + y2) / 2 + sign * (sameCol ? 0 : 45);
        d = `M ${x1} ${y1} Q ${mx} ${cy}, ${x2} ${y2}`;
        lx = 0.25 * x1 + 0.5 * mx + 0.25 * x2;
        ly = 0.25 * y1 + 0.5 * cy + 0.25 * y2;
      } else {
        const x1 = ed.sa.xRight;
        const y1 = ed.sa.y;
        const x2 = ed.ta.xLeft;
        const y2 = ed.ta.y;
        const mx = (x1 + x2) / 2;
        d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
        lx = mx; ly = (y1 + y2) / 2;
      }

      const dimCls = (state.selectedId && !ed.hl) ? 'dim' : '';
      const marker = ed.hl === 'hl-out' ? 'url(#arr-out)'
        : ed.hl === 'hl-in' ? 'url(#arr-in)'
        : (ed.rel === 'inherits' || ed.rel === 'implements') ? 'url(#arr-inh)'
        : ed.rel === 'references' ? 'url(#arr-ref)'
        : 'url(#arr-call)';

      gEdges.appendChild(svgEl('path', {
        class: ['edge-path', ed.rel, ed.hl, dimCls].filter(Boolean).join(' '),
        d,
        'marker-end': marker,
      }));

      if (ed.label && (!state.selectedId || ed.hl)) {
        const w = Math.max(24, ed.label.length * 6.5 + 10);
        gLabels.appendChild(svgEl('rect', { class: 'edge-lbl-bg', x: lx - w / 2, y: ly - 8, width: w, height: 16 }));
        const lt = svgEl('text', { class: 'edge-lbl-txt', x: lx, y: ly });
        lt.textContent = ed.label;
        gLabels.appendChild(lt);
      }
    }
    viewport.appendChild(gEdges);
    viewport.appendChild(gLabels);

    // Draw Class Cards + expanded Member rows
    const gCards = svgEl('g');
    for (const c of visibleClasses) {
      const color = groupColors.get(c.group) || '#58a6ff';
      const isDim = state.selectedId && !activeSet.has(c.id);
      const clsState = state.selectedId === c.id ? 'selected'
        : hlInNodes.has(c.id) ? 'hl-in'
        : hlOutNodes.has(c.id) ? 'hl-out' : '';

      const g = svgEl('g', {
        class: [
          'cls-card',
          clsState,
          state.matchIds.has(c.id) ? 'matched' : '',
          isDim ? 'dim' : '',
        ].filter(Boolean).join(' '),
        transform: `translate(${c._x}, ${c._y})`,
      });

      g.appendChild(svgEl('rect', { class: 'box', x: 0, y: 0, width: c._w, height: c._h }));
      g.appendChild(svgEl('rect', { x: 0, y: 8, width: 4, height: HDR_H - 16, rx: 2, fill: color }));

      const baseTag = c.bases.length ? ` : ${c.bases[0]}` : '';
      const tTxt = svgEl('text', { class: 'cls-title', x: 12, y: 18 });
      tTxt.textContent = trunc(c.label + baseTag, 24);
      g.appendChild(tTxt);

      const sTxt = svgEl('text', { class: 'cls-sub', x: 12, y: 37 });
      sTxt.textContent = trunc(c.sf, 29);
      g.appendChild(sTxt);

      // Expand/Collapse methods badge
      if (c.members.length > 0) {
        const bw = 36;
        const bx = c._w - bw - 8;
        const tg = svgEl('g');
        tg.appendChild(svgEl('rect', { class: 'cls-toggle-bg', x: bx, y: 9, width: bw, height: 18 }));
        const tt = svgEl('text', { class: 'cls-toggle-txt', x: bx + bw / 2, y: 18 });
        tt.textContent = c._isExp ? `−${c.members.length}` : `+${c.members.length}`;
        tg.appendChild(tt);
        tg.addEventListener('click', (ev) => {
          ev.stopPropagation();
          if (state.expandedClasses.has(c.id)) state.expandedClasses.delete(c.id);
          else state.expandedClasses.add(c.id);
          render();
        });
        g.appendChild(tg);
      }

      if (c._isExp) {
        g.appendChild(svgEl('line', { x1: 8, y1: HDR_H - 2, x2: c._w - 8, y2: HDR_H - 2, stroke: 'var(--border)', 'stroke-width': 1 }));
        c.members.forEach((mid, mi) => {
          const m = memMap.get(mid);
          const ry = HDR_H + mi * ROW_H;
          const mState = state.selectedId === mid ? 'selected'
            : hlInNodes.has(mid) ? 'hl-in'
            : hlOutNodes.has(mid) ? 'hl-out' : '';
          const mg = svgEl('g', {
            class: ['m-row', mState, state.matchIds.has(mid) ? 'matched' : ''].filter(Boolean).join(' '),
            transform: `translate(8, ${ry})`,
          });
          mg.appendChild(svgEl('rect', { class: 'm-bg', x: 0, y: 1, width: c._w - 16, height: ROW_H - 2 }));
          const mTxt = svgEl('text', { class: 'm-txt', x: 7, y: ROW_H / 2 });
          mTxt.textContent = trunc(m.short, 23);
          mg.appendChild(mTxt);
          const metaTxt = svgEl('text', { class: 'm-meta', x: c._w - 22, y: ROW_H / 2 });
          metaTxt.textContent = `${m.inCalls}→${m.outCalls}`;
          mg.appendChild(metaTxt);
          mg.addEventListener('click', (ev) => {
            ev.stopPropagation();
            selectNode(mid);
          });
          g.appendChild(mg);
        });
      }

      g.addEventListener('click', (ev) => {
        ev.stopPropagation();
        selectNode(c.id);
      });
      gCards.appendChild(g);
    }
    viewport.appendChild(gCards);
    applyTransform();
  }

  function renderTraceView() {
    viewport.innerHTML = '';
    const rootId = state.traceRoot;
    if (!rootId || (!memMap.has(rootId) && !clsMap.has(rootId))) return;

    const adj = new Map();
    for (const e of DATA.member_edges) {
      if (e.rel !== 'calls') continue;
      const u = state.traceDir === 'out' ? e.s : e.t;
      const v = state.traceDir === 'out' ? e.t : e.s;
      if (!adj.has(u)) adj.set(u, []);
      adj.get(u).push(v);
    }

    // Build tree (breaking cycles with [loop], capping repeated branches after depth/fanout)
    let uidCounter = 0;
    const seenGlobally = new Set();
    function buildSubtree(nodeId, depth, pathSet) {
      const m = memMap.get(nodeId);
      const c = clsMap.get(nodeId);
      const tNode = {
        uid: `tn_${uidCounter++}`,
        nodeId,
        label: m ? m.short : (c ? c.label : nodeId),
        sub: m ? `${m.clsLabel}${m.sl ? ' · ' + m.sl : ''}` : (c ? c.sf : ''),
        group: m ? clsMap.get(m.cls).group : (c ? c.group : 'Root'),
        depth,
        isLoop: false,
        isRef: false,
        children: [],
      };
      if (depth >= state.traceDepth) return tNode;
      const nexts = (adj.get(nodeId) || []).slice(0, 18);
      for (const nxt of nexts) {
        if (pathSet.has(nxt)) {
          const nm = memMap.get(nxt), nc = clsMap.get(nxt);
          tNode.children.push({
            uid: `tn_${uidCounter++}`,
            nodeId: nxt,
            label: (nm ? nm.short : (nc ? nc.label : nxt)) + ' [loop]',
            sub: nm ? nm.clsLabel : '',
            group: nm ? clsMap.get(nm.cls).group : 'Root',
            depth: depth + 1,
            isLoop: true,
            isRef: false,
            children: [],
          });
        } else if (seenGlobally.has(nxt) && depth >= 1) {
          const nm = memMap.get(nxt), nc = clsMap.get(nxt);
          tNode.children.push({
            uid: `tn_${uidCounter++}`,
            nodeId: nxt,
            label: (nm ? nm.short : (nc ? nc.label : nxt)) + ' ↗',
            sub: nm ? `${nm.clsLabel} (đã vẽ nhánh khác)` : '',
            group: nm ? clsMap.get(nm.cls).group : 'Root',
            depth: depth + 1,
            isLoop: false,
            isRef: true,
            children: [],
          });
        } else {
          seenGlobally.add(nxt);
          const nextPath = new Set(pathSet);
          nextPath.add(nxt);
          tNode.children.push(buildSubtree(nxt, depth + 1, nextPath));
        }
      }
      return tNode;
    }
    seenGlobally.add(rootId);
    const treeRoot = buildSubtree(rootId, 0, new Set([rootId]));

    // Layout tidy horizontal tree
    const CARD_W = 228;
    const CARD_H = 50;
    const GAP_X = 76;
    const GAP_Y = 16;
    let cursorY = 0;
    const flatNodes = [];
    const flatLinks = [];

    function assign(node) {
      node._x = node.depth * (CARD_W + GAP_X);
      if (node.children.length === 0) {
        node._y = cursorY;
        cursorY += CARD_H + GAP_Y;
      } else {
        for (const ch of node.children) {
          assign(ch);
          flatLinks.push({ s: node, t: ch });
        }
        node._y = (node.children[0]._y + node.children[node.children.length - 1]._y) / 2;
      }
      flatNodes.push(node);
    }
    assign(treeRoot);

    const gLinks = svgEl('g');
    for (const lk of flatLinks) {
      const x1 = lk.s._x + CARD_W;
      const y1 = lk.s._y + CARD_H / 2;
      const x2 = lk.t._x;
      const y2 = lk.t._y + CARD_H / 2;
      const mx = (x1 + x2) / 2;
      const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
      const isLoop = lk.t.isLoop;
      gLinks.appendChild(svgEl('path', {
        class: ['edge-path', isLoop ? 'loop' : 'calls', state.selectedId === lk.s.nodeId || state.selectedId === lk.t.nodeId ? 'hl-out' : ''].filter(Boolean).join(' '),
        d,
        'marker-end': isLoop ? 'url(#arr-loop)' : 'url(#arr-call)',
      }));
    }
    viewport.appendChild(gLinks);

    const gNodes = svgEl('g');
    for (const n of flatNodes) {
      const color = groupColors.get(n.group) || '#58a6ff';
      const isMatch = state.matchIds.has(n.nodeId);
      const g = svgEl('g', {
        class: [
          'cls-card',
          state.selectedId === n.nodeId ? 'selected' : '',
          isMatch ? 'matched' : '',
        ].filter(Boolean).join(' '),
        transform: `translate(${n._x}, ${n._y})`,
      });
      g.appendChild(svgEl('rect', { class: 'box', x: 0, y: 0, width: CARD_W, height: CARD_H }));
      g.appendChild(svgEl('rect', { x: 0, y: 8, width: 4, height: CARD_H - 16, rx: 2, fill: n.isLoop ? '#d29922' : color }));

      const tTxt = svgEl('text', { class: 'cls-title', x: 12, y: 17, style: 'font-size:12px;font-family:ui-monospace,SFMono-Regular,Consolas,monospace;' });
      tTxt.textContent = trunc(n.label, 25);
      g.appendChild(tTxt);

      const sTxt = svgEl('text', { class: 'cls-sub', x: 12, y: 35 });
      sTxt.textContent = trunc(n.sub, 30);
      g.appendChild(sTxt);

      g.addEventListener('click', (ev) => {
        ev.stopPropagation();
        selectNode(n.nodeId);
      });
      gNodes.appendChild(g);
    }
    viewport.appendChild(gNodes);
    applyTransform();
  }

  function render() {
    if (state.view === 'class') renderClassView();
    else renderTraceView();
  }

  function selectNode(nodeId) {
    state.selectedId = nodeId;
    render();
    showInspector(nodeId);
  }

  function showInspector(nodeId) {
    inspector.classList.remove('hidden');
    if (clsMap.has(nodeId)) {
      const c = clsMap.get(nodeId);
      inspTitle.textContent = c.label;
      const incoming = (clsIn.get(c.id) || []).filter(e => edgeVisible(e.rel, e.s, e.t));
      const outgoing = (clsOut.get(c.id) || []).filter(e => edgeVisible(e.rel, e.s, e.t));

      inspBody.innerHTML = `
        <div class="tag-row">
          <span class="tag">${escapeHtml(c.group)}</span>
          <span class="tag">${c.members.length} members</span>
          ${c.bases.map(b => `<span class="tag">: ${escapeHtml(b)}</span>`).join('')}
        </div>
        <div class="kv">
          <span class="k">File nguồn</span>
          <div class="v">${escapeHtml(c.sf)}${c.sl ? ':' + escapeHtml(c.sl) : ''}</div>
        </div>
        <div class="kv">
          <span class="k">Class gọi vào (${incoming.length})</span>
          ${incoming.map(e => {
            const sc = clsMap.get(e.s);
            return `<button class="link-btn" data-nid="${escapeHtml(sc.id)}">
              <span class="link-name">${escapeHtml(sc.label)}</span>
              <span class="link-meta in">${escapeHtml(e.rel)} ×${e.count}</span>
            </button>`;
          }).join('') || '<div class="v" style="color:var(--text-muted)">Không có</div>'}
        </div>
        <div class="kv">
          <span class="k">Gọi tới Class (${outgoing.length})</span>
          ${outgoing.map(e => {
            const tc = clsMap.get(e.t);
            return `<button class="link-btn" data-nid="${escapeHtml(tc.id)}">
              <span class="link-name">${escapeHtml(tc.label)}</span>
              <span class="link-meta out">${escapeHtml(e.rel)} ×${e.count}</span>
            </button>`;
          }).join('') || '<div class="v" style="color:var(--text-muted)">Không có</div>'}
        </div>
        <div class="kv">
          <span class="k">Methods &amp; Members (${c.members.length})</span>
          ${c.members.map(mid => {
            const m = memMap.get(mid);
            return `<button class="link-btn" data-nid="${escapeHtml(m.id)}">
              <span class="link-name">${escapeHtml(m.short)}</span>
              <span class="link-meta">${m.inCalls}→${m.outCalls}</span>
            </button>`;
          }).join('') || '<div class="v" style="color:var(--text-muted)">Không có</div>'}
        </div>
      `;
    } else if (memMap.has(nodeId)) {
      const m = memMap.get(nodeId);
      const c = clsMap.get(m.cls);
      const callers = (memIn.get(m.id) || []).filter(e => edgeVisible(e.rel, e.sc, e.tc));
      const callees = (memOut.get(m.id) || []).filter(e => edgeVisible(e.rel, e.sc, e.tc));

      inspTitle.textContent = m.label;
      inspBody.innerHTML = `
        <div class="tag-row">
          <span class="tag">${escapeHtml(m.kind)}</span>
          <span class="tag">Callers: ${m.inCalls}</span>
          <span class="tag">Callees: ${m.outCalls}</span>
        </div>
        <button class="action-btn" id="btn-trace-from">Trace Call-Tree từ "${escapeHtml(m.short)}" →</button>
        <div class="kv">
          <span class="k">Thuộc Class / Vị trí</span>
          <button class="link-btn" data-nid="${escapeHtml(c.id)}">
            <span class="link-name">${escapeHtml(c.label)}</span>
            <span class="link-meta">${escapeHtml(m.sf)}${m.sl ? ':' + escapeHtml(m.sl) : ''}</span>
          </button>
        </div>
        <div class="kv">
          <span class="k">Được gọi bởi (${callers.length})</span>
          ${callers.map(e => {
            const sn = memMap.get(e.s) || clsMap.get(e.s);
            return `<button class="link-btn" data-nid="${escapeHtml(sn.id)}">
              <span class="link-name">${escapeHtml(sn.label)}</span>
              <span class="link-meta in">${escapeHtml(e.rel)}</span>
            </button>`;
          }).join('') || '<div class="v" style="color:var(--text-muted)">Không có</div>'}
        </div>
        <div class="kv">
          <span class="k">Gọi tới (${callees.length})</span>
          ${callees.map(e => {
            const tn = memMap.get(e.t) || clsMap.get(e.t);
            return `<button class="link-btn" data-nid="${escapeHtml(tn.id)}">
              <span class="link-name">${escapeHtml(tn.label)}</span>
              <span class="link-meta out">${escapeHtml(e.rel)}</span>
            </button>`;
          }).join('') || '<div class="v" style="color:var(--text-muted)">Không có</div>'}
        </div>
      `;

      const traceBtn = document.getElementById('btn-trace-from');
      if (traceBtn) {
        traceBtn.addEventListener('click', () => {
          state.traceRoot = m.id;
          if ([...traceSelect.options].some(o => o.value === m.id)) {
            traceSelect.value = m.id;
          } else {
            const opt = document.createElement('option');
            opt.value = m.id;
            opt.textContent = `${m.label} (out:${m.outCalls} / in:${m.inCalls})`;
            traceSelect.prepend(opt);
            traceSelect.value = m.id;
          }
          switchView('trace');
        });
      }
    }

    inspBody.querySelectorAll('.link-btn[data-nid]').forEach(btn => {
      btn.addEventListener('click', () => {
        const nid = btn.getAttribute('data-nid');
        if (memMap.has(nid) && state.view === 'class') {
          state.expandedClasses.add(memMap.get(nid).cls);
        }
        selectNode(nid);
      });
    });
  }

  function fitToView() {
    const rect = canvasWrap.getBoundingClientRect();
    const bbox = viewport.getBBox();
    if (!bbox.width || !bbox.height) return;
    const pad = 40;
    const scaleX = (rect.width - pad * 2) / bbox.width;
    const scaleY = (rect.height - pad * 2) / bbox.height;
    const k = Math.max(0.15, Math.min(1.1, Math.min(scaleX, scaleY)));
    state.transform.k = k;
    state.transform.x = (rect.width - bbox.width * k) / 2 - bbox.x * k;
    state.transform.y = (rect.height - bbox.height * k) / 2 - bbox.y * k;
    applyTransform();
  }

  function switchView(v) {
    state.view = v;
    document.getElementById('view-class').classList.toggle('active', v === 'class');
    document.getElementById('view-trace').classList.toggle('active', v === 'trace');
    document.getElementById('ctrl-class-group').classList.toggle('hidden-ctrl', v !== 'class');
    document.getElementById('ctrl-trace-group').classList.toggle('hidden-ctrl', v !== 'trace');
    render();
    fitToView();
    if (v === 'trace' && state.traceRoot) showInspector(state.traceRoot);
  }

  // Pan & Zoom
  let dragging = false, dragStart = { x: 0, y: 0 }, txStart = { x: 0, y: 0 };
  canvasWrap.addEventListener('mousedown', (ev) => {
    if (ev.button !== 0) return;
    dragging = true;
    canvasWrap.classList.add('dragging');
    dragStart = { x: ev.clientX, y: ev.clientY };
    txStart = { x: state.transform.x, y: state.transform.y };
  });
  window.addEventListener('mousemove', (ev) => {
    if (!dragging) return;
    state.transform.x = txStart.x + (ev.clientX - dragStart.x);
    state.transform.y = txStart.y + (ev.clientY - dragStart.y);
    applyTransform();
  });
  window.addEventListener('mouseup', () => {
    dragging = false;
    canvasWrap.classList.remove('dragging');
  });
  canvasWrap.addEventListener('wheel', (ev) => {
    ev.preventDefault();
    const rect = canvasWrap.getBoundingClientRect();
    const mx = ev.clientX - rect.left;
    const my = ev.clientY - rect.top;
    const factor = ev.deltaY < 0 ? 1.12 : 0.89;
    const newK = Math.max(0.12, Math.min(3.5, state.transform.k * factor));
    const ratio = newK / state.transform.k;
    state.transform.x = mx - (mx - state.transform.x) * ratio;
    state.transform.y = my - (my - state.transform.y) * ratio;
    state.transform.k = newK;
    applyTransform();
  }, { passive: false });
  canvasWrap.addEventListener('dblclick', fitToView);

  // Toolbar bindings
  document.getElementById('view-class').addEventListener('click', () => switchView('class'));
  document.getElementById('view-trace').addEventListener('click', () => switchView('trace'));
  document.getElementById('btn-exp-all').addEventListener('click', () => {
    DATA.classes.forEach(c => state.expandedClasses.add(c.id));
    render();
    fitToView();
  });
  document.getElementById('btn-col-all').addEventListener('click', () => {
    state.expandedClasses.clear();
    render();
    fitToView();
  });
  document.getElementById('chk-calls').addEventListener('change', (e) => { state.showCalls = e.target.checked; render(); });
  document.getElementById('chk-inh').addEventListener('change', (e) => { state.showInh = e.target.checked; render(); });
  document.getElementById('chk-refs').addEventListener('change', (e) => { state.showRefs = e.target.checked; render(); });
  document.getElementById('btn-isolate').addEventListener('click', (e) => {
    state.isolate = !state.isolate;
    e.target.classList.toggle('active-toggle', state.isolate);
    render();
    fitToView();
  });

  traceSelect.addEventListener('change', (e) => {
    state.traceRoot = e.target.value;
    state.selectedId = state.traceRoot;
    render();
    fitToView();
    showInspector(state.traceRoot);
  });
  document.getElementById('trace-dir-select').addEventListener('change', (e) => {
    state.traceDir = e.target.value;
    render();
    fitToView();
  });
  document.getElementById('trace-depth-select').addEventListener('change', (e) => {
    state.traceDepth = parseInt(e.target.value, 10) || 4;
    render();
    fitToView();
  });

  let searchTimer = null;
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      const q = searchInput.value.trim().toLowerCase();
      state.matchIds.clear();
      if (!q) {
        searchCount.textContent = '';
        render();
        return;
      }
      for (const c of DATA.classes) {
        if (c.label.toLowerCase().includes(q) || c.sf.toLowerCase().includes(q)) {
          state.matchIds.add(c.id);
        }
      }
      for (const m of DATA.members) {
        if (m.label.toLowerCase().includes(q) || m.short.toLowerCase().includes(q)) {
          state.matchIds.add(m.id);
          if (state.view === 'class') state.expandedClasses.add(m.cls);
        }
      }
      searchCount.textContent = `${state.matchIds.size} kq`;
      render();
    }, 150);
  });

  document.getElementById('zoom-in').addEventListener('click', () => {
    const rect = canvasWrap.getBoundingClientRect();
    const mx = rect.width / 2, my = rect.height / 2;
    const newK = Math.min(3.5, state.transform.k * 1.2);
    const ratio = newK / state.transform.k;
    state.transform.x = mx - (mx - state.transform.x) * ratio;
    state.transform.y = my - (my - state.transform.y) * ratio;
    state.transform.k = newK;
    applyTransform();
  });
  document.getElementById('zoom-out').addEventListener('click', () => {
    const rect = canvasWrap.getBoundingClientRect();
    const mx = rect.width / 2, my = rect.height / 2;
    const newK = Math.max(0.12, state.transform.k * 0.82);
    const ratio = newK / state.transform.k;
    state.transform.x = mx - (mx - state.transform.x) * ratio;
    state.transform.y = my - (my - state.transform.y) * ratio;
    state.transform.k = newK;
    applyTransform();
  });
  document.getElementById('zoom-fit').addEventListener('click', fitToView);
  document.getElementById('insp-close').addEventListener('click', () => inspector.classList.add('hidden'));
  document.getElementById('btn-theme').addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme');
    document.documentElement.setAttribute('data-theme', cur === 'dark' ? 'light' : 'dark');
  });

  render();
  fitToView();
})();
</script>
</body>
</html>
"""

    html_out = (
        html_template
        .replace("__PAGE_TITLE__", escape_html_text(data["title"]))
        .replace("__WORKFLOW_JSON__", json_str)
    )
    out_path.write_text(html_out, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Class & Method workflow.html and workflow.md from graphify graph.json")
    parser.add_argument("--graph", default="graphify-out/graph.json", help="Path to graph.json")
    parser.add_argument("--out-dir", default="graphify-out", help="Output directory")
    parser.add_argument("--title", default=None, help="Project title override")
    args = parser.parse_args()

    graph_path = Path(args.graph)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
    title = resolve_project_title(graph_path, out_dir, args.title)
    data = extract_code_workflow(graph_data, title)

    out_md = out_dir / "workflow.md"
    out_html = out_dir / "workflow.html"
    build_workflow_md(data, out_md)
    build_workflow_html(data, out_html)
    print(f"workflow.md written ({out_md})")
    print(f"workflow.html written ({out_html})")


if __name__ == "__main__":
    main()
