"""Phase 2: the result contract (analysis/contract.py) -- label precedence,
model_version, and enforcement across a whole result."""
import copy

import numpy as np
import pytest

from analysis import contract as C


MV = C.model_version({"producer": "abc"}, commit={"commit": "deadbeef", "dirty": False,
                                                  "diff_sha256": None})


def _out(value=0.5, **kw):
    args = dict(validation_status="unvalidated", coverage=C.coverage(1.0, "aoi"),
                data_sources=["src"], model_version=MV)
    args.update(kw)
    return C.output(value, **args)


def _result(outputs):
    return {"model_version": MV, "outputs": outputs}


# ── precedence ──

def test_precedence_is_worst_first():
    assert C.VALIDATION_PRECEDENCE == ("retired", "failed", "unavailable", "placeholder",
                                       "unvalidated", "validated_baseline", "validated")
    assert C.worst("validated", "unvalidated") == "unvalidated"
    assert C.worst("unvalidated", "placeholder") == "placeholder"
    assert C.worst("placeholder", "failed") == "failed"
    assert C.worst("failed", "placeholder", "unvalidated", "validated") == "failed"
    assert C.worst("failed", "retired") == "retired"


def test_unknown_label_is_refused():
    with pytest.raises(C.ContractError):
        C.worst("unvalidated", "probably_fine")


# ── C70: exactly the validated configuration keeps `validated`, scoped ──

def test_a_validated_output_without_a_scope_is_refused():
    o = _out()
    o["validation_status"] = "validated"
    with pytest.raises(C.ContractError):
        C.check_output(o)
    o["validated_scope"] = {"events": ["e"], "regions": ["r"], "input_versions": {"d": "1"}}
    C.check_output(o)


# ── model_version ──

def test_model_version_tracks_code_and_artifacts():
    a = C.model_version({"p": "1"}, commit={"commit": "c1", "diff_sha256": None})
    assert C.model_version({"p": "1"}, commit={"commit": "c1", "diff_sha256": None}) == a
    assert C.model_version({"p": "2"}, commit={"commit": "c1", "diff_sha256": None})["version_id"] \
        != a["version_id"]
    assert C.model_version({"p": "1"}, commit={"commit": "c2", "diff_sha256": None})["version_id"] \
        != a["version_id"]
    assert C.model_version({"p": "1"}, commit={"commit": "c1", "diff_sha256": "x"})["version_id"] \
        != a["version_id"]


def test_code_commit_reads_git():
    c = C.code_commit()
    assert len(c["commit"]) == 40


def test_serving_code_does_not_change_the_result_id_but_a_stage_does(tmp_path):
    """Editing analysis/jobs.py (or store.py) leaves version_id, and so the
    result ID, unchanged, committed or not; editing a stage changes both."""
    import subprocess
    from analysis import store

    def git(*a):
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=tmp_path,
                       check=True, capture_output=True)

    files = {"analysis/jobs.py": "A = 1\n", "analysis/store.py": "B = 1\n",
             "analysis/run.py": "STEP = 1\n", "vector/roads.py": "R = 1\n"}
    for f, text in files.items():
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text(text)
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "base")
    window = {"start": "2026-01-01", "end": "2026-03-31"}

    def rid():
        mv = C.model_version({"p": "1"}, commit=C.code_commit(str(tmp_path)))
        return store.result_id((36.77, -1.32, 36.8, -1.3), window, None, mv["version_id"])

    base = rid()
    for serving in ("analysis/jobs.py", "analysis/store.py"):
        (tmp_path / serving).write_text("A = 2  # serving change\n")
        assert rid() == base, f"uncommitted {serving} edit changed the result ID"
        git("commit", "-qam", f"edit {serving}")
        assert rid() == base, f"committed {serving} edit changed the result ID"
    (tmp_path / "analysis/run.py").write_text("STEP = 2\n")
    dirty_stage = rid()
    assert dirty_stage != base
    git("commit", "-qam", "edit a stage")
    assert rid() != base                     # committed stage edit: a new ID too
    (tmp_path / "vector/roads.py").write_text("R = 2\n")
    assert rid() != base


# ── enforcement ──

def test_a_well_formed_result_passes():
    r = _result({"fractions": {"built": _out(), "paved": C.absent(
        "not_computed", reason="item 21", validation_status="placeholder",
        data_sources=["none"], model_version=MV)}})
    assert C.check_result(r) == 2
    assert C.label_summary(r) == {"failed": 0, "unavailable": 0, "placeholder": 1,
                                  "unvalidated": 1, "validated_baseline": 0, "validated": 0}


@pytest.mark.parametrize("key", C.OUTPUT_KEYS)
def test_every_key_is_required(key):
    o = _out()
    del o[key]
    with pytest.raises(C.ContractError):
        C.check_result(_result({"x": o}))


def test_absent_is_never_a_measured_value():
    o = _out()
    o["value"] = None                     # status still "available"
    with pytest.raises(C.ContractError, match="absent must say why"):
        C.check_result(_result({"x": o}))
    o = _out(0.0)
    o["status"] = "not_computed"          # a zero claiming to be unmeasured
    with pytest.raises(C.ContractError, match="measured value"):
        C.check_result(_result({"x": o}))


def test_none_value_needs_an_explicit_status():
    with pytest.raises(C.ContractError):
        _out(None)


def test_non_finite_value_is_refused():
    with pytest.raises(C.ContractError, match="non-finite"):
        _out(float("nan"))


def test_retired_label_cannot_appear_in_the_new_pipeline():
    with pytest.raises(C.ContractError):
        _out(validation_status="retired")


def test_coverage_must_be_a_fraction():
    with pytest.raises(C.ContractError):
        _out(coverage=C.coverage(1.5, "aoi"))
    with pytest.raises(C.ContractError):
        _out(coverage={"basis": "aoi"})


def test_empty_data_sources_refused():
    with pytest.raises(C.ContractError):
        _out(data_sources=[])


def test_nothing_may_sit_beside_the_contract():
    with pytest.raises(C.ContractError, match="outside the contract"):
        C.check_result(_result({"fractions": {"built": _out(), "note": "free text"}}))


def test_every_output_carries_the_results_version():
    other = C.model_version({"producer": "zzz"}, commit={"commit": "x", "diff_sha256": None})
    with pytest.raises(C.ContractError, match="is not the result's"):
        C.check_result(_result({"x": _out(model_version=other)}))


def test_result_without_outputs_is_refused():
    with pytest.raises(C.ContractError):
        C.check_result({"model_version": MV, "outputs": {}})


def test_docs_changes_do_not_change_the_version(tmp_path):
    """A docs-only commit or uncommitted docs edit keeps version_id; a code
    change moves it. Before the fix any tracked edit made the tree dirty."""
    import subprocess
    def git(*a):
        subprocess.run(["git", *a], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@t")
    git("config", "user.name", "t")
    (tmp_path / "analysis").mkdir()
    (tmp_path / "analysis" / "m.py").write_text("x = 1\n")
    (tmp_path / "NOTES.md").write_text("a\n")
    git("add", ".")
    git("commit", "-q", "-m", "code")
    base = C.code_commit(str(tmp_path))
    (tmp_path / "NOTES.md").write_text("b\n")                 # uncommitted docs edit
    assert C.code_commit(str(tmp_path))["diff_sha256"] is None
    git("commit", "-q", "-am", "docs")                        # docs-only commit
    after = C.code_commit(str(tmp_path))
    assert after["commit"] == base["commit"] and after["repo_head"] != base["repo_head"]
    mv = lambda c: C.model_version({"p": "1"}, commit=c)["version_id"]
    assert mv(after) == mv(base)
    (tmp_path / "analysis" / "m.py").write_text("x = 2\n")    # uncommitted code edit
    dirty = C.code_commit(str(tmp_path))
    assert dirty["dirty"] and mv(dirty) != mv(base)
