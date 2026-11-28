#!/usr/bin/env bash
# WP04-A dry preparation. Candidate execution is gated on #487.
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage:
  qualify-local.sh --dry-run
  qualify-local.sh --image IMAGE --expected-image-digest DIGEST --expected-report-sha256 HEX --evidence-dir DIR

The image form is reserved for authorized qualification after integration.
The dry form writes the planned inventory as JSON to stdout.
USAGE
}

if (( $# == 1 )); then
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --dry-run)
            script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
            exec python "$script_dir/browser_acceptance.py" --dry-run
            ;;
    esac
fi

declare -A options=()
while (( $# >= 2 )); do
    case "$1" in
        --image|--expected-image-digest|--expected-report-sha256|--evidence-dir)
            if [[ -v "options[$1]" || -z "$2" || "$2" == --* ]]; then
                break
            fi
            options["$1"]=$2
            shift 2
            ;;
        *) break ;;
    esac
done
if (( $# != 0 || ${#options[@]} != 4 )) ||
    [[ ! "${options[--expected-image-digest]}" =~ ^sha256:[0-9a-f]{64}$ ||
       ! "${options[--expected-report-sha256]}" =~ ^[0-9a-f]{64}$ ]]; then
    usage >&2
    exit 2
fi

printf '%s\n' 'BLOCKED: image qualification requires the #487 candidate, approved tooling and execution authority.' >&2
exit 3
