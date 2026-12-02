# AGENTS.md

## 1. Tổng quan repo

`DHH_AgentsSkills` là **nguồn duy nhất** của bộ skill và quy tắc dùng chung cho **Claude Code**, **Antigravity** và **Codex** trên nhiều máy Windows của người dùng, đồng bộ qua Git.

## 2. Kiến trúc & thư mục

```text
skills\<tên>\SKILL.md        ← nội dung skill (+ thư mục phụ references/, scripts/, assets/ nếu có)
rules\agent-skills-rules.md  ← quy tắc dùng chung, tự động chèn vào file hướng dẫn toàn cục
sync-skills.ps1              ← git pull + cài skill vào Claude Code, Antigravity & Codex + chèn quy tắc
install.bat / install.ps1    ← cài lệnh `sync-skills` vào ~\.local\bin (chạy 1 lần mỗi máy)
kiem-tra-may.bat / .ps1      ← kiểm tra môi trường máy công ty / không quyền admin (chỉ đọc)
cai-agent-tools.bat / .ps1   ← cài Node portable, Gemini CLI, ripgrep, codex, agy (phạm vi user)
.gitignore                   ← bỏ qua *.tmp, *.log, .vs/, graphify-out/
.graphifyignore              ← loại trừ skills/design-taste-frontend/assets/ khi chạy /graphify
```

## 3. Lệnh thường dùng

| Việc | Lệnh |
|---|---|
| Đồng bộ từ GitHub và cài lại skill | `sync-skills` |
| Cài skill + chèn quy tắc từ bản đang sửa (không pull) | `sync-skills -NoPull` |
| Ghi đè cả skill trùng tên không do `sync-skills` cài | `sync-skills -NoPull -Force` |
| Cài lệnh `sync-skills` lần đầu (hoặc sau khi dời thư mục repo) | `install.bat` |
| Kiểm tra môi trường máy (chỉ đọc) | `kiem-tra-may.bat` |
| Cài công cụ agent không cần admin | `cai-agent-tools.bat` |
| Kiểm tra cú pháp script PowerShell | `[Management.Automation.Language.Parser]::ParseFile('<file>.ps1',[ref]$null,[ref]$e); $e.Count` |

## 4. Quy chuẩn

- **Không sửa bản đã cài** tại `~\.claude\skills\`, `~\.gemini\config\skills\`, `~\.codex\skills\`, hay khối giữa dấu `<!-- BEGIN agent-skills ... -->` / `<!-- END agent-skills -->` trong `~\.claude\CLAUDE.md`, `~\.gemini\config\AGENTS.md` và `~\.codex\AGENTS.md` — mọi thay đổi phải sửa trong repo rồi chạy `sync-skills -NoPull`.
- **Đường dẫn khác nhau giữa các máy**: không ghi đường dẫn tuyệt đối của máy vào skill, quy tắc hay tài liệu dùng chung. Repo liên quan tìm theo thư mục cha chung, nếu không có thì tra `~\.agent-skills\paths.json`.
- **Thêm / sửa / xóa skill**:
  1. Tạo/sửa `skills\<tên>\SKILL.md` (frontmatter `name`, `description`; viết trung lập cho Claude Code, Antigravity và Codex, không gắn với một project cụ thể).
  2. Cập nhật bảng skill trong `README.md` (ghi rõ `Nguồn: <owner/repo>` đối với skill lấy từ nguồn ngoài).
  3. Chạy `sync-skills -NoPull` để kiểm chứng đồng bộ.
  4. Báo người dùng; **chỉ commit / push khi người dùng yêu cầu**.
- **Script `.ps1` / `.cmd` / `.bat`**: chỉ dùng ký tự ASCII (chuỗi tiếng Việt không dấu) để tương thích Windows PowerShell 5.1; mọi cài đặt phải chạy ở phạm vi user (không cần quyền admin, hỗ trợ tên user có dấu cách).

## 5. Repo liên quan

Không có (repo độc lập).

## 6. Hệ thống tài liệu

| File | Vai trò | Khi nào cập nhật |
|---|---|---|
| `AGENTS.md` (gốc repo) | Kiến trúc, quy chuẩn, lệnh, repo liên quan, hệ thống tài liệu | Khi đổi kiến trúc, quy chuẩn, lệnh hoặc cấu trúc repo |
| `PROJECT_HANDOFF.md` (gốc repo) | Trạng thái hiện tại, nhật ký công việc theo phiên, việc tiếp theo. **Quy ước lưu trữ:** giữ **5 phiên gần nhất** trong `PROJECT_HANDOFF.md`, các phiên cũ hơn chuyển nguyên văn sang `HANDOFF_ARCHIVE.md` | Mỗi phiên làm việc (`/ket-thuc-phien`) |
| `CLAUDE.md` (gốc repo) | Nạp `@AGENTS.md`, `@PROJECT_HANDOFF.md` và ghi chú chi tiết dành cho Claude Code | Khi đổi chi tiết kỹ thuật/quy ước đặc thù |
| `README.md` (gốc repo) | Bảng mục lục đầy đủ các skill và hướng dẫn cài đặt trên máy mới | Khi thêm, sửa mô tả hoặc xóa skill |
