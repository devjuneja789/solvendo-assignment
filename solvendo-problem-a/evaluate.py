#!/usr/bin/env python3
"""Reproduce threshold tuning and evaluate a generated matches.csv."""

import argparse
import csv
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from records import read_register
from scoring import ACCEPTANCE_SCORE, scored_pairs


DEVELOPMENT_CUTOFF = 179
THRESHOLDS = range(82, 107)


@dataclass(frozen=True)
class Metrics:
    true_positives: int
    false_positives: int
    false_negatives: int

    @property
    def precision(self):
        predicted = self.true_positives + self.false_positives
        return self.true_positives / predicted if predicted else 0.0

    @property
    def recall(self):
        positives = self.true_positives + self.false_negatives
        return self.true_positives / positives if positives else 0.0

    @property
    def f1(self):
        denominator = 2 * self.true_positives + self.false_positives + self.false_negatives
        return 2 * self.true_positives / denominator if denominator else 0.0


def measure(predictions, truth):
    true_positives = len(predictions & truth)
    return Metrics(true_positives, len(predictions) - true_positives, len(truth) - true_positives)


def read_sample(path):
    sampled_ids = set()
    truth = set()
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            a_id, b_id = row["a_record_id"], row["b_record_id"]
            sampled_ids.add(a_id)
            if b_id:
                truth.add((a_id, b_id))
    return sampled_ids, truth


def read_sample_predictions(path, sampled_ids):
    with path.open(encoding="utf-8-sig", newline="") as source:
        return {(a_id, b_id) for a_id, b_id in csv.reader(source) if a_id in sampled_ids}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register_a", type=Path)
    parser.add_argument("register_b", type=Path)
    parser.add_argument("sample_key", type=Path)
    parser.add_argument("matches", type=Path)
    parser.add_argument("--claims", type=Path, help="write the score estimate to this JSON file")
    args = parser.parse_args()
    inputs = (args.register_a, args.register_b, args.sample_key, args.matches)
    if args.claims and args.claims.resolve() in {path.resolve() for path in inputs}:
        parser.error("the claims output must be separate from the inputs")

    sampled_ids, truth = read_sample(args.sample_key)
    development_ids = {
        record_id for record_id in sampled_ids
        if hashlib.sha256(record_id.encode("utf-8")).digest()[0] < DEVELOPMENT_CUTOFF
    }
    reserved_ids = sampled_ids - development_ids
    development_truth = {pair for pair in truth if pair[0] in development_ids}
    reserved_truth = truth - development_truth
    if not development_truth or not reserved_truth:
        parser.error("the sample must have positive pairs in both splits")

    sampled_rows = (row for row in read_register(args.register_a) if row["record_id"] in sampled_ids)
    development_scores = []
    expected_predictions = set()
    for a_id, b_id, score in scored_pairs(sampled_rows, read_register(args.register_b)):
        if a_id in development_ids:
            development_scores.append((a_id, b_id, score))
        if score >= ACCEPTANCE_SCORE:
            expected_predictions.add((a_id, b_id))

    # Fit using development labels only. In a tie prefer the lower threshold.
    tuning = {
        threshold: measure({(a, b) for a, b, score in development_scores if score >= threshold}, development_truth)
        for threshold in THRESHOLDS
    }
    best_threshold = max(tuning, key=lambda threshold: tuning[threshold].f1)

    predictions = read_sample_predictions(args.matches, sampled_ids)
    if predictions != expected_predictions:
        parser.error("the supplied matches CSV does not reproduce the current scorer on the sampled records")
    reserved_predictions = {pair for pair in predictions if pair[0] in reserved_ids}
    metrics = measure(reserved_predictions, reserved_truth)

    print(
        f"Development: {len(development_ids):,} A records. Best threshold: {best_threshold} "
        f"(F1 {tuning[best_threshold].f1:.2%}). Scorer threshold: {ACCEPTANCE_SCORE}."
    )
    print(
        f"Reserved: {len(reserved_ids):,} A records, {len(reserved_truth):,} true pairs, "
        f"{metrics.true_positives:,} true positives, {metrics.false_positives:,} false positives, "
        f"{metrics.false_negatives:,} false negatives."
    )
    print(f"Precision: {metrics.precision:.2%} | Recall: {metrics.recall:.2%} | F1: {metrics.f1:.2%}")

    if args.claims:
        threshold_description = (
            f"Threshold {ACCEPTANCE_SCORE} maximized pair-level F1 on the development split."
            if best_threshold == ACCEPTANCE_SCORE
            else f"The scorer used threshold {ACCEPTANCE_SCORE}. The development sweep favored {best_threshold}."
        )
        claims = {
            "expected_precision": round(metrics.precision, 6),
            "expected_recall": round(metrics.recall, 6),
            "expected_f1": round(metrics.f1, 6),
            "how_you_measured": (
                f"I split the {len(sampled_ids):,} sample_key.csv A record IDs by a deterministic SHA-256 rule into "
                f"{len(development_ids):,} development records and {len(reserved_ids):,} reserved records, "
                f"keeping all pairs for each A record together. {threshold_description} I compared "
                f"matches.csv against the known pairs for the reserved IDs, including sampled records with "
                f"no match. This gave {metrics.true_positives:,} true positives, {metrics.false_positives:,} "
                f"false positives, and {metrics.false_negatives:,} false negatives. Earlier candidate "
                f"diagnostics used the full sample. These figures estimate performance on unseen data."
            ),
        }
        args.claims.write_text(json.dumps(claims, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
