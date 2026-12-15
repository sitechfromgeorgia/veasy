"""Shared by the tests that import `kaeasy` through tt_shorts.social_copy: they must not see another test's fake
(or the real one) in sys.modules or sys.path, and must not leave their own behind."""
import os
import pathlib
import sys
from unittest import mock

from tt_shorts import social_copy


class IsolatedKaeasy:
    """Mixin: call self.isolate() in setUp and self.restore() in tearDown."""

    def isolate(self):
        self._saved_mods = {k: v for k, v in sys.modules.items() if k == "kaeasy" or k.startswith("kaeasy.")}
        self._saved_path = list(sys.path)
        for k in self._saved_mods:
            del sys.modules[k]
        sys.path[:] = [p for p in sys.path if not (pathlib.Path(p or ".") / "kaeasy").is_dir()]
        social_copy._KAEASY_CACHE.clear()
        self._env_patch = mock.patch.dict(os.environ)
        self._env_patch.start()
        os.environ.pop("KAEASY_DIR", None)

    def restore(self):
        for k in [k for k in sys.modules if k == "kaeasy" or k.startswith("kaeasy.")]:
            del sys.modules[k]
        sys.modules.update(self._saved_mods)
        sys.path[:] = self._saved_path
        social_copy._KAEASY_CACHE.clear()
        self._env_patch.stop()
