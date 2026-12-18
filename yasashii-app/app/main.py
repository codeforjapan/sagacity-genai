"""やさしい日本語アプリ（Open GENAI exApp・フォーム型）。

backend が署名付きで POST /invoke を呼ぶ。inputs.text と添付資料を
やさしい日本語に書き換え、機械チェックの結果と合わせて Markdown で返す。
"""

from __future__ import annotations

import json
import os
from typing import Any

from fastapi import FastAPI, Header, Request
from fastapi.responses import JSONResponse

from shared.llm_fallback import post_chat, primary_endpoint

from . import convert, inputs, intauth, rules

API_KEY = os.environ.get("RAG_API_KEY", "local-rag-key")
MODEL = os.environ.get("YASASHII_MODEL") or os.environ.get("DEFAULT_MODEL") or "qwen2.5:7b"
MAX_REVISIONS = int(os.environ.get("YASASHII_MAX_REVISIONS", "1"))
LLM_TIMEOUT = float(os.environ.get("YASASHII_LLM_TIMEOUT", "300"))

app = FastAPI(title="Open GENAI やさしい日本語", version="0.1.0")


def _base_url() -> str:
    explicit = os.environ.get("OPENAI_BASE_URL", "").strip()
    if explicit:
        return explicit
    return os.environ.get("OLLAMA_BASE_URL", "http://host.docker.internal:11434").rstrip("/") + "/v1"


def _extra_body() -> dict[str, Any]:
    raw = os.environ.get("YASASHII_EXTRA_BODY", "").strip()
    if not raw:
        return {}
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        print("[yasashii] YASASHII_EXTRA_BODY を読めません")
        return {}
    return value if isinstance(value, dict) else {}


async def llm_call(messages: list[dict[str, Any]]) -> str:
    endpoint = primary_endpoint(_base_url(), os.environ.get("OPENAI_API_KEY", "ollama"))
    payload = {"model": MODEL, "messages": messages, "temperature": 0.2, **_extra_body()}
    res = await post_chat(endpoint, payload, LLM_TIMEOUT)
    return str(res.json()["choices"][0]["message"].get("content") or "")


def _verify(headers: dict[str, str | None]) -> JSONResponse | None:
    if API_KEY and headers["x-api-key"] != API_KEY:
        return JSONResponse(status_code=401, content={"error": "invalid api key"})
    if not intauth.verify(
        headers["x-user-id"], headers["x-user-groups"], headers["x-scope"],
        headers["x-user-ts"], headers["x-user-sig"], headers["x-user-tags"],
    ):
        return JSONResponse(status_code=401, content={"error": "invalid internal signature"})
    if not headers["x-user-id"]:
        return JSONResponse(status_code=401, content={"error": "認証が必要です"})
    return None


def render(result: convert.Result, req: inputs.Request) -> str:
    sections = [f"## やさしい日本語\n\n{result.text}"]
    if req.furigana != "none":
        sections.append(f"## ふりがな\n\n{rules.ruby(result.text, req.furigana)}")
    if req.wakachi:
        sections.append(f"## 分かち書き\n\n{rules.wakachi(result.text)}")
    note = (
        "ふりがなと分かち書きは辞書による自動処理です。読みの誤りがあるので、人が確かめてください。"
        if req.furigana != "none" or req.wakachi else ""
    )
    sections.append(
        f"## チェック（残っている指摘）\n\n{rules.render_report(result.report)}"
        + (f"\n\n{note}" if note else "")
    )
    return "\n\n".join(sections)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/invoke")
async def invoke(
    request: Request,
    x_api_key: str | None = Header(default=None),
    x_user_id: str | None = Header(default=None),
    x_user_groups: str | None = Header(default=None),
    x_scope: str | None = Header(default=None),
    x_user_ts: str | None = Header(default=None),
    x_user_sig: str | None = Header(default=None),
    x_user_tags: str | None = Header(default=None),
) -> JSONResponse:
    err = _verify({
        "x-api-key": x_api_key, "x-user-id": x_user_id, "x-user-groups": x_user_groups,
        "x-scope": x_scope, "x-user-ts": x_user_ts, "x-user-sig": x_user_sig,
        "x-user-tags": x_user_tags,
    })
    if err:
        return err
    body = await request.json()
    req = inputs.parse(body.get("inputs") or {})
    if req.error:
        return JSONResponse(status_code=400, content={"outputs": req.error})
    try:
        result = await convert.convert(req.text, llm_call, max_revisions=MAX_REVISIONS)
    except Exception as e:  # noqa: BLE001
        print(f"[yasashii] 変換に失敗: {e}")
        return JSONResponse(
            status_code=502,
            content={"outputs": f"LLM（{MODEL}）に接続できませんでした。管理者に確認してください。"},
        )
    return JSONResponse(content={"outputs": render(result, req)})
