# Notes, Obsidian and reminders
words: note, notes, obsidian, vault, write down, journal, list, todo, shopping list, reminder, markdown, ملاحظة, ملاحظات, اوبسيديان, اكتب عندك, سجل, قائمة, مهام, تذكير, مشتريات

Which: "note this" = Apple Notes unless he works in Obsidian or says so. Something due = reminders_app or remind_me. A fact about him you should
know later = remember.

Apple Notes (scriptable; the text is HTML, the first line is the title)
- New: osascript -e 'tell application "Notes" to make new note with properties {body:"<h1>Shopping</h1><ul><li>Milk</li><li>Dates</li></ul>"}'
- In a folder: tell application "Notes" to make new note at folder "Work" with properties {...}
- Find: name of notes whose name contains "Shopping" ; read: plaintext of note "Shopping"
- Add to one: set body of note "Shopping" to (body of note "Shopping") & "<div>Bread</div>"
  Notes with pictures, drawings, tables or ticks: don't set the body, that can lose them. Open it (show note "Shopping"), Cmd+Down, type.
- Real tick boxes: only by hand, Cmd+Shift+L on the line.
- Locked notes: his password, his job.

Obsidian (only if it is on this Mac; vault: ask or look for it)
- A note is a .md file: write or append it with Bash, Obsidian shows it at once. That is quicker than its window.
- Look first where such notes live: ls the vault, grep -ril "word" --include="*.md" . Fit in: his folders, his style, [[links]], tags he already uses.
- Never write inside .obsidian. Never over an existing note: append, or a new name.
- Show it: open "obsidian://open?vault=NAME&file=Folder%2FNote" ; search: obsidian://search?vault=NAME&query=word [links unverified]
- Front matter between --- lines stays the first thing in the file.

Freeform or Stickies: only by hand.

Writing it down
- His words, tidied: no "um", nothing added. Numbers, names and dates exactly; unsure of a name: say it back.
- Long talk: a title, three to seven points, what is to be done at the end with who and when.
- Lists: one thing per line.

It worked when you read the note back (plaintext of note, or cat) and the new line is there. Say where it is in a few words.
