# Agent Tools

Ten small Python scripts for working with coding agents. They trim prompts and logs, stop the same job from running twice and find unfinished work before you delete a checkout. No server, account or pip install.

You need Python 3.10 or newer. The Git tools need Git 2.36 or newer and `agent-run` needs Linux.

```sh
git clone https://github.com/dexedrne/agent-tools.git
cd agent-tools
./agent-budget < README.md
```

That last line counts the bytes of this page and lists its repeated lines. You can also [download the ZIP](https://github.com/dexedrne/agent-tools/archive/refs/heads/main.zip). If it says "Permission denied" after unpacking, put `python3` in front of the script name.

Every tool has `--help`. Limits, exit codes and edge cases are in [docs/reference.md](docs/reference.md). [AGENT-GUIDE.md](AGENT-GUIDE.md) is a short text you can adapt for your agent's instructions.

## Check a prompt for repeated text

```sh
./agent-budget --bytes 6000 < README.md
```

Counts the bytes, estimates the tokens and ranks repeated lines without printing the text.

## Find a Python definition

```sh
./agent-map --match claim < agent-run
```

Prints the line range of each match, here `45-53 function claim`. It never runs the code.

## Send only the source lines you need

```sh
./agent-pack agent-run:45-53
```

Prints those lines with their numbers and stops at a byte limit. It does not remove secrets from code.

## Shorten noisy logs

```sh
./agent-log --lines 8 -- python3 -B -m unittest -v test_map
```

Keeps the start, the errors and the end of the output, and the command's exit code. It also reads a log from stdin.

## Preview a queue of jobs

```sh
echo '[["./agent-run", "--version"], ["./agent-map", "--version"]]' > checks.json
./agent-batch checks.json
./agent-batch --run checks.json
```

Shows how many jobs would run, then runs them one after another. Exact duplicates run once.

## Check a Linux machine before starting a job

```sh
./agent-run --cpus 2 -- python3 -B -m unittest test_map
```

Starts the job at low priority if there is enough memory and disk and the same job isn't running already. It checks once and doesn't wait. [heatguard](https://github.com/dexedrne/heatguard) waits for a cool CPU and a free slot, [agenttraffic](https://github.com/dexedrne/agenttraffic) keeps two sessions off the same files.

## Hand a task to another session

```sh
./agent-handoff ~/src/site --goal "Fix the menu" --next "Try it at 320px"
```

Prints the state of a checkout and your notes as Markdown. Use the path of your own project here and below.

## Find old worktrees and build output

```sh
./agent-clean ~/src/site --days 30
```

Lists old worktrees and build folders you could remove. It deletes nothing.

## Find the edit you nearly missed

```sh
./git-leftovers --stashes ~/src/site
```

Finds uncommitted edits, commits that no remote has and stashes, across all worktrees of a repository.

## Count local agent files

```sh
./agent-du
```

Shows how much disk space Codex and Claude Code use, without reading your chats.

## Tests and license

Tests: `python3 -B -m unittest -v`. MIT, see [LICENSE](LICENSE).
