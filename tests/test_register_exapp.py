import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "register_exapp.py"
spec = importlib.util.spec_from_file_location("register_exapp", SCRIPT)
reg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reg)

COMMON = "00000000-0000-0000-0000-000000000000"


def base(**kw):
    return {"exAppId": "yasashii", "exAppName": "やさしい日本語",
            "endpoint": "http://yasashii-app:8030/invoke", **kw}


def test_fills_defaults_and_api_key_from_env():
    app = reg.prepare(base(), api_key="k", common_team_id=COMMON)
    assert app["apiKey"] == "k"
    assert app["teamId"] == COMMON
    assert app["status"] == "published"
    assert app["config"] == ""


def test_explicit_values_win():
    app = reg.prepare(base(apiKey="own", teamId="t1", status="draft"), api_key="k",
                      common_team_id=COMMON)
    assert (app["apiKey"], app["teamId"], app["status"]) == ("own", "t1", "draft")


def test_placeholder_object_becomes_compact_json_string():
    app = reg.prepare(base(placeholder={"text": {"title": "文", "type": "textarea"}}),
                      api_key="k", common_team_id=COMMON)
    assert app["placeholder"] == '{"text":{"title":"文","type":"textarea"}}'


def test_config_object_becomes_one_line_json():
    app = reg.prepare(base(config={"dynamic_schema": True}), api_key="k", common_team_id=COMMON)
    assert app["config"] == '{"dynamic_schema":true}'


@pytest.mark.parametrize("missing", ["exAppId", "exAppName", "endpoint"])
def test_required_fields(missing):
    data = base()
    del data[missing]
    with pytest.raises(ValueError, match=missing):
        reg.prepare(data, api_key="k", common_team_id=COMMON)


def test_missing_api_key_is_error():
    with pytest.raises(ValueError, match="apiKey"):
        reg.prepare(base(), api_key="", common_team_id=COMMON)
