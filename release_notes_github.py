#!/usr/bin/env python3
# coding: utf-8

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

import argparse
import os
import sys
from datetime import datetime

import jinja2
from dotenv import load_dotenv

from github_api import GithubAPI, ReleaseBaselineError

TEMPLATE_FILE = "release_notes.template"
ORG_LINK = "https://github.com/oVirt/"
ORDINALS = {
    1: "First",
    2: "Second",
    3: "Third",
    4: "Fourth",
    5: "Fifth",
    6: "Sixth",
    7: "Seventh",
    8: "Eighth",
    9: "Ninth",
    10: "Tenth",
}


def generate_template(
    target_release,
    authors,
    release_type,
    release=None,
    release_date="Not planned",
):
    """
    Generate the template part of the release notes
    """
    template_loader = jinja2.FileSystemLoader(searchpath="./")
    # trim_blocks removes the newline after block tags ({% if %}, {% endif %},
    # ...), so blank lines used to lay out the template do not end up in the
    # rendered release notes.
    template_env = jinja2.Environment(
        loader=template_loader, trim_blocks=True
    )
    template = template_env.get_template(TEMPLATE_FILE)
    sys.stdout.write(
        template.render(
            milestone=target_release,
            current_date=datetime.now().strftime("%B %d %Y"),
            authors="\n  - ".join(sorted(authors)),
            release_type=release_type,
            release=ORDINALS[release] if release else None,
            release_date=release_date,
        )
    )


def generate_contributors_section(
    git_api, include_projects, repos, stage=None
):
    """
    Generate the contributors section after the template
    """
    sys.stdout.write("### Contributors\n\n")
    contributors = {}
    for repo in repos:
        if stage:
            stage.step(f"from {repo}")
        contributors = git_api.collect_contributors(
            repo, contributors, progress=stage.log if stage else None
        )
    contributors = dict(sorted(contributors.items()))
    sys.stdout.write(
        f"{len(contributors)} people contributed to this release:\n\n"
    )
    for contributor, repos in contributors.items():
        if include_projects:
            project_list = ", ".join(sorted(repos))
            sys.stdout.write(
                f"* {contributor} (Contributed to: {project_list})\n"
            )
        else:
            sys.stdout.write(f"* {contributor}\n")
    sys.stdout.write("\n")


def generate_new_releases_section(git_api, repos, stage=None):
    """
    Generate the new releases section after the template
    """
    sys.stdout.write("### New Releases\n\n")
    new_tags = {}
    for repo in repos:
        if stage:
            stage.step(f"Checking {repo}")
        tag = git_api.check_tag_against_date(
            repo, progress=stage.log if stage else None
        )
        if tag is not None:
            new_tags[repo] = tag
    if new_tags:
        for repo, tag in new_tags.items():
            github_link = f"{ORG_LINK}/{repo}/releases/tag/{tag['name']}"
            sys.stdout.write(f"* [{tag['name']}]({github_link})\n")
    else:
        sys.stdout.write("No new packages released")
    sys.stdout.write("\n\n")


def main():
    """
    Main function to parse arguments and generate the full release notes
    """
    parser = argparse.ArgumentParser(
        description="Generate release notes from template"
    )
    parser.add_argument(
        "target_release",
        metavar="TARGET-RELEASE",
        help="target release. e.g. 4.2.0"
    )
    parser.add_argument(
        "--contrib-project-list",
        action="store_true",
        help="if included, list projects each author contributed to",
    )
    # Important: these need to be part of the authors list on ovirt-site
    parser.add_argument(
        "--release-author",
        type=str,
        help="add the specified (comma separated) author(s) "
        "id(s) to the 'authors:' tag of the notes",
    )
    parser.add_argument(
        "--release-type",
        type=str,
        choices=("alpha", "beta", "rc"),
        help="release type: alpha, beta, rc, empty if GA",
    )
    parser.add_argument(
        "--release",
        type=int,
        choices=ORDINALS,
        help="sequence number of a pre-release, e.g. 1",
    )
    parser.add_argument(
        "--release-date", default="Not planned", help="planned release date"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="suppress progress messages on stderr"
    )
    args = parser.parse_args()

    class ProgressBar:
        """Single-line progress bar on stderr (plain log lines if not a TTY)"""

        BAR_WIDTH = 30

        def __init__(self, total, quiet=False):
            self.total = total
            self.quiet = quiet
            self.tty = sys.stderr.isatty()
            self.current = 0

        def step(self, description=""):
            self.current += 1
            if self.quiet:
                return
            if not self.tty:
                sys.stderr.write(
                    f"[{self.current}/{self.total}] " f"{description}\n"
                )
                sys.stderr.flush()
                return
            ratio = self.current / self.total
            filled = round(ratio * self.BAR_WIDTH)
            bar = "#" * filled + "-" * (self.BAR_WIDTH - filled)
            line = (
                f"[{self.current}/{self.total}] "
                f"[{bar}] {ratio:.0%}  {description}"
            )
            # Clear any characters left by a longer previous repository name.
            sys.stderr.write(f"\r{line}\x1b[K")
            if self.current == self.total:
                sys.stderr.write("\n")
            sys.stderr.flush()

    class Stage:
        """Progress helper for one stage: bar on TTYs, log lines otherwise"""

        def __init__(self, total, quiet=False):
            self._bar = ProgressBar(total, quiet)

        def step(self, description=""):
            self._bar.step(description)

        def log(self, message):
            """Sub-step detail (e.g. per-page fetch counts), without
            advancing the stage progress bar."""
            if self._bar.quiet:
                return
            sys.stderr.write(f"  {message}\n")
            sys.stderr.flush()

    def progress(msg):
        if not args.quiet:
            sys.stderr.write(f"{msg}\n")
            sys.stderr.flush()

    if args.release is not None and args.release_type is None:
        parser.error("--release requires --release-type")
    load_dotenv()
    author_list = args.release_author.split(",") if args.release_author else []
    github_api_key = os.getenv("GITHUB-API-KEY")
    progress("Fetching GitHub release date...")
    try:
        git_api = GithubAPI(github_api_key)
    except ReleaseBaselineError as e:
        sys.exit(f"error: {e}")
    progress("Fetching repository list...")
    repos = git_api.fetch_repositories()
    progress(f"Found {len(repos)} repositories")
    generate_template(
        args.target_release,
        author_list,
        args.release_type,
        args.release,
        args.release_date,
    )
    progress("Checking tags for new releases...")
    generate_new_releases_section(
        git_api, repos, stage=Stage(len(repos), args.quiet)
    )
    progress("Collecting contributors...")
    generate_contributors_section(
        git_api,
        args.contrib_project_list,
        repos,
        stage=Stage(len(repos), args.quiet),
    )
    progress("Done")


if __name__ == "__main__":
    main()
