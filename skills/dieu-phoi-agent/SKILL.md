---
name: dieu-phoi-agent
description: Điều phối Codex CLI (OpenAI), Antigravity CLI agy, Gemini CLI (Google) và Muse Code CLI (Meta) làm agent phụ chạy headless - giao việc, chạy song song trong worktree riêng, review chéo, nghiệm thu và gộp kết quả. Dùng khi người dùng gõ /dieu-phoi-agent <project> <review|sua|hoi> <codex|agy|gemini|muse|ca-hai|tu-chia>: <việc> [xong khi: <tiêu chí>], hoặc nhờ "giao cho Codex/Muse", "nhờ Gemini / Antigravity / agy / Muse", "cho Codex/Gemini/Muse review", "chạy song song nhiều agent", "lấy ý kiến thứ hai".
argument-hint: "<project> <review|sua|hoi> <codex|agy|gemini|muse|ca-hai|tu-chia>: <việc> [xong khi: <tiêu chí>]"
---

# Điều phối Codex, Gemini & Muse

Bạn (agent chính) là **người điều phối**: chia việc, viết đề bài, gọi agent phụ qua dòng lệnh, rồi **tự kiểm tra** kết quả trước khi báo người dùng. Agent phụ không thấy hội thoại hiện tại - đề bài phải tự đủ ngữ cảnh.

## Cú pháp

```
/dieu-phoi-agent <project> <chế độ> <ai>: <việc cần làm> [xong khi: <tiêu chí>]
```

| Phần | Giá trị | Thiếu thì |
|---|---|---|
| `<project>` | Tên repo / thư mục (tìm theo thư mục cha chung, rồi `~\.agent-skills\paths.json`) | Hỏi lại người dùng |
| `<chế độ>` | `review` - chỉ đọc, báo lỗi · `sua` - sửa code trong worktree · `hoi` - hỏi ý kiến, so sánh câu trả lời | `review` |
| `<ai>` | `codex` · `agy` (Antigravity CLI, gói Google AI Pro) · `gemini` (Gemini CLI, API key) · `muse` (Muse Code CLI, tài khoản Meta / `META_API_KEY`) · `ca-hai` (Codex + phía Google: `agy` nếu có, không thì `gemini`) · `tu-chia` (agent chính tự chia việc) | `ca-hai` |
| `<việc cần làm>` | Mô tả cụ thể, có thể kèm file / thư mục | Bắt buộc - thiếu thì hỏi |
| `xong khi:` | `build pass`, `test pass`, hành vi mong muốn | Tự đặt tiêu chí hợp lý và nói rõ với người dùng |

Ví dụ:

```
/dieu-phoi-agent DHH_AgentsSkills review ca-hai: kiểm tra cai-agent-tools.ps1
/dieu-phoi-agent QLDA sua codex: sửa lỗi null khi lưu hợp đồng ở ContractService.cs xong khi: dotnet test pass
/dieu-phoi-agent QLDA sua muse: bổ sung unit test cho OrderService.cs xong khi: dotnet test pass
/dieu-phoi-agent QLDA sua tu-chia: Codex thêm API xuất Excel, Gemini viết test cho API đó xong khi: build + test pass
/dieu-phoi-agent QLDA hoi ca-hai: nên dùng Dapper hay EF Core cho màn hình báo cáo?
```

Người dùng nói tự nhiên (không theo cú pháp) vẫn xử lý bình thường - suy ra các phần trên, chỉ hỏi lại phần thiếu mà không suy ra được.

Chế độ `sua`: worktree tạo từ commit mới nhất → thay đổi **chưa commit** agent phụ không thấy. Có thay đổi chưa commit liên quan → nhắc người dùng commit trước, hoặc chuyển sang `review`.

## 0. Kiểm tra công cụ (đầu mỗi phiên dùng skill)

```powershell
codex --version; codex login status
agy --version        # Antigravity CLI (%LOCALAPPDATA%\agy\bin)
gemini --version
muse --version       # Muse Code CLI (%LOCALAPPDATA%\Programs\muse)
```

- **`agy` chưa có**: `irm https://antigravity.google/cli/install.ps1 | iex` (cài vào `%LOCALAPPDATA%\agy\bin`, không cần admin; nên tải script về đọc trước khi chạy). Đăng nhập: chạy `agy` một lần (tài khoản Google có AI Pro/Ultra); đã đăng nhập Antigravity IDE thì thường dùng chung, không cần.

- **`muse` chưa có**: chạy `cai-agent-tools.bat` hoặc tải `https://dev.meta.ai/install.ps1` (nên đọc trước khi chạy; đặt `$env:MUSE_NO_MODIFY_PATH='1'` nếu tự chạy để không làm bung các mục `%VAR%` trong PATH, rồi tự thêm `%LOCALAPPDATA%\Programs\muse` qua registry). Đăng nhập: chạy `muse` (hoặc `muse login`) một lần để đăng nhập qua trình duyệt, hoặc dùng Meta API key cho headless/CI (`$env:META_API_KEY` hay `printf '%s' "$KEY" | muse auth set --api-key-stdin`).

- **`codex` không có trong PATH** nhưng đã cài extension Codex (`openai.chatgpt`) trong Antigravity / VS Code: copy `scripts\codex.cmd` của skill này vào một thư mục có trong PATH (vd. `~\.local\bin`). Script tự tìm `codex.exe` kèm extension, bản mới nhất. Đăng nhập dùng chung với extension (`~\.codex\auth.json`).
- **Chưa có gì cả**: Codex → cài extension Codex, hoặc `npm i -g @openai/codex`; Gemini → `npm i -g @google/gemini-cli` (cần Node.js). Cả hai cài được **không cần quyền admin** (npm global mặc định nằm trong `%APPDATA%\npm`; Node có bản zip portable). Lần đầu chạy `codex login` / `gemini` ở chế độ tương tác để đăng nhập - việc này người dùng tự làm. Gemini CLI chỉ còn dùng **API key** (aistudio.google.com/apikey, chọn "Use Gemini API Key"): từ 18/6/2026 Gemini CLI ngừng phục vụ tài khoản cá nhân (Free / AI Pro / AI Ultra) - những tài khoản này dùng **`agy`**.
- **Chi phí**: Codex đăng nhập ChatGPT → trừ hạn mức gói ChatGPT; `agy` → trừ hạn mức gói Google AI Pro/Ultra; Gemini API key → gói miễn phí nếu project chưa bật thanh toán, ngược lại tính tiền theo token; Muse → trừ hạn mức tài khoản Meta (`muse login`) hoặc token theo `META_API_KEY`; phần điều phối/kiểm chứng tính vào agent chính.
- Antigravity IDE **không** điều khiển được từ dòng lệnh (lệnh `antigravity-ide chat` đã thử, không mở được agent). Muốn phối hợp với agent trong IDE thì qua file (task/handoff), người dùng tự mở.

## 1. Khi nào giao, giao cho ai

| Tình huống | Làm gì |
|---|---|
| Việc nhỏ, sửa vài dòng | Tự làm - giao đi tốn thời gian hơn |
| Nhiều phần việc **độc lập** (khác file / khác module) | Chia cho Codex và Gemini chạy song song, mỗi agent một worktree |
| Cần ý kiến thứ hai: review diff, kiểm tra thiết kế, tìm bug | Chạy chế độ **chỉ đọc**, đưa cùng câu hỏi cho 1-2 agent, so sánh |
| Đọc / tóm tắt codebase lớn | Gemini (ngữ cảnh dài) chế độ chỉ đọc |

Trước khi giao việc có sửa code: nói ngắn gọn với người dùng sẽ giao gì cho ai. Việc tốn quota của tài khoản người dùng - không giao vô tội vạ.

## 2. Lệnh chuẩn

Đề bài dài → ghi vào file rồi đưa qua stdin, tránh lỗi quote trong shell.

**Tiếng Việt trên Windows PowerShell 5.1**: output của agent là UTF-8 → trước khi gọi, đặt `[Console]::OutputEncoding = [Text.Encoding]::UTF8`; đọc file kết quả bằng `Get-Content <file> -Encoding UTF8`. Không làm vậy sẽ bị lỗi font (mojibake).

### Codex (`codex exec`)

```powershell
# Chỉ đọc (review, phân tích)
codex exec -s read-only -C <thư mục> -o <kết quả.md> "<đề bài>"

# Được sửa file trong thư mục làm việc (dùng worktree riêng)
codex exec -s workspace-write -C <worktree> -o <kết quả.md> "<đề bài>"

# Đề bài từ file
Get-Content <task.md> -Raw | codex exec -s workspace-write -C <worktree> -o <kết quả.md> -
```

- `-o` ghi câu trả lời cuối ra file - đọc file này thay vì lọc log.
- Thư mục không phải git repo → thêm `--skip-git-repo-check`.
- `-m <model>` để chọn model; mặc định theo `~\.codex\config.toml`.
- **Không** dùng `-s danger-full-access` hay `--dangerously-bypass-approvals-and-sandbox`.

### Antigravity CLI (`agy`)

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$OutputEncoding = New-Object Text.UTF8Encoding $false     # bắt buộc: stdin sang agy là UTF-8

# Chỉ đọc - đề bài qua stdin, kết quả JSON
Set-Location <thư mục>
$out = Get-Content <task.md> -Raw -Encoding UTF8 | agy --mode plan --output-format json --print-timeout 15m 2>$null
$j = ($out -join "`n") | ConvertFrom-Json      # các trường: status, response, denied_actions, usage
$j.response
```

- **Đề bài luôn qua stdin**, không truyền bằng `-p "<đề bài>"`: PowerShell 5.1 truyền dấu `"` trong tham số sai → agy báo `unexpected argument` (exit 2).
- Không có cờ thư mục làm việc → `Set-Location` trước khi gọi. `--model <slug>` (xem `agy models`), `--effort low|medium|high|xhigh|max`.
- **Giới hạn quan trọng**: ở headless, mọi lệnh shell bị **tự động từ chối** (exit 0 nhưng `response` rỗng, `denied_actions` có `command`; rule `permissions.allow` dạng `command(cat)` chưa thấy khớp). Vì vậy:
  - **review / hoi**: dán sẵn nội dung file hoặc `git diff` vào đề bài + dặn "không cần chạy lệnh". Đã kiểm chứng chạy tốt.
  - **sua**: cần `--dangerously-skip-permissions` (tự duyệt mọi lệnh) - chỉ dùng trong worktree cách ly **và khi người dùng cho phép rõ ràng**; công cụ điều phối có thể chặn cờ này. Không được phép → giao việc sửa cho Codex.
- Luôn kiểm tra `response` khác rỗng và `denied_actions` trước khi coi là xong.
- Chậm hơn Codex nhiều (review 2 file: ~6 phút, ~67k token) - đặt timeout rộng.

### Gemini (`gemini -p`)

Chỉ dùng khi có Gemini **API key** (tài khoản cá nhân không đăng nhập được nữa - dùng `agy`).

Chạy với thư mục hiện tại là thư mục làm việc (đổi bằng `Set-Location` / `-C` của shell, hoặc `--include-directories`).

```powershell
# Chỉ đọc
gemini --skip-trust --approval-mode plan -p "<đề bài>"

# Được sửa file (chỉ trong worktree riêng)
gemini --skip-trust --approval-mode yolo -p "<đề bài>"

# Đề bài từ file (-p được nối sau nội dung stdin)
Get-Content <task.md> -Raw | gemini --skip-trust --approval-mode yolo -p "Thực hiện yêu cầu ở trên."
```

- `--skip-trust` là bắt buộc khi chạy headless trong thư mục chưa được trust.
- Chế độ headless không có ai bấm duyệt: `default` / `auto_edit` sẽ bị kẹt hoặc bị từ chối khi agent cần chạy lệnh → dùng `plan` (chỉ đọc) hoặc `yolo` (trong worktree cách ly).
- `-o json` nếu cần lấy kết quả có cấu trúc.

### Muse (`muse exec`)

```powershell
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$OutputEncoding = New-Object Text.UTF8Encoding $false

# Chỉ đọc (review, hỏi) — tắt ghi file, tắt shell và tắt hỏi người dùng
muse exec --workspace <thư mục> --prompt-file <task.md> --disable-write --disable-shell --disable-request-user-input --approval-mode never

# Được sửa file (chỉ trong worktree riêng) — giữ sandbox mặc định, tắt hỏi duyệt giữa chừng
muse exec --workspace <worktree> --prompt-file <task.md> --disable-request-user-input --approval-mode never --trust-workspace
```

- Nên truyền đề bài qua `--prompt-file <task.md>` thay vì tham số dòng lệnh để tránh lỗi quote / UTF-8 trên Windows PowerShell 5.1.
- Cờ tùy chọn (đã kiểm chứng qua `muse exec --help` bản 1.4.25; chạy thật end-to-end chờ người dùng đăng nhập):
  - `--json`: xuất chuỗi sự kiện JSONL ra stdout; `--output-schema <file>`: ép kết quả cuối theo JSON schema.
  - `--model <id>` (xem `muse exec --list-models`), `--reasoning-effort <none|minimal|low|medium|high|xhigh|max|ultra>`, `--max-model-steps <N>`.
  - `--yolo`: tắt cả duyệt lệnh lẫn sandbox và tự tin cậy workspace — **chỉ** dùng trong worktree cách ly và khi người dùng cho phép rõ ràng.
  - Đặt `$env:MUSE_NO_AUTO_UPDATE = '1'` nếu muốn khóa phiên bản không tự cập nhật khi chạy tự động.

### Thời gian chạy

Agent phụ thường mất vài phút. Chạy nền (background) với giới hạn thời gian rộng (≥ 10 phút), nhiều agent thì chạy song song; trong lúc chờ có thể làm phần việc khác.

## 3. Cách ly khi cho sửa code

Không bao giờ để hai agent (kể cả bạn) sửa cùng một thư mục cùng lúc.

```powershell
git -C <repo> worktree add ..\<repo>-codex -b agent/codex-<việc>
git -C <repo> worktree add ..\<repo>-gemini -b agent/gemini-<việc>
git -C <repo> worktree add ..\<repo>-muse -b agent/muse-<việc>
```

Repo chưa dùng git → copy thư mục ra chỗ khác, hoặc chỉ giao việc chỉ đọc.

## 4. Mẫu đề bài

```
Bối cảnh: <dự án gì, công nghệ, file/thư mục liên quan>
Việc cần làm: <cụ thể, một mục tiêu>
Phạm vi: chỉ sửa <file/thư mục>. Không đụng <...>.
Xong khi: <build pass / test X pass / hành vi Y>
Quy tắc: không commit, không cài package mới, không sửa cấu hình ngoài phạm vi.
Báo cáo cuối: danh sách file đã sửa, tóm tắt thay đổi, lệnh đã chạy để kiểm tra và kết quả, điểm chưa chắc chắn.
```

Đề bài review: đưa diff (`git diff` ghi ra file) + yêu cầu "chỉ liệt kê lỗi thật kèm file:dòng và kịch bản gây lỗi, không sửa".

## 5. Nghiệm thu & gộp

1. Đọc file kết quả (`-o`) và **đọc diff thật**: `git -C <worktree> diff` - không tin báo cáo suông.
2. Tự build / chạy test trong worktree.
3. Kết quả review từ agent phụ: tự kiểm chứng từng điểm, loại báo động giả rồi mới báo người dùng.
4. Báo người dùng: ai làm gì, đã kiểm tra gì, còn gì chưa ổn. Gộp vào nhánh chính (merge / cherry-pick) **chỉ khi người dùng đồng ý**; commit / push theo quy tắc chung.
5. Dọn: `git worktree remove <worktree>` và xóa nhánh `agent/*` không dùng.

## 6. An toàn

- Không đưa secret (token, mật khẩu, `.env`) vào đề bài.
- Code của công ty / khách hàng: hỏi người dùng đã được phép gửi cho dịch vụ AI bên ngoài chưa.
- Agent phụ báo lỗi đăng nhập / hết quota → dừng, báo người dùng, không thử lại liên tục.
