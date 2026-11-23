# PROJECT_HANDOFF.md

- **Thời gian cập nhật:** 23/11/2026

## Trạng thái chung

- **Build / Kiểm thử:** Repo không có bước build/test tự động; kiểm chứng bằng `sync-skills -NoPull` và kiểm tra file đích.
- **Tổng số skill hiện có:** **49 skill** (đã đồng bộ đầy đủ vào `~\.claude\skills` và `~\.gemini\config\skills`).
- **Git:** Nhánh `main`, commit gần nhất `a7d7ccf` (`2026-11-22 Add`). Các thay đổi của phiên `23/11/2026` **chưa commit**.

## Nhật ký phiên

### 23/11/2026 — Antigravity
- Thêm skill `graphify` (`skills/graphify/SKILL.md` + 8 file `references/*.md` từ `Graphify-Labs/graphify`, nhánh `v8`, gói Windows dùng chung cho Claude Code & Antigravity; không tạo `.graphify_version` để tránh ghi đè ngoài `sync-skills`).
- Cập nhật `README.md` (thêm `graphify` vào mục 1).
- Chạy `sync-skills -NoPull` đồng bộ thành công đủ 49 skill vào máy.
- Cài CLI `graphifyy 0.9.115` kèm extras `[pdf,office,mcp]` qua `uv tool install --force "graphifyy[pdf,office,mcp]"` và xác nhận import thành công (`pypdf`, `docx`, `openpyxl`, `mcp`).
- Cập nhật `.gitignore` (thêm `graphify-out/`) và tạo `.graphifyignore` (loại trừ `skills/design-taste-frontend/assets/` khi chạy `/graphify` trên repo này).
- Khởi tạo hệ thống tài liệu `AGENTS.md` và `PROJECT_HANDOFF.md`, đồng thời liên kết `@AGENTS.md` và `@PROJECT_HANDOFF.md` trong `CLAUDE.md`.
- Cài `Muse Code CLI` (`muse` 1.4.25, `%LOCALAPPDATA%\Programs\muse`) và tích hợp vào `dieu-phoi-agent`, `cai-agent-tools.ps1`, `kiem-tra-may.ps1`, `README.md`, `AGENTS.md` (cờ `muse exec` đã kiểm chứng qua `--help`; chạy thử end-to-end chờ người dùng đăng nhập `muse` hoặc đặt `META_API_KEY`).

## Việc cần làm tiếp theo

- Commit và push các thay đổi của phiên `23/11/2026` lên GitHub (`origin/main`) khi người dùng yêu cầu.
- *(Tùy chọn)* Thiết kế và tạo skill `revit-to-etabs` kết nối `revit-mcp` → `etabs-mcp` theo kiến trúc file JSON trung gian + batch qua `send_code_to_revit` / `send_code_to_etabs` để tối ưu chi phí token.
