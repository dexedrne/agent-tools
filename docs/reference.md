# Agent tools reference

Limits, exit codes and edge cases for each tool. The [README](../README.md) shows how to start.

[agent-budget](#agent-budget) · [agent-map](#agent-map) · [agent-pack](#agent-pack) · [agent-log](#agent-log) · [agent-batch](#agent-batch) · [agent-run](#agent-run) · [agent-handoff](#agent-handoff) · [agent-clean](#agent-clean) · [git-leftovers](#git-leftovers) · [agent-du](#agent-du)

The Git tools need Git 2.36 or newer, because they read `git worktree list --porcelain -z`. They use local information only and never fetch, so remote-tracking refs can be stale. Point them at checkouts you trust: Git can run filters that a repository configures.

## agent-budget

```sh
./agent-budget --bytes 6000 < prompt.txt
```

The report counts bytes and lines without printing the prompt. It ranks the three biggest repeated nonblank lines by the bytes in their extra copies, excluding line endings. Look at the first occurrence of each before removing anything. Repetition can be intentional.

The token estimate divides UTF-8 bytes by four and rounds up. Actual counts depend on the model and text. Use the exact byte count for automation.

Exit 1 means the prompt exceeded the requested budget. Exit 2 means invalid input, including more than 8 MiB or 100,000 lines.

## agent-map

```sh
./agent-map --match claim < agent-run
./agent-pack agent-run:45-53
```

The first command lists matching definitions with their inclusive line ranges. Use the range it returns for the second command. In this version the selected function takes 477 bytes including line numbers, compared with 4,208 bytes for the file.

Omit `--match` for an outline. Names can be sensitive. The parser uses the installed Python grammar and never runs the source. It takes UTF-8 Python up to 1 MiB.

Exit 1 means the outline was truncated at 100 matches or 64 KiB. Exit 2 means the input or arguments were invalid.

## agent-pack

```sh
./agent-pack --bytes 6000 src/app.py:20-70 src/app.py:65-90 tests/test_app.py:12
```

Run it from the project directory and name the files or inclusive line ranges to include. The output groups repeated paths, merges overlapping lines and preserves source line numbers. It never walks the repository. A path ending in a colon and digits is interpreted as a line selection.

The default stdout budget is 12,000 UTF-8 bytes including labels. Exit 1 means the next complete line would exceed the budget: use a smaller range. Exit 2 means invalid or unreadable input.

It takes regular UTF-8 files up to 4 MiB each on a POSIX system. Absolute paths, parent traversal, symlinks, binary input with NUL bytes and some common private filenames such as `.env` are refused. This does not redact secrets in code, detect all private files or prevent hard links. Review the output before sharing it.

## agent-log

```sh
./agent-log --lines 12 < build.log
./agent-log --lines 20 -- make test
./agent-log --quiet-success -- python3 -B -m unittest -v
```

It reads a stream without saving a copy, groups adjacent matching lines, keeps the beginning, favors early error messages and fills the remaining space from the tail. Numbers refer to the original log. The default is 30 displayed groups plus a summary. Long lines are shortened to 400 characters and some terminal controls are removed. The summary is lossy: keep the original log if you might need exact text or warnings. Logs can contain secrets.

With a command it combines stdout and stderr, waits for the command to finish and returns its exit code. Use it for noninteractive jobs. With `--quiet-success`, exit 0 prints one line even if warnings appeared. Input from a pipe cannot tell you the producer's exit status.

## agent-batch

Save this as `checks.json` in the tools directory. Each row is a program followed by its arguments.

```json
[
  ["./agent-pack", "--version"],
  ["./agent-run", "--version"],
  ["./agent-pack", "--version"]
]
```

```sh
./agent-batch checks.json                               # preview
./agent-run --cpus 2 -- ./agent-batch --run checks.json # run the two unique jobs
```

The preview starts nothing and leaves out argument values. Read the file yourself before using `--run`: a plan can run any program with your permissions. Use only trusted plans, a trusted working directory and independent checks that are safe to run once. Child output goes straight to the terminal and may contain secrets.

Plans take 1 to 256 commands in up to 1 MiB of UTF-8 JSON. The default is one foreground command at a time. Commands receive no stdin and run directly without shell expansion. Use `--jobs 2` for independent work when the machine has room (maximum 4). Concurrent output can interleave.

Once a failure is detected, running jobs finish and pending jobs are skipped. The command returns a failure status. There is no automatic retry.

## agent-run

```sh
./agent-run
./agent-run --min-ram 2048 --min-disk 4096 --cpus 2 -- make -j2
./agent-log --quiet-success -- ./agent-run --cpus 2 -- python3 -B -m unittest -v
```

Without a command it prints the current headroom. By default a job needs 1,024 MiB available RAM and 1,024 MiB free on the current filesystem. The RAM check uses Linux MemAvailable and the remaining space under visible cgroup v2 memory limits. A job starts with at most two of its allowed logical CPUs and nice level 10 or lower priority. These settings affect only this process and its child.

Identical argument lists run from the same directory by the same user share a duplicate check within the Linux network namespace. Environment differences do not distinguish jobs. The check uses an inherited socket, so a process that closes extra descriptors can release it early. Background descendants can hold it longer. Use foreground jobs.

A refusal before launch exits 75 for low headroom or a duplicate, 1 for resource errors, 2 for bad options and 126 or 127 for a launch failure. A started command owns its exit code. Commands after `--` run directly with your permissions, without a sandbox. Memory and disk are checked at launch only. They are not reserved or capped.

## agent-handoff

```sh
./agent-handoff ~/src/site \
  --goal "Fix the menu on narrow screens" \
  --checks "Unit tests passed. Phone still unchecked." \
  --blocker "Waiting for approval to publish" \
  --next "Try the menu at 320px"
```

Copy its Markdown into your next session or redirect it to a private file outside the project. The report includes the branch, HEAD, upstream differences when available, up to five commits outside local remote-tracking refs, and counts of staged, unstaged, untracked and conflicted paths. A path can have both staged and unstaged edits. Renames count as deletion and addition. All notes are optional. Checks are your own report and the command never runs them.

Add `--paths` for up to 40 changed paths with Git status codes. By default the report omits filenames, diffs, commit messages and remote URLs. It never opens chat logs. Review the branch name and your notes before sharing. Keep secrets out of command arguments and shell history.

Exit 0 is success, 2 an incomplete scan or invalid input.

## agent-clean

```sh
./agent-clean ~/src/site --days 30
```

This is a preview. There is no delete option. It checks registered worktrees and reports logical file sizes.

```text
Preview only. Review items at least 30 days old. Nothing is deleted.
REVIEW  '/src/site/dist'  ignored output, 8,192 bytes
KEEP    '/src/site'  primary or selected checkout
KEEP    '/src/draft'  HEAD outside local remote-tracking refs
REVIEW  '/src/finished'  worktree, 42,500 bytes
```

- A whole checkout must be a clean, linked worktree with no ignored files. The main and selected checkouts stay protected. Locked, detached, dirty and unpushed worktrees are kept. The scanner also skips checkouts with submodules, tracked symlinks or special index flags.
- Separately, it can list old ignored output at the checkout root, including in the primary checkout. It recognizes `build`, `dist`, `out`, `target`, `.next`, `.cache`, `.pytest_cache`, `__pycache__`, `tmp` and `temp` directories, plus `*.tmp` and `*.temp` files. It skips symlinks and nested Git checkouts.
- The age threshold applies to the contents too. The default is 14 days. `--days 0` removes the age delay for inspection. Age cannot prove a job is finished. Confirm ownership, active sessions, backups and rollback needs before removing anything yourself.

Exit 0 is success, 2 an incomplete scan or invalid input. The report includes local paths, so keep it private.

## git-leftovers

```sh
./git-leftovers ~/src/site
```

An example with three checkouts:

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

Add `--stashes` to check for forgotten stashes too. Linked checkouts share one stash list, so the count appears once, after the checkouts. Stash messages and contents are never shown. List them with `git -C /src/site stash list`. If the stash ref still exists but its log has expired, the scan exits 2. Inspect the remaining commit with `git -C /src/site show refs/stash`.

- `tracked` counts changed tracked paths including staged edits and conflicts. Renames count as a deletion and an addition. `untracked` counts files Git reports outside the index. Registered nested worktrees get their own rows and are counted only once.
- `outside-remotes` compares each HEAD with **all local remote-tracking refs**. Stale refs can mislead in either direction. With no remote refs the entire reachable history counts.
- Exit 0 means no findings. Exit 1 means review, including locked checkouts, detached HEADs, branches without a first commit and, with `--stashes`, any stash. Exit 2 means the scan was incomplete.

Use full repositories. The report covers registered checkouts. Review the files yourself before removing a checkout. It skips bare entries, counts stashes only with `--stashes` and does not search ignored files, other clones or branches without a checkout. Git can omit edits marked assume-unchanged or skip-worktree. Check submodule commits from their own checkout. Keep reports private if branch names or local paths are sensitive.

## agent-du

```sh
./agent-du
```

An example with fictional sizes:

```text
       Size  Older than 30d     Files  Category
    4.0 GiB         1.0 GiB       150  Codex / sessions
    1.0 GiB           0.0 B        32  Claude Code / projects
Total logical size 5.0 GiB
```

The scan uses `~/.codex` and `~/.claude`. Override them with `CODEX_HOME` and `CLAUDE_CONFIG_DIR`. It groups top-level SQLite files and their sidecars under databases and uses fixed labels for everything else. No project names, file paths or chat text appear in the report.

Sizes are totals of regular file lengths. Hard links count once per path, sparse files can inflate the total and symlinks inside the data directories are skipped. A data directory itself can be a symlink to another drive. A missing directory is skipped and a broken root link reports an error. If the two data directories are the same or one is inside the other, even through a symlinked root, the scan exits 2 before counting. Age is measured by last modification. Old files may still hold active sessions or original work. Nothing is compressed or removed.

Exit 0 means the scan finished, 1 means no files were found, and 2 means an error or incomplete scan.

## Tests

```sh
python3 -B -m unittest -v
```

They use a disposable Git repository and synthetic agent directories.
