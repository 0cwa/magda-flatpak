set -eu
# --list fails for both unreadable binaries and missing dependencies.
# LD_TRACE_LOADED_OBJECTS can return success with a "not found" line.
for file do
  path=$(readlink -e "$file") || { echo "missing file or broken symlink: $file" >&2; exit 1; }
  /lib64/ld-linux-x86-64.so.2 --list "$path" >/dev/null
done
