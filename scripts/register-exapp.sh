#!/usr/bin/env bash
# AI アプリ（exApp）を、画面の「アプリの作成」を使わずに登録する。
#
#   scripts/register-exapp.sh yasashii-app/exapp.json
#
# - backend コンテナ（open-genai-backend）が動いているホストで実行する
# - apiKey を書かなければ backend の RAG_API_KEY を使う
# - teamId を書かなければ共通チーム（全員に見える）に置く
# - 同じ exAppId で何度実行しても重複しない（接続先やフォーム定義を更新する）
set -euo pipefail

json="${1:?使い方: scripts/register-exapp.sh <アプリ定義.json>}"
container="${BACKEND_CONTAINER:-open-genai-backend}"
here="$(cd "$(dirname "$0")" && pwd)"

docker exec -i -e EXAPP_JSON="$(cat "$json")" -w /app "$container" \
  python - < "$here/register_exapp.py"
