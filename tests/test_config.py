"""Tests for BeamlineConfig: defaults, validation, presets, round-trips."""

import pytest

from giwaxs_pipeline import PRESETS, BeamlineConfig, Sector


def test_defaults():
    cfg = BeamlineConfig()
    assert cfg.file_glob == "*.cbf"
    assert cfg.q_unit == "q_A^-1"
    assert cfg.unit_label == "q (Å⁻¹)"
    assert all(isinstance(s, Sector) for s in cfg.sectors)


def test_validation_rejects_bad_flux_source():
    with pytest.raises(ValueError):
        BeamlineConfig(flux_source="bogus")


def test_validation_rejects_nonpositive_points():
    with pytest.raises(ValueError):
        BeamlineConfig(n_points=0)


def test_from_dict_rejects_unknown_keys():
    with pytest.raises(ValueError):
        BeamlineConfig.from_dict({"not_a_field": 1})


def test_dict_round_trip():
    cfg = BeamlineConfig(file_glob="*.edf", n_points=800)
    again = BeamlineConfig.from_dict(cfg.to_dict())
    assert again.file_glob == "*.edf"
    assert again.n_points == 800
    assert again.sectors == cfg.sectors


def test_yaml_round_trip(tmp_path):
    cfg = BeamlineConfig(file_glob="*.tif", q_unit="q_nm^-1")
    path = tmp_path / "cfg.yaml"
    cfg.to_yaml(path)
    loaded = BeamlineConfig.from_file(path)
    assert loaded.file_glob == "*.tif"
    assert loaded.q_unit == "q_nm^-1"


def test_json_round_trip(tmp_path):
    cfg = BeamlineConfig(name="x")
    path = tmp_path / "cfg.json"
    cfg.to_json(path)
    assert BeamlineConfig.from_file(path).name == "x"


@pytest.mark.parametrize("name", list(PRESETS))
def test_presets_load(name):
    cfg = BeamlineConfig.preset(name)
    assert cfg.name == name


def test_unknown_preset():
    with pytest.raises(KeyError):
        BeamlineConfig.preset("does-not-exist")
