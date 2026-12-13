"""Utilitaires communs pour la campagne de benchmark P0.4 de KadiPy."""

from __future__ import annotations

import datetime
import gc
import hashlib
import importlib.metadata
import json
import math
import pathlib
import platform
import re
import statistics
import sys
import time
from typing import Any, Callable

BASELINE_VERSION = "v1.2.2"
BASELINE_COMMIT = "5dc02827c2db989b551623ce1624c1959755841d"
DATASET_BUNDLE = "kadipy-benchmark-datasets"
DATASET_VERSION = "1.0.0"

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
DATASET_ROOT = REPO_ROOT / "tests" / "reference" / "datasets" / "v1.0.0"
RESULTS_ROOT = REPO_ROOT / "benchmarks" / "results" / "v1.2.2"
HARDWARE_PROFILE_NAME = "hardware-profile.txt"


def verify_baseline_import() -> dict[str, str]:
    """Vérifie que KadiPy provient bien de l'environnement baseline v1.2.2.

    Returns:
        Dictionnaire contenant le chemin du package, la version et Python.

    Raises:
        RuntimeError: Si le package importé provient du dépôt en refactorisation
            ou ne correspond pas à la version attendue.
    """
    import kadi

    kadi_path = pathlib.Path(kadi.__file__).resolve()
    local_kadi = (REPO_ROOT / "kadi").resolve()
    if local_kadi in kadi_path.parents or kadi_path == local_kadi:
        raise RuntimeError(
            f"Import invalide : {kadi_path} provient du dépôt en cours de "
            "refactorisation. Lancez le script avec 'python -P' depuis "
            "l'environnement kadipy-benchmark-env."
        )

    pkg_version = importlib.metadata.version("kadipy")
    if f"v{pkg_version}" != BASELINE_VERSION:
        raise RuntimeError(
            f"Version KadiPy inattendue : {pkg_version} (attendu {BASELINE_VERSION})."
        )

    return {
        "kadi_file": str(kadi_path),
        "kadi_version": pkg_version,
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
    }


def load_manifest() -> dict[str, Any]:
    """Charge le manifeste des jeux de données de référence.

    Returns:
        Contenu désérialisé de manifest.json.
    """
    manifest_path = DATASET_ROOT / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def get_dataset_file(rel_path: str, verify_hash: bool = True) -> tuple[pathlib.Path, str]:
    """Retourne le chemin absolu et le SHA-256 d'un fichier du bundle P0.3.

    Args:
        rel_path: Chemin relatif dans tests/reference/datasets/v1.0.0/.
        verify_hash: Vérifie l'empreinte SHA-256 par rapport au manifeste.

    Returns:
        Tuple (chemin_absolu, sha256).

    Raises:
        FileNotFoundError: Si le fichier n'existe pas.
        ValueError: Si le fichier est absent du manifeste ou si son hash diffère.
    """
    manifest = load_manifest()
    index = {item["path"]: item for item in manifest["files"]}
    if rel_path not in index:
        raise ValueError(f"Fichier absent du manifeste : {rel_path}")

    fpath = DATASET_ROOT / rel_path
    if not fpath.is_file():
        raise FileNotFoundError(f"Jeu de données introuvable : {fpath}")

    expected_sha = index[rel_path]["sha256"]
    if verify_hash:
        actual_sha = hashlib.sha256(fpath.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(
                f"Empreinte SHA-256 invalide pour {rel_path} : "
                f"{actual_sha} != {expected_sha}"
            )
    return fpath, expected_sha


def compute_percentile(sorted_values: list[float], percentile: float) -> float:
    """Calcule un percentile par interpolation linéaire sur une liste triée.

    Args:
        sorted_values: Valeurs numériques triées par ordre croissant.
        percentile: Percentile souhaité entre 0 et 100.

    Returns:
        Valeur interpolée du percentile.
    """
    if not sorted_values:
        raise ValueError("Impossible de calculer un percentile sur une liste vide.")
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (percentile / 100.0) * (len(sorted_values) - 1)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return sorted_values[low]
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


def measure_operation(
    fn: Callable[[], Any],
    warmups: int = 5,
    repetitions: int = 30,
    setup: Callable[[], None] | None = None,
    validate: Callable[[Any], None] | None = None,
    volume: float | None = None,
    volume_unit: str | None = None,
) -> dict[str, Any]:
    """Mesure le temps d'exécution d'une opération avec préchauffage.

    Args:
        fn: Fonction sans argument représentant l'opération mesurée.
        warmups: Nombre de passages de préchauffage non comptabilisés.
        repetitions: Nombre de répétitions mesurées.
        setup: Préparation exécutée avant chaque passage (hors mesure).
        validate: Validation exécutée sur le dernier résultat (hors mesure).
        volume: Volume traité (lignes, jours, itinéraires) pour le débit.
        volume_unit: Unité du débit (ex. 'rows/s', 'days/s').

    Returns:
        Dictionnaire contenant les échantillons bruts et les métriques calculées.
    """
    last_result = None
    for _ in range(warmups):
        if setup is not None:
            setup()
        last_result = fn()

    samples_ms: list[float] = []
    for _ in range(repetitions):
        if setup is not None:
            setup()
        gc.collect()
        t0 = time.perf_counter()
        last_result = fn()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        samples_ms.append(round(elapsed_ms, 6))

    if validate is not None:
        validate(last_result)

    ordered = sorted(samples_ms)
    median_ms = statistics.median(ordered)
    mean_ms = statistics.mean(ordered)
    stdev_ms = statistics.stdev(ordered) if len(ordered) > 1 else 0.0
    cv_pct = (stdev_ms / mean_ms * 100.0) if mean_ms > 0 else 0.0
    p95_ms = compute_percentile(ordered, 95.0)
    throughput = (
        round(volume / (median_ms / 1000.0), 3)
        if (volume is not None and median_ms > 0)
        else None
    )

    return {
        "samples_ms": samples_ms,
        "metrics": {
            "min_ms": round(ordered[0], 6),
            "median_ms": round(median_ms, 6),
            "mean_ms": round(mean_ms, 6),
            "p95_ms": round(p95_ms, 6),
            "stdev_ms": round(stdev_ms, 6),
            "cv_pct": round(cv_pct, 3),
            "peak_rss_mib": None,
            "throughput_per_second": throughput,
            "throughput_unit": volume_unit,
        },
    }


def build_record(
    *,
    case: str,
    operation: str,
    scope: str,
    workload: str,
    dataset_files: list[dict[str, str]],
    cache_mode: str,
    warmups: int,
    repetitions: int,
    measurement: dict[str, Any],
    notes: str | None = None,
) -> dict[str, Any]:
    """Construit un enregistrement de mesure conforme au schéma P0.4.

    Args:
        case: Identifiant du cas d'utilisation (ex. 'UC-1').
        operation: Nom de l'opération mesurée.
        scope: Périmètre ('unit' ou 'end_to_end').
        workload: Description de la charge de travail.
        dataset_files: Liste de dictionnaires {'path', 'sha256'}.
        cache_mode: Mode cache ('cold', 'warm', 'none').
        warmups: Nombre de warm-ups effectués.
        repetitions: Nombre de répétitions mesurées.
        measurement: Résultat retourné par measure_operation().
        notes: Remarques ou limites éventuelles.

    Returns:
        Dictionnaire prêt à être sérialisé en JSON.
    """
    return {
        "baseline": BASELINE_VERSION,
        "commit": BASELINE_COMMIT,
        "case": case,
        "operation": operation,
        "scope": scope,
        "workload": workload,
        "dataset_bundle": DATASET_BUNDLE,
        "dataset_version": DATASET_VERSION,
        "dataset_files": dataset_files,
        "hardware_profile": HARDWARE_PROFILE_NAME,
        "python_version": platform.python_version(),
        "cache_mode": cache_mode,
        "warmups": warmups,
        "repetitions": repetitions,
        "executed_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"
        ),
        "samples_ms": measurement["samples_ms"],
        "metrics": measurement["metrics"],
        "notes": notes,
    }


def save_timing_results(uc_slug: str, records: list[dict[str, Any]]) -> pathlib.Path:
    """Enregistre les mesures de temps d'une UC dans timing.json.

    Args:
        uc_slug: Nom court du dossier (ex. 'uc1').
        records: Liste des enregistrements de mesure.

    Returns:
        Chemin du fichier timing.json généré.
    """
    out_dir = RESULTS_ROOT / uc_slug
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "timing.json"
    payload = {
        "baseline": BASELINE_VERSION,
        "commit": BASELINE_COMMIT,
        "dataset_bundle": DATASET_BUNDLE,
        "dataset_version": DATASET_VERSION,
        "python_version": platform.python_version(),
        "records": records,
    }
    out_file.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return out_file


def parse_gnu_time_rss_mib(memory_txt_path: pathlib.Path) -> float | None:
    """Extrait le pic RSS (en MiB) depuis un fichier produit par /usr/bin/time -v.

    Args:
        memory_txt_path: Chemin vers le fichier texte de sortie.

    Returns:
        Pic mémoire résidente en MiB, ou None si introuvable.
    """
    if not memory_txt_path.is_file():
        return None
    content = memory_txt_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", content)
    if not match:
        return None
    return round(int(match.group(1)) / 1024.0, 3)

