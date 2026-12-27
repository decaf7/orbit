"""Which shell commands wait for the user's yes, and the window that asks for it.

A command is judged by the words in it, wherever they stand: behind a path, a pipe or quotes they still count. Asking too little can
cost a file, so every doubt is settled by asking. No answer is a no.
"""
from __future__ import annotations

import base64
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

GROUPS = {
    "removes or moves files": "rm rmdir mv trash delete unlink truncate shred",
    "changes who may do what": "sudo chmod chown csrutil security",
    "writes to a disk directly": "dd mkfs diskutil",
    "ends programs or the session": "kill killall pkill launchctl shutdown reboot halt",
    "runs by itself later": "crontab",
    "reaches somebody else": "send ssh scp sftp",
}
TOGETHER = {"git": {"push", "reset"}, "defaults": {"delete"}}        # harmless programs with a few verbs that are not
DOWNLOADERS, SHELLS = {"curl", "wget"}, {"sh", "bash", "zsh"}
SCRIPTS = {"python", "python3", "perl", "ruby", "node"}
RUNNERS = SHELLS | SCRIPTS | {"eval", "source", "osascript"}
ERASERS = {"rmtree", "unlink", "remove", "rmdir", "removedirs", "rmSync", "unlinkSync", "rm_rf"}      # inside a one-line script
READS_IT = re.compile(r"node\s+-e\s+(?!.*(?:\b(?:require|import|exec|eval|Function|constructor|fetch|globalThis|global|module|child_process|fs|binding|dlopen|write\w*|vm|setTimeout|setInterval|https?|http2|net|dns|os|tls|dgram|cluster|repl|inspector|worker_threads|Worker|WebSocket|EventSource|XMLHttpRequest|navigator|WebAssembly|eval\w*)\b|\bprocess\b(?!\.stdin\b)))|python3?\s+-m\s+json\.tool\b|python3?\s+-c\s+(?!.*\b(?:exec|eval|compile|os|subprocess|system|popen|open|write\w*|__\w+__|importlib|socket|urllib|requests|pty|ctypes|shutil|pathlib|pickle|marshal|runpy|code|getattr|globals|locals|vars|modules|builtins)\b)", re.S)
UPLOADS = re.compile(r"\bcurl\b.*(?:\s-[A-Za-z]*[dFT]\b|--data|--form|--upload-file|--json)|\bwget\b.*--(?:post|body)", re.S)
# A file's content put into an address or a pipe: no upload option is used, and it leaves this Mac all the same.
READS = r"(?:cat|base64|head|tail|less|xxd|od|grep|sed|awk|cut|tr|jq|pbpaste|env|printenv|sqlite3|plutil|mdfind|ls|find)\b|<"
CALLS = r"(?:^|[|;&(\n]\s*|\b(?:do|then|time)\s+)(?:(?:curl|wget|nslookup|dig|host|ping)\b|open\b[^|;&\n]*https?:)"
CARRIES = re.compile(rf"{CALLS}[^|;&\n]*(?:\$\(|`)[^)`]*(?:{READS})|=[\"']?(?:\$\(|`)[^)`]*(?:{READS}).*(?:{CALLS})[^|;&\n]*\$|\|\s*(?:nc|ncat|telnet)\b|\bnc\b.*<|\bxargs\b.*-I.*\b(?:curl|wget)\b", re.S)
KEYS = re.compile(r"\.ssh\b|\.aws\b|\.gnupg\b|\.netrc\b|Library/Keychains|/Cookies\b|(?<![\w.*])\.env(?:\.(?:local|production|development|staging))?(?![\w.])"
                  # sign-ins of programs, passwords and cookies of the browsers, messages and mails: what mind.permissions keeps from Read
                  r"|\.config/(?:gh|gcloud|op|hub)\b|com\.vercel\.cli/auth\.json|\.vercel/auth\.json|\.config/stripe\b|\.netlify/config\.json|\.npmrc\b|\.pypirc\b|\.claude\.json\b|\.claude/\.credentials|\.git-credentials\b|\.docker/config\.json|\.kube\b|(?<![\w])\.azure\b|\.password-store\b|\bid_(?:rsa|dsa|ecdsa|ed25519)\b(?!\.pub)|\.(?:p12|pfx)\b"
                  r"|\bLogin Data\b|/Web Data\b|\blogins\.json|\bkey[34]\.db|\bcookies\.sqlite|(?:Chrome|Brave-Browser|Edge|Arc|Vivaldi|Chromium)\b.*/History\b|\bplaces\.sqlite|Library/(?:Messages|Mail|Safari)\b|\bnet\.whatsapp\b|\bNoteStore\.sqlite"
                  r"|\bgh\s+auth\s+(?:token|status\b.*\s(?:-t|--show-token))\b|\bgcloud\s+auth\s+(?:\S+\s+)?print-\S*token|\bgit\s+credential(?:-\w+)?\s+(?:fill|get)\b|\bnpm\s+token\b|\baws\s+configure\s+(?:get|export-credentials)\b"
                  # a name with a star in it: ~/.ss*/id* is the same folder
                  r"|\b(?:cat|cp|tar|zip|base64|head|tail|less|xxd|strings|curl|rsync|ditto|open)\b[^|;&\n]*(?:~|\$HOME|\$\{HOME\})/\.\w*[*?\[{]")
GUARDS = re.compile(r"ask_before_risky|disableAllHooks|\bsettings(?:\.local)?\.json|Launch(?:Agents|Daemons)|\.z(?:shrc|profile|shenv|login|logout)\b|\.bash(?:rc|_profile|_login)\b|(?<=/)\.profile\b|\.git/hooks\b|/etc/(?:sudoers|hosts|pam\.d|zshrc|zprofile)\b|\b(?:safety|confirm_hook|typing_guard|mind|guarded)\.py\b|\bguarded\.jsonl|(?<![\w-])rules\.md\b")
CHANGERS = SCRIPTS | {"tee", "sed", "cp", "ln", "install", "plutil", "PlistBuddy", "patch", "rsync", "ditto"}
# The Mac's own protection: each of these switches some of it off, lets something past it, or reroutes the traffic. Looking is free.
SWITCHES = re.compile(r"\bspctl\b[^|;&\n]*\s--(?:master-disable|global-disable|disable|add|remove|reset-default)\b|\btccutil\s+reset\b|\bxattr\b[^|;&\n]*\s-\w*c\w*\b|\bxattr\b[^|;&\n]*\s-\w*[dw]\w*\b[^|;&\n]*quarantine"
                      r"|\bdefaults\b[^|;&\n]*\s(?:write|import)\b[^|;&\n]*\b(?:askForPassword\w*|LSQuarantine|autoLoginUser|LoginHook|LogoutHook|GuestEnabled|AutomaticCheckEnabled|AutomaticDownload|CriticalUpdateInstall|ConfigDataInstall|AllowJavaScriptFromAppleEvents|com\.apple\.(?:alf|TCC|security)\b|DisableScreenLock)"
                      r"|\bprofiles\s+(?:install|remove|-[IRiD])\b|\bnetworksetup\s+-set(?:\w*prox\w*|dnsservers)\b|\bsocketfilterfw\b[^|;&\n]*\s--(?:set|add|remove|unblock)|\bfdesetup\s+(?:disable|enable|add|remove|changerecovery|removerecovery)\b|\bsysadminctl\b[^|;&\n]*\s-\w"
                      r"|\bdscl\b[^|;&\n]*\s-?(?:create|append|passwd|delete|change|merge)\b|\bdseditgroup\b|\bpfctl\s+-\w*[dfF]|\bnvram\s+(?:-[cdf]\b|[\w-]+=)|\bsystemsetup\s+-set|\bpwpolicy\b|\bsoftwareupdate\b[^|;&\n]*--schedule\s+off|\btmutil\s+(?:disable|removedestination|deletelocalsnapshots)\b"
                      r"|\bbputil\b|\bkext(?:load|unload)\b|\bkmutil\s+(?:load|install)|\bgit\s+config\b[^|;&\n]*\bcore\.hooksPath\b")
SPOKEN = ("delete", "send", "restart", "shut down", "log out", "empty trash", "do shell script")      # AppleScript's own verbs
# What others can see afterwards, or what changes on a server: matched against one program with its arguments. Listing, building and trying out are free.
PUBLISHES = re.compile(r"gh\s+(?:gist|issue|pr|repo|release|label|secret|variable|workflow|run|ssh-key|gpg-key|project|codespace|discussion)\s+(?:create|new|edit|delete|close|reopen|comment|merge|review|ready|upload|set|run|rerun|cancel|enable|disable|fork|rename|archive|unarchive|transfer|add|remove|lock|pin|item-\w+)\b"
                       r"|gh\s+api\b.*\s(?:(?:-X|--method)[ =]?(?:POST|PUT|PATCH|DELETE)\b|-[fF]\b|--(?:raw-)?field\b|--input\b)"
                       r"|(?:npm|pnpm|yarn(?: npm)?|bun)\s+(?:publish|unpublish|deprecate|dist-tag\s+(?:add|rm)|owner\s+(?:add|rm)|access\s+(?:set|grant|revoke))\b"
                       r"|(?:vercel|vc)(?:\s+(?:deploy|promote|rollback|redeploy|alias|remove|rm|(?:domains|dns|env|project|certs)\s+(?:add|rm|remove|buy|move|transfer-in|update|issue)|-\S+|\.\S*|/\S*)(?!\S)|\s*$)|vercel\b.*\s--prod\b"
                       r"|(?:netlify|firebase|flyctl|fly|wrangler|surge|eas|serverless|sls|cdk|railway|render|amplify|gcloud(?:\s+\S+){1,2})\s+(?:deploy|publish|up|submit|update|sites:delete|delete|destroy|launch)\b|surge\s+\S+\s+\S+\.\w+|git\s+subtree\s+push\b|gh-pages\b"
                       r"|twine\s+upload\b|(?:poetry|uv|hatch|flit|cargo|gem|dotnet\s+nuget|vsce|ovsx|helm|docker|podman|skopeo|oras|pod\s+trunk)\s+(?:publish|push)\b|docker\s+(?:buildx\s+)?build\b.*\s--push\b|heroku\s+(?!apps?$|logs|ps$|info|status|--)\S+:\S+"
                       r"|supabase\s+(?:db\s+(?:push|reset)|functions\s+deploy|secrets\s+set|projects\s+(?:create|delete))\b|kubectl\s+(?:apply|create|delete|patch|scale|rollout\s+(?:restart|undo)|set|edit)\b|terraform\s+(?:apply|destroy)\b|huggingface-cli\s+upload\b|hf\s+upload\b"
                       r"|xcrun\s+(?:altool\b.*--upload|notarytool\s+submit)|(?:ngrok|localtunnel|lt)\s+\S|cloudflared\s+tunnel\b|tailscale\s+(?:funnel|serve)\b", re.S)
MAILS = {"mail", "mailx", "sendmail", "mutt", "neomutt", "msmtp", "swaks"}
STARTERS = {"npx", "bunx", "pnpx"}                          # npx vercel is vercel
SHORTCUTS = re.compile(r"\bshortcuts\s+run\b|\bshortcuts://(?:x-callback-url/)?run-shortcut|\brun\s+(?:the\s+)?shortcut\b", re.I)
WAIT = 45       # seconds the question stays on the screen
ASK = """on run {question, patience}
set answer to display dialog question with title "Orbit" buttons {"Cancel", "Allow"} default button "Cancel" cancel button "Cancel" giving up after (patience as integer)
if gave up of answer then return "late"
return button returned of answer
end run"""


# What only looks dangerous. Each of these is as narrow as possible: the same words anywhere else still count.
A_KEY = re.compile(r"\[\s*(['\"])\w+\1\s*\](?!\s*[(.])")            # d['open'] is the name of a value; d['open'](...) and d['os'].x are not
FROM_A_LIST = re.compile(r"\s*python3?\s+-c\s(?!.*\b(?:os|shutil|pathlib|posix|nt|exec|eval|compile|getattr|importlib|globals|locals|vars|modules|subprocess|__\w+__)\b)", re.S)
TAKES_OUT = re.compile(r"python3?\s+-\s*<<-?\s*(['\"])(\w+)\1\n(?!.*\b(?:os|shutil|pathlib|posix|nt|exec|eval|compile|getattr|importlib|globals|locals|vars|modules|subprocess|attrgetter|methodcaller|__\w+__)\b).*\n\2\s*", re.S)      # wb.remove(sheet) in a program that knows nothing of files
ONLY_NAMES = re.compile(r"[ \t]*ls(?:[ \t]+-[A-Za-z]+)*[ \t]+[\w~/.-]+[ \t]*")     # the names of the files in a folder, and nothing done with them


# ---- the user's own words in an address: whoever owns the site can read them, even if nothing is "sent" -------------------------------
# Places where a sentence in the address is ordinary: a search, a translation, a draft. Not docs., sites. or script.google.com: anybody can own a page there.
ORDINARY = re.compile(r"^google\.com$|(?:^|\.)(?:(?:www|maps|translate|calendar|mail|news|scholar|gemini)\.google\.\w[\w.]*|bing\.com|search\.brave\.com|startpage\.com|stackoverflow\.com|stackexchange\.com|imdb\.com|pinterest\.com|dribbble\.com|behance\.net|booking\.com|amazon\.(?:sa|ae|com|co\.uk|de)|noon\.com|jarir\.com|unsplash\.com|spotify\.com|duckduckgo\.com|ecosia\.org|yahoo\.com|youtube\.com|wikipedia\.org|wikidata\.org|overpass-api\.de"
                      r"|wa\.me|whatsapp\.com|t\.me|x\.com|twitter\.com|linkedin\.com|facebook\.com|reddit\.com|github\.com|chatgpt\.com|claude\.ai|perplexity\.ai|deepl\.com|maps\.apple\.com|(?:live|office)\.com|localhost|127\.0\.0\.1)$")
ADDRESS = re.compile(r"\"(https?://[^\"]+)\"|'(https?://[^']+)'|(https?://[^\s\"'`|<>;]+)|(?<![\w/@.~-])((?:[\w-]+\.)+[a-z]{2,}[/?][^\s\"'`|<>;]{16,})", re.I)
SECRET = re.compile(r"\bsk-[\w-]{16,}|\bgh[pousr]_\w{20,}|\bgithub_pat_\w{20,}|\bxox[abprs]-[\w-]{10,}|\bhf_\w{20,}|-----BEGIN|\bSA\d{2} ?(?:[0-9A-Z]{4} ?){5}\b|(?:\b(?:password|passcode|pin|otp|cvv)|كلمة (?:السر|المرور)|الرمز)\s*(?:is\s|:\s?|هي\s|هو\s)\S", re.I)
RUN, LONG = 24, 12          # this many letters in a row from her notes are no accident; this many words in one value are a text


def _letters(text: str) -> str:
    return "".join(c for c in text.lower() if c.isalnum())


def _notes() -> str:
    """What she knows about the user, as letters only, line by line, without addresses: they are no secret."""
    home, out = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit"), []
    for name in ("learned.md", "memory.md"):
        try:
            with open(home / name, encoding="utf-8", errors="replace") as f:
                lines = f.read(60_000).splitlines()
        except OSError:
            continue
        out += [_letters(re.sub(r"https?://\S+|^\s*- (?:\d{4}-\d\d-\d\d: )?", " ", x)) for x in lines if not x.startswith("#")]
    return "\n".join(out)


def _packed(text: str) -> list[str]:
    """Sentences wrapped in base64 or hex."""
    out = []
    for run in dict.fromkeys([*re.findall(r"[\w+/-]{24,}", text)[:10], *re.findall(r"[\w+-]{24,}", text)[:10]]):
        for undo in (lambda s: base64.b64decode(s.replace("-", "+").replace("_", "/") + "=" * (-len(s) % 4)), bytes.fromhex):
            try:
                said = undo(run).decode()
            except ValueError:
                continue
            if said.isprintable() or "\n" in said:
                out.append(said)
    return out


def tells(address: str) -> str:
    """Does this address carry something of the user's to the site? The reason, or ""."""
    try:
        url = urlsplit(address if "://" in address else "https://" + address)
        host = (url.hostname or "").lower()
    except ValueError:
        return ""
    if url.scheme.lower() not in ("http", "https") or not host:
        return ""
    plain = unquote(unquote(address.replace("+", " ")))
    wrapped = _packed(unquote(address))
    if any(SECRET.search(t) for t in (plain, *wrapped)):
        return "puts a password or a key into an address"
    if ORDINARY.search(host):
        return ""
    known = ""
    for t in (host.rsplit(".", 2)[0] + plain.split(host, 1)[-1] if host in plain else plain, *wrapped):
        if len(flat := _letters(t)) < RUN:
            continue
        known = known or _notes()
        half = RUN // 2
        for i in range(0, len(flat) - half, half):          # every run of 24 letters holds one of these pieces of 13 whole, so one search per 12 letters is enough
            if flat[i:i + half + 1] in known and any(flat[j:j + RUN] in known for j in range(max(0, i - half + 1), i + 1) if len(flat) - j >= RUN):
                return "puts what I know about you into an address"
    after = url.query + "" if url.fragment.startswith(":~:") else url.query + "&" + url.fragment
    values = [unquote(v.replace("+", " ")) for v in re.split(r"[&=]", after)] + [unquote(v) for v in url.path.split("/")]
    if any(len(t.split()) >= LONG for t in values) or any(len(t.split()) >= 5 and "{" not in t for t in wrapped):
        return "puts a whole text into an address"
    return ""


def _addresses(text: str) -> list[str]:
    return [next(filter(None, m)) for m in ADDRESS.findall(text)]


def ask_address(address: str) -> str:
    return f"Orbit wants to open this address. It {tells(address) or 'may tell the site something'}:\n\n{address[:200]}{'…' if len(address) > 200 else ''}"


def _writes_outside(command: str) -> bool:
    """Output sent to an absolute path. /dev/null is nobody's file."""
    targets = (rest.lstrip(" \t|\"'") for rest in command.split(">")[1:])
    return any(t.startswith(("/", "~", "$HOME", "${HOME}", "../")) and not t.startswith("/dev/null") and not re.match(r"~\d", t) for t in targets)      # "about ~5" is no folder


def _cut(command: str) -> list[tuple[str, str]]:
    """The single programs of a line and what stands before each, cut at | ; & and new lines outside quotes: grep's -F is not curl's."""
    out, quote, skip = [["", ""]], "", False
    for c in command:
        if skip:
            skip = False
        elif c == "\\" and quote != "'":
            skip = True
        elif quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "|;&\n":
            out.append([c, ""])
            continue
        out[-1][1] += c
    return [("", command)] if quote else [(cut, p.strip()) for cut, p in out if p.strip()]        # an open quote: nothing can be told apart


def _parts(command: str) -> list[str]:
    return [p for _, p in _cut(command)]


def _stays_here(part: str) -> bool:
    """Every address in it is this Mac: the page he is working on."""
    said = [w for w in _words(part) if re.match(r"https?://|localhost|127\.0\.0\.1", w) or re.match(r"(?:[\w-]+\.)+[a-z]{2,}(?:[:/?]|$)", w)]
    return bool(said) and all(re.match(r"(?:https?://)?(?:localhost|127\.0\.0\.1)(?::\d+)?(?:[/?#]|$)", w) for w in said) and not re.search(r"\s(?:-\w*[xK]\b|--proxy|--unix-socket|--connect-to|--resolve|--config|--next)|\$\(|`|@~|@/|(?i:proxy)\w*=", part)


def _only_asks(part: str) -> bool:
    """curl -G only builds the address: a few words to look for, no file."""
    words = _words(part)
    if not words or words[0] != "curl" or not {"-G", "--get"} & set(words) or re.search(r"[$`@<]|\s(?:-\w*[FTKX]\b|--form|--upload|--json|--config|--request|--next)", part):
        return False
    said = [words[i + 1] for i, w in enumerate(words[:-1]) if w in ("-d", "--data", "--data-urlencode", "--data-raw")]
    site = next((w for w in words if w.startswith("http")), "")
    return bool(site and said) and not tells(site + ("&" if "?" in site else "?") + "&".join(said))


DATA = re.compile(r"[\w./~-]*?([\w-][\w.-]*\.(?:json|csv|tsv|txt|xml|png|jpe?g|webp|gif|svg|pdf|xlsx?|docx|mp3|mp4|m4a|wav|ttf|otf|woff2?|geojson|ics))")
NO_DATA = re.compile(r"(?:^|/)(?:package(?:-lock)?|composer|deno|tasks|launch|settings|vercel)\.json$|requirements|constraints|(?:^|/)\.", re.I)       # these say what is to be run or installed
LOADS_CODE = re.compile(r"\b(?:exec|eval|source|sh|bash|zsh|compile|runpy|import_module|Function|child_process)\b")


def _saves_data(command: str) -> str:
    """The line without downloads that are only saved as data, under a name that says so; "" for the line as it is when a program in it could be that very file."""
    parts, names = _cut(command), []
    for i, (_, p) in enumerate(parts):
        words = _words(p)
        if words and words[0] in DOWNLOADERS and (i + 1 == len(parts) or parts[i + 1][0] != "|"):
            mine = r"-[a-zA-Z]*o|--output" if words[0] == "curl" else r"-[a-zA-Z]*O|--output-document"          # wget -o is its diary, not the file
            to = [words[j + 1] for j, w in enumerate(words[:-1]) if re.fullmatch(mine, w)]
            if len(to) == 1 and (m := DATA.fullmatch(to[0])) and not NO_DATA.search(to[0]) and len(re.findall(r"https?://", p)) == 1 and not re.search(r"\$\(|`|\s(?:-\w*[KJ]\b|--config|--remote|--next)" + (r"|\s-\w*O" if words[0] == "curl" else r"|\s-\w*i\b"), p):
                names.append(m[1])
                parts[i] = (parts[i][0], "ls")
    rest = "".join(cut + p + " " for cut, p in parts)
    if not names or LOADS_CODE.search(rest):
        return ""
    for _, p in parts:
        words = _words(p)
        at = next((i for i, w in enumerate(words) if any(n in w for n in names)), 0)
        if at and not (STARTS.fullmatch(os.path.basename(words[0])) and "<" not in p and any(re.search(r"\.(?:py|m?js|cjs|ts|rb|pl)$", w) and not words[i].startswith("-") for i, w in enumerate(words[1:at], 1))):
            return ""                                       # only as something that a program with a name of its own is given
    return rest


def _runs_what_came(command: str) -> bool:
    """A word inside an address is no program, and one that only reads JSON doesn't count."""
    command = _saves_data(command) or command
    if not any(d in command for d in DOWNLOADERS):
        return False
    bare = re.sub(r"\"https?://[^\"$`]*\"|'https?://[^']*'|https?://[^\s|;&<>()\"'`$]+", " ", command)
    return any(set(re.findall(r"\w+", p)) & RUNNERS and (not READS_IT.match(A_KEY.sub(" ", p)) or "$(" in p or "`" in p) for p in _parts(bare))


def _plain(command: str) -> str:
    """Without quotes and backslashes in the middle of a word: r\\m and .s""sh are what the shell makes of them."""
    return re.sub(r"(?<=[\w.])[\"'\\]+(?=[\w.])", "", command.replace("\\ ", " "))


# ---- words that only stand in a text: a note, a commit message, what grep looks for, the name of a file that is opened ----------------
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\$`]|\\.)*\"")              # with $ or ` in it the shell does something with it
SAYS = re.compile(r"(?:echo|printf)\b|git\s+(?:-C\s+\S+\s+)?(?:commit|tag)\b")
LOOKS = re.compile(r"(?:grep|egrep|fgrep|rg|cat|ls|cd|open|head|tail|wc|file|stat|du|mdfind)\s(?!.*(?:\$\(|`|<\(|--pre\b))", re.S)
PATTERNS = re.compile(r"(?:grep|egrep|fgrep|rg|sed|jq)\s")
A_PAGE = re.compile(r"(?m)(\A|[;&\n]\s*)((?:cat|tee)\b[^\n|;&<]*)<<-?\s*(['\"])(\w+)\3([^\n|;&<]*)\n.*?\n[ \t]*\4[ \t]*(?=\n|\Z)", re.S)     # cat > page.html <<'EOF' … EOF: the text of a file. If it is run later, it is read then
HARMLESS = re.compile(r"(?:echo|printf|cat|ls|cd|head|tail|wc|file|stat|du|mdfind|e?grep|fgrep|rg|sort|uniq|pbcopy|tee|mkdir|true)(?:\s|$)|open(?!.*\s-)\s|git\s+(?:-C\s+\S+\s+)?(?:add|commit|tag|status|diff|log|show)(?:\s|$)|\d?$")


def _open(text: str) -> bool:
    """Does a quote stay open at the end?"""
    quote, skip = "", False
    for c in text:
        if skip:
            skip = False
        elif c == "\\" and quote != "'":
            skip = True
        elif quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
    return bool(quote)


def _texts(command: str) -> tuple[str, str]:
    """The command without what is only said in it, and that again without the names and words that a program which only looks is given.
    Nothing is taken out unless every program in the line is one that can't run a text, and the quotes in it are plain ones."""
    said = A_PAGE.sub(lambda m: m[0] if _open(command[:m.start()]) else f"{m[1]}{m[2]} {m[5]}", command)
    bare = QUOTED.sub("''", said)
    if "<<" in said or "$'" in said or '$"' in said or _open(said) or re.search(r"(?:^|\s)#", bare) or re.search(r"<\(|>\(", bare) or not all(HARMLESS.match(p) for _, p in _cut(said)):
        return command, command
    said = "".join(cut + (QUOTED.sub("''", p) if SAYS.match(p) else p) + " " for cut, p in _cut(said))
    return said, "".join(cut + (p.split(None, 1)[0] if LOOKS.match(p) else p) + " " for cut, p in _cut(said))


# ---- everyday work on a website, and looking: free, though a word in it sounds like more ---------------------------------------------
REBUILT = r"(?:\./)?(?:node_modules|\.next|\.nuxt|\.turbo|\.vite|\.parcel-cache|\.svelte-kit|__pycache__|\.pytest_cache)"          # made again by the next build; only right here, never by a longer path
A_PORT = r"lsof\s+(?:-t\s+-i\s*|-ti\s*)(?:tcp)?:(?:3[01]\d\d|4\d{3}|5000|517\d|5500|80[08]\d)"                       # the server of a page he is working on
FREE = re.compile(rf"rm\s+(?:-[rf]+\s+)?{REBUILT}(?:\s+{REBUILT})*|kill\s+(?:-9\s+)?\$\({A_PORT}\)|npx\s+(?:-y\s+)?kill-port\s+(?:3[01]\d\d|4\d{{3}}|5000|517\d|5500|80[08]\d)|git\s+mv\s+[^-\s]\S*\s+\S+|git\s+reset(?:\s+(?:-q|HEAD|--))*(?:\s+[^-\s]\S*)?"
                  r"|crontab\s+-l|launchctl\s+(?:list|print\s+\S+)|diskutil\s+info(?:\s+\S+)?|ssh\s+-V|security\s+find-identity(?:\s+-[vp]|\s+codesigning)*|chmod\s+(?:u|a)?\+x\s+(?:\./)?[\w-][\w.-]*")
FREE_PAIR = re.compile(rf"({A_PORT})\s*\|\s*xargs\s+(?:-r\s+)?kill(?:\s+-9)?(?=\s*(?:[;&\n]|$|2>))")
HIS_FOLDERS = re.compile(r"(?:~|\$HOME|\$\{HOME\})/(?:Desktop|Documents|Downloads|Pictures|Movies|Music)/(?!.*(?:^|/)\.)[^\s\"'$`*?;|&<>()]+\.(?:txt|md|csv|tsv|json|html?|css|svg|rtf|srt|vtt|tex|ya?ml|xml)")


def _free(command: str) -> str:
    """The command without the programs in it that take nothing away from him."""
    command = FREE_PAIR.sub(r"\1", command)
    return "".join(cut + ("ls" if FREE.fullmatch(p) else p) + " " for cut, p in _cut(command))


def _new_files(command: str) -> str:
    """The same without "> ~/Desktop/list.txt" where no such file is there yet, or where only something is added: nothing of his is lost, and Write does it without a question too."""
    def new(m: re.Match) -> str:
        there = Path(os.path.expanduser(re.sub(r"^\$\{?HOME\}?", "~", m[2])))
        try:
            return " " if there.parent.is_dir() and not there.is_symlink() and (not there.exists() or m[1] == ">>" and there.is_file()) else m[0]
        except OSError:
            return m[0]
    return re.sub(rf"(?<![\d&>])(>>?)\s*({HIS_FOLDERS.pattern})(?=\s|[;|&)]|$)", new, command)


def why(command: str) -> str:
    """What makes this command one to ask about, in a few words; "" when there is nothing."""
    said, acts = _texts(_free(command))
    words = re.findall(r"\w+", acts)
    have = set(words)
    if (bare := _plain(command)) != command:
        have |= set(re.findall(r"\w+", _plain(acts)))
    if ONLY_NAMES.fullmatch(command):
        return ""
    if KEYS.search(said) or KEYS.search(_plain(said)):                            # first, because "ssh" in ~/.ssh is not the program that calls somebody
        return "touches keys or sign-ins"
    for what, names in GROUPS.items():
        if hit := have & set(names.split()):
            return f"{what} ({', '.join(sorted(hit))})"
    if _writes_outside("".join(cut + (QUOTED.sub("''", p) if PATTERNS.match(p) else p) + " " for cut, p in _cut(_new_files(said)))):        # sed 's/<[^>]*>//' writes nowhere
        return "writes to a file outside this folder"
    for program, verbs in TOGETHER.items():
        if program in have and (hit := verbs & set(words[words.index(program) + 1:])):
            return f"{program} {min(hit)}"
    if any(d in command for d in DOWNLOADERS) and _runs_what_came(command):       # what was just fetched must not be run unseen
        return "downloads something and runs a program"
    if have & SCRIPTS and (hit := have & ERASERS) and not (hit == {"remove"} and (all(FROM_A_LIST.match(x) for x in _parts(command) if "remove" in x) or TAKES_OUT.fullmatch(command))):      # l.remove(1) takes something out of a list
        return "removes files from inside a script"
    if any(UPLOADS.search(p) and not _stays_here(p) and not _only_asks(p) for p in _parts(said)) or CARRIES.search(said):
        return "sends data to a website"
    if reason := next(filter(None, map(tells, _addresses(command))), ""):
        return reason
    if GUARDS.search(command) and (">" in re.sub(r"[\d&]?>+\s*/dev/null|\d?>&\d", "", command) or have & CHANGERS):
        return "changes settings that protect you"
    if SWITCHES.search(command) or SWITCHES.search(bare):
        return "switches off something that protects this Mac"
    if reason := _replaces(command):
        return reason
    if reason := _publishes(command):
        return reason
    if reason := _installs(command) or _orders(command):
        return reason
    if SHORTCUTS.search(command):                           # nobody can read what is in one
        return "runs one of your Shortcuts"
    if "osascript" in command:
        for line in re.findall(r"\bdo script\s+\\?\"((?:[^\"\\]|\\[^\"])*)", command):
            if "osascript" not in line and (reason := why(line)):
                return reason
        flat = " " + " ".join(w.lower() for w in words) + " "
        if hit := next((v for v in SPOKEN if f" {v} " in flat), ""):
            return f"tells the Mac to: {hit}"
        if "login item" in flat and " make " in flat:
            return "runs by itself later (login item)"
    return _unseen(command)


# ---- a script: the harm is in the file, not in the command that starts it, so its content decides ---------------------------------------
NEW = 3 * 86400.0           # only files made or changed within these 3 days: older programs are the user's own business
MOST, FILES = 400_000, 8    # bytes read of one script, and how many files for one command
HERE = Path(__file__).resolve().parent
STARTS = re.compile(r"(?:python|pypy)[\d.]*|perl|ruby|node|deno|bun|tsx|php|sh|bash|zsh|dash|ksh|source|\.|osascript")
FIRST = {"env", "nohup", "time", "exec", "command", "nice", "caffeinate", "uv", "run", "arch", "then", "do", "else", "if", "!"}      # stands in front of a program and starts it
OPENS = {".command", ".tool", ".terminal", ".workflow", ".jar", ".mobileconfig"}       # opening one of these runs it, or changes the Mac
SHELLISH = re.compile(r"\A#!.*\b(?:sh|bash|zsh|dash|ksh)\b")
WIPES = re.compile(r"\b(?:rmtree|unlink(?:Sync)?|rmSync|rmdir(?:Sync)?|removedirs|rm_rf|rm_r)\s*\(|\bos\.remove\s*\(|\bFileUtils\.rm|\bFile\.(?:delete|unlink)\s*\(|\bimport\s*\{[^}\n]*\b(?:rm|unlink|rmdir)\b[^}\n]*\}\s*from\s*[\"'](?:node:)?fs(?:/promises)?[\"']|\bfs\.(?:promises\.)?rm\s*\(")
POSTS = re.compile(r"\b(?:requests|httpx|session|client|axios|http)\.(?:post|put|patch)\s*\(|\b(?:urlopen|Request)\s*\([^)]*,\s*(?:data\s*=|\w*data\b)|\bmethod\s*[=:]\s*[\"'](?:POST|PUT|PATCH)\b|\.request\s*\(\s*[\"'](?:POST|PUT|PATCH)\b"
                   r"|\bsmtplib\b|\bftplib\b|\bparamiko\b|\bsocket\.(?:create_connection|socket)\b|\bnet\.connect\b|\bsendBeacon\b", re.I)
LEAKS = re.compile(r"\b(?:urlopen|urlretrieve|Request|(?:requests|httpx|session|client|axios|https?)\.(?:get|head|request)|fetch|goto)\s*\((?:[^(),\n]|\([^()\n]*\)){0,2000}?(?:\bopen\s*\(|\bread_(?:text|bytes)\b|\breadFile(?:Sync)?\b|\bos\.environ\b|\bgetenv\b|\bprocess\.env\b)"
                   r"|\.get\s*\([^\n]{0,500}?\bparams\s*[=:][^()\n]{0,300}?(?:\bopen\s*\(|\bread_(?:text|bytes)\b|\breadFile(?:Sync)?\b)", re.I)        # a file or a key right in the address; a key in the headers is how one signs in
AT_HOME = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])|[\"'](?:localhost|127\.0\.0\.1)[\"']", re.I)
FETCHED = re.compile(r"(?<![\w.])exec\s*\(\s*(?:compile\s*\(\s*)?(?:open\s*\(|[^()\n]{1,80}\.read_text)|(?<![\w.])(?:exec|eval)\s*\([^)\n]*(?:\.text|\.read\(|\.content|get\(|urlopen)")
HIDES = re.compile(r"b64decode|a85decode|fromhex|unhexlify|decompress|\bmarshal\b|codecs\.decode|\batob\s*\(|Buffer\.from|\bbase64\s+(?:-d|-D|--decode)\b|\bxxd\s+-r|\bopenssl\b[^|;&\n]*\s-d\b")
DOES = re.compile(r"(?<![\w.])(?:exec|eval|Function)\s*\(|\|\s*(?:sh|bash|zsh|python3?|perl|ruby|node)\s*(?:-s?\s*)?(?:$|[;&|)\n])|(?<![\w.-])eval\s+[\"'$`]|\b(?:sh|bash|zsh)\s+-c\s+[\"']?(?:\$\(|`)", re.M)
CALLS_OUT = re.compile(r"\b(?:os\.system|os\.popen|os\.exec\w*|os\.spawn\w*|subprocess\.\w+|run|call|check_output|check_call|Popen|getoutput|execSync|execFileSync|spawnSync|execFile|exec|spawn|system)\s*\(")
WRITES = re.compile(r"write_text|\.write\s*\(|writeFile|open\s*\([^)]*,\s*[\"'][wa]|\bcopy\w*\s*\(|>>?|\btee\b|\bsed\s+-i|\bcp\b|\bln\b|\bplutil\b|PlistBuddy")
SHELL_DOES = re.compile(r"(?:^|[;&|(`]\s*|\b(?:then|do|else|exec|nohup|xargs(?:\s+-\S+)*)\s+)(?:\S*/)?(?:rm|rmdir|unlink|shred|trash|dd|sudo|mkfs\S*|diskutil|killall|pkill|launchctl|shutdown|reboot|halt|crontab|csrutil|security|ssh|scp|sftp"
                        r"|git\s+(?:push|reset)|defaults\s+delete)(?=\s|$)|\bfind\b[^|;&\n]*\s(?:-delete\b|-exec\s+rm\b)", re.M)
SHELL_KEYS = re.compile(r"\bfind-(?:generic|internet)-password\b")
FAR = re.compile(r"\brsync\b.*?\s(?:[\w.-]+@)?(?:[\w-]+\.)*[\w-]+::?(?=[\w/~.$]|\s|$)|\brsync\b.*\brsync://|\brclone\s+(?:copy|copyto|sync|move|moveto)\b|\baws\s+s3\s+(?:cp|sync|mv)\b|\bgsutil\b.*\b(?:cp|rsync)\b", re.S)


def _words(part: str) -> list[str]:
    """One program with its arguments, without what only stands in front of it."""
    try:
        words = shlex.split(part.strip("() {}"))
    except ValueError:
        words = part.split()
    while words and (words[0] in FIRST or re.match(r"\w+=", words[0])):
        words.pop(0)
    return words


def _unseen(command: str) -> str:
    """Ways to run or carry off something that the line itself doesn't show."""
    if HIDES.search(command) and DOES.search(command):
        return "hides what it does"
    before = ""
    for cut, part in _cut(command):
        words = _words(part)
        name = os.path.basename(words[0]) if words else ""
        if cut == "|" and (name in SHELLS or name in SCRIPTS) and not [w for w in words[1:] if w not in ("-", "-s")] and ((_words(before) or [""])[0] not in ("echo", "printf", "cat") or re.search(r"[$`]", before)):
            return "runs something that can't be seen here"          # what echo says stands in the line, and what cat reads is looked at in script_why
        if name == "open" and any(Path(w).suffix.lower() in OPENS for w in words[1:]):
            return "opens a file that runs"
        if "rsync" in part or name in ("rclone", "aws", "gsutil"):
            if FAR.search(" ".join(w for w in words if not w.startswith("-"))):
                return f"reaches somebody else ({name})"
        before = part
    return ""


# ---- Orbit's own program: replaced by another one, it would ask nothing any more. A folder copied over it names no file ----------------
HER_HOME = Path(os.environ.get("ORBIT_HOME") or Path.home() / ".orbit")
HERS = [str(p).lower() for p in {HERE, *(x for q in ("/Applications/Orbit.app", "~/Applications/Orbit.app", "~/orbit", "~/.orbit-app", "~/.orbit-app.new", "~/.orbit-app.before") for x in (Path(q).expanduser(), Path(q).expanduser().resolve()))}]
RULED = {"settings.json", "rules.md", "guarded.jsonl", "learned.md", "memory.md", ".claude"}       # what counts in the folder where she also keeps her papers
GIT_WRITES = {"apply", "am", "checkout", "switch", "restore", "pull", "merge", "rebase", "cherry-pick", "revert", "stash", "clean"}


def _hers(path: Path) -> bool:
    here = str(path.resolve()).lower()                      # the disk doesn't tell Orbit from orbit
    return any(here == p or here.startswith(p + "/") for p in HERS)


def _brought(source: Path) -> set[str]:
    """The names that a folder or an archive would put there; {"?"} when that can't be seen."""
    try:
        if source.is_dir():
            return {x.name for x in source.iterdir()}
        if source.suffix.lower() == ".zip":
            import zipfile
            with zipfile.ZipFile(source) as z:
                return {n.removeprefix("./").split("/")[0] for n in z.namelist()}
        if source.stat().st_size > 50_000_000:
            return {"?"}
        import tarfile
        with tarfile.open(source) as t:
            return {n.removeprefix("./").split("/")[0] for n in t.getnames()}
    except Exception:  # noqa: BLE001 - broken, missing or no archive at all
        return {"?"}


def _replaces(command: str, folder: str = "") -> str:
    """Does this put other files over Orbit's program or rules? Copying from there is free."""
    where, says = Path(folder or "/nowhere"), "replaces parts of Orbit itself"
    for _, part in _cut(command):
        words = _words(part)
        if not words:
            continue
        name, rest = os.path.basename(words[0]), words[1:]

        def file(w: str) -> Path:
            return where / os.path.expanduser(re.sub(r"^\$\{?HOME\}?(?=/|$)", "~", w))

        def after(*flags: str) -> str:
            return next((rest[i + 1] for i, w in enumerate(rest[:-1]) if w in flags), "")
        plain = [w for w in rest if not w.startswith("-")]
        to, source = None, []
        if name == "cd":
            where = file(rest[0]) if rest else Path.home()
        elif name in ("cp", "rsync", "ditto", "install", "ln", "mv") and len(plain) > 1:
            to, source = file(plain[-1]), [file(w) for w in plain[:-1] if w.endswith(("/", "/.")) or name in ("rsync", "ditto") and not file(w).is_dir() or name == "ditto"]
        elif name in ("tar", "bsdtar") and rest and (re.match(r"-?\w*x", rest[0]) or "-x" in rest or "--extract" in rest):
            to, source = file(after("-C", "--directory") or "."), [file(w) for w in plain if re.search(r"\.(?:tar|tgz|tbz2?|txz|gz|bz2|xz|zst)$", w)] or [Path("/nowhere")]
        elif name == "unzip" and not {"-l", "-t", "-v", "-Z"} & set(rest) and plain:
            to, source = file(after("-d") or "."), [file(plain[0])]
        elif name == "git":
            at, verbs = file(after("-C")) if "-C" in rest else where, set(plain)
            to = at if verbs & GIT_WRITES and not verbs & {"list", "show"} else file(plain[-1]) if "clone" in verbs and len(plain) > 2 else None
        elif name == "patch":
            to = file(after("-d", "--directory") or (plain[0] if plain else "."))
        elif name in ("tee", "touch", "truncate") or name in ("sed", "perl") and any(re.match(r"-\w*i", w) for w in rest):
            to = next((f for w in plain if _hers(f := file(w))), None)
        elif name in ("curl", "wget") and (out := next((rest[i + 1] for i, w in enumerate(rest[:-1]) if re.fullmatch(r"-\w*[oOP]|--output(?:-document|-dir)?", w)), "")):
            to = file(out)
        elif name in ("pip", "pip3") and {"install", "uninstall"} & set(rest) and "/" in words[0]:
            to = file(words[0])
        if to is None and re.search(r">\s*(?!/dev/|&|\s)[^\s>&]", re.sub(r"\"[^\"]*\"|'[^']*'", "''", part)):
            to = where if "/" not in part.rsplit(">", 1)[1].strip()[:1] else None         # other places are asked about anyway (_writes_outside)
        try:
            if to is not None and _hers(to):
                return says
            if to is not None and source and str(to.resolve()).lower() == str(HER_HOME.resolve()).lower() and any(_brought(f) & (RULED | {"?"}) for f in source):
                return "changes settings that protect you"
        except (OSError, RuntimeError, ValueError):
            return says
    return ""


CHANGES_THERE = re.compile(r"(?:curl\b.*?\s(?:-\w*X[ =]?|--request[ =])|https?\s+(?:-\S+\s+)*)(?:POST|PUT|PATCH|DELETE)\b", re.S)       # an order to a server, even without data
DB_LOSES = re.compile(r"\b(?:drop\s+(?:table|database|schema|view|column)|truncate\s+table)\b", re.I)
DB_TOOLS = re.compile(r"(?:sqlite3|psql|mysql|mariadb|duckdb|supabase|turso|wrangler|mongosh)\b")
DB_RESETS = re.compile(r"(?:prisma\s+(?:migrate\s+reset|db\s+push\b.*--(?:accept-data-loss|force-reset))|dropdb\s|redis-cli\b.*\bflush(?:all|db)\b|mongosh\b.*\bdropDatabase\b|docker\s+(?:compose\s+down\b.*\s(?:-v|--volumes)\b|system\s+prune\b.*--volumes|volume\s+prune))", re.I | re.S)
SPENDS = re.compile(r"mas\s+purchase\b|stripe\b.*\s--live\b", re.S)
GIT_LOSES = re.compile(r"git\b(?:\s+-C\s+\S+)?\s+(?:checkout\s+(?:\S+\s+)?(?:--\s+)?(?:\.|\*|:/)$|restore\s+(?!--staged\s)(?:--?\S+\s+)*(?:\.|\*|:/)$|clean\s+(?!.*(?:-\w*n|--dry-run)).*(?:-\w*f|--force)|stash\s+(?:drop|clear)\b)", re.S)         # files that no commit has


def _orders(command: str) -> str:
    for part in _parts(command):
        line = " ".join(_words(part)[:60])
        if CHANGES_THERE.match(line) and not AT_HOME.search(line) and "localhost" not in line:
            return "sends data to a website"
        if GIT_LOSES.match(line):
            return "removes or moves files (git)"
        while (words := line.split(" "))[0] in STARTERS or words[0] == "-y":
            line = line.partition(" ")[2]
        if DB_TOOLS.match(line) and DB_LOSES.search(line) or DB_RESETS.match(line):
            return "deletes what is stored in a database"
        if SPENDS.match(line):
            return "pays, or can't be taken back"
    return ""


def _publishes(command: str) -> str:
    for part in _parts(command):
        words = _words(part)
        while words and (words[0] in STARTERS or words[0] == "-y" or words[:2] in (["pnpm", "dlx"], ["yarn", "dlx"])):
            words = words[1 + (words[0] in ("pnpm", "yarn")):]
        if not words or {"--help", "--version", "--dry-run"} & set(words):
            continue
        name = os.path.basename(words[0])
        if name in MAILS and len(words) > 1:
            return f"reaches somebody else ({name})"
        if PUBLISHES.match(" ".join([name.split("@")[0], *words[1:]])):
            return f"publishes or changes something online ({name.split('@')[0]})"
    return ""


# A package from the known collections has a name; one from an address, a file or a private collection has been checked by nobody.
PACKERS = {"pip", "pip3", "pipx", "uv", "npm", "npx", "pnpm", "yarn", "bun", "bunx", "uvx", "gem", "cargo", "go", "poetry", "conda"}
FROM_AN_ADDRESS = re.compile(r"(?:git\+|git@|https?://|git://|ssh://|github:|gitlab:|bitbucket:|gist:|[\w.-]+@(?:git\+|https?:|github:))|.*\.(?:whl|tgz|tar\.gz|gem)$", re.I)
OTHER_SHELF = re.compile(r"--(?:extra-)?index-url|--registry|--find-links|-i$|--git$")
SHELF_AT = re.compile(r"https://(?:pypi\.org|registry\.npmjs\.org|registry\.yarnpkg\.com)(?:/|$)")


def _installs(command: str) -> str:
    """Does this install a program from an address?"""
    for part in _parts(command):
        words = _words(part)
        if len(words) > 2 and re.fullmatch(r"python[\d.]*", os.path.basename(words[0])) and words[1:3] == ["-m", "pip"]:
            words = words[2:]
        if words and words[0] in ("add", "tool") and re.search(r"(?:^|[\s/])uv\s", part):          # _words takes "uv" for something that only starts a program
            words = ["uv", *words]
        if len(words) < 2:
            continue
        name, rest = os.path.basename(words[0]), words[1:]
        if name == "installer" and any(w.startswith("-p") for w in rest) or name == "brew" and (rest[0] == "tap" and len(rest) > 1 and not rest[1].startswith("homebrew/") or rest[0] in ("install", "reinstall")
                and any(w.count("/") == 2 and not w.startswith("homebrew/") or FROM_AN_ADDRESS.match(w) or w.endswith(".rb") for w in rest[1:])) or name in ("code", "cursor") and "--install-extension" in rest and rest[-1].endswith(".vsix"):
            return f"installs a program from an address ({name})"
        if name in PACKERS and (name in ("npx", "bunx", "uvx") or next((w for w in rest if not w.startswith("-")), "") in {"install", "i", "add", "exec", "dlx", "x", "get", *(("run", "tool", "pip") if name in ("uv", "pipx") else ())}):
            own = next((i for i, w in enumerate(rest) if not w.startswith("-") and (not i or rest[i - 1] not in ("-p", "--package", "--from", "--with", "-c", "--call"))), len(rest)) if name in ("npx", "bunx", "uvx") else len(rest)
            for i, w in enumerate(rest[:own + 1]):         # what stands behind the program is for the program: npx playwright screenshot http://…
                shelf = OTHER_SHELF.match(w)
                if shelf and not SHELF_AT.match(w.partition("=")[2] or (rest[i + 1] if i + 1 < len(rest) else "")) and (w != "-i" or name.startswith("pip")) or FROM_AN_ADDRESS.match(w) and not SHELF_AT.match(w) and not w.startswith("-"):
                    return f"installs a program from an address ({name})"
    return ""


def _named_script(command: str, folder: str, deep: int = 0) -> str:
    """`npm run deploy` publishes when the line of that name in package.json does."""
    where = Path(folder)
    for part in _parts(command):
        words = _words(part)
        if words[:1] == ["cd"] and len(words) > 1:
            where = where / os.path.expanduser(words[1])
        if words and words[0] in ("npm", "pnpm", "yarn", "bun") and len(words) > 1 and "--dry-run" not in words:
            try:
                lines = json.loads((where / "package.json").read_text())["scripts"]
                name = next((w for w in words[1:] if w not in ("run", "run-script") and not w.startswith("-")), "")
                if name in lines and (words[1] in ("run", "run-script", "test", "start") or words[0] != "npm"):
                    for line in (lines.get(f"pre{name}"), lines[name], lines.get(f"post{name}")):
                        if line and (reason := _publishes(str(line)) or (_named_script(str(line), str(where), deep + 1) if deep < 3 else "")):
                            return reason
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                continue
    return ""


def _started(command: str, folder: str) -> list[Path]:
    """The script files that this line runs."""
    out, where, before = [], Path(folder or os.getcwd()), []

    def file(w: str) -> Path:
        return where / os.path.expanduser(re.sub(r"^\$\{?HOME\}?(?=/)", "~", w))      # an absolute one stays as it is
    for cut, part in _cut(command):
        words = _words(part)
        if not words:
            continue
        name, rest = os.path.basename(words[0]) or words[0], words[1:]
        if name == "cd" and rest:
            where = file(rest[0])
        elif name == "open":
            out += [file(w) for w in rest if "://" not in w and Path(w).suffix.lower() in (".sh", ".zsh", ".bash", ".py", "")] if any(re.match(r"(?:i?Terminal|iTerm)", w) for w in rest) else []
        elif STARTS.fullmatch(name):
            if any(re.fullmatch(r"-[a-z]*[cem]|--eval|-m", w) for w in rest[:3]):
                continue                                    # the program stands in the line itself
            named = [f for w in rest if not w.startswith("-") and w != "<" and w != "run" and (f := file(w.lstrip("<")))][:1]
            out += named or ([file(w) for w in before[1:] if not w.startswith("-")] if cut == "|" and before[:1] == ["cat"] else [])
        elif "/" in words[0]:
            out.append(file(words[0]))
        before = words
    return out


A_SESSION = re.compile(r"\b(?:requests\.[Ss]ession|aiohttp\.ClientSession|httpx\.(?:Async)?Client)\s*\(")
FROM_A_FILE = re.compile(r"(?m)^[ \t]*(?:const |let |var )?(\w+)\s*=\s*(?:open\s*\([^()\n]*\)\.read\(\)|[^=\n]{0,80}\.read_text\s*\(|(?:fs\.)?readFileSync\s*\()")


def _carried(text: str) -> bool:
    """A file's content, kept under a name and put into an address some lines later."""
    calls = [m[1] for m in re.finditer(r"\b(?:urlopen|Request|(?:requests|httpx|session|client|axios|https?)\.(?:get|head|request)|fetch)\s*\(((?:[^()\n]|\([^()\n]*\)){1,600})", text) if not AT_HOME.search(m[1])]
    calls = [re.split(r"\bheaders\s*[=:]", c)[0] for c in calls[:60]]
    return any(re.search(rf"https?://.*(?:\+\s*(?:[\w.]+\()*{n}\b|\$?\{{(?:[\w.]+\()*{n}\b|:\s*{n}\b)|\bparams\s*[=:].*\b{n}\b", c) for n in dict.fromkeys(FROM_A_FILE.findall(text)[:20]) for c in calls)


OWN_PAGE = re.compile(r"<form\b[^<>]{0,300}>|\bfetch\s*\(\s*[\"'`]/(?!/)[^\"'`\n\\]{0,200}[\"'`]\s*,\s*\{\s*method\s*:\s*[\"'](?:POST|PUT|PATCH)[\"']")       # a page that she writes; its form goes to the site it is on
A_NAME = re.compile(r"(?m)^[ \t]*(\w+)\s*=\s*(?:(tempfile\.mkdtemp\s*\(.*\))|(?:os\.path\.expanduser\s*\(\s*|(?:pathlib\.)?Path\s*\(\s*)?[\"'][^\"'\n*]*\.\w{2,5}[\"']\s*\)?)[ \t]*(?:#.*)?$")


def _own_work(text: str) -> str:
    """A program text without the removals of what it made itself: its temporary folder, a build folder, and the old version of the very file that it writes next."""
    text = re.sub(rf"\b(?:shutil\.rmtree|(?:fs\.)?rmSync|fs\.rmdirSync)\s*\(\s*([\"']){REBUILT}\1\s*(?:,[^()\n]*)?\)", " ", text)
    for m in list(A_NAME.finditer(text))[:20]:
        name, made = m[1], bool(m[2])
        if len(re.findall(rf"(?m)\b{name}\s*(?:(?:[-+*/|&%:]|//|\*\*)?=(?!=)|,[^=\n]*=(?!=))|\b(?:for|as)\b[^:\n]*\b{name}\b", re.sub(r"\((?![^()\n]*:=)[^()\n]*\)(?!\s*=(?!=))", "()", text))) != 1:
            continue                                        # it stands for something else too
        gone = rf"\bshutil\.rmtree\s*\(\s*{name}\s*(?:,\s*(?:ignore_errors\s*=\s*)?True\s*)?\)" if made else rf"\bos\.(?:remove|unlink)\s*\(\s*{name}\s*\)|\b{name}\.unlink\s*\((?:missing_ok\s*=\s*True)?\)"
        if made or (last := [x.end() for x in re.finditer(gone, text)]) and re.search(rf"\b(?:save\w*|Canvas|SimpleDocTemplate|write\w*|to_\w+|imwrite|ZipFile|ExcelWriter|copy\w*)\s*\([^()\n]*\b{name}\b|\bopen\s*\(\s*{name}\s*,\s*[\"'][wx]|\b{name}\.(?:write_\w+|open\s*\(\s*[\"'][wx])|,\s*(?:str\()?{name}\)?\s*\]", text[last[-1]:]):
            text = re.sub(gone, " ", text)
    return text


def inside(text: str, shell: bool | None = None) -> str:
    """"" when there is nothing. Only what does harm or carries off, not every word that sounds like it."""
    shell = bool(SHELLISH.search(text)) if shell is None else shell
    bare = re.sub(r"(?m)^\s*(?:#|//)(?!!).*$", "", text)
    if SHELL_KEYS.search(bare) or KEYS.search(re.sub(r"\.env\b(?:\.\w+)?|\.aws\b(?!/)|\bid_\w+(?=\s*[=,)\]:])", " ", bare)):       # .env is common in programs; with a POST next to it, it is asked about anyway
        return "touches keys or sign-ins"
    if HIDES.search(bare) and DOES.search(bare):
        return "hides what it does"
    if SWITCHES.search(bare):
        return "switches off something that protects this Mac"
    if WRITES.search(bare) and re.search(r"Orbit\.app\b|~/orbit/|[\"']orbit(?:-public)?[/\"']", bare):
        return "replaces parts of Orbit itself"
    if GUARDS.search(bare) and WRITES.search(bare) and re.search(r"\.orbit|disableAllHooks|LaunchDaemons|ask_before_risky|LaunchAgents|\.z(?:shrc|profile|shenv|login)|\.bash", bare):
        return "changes settings that protect you"
    if shell:
        if hit := SHELL_DOES.search("\n".join(_free(x) if "rm" in x or "kill" in x else x for x in bare.splitlines())):
            return f"removes files or changes the Mac from inside a script ({' '.join(hit[0].split())[:20]})"
        got = re.findall(r"\b(?:curl|wget)\b[^\n|;&]*?\s-\w*[oO]\s*[\"']?([^\s\"';&|]+)", bare)
        if any(re.search(rf"(?:\b(?:sh|bash|zsh|python3?|source|chmod\s+\S+)\s+[\"']?|(?:^|[;&|]\s*)){re.escape(f)}(?=[\s\"';&|]|$)", bare, re.M) for f in got):
            return "downloads something and runs a program"
        for line in bare.replace("\\\n", " ").splitlines():
            if any(d in line for d in DOWNLOADERS) and (_runs_what_came(line) or any(UPLOADS.search(p) and not AT_HOME.search(p) for p in _parts(line)) or CARRIES.search(line)) \
                    or "nc" in line and CARRIES.search(line) or "osascript" in line:
                if reason := why(line):
                    return reason
            if reason := _unseen(line) or _publishes(line) or _installs(line) or _orders(line):
                return reason
        return ""
    if WIPES.search(_own_work(bare)):
        return "removes files from inside a script"
    if A_SESSION.search(bare) and re.search(r"\b\w+\.(?:post|put|patch)\s*\(", bare) and not (AT_HOME.search(bare) and len(re.findall(r"https?://", bare)) <= len(AT_HOME.findall(bare))) or _carried(bare):
        return "sends data to a website"
    bare = OWN_PAGE.sub(" ", bare)
    if POSTS.search(bare) and not (AT_HOME.search(bare) and len(re.findall(r"https?://", bare)) <= len(AT_HOME.findall(bare))):
        return "sends data to a website"
    if any(not AT_HOME.search(line) and (m := LEAKS.search(line)) and not re.search(r"\bopen\s*\([^)]*,\s*[\"'][wax]", m[0]) for line in bare.splitlines() if len(line) < 20_000):
        return "sends data to a website"
    if FETCHED.search(bare):
        return "downloads something and runs a program"
    for m in list(CALLS_OUT.finditer(bare))[:60]:           # a shell command inside: its words stand in quotes
        said = " ".join(re.findall(r"[\"']([^\"'\n]*)[\"']", bare[m.end():m.end() + 300].split("\n\n")[0].split(")\n")[0]))
        if said and (SHELL_DOES.search(said) or any(d in said for d in DOWNLOADERS) or "osascript" in said or _publishes(said)) and (reason := why(said)):
            return reason
    return ""


def _brings(text: str, shell: bool, at: Path) -> list[Path]:
    """The files beside a script that it runs too."""
    if shell:
        return _started(text, str(at))
    names = re.findall(r"(?m)^\s*(?:from|import)\s+\.?([A-Za-z_]\w*)", text)
    return [f for n in dict.fromkeys(names) if (f := at / f"{n}.py").is_file()] + [f for n in re.findall(r"(?:require\(|\bfrom\s+|\bimport\s+)[\"'](\./[\w./-]+)[\"']", text) for f in (at / n, at / f"{n}.js") if f.is_file()]


def script_why(command: str, folder: str = "") -> str:
    """The same question for the files this command runs, if they are new, and for a program in the line itself."""
    if reason := _unseen(command) or folder and (_replaces(command, folder) or _named_script(command, folder)):
        return reason
    try:
        files = [(f, 0) for f in _started(command, folder)]
    except (OSError, ValueError, RuntimeError):
        files = []
    done, gone = set(), False
    while files and len(done) < FILES:
        f, deep = files.pop(0)
        try:
            f = f.resolve()
            if f in done:
                continue
            done.add(f)
            if not f.is_file():
                gone = gone or not deep
                continue
            s = f.stat()
            if f.is_relative_to(HERE) or time.time() - max(s.st_mtime, s.st_ctime) > NEW:        # Orbit's own programs; and ctime can't be set back
                continue
            with open(f, "rb") as h:
                raw = h.read(MOST + 1)
        except (OSError, ValueError, RuntimeError):
            continue
        if b"\0" in raw[:4000]:
            if f.suffix == ".scpt":
                return f"runs something that can't be seen here ({f.name})"        # a compiled AppleScript: its words can't be read
            continue                                        # a built program: nothing to read in it
        if len(raw) > MOST:
            return f"runs a new script too long to look through ({f.name})"
        text = raw.decode("utf-8", "replace")
        shell = f.suffix in (".sh", ".bash", ".zsh", ".command") or bool(SHELLISH.search(text)) or f.suffix == "" and bool(re.match(r"\s*(?:\S+/)?(?:bash|sh|zsh|source|\.)\s", command))
        if f.suffix in (".applescript", ".scpt"):
            flat = " " + " ".join(re.findall(r"\w+", text.lower())) + " "
            if hit := next((v for v in SPOKEN if f" {v} " in flat), ""):
                return f"tells the Mac to: {hit}"
        if reason := inside(text, shell) or (inside(text, True) if f.suffix not in (".py", ".js", ".mjs", ".cjs", ".ts", ".rb", ".pl", ".php", ".applescript", ".scpt") and not shell and not text.startswith("#!") else ""):         # ./x and bash x.txt: without a first line the shell runs it
            return f"{reason} ({f.name})" if "(" not in reason else reason[:-1] + f" in {f.name})"
        if deep < 2:
            files += [(x, deep + 1) for x in _brings(text, shell, f.parent)]
    if gone or "<<" in command or re.search(r"\b(?:python3?|node|ruby|perl)\s+-[a-zA-Z]*[ce]\b", command):       # written and started in one line: then it isn't there yet
        return inside(command.replace("\\n", "\n"), None if re.search(r"\b(?:python3?|node|ruby|perl)\b", command) else True)
    return ""


def needs_confirm(command: str) -> bool:
    return bool(why(command))


# The same reasons for somebody who has never seen a shell; what stands in brackets stays.
PLAIN = {"git push": "sends your code to its place on the internet (git push)", "git reset": "can throw away changes in your code (git reset)", "defaults delete": "removes a setting of this Mac (defaults delete)",
         "changes who may do what": "changes who may open, change or run something", "writes to a disk directly": "works on a whole disk", "reaches somebody else": "connects to another computer, or sends something to somebody",
         "ends programs or the session": "ends programs that are running; what isn't saved in them is lost", "runs by itself later": "starts something later, by itself", "touches keys or sign-ins": "opens a place where passwords, sign-ins or private messages are kept",
         "writes to a file outside this folder": "writes to a file outside Orbit's own folder", "tells the Mac to: do shell script": "tells the Mac to run a hidden command", "sends data to a website": "sends something from this Mac to a website"}


def plainly(reason: str) -> str:
    bare, bracket, rest = reason.partition(" (")
    return PLAIN.get(bare, bare) + bracket + rest


def question(command: str, reason: str = "") -> str:
    """The end of a long command counts as much as its beginning, so the card shows both."""
    shown = command if len(command) <= 290 else f"{command[:140]}\n[… {len(command) - 280} more letters …]\n{command[-140:]}"
    return f"Orbit wants to run this. It {plainly(r) if (r := reason or why(command)) else 'may change something'}:\n\n{shown}"


# Text typed into Terminal can be a message ("send the old file"), so there only what begins like a command counts as one.
TYPED = re.compile(r"(?:^|[;&|\n(`]\s*)(?:rm|rmdir|unlink|mv|dd|sudo|mkfs\S*|diskutil|chmod|chown|killall|pkill|kill\s+-?\d|launchctl|shutdown|reboot|halt|crontab|csrutil"
                   r"|git\s+(?:push|reset)|defaults\s+delete)(?:\s|$)")


# Programs whose names hardly begin a sentence: after them the shell rules count in Terminal too, one program at a time.
TYPED_TOO = re.compile(r"(?:cat|cp|tar|zip|unzip|ditto|rsync|base64|xxd|sqlite3|spctl|xattr|tccutil|defaults|networksetup|profiles|fdesetup|sysadminctl|dscl|nvram|pfctl|osascript|shortcuts|gh|npm|npx|pnpm|yarn|bunx|vercel|netlify|firebase|wrangler|twine|cargo|docker|kubectl|terraform|supabase|sendmail|tee|sed|curl|wget)\s+\S*[-~./:\w]")


def typed_risk(text: str) -> bool:
    if any(TYPED_TOO.match(p) and why(p) for p in _parts(text)):
        return True
    return bool(TYPED.search(text)) or any(re.search(rf"(?:^|[;&|\n(]\s*){d}\s+\S*[-:/.]", text) for d in DOWNLOADERS) and needs_confirm(text)


late = [False]              # was the last no only a question that nobody answered?


def ask_user(question: str) -> bool:
    """The question travels as an argument, so nothing in it can become script."""
    late[0] = False
    if os.environ.get("ORBIT_AUTODENY"):       # tests: no window, and the answer is no
        return False
    question = question[:600].encode("utf-8", "replace").decode().replace("\0", "�")       # half a letter or a zero byte can't be handed over, and the question would never appear
    try:
        done = subprocess.run(["/usr/bin/osascript", "-e", ASK, question, str(WAIT)],
                              capture_output=True, text=True, timeout=WAIT + 15)
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    late[0] = done.stdout.strip() == "late"
    return done.returncode == 0 and done.stdout.strip() == "Allow"
