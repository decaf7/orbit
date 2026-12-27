# Images, PDFs, sound and video files
words: image, picture, photo, screenshot, pdf, preview, crop, resize, convert, compress, merge pdf, sign, ocr, video file, gif, ffmpeg, trim, mp3, mp4, صورة, صور, لقطة, بي دي اف, قص, صغر, حول, اضغط الصورة, ادمج, وقع, مقطع

Always write a new file beside the old one; never change the original. Tell him the new name.

Pictures: sips (built in)
- Facts: sips -g pixelWidth -g pixelHeight a.jpg
- Longest side 1600: sips -Z 1600 a.jpg --out b.jpg ; format: sips -s format jpeg -s formatOptions 80 a.png --out b.jpg
  (writes jpeg, png, heic, avif, tiff, gif, pdf, icns; it reads webp and svg but can't write them)
- Crop from the middle: sips -c HEIGHT WIDTH a.jpg --out b.jpg ; turn: sips -r 90 ; many: a for loop into a new folder.
- Remove the background: Preview > Tools > Remove Background, or right-click > Quick Actions in Finder.
- Screenshot to a file: screencapture -x ~/Desktop/name.png ; one area: -R x,y,w,h (screen points).
- Text from a picture on screen: read_screen.

PDF
[if pdftotext]
- Text: pdftotext -layout a.pdf - | head -100
- Pages as pictures: pdftoppm -r 150 -png a.pdf page
- Join: pdfunite a.pdf b.pdf out.pdf ; take apart: pdfseparate -f 2 -l 5 a.pdf page-%d.pdf
[end]
- Text with macOS alone: osascript -l JavaScript -e 'ObjC.import("PDFKit"); function run(a){const d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0])); return ObjC.unwrap(d.string).slice(0,6000)}' /full/path/a.pdf
  Empty = a scan: open it and read_screen page by page.
- Join by hand: Preview, View > Thumbnails, drag the pages of one into the other.
- Smaller, fill in, notes: Preview (Export, Quartz filter "Reduce File Size"; look at it, it can get ugly).
[if /Applications/PDFgear.app]
- PDFgear is here too, for all of that.
[end]
- Web page to PDF: Cmd+P in the browser, Save as PDF.
- Signing with his signature: only when he asks for that document; he checks it before it goes anywhere.
- A password on it: he types it. No removing of passwords.

Video and sound: ffmpeg (it came with you); -n never overwrites; long ones in a background job
- Cut without loss: ffmpeg -n -ss 00:01:00 -to 00:02:30 -i in.mp4 -c copy out.mp4 (starts at the nearest key frame)
- Smaller, fast on this chip: ffmpeg -n -i in.mov -c:v hevc_videotoolbox -q:v 55 -tag:v hvc1 -c:a aac out.mp4
- Sound only: ffmpeg -n -i in.mp4 -vn -c:a libmp3lame -q:a 2 out.mp3
- GIF: ffmpeg -n -ss 3 -t 4 -i in.mp4 -vf "fps=12,scale=480:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" out.gif
- Facts: ffmpeg -hide_banner -i in.mp4 (it ends with "At least one output file", that is no fault). No films with copy protection.
Quick trim by hand: QuickTime Player, Cmd+T.

It worked when the new file exists, has a sensible size (ls -lh), and one look at it (or at one frame) is right.
