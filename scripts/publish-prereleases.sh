#!/usr/bin/env bash
# Publish missing archived builds only. Existing releases/tags are left unchanged.
set -euo pipefail
cd "$(dirname "$0")/.."
repo=${1:-pippaspliniusplus/psychic-octo-chainsaw}
[[ "$repo" == pippaspliniusplus/psychic-octo-chainsaw ]] || { echo 'Unexpected destination repository' >&2; exit 2; }
head=$(git rev-parse HEAD)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
# A successful list is required: do not mistake an auth/network error for a missing release.
gh release list --repo "$repo" --limit 1000 --json tagName --jq '.[].tagName' > "$work/existing"
for d in $(find builds -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort -V); do
    [[ "$d" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || continue
    if grep -Fxq "v$d" "$work/existing" || grep -Fxq "$d" "$work/existing"; then
        echo "Already released: $d"; continue
    fi
    zip="builds/$d/openExpress-UT-$d.zip"
    click="builds/$d/openexpress.private_${d}_all.click"
    sums="builds/$d/SHA256SUMS"
    (cd "builds/$d" && sha256sum --check SHA256SUMS)
    mkdir -p "$work/$d"
    python3 - "$zip" "$click" "$work/$d" "$d" <<'PY'
import pathlib,sys,zipfile
source,click,dest,version=sys.argv[1:]; dest=pathlib.Path(dest)
with zipfile.ZipFile(source) as archive:
    if archive.testzip() is not None: raise ValueError('Damaged archive')
    matching=[n for n in archive.namelist() if pathlib.PurePosixPath(n).name==pathlib.Path(click).name]
    if len(matching)!=1 or archive.read(matching[0])!=pathlib.Path(click).read_bytes(): raise ValueError('Embedded Click mismatch')
    # Copy only original top-level release docs, not arbitrary archive content.
    for n in archive.namelist():
        p=pathlib.PurePosixPath(n)
        if len(p.parts)==2 and p.suffix.lower()=='.md' and (p.name.startswith('HARDWARE-TEST-') or p.name in {'NOTIFICATIONS.md','README.md','CHANGELOG.md','BLE.md','GPX.md','GPX-BLUETOOTH.md','MASS-STORAGE.md','DEPENDENCIES.md','HISTORY-RECOVERY.md','COMPANION.md','WEATHER.md'}):
            (dest/p.name).write_bytes(archive.read(n))
    if not (dest/'README.md').exists(): raise ValueError('Missing release documentation')
notes=f'Experimental, unsigned openExpress UT {version} development build for Ubuntu Touch.\n\nDownload the version-specific `openExpress-UT-{version}.zip` (exact original source, installation files, documentation, and Click package). Follow the bundled README; use the complete ZIP rather than the Click alone when installing helper services. Verify downloads against `SHA256SUMS`. The automatic GitHub source snapshots represent the repository revision, not this historical build.\n\n'
if version in {'0.44.0','0.45.0','0.46.0','0.47.0','0.47.1','0.47.2','0.47.3'}: notes=notes.replace('exact original source, installation files, documentation, and Click package','source, installation files, privacy-redacted documentation and example fixture names, and original Click package') + '**Known limitation:** Historical sports activity retrieval over Bluetooth remains experimental.\n\n'
if version=='0.39.0': notes+='**Known issue: startup crash reported. Superseded by 0.39.1; do not install this version for new testing.**\n\n'
if version=='0.43.0': notes+='**Known limitation:** ExploreSync historical retrieval responds on-device, but local activity import remains unresolved. Bluetooth activity sync is experimental.\n\n'
if (dest/'CHANGELOG.md').exists():
    lines=(dest/'CHANGELOG.md').read_text(encoding='utf-8',errors='replace').splitlines()
    import re
    heading=next((i for i,line in enumerate(lines) if line.startswith('#') and re.search(r'(?<![\d.])'+re.escape(version)+r'(?![\d.])',line)),None)
    if heading is not None:
        level=len(lines[heading])-len(lines[heading].lstrip('#'))
        end=next((i for i in range(heading+1,len(lines)) if re.match(r'^#{1,'+str(level)+r'}\s',lines[i])),len(lines))
        notes+='\n'.join(lines[heading:end])[:12000]+'\n'
(dest/'release-notes.txt').write_text(notes,encoding='utf-8')
PY
    if [[ -f "builds/$d/RELEASE-NOTES.md" ]]; then cp "builds/$d/RELEASE-NOTES.md" "$work/$d/release-notes.txt"; fi
    docs=("$work/$d/README.md")
    for f in "$work/$d/"*.md; do [[ "$f" == "${docs[0]}" ]] || docs+=("$f"); done
    # An existing tag (if any) is never moved by gh release create.
    gh release create "v$d" "$zip" "$click" "$sums" "${docs[@]}" --repo "$repo" --target "$head" --prerelease --title "openExpress UT $d (prerelease)" --notes-file "$work/$d/release-notes.txt"
done
