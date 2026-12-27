# Documents, sheets and slides
words: document, word, pages, numbers, excel, sheet, spreadsheet, table, chart, keynote, powerpoint, slides, presentation, google docs, google sheets, report, letter, cv, formula, مستند, وورد, اكسل, جدول, شيت, عرض, بوربوينت, شرائح, تقرير, خطاب, سيرة, معادلة

[if /Applications/Pages.app]
Here: Pages, Numbers, Keynote.
[end]
[if /Applications/Microsoft Word.app]
Here: Microsoft Word, Excel, PowerPoint.
[end]
Use what the file is in, or what he names. No app for it here: say so, TextEdit opens .docx and .rtf.

Quickest first
1. A whole new document from text: write HTML with headings, lists and tables, then textutil -convert docx in.html
[if pandoc]
   or better: pandoc in.html -o out.docx (it is here; it also makes .pptx from Markdown, each ## a slide).
[end]
   Open the result. Real heading styles come along, better than bold lines typed by hand.
2. A sheet: write a .csv (UTF-8 with BOM for Arabic in Excel) and open it, or build it by script below, with formulas not typed results.
3. Changing the open one: AppleScript, below. 4. Clicking: last.

Numbers
  tell application "Numbers" to tell table 1 of active sheet of front document
    set value of cell "B2" to 120 ; set value of cell "B5" to "=SUM(B2:B4)" ; add row below last row
  end tell
  Read all: value of cells of used range. Make a chart: select the cells, Insert > Chart (no script for charts).
Excel: tell application "Microsoft Excel" to set value of range "B2" of active sheet to 120 ; formula of range "B5" to "=SUM(B2:B4)"
Pages: set body text of front document to "..." ; paragraph style: click the paragraph, then the style in the sidebar.
Keynote: make new slide at end of slides of front document with properties {base layout: slide layout "Title & Bullets" of front document} ;
  set object text of default title item of current slide to "..." ; the same for default body item. [layout names depend on the theme; ask for: name of slide layouts]
Google: https://docs.new , https://sheets.new , https://slides.new (his login). Type with type_text; headings Cmd+Option+1..3, bold Cmd+B, link Cmd+K. It saves itself.

Export: tell application "Pages" to export front document to POSIX file "/path/x.pdf" as PDF (Numbers and Keynote the same; also as Microsoft Word / Excel / PowerPoint).

Look
- One font, two sizes of heading, room between parts. Arabic: right to left and right-aligned; numbers in columns right-aligned; dates in one form.
- Slides: one thought each, under about 25 words, title says the point.
- Never invent figures, names or sources. What is missing gets a clear [ ].

Save with a real name where he asked: save front document in POSIX file "...". Never over an old version: add a date or "v2".
It worked when the file exists and a picture of the first page looks right: zoom in once, check line breaks and Arabic direction.
