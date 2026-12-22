# Agent tools

Ten tools for keeping coding sessions small, coordinating jobs and reviewing unfinished work. Each command is a standalone Python script. No server, account or pip install.

| When you want to… | Run |
| --- | --- |
| [Find a Python definition](#find-a-python-definition) | `./agent-map --match parse < src/app.py` |
| [Check a prompt for repeated text](#check-a-prompt-for-repeated-text) | `./agent-budget --bytes 6000 < prompt.txt` |
| [Preview a queue of jobs](#preview-a-queue-of-jobs) | `./agent-batch checks.json` |
| [Send only the source lines you need](#send-only-the-source-lines-you-need) | `./agent-pack src/app.py:20-70` |
| [Shorten noisy logs](#shorten-noisy-logs) | `./agent-log --lines 12 -- make test` |
| [Check a Linux machine before starting a job](#check-a-linux-machine-before-starting-a-job) | `./agent-run --cpus 2 -- make -j2` |
| [Hand a task to another session](#hand-a-task-to-another-session) | `python3 agent-handoff` |
| [Find old worktrees and build output](#find-old-worktrees-and-build-output) | `python3 agent-clean` |
| [Find unfinished edits and local commits](#find-the-edit-you-nearly-missed) | `python3 git-leftovers` |
| [Measure local agent storage](#count-local-agent-files) | `python3 agent-du` |

For a short set of instructions you can adapt for a coding agent, see [the agent guide](AGENT-GUIDE.md).

## Get the scripts

Use Python 3.10+ and a recent Git with `git worktree list --porcelain -z` support. Tested on Linux. Clone the repository for the scripts and tests.

```sh
git clone https://github.com/dexedrne/agent-tools.git
cd agent-tools
```

Or [download all ten tools as a ZIP](https://github.com/dexedrne/agent-tools/archive/refs/heads/main.zip) and unzip it. The archive includes the agent guide and tests. Review the code before running it. Each command accepts `--version`. If your archive extractor drops executable permissions, run a script with `python3`, for example `python3 agent-budget < prompt.txt`.

## Find a Python definition

Try this from the tools directory. Suppose you want to see how `agent-run` recognizes a duplicate job.

```sh
./agent-map --match claim < agent-run
./agent-pack agent-run:45-53
```

The first command lists matching definitions with their inclusive line ranges. Use the range it returns for the second command. In this version the selected function takes 477 bytes including line numbers, compared with 4,208 bytes for the file.

Omit `--match` for an outline. Names can be sensitive. The parser uses the installed Python grammar and never runs the source. Use UTF-8 Python up to 1 MiB. Exit 1 means the outline was truncated at 100 matches or 64 KiB. Exit 2 means the input or arguments were invalid.

## Check a prompt for repeated text

```sh
./agent-budget --bytes 6000 < prompt.txt
```

The report counts bytes and lines without printing the prompt. It ranks the three biggest repeated nonblank lines by the bytes in their extra copies, excluding line endings. Look at the first occurrence of each before removing anything. Repetition can be intentional.

The token estimate divides UTF-8 bytes by four and rounds up. Actual counts depend on the model and text. Use the exact byte count for automation. Exit 1 means the prompt exceeded the requested budget. Exit 2 means invalid input, including more than 8 MiB or 100,000 lines.

## Send only the source lines you need

From the project directory, name the files or inclusive line ranges to include. The output groups repeated paths, merges overlapping lines and preserves source line numbers. It never walks the repository.

```sh
agent-pack --bytes 6000 src/app.py:20-70 src/app.py:65-90 tests/test_app.py:12
```

The default stdout budget is 12,000 UTF-8 bytes including labels. Model token counts vary. Exit 1 means the next complete line would exceed the budget. Use a smaller range. Exit 2 means invalid or unreadable input. A path ending in a colon and digits is interpreted as a line selection.

Use regular UTF-8 files up to 4 MiB each on a POSIX system. Absolute paths, parent traversal, symlinks, binary input with NUL bytes and some common private filenames such as `.env` are refused. This does not redact secrets in code, detect all private files or prevent hard links. Review output before sharing.

## Shorten noisy logs

```sh
agent-log --lines 12 < build.log
agent-log --lines 20 -- make test
agent-log --quiet-success -- python3 -B -m unittest -v
```

Reads a stream without saving a copy. It groups adjacent matching displayed lines, keeps the beginning, favors early error messages and fills the remaining space from the tail. Numbers refer to the original log. The default is 30 displayed groups plus a summary. Long lines are shortened to 400 characters and some terminal controls are removed. The summary is lossy. Keep the original log if you might need exact text or warnings.

Command mode combines stdout and stderr, waits for the command to finish and returns its exit code. Use it for noninteractive jobs. With `--quiet-success`, exit 0 prints one line even if warnings appeared. Input from a pipe cannot tell you the producer's exit status. Logs can contain secrets.

## Check a Linux machine before starting a job

```sh
agent-run
agent-run --min-ram 2048 --min-disk 4096 --cpus 2 -- make -j2
agent-log --quiet-success -- agent-run --cpus 2 -- python3 -B -m unittest -v
```

Without a command, print the current headroom. By default a job needs 1,024 MiB available RAM and 1,024 MiB free on the current filesystem. The RAM check uses Linux MemAvailable and remaining space under visible cgroup v2 memory limits. A job starts with at most two of its allowed logical CPUs and nice level 10 or lower priority. These settings affect only this process and its child.

Identical argument lists run from the same directory by the same user share a duplicate check within the Linux network namespace. Environment differences do not distinguish jobs. The check uses an inherited socket, so a process that closes extra descriptors can release it early. Background descendants can hold it longer. Use foreground jobs.

A refusal before launch exits 75 for low headroom or a duplicate, 1 for resource errors, 2 for bad options and 126 or 127 for a launch failure. A started command owns its exit code. Commands after `--` run directly with your permissions. Neither wrapper supplies a sandbox. Memory and disk are checked at launch only. They are not reserved or capped. Use your existing worker limits, thermal controls and concurrency rules.

## Preview a queue of jobs

Save this example as `checks.json` in the tools directory. Each row is a program followed by its arguments. Include only independent checks that are safe to run once.

```json
[
  ["./agent-pack", "--version"],
  ["./agent-run", "--version"],
  ["./agent-pack", "--version"]
]
```

```sh
./agent-batch checks.json
# After reviewing the actual file, run the two unique jobs on Linux.
./agent-run --cpus 2 -- ./agent-batch --run checks.json
```

The preview starts nothing and omits argument values. Read the file yourself before using `--run`. A plan can run arbitrary programs with your permissions. Use only trusted plans and a trusted working directory. Child output goes straight to the terminal and may contain secrets.

Plans accept 1 to 256 commands in up to 1 MiB of UTF-8 JSON. The default is one foreground command at a time. Commands receive no stdin and run directly without shell expansion. Use `--jobs 2` for independent work when the machine has room (maximum 4). Concurrent output can interleave. Once a failure is detected, running jobs finish and pending jobs are skipped. The command returns a failure status. There is no automatic retry.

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
