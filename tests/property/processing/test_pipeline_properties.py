"""Property-based tests for ``kadi.processing.pipeline`` (FR-DA-42, FR-DA-44, CC-03)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from kadi.processing import Pipeline, PipelineStep

_SIMPLE_TEXT = st.text(
    alphabet=st.characters(
        min_codepoint=33,
        max_codepoint=122,
        blacklist_characters='\\"',
    ),
    min_size=1,
    max_size=12,
)


@st.composite
def _valid_pipeline_steps(draw: st.DrawFn) -> PipelineStep:
    """Generate valid serializable PipelineStep instances across all three kinds."""
    choice = draw(st.sampled_from(["drop_duplicates", "snake_case", "check_ranges"]))
    on_error = draw(st.sampled_from(["raise", "continue"]))
    if choice == "drop_duplicates":
        keep = draw(st.sampled_from(["first", "last", False]))
        return PipelineStep(
            kind="clean",
            operation="drop_duplicates",
            params={"keep": keep},
            on_error=on_error,
        )
    if choice == "snake_case":
        return PipelineStep(
            kind="normalize",
            operation="snake_case_columns",
            params={},
            on_error=on_error,
        )
    low = draw(
        st.floats(min_value=-1e4, max_value=1e3, allow_nan=False, allow_infinity=False)
    )
    high = draw(
        st.floats(min_value=low, max_value=1e4, allow_nan=False, allow_infinity=False)
    )
    return PipelineStep(
        kind="validate",
        operation="check_ranges",
        params={"bounds": {"value": (low, high)}},
        on_error=on_error,
    )


@pytest.mark.property
@pytest.mark.requirement("FR-DA-42")
@given(
    steps=st.lists(_valid_pipeline_steps(), min_size=0, max_size=5),
    name=_SIMPLE_TEXT,
)
@settings(max_examples=40, deadline=None)
def test_pipeline_json_serialization_roundtrip_preserves_equality_and_fingerprint(
    steps: list[PipelineStep],
    name: str,
) -> None:
    """Any valid Pipeline round-trips losslessly through JSON and preserves its fingerprint."""
    pipe = Pipeline(steps=steps, name=name)
    encoded = json.dumps(pipe.to_dict(), sort_keys=True)
    restored = Pipeline.from_dict(json.loads(encoded))

    assert restored == pipe
    assert restored.to_dict() == pipe.to_dict()
    assert restored.fingerprint(
        source_id="sample.csv",
        source_digest="deadbeef",
        read_params={"sep": ","},
    ) == pipe.fingerprint(
        source_id="sample.csv",
        source_digest="deadbeef",
        read_params={"sep": ","},
    )


@pytest.mark.property
@pytest.mark.requirement("FR-DA-44")
@given(
    source_id=_SIMPLE_TEXT,
    source_digest=_SIMPLE_TEXT,
    a=st.integers(min_value=0, max_value=100),
    b=_SIMPLE_TEXT,
)
@settings(max_examples=40, deadline=None)
def test_pipeline_fingerprint_is_key_order_independent_and_deterministic(
    source_id: str,
    source_digest: str,
    a: int,
    b: str,
) -> None:
    """Fingerprint is invariant to dictionary key insertion order in read_params."""
    pipe = Pipeline(steps=[PipelineStep("normalize", "snake_case_columns")])
    fp1 = pipe.fingerprint(
        source_id=source_id,
        source_digest=source_digest,
        read_params={"sheet": b, "header": a},
    )
    fp2 = pipe.fingerprint(
        source_id=source_id,
        source_digest=source_digest,
        read_params={"header": a, "sheet": b},
    )
    assert fp1 == fp2
    assert len(fp1) == 64


@pytest.mark.property
@pytest.mark.requirement("FR-DA-44")
@pytest.mark.requirement("CC-03")
@given(
    values=st.lists(
        st.floats(min_value=-1e5, max_value=1e5, allow_nan=False, allow_infinity=False),
        min_size=1,
        max_size=20,
    )
)
@settings(max_examples=30, deadline=None)
def test_pipeline_run_does_not_mutate_dataframe_and_fingerprint_is_repeatable(
    values: list[float],
) -> None:
    """Running a pipeline on a DataFrame never mutates it and yields deterministic fingerprints."""
    df = pd.DataFrame({"Raw Value": values})
    original = df.copy(deep=True)
    pipe = Pipeline(
        steps=[
            PipelineStep("normalize", "snake_case_columns"),
            PipelineStep("clean", "drop_duplicates"),
        ]
    )
    res1 = pipe.run(df)
    res2 = pipe.run(df)

    pd.testing.assert_frame_equal(df, original)
    pd.testing.assert_frame_equal(res1.data, res2.data)
    assert res1.report.fingerprint == res2.report.fingerprint


@pytest.mark.property
@pytest.mark.requirement("FR-DA-44")
@given(
    first_val=st.integers(min_value=1, max_value=1000),
    delta=st.integers(min_value=1, max_value=1000),
)
@settings(max_examples=25, deadline=None)
def test_local_file_content_change_always_changes_pipeline_fingerprint(
    first_val: int,
    delta: int,
) -> None:
    """Modifying a local file's content always changes the computed pipeline fingerprint."""
    pipe = Pipeline(steps=[PipelineStep("clean", "drop_duplicates")])
    with tempfile.TemporaryDirectory() as tmp:
        csv_path = Path(tmp) / "data.csv"
        csv_path.write_text(f"v\n{first_val}\n", encoding="utf-8")
        fp1 = pipe.run(csv_path).report.fingerprint

        csv_path.write_text(f"v\n{first_val + delta}\n", encoding="utf-8")
        fp2 = pipe.run(csv_path).report.fingerprint

        assert fp1 != fp2
