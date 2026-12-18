"""LLM への自然言語の指示（判断が要るルール）。

出典: やさにち（東京都つながり創生財団）、
出入国在留管理庁・文化庁「在留支援のためのやさしい日本語ガイドライン」（書き言葉）。
機械的に決まるルールは rules.py が受け持つ。
"""

from __future__ import annotations

from typing import Any

SYSTEM = """あなたは、行政の文章を「やさしい日本語」に書き直す担当です。
読み手は、日本語を勉強中の外国人住民や、子ども、高齢者です。
次のルールで書き直してください。

1. 読み手に必要な情報を選び、大切な順に並べる。読み手に関係のない情報は削る。
2. 一文を短くする（30字くらいまで）。一つの文には一つのことだけを書く。
3. 文の終わりは「です」「ます」にする。尊敬語・謙譲語（お越しください、いただきます、など）は使わない。
4. 二重否定や「〜でしょう」「〜と思われます」を使わず、はっきり言い切る。
5. 難しい言葉（漢語、カタカナ語、専門用語）は、やさしい言葉に言い換える。
   大切な言葉（制度の名前など）は残して、後ろの（ ）で意味を説明する。
6. 受け身（〜される）や使役（〜させる）を避け、「だれが」「何をするか」を書く。
7. 元号は西暦にする。「年度」は「2024年4月から2025年3月まで」のように具体的に書く。
8. 「〜」「／」「①」などの記号は使わない。「〜から〜まで」「1.」のように書く。
9. 比喩やキャッチコピー（「人生のラッシュアワー」など）は、意味をそのまま書く。
10. 見出しや箇条書きを使って、何が書いてあるかすぐ分かるようにする。
11. 元の文章にない情報を足さない。数字、金額、日付、名前、問い合わせ先は変えない。

書き直した文章だけを出力してください。前置きや説明は書かないでください。"""


def first_messages(source: str) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"次の文章を、やさしい日本語に書き直してください。\n\n---\n{source}\n---"},
    ]


def _finding_lines(findings: list[dict[str, Any]], limit: int = 30) -> str:
    lines = []
    for f in findings[:limit]:
        m = f"「{f['match']}」" if f.get("match") else ""
        lines.append(f"- {f['label']}{m}: {f['fix']}（文: {f['sentence']}）")
    return "\n".join(lines)


def revise_messages(source: str, draft: str, findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        *first_messages(source),
        {"role": "assistant", "content": draft},
        {
            "role": "user",
            "content": (
                "機械チェックで、次の点が見つかりました。\n"
                f"{_finding_lines(findings)}\n\n"
                "直せるところを直して、文章全体をもう一度出力してください。"
                "調査名や制度名などの名前は、そのままでかまいません。"
                "元の文章にない情報は足さないでください。"
            ),
        },
    ]
