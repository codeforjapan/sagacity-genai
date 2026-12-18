"""変換の流れ: 和暦→西暦（コード）→ LLM で書き換え → 機械チェック → 指摘を渡して直す。"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from . import prompts, rules

LLMCall = Callable[[list[dict[str, Any]]], Awaitable[str]]

RE_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
RE_FENCE = re.compile(r"^```[a-zA-Z]*\n(.*)\n```$", re.DOTALL)


@dataclass
class Result:
    text: str
    report: dict[str, Any]
    revisions: int


def strip_think(text: str) -> str:
    """推論モデルの <think> と、全体を囲むコードフェンスを外す。"""
    out = RE_THINK.sub("", text or "").strip()
    m = RE_FENCE.match(out)
    return m.group(1).strip() if m else out


def chunk_text(text: str, max_chars: int) -> list[str]:
    """空行で区切った段落をまとめて、max_chars 以下の塊にする。

    一つの段落が max_chars を超えるときは、その段落だけで一つの塊にする。
    """
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    current = ""
    for para in re.split(r"\n\s*\n", text):
        candidate = f"{current}\n\n{para}" if current else para
        if current and len(candidate) > max_chars:
            chunks.append(current)
            current = para
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


async def _convert_chunk(source: str, llm: LLMCall, cfg: dict[str, Any] | None,
                         max_revisions: int) -> tuple[str, int]:
    draft = rules.wareki_to_seireki(strip_think(await llm(prompts.first_messages(source))))
    revisions = 0
    while revisions < max_revisions:
        findings = rules.check(draft, cfg)["findings"]
        if not findings:
            break
        messages = prompts.revise_messages(source, draft, findings)
        draft = rules.wareki_to_seireki(strip_think(await llm(messages)))
        revisions += 1
    return draft, revisions


async def convert(text: str, llm: LLMCall, *, cfg: dict[str, Any] | None = None,
                  max_revisions: int = 1, chunk_chars: int = 3000) -> Result:
    source = rules.wareki_to_seireki(text.strip())
    parts: list[str] = []
    revisions = 0
    for chunk in chunk_text(source, chunk_chars):
        out, n = await _convert_chunk(chunk, llm, cfg, max_revisions)
        parts.append(out)
        revisions = max(revisions, n)
    final = "\n\n".join(parts)
    return Result(text=final, report=rules.check(final, cfg), revisions=revisions)
