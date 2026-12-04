"""Đổi tên dầm theo phương X/Y trong bản vẽ đang mở ở AutoCAD LT.

Các lệnh con:
  dump    Đọc (không sửa) các text tên dầm, in thống kê để hỏi người dùng.
  rename  Sao lưu file, đổi N.Pk -> N.PXk / N.PYk theo góc xoay text, lưu file.
  table   Lập bảng tên cũ -> tên mới (bỏ trùng), xuất CSV và chèn TABLE vào bản vẽ.
  schedule  Cập nhật bảng thống kê dầm có sẵn theo tên mới (tách dòng X/Y).
  format    Sắp xếp bảng theo nhóm GX→GY→BX→BY, thêm cột tên cũ.
  renumber  Đánh số liên tục tên X/Y theo thứ tự bảng và đổi text tương ứng.
  details   Sắp xếp/đổi tên/nhân đôi ô chi tiết dầm theo bảng tên cũ/mới, thêm tờ khi thiếu chỗ.

Bản vẽ phải đang mở trong AutoCAD LT. Script gửi (load "...lsp") vào cửa sổ
AutoCAD qua scripts/run_in_dwg.py của repo Structure-MCP (tìm bằng find_project()).
File tạm và log: %LOCALAPPDATA%\\StructureMCP\\beam_xy_out (đổi bằng biến BEAM_XY_OUT).
"""
import argparse
import csv
import datetime
import glob
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_NAME = "Structure-MCP"


def _is_project(path):
    return bool(path) and os.path.isfile(os.path.join(path, "scripts", "run_in_dwg.py"))


def find_project():
    """Locate the Structure-MCP repo (the skill is installed outside it by sync-skills):
    1. env STRUCTURE_MCP_DIR; 2. current folder or a parent; 3. sibling of the DHH_AgentsSkills repo
    named in the sync-skills marker file; 4. ~/.agent-skills/paths.json; 5. the skill's own repo
    (skill still inside Structure-MCP/.claude/skills)."""
    candidates = [os.environ.get("STRUCTURE_MCP_DIR", "")]
    here = os.getcwd()
    while True:
        candidates.append(here)
        parent = os.path.dirname(here)
        if parent == here:
            break
        here = parent
    marker = os.path.join(SKILL_DIR, ".agent-skills")
    if os.path.isfile(marker):
        with open(marker, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
        if ":" in text:
            repo = text.split(":", 1)[1].strip()
            # tên thư mục khác nhau giữa các máy: "Structure-MCP" hoặc "Structure MCP"
            for name in (PROJECT_NAME, PROJECT_NAME.replace("-", " ")):
                candidates.append(os.path.join(os.path.dirname(repo), name))
    paths_json = os.path.join(os.path.expanduser("~"), ".agent-skills", "paths.json")
    if os.path.isfile(paths_json):
        try:
            import json

            with open(paths_json, "r", encoding="utf-8-sig") as f:
                candidates.append(str(json.load(f).get("repos", {}).get(PROJECT_NAME, "")))
        except Exception:
            pass
    candidates.append(os.path.abspath(os.path.join(SKILL_DIR, "..", "..", "..")))
    for c in candidates:
        if _is_project(c):
            return os.path.abspath(c)
    sys.exit(f"LỖI: không tìm thấy repo {PROJECT_NAME} (cần scripts/run_in_dwg.py). Đặt biến STRUCTURE_MCP_DIR "
             f"hoặc thêm \"{PROJECT_NAME}\" vào ~/.agent-skills/paths.json.")


PROJECT = find_project()
OUT = os.environ.get("BEAM_XY_OUT") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "StructureMCP", "beam_xy_out")
sys.path.insert(0, os.path.join(PROJECT, "scripts"))

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


def lp(path: str) -> str:
    """Path for use inside an AutoLISP string."""
    return os.path.abspath(path).replace("\\", "/")


def lisp_str(s: str) -> str:
    """Escape text for a LISP string; non-ASCII -> AutoCAD \\U+XXXX."""
    out = []
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ord(ch) < 128:
            out.append(ch)
        else:
            out.append("\\\\U+%04X" % ord(ch))
    return "".join(out)


# floor token: 1-2 digits (3, 12) or 1-2 letters for named floors (R = roof, RF, M...)
FLOOR = r"(?:\d{1,2}|[A-Z]{1,2})"


def floor_key(f):
    """Numbered floors first in numeric order, then lettered floors (R, RF...)."""
    return (0, int(f), "") if f.isdigit() else (1, 0, f.upper())


def std_pattern(prefixes, suffix=False):
    """wcmatch pattern for N.Pk (N: 1-2 digits, k: 1-3 digits); with suffix also N.PkL (one letter).
    Matched against the space-trimmed, upper-cased text."""
    pats = []
    for p in prefixes:
        for a in ("#", "##", "@", "@@"):
            for b in ("#", "##", "###"):
                pats.append(f"{a}.{p}{b}")
                if suffix:
                    pats.append(f"{a}.{p}{b}@")
    return ",".join(pats)


def std_regex(a):
    pref = "|".join(map(re.escape, a.prefixes))
    suf = "[A-Z]?" if getattr(a, "allow_suffix", False) else ""
    return re.compile(rf"^\s*{FLOOR}\.({pref})\d{{1,3}}{suf}\s*$", re.I)


def ssget_filter(layers):
    parts = ["'(0 . \"TEXT,MTEXT\")", "'(410 . \"Model\")"]
    if layers:
        parts.append("'(8 . \"%s\")" % lisp_str(",".join(layers)))
    return "(list " + " ".join(parts) + ")"


def open_drawings():
    """Titles of AutoCAD LT document windows currently open."""
    import win32gui

    titles = []

    def top(hwnd, _):
        if "AutoCAD" in win32gui.GetWindowText(hwnd):
            titles.append(win32gui.GetWindowText(hwnd))
            win32gui.EnumChildWindows(hwnd, lambda c, __: titles.append(win32gui.GetWindowText(c)) or True, None)
        return True

    win32gui.EnumWindows(top, None)
    return [t for t in titles if ".dwg" in t.lower()]


def run_lisp(dwg, lsp_path, done_path, wait_s=180):
    from run_in_dwg import run_lsp_in_dwg

    opened = open_drawings()
    if not any(dwg.lower() in t.lower() for t in opened):
        sys.exit(f"LỖI: bản vẽ {dwg} không mở trong AutoCAD LT. Đang mở: {', '.join(opened) or '(không có)'}")
    if os.path.exists(done_path):
        os.remove(done_path)
    ok = run_lsp_in_dwg(dwg, lsp_path, done_path)
    t0 = time.time()
    while not ok and time.time() - t0 < wait_s:
        time.sleep(0.5)
        ok = os.path.exists(done_path)
    if not ok:
        sys.exit(f"LỖI: AutoCAD không chạy xong {os.path.basename(lsp_path)} (không thấy {done_path}). "
                 "Kiểm tra cửa sổ AutoCAD có đang chờ lệnh/hộp thoại không.")
    with open(done_path, encoding="utf-8", errors="replace") as f:
        return f.read().strip()


def read_lisp_text(path):
    """AutoLISP writes files in the ANSI code page, not UTF-8: decode accordingly."""
    raw = open(path, "rb").read()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("mbcs" if os.name == "nt" else "cp1252", errors="replace")


LISP_HELPERS = r'''
(vl-load-com)
(defun bxy:ang (d / rot a)
  (setq rot (cdr (assoc 50 d)))
  (if (null rot) (setq rot 0.0))
  (setq a (* (/ rot pi) 180.0))
  (while (>= a 180.0) (setq a (- a 180.0)))
  (while (< a 0.0) (setq a (+ a 180.0)))
  a)
(defun bxy:done (path msg / f)
  (setq f (open path "w")) (write-line msg f) (close f))
'''


# ---------------------------------------------------------------- dump
def dump_rows(a):
    """Run the read-only dump; return (header fields, rows)."""
    os.makedirs(OUT, exist_ok=True)
    data = os.path.join(OUT, "dump.txt")
    done = os.path.join(OUT, "dump.done")
    lsp = os.path.join(OUT, "dump.lsp")
    broad = ",".join(f"*.{p}*" for p in a.prefixes)
    code = LISP_HELPERS + f'''
(defun c:BxyDump (/ f ss i e d str pt)
  (setq f (open "{lp(data)}" "w"))
  (write-line (strcat "DWG|" (getvar "DWGPREFIX") (getvar "DWGNAME") "|" (itoa (getvar "DBMOD"))) f)
  (setq ss (ssget "_X" {ssget_filter(a.layers)}))
  (if ss (progn (setq i 0)
    (while (< i (sslength ss))
      (setq e (ssname ss i) d (entget e) str (cdr (assoc 1 d)) pt (cdr (assoc 10 d)))
      (if (wcmatch (strcase str) "{broad}")
        (write-line (strcat (cdr (assoc 0 d)) "|" (cdr (assoc 5 d)) "|" (cdr (assoc 8 d)) "|"
                            (rtos (car pt) 2 1) "," (rtos (cadr pt) 2 1) "|"
                            (rtos (bxy:ang d) 2 2) "|" str) f))
      (setq i (1+ i)))))
  (close f)
  (bxy:done "{lp(done)}" "OK")
  (princ))
(c:BxyDump)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    run_lisp(a.dwg, lsp, done)

    lines = read_lisp_text(data).splitlines()
    head = lines[0].split("|")
    rows = []
    for ln in lines[1:]:
        p = ln.split("|", 5)
        if len(p) == 6:
            rows.append(dict(type=p[0], h=p[1], layer=p[2], pt=p[3], ang=float(p[4]), s=p[5]))
    return head, rows


def cmd_dump(a):
    head, rows = dump_rows(a)
    data = os.path.join(OUT, "dump.txt")
    unsaved = int(head[2]) & 1
    print(f"Bản vẽ: {head[1]}" + ("  (CÓ thay đổi đối tượng chưa lưu — bản sao lưu trên đĩa sẽ không chứa chúng)"
                                   if unsaved else ""))

    pref = "|".join(map(re.escape, a.prefixes))
    re_std = std_regex(a)
    re_done = re.compile(rf"^\s*{FLOOR}\.({pref})[XY]\d{{1,3}}[A-Z]?\s*$", re.I)
    std = [r for r in rows if re_std.match(r["s"])]
    done_ = [r for r in rows if re_done.match(r["s"])]
    other = [r for r in rows if r not in std and r not in done_]
    th = a.threshold

    print(f"\nText khớp dạng chuẩn (sẽ đổi): {len(std)}")
    print(f"Text đã đổi trước đó (dạng .PX/.PY): {len(done_)}")
    print(f"Text có '.{'/.'.join(a.prefixes)}' nhưng KHÁC dạng chuẩn (không đổi): {len(other)}")
    for r in other[:40]:
        print(f"   {r['h']}  {r['layer']}  {r['s']!r}")

    print("\nTheo layer:")
    for k, v in Counter(r["layer"] for r in std).most_common():
        print(f"   {v:5d}  {k}")
    print("\nTheo tên:")
    names = Counter(r["s"].upper() for r in std)
    print("   " + "  ".join(f"{k}({v})" for k, v in sorted(names.items(), key=lambda kv: sort_key(kv[0]))))

    nx = sum(1 for r in std if r["ang"] <= th or r["ang"] >= 180 - th)
    print(f"\nGóc xoay (mod 180): {sum(1 for r in std if r['ang'] in (0.0,))} text 0°, "
          f"{sum(1 for r in std if r['ang'] == 90.0)} text 90°, "
          f"{sum(1 for r in std if r['ang'] not in (0.0, 90.0))} text xiên")
    print(f"Theo ngưỡng {th}°: dự kiến X={nx}, Y={len(std) - nx}")
    border = [r for r in std if abs(r["ang"] - th) <= a.margin or abs(r["ang"] - (180 - th)) <= a.margin]
    print(f"\nText sát ngưỡng (±{a.margin}° quanh {th}° / {180 - th}°): {len(border)}")
    for r in sorted(border, key=lambda r: r["ang"]):
        d = "X" if (r["ang"] <= th or r["ang"] >= 180 - th) else "Y"
        print(f"   {r['h']:>6}  {r['ang']:7.2f}°  {r['s']} -> {d}  [{r['layer']}]")
    print(f"\nChi tiết: {data}")


def sort_key(name):
    m = re.match(r"^(\d+|[A-Za-z]{1,2})\.([A-Za-z]+?)([XY]?)(\d+)([A-Za-z]?)$", name.strip())
    if not m:
        return ("~", 0, 0, "", name)
    return (m.group(2).upper(), floor_key(m.group(1)), int(m.group(4)), m.group(5).upper(), name)


# ---------------------------------------------------------------- rename
def cmd_rename(a):
    os.makedirs(OUT, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    stem = os.path.splitext(os.path.basename(a.dwg))[0]
    log = os.path.join(OUT, f"rename_{stem}_{stamp}.txt")
    done = os.path.join(OUT, "rename.done")
    lsp = os.path.join(OUT, "rename.lsp")
    th = a.threshold
    plist = " ".join(f'"{p.upper()}"' for p in a.prefixes)
    save = '(command "_.QSAVE")' if a.save else ""
    code = LISP_HELPERS + f'''
(defun c:BxyRename (/ f ss i e d str ang dir pos new nx ny p ustr)
  (setq f (open "{lp(log)}" "w") nx 0 ny 0)
  (write-line (strcat "DWG|" (getvar "DWGPREFIX") (getvar "DWGNAME")) f)
  (command "_.UNDO" "_Begin")
  (setq ss (ssget "_X" {ssget_filter(a.layers)}))
  (if ss (progn (setq i 0)
    (while (< i (sslength ss))
      (setq e (ssname ss i) d (entget e) str (vl-string-trim " " (cdr (assoc 1 d))) ustr (strcase str))
      (if (wcmatch ustr "{std_pattern([p.upper() for p in a.prefixes], a.allow_suffix)}")
        (progn
          (setq ang (bxy:ang d))
          (setq dir (if (or (<= ang {th}) (>= ang {180 - th})) "X" "Y"))
          (setq pos nil)
          (foreach p (list {plist})
            (if (and (null pos) (vl-string-search (strcat "." p) ustr))
              (setq pos (+ (vl-string-search (strcat "." p) ustr) 1 (strlen p)))))
          (setq new (strcat (substr str 1 pos) dir (substr str (1+ pos))))
          (entmod (subst (cons 1 new) (assoc 1 d) d))
          (entupd e)
          (if (= dir "X") (setq nx (1+ nx)) (setq ny (1+ ny)))
          (write-line (strcat (cdr (assoc 5 d)) "|" (cdr (assoc 8 d)) "|" (rtos ang 2 2) "|" str "|" new) f)))
      (setq i (1+ i)))))
  (command "_.UNDO" "_End")
  (close f)
  (bxy:done "{lp(done)}" (strcat "X=" (itoa nx) " Y=" (itoa ny)))
  {save}
  (princ))
(c:BxyRename)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run:
        print(f"[dry-run] Đã sinh {lsp}, chưa chạy.")
        return

    dwg_path = find_dwg_path(a)
    if a.save and dwg_path and not a.no_backup:
        bak = os.path.join(os.path.dirname(dwg_path), f"{stem}_backup_{stamp}.dwg")
        shutil.copy2(dwg_path, bak)
        print(f"Đã sao lưu: {bak}")
    mtime0 = os.path.getmtime(dwg_path) if dwg_path else None

    res = run_lisp(a.dwg, lsp, done)
    print(f"Kết quả đổi tên: {res}")
    print(f"Log: {log}")
    if a.save and dwg_path:
        def mtime():
            # QSAVE briefly removes/renames the .dwg while writing; treat that as "not yet"
            try:
                return os.path.getmtime(dwg_path)
            except OSError:
                return mtime0
        for _ in range(120):
            if mtime() != mtime0:
                break
            time.sleep(0.5)
        if mtime() != mtime0:
            print(f"Đã lưu file: {dwg_path}")
        else:
            print("CẢNH BÁO: file .dwg chưa thay đổi thời gian lưu — kiểm tra QSAVE trong AutoCAD.")


def find_dwg_path(a):
    """Full path of the open drawing, read via a tiny LISP (DWGPREFIX)."""
    done = os.path.join(OUT, "path.done")
    lsp = os.path.join(OUT, "path.lsp")
    with open(lsp, "w", encoding="ascii") as f:
        f.write(LISP_HELPERS + f'(bxy:done "{lp(done)}" (strcat (getvar "DWGPREFIX") (getvar "DWGNAME")))\n(princ)\n')
    path = run_lisp(a.dwg, lsp, done)
    if not os.path.isfile(path):
        print(f"CẢNH BÁO: bản vẽ chưa từng được lưu ra đĩa ({path}) — bỏ qua bước sao lưu.")
        return None
    return path


# ---------------------------------------------------------------- table
def load_pairs(a):
    """Counter {(old, new): n} from the rename logs of this drawing."""
    stem = os.path.splitext(os.path.basename(a.dwg))[0]
    logs = a.logs or sorted(glob.glob(os.path.join(OUT, f"rename_{stem}_*.txt")))
    # --logs may mix rename logs and renumber maps (e.g. a drawing copied from another one)
    given_maps = [x for x in logs if os.path.basename(x).startswith("renumber_map_")]
    logs = [x for x in logs if x not in given_maps]
    if not logs:
        sys.exit("Không tìm thấy log đổi tên nào. Chạy 'rename' trước hoặc truyền --logs.")
    pairs = Counter()
    for lg in logs:
        with open(lg, encoding="utf-8", errors="replace") as f:
            for ln in f:
                p = ln.rstrip("\n").split("|")
                if len(p) == 5 and p[0] != "DWG":
                    pairs[(p[3], p[4])] += 1
    # apply later renumbering (renumber map files, in time order) to the new names
    maps = sorted(given_maps or glob.glob(os.path.join(OUT, f"renumber_map_{stem}_*.txt")))
    for mp in maps:
        m = {}
        for ln in read_lisp_text(mp).splitlines():
            p = ln.split("|")
            if len(p) == 3 and p[0] == "MAP":
                m[p[1]] = p[2]
        renamed = Counter()
        for (o, n), c in pairs.items():
            renamed[(o, m.get(n, n))] += c
        pairs = renamed
    print(f"Log dùng: {', '.join(os.path.basename(x) for x in logs + maps)}")
    return pairs


def cmd_table(a):
    os.makedirs(OUT, exist_ok=True)
    stem = os.path.splitext(os.path.basename(a.dwg))[0]
    pairs = load_pairs(a)
    rows = sorted(pairs.items(), key=lambda kv: (sort_key(kv[0][0]), kv[0][1]))
    csv_path = os.path.join(OUT, f"bang_doi_ten_{stem}.csv")
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["STT", "Tên cũ", "Tên mới", "Số lượng"])
        for i, ((o, n), c) in enumerate(rows, 1):
            w.writerow([i, o, n, c])
    print(f"{len(rows)} dòng (đã bỏ trùng). CSV: {csv_path}")
    for i, ((o, n), c) in enumerate(rows, 1):
        print(f"| {i} | {o} | {n} | {c} |")
    if a.no_insert:
        return

    done = os.path.join(OUT, "table.done")
    lsp = os.path.join(OUT, "table.lsp")
    data = "\n".join(f'    \'("{i}" "{lisp_str(o)}" "{lisp_str(n)}" "{c}")'
                     for i, ((o, n), c) in enumerate(rows, 1))
    hdr = " ".join(f'"{lisp_str(h)}"' for h in ["STT", "Tên cũ", "Tên mới", "Số lượng"])
    th = a.text_height
    rh = th * 2.2
    widths = " ".join(str(th * k) for k in (4, 9, 9, 7))
    if a.at:
        x, y = (float(v) for v in a.at.split(","))
        ptexpr = f"(list {x} {y} 0.0)"
    else:
        ptexpr = f'(list (+ (car (getvar "EXTMAX")) {a.offset}) (cadr (getvar "EXTMAX")) 0.0)'
    save = '(command "_.QSAVE")' if a.save else ""
    code = LISP_HELPERS + f'''
(defun c:BxyTable (/ ms pt nrow tbl data hdr r c)
  (setq data (list
{data}
  ))
  (setq hdr (list {hdr}))
  (setq pt {ptexpr})
  (setq nrow (+ 2 (length data)))
  (setq ms (vla-get-ModelSpace (vla-get-ActiveDocument (vlax-get-acad-object))))
  (setq tbl (vla-AddTable ms (vlax-3d-point pt) nrow 4 {rh} {th * 6}))
  (vla-put-RegenerateTableSuppressed tbl :vlax-true)
  (setq c 0)
  (foreach w (list {widths}) (vla-SetColumnWidth tbl c w) (setq c (1+ c)))
  (setq r 0)
  (while (< r nrow)
    (vla-SetRowHeight tbl r {rh})
    (setq c 0)
    (while (< c 4) (vla-SetCellTextHeight tbl r c {th}) (vla-SetCellAlignment tbl r c 5) (setq c (1+ c)))
    (setq r (1+ r)))
  (vla-SetText tbl 0 0 "{lisp_str(a.title)}")
  (setq c 0)
  (foreach h hdr (vla-SetText tbl 1 c h) (setq c (1+ c)))
  (setq r 2)
  (foreach row data (setq c 0) (foreach v row (vla-SetText tbl r c v) (setq c (1+ c))) (setq r (1+ r)))
  (vla-put-RegenerateTableSuppressed tbl :vlax-false)
  (bxy:done "{lp(done)}" (strcat "HANDLE=" (vla-get-Handle tbl) " AT=" (rtos (car pt) 2 1) "," (rtos (cadr pt) 2 1)
                               " ROWS=" (itoa (vla-get-Rows tbl)) " W=" (rtos (vla-get-Width tbl) 2 0)
                               " H=" (rtos (vla-get-Height tbl) 2 0)))
  {save}
  (princ))
(c:BxyTable)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run:
        print(f"[dry-run] Đã sinh {lsp}, chưa chạy.")
        return
    dwg_path = find_dwg_path(a)
    if a.save and dwg_path and not a.no_backup:
        bak = os.path.join(os.path.dirname(dwg_path),
                           f"{stem}_backup_{datetime.datetime.now():%Y%m%d_%H%M%S}.dwg")
        shutil.copy2(dwg_path, bak)
        print(f"Đã sao lưu: {bak}")
    print("Chèn bảng: " + run_lisp(a.dwg, lsp, done))


# ---------------------------------------------------------------- schedule
def read_tables(a):
    """Dump every ACAD_TABLE: {handle: dict(layer, space, pt, rows=[[cell,...],...])}."""
    data = os.path.join(OUT, "tables.txt")
    done = os.path.join(OUT, "tables.done")
    lsp = os.path.join(OUT, "tables.lsp")
    code = LISP_HELPERS + f'''
(defun c:BxyTables (/ f ss i o r c nr nc line p)
  (setq f (open "{lp(data)}" "w"))
  (setq ss (ssget "_X" '((0 . "ACAD_TABLE"))))
  (if ss (progn (setq i 0)
    (while (< i (sslength ss))
      (setq o (vlax-ename->vla-object (ssname ss i)) nr (vla-get-Rows o) nc (vla-get-Columns o)
            p (vlax-get o 'InsertionPoint))
      (write-line (strcat "#TABLE|" (vla-get-Handle o) "|" (vla-get-Layer o) "|"
                          (cdr (assoc 410 (entget (ssname ss i)))) "|"
                          (rtos (car p) 2 1) "," (rtos (cadr p) 2 1)) f)
      (setq r 0)
      (while (< r nr)
        (setq c 0 line "")
        (while (< c nc) (setq line (strcat line (if (> c 0) (chr 31) "") (vla-GetText o r c)) c (1+ c)))
        (write-line line f)
        (setq r (1+ r)))
      (setq i (1+ i)))))
  (close f)
  (bxy:done "{lp(done)}" "OK")
  (princ))
(c:BxyTables)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    run_lisp(a.dwg, lsp, done)
    tables, cur = {}, None
    for ln in read_lisp_text(data).splitlines():
        if True:
            if ln.startswith("#TABLE|"):
                p = ln.split("|")
                cur = tables[p[1]] = dict(layer=p[2], space=p[3], pt=p[4], rows=[])
            elif cur is not None:
                cur["rows"].append(ln.split("\x1f"))
    return tables


def plain(cell):
    """Strip MTEXT formatting such as {\\C3;400x700} -> 400x700."""
    s = re.sub(r"\\[A-Za-z][^;\\{}]*;", "", cell)
    s = re.sub(r"\\P", " ", s)
    return s.replace("{", "").replace("}", "").strip()


def cmd_schedule(a):
    os.makedirs(OUT, exist_ok=True)
    pairs = load_pairs(a)
    mapping = defaultdict(list)
    for (o, n) in sorted(pairs, key=lambda k: (sort_key(k[0]), k[1])):
        mapping[o.upper()].append(n)
    for spec in (a.add_row or []):
        o, _, n = spec.partition("=")
        if not n:
            sys.exit(f"--add-row cần dạng TÊN_CŨ_CÓ_TRONG_BẢNG=TÊN_MỚI, nhận được {spec!r}")
        mapping[o.strip().upper()].append(n.strip())

    pref = "|".join(map(re.escape, a.prefixes))
    re_std = std_regex(a)
    tables = read_tables(a)

    def name_rows(t):
        return [i for i, r in enumerate(t["rows"]) if r and re_std.match(plain(r[0]))]

    if a.handle:
        if a.handle.upper() not in tables:
            sys.exit(f"Không có TABLE handle {a.handle}. Các bảng: {', '.join(tables)}")
        h = a.handle.upper()
    else:
        cands = {h: t for h, t in tables.items() if name_rows(t)}
        for h, t in tables.items():
            print(f"  TABLE {h} [{t['layer']}] tại {t['pt']}: {len(t['rows'])} dòng, "
                  f"{len(name_rows(t))} dòng có tên dầm dạng cũ")
        if len(cands) != 1:
            sys.exit("Cần chỉ rõ bảng bằng --handle (có "
                     f"{len(cands)} bảng chứa tên dầm dạng cũ).")
        h = next(iter(cands))
    t = tables[h]
    deletes = {d.upper() for d in (a.delete or [])}

    plan, split, single, missing, dels = {}, [], [], [], []
    for i in name_rows(t):
        raw = t["rows"][i][0]
        old = plain(raw)
        key = old.upper()
        if key in deletes:
            plan[i] = None
            dels.append(old)
            continue
        news = mapping.get(key)
        if not news:
            missing.append(old)
            continue
        # keep cell formatting when the raw text is plain ASCII; otherwise write the bare name
        texts = [raw.replace(old, n) if raw.isascii() and old in raw else n for n in news]
        plan[i] = texts
        (split if len(news) > 1 else single).append(f"{old} -> {', '.join(news)}")

    n_after = len(t["rows"]) - len(dels) + sum(len(v) - 1 for v in plan.values() if v)
    print(f"\nBảng {h} [{t['layer']}] tại {t['pt']}: {len(t['rows'])} dòng -> {n_after} dòng")
    print(f"Tách thành nhiều dòng ({len(split)}): " + "; ".join(split))
    print(f"Đổi tên tại chỗ ({len(single)}): " + "; ".join(single))
    print(f"Xoá ({len(dels)}): " + ", ".join(dels))
    print(f"KHÔNG có trong log đổi tên, giữ nguyên ({len(missing)}): " + ", ".join(missing))
    if a.plan:
        print("\n[--plan] Chưa sửa gì. Hỏi người dùng về các tên 'không có trong log' rồi chạy lại "
              "với --delete nếu cần.")
        return

    instr = []
    for i in sorted(plan, reverse=True):
        v = plan[i]
        if v is None:
            instr.append(f'(list {i} "DEL")')
        else:
            instr.append(f"(list {i} " + " ".join(f'"{lisp_str(x)}"' for x in v) + ")")
    done = os.path.join(OUT, "schedule.done")
    lsp = os.path.join(OUT, "schedule.lsp")
    if a.in_place:
        get_tbl = "(setq tbl src)"
    else:
        get_tbl = f'''(setq tbl (vla-Copy src) w (vla-get-Width src) p0 (vlax-get src 'InsertionPoint))
  (vla-Move tbl (vlax-3d-point p0) (vlax-3d-point (list (+ (car p0) w {a.gap}) (cadr p0) (caddr p0))))'''
    save = '(command "_.QSAVE")' if a.save else ""
    code = LISP_HELPERS + f'''
(defun bxy:try (fn args) (vl-catch-all-apply fn args))
(defun bxy:copyrow (tb r1 r2 nc / c)
  (bxy:try 'vla-SetRowHeight (list tb r2 (vla-GetRowHeight tb r1)))
  (setq c 0)
  (while (< c nc)
    (bxy:try 'vla-SetCellTextHeight (list tb r2 c (vla-GetCellTextHeight tb r1 c)))
    (bxy:try 'vla-SetCellAlignment (list tb r2 c (vla-GetCellAlignment tb r1 c)))
    (bxy:try 'vla-SetCellTextStyle (list tb r2 c (vla-GetCellTextStyle tb r1 c)))
    (bxy:try 'vla-SetCellContentColor (list tb r2 c (vla-GetCellContentColor tb r1 c)))
    (setq c (1+ c))))
(defun c:BxySchedule (/ src tbl w p0 nc r texts k c)
  (command "_.UNDO" "_Begin")
  (setq src (vlax-ename->vla-object (handent "{h}")))
  {get_tbl}
  (vla-put-RegenerateTableSuppressed tbl :vlax-true)
  (setq nc (vla-get-Columns tbl))
  (foreach it (list {" ".join(instr)})
    (setq r (car it) texts (cdr it))
    (if (equal texts '("DEL"))
      (vla-DeleteRows tbl r 1)
      (progn
        (vla-SetText tbl r 0 (car texts))
        (setq k 1)
        (foreach nm (cdr texts)
          (vla-InsertRows tbl (+ r k) (vla-GetRowHeight tbl r) 1)
          (bxy:copyrow tbl r (+ r k) nc)
          (vla-SetText tbl (+ r k) 0 nm)
          (setq c 1)
          (while (< c nc) (vla-SetText tbl (+ r k) c (vla-GetText tbl r c)) (setq c (1+ c)))
          (setq k (1+ k))))))
  (vla-put-RegenerateTableSuppressed tbl :vlax-false)
  (command "_.UNDO" "_End")
  (setq p0 (vlax-get tbl 'InsertionPoint))
  (bxy:done "{lp(done)}" (strcat "HANDLE=" (vla-get-Handle tbl) " ROWS=" (itoa (vla-get-Rows tbl))
                               " AT=" (rtos (car p0) 2 1) "," (rtos (cadr p0) 2 1)))
  {save}
  (princ))
(c:BxySchedule)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run:
        print(f"[dry-run] Đã sinh {lsp}, chưa chạy.")
        return
    dwg_path = find_dwg_path(a)
    if a.save and dwg_path and not a.no_backup:
        stem = os.path.splitext(os.path.basename(a.dwg))[0]
        bak = os.path.join(os.path.dirname(dwg_path),
                           f"{stem}_backup_{datetime.datetime.now():%Y%m%d_%H%M%S}.dwg")
        shutil.copy2(dwg_path, bak)
        print(f"Đã sao lưu: {bak}")
    res = run_lisp(a.dwg, lsp, done)
    print("Cập nhật bảng: " + res)

    # verify
    new_h = re.search(r"HANDLE=(\w+)", res).group(1)
    nt = read_tables(a).get(new_h)
    rows = nt["rows"] if nt else []
    left = [plain(r[0]) for r in rows if r and re_std.match(plain(r[0]))]
    print(f"Kiểm tra bảng {new_h}: {len(rows)} dòng (dự kiến {n_after}); "
          f"còn {len(left)} tên dạng cũ" + (f": {', '.join(left)}" if left else ""))
    for r in rows:
        print("   " + " | ".join(plain(c) for c in r))


# ---------------------------------------------------------------- helpers for schedule tables
def name_regexes(a):
    pref = "|".join(map(re.escape, a.prefixes))
    suf = "[A-Z]?" if getattr(a, "allow_suffix", False) else ""
    return (std_regex(a),
            re.compile(rf"^({FLOOR})\.({pref})([XY])(\d{{1,3}})({suf})$", re.I))


def find_cols(t, a):
    """(old_col or None, new_col): columns holding old-style and X/Y-style beam names."""
    re_std, re_xy = name_regexes(a)
    nc = max(len(r) for r in t["rows"])
    cnt_std = [sum(1 for r in t["rows"] if c < len(r) and re_std.match(plain(r[c]))) for c in range(nc)]
    cnt_xy = [sum(1 for r in t["rows"] if c < len(r) and re_xy.match(plain(r[c]))) for c in range(nc)]
    new_col = max(range(nc), key=lambda c: cnt_xy[c])
    if cnt_xy[new_col] == 0:
        return None, None
    old_col = max(range(nc), key=lambda c: cnt_std[c])
    return (old_col if cnt_std[old_col] else None), new_col


def pick_xy_table(a, tables):
    """Table whose name column holds X/Y beam names (or --handle)."""
    if a.handle:
        h = a.handle.upper()
        if h not in tables:
            sys.exit(f"Không có TABLE handle {h}. Các bảng: {', '.join(tables)}")
        return h
    cands = []
    for h, t in tables.items():
        oc, nc = find_cols(t, a)
        print(f"  TABLE {h} [{t['layer']}] tại {t['pt']}: {len(t['rows'])} dòng, "
              f"cột tên mới={nc}, cột tên cũ={oc}")
        if nc is not None:
            cands.append(h)
    if len(cands) != 1:
        sys.exit(f"Cần chỉ rõ bảng bằng --handle (có {len(cands)} bảng chứa tên dầm dạng X/Y).")
    return cands[0]


def backup_dwg(a):
    dwg_path = find_dwg_path(a)
    if a.save and dwg_path and not a.no_backup:
        stem = os.path.splitext(os.path.basename(a.dwg))[0]
        bak = os.path.join(os.path.dirname(dwg_path),
                           f"{stem}_backup_{datetime.datetime.now():%Y%m%d_%H%M%S}.dwg")
        shutil.copy2(dwg_path, bak)
        print(f"Đã sao lưu: {bak}")


def relabel_header(raw, en, vi):
    """Copy a two-line header like {\\C0;..;NAME}\\P{\\C251;..;KÝ HIỆU}, swapping the visible text."""
    parts = raw.split("\\P")
    if len(parts) != 2:
        return f"{en}\\P{vi}"
    out = []
    for part, txt in zip(parts, (en, vi)):
        m = re.match(r"^(.*;)?([^;{}]*)(\}*)$", part)
        out.append((m.group(1) or "").lstrip() + txt + m.group(3) if m else txt)
    return "\\P".join(out)


def group_order(a):
    if a.order:
        return [g.upper() for g in a.order]
    return [p + d for p in a.prefixes for d in ("X", "Y")]


# ---------------------------------------------------------------- format
def cmd_format(a):
    """Sort schedule rows by group (GX, GY, BX, BY…) then number; add an 'old name' column."""
    os.makedirs(OUT, exist_ok=True)
    tables = read_tables(a)
    h = pick_xy_table(a, tables)
    t = tables[h]
    old_col, new_col = find_cols(t, a)
    re_std, re_xy = name_regexes(a)
    rows = t["rows"]
    data_idx = [i for i, r in enumerate(rows) if new_col < len(r) and re_xy.match(plain(r[new_col]))]
    first = data_idx[0]
    if data_idx != list(range(first, first + len(data_idx))):
        sys.exit("Các dòng tên dầm không liền nhau trong bảng — xử lý tay hoặc chỉ định lại bảng.")
    order = group_order(a)

    def key(r):
        m = re_xy.match(plain(r[new_col]))
        g = (m.group(2) + m.group(3)).upper()
        return (order.index(g) if g in order else len(order), floor_key(m.group(1)), int(m.group(4)),
                m.group(5).upper())

    if a.by == "old":
        if old_col is None:
            sys.exit("Bảng chưa có cột tên cũ — chạy format (thêm cột) trước, rồi mới sắp theo tên cũ.")
        pref_order = [p.upper() for p in a.prefixes]
        re_old = re.compile(rf"^({FLOOR})\.([A-Z]+?)(\d{{1,3}})([A-Z]?)$", re.I)
        new_key = key

        def key(r):  # noqa: F811 - sort by old name, ties (X/Y split of one old name) by new name
            m = re_old.match(plain(r[old_col]).strip())
            if not m:
                return (len(pref_order) + 1, (9, 0, ""), 0, "", new_key(r))
            p = m.group(2).upper()
            return (pref_order.index(p) if p in pref_order else len(pref_order), floor_key(m.group(1)),
                    int(m.group(3)), m.group(4).upper(), new_key(r))

    add_old = old_col is None and not a.no_old_col
    new2old = {}
    if add_old:
        new2old = {n.upper(): o for (o, n) in load_pairs(a)}
        miss = [plain(rows[i][new_col]) for i in data_idx if plain(rows[i][new_col]).upper() not in new2old]
        if miss:
            sys.exit("Không tìm được tên cũ trong log cho: " + ", ".join(miss))
    data = sorted((rows[i] for i in data_idx), key=key)

    lines = []
    if add_old and first >= 1:
        hdr = rows[first - 1]
        old_hdr = relabel_header(hdr[new_col], a.old_header_en, a.old_header_vi)
        new_hdr = hdr[:new_col] + [old_hdr] + hdr[new_col:]
        lines.append((first - 1, new_hdr))
    for k, r in enumerate(data):
        cells = list(r)
        if add_old:
            cells = cells[:new_col] + [new2old[plain(r[new_col]).upper()]] + cells[new_col:]
        lines.append((first + k, cells))

    print(f"Bảng {h}: {len(data)} dòng dầm, "
          + ("sắp theo tên cũ" if a.by == "old" else f"thứ tự nhóm {' → '.join(order)}")
          + (", thêm cột tên cũ" if add_old else ", không thêm cột (đã có hoặc --no-old-col)"))
    for _, cells in lines:
        print("   " + " | ".join(plain(c) for c in cells))

    def lrow(r, cells):
        return f"(list {r} " + " ".join(f'"{lisp_str(c)}"' for c in cells) + ")"

    ins = ""
    if add_old:
        ins = f'''
  (vla-InsertColumns tbl {new_col + 1} (vla-GetColumnWidth tbl {new_col}) 1)
  (setq nc (vla-get-Columns tbl) nr (vla-get-Rows tbl) r {max(first - 1, 0)})
  (while (< r nr)
    (bxy:try 'vla-SetCellTextHeight (list tbl r {new_col + 1} (vla-GetCellTextHeight tbl r {new_col})))
    (bxy:try 'vla-SetCellAlignment (list tbl r {new_col + 1} (vla-GetCellAlignment tbl r {new_col})))
    (bxy:try 'vla-SetCellTextStyle (list tbl r {new_col + 1} (vla-GetCellTextStyle tbl r {new_col})))
    (bxy:try 'vla-SetCellContentColor (list tbl r {new_col + 1} (vla-GetCellContentColor tbl r {new_col})))
    (setq r (1+ r)))
  (if (= (vla-GetText tbl 0 1) "") (bxy:try 'vla-MergeCells (list tbl 0 0 0 (1- nc))))'''
    done = os.path.join(OUT, "format.done")
    lsp = os.path.join(OUT, "format.lsp")
    save = '(command "_.QSAVE")' if a.save else ""
    code = LISP_HELPERS + f'''
(defun bxy:try (fn args) (vl-catch-all-apply fn args))
(defun c:BxyFormat (/ tbl nc nr r c)
  (command "_.UNDO" "_Begin")
  (setq tbl (vlax-ename->vla-object (handent "{h}")))
  (vla-put-RegenerateTableSuppressed tbl :vlax-true){ins}
  (foreach it (list {" ".join(lrow(r, c) for r, c in lines)})
    (setq r (car it) c 0)
    (foreach v (cdr it) (vla-SetText tbl r c v) (setq c (1+ c))))
  (vla-put-RegenerateTableSuppressed tbl :vlax-false)
  (command "_.UNDO" "_End")
  (bxy:done "{lp(done)}" (strcat "ROWS=" (itoa (vla-get-Rows tbl)) " COLS=" (itoa (vla-get-Columns tbl))))
  {save}
  (princ))
(c:BxyFormat)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run or a.plan:
        print(f"[{'plan' if a.plan else 'dry-run'}] Chưa sửa gì. LISP: {lsp}")
        return
    backup_dwg(a)
    print("Kết quả: " + run_lisp(a.dwg, lsp, done))
    t2 = read_tables(a)[h]
    for r in t2["rows"]:
        print("   " + " | ".join(plain(c) for c in r))


# ---------------------------------------------------------------- renumber
def cmd_renumber(a):
    """Renumber X/Y names consecutively per group in table order; rename the plan texts to match."""
    os.makedirs(OUT, exist_ok=True)
    tables = read_tables(a)
    h = pick_xy_table(a, tables)
    t = tables[h]
    _, new_col = find_cols(t, a)
    _, re_xy = name_regexes(a)
    seen, mapping, cells = Counter(), {}, []
    entries = []
    for i, r in enumerate(t["rows"]):
        if new_col >= len(r):
            continue
        cur = plain(r[new_col])
        m = re_xy.match(cur)
        if m:
            entries.append((i, r, cur, m))
    # pass 1: base names (no letter suffix) get consecutive numbers per group, in table order
    for i, r, cur, m in entries:
        if m.group(5):
            continue
        g = f"{m.group(1)}.{m.group(2).upper()}{m.group(3).upper()}"
        seen[g] += 1
        target = f"{g}{seen[g]}"
        if cur in mapping and mapping[cur] != target:
            sys.exit(f"Tên {cur} xuất hiện nhiều lần trong bảng — không đánh số lại được.")
        mapping[cur] = target
    # pass 2: suffixed names follow their base (4.GX1C follows 4.GX1)
    for i, r, cur, m in entries:
        if m.group(5):
            base = f"{m.group(1)}.{m.group(2).upper()}{m.group(3).upper()}{m.group(4)}"
            mapping[cur] = mapping.get(base, base) + m.group(5).upper()
    for i, r, cur, m in entries:
        target = mapping[cur]
        if cur != target:
            cells.append((i, r[new_col].replace(cur, target) if cur in r[new_col] else target))
    changes = {o: n for o, n in mapping.items() if o != n}
    print(f"Bảng {h}: {sum(seen.values())} dòng, {len(changes)} tên thay đổi")
    for g in seen:
        ch = [f"{o[len(g):]}→{n[len(g):]}" for o, n in changes.items()
              if re.fullmatch(re.escape(g) + r"\d+[A-Z]?", o)]
        print(f"   {g}: " + (", ".join(ch) if ch else "không đổi"))
    if not changes:
        return
    if a.plan:
        print("[plan] Chưa sửa gì.")
        return

    stem = os.path.splitext(os.path.basename(a.dwg))[0]
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log = os.path.join(OUT, f"renumber_texts_{stem}_{stamp}.txt")
    done = os.path.join(OUT, "renumber.done")
    lsp = os.path.join(OUT, "renumber.lsp")
    alist = " ".join(f'(cons "{o}" "{n}")' for o, n in changes.items())
    clist = " ".join(f'(list {i} "{lisp_str(v)}")' for i, v in cells)
    save = '(command "_.QSAVE")' if a.save else ""
    code = LISP_HELPERS + f'''
(defun c:BxyRenumber (/ f map ss i e d str new tbl n)
  (setq f (open "{lp(log)}" "w") n 0)
  (setq map (list {alist}))
  (command "_.UNDO" "_Begin")
  (setq ss (ssget "_X" {ssget_filter(a.layers)}))
  (if ss (progn (setq i 0)
    (while (< i (sslength ss))
      (setq e (ssname ss i) d (entget e) str (cdr (assoc 1 d)))
      (if (setq new (cdr (assoc str map)))
        (progn
          (entmod (subst (cons 1 new) (assoc 1 d) d))
          (entupd e)
          (setq n (1+ n))
          (write-line (strcat (cdr (assoc 5 d)) "|" str "|" new) f)))
      (setq i (1+ i)))))
  (setq tbl (vlax-ename->vla-object (handent "{h}")))
  (foreach it (list {clist}) (vla-SetText tbl (car it) {new_col} (cadr it)))
  (command "_.UNDO" "_End")
  (close f)
  (bxy:done "{lp(done)}" (strcat "TEXTS=" (itoa n)))
  {save}
  (princ))
(c:BxyRenumber)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run:
        print(f"[dry-run] LISP: {lsp}")
        return

    _, before_rows = dump_rows(a)
    before = Counter(r["s"] for r in before_rows)
    backup_dwg(a)
    print("Kết quả: " + run_lisp(a.dwg, lsp, done))
    with open(os.path.join(OUT, f"renumber_map_{stem}_{stamp}.txt"), "w", encoding="utf-8") as f:
        for o, n in changes.items():
            f.write(f"MAP|{o}|{n}\n")
    print(f"Log text: {log}")

    _, after_rows = dump_rows(a)
    after = Counter(r["s"] for r in after_rows)
    expected = Counter()
    for name, c in before.items():
        expected[changes.get(name, name)] += c
    diff = {k: (expected[k], after[k]) for k in set(expected) | set(after) if expected[k] != after[k]}
    print("Đối chiếu số text theo tên: " + ("KHỚP" if not diff else f"LỆCH (dự kiến, thực tế) {diff}"))
    t2 = read_tables(a)[h]
    for r in t2["rows"]:
        print("   " + " | ".join(plain(c) for c in r))


# ---------------------------------------------------------------- details (beam detail sheets)
def dump_model(a, tag):
    """Read-only dump of every model-space entity: type|handle|layer|x,y|value. Returns list of dicts."""
    data = os.path.join(OUT, f"model_{tag}.txt")
    done = os.path.join(OUT, "model.done")
    lsp = os.path.join(OUT, "model.lsp")
    code = LISP_HELPERS + f'''
(defun bxy:p (p) (if p (strcat (rtos (car p) 2 3) "," (rtos (cadr p) 2 3)) "-"))
(defun c:BxyModel (/ f ss i e d typ v)
  (setq f (open "{lp(data)}" "w"))
  (setq ss (ssget "_X" '((410 . "Model"))))
  (if ss (progn (setq i 0)
    (while (< i (sslength ss))
      (setq e (ssname ss i) d (entget e) typ (cdr (assoc 0 d)))
      (setq v (cond ((member typ '("TEXT" "MTEXT")) (cdr (assoc 1 d)))
                    ((= typ "INSERT") (cdr (assoc 2 d)))
                    ((= typ "LINE") (bxy:p (cdr (assoc 11 d))))
                    ((= typ "DIMENSION") (strcat (cdr (assoc 1 d)) "~" (rtos (cdr (assoc 42 d)) 2 0)))
                    (T "")))
      (write-line (strcat typ "|" (cdr (assoc 5 d)) "|" (cdr (assoc 8 d)) "|" (bxy:p (cdr (assoc 10 d))) "|" v) f)
      (setq i (1+ i)))))
  (close f)
  (bxy:done "{lp(done)}" "OK")
  (princ))
(c:BxyModel)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    run_lisp(a.dwg, lsp, done)
    ents = []
    for ln in read_lisp_text(data).splitlines():
        t, h, lay, p, v = ln.split("|", 4)
        if p == "-":
            continue
        x, y = map(float, p.split(","))
        ents.append(dict(t=t, h=h, lay=lay, x=x, y=y, v=v))
    return ents


def _spacing(vals):
    """Typical spacing of clustered coordinates (mode of neighbour gaps)."""
    vs = sorted(vals)
    cl = [vs[0]]
    for v in vs[1:]:
        if v - cl[-1] > 50:
            cl.append(v)
    gaps = [round(b - c, -1) for c, b in zip(cl, cl[1:])]
    return Counter(gaps).most_common(1)[0][0] if gaps else None, cl


def analyse_details(a, ents, old_names):
    """Find detail titles, grid, sheets, cell contents and sheet frames."""
    pref = "|".join(map(re.escape, a.prefixes))
    suf = "[A-Z]?" if a.allow_suffix else ""
    tre = re.compile(rf"^({FLOOR}\.({pref})\d{{1,3}}{suf})(\s*\(.*\))?\s*$", re.I)
    types_ = {t.upper() for t in a.title_types}
    titles = {}
    for e in ents:
        if e["t"] not in types_ or (a.title_layers and e["lay"] not in a.title_layers):
            continue
        m = tre.match(plain(e["v"]))
        if m and m.group(1).upper() in old_names:
            if m.group(1).upper() in titles:
                sys.exit(f"Tiêu đề chi tiết {m.group(1)} xuất hiện nhiều lần — cần lọc bằng --title-layers.")
            titles[m.group(1).upper()] = dict(e, name=m.group(1), suf=m.group(3) or "")
    if not titles:
        sys.exit("Không tìm thấy tiêu đề chi tiết dầm nào mang tên cũ (thử --title-types / --title-layers).")
    W, xs = _spacing([t["x"] for t in titles.values()])
    H, ys = _spacing([t["y"] for t in titles.values()])
    H = H or a.row_height
    # sheets: split title columns where the gap is much larger than the column spacing
    sheets, cur = [], [xs[0]]
    for v in xs[1:]:
        if v - cur[-1] > 1.5 * W:
            sheets.append(cur)
            cur = [v]
        else:
            cur.append(v)
    sheets.append(cur)
    # a sheet with fewer filled columns (partly used last sheet): extend it to the full column count
    ncol = max(len(s) for s in sheets)
    for s in sheets:
        while len(s) < ncol:
            s.append(s[-1] + W)
    top = a.cell_top if a.cell_top is not None else 0.05 * H

    def owner(e):
        for n, t in titles.items():
            if t["x"] - W / 2 < e["x"] <= t["x"] + W / 2 and t["y"] - H + top < e["y"] <= t["y"] + top:
                return n
        return None

    raw_cells = defaultdict(list)
    for e in ents:
        if e["t"] == "INSERT":
            continue
        n = owner(e)
        if n and e["h"] != titles[n]["h"]:
            raw_cells[n].append(e)
    # content kinds = (type, layer) present in at least half of the cells
    kinds = Counter()
    for n, lst in raw_cells.items():
        for k in {(e["t"], e["lay"]) for e in lst}:
            kinds[k] += 1
    content = {k for k, c in kinds.items() if c >= 0.5 * len(titles)}
    cells, odd = {}, []
    for n in titles:
        cells[n] = [e for e in raw_cells[n] if (e["t"], e["lay"]) in content]
        odd += [(n, e) for e in raw_cells[n] if (e["t"], e["lay"]) not in content]
    cell_handles = {e["h"] for lst in cells.values() for e in lst} | {t["h"] for t in titles.values()}

    sheet_info = []
    pitch = None
    centers = [sum(s) / len(s) for s in sheets]
    if len(centers) > 1:
        # exact pitch: median offset between matching columns of neighbouring sheets
        diffs = sorted(b[j] - c[j] for c, b in zip(sheets, sheets[1:]) for j in range(min(len(c), len(b))))
        pitch = diffs[len(diffs) // 2]
    pitch = a.sheet_pitch or pitch or round(1.3125 * len(sheets[-1]) * W, -1)
    y0, y1 = min(ys) - 1.5 * H, max(ys) + 0.5 * H
    for i, (s, c) in enumerate(zip(sheets, centers)):
        x0, x1 = c - pitch / 2, c + pitch / 2
        frame = [e for e in ents if x0 < e["x"] <= x1 and y0 < e["y"] <= y1 and e["h"] not in cell_handles]
        slots = []
        for yy in sorted(ys, reverse=True):
            for xx in s:
                t = next((t for t in titles.values() if abs(t["x"] - xx) < 50 and abs(t["y"] - yy) < 50), None)
                slots.append((t["x"], t["y"]) if t else (xx, yy))
        sheet_info.append(dict(x0=x0, x1=x1, frame=frame, slots=slots, center=c))
    return dict(titles=titles, W=W, H=H, top=top, sheets=sheet_info, cells=cells, odd=odd,
                pitch=pitch, y0=y0, y1=y1, content=content)


def cell_signature(ents, t, d, content):
    s = Counter()
    for e in ents:
        if e is t or e["h"] == t["h"] or (e["t"], e["lay"]) not in content:
            continue
        if t["x"] - d["W"] / 2 < e["x"] <= t["x"] + d["W"] / 2 and t["y"] - d["H"] + d["top"] < e["y"] <= t["y"] + d["top"]:
            v = e["v"] if e["t"] in ("MTEXT", "TEXT", "DIMENSION") else ""
            s[(e["t"], e["lay"], round(e["x"] - t["x"]), round(e["y"] - t["y"]), v)] += 1
    return s


def cmd_details(a):
    """Rearrange/rename beam detail cells according to the old/new name table."""
    os.makedirs(OUT, exist_ok=True)
    tables = read_tables(a)
    if a.handle:
        h = a.handle.upper()
    else:
        cands = [h for h, t in tables.items() if all(c is not None for c in find_cols(t, a))]
        if len(cands) != 1:
            sys.exit(f"Cần --handle cho bảng tên cũ/mới (tìm thấy {len(cands)} bảng có cả 2 cột: {cands}).")
        h = cands[0]
    t = tables[h]
    old_col, new_col = find_cols(t, a)
    if old_col is None:
        sys.exit(f"Bảng {h} không có cột tên cũ — chạy 'format' để thêm, hoặc chọn bảng khác.")
    re_std, re_xy = name_regexes(a)
    pairs = []
    for r in t["rows"]:
        if max(old_col, new_col) < len(r):
            o, n = plain(r[old_col]), plain(r[new_col])
            if re_std.match(o) and re_xy.match(n):
                pairs.append((o.upper(), n))
    order = group_order(a)

    def nkey(n):
        m = re_xy.match(n)
        g = (m.group(2) + m.group(3)).upper()
        return (order.index(g) if g in order else len(order), floor_key(m.group(1)), int(m.group(4)), m.group(5).upper())

    ents = dump_model(a, "before")
    old_names = {o for o, _ in pairs}
    # unused old names: any title of the same old form, even if absent from the table
    pref = "|".join(map(re.escape, a.prefixes))
    every_old = {m.group(1).upper() for e in ents if e["t"] in {x.upper() for x in a.title_types}
                 for m in [re.match(rf"^({FLOOR}\.({pref})\d{{1,3}})(\s*\(.*\))?\s*$", plain(e["v"]), re.I)] if m}
    d = analyse_details(a, ents, old_names | every_old)
    titles = d["titles"]

    # --pair OLD=NEW: extra old->new pairs not in the table (e.g. a detail-only beam given a new name)
    for spec in a.pair or []:
        o, _, n = spec.partition("=")
        pairs.append((o.strip().upper(), n.strip()))
        old_names.add(o.strip().upper())
        print(f"Thêm cặp {o.strip()} -> {n.strip()}")
    # --source OLD=SRC: an old name without its own detail is copied from another detail cell
    for spec in a.source or []:
        o, _, src = spec.partition("=")
        o, src = o.strip().upper(), src.strip().upper()
        if src not in titles:
            raise SystemExit(f"--source {spec}: không có chi tiết nguồn {src}")
        pairs = [(src if po == o else po, n) for po, n in pairs]
        print(f"Dùng chi tiết {src} cho {o}")
    missing_src =sorted({o for o, _ in pairs if o not in titles}, key=sort_key)
    unused = sorted(set(titles) - old_names, key=sort_key)
    pairs.sort(key=lambda p: nkey(p[1]))
    plan = []                                   # (source old, new title raw, label)
    if a.split == "combine":
        grouped = defaultdict(list)
        for o, n in pairs:
            grouped[o].append(n)
        for o, ns in sorted(grouped.items(), key=lambda kv: nkey(kv[1][0])):
            if o in titles:
                plan.append((o, ", ".join(ns)))
    else:
        plan = [(o, n) for o, n in pairs if o in titles]
    if a.unused == "mark":
        plan += [(o, f"{titles[o]['name']}{titles[o]['suf']}{a.unused_tag}") for o in unused]
    elif a.unused == "keep":
        plan += [(o, None) for o in unused]

    def new_raw(o, label):
        raw = titles[o]["v"]
        if label is None:
            return raw
        if a.unused == "mark" and o in unused:
            # append the tag right after "<old name><suffix>", keeping the title's formatting codes
            ns = titles[o]["name"] + titles[o]["suf"]
            return raw.replace(ns, ns + lisp_unicode(a.unused_tag), 1) if ns in raw else lisp_unicode(label)
        return re.sub(re.escape(titles[o]["name"]) + r"(?![0-9A-Za-z])", lambda m: label, raw, count=1)

    slots = [s for sh in d["sheets"] for s in sh["slots"]]
    per_sheet = len(d["sheets"][-1]["slots"])
    new_sheets = 0
    while len(plan) > len(slots):
        new_sheets += 1
        slots += [(x + new_sheets * d["pitch"], y) for x, y in d["sheets"][-1]["slots"]]
    last = d["sheets"][-1]
    blockers = []
    for k in range(1, new_sheets + 1):
        x0, x1 = last["x0"] + k * d["pitch"], last["x1"] + k * d["pitch"]
        blockers += [e for e in ents if x0 < e["x"] <= x1 and d["y0"] - d["H"] < e["y"] <= d["y1"] + d["H"]
                     and e["h"].upper() not in {m.upper() for m in (a.move or [])}]
    # table rows can extend down from their insertion point: catch tables just above the new sheets too
    for k in range(1, new_sheets + 1):
        x0, x1 = last["x0"] + k * d["pitch"], last["x1"] + k * d["pitch"]
        blockers += [e for e in ents if e["t"] == "ACAD_TABLE" and x0 - 10000 < e["x"] <= x1 and e["y"] > d["y1"]
                     and e["h"].upper() not in {m.upper() for m in (a.move or [])} and e not in blockers]

    # ---- report
    print(f"Bảng tên cũ/mới: {h} (cột cũ {old_col}, cột mới {new_col}), {len(pairs)} cặp")
    print(f"Chi tiết: {len(titles)} ô, lưới {d['W']:.0f} x {d['H']:.0f}, {len(d['sheets'])} tờ, "
          f"bước tờ {d['pitch']:.0f}; loại nội dung ô: {sorted(d['content'])}")
    sig = Counter(len(v) for v in d["cells"].values())
    print(f"Số đối tượng mỗi ô: {dict(sorted(sig.items()))}")
    for i, sh in enumerate(d["sheets"], 1):
        print(f"  Tờ {i}: {len(sh['slots'])} ô, khung {len(sh['frame'])} đối tượng")
    if d["odd"]:
        print(f"Đối tượng nằm trong ô nhưng KHÔNG coi là nội dung ô (giữ nguyên vị trí, thuộc khung): {len(d['odd'])}")
        for n, e in d["odd"]:
            print(f"   {n}: {e['t']} {e['h']} [{e['lay']}] {plain(e['v'])[:50]}")
    print(f"Tên cũ có chi tiết nhưng không có tên mới ({a.unused}): {', '.join(unused) or '-'}")
    print(f"Tên mới không có chi tiết nguồn (bỏ qua): {', '.join(missing_src) or '-'}")
    print(f"Ô cần: {len(plan)}; ô có: {len(slots) - new_sheets * per_sheet}; thêm {new_sheets} tờ (chép từ tờ cuối)")
    if blockers:
        print(f"VƯỚNG: {len(blockers)} đối tượng nằm ở chỗ đặt tờ mới (dời bằng --move HANDLE,...):")
        for e in blockers[:15]:
            print(f"   {e['t']} {e['h']} [{e['lay']}] tại {e['x']:.0f},{e['y']:.0f} {plain(e['v'])[:40]}")
    plan_path = os.path.join(OUT, "details_plan.txt")
    with open(plan_path, "w", encoding="utf-8") as f:
        for i, ((o, label), (sx, sy)) in enumerate(zip(plan, slots), 1):
            sheet = (i - 1) // per_sheet + 1
            f.write(f"{i}|tờ {sheet}|{titles[o]['name']}{titles[o]['suf']}|{plain(new_raw(o, label))}|{sx:.0f},{sy:.0f}\n")
    print(f"Bố trí: {plan_path}")
    for ln in open(plan_path, encoding="utf-8").read().splitlines():
        i, sh, o, n, p = ln.split("|")
        n = re.sub(r"\\U\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), n)
        print(f"   {i:>3} {sh}  {n:<28} <- {o}")
    if a.plan or (blockers and not a.force):
        if blockers and not a.plan:
            print("Dừng vì có vướng. Dùng --move hoặc --force.")
        print("[plan] Chưa sửa gì.")
        return

    # ---- LISP
    jobs = []
    for (o, label), (sx, sy) in zip(plan, slots):
        tt = titles[o]
        hs = " ".join(f'"{e["h"]}"' for e in d["cells"][o])
        jobs.append(f'(list {sx - tt["x"]:.4f} {sy - tt["y"]:.4f} "{tt["h"]}" "{lisp_str(new_raw(o, label))}" (list {hs}))')
    frame_hs = " ".join(f'"{e["h"]}"' for e in last["frame"])
    olds = " ".join(f'"{e["h"]}"' for n in titles for e in d["cells"][n]) + " " + \
        " ".join(f'"{tt["h"]}"' for tt in titles.values())
    moves = " ".join(f'"{m}"' for m in (a.move or []))
    done = os.path.join(OUT, "details.done")
    lsp = os.path.join(OUT, "details.lsp")
    code = LISP_HELPERS + f'''
(defun bxy:copy (h dx dy / c)
  (setq c (vla-Copy (vlax-ename->vla-object (handent h))))
  (vla-Move c (vlax-3d-point 0 0 0) (vlax-3d-point dx dy 0))
  c)
(defun bxy:sheetno (s k / p q n w)
  ;; bump the number after "{a.sheet_title_key}" in a sheet title by k, keeping zero padding
  (if (setq p (vl-string-search "{a.sheet_title_key}" s))
    (progn
      (setq q (+ p (strlen "{a.sheet_title_key}")))
      (while (and (< q (strlen s)) (not (wcmatch (substr s (1+ q) 1) "#"))) (setq q (1+ q)))
      (setq w 0)
      (while (wcmatch (substr s (+ q w 1) 1) "#") (setq w (1+ w)))
      (if (> w 0)
        (progn
          (setq n (itoa (+ k (atoi (substr s (1+ q) w)))))
          (while (< (strlen n) w) (setq n (strcat "0" n)))
          (setq s (strcat (substr s 1 q) n (substr s (+ q w 1))))))))
  s)
(defun c:BxyDetails (/ nc nd c k o)
  (command "_.UNDO" "_Begin")
  (setq nc 0 nd 0)
  (foreach h (list {moves})
    (vla-Move (vlax-ename->vla-object (handent h)) (vlax-3d-point 0 0 0) (vlax-3d-point {new_sheets * d["pitch"]} 0 0)))
  (setq k 1)
  (repeat {new_sheets}
    (foreach h (list {frame_hs})
      (setq c (bxy:copy h (* k {d["pitch"]}) 0.0) nc (1+ nc))
      (if (vlax-property-available-p c 'TextString)
        (vla-put-TextString c (bxy:sheetno (vla-get-TextString c) k))))
    (setq k (1+ k)))
  (foreach job (list
    {chr(10).join("    " + j for j in jobs)}
    )
    (setq c (bxy:copy (nth 2 job) (nth 0 job) (nth 1 job)) nc (1+ nc))
    (vla-put-TextString c (nth 3 job))
    (foreach h (nth 4 job)
      (bxy:copy h (nth 0 job) (nth 1 job)) (setq nc (1+ nc))))
  (foreach h (list {olds})
    (entdel (handent h)) (setq nd (1+ nd)))
  (command "_.UNDO" "_End")
  (bxy:done "{lp(done)}" (strcat "COPIED=" (itoa nc) " DELETED=" (itoa nd)))
  {'(command "_.QSAVE")' if a.save else ""}
  (princ))
(c:BxyDetails)
'''
    with open(lsp, "w", encoding="ascii") as f:
        f.write(code)
    if a.dry_run:
        print(f"[dry-run] LISP: {lsp}")
        return
    backup_dwg(a)
    print("Kết quả: " + run_lisp(a.dwg, lsp, done))

    # ---- verify
    after = dump_model(a, "after")
    ta_by_h = {}
    for e in after:
        if e["t"] in {x.upper() for x in a.title_types}:
            ta_by_h.setdefault((round(e["x"]), round(e["y"])), []).append(e)
    bad = 0
    for (o, label), (sx, sy) in zip(plan, slots):
        want = plain(new_raw(o, label))
        cand = [e for e in ta_by_h.get((round(sx), round(sy)), []) if plain(e["v"]) == want]
        if not cand:
            bad += 1
            print(f"   THIẾU tiêu đề {want} tại {sx:.0f},{sy:.0f}")
            continue
        if cell_signature(after, cand[0], d, d["content"]) != cell_signature(ents, titles[o], d, d["content"]):
            bad += 1
            print(f"   Ô {want} khác ô nguồn {titles[o]['name']}")
    print(f"Kiểm tra ô: {len(plan) - bad}/{len(plan)} khớp nguồn")
    for i, sh in enumerate(d["sheets"]):
        cells_now = {e["h"] for e in after}
        lost = [e for e in sh["frame"] if e["h"] not in cells_now]
        print(f"Khung tờ {i + 1}: " + ("giữ nguyên" if not lost else f"MẤT {len(lost)} đối tượng"))


def lisp_unicode(s):
    """Non-ASCII -> AutoCAD \\U+XXXX (for text that goes into a drawing)."""
    return "".join(c if ord(c) < 128 else "\\U+%04X" % ord(c) for c in s)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--dwg", required=True, help="Tên bản vẽ đang mở, vd Drawing3.dwg")
        p.add_argument("--prefixes", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                       default=["G"], help="Ký hiệu loại dầm, vd G,B (mặc định G)")
        p.add_argument("--layers", type=lambda s: [x.strip() for x in s.split(";") if x.strip()],
                       default=None, help="Chỉ xét các layer này, phân cách bằng ';'")
        p.add_argument("--threshold", type=float, default=45.0,
                       help="Góc (độ, mod 180) <= ngưỡng hoặc >= 180-ngưỡng là X (mặc định 45)")
        p.add_argument("--allow-suffix", action="store_true",
                       help="Chấp nhận tên có 1 chữ cái hậu tố, vd 4.G1C -> 4.GX1C")

    p = sub.add_parser("dump"); common(p)
    p.add_argument("--margin", type=float, default=10.0, help="Liệt kê text trong ± margin quanh ngưỡng")
    p.set_defaults(fn=cmd_dump)

    p = sub.add_parser("rename"); common(p)
    p.add_argument("--no-save", dest="save", action="store_false", help="Không QSAVE sau khi đổi")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_rename)

    p = sub.add_parser("table"); common(p)
    p.add_argument("--logs", nargs="*", help="Log đổi tên (mặc định: mọi log của bản vẽ này)")
    p.add_argument("--at", help="Toạ độ góc trên-trái 'x,y' (mặc định: phải EXTMAX)")
    p.add_argument("--offset", type=float, default=5000.0, help="Khoảng cách từ EXTMAX khi không có --at")
    p.add_argument("--text-height", type=float, default=500.0)
    p.add_argument("--title", default="BẢNG THỐNG KÊ ĐỔI TÊN DẦM")
    p.add_argument("--no-insert", action="store_true", help="Chỉ xuất CSV, không chèn vào bản vẽ")
    p.add_argument("--no-save", dest="save", action="store_false")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_table)

    p = sub.add_parser("schedule", help="Cập nhật bảng thống kê dầm có sẵn theo tên mới"); common(p)
    p.add_argument("--handle", help="Handle của TABLE thống kê dầm (mặc định: tự tìm)")
    p.add_argument("--logs", nargs="*", help="Log đổi tên (mặc định: mọi log của bản vẽ này)")
    p.add_argument("--delete", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                   help="Tên cũ cần xoá khỏi bảng, vd 3.G21")
    p.add_argument("--add-row", nargs="*",
                   help="Thêm dòng mới chép từ dòng của tên cũ, vd 4.G1=4.GX1C (cho dầm có trên mặt bằng "
                        "nhưng bảng gốc không có)")
    p.add_argument("--in-place", action="store_true", help="Sửa trực tiếp bảng gốc thay vì bản copy")
    p.add_argument("--gap", type=float, default=5000.0, help="Khoảng cách bản copy đặt bên phải bảng gốc")
    p.add_argument("--plan", action="store_true", help="Chỉ in kế hoạch, không sửa")
    p.add_argument("--no-save", dest="save", action="store_false")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_schedule)

    p = sub.add_parser("format", help="Sắp xếp bảng theo nhóm GX→GY→BX→BY, thêm cột tên cũ"); common(p)
    p.add_argument("--handle", help="Handle của bảng (mặc định: tự tìm bảng có tên dạng X/Y)")
    p.add_argument("--logs", nargs="*", help="Log đổi tên để tra tên cũ")
    p.add_argument("--order", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                   help="Thứ tự nhóm, vd GX,GY,BX,BY (mặc định theo --prefixes, X trước Y)")
    p.add_argument("--no-old-col", action="store_true", help="Không thêm cột tên cũ")
    p.add_argument("--by", choices=["new", "old"], default="new",
                   help="Sắp theo tên mới (nhóm GX/GY/BX/BY, mặc định) hay theo cột tên cũ")
    p.add_argument("--old-header-en", default="OLD NAME")
    p.add_argument("--old-header-vi", default="TÊN CŨ")
    p.add_argument("--plan", action="store_true")
    p.add_argument("--no-save", dest="save", action="store_false")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_format)

    p = sub.add_parser("renumber", help="Đánh số liên tục tên X/Y theo thứ tự bảng, đổi cả text"); common(p)
    p.add_argument("--handle", help="Handle của bảng (mặc định: tự tìm)")
    p.add_argument("--plan", action="store_true")
    p.add_argument("--no-save", dest="save", action="store_false")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_renumber)

    p = sub.add_parser("details", help="Đổi tên/sắp xếp/nhân đôi ô chi tiết dầm theo bảng tên cũ/mới"); common(p)
    p.add_argument("--handle", help="Handle bảng có cả cột tên cũ và tên mới (mặc định: tự tìm)")
    p.add_argument("--split", choices=["copy", "combine"], default="copy",
                   help="Tên cũ có nhiều tên mới: nhân đôi ô (copy) hay ghi chung tiêu đề (combine)")
    p.add_argument("--unused", choices=["mark", "keep", "delete"], default="mark",
                   help="Ô của tên cũ không còn dùng: đánh dấu, giữ nguyên tiêu đề, hay xoá")
    p.add_argument("--unused-tag", default=" - KHÔNG DÙNG")
    p.add_argument("--order", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                   help="Thứ tự nhóm khi xếp ô, vd GX,GY,BX,BY (mặc định theo --prefixes, X trước Y)")
    p.add_argument("--title-types", type=lambda s: s.split(","), default=["MTEXT"],
                   help="Loại đối tượng làm tiêu đề ô chi tiết (mặc định MTEXT)")
    p.add_argument("--title-layers", type=lambda s: s.split(";"), default=None)
    p.add_argument("--cell-top", type=float, default=None,
                   help="Ô kéo lên trên tiêu đề bao nhiêu (mặc định 5%% chiều cao hàng)")
    p.add_argument("--row-height", type=float, default=3325.0, help="Dùng khi chỉ có 1 hàng")
    p.add_argument("--sheet-pitch", type=float, default=None, help="Khoảng cách giữa các tờ (mặc định tự đo)")
    p.add_argument("--sheet-title-key", default="DETAIL -",
                   help="Chuỗi đứng trước số tờ trong tiêu đề tờ (để đánh số tờ mới)")
    p.add_argument("--move", type=lambda s: [x.strip() for x in s.split(",") if x.strip()],
                   help="Handle các đối tượng chắn chỗ tờ mới, sẽ dời sang phải theo số tờ thêm")
    p.add_argument("--pair", nargs="*",
                   help="OLD=NEW: thêm cặp tên không có trong bảng, vd R.G37=R.GX28")
    p.add_argument("--source", nargs="*",
                   help="OLD=SRC: tên cũ không có chi tiết riêng thì chép từ ô SRC, vd 5.B6=5.B6A")
    p.add_argument("--force", action="store_true", help="Chạy dù có đối tượng chắn chỗ")
    p.add_argument("--plan", action="store_true")
    p.add_argument("--no-save", dest="save", action="store_false")
    p.add_argument("--no-backup", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(fn=cmd_details)

    a = ap.parse_args()
    a.prefixes = [x.upper() for x in a.prefixes]
    a.fn(a)


if __name__ == "__main__":
    main()
