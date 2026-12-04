# Animated screens pipeline

Screen designs live in source/raw (image + masks, drawn in GIMP over the image; masks go in a masks/ or mask/ subfolder):
  <name>.png                 the screen image
  masks/<name>_scroll.png    black background, scrolling boxes: RED = vertical, GREEN = horizontal,
                             BLUE = vertical reversed, YELLOW = horizontal reversed
                             (measured in-game: red moves DOWN, blue UP, green moves LEFT, yellow RIGHT)
                             MAGENTA = progress bar: the painted area fills up left->right (bottom->top if taller
                             than wide), holds full, resets. Draw the bar at 100% in the image. Built as a flipbook
                             (frames stacked in one texture, vertical scroll with ScrollStepFactor = frames, so it jumps
                             one frame per step). --progress-cycle 4-8 s, --progress-frames 32, --progress-hold 0.2,
                             --progress-empty 2. Test mesh: jedi\screens\4x3\progress_test.mesh
  masks/<name>_blink.png     RED = conceal blink: the painted area vanishes 100% (filled with the background colour
                             around it) and comes back, hard on/off, own random period each (--conceal-period 2.5-6.5 s;
                             --conceal-frames 2 --conceal-hidden 1 = 50/50, 4/1 = visible 75%). Flipbook spot like the
                             progress bars (hide<j>.png). Red inside a scroll box is ignored.
                             BLACK = the game's soft blink (fades part way).
                             game convention: white = steady, black = blinks. Every separate black area becomes its own
                             'spot' quad with its own random blink speed (--blink-speed 1.0-3.0, --blink-group 2 px)

Build one screen as its own mesh (every box scrolls only its own content):
  python3 _dev/workbench/screen_builder.py 4x3 <image png rel. to source/raw> [--red-speed 0.06-0.22] [--green-speed 0.12-0.40] [--seed N]
      [--red-dir|--green-dir vertical|horizontal] [--no-textures] [--blink-speed 2]
  Every box gets its own random speed from its colour's range (same result every rebuild; --seed N rerolls).
  Only new/changed pngs are re-imported (--force-textures to redo all, --no-textures to skip all).
  Rebuilds KEEP the previous speeds of boxes/spots that are still roughly in the same place (new ones get random
  values); --reroll forgets them.
  A box can be L-shaped / notched: unpainted parts inside its rectangle stay still (drawn as a static patch in front,
  and removed from the scrolling texture).
  Teste is built with --red-dir horizontal (its single red box scrolls sideways).
  python3 _dev/workbench/verify_screen_mesh.py _dev/screens/<kind>_<name>.mesh.json out.png   # redraws it, should match the design
  bash _dev/workbench/build.sh                                                                 # textures (verified), meshes, pack, install

Result: jedi\screens\<kind>\<name>.mesh, appearance "default" (add --debug for a "debug_boxes" appearance, parts drawn red).

How it works: the vanilla screen shader (parallaxscreen.mt) has only 2 scroll lanes, each wrapping over ONE strip of the
image, so several boxes in one colour pull the whole strip through each other. The builder puts each box on its own
small quad 0.3 mm in front of the screen, with a cropped texture of just that box and a full-range scroll.

Known traps (all handled by the tools):
- textures are stored upside down (like WolvenKit); masks too.
- ImageScale defaults to 1.05 (zoom) -> builder sets 1.0 so the box quads line up.
- a scroll lane with height 0 breaks scrolling -> unused lanes get height 1 / speed 0.
- the Linux Kraken compressor damages very uniform textures -> build.sh round-trips every texture and adds invisible
  alpha noise when needed.

Putting built screens on another mesh (computer, terminal...): list it in _dev/workbench/applied_screens.json
  {"original": <ORIGINAL mesh json>, "out_json": ..., "archive": <path in source/archive>,
   "passes": [{"material": <screen material>, "screens": {"all" | "1" | "2"...: <kind_name>}, "drop_appearances": <suffix>}, ...]}
  one pass per screen material, each working on the previous pass's output. build.sh re-applies every entry
  (apply_all.py -> apply_screen.py) and converts/installs it, so a rebuilt screen also updates the meshes showing it.
  - surfaces = separate pieces of geometry using that material, numbered by size (1 = biggest), "all" = every surface;
    surfaces of one chunk that get different screens are split into their own chunks; every LOD gets the layers
  - quads of the same layer on several surfaces share one chunk (one draw call)
  - layers reuse the built screen's materials (named <material>_s<N>_<layer>), nothing new to import
  - service computer: screen_a (big monitor + small front panel) = 17_civil_blue_improved,
    screen (the 3 small chart panels) = 02_custom_dexcar_01_small_modified, *_alt_screen appearances dropped

Kinds: 4x3, 16x9, 3x4 (vanilla quads), 2x1 and 21x9 (the 16:9 quad made 2:1 / 21:9, same width).

Builder notes (2026-12-04): scroll masks may use a WHITE background (treated like black); L-shaped cut-outs become
several still patches; tall (vertical) progress bars keep up to 256 px per frame (16 frames, sheet <= 4096 px);
an image byte-identical to another built screen's reuses that screen's base texture; outputs a rebuild no longer
uses are moved to _dev/_stale/<name>/. build.sh only re-converts meshes whose json changed (hashes in ~/wb/hashes).
