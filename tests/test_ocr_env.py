from kb.pdf2md import ocr


def test_env_keeps_system_tessdata_when_package_has_no_language_data(tmp_path, monkeypatch):
    (tmp_path / "tessdata" / "configs").mkdir(parents=True)
    monkeypatch.setattr(ocr, "ROOT", tmp_path)
    monkeypatch.setenv("TESSDATA_PREFIX", "/system/tessdata")
    assert ocr._env()["TESSDATA_PREFIX"] == "/system/tessdata"


def test_env_prefers_package_tessdata_when_traineddata_present(tmp_path, monkeypatch):
    folder = tmp_path / "tessdata"
    folder.mkdir()
    (folder / "eng.traineddata").write_bytes(b"x")
    monkeypatch.setattr(ocr, "ROOT", tmp_path)
    monkeypatch.setenv("TESSDATA_PREFIX", "/system/tessdata")
    assert ocr._env()["TESSDATA_PREFIX"] == str(folder)
