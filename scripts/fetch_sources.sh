#!/usr/bin/env bash
# Retrieve exactly the upstream inputs recorded for this dataset.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
mkdir -p "$ROOT/sources"
while read -r name url revision; do
  [[ -z "$name" || "$name" == \#* ]] && continue
  if [[ "$name" == webp ]]; then
    mkdir -p "$ROOT/sources/webp"
    archive="$ROOT/sources/webp/engwebp_vpl.zip"
    [[ -f "$archive" ]] || curl -fLsS "$url" -o "$archive"
    actual="$(sha256sum "$archive")"
    [[ "${actual%% *}" == "${revision#sha256:}" ]] || { echo 'WEBP checksum mismatch' >&2; exit 1; }
  else
    target="$ROOT/sources/$name"
    if [[ ! -d "$target" ]]; then
      git init -q "$target"
      git -C "$target" remote add origin "$url"
      git -C "$target" fetch --depth=1 origin "$revision"
      git -C "$target" checkout --detach FETCH_HEAD
    fi
    [[ "$(git -C "$target" rev-parse HEAD)" == "$revision" ]] || { echo "Wrong revision: $name" >&2; exit 1; }
    [[ -z "$(git -C "$target" status --porcelain)" ]] || { echo "Modified source tree: $name" >&2; exit 1; }
  fi
done < "$ROOT/SOURCES.lock"
