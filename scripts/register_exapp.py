"""AI アプリ（exApp）を backend の DB に登録する。backend コンテナの中で動かす。

画面の「チーム管理 → アプリの作成」と同じ登録を、コマンド一つで行う。
登録の API はブラウザのログインで得るトークンが要るので、curl ではなく
backend コンテナの中から teams_store を直接呼ぶ。

固定の exAppId で登録するので、何度実行しても重複しない（2回目以降は更新）。
名前・紹介文・使い方は、画面で直したものがあればそちらを残す。

使い方はラッパの scripts/register-exapp.sh を参照。
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any

REQUIRED = ("exAppId", "exAppName", "endpoint")


def _one_line(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value or "")


def prepare(data: dict[str, Any], *, api_key: str, common_team_id: str) -> dict[str, Any]:
    """アプリ定義を、teams_store に渡せる形にそろえる。"""
    for key in REQUIRED:
        if not str(data.get(key) or "").strip():
            raise ValueError(f"{key} がありません")
    app = {
        "teamId": common_team_id,
        "status": "published",
        "description": "",
        "howToUse": "",
        "copyable": False,
        **data,
    }
    app["apiKey"] = str(data.get("apiKey") or api_key or "")
    if not app["apiKey"]:
        raise ValueError("apiKey がありません（RAG_API_KEY も空です）")
    app["placeholder"] = _one_line(data.get("placeholder"))
    app["config"] = _one_line(data.get("config"))
    return app


def main() -> None:  # pragma: no cover - backend コンテナの中でだけ動く
    from app import teams_store

    data = json.loads(os.environ["EXAPP_JSON"])
    app = prepare(
        data,
        api_key=os.environ.get("RAG_API_KEY", ""),
        common_team_id=teams_store.COMMON_TEAM_ID,
    )
    teams_store.upsert_seed_exapp(app)
    saved = teams_store.get_exapp_by_id(app["exAppId"]) or {}
    print(f"登録しました: {saved.get('exAppName')}（{saved.get('exAppId')}）"
          f" チーム={saved.get('teamId')} 状態={saved.get('status')}")


if __name__ == "__main__":  # pragma: no cover
    try:
        main()
    except ValueError as e:
        sys.exit(f"登録できません: {e}")
