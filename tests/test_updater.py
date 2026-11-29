import hashlib
import io
import json
import os
import zipfile

from dos2builder import sign, updater

SECRET = bytes(range(32))


def test_version_compare():
    assert updater.is_newer("1.0.1", "1.0.0")
    assert updater.is_newer("v1.10.0", "1.9.9")
    assert not updater.is_newer("1.0.0", "1.0.0")
    assert not updater.is_newer("0.9", "1.0.0")
    assert not updater.is_newer("", "1.0.0")


def test_release_from_json(monkeypatch):
    data = {"tag_name": "v1.2.0", "body": "fixes",
            "assets": [{"name": "notes.txt", "url": "x", "size": 1},
                       {"name": "DOS2Builder-patch-r2.zip", "url": "https://api.github.com/a/1", "size": 70,
                        "digest": "sha256:abc"}]}
    rel = updater.release_from_json(data)
    assert (rel.version, rel.url, rel.size, rel.sha256, rel.runtime) == ("1.2.0", "https://api.github.com/a/1",
                                                                         70, "abc", 2)
    monkeypatch.setenv("DOS2B_RUNTIME", "1")
    assert rel.needs_new_exe
    monkeypatch.setenv("DOS2B_RUNTIME", "2")
    assert not rel.needs_new_exe
    assert updater.release_from_json({"tag_name": "v2", "assets": [{"name": "DOS2Builder.exe", "url": "u"}]}) is None


class _Resp(io.BytesIO):
    headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def _serve(monkeypatch, blob: bytes, version: str = "1.0.1", secret: bytes = SECRET):
    monkeypatch.setattr(updater, "PUBLIC_KEY", sign.public_key(SECRET))
    sig = sign.sign(secret, sign.patch_message(version, hashlib.sha256(blob).hexdigest())).hex().encode()
    monkeypatch.setattr(updater, "_get", lambda url, accept, timeout: _Resp(sig if url == "sig" else blob))
    return updater.Release(version, "", "u", len(blob), "", 1, "sig")


def test_install_unpacks_and_sets_current(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    blob = _zip({"dos2builder/__main__.py": "", "data/game/x.json": "{}"})
    folder = updater.install(_serve(monkeypatch, blob))
    assert os.path.isfile(os.path.join(folder, "data", "game", "x.json"))
    with open(os.path.join(updater.app_root(), "current.json")) as f:
        assert json.load(f) == {"version": "1.0.1", "runtime": 1}


def test_install_rejects_bad_archives(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    good = _zip({"dos2builder/__main__.py": ""})
    cases = {
        "path outside the folder": dict(blob=_zip({"../evil.py": "", "dos2builder/__main__.py": ""})),
        "no app code": dict(blob=_zip({"readme.txt": ""})),
        "signed by someone else": dict(blob=good, secret=bytes(32)),
        "old patch posing as newer": dict(blob=good, claim="9.9.9"),
        "no signature": dict(blob=good, unsigned=True),
    }
    for name, c in cases.items():
        rel = _serve(monkeypatch, c["blob"], secret=c.get("secret", SECRET))
        rel.version = c.get("claim", rel.version)
        if c.get("unsigned"):
            rel.sig_url = ""
        try:
            updater.install(rel)
        except ValueError:
            continue
        raise AssertionError(f"accepted: {name}")
    assert not os.path.exists(os.path.join(updater.app_root(), "current.json"))


def test_rfc8032_vector():
    sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    pk = sign.public_key(sk)
    assert pk.hex() == "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a"
    sig = sign.sign(sk, b"")
    assert sig.hex().startswith("e5564300c360ac729086e2cc806e828a")
    assert sign.verify(pk, b"", sig) and not sign.verify(pk, b"x", sig)


def test_share_code_size_cap():
    import base64
    import zlib

    import pytest

    from dos2builder import share
    bomb = share.PREFIX + base64.urlsafe_b64encode(zlib.compress(b"[" + b" " * (5 << 20) + b"]")).decode()
    with pytest.raises(ValueError):
        share.decode(bomb)
