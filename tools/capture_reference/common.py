"""Utilitaires communs pour la capture des références P0.3 sur KadiPy v1.2.2."""

from __future__ import annotations

import datetime
import hashlib
import importlib.metadata
import io
import json
import logging
import math
import pathlib
import platform
import subprocess
import sys
import warnings
from contextlib import contextmanager
from typing import Any

import numpy as np
import pandas as pd
import yaml

BASELINE_VERSION = "1.2.2"
BASELINE_COMMIT = "5dc02827c2db989b551623ce1624c1959755841d"
DATASET_BUNDLE = "kadipy-reference-datasets"
DATASET_VERSION = "1.0.0"
ENVIRONMENT_LOCK = "docs/audit/performance/dependencies-v1.2.2.txt"

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
BASELINE_WORKTREE = REPO_ROOT.parent / "kadipy-v1.2.2-baseline"
DATASET_ROOT = REPO_ROOT / "tests" / "reference" / "datasets" / "v1.0.0"
OUTPUTS_ROOT = REPO_ROOT / "tests" / "reference" / "outputs" / "v1.2.2"


def verify_baseline_import() -> dict[str, str]:
    """Vérifie le package KadiPy importé et le commit du worktree baseline.

    Returns:
        Métadonnées sur l'environnement d'exécution.

    Raises:
        RuntimeError: Si le package ne provient pas de l'environnement isolé
            ou si le commit du worktree ne correspond pas à v1.2.2.
    """
    import kadi

    kadi_path = pathlib.Path(kadi.__file__).resolve()
    local_kadi = (REPO_ROOT / "kadi").resolve()
    if local_kadi in kadi_path.parents or kadi_path == local_kadi:
        raise RuntimeError(
            f"Import invalide : {kadi_path} provient du dépôt en refactorisation. "
            "Utilisez 'python -P' avec ../kadipy-benchmark-env/."
        )

    pkg_version = importlib.metadata.version("kadipy")
    if pkg_version != BASELINE_VERSION:
        raise RuntimeError(
            f"Version KadiPy inattendue : {pkg_version} (attendu {BASELINE_VERSION})."
        )

    commit = subprocess.check_output(
        ["git", "-C", str(BASELINE_WORKTREE), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    if commit != BASELINE_COMMIT:
        raise RuntimeError(
            f"Commit baseline inattendu : {commit} (attendu {BASELINE_COMMIT})."
        )

    return {
        "kadi_file": str(kadi_path),
        "package_version": pkg_version,
        "python_version": platform.python_version(),
        "baseline_commit": commit,
    }


def sha256_file(path: pathlib.Path) -> str:
    """Calcule l'empreinte SHA-256 hexadécimale d'un fichier."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def get_dataset_file(rel_path: str) -> tuple[pathlib.Path, dict[str, Any]]:
    """Charge et vérifie un fichier du bundle manifest.yaml.

    Args:
        rel_path: Chemin relatif dans tests/reference/datasets/v1.0.0/.

    Returns:
        Tuple (chemin_absolu, entrée_manifeste).
    """
    manifest = yaml.safe_load((DATASET_ROOT / "manifest.yaml").read_text(encoding="utf-8"))
    index = {item["path"]: item for item in manifest["files"]}
    if rel_path not in index:
        raise ValueError(f"Fichier absent de manifest.yaml : {rel_path}")
    entry = index[rel_path]
    fpath = DATASET_ROOT / rel_path
    if not fpath.is_file():
        raise FileNotFoundError(f"Jeu de données introuvable : {fpath}")
    actual = sha256_file(fpath)
    if actual != entry["sha256"]:
        raise ValueError(
            f"SHA-256 invalide pour {rel_path} : {actual} != {entry['sha256']}"
        )
    return fpath, entry


def json_safe(obj: Any) -> Any:
    """Convertit récursivement un objet Python/NumPy/Pandas en structure JSON."""
    if obj is None or isinstance(obj, (bool, str, int)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, datetime.datetime, datetime.date)):
        return obj.isoformat()
    if isinstance(obj, pathlib.Path):
        return str(obj)
    if isinstance(obj, np.ndarray):
        return [json_safe(x) for x in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [json_safe(x) for x in obj]
    if isinstance(obj, pd.Series):
        return json_safe(obj.to_dict())
    if isinstance(obj, pd.DataFrame):
        return json_safe(obj.to_dict(orient="records"))
    return str(obj)


@contextmanager
def capture_diagnostics():
    """Capture les logs kadi et les avertissements Python pendant un scénario."""
    log_stream = io.StringIO()
    handler = logging.StreamHandler(log_stream)
    handler.setFormatter(logging.Formatter("%(levelname)s - %(name)s - %(message)s"))
    kadi_logger = logging.getLogger("kadi")
    prev_level = kadi_logger.level
    kadi_logger.setLevel(logging.INFO)
    kadi_logger.addHandler(handler)

    captured_warnings: list[dict[str, str]] = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            yield captured_warnings, log_stream
        finally:
            kadi_logger.removeHandler(handler)
            kadi_logger.setLevel(prev_level)
            for w in caught:
                captured_warnings.append(
                    {
                        "category": w.category.__name__,
                        "message": str(w.message),
                    }
                )


def write_capture_outputs(
    *,
    uc_slug: str,
    case_id: str,
    env_info: dict[str, str],
    parameters: dict[str, Any],
    input_files: list[dict[str, str]],
    result_payload: dict[str, Any],
    extra_outputs: list[pathlib.Path],
    log_text: str,
    captured_warnings: list[dict[str, str]],
    random_seed: int | None = None,
    network_mode: str = "disabled_or_mocked",
    output_dir: pathlib.Path | None = None,
) -> pathlib.Path:
    """Enregistre result.json, execution.log et run.json avec empreintes SHA-256."""
    out_dir = output_dir if output_dir is not None else (OUTPUTS_ROOT / uc_slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    result_file = out_dir / "result.json"
    result_file.write_text(
        json.dumps(json_safe(result_payload), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    log_file = out_dir / "execution.log"
    lines = []
    if log_text.strip():
        lines.append("=== LOGS KADI ===")
        lines.append(log_text.strip())
    if captured_warnings:
        lines.append("=== WARNINGS PYTHON ===")
        for item in captured_warnings:
            lines.append(f"{item['category']}: {item['message']}")
    if not lines:
        lines.append("(aucun log ni avertissement)")
    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    output_entries = []
    for fpath in [result_file, *extra_outputs, log_file]:
        output_entries.append(
            {
                "filename": fpath.name,
                "size_bytes": fpath.stat().st_size,
                "sha256": sha256_file(fpath),
            }
        )

    run_meta = {
        "case_id": case_id,
        "baseline_version": BASELINE_VERSION,
        "baseline_commit": env_info["baseline_commit"],
        "dataset_bundle": DATASET_BUNDLE,
        "dataset_version": DATASET_VERSION,
        "python_version": env_info["python_version"],
        "package_version": env_info["package_version"],
        "environment_lock": ENVIRONMENT_LOCK,
        "network_mode": network_mode,
        "random_seed": random_seed,
        "started_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"
        ),
        "parameters": json_safe(parameters),
        "inputs": input_files,
        "warnings_count": len(captured_warnings),
        "outputs": output_entries,
    }

    run_file = out_dir / "run.json"
    run_file.write_text(
        json.dumps(run_meta, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return out_dir

