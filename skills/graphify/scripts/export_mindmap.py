#!/usr/bin/env python3
"""Generate interactive offline mindmap.html and mindmap.md from graphify-out/graph.json."""

import argparse
import json
from collections import defaultdict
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


def compute_degrees(raw_nodes: list, raw_links: list) -> list[int]:
    id_to_idx = {n["id"]: i for i, n in enumerate(raw_nodes)}
    deg = [0] * len(raw_nodes)
    for e in raw_links:
        s = id_to_idx.get(e.get("source"))
        t = id_to_idx.get(e.get("target"))
        if s is None or t is None:
            continue
        deg[s] += 1
        if s != t:
            deg[t] += 1
    return deg


def build_mindmap_md(title: str, raw_nodes: list, deg: list[int], out_path: Path) -> None:
    deg_by_id = {n["id"]: deg[i] for i, n in enumerate(raw_nodes)}
    internal = [n for n in raw_nodes if (n.get("source_file") or "").strip()]
    by_comm = defaultdict(list)
    comm_names = {}
    for n in internal:
        cid = n.get("community", -1)
        by_comm[cid].append(n)
        if cid not in comm_names and n.get("community_name"):
            comm_names[cid] = n["community_name"]

    sorted_comms = sorted(by_comm.items(), key=lambda kv: (-len(kv[1]), kv[0] if kv[0] is not None else 999999))

    lines = [f"# {title}", ""]
    for cid, cnodes in sorted_comms:
        cname = comm_names.get(cid, f"Community {cid}")
        lines.append(f"## Community {cid}: {cname} ({len(cnodes)})")
        by_file = defaultdict(list)
        for n in cnodes:
            by_file[n["source_file"]].append(n)
        for sf, fnodes in sorted(by_file.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            lines.append(f"### {sf}")
            fnodes_sorted = sorted(
                fnodes,
                key=lambda n: (-deg_by_id.get(n["id"], 0), (n.get("label") or "").lower()),
            )
            for n in fnodes_sorted:
                loc = (n.get("source_location") or "").strip()
                suffix = f" ({loc})" if loc else ""
                lines.append(f"- {n.get('label', n['id'])}{suffix}")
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


def build_mindmap_html(title: str, graph_data: dict, deg: list[int], out_path: Path) -> None:
    raw_nodes = graph_data.get("nodes", [])
    raw_links = graph_data.get("links", [])
    id_to_idx = {n["id"]: i for i, n in enumerate(raw_nodes)}

    compact_links = []
    for e in raw_links:
        s = id_to_idx.get(e.get("source"))
        t = id_to_idx.get(e.get("target"))
        if s is None or t is None:
            continue
        compact_links.append([
            s,
            t,
            e.get("relation") or "related",
            e.get("confidence") or "EXTRACTED",
        ])

    compact_nodes = []
    communities_set = set()
    for i, n in enumerate(raw_nodes):
        cid = n.get("community")
        if cid is not None:
            communities_set.add(cid)
        compact_nodes.append({
            "id": n["id"],
            "label": n.get("label") or n["id"],
            "c": cid if cid is not None else -1,
            "cn": n.get("community_name") or (f"Community {cid}" if cid is not None else "Unclustered"),
            "ft": n.get("file_type") or "code",
            "sf": n.get("source_file") or "",
            "sl": n.get("source_location") or "",
            "rat": n.get("rationale") or "",
            "orig": n.get("_origin") or "ast",
            "deg": deg[i],
        })

    payload = {
        "project": title,
        "stats": {
            "total_nodes": len(compact_nodes),
            "total_edges": len(compact_links),
            "communities_count": len(communities_set),
        },
        "nodes": compact_nodes,
        "links": compact_links,
    }

    json_str = json.dumps(payload, ensure_ascii=False)
    json_str = json_str.replace("</", "<\\/").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")

    html_template = r"""<!DOCTYPE html>
<html lang="vi" data-theme="dark">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__PAGE_TITLE__ — Mindmap</title>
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
    --match-bg: #513b12;
    --match-stroke: #f0b429;
    --pill-bg: #1b2433;
    --pill-stroke: #334259;
    --root-bg: #1e3a5f;
    --root-stroke: #58a6ff;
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
    --match-bg: #fff4cc;
    --match-stroke: #d97706;
    --pill-bg: #ffffff;
    --pill-stroke: #cbd5e1;
    --root-bg: #dbeafe;
    --root-stroke: #0969da;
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
  .brand { font-weight: 700; font-size: 14px; display: flex; align-items: center; gap: 6px; margin-right: 4px; }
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
    transition: background 0.15s, color 0.15s;
  }
  .seg button.active { background: var(--accent); color: #ffffff; }
  .btn { background: var(--bg-elev); border-color: var(--border); color: var(--text); }
  .btn:hover, .seg button:not(.active):hover { background: var(--bg-hover); color: var(--text); }
  .search-wrap { position: relative; display: flex; align-items: center; }
  .search-wrap input {
    background: var(--bg-elev); color: var(--text); border: 1px solid var(--border);
    border-radius: 6px; padding: 5px 68px 5px 10px; width: 220px; font-size: 12px; outline: none;
  }
  .search-wrap input:focus { border-color: var(--accent); }
  .search-count {
    position: absolute; right: 8px; font-size: 11px; color: var(--text-muted); pointer-events: none;
  }
  label.chk {
    display: inline-flex; align-items: center; gap: 5px; font-size: 12px;
    color: var(--text-muted); cursor: pointer; user-select: none;
  }
  .spacer { flex: 1; }

  .main { position: relative; flex: 1; display: flex; overflow: hidden; }
  #canvas-wrap { flex: 1; position: relative; overflow: hidden; cursor: grab; }
  #canvas-wrap.dragging { cursor: grabbing; }
  svg#mindmap-svg { width: 100%; height: 100%; display: block; user-select: none; }

  .mm-link { fill: none; stroke-opacity: 0.55; stroke-width: 1.6; transition: stroke-opacity 0.15s; }
  .mm-node { cursor: pointer; }
  .mm-node .pill {
    fill: var(--pill-bg); stroke: var(--pill-stroke); stroke-width: 1.3;
    transition: filter 0.12s, stroke 0.12s;
  }
  .mm-node.depth-0 .pill { fill: var(--root-bg); stroke: var(--root-stroke); stroke-width: 2; }
  .mm-node:hover .pill { filter: brightness(1.12); stroke: var(--accent); }
  .mm-node.selected .pill { stroke: var(--accent); stroke-width: 2.2; }
  .mm-node.matched .pill { fill: var(--match-bg); stroke: var(--match-stroke); stroke-width: 2; }
  .mm-node text.label {
    fill: var(--text); font-size: 12px; dominant-baseline: central;
    pointer-events: none;
  }
  .mm-node.depth-0 text.label { font-weight: 700; font-size: 14px; }
  .mm-node.depth-1 text.label { font-weight: 600; }
  .mm-node .badge-bg { stroke-width: 1.2; }
  .mm-node text.badge-txt {
    font-size: 10px; font-weight: 600; text-anchor: middle; dominant-baseline: central;
    pointer-events: none;
  }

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
    width: 340px; max-width: 42vw; background: var(--bg-panel); border-left: 1px solid var(--border);
    display: flex; flex-direction: column; overflow: hidden;
    box-shadow: var(--shadow); z-index: 5;
  }
  .inspector.hidden { display: none; }
  .insp-head {
    padding: 12px 14px; border-bottom: 1px solid var(--border);
    display: flex; align-items: flex-start; justify-content: space-between; gap: 8px;
  }
  .insp-title { font-weight: 700; font-size: 14px; word-break: break-word; }
  .insp-close {
    background: transparent; border: none; color: var(--text-muted); font-size: 18px;
    line-height: 1; cursor: pointer; padding: 2px 6px; border-radius: 4px;
  }
  .insp-close:hover { background: var(--bg-hover); color: var(--text); }
  .insp-body { padding: 12px 14px; overflow-y: auto; flex: 1; display: flex; flex-direction: column; gap: 12px; }
  .tag-row { display: flex; flex-wrap: wrap; gap: 6px; }
  .tag {
    font-size: 11px; padding: 2px 8px; border-radius: 999px;
    background: var(--bg-elev); border: 1px solid var(--border); color: var(--text-muted);
  }
  .kv { display: flex; flex-direction: column; gap: 3px; }
  .kv .k { font-size: 11px; color: var(--text-muted); text-transform: uppercase; letter-spacing: 0.4px; }
  .kv .v { font-size: 12px; color: var(--text); word-break: break-word; line-height: 1.45; }
  .rationale-box {
    background: var(--bg-elev); border-left: 3px solid var(--accent);
    padding: 8px 10px; border-radius: 4px; font-size: 12px; line-height: 1.45;
  }
  .nb-list { display: flex; flex-direction: column; gap: 5px; }
  .nb-item {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 6px 8px; background: var(--bg-elev); border: 1px solid var(--border);
    border-radius: 6px; cursor: pointer; text-align: left; color: var(--text);
  }
  .nb-item:hover { border-color: var(--accent); background: var(--bg-hover); }
  .nb-rel {
    font-size: 10px; color: var(--accent); background: var(--accent-soft);
    padding: 2px 6px; border-radius: 4px; flex-shrink: 0;
  }
  .nb-lbl { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
</head>
<body>
<div class="app">
  <div class="toolbar">
    <div class="brand"><span class="dot"></span>__PAGE_TITLE__ Mindmap</div>
    <span class="stats-pill" id="stats-pill"></span>
    <div class="sep"></div>
    <div class="seg" role="group" aria-label="Chế độ cây">
      <button id="mode-community" class="active">Community</button>
      <button id="mode-folder">Thư mục / File</button>
    </div>
    <div class="seg" role="group" aria-label="Độ sâu mở">
      <button id="btn-lv1" title="Chỉ mở cấp 1">Lv1</button>
      <button id="btn-lv2" title="Mở đến cấp 2">Lv2</button>
      <button id="btn-all" title="Mở toàn bộ nhánh">Mở hết</button>
    </div>
    <div class="search-wrap">
      <input id="search-input" type="text" placeholder="Tìm symbol, file, concept..." />
      <span class="search-count" id="search-count"></span>
    </div>
    <label class="chk">
      <input type="checkbox" id="chk-hide-ext" checked />
      Ẩn kiểu hệ thống (external)
    </label>
    <div class="spacer"></div>
    <button class="btn" id="btn-theme" title="Đổi giao diện Sáng / Tối">Sáng / Tối</button>
  </div>

  <div class="main">
    <div id="canvas-wrap">
      <svg id="mindmap-svg">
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

<script id="mindmap-data" type="application/json">__MINDMAP_JSON__</script>
<script>
(() => {
  const DATA = JSON.parse(document.getElementById('mindmap-data').textContent);
  const PALETTE = [
    '#58a6ff', '#3fb950', '#d29922', '#f778ba',
    '#a371f7', '#ff7b72', '#39c5cf', '#ffa657',
    '#79c0ff', '#56d364', '#e3b341', '#bc8cff'
  ];

  const adj = Array.from({ length: DATA.nodes.length }, () => []);
  for (const [s, t, rel, conf] of DATA.links) {
    adj[s].push({ idx: t, rel, conf, dir: 'out' });
    if (s !== t) adj[t].push({ idx: s, rel, conf, dir: 'in' });
  }
  for (const list of adj) {
    list.sort((a, b) => (DATA.nodes[b.idx].deg || 0) - (DATA.nodes[a.idx].deg || 0));
  }

  let state = {
    mode: 'community',
    hideExternal: true,
    search: '',
    expandedKeys: new Set(['root']),
    selectedKey: null,
    transform: { x: 80, y: 300, k: 1 },
    tree: null,
    matchKeys: new Set(),
  };

  const viewport = document.getElementById('viewport');
  const canvasWrap = document.getElementById('canvas-wrap');
  const statsPill = document.getElementById('stats-pill');
  const searchInput = document.getElementById('search-input');
  const searchCount = document.getElementById('search-count');
  const inspector = document.getElementById('inspector');
  const inspTitle = document.getElementById('insp-title');
  const inspBody = document.getElementById('insp-body');

  function folderBucket(sf) {
    if (!sf) return 'External / System';
    const norm = sf.replace(/\\/g, '/');
    const idx = norm.indexOf('/');
    if (idx === -1) return 'Root / Project';
    const seg = norm.slice(0, idx);
    if (seg === '.' || seg === '..') return 'Other / Shared';
    return seg;
  }

  function buildTree() {
    const visibleNodes = [];
    DATA.nodes.forEach((n, idx) => {
      if (state.hideExternal && !n.sf) return;
      visibleNodes.push({ ...n, _idx: idx });
    });

    const root = {
      key: 'root',
      label: DATA.project,
      depth: 0,
      color: '#58a6ff',
      kind: 'root',
      nodeRef: null,
      children: [],
      count: visibleNodes.length,
    };

    if (state.mode === 'community') {
      const byComm = new Map();
      for (const n of visibleNodes) {
        if (!byComm.has(n.c)) byComm.set(n.c, { cid: n.c, cname: n.cn, items: [] });
        byComm.get(n.c).items.push(n);
      }
      const comms = Array.from(byComm.values()).sort((a, b) => b.items.length - a.items.length || a.cid - b.cid);
      comms.forEach((cm, ci) => {
        const color = PALETTE[ci % PALETTE.length];
        const commNode = {
          key: `c:${cm.cid}`,
          label: `${cm.cname}`,
          depth: 1,
          color,
          kind: 'community',
          nodeRef: null,
          children: [],
          count: cm.items.length,
        };
        const byFile = new Map();
        for (const n of cm.items) {
          const fk = n.sf || '(External Symbols)';
          if (!byFile.has(fk)) byFile.set(fk, []);
          byFile.get(fk).push(n);
        }
        const files = Array.from(byFile.entries()).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
        for (const [sf, fnodes] of files) {
          const fileNode = {
            key: `cf:${cm.cid}:${sf}`,
            label: sf,
            depth: 2,
            color,
            kind: 'file',
            nodeRef: null,
            children: [],
            count: fnodes.length,
          };
          fnodes.sort((a, b) => b.deg - a.deg || a.label.localeCompare(b.label));
          for (const n of fnodes) {
            fileNode.children.push({
              key: `n:${n.id}`,
              label: n.label,
              depth: 3,
              color,
              kind: 'leaf',
              nodeRef: n,
              children: [],
              count: 0,
            });
          }
          commNode.children.push(fileNode);
        }
        root.children.push(commNode);
      });
    } else {
      const byFolder = new Map();
      for (const n of visibleNodes) {
        const fb = folderBucket(n.sf);
        if (!byFolder.has(fb)) byFolder.set(fb, []);
        byFolder.get(fb).push(n);
      }
      const folders = Array.from(byFolder.entries()).sort((a, b) => {
        if (a[0] === 'External / System') return 1;
        if (b[0] === 'External / System') return -1;
        if (a[0] === 'Root / Project') return -1;
        if (b[0] === 'Root / Project') return 1;
        return b[1].length - a[1].length || a[0].localeCompare(b[0]);
      });
      folders.forEach(([fb, fitems], fi) => {
        const color = PALETTE[fi % PALETTE.length];
        const fNode = {
          key: `f:${fb}`,
          label: fb,
          depth: 1,
          color,
          kind: 'folder',
          nodeRef: null,
          children: [],
          count: fitems.length,
        };
        const byFile = new Map();
        for (const n of fitems) {
          const fk = n.sf || '(External Symbols)';
          if (!byFile.has(fk)) byFile.set(fk, []);
          byFile.get(fk).push(n);
        }
        const files = Array.from(byFile.entries()).sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]));
        for (const [sf, fnodes] of files) {
          const fileNode = {
            key: `ff:${fb}:${sf}`,
            label: sf,
            depth: 2,
            color,
            kind: 'file',
            nodeRef: null,
            children: [],
            count: fnodes.length,
          };
          fnodes.sort((a, b) => b.deg - a.deg || a.label.localeCompare(b.label));
          for (const n of fnodes) {
            fileNode.children.push({
              key: `n:${n.id}`,
              label: n.label,
              depth: 3,
              color,
              kind: 'leaf',
              nodeRef: n,
              children: [],
              count: 0,
            });
          }
          fNode.children.push(fileNode);
        }
        root.children.push(fNode);
      });
    }

    statsPill.textContent = `${visibleNodes.length} nodes · ${DATA.stats.total_edges} edges · ${root.children.length} nhánh`;
    state.tree = root;
  }

  function applySearch() {
    const q = state.search.trim().toLowerCase();
    state.matchKeys.clear();
    if (!q) {
      searchCount.textContent = '';
      return;
    }
    const pathsToExpand = [];
    function dfs(node, ancestors) {
      const hay = [
        node.label,
        node.nodeRef ? node.nodeRef.sf : '',
        node.nodeRef ? node.nodeRef.cn : '',
        node.nodeRef ? node.nodeRef.rat : '',
      ].join(' ').toLowerCase();
      if (node.depth > 0 && hay.includes(q)) {
        state.matchKeys.add(node.key);
        pathsToExpand.push(ancestors);
      }
      for (const ch of node.children) dfs(ch, [...ancestors, node.key]);
    }
    dfs(state.tree, []);
    searchCount.textContent = `${state.matchKeys.size} kq`;
    const limit = q.length >= 2 ? pathsToExpand.length : Math.min(pathsToExpand.length, 60);
    for (let i = 0; i < limit; i++) {
      for (const ak of pathsToExpand[i]) state.expandedKeys.add(ak);
    }
  }

  function truncate(str, max) {
    return str.length > max ? str.slice(0, max - 1) + '…' : str;
  }

  function layoutTree() {
    const ROW_H = 30;
    const BRANCH_GAP = 10;
    const maxWidthByDepth = [150, 260, 260, 290];

    function measureWidths(node) {
      const disp = truncate(node.label, node.depth === 3 ? 40 : 34);
      const badgeW = node.children.length > 0 ? 36 : 0;
      const est = Math.min(340, Math.max(96, disp.length * 6.8 + 26 + badgeW));
      node._disp = disp;
      node._w = est;
      if (!maxWidthByDepth[node.depth] || est > maxWidthByDepth[node.depth]) {
        maxWidthByDepth[node.depth] = est;
      }
      if (state.expandedKeys.has(node.key) && node.children.length > 0) {
        for (const ch of node.children) measureWidths(ch);
      }
    }
    measureWidths(state.tree);

    const colX = [0];
    for (let d = 1; d < 5; d++) {
      colX[d] = colX[d - 1] + (maxWidthByDepth[d - 1] || 220) + 64;
    }

    let cursorY = 0;
    const visibleNodes = [];
    const visibleLinks = [];

    function assignPos(node) {
      node._x = colX[node.depth];
      const isExp = state.expandedKeys.has(node.key) && node.children.length > 0;
      if (!isExp) {
        node._y = cursorY;
        cursorY += ROW_H + (node.depth === 1 ? BRANCH_GAP : 0);
      } else {
        for (let i = 0; i < node.children.length; i++) {
          const ch = node.children[i];
          assignPos(ch);
          visibleLinks.push({ source: node, target: ch });
        }
        const first = node.children[0];
        const last = node.children[node.children.length - 1];
        node._y = (first._y + last._y) / 2;
        if (node.depth === 1) cursorY += BRANCH_GAP;
      }
      visibleNodes.push(node);
    }
    assignPos(state.tree);
    return { visibleNodes, visibleLinks };
  }

  function svgEl(tag, attrs = {}) {
    const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
    return el;
  }

  function applyTransform() {
    const { x, y, k } = state.transform;
    viewport.setAttribute('transform', `translate(${x},${y}) scale(${k})`);
  }

  function render() {
    const { visibleNodes, visibleLinks } = layoutTree();
    viewport.innerHTML = '';

    const gLinks = svgEl('g');
    for (const lk of visibleLinks) {
      const x1 = lk.source._x + lk.source._w;
      const y1 = lk.source._y;
      const x2 = lk.target._x;
      const y2 = lk.target._y;
      const mx = (x1 + x2) / 2;
      const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
      gLinks.appendChild(svgEl('path', { class: 'mm-link', d, stroke: lk.target.color }));
    }
    viewport.appendChild(gLinks);

    const gNodes = svgEl('g');
    for (const n of visibleNodes) {
      const g = svgEl('g', {
        class: [
          'mm-node',
          `depth-${n.depth}`,
          state.selectedKey === n.key ? 'selected' : '',
          state.matchKeys.has(n.key) ? 'matched' : '',
        ].filter(Boolean).join(' '),
        transform: `translate(${n._x}, ${n._y})`,
      });
      const h = n.depth === 0 ? 32 : 24;
      const r = h / 2;
      g.appendChild(svgEl('rect', { class: 'pill', x: 0, y: -h / 2, width: n._w, height: h, rx: r, ry: r }));
      if (n.depth > 0) {
        g.appendChild(svgEl('circle', { cx: 12, cy: 0, r: 4, fill: n.color }));
      }
      const txt = svgEl('text', { class: 'label', x: n.depth === 0 ? 14 : 22, y: 0 });
      txt.textContent = n._disp;
      g.appendChild(txt);

      if (n.children.length > 0) {
        const isExp = state.expandedKeys.has(n.key);
        const bx = n._w - 16;
        g.appendChild(svgEl('circle', {
          class: 'badge-bg', cx: bx, cy: 0, r: 10,
          fill: isExp ? 'transparent' : n.color, stroke: n.color,
        }));
        const btxt = svgEl('text', {
          class: 'badge-txt', x: bx, y: 0, fill: isExp ? n.color : '#0f141c',
        });
        btxt.textContent = isExp ? '−' : `${n.children.length}`;
        g.appendChild(btxt);
      }

      g.addEventListener('click', (ev) => {
        ev.stopPropagation();
        if (n.children.length > 0) {
          if (state.expandedKeys.has(n.key)) state.expandedKeys.delete(n.key);
          else state.expandedKeys.add(n.key);
        }
        state.selectedKey = n.key;
        render();
        showInspector(n);
      });

      gNodes.appendChild(g);
    }
    viewport.appendChild(gNodes);
    applyTransform();
  }

  function showInspector(treeNode) {
    inspector.classList.remove('hidden');
    if (treeNode.nodeRef) {
      const n = treeNode.nodeRef;
      inspTitle.textContent = n.label;
      const nbs = adj[n._idx] || [];
      const nbHtml = nbs.slice(0, 40).map(nb => {
        const target = DATA.nodes[nb.idx];
        const canJump = !state.hideExternal || !!target.sf;
        return `<button class="nb-item" data-nid="${escapeHtml(target.id)}" ${canJump ? '' : 'disabled style="opacity:0.5;cursor:default"'}>
          <span class="nb-lbl" title="${escapeHtml(target.label)}">${escapeHtml(target.label)}</span>
          <span class="nb-rel">${escapeHtml(nb.rel)}</span>
        </button>`;
      }).join('');
      inspBody.innerHTML = `
        <div class="tag-row">
          <span class="tag">${escapeHtml(n.orig.toUpperCase())}</span>
          <span class="tag">${escapeHtml(n.ft)}</span>
          <span class="tag">Degree: ${n.deg}</span>
        </div>
        <div class="kv">
          <span class="k">Community</span>
          <span class="v">${escapeHtml(n.cn)} (#${n.c})</span>
        </div>
        <div class="kv">
          <span class="k">Vị trí nguồn</span>
          <span class="v">${escapeHtml(n.sf || '(External)')}${n.sl ? ' : ' + escapeHtml(n.sl) : ''}</span>
        </div>
        ${n.rat ? `<div class="kv"><span class="k">Rationale / Ghi chú</span><div class="rationale-box">${escapeHtml(n.rat)}</div></div>` : ''}
        <div class="kv">
          <span class="k">Liên kết (${nbs.length}${nbs.length > 40 ? ', hiển thị 40' : ''})</span>
          <div class="nb-list">${nbHtml || '<span class="v" style="color:var(--text-muted)">Không có liên kết</span>'}</div>
        </div>
      `;
      inspBody.querySelectorAll('.nb-item[data-nid]').forEach(btn => {
        btn.addEventListener('click', () => focusNodeById(btn.getAttribute('data-nid')));
      });
    } else {
      inspTitle.textContent = treeNode.label;
      inspBody.innerHTML = `
        <div class="tag-row">
          <span class="tag">${escapeHtml(treeNode.kind)}</span>
          <span class="tag">${treeNode.count} phần tử</span>
        </div>
        <div class="kv">
          <span class="k">Thao tác</span>
          <span class="v">Bấm vào nhánh để mở rộng/thu gọn, hoặc chọn một symbol lá để xem chi tiết và liên kết.</span>
        </div>
      `;
    }
  }

  function focusNodeById(nodeId) {
    function findPath(node, path) {
      if (node.nodeRef && node.nodeRef.id === nodeId) return [...path, node];
      for (const ch of node.children) {
        const res = findPath(ch, [...path, node]);
        if (res) return res;
      }
      return null;
    }
    const path = findPath(state.tree, []);
    if (!path) return;
    for (let i = 0; i < path.length - 1; i++) state.expandedKeys.add(path[i].key);
    const leaf = path[path.length - 1];
    state.selectedKey = leaf.key;
    render();
    showInspector(leaf);
    const rect = canvasWrap.getBoundingClientRect();
    const k = state.transform.k;
    state.transform.x = rect.width * 0.45 - (leaf._x + leaf._w / 2) * k;
    state.transform.y = rect.height * 0.5 - leaf._y * k;
    applyTransform();
  }

  function escapeHtml(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }

  function fitToView() {
    const rect = canvasWrap.getBoundingClientRect();
    const bbox = viewport.getBBox();
    if (!bbox.width || !bbox.height) return;
    const pad = 40;
    const scaleX = (rect.width - pad * 2) / bbox.width;
    const scaleY = (rect.height - pad * 2) / bbox.height;
    const k = Math.max(0.25, Math.min(1.15, Math.min(scaleX, scaleY)));
    state.transform.k = k;
    state.transform.x = pad - bbox.x * k;
    state.transform.y = (rect.height - bbox.height * k) / 2 - bbox.y * k;
    applyTransform();
  }

  function expandToDepth(maxDepth) {
    state.expandedKeys.clear();
    function walk(node) {
      if (node.depth < maxDepth && node.children.length > 0) {
        state.expandedKeys.add(node.key);
        for (const ch of node.children) walk(ch);
      }
    }
    walk(state.tree);
    render();
    fitToView();
  }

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
    const newK = Math.max(0.15, Math.min(3.5, state.transform.k * factor));
    const ratio = newK / state.transform.k;
    state.transform.x = mx - (mx - state.transform.x) * ratio;
    state.transform.y = my - (my - state.transform.y) * ratio;
    state.transform.k = newK;
    applyTransform();
  }, { passive: false });
  canvasWrap.addEventListener('dblclick', fitToView);

  document.getElementById('mode-community').addEventListener('click', (e) => {
    state.mode = 'community';
    e.target.classList.add('active');
    document.getElementById('mode-folder').classList.remove('active');
    buildTree();
    expandToDepth(1);
  });
  document.getElementById('mode-folder').addEventListener('click', (e) => {
    state.mode = 'folder';
    e.target.classList.add('active');
    document.getElementById('mode-community').classList.remove('active');
    buildTree();
    expandToDepth(1);
  });
  document.getElementById('btn-lv1').addEventListener('click', () => expandToDepth(1));
  document.getElementById('btn-lv2').addEventListener('click', () => expandToDepth(2));
  document.getElementById('btn-all').addEventListener('click', () => expandToDepth(10));
  document.getElementById('chk-hide-ext').addEventListener('change', (e) => {
    state.hideExternal = e.target.checked;
    buildTree();
    applySearch();
    render();
    fitToView();
  });

  let searchTimer = null;
  searchInput.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.search = searchInput.value;
      if (!state.search.trim()) {
        state.matchKeys.clear();
        searchCount.textContent = '';
        expandToDepth(1);
      } else {
        applySearch();
        render();
        fitToView();
      }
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
    const newK = Math.max(0.15, state.transform.k * 0.82);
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

  buildTree();
  expandToDepth(1);
})();
</script>
</body>
</html>
"""

    html_out = (
        html_template
        .replace("__PAGE_TITLE__", escape_html_text(title))
        .replace("__MINDMAP_JSON__", json_str)
    )
    out_path.write_text(html_out, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Export mindmap.html and mindmap.md from graphify graph.json")
    parser.add_argument("--graph", default="graphify-out/graph.json", help="Path to graph.json")
    parser.add_argument("--out-dir", default="graphify-out", help="Output directory")
    parser.add_argument("--title", default=None, help="Root project title")
    args = parser.parse_args()

    graph_path = Path(args.graph)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    graph_data = json.loads(graph_path.read_text(encoding="utf-8"))
    raw_nodes = graph_data.get("nodes", [])
    raw_links = graph_data.get("links", [])
    deg = compute_degrees(raw_nodes, raw_links)
    title = resolve_project_title(graph_path, out_dir, args.title)

    out_md = out_dir / "mindmap.md"
    out_html = out_dir / "mindmap.html"
    build_mindmap_md(title, raw_nodes, deg, out_md)
    build_mindmap_html(title, graph_data, deg, out_html)
    print(f"mindmap.md written ({out_md})")
    print(f"mindmap.html written ({out_html})")


if __name__ == "__main__":
    main()
