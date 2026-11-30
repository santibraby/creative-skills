# Forma Rosa host notes

Read this before any skill in this library, and before every vendored Arch Studio Rhino skill (`rhino-*`). It maps their assumptions to how Forma Rosa actually works.

## How we connect

- **Claude runs in the cloud** (the Claude app / claude.ai), linked to the studio PC through the Claude desktop app. Tools whose names start `mcp__remote-devices__` reach the PC: a shell (`device_bash`, a Linux VM with the connected folders mounted under `$HOME/mnt/`), file transfer (`device_stage_files` / `device_commit_files`), and Rhino.
- **Rhino 9 on Windows**, MCP server started with `MCPStart` (port 10500). Its tools appear as `mcp__remote-devices__Rhino_MCP_Platform__run_python`, `list_slots`, `save_doc`, etc. The slot name (`aardvark`, `armadillo`, ...) changes every time Rhino restarts: call `list_slots` first, every session.
- **Blender** (when open) is reached through `mcp__remote-devices__Blender__execute_blender_code`.
- If no `mcp__remote-devices__` tools are present, the PC is not linked: say so, do what the cloud workspace can, and ask the user to open the chat in the desktop app.

## Where things are

| What | Path Rhino sees (Windows) | Path in `device_bash` |
|---|---|---|
| Studio root | `C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\` | — |
| Rhino folder | `...\_CREATIVE Rhino\` | `$HOME/mnt/_CREATIVE Rhino/` |
| **This library** | `...\_CREATIVE Rhino\_Agents\creative-skills\` | `$HOME/mnt/_CREATIVE Rhino/_Agents/creative-skills/` |
| Rhino lessons | `...\_CREATIVE Rhino\_Agents\rhino-lessons\` | `$HOME/mnt/_CREATIVE Rhino/_Agents/rhino-lessons/` |
| Studio rules | `...\_CREATIVE Rhino\_Agents\AGENTS.md` | `$HOME/mnt/_CREATIVE Rhino/_Agents/AGENTS.md` |
| FLORA folder | `...\_CREATIVE Flora\` | `$HOME/mnt/_CREATIVE Flora/` |

Rhino folder contract: `_Agents/`, `_Projects/P_<YY.NN - CLIENT - PROJECT>/`, `_Assets/A_<project>/` + `_Assets/_shared/{Blocks,Materials,Textures,Grasshopper}`, `_Outputs/O_<project>/{To Blender,To Flora,FINALS}` + `_shared/`. Project names are `YY.NN - CLIENT - PROJECT`, never abbreviated.

## The git copy and pushing to GitHub

- **Git working copy (source of truth for GitHub):** `C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_TECH PushBlender\` (`$HOME/mnt/_TECH PushBlender/` when that folder is connected). Its remote is `https://github.com/santibraby/creative-skills.git`.
- **Runtime copy:** `_CREATIVE Rhino\_Agents\creative-skills\` (Rhino's `PushBlender` alias and the Blender add-on point here).
- When a skill changes, write the same file into **both** copies (check with `md5sum`), then the user double-clicks **push.bat** in `_TECH PushBlender` (commits everything, pushes; Git for Windows signs in through the browser). Do not run git from the device shell: it cannot delete its own lock files there.

## Copying files to the PC

`device_commit_files` can write a stale earlier version when the same staged file name is committed again. Stage each update under a new name (e.g. `addon_v030.py`) and check the PC copy afterwards (`md5sum` in `device_bash` against the cloud copy). After changing the Blender add-on, copy it into Blender's add-ons folder and re-enable it (remove it from `sys.modules` first); `addon_install` may keep the old one.

## Reading a skill

Read `SKILL.md` files with `device_bash` (`cat`) from the PC copy, or from a clone of the GitHub repo in the cloud workspace — not through `run_python`, which is slower. The cloud clone and the PC copy must be the same version; when they differ, the PC copy wins for script paths.

## Arch Studio skills (`rhino-*`) in our setup

These were written for Claude Code running on the same machine as Rhino, with the plugin installed and a startup hook. Translate as follows:

- **"The installed plugin's folder" / "the folder this file is in"** = the PC library path above. Build every script path from it, with Windows separators, e.g. `C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\creative-skills\skills\rhino-bom\scripts\as-bom.py`. Rhino `exec`s the script from that path, so the file must exist on the PC.
- **Lessons folder** (`AS_LESSONS_DIR`) = `C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\rhino-lessons`. There is no startup line; always pass this path explicitly.
- **No startup hook, no Git for Windows needed.** Ignore every instruction to tell the user to install Git for Windows or to start a new panel session. Start from `skills/as-rhino-index.md`.
- **Slash names:** the files say `/as:rhino-...`; in this library they are `/fr:rhino-...` when installed as a plugin. In the Claude app, just name the skill.
- **Hosted Arch Studio MCP** is not used here; skip those checks.
- **Professional review markers** (`rules/professional-disclaimer.md`) apply to code, zoning or structural statements only; our event and spatial work rarely triggers them.

## Studio rules that override any skill

1. **Ask before running a script in the user's open model** unless they said to go ahead for this task. Read-only checks are fine.
2. **Never drive the user's screen** (screenshots, clicks) to watch them work. Check work with `Rhino.Display.ViewCapture` saved to `_Outputs/O_<project>/` and read the file.
3. **Add first, verify, then delete.** When replacing geometry: add the new objects, confirm they exist and count them, then delete the old ones. Use fresh attributes per object. Log before/after counts.
4. **Never close the user's curves or move their geometry** unless asked. Objects the user drew are unnamed; objects we generate get a `Name`, so we can always tell them apart.
5. **Restore the user's view** (projection, display mode, named view) after any capture.
6. **Save only when asked**, with `save_doc` to the path the user names or the document's own path.
