---
name: ve-mat-bang-ket-cau
description: Vẽ mặt bằng dầm sàn lưới đều (trục, cột, dầm, ký hiệu sàn, kích thước, bảng thống kê dầm) vào AutoCAD qua MCP server autocad-mcp. Hai chế độ - "tool" (một lần gọi draw_structural_plan agents=N, có con trỏ màu IA-n) và "agent" (chia 4 agent AI vẽ song song). Dùng khi người dùng gõ /ve-mat-bang-ket-cau <tool|agent> <mô tả bản vẽ>, hoặc nói "vẽ mặt bằng X nhịp ngang Y nhịp đứng", "vẽ lưới trục cột dầm trong AutoCAD".
argument-hint: "<tool|agent> <mô tả bản vẽ: số nhịp, bước nhịp, cột, dầm, sàn, số con trỏ...>"
---

# Vẽ mặt bằng kết cấu lưới đều (AutoCAD)

Cần MCP server **autocad-mcp** (có tool `draw_structural_plan`) và AutoCAD đang mở một bản vẽ. Thiếu một trong hai → báo người dùng, dừng.

## Cú pháp

```
/ve-mat-bang-ket-cau <tool|agent> <mô tả bản vẽ>
```

- **Từ đầu tiên** là chế độ: `tool` hoặc `agent` (xem bảng "Hai chế độ"). Thiếu hoặc không phải hai từ này → coi cả chuỗi là mô tả, dùng `tool`.
- **Phần còn lại** là mô tả tự nhiên bằng tiếng Việt. Tự đọc và chuyển thành tham số của `gen_spec.py`:

| Trong mô tả | Tham số | Không nói thì |
|---|---|---|
| "15 nhịp ngang", "15 nhịp phương X" | `--nx 15` | **Bắt buộc** - hỏi lại |
| "10 nhịp đứng", "10 nhịp phương Y" | `--ny 10` | **Bắt buộc** - hỏi lại |
| "nhịp 8m x 7m", "bước ngang 9000" | `--sx`, `--sy` (mm) | 8000 × 7000 |
| "cột 600", "cột 400x400" | `--col` (chỉ cột vuông) | 500 |
| "dầm ngang 300x700", "dầm dọc 250x500" | `--bx`, `--by` | Rộng 300, cao ≈ L/12 làm tròn lên 50 |
| "sàn S120", "cao độ +7.200", "tầng 2" | `--slab`, `--level`, `--floor` | S150, +3.600, TẦNG 1 |
| "tiêu đề ..." | `--title` | MẶT BẰNG DẦM SÀN TẦNG ĐIỂN HÌNH |
| "8 con trỏ", "6 agent" (chế độ `tool`) | `agents=` của tool | 4; tối đa 8, xin nhiều hơn → báo và dùng 8 |
| "nhanh", "không cần xem" (chế độ `tool`) | `agent_delay_ms=0` | 30 |
| "xóa bản vẽ cũ", "vẽ đè" | `clear_existing=true` | Theo bước 2 |

Ví dụ:

```
/ve-mat-bang-ket-cau tool 15 nhịp ngang 10 nhịp đứng, 8 con trỏ
/ve-mat-bang-ket-cau tool 6 nhịp ngang 4 nhịp đứng, nhịp 9m x 7.5m, cột 600, sàn S120 cao độ +7.200 tầng 2
/ve-mat-bang-ket-cau agent 15 nhịp ngang 10 nhịp đứng
```

Mô tả có ý không khớp bảng trên (cột chữ nhật, nhịp không đều, lỗ mở, dầm phụ...) → `gen_spec.py` không hỗ trợ: dựng spec rồi tự sửa JSON theo mẫu `get_structural_plan_template`, hoặc nói rõ phần nào bỏ qua. Chỉ hỏi lại phần bắt buộc còn thiếu; còn lại dùng mặc định và liệt kê cho người dùng biết.

## Hai chế độ - bản chất

| | `tool` | `agent` |
|---|---|---|
| Ai vẽ | Một lần gọi `draw_structural_plan` với `agents=N` | 4 agent AI riêng do agent chính tạo ra, mỗi agent một phần việc |
| "Agent" là gì | IA-1..IA-N chỉ là N hàng đợi lệnh vẽ trong một vòng lặp Python của MCP server, chạy xen kẽ mỗi agent một đối tượng mỗi lượt | Các phiên AI thật, tự đọc spec, tự gọi tool, tự kiểm tra |
| Con trỏ | Có: block hình mũi tên màu riêng (layer tạm `MCP_AGENT_CURSOR`), dời theo từng đối tượng, tự xóa khi xong | Không |
| Song song thật | Không (AutoCAD xử lý COM tuần tự; chỉ để minh họa) | Gọi tool đồng thời, nhưng AutoCAD vẫn xử lý COM tuần tự |
| Chi phí | Không tốn token, ~1 phút cho ~2000 đối tượng | Tốn token gấp nhiều lần, dễ chạm giới hạn API |
| Kết quả | Đồng nhất layer `KC_*`, dầm tự cắt qua cột, chống trùng nét, có audit | Phụ thuộc từng agent; có thể lệch kiểu layer giữa các phần |

Nếu người dùng hỏi nên chọn chế độ nào → khuyên `tool`, trừ khi họ muốn thử nghiệm điều phối nhiều agent AI.

## 1. Dựng spec (chung cho hai chế độ)

Script `scripts/gen_spec.py` (cùng thư mục với file SKILL.md này) ghi spec vào một thư mục tạm (dùng scratchpad/temp của phiên, không ghi vào project):

```
py -3 "<thư mục skill>/scripts/gen_spec.py" --nx <nhịp ngang> --ny <nhịp đứng> [các tham số khác] --out "<thư mục tạm>"
```

- Không có `py` → thử `python`. Không có Python → tự dựng JSON theo mẫu từ `get_structural_plan_template`.
- Script in một dòng JSON tóm tắt (số trục, cột, dầm, ô sàn). Báo tóm tắt này cho người dùng trước khi vẽ.

File ra: `full_spec.json` (chế độ `tool`) và `part1_grids.json`, `part2_columns.json`, `part3_beams.json`, `part4_slabs_schedule.json` (chế độ `agent`; các part 2-4 có `grids` rỗng để không vẽ lại trục).

## 2. Kiểm tra bản vẽ

`check_autocad_connection` rồi `get_drawing_info`.
- `insunits` khác 4 (mm) → báo người dùng.
- `modelspace_count` > 0 và mô tả không nói xóa → **hỏi** người dùng có xóa nội dung cũ không (`clear_existing=true` xóa toàn bộ ModelSpace). Không tự xóa.
- Mặt bằng sẽ bắt đầu từ gốc (0,0); bản vẽ có sẵn đồ ở đó → hỏi trước.

## 3a. Chế độ `tool`

Một lần gọi:

```
draw_structural_plan(spec_path_or_json="<thư mục tạm>/full_spec.json",
                     agents=<số con trỏ>, agent_delay_ms=30, clear_existing=<theo bước 2>)
```

- `agent_delay_ms`: 30 để nhìn rõ con trỏ; 0 = nhanh nhất. Bản vẽ lớn (> 3000 đối tượng) có thể giảm xuống 10.
- Đọc kết quả: `total_created`, `warnings`, `audit_summary.duplicate_beam_lines` (phải bằng 0), bảng phân việc `agents.agents[]` (IA-n, màu, phần việc, số bước).
- Kết quả `"ok": false` → **không gọi lại ngay** (dễ vẽ trùng). Trước hết `get_drawing_info`: nếu số đối tượng đã đủ thì phần vẽ đã xong, lỗi nằm ở bước sau (đã gặp `<unknown>.Name` khi `agents=8`) → chạy `audit_structural_plan` để kiểm tra (kết quả rất dài, chỉ trích các khóa `modelspace_count`, `counts_by_layer`, `duplicate_beam_lines`, `beam_mark_counts_in_plan`). Nếu vẽ dở → báo người dùng, hỏi có xóa và vẽ lại không.
- Xong → `zoom_extents`.

## 3b. Chế độ `agent`

Tạo 4 agent chạy nền **trong cùng một lượt** (song song), mỗi agent một file part. Đề bài mỗi agent phải tự đủ ngữ cảnh:
- Vai trò "agent k/4", bản vẽ đang mở, đơn vị mm; 3 agent khác đang vẽ cùng bản vẽ → **không** xóa/sửa đối tượng của người khác, **không** lưu, **không** đóng bản vẽ.
- Đường dẫn tuyệt đối file part của mình, tọa độ lưới (để tự kiểm tra).
- Cách vẽ: nạp tool autocad-mcp (`draw_structural_plan`, `query_entities`, `get_drawing_info`, `execute_python_com`); gọi `draw_structural_plan` với file part, `clear_existing=false`, `agents=1`. Nếu tool từ chối `grids` rỗng → tự vẽ bằng `execute_python_com` trên đúng layer `KC_COT` / `KC_DAM` / `KC_TEXT` / `KC_THONG_KE`, **không** vẽ trục.
- Gặp lỗi COM "Call was rejected by callee" / RPC busy → đợi vài giây rồi thử lại (tối đa ~5 lần); đếm đối tượng trước khi thử lại để không vẽ lặp.
- Kiểm tra số lượng bằng `query_entities` rồi báo cáo ngắn: cách vẽ, số đối tượng, layer, lỗi.

Phân việc: agent 1 = `part1_grids.json` (trục, bong bóng, kích thước, tiêu đề); agent 2 = cột; agent 3 = dầm; agent 4 = ký hiệu sàn + bảng thống kê.

Agent bị dừng giữa chừng (giới hạn API, lỗi) → kiểm tra bản vẽ để biết đã vẽ tới đâu, rồi **gửi tin cho chính agent đó** để làm tiếp, không tạo agent mới. Sau khi đủ 4 báo cáo: `get_drawing_info` đối chiếu tổng số, `zoom_extents`.

Lưu ý: ở chế độ này dầm không được cắt nét qua cột (cột và dầm nằm ở hai lần gọi khác nhau).

## 4. Báo cáo

Ngắn gọn bằng tiếng Việt: lưới (trục, bước nhịp, kích thước tổng), số cột / dầm / ô sàn, các tham số đã dùng mặc định, chế độ đã dùng và cách chia việc giữa các agent, cảnh báo nếu có. Nhắc bản vẽ **chưa lưu** - chỉ `save_drawing` khi người dùng yêu cầu và cho đường dẫn.
