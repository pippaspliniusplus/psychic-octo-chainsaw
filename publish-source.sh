#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Use an isolated staging tree. Never upload local activity files or binaries.
set -euo pipefail
cd "$(dirname "$0")"
repo=${1:-openExpress-UT}
[[ "$repo" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || { echo "Expected a repository name."; exit 2; }
visibility=${2:---private}
[[ "$visibility" == --private || "$visibility" == --public ]] || exit 2
owner=$(gh api user --jq .login)
[[ -n "$owner" ]] || exit 1
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
files=(README.md LICENSE CHANGELOG.md .gitignore manifest.json build.sh install-adb.sh install-helper.sh publish-source.sh mock.c test.py test_release.py test_mtp.py
       app/LICENSE app/fit.py app/xmldevice.py app/mobile.py app/oecommon.py app/icon.svg app/Main.qml app/openexpress.desktop app/policy.json
       helper/direct.py helper/watch.py)
if gh repo view "$owner/$repo" --json name >/dev/null 2>&1; then
    gh repo clone "$owner/$repo" "$stage"
    if git -C "$stage" rev-parse --verify HEAD >/dev/null 2>&1; then
        [[ "$(git -C "$stage" ls-tree --name-only HEAD)" == LICENSE ]] || {
            echo "Repository has other files. Use a pull request."; exit 1; }
        files=("${files[@]/#LICENSE/}")
        keep=()
        for f in "${files[@]}"; do [[ -z "$f" ]] || keep+=("$f"); done
        files=("${keep[@]}")
    else
        git -C "$stage" symbolic-ref HEAD refs/heads/main
    fi
else
    git -C "$stage" init -q -b main
fi
cp --parents "${files[@]}" "$stage/"
cd "$stage"
git add -- "${files[@]}"
git commit -m 'Add openExpress for Ubuntu Touch 0.3.0 source and regression tests'
bash build.sh
if git remote get-url origin >/dev/null 2>&1; then
    git push origin HEAD
else
    gh repo create "$owner/$repo" "$visibility" --source=. --remote=origin --push
fi
echo "https://github.com/$owner/$repo"
