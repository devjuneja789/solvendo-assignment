#!/usr/bin/env python3
"""Reconcile company records from two CSV registers."""

import argparse
import csv
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from records import normalize_name, read_register
from scoring import ACCEPTANCE_SCORE, scored_pairs


def read_names(path, *, full_name_only):
    for row in read_register(path):
        full_name, base_name = normalize_name(row["name"])
        key = full_name if full_name_only else base_name
        if key:
            yield row["record_id"], key


def reconcile(register_a, register_b, output, *, full_name_only=False):
    b_ids_by_name = defaultdict(list)
    for record_id, name in read_names(register_b, full_name_only=full_name_only):
        b_ids_by_name[name].append(record_id)

    with open(output, "w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target, lineterminator="\n")
        for a_id, name in read_names(register_a, full_name_only=full_name_only):
            writer.writerows((a_id, b_id) for b_id in b_ids_by_name.get(name, ()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register_a")
    parser.add_argument("register_b")
    parser.add_argument("output")
    baselines = parser.add_mutually_exclusive_group()
    baselines.add_argument("--exact-only", action="store_true", help="use the suffix-free exact baseline")
    baselines.add_argument(
        "--full-name-only",
        action="store_true",
        help="require exact equality with the normalized legal suffix included",
    )
    args = parser.parse_args()
    destination = Path(args.output)
    if destination.resolve() in {Path(args.register_a).resolve(), Path(args.register_b).resolve()}:
        parser.error("the output must be separate from the input registers")
    if args.exact_only or args.full_name_only:
        reconcile(args.register_a, args.register_b, destination, full_name_only=args.full_name_only)
        return

    pairs = scored_pairs(read_register(args.register_a), read_register(args.register_b))
    target = NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=destination.parent, delete=False)
    temporary_path = Path(target.name)
    try:
        with target:
            writer = csv.writer(target, lineterminator="\n")
            for a_id, b_id, score in pairs:
                if score >= ACCEPTANCE_SCORE:
                    writer.writerow((a_id, b_id))
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
