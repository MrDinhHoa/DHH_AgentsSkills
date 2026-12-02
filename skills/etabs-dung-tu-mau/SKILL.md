---
name: etabs-dung-tu-mau
description: Dựng mô hình ETABS mới với số tầng / chiều cao tầng / lưới trục mới nhưng giữ nguyên "bộ khung định nghĩa" của một mô hình có sẵn (vật liệu, tiết diện, load pattern, phổ phản ứng, load case, mass source, 50+ tổ hợp, thiết lập thiết kế), rồi dựng cột-dầm-sàn và gán tải sàn / tải tường lên dầm theo tên pattern của mô hình mẫu — qua tool build_etabs_model với khóa spec definitions_from. Dùng skill này khi người dùng muốn "dựng trên model hiện có", "lấy model cũ làm mẫu", "giữ tổ hợp / load pattern của model này", "đổi cao độ tầng / thêm tầng / đổi số tầng của model ETABS đang có", "chỉnh cao độ trong model hiện có", hoặc dựng nhanh khung BTCT N tầng có tải SDL / LL / tường (kN/m² × chiều cao tường) dùng lại bộ tổ hợp chuẩn của công ty — kể cả khi họ chỉ nói "dựng model 10 tầng từ file mẫu" hay "copy định nghĩa tải sang model mới".
---

# Dựng mô hình ETABS từ mô hình mẫu (đổi tầng / lưới, giữ định nghĩa)

Đã chạy thật trên ETABS 18.0.2 (02/12/2026): mẫu 7 tầng có 14 pattern, 53 tổ hợp, phổ `PhoPP` → mô hình
10 tầng × 3.2 m, lưới 10×8 nhịp không đều: 990 cột, 1780 dầm, 800 sàn, 1600 tải sàn, 1602 tải tường,
43 bảng định nghĩa áp một lần 0 lỗi, ~28 s.

## Vì sao phải làm theo cách này

- **ETABS 18 không cho đổi tầng của mô hình đã có**: `Story.SetStories_2` trả `ret=1` (kể cả khi đã xóa hết
  phần tử), bảng `Story Definitions` có `import_type = 1` (không sửa tương tác được). `SetStories_2` chỉ chạy
  ngay sau `InitializeNewModel` + `NewBlank`/`NewGridOnly`.
- Nên quy trình là: **đọc định nghĩa từ mẫu → tạo mô hình mới đúng tầng/lưới → ghi lại định nghĩa → dựng hình → gán tải**.
  Tất cả nằm trong tool `build_etabs_model` của MCP server `etabs-mcp` khi spec có `definitions_from` (code: `src/csi_mcp/model_transfer.py` trong repo Structure-MCP). Tool chưa có `definitions_from` → server cũ: `git pull` repo Structure-MCP rồi khởi động lại MCP client.
- Đừng thử sửa tầng bằng tay qua API trên mô hình cũ, và đừng xóa hình học của mô hình mẫu - không cần.

## Quy trình

### 1. Bảo vệ mô hình đang mở

- `get_model_info`: xem ETABS đang mở file nào, có `locked` không. Tool sẽ **thay mô hình đang mở** (phần
  chưa lưu sẽ mất) → hỏi người dùng nếu file đang mở chưa lưu.
- Mô hình mẫu là file `.edb` gốc của người dùng → **không ghi vào nó**. Tool tự mở mẫu để đọc, không lưu mẫu;
  `save_path` phải khác file mẫu (tool từ chối nếu trùng). Muốn chắc hơn: copy mẫu ra file riêng rồi trỏ vào bản copy.

### 2. Đọc mẫu để chọn tên pattern

`get_load_patterns`, `get_load_combinations` trên mẫu (mở bằng `open_model` nếu chưa mở). Ghép yêu cầu của
người dùng với pattern có sẵn, ví dụ: tải hoàn thiện → `SDL`, hoạt tải → `LLR`/`LLA`…, tường xây lên dầm →
`BW`. Không chắc pattern nào → hỏi người dùng, đừng tự tạo pattern mới (tổ hợp của mẫu sẽ không dùng nó).

### 3. Viết spec

```json
{
  "units": "kN_m_C",
  "definitions_from": "<đường dẫn mẫu .edb>",
  "grid": {"x_spacings": [4.6, 5.1, 7.7], "y_spacings": [5, 5, 4]},
  "stories": {"count": 10, "height": 3.2},
  "base_elevation": 0,
  "frame_sections": [{"name": "C50x50", "material": "B25", "depth": 0.5, "width": 0.5},
                     {"name": "D30x60", "material": "B25", "depth": 0.6, "width": 0.3}],
  "slab_sections": [{"name": "S120", "material": "B25", "thickness": 0.12}],
  "columns": [{"section": "C50x50", "at": "all"}],
  "beams": [{"section": "D30x60", "direction": "both"}],
  "slabs": [{"section": "S120", "panels": "all"}],
  "supports": "fixed",
  "diaphragm": "D1",
  "slab_loads": [{"pattern": "SDL", "value": 2.0}, {"pattern": "LLR", "value": 1.5}],
  "beam_loads": [{"pattern": "BW", "value": 4.68, "stories": ["Story1", "...", "Story9"]}],
  "save_path": "<đường dẫn lưu mới .edb>"
}
```

- **Không** khai báo `load_patterns` / `combinations` - lấy từ mẫu.
- Vật liệu dùng tên có trong mẫu (`get_materials`). Tiết diện cùng tên đã có trong mẫu thì giữ định nghĩa của mẫu.
- **Tải tường lên dầm** (người dùng hay cho kN/m² "tùy chiều cao mà nhân lên"):
  `q = kN/m² × (chiều cao tầng − chiều cao dầm)`, ví dụ 1.8 × (3.2 − 0.6) = 4.68 kN/m. Mặc định không gán
  cho dầm tầng mái (không có tường phía trên) - nói rõ giả định này với người dùng.
- Lưới không đều vẫn có đường trục (ghi qua bảng `Grid Definitions - Grid Lines`).

Kiểm tra trước: `build_etabs_model(spec, dry_run=true)` → số cột/dầm/sàn.

### 4. Chạy và đọc báo cáo

`build_etabs_model(spec)`. Đọc kỹ `definitions_transfer` trong kết quả:

| Mục | Ý nghĩa |
|---|---|
| `load_patterns.set` / `removed_defaults` | pattern chép từ mẫu; `Dead`/`Live` mặc định của mô hình mới đã xóa |
| `staged` | các bảng đã chép (số dòng) |
| `apply.ok`, `apply.messages` | kết quả `ApplyEditedTables` (một lần cho mọi bảng); lỗi thì xem `messages` |
| `skipped` | bảng gắn tên tầng cũ (gió/động đất nhập tay theo tầng) - **không chép**, phải báo người dùng |
| `warnings` | vd pattern gió/động đất chỉ chép tên/loại, chưa có tải ngang tự động |

### 5. Kiểm chứng trên ETABS (không tin báo cáo suông)

- `get_model_info`, `get_stories`: số tầng, cao độ đỉnh.
- `get_load_patterns`, `get_load_combinations`, `get_load_cases`: khớp mẫu (trừ pattern `~` tự sinh).
- `get_database_table` `Mass Source Definition`, `Load Case Definitions - Response Spectrum` (hàm phổ).
- `get_database_table` `Area Load Assignments - Uniform` / `Frame Loads Assignments - Distributed` với
  `load_patterns=[...]`: `total_records` = số ô × số pattern / số dầm có tải.

### 6. Báo người dùng

Số phần tử, tải, số tổ hợp; **những gì không chép** (`skipped`, gió/động đất theo tầng cần nhập lại cho công
trình mới); giả định đã đặt (tiết diện, chiều cao tường, tầng mái); đường dẫn file đã lưu. Không chạy phân tích
trừ khi được yêu cầu.

## Bẫy đã gặp (đừng lặp lại)

- Bảng Database Table (cả hiển thị và editing) **chỉ trả dòng của pattern/case/combo đang được chọn để hiển thị**;
  sau khi mở file có thể chỉ còn 1 pattern → đọc thiếu dữ liệu mà không báo lỗi. `model_transfer.select_all_for_display`
  chọn tất cả trước khi đọc; nếu tự đọc bảng bằng tool, truyền `load_patterns`/`load_cases`/`load_combos`.
- Tên cột ở dạng editing khác dạng hiển thị (`Is Auto Load` vs `IsAuto`, `Grid Line Type` vs `LineType`).
- Áp từng bảng một sẽ lỗi thứ tự (cốt thép trước tiết diện, damping trước case phổ) → stage tất cả rồi
  `ApplyEditedTables` một lần.
- Không xóa được pattern khi còn load case cùng tên → xóa case trước.
- Lỗi giữa chừng có thể để ETABS ở mô hình trống chưa lưu → luôn lấy mẫu từ **file** chứ không phải `current`
  khi chạy lại.
