import pytest


@pytest.fixture(autouse=True)
def _own_mod_historic(tmp_path, monkeypatch):
    from utils.core import mod_historic

    monkeypatch.setattr(mod_historic, "_mod_historic_file_path", lambda: tmp_path / "mod_historic.json")
