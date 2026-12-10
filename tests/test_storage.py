import pytest

from app.storage import LocalStorage

RID = "a" * 32


def test_local_roundtrip(tmp_path):
    s = LocalStorage(tmp_path)
    s.save(RID, b"%PDF-x")
    assert s.load(RID) == b"%PDF-x"


@pytest.mark.parametrize("bad", ["../etc/passwd", "abc", "A" * 32, ""])
def test_rejects_bad_ids(tmp_path, bad):
    with pytest.raises(ValueError):
        LocalStorage(tmp_path).save(bad, b"x")
