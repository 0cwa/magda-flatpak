#!/usr/bin/env python3
"""Pin a MAGDA release and everything its CMake build downloads.

  scripts/update-magda.py [TAG]     default: newest release, pre-releases included

Writes magda-release.json, magda-sources.json and the AppStream release list. Downloads land in flatpak-builder's own cache
(.flatpak-builder/downloads), so a following build does not fetch them again.
"""

import concurrent.futures
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / ".flatpak-builder" / "downloads"
REPO = "Conceptual-Machines/magda-core"
VALID_TAG = re.compile(r"^v[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$")

# Windows only, or not reached by the build: nothing on Linux compiles them.
SKIPPED = re.compile(r"third_party/asiosdk$|third_party/faust/(?!libraries$)")


def request(url):
    headers = {"User-Agent": "flatpak-source-updater"}
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def api(path):
    # gh is used when it is there: unauthenticated API calls are limited to 60 an hour.
    if not os.environ.get("GITHUB_TOKEN"):
        try:
            return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True).stdout)
        except FileNotFoundError:
            pass
    with request(f"https://api.github.com/{path}") as response:
        return json.load(response)


def fetch(url, name=None, verify=None):
    """Download url into flatpak-builder's cache and return its sha256."""
    name = name or url.rsplit("/", 1)[1]
    CACHE.mkdir(parents=True, exist_ok=True)
    part = CACHE / (hashlib.sha256(url.encode()).hexdigest() + ".part")
    digests = [hashlib.sha256()]
    if verify:
        algorithm, expected = verify
        digests.append(hashlib.new(algorithm.lower()))
    with request(url) as response, part.open("wb") as out:
        while chunk := response.read(1 << 20):
            out.write(chunk)
            for digest in digests:
                digest.update(chunk)
    if verify and digests[1].hexdigest() != expected.lower():
        part.unlink()
        raise SystemExit(f"{url}: {algorithm} does not match the one upstream pins")
    sha256 = digests[0].hexdigest()
    target = CACHE / sha256 / name
    target.parent.mkdir(exist_ok=True)
    part.replace(target)
    print(f"  {name}  {sha256[:12]}", file=sys.stderr)
    return sha256


def archive(url, dest=None, verify=None, **extra):
    source = {"type": "archive", "url": url, "sha256": fetch(url, extra.get("dest-filename"), verify)}
    if dest:
        source["dest"] = dest
    return source | extra


def github(repo, commit, dest=None):
    return archive(f"https://github.com/{repo}/archive/{commit}.tar.gz", dest)


def raw(repo, commit, path):
    with request(f"https://raw.githubusercontent.com/{repo}/{commit}/{path}") as response:
        return response.read().decode()


def submodules(repo, commit, prefix=""):
    """Every submodule the Linux build needs, nested ones included, as (repo, commit, path)."""
    links = {e["path"]: e["sha"] for e in api(f"repos/{repo}/git/trees/{commit}?recursive=1")["tree"]
             if e["type"] == "commit"}
    links = {p: s for p, s in links.items() if not SKIPPED.search(prefix + p)}
    if not links:
        return
    modules = raw(repo, commit, ".gitmodules")
    urls = {}
    for block in re.split(r"^\[submodule .*\]$", modules, flags=re.M)[1:]:
        fields = dict(re.findall(r"^\s*(\w+)\s*=\s*(.+?)\s*$", block, flags=re.M))
        urls[fields["path"]] = re.sub(r"^https://github\.com/|\.git$|/$", "", fields["url"])
    for path, sha in links.items():
        yield urls[path], sha, prefix + path
        yield from submodules(urls[path], sha, prefix + path + "/")


def cmake_block(text, name):
    match = re.search(r"FetchContent_Declare\(\s*" + re.escape(name) + r"\s(.*?)^\s*\)$", text, re.M | re.S)
    if not match:
        raise SystemExit(f"{name}: upstream no longer declares it the way this script reads")
    block = match[1]
    for variable in set(re.findall(r"\$\{(\w+)\}", block)):
        if value := re.search(rf"set\({variable}\s+\"?([^\s\")]+)", text):
            block = block.replace("${" + variable + "}", value[1])
    for variable in set(re.findall(r"\$\{(\w+)\}", block)):
        if value := re.search(rf"set\({variable}\s+\"?([^\s\")]+)", text):
            block = block.replace("${" + variable + "}", value[1])
    return block


def fetched(text, name, **extra):
    block = cmake_block(text, name)
    url = re.search(r"URL\s+\"?(https://[^\s\"]+)", block)[1]
    algorithm, digest = re.search(r"URL_HASH\s+(\w+)=(\w+)", block).groups()
    return archive(url, f"deps/{name}", (algorithm, digest), **extra)


def main():
    tag = sys.argv[1] if len(sys.argv) > 1 else None
    if tag is not None and not VALID_TAG.fullmatch(tag):
        raise SystemExit(f"Unexpected release tag: {tag}")
    release = api(f"repos/{REPO}/releases/tags/{tag}" if tag else f"repos/{REPO}/releases?per_page=1")
    release = release if tag else release[0]
    tag = release["tag_name"]
    if not VALID_TAG.fullmatch(tag):
        raise SystemExit(f"Unexpected release tag: {tag}")
    commit = api(f"repos/{REPO}/commits/{tag}")["sha"]
    print(f"{tag} ({commit})", file=sys.stderr)

    root = raw(REPO, commit, "CMakeLists.txt")
    devices = raw(REPO, commit, "magda/daw/audio/DevicesDependencies.cmake")
    http_block = cmake_block(root, "cpp-httplib")
    http_tag = re.search(r"GIT_TAG\s+(\S+)", http_block)[1]
    http_commit = api(f"repos/yhirose/cpp-httplib/commits/{http_tag}")["sha"]

    wasmtime = re.search(r"set\(WASMTIME_VERSION (\S+)\)", devices)[1]
    asset, digest = re.search(r"set\(WASMTIME_ASSET (x86_64-linux-c-api\.tar\.xz)\)\s*"
                              r"set\(WASMTIME_HASH SHA256=(\w+)\)", devices).groups()

    # Git LFS keeps the CJK font out of GitHub's source archives, which carry only its pointer.
    font = "assets/fonts/NotoSansCJKsc-Regular.otf"
    font_oid = re.search(r"oid sha256:(\w+)", raw(REPO, commit, font))[1]
    font_url = f"https://media.githubusercontent.com/media/{REPO}/{commit}/{font}"

    jobs = [lambda: github(REPO, commit)]
    jobs += [lambda m=m: github(*m) for m in submodules(REPO, commit)]
    jobs += [
        lambda: fetched(root, "lua"),
        lambda: fetched(root, "sqlite3"),
        lambda: fetched(root, "lame"),
        lambda: fetched(root, "onnxruntime",
                        **{"archive-type": "zip", "dest-filename": "onnxruntime.zip", "strip-components": 0}),
        lambda: github("yhirose/cpp-httplib", http_commit, "deps/cpp-httplib"),
        lambda: archive("https://github.com/bytecodealliance/wasmtime/releases/download/"
                        f"{wasmtime}/wasmtime-{wasmtime}-{asset}", "deps/wasmtime", ("sha256", digest)),
        lambda: {"type": "file", "url": font_url, "dest": "assets/fonts",
                 "sha256": fetch(font_url, verify=("sha256", font_oid))},
    ]
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        sources = list(pool.map(lambda job: job(), jobs))

    (ROOT / "magda-sources.json").write_text(json.dumps(sources, indent=2) + "\n")
    (ROOT / "magda-release.json").write_text(json.dumps(
        {"tag": tag, "version": tag.removeprefix("v"), "commit": commit, "revision": 1,
         "date": release["published_at"][:10]}, indent=2) + "\n")
    add_release(tag.removeprefix("v"), release["published_at"][:10])


def add_release(version, date):
    path = ROOT / "io.github._0cwa.MAGDA.metainfo.xml"
    text = path.read_text()
    if f'<release version="{version}"' in text:
        return
    kind = ' type="development"' if "-" in version else ""
    entry = (f'    <release version="{version}" date="{date}"{kind}>\n'
             f'      <url type="details">https://github.com/{REPO}/releases/tag/v{version}</url>\n'
             "    </release>\n")
    path.write_text(text.replace("  <releases>\n", "  <releases>\n" + entry, 1))


if __name__ == "__main__":
    main()
