# Milady costume for ReSkate

Scripts and a step-by-step recipe for turning a rigged Milady model into a **full-body costume** for
[skate.](https://store.steampowered.com/app/3354750/skate/) running on the ReSkate mod platform.

![In game](docs/ingame.png)

This repo contains **no model, no game files and no ReSkate Studio**, only the tools and instructions.
You bring your own copy of the model (see [Model](#model)) and your own game.

- [Getting skate. and ReSkate](#getting-skate-and-reskate) (beginner tutorial)
- [Building the costume](docs/BUILD.md) (the full recipe)
- [What's in here](#whats-in-here)

---

## Getting skate. and ReSkate

skate. is free to play, and ReSkate is a free fan-made launcher that adds mods, offline play and
community servers. ReSkate is **not** affiliated with EA or Full Circle.

1. **Get skate. on Steam.** Install Steam, then add skate. (free) from its
   [store page](https://store.steampowered.com/app/3354750/skate/). You need it in your Steam library.
2. **Download ReSkate.** Get the launcher from the project page:
   [ReSkate on ModDB](https://www.moddb.com/mods/reskate). Only use official sources.
3. **Put it in its own folder.** Extract `ReSkateLauncher.exe` (and `ReSkate.dll`) into a **new, empty
   folder**, not inside Steam's skate. folder.
4. **Run the launcher** and follow its setup. It prepares a game copy on the build ReSkate supports,
   so it can differ from the version Steam has installed.
5. **Install mods.** Use the launcher's mod browser, or browse the
   [ReSkate community on Thunderstore](https://thunderstore.io/c/reskate/). Installed mods live in the
   `Mods` folder inside your ReSkate folder.
6. **Play.** Start the game from the ReSkate launcher (not from Steam).

### Installing a costume someone gave you

Copy the whole mod folder (for example `Milady_Costume`, including the hidden-looking
`.reskate-studio-patch` file, the `Win32` folder and `layout.toc`) into ReSkate's `Mods` folder.
Then start ReSkate and open **Skaters -> Apparel -> Costumes**. A mod only loads on the game build it
was made for, so after a game update it has to be rebuilt.

### Making mods: ReSkate Studio

Costumes are built with **ReSkate Studio** (GUI + `reskate_cli`). It's distributed through the
official ReSkate community (see the ModDB page). Don't download it from random mirrors.

---

## Model

The costume uses the rigged *Milady* model on Sketchfab
(<https://sketchfab.com/3d-models/milady-c3c2cea4e27743179b3d2b941fcea20c>), based on Remilia's
Milady Maker. It's under Sketchfab's **Free Standard** licence, which generally doesn't allow
passing on the model files themselves, so **don't commit the model, textures or a built mod to this
repo**. Download it yourself (free Sketchfab account) and keep it local.

---

## What's in here

| Path | What it does |
| --- | --- |
| `tools/fit.py` | Blender script: fits the Mixamo-rigged model onto the game's costume rig, splits it into the game's parts, copies skin weights, prepares textures, runs ReSkate Studio's own checks and exports `milady_send.glb`. |
| `tools/render_preview.py` | Blender script: renders test poses of the fitted model. |
| `tools/measure.py` | Blender script: prints joint positions of a donor and the model. |
| `tools/inspect_glb.js` | Node: glTF validator + per-mesh summary of a GLB. |
| `tools/glb_images.js` | Node: lists and extracts a GLB's embedded images. |
| `docs/BUILD.md` | The full recipe, findings and gotchas. |

Requirements: Blender 4.2+ (tested on 5.2), Node.js (for the inspect tools, `npm install` in
`tools/`), ReSkate Studio, and the game through ReSkate.
