#!/usr/bin/env bash
# source                   check the packaging files
# installed [--realtime]   check the installed app; starts it on the current DISPLAY.
#                          --realtime also requires real-time priority to have been granted.
# hidpi                    check its size on a DISPLAY of 192 dpi, with and without a 2x desktop
set -euo pipefail
cd "$(dirname "$0")/.."
id=io.github._0cwa.MAGDA
in_app() { flatpak run --command="$1" "$id" "${@:2}"; }

# Exercise the loader without installing the Flatpak.
test_linked() (
  local dir error state
  dir=$(mktemp -d)
  trap 'rm -rf "$dir"' EXIT
  ln -s /usr/bin/true "$dir/magda-mcp"
  sh tests/check-linked.sh "$dir/magda-mcp"
  rm "$dir/magda-mcp"
  for state in missing empty; do
    if [[ $state == empty ]]; then touch "$dir/magda-mcp"; fi
    if error=$(sh tests/check-linked.sh "$dir/magda-mcp" /usr/bin/true 2>&1); then
      echo "library check accepted $state magda-mcp" >&2
      exit 1
    fi
    [[ $error == *magda-mcp* ]] || { echo "$error" >&2; exit 1; }
  done
  echo "loader: OK (valid, missing and empty magda-mcp)"
)

source_checks() {
  python3 - <<'PY'
import json, re, pathlib, xml.etree.ElementTree as ET
release = json.loads(pathlib.Path("magda-release.json").read_text())
newest = ET.parse("io.github._0cwa.MAGDA.metainfo.xml").find("releases/release").attrib
assert newest["version"] == release["version"], "metainfo and magda-release.json disagree"
ET.parse("io.github._0cwa.MAGDA.mime.xml")
sources = json.loads(pathlib.Path("magda-sources.json").read_text())
assert release["commit"] in sources[0]["url"]
assert all(re.fullmatch(r"[0-9a-f]{64}", s["sha256"]) for s in sources)
manifest = pathlib.Path("io.github._0cwa.MAGDA.yml").read_text()
docs = pathlib.Path("docs/permissions.md").read_text().split("## Left out")[0]
for name in re.findall(r"^  - --(?:socket|device|share|filesystem|env)=([^=\n]+)", manifest, re.M):
    assert name in docs, f"docs/permissions.md does not explain {name}"
for patch in re.findall(r"patches/\S+", manifest):
    assert patch.startswith("patches/cpp-httplib") or pathlib.Path(patch).is_file(), patch
PY
  bash -n tests/check.sh
  if [[ -x /lib64/ld-linux-x86-64.so.2 ]]; then test_linked; fi
  echo "source: OK"
}

permissions() {
  # Anything added here should be a decision, with a line in docs/permissions.md.
  diff <(flatpak info --show-metadata "$id" | sed -n '/^\[Context\]/,/^$/p;/^\[Environment\]/,/^$/p' |
           sed '/^$/d; s/;$//' | awk -F= '/^\[/{print;next}{n=split($2,v,";"); for(i=1;i<=n;i++) print $1"="v[i]}' | sort) \
       <(sort <<'LIST'
[Context]
[Environment]
LV2_PATH=/app/extensions/Plugins/lv2
TMPDIR=/var/tmp
VST3_PATH=/app/extensions/Plugins/vst3
devices=dri
filesystems=/media
filesystems=/mnt
filesystems=/run/media
filesystems=home
filesystems=xdg-documents
filesystems=xdg-music
filesystems=xdg-run/pipewire-0
shared=ipc
shared=network
sockets=pulseaudio
sockets=x11
LIST
)
  echo "permissions: OK"
}

libraries() {
  in_app sh -euc '
    cd /app/lib/magda
    sh -s MAGDA magda_plugin_scanner magda-mcp *.so* /app/bin/zenity
    # Loaded by name at run time, so the check above cannot see them.
    python3 -c "
import ctypes
for name in (\"libjack.so.0\", \"libgio-2.0.so.0\", \"libsystemd.so.0\", \"libwebkit2gtk-4.1.so.0\", \"libvulkan.so.1\"):
    ctypes.CDLL(name)"
    zenity --version >/dev/null' < tests/check-linked.sh
  echo "libraries: OK"
}

starts() {
  local log=$HOME/.var/app/$id/config/MAGDA/Logs/magda.log host_config_before
  mkdir -p check-output
  # MAGDA appends to its log, and an earlier run's lines must not count.
  rm -f "$log"
  host_config_before=$(stat -c %Y ~/.config/MAGDA/config.json 2>/dev/null || true)
  flatpak run "$id" > check-output/stdout.log 2>&1 &
  pid=$! # global: the trap runs outside this function
  trap 'flatpak kill "$id" 2>/dev/null || true; wait "$pid" 2>/dev/null || true' EXIT
  for _ in $(seq 60); do
    grep -qs 'MAGDA is ready' "$log" && break
    kill -0 "$pid" 2>/dev/null || { cat check-output/stdout.log "$log" >&2 || true; echo 'MAGDA exited while starting' >&2; exit 1; }
    sleep 1
  done
  sleep 5
  cp "$log" "check-output/${LOG_NAME:-magda.log}"
  grep -q 'MAGDA is ready' "$log" || { tail -40 "$log" >&2; echo 'MAGDA did not become ready' >&2; exit 1; }
  kill -0 "$pid"
  [[ $(stat -c %Y ~/.config/MAGDA/config.json 2>/dev/null || true) == "$host_config_before" ]] ||
    { echo 'MAGDA wrote its settings outside its own folder' >&2; exit 1; }
  echo "starts: OK"
  grep -h 'render threads:' "$log" || echo 'render threads: not reported'
  if [[ ${1:-} == --realtime ]]; then
    grep -q 'render threads: SCHED_RR at priority' "$log" ||
      { echo 'real-time priority was not granted' >&2; exit 1; }
    echo "real-time: OK"
  fi
}

scale_is() {
  LOG_NAME=magda-scale-$1.log starts
  flatpak kill "$id"
  wait "$pid" || true
  grep -q "UI scale: $1x" "check-output/magda-scale-$1.log" ||
    { grep 'UI scale' "check-output/magda-scale-$1.log" >&2; echo "expected MAGDA's own scale to be $1" >&2; exit 1; }
}

hidpi() {
  local settings; settings=$(mktemp)
  scale_is 2.00
  # JUCE applies this one, and MAGDA must not add its own to it.
  echo 'Gdk/WindowScalingFactor 2' > "$settings"
  xsettingsd -c "$settings" &
  sleep 1
  scale_is 1.00
  kill %xsettingsd
  echo "hidpi: OK"
}

case ${1:-} in
  source) source_checks ;;
  installed) permissions; libraries; starts "${2:-}" ;;
  hidpi) hidpi ;;
  *) sed -n '2,6p' "$0" >&2; exit 2 ;;
esac
