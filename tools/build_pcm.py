"""Build the Plugin and Content Manager package, and the files for submitting it.

  python tools/build_pcm.py
      Writes dist/<identifier>-<version>.zip (metadata.json, plugins/, resources/).
      Builds are reproducible: every entry gets a fixed timestamp, so the same sources give
      the same bytes and the same SHA-256.

  python tools/build_pcm.py --submission PACKAGE.zip
      For the zip that is actually published (download it from the release, do not rebuild):
      writes pcm/packages/<identifier>/metadata.json and icon.png, ready to copy into a
      checkout of https://gitlab.com/kicad/addons/metadata. The version entry gets
      download_url (the GitHub release asset), download_sha256, download_size and
      install_size; versions already in that file are kept, so it grows with each release.
"""
import argparse
import hashlib
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_FILES = ["__init__.py", "engine.py", "dialog.py", "preview.py", "cli.py", "icon.png", "icon_dark.png"]
DOWNLOAD_KEYS = ("download_url", "download_sha256", "download_size", "install_size")
FIXED_TIME = (2020, 1, 1, 0, 0, 0)


def build():
    with open(os.path.join(ROOT, "metadata.json"), encoding="utf-8") as f:
        meta = json.load(f)
    version = meta["versions"][0]["version"]
    # inside the package there is exactly one version entry, without download fields
    meta["versions"] = [{k: v for k, v in meta["versions"][0].items() if k not in DOWNLOAD_KEYS}]

    files = {"metadata.json": json.dumps(meta, indent=2).encode() + b"\n"}
    for name in PLUGIN_FILES:
        with open(os.path.join(ROOT, "plugins", name), "rb") as f:
            files["plugins/" + name] = f.read()
    with open(os.path.join(ROOT, "resources", "icon.png"), "rb") as f:
        files["resources/icon.png"] = f.read()

    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    out = os.path.join(ROOT, "dist", f"{meta['identifier']}-{version}.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    print("wrote", os.path.relpath(out, ROOT))
    print(json.dumps(stats(out), indent=2))


def stats(path):
    data = open(path, "rb").read()
    with zipfile.ZipFile(path) as z:
        install = sum(i.file_size for i in z.infolist())
    return {"download_sha256": hashlib.sha256(data).hexdigest(),
            "download_size": len(data), "install_size": install}


def submission(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        meta = json.loads(z.read("metadata.json"))
        icon = z.read("resources/icon.png") if "resources/icon.png" in z.namelist() else None
    if len(meta["versions"]) != 1 or any(k in meta["versions"][0] for k in DOWNLOAD_KEYS):
        raise SystemExit("The package's metadata.json must hold exactly one version, without download fields.")
    ident, ver = meta["identifier"], meta["versions"][0]["version"]
    home = meta["resources"]["homepage"].rstrip("/")
    entry = dict(meta["versions"][0])
    entry["download_url"] = f"{home}/releases/download/v{ver}/{os.path.basename(zip_path)}"
    entry.update(stats(zip_path))

    out_dir = os.path.join(ROOT, "pcm", "packages", ident)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "metadata.json")
    older = []
    if os.path.exists(out):
        with open(out, encoding="utf-8") as f:
            older = [v for v in json.load(f).get("versions", []) if v.get("version") != ver]
    repo_meta = dict(meta)
    repo_meta["versions"] = [entry] + older          # newest first
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(repo_meta, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("wrote", os.path.relpath(out, ROOT))
    if icon:
        with open(os.path.join(out_dir, "icon.png"), "wb") as f:
            f.write(icon)
        print("wrote", os.path.relpath(os.path.join(out_dir, "icon.png"), ROOT))
    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--submission", metavar="PACKAGE.zip", help="write the PCM repository files for this published zip")
    a = ap.parse_args()
    submission(a.submission) if a.submission else build()
