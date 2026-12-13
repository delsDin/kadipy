"""Orchestrateur de la campagne complète P0.4 pour KadiPy v1.2.2."""

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


BENCHMARKS = [
    ("uc1", "benchmark_uc1.py", "pipeline_complete"),
    ("uc2", "benchmark_uc2.py", "seasonal_analysis_complete"),
    ("uc3", "benchmark_uc3.py", "water_balance_complete_120d"),
    ("uc4", "benchmark_uc4.py", "commercial_decision_complete"),
    ("uc5", "benchmark_uc5.py", "logistics_cost_complete"),
]


def run_subprocess(cmd: list[str]) -> None:
    """Exécute une commande et lève une erreur si son code retour est non nul."""
    proc = subprocess.run(cmd, cwd=str(common.REPO_ROOT), check=False)
    if proc.returncode != 0:
        raise RuntimeError(
            f"Échec de la commande (code {proc.returncode}) : {' '.join(cmd)}"
        )


def run_campaign() -> int:
    """Exécute tous les benchmarks (temps + RSS isolé) et génère summary.csv."""
    common.verify_baseline_import()
    scripts_dir = Path(__file__).resolve().parent
    summary_rows = []

    for uc_slug, script_name, nominal_op in BENCHMARKS:
        script_path = scripts_dir / script_name
        uc_out_dir = common.RESULTS_ROOT / uc_slug
        uc_out_dir.mkdir(parents=True, exist_ok=True)
        mem_file = uc_out_dir / "memory.txt"

        print(f"=== Exécution {uc_slug.upper()} (temps) ===")
        run_subprocess([sys.executable, "-P", str(script_path)])

        print(f"=== Exécution {uc_slug.upper()} (mémoire RSS isolée) ===")
        run_subprocess(
            [
                "/usr/bin/time",
                "-v",
                "-o",
                str(mem_file),
                sys.executable,
                "-P",
                str(script_path),
                "--memory-only",
            ]
        )

        peak_rss = common.parse_gnu_time_rss_mib(mem_file)
        timing_file = uc_out_dir / "timing.json"
        timing_data = json.loads(timing_file.read_text(encoding="utf-8"))

        for rec in timing_data["records"]:
            if rec["operation"] == nominal_op and rec["cache_mode"] in ("cold", "none", "warm"):
                if rec["metrics"]["peak_rss_mib"] is None:
                    rec["metrics"]["peak_rss_mib"] = peak_rss
            m = rec["metrics"]
            summary_rows.append(
                {
                    "baseline": rec["baseline"],
                    "case": rec["case"],
                    "operation": rec["operation"],
                    "scope": rec["scope"],
                    "workload": rec["workload"],
                    "cache_mode": rec["cache_mode"],
                    "warmups": rec["warmups"],
                    "repetitions": rec["repetitions"],
                    "min_ms": m["min_ms"],
                    "median_ms": m["median_ms"],
                    "mean_ms": m["mean_ms"],
                    "p95_ms": m["p95_ms"],
                    "stdev_ms": m["stdev_ms"],
                    "cv_pct": m["cv_pct"],
                    "peak_rss_mib": m["peak_rss_mib"],
                    "throughput_per_second": m["throughput_per_second"],
                    "throughput_unit": m["throughput_unit"] or "",
                }
            )

        timing_file.write_text(
            json.dumps(timing_data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"{uc_slug.upper()} peak RSS nominal : {peak_rss} MiB")

    summary_csv = common.RESULTS_ROOT / "summary.csv"
    fieldnames = list(summary_rows[0].keys())
    with summary_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"\nCampagne terminée : {len(summary_rows)} lignes dans {summary_csv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_campaign())

