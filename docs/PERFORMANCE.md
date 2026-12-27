# Performance and limits

What I measured, how, and what doesn't work well yet.

## Speed and memory

Everything here is from one Mac: M4 Pro, 24 GB, macOS 27.3. Both versions did the same work one after the other on 27 December 2026, with the real voice, listener and quick brain, but without real apps, a microphone or Claude. It was one round, on battery, so small differences can be chance. 0.3.2 and 0.3.3 changed nothing in these parts, so I didn't measure them again.

| What | 0.3.0 | 0.3.1 |
|---|---:|---:|
| First sound of the voice | 0.20 s | 0.19 s |
| Answer of the quick brain, typical | 47 ms | 34 ms |
| Careful listener, one sentence, typical | 0.21 s | 0.22 s |
| Hearing, deciding and the first sound together | 0.47 s | 0.44 s |
| English voice ready after opening | 2.7 s | 1.6 s |
| Memory of the voice, both languages, at rest and at its highest | 1.8 and 2.8 GB | 1.8 and 2.6 GB |
| Memory of the quick brain | 0.97 GB | 0.74 GB |
| Memory of the careful listener | 2.6 GB | 2.5 GB |
| All three together, when nobody talks | 5.4 GB | 5.0 GB |
| All three together, while you two talk | 5.4 GB | 5.1 GB |
| Processor, when nobody talks and while you two talk | 0 and 16 % | 0 and 14 % |
| Graphics chip, when nobody talks and while you two talk | 0 and 15 % | 0 and 15 % |
| Processor and graphics chip, while Orbit only listens | 3.9 and 4.2 % | 5.4 and 5.9 % |

100 % of the processor is one core. The numbers are for these three parts. The rest of Orbit was not measured. While Orbit only listens, the new version used more in this round. The Mac was not quiet at that moment, so I have to measure it again.

**In real use it is slower than this table,** because it leaves out Claude, the pause at the end of your sentence and second listening. In one real session with 0.3.1, 20 sentences and 14 answers aloud, the first word came after 3.3 seconds in the middle, and 8 answers took longer than 3 seconds. Two simple orders took 0.6 and 1.0 seconds.

**Other Macs are calculated, not measured.** On an M1, the voice should need 0.9 to 1.4 seconds to begin. A trial on my Mac, with the voice slowed down to a third, was worse: a short sentence began after about 2 seconds, a long answer after about 4, with pauses of up to 2.5 seconds. 0.3.0 did about the same there. On a very full Mac with 16 GB, a typical sentence waits up to 0.4 seconds for parts that had left the memory, before it was none. One in ten waits 0.4 to 1.9 seconds, before 1.9.

**How many orders end right.** Typed sentences and pretend apps, on 27 December 2026:

| Set | Ended right | Went to Claude | Done wrong |
|---|---:|---:|---:|
| 300 everyday sentences, some of them no order | 272 | 27 | 1 |
| 330 harder ones: hints, misheard words, several steps, things she must not do | 248 | 79 | 3 |

In the first set, one sentence that was no order still did something.

<details>
<summary><b>Older measurements with the real Claude, not repeated for this version</b></summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="numbers-dark.svg">
  <img src="numbers-light.svg" width="100%" alt="Measured before version 0.3.1: less than 1 ms to understand a simple command, 0.2 s to the first sound of the voice, 0.9 s to the first reaction and 1.1 s until a typical request is done. Everyday orders done without Claude: 98%. Real requests done right: 146 of 149.">
</picture>

Measured early on 25 December 2026, before version 0.3.0 was finished. The apps were pretended, the answers came from the real Claude Sonnet 5.6. The quick brain was not used.

| 149 requests of all kinds | Result |
|---|---:|
| Right | 146 of 149 |
| First reaction (a nod, a word or the first step), typical | 0.9 s |
| First reaction within 1 second | 93% |
| Done, typical | 1.1 s |
| Done within 4 seconds | 95% |
| Slowest, finding one web page | 16.6 s |

| Simple orders without Claude | Result |
|---|---:|
| Everyday orders done at once | 5,971 of 6,101 (98%) |
| The wrong thing done | 0 |
| Trick sentences she should not act on, but did | 0 of 4,836 |
| Time to understand one | under 1 ms |

These numbers leave out the time you speak, the short wait until she is sure you have finished, and real apps that load slowly. In everyday use of an earlier build, the first spoken word came typically 4.0 seconds after people stopped talking, and between 2.4 and 9.7 seconds in most cases. I have not measured that again.

</details>

To see the times on your own Mac, run `.venv/bin/python -I report.py` in Orbit's folder. It puts a text file on your Desktop, with numbers and without your words.

## How Orbit is tested

I have more than 300 test programs. They are not in this repository, so you can't run them and have to take my word for it. They use pretend apps, pretend sound and pretend memory pressure, and compare what Orbit did with what she should have done. Some use the real voice, listener and quick brain. Separate sets of sentences, kept away from the work on the code, measure how many orders end right. A few things were tried in real apps. On the code of this version, 325 passed and none failed. Seven more open windows of their own and were left out of that run.

## Known limits

| Limit | What I know |
|---|---|
| **Only one Mac** | Everything was measured on an M4 Pro with 24 GB. This version has never run on a real Mac with 16 or 8 GB, nor on an M1. What I say about them is calculated, or simulated on my Mac |
| **Updating from 0.3.0** | Tested with pretend installations and pretend downloads. A real update has not been done yet |
| **The setup window** | Its steps are tested, but nobody has set up a brand-new Mac with it yet |
| **She asks more often** | In my list of 944 everyday commands and buttons, 122 were asked about or refused when I last counted, in 0.3.0 93 |
| **She can misunderstand you** | In my test with 149 real requests, 3 went wrong. Asked to write a birthday wish "here", she answered with the wish and didn't type it |
| **Words that sound alike** | "Close" and "plus", or "close it" and «خلاص». Two listeners help, but not every time |
| **Other voices in the room** | A TV, a phone or another person can be taken for you. Only the sound of your own Mac is removed |
| **Loud, long noise** | A noise that comes exactly when she wants to speak can hold her answer back. This happened in 4 of 2,400 simulated conversations. Say it again |
| **Drawings are simple** | She draws by hand, stroke by stroke. She can't make photos or AI pictures. How good her drawings of people and animals are, I haven't tested in this version |
| **Some tasks are slow** | In my test of 25 December, sending a chat message or circling something took 8 to 10 seconds, and finding one exact web page 17 |
| **The first sentence after a rest** | The voice leaves the memory when it isn't used and needs about 1.5 seconds to come back |
| **The Arabic voice** | It sometimes says a word strangely. I looked everywhere, and I think it is the best free one there is |
| **Apps and sites change** | After an update she may click the wrong thing or not find a button. Say "stop" and use the name on the button |
| **Not tried for real** | Searching in Notes and Mail, a search on Amazon, and being heard in a real call |
