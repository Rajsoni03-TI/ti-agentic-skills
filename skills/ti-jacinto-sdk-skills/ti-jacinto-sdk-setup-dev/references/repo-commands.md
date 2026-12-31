# The repo tool in a Jacinto dev workarea

`repo` (a wrapper around git for many repositories) reads a manifest, an XML file that lists the
repositories, where each goes and which revision to take. `.repo/manifest.xml` includes the manifest file the
workarea was initialised with. The workarea's own state is in `.repo/`; do not edit it by hand.

## Read-only: run without asking

| Command | What it shows |
|---|---|
| `repo info` | Manifest branch, manifest name and the current branch of each project |
| `repo list` | Every project, with its path |
| `repo status` | Which projects have uncommitted changes, like `git status` in each |
| `repo manifest -r` | The manifest with every revision resolved to a commit; prints to stdout |
| `repo diff` | Uncommitted changes in every project (can be very long) |
| `git -C <project> log`, `status`, `diff` | One repository |

`scripts/workarea-info.py` gives the manifest, revision and a list of repositories with local changes without
calling `repo`.

## Changes the tree: show the command, say what changes, wait for a yes

| Command | What changes |
|---|---|
| `repo sync` | Fetches from the network and updates every project to the manifest revision. Local commits on a topic branch are rebased, and a project with uncommitted changes can make its update fail. Use `-n` first to fetch only, and `-l` to update from what was already fetched |
| `repo init -u <url> -b <branch> -m <file>` | Creates `.repo/` or points an existing workarea at another manifest. Needs a URL, branch and manifest file from the user |
| `repo start <branch> --all` or `<project>` | Creates a topic branch in the projects |
| `repo checkout`, `repo rebase`, `repo upload`, `repo prune`, `repo abandon` | Move, rewrite or delete branches |
| `repo forall -c '<command>'` | Runs the command in every project; as dangerous as the command |
| `make sdk_clean` and `make sdk_scrub` in `sdk_builder/` | Delete build output; ask for the exact command |

## Never run

- `repo forall -c 'git clean -fdx'`, `git reset --hard` or `git checkout .` in any project: they erase local work
  in every repository at once.
- `repo sync -d` or `--force-sync` on a workarea with local changes unless the user names it and has seen the
  list of changed repositories.
- `rm -rf .repo`, or deleting a project folder, to "fix" a sync.
- `setup.sh`, `setup_psdk_rtos.sh` or the CICD artifact steps as a way to prepare a dev workarea.

## Reading the manifest

`.repo/manifest.xml` has `<include name="...xml"/>`. The named file is in `.repo/manifests/`, and it can include
more files (for example one per OS or per component group). `<project path="..." name="..." revision="..."/>`
entries say where each repository is checked out and which branch or tag it follows. Remote URLs are in the
`<remote>` elements; do not paste them into a public place.
