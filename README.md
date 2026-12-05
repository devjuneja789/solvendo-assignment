# Solvendo Internship 2026

## Problem A — The Reconciler

Problem A matches company records across two CSV registers. It uses normalized names to retrieve candidates, then scores those pairs using name similarity and corroborating register fields.

From `solvendo-problem-a/`, supply the two registers from the assignment and run this command on Linux or WSL with Python 3.10 or newer.

```sh
./run.sh register_a.csv register_b.csv matches.csv
```

The [Problem A folder](solvendo-problem-a/) includes the matcher, [generated matches](solvendo-problem-a/matches.csv), and [score estimate](solvendo-problem-a/claims.json). The reserved sample yielded 98.62% precision, 88.61% recall, and 93.35% F1. See the [setup and verification instructions](solvendo-problem-a/SETUP.md) to reproduce the run and score.
