from app import rules


def rule_ids(text: str) -> list[str]:
    return [f["rule"] for f in rules.check(text)["findings"]]


def test_split_sentences_on_period_and_newline():
    assert rules.split_sentences("今日は晴れです。明日は雨です。\n見出し") == [
        "今日は晴れです。",
        "明日は雨です。",
        "見出し",
    ]


def test_long_sentence_is_flagged_but_heading_is_not():
    long = "この制度は市内に住む二十代から三十代の人が家を買うときにお金を出して支える制度です。"
    assert "long_sentence" in rule_ids(long)
    assert "long_sentence" not in rule_ids("この制度は市内に住む二十代から三十代の人が家を買うときの制度")


def test_many_commas():
    assert "many_commas" in rule_ids("進学、就職、結婚があります。")
    assert "many_commas" not in rule_ids("進学と、就職があります。")


def test_pattern_rules():
    ids = rule_ids("令和6年度に始まるでしょう。①申し込みは4/1〜4/30です。")
    for rid in ("wareki", "fiscal_year", "guess", "circled_number", "slash_date", "tilde_range"):
        assert rid in ids


def test_honorific_and_double_negative():
    assert "honorific" in rule_ids("窓口へお越しください。")
    assert "double_negative" in rule_ids("使えないわけではありません。")


def test_passive_is_detected_by_morphology():
    assert "passive_causative" in rule_ids("奨励金が支給されます。")


def test_clean_text_has_no_findings():
    assert rules.check("市がお金を出します。")["findings"] == []


def test_kanji_ratio_summary():
    s = rules.check("漢字漢字漢字。")["summary"]
    assert s["kanji_ratio"] == 1.0
    assert s["kanji_ratio_over"] is True


def test_config_overrides_threshold():
    text = "市がお金を出して家を買う人を助けます。"
    assert "long_sentence" not in rule_ids(text)
    found = rules.check(text, {"max_sentence_chars": 5})["findings"]
    assert any(f["rule"] == "long_sentence" for f in found)


def test_wareki_to_seireki():
    assert rules.wareki_to_seireki("令和6年と令和元年と平成31年") == "2024年と2019年と2019年"


def test_ruby_paren_keeps_okurigana_outside():
    assert "選択(せんたく)し" in rules.ruby("選択します", "paren")


def test_ruby_html():
    assert "<ruby>市<rt>し</rt></ruby>" in rules.ruby("市", "html")


def test_ruby_leaves_kana_alone():
    assert rules.ruby("ひらがなです", "paren") == "ひらがなです"


def test_wakachi_inserts_spaces_between_phrases():
    out = rules.wakachi("市がお金を出します。")
    assert " " in out
    assert out.replace(" ", "") == "市がお金を出します。"


def test_render_report_lists_findings():
    text = rules.render_report(rules.check("令和6年に始めます。"))
    assert "元号" in text
    assert "令和6年" in text
