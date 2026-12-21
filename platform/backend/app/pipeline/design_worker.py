"""Child-process entry point for one AI Inverse Design request.

    python -X faulthandler -m app.pipeline.design_worker <out_dir>

Reads ``_request.json`` from <out_dir>; writes ``_progress.json`` while running and finally
``_result.json`` (success) or ``_error.json`` (a clear, expected optimisation message).
"""
from __future__ import annotations

import os

# The networks are tiny: multi-threaded math libraries add nothing and are a known source of
# hard crashes on some Windows PCs. Must be set before numpy / scipy are imported.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS",
           "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

import faulthandler  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402


def _write(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    out = Path(sys.argv[1])
    crash = open(out / "_crash.log", "w", encoding="utf-8")
    faulthandler.enable(file=crash, all_threads=True)
    from ..routes.common import clean_json
    from . import optimize_v3 as opt
    from .design_job import compute
    req = json.loads((out / "_request.json").read_text(encoding="utf-8"))

    crash_test = os.environ.get("TERA26_TEST_CRASH") == "1"

    def progress(frac, msg):
        if crash_test and frac > 0.3:
            os.abort()  # self-test of the crash-recovery path only
        try:
            _write(out / "_progress.json", {"fraction": round(float(frac), 3), "progress": msg})
        except OSError:
            pass

    try:
        design = compute(req, out, progress)
        _write(out / "_result.json", clean_json(design))
        return 0
    except opt.OptimizationError as e:
        _write(out / "_error.json", {"error": str(e), "expected": True})
        return 2
    except Exception as e:  # noqa: BLE001
        _write(out / "_error.json", {"error": f"{type(e).__name__}: {e}", "expected": False,
                                     "trace": traceback.format_exc()[-3000:]})
        return 3


if __name__ == "__main__":
    sys.exit(main())
