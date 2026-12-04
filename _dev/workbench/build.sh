#!/bin/bash
# Builds everything the screen tools produced, packs the project and installs it.
# Resumable: textures are removed from the staging folder once installed, so if this gets interrupted
# just run it again and it continues where it stopped.
export DOTNET_ROOT=$HOME/wk/dotnet; W="$DOTNET_ROOT/dotnet $HOME/mnt/WolvenKit.Console/WolvenKit.CLI.dll"
P="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"; L=$HOME/wb/build.log   # the project = two folders up from this script
A=WildstarH10ApartmentWithCyberDen   # name of the archive installed in the game (keep it: renaming would leave the old one installed)
echo "BUILD START $(date)" >> $L

# 1) textures imported by import_png.py (staged in ~/wb/xbm_out/<rel dir>/*.xbm.json), each verified.
#    Batched per folder (one WolvenKit start for all textures of a folder); a texture the compressor damaged is
#    retried on its own with invisible alpha noise.
if [ -d "$HOME/wb/xbm_out" ]; then
  find "$HOME/wb/xbm_out" -name "*.xbm.json" -printf '%h\n' | sort -u | while read d; do
    rel="${d#$HOME/wb/xbm_out/}"
    rm -rf $HOME/wb/tx $HOME/wb/txo $HOME/wb/txr; mkdir -p $HOME/wb/tx $HOME/wb/txo $HOME/wb/txr
    cp "$d"/*.xbm.json $HOME/wb/tx/
    $W convert d $HOME/wb/tx -o $HOME/wb/txo >> $L 2>&1
    $W convert s $HOME/wb/txo -o $HOME/wb/txr >> $L 2>&1
    for f in "$d"/*.xbm.json; do
      n=$(basename "$f"); x=${n%.json}
      if [ -f "$HOME/wb/txo/$x" ] && python3 "$P/_dev/workbench/xbm_safe.py" compare "$HOME/wb/tx/$n" "$HOME/wb/txr/$n"; then
        mkdir -p "$P/source/archive/$rel" && cp "$HOME/wb/txo/$x" "$P/source/archive/$rel/" && echo "TEX $rel/$x (verified)" >> $L && rm -f "$f"
        continue
      fi
      echo "TEX $rel/$x: compressor damaged it, retrying with alpha noise" >> $L
      rm -rf $HOME/wb/t1 $HOME/wb/t1o $HOME/wb/t1r; mkdir -p $HOME/wb/t1 $HOME/wb/t1o $HOME/wb/t1r
      cp "$f" $HOME/wb/t1/ && python3 "$P/_dev/workbench/xbm_safe.py" noise "$HOME/wb/t1/$n"
      $W convert d $HOME/wb/t1 -o $HOME/wb/t1o >> $L 2>&1
      $W convert s $HOME/wb/t1o -o $HOME/wb/t1r >> $L 2>&1
      if python3 "$P/_dev/workbench/xbm_safe.py" compare "$HOME/wb/t1/$n" "$HOME/wb/t1r/$n"; then
        mkdir -p "$P/source/archive/$rel" && cp "$HOME/wb/t1o/$x" "$P/source/archive/$rel/" && echo "TEX $rel/$x (verified, with noise)" >> $L && rm -f "$f"
      else
        echo "TEX FAILED $rel/$x - not installed" >> $L
      fi
    done
  done
fi

# Steps 2-3b only re-convert jsons whose content changed since the last successful convert (sha1 kept in
# ~/wb/hashes) and convert them in batches - one WolvenKit start per folder instead of one per mesh.
HS=$HOME/wb/hashes; mkdir -p $HS
same() { [ -f "$HS/$1" ] && [ "$(cat "$HS/$1")" = "$(sha1sum "$2" | cut -d' ' -f1)" ] && [ -f "$3" ]; }
remember() { sha1sum "$2" | cut -d' ' -f1 > "$HS/$1"; }

# 2) (workbench meshes removed 2026-12-04 - generator kept in _dev/_stale/workbench)

# 3) per-screen meshes made by screen_builder.py: _dev/screens/<kind>_<name>.mesh.json -> jedi/screens/<kind>/<name>.mesh
rm -rf $HOME/wb/sm $HOME/wb/smo; mkdir -p $HOME/wb/sm $HOME/wb/smo; unchanged=0
for f in "$P/_dev/screens/"*.mesh.json; do
  [ -f "$f" ] || continue
  b=$(basename "$f" .mesh.json); kind=${b%%_*}; name=${b#*_}
  if same "scr_$b" "$f" "$P/source/archive/jedi/screens/$kind/$name.mesh"; then unchanged=$((unchanged+1)); continue; fi
  mkdir -p "$HOME/wb/sm/$kind" && cp "$f" "$HOME/wb/sm/$kind/$name.mesh.json"
done
for kd in $HOME/wb/sm/*/; do
  [ -d "$kd" ] || continue; kind=$(basename "$kd"); mkdir -p "$HOME/wb/smo/$kind"
  $W convert d "$kd" -o "$HOME/wb/smo/$kind" >> $L 2>&1
  mkdir -p "$P/source/archive/jedi/screens/$kind"
  for o in "$HOME/wb/smo/$kind/"*.mesh; do
    name=$(basename "$o" .mesh)
    cp "$o" "$P/source/archive/jedi/screens/$kind/" && remember "scr_${kind}_$name" "$kd/$name.mesh.json" && echo "SCREEN jedi/screens/$kind/$name.mesh" >> $L
  done
done
echo "SCREENS unchanged: $unchanged" >> $L

# 3b) built screens put on other meshes (applied_screens.json): re-apply, convert, install
python3 "$P/_dev/workbench/apply_all.py" > $HOME/wb/applied.txt 2>> $L || { echo "APPLY FAILED" >> $L; exit 1; }
rm -rf $HOME/wb/am $HOME/wb/amo; mkdir -p $HOME/wb/am $HOME/wb/amo; : > $HOME/wb/applied_todo.txt
while IFS='|' read -r js arch; do
  [ -z "$js" ] && continue
  k="app_$(echo "$arch" | tr '/\\' '__')"
  if same "$k" "$js" "$P/source/archive/$arch"; then echo "APPLIED (unchanged) $arch" >> $L; continue; fi
  cp "$js" $HOME/wb/am/ && echo "$js|$arch|$k" >> $HOME/wb/applied_todo.txt
done < $HOME/wb/applied.txt
if [ -s $HOME/wb/applied_todo.txt ]; then
  $W convert d $HOME/wb/am -o $HOME/wb/amo >> $L 2>&1
  while IFS='|' read -r js arch k; do
    o="$HOME/wb/amo/$(basename "$js" .json)"
    mkdir -p "$P/source/archive/$(dirname "$arch")" && cp "$o" "$P/source/archive/$arch" && remember "$k" "$js" && echo "APPLIED $arch" >> $L
  done < $HOME/wb/applied_todo.txt
fi

# 4) pack + install. Game closed: straight into archive/pc/mod. Game running (file locked): hot folder.
[ "$(find $HOME/wb/xbm_out -name '*.json' 2>/dev/null | wc -l)" != "0" ] && { echo "NOT PACKED - textures still pending" >> $L; exit 1; }
rm -rf $HOME/h10/pack && mkdir -p $HOME/h10/pack && cp -r "$P/source/archive" $HOME/h10/pack/$A && find $HOME/h10/pack -type d -empty -delete
rm -rf $HOME/h10/packout; mkdir -p $HOME/h10/packout
$W pack $HOME/h10/pack/$A -o $HOME/h10/packout >> $L 2>&1
G="$HOME/mnt/common--Cyberpunk 2077/archive/pc"
if cp $HOME/h10/packout/$A.archive "$G/mod/" 2>/dev/null && cmp -s $HOME/h10/packout/$A.archive "$G/mod/$A.archive"; then
  echo "INSTALLED to mod" >> $L
else
  cp $HOME/h10/packout/$A.archive "$G/hot/" && echo "INSTALLED to hot" >> $L
  sleep 15
  cmp -s $HOME/h10/packout/$A.archive "$G/mod/$A.archive" && echo "HOT RELOADED" >> $L || echo "HOT NOT PICKED UP YET" >> $L
fi
echo DONE >> $L
