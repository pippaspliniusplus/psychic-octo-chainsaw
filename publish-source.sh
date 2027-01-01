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
files=(OPENSTORE-TEST-0.52.11.md OPENSTORE.md PRIVACY.md MIGRATION.md SCREENSHOTS.md HARDWARE-TEST-0.52.10.md install-store-helpers.sh store-preflight.py review-openstore.sh demo-preview.py backup-app-data.py test_openstore.py README.md LICENSE CHANGELOG.md INSTALLATION.md SIGNING.md SEARCH-KEYBOARD.md HARDWARE-TEST-0.52.5.md HARDWARE-TEST-0.52.6.md HARDWARE-TEST-0.52.7.md HARDWARE-TEST-0.52.8.md .gitignore manifest.json build.sh install-click.sh namespace-install-click.sh package-signing.py sign-phone.sh trust-click-key.sh test_signing.py install-adb.sh install-phone.sh mount-garmin.sh install-helper.sh startup-check.sh publish-source.sh mock.c test.py test_install_click.py test_dependencies.py test_mass.py test_usb_lifecycle.py test_history.py test_v039.py test_v040.py test_v041.py test_v042.py test_v043.py test_v044.py test_v045.py test_v046.py test_v047.py test_v0471.py test_v0472.py test_v0473.py test_v048.py test_v0481.py test_v049.py test_v0495.py test_v0496.py test_v0497.py test_v0498.py test_v0499.py test_v050.py test_v0501.py test_v051.py test_v0511.py test_v0513.py test_v052.py test_v0521.py test_qml_startup.py test_pairing.py test_sports.py test_health.py test_wellness.py test_calendar.py test_calendar.js test_insights.py test_counters.py test_movement.py test_calories.py test_fitness.py test_breathing.py test_training.py test_readiness.py test_scale.py test_scale_health.py test_bloodpressure.py test_manual.py test_reports.py test_gpx.py test_gpx_ble.py test_insights.js test_search_keyboard.js test_click.py test_release.py test_mtp.py test_ble.py BLE.md DEPENDENCIES.md MASS-STORAGE.md GPX.md GPX-BLUETOOTH.md HISTORY-RECOVERY.md COMPANION.md WEATHER.md NOTIFICATIONS.md HARDWARE-TEST-0.51.0.md HARDWARE-TEST-0.51.1.md HARDWARE-TEST-0.51.3.md HARDWARE-TEST-0.51.4.md HARDWARE-TEST-0.52.0.md HARDWARE-TEST-0.52.1.md
       app/LICENSE app/fit.py app/explore_summary.py app/fitarchive.py app/diagnostics.py app/usb_jobs.py app/fitpaths.py app/health.py app/wellness.py app/training.py app/insights.py app/sports.py app/xmldevice.py app/scale.py app/bloodpressure.py app/manual.py app/report_pdf.py app/report_export.py app/gpx.py app/mobile.py app/oecommon.py app/icon.svg app/Main.qml app/ManualEntry.qml app/BloodPressureChart.qml app/HealthChart.qml app/SleepChart.qml app/MonthCalendar.qml app/PeriodControl.qml app/PeriodChart.qml app/openexpress.desktop app/policy.json
       helper/direct.py helper/mass.py helper/watch.py helper/gpx_usb.py helper/gpx_ble.py helper/bluez.py helper/gfdi.py helper/exploresync.py helper/companion.py helper/findphone.py helper/weather.py helper/weather_auth.py helper/weather_http.py helper/weather_codec.py helper/weather_location.py helper/calls.py helper/notifications.py helper/companion_runtime.py helper/ble.py helper/reports.py helper/dependencies.py)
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
git commit -m 'Add openExpress for Ubuntu Touch 0.52.11 source and regression tests'
bash build.sh
if git remote get-url origin >/dev/null 2>&1; then
    git push origin HEAD
else
    gh repo create "$owner/$repo" "$visibility" --source=. --remote=origin --push
fi
echo "https://github.com/$owner/$repo"
