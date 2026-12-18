"""やさしい日本語の決定論的な処理。

LLM が書き換えた文章に対して、ルールで機械的に決まる部分だけを扱う。
意味の判断（言い換えの是非、情報の整理）は LLM の仕事で、ここではしない。

- check: ルール違反の候補を出す
- wareki_to_seireki: 和暦を西暦に直す
- ruby: 漢字にふりがなを付ける
- wakachi: 文節ごとに区切る（近似）

出典: Notion「佐賀広聴 オープン源内」のサンプルコード（yasanichi.py）。
依存: fugashi, unidic-lite（オフラインで動く）。
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

import fugashi

_TAGGER: fugashi.Tagger | None = None


def tagger() -> fugashi.Tagger:
    global _TAGGER
    if _TAGGER is None:
        _TAGGER = fugashi.Tagger()
    return _TAGGER


# 自治体・読み手に合わせて変える。一文の 30 字はガイドラインにない仮の値。
DEFAULTS: dict[str, Any] = {
    "max_sentence_chars": 30,
    "max_commas": 1,
    "max_kanji_ratio": 0.30,
}

KANJI = r"一-鿿々"
RE_KANJI = re.compile(f"[{KANJI}]")
RE_KATAKANA_WORD = re.compile(r"[ァ-ヺー]{2,}")
RE_ROMAJI = re.compile(r"[A-Za-zＡ-Ｚａ-ｚ]{2,}")
RE_SENT_SPLIT = re.compile(r"(?<=[。！？!?])|\n")
RE_WAREKI = re.compile(r"(令和|平成|昭和)\s*(\d+|元)\s*年")
WAREKI_BASE = {"令和": 2018, "平成": 1988, "昭和": 1925}

# (ルール ID, 正規表現, 説明, 直し方)
PATTERNS: list[tuple[str, str, str, str]] = [
    ("double_negative", r"ないわけでは(な|あり)|なくはな|ないことは(な|あり)|ないとは(言え|いえ)な|ざるを得な|なくもな",
     "二重否定", "肯定の形で言い切る"),
    ("guess", r"でしょう|だろう|と思われ|と考えられ|と見られ|可能性が(あり|ある)|おそれが",
     "推測・あいまいな文末", "言い切る。どうしても必要なら「〜かもしれません」"),
    ("honorific", r"(?<![a-z])(お|ご)[^\s、。をがはにでともへや]{1,5}(ください|いただ|になり|になる|します|しており)|いただ(き|く|け)|"
                  r"申し|参り|参る|いらっしゃ|おります|おり、|ございま|致し|いたし|存じ|拝|賜",
     "尊敬語・謙譲語", "「です・ます」にそろえる（お越しください→来てください）"),
    ("vague_quantity", r"ごろ|頃|くらい|ぐらい|程度|ほど|前後|約\d|およそ|若干|多少",
     "あいまいな時間・数", "決まった数や時刻で書く"),
    ("wareki", RE_WAREKI.pattern,
     "元号", "西暦にする"),
    ("fiscal_year", r"年度",
     "「年度」", "できるだけ具体的な日付にする（2024年4月から2025年3月まで、など）"),
    ("slash_date", r"\d{1,4}\s*[/／]\s*\d{1,2}",
     "「／」を使った日付", "「年」「月」「日」で書く"),
    ("tilde_range", r"[~〜～]",
     "「〜」を使った範囲", "「○○から△△まで」と書く"),
    ("circled_number", r"[①-⑳]",
     "丸数字", "「1.」や見出しにする（機械翻訳や読み上げで崩れやすい）"),
    ("bracket_quote", r"「[^」]{10,}」",
     "長いかぎかっこ", "比喩やキャッチコピーなら、中身をそのまま書く（調査名などの名前ならそのままでよい）"),
]

PASSIVE_CAUSATIVE_LEMMAS = {"れる", "られる", "せる", "させる"}


@dataclass
class Finding:
    rule: str
    label: str
    fix: str
    sentence_no: int
    sentence: str
    match: str


def split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in RE_SENT_SPLIT.split(text)]
    return [s for s in parts if s]


def body_chars(s: str) -> str:
    return re.sub(r"[\s、。！？!?「」（）()・：:#\-*]", "", s)


def _is_heading(sentence: str) -> bool:
    """句点で終わらない行は見出し・箇条書きとして長さの対象にしない。"""
    return not re.search(r"[。！？!?]$", sentence)


def _sentence_findings(i: int, s: str, cfg: dict[str, Any]) -> list[Finding]:
    found: list[Finding] = []
    n = len(body_chars(s))
    if not _is_heading(s) and n > cfg["max_sentence_chars"]:
        found.append(Finding("long_sentence", f"長い文（{n}字）",
                             f"{cfg['max_sentence_chars']}字以内を目安に、文を分ける", i, s, ""))
    commas = s.count("、")
    if commas > cfg["max_commas"]:
        found.append(Finding("many_commas", f"読点が{commas}つ", "一文に一つのことだけにする", i, s, ""))
    for rid, pat, label, fix in PATTERNS:
        for m in re.finditer(pat, s):
            found.append(Finding(rid, label, fix, i, s, m.group(0)))
    for m in RE_ROMAJI.finditer(s):
        found.append(Finding("romaji", "ローマ字", "カタカナか日本語にする", i, s, m.group(0)))
    for w in tagger()(s):
        f = w.feature
        if f.pos1 == "助動詞" and f.lemma in PASSIVE_CAUSATIVE_LEMMAS:
            found.append(Finding("passive_causative", "受け身・使役",
                                 "だれが何をするかを主語にして書く", i, s, w.surface))
    return found


def _count_words(sentences: list[str]) -> tuple[dict[str, int], dict[str, int]]:
    """言い換えを人と LLM が判断するための、漢語とカタカナ語の出現数。"""
    kango: dict[str, int] = {}
    katakana: dict[str, int] = {}
    for s in sentences:
        for w in tagger()(s):
            f = w.feature
            if (getattr(f, "goshu", None) == "漢" and f.pos1 == "名詞"
                    and len(w.surface) >= 2 and RE_KANJI.search(w.surface)):
                kango[w.surface] = kango.get(w.surface, 0) + 1
        for m in RE_KATAKANA_WORD.finditer(s):
            katakana[m.group(0)] = katakana.get(m.group(0), 0) + 1
    return kango, katakana


def kanji_ratio(text: str) -> float:
    body = body_chars(text)
    return len(RE_KANJI.findall(body)) / len(body) if body else 0.0


def check(text: str, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    conf = {**DEFAULTS, **(cfg or {})}
    sentences = split_sentences(text)
    findings: list[Finding] = []
    for i, s in enumerate(sentences, 1):
        findings.extend(_sentence_findings(i, s, conf))
    kango, katakana = _count_words(sentences)
    ratio = kanji_ratio(text)
    return {
        "summary": {
            "sentences": len(sentences),
            "kanji_ratio": round(ratio, 3),
            "kanji_ratio_over": ratio > conf["max_kanji_ratio"],
            "findings": len(findings),
        },
        "findings": [asdict(x) for x in findings],
        "review_kango": sorted(kango.items(), key=lambda kv: -kv[1]),
        "review_katakana": sorted(katakana.items(), key=lambda kv: -kv[1]),
    }


def wareki_to_seireki(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        era, num = m.group(1), m.group(2)
        n = 1 if num == "元" else int(num)
        return f"{WAREKI_BASE[era] + n}年"

    return RE_WAREKI.sub(repl, text)


def kata2hira(s: str) -> str:
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def _ruby_word(surf: str, yomi: str, fmt: str) -> str:
    """送り仮名・前の仮名を外に出して、漢字の部分だけに読みを付ける。"""
    tail = ""
    while surf and yomi and not RE_KANJI.search(surf[-1]) and kata2hira(surf[-1]) == yomi[-1]:
        tail = surf[-1] + tail
        surf, yomi = surf[:-1], yomi[:-1]
    head = ""
    while surf and yomi and not RE_KANJI.search(surf[0]) and kata2hira(surf[0]) == yomi[0]:
        head += surf[0]
        surf, yomi = surf[1:], yomi[1:]
    if fmt == "html":
        return f"{head}<ruby>{surf}<rt>{yomi}</rt></ruby>{tail}"
    return f"{head}{surf}({yomi}){tail}"


def ruby(text: str, fmt: str = "paren") -> str:
    """漢字を含む形態素にふりがなを付ける。

    辞書の読みなので、固有名詞や数字の読みは人か LLM が確かめること。
    """
    out_lines = []
    for line in text.split("\n"):
        out = []
        for w in tagger()(line):
            out.append(getattr(w, "white_space", "") or "")
            surf = w.surface
            kana = getattr(w.feature, "kana", None) or ""
            if not RE_KANJI.search(surf) or not kana or kana == "*":
                out.append(surf)
                continue
            out.append(_ruby_word(surf, kata2hira(kana), fmt))
        out_lines.append("".join(out))
    return "\n".join(out_lines)


CONTENT_POS = {"名詞", "代名詞", "動詞", "形容詞", "形状詞", "副詞", "連体詞", "接続詞", "感動詞"}


def _starts_phrase(prev: Any, f: Any) -> bool:
    if f.pos1 not in CONTENT_POS or prev is None:
        return False
    if prev.pos1 in ("助詞", "助動詞"):
        return True
    if prev.pos1 == "補助記号" and prev.pos2 == "読点":
        return True
    if prev.pos1 in CONTENT_POS and f.pos1 != "名詞" and f.pos2 != "非自立可能":
        return not (prev.pos1 == "名詞" and f.pos1 == "動詞")
    return prev.pos1 == "動詞" and f.pos1 == "名詞"


def wakachi(text: str) -> str:
    """文節の切れ目にスペースを入れる（近似）。

    内容語の前で切る。名詞の連続（複合語）と、名詞＋する（サ変）は切らない。
    """
    out_lines = []
    for line in text.split("\n"):
        chunks: list[str] = []
        prev = None
        for w in tagger()(line):
            f = w.feature
            start = _starts_phrase(prev, f)
            if f.pos1 == "補助記号" and f.pos2 == "括弧開":
                start = bool(chunks)
            if start and chunks and not chunks[-1].endswith(("「", "（", "(")):
                chunks.append(" ")
            chunks.append(w.surface)
            prev = f
        out_lines.append(re.sub(r" ([、。」）)])", r"\1", "".join(chunks)))
    return "\n".join(out_lines)


def render_report(r: dict[str, Any]) -> str:
    s = r["summary"]
    lines = [
        f"文の数: {s['sentences']} / 漢字の割合: {s['kanji_ratio']:.0%}"
        + ("（多い）" if s["kanji_ratio_over"] else "")
        + f" / 指摘: {s['findings']}件",
    ]
    if r["findings"]:
        lines.append("")
    for f in r["findings"]:
        m = f"「{f['match']}」" if f["match"] else ""
        lines.append(f"- [{f['sentence_no']}] {f['label']}{m} → {f['fix']}")
        lines.append(f"  - {f['sentence']}")
    if r["review_kango"]:
        lines += ["", "漢語（和語に言い換えるか、重要語なら説明を添える）: "
                  + "、".join(f"{k}×{v}" if v > 1 else k for k, v in r["review_kango"])]
    if r["review_katakana"]:
        lines += ["", "カタカナ語（日本語にできるか確かめる）: "
                  + "、".join(k for k, _ in r["review_katakana"])]
    return "\n".join(lines)
