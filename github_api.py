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
ORG_LINK = f"{GITHUB_API_URL}/orgs/{ORG_NAME}"
HEADERS = {}
BOTS = ["Dependabot[Bot]", "Github-Actions[Bot]"]
REPO_LINK = f"{GITHUB_API_URL}/repos/{ORG_NAME}"
MAX_BASELINE_TAG_PAGES = 3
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
        self._tag_cache = {}

    def _notify(self, progress, message):
        if progress is None:
            return
        progress(message)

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
            url = response.links.get("next", {}).get("url")
            params = None  # The next-page URL already contains its parameters.
        return items

    def collect_contributors(self, repo, contributors, progress=None):
        """
        Collect contributions from a specific repo since the last release date
        """
        url = f"{REPO_LINK}/{repo}/commits"
        params = {"per_page": 100, "since": self.last_release}
        page = 0
        while url:
            response = requests.get(
                url, headers=self.headers, params=params, timeout=60
            )
            if response.status_code == 409:
                # GitHub returns 409 for repositories without commits.
                return contributors
            if response.status_code in (403, 404, 410, 423):
                # Unusable repositories (deleted, renamed, empty, locked)
                # do not add contributors; skip them and keep the run going.
                print(
                    f"Skipping contributors for {repo}: "
                    f"HTTP {response.status_code}",
                    file=sys.stderr,
                )
                return contributors
            response.raise_for_status()
            data = response.json()
            page += 1
            for commit in data:
                if str(commit["commit"]["author"]["name"]).title() in BOTS:
                    continue
                author = self.get_author(commit)
                contributors.setdefault(author, set()).add(repo)
            url = response.links.get("next", {}).get("url")
            params = None  # The next-page URL already contains its parameters.
        return contributors

    def fetch_repositories(self):
        """
        Fetch all non archived repositories in the ovirt organization
        """
        # The search endpoint does not paginate via the 'Link' header, so use
        # /orgs/{org}/repos, which works with _get_all_pages.
        url = f"{ORG_LINK}/repos"
        params = {"per_page": 100}
        data = self._get_all_pages(url, params)
        return sorted(
            repo["name"] for repo in data if not repo.get("archived", False)
        )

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

    def _get_commit_date(self, repo, tag):
        """
        Return the commit date of a tag, or None if it cannot be fetched.
        """
        response = requests.get(
            tag["commit"]["url"], headers=self.headers, timeout=60
        )
        if response.status_code == 200:
            return response.json()["commit"]["committer"]["date"]
        if response.status_code in (403, 404, 410, 409):
            print(
                f"Failed to fetch commit date of tag {tag['name']} "
                f"in {repo}: HTTP {response.status_code}",
                file=sys.stderr,
            )
            return None
        response.raise_for_status()

    def collect_latest_tag(self, repo, progress=None, max_pages=0):
        """
        Collect tags from repo and return the latest release tag, checking
        each page as it arrives instead of fetching every tag first.
        """
        url = f"{REPO_LINK}/{repo}/tags"
        params = {"per_page": 100}
        page = 0
        while url and (not max_pages or page < max_pages):
            response = requests.get(
                url, headers=self.headers, params=params, timeout=60
            )
            response.raise_for_status()
            page += 1
            for tag in response.json():
                if str(tag["name"]).startswith(repo):
                    return tag
            url = response.links.get("next", {}).get("url")
            params = None  # The next-page URL already contains its parameters.
        return None

    def check_tag_against_date(self, repo, progress=None):
        """
        Collect the latest tag and see if it is after the last engine release
        """
        if repo in self._tag_cache:
            latest_tag = self._tag_cache[repo]
        else:
            latest_tag = self.collect_latest_tag(repo, progress)
            self._tag_cache[repo] = latest_tag
        if latest_tag is None:
            return None
        commit_date = self._get_commit_date(repo, latest_tag)
        if commit_date is None or commit_date <= self.last_release:
            return None
        return latest_tag

    def get_latest_release_date(self, repo):
        """
        Get the latest release date based on github tags
        """
        tag = self.collect_latest_tag(repo, max_pages=MAX_BASELINE_TAG_PAGES)
        if tag is None:
            raise ReleaseBaselineError(
                f"Could not determine release baseline for {repo}: "
                f"no '{repo}*' tag found in the first "
                f"{MAX_BASELINE_TAG_PAGES} pages of tags"
            )
        commit_date = self._get_commit_date(repo, tag)
        if commit_date is None:
            raise ReleaseBaselineError(
                f"Could not fetch the commit date of the latest "
                f"release tag of {repo}"
            )
        return commit_date
