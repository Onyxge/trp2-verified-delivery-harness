# Session 2 slides

- `Session-2-MCP-Clients.pptx`: the deck (23 slides, sections "Teaching session" and "Demo", speaker notes on every slide).
- `../SPEAKER-NOTES.md`: the same notes, printable.

The deck is built on the Week 1 deck (`prompt-caching-tutorial-1.pptx`), so its theme, frame and logos match. To rebuild after editing the slides or the notes:

```bash
python notes.py notes.json ../SPEAKER-NOTES.md
python build.py <week-1-deck>.pptx Session-2-MCP-Clients.pptx notes.json   # needs python-pptx and the 10 Academy logo as image3.png
```

The `file:line` references in the slides and notes match the demo code as of 17 Dec 2026. Re-check them if the code changes.
