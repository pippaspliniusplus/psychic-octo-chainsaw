#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Run the official review tool when installed; never claim approval from local checks.
set -euo pipefail
cd "$(dirname "$0")"
package=${1:-openexpress.private_0.52.11_all.click}
python3 -B test_click.py "$package"
if ! command -v click-review >/dev/null; then
    echo 'OpenStore click-review unavailable; official automated review remains pending.' >&2
    exit 2
fi
click-review "$package"
