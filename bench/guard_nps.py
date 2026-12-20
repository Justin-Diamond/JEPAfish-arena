"""Guard an upstream zero denominator in the pinned OpenBench summary view."""
from pathlib import Path

VIEW = Path(__file__).resolve().parents[1] / ".openbench/OpenBench/workloads/view_workload.py"
OLD = b"return round((1000 * nodes) / time_ms) if nodes else 0"
NEW = b"return round((1000 * nodes) / time_ms) if nodes and time_ms > 0 else 0"


def apply():
    source = VIEW.read_bytes()
    if NEW in source:
        return
    if source.count(OLD) != 1 or b"def fetch_result_summaries(" not in source:
        raise RuntimeError("Unrecognized OpenBench summary code. No change applied.")
    VIEW.write_bytes(source.replace(OLD, NEW))
    print("Guarded missing millisecond timings in OpenBench summaries. Applies at server startup.")


if __name__ == "__main__":
    apply()

