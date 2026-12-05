"""Unit tests for Stage 8 — Key Generation Rate (KGR) Measurement (PA.pdf Section 3.2.8.b & Eq 3.63).

Verifies:
1. Controlled mock clock injection for deterministic KGR rate computation.
2. Strict single accounting of Alice's final key (256 bits; Bob is not duplicate-counted).
3. Statistical acceptance gating (N_accepted = 256 if NIST passes, 0 if NIST fails or inapplicable).
4. Cache warm-up policy (warm_up_bch_cache pre-compiles Galois Numba routines before timed execution).
5. Timing boundaries and independent per-path measurement.
6. Full pipeline KGR measurement on dummy dataset across quant_2bit and prbs_2bit.
7. Artifact exporters (CSV metrics, config JSON, and companion multi-sheet Excel workbook).
8. CLI integration with --nist and --kgr flags.
"""

from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import openpyxl
import pytest

from rssi_skg.cli import main
from rssi_skg.filter import FilterConfig, filter_rssi_channels
from rssi_skg.kgr import (
    RESEARCH_DISCLAIMER_KGR,
    KGRConfig,
    MultiPathKGRResult,
    PathKGRResult,
    export_evaluation_workbook_xlsx,
    export_kgr_config_json,
    export_kgr_metrics_csv,
    measure_multipath_kgr,
    warm_up_bch_cache,
)
from rssi_skg.loader import load_rssi_workbook
from rssi_skg.nist import (
    KeyRandomnessResult,
    MultiPathNISTResult,
    NISTConfig,
    NISTTestResult,
    evaluate_key_randomness,
    evaluate_pa_keys_randomness,
)
from rssi_skg.prbs import PRBSConfig, expand_channels_prbs
from rssi_skg.privacy_amplification import PrivacyAmplificationConfig, amplify_privacy_all_paths
from rssi_skg.quantization import QuantizationConfig, quantize_channels
from rssi_skg.reconciliation import ReconciliationConfig, reconcile_all_paths


# ==============================================================================
# 1. Controlled Clock Injection & Rate Calculation
# ==============================================================================


class MockTimer:
    """Mock monotonic timer advancing by fixed increments."""

    def __init__(self, step: float = 0.5) -> None:
        self.time = 0.0
        self.step = step

    def __call__(self) -> float:
        val = self.time
        self.time += self.step
        return val


def test_kgr_controlled_mock_clock() -> None:
    """Verify KGR calculation using controlled mock timer across all 4 paths."""
    # Step = 0.5 seconds => Duration T = 0.5 s
    mock_timer = MockTimer(step=0.5)
    raw = load_rssi_workbook("data/raw/dummy/Data 1.xlsx")

    # Pre-build NIST result
    filtered = filter_rssi_channels(raw, FilterConfig())
    quant = quantize_channels(filtered, QuantizationConfig())
    prbs = expand_channels_prbs(quant, PRBSConfig())
    recon = reconcile_all_paths(quant, prbs, ReconciliationConfig(seed=42))
    pa = amplify_privacy_all_paths(recon)
    nist_res = evaluate_pa_keys_randomness(pa, NISTConfig())

    res = measure_multipath_kgr(
        raw_data=raw,
        nist_result=nist_res,
        config=KGRConfig(pre_warm_bch=False),
        timer=mock_timer,
    )

    expected_chunks = {"quant_2bit": 8, "quant_4bit": 15, "prbs_2bit": 30, "prbs_4bit": 30}
    expected_accepted = {"quant_2bit": 8, "quant_4bit": 15, "prbs_2bit": 27, "prbs_4bit": 30}

    for path_name in ["quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit"]:
        path_kgr = res.paths[path_name]
        raw_b = 256 * expected_chunks[path_name]
        acc_b = 256 * expected_accepted[path_name]
        assert path_kgr.raw_generated_bits == raw_b
        assert path_kgr.accepted_bits == acc_b
        assert path_kgr.total_chunks == expected_chunks[path_name]
        assert path_kgr.accepted_chunks == expected_accepted[path_name]
        assert path_kgr.duration_seconds == pytest.approx(0.5, abs=1e-5)
        assert path_kgr.raw_kgr_bps == pytest.approx(raw_b / 0.5, abs=1e-3)
        assert path_kgr.accepted_kgr_bps == pytest.approx(acc_b / 0.5, abs=1e-3)


# ==============================================================================
# 2. Single Key Accounting & Bob Non-Duplication
# ==============================================================================


def test_kgr_single_alice_accounting() -> None:
    """Verify that only Alice's key is counted (no Bob duplicate-counting)."""
    raw = load_rssi_workbook("data/raw/dummy/Data 1.xlsx")
    filtered = filter_rssi_channels(raw, FilterConfig())
    quant = quantize_channels(filtered, QuantizationConfig())
    prbs = expand_channels_prbs(quant, PRBSConfig())
    recon = reconcile_all_paths(quant, prbs, ReconciliationConfig(seed=42))
    pa = amplify_privacy_all_paths(recon)
    nist_res = evaluate_pa_keys_randomness(pa, NISTConfig())

    res = measure_multipath_kgr(
        raw_data=raw,
        nist_result=nist_res,
        config=KGRConfig(pre_warm_bch=True),
    )

    expected_chunks = {"quant_2bit": 8, "quant_4bit": 15, "prbs_2bit": 30, "prbs_4bit": 30}
    for path_name in ["quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit"]:
        path_kgr = res.paths[path_name]
        raw_b = 256 * expected_chunks[path_name]
        # Must be exactly raw_b (Alice only), NEVER 2 * raw_b (Bob duplicated)
        assert path_kgr.raw_generated_bits == raw_b
        assert path_kgr.raw_generated_bits != 2 * raw_b
        assert path_kgr.total_chunks == expected_chunks[path_name]
        # Agreement is recorded separately
        assert path_kgr.alice_bob_exact_match is True


# ==============================================================================
# 3. Statistical Acceptance Gating
# ==============================================================================


def test_kgr_statistical_rejection_gating() -> None:
    """Verify that if NIST acceptance fails for all chunks, accepted_bits=0 and accepted_kgr_bps=0.0."""
    raw = load_rssi_workbook("data/raw/dummy/Data 1.xlsx")

    # Create dummy NIST result where Alice fails
    failing_test = NISTTestResult(
        test_name="Frequency (Monobit)",
        statistic=10.0,
        p_value=0.0001,
        applicable=True,
        passed=False,
        alpha=0.01,
        details={},
        reason="Failed Monobit threshold",
    )
    passing_test = NISTTestResult(
        test_name="Dummy",
        statistic=1.0,
        p_value=0.5,
        applicable=True,
        passed=True,
        alpha=0.01,
        details={},
        reason=None,
    )

    def _make_failing_chunks(path_name: str, count: int) -> list[KeyRandomnessResult]:
        return [
            KeyRandomnessResult(
                path_name=path_name,
                channel_name="Alice",
                channel_role="Legitimate transmitter",
                key_length=256,
                key_hex="0" * 64,
                key_bin="0" * 256,
                monobit=failing_test,
                runs=passing_test,
                approximate_entropy=passing_test,
                overall_accepted=False,
                chunk_index=i,
                pair_name="Alice–Bob",
            )
            for i in range(count)
        ]

    mock_nist_multi = MultiPathNISTResult(
        config=NISTConfig(),
        channel_evaluations={
            "quant_2bit": {"Alice": _make_failing_chunks("quant_2bit", 8)},
            "quant_4bit": {"Alice": _make_failing_chunks("quant_4bit", 16)},
            "prbs_2bit": {"Alice": _make_failing_chunks("prbs_2bit", 17)},
            "prbs_4bit": {"Alice": _make_failing_chunks("prbs_4bit", 25)},
        },
    )

    mock_timer = MockTimer(step=0.25)  # 250 ms
    res = measure_multipath_kgr(
        raw_data=raw,
        nist_result=mock_nist_multi,
        config=KGRConfig(pre_warm_bch=False),
        timer=mock_timer,
    )

    for path_name in ["quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit"]:
        path_kgr = res.paths[path_name]
        assert path_kgr.nist_overall_passed is False
        assert path_kgr.accepted_chunks == 0
        assert path_kgr.accepted_bits == 0
        assert path_kgr.accepted_kgr_bps == 0.0
        assert path_kgr.raw_generated_bits > 0
        assert path_kgr.raw_kgr_bps > 0.0


# ==============================================================================
# 4. Cache Warm-Up Policy
# ==============================================================================


def test_warm_up_bch_cache_execution() -> None:
    """Verify that warm_up_bch_cache executes cleanly without errors."""
    warm_up_bch_cache()


# ==============================================================================
# 5. MultiPath KGR Measurement on Dummy Dataset
# ==============================================================================


def test_measure_multipath_kgr_dummy_data() -> None:
    """Verify realistic measurement on actual dummy dataset across all 4 paths."""
    raw = load_rssi_workbook("data/raw/dummy/Data 1.xlsx")
    filtered = filter_rssi_channels(raw, FilterConfig())
    quant = quantize_channels(filtered, QuantizationConfig())
    prbs = expand_channels_prbs(quant, PRBSConfig())
    recon = reconcile_all_paths(quant, prbs, ReconciliationConfig(seed=42))
    pa = amplify_privacy_all_paths(recon)
    nist_res = evaluate_pa_keys_randomness(pa, NISTConfig())

    res = measure_multipath_kgr(
        raw_data=raw,
        nist_result=nist_res,
        config=KGRConfig(pre_warm_bch=True),
    )

    assert isinstance(res, MultiPathKGRResult)
    expected_chunks = {"quant_2bit": 8, "quant_4bit": 15, "prbs_2bit": 30, "prbs_4bit": 30}
    expected_accepted = {"quant_2bit": 8, "quant_4bit": 15, "prbs_2bit": 27, "prbs_4bit": 30}

    for path_name, n_chunks in expected_chunks.items():
        assert path_name in res.paths
        path_res = res.paths[path_name]
        assert path_res.total_chunks == n_chunks
        assert path_res.accepted_chunks == expected_accepted[path_name]
        assert path_res.raw_generated_bits == 256 * n_chunks
        assert path_res.accepted_bits == 256 * expected_accepted[path_name]
        assert path_res.alice_bob_exact_match is True
        assert path_res.duration_seconds > 0.0
        assert path_res.raw_kgr_bps > 0.0
        assert path_res.accepted_kgr_bps > 0.0
        assert path_res.bch_cache_policy != ""
        assert "filter" in path_res.timer_start_boundary.lower()
        assert "sha256" in path_res.timer_end_boundary.lower()


# ==============================================================================
# 6. KGR Artifact Exporters (CSV, JSON, multi-sheet XLSX)
# ==============================================================================


def test_workbook_exports_all_seven_results(tmp_path: Path) -> None:
    digest = hashlib.sha256(b"nist-regression-143").hexdigest()
    bits = f"{int(digest, 16):0256b}"
    result = evaluate_key_randomness(bits, "quant_2bit", "Alice", "source", digest)
    batch = MultiPathNISTResult(NISTConfig(), {"quant_2bit": {"Alice": [result]}})
    out = export_evaluation_workbook_xlsx(batch, MultiPathKGRResult(KGRConfig(), {}), tmp_path / "seven.xlsx")

    book = openpyxl.load_workbook(out, read_only=True, data_only=True)
    try:
        headers, values = book["NIST Randomness"].values
        row = dict(zip(headers, values))
        assert headers[18] == "Overall Accepted"
        assert row["Key Hex Digest"] == digest
        assert row["Overall Accepted"] == "REJECTED"
        assert row["Cumulative Sums Forward Pass"] == "FAIL"
        assert row["Cumulative Sums Reverse Pass"] == "PASS"
        labels = ("Monobit", "Runs", "ApEn", "Block Frequency",
                  "Cumulative Sums Forward", "Cumulative Sums Reverse", "Longest Run of Ones")
        results = (result.monobit, result.runs, result.approximate_entropy, result.block_frequency,
                   result.cusum_forward, result.cusum_reverse, result.longest_run_of_ones)
        stats = ("s_obs", "Vn(obs)", "chi^2", "chi^2", "z", "z", "chi^2")
        assert sum(name.endswith(" P-val") for name in headers) == 7
        for label, statistic, test in zip(labels, stats, results):
            assert row[f"{label} P-val"] == pytest.approx(test.p_value, rel=2e-14, abs=0)
            assert row[f"{label} {statistic}"] == pytest.approx(test.statistic, rel=2e-14, abs=0)
            assert row[f"{label} Pass"] == ("PASS" if test.passed else "FAIL")
            if label != "Monobit":
                assert row[f"{label} Reason"] == test.reason
    finally:
        book.close()


def test_workbook_marks_missing_and_inapplicable_tests(tmp_path: Path) -> None:
    config = NISTConfig(alpha=0.02, approximate_entropy_m=1, block_frequency_m=8)
    result = evaluate_key_randomness("01" * 128, "quant_2bit", "Alice", "source", "55" * 32, config=config)
    legacy = replace(result, chunk_index=1, block_frequency=None)
    batch = MultiPathNISTResult(config, {"quant_2bit": {"Alice": [result, legacy]}})
    out = export_evaluation_workbook_xlsx(batch, MultiPathKGRResult(KGRConfig(), {}), tmp_path / "states.xlsx")
    book = openpyxl.load_workbook(out, read_only=True, data_only=True)
    try:
        headers, current, old = book["NIST Randomness"].values
        for values, decision in ((current, "N/A"), (old, "NOT RUN")):
            row = dict(zip(headers, values))
            assert row["Block Frequency P-val"] is None
            assert row["Block Frequency chi^2"] is None
            assert row["Block Frequency Pass"] == decision
            assert row["Block Frequency Reason"]
        meta = dict(book["Config & Disclaimers"].values)
        assert meta["Significance level (alpha)"] == 0.02
        assert "M=8" in meta["Block Frequency"]
        assert "m=1" in meta["Approximate Entropy Test"]
    finally:
        book.close()


def test_kgr_exporters(tmp_path: Path) -> None:
    """Verify CSV, JSON, and XLSX export functions for KGR metrics across 4 paths."""
    raw = load_rssi_workbook("data/raw/dummy/Data 1.xlsx")
    filtered = filter_rssi_channels(raw, FilterConfig())
    quant = quantize_channels(filtered, QuantizationConfig())
    prbs = expand_channels_prbs(quant, PRBSConfig())
    recon = reconcile_all_paths(quant, prbs, ReconciliationConfig(seed=42))
    pa = amplify_privacy_all_paths(recon)
    nist_res = evaluate_pa_keys_randomness(pa, NISTConfig())
    kgr_res = measure_multipath_kgr(raw_data=raw, nist_result=nist_res)

    csv_out = tmp_path / "kgr_metrics.csv"
    json_out = tmp_path / "kgr_config.json"
    xlsx_out = tmp_path / "evaluation_summary.xlsx"

    export_kgr_metrics_csv(kgr_res, csv_out)
    export_kgr_config_json(kgr_res, json_out, extra_metadata={"run": "test"})
    export_evaluation_workbook_xlsx(nist_res, kgr_res, xlsx_out)

    assert csv_out.exists()
    assert json_out.exists()
    assert xlsx_out.exists()

    # Check CSV
    with open(csv_out, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    assert len(rows) == 4
    paths = [r["path"] for r in rows]
    assert set(paths) == {"quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit"}

    # Check JSON
    with open(json_out, "r", encoding="utf-8") as f:
        kgr_json = json.load(f)
    assert kgr_json["scientific_disclaimer"] == RESEARCH_DISCLAIMER_KGR
    assert "summary" in kgr_json
    summary_paths = [item["path"] for item in kgr_json["summary"]]
    assert set(summary_paths) == {"quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit"}

    # Check XLSX workbook and sheets
    wb = openpyxl.load_workbook(xlsx_out)
    sheet_names = wb.sheetnames
    assert "KGR Metrics" in sheet_names
    assert "NIST Randomness" in sheet_names
    assert "Config & Disclaimers" in sheet_names

    # Check Sheet 1 (4 paths + header = 5 rows)
    ws_kgr = wb["KGR Metrics"]
    assert ws_kgr.max_row == 5

    # Check Sheet 2 (332 keys + header = 333 rows)
    ws_nist = wb["NIST Randomness"]
    assert ws_nist.max_row == 333
    # Check that text format is preserved for Key Hex Digest (column 7)
    assert ws_nist.cell(row=2, column=7).number_format == "@"


# ==============================================================================
# 7. CLI Integration Test
# ==============================================================================


def test_cli_nist_and_kgr_execution(tmp_path: Path) -> None:
    """Verify end-to-end CLI command with --nist and --kgr flags."""
    nist_csv = tmp_path / "nist_metrics.csv"
    nist_json = tmp_path / "nist_config.json"
    kgr_csv = tmp_path / "kgr_metrics.csv"
    kgr_json = tmp_path / "kgr_config.json"
    eval_xlsx = tmp_path / "evaluation.xlsx"

    argv = [
        "-i",
        "data/raw/dummy/Data 1.xlsx",
        "--filter",
        "--quantize",
        "--prbs",
        "--reconcile",
        "--pa",
        "--nist",
        "--kgr",
        "--nist-metrics-output",
        str(nist_csv),
        "--nist-config-output",
        str(nist_json),
        "--kgr-metrics-output",
        str(kgr_csv),
        "--kgr-config-output",
        str(kgr_json),
        "--evaluation-xlsx-output",
        str(eval_xlsx),
    ]

    ret = main(argv)
    assert ret == 0

    assert nist_csv.exists()
    assert nist_json.exists()
    assert kgr_csv.exists()
    assert kgr_json.exists()
    assert eval_xlsx.exists()
    book = openpyxl.load_workbook(eval_xlsx, read_only=True)
    try:
        headings = next(book["NIST Randomness"].values)
        assert sum(name.endswith(" P-val") for name in headings) == 7
        assert book["NIST Randomness"].max_row == 333
    finally:
        book.close()
