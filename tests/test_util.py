from amc import util


def test_resolve_path_uses_nearest_semi_root(tmp_path):
  top = tmp_path / "top"
  top.mkdir()
  (top / "#semi-root.amc.st").write_text("")

  nested = top / "a" / "b"
  nested.mkdir(parents=True)

  resolved = util.resolve_path("./a/b/.../target.txt", base_dir=str(top))
  assert resolved == str(top / "target.txt")


def test_resolve_path_falls_back_to_root_when_no_semi_root(tmp_path):
  start = tmp_path / "a" / "b"
  start.mkdir(parents=True)

  resolved = util.resolve_path("./.../tmp", base_dir=str(start))
  assert resolved == "/tmp"
