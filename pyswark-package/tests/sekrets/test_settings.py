from pyswark.sekrets import settings


def test_sekrets_root_honors_pyswark_sekrets_root(tmp_path, monkeypatch):
    monkeypatch.setenv("PYSWARK_SEKRETS_ROOT", str(tmp_path))

    assert settings.sekrets_root() == tmp_path.resolve()


def test_settings_gdrive2_uri_ends_with_gdrive2_pjson():
    assert settings.Settings.GDRIVE2.uri.endswith("gdrive2.pjson")
