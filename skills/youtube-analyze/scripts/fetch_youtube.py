"""Fetch YouTube video metadata, chapters, and transcript locally without an API key."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse


def extract_video_id(url_or_id: str) -> str:
    """Extract the 11-character YouTube video ID from a URL or raw ID."""
    value = url_or_id.strip()
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value

    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    if host == "youtu.be":
        candidate = parsed.path.lstrip("/").split("/")[0]
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", candidate):
            return candidate

    if "youtube.com" in host or "youtube-nocookie.com" in host:
        qs = parse_qs(parsed.query)
        if "v" in qs and re.fullmatch(r"[A-Za-z0-9_-]{11}", qs["v"][0]):
            return qs["v"][0]
        parts = [p for p in parsed.path.split("/") if p]
        for prefix in ("shorts", "live", "embed", "v"):
            if len(parts) >= 2 and parts[0] == prefix and re.fullmatch(r"[A-Za-z0-9_-]{11}", parts[1]):
                return parts[1]

    raise ValueError(f"Khong nhan dien duoc YouTube video ID tu: {url_or_id}")


def format_timestamp(seconds: float) -> str:
    """Format seconds as MM:SS or HH:MM:SS."""
    total = max(0, int(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fetch_metadata(url: str) -> dict[str, Any]:
    """Fetch video metadata and chapters via yt-dlp without downloading media."""
    import yt_dlp

    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "extract_flat": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False) or {}

    chapters = [
        {
            "title": ch.get("title") or "",
            "start": float(ch.get("start_time") or 0),
            "end": float(ch.get("end_time") or 0),
        }
        for ch in (info.get("chapters") or [])
    ]
    return {
        "id": info.get("id") or "",
        "title": info.get("title") or "",
        "channel": info.get("channel") or info.get("uploader") or "",
        "duration": info.get("duration_string") or format_timestamp(float(info.get("duration") or 0)),
        "upload_date": info.get("upload_date") or "",
        "view_count": info.get("view_count"),
        "webpage_url": info.get("webpage_url") or url,
        "description": (info.get("description") or "").strip(),
        "chapters": chapters,
    }


def _select_transcript(transcript_list: Any, langs: list[str]) -> tuple[Any, str]:
    """Pick preferred manual transcript, then auto-generated, then first available."""
    for finder_name in ("find_manually_created_transcript", "find_generated_transcript"):
        finder = getattr(transcript_list, finder_name, None)
        if callable(finder):
            try:
                t = finder(langs)
                return t, getattr(t, "language_code", langs[0])
            except Exception:
                pass

    available = list(transcript_list)
    if not available:
        raise RuntimeError("Video khong co phu de / transcript nao.")
    first = available[0]
    return first, getattr(first, "language_code", "unknown")


def fetch_transcript(video_id: str, langs: list[str]) -> dict[str, Any]:
    """Fetch transcript snippets using youtube-transcript-api (v1.x or v0.x)."""
    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    if hasattr(api, "list"):
        t_list = api.list(video_id)
        chosen, lang_code = _select_transcript(t_list, langs)
        fetched = chosen.fetch()
        is_generated = bool(getattr(chosen, "is_generated", False))
    else:
        fetched = YouTubeTranscriptApi.get_transcript(video_id, languages=langs)  # type: ignore[attr-defined]
        lang_code = langs[0] if langs else "unknown"
        is_generated = False

    snippets: list[dict[str, Any]] = []
    for item in fetched:
        if isinstance(item, dict):
            text = (item.get("text") or "").replace("\n", " ").strip()
            start = float(item.get("start") or 0)
        else:
            text = (getattr(item, "text", "") or "").replace("\n", " ").strip()
            start = float(getattr(item, "start", 0) or 0)
        if text:
            snippets.append({"start": start, "timestamp": format_timestamp(start), "text": text})

    return {
        "language": lang_code,
        "is_generated": is_generated,
        "snippets": snippets,
    }


def render_markdown(meta: dict[str, Any], transcript: dict[str, Any] | None, include_timestamps: bool, error: str | None) -> str:
    """Format metadata, chapters, and transcript as clean Markdown."""
    lines = [
        f"# {meta.get('title') or meta.get('id')}",
        "",
        f"- **URL:** {meta.get('webpage_url')}",
        f"- **Kênh:** {meta.get('channel') or 'N/A'}",
        f"- **Thời lượng:** {meta.get('duration') or 'N/A'}",
    ]
    if meta.get("upload_date"):
        lines.append(f"- **Ngày đăng:** {meta['upload_date']}")
    if meta.get("view_count") is not None:
        lines.append(f"- **Lượt xem:** {meta['view_count']:,}")

    chapters = meta.get("chapters") or []
    if chapters:
        lines.extend(["", "## Chapters", ""])
        for ch in chapters:
            lines.append(f"- `[{format_timestamp(ch['start'])}]` {ch['title']}")

    desc = meta.get("description") or ""
    if desc:
        preview = desc[:1200] + ("\n..." if len(desc) > 1200 else "")
        lines.extend(["", "## Mô tả video", "", preview])

    lines.extend(["", "## Transcript", ""])
    if error:
        lines.append(f"> Không lấy được transcript: {error}")
    elif transcript:
        kind = "tự động (auto-generated)" if transcript.get("is_generated") else "thủ công"
        lines.append(f"*Ngôn ngữ: `{transcript.get('language')}` ({kind}) — {len(transcript.get('snippets', []))} đoạn*")
        lines.append("")
        for s in transcript.get("snippets", []):
            prefix = f"[{s['timestamp']}] " if include_timestamps else ""
            lines.append(f"{prefix}{s['text']}")

    return "\n".join(lines) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Fetch YouTube metadata and transcript locally.")
    parser.add_argument("url", help="YouTube video URL or 11-char video ID")
    parser.add_argument("--lang", default="vi,en", help="Comma-separated preferred language codes (default: vi,en)")
    parser.add_argument("--no-timestamps", action="store_true", help="Omit [MM:SS] timestamps in Markdown output")
    parser.add_argument("--metadata-only", action="store_true", help="Fetch metadata and chapters only")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of Markdown")
    parser.add_argument("--out", help="Write output to file path instead of stdout")
    args = parser.parse_args()

    video_id = extract_video_id(args.url)
    canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    langs = [x.strip() for x in args.lang.split(",") if x.strip()] or ["vi", "en"]

    try:
        meta = fetch_metadata(canonical_url)
    except Exception as exc:
        meta = {
            "id": video_id,
            "title": video_id,
            "channel": "",
            "duration": "",
            "upload_date": "",
            "view_count": None,
            "webpage_url": canonical_url,
            "description": "",
            "chapters": [],
            "metadata_error": str(exc),
        }

    transcript: dict[str, Any] | None = None
    transcript_error: str | None = None
    if not args.metadata_only:
        try:
            transcript = fetch_transcript(video_id, langs)
        except Exception as exc:
            transcript_error = str(exc)

    if args.json:
        output = json.dumps({"metadata": meta, "transcript": transcript, "transcript_error": transcript_error}, ensure_ascii=False, indent=2)
    else:
        output = render_markdown(meta, transcript, not args.no_timestamps, transcript_error)

    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output, encoding="utf-8")
        snippet_count = len((transcript or {}).get("snippets", []))
        print(f"Saved: {out_path} (title={meta.get('title')!r}, snippets={snippet_count}, error={transcript_error})")
    else:
        print(output)

    return 1 if (not args.metadata_only and transcript is None) else 0


if __name__ == "__main__":
    raise SystemExit(main())
