# Files and Finder
words: file, folder, finder, move, copy, rename, delete, trash, organize, tidy, sort files, desktop, zip, unzip, large files, disk space, storage, usb, airdrop, ملف, ملفات, مجلد, فولدر, انقل, انسخ, سم, احذف, رتب, سطح المكتب, مساحة, ضغط

Find
- find_files(name, kind, days, folder), or mdfind -onlyin ~/Documents "words"; by name: mdfind -name "words".
- "The one I just downloaded": downloads(). "This file": osascript -e 'tell application "Finder" to get POSIX path of (selection as alias)'
- Newest first: ls -lt ~/Desktop | head

Show and open
- open -R path shows it in Finder; open path opens it; open -a "Preview" path picks the app. qlmanage -p blocks the shell: don't.

Do (Bash is faster and surer than dragging)
- mkdir -p, cp -Rn, mv -n (n = never over another file). Quote every path; names with spaces and Arabic are normal here.
- Many files: list what would go where, count, do it, count again. Nothing may go missing. More than about 20, or not plainly what he
  meant: tell him the plan in one sentence first.
- Rename many: show two examples of new names, then do it. Keep the endings.
- Delete: `trash path ...` only. Emptying the Trash is his.
- Back again: mv back, or from ~/.Trash. Remember what you moved until he is happy.

Tidy a folder: by type or by project, few folders (Pictures, Documents, Installers, Archives), never touch folders that hold a project
(.git, package.json, .xcodeproj, node_modules).

Zip: ditto -c -k --sequesterRsrc --keepParent folder out.zip ; unzip: ditto -x -k in.zip folder/ ; .7z and many .rar: tar -xf file -C folder/
[if /Applications/Unzip - RAR ZIP 7Z Unarchiver.app]
.rar/.7z also: open with the Unzip - RAR ZIP 7Z Unarchiver app.
[end]
[if unar]
.rar/.7z also: unar -o folder file
[end]

Space: df -h / ; du -sh ~/* 2>/dev/null | sort -h | tail ; big files: mdfind "kMDItemFSSize > 1000000000". Report the three biggest, let him choose.
Tags, sharing, AirDrop: Finder's right-click menu. AirDrop only to the person he named; he confirms on the other device.
iCloud file with a cloud icon: opening it fetches it first; wait.

macOS says "Operation not permitted": that folder needs his permission in Privacy & Security > Files and Folders. Tell him; don't go around it.
It worked when ls shows the files at the new place and the number is right.
