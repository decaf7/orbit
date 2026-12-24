# Downloading and installing
words: download, install, dmg, zip, pkg, app, program, software, update app, homebrew, brew, uninstall, remove app, حمل, تحميل, نزل, تنزيل, ثبت, تثبيت, برنامج, تطبيق, احذف برنامج

An app he asked for
1. Is it here already? ls /Applications | grep -i name.
2. In the App Store only: open "macappstore://search.itunes.apple.com/WebObjects/MZSearch.woa/wa/search?q=NAME" [unverified] or the store's search; he presses Get and signs in.
3. The official file, without hunting through pages: brew info --cask --json=v2 NAME | jq -r '.casks[0]|.url,.sha256,.version,.homepage'
   gives the maker's own address and checksum (checked here). Not sure of the NAME: brew search --cask words.
4. download(url, sha256=...) unless sha256 is "no_check". It runs by itself; go on talking.
5. When it is there: install_app(path). Read the maker in the answer: is it the real one?
6. Clean up: `trash` the .dmg/.zip you downloaded yourself. Then open the app if he wanted to use it.
Or in one go: brew install --cask NAME, in a background job. If it asks for a password: stop, he does that one.
Command line tools: brew install NAME.

From a website
- The maker's own domain, not softonic, uptodown, "free download" pages or ads above the results.
- Mac, Apple silicon / arm64 / M-series. "Universal" is fine. Intel/x64 only when there is nothing else.
- Stable, not beta or nightly, unless he asks.
- GitHub: https://api.github.com/repos/OWNER/REPO/releases/latest lists the files; take arm64 or universal .dmg, else .zip.
- The link is behind a button: elements("Download"), or press it and see downloads().

Other files
- download(url, name="what he'd call it"). open_after only for documents, pictures, music, video.
- A "web page, not the file" answer: open the page and find the real link.
- Browser downloads show up in downloads() too. To hear when one is done: tell_me_when(event="download").

When it is refused
- install_app says unsigned, broken, or not checked by Apple: tell him in one sentence and stop. No right-click trick, no xattr, no
  spctl, no "Open Anyway" from you. If he still wants it, that switch is his.
- .pkg: needs his password; it is only opened for him.
- Never cracked apps, key generators, torrents of films or programs, or a video ripped from a streaming site. Offer the free or official way.

Removing an app: quit it, then trash "/Applications/NAME.app". Its data in ~/Library stays unless he says so; name the folders first.
