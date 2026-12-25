# Third-party notices

## The orb

`orb.py` started from the chatcn Voice Orb, © 2026 Aaditya Chowdhury. It is **not open source and not covered by Orbit's AGPL**. The pictures of the orb in `docs/` were made with it. See [licenses/CHATCN-NOTICE.md](licenses/CHATCN-NOTICE.md).

## The echo filter

`native/speexdsp/` holds the echo canceller of [SpeexDSP](https://speex.org) 1.2.1 by Jean-Marc Valin and others, unchanged. It is under the BSD license in `native/speexdsp/COPYING`.

## Python

Setup downloads Python from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) into Orbit's own folder. It is under the Python Software Foundation license.

## Optional software

`./setup.sh --voice-notes` installs BlackHole by Existential Audio, and WhatsApp if you want it. Neither is included in Orbit; each has its own license.

Setup also downloads ffmpeg through the `imageio-ffmpeg` package. It is a separate program under its own license (GPL).

## Models

No model weights are included. `install.py` downloads them from their publishers under their own licenses. In particular, the memory search model is covered by the Gemma terms of use. The optional picture model, FLUX.2 klein 4B, is under Apache 2.0.
