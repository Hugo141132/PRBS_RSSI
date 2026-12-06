"""Single-stage BCH reconciliation using one public syndrome transcript from Alice."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
import functools
import json
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import galois
import numpy as np
import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from rssi_skg.prbs import MultiChannelPRBSResult, PRBSConfig, expand_channel_prbs
from rssi_skg.syndrome import (INTERLEAVER_COLUMNS, binary_input, block_indices, canonical,
                               joint_llr, osd2, parity_columns, path_levels, syndrome)
from rssi_skg.quantization import (ChannelQuantizationResult, EXCEL_MAX_CELL_CHARS,
                                   GRAY_2BIT_MAP, CODE_4BIT_MAP, calculate_kar)

# ==============================================================================
# Global & Default BCH Configuration Sources
# ==============================================================================
DEFAULT_BCH_CODE: tuple[int, int, int] = (127, 71, 8)
DEFAULT_BCH_CODE_2BIT = DEFAULT_BCH_CODE
DEFAULT_BCH_CODE_4BIT = DEFAULT_BCH_CODE
GLOBAL_BCH_CODE: tuple[int, int, int] = DEFAULT_BCH_CODE
INTERLEAVING_STATUS: str = "ON"

PATHS: tuple[str, ...] = ("quant_2bit", "quant_4bit", "prbs_2bit", "prbs_4bit")
OBSOLETE_PATHS: tuple[str, ...] = ()

EVALUATION_PAIRS: tuple[tuple[str, str, str, str], ...] = (
    ("Alice", "Bob", "Alice–Bob", "Alice"),
    ("Alice", "Eve1-Alice", "Alice–Eve1-Alice", "Alice"),
    ("Bob", "Eve1-Bob", "Bob–Eve1-Bob", "Alice"),
)

RESEARCH_ARTIFACT_LABEL: str = "[DUMMY RESEARCH ARTIFACT - SYNTHETIC DATA ONLY]"


@functools.lru_cache(maxsize=32)
def get_bch_code(n: int, k: int, t: int | None = None) -> galois.BCH:
    """Retrieve or construct a verified galois BCH instance.

    Constructs galois.BCH(n, d=designed_d) where designed_d = 2 * t + 1,
    then verifies actual n, k, and t against the requested configuration.
    Invalid combinations raise an actionable ValueError; parameters are
    never silently substituted.

    Args:
        n: Codeword length (e.g. 1023).
        k: Message length (e.g. 46).
        t: Error-correction capability (e.g. 200). If None, t is derived from galois.BCH(n, k=k).

    Returns:
        galois.BCH: Verified BCH code instance.

    Raises:
        ValueError: If n, k, t parameters cannot form a valid code or do not match actual Galois parameters.
    """
    import galois

    if n <= 0 or k <= 0 or (t is not None and t <= 0):
        raise ValueError(f"BCH parameters must be positive integers, got (n={n}, k={k}, t={t}).")
    if k >= n:
        raise ValueError(f"BCH message length k ({k}) must be strictly less than codeword length n ({n}).")

    if t is None:
        try:
            temp = galois.BCH(n, k=k)
            t = int(temp.t)
        except Exception as err:
            raise ValueError(f"Failed to find valid BCH code for n={n}, k={k}: {err}") from err

    designed_d = 2 * t + 1
    try:
        bch = galois.BCH(n, d=designed_d)
    except Exception as err:
        raise ValueError(
            f"Failed to construct galois.BCH(n={n}, d={designed_d}) (derived from t={t}): {err}"
        ) from err

    if bch.n != n or bch.k != k or bch.t != t:
        raise ValueError(
            f"Requested BCH configuration (n={n}, k={k}, t={t}) is inconsistent with Galois code: "
            f"galois.BCH({n}, d={designed_d}) yields actual parameters (n={bch.n}, k={bch.k}, t={bch.t}, d={bch.d}). "
            "Silent parameter substitution is prohibited."
        )

    return bch


@dataclass(frozen=True)
class ReconciliationConfig:
    """Shared BCH parameters. Seed arguments are accepted for older callers."""

    code: tuple[int, int, int] = DEFAULT_BCH_CODE_2BIT
    code_2bit: tuple[int, int, int] = DEFAULT_BCH_CODE_2BIT
    code_4bit: tuple[int, int, int] = DEFAULT_BCH_CODE_4BIT
    random_seed: int | None = None
    seed: int | None = None
    interleaving: str = INTERLEAVING_STATUS

    def __init__(
        self,
        code: tuple[int, int, int] | None = None,
        code_2bit: tuple[int, int, int] | None = None,
        code_4bit: tuple[int, int, int] | None = None,
        random_seed: int | None = None,
        seed: int | None = None,
        interleaving: str = INTERLEAVING_STATUS,
        **kwargs: Any,
    ) -> None:
        for obsolete_param in (
            "code_quant_2bit",
            "code_prbs_2bit",
            "mode",
            "code_quant_4bit",
            "code_prbs_4bit",
            "designed_distance",
        ):
            if obsolete_param in kwargs:
                raise ValueError(
                    f"Parameter '{obsolete_param}' is obsolete and has been removed. "
                    "Use 'code_2bit', 'code_4bit', or 'code' instead."
                )
        if kwargs:
            unexpected = next(iter(kwargs))
            raise TypeError(f"ReconciliationConfig.__init__() got an unexpected keyword argument '{unexpected}'.")

        # Resolve effective per-path-family codes
        if code is not None:
            eff_2bit = code_2bit if code_2bit is not None else code
            eff_4bit = code_4bit if code_4bit is not None else code
            eff_code = code
        else:
            eff_2bit = code_2bit if code_2bit is not None else DEFAULT_BCH_CODE_2BIT
            eff_4bit = code_4bit if code_4bit is not None else DEFAULT_BCH_CODE_4BIT
            eff_code = eff_2bit

        if eff_2bit != eff_4bit:
            raise ValueError("All four paths must share the same BCH code.")
        for name, c in [("code_2bit", eff_2bit), ("code_4bit", eff_4bit)]:
            if not (isinstance(c, (tuple, list)) and len(c) == 3):
                raise TypeError(f"{name} must be a 3-tuple (n, k, t), got {c!r}.")
            n, k, t = c
            if not (isinstance(n, int) and isinstance(k, int) and isinstance(t, int)):
                raise TypeError(f"All elements of {name} must be integers, got {c!r}.")
            # Verify and cache BCH code immediately to reject invalid combinations
            check_columns(n, k, t)

        effective_seed = seed if seed is not None else random_seed
        if effective_seed is not None:
            if isinstance(effective_seed, bool) or not isinstance(effective_seed, int):
                raise TypeError(
                    f"random_seed must be an integer or None, got {type(effective_seed).__name__}."
                )

        if interleaving != INTERLEAVING_STATUS:
            raise ValueError("Syndrome reconciliation uses the 44-column interleaver (ON).")

        object.__setattr__(self, "code", eff_code)
        object.__setattr__(self, "code_2bit", eff_2bit)
        object.__setattr__(self, "code_4bit", eff_4bit)
        object.__setattr__(self, "random_seed", effective_seed)
        object.__setattr__(self, "seed", effective_seed)
        object.__setattr__(self, "interleaving", interleaving)

    @property
    def n(self) -> int:
        return self.code_2bit[0]

    @property
    def k(self) -> int:
        return self.code_2bit[1]

    @property
    def t(self) -> int:
        return self.code_2bit[2]

    @property
    def designed_distance(self) -> int:
        return 2 * self.code_2bit[2] + 1

    @property
    def designed_d(self) -> int:
        return 2 * self.code_2bit[2] + 1

    @property
    def code_quant_2bit(self) -> tuple[int, int, int]:
        return self.code_2bit

    @property
    def code_quant_4bit(self) -> tuple[int, int, int]:
        return self.code_4bit

    @property
    def code_prbs_2bit(self) -> tuple[int, int, int]:
        return self.code_2bit

    @property
    def code_prbs_4bit(self) -> tuple[int, int, int]:
        return self.code_4bit

    def get_code_for_path(self, path_name: str) -> tuple[int, int, int]:
        """Return the (n, k, t) code tuple for the specified path."""
        if path_name in ("quant_2bit", "prbs_2bit"):
            return self.code_2bit
        if path_name in ("quant_4bit", "prbs_4bit"):
            return self.code_4bit
        raise ValueError(f"Unknown path name: {path_name!r}. Must be one of {PATHS}.")

    def to_metadata_dict(self) -> dict[str, Any]:
        """Convert configuration to structured metadata dictionary."""
        paths_meta = {}
        for p in PATHS:
            pn, pk, pt = self.get_code_for_path(p)
            pd = 2 * pt + 1
            prate = float(pk / pn)
            paths_meta[p] = {
                "n": pn,
                "k": pk,
                "t": pt,
                "designed_d": pd,
                "interleaving": self.interleaving,
                "rate": prate,
            }
        d_val = self.designed_distance
        rate = float(self.k / self.n)
        return {
            "algorithm": "BCH Syndrome Information Reconciliation",
            "governing_specification": {
                "bch_reconciliation": "Dodis et al. (2008), Section 5, Construction 3",
                "key_agreement_rate": "PA.pdf Section 3.2.8.c, Equation (3.64), page 35",
            },
            "parameters": {
                "code_2bit": list(self.code_2bit),
                "code_4bit": list(self.code_4bit),
                "n": self.n,
                "k": self.k,
                "t": self.t,
                "designed_d": d_val,
                "interleaving": self.interleaving,
                "rate": rate,
                "paths": paths_meta,
                "interleaver_columns": INTERLEAVER_COLUMNS,
                "decoder": "Local RSSI likelihoods, three-state smoothing, coset OSD order 2",
                "block_selection": "All canonical positions, including the shortened final block",
            },
            "helper": "One Alice transcript. S_i = H A_i mod 2. Each S_i has n-k bits.",
            "entropy_warning": "Syndrome length bounds additional disclosure. KAR measures agreement.",
        }


@functools.lru_cache(maxsize=32)
def check_columns(n, k, t=None):
    # Primitive narrow-sense BCH(127,71,8) over GF(128), field polynomial 0x89.
    # g(x) has roots alpha^1,...,alpha^16.
    if (n, k) == DEFAULT_BCH_CODE[:2] and t in (None, 8):
        generator = 0x195A08E5AACAFEB
    else:
        generator = int(get_bch_code(n, k, t).generator_poly)
    return parity_columns(n, k, generator)


def generate_helper_data(source_bits, n, k, t=None, rng=None):
    """Return S_i=H A_i over GF(2), canonical length and shortened positions.

    The arrays contain n-k bits in increasing coefficient order. The optional
    rng argument is accepted for compatibility. Syndrome generation is deterministic.
    """
    source = binary_input(source_bits)
    columns = check_columns(n, k, t)
    blocks = block_indices(len(source), n)
    helpers = []
    for idx in blocks:
        value = syndrome(source[idx], columns)
        helpers.append(np.array([(value >> i) & 1 for i in range(n-k)], dtype=np.uint8))
    return helpers, len(source), len(blocks)*n - len(source)


def reconstruct_receiver_bitstream(receiver_bits, helper_blocks, n, k, original_length,
                                   padding_count, t=None, *, llr=None):
    """Decode with receiver information only. Return canonical bits in temporal order.

    The soft path uses OSD-2. Without soft information use bounded-distance
    decoding of a coset representative with the same published syndrome.
    """
    raw = binary_input(receiver_bits)
    if len(raw) != original_length:
        raise ValueError("Receiver and canonical payload lengths differ.")
    blocks = block_indices(original_length, n)
    if len(blocks) != len(helper_blocks) or padding_count != n*len(blocks)-original_length:
        raise ValueError("Inconsistent syndrome block count or shortening.")
    columns = check_columns(n, k, t)
    if llr is not None:
        llr = np.asarray(llr, dtype=float)
        if llr.shape != raw.shape or not np.isfinite(llr).all():
            raise ValueError("One finite reliability is required for each canonical bit.")
    result = raw.copy()
    corrections = []
    for idx, helper in zip(blocks, helper_blocks, strict=True):
        digits = binary_input(helper)
        if len(digits) != n-k:
            raise ValueError("Syndrome width must equal n-k.")
        target = sum(int(bit) << j for j, bit in enumerate(digits))
        if len(idx) < n-k and target >> len(idx):
            raise ValueError("Impossible syndrome for the shortened block.")
        if llr is not None:
            estimate = osd2(target, columns[:len(idx)], llr[idx])
        else:
            # H starts with the identity. Adding the known remainder maps the
            # received vector to the BCH code; galois expects highest degree first.
            shift = np.zeros(n, dtype=int)
            shift[:n-k] = digits
            lifted = shift.copy()
            lifted[:len(idx)] ^= raw[idx]
            codeword, count = get_bch_code(n, k, t).decode(
                lifted[::-1], output="codeword", errors=True)
            full = np.array(codeword, dtype=int)[::-1] ^ shift
            if int(count) < 0 or np.any(full[len(idx):]):
                corrections.append(-1)
                continue
            estimate = full[:len(idx)]
        corrections.append(int(np.count_nonzero(raw[idx] != estimate)))
        result[idx] = estimate
    return result.astype(np.uint8), corrections


def path_words(path, prbs_config=None):
    if path not in PATHS:
        raise ValueError(f"Unknown reconciliation path {path!r}.")
    if path.startswith("quant"):
        mapping = GRAY_2BIT_MAP if path == "quant_2bit" else CODE_4BIT_MAP
        return tuple(mapping[i] for i in range(3))
    cfg = prbs_config or PRBSConfig()
    examples = expand_channel_prbs((0, 1, 2), cfg).samples
    return tuple(getattr(sample, path) for sample in examples)


def normalized_observation(quant, receiver):
    """Compute RSSI margins using only this receiver's samples and thresholds."""
    levels = np.asarray(quant.levels[receiver])
    values = getattr(quant, "filtered_values", {}).get(receiver)
    if values is None:
        # Older in-memory records can carry hard observations only.
        return np.choose(levels, [-.5, .5, 1.5])
    rss = np.asarray(values, dtype=float)
    norm = np.empty_like(rss)
    for segment in quant.thresholds[receiver]:
        where = slice(segment.start_index, segment.end_index)
        low, high = segment.lower_threshold, segment.upper_threshold
        if high == low:
            norm[where] = np.sign(rss[where]-low) + .5
        else:
            norm[where] = (rss[where]-low)/(high-low)
    return norm


@dataclass(frozen=True)
class BlockReconciliationDetail:
    """Ground-truth evaluation detail for a single reconciliation block."""

    block_index: int
    n: int
    actual_errors: int
    corrected_errors: int
    status: str  # 'success', 'detected_failure', 'miscorrected'


@dataclass
class PairReconciliationResult:
    """Complete reconciliation and key agreement evaluation container for a channel pair."""

    path_name: str
    pair_name: str
    source_name: str
    receiver_name: str
    n: int
    k: int
    t: int
    original_length: int
    num_blocks: int
    padding_count: int
    helper_data_bits: int
    source_unpadded: str
    receiver_raw_unpadded: str
    recovered_unpadded: str
    exact_recovery: bool
    pre_reconcile_kar: float
    post_reconcile_kar: float
    success_blocks: int
    detected_failure_blocks: int
    miscorrected_blocks: int
    block_details: list[BlockReconciliationDetail]
    is_legitimate: bool
    designed_d: int = 0
    interleaving: str = INTERLEAVING_STATUS

    retained_block_indices: tuple[int, ...] = ()
    recovered_levels: tuple[int, ...] = field(default=(), repr=False)

    @property
    def retained_length(self) -> int:
        return len(self.source_unpadded)

    @property
    def pre_reconcile_ber(self) -> float:
        """Pre-reconciliation Bit Error Rate (100 - KAR)."""
        return 100.0 - self.pre_reconcile_kar

    @property
    def post_reconcile_ber(self) -> float:
        """Post-reconciliation Bit Error Rate (100 - KAR)."""
        return 100.0 - self.post_reconcile_kar

    @property
    def block_success_rate(self) -> float:
        """Percentage of blocks successfully reconciled."""
        return (self.success_blocks / self.num_blocks * 100.0) if self.num_blocks > 0 else 0.0

    @property
    def helper_overhead_ratio(self) -> float:
        """Ratio of helper data bits to original payload bits."""
        return (self.helper_data_bits / self.original_length) if self.original_length > 0 else 0.0

    # Aliases for CLI and testing compatibility
    @property
    def path(self) -> str:
        return self.path_name

    @property
    def pair(self) -> str:
        return self.pair_name

    @property
    def pre_kar(self) -> float:
        return self.pre_reconcile_kar

    @property
    def post_kar(self) -> float:
        return self.post_reconcile_kar

    @property
    def exact_block_recovery(self) -> bool:
        return self.exact_recovery

    @property
    def successful_blocks(self) -> int:
        return self.success_blocks

    @property
    def detected_failures(self) -> int:
        return self.detected_failure_blocks

    @property
    def total_helper_data_bits(self) -> int:
        return self.helper_data_bits

    @property
    def helper_data_overhead_ratio(self) -> float:
        return self.helper_overhead_ratio


def evaluate_reconciliation_pair(source_bits, receiver_bits, helper_blocks, n, k, t,
                                 path_name, pair_name, source_name, receiver_name,
                                 is_legitimate, padding_count, designed_d=0,
                                 interleaving=INTERLEAVING_STATUS, retained_block_indices=None,
                                 *, words=None, quant=None, source_levels=None, pre_source_bits=None):
    """Evaluate a reconstruction offline; the decoder never receives the reference."""
    words = words or path_words(path_name)
    rx_hint = None if quant is None else quant.levels[receiver_name]
    received = path_levels(receiver_bits, words, rx_hint)
    raw = canonical(received)
    llr = None
    if quant is not None:
        llr = joint_llr(received, normalized_observation(quant, receiver_name))
    corrected, counts = reconstruct_receiver_bitstream(
        raw, helper_blocks, n, k, len(raw), padding_count, t, llr=llr)
    pairs = corrected.reshape(-1, 2)
    invalid = (pairs[:, 0] == 1) & (pairs[:, 1] == 0)
    levels = pairs.sum(axis=1).astype(int)
    # An invalid two-bit word is locally detectable. Retain the receiver word
    # at that sample and flag both affected BCH blocks in the offline report.
    levels[invalid] = received[invalid]
    reconstructed = "".join(words[i] for i in levels)
    reference = canonical(path_levels(source_bits, words, source_levels))
    if len(reference) != len(raw):
        raise ValueError("Source and receiver lengths differ.")
    final = canonical(levels)
    flags = np.repeat(invalid, 2)
    blocks = block_indices(len(raw), n)
    retained = tuple(range(len(blocks)))
    if retained_block_indices is not None and tuple(retained_block_indices) != retained:
        raise ValueError("Syndrome reconciliation retains every canonical block.")
    details = []
    for i, idx in enumerate(blocks):
        failure = counts[i] < 0 or np.any(flags[idx])
        status = "detected_failure" if failure else (
            "success" if np.array_equal(final[idx], reference[idx]) else "miscorrected")
        details.append(BlockReconciliationDetail(i, n, int(np.count_nonzero(raw[idx] != reference[idx])),
                                                 -1 if failure else counts[i], status))
    return PairReconciliationResult(
        path_name=path_name, pair_name=pair_name, source_name=source_name, receiver_name=receiver_name,
        n=n, k=k, t=t, designed_d=designed_d or 2*t+1, interleaving=interleaving,
        original_length=len(source_bits), num_blocks=len(blocks), padding_count=padding_count,
        helper_data_bits=len(blocks)*(n-k), source_unpadded=source_bits,
        receiver_raw_unpadded=receiver_bits, recovered_unpadded=reconstructed,
        exact_recovery=(source_bits == reconstructed),
        pre_reconcile_kar=calculate_kar(pre_source_bits if pre_source_bits is not None else source_bits, receiver_bits),
        post_reconcile_kar=calculate_kar(source_bits, reconstructed),
        success_blocks=sum(d.status == "success" for d in details),
        detected_failure_blocks=sum(d.status == "detected_failure" for d in details),
        miscorrected_blocks=sum(d.status == "miscorrected" for d in details),
        block_details=details, is_legitimate=is_legitimate, retained_block_indices=retained,
        recovered_levels=tuple(map(int, levels)))


@dataclass
class MultiPathReconciliationResult:
    """Master container holding reconciliation results across all 4 paths and channel pairs."""

    config: ReconciliationConfig
    path_results: dict[str, dict[str, PairReconciliationResult]]
    figure_paths: tuple[Path, Path] | None = None

    syndrome_blocks: tuple[str, ...] = ()
    canonical_length: int = 0

    @property
    def metrics(self) -> list[PairReconciliationResult]:
        """Return flattened list of PairReconciliationResult in canonical path/pair order."""
        res: list[PairReconciliationResult] = []
        for path_name in PATHS:
            if path_name in self.path_results:
                for pair_info in EVALUATION_PAIRS:
                    pair_name = pair_info[2]
                    if pair_name in self.path_results[path_name]:
                        res.append(self.path_results[path_name][pair_name])
        return res


def reconcile_all_paths(
    quant_result: ChannelQuantizationResult,
    prbs_result: MultiChannelPRBSResult,
    config: ReconciliationConfig | None = None,
) -> MultiPathReconciliationResult:
    """Recover four encoded outputs from a single one-way Alice syndrome transcript."""
    cfg = config if config is not None else ReconciliationConfig()

    # Gather bitstreams for each of the 4 supported paths
    path_bitstreams: dict[str, dict[str, str]] = {
        "quant_2bit": {
            "Alice": quant_result.bitstreams_2bit["Alice"],
            "Bob": quant_result.bitstreams_2bit["Bob"],
            "Eve1-Alice": quant_result.bitstreams_2bit["Eve1-Alice"],
            "Eve1-Bob": quant_result.bitstreams_2bit["Eve1-Bob"],
        },
        "quant_4bit": {
            "Alice": quant_result.bitstreams_4bit["Alice"],
            "Bob": quant_result.bitstreams_4bit["Bob"],
            "Eve1-Alice": quant_result.bitstreams_4bit["Eve1-Alice"],
            "Eve1-Bob": quant_result.bitstreams_4bit["Eve1-Bob"],
        },
        "prbs_2bit": {
            ch: prbs_result.channels[ch].bitstream_2bit for ch in prbs_result.channels
        },
        "prbs_4bit": {
            ch: prbs_result.channels[ch].bitstream_4bit for ch in prbs_result.channels
        },
    }

    path_results: dict[str, dict[str, PairReconciliationResult]] = {}

    n, k, t = cfg.code_2bit
    canonical_alice = canonical(path_levels(path_bitstreams["quant_2bit"]["Alice"],
                                             path_words("quant_2bit")))
    helpers, length, padding = generate_helper_data(canonical_alice, n, k, t)
    for path_name in PATHS:
        words = path_words(path_name, prbs_result.config)
        streams = path_bitstreams[path_name]
        alice_levels = path_levels(streams["Alice"], words, quant_result.levels["Alice"])
        if not np.array_equal(canonical(alice_levels), canonical_alice):
            raise ValueError(f"{path_name}: Alice path does not match the shared symbol sequence.")
        pairs = {}
        for source, receiver, label, _ in EVALUATION_PAIRS:
            reference = streams["Alice"] if source == "Alice" else pairs["Alice–Bob"].recovered_unpadded
            pairs[label] = evaluate_reconciliation_pair(
                reference, streams[receiver], helpers, n, k, t, path_name, label,
                source, receiver, receiver == "Bob", padding, words=words,
                quant=quant_result, pre_source_bits=streams[source],
                source_levels=alice_levels if source == "Alice" else pairs["Alice–Bob"].recovered_levels)
        path_results[path_name] = pairs
    return MultiPathReconciliationResult(
        cfg, path_results, syndrome_blocks=tuple("".join(map(str, h)) for h in helpers),
        canonical_length=length)


def export_reconciliation_metrics_csv(
    reconcile_result: MultiPathReconciliationResult,
    output_path: str | Path,
) -> Path:
    """Export reconciliation KAR and key-match metrics to CSV."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "path",
        "pair",
        "source",
        "receiver",
        "is_legitimate",
        "n",
        "k",
        "t",
        "designed_d",
        "interleaving",
        "code_rate",
        "original_length",
        "num_blocks",
        "padding_bits",
        "helper_data_bits",
        "helper_overhead_ratio",
        "canonical_input_bits",
        "session_syndrome_bound_percent",
        "retained_length",
        "retained_blocks",
        "pre_reconcile_kar_percent",
        "post_reconcile_kar_percent",
        "kar_delta_pp",
        "exact_recovery",
        "success_blocks",
        "detected_failure_blocks",
        "miscorrected_blocks",
        "block_success_rate_percent",
    ]

    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for path_name, pairs in reconcile_result.path_results.items():
            for pair_name, res in pairs.items():
                writer.writerow(
                    {
                        "path": path_name,
                        "pair": pair_name,
                        "source": res.source_name,
                        "receiver": res.receiver_name,
                        "is_legitimate": res.is_legitimate,
                        "n": res.n,
                        "k": res.k,
                        "t": res.t,
                        "designed_d": res.designed_d,
                        "interleaving": res.interleaving,
                        "code_rate": f"{res.k / res.n:.6f}",
                        "original_length": res.original_length,
                        "retained_length": res.retained_length,
                        "retained_blocks": len(res.retained_block_indices),
                        "num_blocks": res.num_blocks,
                        "padding_bits": res.padding_count,
                        "helper_data_bits": res.helper_data_bits,
                        "canonical_input_bits": reconcile_result.canonical_length,
                        "session_syndrome_bound_percent": f"{100*res.helper_data_bits/reconcile_result.canonical_length:.4f}",
                        "helper_overhead_ratio": f"{res.helper_overhead_ratio:.4f}",
                        "pre_reconcile_kar_percent": f"{res.pre_reconcile_kar:.4f}",
                        "post_reconcile_kar_percent": f"{res.post_reconcile_kar:.4f}",
                        "kar_delta_pp": f"{res.post_reconcile_kar - res.pre_reconcile_kar:+.4f}",
                        "exact_recovery": res.exact_recovery,
                        "success_blocks": res.success_blocks,
                        "detected_failure_blocks": res.detected_failure_blocks,
                        "miscorrected_blocks": res.miscorrected_blocks,
                        "block_success_rate_percent": f"{res.block_success_rate:.2f}",
                    }
                )
    return out


def export_reconciliation_blocks_csv(
    reconcile_result: MultiPathReconciliationResult,
    output_path: str | Path,
) -> Path:
    """Export per-block reconciliation details to CSV."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "path",
        "pair",
        "block_index",
        "n",
        "k",
        "t",
        "designed_d",
        "interleaving",
        "actual_errors",
        "retained_by_bob",
        "corrected_errors",
        "status",
    ]

    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for path_name, pairs in reconcile_result.path_results.items():
            for pair_name, res in pairs.items():
                for blk in res.block_details:
                    writer.writerow(
                        {
                            "path": path_name,
                            "pair": pair_name,
                            "block_index": blk.block_index,
                            "n": blk.n,
                            "k": res.k,
                            "t": res.t,
                            "designed_d": res.designed_d,
                            "interleaving": res.interleaving,
                            "actual_errors": blk.actual_errors,
                            "corrected_errors": blk.corrected_errors,
                            "retained_by_bob": blk.block_index in res.retained_block_indices,
                            "status": blk.status,
                        }
                    )
    return out


def export_reconciliation_config_json(
    reconcile_result: MultiPathReconciliationResult,
    output_path: str | Path,
    extra_metadata: dict[str, Any] | None = None,
) -> Path:
    """Export reconciliation metadata and configuration to JSON."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    meta = reconcile_result.config.to_metadata_dict()
    if extra_metadata is not None:
        meta["execution_context"] = extra_metadata

    public_bits = sum(map(len, reconcile_result.syndrome_blocks))
    meta["public_transcript"] = {
        "sender": "Alice", "coefficient_order": "low degree first",
        "syndromes": list(reconcile_result.syndrome_blocks),
        "canonical_input_bits": reconcile_result.canonical_length,
        "public_bits": public_bits,
        "leakage_bound_percent_of_canonical_input": 100 * public_bits / reconcile_result.canonical_length,
    }
    summary: dict[str, Any] = {}
    for p_name, pairs in reconcile_result.path_results.items():
        summary[p_name] = {}
        for pair_name, res in pairs.items():
            summary[p_name][pair_name] = {
                "n": res.n,
                "k": res.k,
                "t": res.t,
                "designed_d": res.designed_d,
                "interleaving": res.interleaving,
                "original_length": res.original_length,
                "retained_length": res.retained_length,
                "retained_blocks": len(res.retained_block_indices),
                "num_blocks": res.num_blocks,
                "padding_bits": res.padding_count,
                "exact_recovery": res.exact_recovery,
                "pre_kar": round(res.pre_reconcile_kar, 4) if res.retained_length else None,
                "post_kar": round(res.post_reconcile_kar, 4) if res.retained_length else None,
                "success_blocks": res.success_blocks,
                "failed_blocks": res.detected_failure_blocks,
                "miscorrected_blocks": res.miscorrected_blocks,
            }
    meta["reconciliation_summary"] = summary

    with open(out, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return out


def export_reconciliation_workbook_xlsx(
    reconcile_result: MultiPathReconciliationResult,
    output_path: str | Path,
) -> Path:
    """Export companion multi-sheet Excel workbook (.xlsx).

    Preserves text cell format (@) for bitstrings,
    chunks streams > 32,767 characters, and explicitly labels dummy research artifacts.

    Sheets:
        1. Reconciliation Metrics
        2. Block Details
        3. Recovered Bitstreams
    """
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    data_font = Font(name="Calibri", size=10)
    mono_font = Font(name="Consolas", size=9)
    center_align = Alignment(horizontal="center", vertical="center")
    left_align = Alignment(horizontal="left", vertical="center")
    notice_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
    notice_font = Font(name="Calibri", size=10, italic=True, bold=True, color="7F6000")

    # Sheet 1: Reconciliation Metrics
    ws1 = wb.active
    ws1.title = "Reconciliation Metrics"
    headers1 = [
        "Path",
        "Pair",
        "Legitimate",
        "BCH Code (n,k,t)",
        "Designed d",
        "Interleaving",
        "Orig Bits",
        "Blocks",
        "Pad Bits",
        "Pre-KAR (%)",
        "Post-KAR (%)",
        "Delta (pp)",
        "Exact Recovery",
        "Success Blks",
        "Failed Blks",
        "Miscorr Blks",
        "Retained Bits",
        "Retained Blocks",
        "Canonical Input Bits",
        "Session Syndrome Bits",
        "Session Syndrome Bound (%)",
    ]
    ws1.append(headers1)
    for col_idx in range(1, len(headers1) + 1):
        cell = ws1.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center_align

    r_idx = 2
    for path_name, pairs in reconcile_result.path_results.items():
        for pair_name, res in pairs.items():
            delta = res.post_reconcile_kar - res.pre_reconcile_kar
            row_data = [
                path_name,
                pair_name,
                "YES" if res.is_legitimate else "NO",
                f"BCH({res.n},{res.k},{res.t})",
                res.designed_d,
                res.interleaving,
                res.original_length,
                res.num_blocks,
                res.padding_count,
                round(res.pre_reconcile_kar, 4) if res.retained_length else None,
                round(res.post_reconcile_kar, 4) if res.retained_length else None,
                round(delta, 4),
                "TRUE" if res.exact_recovery else "FALSE",
                res.success_blocks,
                res.detected_failure_blocks,
                res.miscorrected_blocks,
                res.retained_length,
                len(res.retained_block_indices),
                reconcile_result.canonical_length, res.helper_data_bits,
                round(100*res.helper_data_bits/reconcile_result.canonical_length, 4),
            ]
            ws1.append(row_data)
            for c_idx in range(1, len(row_data) + 1):
                c = ws1.cell(row=r_idx, column=c_idx)
                c.font = data_font
                c.alignment = center_align
            r_idx += 1

    # Sheet 2: Block Details
    ws2 = wb.create_sheet(title="Block Details")
    headers2 = ["Path", "Pair", "Block Index", "n", "k", "t", "Designed d", "Interleaving", "Actual Errors", "Corrected Errors", "Status"]
    ws2.append(headers2)
    for col_idx in range(1, len(headers2) + 1):
        cell = ws2.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center_align

    r2_idx = 2
    for path_name, pairs in reconcile_result.path_results.items():
        for pair_name, res in pairs.items():
            for blk in res.block_details:
                ws2.append(
                    [
                        path_name,
                        pair_name,
                        blk.block_index,
                        blk.n,
                        res.k,
                        res.t,
                        res.designed_d,
                        res.interleaving,
                        blk.actual_errors,
                        blk.corrected_errors,
                        blk.status,
                    ]
                )
                for c_idx in range(1, len(headers2) + 1):
                    c = ws2.cell(row=r2_idx, column=c_idx)
                    c.font = data_font
                    c.alignment = center_align
                r2_idx += 1

    # Sheet 3: Recovered Bitstreams (with chunking for > 32k)
    ws3 = wb.create_sheet(title="Recovered Bitstreams")
    headers3 = ["Path", "Pair", "Stream Type", "Part", "Total Parts", "Bit Count", "Bitstream"]
    ws3.append(headers3)
    for col_idx in range(1, len(headers3) + 1):
        cell = ws3.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center_align

    r3_idx = 2
    for path_name, pairs in reconcile_result.path_results.items():
        for pair_name, res in pairs.items():
            for stream_type, s_data in [
                ("Source Unpadded", res.source_unpadded),
                ("Receiver Raw Unpadded", res.receiver_raw_unpadded),
                ("Recovered Unpadded", res.recovered_unpadded),
            ]:
                # Split stream into chunks if exceeds Excel max cell characters
                chunks = (
                    [s_data[i : i + EXCEL_MAX_CELL_CHARS] for i in range(0, len(s_data), EXCEL_MAX_CELL_CHARS)]
                    if len(s_data) > EXCEL_MAX_CELL_CHARS
                    else [s_data]
                )
                tot_parts = len(chunks)
                for part_idx, chunk in enumerate(chunks, 1):
                    ws3.append(
                        [
                            path_name,
                            pair_name,
                            stream_type,
                            part_idx,
                            tot_parts,
                            len(chunk),
                            chunk,
                        ]
                    )
                    # Text format for bitstream string
                    cell_stream = ws3.cell(row=r3_idx, column=7)
                    cell_stream.data_type = "s"
                    cell_stream.number_format = "@"
                    cell_stream.font = mono_font
                    for c_idx in range(1, 7):
                        ws3.cell(row=r3_idx, column=c_idx).font = data_font
                        ws3.cell(row=r3_idx, column=c_idx).alignment = center_align
                    r3_idx += 1

    # Adjust column widths across all sheets
    for ws in [ws1, ws2, ws3]:
        for col in ws.columns:
            max_len = max(len(str(cell.value or "")) for cell in col)
            col_letter = get_column_letter(col[0].column)
            ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 45)

    wb.save(out)
    return out
