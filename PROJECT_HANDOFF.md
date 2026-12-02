# PROJECT_HANDOFF.md

- **Thời gian cập nhật:** 02/12/2026

## Trạng thái chung

- **Build / Kiểm thử:** Repo không có bước build/test tự động; kiểm chứng bằng `sync-skills -NoPull` và kiểm tra file đích.
- **Tổng số skill hiện có:** **50 skill** (đã đồng bộ đầy đủ vào `~\.claude\skills`, `~\.gemini\config\skills` và `~\.codex\skills`).
- **Git:** Nhánh `main`, thay đổi đến phiên `02/12/2026` đã commit và push.

## Nhật ký phiên

### 02/12/2026 — Claude Code
- `sync-skills.ps1` thêm đích **Codex**: skill → `$CODEX_HOME\skills` (mặc định `~\.codex\skills`, không đụng `.system`), quy tắc chung → `~\.codex\AGENTS.md`. Cập nhật `rules\agent-skills-rules.md`, `skills\sync-skills\SKILL.md`, `README.md`, `AGENTS.md`, `CLAUDE.md`.
- Chạy `sync-skills -NoPull`: 50 skill vào cả 3 đích; `codex exec` xác nhận thấy `bat-dau-phien`, `ket-thuc-phien`, `sync-skills`, `dieu-phoi-agent` và khối quy tắc.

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

- Chạy `sync-skills` trên máy khác để Codex ở đó cũng nhận skill.
- *(Tùy chọn)* Thiết kế và tạo skill `revit-to-etabs` kết nối `revit-mcp` → `etabs-mcp` theo kiến trúc file JSON trung gian + batch qua `send_code_to_revit` / `send_code_to_etabs` để tối ưu chi phí token.
