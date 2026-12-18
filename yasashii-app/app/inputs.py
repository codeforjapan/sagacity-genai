"""源内のフォームから届く inputs を、変換の要求に直す。"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass
from typing import Any

FURIGANA_CHOICES = {"none", "paren"}
TRUE_VALUES = {"yes", "true", "1", "on"}


@dataclass
class Request:
    text: str
    furigana: str = "none"
    wakachi: bool = False
    error: str = ""


def _iter_files(raw: Any) -> list[tuple[str, str]]:
    """(filename, base64) を返す。

    フォームは [{key, files:[{filename, content}]}] で送る。
    仕様書の別例 [{key, filename, contents}] も受ける。
    """
    out: list[tuple[str, str]] = []
    for group in raw if isinstance(raw, list) else []:
        if not isinstance(group, dict):
            continue
        items = group.get("files") if isinstance(group.get("files"), list) else [group]
        for item in items:
            if not isinstance(item, dict):
                continue
            b64 = item.get("content") or item.get("contents") or ""
            if b64:
                out.append((str(item.get("filename") or "file"), str(b64)))
    return out


def _file_text(name: str, b64: str) -> str:
    from shared.docextract import extract_doc_text_full

    media_type = mimetypes.guess_type(name)[0] or ""
    text = extract_doc_text_full(name, media_type, b64)
    if text is None:
        return f"（{name} は読めない形式です）"
    return text.strip()


def parse(inputs: dict[str, Any]) -> Request:
    parts = [str(inputs.get("text") or "").strip()]
    parts += [_file_text(name, b64) for name, b64 in _iter_files(inputs.get("files"))]
    text = "\n\n".join(p for p in parts if p)
    furigana = str(inputs.get("furigana") or "none")
    req = Request(
        text=text,
        furigana=furigana if furigana in FURIGANA_CHOICES else "none",
        wakachi=str(inputs.get("wakachi") or "").lower() in TRUE_VALUES,
    )
    if not text:
        req.error = "変換する文章を入力するか、資料を添付してください。"
    return req
