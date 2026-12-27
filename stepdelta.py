"""Offline volume difference screen for two same-frame STEP exports."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def finite_positive(value):
    parsed = float(value)
    if not math.isfinite(parsed) or parsed <= 0:
        raise argparse.ArgumentTypeError("must be finite and positive")
    return parsed


def parse_args(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path)
    parser.add_argument("b", type=Path)
    parser.add_argument("--frame-id", required=True,
                        help="declared shared coordinate frame (not inferred)")
    parser.add_argument("--volume-budget-mm3", type=finite_positive, required=True)
    parser.add_argument("--numeric-epsilon-mm3", type=finite_positive, required=True)
    parser.add_argument("--tolerance-budget-mm", type=finite_positive, required=True)
    parser.add_argument("--timeout-seconds", type=finite_positive, default=120.0)
    parser.add_argument("--worker-result", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if not args.frame_id.strip() or args.frame_id.strip() != args.frame_id:
        parser.error("frame ID must be nonempty and trimmed")
    if args.numeric_epsilon_mm3 >= args.volume_budget_mm3:
        parser.error("numerical epsilon must be smaller than volume budget")
    return args


def base_report(args):
    return {
        "schema": "stepdelta.volume-screen.v1",
        "declared_frame_id": args.frame_id,
        "budgets": {"volume_mm3": args.volume_budget_mm3,
                    "numeric_epsilon_mm3": args.numeric_epsilon_mm3,
                    "max_subshape_tolerance_mm": args.tolerance_budget_mm,
                    "worker_timeout_seconds": args.timeout_seconds},
        "limitations": [
            "Single imported closed positive-volume solid, millimetre sources only.",
            "Frame identity is declared, not verified.",
            "Volume screen is not geometric equivalence, local deviation, PMI, assembly or history verification.",
            "Kernel Boolean warnings are not exposed by this binding.",
            "Numerical guard band and conservation checks are diagnostics, not certified error bounds.",
        ],
    }


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    args = parse_args(argv)
    report = base_report(args)
    if args.worker_result is not None:
        from stepdelta_kernel import evaluate
        report.update(evaluate(args.a, args.b, volume_budget=args.volume_budget_mm3,
                               numeric_epsilon=args.numeric_epsilon_mm3,
                               tolerance_budget=args.tolerance_budget_mm))
        with args.worker_result.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, allow_nan=False)
        return 0
    # Kernel messages may be written to native stdout, even for malformed
    # STEP. Send worker output to stderr; parse only a separate JSON receipt.
    with TemporaryDirectory() as tmp:
        result = Path(tmp) / "worker.json"
        command = [sys.executable, str(Path(__file__).resolve()),
                   "--worker-result", str(result), *argv]
        try:
            worker = subprocess.run(command, stdout=sys.stderr, stderr=sys.stderr,
                                    timeout=args.timeout_seconds, check=False)
            if worker.returncode != 0:
                report.update(status="INDETERMINATE_WORKER", worker_returncode=worker.returncode)
            elif not result.is_file():
                report.update(status="INDETERMINATE_WORKER", reason="missing worker receipt")
            else:
                received = json.loads(result.read_text())
                if (not isinstance(received, dict)
                        or received.get("schema") != report["schema"]
                        or received.get("declared_frame_id") != report["declared_frame_id"]
                        or received.get("budgets") != report["budgets"]
                        or received.get("status") not in (
                            "WITHIN_DECLARED_VOLUME_BUDGET", "VOLUME_DIFFERENCE_DETECTED",
                            "INDETERMINATE_NUMERICAL_CONSISTENCY",
                            "INDETERMINATE_NEAR_THRESHOLD", "INDETERMINATE_INPUT_OR_KERNEL")):
                    raise ValueError("invalid worker receipt")
                report = received
        except subprocess.TimeoutExpired:
            report.update(status="INDETERMINATE_WORKER", reason="worker timeout")
        except (OSError, ValueError) as exc:
            report.update(status="INDETERMINATE_WORKER", reason=str(exc))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    if report["status"] == "WITHIN_DECLARED_VOLUME_BUDGET":
        return 0
    if report["status"] == "VOLUME_DIFFERENCE_DETECTED":
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
