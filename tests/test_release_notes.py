# Copyright the oVirt Authors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.  See the
# GNU General Public License for more details.
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 675 Mass Ave, Cambridge, MA 02139, USA.

"""Unit tests for release-notes generation; no network access needed."""

import subprocess
import sys

import pytest

import github_api
from github_api import GithubAPI

LAST_RELEASE = "2026-01-01T00:00:00Z"


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, links=None):
        self.status_code = status_code
        self._json = json_data if json_data is not None else []
        self.links = links or {}

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(
                f"unexpected raise_for_status for HTTP {self.status_code}"
            )


def make_api():
    api = GithubAPI.__new__(GithubAPI)
    api.headers = {"Authorization": "token test"}
    api.last_release = LAST_RELEASE
    api._tag_cache = {}
    return api


def make_commit(name, github_author=None):
    author = None
    if github_author is not None:
        author = {"html_url": f"https://github.com/{github_author}"}
    return {
        "commit": {"author": {"name": name, "email": f"{name}@example.com"}},
        "author": author,
    }


@pytest.fixture(autouse=True)
def clean_author_cache(monkeypatch):
    monkeypatch.setattr(github_api, "contributer_cache", {})


def test_collect_contributors_skips_bots(monkeypatch):
    monkeypatch.setattr(
        github_api.requests,
        "get",
        lambda *a, **k: FakeResponse(
            json_data=[
                make_commit("dependabot[bot]", "dependabot"),
                make_commit("Github-Actions[bot]", "actions-bot"),
                make_commit("Jane Doe", "jane"),
            ]
        ),
    )
    api = make_api()
    contributors = api.collect_contributors("ovirt-engine", {})
    assert list(contributors) == ["[Jane Doe](https://github.com/jane)"]


def test_collect_contributors_dedups_project_list(monkeypatch):
    # The same author appears in three pages of one repo and in a second
    # repo; each contributor must map to a deduplicated set of repositories.
    pages = [
        FakeResponse(
            json_data=[make_commit("Jane Doe", "jane")],
            links={
                "next": {
                    "url": "https://api.github.com/repos/ovirt/a/commits?page=2"
                }
            },
        ),
        FakeResponse(
            json_data=[
                make_commit("Jane Doe", "jane"),
                make_commit("Jane Doe", "jane"),
            ]
        ),
        FakeResponse(json_data=[make_commit("Jane Doe", "jane")]),
    ]
    pages_iter = iter(pages)
    monkeypatch.setattr(
        github_api.requests,
        "get",
        lambda *a, **k: next(pages_iter),
    )
    api = make_api()
    contributors = api.collect_contributors("ovirt-engine", {})
    contributors = api.collect_contributors("vdsm", contributors)
    jane = contributors["[Jane Doe](https://github.com/jane)"]
    assert jane == {"ovirt-engine", "vdsm"}


def test_collect_contributors_409_empty_repository(monkeypatch):
    monkeypatch.setattr(
        github_api.requests,
        "get",
        lambda *a, **k: FakeResponse(status_code=409),
    )
    api = make_api()
    assert api.collect_contributors("some-empty-repo", {}) == {}


def test_collect_contributors_skips_missing_repository(monkeypatch):
    monkeypatch.setattr(
        github_api.requests,
        "get",
        lambda *a, **k: FakeResponse(status_code=404),
    )
    api = make_api()
    assert api.collect_contributors("deleted-repo", {}) == {}


def test_release_requires_release_type():
    result = subprocess.run(
        [
            sys.executable,
            "release_notes_github.py",
            "4.5.7",
            "--release",
            "1",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "--release requires --release-type" in result.stderr
