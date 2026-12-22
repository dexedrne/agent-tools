# Agent tools

Four read-only tools for people working with coding agents. Each command is a standalone Python script. No server, account or pip install.

| When you want to… | Run |
| --- | --- |
| [Hand a task to another session](#hand-a-task-to-another-session) | `python3 agent-handoff` |
| [Find old worktrees and build output](#find-old-worktrees-and-build-output) | `python3 agent-clean` |
| [Find unfinished edits and local commits](#find-the-edit-you-nearly-missed) | `python3 git-leftovers` |
| [Measure local agent storage](#count-local-agent-files) | `python3 agent-du` |

## Get the scripts

Use Python 3.10+ and a recent Git with `git worktree list --porcelain -z` support. Tested on Linux. Clone the repository for the scripts and tests.

```sh
git clone https://github.com/dexedrne/agent-tools.git
cd agent-tools
```

Or download scripts from a [release](https://github.com/dexedrne/agent-tools/releases/latest). To verify a complete set, download the scripts and matching `SHA256SUMS` together and run `sha256sum -c SHA256SUMS`. Review the code before running it. Each command accepts `--version`.

## Hand a task to another session

Point the script at a checkout. Copy its Markdown into your next session or redirect it to a private file outside the project.

```sh
python3 agent-handoff ~/src/site \
  --goal "Fix the menu on narrow screens" \
  --checks "Unit tests passed. Phone still unchecked." \
  --blocker "Waiting for approval to publish" \
  --next "Try the menu at 320px"
```

The report includes the branch, HEAD, upstream differences when available, up to five commits outside local remote-tracking refs, and counts of staged, unstaged, untracked and conflicted paths. A path can have both staged and unstaged edits. Renames count as deletion and addition. All notes are optional. Checks are your own report and the command never runs them.

Add `--paths` for up to 40 changed paths with Git status codes. By default the report omits filenames, diffs, commit messages and remote URLs. It never opens chat logs. Review the branch name and your notes before sharing. Keep secrets out of command arguments and shell history.

## Find old worktrees and build output

```sh
python3 agent-clean ~/src/site
python3 agent-clean ~/src/site --days 30
```

This is a preview. There is no delete option. It checks registered worktrees and reports logical file sizes. Example output follows.

```text
Preview only. Review items at least 14 days old. Nothing is deleted.
REVIEW  '/src/site/dist'  ignored output, 8,192 bytes
KEEP    '/src/site'  primary or selected checkout
KEEP    '/src/draft'  HEAD outside local remote-tracking refs
REVIEW  '/src/finished'  worktree, 42,500 bytes
```

- A whole checkout must be a clean, linked worktree with no ignored files. The main and selected checkouts stay protected. Locked, detached, dirty and unpushed worktrees are kept. The scanner also skips checkouts with submodules, tracked symlinks or special index flags.
- Separately, it can list old ignored output at the checkout root, including in the primary checkout. It recognizes `build`, `dist`, `out`, `target`, `.next`, `.cache`, `.pytest_cache`, `__pycache__`, `tmp` and `temp` directories, plus `*.tmp` and `*.temp` files. It skips symlinks and nested Git checkouts.
- The age threshold applies to the contents too. The default is 14 days. `--days 0` removes the age delay for inspection. Age cannot prove a job is finished. Confirm ownership, active sessions, backups and rollback needs before removing anything yourself.

Both commands use local Git information without fetching. Remote-tracking refs can be stale. Use trusted checkouts because Git can run configured filters. Both commands exit 0 on success or 2 on an incomplete scan or invalid input. The cleanup report includes local paths, so keep it private.

## Find the edit you nearly missed

Run this from the folder containing the scripts. Point it at any checkout of your project.

```sh
python3 git-leftovers ~/src/my-project
```

Example with three checkouts

```text
QUIET   'main'  '/src/site'
REVIEW  'fix-nav'  '/src/nav'  tracked=1, untracked=2
REVIEW  'HEAD'  '/src/trial'  outside-remotes=1, detached HEAD
```

The last checkout has a commit that no local remote-tracking ref reaches. Even a clean working directory can hold work you want to keep. Inspect it before closing the session.

```sh
git -C /src/trial log --oneline HEAD --not --remotes
git -C /src/nav status --short
```

Add `--stashes` to check for forgotten stashes too.

```sh
python3 git-leftovers --stashes ~/src/my-project
```

Linked checkouts share one stash list, so the count appears once, after the checkouts. Stash messages and contents are never shown.

```text
QUIET   'main'  '/src/site'
REVIEW  stashes=2
```

List them with `git -C /src/site stash list`. If the stash ref still exists but its log has expired, the scan exits 2. Inspect the remaining commit with `git -C /src/site show refs/stash`.

* `tracked` counts changed tracked paths including staged edits and conflicts. Renames count as a deletion and an addition. `untracked` counts files Git reports outside the index. Registered nested worktrees get their own rows and are counted only once.
* `outside-remotes` compares each HEAD with **all local remote-tracking refs**. The script issues no fetch. Stale refs can mislead in either direction. With no remote refs the entire reachable history counts.
* Exit 0 means no findings. Exit 1 means review, including locked checkouts, detached HEADs, branches without a first commit and, with `--stashes`, any stash. Exit 2 means the scan was incomplete.

Use trusted, full repositories. Git can run configured filters. The report covers registered checkouts. Review the files yourself before removing a checkout. It skips bare entries, counts stashes only with `--stashes` and does not search ignored files, other clones or branches without a checkout. Git can omit edits marked assume-unchanged or skip-worktree. Check submodule commits from their own checkout. Keep reports private if branch names or local paths are sensitive.

## Count local agent files

```sh
python3 agent-du
```

Example with fictional sizes

```text
       Size  Older than 30d     Files  Category
    4.0 GiB         1.0 GiB       150  Codex / sessions
    1.0 GiB           0.0 B        32  Claude Code / projects
Total logical size 5.0 GiB
```

The scan uses `~/.codex` and `~/.claude`. Override them with `CODEX_HOME` and `CLAUDE_CONFIG_DIR`. It groups top-level SQLite files and their sidecars under databases and uses fixed labels for everything else. No project names, file paths or chat text appear in the report.

Sizes are totals of regular file lengths. Hard links count once per path, sparse files can inflate the total and symlinks inside the data directories are skipped. A data directory itself can be a symlink to another drive. A missing directory is skipped and a broken root link reports an error. If the two data directories are the same or one is inside the other, even through a symlinked root, the scan exits 2 before counting. Age is measured by last modification. Old files may still hold active sessions or original work. Nothing is compressed or removed.

Exit 0 means the scan finished, 1 means no files were found, and 2 means an error or incomplete scan.

## Test locally

```sh
python3 -B -m unittest -v
```

Tests use a disposable Git repository and synthetic agent directories.
