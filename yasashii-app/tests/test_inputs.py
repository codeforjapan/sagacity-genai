import base64

from app import inputs


def b64(s: str) -> str:
    return base64.b64encode(s.encode("utf-8")).decode("ascii")


def test_text_only():
    req = inputs.parse({"text": "  本文です。  "})
    assert req.text == "本文です。"
    assert req.furigana == "none"
    assert req.wakachi is False


def test_files_in_web_form_shape_are_appended():
    req = inputs.parse(
        {
            "text": "本文",
            "files": [{"key": "file", "files": [{"filename": "a.txt", "content": b64("資料です")}]}],
        }
    )
    assert req.text == "本文\n\n資料です"


def test_files_in_flat_shape_with_contents_key():
    req = inputs.parse({"files": [{"key": "file", "filename": "a.txt", "contents": b64("資料")}]})
    assert req.text == "資料"


def test_options():
    req = inputs.parse({"text": "x", "furigana": "paren", "wakachi": "yes"})
    assert req.furigana == "paren"
    assert req.wakachi is True


def test_unknown_furigana_falls_back_to_none():
    assert inputs.parse({"text": "x", "furigana": "html"}).furigana == "none"


def test_empty_input_is_error():
    req = inputs.parse({})
    assert req.error
