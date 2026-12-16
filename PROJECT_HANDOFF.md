# PROJECT_HANDOFF.md

- **Thời gian cập nhật:** 16/12/2026

## Trạng thái chung

- **Build / Kiểm thử:** Repo không có bước build/test tự động; kiểm chứng bằng `sync-skills -NoPull` và kiểm tra file đích.
- **Tổng số skill hiện có:** **52 skill** (đã đồng bộ đầy đủ vào `~\.claude\skills`, `~\.gemini\config\skills` và `~\.codex\skills`).
- **Git:** Nhánh `main`, thay đổi đến phiên `16/12/2026` đã commit và push (`582e42a`).

## Nhật ký phiên

### 16/12/2026 — Claude Code
- `rules\agent-skills-rules.md`: thêm mục **"Ngôn ngữ trả lời"** ở đầu - luôn trả lời người dùng bằng tiếng Việt (câu trả lời, ghi chú giữa các bước, câu hỏi xác nhận, báo cáo), giữ nguyên thuật ngữ / tên lệnh / tên file / code; chỉ đổi ngôn ngữ khi người dùng yêu cầu hoặc viết cho người đọc khác.
- Chạy `sync-skills -NoPull`: 52 skill vào cả 3 đích, quy tắc chèn vào `~\.claude\CLAUDE.md`, `~\.gemini\config\AGENTS.md`, `~\.codex\AGENTS.md` (đã kiểm tra có dòng mới). Commit và push `582e42a`.

### 04/12/2026 — Claude Code
- Sau khi tổ chức lại workspace (thư mục `Structure MCP` nay có dấu cách): `doi-ten-dam-xy/scripts/beam_xy.py` tìm repo anh em theo cả tên `Structure-MCP` và `Structure MCP`.
- Tạo `~\.agent-skills\paths.json` trên máy chính (ánh xạ `CS_PiBIM`, `Structure-MCP` sang vị trí mới) và chạy lại `install.bat` để `sync-skills` trỏ đúng vị trí repo.
- Thêm script ngoài repo `git-commit-all` (thư mục `01_Script` của workspace, chưa nằm trong git): quét mọi repo có thay đổi, hỏi từng repo, bỏ qua file bí mật, tùy chọn push. Đã thử trong thư mục thử; phần hỏi đáp khi chạy tay và trường hợp push bị từ chối chưa kiểm thử.

### 02/12/2026 — Claude Code
- `sync-skills.ps1` thêm đích **Codex**: skill → `$CODEX_HOME\skills` (mặc định `~\.codex\skills`, không đụng `.system`), quy tắc chung → `~\.codex\AGENTS.md`. Cập nhật `rules\agent-skills-rules.md`, `skills\sync-skills\SKILL.md`, `README.md`, `AGENTS.md`, `CLAUDE.md`.
- Chạy `sync-skills -NoPull`: 50 skill vào cả 3 đích; `codex exec` xác nhận thấy `bat-dau-phien`, `ket-thuc-phien`, `sync-skills`, `dieu-phoi-agent` và khối quy tắc.
- Chuyển 2 skill từ repo Structure-MCP sang đây: `etabs-dung-tu-mau` (dựng ETABS từ mô hình mẫu, tool `build_etabs_model` + `definitions_from`) và `doi-ten-dam-xy` (đổi tên dầm X/Y trong AutoCAD LT; `scripts/beam_xy.py` tự tìm repo Structure-MCP, log ở `%LOCALAPPDATA%\StructureMCP\beam_xy_out`). Thêm vào bảng `README.md`; `sync-skills -NoPull` cài cho cả 3 agent, bản cài tìm đúng repo Structure-MCP.

### 01/12/2026 — Antigravity
- Tạo mới skill `youtube-analyze` (`skills/youtube-analyze/SKILL.md` + `scripts/fetch_youtube.py`) đọc metadata, chapters và transcript YouTube cục bộ qua `uv` (`youtube-transcript-api` + `yt-dlp`), miễn phí không cần API key.
- Cập nhật `README.md` (thêm `youtube-analyze` vào mục 1) và đồng bộ bằng `sync-skills -NoPull`.
- Phân tích 2 video YouTube về Văn phòng 3D AI (`4DEnolsWK-4`, `dlPWAJwLiWw`), chốt kiến trúc qua `/grill-me`, xuất bản kế hoạch và khởi tạo project mới `AgentOffice3D` (thư mục anh em cùng thư mục cha) hoàn thành Phase 1 cùng `codex`.

### 23/11/2026 — Antigravity
- Thêm skill `graphify` (`skills/graphify/SKILL.md` + 8 file `references/*.md` từ `Graphify-Labs/graphify`, nhánh `v8`, gói Windows dùng chung cho Claude Code & Antigravity; không tạo `.graphify_version` để tránh ghi đè ngoài `sync-skills`).
- Cập nhật `README.md` (thêm `graphify` vào mục 1).
- Chạy `sync-skills -NoPull` đồng bộ thành công đủ 49 skill vào máy.
- Cài CLI `graphifyy 0.9.115` kèm extras `[pdf,office,mcp]` qua `uv tool install --force "graphifyy[pdf,office,mcp]"` và xác nhận import thành công (`pypdf`, `docx`, `openpyxl`, `mcp`).
- Cập nhật `.gitignore` (thêm `graphify-out/`) và tạo `.graphifyignore` (loại trừ `skills/design-taste-frontend/assets/` khi chạy `/graphify` trên repo này).
- Khởi tạo hệ thống tài liệu `AGENTS.md` và `PROJECT_HANDOFF.md`, đồng thời liên kết `@AGENTS.md` và `@PROJECT_HANDOFF.md` trong `CLAUDE.md`.

## Việc cần làm tiếp theo

- Chạy `sync-skills` trên máy khác để cả 3 agent ở đó nhận skill và quy tắc trả lời tiếng Việt mới (máy đó cũng cần `git pull` repo Structure-MCP).
- *(Tùy chọn)* Thiết kế và tạo skill `revit-to-etabs` kết nối `revit-mcp` → `etabs-mcp` theo kiến trúc file JSON trung gian + batch qua `send_code_to_revit` / `send_code_to_etabs` để tối ưu chi phí token.
