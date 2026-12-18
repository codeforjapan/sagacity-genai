# やさしい日本語アプリ（yasashii-app）

行政の文章や資料を「やさしい日本語」に書き直す、フォーム型の exApp です。試作品で、品質は求めていません。

## 仕組み

```
入力（文章・添付資料）
  → 和暦を西暦に直す（コード）
  → LLM が書き直す（prompts.py の自然言語ルール）
  → 機械チェック（rules.py: 長い文・読点・二重否定・推測・敬語・元号・「〜」「／」・丸数字・受け身など）
  → 指摘が残っていれば、指摘を渡して LLM がもう一度直す（YASASHII_MAX_REVISIONS 回まで）
  → 結果・ふりがな・分かち書き・残った指摘を Markdown で返す
```

- ルールの出典: やさにち（東京都つながり創生財団）、出入国在留管理庁・文化庁「在留支援のためのやさしい日本語ガイドライン」（書き言葉）
- 判断が要るルールは LLM への指示（`app/prompts.py`）、機械的に決まるルールはコード（`app/rules.py`）に分けています
- 形態素解析は fugashi + unidic-lite。ネットワークを使いません（イメージのビルド時だけ pip で取得します）

既知の課題:

- ふりがなは辞書の読みなので誤りがあります（例:「奨励金」が「奨励(しょうれい)金(きん)」に分かれる）
- 分かち書きは文節の近似です
- 「長いかぎかっこ」の指摘は、調査名などの名前も拾います
- 一文 30 字は、ガイドラインにない仮の値です

## 起動

```bash
docker compose -f docker-compose.prod.yml [-f docker-compose.verify.yml] -f docker-compose.yasashii.yml up -d --build yasashii-app
```

`.env` で変えられる値:

| 変数 | 既定 | 内容 |
| --- | --- | --- |
| `YASASHII_MODEL` | `DEFAULT_MODEL` | 書き直しに使うモデル |
| `YASASHII_MAX_REVISIONS` | `1` | 機械チェックの指摘を渡して直す回数。0 で直さない |
| `YASASHII_EXTRA_BODY` | 空 | chat/completions に足す JSON（例: `{"reasoning_effort":"none"}`） |
| `YASASHII_LLM_TIMEOUT` | `300` | LLM 呼び出し 1 回のタイムアウト（秒） |

## 源内への登録

### コマンドで登録する（おすすめ）

コンテナを起動したホストで、リポジトリのルートから実行します。共通チーム（全員に見える）に登録されます。

```bash
scripts/register-exapp.sh yasashii-app/exapp.json
```

- APIキーは backend の `RAG_API_KEY` が自動で入ります
- 何度実行しても重複しません。`exapp.json` を直して再実行すると、接続先とフォーム定義が更新されます
- 名前・紹介文・使い方は、画面で直したものがあればそちらが残ります
- 登録の API はブラウザのログインで得るトークンが要るので、curl ではなく backend コンテナの中から DB に書き込みます

### 画面で登録する

ヘッダー右上「アカウント」→「チーム管理」→ 対象チーム →「アプリの作成」で、次を入力します。

| フォーム項目 | 入れる内容 |
| --- | --- |
| APIエンドポイントのURL | `http://yasashii-app:8030/invoke` |
| APIキー | `.env` の `RAG_API_KEY` の値 |
| APIリクエストのデータ形式(JSON) | 下のフォーム定義 |
| コンフィグ（JSON） | 空のまま |

フォーム定義:

```json
{"text":{"title":"変換する文章","desc":"やさしい日本語にしたい文章を貼り付けてください。資料だけでもかまいません。","type":"textarea"},"file":{"title":"資料（任意）","desc":"PDF・Word・PowerPoint・Excel・テキスト","type":"file","accept":".pdf,.docx,.pptx,.xlsx,.txt,.md"},"furigana":{"title":"ふりがな","type":"radio","items":[{"title":"付けない","value":"none"},{"title":"付ける（漢字(かんじ)の形）","value":"paren"}],"default_value":"none"},"wakachi":{"title":"分かち書き","type":"radio","items":[{"title":"しない","value":"no"},{"title":"する","value":"yes"}],"default_value":"no"}}
```

## テスト

```bash
pip install -r yasashii-app/requirements.txt pytest
cd yasashii-app && python -m pytest tests
```

LLM はテストで差し替えるので、Ollama がなくてもテストは通ります。
