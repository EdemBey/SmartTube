# Builds smarttube.json (the in-app updater manifest) and the release notes.
# The app shows the changelog of every entry newer than the installed versionCode,
# so the manifest keeps the original's human changelog (with translations) plus our recent builds.
# Usage: release_manifest.py NAME CODE URL PREV_TAG PREV_UPSTREAM PREV_JSON OUT_DIR
import json, re, subprocess, sys, urllib.request

UPSTREAM_JSON = "https://github.com/yuliskov/SmartTubeNext/releases/download/latest/smarttube_beta2.json"
KEEP = 10  # entries of each kind; a user far behind sees at most this much
NOISE = re.compile(r"^(Merge|bump|chore|ci|build|docs|style|refactor|test)\b", re.I)


def subjects(rev_range):
    if not rev_range:
        return []
    out = subprocess.run(["git", "log", "--no-merges", "--format=%s", *rev_range], capture_output=True, text=True)
    lines = out.stdout.splitlines() if out.returncode == 0 else []
    return [pretty(s) for s in lines if not NOISE.search(s)]


def pretty(subject):
    s = re.sub(r"^\w+(\([^)]*\))?!?:\s*", "", subject).strip()  # drop "fix(player): "
    return s[:1].upper() + s[1:]


def main(name, code, url, prev_tag, prev_upstream, prev_json, out_dir):
    code = int(code)
    fork = subjects([f"{prev_tag}..origin/master", "--not", "upstream/master"] if prev_tag else None)
    orig = subjects([f"{prev_upstream}..upstream/master"] if prev_upstream else None)
    changelog = [f"Fork: {s}" for s in fork] + [f"SmartTube: {s}" for s in orig]
    if not changelog:
        changelog = ["Maintenance update, no visible changes"]

    apk = lambda arch: [f"{url}/SmartTube_{name}_{arch}.apk"]
    manifest = {"package": {
        "downloadUrlList": apk("armeabi-v7a"),
        "downloadUrlList_arm64-v8a": apk("arm64-v8a"),
        "downloadUrlList_x86": apk("x86"),
    }}

    # Our previous builds, so a user skipping several still sees all of them
    try:
        prev = json.load(open(prev_json))
    except (OSError, ValueError):
        prev = {}
    ours = [(k, v) for k, v in prev.items()
            if k != "package" and not k.startswith("original-") and v.get("versionCode", 0) < code
            and not any(l.startswith("Upstream yuliskov/") for l in v.get("changelog", []))]  # old format
    ours.sort(key=lambda kv: -kv[1]["versionCode"])
    manifest[name] = {"versionCode": code, "changelog": changelog}
    manifest.update(ours[:KEEP - 1])

    # Original's releases: its versionCode C ships in our builds C*1000+run
    try:
        upstream = json.load(urllib.request.urlopen(UPSTREAM_JSON, timeout=30))
    except Exception as e:
        print(f"::warning::original changelog unavailable: {e}")
        upstream = {}
    orig_entries = sorted(((k, v) for k, v in upstream.items() if k != "package" and "versionCode" in v),
                          key=lambda kv: -kv[1]["versionCode"])[:KEEP]
    for k, v in orig_entries:
        entry = {key: val for key, val in v.items() if key.startswith("changelog")}
        entry["versionCode"] = v["versionCode"] * 1000
        manifest[f"original-{k}"] = entry

    json.dump(manifest, open(f"{out_dir}/smarttube.json", "w"), indent=2, ensure_ascii=False)
    with open(f"{out_dir}/notes.md", "w") as f:
        f.write("".join(f"- {l}\n" for l in changelog))
        # Same entries the app shows to someone on the previous build
        prev_code = max((v["versionCode"] for k, v in prev.items() if k != "package" and not k.startswith("original-")), default=0)
        for k, v in orig_entries:
            if v["versionCode"] * 1000 > prev_code:
                f.write(f"\nOriginal SmartTube {k}:\n" + "".join(f"- {l}\n" for l in v.get("changelog", [])))


if __name__ == "__main__":
    main(*sys.argv[1:])
