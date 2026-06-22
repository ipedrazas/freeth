import json

from conftest import FIXTURES
from freeth.cli import main


def test_audit_json(capsys, tmp_path):
    rc = main(["audit", str(FIXTURES / "sample.py"), "--format", "json"])
    out = capsys.readouterr().out
    assert rc == 0
    payload = json.loads(out)
    assert payload["findings"]


def test_audit_determinism(capsys):
    main(["audit", str(FIXTURES / "sample.py"), "--format", "json"])
    a = capsys.readouterr().out
    main(["audit", str(FIXTURES / "sample.py"), "--format", "json"])
    b = capsys.readouterr().out
    assert a == b


def test_audit_empty_file_is_valid_json(capsys, tmp_path):
    f = tmp_path / "empty.py"
    f.write_text("x = 1\n")
    rc = main(["audit", str(f), "--format", "json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["findings"] == []


def test_init_writes_config(capsys, tmp_path):
    rc = main(["init", str(tmp_path)])
    assert rc == 0
    assert (tmp_path / "freeth.toml").exists()
    # idempotency guard
    rc2 = main(["init", str(tmp_path)])
    assert rc2 == 1


def test_verify_confirms_rmw(capsys, tmp_path):
    f = tmp_path / "c.py"
    f.write_text(
        "import threading\n"
        "n = 0\n"
        "def w():\n"
        "    global n\n"
        "    n += 1\n"
        "threading.Thread(target=w).start()\n"
    )
    # Get the finding id first.
    main(["audit", str(f), "--format", "json"])
    fid = json.loads(capsys.readouterr().out)["findings"][0]["id"]
    rc = main(["verify", fid, str(f), "--runs", "3"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "confirmed" in out or "not_reproduced" in out
    assert "safe" not in out.split("note")[0].lower()
