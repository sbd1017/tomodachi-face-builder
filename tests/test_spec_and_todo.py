import copy
import json

import pytest
import yaml

from conftest import ROOT
from tfb import config as cfg
from tfb.spec import SpecError, load, validate
from tfb.todo import find_todos, yaml_key_path


def test_examples_are_valid(person_spec, fox_spec):
    assert validate(person_spec) == []
    assert validate(fox_spec) == []


def test_schema_rejects_bad_specs(person_spec):
    bad = copy.deepcopy(person_spec)
    del bad["name"]
    assert any("name" in e for e in validate(bad))
    bad = copy.deepcopy(person_spec)
    bad["features"]["hair"]["colour"]["hex"] = "brown"
    assert validate(bad)
    bad = copy.deepcopy(person_spec)
    bad["subject_type"] = "robot"
    assert validate(bad)
    bad = copy.deepcopy(person_spec)
    bad["unexpected"] = 1
    assert validate(bad)


def test_option_out_of_range_against_creator_options(person_spec):
    creator = cfg.load_yaml(cfg.CREATOR_OPTIONS)
    n = next(c["option_count"] for c in creator["categories"] if c["id"] == "face_shape")
    assert isinstance(n, int)
    spec = copy.deepcopy(person_spec)
    spec["features"]["face_shape"]["option"] = n  # 0-based, so n is one too many
    assert any("out of range" in e for e in validate(spec))


def test_load_reports_errors(tmp_path):
    p = tmp_path / "x.json"
    p.write_text(json.dumps({"schema_version": 1}), encoding="utf-8")
    with pytest.raises(SpecError, match="isn't a valid"):
        load(p)
    p.write_text("{nope", encoding="utf-8")
    with pytest.raises(SpecError, match="Can't read"):
        load(p)


def test_config_files_parse():
    for name in ("creator_options.yaml", "personalities.yaml", "palette.yaml", "mapping.yaml"):
        assert yaml.safe_load((ROOT / "config" / name).read_text(encoding="utf-8"))
    json.loads((ROOT / "config/character.schema.json").read_text(encoding="utf-8"))


def test_yaml_key_path():
    lines = [
        "categories:",
        "  - id: hair",
        "    label: Hair",
        "    colour:",
        "      count: TODO(calibrate)",
    ]
    assert yaml_key_path(lines, 4) == "categories.hair.colour.count"


def test_todo_finds_placeholders():
    todos = find_todos()
    assert todos, "the repo should still have calibration placeholders"
    files = {str(t.file) for t in todos}
    assert "config/menu_map.yaml" in files or "config/creator_options.yaml" in files
    assert all("TODO(calibrate)" in t.text for t in todos)
