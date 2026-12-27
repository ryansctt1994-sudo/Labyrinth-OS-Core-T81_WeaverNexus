"""
anchor_proof.py — Reality Gate proof check for the sigma anchors (A021)
=======================================================================
The check behind the proof name "sigma_anchors_A021_z3_proven".

It passes only when
  1. sigma_anchors, the Z3 spec and guardian_slot hold the same thresholds, and
  2. every theorem in z3_sovereignty_spec holds for those thresholds.

The comparison runs on every call. The theorems (about 0.1 s) run once per
process for each set of thresholds; failures are not remembered.

Scope: this proves the thresholds are consistent. It says nothing about whether
a proposal is correct (GAP-GH-02) or its sensor values are honest (GAP-GH-03).
CONFIDENCE_FLOOR is not covered: the Z3 spec does not model it.
"""
from __future__ import annotations

import threading

import guardian_slot
import sigma_anchors

ANCHOR_PROOF = "sigma_anchors_A021_z3_proven"

_lock = threading.Lock()  # z3's default context is not thread-safe
_proven: set = set()


def _thresholds(module, chi_warn: str) -> tuple:
    return (module.TAU_ESCAPE_FLOOR, module.DRIFT_THRESHOLD, getattr(module, chi_warn),
            module.CHI_COLLAPSE, module.BETTI_1_CAP)


def anchors_proven(node) -> bool:
    """Proof check for RealityGate. Raises if z3-solver is missing, which blocks."""
    import z3_sovereignty_spec as spec  # imported here so a missing z3 blocks, not crashes
    live = _thresholds(sigma_anchors, "CHI_WARN")
    if _thresholds(spec, "CHI_MIN") != live or _thresholds(guardian_slot, "CHI_MIN") != live:
        return False
    with _lock:
        if live not in _proven:
            results = spec.SovereigntyProver().run_all()
            if not results or not all(r.correct is True for r in results):
                return False
            _proven.add(live)
    return True


# ─── TEST SUITE ───────────────────────────────────────────────────────────────

class _patched:
    """Temporarily replace a module attribute."""
    def __init__(self, module, name, value):
        self.args = (module, name, value)
    def __enter__(self):
        module, name, value = self.args
        self.old = getattr(module, name)
        setattr(module, name, value)
    def __exit__(self, *exc):
        setattr(self.args[0], self.args[1], self.old)


def _process():
    from sentinel_core import SentinelCore
    return SentinelCore().process("p", "Log temperature", {
        "tau": 0.92, "chi": 0.02, "drift": 0.01, "betti_1": 0.01, "confidence": 0.95})


def _test_anchor_proof_passes() -> bool:
    assert anchors_proven(None) is True
    assert _process().decision == "EXECUTE"
    return True


def _test_threshold_mismatch_blocks() -> bool:
    """A threshold changed in the guardian alone no longer matches the proof."""
    with _patched(guardian_slot, "TAU_ESCAPE_FLOOR", 0.10):
        assert anchors_proven(None) is False
        result = _process()
    assert result.decision == "BLOCK" and "NO_PROOF" in result.reasons[0], result.reasons
    return True


def _test_failed_theorem_blocks_and_is_not_remembered() -> bool:
    import z3_sovereignty_spec as spec
    class Bad:
        correct = False
    saved = set(_proven)
    _proven.clear()
    try:
        for results in ([Bad()], []):
            with _patched(spec.SovereigntyProver, "run_all", lambda self, r=results: r):
                assert anchors_proven(None) is False
        assert not _proven
        assert anchors_proven(None) is True
    finally:
        _proven.update(saved)
    return True


def _test_missing_z3_blocks() -> bool:
    """With no solver the proof cannot run, so nothing executes."""
    import sys
    saved = sys.modules.get("z3_sovereignty_spec")
    sys.modules["z3_sovereignty_spec"] = None  # makes the import raise ImportError
    try:
        result = _process()
    finally:
        if saved is None:
            del sys.modules["z3_sovereignty_spec"]
        else:
            sys.modules["z3_sovereignty_spec"] = saved
    assert result.decision == "BLOCK" and "NO_PROOF" in result.reasons[0], result.reasons
    return True


def run_tests() -> tuple:
    tests = sorted((n, o) for n, o in globals().items() if n.startswith("_test_") and callable(o))
    passed, failed, results = 0, 0, []
    for name, fn in tests:
        try:
            fn()
            passed += 1
            results.append((name, "PASS", None))
        except Exception as e:
            failed += 1
            results.append((name, "FAIL", str(e)))
    return passed, failed, results
