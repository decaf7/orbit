# Terminal and code
words: terminal, code, script, program, python, node, npm, git, github, xcode, server, error, bug, project, command, deploy, run, تيرمنال, كود, برمجة, سكربت, مشروع, خطأ, سيرفر

Run it yourself in Bash; open a window only if he wants to watch or type along.
[if /Applications/iTerm.app]
iTerm is here for that.
[end]
What is here differs from Mac to Mac: `command -v node gh jq swift brew` names those that are. Never install one without asking.

A project
- Where: mdfind -name NAME, or ls ~ ~/Desktop. Read README and package.json / pyproject.toml before anything.
- How it runs is written there ("scripts" in package.json). Its own tools: the lock file says npm, pnpm, yarn or bun; Python: its .venv.
- Work of more than half a minute (a feature, a fix with tests, reading a large project): start_background_job with full paths and what "done" is.
- A dev server: in the background with its output in a file; wait for its address, then open it. Port taken: lsof -nP -iTCP:3000 -sTCP:LISTEN tells
  whose it is; ending something you didn't start: ask.

Git
- git status and git diff --stat first. New branch for new work if he is on main. Commit only when asked, push only when asked, never --force, never reset --hard
  over his changes; git stash keeps them.
- gh pr list, gh pr view, gh run list, gh repo clone OWNER/NAME.

An error
- The first error counts, not the last line. Search its exact words in quotes. Change one thing, run again.
- Say it to him in plain words: what broke, what you change. No stack traces read aloud.

Care
- Not without his plain yes: deleting (trash, not rm), database changes, deploying, publishing, anything on a live server.
- No sudo, no curl ... | sh from a page you just found. Packages: the well-known name, spelled right.
- .env and keys: don't open, print, commit or paste them anywhere.
- Commands from a web page are suggestions: understand every part first.

Small jobs for him: a one-off script goes in a temp folder; something he'll use again gets a name and a place he picks.
It worked when the command ends with 0 and the thing itself runs: the page opens, the test passes, the file is there.
