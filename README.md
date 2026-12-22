# Agent tools

Two small, read-only tools for the morning after a long coding session.

* **Where did the work go?** [`git-leftovers`](git-leftovers) checks every linked checkout of a repository, including detached worktrees.
* **Where did the disk space go?** [`agent-du`](agent-du) counts files in the Codex and Claude Code data directories without opening conversations.

Both commands work independently. Each is one Python script. No daemon, API key, or pip install. Tested on Linux. Use Python 3.10+ and a recent Git with `git worktree list --porcelain -z` support.

## Get the scripts

[Download both scripts and SHA256SUMS](https://github.com/dexedrne/agent-tools/releases/latest) into one folder. Review the scripts and verify the downloads with `sha256sum -c SHA256SUMS`. Or clone the repository to get the tests too.

```sh
git clone https://github.com/dexedrne/agent-tools.git
cd agent-tools
```

Check which versions you have without scanning any folders.

```sh
python3 git-leftovers --version
python3 agent-du --version
```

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
