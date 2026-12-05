"""Discovery does not offer files from tool caches.

pytest writes `.pytest_cache/README.md` into every repository it runs in.
`.pytest_cache` was missing from the excluded directories, so a live
release-check of atlas-one that searched for "README*" found the cache's
README first and read it as the repository's documentation.
"""
from __future__ import annotations

import pytest

from mq_agent.tools.repo_tools import find_files, list_files


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / "README.md").write_text("# project\n")
    cache = tmp_path / ".pytest_cache"
    cache.mkdir()
    (cache / "README.md").write_text("# pytest cache directory #\n")
    return tmp_path


def test_find_files_skips_the_pytest_cache(repo) -> None:
    assert find_files(str(repo), "README*").splitlines() == [str(repo / "README.md")]


def test_list_files_skips_the_pytest_cache(repo) -> None:
    assert ".pytest_cache" not in list_files(str(repo), "*")
