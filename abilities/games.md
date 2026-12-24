# Games
words: game, games, play game, chess, solitaire, wordle, sudoku, puzzle, 2048, snake, dino, tetris, crossword, minesweeper, steam, لعبة, العاب, ألعاب, العب, نلعب, شطرنج, سوليتير, سودوكو, الغاز, ورق

Allowed: alone, against the computer, or against Dev himself. Against people online, ranked, or for money: no, that is cheating there; say so plainly
and offer to talk it through afterwards or play the computer instead.

Turn by turn: play_turn
- One screenshot to find the board's corners exactly (zoom on two of them). Then every turn is one call:
  play_turn(region=[x0,y0,x1,y1], grid="8x8", moves=["e2e4"], wait=20). It tells which squares changed and shows the board.
- Black at the bottom: black=true. A move that changed nothing was not legal, or the corners are off: look, don't repeat it.
- Chess.app (built in, against the computer; its board is seen at an angle: use View to flatten it [unverified], else click squares from a screenshot)
  or lichess.org > Play with the computer, with opponent="computer".
  Keep the position in text (FEN) and update it each turn. Before every move: what does his move threaten, is my piece safe there,
  checks and captures first. Develop, castle, don't hang pieces. A promotion shows a picker: one more click.
- 2048: grid "4x4", moves=[{"key":"left"},{"key":"down"}]. Biggest tile in a corner, up only when nothing else goes. A few moves per call, then look.
- Wordle-like: moves=[{"type":"crane"},{"key":"return"}], wait=3. Keep the list: green at its place, yellow elsewhere, grey out. No letter known out is used again.
- Sudoku: read all numbers first, solve it with a few lines of Python, then type cell by cell. Minesweeper: only safe cells; a flag: the click tool with button=right.
- Solitaire: from -> to with "drag": true, or a double click to send a card up. Open face-down cards first.
- Crossword, trivia with Dev: let him answer first, give hints.

Fast ones: react_keys and hold_keys
- Dino run (chrome://dino): a thin tall spot about 90-140 px before the dinosaur at the height of a cactus, not the ground line:
  react_keys(rules=[{"region":[..],"when":"dark","key":"space","hold":0.05,"rest":0.25}], seconds=60, start_key="space"). It turns to night later: "change" then
  doesn't help; use "light" for a second round. Hit too early: spot closer. Too late: farther.
- Rhythm and tap games: one rule per lane, "color" with the note's colour, spot on the line.
- Walking and jumping: hold_keys("right 1.5, right+space 0.4, right 1").
- The game must be in front with the focus: one click in it first. Keys do nothing: click its canvas.
- Real 3D and shooters: too fast and too rich for this. Say so honestly; you can read menus, settings and quests to him.

Playing with him: he plays, you comment, sparingly; a tip only if he asks. Lose with charm. Don't end his game, buy coins, or accept offers.
It worked when the score or the board says so.
