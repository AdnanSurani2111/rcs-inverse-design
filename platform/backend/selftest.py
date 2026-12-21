"""Interpreter self-test used by run.bat when the app fails to import.

Runs a fixed, deterministic workload (base85 round trip, hashing, nested-dict walking -
the same kinds of operations that failed on the affected PC) several times. On a healthy
Python every round gives the identical result. Different results, or exceptions, mean the
Python process itself is being disturbed (security / injection software, a damaged Python
installation or unstable memory) - not a problem in the GUI code.
"""
import base64
import hashlib
import random
import sys


def workload() -> str:
    rnd = random.Random(1234)
    data = bytes(rnd.getrandbits(8) for _ in range(400_000))
    enc = base64.b85encode(data)
    if base64.b85decode(enc) != data:
        raise RuntimeError("base85 round trip mismatch")
    tree = {"type": "root", "schema": {"type": "list", "items": [{"type": "int", "v": i} for i in range(2000)]}}

    def walk(node, depth=0):
        if isinstance(node, dict):
            node.get("schema")
            return sum(walk(v, depth + 1) for v in node.values())
        if isinstance(node, list):
            return sum(walk(v, depth + 1) for v in node)
        return 1
    n = walk(tree)
    return hashlib.sha256(enc + str(n).encode()).hexdigest()


def main() -> int:
    results, errors = [], []
    for i in range(5):
        try:
            results.append(workload())
        except Exception as e:  # noqa: BLE001
            errors.append(f"round {i + 1}: {type(e).__name__}: {e}")
    ok = not errors and len(set(results)) == 1
    print(f"[selftest] Python {sys.version.split()[0]} at {sys.executable}")
    if ok:
        print("[selftest] PASS - this Python gives consistent results.")
        return 0
    print("[selftest] FAIL - this Python gives inconsistent results:")
    for e in errors:
        print("   ", e)
    if len(set(results)) > 1:
        print(f"    {len(set(results))} different answers for the same calculation")
    return 1


if __name__ == "__main__":
    sys.exit(main())
