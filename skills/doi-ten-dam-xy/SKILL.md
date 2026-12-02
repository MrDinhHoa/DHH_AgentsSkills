---
name: doi-ten-dam-xy
description: Đổi tên dầm theo phương X/Y trong bản vẽ AutoCAD LT đang mở (vd 3.G3 → 3.GX3 / 3.GY3, 3.B2 → 3.BX2 / 3.BY2) dựa vào góc xoay text tên dầm, sao lưu và lưu file, rồi lập bảng thống kê tên cũ → tên mới (bỏ trùng) xuất CSV và chèn TABLE vào bản vẽ, và cập nhật bảng thống kê dầm (beam schedule) có sẵn trong bản vẽ theo tên mới (tách dòng X/Y, giữ kích thước/ghi chú). Dùng skill này mỗi khi người dùng muốn đổi/cập nhật/phân loại tên dầm, ký hiệu dầm, dầm chính/dầm phụ (G, B, D, DP…) theo phương X, Y, ngang/dọc trong file .dwg, hoặc muốn thống kê/lập bảng đổi tên dầm, hoặc "cập nhật bảng thống kê dầm theo tên đã điều chỉnh" sau khi copy một bảng vào, sắp xếp bảng dầm theo GX/GY/BX/BY, thêm cột tên cũ để so sánh, đánh số lại tên dầm cho liên tục và đổi text tương ứng, hay điều chỉnh/sắp xếp/nhân đôi các chi tiết dầm (mặt cắt, beam detail) theo bảng tên cũ-mới — kể cả khi họ chỉ nói "cập nhật tên dầm theo X Y", "dầm nào theo phương X thì thêm X" hay "làm tương tự cho dầm .B".
---

# Đổi tên dầm theo phương X/Y (AutoCAD LT)

Quy trình này đã dùng thành công trên Drawing3.dwg (AutoCAD LT 2025): 319 dầm G và 168 dầm B,
kèm bảng thống kê 58 dòng chèn vào bản vẽ.

## Cách hoạt động và vì sao

- AutoCAD LT không có COM/.NET để điều khiển từ ngoài. Repo **Structure-MCP** có sẵn
  `scripts/run_in_dwg.py`: script này kích hoạt cửa sổ bản vẽ, gõ `(load "file.lsp")`
  và tự bấm "Load Once/Always Load" ở hộp thoại bảo mật. Mọi thao tác đều là AutoLISP
  được sinh ra rồi nạp theo cách đó.
- Text tên dầm thường đặt song song với dầm, nên **góc xoay của text là phương của dầm**.
  Hay gặp bản vẽ chỉ có text trong model space, không có LINE/POLYLINE nét dầm (vd nét dầm
  nằm ở file khác), nên cách này dùng được cả khi không có hình học.
- Góc được quy về khoảng [0,180). Mặc định góc ≤ 45° hoặc ≥ 135° là **X**, còn lại là **Y**.
  Công trình có cánh nhà xoay (18°, 40°, 64°…) sẽ có nhiều text xiên, nên phải hỏi người
  dùng cách xử lý trước khi đổi.

Toàn bộ phần kỹ thuật nằm trong `scripts/beam_xy.py` của skill này. Trong các lệnh dưới đây:

- `<beam_xy>` = `scripts\beam_xy.py` trong **thư mục của skill này** (nơi có file SKILL.md đang đọc).
- `<py>` = `.venv\Scripts\python.exe` trong repo **Structure-MCP** (có sẵn `pywin32`).

Cần có repo Structure-MCP trên máy. Script tự tìm repo theo thứ tự: biến `STRUCTURE_MCP_DIR` →
thư mục hiện tại hoặc thư mục cha → thư mục anh em của repo DHH_AgentsSkills →
mục `"Structure-MCP"` trong `~\.agent-skills\paths.json`. Không tìm thấy thì script báo lỗi.
Khi đó hỏi người dùng đường dẫn, rồi đề nghị lưu vào `paths.json`.

File tạm và log nằm ở `%LOCALAPPDATA%\StructureMCP\beam_xy_out\` (đổi bằng biến `BEAM_XY_OUT`).

## Quy trình

### 1. Kiểm tra bản vẽ đang mở

Tìm tiến trình `acadlt` và tiêu đề cửa sổ để biết bản vẽ nào đang mở. Script chỉ làm việc
với bản vẽ **đang mở** trong AutoCAD; nếu chưa mở thì nhờ người dùng mở.

### 2. Đọc và thống kê (không sửa gì)

```
<py> <beam_xy> dump --dwg Drawing3.dwg --prefixes G,B
```

`--prefixes` là các ký hiệu loại dầm người dùng nhắc tới. Lệnh in ra:
- số text đúng dạng `N.Pk` (sẽ đổi), số text đã đổi trước đó, và text có `.P` nhưng sai dạng;
- phân bố theo layer và theo tên;
- số text 0°, 90°, xiên, số X/Y dự kiến;
- danh sách text **sát ngưỡng** (±10° quanh 45°/135°).

### 3. Hỏi người dùng những gì chưa rõ

Hỏi bằng AskUserQuestion, gom vào một lần và chỉ hỏi những điểm thực sự chưa rõ:
- **Dầm xiên**: theo trục gần nhất (khuyên dùng), chỉ đổi dầm 0°/90°, hay theo lưới riêng của
  từng cánh nhà (khi đó cần người dùng cho góc lưới; có thể chạy theo từng layer/khu với
  `--threshold` khác nhau).
- **Cách xác định phương**: xác nhận dùng góc text, nhất là khi model space không có nét dầm.
- **Layer**: nếu text nằm ở nhiều layer thì đổi tất cả hay chỉ một số (`--layers "L1;L2"`).
- **Lưu file**: sao lưu rồi lưu đè (mặc định), hay chỉ sửa trong bản vẽ đang mở (`--no-save`).

Ở các lần sau trong cùng hội thoại (vd "làm tiếp cho dầm .B"), dùng lại các lựa chọn đã có
và không hỏi lại.

### 4. Đổi tên

```
<py> <beam_xy> rename --dwg Drawing3.dwg --prefixes G,B
```

Lệnh này:
1. chép file .dwg trên đĩa thành `<tên>_backup_<thời gian>.dwg` cùng thư mục;
2. đổi tên trong một nhóm UNDO, nên người dùng gõ `U` một lần là hoàn tác hết;
3. ghi log `rename_<tên>_<thời gian>.txt` (handle|layer|góc|tên cũ|tên mới);
4. QSAVE và kiểm tra thời gian lưu của file.

Bản sao lưu là file **trên đĩa**. Nếu bước `dump` báo có thay đổi chưa lưu thì bản sao lưu
không chứa các thay đổi đó; báo người dùng biết.

Sau khi đổi, chạy lại `dump` để xác nhận "Text khớp dạng chuẩn" bằng 0.

### 5. Bảng thống kê (khi người dùng yêu cầu)

```
<py> <beam_xy> table --dwg Drawing3.dwg
```

- Gộp mọi log đổi tên của bản vẽ đó (hoặc chỉ các log truyền qua `--logs`) và bỏ các cặp
  tên cũ→mới trùng nhau. Cột "Số lượng" là số text có cùng cặp.
- Xuất `bang_doi_ten_<tên>.csv` (UTF-8 BOM, mở được bằng Excel).
- Chèn TABLE 4 cột STT | Tên cũ | Tên mới | Số lượng. Bảng đặt bên phải EXTMAX 5000 đơn vị
  (`--offset`), hoặc tại `--at x,y`. Chữ cao 500 (`--text-height`). Tiêu đề đổi bằng `--title`.
  Có sao lưu và lưu file như bước 4.
- Chỉ muốn CSV/bảng trong chat thì dùng `--no-insert`.

Tiếng Việt trong bảng được ghi dạng `\U+XXXX`. Nếu chữ hiển thị lỗi, đổi text style của bảng
sang font Unicode (Arial).

### 6. Cập nhật bảng thống kê dầm có sẵn (beam schedule)

Dùng khi người dùng copy/có sẵn một TABLE thống kê dầm (cột đầu là tên dầm dạng cũ, các cột
sau là kích thước, ghi chú…) và muốn cập nhật theo tên mới. Lệnh dùng log đổi tên ở bước 4.

Bước 1. Xem kế hoạch (chỉ đọc):
```
<py> <beam_xy> schedule --dwg Drawing3.dwg --prefixes G,B --plan
```
Lệnh tự tìm bảng có cột đầu chứa tên dầm dạng cũ. Nếu có nhiều bảng như vậy thì chỉ rõ bằng
`--handle`. Kết quả liệt kê:
- tên **tách thành nhiều dòng**: dầm có cả text X và Y trên mặt bằng;
- tên **đổi tại chỗ**;
- tên **không có trong log**: có trong bảng nhưng không có trên mặt bằng.

Bước 2. Hỏi người dùng (gom vào một lần, bỏ qua câu đã được trả lời trong hội thoại):
- **Tên có cả X và Y**: tách thành 2 dòng, X trước Y, cùng kích thước/ghi chú (khuyên dùng),
  hay ghi chung một dòng. Script hiện chỉ hỗ trợ tách dòng; nếu người dùng muốn ghi chung thì
  sửa lệnh trong script.
- **Tên không có trên mặt bằng**: giữ nguyên, xoá (`--delete 3.G21,...`), hay gán X/Y. Gán X/Y
  thì sửa tay ô đó sau khi chạy.
- **Dầm có trên mặt bằng nhưng bảng gốc không có dòng** (so danh sách tên ở bước dump/table với
  bảng; vd `4.GX1C`): thêm dòng chép từ một dòng có sẵn bằng `--add-row 4.G1=4.GX1C`. Dòng mới
  nằm ngay sau dòng của 4.G1, cùng kích thước/ghi chú; nhắc người dùng kiểm tra lại kích thước.
- **Sửa tại chỗ** (`--in-place`) hay **tạo bản copy** bên phải bảng gốc (mặc định, cách
  `--gap` 5000).

Bước 3. Chạy lại lệnh với các lựa chọn, bỏ `--plan`. Lệnh sẽ sao lưu file, sửa trong một nhóm
UNDO, lưu file, rồi đọc lại bảng để kiểm tra số dòng và việc không còn tên dạng cũ. Định dạng ô
(màu chữ, chiều cao chữ, căn lề) được chép từ dòng gốc sang dòng mới.

### 7. Sắp xếp bảng và thêm cột tên cũ

```
<py> <beam_xy> format --dwg Drawing3.dwg --prefixes G,B --handle C85 --plan
```
- Sắp xếp các dòng dầm theo nhóm GX → GY → BX → BY, trong mỗi nhóm theo số dầm. Muốn thứ tự
  khác thì dùng `--order BX,BY,GX,GY`.
- Muốn sắp theo **cột tên cũ** (để đối chiếu) thì dùng `--by old`: G trước B, theo số, dòng cùng tên
  cũ thì X trước Y. Bảng phải có sẵn cột tên cũ.
- Thêm cột "OLD NAME / TÊN CŨ" ngay trước cột tên mới, tra tên cũ từ log. Cột này lấy định dạng
  của cột tên, và tiêu đề hai dòng giữ nguyên mã màu. Nếu bảng đã có cột tên cũ thì không thêm.
  Đổi chữ tiêu đề bằng `--old-header-en` / `--old-header-vi`; không muốn thêm cột thì dùng
  `--no-old-col`.
- Khi chuyển dòng, màu chữ ghi trong nội dung ô (vd `{\C3;400x700}`) đi theo dòng. Màu đặt ở
  thuộc tính ô thì giữ theo vị trí.
- Xem kết quả `--plan`, rồi bỏ `--plan` để chạy thật (có sao lưu, UNDO, lưu file, đọc lại bảng).

### 8. Đánh số lại liên tục (khi người dùng muốn số dầm liền nhau)

```
<py> <beam_xy> renumber --dwg Drawing3.dwg --prefixes G,B --handle C85 --plan
```
- Đánh số lại cột tên mới thành 1, 2, 3… trong từng nhóm (tầng + GX/GY/BX/BY), **theo thứ tự
  dòng trong bảng**. Vì vậy hãy chạy `format` trước. Cột tên cũ giữ nguyên.
- Tên có hậu tố (cần `--allow-suffix`) không được đánh số riêng mà đi theo tên gốc: 4.GX1C
  luôn mang số mới của 4.GX1.
- Đổi luôn mọi text trên mặt bằng trong một lượt. Mỗi text tra bảng một lần, nên các tên đổi
  nối nhau (GY13→GY7 trong khi GY20→GY12) không bị đổi chồng.
- **Luôn chạy `--plan` và cho người dùng xem danh sách đổi số trước khi chạy thật.** Người dùng
  thường đưa ví dụ minh hoạ không khớp với cách đánh số liên tục (vd nói "GY13 thành GY12" trong
  khi thực tế GY13 thành GY7). Nếu ví dụ lệch thì hỏi lại.
- Sau khi chạy, script đối chiếu số text của từng tên trước/sau (phải "KHỚP"), và ghi
  `renumber_map_<tên>_*.txt`. Các lệnh `table`/`schedule`/`format` về sau tự áp dụng map này,
  nên tên mới luôn là số hiện hành.
- Các bảng khác trong bản vẽ có ghi tên mới (vd bảng tên cũ→tên mới từ bước 5) **không** tự
  cập nhật. Hỏi người dùng muốn cập nhật, xoá hay để nguyên.

### 9. Điều chỉnh chi tiết dầm (beam detail sheets) theo bảng tên cũ/mới

Dùng khi bản vẽ có các tờ chi tiết dầm: lưới ô, mỗi ô có tiêu đề tên dầm **cũ** (vd MTEXT
`{\W0.75;3.G3}` hay `3.G22(#)`) và mặt cắt, thép, kích thước bên dưới. Lệnh cần một bảng có
**cả cột tên cũ và tên mới**; nếu chưa có thì chạy `format` ở bước 7 trước.

```
<py> <beam_xy> details --dwg "3FL_Cap Nhat Ten Dam.dwg" --prefixes G,B --plan
```

`--plan` chỉ đọc và in ra:
- bảng dùng làm nguồn, lưới ô (bước cột × hàng), số tờ và bước tờ;
- các loại đối tượng được coi là **nội dung ô** (loại + layer có mặt trong ≥ 50% số ô);
- đối tượng nằm trong ô nhưng thuộc khung, ví dụ ô tỉ lệ hay đường kẻ thanh tiêu đề. Những đối
  tượng này giữ nguyên vị trí;
- tên cũ có chi tiết nhưng không có tên mới, và tên mới không có chi tiết nguồn;
- số tờ phải thêm, cùng các **đối tượng chắn chỗ** tờ mới (thường là bảng đặt cạnh các tờ);
- bố trí dự kiến từng ô (`details_plan.txt` trong thư mục log).

Hỏi người dùng (gom vào một lần, bỏ qua câu đã được trả lời):
- **Tên cũ ứng với cả X và Y**:
  - nhân đôi ô (`--split copy`, mặc định): mỗi tên mới một ô, chép nguyên hình;
  - ghi chung một tiêu đề (`--split combine`), ví dụ "3.GX3, 3.GY2".
- **Ô của tên cũ không còn dùng**:
  - đánh dấu (`--unused mark`, tiêu đề thêm " - KHÔNG DÙNG");
  - giữ nguyên (`keep`);
  - xoá (`delete`).
- **Tên mới không có chi tiết nguồn** (vd 5.B6 chỉ có ô 5.B6A): bỏ qua (mặc định), chép từ ô
  khác bằng `--source 5.B6=5.B6A`, hoặc dùng chung chi tiết với tên khác (không tạo ô).
- **Tên cũ có chi tiết nhưng người dùng muốn đặt tên mới** (không có trong bảng): thêm cặp bằng
  `--pair R.G37=R.GX28 R.G38=R.GY22`; ô được xếp theo tên mới như các ô khác.
- **Tờ cuối là khung nhỏ** (vd chỉ 1 hàng, khung là các block "Beam Frame" riêng, tiêu đề ô lệch
  vài trăm đơn vị so với lưới): script tự bù cột thiếu, nhưng khung thì phải chuẩn bị trước. Xoá
  khung nhỏ, chép khung tờ trước (cộng bước tờ, đổi " 02" thành " 03" trong tiêu đề "DETAIL"), dời
  các ô của tờ đó cho thẳng hàng lưới, QSAVE. Hỏi người dùng trước khi làm.
- **Tiêu đề ô trùng nhau** (lệnh dừng báo "xuất hiện nhiều lần"): thường là gõ nhầm, vd hai ô
  5.G17 trong khi bảng có 5.G17A mà không có ô. Hỏi người dùng ô nào là tên nào, sửa tiêu đề ô
  đó (giữ mã định dạng `{\W0.75;\C4;...}`) rồi chạy lại.
- **Thứ tự ô**: lệnh luôn xếp lại theo tên mới, GX → GY → BX → BY rồi theo số (`--order`), chạy
  theo hàng trong từng tờ, tờ nối tờ. Ô không dùng xếp cuối.
- **Chỗ đặt tờ mới**: tờ mới chép nguyên khung tờ cuối, đặt bên phải theo bước tờ, và số tờ trong
  tiêu đề tự tăng (`--sheet-title-key`, mặc định "DETAIL -"). Nếu có đối tượng chắn chỗ thì hỏi:
  dời sang phải bằng `--move HANDLE,...`, hoặc đặt chỗ khác (khi đó cần sửa script).

Chạy thật thì bỏ `--plan` và thêm các tuỳ chọn đã chọn. Lệnh sẽ:
1. sao lưu file;
2. dời đối tượng chắn chỗ, chép khung tờ mới;
3. chép từng ô nguồn tới vị trí mới và đổi tiêu đề (giữ mã định dạng và hậu tố như `(#)`);
4. xoá các ô gốc, tất cả trong một nhóm UNDO, rồi lưu file;
5. đọc lại và so **từng ô với ô nguồn** (loại, layer, vị trí tương đối, nội dung chữ), đồng thời
   xác nhận khung các tờ cũ không mất đối tượng nào.

Báo cáo: bảng bố trí theo tờ, ô tách đôi, ô không dùng, đối tượng đã dời, kết quả kiểm tra. Mỗi
lần chạy là một nhóm UNDO, nên gõ `U` một lần là hoàn tác.

### Log

Mọi log nằm ở `%LOCALAPPDATA%\StructureMCP\beam_xy_out\`. Log của các lần chạy trước tháng 12/2026 nằm ở `scripts\beam_xy_out\` trong repo Structure-MCP; khi cần thì truyền bằng `--logs`:
- `rename_<tên>_*.txt`: đổi tên lần đầu;
- `renumber_map_<tên>_*.txt`: các lần đánh số lại;
- `renumber_texts_<tên>_*.txt`: handle từng text đã đổi số.

Lệnh tự gom log theo tên bản vẽ. Chỉ dùng `--logs` khi cần chọn tay.

Khi có nhiều bảng chứa tên dầm, lệnh dừng và liệt kê handle; chọn bằng `--handle`. Nếu bản vẽ
không mở trong AutoCAD, script báo ngay kèm danh sách bản vẽ đang mở.

## Báo cáo cho người dùng

Trả lời bằng tiếng Việt, ngắn gọn:
- số text đổi thành X / Y, chia theo loại dầm;
- quy tắc đã dùng;
- vị trí file sao lưu (đường dẫn đầy đủ) và cách hoàn tác (`U`);
- **các text cần xem lại**: những text sát ngưỡng (ghi handle, góc, tên cũ→mới), và những
  nhóm cùng tên mà góc lệch nhau bất thường (vd ba text 36° và một text 45.4° cùng là 3.G24).
  Đây là phần người dùng thấy hữu ích nhất.
- Khi có bảng: trình bày bảng markdown (có thể chia 2 cột cho gọn), đường dẫn CSV, vị trí và
  handle của TABLE.
- Khi cập nhật bảng thống kê dầm: số dòng trước/sau, danh sách tên tách đôi / đổi tại chỗ /
  xoá / giữ nguyên, handle và vị trí bảng mới. Đếm số tên tách đôi từ kết quả của script,
  đừng ước lượng.

## Xử lý sự cố

- **"không thấy …done"**: AutoCAD có thể đang giữa một lệnh hoặc mở hộp thoại. Nhờ người
  dùng nhấn Esc rồi chạy lại.
- **Text sai dạng** (vd `3G3`, MTEXT có định dạng): script không đổi những text này mà liệt kê
  ra ở bước dump. Hỏi người dùng có muốn xử lý riêng không.
- **Tên có chữ hậu tố** (vd `4.G1C`): nếu người dùng đồng ý, thêm `--allow-suffix` cho mọi lệnh
  (`dump`, `rename`, `table`…), khi đó `4.G1C` thành `4.GX1C`. Dấu cách thừa ở đầu/cuối text luôn
  được bỏ khi đổi tên.
- **AutoCAD không phản hồi lệnh load** (file .lsp được sinh nhưng không có kết quả): thường do
  người dùng đang thao tác hoặc AutoCAD đang giữa lệnh. Chờ một lát rồi chạy lại một lần; nếu
  vẫn không được thì nhờ người dùng nhấn Esc.
- **LISP viết tay không chạy** (không thấy file `.done`, kể cả khi đã bọc `vl-catch-all-apply`):
  thường do hộp thoại bảo mật với file .lsp đã nạp trước đó. Kiểm tra bằng `read_tables` xem lần
  trước đã sửa gì chưa (tránh làm trùng), rồi lưu LISP sang **tên file mới** và chạy lại.
- **Tầng ghi bằng chữ** (vd `R.G4` tầng mái, `RF.B2`): đã hỗ trợ sẵn qua `FLOOR` trong
  `beam_xy.py` (1–2 chữ số hoặc 1–2 chữ cái). Khi sắp xếp, tầng chữ đứng sau tầng số.
- **Tên khác dạng `N.Pk`** (vd `G3` không có tầng, hoặc `3-G3`): sửa `std_pattern` và các regex
  trong `beam_xy.py` cho phù hợp thay vì đổi tay.
