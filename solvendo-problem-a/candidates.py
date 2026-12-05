#!/usr/bin/env python3
"""Retrieve and benchmark candidate pairs before match scoring."""

import argparse
import csv
import heapq
import re
import unicodedata
from collections import Counter, defaultdict
from math import isqrt
from time import perf_counter

from records import WORD, normalize_name, read_register


TOKEN_POSTING_LIMIT = 240
TRIGRAM_POSTING_LIMIT = 600
TRIGRAM_QUERY_LIMIT = 10
TOKEN_CANDIDATE_LIMIT = 12
TRIGRAM_CANDIDATE_LIMIT = 16
ADDRESS_POSTING_LIMIT = 40
REFERENCE = re.compile(r"[AB]([0-9]{8})", re.IGNORECASE)


def name_tokens(name):
    return {token for token in name.split() if len(token) >= 3 and token != "and"}


def name_trigrams(name):
    # Removing spaces lets the same grams survive a split or merged word.
    compact = "".join(name.split())
    if len(compact) < 3:
        return set()
    padded = f"^{compact}$"
    return {padded[start : start + 3] for start in range(len(padded) - 2)}


def address_key(address):
    decomposed = unicodedata.normalize("NFKD", address.casefold())
    words = WORD.findall("".join(char for char in decomposed if not unicodedata.combining(char)))
    if len(words) < 3 or not any(word.isdecimal() for word in words):
        return ""
    return " ".join(words)


def reference_key(reference):
    match = REFERENCE.fullmatch(reference.strip())
    return match[1] if match else ""


def weighted_postings(index, max_postings):
    # Give rarer features more weight and discard the broadest lookup buckets.
    return {
        feature: (isqrt(1_000_000 // len(ids)), ids)
        for feature, ids in index.items()
        if len(ids) <= max_postings
    }


def top_candidates(features, index, limit):
    scores = defaultdict(int)
    for feature in features:
        weight, ids = index.get(feature, (0, ()))
        for record_id in ids:
            scores[record_id] += weight
    return heapq.nsmallest(limit, scores, key=lambda record_id: (-scores[record_id], record_id))


class CandidateIndex:
    """Index the B-side register once and retrieve candidate B IDs for each A row."""

    def __init__(self, records):
        self.names = defaultdict(list)
        self.addresses = defaultdict(list)
        self.references = defaultdict(list)
        token_index = defaultdict(list)
        trigram_index = defaultdict(list)

        for row in records:
            record_id = row["record_id"]
            _, name = normalize_name(row["name"])
            address = address_key(row["address_line"])
            reference = reference_key(row["registry_ref"])

            if name:
                self.names[name].append(record_id)
            if address:
                self.addresses[address].append(record_id)
            if reference:
                self.references[reference].append(record_id)

            for token in name_tokens(name):
                token_index[token].append(record_id)
            for trigram in name_trigrams(name):
                trigram_index[trigram].append(record_id)

        self.tokens = weighted_postings(token_index, TOKEN_POSTING_LIMIT)
        self.trigrams = weighted_postings(trigram_index, TRIGRAM_POSTING_LIMIT)

    def candidate_groups(self, row):
        """Yield the B IDs retrieved by each lookup, before deduplication."""
        _, name = normalize_name(row["name"])
        yield "exact_name", self.names.get(name, ())
        yield "tokens", top_candidates(name_tokens(name), self.tokens, TOKEN_CANDIDATE_LIMIT)
        indexed_trigrams = (gram for gram in name_trigrams(name) if gram in self.trigrams)
        rarest_trigrams = heapq.nsmallest(
            TRIGRAM_QUERY_LIMIT,
            indexed_trigrams,
            key=lambda gram: (-self.trigrams[gram][0], gram),
        )
        yield "trigrams", top_candidates(rarest_trigrams, self.trigrams, TRIGRAM_CANDIDATE_LIMIT)
        address_ids = self.addresses.get(address_key(row["address_line"]), ())
        yield "address", address_ids if len(address_ids) <= ADDRESS_POSTING_LIMIT else ()
        # The prefixes differ across registers. A shared number only proposes a pair.
        yield "reference", self.references.get(reference_key(row["registry_ref"]), ())

    def find(self, row):
        """Return the union of the candidate B IDs for one A row."""
        return {record_id for _, ids in self.candidate_groups(row) for record_id in ids}


def benchmark(register_a, register_b, sample_key):
    with open(sample_key, encoding="utf-8-sig", newline="") as source:
        truth = defaultdict(set)
        for row in csv.DictReader(source):
            if row["b_record_id"]:
                truth[row["a_record_id"]].add(row["b_record_id"])

    start = perf_counter()
    index = CandidateIndex(read_register(register_b))
    index_time = perf_counter() - start
    truth_pairs = sum(map(len, truth.values()))
    timings = defaultdict(float)
    hits = Counter()
    added_hits = Counter()
    counts = Counter()
    found = 0

    start = perf_counter()
    for row in read_register(register_a):
        expected = truth.get(row["record_id"], ())
        candidates = set()
        lookup_start = perf_counter()
        for label, ids in index.candidate_groups(row):
            timings[label] += perf_counter() - lookup_start
            correct = set(ids).intersection(expected)
            hits[label] += len(correct)
            added_hits[label] += len(correct - candidates)
            candidates.update(ids)
            lookup_start = perf_counter()
        counts[len(candidates)] += 1
        found += len(candidates.intersection(expected))

    lookup_time = perf_counter() - start
    total = sum(count * frequency for count, frequency in counts.items())
    rows = sum(counts.values())
    print(f"B-side index built in {index_time:.2f}s. Full A-side scan: {lookup_time:.2f}s.")
    if rows:
        print(f"{total:,} candidate pairs for {rows:,} rows (mean {total / rows:.1f}, max {max(counts)}).")
    if truth_pairs:
        print(f"Candidate recall: {found:,}/{truth_pairs:,} ({found / truth_pairs:.2%}).")
    else:
        print("No positive sample pairs.")
    for label, seconds in timings.items():
        print(f"  {label}: {hits[label]:,} sample hits, +{added_hits[label]:,} in union order, {seconds:.2f}s lookup")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("register_a")
    parser.add_argument("register_b")
    parser.add_argument("sample_key")
    args = parser.parse_args()
    benchmark(args.register_a, args.register_b, args.sample_key)
