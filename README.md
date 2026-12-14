# oVirt Release Engineering Tools

Welcome to the oVirt Release Engineering Tools source repository.

This repository is hosted on [GitHub:releng-tools](https://github.com/oVirt/releng-tools).

## Installation

To use these tools, you'll need to install the required Python dependencies:

```bash
#optionally create and activate a venv
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Dependencies

- `looseversion`: A drop-in replacement for
  `distutils.version.LooseVersion`.
- `python-dotenv`: Loads the GitHub API token from a local `.env` file.
- `Jinja2`: Renders the release-notes template.
- `requests`: Sends requests to the GitHub API.

## Generating release notes from GitHub

`release_notes_github.py` generates release notes from public repositories in
the oVirt GitHub organization. It uses the latest `ovirt-engine` release tag to
determine the starting date for commits and tags included in the notes.

### GitHub API token

Create a GitHub personal access token with read-only access to public
repositories. For a fine-grained token, select **Public Repositories
(read-only)**; no additional account or repository permissions are required.
For a classic token, no scopes are required.

Store the token in a `.env` file in the repository root:

```dotenv
GITHUB-API-KEY=your_token_here
```

The `.env` file is ignored by Git. Do not commit it or share the token.
Authentication is used to access the public API with higher rate limits; the
script does not modify repositories.

### Generate the notes

Run the script from the repository root and redirect its standard output to a
Markdown file. For example:

```bash
./release_notes_github.py 4.5.7 --contrib-project-list > notes.md
```

The target release is used as the release version in the generated notes.
`--contrib-project-list` lists each contributor's repositories once, in
alphabetical order. Without this option, only contributor names are listed.

Optional arguments:

- `--release-author AUTHOR[,AUTHOR...]`: Add release-notes author IDs to the
  template.
- `--release-type TYPE`: Specify the prerelease type: `alpha`, `beta`, or `rc`.
  Omit it for a general availability release.
- `--release NUMBER`: Set the prerelease sequence number, from 1 through 10.
  For example, `--release-type rc --release 2` produces "Second Release
  Candidate". This option requires `--release-type`.
- `--help`: Show all command-line options.

For example, to generate notes for the first release candidate:

```bash
./release_notes_github.py 4.5.7 \
    --release-type rc \
    --release 1 \
    --contrib-project-list > notes.md
```

The script requires network access to GitHub. It writes the generated Markdown
to standard output, while API or processing errors are reported in the
terminal.

### Running the tests

The unit tests in `tests/` need no network access:

```bash
python -m pytest tests/
```

## How to contribute

All contributions are welcome - patches, bug reports, and documentation issues.

### Submitting patches

Please submit patches to [GitHub:releng-tools](https://github.com/oVirt/releng-tools). If you are not familiar with the process, you can read about [collaborating with pull requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests) on the GitHub website.

### Found a bug or documentation issue?

To submit a bug or suggest an enhancement for oVirt Release Engineering Tools please use [issues](https://github.com/oVirt/releng-tools/issues).
If you find a documentation issue on the oVirt website, please navigate to the page footer and click "Report an issue on GitHub".

## Still need help?

If you have any other questions or suggestions, you can join and contact us on the [oVirt Users forum / mailing list](https://lists.ovirt.org/admin/lists/users.ovirt.org/).
