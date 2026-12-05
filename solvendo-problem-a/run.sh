#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    printf 'Usage: %s register_a.csv register_b.csv matches.csv\n' "$0" >&2
    exit 2
fi

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec python3 -B -E -S "$script_dir/reconcile.py" "$@"
