# Problem A setup

Use Linux or WSL with Python 3.10 or newer available as `python3`. The matcher uses the Python standard library and runs on one process without network access or third-party packages. The submitted run was verified on Ubuntu 24.04 with Python 3.12.

If a Debian or Ubuntu machine already has the Python packages in its local package cache, install them with `sudo apt-get --no-download install python3`. For a fresh offline environment, use a Linux image with Python 3.10 or newer preinstalled.

Keep `run.sh` and the Python source files together. From your working directory, pass the paths to the two registers and the desired output. The paths are relative to the directory you run the command from.

```sh
chmod +x run.sh
./run.sh register_a.csv register_b.csv matches.csv
```

`matches.csv` is a headerless UTF-8 CSV with one `a_record_id,b_record_id` pair per row. The program evaluates each pair independently, so a record can have multiple matches.

## Reproduce the checks

Use the provided `check_format.py` and `sample_key.csv` alongside the registers.

```sh
python3 -B check_format.py matches.csv
python3 -B evaluate.py register_a.csv register_b.csv sample_key.csv matches.csv
```

To benchmark on one CPU, use `taskset -c 0 ./run.sh register_a.csv register_b.csv matches.csv` on Linux. If CPU 0 is unavailable, select one of the CPUs shown by `taskset -pc $$`.
