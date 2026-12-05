"""NIST SP 800-22 statistical randomness tests for SKG secret keys.

Governing Specification:
    PA.pdf Section 3.2.8.d, Equations (3.65)–(3.73), pages 35–37:
        1. Frequency (Monobit) Test (Eqs 3.65–3.66)
        2. Runs Test (Eqs 3.67–3.69)
        3. Approximate Entropy Test (Eqs 3.70–3.73)
    Cross-checked against official:
        NIST SP 800-22 Rev. 1a: "A Statistical Test Suite for Random and
        Pseudorandom Number Generators for Cryptographic Applications"
        - Section 2.1: Frequency (Monobit) Test
        - Section 2.3: Runs Test
        - Section 2.12: Approximate Entropy Test
    Additional tests specified directly by NIST SP 800-22 Rev. 1a:
        §§2.2/3.2 Block Frequency, §§2.13/3.13 Cumulative Sums (both directions),
        and §§2.4/3.4 Longest Run of Ones in a Block.

Mathematical Formulation & Governing Equations:
    1. Frequency (Monobit) Test (PA.pdf Eqs 3.65–3.66, NIST Section 2.1):
       Maps bits epsilon_i in {0, 1} to X_i = 2*epsilon_i - 1 in {-1, +1}.
       Sn = sum_{i=1}^n X_i
       s_obs = |Sn| / sqrt(n)
       P-value = erfc(s_obs / sqrt(2))
       Decision: Pass if P-value >= alpha (default alpha = 0.01).

    2. Runs Test (PA.pdf Eqs 3.67–3.69, NIST Section 2.3):
       Prerequisite check:
           pi = (1/n) * sum_{i=1}^n epsilon_i
           tau = 2 / sqrt(n)
           If |pi - 0.5| >= tau, the test is NOT applicable (prerequisite fails).
           P-value is set to 0.0, and the reason is recorded.
       Observed runs count:
           V_n(obs) = 1 + sum_{k=1}^{n-1} (epsilon_k != epsilon_{k+1})
       P-value calculation:
           P-value = erfc(|V_n(obs) - 2*n*pi*(1 - pi)| / (2 * sqrt(2*n) * pi * (1 - pi)))
       Decision: Pass if P-value >= alpha (default alpha = 0.01).

    3. Approximate Entropy Test (PA.pdf Eqs 3.70–3.73, NIST Section 2.12):
       Block lengths k in {m, m+1}. Sequence is augmented circularly by appending
       the first (k-1) bits to form n overlapping blocks of length k.
       For pattern i in {0, ..., 2^k - 1}:
           C_i(k) = #(pattern_i) / n
           phi(k) = sum_{i=0}^{2^k - 1} C_i(k) * ln(C_i(k))  (with 0 * ln(0) = 0)
       ApEn(m) = phi(m) - phi(m+1)
       chi^2 = 2*n * [ln(2) - ApEn(m)]
       P-value = igamc(2^(m-1), chi^2 / 2) = scipy.special.gammaincc(2^(m-1), chi^2 / 2)
       Decision: Pass if P-value >= alpha (default alpha = 0.01).
       Length constraint: m < floor(log2(n)) - 5. For 256-bit keys, floor(log2(256)) - 5 = 3,
       so default m = 2 strictly satisfies the recommendation.

Documentation Discrepancies & Errata Notes:
    1. PA.pdf Section 3.2.8.d page 36 typographical error:
       The Runs test prerequisite is typeset as '|pi - 12 \\right | < tau'.
       This is a malformed LaTeX typesetting artifact for '|pi - 1/2| < tau'.
       The official NIST SP 800-22 Section 2.3 specification (|pi - 0.5| < 2/sqrt(n))
       is implemented strictly.
    2. Denominator grouping in Runs Test (PA.pdf Eq 3.69):
       Typeset as 2*sqrt(2n)*pi*(1-pi). Official NIST SP 800-22 Section 2.3.4 explicitly
       groups 2 * sqrt(2*n) * pi * (1 - pi), where the square root applies only to 2*n.
       This is strictly followed.
    3. Non-negativity of chi-squared in Approximate Entropy (PA.pdf Eq 3.72):
       For highly regular sequences, ApEn(m) can slightly exceed ln(2) due to finite length
       effects or floating-point rounding, yielding tiny negative chi^2. A numerical tolerance
       (-1e-9) clamps tiny negative values to 0.0, while surfacing materially invalid values.
       consistent with NIST STS reference code.

Scientific & Disclaimer Scope:
    Evaluated keys originate from synthetic indoor dummy RSSI data.
    The seven per-key outcomes describe statistical properties of the synthetic digests.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
from typing import Any

from scipy.special import erfc, gammaincc, ndtr

from rssi_skg.privacy_amplification import (
    MultiPathPrivacyAmplificationResult,
    SCIENTIFIC_DISCLAIMER,
)

NIST_DEFAULT_ALPHA: float = 0.01
NIST_DEFAULT_APEN_M: int = 2
NIST_DEFAULT_BLOCK_FREQUENCY_M: int = 32
NIST_MIN_RECOMMENDED_LENGTH: int = 100
CHI2_NEGATIVE_TOLERANCE: float = -1e-9

RESEARCH_DISCLAIMER_NIST: str = (
    "Dummy-data software validation only. Statistical testing of 256-bit SHA-256 keys "
    "reports seven p-values from six NIST SP 800-22 Rev. 1a tests. "
    "Estimation of source entropy and assessment of secrecy require separate evidence."
)


def validate_bitstream(bitstream: str) -> None:
    """Validate that the input bitstream is a non-empty string of binary characters.

    Args:
        bitstream: Bitstream string to validate.

    Raises:
        ValueError: If bitstream is not a string, is empty, or contains non-binary characters.
    """
    if not isinstance(bitstream, str):
        raise ValueError(
            f"Bitstream must be a string, got {type(bitstream).__name__}."
        )
    if len(bitstream) == 0:
        raise ValueError("Bitstream cannot be empty.")
    if any(c not in ("0", "1") for c in bitstream):
        raise ValueError(
            "Bitstream must contain strictly binary characters ('0' and '1')."
        )


@dataclass(frozen=True)
class NISTConfig:
    """Configuration container for NIST SP 800-22 statistical evaluations."""

    alpha: float = NIST_DEFAULT_ALPHA
    approximate_entropy_m: int = NIST_DEFAULT_APEN_M
    min_length: int = NIST_MIN_RECOMMENDED_LENGTH
    disclaimer: str = RESEARCH_DISCLAIMER_NIST
    block_frequency_m: int = NIST_DEFAULT_BLOCK_FREQUENCY_M

    def to_metadata_dict(self) -> dict[str, Any]:
        """Convert configuration to metadata dictionary."""
        return {
            "significance_level_alpha": self.alpha,
            "approximate_entropy_m": self.approximate_entropy_m,
            "block_frequency_m": self.block_frequency_m,
            "min_recommended_length": self.min_length,
            "governing_specifications": {
                "frequency_monobit": "PA.pdf Eq (3.65)–(3.66), NIST SP 800-22 Rev. 1a Sec 2.1",
                "runs": "PA.pdf Eq (3.67)–(3.69), NIST SP 800-22 Rev. 1a Sec 2.3",
                "block_frequency": "NIST SP 800-22 Rev. 1a §§2.2 and 3.2",
                "cusum_forward": "NIST SP 800-22 Rev. 1a §§2.13 and 3.13, mode 0",
                "cusum_reverse": "NIST SP 800-22 Rev. 1a §§2.13 and 3.13, mode 1",
                "longest_run_of_ones": "NIST SP 800-22 Rev. 1a §§2.4 and 3.4",
                "approximate_entropy": "PA.pdf Eq (3.70)–(3.73), NIST SP 800-22 Rev. 1a Sec 2.12",
            },
            "disclaimer": self.disclaimer,
        }


@dataclass(frozen=True)
class NISTTestResult:
    """Container holding outcome of an individual NIST statistical test."""

    test_name: str
    statistic: float
    p_value: float
    applicable: bool
    passed: bool
    alpha: float
    details: dict[str, Any] = field(default_factory=dict)
    reason: str | None = None


_TEST_NAMES = (
    "monobit", "runs", "approximate_entropy", "block_frequency",
    "cusum_forward", "cusum_reverse", "longest_run_of_ones",
)


@dataclass(frozen=True)
class KeyRandomnessResult:
    """Container holding complete NIST evaluation for a single 256-bit key."""

    path_name: str
    channel_name: str
    channel_role: str
    key_length: int
    key_hex: str
    key_bin: str
    monobit: NISTTestResult
    runs: NISTTestResult
    approximate_entropy: NISTTestResult
    overall_accepted: bool
    chunk_index: int = 0
    pair_name: str | None = None

    # Earlier callers can still construct a historical three-result record.
    block_frequency: NISTTestResult | None = None
    cusum_forward: NISTTestResult | None = None
    cusum_reverse: NISTTestResult | None = None
    longest_run_of_ones: NISTTestResult | None = None

    @property
    def tests(self) -> dict[str, NISTTestResult | None]:
        return {name: getattr(self, name) for name in _TEST_NAMES}

    @property
    def all_applicable(self) -> bool:
        """True when every outcome required by the current profile is present and applicable."""
        return all(test is not None and test.applicable for test in self.tests.values())


@dataclass(frozen=True)
class ChannelRandomnessResult:
    """Container holding NIST evaluations for all chunk keys of a channel."""

    path_name: str
    channel_name: str
    channel_role: str
    chunk_evaluations: list[KeyRandomnessResult]

    @property
    def chunks(self) -> list[KeyRandomnessResult]:
        """Alias for chunk_evaluations."""
        return self.chunk_evaluations

    @property
    def num_chunks(self) -> int:
        """Total number of chunk keys evaluated for this channel."""
        return len(self.chunk_evaluations)

    @property
    def accepted_chunks_count(self) -> int:
        """Number of chunk keys that met the overall acceptance rule."""
        return sum(1 for k in self.chunk_evaluations if k.overall_accepted)

    @property
    def overall_accepted(self) -> bool:
        """True if all chunk keys for this channel are accepted."""
        return self.num_chunks > 0 and self.accepted_chunks_count == self.num_chunks

    @property
    def all_applicable(self) -> bool:
        """True if all tests were applicable for all chunk keys."""
        return all(k.all_applicable for k in self.chunk_evaluations)

    # Backward-compatibility convenience properties for single-key access (e.g. chunk 0)
    @property
    def monobit(self) -> NISTTestResult:
        return self.chunk_evaluations[0].monobit

    @property
    def runs(self) -> NISTTestResult:
        return self.chunk_evaluations[0].runs

    @property
    def approximate_entropy(self) -> NISTTestResult:
        return self.chunk_evaluations[0].approximate_entropy

    @property
    def key_length(self) -> int:
        return self.chunk_evaluations[0].key_length if self.chunk_evaluations else 0

    @property
    def key_hex(self) -> str:
        return self.chunk_evaluations[0].key_hex if self.chunk_evaluations else ""

    @property
    def key_bin(self) -> str:
        return self.chunk_evaluations[0].key_bin if self.chunk_evaluations else ""

    def __getitem__(self, idx: int) -> KeyRandomnessResult:
        return self.chunk_evaluations[idx]

    def __len__(self) -> int:
        return len(self.chunk_evaluations)

    def __iter__(self):
        return iter(self.chunk_evaluations)


@dataclass
class MultiPathNISTResult:
    """Master container holding NIST evaluation results across all paths and channels."""

    config: NISTConfig
    channel_evaluations: dict[str, dict[str, ChannelRandomnessResult]]

    def __post_init__(self) -> None:
        # Normalize any dict containing direct KeyRandomnessResult or list[KeyRandomnessResult]
        for path_name, channels in list(self.channel_evaluations.items()):
            for ch_name, val in list(channels.items()):
                if isinstance(val, KeyRandomnessResult):
                    channels[ch_name] = ChannelRandomnessResult(
                        path_name=val.path_name,
                        channel_name=val.channel_name,
                        channel_role=val.channel_role,
                        chunk_evaluations=[val],
                    )
                elif isinstance(val, list):
                    role = val[0].channel_role if val else ""
                    channels[ch_name] = ChannelRandomnessResult(
                        path_name=path_name,
                        channel_name=ch_name,
                        channel_role=role,
                        chunk_evaluations=val,
                    )

    @property
    def paths(self) -> dict[str, dict[str, ChannelRandomnessResult]]:
        """Alias for channel_evaluations."""
        return self.channel_evaluations

    @property
    def all_results(self) -> list[KeyRandomnessResult]:
        """Return flattened list of all key evaluations across all paths, channels, and chunks."""
        out: list[KeyRandomnessResult] = []
        for path_name in sorted(self.channel_evaluations.keys()):
            for ch_name in sorted(self.channel_evaluations[path_name].keys()):
                ch_eval = self.channel_evaluations[path_name][ch_name]
                out.extend(ch_eval.chunk_evaluations)
        return out


# ==============================================================================
# Core NIST Test Implementations
# ==============================================================================


def monobit_test(bitstream: str, alpha: float = NIST_DEFAULT_ALPHA) -> NISTTestResult:
    """Execute Frequency (Monobit) Test per PA.pdf Eqs (3.65)–(3.66) & NIST Sec 2.1.

    Args:
        bitstream: Binary sequence string (e.g. '10110...').
        alpha: Significance level threshold (default: 0.01).

    Returns:
        NISTTestResult: Detailed test outcome, test statistic s_obs, and p_value.
    """
    validate_bitstream(bitstream)
    n = len(bitstream)

    if n < NIST_MIN_RECOMMENDED_LENGTH:
        return NISTTestResult(
            test_name="Frequency (Monobit)",
            statistic=0.0,
            p_value=0.0,
            applicable=False,
            passed=False,
            alpha=alpha,
            details={"n": n},
            reason=f"Input length n={n} < {NIST_MIN_RECOMMENDED_LENGTH} (NIST minimum recommendation).",
        )

    # Eq 3.65: X_i = 2*epsilon_i - 1, S_n = sum(X_i)
    sn = sum(2 * int(b) - 1 for b in bitstream)
    # s_obs = |S_n| / sqrt(n)
    s_obs = abs(sn) / math.sqrt(n)

    # Eq 3.66: P-value = erfc(s_obs / sqrt(2))
    p_val = float(erfc(s_obs / math.sqrt(2.0)))
    passed = bool(p_val >= alpha)

    return NISTTestResult(
        test_name="Frequency (Monobit)",
        statistic=float(s_obs),
        p_value=p_val,
        applicable=True,
        passed=passed,
        alpha=alpha,
        details={"n": n, "Sn": sn, "s_obs": float(s_obs)},
        reason=None if passed else f"P-value ({p_val:.6f}) < alpha ({alpha}).",
    )


def runs_test(bitstream: str, alpha: float = NIST_DEFAULT_ALPHA) -> NISTTestResult:
    """Execute Runs Test per PA.pdf Eqs (3.67)–(3.69) & NIST Sec 2.3.

    Handles prerequisite check explicitly: |pi - 0.5| < tau = 2 / sqrt(n).
    If prerequisite fails, test is not applied, p_value=0.0, and reason is recorded.

    Args:
        bitstream: Binary sequence string.
        alpha: Significance level threshold (default: 0.01).

    Returns:
        NISTTestResult: Detailed test outcome, test statistic V_n(obs), and p_value.
    """
    validate_bitstream(bitstream)
    n = len(bitstream)

    if n < NIST_MIN_RECOMMENDED_LENGTH:
        return NISTTestResult(
            test_name="Runs",
            statistic=0.0,
            p_value=0.0,
            applicable=False,
            passed=False,
            alpha=alpha,
            details={"n": n},
            reason=f"Input length n={n} < {NIST_MIN_RECOMMENDED_LENGTH} (NIST minimum recommendation).",
        )

    # Eq 3.67: pi = (1/n) * sum(epsilon_i), tau = 2 / sqrt(n)
    ones_count = sum(1 for b in bitstream if b == "1")
    pi = ones_count / float(n)
    tau = 2.0 / math.sqrt(n)
    diff = abs(pi - 0.5)

    # Prerequisite evaluation (PA.pdf page 36: |pi - 0.5| < tau)
    if diff >= tau:
        return NISTTestResult(
            test_name="Runs",
            statistic=0.0,
            p_value=0.0,
            applicable=False,
            passed=False,
            alpha=alpha,
            details={"n": n, "pi": pi, "tau": tau, "diff": diff},
            reason=(
                f"Prerequisite failed: |pi - 0.5| ({diff:.6f}) >= tau ({tau:.6f}). "
                "Frequency of zeros and ones is heavily skewed; test is not applicable "
                "per PA.pdf Eq (3.67) and NIST SP 800-22 Section 2.3."
            ),
        )

    # Eq 3.68: V_n(obs) = 1 + sum_{k=1}^{n-1} r(k), where r(k) = 1 if eps_k != eps_{k+1}
    vn_obs = 1 + sum(1 for k in range(n - 1) if bitstream[k] != bitstream[k + 1])

    # Eq 3.69: P-value = erfc(|V_n(obs) - 2*n*pi*(1-pi)| / (2 * sqrt(2*n) * pi * (1-pi)))
    num = abs(vn_obs - 2.0 * n * pi * (1.0 - pi))
    den = 2.0 * math.sqrt(2.0 * n) * pi * (1.0 - pi)

    if den == 0.0:
        p_val = 0.0
    else:
        p_val = float(erfc(num / den))

    passed = bool(p_val >= alpha)

    return NISTTestResult(
        test_name="Runs",
        statistic=float(vn_obs),
        p_value=p_val,
        applicable=True,
        passed=passed,
        alpha=alpha,
        details={
            "n": n,
            "pi": pi,
            "tau": tau,
            "diff": diff,
            "Vn_obs": vn_obs,
            "expected_runs": 2.0 * n * pi * (1.0 - pi),
        },
        reason=None if passed else f"P-value ({p_val:.6f}) < alpha ({alpha}).",
    )


def approximate_entropy_test(
    bitstream: str,
    m: int = NIST_DEFAULT_APEN_M,
    alpha: float = NIST_DEFAULT_ALPHA,
    enforce_m_bound: bool = True,
) -> NISTTestResult:
    """Execute Approximate Entropy Test per PA.pdf Eqs (3.70)–(3.73) & NIST Sec 2.12.

    Args:
        bitstream: Binary sequence string.
        m: Block length parameter (default: 2 for 256-bit keys).
        alpha: Significance level threshold (default: 0.01).
        enforce_m_bound: Whether to enforce the NIST constraint m < floor(log2(n)) - 5.
            Defaults to True. Set to False when verifying reference test vectors
            such as NIST SP 800-22 Section 2.12.8 (which deliberately chose m=2
            for n=100 for illustrative calculation purposes).

    Returns:
        NISTTestResult: Detailed test outcome, test statistic chi^2, and p_value.
    """
    validate_bitstream(bitstream)
    if not isinstance(m, int) or m < 1:
        raise ValueError(f"Block length m must be a positive integer, got {m}.")

    n = len(bitstream)

    if n < NIST_MIN_RECOMMENDED_LENGTH:
        return NISTTestResult(
            test_name="Approximate Entropy",
            statistic=0.0,
            p_value=0.0,
            applicable=False,
            passed=False,
            alpha=alpha,
            details={"n": n, "m": m},
            reason=f"Input length n={n} < {NIST_MIN_RECOMMENDED_LENGTH} (NIST minimum recommendation).",
        )

    # Constraint per NIST Sec 2.12.7 & PA.pdf page 36: m < floor(log2(n)) - 5
    max_m = math.floor(math.log2(n)) - 5
    if enforce_m_bound and m >= max_m:
        return NISTTestResult(
            test_name="Approximate Entropy",
            statistic=0.0,
            p_value=0.0,
            applicable=False,
            passed=False,
            alpha=alpha,
            details={"n": n, "m": m, "max_recommended_m": max_m},
            reason=(
                f"Block length m={m} violates constraint m < floor(log2(n)) - 5 "
                f"(max allowed m={max_m - 1} for n={n}) per NIST SP 800-22 Sec 2.12.7."
            ),
        )

    def _compute_phi(k: int) -> float:
        # Augment bitstream with first (k - 1) bits so exactly n overlapping blocks of length k exist
        aug = bitstream + (bitstream[: k - 1] if k > 1 else "")
        counts: dict[str, int] = {}
        for i in range(n):
            pat = aug[i : i + k]
            counts[pat] = counts.get(pat, 0) + 1

        val = 0.0
        for cnt in counts.values():
            if cnt > 0:
                p_i = cnt / float(n)
                val += p_i * math.log(p_i)
        return val

    # Eq 3.70 & 3.71: ApEn(m) = phi(m) - phi(m + 1)
    phi_m = _compute_phi(m)
    phi_m1 = _compute_phi(m + 1)
    apen = phi_m - phi_m1

    # Eq 3.72: chi^2 = 2*n * [ln(2) - ApEn(m)]
    chi2 = 2.0 * n * (math.log(2.0) - apen)
    # Safeguard against tiny numerical rounding errors within tolerance; surface materially invalid values
    if chi2 < CHI2_NEGATIVE_TOLERANCE:
        raise ValueError(
            f"Materially negative chi-square statistic encountered in Approximate Entropy: {chi2:.9e} < {CHI2_NEGATIVE_TOLERANCE}."
        )
    if chi2 < 0.0:
        chi2 = 0.0

    # Eq 3.73: P-value = igamc(2^(m-1), chi^2 / 2)
    # scipy.special.gammaincc(a, x) implements Q(a, x), the normalized upper incomplete gamma function
    p_val = float(gammaincc(2 ** (m - 1), chi2 / 2.0))
    passed = bool(p_val >= alpha)

    return NISTTestResult(
        test_name="Approximate Entropy",
        statistic=float(chi2),
        p_value=p_val,
        applicable=True,
        passed=passed,
        alpha=alpha,
        details={
            "n": n,
            "m": m,
            "phi_m": phi_m,
            "phi_m_plus_1": phi_m1,
            "ApEn": apen,
            "chi2": chi2,
        },
        reason=None if passed else f"P-value ({p_val:.6f}) < alpha ({alpha}).",
    )


def _test_outcome(
    name: str, statistic: float, p_value: float, alpha: float, details: dict[str, Any]
) -> NISTTestResult:
    passed = p_value >= alpha
    reason = None if passed else f"P-value ({p_value:.6g}) < alpha ({alpha})."
    return NISTTestResult(name, statistic, p_value, True, passed, alpha, details, reason)


def _not_applicable(
    name: str, alpha: float, details: dict[str, Any], reason: str
) -> NISTTestResult:
    return NISTTestResult(name, 0.0, 0.0, False, False, alpha, details, reason)


def block_frequency_test(
    bitstream: str, m: int = NIST_DEFAULT_BLOCK_FREQUENCY_M,
    alpha: float = NIST_DEFAULT_ALPHA, *, enforce_recommendations: bool = True,
) -> NISTTestResult:
    """SP 800-22 §§2.2, 3.2. Set enforce_recommendations=False for worked examples."""
    validate_bitstream(bitstream)
    if type(m) is not int or m < 1:
        raise ValueError("Block length m must be a positive integer.")
    n = len(bitstream)
    blocks, remainder = divmod(n, m)
    details = {"n": n, "M": m, "N": blocks, "discarded_bits": remainder}
    name = "Block Frequency"
    if blocks == 0:
        return _not_applicable(name, alpha, details, "At least one complete block is required.")
    if enforce_recommendations and (n < 100 or m < 20 or 100 * m <= n or blocks >= 100):
        return _not_applicable(
            name, alpha, details, "NIST §2.2.7 recommends n >= 100, M >= 20, M > 0.01n and N < 100.",
        )
    deviations = (
        (bitstream.count("1", start, start + m) / m - 0.5) ** 2
        for start in range(0, blocks * m, m)
    )
    chi2 = 4 * m * math.fsum(deviations)
    p_value = float(gammaincc(blocks / 2, chi2 / 2))
    return _test_outcome(name, chi2, p_value, alpha, details)


def cumulative_sums_test(
    bitstream: str, *, reverse: bool = False, alpha: float = NIST_DEFAULT_ALPHA,
) -> NISTTestResult:
    """SP 800-22 §§2.13, 3.13. Report the unscaled maximum absolute partial sum."""
    validate_bitstream(bitstream)
    n = len(bitstream)
    mode = "reverse" if reverse else "forward"
    name = f"Cumulative Sums ({mode.title()})"
    details = {"n": n, "mode": mode}
    if n < NIST_MIN_RECOMMENDED_LENGTH:
        return _not_applicable(name, alpha, details, "NIST §2.13.7 recommends n >= 100.")

    partial_sum = 0
    z = 0
    bits = reversed(bitstream) if reverse else iter(bitstream)
    for bit in bits:
        partial_sum += 1 if bit == "1" else -1
        z = max(z, abs(partial_sum))

    scale = z / math.sqrt(n)
    # Integer k within the two finite summation intervals in §2.13.4.
    last = (n - z) // (4 * z)
    first_a = -last
    first_b = -((n + 3 * z) // (4 * z))

    def normal_interval(left: int, right: int) -> float:
        # Reflect positive intervals into the lower tail to avoid subtracting two near-ones.
        if left >= 0:
            left, right = -right, -left
        return float(ndtr(right * scale) - ndtr(left * scale))

    # Extract k=0 from the first sum: 1 - [Phi(a)-Phi(-a)] = 2 Phi(-a).
    # This preserves very small p-values even for constant keys.
    rest_a = math.fsum(
        normal_interval(4 * k - 1, 4 * k + 1)
        for k in range(first_a, last + 1) if k != 0
    )
    sum_b = math.fsum(normal_interval(4 * k + 1, 4 * k + 3) for k in range(first_b, last + 1))
    probability = math.fsum((2 * float(ndtr(-scale)), -rest_a, sum_b))
    p_value = min(1.0, max(0.0, probability))  # Bound floating-point roundoff.
    return _test_outcome(name, float(z), p_value, alpha, details)


def longest_run_of_ones_test(bitstream: str, alpha: float = NIST_DEFAULT_ALPHA) -> NISTTestResult:
    """SP 800-22 §§2.4, 3.4. Classify the longest 1-run of each complete block."""
    validate_bitstream(bitstream)
    n = len(bitstream)
    name = "Longest Run of Ones in a Block"
    if n < 128:
        return _not_applicable(name, alpha, {"n": n}, "NIST §2.4.2 requires n >= 128.")
    if n < 6272:
        m, first_class = 8, 1
        # Exact §3.4 probabilities for M=8 (55, 94, 59, 48 of 256 blocks).
        probabilities = (55 / 256, 94 / 256, 59 / 256, 48 / 256)
    elif n < 750_000:
        m, first_class = 128, 4
        probabilities = (0.1174035788, 0.242955959, 0.249363483, 0.17517706,
                         0.102701071, 0.112398847)
    else:
        m, first_class = 10_000, 10
        probabilities = (0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727)

    blocks, remainder = divmod(n, m)
    degrees = len(probabilities) - 1
    counts = [0] * (degrees + 1)
    for start in range(0, blocks * m, m):
        block = bitstream[start : start + m]
        longest = max(map(len, block.split("0")))
        category = min(degrees, max(0, longest - first_class))
        counts[category] += 1

    chi2 = math.fsum(
        (observed - blocks * probability) ** 2 / (blocks * probability)
        for observed, probability in zip(counts, probabilities)
    )
    details = {
        "n": n, "M": m, "N": blocks, "discarded_bits": remainder,
        "K": degrees, "counts": counts, "probabilities": list(probabilities),
    }
    p_value = float(gammaincc(degrees / 2, chi2 / 2))
    return _test_outcome(name, chi2, p_value, alpha, details)


def evaluate_key_randomness(
    bitstream: str,
    path_name: str,
    channel_name: str,
    channel_role: str,
    key_hex: str,
    chunk_index: int = 0,
    pair_name: str | None = None,
    config: NISTConfig | None = None,
) -> KeyRandomnessResult:
    """Evaluate the seven NIST randomness outcomes for a single derived key.

    Overall acceptance requires seven applicable results with p >= alpha.

    Args:
        bitstream: 256-bit binary key string.
        path_name: Name of the pipeline path (e.g. 'quant_2bit', 'prbs_2bit').
        channel_name: Name of channel (e.g. 'Alice', 'Bob', 'Eve1-Alice').
        channel_role: Role description string.
        key_hex: 64-character lowercase hex digest.
        chunk_index: 0-based chunk index for the key within the channel bitstream.
        pair_name: Optional evaluation pair name (e.g. 'Alice–Bob').
        config: NISTConfig instance (defaults if None).

    Returns:
        KeyRandomnessResult: Complete per-test and overall acceptance outcome.
    """
    cfg = config if config is not None else NISTConfig()

    tests = {
        "monobit": monobit_test(bitstream, alpha=cfg.alpha),
        "runs": runs_test(bitstream, alpha=cfg.alpha),
        "approximate_entropy": approximate_entropy_test(bitstream, m=cfg.approximate_entropy_m, alpha=cfg.alpha),
        "block_frequency": block_frequency_test(bitstream, m=cfg.block_frequency_m, alpha=cfg.alpha),
        "cusum_forward": cumulative_sums_test(bitstream, alpha=cfg.alpha),
        "cusum_reverse": cumulative_sums_test(bitstream, reverse=True, alpha=cfg.alpha),
        "longest_run_of_ones": longest_run_of_ones_test(bitstream, alpha=cfg.alpha),
    }

    return KeyRandomnessResult(
        path_name=path_name,
        channel_name=channel_name,
        channel_role=channel_role,
        key_length=len(bitstream),
        key_hex=key_hex,
        key_bin=bitstream,
        **tests,
        overall_accepted=all(result.applicable and result.passed for result in tests.values()),
        chunk_index=chunk_index,
        pair_name=pair_name,
    )


def evaluate_pa_keys_randomness(
    pa_result: MultiPathPrivacyAmplificationResult,
    config: NISTConfig | None = None,
) -> MultiPathNISTResult:
    """Evaluate NIST SP 800-22 tests across all 256-bit keys from Privacy Amplification.

    Preserves channel, pair, and chunk identity across all supported paths
    ('quant_2bit', 'quant_4bit', 'prbs_2bit', 'prbs_4bit').

    Args:
        pa_result: Completed MultiPathPrivacyAmplificationResult.
        config: NISTConfig instance.

    Returns:
        MultiPathNISTResult: Master container holding all evaluations.
    """
    cfg = config if config is not None else NISTConfig()
    evaluations: dict[str, dict[str, ChannelRandomnessResult]] = {}

    for path_name in sorted(pa_result.channel_keys.keys()):
        channels = pa_result.channel_keys[path_name]
        evaluations[path_name] = {}
        for ch_name, ch_res in channels.items():
            pair_name: str | None = None
            if ch_name in ("Alice", "Bob"):
                pair_name = "Alice–Bob"
            elif ch_name == "Eve1-Alice":
                pair_name = "Alice–Eve1-Alice"
            elif ch_name == "Eve1-Bob":
                pair_name = "Bob–Eve1-Bob"

            chunk_evals: list[KeyRandomnessResult] = []
            for ck in ch_res.chunk_keys:
                k_eval = evaluate_key_randomness(
                    bitstream=ck.key_bin,
                    path_name=path_name,
                    channel_name=ch_name,
                    channel_role=ch_res.channel_role,
                    key_hex=ck.key_hex,
                    chunk_index=ck.chunk_index,
                    pair_name=pair_name,
                    config=cfg,
                )
                chunk_evals.append(k_eval)

            evaluations[path_name][ch_name] = ChannelRandomnessResult(
                path_name=path_name,
                channel_name=ch_name,
                channel_role=ch_res.channel_role,
                chunk_evaluations=chunk_evals,
            )

    return MultiPathNISTResult(
        config=cfg,
        channel_evaluations=evaluations,
    )


# ==============================================================================
# Artifact Exporters (CSV, JSON)
# ==============================================================================


def export_nist_metrics_csv(
    nist_result: MultiPathNISTResult,
    output_path: str | Path,
) -> Path:
    """Write one row per digest, preserving the original column names and precision."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["path", "channel", "channel_role", "chunk_index", "pair", "key_length", "key_hex"]
    for name in _TEST_NAMES:
        prefix = "apen" if name == "approximate_entropy" else name
        fieldnames.extend(f"{prefix}_{suffix}" for suffix in ("stat", "p_value", "applicable", "passed"))
        if name != "monobit":
            fieldnames.append(f"{prefix}_reason")
        if name == "approximate_entropy":
            fieldnames.append("overall_accepted")  # Keep its original CSV position.

    with open(out, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for res in nist_result.all_results:
            row = {
                "path": res.path_name, "channel": res.channel_name, "channel_role": res.channel_role,
                "chunk_index": res.chunk_index, "pair": res.pair_name or "",
                "key_length": res.key_length, "key_hex": res.key_hex,
                "overall_accepted": "TRUE" if res.overall_accepted else "FALSE",
            }
            for name, test in res.tests.items():
                if test is None:
                    continue
                prefix = "apen" if name == "approximate_entropy" else name
                row[f"{prefix}_stat"] = round(test.statistic, 6)
                row[f"{prefix}_p_value"] = round(test.p_value, 6)
                row[f"{prefix}_applicable"] = "TRUE" if test.applicable else "FALSE"
                row[f"{prefix}_passed"] = "TRUE" if test.passed else "FALSE"
                if name != "monobit":
                    row[f"{prefix}_reason"] = test.reason or ""
            writer.writerow(row)
    return out


def export_nist_config_json(
    nist_result: MultiPathNISTResult,
    output_path: str | Path,
    extra_metadata: dict[str, Any] | None = None,
) -> Path:
    """Export NIST evaluation configuration and summary metadata to JSON."""
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)

    summary: list[dict[str, Any]] = []
    for res in nist_result.all_results:
        summary.append(
            {
                "path": res.path_name,
                "channel": res.channel_name,
                "channel_role": res.channel_role,
                "chunk_index": res.chunk_index,
                "pair": res.pair_name,
                "overall_accepted": res.overall_accepted,
                "tests": {
                    name: {
                        "statistic": test.statistic, "p_value": test.p_value,
                        "applicable": test.applicable, "passed": test.passed,
                        "reason": test.reason, "details": test.details,
                    }
                    for name, test in res.tests.items() if test is not None
                },
            }
        )

    path_summary: dict[str, dict[str, Any]] = {}
    for p_name, chs in nist_result.channel_evaluations.items():
        path_summary[p_name] = {}
        for c_name, ch_obj in chs.items():
            path_summary[p_name][c_name] = {
                "total_chunks": ch_obj.num_chunks,
                "accepted_chunks": ch_obj.accepted_chunks_count,
                "acceptance_rate_percent": round(
                    ch_obj.accepted_chunks_count / ch_obj.num_chunks * 100.0 if ch_obj.num_chunks > 0 else 0.0, 2
                ),
                "overall_accepted": ch_obj.overall_accepted,
            }

    meta = {
        "scientific_disclaimer": nist_result.config.disclaimer,
        "nist_config": nist_result.config.to_metadata_dict(),
        "path_summary": path_summary,
        "summary": summary,
    }
    if extra_metadata:
        meta.update(extra_metadata)

    with open(out, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return out
