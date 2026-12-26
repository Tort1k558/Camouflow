"""Camoufox profiles of one computer draw canvas text differently, as far as the browser allows."""
import json

import pytest

from app.core.camoufox_profile_fingerprint import _FINGERPRINT_FILE, _spacing, _spacing_seed

# Extra pixels for a letter of 18px Arial, measured in Camoufox 152 with these seeds.
MEASURED = {1: 0.05, 2: 0.0, 3: 0.05, 100: 0.03333, 1000: 0.08333, 1073741824: 0.05, 204745830: 0.06667, 785865427: 0.06667, 826267960: 0.01667}


@pytest.mark.parametrize("seed", MEASURED)
def test_the_formula_agrees_with_the_browser(seed):
    assert abs(_spacing(seed) * 0.1 - MEASURED[seed]) < 1 / 60


def neighbours(folder, count):
    seeds = []
    for number in range(count):
        place = folder / f"p{number}"
        place.mkdir(parents=True)
        seeds.append(_spacing_seed(place))
        (place / _FINGERPRINT_FILE).write_text(json.dumps({"overrides": {"fonts:spacing_seed": seeds[-1]}}), encoding="utf-8")
    return seeds


def test_eight_profiles_are_apart(tmp_path):
    for attempt in range(20):
        places = sorted(_spacing(seed) for seed in neighbours(tmp_path / str(attempt), 8))
        assert min(b - a for a, b in zip(places, places[1:])) > 0.03


def test_computers_differ_and_damaged_files_do_not_matter(tmp_path):
    (tmp_path / "other").mkdir()
    (tmp_path / "other" / _FINGERPRINT_FILE).write_text("{", encoding="utf-8")
    assert len({_spacing_seed(tmp_path / "new") for _ in range(30)}) == 30
