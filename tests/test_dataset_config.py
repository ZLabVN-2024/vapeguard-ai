from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


def test_dataset_keeps_cigarette_as_a_supported_class() -> None:
    config = yaml.safe_load((ROOT / "config/data_sources.yaml").read_text(encoding="utf-8"))

    assert config["label_map"]["cigarette"] == "cigarette"
    assert set(config["target_names"].values()) == {"vape", "smoke", "cigarette"}
