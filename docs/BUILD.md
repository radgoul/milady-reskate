# Building the Milady costume

Tested on ReSkate's supported skate. build 25414733 with ReSkate Studio (Blender add-on 3.0.0) and
Blender 5.2. Paths below are relative to this repo; `<ReSkate>` means your ReSkate game folder and
`<Studio>` your ReSkate Studio folder.

## Folder layout (local, not committed)

```
source/donor_mousie.glb                 exported from Studio (game asset, never commit)
source/sketchfab/milady.glb             the Sketchfab download (never commit)
work/fitN/                              script output
```

## 1. Export the donor costume

In ReSkate Studio: Settings -> Skate folder = `<ReSkate>`, Blender = your blender.exe, then
"Install or update Studio's Blender add-on".

Game library -> Cosmetics -> Clothing -> Full body costume -> **Mousie #1** -> "Export its model ->
As .glb" -> save as `source/donor_mousie.glb`.

Why Mousie: it has 6 parts (`RS_LOD0_SECTION0..5`: Accessories, Bottom, Footwear, Handwear, Headwear,
Top) and a full mascot head, so the costume replaces the skater's head too. The Mocap Suit keeps the
skater's own head and doesn't work for this.

## 2. Fit the model

```
set RESKATE_STUDIO=<Studio>
blender -b --factory-startup --python tools/fit.py -- source/donor_mousie.glb source/sketchfab/milady.glb work/fit1
blender -b work/fit1/milady_fit.blend --python tools/render_preview.py -- work/fit1/renders
node tools/inspect_glb.js work/fit1/milady_send.glb
```

What `fit.py` does:
1. Imports the donor exactly like Studio's add-on and records Studio's reference rig.
2. Maps each Mixamo bone onto the matching game bone (rotate, stretch to the game's length, scale
   across), blended by her own weights. Her neck keeps its own (shorter) length and the head is
   placed below the game's Head joint so she doesn't get a giraffe neck.
3. Splits faces into the game's parts by dominant bone. Mesh names must stay `RS_LOD0_SECTION#_<mat>`.
4. Skin weights come from the nearest point on the donor's body (head from the donor's head only),
   folded to bones each part is allowed to use, max 4 influences. Hands keep her own Thumb/Index
   finger weights mapped to the game's Thumb1-3/Index1-3.
5. Adds a small closed cube inside the head as the Accessories part. If that part is left empty, the
   game keeps Mousie's teeth and hat on her face.
6. Gives the Top/Bottom/Footwear parts her texture **stacked twice** (1024x2048). See findings below.
7. Runs Studio's `cosmetic_check` (expect only a NOTE about hidden meshes) and exports
   `milady_send.glb` with Studio's settings.

Studio's refusal rules: every bone must be in the game rig, the bind pose must match (move the mesh,
not the bones), at most 8 influences, keep the part names, every part needs UVs.

## 3. Bring it into Studio

1. New mod (Clothing), e.g. `Milady_Costume`.
2. Game library -> Mousie #1 -> **Make my own from this** -> **Bring in a model...** ->
   `work/fitN/milady_send.glb`. The check should turn green and say "18 texture slots replaced".
3. Name it, **Add to mod**, Ctrl+S. Remove any older Milady item.

Always make a **fresh item** for texture changes: Studio only rebuilds textures on the first "Bring
in a model". A later "Import mesh" keeps (or mangles) the old textures.

## 4. Remove Mousie's leftovers (logo, masks) on the top

Close Studio first (it doesn't reload CLI edits). Export the game's neutral textures with
`reskate_cli texture-export` (e.g. `common/textures/default/neutral/neutral_ny`, `neutral_msk`,
`neutral_black`, `neutral_co`) into `work/neutral/`, then:

```
reskate_cli cosmetic-pictures <ReSkate> items/cust_fullbodycostume/<your_item> --project <mod project> \
  --set "param_base_ny_ta=<abs>/work/neutral/neutral_ny.png" \
  --set "param_base_msk_ta=<abs>/work/neutral/neutral_msk.png" \
  --set "param_stitchesrgb_ta=<abs>/work/neutral/neutral_black.png" \
  --set "param_base_void=<abs>/work/neutral/neutral_black.png" \
  --set "param_graphic0_co=<abs>/work/neutral/neutral_co.png"
```

`reskate_cli project-items <mod project>` shows the item path. The last line removes the Ratty Patty
logo.

## 5. Build and test

Reopen Studio, rename the item to "Milady", Ctrl+S, then **Test in game** (Ctrl+T). It builds,
installs to `<ReSkate>/Mods/<mod>/` and starts the game. In game: Skaters -> Apparel -> Costumes.

## Findings and gotchas

- **Texture arrays:** Top/Bottom/Footwear use the game's texture-array cloth materials (`*_ta`, 2
  layers). Studio makes layer 2 from the top half and layer 1 from the bottom half of the base-colour
  image (each stretched), and the game reads layer 1. A single texture therefore shows the wrong half
  (hair on the sleeves). Stacking the texture twice puts her full texture in both layers.
- `cosmetic-pictures --set` only reaches the first material, writes base colour flipped, and
  `import texture` refuses the mod's own textures. Don't use them for base colour.
- The Studio window only takes real mouse input. The game menus respond to the keyboard
  (Q/E switch tabs, arrows + Enter).
- After a game update, re-run steps 2-5. A mod built for another game build is skipped.
- Open issue: one build made the character invisible after switching maps. The fix (cube instead of
  a tiny triangle for the Accessories part) isn't fully verified yet. Test a map switch
  (skater tab -> Maps) before sharing a build.
- Not checked: lower-detail (LOD) versions seen from far away.
