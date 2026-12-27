# Third-party notices

## The orb

`orb.py` started from the chatcn Voice Orb, © 2026 Aaditya Chowdhury. It is **not open source and not covered by Orbit's AGPL**. The pictures of the orb in `docs/` were made with it. See [licenses/CHATCN-NOTICE.md](licenses/CHATCN-NOTICE.md).

## The echo filter

`native/speexdsp/` holds the echo canceller of [SpeexDSP](https://speex.org) 1.2.1 by Jean-Marc Valin and others, unchanged. It is under the BSD license in `native/speexdsp/COPYING`.

## Python

Setup downloads Python from [python-build-standalone](https://github.com/astral-sh/python-build-standalone) into Orbit's own folder. It is under the Python Software Foundation license.

## Optional software

Setup installs BlackHole by Existential Audio unless you switch voice messages off, and Orbit can fetch WhatsApp or Spotify when you ask for it. None of them is included in Orbit; each has its own license.

The Python packages named in `requirements.txt`, `constraints.txt` and `constraints-voice.txt` are downloaded by setup from PyPI. None of them is included in Orbit, and each keeps its own license: most are under MIT, BSD or Apache 2.0, pynput is under the LGPL 3.0.

Setup also downloads ffmpeg through the `imageio-ffmpeg` package. It is a separate program under its own license (GPL).

## Voices

`voices/` holds two short clips of invented voices, made with [VoxCPM2](https://huggingface.co/openbmb/VoxCPM2) by OpenBMB (Apache 2.0).

## Models

No model weights are in this repository. The quick brain, a file of Orbit's own release, is a changed version of [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B), © Alibaba Cloud, under Apache 2.0: trained further for Orbit's commands and stored with fewer bits. Its license is inside the download. `install.py` downloads all other models from their publishers under their own licenses. In particular, the memory search model is covered by the Gemma terms of use. The optional picture model, FLUX.2 klein 4B, is under Apache 2.0.
