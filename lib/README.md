# Shared Rhino helpers

Scripts that run **inside Rhino** through `run_python`. Rhino executes them from the library's copy on the PC, with their inputs passed as globals:

```python
P = r"C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\creative-skills\lib\rhino_capture.py"
exec(compile(open(P).read(), P, "exec"), {"__rhino_doc__": __rhino_doc__, "ARGS": {"view": "ARRIVAL 02", "out": r"...\check.png"}})
```

Every script prints a one-line `RESULT {...}` JSON summary at the end, so the agent can parse what happened.

| Script | Does |
|---|---|
| `rhino_capture.py` | Capture a named view (or the current view) to PNG in a chosen display mode at N× scale, waiting for textures to load, then restore the user's view, display mode and selection |
| `rhino_layers.py` | Create a layer path with colour, print colour, print weight and linetype; never renames or deletes |
