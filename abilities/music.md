# Music and podcasts
words: music, song, spotify, apple music, playlist, album, artist, podcast, radio, shuffle, repeat, موسيقى, اغنية, أغاني, سبوتيفاي, قائمة, البوم, بودكاست, فنان, شغل اغنية

What is on: now_playing(), or player("status", app="Spotify"). Pause, next, previous, seek: player(...).

Spotify (answers to commands; not on this Mac: https://open.spotify.com in the browser, by its buttons)
- Play something exact: osascript -e 'tell application "Spotify" to play track "spotify:track:ID"' ; also spotify:album:ID, spotify:playlist:ID, spotify:artist:ID.
- The ID: WebSearch "NAME ARTIST site:open.spotify.com"; https://open.spotify.com/track/ID becomes spotify:track:ID.
- No ID: open "spotify:search:WORDS" with %20 between the words, NEVER "+" (Spotify writes the + into its search box). Or in its window: Cmd+K, type the
  words with spaces the way a person does, Return. Wait for the results, press the play button of the first right one. Look at the
  artist: covers and karaoke versions often come first.
- osascript -e 'tell application "Spotify" to set sound volume to 40' (0-100, only Spotify) ; set shuffling to true ; set repeating to true
- Liking, queue, making a playlist: no commands; use its buttons and right-click menus.
- Free account: only shuffle, and ads. Say so instead of trying again and again.

Music app
- Own library: osascript -e 'tell application "Music" to play (first track whose name contains "WORDS")' ; play playlist "NAME"
- Apple Music catalogue: open "music://music.apple.com/sa/search?term=WORDS" [unverified], then press.
- Position, volume, shuffle: set player position to 60 ; set sound volume to 40 ; set shuffle enabled to true

YouTube Music: https://music.youtube.com/search?q=WORDS . Podcasts: the Podcasts app's search, or Spotify.

Which one: what he used last or what is open; for a song not in one, try the other.
Mood wishes ("something calm"): pick a well-known playlist yourself, start it, name it in three words. Don't ask.
A song he hums or half remembers: search the words in quotes plus "lyrics" / "كلمات".

It worked when now_playing() names the right song by the right artist. Say the name once, then leave the music alone.
