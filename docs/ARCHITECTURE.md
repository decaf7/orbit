# Architecture

Goal: Orbit should feel like talking to a quick, warm person who has hands on the Mac.

`app.py` connects the parts; `orbit.py` holds the behaviour. Parts exchange small event dictionaries.

## From voice to action

1. `native/orbit-ear` captures the microphone with Apple voice processing, which removes sound the Mac is playing.
2. `vad.py` detects speech, `native/orbit-hear` produces live words in both languages, and `turn.py` estimates whether the speaker has finished.
3. `ears.py` emits one `turn` or `dropped` event for every `speech_start`. A dropped event includes the reason.
4. `dialogue.py` decides what a turn means given what Orbit is doing: a stop, a correction, a new request or talk to ignore.
5. `instant.py` matches simple commands. If any clause is not understood, the whole sentence goes to the mind.
6. `mind.py` keeps one long-lived Claude Code process, which can be steered or interrupted mid-task.
7. `mac_mcp.py` gives the mind its Mac tools. `mouth.py` speaks sentences while the rest is still being written.

## Processes

| Process | Why it is separate |
|---|---|
| `app.py` | Main process |
| `overlay.py` | Drawing never blocks listening or speaking |
| `mouth_server.py` | Voice models have their own Python environment |
| `second_server.py` | A slower, more accurate recogniser for unclear words |
| `mac_mcp.py` | Started by Claude Code as an MCP server |
| `native/*` | Swift helpers for Apple's audio and speech frameworks |

## Data

Settings, memory, logs, models and any voiceprint live in `~/.orbit`, outside the source tree. Tests set `ORBIT_HOME` to a temporary folder so that they do not touch it.
