import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "native/lean/package.py"


@pytest.fixture
def package():
    spec = importlib.util.spec_from_file_location("glint_package", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_only_a_build_with_release_settings_is_packaged(package, tmp_path):
    settings = SCRIPT.with_name("args.gn").read_text(encoding="utf-8")
    (tmp_path / "args.gn").write_text(settings, encoding="utf-8")
    package.check_settings(tmp_path)
    for old, new in (("dcheck_always_on = false", ""), ("proprietary_codecs = true", "proprietary_codecs = false"), ("is_debug = false", "is_debug = true")):
        assert old in settings
        (tmp_path / "args.gn").write_text(settings.replace(old, new), encoding="utf-8")
        with pytest.raises(SystemExit, match=old.split(" ")[0]):
            package.check_settings(tmp_path)
    (tmp_path / "args.gn").unlink()
    with pytest.raises(SystemExit, match="other settings"):
        package.check_settings(tmp_path)
