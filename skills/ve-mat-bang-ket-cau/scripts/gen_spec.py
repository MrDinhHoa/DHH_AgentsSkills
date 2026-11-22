"""Dựng spec JSON mặt bằng dầm sàn lưới đều cho tool draw_structural_plan (autocad-mcp).

Ghi ra thư mục --out:
  full_spec.json            - toàn bộ mặt bằng (chế độ tool)
  part1_grids.json          - lưới trục + kích thước + tiêu đề  (chế độ subagent)
  part2_columns.json        - cột
  part3_beams.json          - dầm
  part4_slabs_schedule.json - ký hiệu sàn + bảng thống kê dầm
In ra 1 dòng JSON tóm tắt.

Ví dụ:  py -3 gen_spec.py --nx 15 --ny 10 --sx 8000 --sy 7000 --out <thư mục>
"""

import argparse
import json
import math
import os
import string
import sys

# Trục chữ bỏ I, J, O, Z (dễ nhầm với số) - quy ước thường dùng ở VN.
LETTERS = [c for c in string.ascii_uppercase if c not in "IJOZ"]


def letter_labels(n):
    out = []
    for i in range(n):
        if i < len(LETTERS):
            out.append(LETTERS[i])
        else:
            out.append(LETTERS[i // len(LETTERS) - 1] + LETTERS[i % len(LETTERS)])
    return out


def auto_depth(span):
    """h ~ L/12, làm tròn lên bội số 50 mm, tối thiểu 300."""
    return max(300, int(math.ceil(span / 12 / 50.0)) * 50)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--nx", type=int, required=True, help="số nhịp phương ngang (X)")
    p.add_argument("--ny", type=int, required=True, help="số nhịp phương đứng (Y)")
    p.add_argument("--sx", type=float, default=8000, help="bước nhịp X (mm)")
    p.add_argument("--sy", type=float, default=7000, help="bước nhịp Y (mm)")
    p.add_argument("--col", type=int, default=500, help="cạnh cột vuông (mm)")
    p.add_argument("--bx", default="", help="tiết diện dầm phương X, vd 300x700 (mặc định tự tính L/12)")
    p.add_argument("--by", default="", help="tiết diện dầm phương Y, vd 300x600")
    p.add_argument("--slab", default="S150", help="ký hiệu sàn")
    p.add_argument("--level", default="+3.600", help="cao độ")
    p.add_argument("--floor", default="TẦNG 1", help="tên tầng cho bảng thống kê")
    p.add_argument("--title", default="MẶT BẰNG DẦM SÀN TẦNG ĐIỂN HÌNH")
    p.add_argument("--out", required=True, help="thư mục ghi file")
    a = p.parse_args()

    def section(arg, span):
        if arg:
            b, h = arg.lower().replace("×", "x").split("x")
            return int(b), int(h)
        return 300 if span >= 6000 else 220, auto_depth(span)

    bx, hx = section(a.bx, a.sx)
    by, hy = section(a.by, a.sy)
    lx, ly = f"{bx}×{hx}", f"{by}×{hy}"

    xl = [str(i + 1) for i in range(a.nx + 1)]
    yl = letter_labels(a.ny + 1)
    xs = [round(i * a.sx) for i in range(a.nx + 1)]
    ys = [round(j * a.sy) for j in range(a.ny + 1)]

    style = {"scale": 100, "font_name": "Arial", "text_style": "VN_ARIAL"}
    grids = {"vertical": [{"label": l, "x": x} for l, x in zip(xl, xs)],
             "horizontal": [{"label": l, "y": y} for l, y in zip(yl, ys)]}
    no_grids = {"vertical": [], "horizontal": []}

    cols = [{"id": f"C-{c}{r}", "center": [x, y], "width": a.col, "height": a.col, "fill": "solid"}
            for c, x in zip(xl, xs) for r, y in zip(yl, ys)]

    beams = []
    for r, y in zip(yl, ys):
        for i in range(a.nx):
            beams.append({"id": f"D1-{r}-{xl[i]}{xl[i + 1]}", "mark": "D1", "section_label": lx,
                          "start": [xs[i], y], "end": [xs[i + 1], y], "b_mm": bx, "style": "dashed"})
    for c, x in zip(xl, xs):
        for j in range(a.ny):
            beams.append({"id": f"D2-{c}-{yl[j]}{yl[j + 1]}", "mark": "D2", "section_label": ly,
                          "start": [x, ys[j]], "end": [x, ys[j + 1]], "b_mm": by, "style": "dashed"})
    n1, n2 = (a.ny + 1) * a.nx, (a.nx + 1) * a.ny

    tags = [{"line1": a.slab, "line2": a.level, "position": [xs[i] + a.sx / 2, ys[j] + a.sy / 2]}
            for i in range(a.nx) for j in range(a.ny)]
    slabs = [{"id": "SLAB-1", "tags": tags}]

    title = {"plan_title": {"title": a.title, "subtitle": "TL 1 : 100",
                            "position": [xs[-1] / 2, -9000]}}
    sched = {"title": "THỐNG KÊ DẦM", "placement": "left",
             "headers": ["TẦNG", "TÊN DẦM", "TIẾT DIỆN", "SỐ LƯỢNG", "CAO ĐỘ"],
             "rows": [{"tang": a.floor, "ten_dam": "D1", "tiet_dien": lx, "so_luong": n1, "cao_do": f"{a.level} m"},
                      {"tang": a.floor, "ten_dam": "D2", "tiet_dien": ly, "so_luong": n2, "cao_do": f"{a.level} m"}],
             "total_beam_count": n1 + n2}

    def spec(g, c, b, s, dims, ann=None, tab=None):
        d = {"style": style, "grids": g, "columns": c, "beams": b, "slabs": s, "auto_grid_dimensions": dims}
        if ann:
            d["annotations"] = ann
        if tab:
            d["beam_schedule_table"] = tab
        return d

    files = {
        "full_spec.json": spec(grids, cols, beams, slabs, True, title, sched),
        "part1_grids.json": spec(grids, [], [], [], True, title),
        "part2_columns.json": spec(no_grids, cols, [], [], False),
        "part3_beams.json": spec(no_grids, [], beams, [], False),
        "part4_slabs_schedule.json": spec(no_grids, [], [], slabs, False, None, sched),
    }
    os.makedirs(a.out, exist_ok=True)
    for name, d in files.items():
        with open(os.path.join(a.out, name), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(json.dumps({
        "out": os.path.abspath(a.out),
        "grid_x": f"{xl[0]}..{xl[-1]} @ {a.sx:g}", "grid_y": f"{yl[0]}..{yl[-1]} @ {a.sy:g}",
        "size_mm": [xs[-1], ys[-1]], "columns": len(cols),
        "beams": {"D1 " + lx: n1, "D2 " + ly: n2}, "slab_tags": len(tags),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
