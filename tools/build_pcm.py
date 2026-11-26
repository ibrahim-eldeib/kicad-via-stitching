"""Build the Plugin and Content Manager package.

  python tools/build_pcm.py

Writes dist/<identifier>-<version>.zip containing metadata.json, plugins/ and resources/,
then prints the download_sha256 / download_size / install_size values that the version
entry needs when the package is submitted to a PCM repository.
"""
import hashlib
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_FILES = ["__init__.py", "engine.py", "dialog.py", "preview.py", "cli.py", "icon.png", "icon_dark.png"]


def main():
    with open(os.path.join(ROOT, "metadata.json"), encoding="utf-8") as f:
        meta = json.load(f)
    version = meta["versions"][0]["version"]
    # inside the package, the version entry must not carry download fields
    for v in meta["versions"]:
        for k in ("download_url", "download_sha256", "download_size", "install_size"):
            v.pop(k, None)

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
            z.writestr(name, data)

    data = open(out, "rb").read()
    print("wrote", os.path.relpath(out, ROOT))
    print(json.dumps({
        "version": version,
        "download_sha256": hashlib.sha256(data).hexdigest(),
        "download_size": len(data),
        "install_size": sum(len(d) for d in files.values()),
    }, indent=2))


if __name__ == "__main__":
    main()
