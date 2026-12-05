# RSSI-based Secret Key Generation (SKG) Research

This repository provides Python project scaffolding for Received Signal Strength Indicator (RSSI)-based Secret Key Generation (SKG) research.

> **Progress Handoff Document**: See [docs/progress.md](docs/progress.md) for a self-contained summary of project status, filtering and correlation validation results, and reproduction instructions.

---

## Directory Structure & Folder Responsibilities

```text
PRBS_RSSI/
├── data/
│   └── raw/
│       ├── dummy/                    # Dummy datasets for software validation
│       │   ├── Data 1.xlsx
│       │   └── README.md
│       └── measured/                 # Reserved for empirical physical channel probing measurement data
│           └── README.md
├── docs/                             # Methodological notes, equation references, and handoff documents
│   ├── methodology.md
│   └── progress.md
├── outputs/                          # Calculation artifacts, plots, and run results (ignored by Git via .gitignore)
│   └── .gitkeep
├── src/
│   └── rssi_skg/                     # Main Python source package modules (loader, filter, correlation, plotting, quantization, prbs, reconciliation, privacy_amplification, nist, kgr, cli)
│       ├── __init__.py
│       ├── __main__.py
│       ├── cli.py
│       ├── correlation.py
│       ├── filter.py
│       ├── kgr.py
│       ├── loader.py
│       ├── nist.py
│       ├── plotting.py
│       ├── prbs.py
│       ├── privacy_amplification.py
│       ├── quantization.py
│       └── reconciliation.py
├── tests/                            # Unit tests and software validation
│   ├── __init__.py
│   ├── test_correlation.py
│   ├── test_filter.py
│   ├── test_kgr.py
│   ├── test_loader.py
│   ├── test_cli_outputs.py
│   ├── test_nist.py
│   ├── test_plotting.py
│   ├── test_prbs.py
│   ├── test_privacy_amplification.py
│   ├── test_quantization.py
│   └── test_reconciliation.py
├── .gitignore                        # Ignore rules for cache files, venv, and outputs
├── PA.pdf                            # Primary methodological reference document
├── pyproject.toml                    # Minimal Python project metadata (PEP 517/621)
└── README.md                         # Main project documentation
```

### Responsibility Breakdown
- `src/rssi_skg/`: Python library code for the SKG pipeline:
  - `loader.py`: Excel workbook loading and row/column integrity validation.
  - `filter.py`: Scalar Modified Sage–Husa Adaptive Kalman Filter (MSHKF) implementation (`PA.pdf` Section 3.2.2).
  - `correlation.py`: Zero-lag Pearson correlation coefficient computation (`PA.pdf` Equation 3.62).
  - `quantization.py`: Modified Adaptive Dual-Threshold Quantization (MADQ) engine, dual Gray 2-bit and 4-bit bitstream generation, and KAR calculation (`PA.pdf` Section 3.2.3 and Eq 3.64).
  - `prbs.py`: Galois XOR-LFSR bit expansion engine, per-sample seed initialization, zero-seed lockup handling, and multi-channel KAR evaluation (`PA.pdf` Section 3.2.4 as background).
  - `reconciliation.py`: Codeword-based helper data BCH information reconciliation, zero-padding lifecycle, multi-pair evaluator, and companion XLSX exporter (`PA.pdf` Section 3.2.5).
  - `privacy_amplification.py`: Bit-level SHA-256 Privacy Amplification engine, FIPS PUB 180-4 padding, 256-bit secret key extraction, and multi-channel KAR evaluation (`PA.pdf` Section 3.2.6, Equations 3.37–3.53).
  - `nist.py`: NIST SP 800-22 Rev. 1a, six tests and seven per-key outcomes (Monobit, Runs, Approximate Entropy, Block Frequency, Cumulative Sums forward/reverse, Longest Run of Ones).
  - `kgr.py`: Key Generation Rate (KGR) measurement, high-resolution monotonic timer, BCH cache warm-up, and multi-sheet evaluation Excel workbook (`PA.pdf` Section 3.2.8.b, Equation 3.63).
  - `plotting.py`: Aggregate bubble scatter visualization, pre-/post-filtering comparison plots, KAR comparison charts, 4-panel reconciliation analysis figures, and 2×2 privacy amplification KAR comparison figures.
  - `cli.py`: Unified CLI supporting pure correlation mode (default), optional filtering, quantization, PRBS expansion, BCH reconciliation, Privacy Amplification, NIST statistical randomness testing, and Key Generation Rate (KGR) measurement.
- `tests/`: Automated unit tests ensuring algorithmic correctness, channel isolation, numerical safeguards, exact boundary conditions, encodings, PRBS maximal periods, BCH error correction, receiver isolation, canonical hashing, NIST reference vector validation, mock clock KGR measurement, eavesdropper threat model regression, and full pipeline testing.
- `data/raw/dummy/`: Dummy datasets for software validation. Contains `Data 1.xlsx` (491 samples, active validation dataset) and local `README.md`.
- `data/raw/measured/`: Reserved folder for real wireless channel measurement data (empirical physical channel probing).
- `outputs/`: Stores calculation outputs, visual artifacts, and reports. Excluded from Git tracking except for `.gitkeep`.
- `docs/`: Technical documentation, mathematical equation literature references, research decision log (`methodology.md`), and progress handoff summary ([docs/progress.md](docs/progress.md)).

---

## Dummy Data Provenance & Definition

- **File Source**: `data/raw/dummy/Data 1.xlsx` (491 sample rows).
- **Column Semantics**:
  - `Alice`: RSSI values received by Alice from Bob's transmission.
  - `Bob`: RSSI values received by Bob from Alice's transmission.
  - `Eve1-Alice`: RSSI values intercepted and received by a third party (Eve) from Alice's transmission signal.
  - `Eve1-Bob`: RSSI values intercepted and received by a third party (Eve) from Bob's transmission signal.
- **Scope & Function**:
  This dummy dataset is used strictly for **software validation** (validating functional workflows, data parsing, and algorithmic computational correctness), **not** for making empirical claims or theoretical conclusions regarding real wireless propagation channels.
- **Channel Probing Status**:
  Empirical physical channel probing is currently postponed, not replaced. Real channel measurements will be conducted in a subsequent hardware testing phase.

---

## RSSI Filtering Stage Implementation (Modified Sage–Husa AKF)

- **Methodological Reference**: Governed by `PA.pdf`, **Section 3.2.2, Equations (3.10)–(3.20), pages 26–27**:
  - **Scalar RSSI Modeling Assumptions**:
    - State transition matrix $`\Phi = 1.0`$ (static/slowly varying channel RSSI model: $`X_k = X_{k-1} + q_{k-1} + w_{k-1}`$).
    - Measurement matrix $`H = 1.0`$ (direct scalar RSSI observation in dBm: $`Z_k = X_k + r_k + v_k`$).
  - **Noise Adaptation Mode**:
    - The fixed scalar process-noise covariance Q is held constant at 0.1 (dBm)².
    - The adaptive measurement-noise covariance $`\hat{R}_k`$ is estimated online via Equation (3.15).
    - The noise means q and r ($`\hat{q}_k`$ and $`\hat{r}_k`$) are recursively updated via Equations (3.19) and (3.13).
  - **Rationale for Omitting Adaptive $Q$ Update (Equation 3.20)**:
    This implementation specifically follows the modeling assumption stated in the final paragraph of `PA.pdf` Section 3.2.2 (page 27), where the process-noise covariance $Q$ is assumed to be known and held fixed (*known prior*). Consequently, the measurement-noise covariance $`\hat{R}_k`$ is adaptively estimated online and the adaptive $Q$ update in Equation (3.20) is not executed.

### Preserved Calculation Sequence (Equations 3.10–3.19)

**a. Adaptive weight (Equation 3.10)**

```math
D_k = \frac{D_{k-1}}{D_{k-1} + b}, \qquad D_0 = 1
```

**b. State prediction (Equation 3.11)**

```math
\hat{X}(k|k-1) = \Phi \hat{X}_{k-1} + \hat{q}_{k-1}
```

**c. Error covariance prediction (Equation 3.12)**

```math
P(k|k-1) = \Phi P_{k-1} \Phi^T + Q
```

**d. Measurement noise mean update (Equation 3.13)**

```math
\hat{r}_k = (1 - D_k)\hat{r}_{k-1} + D_k \left(Z_k - H \hat{X}(k|k-1)\right)
```

**e. Innovation calculation using updated $`\hat{r}_k`$ (Equation 3.14)**

```math
e_k = Z_k - H \hat{X}(k|k-1) - \hat{r}_k
```

**f. Measurement noise covariance update (Equation 3.15)**

```math
\hat{R}_k = (1 - D_k)\hat{R}_{k-1} + D_k e_k^2
```

**g. Kalman gain (Equation 3.16)**

```math
K_k = \frac{P(k|k-1) H^T}{H P(k|k-1) H^T + \hat{R}_k}
```

**h. State update (Equation 3.17)**

```math
\hat{X}_k = \hat{X}(k|k-1) + K_k e_k
```

**i. Error covariance update (Equation 3.18)**

```math
P_k = (1 - K_k H) P(k|k-1)
```

**j. Process noise mean update (Equation 3.19)**

```math
\hat{q}_k = (1 - D_k)\hat{q}_{k-1} + D_k \left(\hat{X}_k - \Phi \hat{X}_{k-1}\right)
```

### Configuration Parameters, Units & Rationale

| Parameter | Default Value | Units | Specification Status | Rationale |
| :--- | :--- | :--- | :--- | :--- |
| $b$ | `0.99` | Dimensionless | Selected Value within Literature Range | Selected value within the literature range stated in `PA.pdf` Section 3.2.2 (0.95 ≤ b ≤ 0.999), not a single prescriptively mandated value. Yields an effective memory horizon of ≈ 100 samples. |
| $D_0$ | `1.0` | Dimensionless | Explicit (`PA.pdf` Eq. 3.10) | Initial adaptive weight at step k = 0. |
| $\Phi$ | `1.0` | Dimensionless | Modeling Assumption | Slowly varying wireless channel state transition assumption. |
| $H$ | `1.0` | Dimensionless | Modeling Assumption | Direct observation matrix for scalar RSSI signals. |
| $x_0$ | Auto (`z[0]`) | dBm | Implementation Assumption | Initializes initial state from the channel's first sample to eliminate transient bias. |
| $P_0$ | `1.0` | (dBm)² | Software Validation Assumption | Uncalibrated software-validation assumption for initial error covariance, not a measured physical transceiver/channel property. |
| $q_0$ | `0.0` | dBm | Implementation Assumption | Initial process noise mean (assuming no initial systematic drift). |
| $r_0$ | `0.0` | dBm | Implementation Assumption | Initial measurement noise mean (assuming no initial bias). |
| $Q$ | `0.1` | (dBm)² | Software Validation Assumption | Uncalibrated software-validation assumption for fixed process-noise covariance, not a measured physical transceiver/channel property. Following `PA.pdf` Section 3.2.2, Q is assumed to be a known prior. |
| $R_0$ | `1.0` | (dBm)² | Software Validation Assumption | Uncalibrated software-validation assumption for initial measurement-noise covariance, not a measured physical transceiver/channel property. |

### Sample Indexing Policy
To prevent double-counting of the first observation:
- When $x_0$ is automatically initialized from the first observation ($x_0 = z_0$), the sample $z_0$ is assigned directly as the state at time index 0 ($`\hat{X}_0 = z_0`$). The recursive update loop of Equations (3.10)–(3.19) starts from measurement $z_1$ at step $k=1$. Thus, $z_0$ is used exactly once as the initial condition and **is never re-fed as a measurement innovation input**.
- If a prior $x_0$ is explicitly supplied externally, all measurements $`z_0, \dots, z_{N-1}`$ are processed through steps $`k = 1, \dots, N`$.

### Channel Isolation & Numerical Safeguards
- **Channel Isolation**: The Alice, Bob, Eve1-Alice, and Eve1-Bob channels are filtered using separate, independent filter instances. No state is shared across channels.
- **Finite-Value Validation**: Enforces `math.isfinite` across all input samples; explicitly rejects `NaN`, `+Inf`, and `-Inf`.
- **Covariance Safeguards**: Enforces non-negative error covariance ($`P_k \ge 0.0`$), validates that the Kalman gain denominator is strictly non-singular ($`P(k|k-1) + \hat{R}_k > 0`$), and raises `FloatingPointError` if significant negative covariance or non-finite values occur (never silently masked).

The measurement-noise covariance lower-bound constraint is enforced at each step:

```math
\hat{R}_k \ge R_{\min} = 10^{-8}\,(\mathrm{dBm})^2
```

---

## Correlation Stage Implementation (Pearson Correlation)

- **Methodological Reference**: Governed by `PA.pdf`, **Equation (3.62), page 34**:

```math
\rho_{u,v} =
\frac{
\sum_{n=1}^{N}
\left(X_u(n)-\mu_u\right)
\left(X_v(n)-\mu_v\right)
}{
\sqrt{\sum_{n=1}^{N}\left(X_u(n)-\mu_u\right)^2}
\sqrt{\sum_{n=1}^{N}\left(X_v(n)-\mu_v\right)^2}
}
```

Where:
- $`X_u(n)`$: RSSI sample value on channel $u$ at observation index $n$.
- $`X_v(n)`$: RSSI sample value on channel $v$ at observation index $n$.
- $`\mu_u`$: Sample mean of channel $u$ RSSI over $N$ observations.
- $`\mu_v`$: Sample mean of channel $v$ RSSI over $N$ observations.
- $N$: Total number of paired observations (N = 491 in the active `Data 1.xlsx` validation dataset).

Sample mean of channel $u$:

```math
\mu_u = \frac{1}{N}\sum_{n=1}^{N} X_u(n)
```

Sample mean of channel $v$:

```math
\mu_v = \frac{1}{N}\sum_{n=1}^{N} X_v(n)
```

*(Note: The channel labels u and v correspond to the earlier X and Y notation).*
- **Analysis Nature**: Pearson correlation is computed at zero lag.
- **Evaluated Channel Pairs (Observation Comparisons)**:
  1. `Alice–Bob`: Reciprocity estimate between legitimate communication partners (u = Alice, v = Bob).
  2. `Alice–Eve1-Alice`: Observation comparison between Alice's transmission received by Bob/Alice and Eve's passive observation (u = Alice, v = Eve1-Alice).
  3. `Bob–Eve1-Bob`: Observation comparison between Bob's transmission and Eve's passive observation (u = Bob, v = Eve1-Bob).
  *(Note: Pre-reconciliation pairs represent physical receiver observation comparisons, NOT communication sessions. Eve never participates as a legitimate communication peer).*

### Pre- vs. Post-Filtering Correlation Results ($N=491$, `data_kind=dummy`)

| Channel Pair | Raw Correlation ($`\rho_{\text{raw}}`$) | Filtered Correlation ($`\rho_{\text{filt}}`$) | Change ($`\Delta\rho`$) |
| :--- | :--- | :--- | :--- |
| `Alice–Bob` | `+0.921667` | `+0.970885` | `+0.049218` |
| `Alice–Eve1-Alice` | `-0.040766` | `-0.274311` | `-0.233545` |
| `Bob–Eve1-Bob` | `+0.494804` | `+0.502861` | `+0.008057` |

*(Note: MSHKF filtering enhances legitimate reciprocal correlation for Alice–Bob on the software-validation dummy dataset `Data 1.xlsx`).*

---

## Quantization Stage Implementation (Modified Adaptive Dual-Threshold Quantization)

- **Methodological Reference**: Governed by `PA.pdf`, **Section 3.2.3, Equations (3.21)–(3.23), pages 27–28**, with performance evaluation via Key Agreement Rate (KAR) in **Section 3.2.8.c, Equation (3.64), page 35**:

- **Non-overlapping Adaptive Segmentation**:
  The filtered RSSI sample sequence is partitioned into non-overlapping segments of length $W$ (configurable, default $W = 50$; for $N = 491$, this yields 9 segments of 50 samples and 1 final segment of 41 samples). For each segment $s$ and each channel independently, the local mean $`\mu_X`$ and population standard deviation $`\sigma_X`$ ($`\text{ddof} = 0`$) are computed:

```math
\mu_X = \frac{1}{M}\sum_{i=1}^{M} X_i,
\qquad
\sigma_X = \sqrt{\frac{1}{M}\sum_{i=1}^{M}(X_i-\mu_X)^2}
```

- **Adaptive Threshold Calculation**:
  The upper threshold $`q_i^+`$ and lower threshold $`q_i^-`$ are determined per segment:

```math
q_i^+ = \mu_X + \alpha\sigma_X \qquad (3.21)
```

```math
q_i^- = \mu_X - \alpha\sigma_X \qquad (3.22)
```

  where $\alpha$ is a sensitivity multiplier (default $\alpha = 0.5$).

- **Quantization Level Assignment**:
  Each sample $X_i$ is mapped into a discrete quantization level:

```math
Q(X_i)=
\begin{cases}
0, & X_i < q_i^- \\
1, & q_i^- \le X_i \le q_i^+ \\
2, & X_i > q_i^+
\end{cases}
\qquad (3.23)
```

- **Sample Retention Policy**:
  Unlike conventional discard-based quantization schemes, Modified ADQ retains every sample. Samples falling in the intermediate zone $`[q_i^-, q_i^+]`$ are assigned to level 1 and retained for bit encoding. Constant segments ($`\sigma_X = 0`$) unconditionally produce level 1. Partial final segments (length $< W$) are fully processed with their own local mean and standard deviation.

- **Dual Binary Encodings (Generated Simultaneously)**:
  Each discrete quantization level is mapped into both a 2-bit Gray code and a 4-bit representation simultaneously:

| Level | 2-bit Gray code | 4-bit representation |
| :---: | :---: | :---: |
| 0 | `00` | `1010` |
| 1 | `01` | `1011` |
| 2 | `11` | `1001` |

  - **2-bit Gray Code** (implementation choice): Minimizes bit errors for small-scale signal fluctuations because adjacent quantization levels differ by exactly one bit.
  - **4-bit Representation** (per `PA.pdf` Section 3.2.3, page 28): Each quantization level is expanded into a 4-bit binary codeword.

### Quantization Configuration Parameters & Rationale

| Parameter | Default Value | Specification Status | Rationale |
| :--- | :--- | :--- | :--- |
| `window_size` ($W$) | `50` | Provisional Software-Validation Setting | Non-overlapping segment size. Selected as a provisional setting for pipeline validation, not an optimized physical-channel parameter. |
| `alpha` ($\alpha$) | `0.5` | Provisional Software-Validation Setting | Sensitivity multiplier controlling threshold spread around segment mean. Selected as a provisional setting for pipeline validation, not an optimized physical-channel parameter. |
| `ddof` | `0` | Specification Assumption | Population standard deviation used for exact segment dispersion. |
| Encodings | Both in same run | Explicit (`PA.pdf` Section 3.2.3) | Both 2-bit Gray and 4-bit bitstreams are extracted simultaneously per channel to enable direct comparison. |

### Evaluation Metrics: Key Agreement Rate (KAR) & Level Agreement

Key Agreement Rate is computed at the bit level per `PA.pdf` Equation (3.64):

```math
\text{KAR} = \left(1 - \frac{N_{\text{mismatch}}}{N_{\text{total}}}\right) \times 100\% = \frac{N_{\text{total}} - N_{\text{mismatch}}}{N_{\text{total}}} \times 100\% \qquad (3.64)
```

where $`N_{\text{total}}`$ is total compared bits and $`N_{\text{mismatch}}`$ is number of differing bit positions.

In addition, the **Sample-Level Agreement Rate** is computed as the proportion of samples where discrete levels match ($`Q(X_{A,i}) = Q(X_{B,i})`$):

```math
\text{Agreement}_{\text{level}} = \frac{1}{N}\sum_{i=1}^{N} \mathbf{1}\left(Q(X_{A,i}) = Q(X_{B,i})\right) \times 100\%
```

### Measured Quantization Results ($N=491$, $W=50$, $\alpha=0.5$, `data_kind=dummy`)

| Pair | Samples | Level Agreement | 2-bit Gray KAR | 4-bit KAR | Bit Count (2b / 4b) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Alice–Bob` | 491 | `76.1711%` | `87.8819%` | `93.9409%` | 982 / 1,964 |
| `Alice–Eve1-Alice` | 491 | `29.3279%` | `49.7963%` | `74.8982%` | 982 / 1,964 |
| `Bob–Eve1-Bob` | 491 | `43.7882%` | `62.7291%` | `81.3646%` | 982 / 1,964 |

#### Quantization Level Distributions per Channel

| Channel | Total Samples | Level 0 ($X_i < q_i^-$) | Level 1 ($q_i^- \le X_i \le q_i^+$) | Level 2 ($X_i > q_i^+$) |
| :--- | :--- | :--- | :--- | :--- |
| `Alice` | 491 | 152 (30.96%) | 162 (32.99%) | 177 (36.05%) |
| `Bob` | 491 | 155 (31.57%) | 141 (28.72%) | 195 (39.71%) |
| `Eve1-Alice` | 491 | 170 (34.62%) | 175 (35.64%) | 146 (29.74%) |
| `Eve1-Bob` | 491 | 161 (32.79%) | 173 (35.23%) | 157 (31.98%) |

---

## PRBS Expansion Stage Implementation (Galois XOR-LFSR)

- **Methodological Reference**: Governed by `PA.pdf`, **Section 3.2.4 (pages 28–29)** as background (with characteristic polynomial Equation 3.24 and maximal-period length Equation 3.26), with performance evaluation via Key Agreement Rate (KAR) in **Section 3.2.8.c, Equation (3.64), page 35**.

### Mathematical Recurrence & Galois Configuration
A Pseudo-Random Binary Sequence (PRBS) is generated using an $m$-stage Linear Feedback Shift Register (LFSR) defined by a characteristic polynomial:

```math
f(x) = c_m x^m + c_{m-1} x^{m-1} + \dots + c_1 x + c_0 \qquad (3.24)
```

where $`c_i \in \{0, 1\}`$, $`c_m = 1`$, and $`c_0 = 1`$.

`PA.pdf` Equation (3.25) defines the **scalar output recurrence relation**:

```math
S_{i+m} = \left(\sum_{j=0}^{m-1} C_j S_{i+j}\right) \bmod 2 \qquad (3.25)
```

- **Output Recurrence vs. Galois State Update**:
  - **Equation 3.25** describes the scalar recurrence governing the emitted output bitstream ($S_{i+2} = S_i \oplus S_{i+1}$ for $m=2$, and $S_{i+4} = S_i \oplus S_{i+1}$ for $m=4$). This recurrence is mathematically satisfied by output bit sequences generated by Galois LFSRs as well as Fibonacci LFSRs.
  - While classical Fibonacci LFSRs store past output bits directly in a delay chain, the **Galois LFSR** implemented here updates the internal vector register state in-place at each clock cycle using bitwise shifts and internal conditional XOR feedback taps:

```math
S_{k+1} = \left((S_k \ll 1) \wedge (2^m - 1)\right) \oplus \left(c \cdot \text{MSB}(S_k)\right)
```

- **Bitwise Operators in Recurrence**:
  - $`\ll 1`$: Bitwise left-shift by 1 bit.
  - $`\wedge`$: Bitwise AND with mask $`(2^m - 1)`$ to constrain state within register degree $`m`$.
  - $`\oplus`$: Bitwise XOR (modulo-2 addition).
  - $`\text{MSB}(S_k)`$: Most significant bit emitted at step $`k`$ (`(state >> (m - 1)) & 1`), which gates the feedback polynomial mask $`c`$.
- **Register Seeds vs. Initial Output Bits**: The quantization codeword initializes the internal Galois register state vector. Due to internal XOR feedback taps during left shifts, the first $m$ emitted bits are a linear isomorphism of the initial seed, not necessarily identical bit-by-bit to the seed string for all states (e.g. $m=2$ seed `'10'` emits `'11'`, seed `'11'` emits `'10'`, and $m=4$ codeword `'1010'` emits `'1011'`). Regardless, the resulting output sequence strictly satisfies Equation (3.25) at all steps $i \ge 0$.
- **Per-Sample Deterministic Resets & Boundary Behavior**: Each sample's quantization encoding is fed as an exact seed into the LFSR. The LFSR state is reset to that sample's seed, stepped exactly $`2^m - 1`$ times to emit $`2^m - 1`$ bits, and the expanded bits are concatenated in the original temporal sample sequence. The two encoding paths are processed completely independently across Alice, Bob, Eve1-Alice, and Eve1-Bob. **Recurrence under Equation (3.25) holds strictly within each uninterrupted sample block; it is not guaranteed across concatenated sample boundaries (some transitions may satisfy it coincidentally, but it does not hold in general)** because the register is re-initialized deterministically at each new sample.

### Primitive Polynomials & Register Sizes
The register degree $m$ and per-sample resets are explicit implementation choices matching quantization codeword lengths:
1. **2-bit Path ($m=2$)**:
   - Primitive polynomial: $`f(x) = x^2 + x + 1`$
   - Galois feedback mask: `0b11` (integer 3)
   - Requested output length: exactly **8 bits per sample** (8 LFSR clocks executed per sample; 3,928 bits per channel for 491 samples).
   - Maximal period: $`L = 2^2 - 1 = 3`$ for any non-zero seed (`01`, `11`).
2. **4-bit Path ($m=4$)**:
   - Primitive polynomial: $`f(x) = x^4 + x + 1`$
   - Galois feedback mask: `0b0011` (integer 3)
   - Requested output length: exactly **8 bits per sample** (8 LFSR clocks executed per sample; 3,928 bits per channel for 491 samples).
   - Maximal period: $`L = 2^4 - 1 = 15`$ for any non-zero seed (`1010`, `1011`, `1001`).

### Zero-Seed Handling (Deliberate Exception to `PA.pdf`)
In `PA.pdf` Section 3.2.4, an LFSR is assumed to operate from a non-zero initial seed because the all-zero state produces no feedback (`0 ^ 0 = 0`). In this research pipeline:
- **Zero-seed `"00"` is strictly preserved** and is **NEVER** remapped to `"10"` or any other state.
- Samples are **never discarded**, reseeded, or injected with artificial randomness.
- Standard Galois XOR recurrence runs unmodified: state 0 locks up at state 0, producing exactly `"00000000"` (8 zeros).
- Each sample records `is_zero_state = True` and `actual_period = 1`.
- The requested output length (8 bits) is rigorously distinguished from the actual period (1). Maximal-period guarantees apply strictly to non-zero seeds with primitive polynomials.

### Pre- vs. Post-PRBS Key Agreement Rate (KAR) ($N=491$, `data_kind=dummy`, 8 bits/sample)

| Channel Pair | Pre-PRBS 2-bit KAR | Post-PRBS 2-bit KAR | Δ 2-bit KAR | Pre-PRBS 4-bit KAR | Post-PRBS 4-bit KAR | Δ 4-bit KAR |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `Alice–Bob` | `87.8819%` | `83.4267%` (3277/3928) | `-4.4552 pp` | `93.9409%` | `91.0132%` (3575/3928) | `-2.9277 pp` |
| `Alice–Eve1-Alice` | `49.7963%` | `52.8513%` (2076/3928) | `+3.0550 pp` | `74.8982%` | `69.7811%` (2741/3928) | `-5.1171 pp` |
| `Bob–Eve1-Bob` | `62.7291%` | `62.1181%` (2440/3928) | `-0.6110 pp` | `81.3646%` | `76.6293%` (3010/3928) | `-4.7352 pp` |

#### Zero-Seed Distribution per Channel ($N=491$ samples)
- **2-bit Gray Path**:
  - `Alice`: 152 zero seeds (30.96%)
  - `Bob`: 155 zero seeds (31.57%)
  - `Eve1-Alice`: 170 zero seeds (34.62%)
  - `Eve1-Bob`: 161 zero seeds (32.79%)
- **4-bit Path**:
  - `Alice`: 0 zero seeds (0.00%)
  - `Bob`: 0 zero seeds (0.00%)
  - `Eve1-Alice`: 0 zero seeds (0.00%)
  - `Eve1-Bob`: 0 zero seeds (0.00%)

---

## BCH Information Reconciliation Stage (PA.pdf Section 3.2.5)

Governed by `PA.pdf` **Section 3.2.5, Equations (3.27)–(3.36), pages 29–30**:

### 1. Codeword-Based Helper Data Mechanism (Equations 3.32–3.36)
Unlike syndrome-only reconciliation, codeword-based reconciliation operates by embedding an independent random codeword into public helper data:
1. **Source $A$ (Alice)** partitions unpadded source stream $A$ into blocks of length $n$ (zero-padding final block if length is not a multiple of $n$).
2. For each block, Alice generates an independent random message $u \in \{0, 1\}^k$ and encodes it into a valid BCH codeword $C = \text{BCH.encode}(u)$ of length $n$.
3. Alice calculates and publishes helper data $H = A \oplus C$ (`PA.pdf` Eq 3.32).
4. **Receiver $B$ (Bob)** computes $C' = H \oplus B = (A \oplus C) \oplus B = C \oplus (A \oplus B)$ (`PA.pdf` Eq 3.33). Because $A \oplus B$ represents channel bit errors, $C'$ is codeword $C$ corrupted by channel errors.
5. Bob decodes $C'$ using the BCH decoder (`galois.BCH.decode`) to obtain candidate codeword $\hat{C}$ and corrected error count $e$.
6. Bob reconstructs Alice's bitstream via $\hat{A} = H \oplus \hat{C}$ (`PA.pdf` Eq 3.36).
7. Receiver decoding strictly accesses only Bob's own bits $B$, public helper data $H$, and public code parameters $(n, k, t)$. No source bits or random messages $u$ are ever exposed to the receiver.
8. Zero-padding bits are stripped post-reconstruction; payload metrics exclude padding and use Bob’s retained blocks.

### Shared BCH configuration and retained-block results

The standard reconciliation command is:

```bash
python -m rssi_skg -i "data/raw/dummy/Data 1.xlsx" --reconcile
```

All four paths use BCH(2047, 166, 348), designed distance 697, interleaving off. Bob retains blocks with a nonnegative decoder correction count. Both Eve comparisons use exactly those indices, including a receiver's fallback bits when its own decoding fails. Pre/post KAR and exact recovery use retained payload bits after padding removal. A detected failure at Bob discards the block for all pairs. A silent miscorrection remains in the evaluation. With no retained bits, KAR is undefined and exact recovery is false. Block outcomes and helper overhead still cover all attempted blocks.

| Path | Retained / attempted blocks | Retained / original bits | Alice–Bob KAR | Alice–Eve1-Alice KAR | Bob–Eve1-Bob KAR |
|---|---:|---:|---:|---:|---:|
| quant_2bit | 1/1 | 982/982 | 100% | 49.80% | 62.73% |
| quant_4bit | 1/1 | 1964/1964 | 100% | 74.90% | 81.36% |
| prbs_2bit | 2/2 | 3928/3928 | 100% | 52.85% | 62.12% |
| prbs_4bit | 2/2 | 3928/3928 | 100% | 69.78% | 76.63% |

#### BCH results by path and pair

| Path | Pair | Pre-BCH KAR | Post-BCH KAR | Δ (pp) | Blocks (success / detected failure / miscorrection) | Block success | Exact retained payload |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quant_2bit | Alice–Bob | 87.88% | 100.00% | +12.12 | 1 / 0 / 0 | 100.00% | True |
| quant_2bit | Alice–Eve1-Alice | 49.80% | 49.80% | +0.00 | 0 / 1 / 0 | 0.00% | False |
| quant_2bit | Bob–Eve1-Bob | 62.73% | 62.73% | +0.00 | 0 / 1 / 0 | 0.00% | False |
| quant_4bit | Alice–Bob | 93.94% | 100.00% | +6.06 | 1 / 0 / 0 | 100.00% | True |
| quant_4bit | Alice–Eve1-Alice | 74.90% | 74.90% | +0.00 | 0 / 1 / 0 | 0.00% | False |
| quant_4bit | Bob–Eve1-Bob | 81.36% | 81.36% | +0.00 | 0 / 1 / 0 | 0.00% | False |
| prbs_2bit | Alice–Bob | 83.43% | 100.00% | +16.57 | 2 / 0 / 0 | 100.00% | True |
| prbs_2bit | Alice–Eve1-Alice | 52.85% | 52.85% | +0.00 | 0 / 2 / 0 | 0.00% | False |
| prbs_2bit | Bob–Eve1-Bob | 62.12% | 62.12% | +0.00 | 0 / 2 / 0 | 0.00% | False |
| prbs_4bit | Alice–Bob | 91.01% | 100.00% | +8.99 | 2 / 0 / 0 | 100.00% | True |
| prbs_4bit | Alice–Eve1-Alice | 69.78% | 69.78% | +0.00 | 0 / 2 / 0 | 0.00% | False |
| prbs_4bit | Bob–Eve1-Bob | 76.63% | 76.63% | +0.00 | 0 / 2 / 0 | 0.00% | False |

These results are for `data/raw/dummy/Data 1.xlsx`. The ordinary decoder metrics do not establish secrecy. The historical public-helper findings in the handoff concern earlier parameter sets.

Privacy amplification hashes each retained segment at its actual length, using a maximum of 131 bits. The `Data 1.xlsx` workbook yields 8, 15, 30 and 30 digests on the four paths, with final segments of 65, 130, 129 and 129 bits respectively. Both Eve streams have zero exact matches on this workbook.

## Privacy Amplification Stage (PA.pdf Section 3.2.6, Equations 3.37–3.53)

Governed by `PA.pdf` **Section 3.2.6, Equations (3.37)–(3.53), pages 30–33** and **FIPS PUB 180-4**:

Privacy Amplification maps consecutive, non-overlapping segments of up to 131 bits of the unpadded reconciled bitstream to 256-bit digests via the cryptographic hash function SHA-256. While SHA-256 expands residual bit errors under ordinary decoding across the key space via cryptographic diffusion (the avalanche effect), it does not increase physical min-entropy or prevent an algebraic attacker from computing the identical key if the source bitstream is solved from public helper data.

### 1. 131-Bit Consecutive Non-Overlapping Segmentation
Unpadded reconciled bitstreams from BCH reconciliation are divided into consecutive, non-overlapping segments of $L_{\text{chunk}} \le 131$ bits, preserving temporal order:
```math
S_c = M[131c : 131(c + 1)], \qquad c \in \{0, \dots, M_{\text{chunks}} - 1\}
```
- **Dynamic Chunk Count Derivation**: $M_{\text{chunks}} = \lceil L_{\text{total}} / 131 \rceil$.
- **Short final segment**: Hash its actual bits with the bit-level SHA-256 routine.
- **Four Supported Paths and Derived Key Counts**:
  - `quant_2bit`: 982 bits $\to$ **8 keys** of 256 bits each (7 segments of 131 bits + 1 final segment of 65 bits).
  - `quant_4bit`: 1,964 bits $\to$ **15 keys** of 256 bits each (14 segments of 131 bits + 1 final segment of 130 bits).
  - `prbs_2bit`: 3,928 bits $\to$ **30 keys** of 256 bits each (29 segments of 131 bits + 1 final segment of 129 bits).
  - `prbs_4bit`: 3,928 bits $\to$ **30 keys** of 256 bits each (29 segments of 131 bits + 1 final segment of 129 bits).

### 2. Bit-Level SHA-256 Padding per Segment (Equations 3.37–3.39)
Unlike conventional byte-oriented hash interfaces, the mathematical specification operates directly at the bit level on arbitrary bit lengths. Each segment is independently padded at its actual length. The following example uses a full segment ($L = 131$):

```math
S'_c = S_c \parallel 1 \parallel 0^p \parallel [131]_{64}
```
where $p$ is the smallest non-negative integer satisfying:
```math
131 + 1 + p \equiv 448 \pmod{512} \implies p = (448 - 1 - 131) \bmod 512 = 316 \text{ bits}
```
and $[131]_{64}$ is the 64-bit big-endian representation of integer 131. The total padded length $|S'_c| = 131 + 1 + 316 + 64 = 512$ bits (exactly 1 block of 512 bits).

### 3. Message Scheduling & 64-Round Compression (Equations 3.40–3.53)
Each 512-bit block $M^{(i)}$ is partitioned into 16 32-bit words $W_0 \dots W_{15}$. Words $W_{16} \dots W_{63}$ are expanded via:
```math
W_t = \sigma_1(W_{t-2}) + W_{t-7} + \sigma_0(W_{t-15}) + W_{t-16} \pmod{2^{32}}
```
where $\sigma_0(x) = \text{ROTR}^7(x) \oplus \text{ROTR}^{18}(x) \oplus \text{SHR}^3(x)$ and $\sigma_1(x) = \text{ROTR}^{17}(x) \oplus \text{ROTR}^{19}(x) \oplus \text{SHR}^{10}(x)$.

The 64-round compression updates eight 32-bit state registers $(a, b, c, d, e, f, g, h)$ from the initial hash values $H^{(0)}$ using the non-linear functions $\text{Ch}(e, f, g)$, $\text{Maj}(a, b, c)$, and the rotation sums $\Sigma_0(a)$ and $\Sigma_1(e)$. Each segment independently yields one 256-bit secret key digest:
```math
K_c = H_0 \parallel H_1 \parallel \dots \parallel H_7 \in \{0, 1\}^{256}
```

### 4. Per-Chunk Key Agreement Rate (KAR) & Summary Aggregation per Equation (3.64)
Evaluated strictly per `PA.pdf` Section 3.2.8.c, Equation (3.64) for each chunk $c$:
```math
\text{KAR}_c = \left(1 - \frac{N_{\text{mismatch}, c}}{256}\right) \times 100\% = \frac{256 - N_{\text{mismatch}, c}}{256} \times 100\%
```
where $N_{\text{mismatch}, c} = \sum_{j=0}^{255} (K_{\text{source}, c}[j] \ne K_{\text{receiver}, c}[j])$. Exact key match for a chunk requires bitwise equality across all 256 bits: `exact_key_match_c = (K_source_c == K_receiver_c)`.

Aggregated summary metrics report the mean post-PA KAR across all chunks, total matching chunk count, and overall exact match status.

### 5. Four-Path Segmented Privacy Amplification Results (Dummy Dataset, N = 491) (131-bit segments, BCH(2047, 166, 348))
- **Supported Paths**: `quant_2bit` (8 keys), `quant_4bit` (15 keys), `prbs_2bit` (30 keys), `prbs_4bit` (30 keys).
- **All 4 Channels Independently Processed with Channel Isolation**: Alice, Bob, Eve1-Alice, Eve1-Bob.
- **Bidirectional Transmission Observation Model**:
  1. `Alice–Bob`: Legitimate communication pair (Alice reference vs Bob receiver, using Alice helper data).
  2. `Alice–Eve1-Alice`: Passive eavesdropper overhearing Alice (Alice reference vs Eve1-Alice receiver, using Alice helper data).
  3. `Bob–Eve1-Bob`: Passive eavesdropper overhearing Bob (Bob reference vs Eve1-Bob receiver, using Bob helper data).

| Path | Evaluation Pair | Reference / Source | Receiver | Chunks | Pre-PA KAR | Post-PA Mean KAR | Δ (pp) | Exact Matches | Match Rate | All Match |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quant_2bit | Alice–Bob | Alice | Bob | 8 | 100.00% | 100.00% | +0.00 | 8 / 8 | 100.00% | TRUE |
| quant_2bit | Alice–Eve1-Alice | Alice | Eve1-Alice | 8 | 49.80% | 51.03% | +1.23 | 0 / 8 | 0.00% | FALSE |
| quant_2bit | Bob–Eve1-Bob | Bob | Eve1-Bob | 8 | 62.73% | 49.32% | -13.41 | 0 / 8 | 0.00% | FALSE |
| quant_4bit | Alice–Bob | Alice | Bob | 15 | 100.00% | 100.00% | +0.00 | 15 / 15 | 100.00% | TRUE |
| quant_4bit | Alice–Eve1-Alice | Alice | Eve1-Alice | 15 | 74.90% | 50.03% | -24.87 | 0 / 15 | 0.00% | FALSE |
| quant_4bit | Bob–Eve1-Bob | Bob | Eve1-Bob | 15 | 81.36% | 49.69% | -31.68 | 0 / 15 | 0.00% | FALSE |
| prbs_2bit | Alice–Bob | Alice | Bob | 30 | 100.00% | 100.00% | +0.00 | 30 / 30 | 100.00% | TRUE |
| prbs_2bit | Alice–Eve1-Alice | Alice | Eve1-Alice | 30 | 52.85% | 50.64% | -2.21 | 0 / 30 | 0.00% | FALSE |
| prbs_2bit | Bob–Eve1-Bob | Bob | Eve1-Bob | 30 | 62.12% | 50.44% | -11.68 | 0 / 30 | 0.00% | FALSE |
| prbs_4bit | Alice–Bob | Alice | Bob | 30 | 100.00% | 100.00% | +0.00 | 30 / 30 | 100.00% | TRUE |
| prbs_4bit | Alice–Eve1-Alice | Alice | Eve1-Alice | 30 | 69.78% | 50.38% | -19.40 | 0 / 30 | 0.00% | FALSE |
| prbs_4bit | Bob–Eve1-Bob | Bob | Eve1-Bob | 30 | 76.63% | 51.58% | -25.05 | 0 / 30 | 0.00% | FALSE |

---

## Statistical Randomness Testing Stage (NIST SP 800-22 Rev. 1a)

Tiga pengujian awal mengacu pada `PA.pdf` §3.2.8.d, persamaan (3.65)–(3.73), hlm. 35–37. Empat hasil tambahan mengacu langsung pada NIST SP 800-22 Rev. 1a §2.2, §2.13, dan §2.4.

Each generated 256-bit secret key is evaluated independently across all physical channels (`Alice`, `Bob`, `Eve1-Alice`, `Eve1-Bob`) and all four paths (`quant_2bit`, `quant_4bit`, `prbs_2bit`, `prbs_4bit`). Across the 491-sample `Data 1.xlsx` dataset, this evaluates all **332 generated keys** (83 keys per channel) without silent concatenation or deduplication.

### 1. Test Suite Specifications

#### 1. Frequency (Monobit) Test (Equations 3.65–3.66, NIST Sec 2.1)
Tests the proportion of zeros and ones for equal likelihood:

$$
S_n = \sum_{i=1}^n (2\varepsilon_i - 1), \qquad s_{\text{obs}} = \frac{|S_n|}{\sqrt{n}}, \qquad P\text{-value} = \text{erfc}\left(\frac{s_{\text{obs}}}{\sqrt{2}}\right)
$$

#### 2. Runs Test (Equations 3.67–3.69, NIST Sec 2.3)
Tests whether oscillations between zeros and ones are too fast or too slow:

$$
\pi = \frac{1}{n}\sum_{i=1}^n \varepsilon_i, \qquad \tau = \frac{2}{\sqrt{n}}
$$

- **Prerequisite Check**: If $|\pi - 0.5| \ge \tau$, the sequence is unbalanced; test is marked not applicable, $P\text{-value} = 0.0$, and the explicit reason is recorded.
- **If Satisfied**:

$$
V_n(\text{obs}) = 1 + \sum_{k=1}^{n-1} (\varepsilon_k \ne \varepsilon_{k+1}), \qquad P\text{-value} = \text{erfc}\left(\frac{|V_n(\text{obs}) - 2n\pi(1-\pi)|}{2\sqrt{2n}\pi(1-\pi)}\right)
$$

#### 3. Approximate Entropy (ApEn) Test (Equations 3.70–3.73, NIST Sec 2.12)
Tests the frequency of all overlapping patterns of length $m$ and $m+1$ with circular block wrapping:

$$
C_i^{(k)} = \frac{N_i^{(k)}}{n}, \qquad \phi(k) = \sum_{i=0}^{2^k - 1} C_i^{(k)} \ln C_i^{(k)} \qquad (\text{with convention } 0 \ln 0 = 0)
$$

where $N_i^{(k)}$ is the occurrence count of pattern $i$ among the $n$ circular overlapping $k$-bit blocks.

$$
\text{ApEn}(m) = \phi(m) - \phi(m+1), \qquad \chi^2 = \max(0.0, 2n[\ln 2 - \text{ApEn}(m)])
$$

$$
P\text{-value} = Q\left(2^{m-1}, \frac{\chi^2}{2}\right) = \text{gammaincc}\left(2^{m-1}, \frac{\chi^2}{2}\right)
$$

Constraint recommendation per NIST Sec 2.12.7: $m < \lfloor \log_2 n \rfloor - 5$. For 256-bit keys ($n=256$), $\lfloor \log_2 256 \rfloor - 5 = 3$, so default $m=2$ satisfies $m < 3$.

#### 4. *Block Frequency* (§2.2 dan §3.2)

Bagi $n$ bit menjadi $N=\lfloor n/M\rfloor$ blok utuh yang saling lepas. Abaikan sisa $n-NM$ bit di akhir. Untuk proporsi bit satu $\pi_j$ dalam blok ke-$j$, hitung

$$
\chi^2=4M\sum_{j=1}^{N}(\pi_j-1/2)^2,
\qquad p=Q(N/2,\chi^2/2).
$$

$Q$ adalah fungsi gamma tak lengkap atas yang diregularisasi. Proyek memilih $M=32$ sehingga kunci 256 bit menghasilkan delapan blok tanpa sisa. Pilihan ini memenuhi §2.2.7 ($n\ge100$, $M\ge20$, $M>0{,}01n$, $N<100$). Parameter Python adalah `NISTConfig(block_frequency_m=32)`. Opsi CLI `--nist-m` mengatur $m$ untuk *Approximate Entropy*.

#### 5–6. *Cumulative Sums*, arah maju dan balik (§2.13 dan §3.13)

Petakan bit ke $X_i=2\varepsilon_i-1$. Untuk arah maju, gunakan $S_j=\sum_{i=1}^jX_i$. Untuk arah balik, gunakan $S_j=\sum_{i=n-j+1}^{n}X_i$. Untuk setiap arah, ambil $z=\max_{1\le j\le n}|S_j|$ dan $a=z/\sqrt n$. Statistik yang diekspor adalah $z$ dalam satuan langkah. Rekomendasi panjang masukan adalah $n\ge100$ bit.

Dengan $D(u,v)=\Phi(va)-\Phi(ua)$ dan $\Phi$ fungsi distribusi kumulatif normal standar, hitung satu nilai $p$ per arah menggunakan §2.13.4:

$$
p=1-\sum_{k=L_1}^{U}D(4k-1,4k+1)
    +\sum_{k=L_2}^{U}D(4k+1,4k+3).
$$

Batas bilangan bulatnya adalah $U=\lfloor(n/z-1)/4\rfloor$, $L_1=-U$, dan $L_2=\lceil(-n/z-3)/4\rceil$. Kedua arah memakai seluruh kunci.

#### 7. *Longest Run of Ones in a Block* (§2.4 dan §3.4)

Di setiap blok utuh, ukur panjang maksimum deretan bit satu yang berurutan. Penghitungan deretan dimulai kembali pada awal setiap blok. Untuk $n=256$, aturan §2.4.2 memberi $M=8$, sehingga terdapat 32 blok. Setiap blok menyumbang tepat satu observasi ke salah satu kategori berikut.

| Panjang deretan maksimum | $\le 1$ | $2$ | $3$ | $\ge 4$ |
|---|---:|---:|---:|---:|
| Probabilitas $\pi_j$ untuk $M=8$ | $55/256$ | $94/256$ | $59/256$ | $48/256$ |

Jika $v_j$ adalah jumlah observasi pada kategori $j$, $N$ adalah jumlah blok utuh, dan $K$ adalah jumlah kategori dikurangi satu, hitung

$$
\chi^2=\sum_{j=0}^{K}\frac{(v_j-N\pi_j)^2}{N\pi_j},
\qquad p=Q(K/2,\chi^2/2).
$$

Untuk masukan dengan panjang lain, §2.4.2 menetapkan $M=8$ pada $128\le n<6272$, $M=128$ pada $6272\le n<750000$, dan $M=10000$ pada $n\ge750000$. Modul menggunakan kategori dan probabilitas sesuai ukuran blok. Masukan di bawah 128 bit diberi status `applicable=False`.

**Rujukan primer.** Rukhin dkk. (2010), *A Statistical Test Suite for Random and Pseudorandom Number Generators for Cryptographic Applications*, NIST SP 800-22 Rev. 1a. Bab 2 memuat prosedur dan contoh, Bab 3 memuat dasar statistik. [PDF resmi NIST](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-22r1a.pdf)

### 2. Verifikasi dan aturan penerimaan

| Contoh NIST | Masukan | Statistik | Nilai $p$ (6 desimal) |
|---|---|---:|---:|
| §2.2.8, *Block Frequency* | 100 bit, $M=10$ | $\chi^2=7{,}2$ | 0,706438 |
| §2.13.8, *Cumulative Sums Forward* | 100 bit | $z=16$ | 0,219194 |
| §2.13.8, *Cumulative Sums Reverse* | 100 bit | $z=19$ | 0,114866 |
| §2.4.8, *Longest Run* | 128 bit, $M=8$, frekuensi $(4,9,3,0)$ | $\chi^2=4{,}882457$ | 0,180609 |

Untuk mereproduksi contoh pedagogis §2.2.8, panggil `block_frequency_test(bits, m=10, enforce_recommendations=False)`. Pada evaluasi kunci, pemeriksaan rekomendasi selalu aktif. Pada §2.4.8, probabilitas eksak $M=8$ menghasilkan $p=0{,}180609$. Keempat hasil juga diverifikasi terhadap Lampiran B, contoh 4 dan 5. Untuk masing-masing deret satu juta bit dari ekspansi biner $\sqrt{2}$ dan $\sqrt{3}$, semua nilai $p$ cocok hingga enam angka desimal dengan parameter contoh ($M=128$ untuk *Block Frequency*).

Aturan penerimaan proyek mensyaratkan ketujuh hasil berstatus `applicable=True` dan masing-masing memenuhi $p\ge\alpha$, dengan nilai bawaan $\alpha=0{,}01$. Keputusan dihitung dari nilai $p$ sebelum pembulatan. Enam jenis uji menghasilkan tujuh nilai $p$ karena *Cumulative Sums* memiliki dua arah.

Untuk menerapkan ZIP pembaruan, ekstrak isinya ke direktori proyek yang berisi `pyproject.toml`. Di lingkungan Python proyek, jalankan perintah berikut untuk menghasilkan CSV dan JSON baru dari data contoh.

```shell
python -m rssi_skg -i "data/raw/dummy/Data 1.xlsx" --nist
```

CSV dan JSON memuat hasil per kunci dengan nama `block_frequency`, `cusum_forward`, `cusum_reverse`, dan `longest_run_of_ones`. Untuk statistik dan nilai $p$ berpresisi penuh, gunakan `summary[].tests` dalam JSON. Tampilan terminal merangkum jumlah kunci yang diterima. Perintah gabungan `--nist --kgr` pada panduan CLI juga menulis ketujuh nilai $p$ dan keputusan per uji ke lembar `NIST Randomness`. Kolom T–AI, di sebelah kanan `Overall Accepted` (S), memuat statistik, nilai $p$, status, dan alasan untuk keempat hasil tambahan. Status `N/A` berarti syarat uji tidak terpenuhi. Status `NOT RUN` menandai hasil yang belum tersedia pada rekaman lama.

### 3. Hasil evaluasi per kunci pada data sintetis

Tabel berikut dihitung ulang dari 332 kunci SHA-256 dalam `outputs/dummy_rssi_pa_keys.csv` arsip penelitian. Seluruh hasil dapat dihitung untuk semua kunci. Kolom uji menunjukkan jumlah kunci yang lulus pada $\alpha=0{,}01$. Kolom “Lulus semua” menghitung observasi per kanal. Jika Alice dan Bob menghasilkan kunci identik, tabel tetap mencatat satu observasi untuk setiap kanal.

| Jalur | Kanal | Jumlah kunci | Monobit | Runs | ApEn | Block Freq. | Cusum maju | Cusum balik | Longest Run | Lulus semua |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| quant_2bit | Alice | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_2bit | Bob | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_2bit | Eve1-Alice | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_2bit | Eve1-Bob | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_4bit | Alice | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| quant_4bit | Bob | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| quant_4bit | Eve1-Alice | 15 | 14 | 15 | 15 | 14 | 14 | 14 | 15 | 13 |
| quant_4bit | Eve1-Bob | 15 | 15 | 15 | 15 | 14 | 15 | 15 | 15 | 14 |
| prbs_2bit | Alice | 30 | 28 | 30 | 30 | 30 | 27 | 28 | 30 | 27 |
| prbs_2bit | Bob | 30 | 28 | 30 | 30 | 30 | 27 | 28 | 30 | 27 |
| prbs_2bit | Eve1-Alice | 30 | 29 | 30 | 30 | 30 | 29 | 30 | 29 | 28 |
| prbs_2bit | Eve1-Bob | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Alice | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Bob | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Eve1-Alice | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Eve1-Bob | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| **Total** | | **332** | **326** | **332** | **332** | **330** | **324** | **327** | **331** | **321** |

*(Note on Superseded Exploratory Runs: Earlier single-digest runs tested only a single 256-bit hash of the entire bitstream. The current authoritative architecture segments bitstreams into 131-bit chunks and evaluates every resulting 256-bit key independently).*

---

## Key Generation Rate (KGR) Measurement Stage

Governed by `PA.pdf` **Section 3.2.8.b, Equation (3.63), page 34–35**:

```math
\text{KGR} = \frac{N_{\text{bit}}}{T} \qquad (\text{bps}) \qquad (3.63)
```

### 1. Bit Accounting & Secrecy Principles
- **Sole Source Reference (Alice Accounting)**: Only Alice's generated keys are counted in $N_{\text{raw}}$ and $N_{\text{bit}}$. Bob is the legitimate receiver reconciling to Alice; matching keys produced by Bob are **never double-counted** to artificially inflate throughput. Eavesdropper keys are never included in KGR.
- **Raw vs. Accepted Bits**:
  - Raw Generated Bits: $N_{\text{raw}} = 256 \times M_{\text{Alice chunks}}$.
  - Accepted Bits: $N_{\text{bit}} = 256 \times M_{\text{Alice chunks accepted}}$ (where a chunk key passes all seven per-key NIST outcomes). If all keys on a path fail NIST, $N_{\text{bit}} = 0$ and Accepted KGR is $0.0\text{ bps}$.
- **Key Agreement Reported Separately**: Alice–Bob key agreement is tracked separately (`exact_matches` and `kar_percent`). Statistical acceptance under NIST alone does not establish key agreement or cryptographic secrecy.

### 2. Timing Boundary & Cache Warm-Up
- **Measurement Span**: Timed using Python's monotonic high-resolution timer (`time.perf_counter()`).
- **Included Scope**: Legitimate Alice and Bob pipeline processing from scalar MSHKF filtering through BCH reconciliation and 131-bit chunked SHA-256 privacy amplification (PRBS expansion is executed and timed on `prbs_2bit` and `prbs_4bit` only).
- **Excluded Scope**: Dataset loading, Eve channel execution, plotting, file exports, and post-hoc NIST testing are strictly excluded from timer $T$.
- The timing run warms the configured BCH decoder before starting the timer.

### 3. Four-Path KGR Results on Dummy Dataset ($N=491$)

Historical timing benchmark from the original three-test profile. Regenerate KGR with `--kgr` to measure throughput using the seven-outcome acceptance rule. Durations vary by host and run.

| Path | Total chunks | Accepted chunks (Alice) | Raw bits | Accepted bits | Duration (ms) | Raw KGR (bps) | Accepted KGR (bps) | Alice–Bob matches | Alice–Bob KAR |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quant_2bit | 8 | 8 | 2048 | 2048 | 35.492 | 57702.49 | 57702.49 | 8 / 8 | 100.00% |
| quant_4bit | 15 | 15 | 3840 | 3840 | 40.988 | 93686.41 | 93686.41 | 15 / 15 | 100.00% |
| prbs_2bit | 30 | 28 | 7680 | 7168 | 112.242 | 68423.58 | 63862.01 | 30 / 30 | 100.00% |
| prbs_4bit | 30 | 30 | 7680 | 7680 | 99.281 | 77355.96 | 77355.96 | 30 / 30 | 100.00% |

*(Note: Timing reflects software processing on the host CPU with pre-warmed JIT caches. It does not measure physical over-the-air communication latency or empirical channel probing rate).*

---

<a id="petunjuk-penyiapan-lingkungan--eksekusi"></a>
## Environment Setup & Execution Instructions

Execution commands from the repository root on Windows PowerShell using the direct Python binary `.\.venv\Scripts\python.exe`:

### 1. Local Virtual Environment Initialization (.venv)
```powershell
# Create local virtual environment
python -m venv .venv

# (Optional) Activate virtual environment in PowerShell
.\.venv\Scripts\Activate.ps1

# Install project and all development dependencies in editable mode
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

### 2. Running Unit Tests
Jalankan pengujian dari direktori proyek. Pengujian tata letak keluaran CLI tersedia di `tests/test_cli_outputs.py`.

```powershell
# Run all unit tests
.\.venv\Scripts\python.exe -m pytest -v
```

### 3. Menjalankan CLI per tahap

Buka PowerShell di direktori proyek yang berisi `pyproject.toml`. Tentukan Python dan data masukan sekali untuk sesi terminal tersebut.

```powershell
$pythonRssi = ".\.venv\Scripts\python.exe"
$dataRssi = "data/raw/dummy/Data 1.xlsx"
```

Setiap baris di bawah adalah satu perintah mandiri. CLI membuat folder saat menulis hasil. Nama bawaan menggunakan nama berkas masukan dengan spasi diganti garis bawah. Untuk `Data 1.xlsx`, awal nama berkas adalah `Data_1_`.

| Tahap | Perintah PowerShell | Folder hasil |
|---|---|---|
| Korelasi Pearson pada RSSI mentah | `& $pythonRssi -m rssi_skg -i $dataRssi` | `outputs/correlation/` |
| Filter MSHKF | `& $pythonRssi -m rssi_skg -i $dataRssi --filter` | `outputs/filter/` |
| Kuantisasi Modified ADQ | `& $pythonRssi -m rssi_skg -i $dataRssi --quantize` | `outputs/quantization/` |
| Ekspansi PRBS | `& $pythonRssi -m rssi_skg -i $dataRssi --prbs` | `outputs/prbs/` |
| Rekonsiliasi BCH | `& $pythonRssi -m rssi_skg -i $dataRssi --reconcile` | `outputs/bch/` |
| *Privacy amplification* SHA-256 | `& $pythonRssi -m rssi_skg -i $dataRssi --pa` | `outputs/privacy_amplification/` |
| Tujuh hasil NIST per kunci | `& $pythonRssi -m rssi_skg -i $dataRssi --nist` | `outputs/evaluation/` |
| *Key Generation Rate* dan workbook evaluasi | `& $pythonRssi -m rssi_skg -i $dataRssi --kgr` | `outputs/evaluation/` |

Tahap prasyarat tetap dihitung. Sebagai contoh, `--quantize` menjalankan filter terlebih dahulu dan menyimpan hasil kuantisasi. Gunakan `--filter --quantize` untuk menyimpan kedua kelompok hasil. Parameter numerik tetap dapat diberikan, misalnya `--quantize --quantize-window 50 --quantize-alpha 0.5`.

#### Menyimpan hasil beberapa tahap dalam satu eksekusi

Untuk menghasilkan CSV/JSON NIST, CSV/JSON KGR, serta workbook yang memuat lembar `NIST Randomness`, jalankan:

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --nist --kgr
```

Buka `outputs/evaluation/Data_1_evaluation.xlsx` untuk melihat ketujuh hasil per kunci. Untuk menyimpan juga hasil filter hingga *privacy amplification*, sebutkan seluruh tahap:

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --filter --quantize --prbs --reconcile --pa --nist --kgr
```

Perintah tersebut menyimpan tabel korelasi sebelum–sesudah filter di `outputs/filter/`. Untuk laporan khusus korelasi mentah di `outputs/correlation/`, jalankan baris pertama pada tabel.

#### Memilih berkas tertentu dan memakai nama lama

Jika Anda memberikan opsi ekspor, CLI menulis berkas yang dipilih. Nama berkas eksplisit dipertahankan. Tujuan lama berbentuk `outputs/nama_berkas` otomatis masuk ke subfolder pemiliknya. Contoh:

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --nist --kgr `
  --nist-metrics-output "outputs/dummy_rssi_nist_metrics.csv" `
  --nist-config-output "outputs/dummy_rssi_nist_config.json" `
  --kgr-metrics-output "outputs/dummy_rssi_kgr_metrics.csv" `
  --kgr-config-output "outputs/dummy_rssi_kgr_config.json" `
  --evaluation-xlsx-output "outputs/dummy_rssi_evaluation.xlsx"
```

Kelima berkas tersimpan di `outputs/evaluation/`. Perintah lama yang mengarahkan hasil evaluasi langsung ke `outputs/nist/` atau `outputs/kgr/` juga memakai folder gabungan dan mempertahankan nama berkas. Gunakan nama berbeda untuk setiap berkas dalam folder yang sama. Lokasi khusus seperti `laporan/evaluasi.xlsx` tetap dapat digunakan. Menjalankan perintah kembali memperbarui berkas dengan nama yang sama. Berkas dari eksekusi lama tetap berada di lokasi semula.

Opsi `--figure-prefix` meminta grafik utama dan dapat menurunkan nama grafik untuk tahap lanjutan yang aktif. Untuk prefiks di folder keluaran standar, grafik turunan disimpan di folder masing-masing tahap. Gunakan `--quantize-figure-prefix`, `--prbs-figure-prefix`, `--reconcile-figure-prefix`, atau `--pa-figure-prefix` untuk menentukan lokasi grafik secara individual.

### 4. Daftar berkas keluaran

Tabel menunjukkan akhiran setelah `Data_1_`. Misalnya, `filtered_samples.csv` berada di `outputs/filter/Data_1_filtered_samples.csv`.

| Folder di dalam `outputs/` | Tabel dan konfigurasi | Grafik PNG dan PDF |
|---|---|---|
| `correlation/` | `correlation.csv` | `correlation` |
| `filter/` | `filtered_samples.csv`, `filtered_correlation.csv`, `filter_config.json` | `filtered` |
| `quantization/` | `quantized_samples.csv`, `quantized_segments.csv`, `quantized_bitstreams.csv`, `quantize_metrics.csv`, `quantize_config.json`, `quantized.xlsx` | `quantization` |
| `prbs/` | `prbs_samples.csv`, `prbs_bitstreams.csv`, `prbs_metrics.csv`, `prbs_config.json`, `prbs.xlsx` | `prbs_kar` |
| `bch/` | `bch_metrics.csv`, `bch_blocks.csv`, `bch_config.json`, `bch.xlsx` | `bch_reconciliation` |
| `privacy_amplification/` | `pa_metrics.csv`, `pa_keys.csv`, `pa_config.json`, `pa.xlsx` | `pa_comparison` |
| `evaluation/` | `nist_metrics.csv`, `nist_config.json`, `kgr_metrics.csv`, `kgr_config.json`, `evaluation.xlsx` | — |

Grafik BCH memperlihatkan KAR sebelum dan sesudah rekonsiliasi, pemulihan blok eksak, serta ringkasan kuantitatif. Grafik *privacy amplification* membandingkan hasil jalur kuantisasi dan PRBS serta kecocokan kunci turunan. Untuk membaca deret bit dan *digest* heksadesimal di Excel, buka workbook XLSX pendamping agar nol di awal tetap tampil. `--pa-keys-output` menyediakan ekspor kunci individual. Alias lama `--reconcile-keys-output` tersedia saat `--pa` atau `--reconcile` disebutkan; ekspor kunci memerlukan tahap PA aktif.

---

## Methodological Limitations & Warnings

The results of this analysis are strictly for **software validation** using synthetic dummy data. The resulting correlation coefficients and Key Agreement Rates **must not be used to draw empirical security conclusions or characterize real physical channel propagation**, as physical channel probing is postponed, not replaced. Parameters such as $W=50$ and $\alpha=0.5$ are provisional software-validation settings, not optimized physical-channel parameters. Deterministic LFSR expansion does not add physical channel entropy. Public helper data reveals linear parity constraints and leaks up to $(n - k)$ bits per block.

The seven NIST SP 800-22 outcomes describe statistical properties of synthetic SHA-256 digests. Physical entropy and cryptographic unpredictability require separate evaluation. Key Generation Rate (KGR) measures pure software processing throughput on a local computer with pre-warmed JIT caches; it does **not** represent an empirical over-the-air channel probing rate. Matching keys from Bob are never double-counted to inflate generated bit counts.
