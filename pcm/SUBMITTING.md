# Submitting to KiCad's Plugin and Content Manager

The files in `packages/` go into KiCad's package metadata repository,
<https://gitlab.com/kicad/addons/metadata>, through a merge request. Read KiCad's add-on
rules first: <https://dev-docs.kicad.org/en/addons/>.

## Making the files for a release

1. Build and publish the release zip as usual (`python tools/build_pcm.py`, then a GitHub
   release with the zip attached).
2. Download the zip back from the release, then generate the files from that exact zip:

   ```
   python tools/build_pcm.py --submission com.github.ibrahim-eldeib.via-stitching-<version>.zip
   ```

   This writes `packages/<identifier>/metadata.json` (the package metadata plus
   `download_url`, `download_sha256`, `download_size`, `install_size`) and `icon.png`
   (64 × 64). Older versions already in that file are kept.

## Merge request (needs a GitLab account)

1. Fork <https://gitlab.com/kicad/addons/metadata> and clone your fork.
2. Create a branch, not `main` (the repository's CI checks depend on it), e.g.
   `add-via-stitching`.
3. Copy `packages/com.github.ibrahim-eldeib.via-stitching/` from here into the same path in
   the clone. The folder name must equal the `identifier`.
4. Commit and push to your fork. That runs the CI. Under **CI/CD → Pipelines**, the
   `validate` stage must pass. The `build` stage produces a temporary PCM repository you can
   add in KiCad to test the install.
5. Open a merge request from your branch to `kicad/addons/metadata:main`. The KiCad team
   reviews it. After it merges, the official repository can take up to a day to show the
   package.

Updates later: release the new version, regenerate the files as above, and open a new merge
request that changes `metadata.json`.
