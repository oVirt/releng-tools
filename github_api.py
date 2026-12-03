# Copyright the oVirt Authors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 675 Mass Ave, Cambridge, MA 02139, USA.

import requests
import sys

GITHUB_API_URL = "https://api.github.com"
ORG_NAME = "ovirt"
HEADERS = {}
BOTS = ["Dependabot[Bot]", "Github-Actions[Bot]"]
REPO_LINK = f"{GITHUB_API_URL}/repos/{ORG_NAME}"
contributer_cache = {}


class ReleaseBaselineError(RuntimeError):
    """The release-history baseline could not be determined."""


class GithubAPI:
    """
    Class containing interactions with the github api
    """

    def __init__(self, github_api_key):
        self.headers = {"Authorization": f"token {github_api_key}"}
        self.last_release = self.get_latest_release_date("ovirt-engine")

    def _notify(self, progress, message):
        if progress is None:
            return
        sys.stderr.write(message)
        sys.stderr.flush()

    def _get_all_pages(self, url, params=None, progress=None):
        """Fetch every page of a GitHub API endpoint."""
        items = []
        page = 0
        while url:
            page += 1
            response = requests.get(
                url, headers=self.headers, params=params, timeout=60
            )
            response.raise_for_status()
            data = response.json()
            if isinstance(data, dict):
                data = data.get("items", [])
            items.extend(data)
            self._notify(
                progress,
                f"\r  fetched {len(items)} results ({page} page(s))   ",
            )
            url = response.links.get("next", {}).get("url")
            params = None  # The next-page URL already contains its parameters.
        return items

    def collect_contributors(self, repo, contributors, progress=None):
        """
        Collect contributions from a specific repo since the last release date
        """
        url = f"{REPO_LINK}/{repo}/commits"
        params = {"per_page": 100, "since": self.last_release}
        # Empty and missing repositories do not add contributors.
        response = requests.get(
            url, headers=self.headers, params=params, timeout=60
        )
        if response.status_code == 409:
            return contributors
        response.raise_for_status()
        data = response.json()
        self._notify(
            progress, f"\r  {repo}: fetched {len(data)} commits (page 1)"
        )
        page = 1
        while True:
            for commit in data:
                if str(commit["commit"]["author"]["name"]).title() in BOTS:
                    continue
                author = self.get_author(commit)
                contributors.setdefault(author, set()).add(repo)
            url = response.links.get("next", {}).get("url")
            if not url:
                break
            page += 1
            response = requests.get(url, headers=self.headers, timeout=60)
            response.raise_for_status()
            data = response.json()
            self._notify(
                progress,
                f"\r  {repo}: fetched {len(data)} commits (page {page})   ",
            )
        return contributors

    def fetch_repositories(self):
        """
        Fetch all non archived repositories in the ovirt organization
        """
        url = f"{GITHUB_API_URL}/search/repositories"
        params = {"per_page": 100, "q": f"org:{ORG_NAME} archived:false"}
        data = self._get_all_pages(url, params)
        return [repo["name"] for repo in data]

    @staticmethod
    def get_author(commit):
        """
        Get the author of a commit
        If the commit is made by an existing github user, link to their profile
        If not, link to their email
        """
        author_name = str(commit["commit"]["author"]["name"]).title()
        if commit["author"] is not None:
            # cache name linked to github account, reduces duplicates in list
            github_url = commit["author"]["html_url"]
            if contributer_cache.get(github_url, None) is not None:
                github_account = commit["author"]["html_url"]
                contributor_name = contributer_cache[github_account]
                return f"[{contributor_name}]({commit['author']['html_url']})"
            else:
                contributer_cache[commit["author"]["html_url"]] = author_name
            return f"[{author_name}]({commit['author']['html_url']})"
        else:
            return f"[{author_name}]({commit['commit']['author']['email']})"

    def collect_latest_tag(self, repo):
        """
        Collect tags from repo and returns latest release tag
        """
        url = f"{REPO_LINK}/{repo}/tags"
        data = self._get_all_pages(url, {"per_page": 100})
        for tag in data:
            if str(tag["name"]).startswith(repo):
                return tag
        return None

    def check_tag_against_date(self, repo):
        """
        Collect the latest tag and see if it is after the last engine release
        """
        latest_tag = self.collect_latest_tag(repo)
        if latest_tag is None:
            return None
        commit_url = latest_tag["commit"]["url"]
        response = requests.get(commit_url, headers=self.headers, timeout=60)
        if response.status_code != 200:
            print(
                f"Failed to fetch latest tag commit for {repo}: "
                f"HTTP {response.status_code}",
                file=sys.stderr,
            )
            return None
        data = response.json()
        commit_date = data["commit"]["committer"]["date"]
        if commit_date > self.last_release:
            return latest_tag
        return None

    def get_latest_release_date(self, repo):
        """
        Get the latest release date based on github tags
        """
        tag = self.collect_latest_tag(repo)
        if tag is None:

            raise ReleaseBaselineError(
                f"Could not determine release baseline for {repo}"
            )
        url_commit = tag["commit"]["url"]
        response = requests.get(url_commit, headers=self.headers, timeout=60)
        if response.status_code != 200:
            raise ReleaseBaselineError(
                f"Failed to fetch latest release date for {repo}"
            )
        data = response.json()
        commit_date = data["commit"]["committer"]["date"]
        return commit_date
