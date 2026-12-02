---
name: sync-skills
description: Đồng bộ các skill dùng chung (bat-dau-phien, ket-thuc-phien, ...) từ repo DHH_AgentsSkills vào máy cho Claude Code, Antigravity và Codex. Dùng khi người dùng gõ /sync-skills hoặc nói "đồng bộ skill", "cập nhật skill".
---

<!-- Nguồn: repo DHH_AgentsSkills. Không sửa bản đã cài - sửa trong repo rồi chạy `sync-skills`. -->

# Đồng bộ skill dùng chung

1. Chạy lệnh terminal:
   ```
   sync-skills
   ```
   Lệnh này: `git pull` repo DHH_AgentsSkills (nếu có remote và không có thay đổi chưa commit) → copy `skills/*` vào `~/.claude/skills/` (Claude Code) và `~/.gemini/config/skills/` (Antigravity), `~/.codex/skills/` (Codex; theo `CODEX_HOME` nếu có) → gỡ skill đã bị xóa khỏi repo → chèn quy tắc chung vào `~/.claude/CLAUDE.md`, `~/.gemini/config/AGENTS.md`, `~/.codex/AGENTS.md`.
   - Muốn bỏ qua `git pull`: `sync-skills -NoPull`.
2. Nếu báo không tìm thấy lệnh `sync-skills`: máy chưa cài → hướng dẫn người dùng clone repo DHH_AgentsSkills rồi chạy `install.bat` trong repo đó.
3. Báo lại kết quả (skill nào được cập nhật / gỡ). Nhắc: skill mới hoặc vừa thay đổi có thể cần **mở phiên mới** của Claude Code / Antigravity / Codex mới được nhận.

Sửa nội dung skill: sửa file trong repo DHH_AgentsSkills (`skills/<tên>/SKILL.md`), chạy `sync-skills -NoPull` để thử trên máy này, rồi commit + push để máy khác nhận được.
