---
name: youtube-analyze
description: Đọc phụ đề (transcript), metadata và chapters từ link YouTube cục bộ bằng Python (youtube-transcript-api + yt-dlp), miễn phí và không cần API key, rồi tóm tắt, trích xuất ý chính, dịch hoặc trả lời câu hỏi theo mốc thời gian. Dùng khi người dùng gõ /youtube-analyze <url> [yêu cầu], hoặc gửi link YouTube nhờ tóm tắt, phân tích nội dung.
argument-hint: "<YouTube URL> [yêu cầu: tóm tắt, ý chính, dịch, hỏi đáp...]"
---

<!-- Nguồn: repo DHH_AgentsSkills. Không sửa bản đã cài trong ~/.claude/skills hoặc ~/.gemini/config/skills - sửa trong repo rồi chạy `sync-skills`. -->

# Đọc & Phân tích YouTube (cục bộ, miễn phí)

Lấy **metadata, chapters và transcript** của video YouTube bằng script `scripts/fetch_youtube.py` (dùng `youtube-transcript-api` + `yt-dlp`, chạy qua `uv` nên không cần cài package toàn cục và không cần API key).

## Bước 1 - Lấy nội dung video ra file tạm

Xác định đường dẫn script `scripts/fetch_youtube.py` nằm cùng thư mục với file `SKILL.md` này (vd. `~\.gemini\config\skills\youtube-analyze\scripts\fetch_youtube.py` trên Antigravity hoặc `~\.claude\skills\youtube-analyze\scripts\fetch_youtube.py` trên Claude Code).

Chạy lệnh (ghi ra thư mục tạm/scratch của phiên để không làm rác repo hiện tại):

```powershell
uv run --with youtube-transcript-api --with yt-dlp python "<thư mục skill>\scripts\fetch_youtube.py" "<YouTube URL>" --lang vi,en --out "<thư mục tạm>\yt_transcript.md"
```

- Nếu máy không có `uv` → dùng `python` trực tiếp (nếu đã cài sẵn `youtube-transcript-api` và `yt-dlp`).
- Muốn ưu tiên tiếng khác (vd. Nhật/Anh): đổi `--lang ja,en`.
- Chỉ xem thông tin/chương video: thêm `--metadata-only`.

## Bước 2 - Đọc & Phân tích

1. Đọc file `<thư mục tạm>\yt_transcript.md`:
   - Video ngắn → đọc toàn bộ.
   - Video dài (> 800 dòng) → đọc theo từng đoạn (`StartLine`/`EndLine`) hoặc đọc phần đầu (metadata + chapters) trước rồi đọc lần lượt để không sót ý.
2. Trả lời đúng trọng tâm yêu cầu của người dùng (mặc định nếu người dùng chỉ gửi link):
   - **Thông tin chung:** Tiêu đề, kênh, thời lượng, link gốc.
   - **Tóm tắt cốt lõi:** 3–5 gạch đầu dòng súc tích.
   - **Nội dung chính theo mốc thời gian:** Trích dẫn mốc `[MM:SS]` khớp với transcript/chapters.
   - **Điểm hành động / Kết luận** (nếu là video hướng dẫn, kỹ thuật, bài giảng).
3. Nếu người dùng hỏi sâu thêm hoặc dịch toàn văn → đối chiếu trực tiếp file transcript đã lưu ở Bước 1, không chạy tải lại.

## Bước 3 - Xử lý ngoại lệ & Lưu ý trung thực

- **Video không có phụ đề (tắt caption hoặc chỉ có âm thanh):** báo rõ cho người dùng biết video không có transcript; gợi ý có thể dùng `/gemini-api-cli` (`gemini-api analyze -i "<URL>"`, cần `GEMINI_API_KEY`) nếu cần AI nghe/nhìn trực tiếp video.
- **Không tự bịa mốc thời gian hay nội dung** không có trong transcript.
- Xóa file tạm khi xong phiên (trừ khi người dùng yêu cầu lưu thành file Markdown riêng).
