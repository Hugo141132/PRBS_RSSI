"""CLI file layout for automatic exports, legacy flat paths and explicit overrides."""

from pathlib import Path

import pytest

from rssi_skg import cli


WORKBOOK = Path(__file__).resolve().parents[1] / "data" / "raw" / "dummy" / "Data 1.xlsx"


@pytest.mark.parametrize(("flags", "stage", "files"), [
    ([], "correlation", ["correlation.csv", "correlation.png", "correlation.pdf"]),
    (["--filter"], "filter", ["filtered_correlation.csv", "filtered_samples.csv", "filter_config.json",
                              "filtered.png", "filtered.pdf"]),
    (["--quantize"], "quantization", ["quantized_samples.csv", "quantized_segments.csv",
                                     "quantized_bitstreams.csv", "quantize_metrics.csv", "quantize_config.json",
                                     "quantized.xlsx", "quantization.png", "quantization.pdf"]),
    (["--prbs"], "prbs", ["prbs_samples.csv", "prbs_bitstreams.csv", "prbs_metrics.csv", "prbs_config.json",
                          "prbs.xlsx", "prbs_kar.png", "prbs_kar.pdf"]),
])
def test_cli_creates_only_requested_stage(tmp_path, monkeypatch, flags, stage, files):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["-i", str(WORKBOOK), *flags]) == 0
    root = tmp_path / "outputs"
    assert {p.name for p in root.iterdir()} == {stage}
    assert {p.name for p in (root / stage).iterdir()} == {"Data_1_" + f for f in files}
    assert all(p.stat().st_size > 0 for p in (root / stage).iterdir())


@pytest.fixture
def capture_pipeline(monkeypatch):
    """Inspect the CLI/exporter handoff independently of the BCH decoder."""
    options = {}

    def capture(**kwargs):
        options.update(kwargs)
        count = 8 if kwargs["return_kgr_result"] else 7 if kwargs["return_nist_result"] else 6
        return ([],) + (None,) * (count - 1)

    monkeypatch.setattr(cli, "ReconciliationConfig", lambda **kwargs: None)
    monkeypatch.setattr(cli, "run_correlation_analysis", capture)
    return options


@pytest.mark.parametrize(("flag", "folder", "expected"), [
    ("--reconcile", "bch", {"reconcile_metrics_output", "reconcile_blocks_output", "reconcile_config_output",
                            "reconciled_xlsx_output", "reconcile_figure_prefix"}),
    ("--pa", "privacy_amplification", {"pa_metrics_output", "pa_keys_output", "pa_config_output",
                                        "pa_xlsx_output", "pa_figure_prefix"}),
    ("--nist", "evaluation", {"nist_metrics_output", "nist_config_output"}),
    ("--kgr", "evaluation", {"kgr_metrics_output", "kgr_config_output", "evaluation_xlsx_output"}),
])
def test_downstream_stage_output_routing(tmp_path, monkeypatch, capture_pipeline, flag, folder, expected):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["-i", str(WORKBOOK), flag]) == 0
    paths = {k: Path(v) for k, v in capture_pipeline.items()
             if v is not None and (k.endswith(("_output", "_prefix")) or k == "output_path")}
    assert set(paths) == expected
    assert all(p.parent == Path("outputs") / folder for p in paths.values())
    assert all(p.name.startswith("Data_1_") for p in paths.values())
    assert not capture_pipeline["inherit_stage_figures"]


def test_nist_and_kgr_defaults_include_evaluation_workbook(capture_pipeline):
    assert cli.main(["-i", str(WORKBOOK), "--nist", "--kgr"]) == 0
    outputs = {key: Path(value) for key, value in capture_pipeline.items()
               if value is not None and (key.endswith(("_output", "_prefix")) or key == "output_path")}
    assert outputs == {
        "nist_metrics_output": Path("outputs/evaluation/Data_1_nist_metrics.csv"),
        "nist_config_output": Path("outputs/evaluation/Data_1_nist_config.json"),
        "kgr_metrics_output": Path("outputs/evaluation/Data_1_kgr_metrics.csv"),
        "kgr_config_output": Path("outputs/evaluation/Data_1_kgr_config.json"),
        "evaluation_xlsx_output": Path("outputs/evaluation/Data_1_evaluation.xlsx"),
    }


def test_filter_with_legacy_output_writes_only_requested_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["-i", str(WORKBOOK), "--filter", "-o", "outputs/comparison.csv"]) == 0
    assert {p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file()} == {
        Path("outputs/filter/comparison.csv")
    }


def test_combined_run_routes_flat_paths_and_preserves_custom_paths(tmp_path, monkeypatch, capture_pipeline):
    monkeypatch.chdir(tmp_path)
    external = tmp_path / "custom" / "nist.json"
    assert cli.main([
        "-i", str(WORKBOOK), "--filter", "--quantize", "--prbs", "--reconcile", "--pa", "--nist", "--kgr",
        "--nist-metrics-output", "outputs/scores.csv", "--nist-config-output", str(external),
        "--kgr-metrics-output", "outputs/kgr/rates.csv", "--kgr-config-output", "outputs/parameters.json",
        "--evaluation-xlsx-output", "outputs/my_results.xlsx",
    ]) == 0
    assert Path(capture_pipeline["nist_metrics_output"]) == Path("outputs/evaluation/scores.csv")
    assert Path(capture_pipeline["nist_config_output"]) == external
    assert Path(capture_pipeline["kgr_metrics_output"]) == Path("outputs/evaluation/rates.csv")
    assert Path(capture_pipeline["kgr_config_output"]) == Path("outputs/evaluation/parameters.json")
    assert Path(capture_pipeline["evaluation_xlsx_output"]) == Path("outputs/evaluation/my_results.xlsx")
    assert capture_pipeline["prbs_xlsx_output"] is None


def test_legacy_and_current_evaluation_folders(tmp_path, monkeypatch, capture_pipeline):
    monkeypatch.chdir(tmp_path)
    old = tmp_path / "outputs" / "nist" / "randomness.csv"
    assert cli.main(["-i", str(WORKBOOK), "--nist", "--kgr",
                     "--nist-metrics-output", str(old),
                     "--evaluation-xlsx-output", "outputs/evaluation/report.xlsx"]) == 0
    assert Path(capture_pipeline["nist_metrics_output"]) == tmp_path / "outputs/evaluation/randomness.csv"
    assert Path(capture_pipeline["evaluation_xlsx_output"]) == Path("outputs/evaluation/report.xlsx")


def test_matching_names_in_old_folders_are_rejected_before_export(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit) as exc:
        cli.main(["-i", str(WORKBOOK), "--nist", "--kgr",
                  "--nist-metrics-output", "outputs/nist/metrics.csv",
                  "--kgr-metrics-output", "outputs/kgr/metrics.csv"])
    assert exc.value.code == 2
    assert "Use distinct filenames" in capsys.readouterr().err
    assert not (tmp_path / "outputs").exists()


def test_managed_shared_figure_prefix_and_key_alias(tmp_path, monkeypatch, capture_pipeline):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["-i", str(WORKBOOK), "--pa", "--figure-prefix", "outputs/x_filtered",
                     "--prbs-figure-prefix", "reports/prbs", "--reconcile-keys-output", "outputs/keys.csv"]) == 0
    assert Path(capture_pipeline["figure_prefix"]) == Path("outputs/filter/x_filtered")
    assert Path(capture_pipeline["quantize_figure_prefix"]) == Path("outputs/quantization/x_quantization")
    assert Path(capture_pipeline["prbs_figure_prefix"]) == Path("reports/prbs")
    assert Path(capture_pipeline["reconcile_figure_prefix"]) == Path("outputs/bch/x_reconciliation")
    assert Path(capture_pipeline["pa_figure_prefix"]) == Path("outputs/privacy_amplification/x_pa_comparison")
    assert Path(capture_pipeline["pa_keys_output"]) == Path("outputs/privacy_amplification/keys.csv")
