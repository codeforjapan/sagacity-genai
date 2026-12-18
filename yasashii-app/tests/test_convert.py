import asyncio

from app import convert


def run(coro):
    return asyncio.run(coro)


class FakeLLM:
    """呼ばれたメッセージを記録し、用意した返答を順に返す。"""

    def __init__(self, *answers: str):
        self.answers = list(answers)
        self.calls: list[list[dict]] = []

    async def __call__(self, messages: list[dict]) -> str:
        self.calls.append(messages)
        return self.answers.pop(0)


def test_strip_think_removes_reasoning_block():
    assert convert.strip_think("<think>考え中</think>\n答えです。") == "答えです。"


def test_strip_code_fence():
    assert convert.strip_think("```markdown\n答えです。\n```") == "答えです。"


def test_chunk_text_keeps_short_text_whole():
    assert convert.chunk_text("あ\n\nい", 100) == ["あ\n\nい"]


def test_chunk_text_splits_on_blank_lines():
    text = "あ" * 30 + "\n\n" + "い" * 30 + "\n\n" + "う" * 30
    chunks = convert.chunk_text(text, 70)
    assert chunks == ["あ" * 30 + "\n\n" + "い" * 30, "う" * 30]


def test_first_prompt_carries_rules_and_source_with_wareki_converted():
    llm = FakeLLM("市がお金を出します。")
    run(convert.convert("令和6年に始めます。", llm, max_revisions=0))
    system, user = llm.calls[0]
    assert system["role"] == "system"
    assert "一文" in system["content"]
    assert "2024年" in user["content"]
    assert "令和6年" not in user["content"]


def test_no_revision_when_output_is_clean():
    llm = FakeLLM("市がお金を出します。")
    result = run(convert.convert("市が支援します。", llm, max_revisions=1))
    assert len(llm.calls) == 1
    assert result.text == "市がお金を出します。"
    assert result.report["findings"] == []


def test_revision_sends_findings_and_uses_revised_text():
    llm = FakeLLM("令和7年に始まるでしょう。", "2025年に始まります。")
    result = run(convert.convert("令和7年開始予定。", llm, max_revisions=1))
    assert len(llm.calls) == 2
    revise_prompt = llm.calls[1][-1]["content"]
    assert "推測" in revise_prompt
    assert result.text == "2025年に始まります。"
    assert result.revisions == 1


def test_wareki_left_by_llm_is_fixed_deterministically():
    llm = FakeLLM("令和7年に始めます。")
    result = run(convert.convert("令和7年に開始。", llm, max_revisions=0))
    assert result.text == "2025年に始めます。"


def test_long_text_is_converted_per_chunk():
    llm = FakeLLM("一つ目です。", "二つ目です。")
    text = "あ" * 40 + "\n\n" + "い" * 40
    result = run(convert.convert(text, llm, max_revisions=0, chunk_chars=50))
    assert len(llm.calls) == 2
    assert result.text == "一つ目です。\n\n二つ目です。"
