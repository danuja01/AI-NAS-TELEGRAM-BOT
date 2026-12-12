"""Tests for elevated file path allowlists."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("SMOKE_IMPORT_ONLY", "1")

from utils.root_session import (  # noqa: E402
    end_root_session,
    verify_root_password,
)
from utils.security import validate_path  # noqa: E402

_USER = 999001


class RootSessionPathsTest(unittest.TestCase):
    def setUp(self):
        import config

        self._orig_allowed = list(config.ALLOWED_PATHS)
        self._orig_disk = config.DISK_ROOT_PATH
        self._orig_root_only = config.FILE_ACCESS_ROOT_ONLY
        self._orig_root_pw = config.ROOT_PASSWORD
        self._orig_root_paths = os.environ.get("ROOT_ACCESS_PATHS")
        self.tmp = tempfile.TemporaryDirectory()
        allowed = Path(self.tmp.name) / "narrow"
        secret = Path(self.tmp.name) / "wide"
        allowed.mkdir()
        secret.mkdir()
        self.secret_file = secret / "data.txt"
        self.secret_file.write_text("x", encoding="utf-8")
        config.DISK_ROOT_PATH = str(Path(self.tmp.name))
        config.FILE_ACCESS_ROOT_ONLY = True
        config.ALLOWED_PATHS = [str(allowed)]
        config.ROOT_PASSWORD = "test-secret"
        os.environ["ROOT_ACCESS_PATHS"] = str(secret)

    def tearDown(self):
        import config

        config.ALLOWED_PATHS = self._orig_allowed
        config.DISK_ROOT_PATH = self._orig_disk
        config.FILE_ACCESS_ROOT_ONLY = self._orig_root_only
        config.ROOT_PASSWORD = self._orig_root_pw
        if self._orig_root_paths is None:
            os.environ.pop("ROOT_ACCESS_PATHS", None)
        else:
            os.environ["ROOT_ACCESS_PATHS"] = self._orig_root_paths
        end_root_session(_USER)
        self.tmp.cleanup()

    def test_root_unlocks_extra_paths(self):
        self.assertFalse(validate_path(str(self.secret_file), user_id=_USER))
        ok, _ = verify_root_password("test-secret", _USER)
        self.assertTrue(ok)
        self.assertTrue(validate_path(str(self.secret_file), user_id=_USER))
        end_root_session(_USER)
        self.assertFalse(validate_path(str(self.secret_file), user_id=_USER))


if __name__ == "__main__":
    unittest.main()