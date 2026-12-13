"""Exécute les 5 captures P0.3 puis vérifie la reproductibilité par seconde exécution."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


CAPTURES = [
    ("uc1", "capture_uc1.py"),
    ("uc5", "capture_uc5.py"),
    ("uc4", "capture_uc4.py"),
    ("uc3", "capture_uc3.py"),
    ("uc2", "capture_uc2.py"),
]


def run_script(script_path: Path, output_dir: Path | None = None) -> None:
    """Exécute un script de capture dans un sous-processus isolé."""
    cmd = [sys.executable, "-P", str(script_path)]
    if output_dir is not None:
        cmd.extend(["--output-dir", str(output_dir)])
    proc = subprocess.run(cmd, cwd=str(common.REPO_ROOT), check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Échec capture ({proc.returncode}) : {' '.join(cmd)}")


def compare_capture_dirs(dir1: Path, dir2: Path) -> dict:
    """Compare les sorties métier (hors run.json horodaté) de deux exécutions."""
    files1 = sorted(p.name for p in dir1.iterdir() if p.is_file() and p.name != "run.json")
    files2 = sorted(p.name for p in dir2.iterdir() if p.is_file() and p.name != "run.json")
    if files1 != files2:
        return {"reproduced": False, "reason": f"Fichiers différents : {files1} != {files2}"}

    diffs = []
    hashes = {}
    for fname in files1:
        h1 = common.sha256_file(dir1 / fname)
        h2 = common.sha256_file(dir2 / fname)
        hashes[fname] = {"run1_sha256": h1, "run2_sha256": h2, "identical": h1 == h2}
        if h1 != h2:
            diffs.append(fname)

    return {
        "reproduced": len(diffs) == 0,
        "different_files": diffs,
        "files": hashes,
    }


def main() -> int:
    """Lance la capture nominale puis la vérification de reproductibilité."""
    common.verify_baseline_import()
    scripts_dir = Path(__file__).resolve().parent
    report = {}

    with tempfile.TemporaryDirectory() as tmp_root:
        for uc_slug, script_name in CAPTURES:
            script_path = scripts_dir / script_name
            ref_dir = common.OUTPUTS_ROOT / uc_slug
            check_dir = Path(tmp_root) / uc_slug

            print(f"=== Capture 1 ({uc_slug.upper()}) ===")
            run_script(script_path, output_dir=ref_dir)

            print(f"=== Capture 2 / reproductibilité ({uc_slug.upper()}) ===")
            run_script(script_path, output_dir=check_dir)

            cmp_res = compare_capture_dirs(ref_dir, check_dir)
            report[uc_slug] = cmp_res
            status = "REPRODUCED" if cmp_res["reproduced"] else "DIFF_DETECTED"
            print(f"Statut {uc_slug.upper()} : {status}")
            if not cmp_res["reproduced"]:
                print(json.dumps(cmp_res, indent=2, ensure_ascii=False))

    summary_path = common.OUTPUTS_ROOT / "reproducibility_check.json"
    summary_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    all_ok = all(item["reproduced"] for item in report.values())
    print(f"\nBilan reproductibilité : {'5/5 OK' if all_ok else 'ECHEC'} ({summary_path})")
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

