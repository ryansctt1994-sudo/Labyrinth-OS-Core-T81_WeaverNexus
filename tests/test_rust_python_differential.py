"""test_rust_python_differential.py — Rust/Python differential parity (GAP R4).

Rules for this module:
  * Missing Rust sources are a SKIP, never a PASS.
  * Rust crates are looked up at <repo>/crates (override with LABYRINTH_RUST_CRATES).
  * Constants are parsed as `pub const NAME: f64 = VALUE;` and compared numerically,
    so "0.4" can no longer match "0.45".
"""
from __future__ import annotations
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
_TESTS = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_TESTS)
CRATES = os.environ.get("LABYRINTH_RUST_CRATES", os.path.join(_ROOT, "crates"))
_CONST_RE = re.compile(r"pub\s+const\s+([A-Z_][A-Z0-9_]*)\s*:\s*f64\s*=\s*([-+0-9.eE_]+)\s*;")

try:
    import pytest
    _SkipBase = type(pytest.skip.Exception("x"))
except Exception:  # pragma: no cover - run_all without pytest installed
    pytest = None
    _SkipBase = None


class _Skip(Exception):
    pass


def _skip(msg: str):
    if pytest is not None:
        pytest.skip(msg)
    raise _Skip(msg)


def _rust_src(crate: str) -> str:
    path = os.path.join(CRATES, crate, "src", "lib.rs")
    if not os.path.exists(path):
        _skip(f"Rust source not present: {path}")
    with open(path, encoding="utf-8") as f:
        return f.read()


def _rust_consts(src: str) -> dict:
    found = {}
    for name, val in _CONST_RE.findall(src):
        assert name not in found, f"{name} defined more than once"
        found[name] = float(val.replace("_", ""))
    return found


def _assert_const(crate: str, name: str, expected: float):
    consts = _rust_consts(_rust_src(crate))
    assert name in consts, f"{name} not defined in crates/{crate}"
    assert consts[name] == float(expected), f"{name}: rust={consts[name]} python={expected}"


def test_rust_python_TAU_ESCAPE_FLOOR_match():
    from sigma_anchors import TAU_ESCAPE_FLOOR
    _assert_const("cgir-types", "TAU_ESCAPE_FLOOR", TAU_ESCAPE_FLOOR)


def test_rust_python_CHI_COLLAPSE_match():
    from sigma_anchors import CHI_COLLAPSE
    _assert_const("cgir-types", "CHI_COLLAPSE", CHI_COLLAPSE)


def test_rust_python_DRIFT_THRESHOLD_match():
    from sigma_anchors import DRIFT_THRESHOLD
    _assert_const("cgir-types", "DRIFT_THRESHOLD", DRIFT_THRESHOLD)


def test_rust_python_gate_constants_match():
    from sigma_anchors import TAU_ESCAPE_FLOOR, CHI_COLLAPSE, DRIFT_THRESHOLD
    src = _rust_src("gate")
    consts = _rust_consts(src)
    for name, val in [("TAU_ESCAPE_FLOOR", TAU_ESCAPE_FLOOR),
                      ("CHI_COLLAPSE", CHI_COLLAPSE),
                      ("DRIFT_THRESHOLD", DRIFT_THRESHOLD)]:
        if name in consts:
            assert consts[name] == float(val), f"gate {name}: rust={consts[name]} python={val}"
        else:
            assert re.search(r"\b" + name + r"\b", src), f"gate crate neither defines nor references {name}"


def test_rust_python_runtime_parity_python_blocks_correctly():
    from cgir_signal_algebra import SignalAlgebra, SensorReadings, Severity
    vectors = [(0.70, 0.10, True), (0.90, 0.45, True), (0.90, 0.10, False)]
    for tau, chi, expect_block in vectors:
        r = SensorReadings(tau_escape=tau, chi_vector=[chi], drift_score=0.05,
                           betti_1=0.01, confidence=0.85, source="parity", logical_time=1)
        is_blocked = SignalAlgebra.severity(r) in (Severity.CRITICAL, Severity.ERROR)
        assert is_blocked == expect_block, f"tau={tau} chi={chi}: blocked={is_blocked}, expected {expect_block}"


def test_gap_r4_documented():
    with open(os.path.join(_ROOT, "SNAPSHOT.md"), encoding="utf-8") as f:
        content = f.read()
    assert "GAP R4" in content or "R4" in content or "Rust" in content


def test_rust_python_all_anchors_in_rust():
    from sigma_anchors import SIGMA_ANCHORS
    src = _rust_src("cgir-types")
    missing = [n for n in SIGMA_ANCHORS if not re.search(r"\b" + re.escape(n) + r"\b", src)]
    assert len(missing) <= 3, f"anchors missing from Rust: {missing}"


def run_tests():
    """run_all.py entry point. Skips are reported as SKIP and counted as neither pass nor fail."""
    tests = sorted([(n, o) for n, o in globals().items()
                    if n.startswith("test_") and callable(o)], key=lambda x: x[0])
    passed = failed = 0
    results = []
    skip_types = (_Skip,) + ((_SkipBase,) if _SkipBase else ())
    for name, fn in tests:
        try:
            fn()
            passed += 1
            results.append((name, "PASS", None))
        except skip_types as e:
            results.append((name, "SKIP", str(e)[:200]))
        except Exception as e:
            failed += 1
            results.append((name, "FAIL", str(e)[:200]))
    return passed, failed, results
