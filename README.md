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
│       ├── reconciliation.py
│       └── syndrome.py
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
  - `reconciliation.py` manages BCH syndrome reconciliation, evaluates all four paths, and exports the results. `syndrome.py` implements the parity-check matrix operations and ordered-statistics decoding (OSD).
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

## BCH reconciliation with public syndromes

All four paths use the same binary primitive narrow-sense BCH(127,71,8) code, with designed distance 17 and a 44-column rectangular interleaver. Single-stage reconciliation takes the output of quantization or PRBS expansion. Each encoded word maps back to one of three local levels, 0, 1, or 2, represented by 00, 01, or 11, respectively. This mapping is reversible with the standard settings. The two bits per sample are ordered by sample time.

Alice writes the sequence row by row into 44 columns and reads it column by column, skipping empty cells. She groups the result into blocks of up to 127 bits and sends **one 56-bit syndrome per block**.

$$ S_i = H A_i \pmod 2. $$

$A_i$ is a column vector. Column $j$ of $H$ contains the coefficients of $x^j \bmod g(x)$, starting at degree zero. The generator polynomial is represented by the hexadecimal integer `0x195A08E5AACAFEB`. The shortened final block uses only the leading columns of $H$ that correspond to its actual length. All four paths encode the same underlying levels, so Alice sends one public transcript per session.

Bob computes bit reliabilities from his local RSSI and quantization thresholds, applies a three-state model, and runs order-two ordered-statistics decoding on the coset identified by $S_i$. After reversing the permutation, he encodes the recovered levels in the output format of each path. If a receiver obtains the invalid pair 10, it retains its observed level for that sample and flags the affected blocks. All bits count toward the KAR denominator. The evaluator compares bits with the reference offline. Both Eve observations use Alice’s public transcript. For Bob–Eve1-Bob, the initial KAR uses Bob’s bits before correction and the final KAR uses Bob’s reconciled output.

In `Data 1.xlsx`, 491 samples produce 982 canonical input bits, seven full blocks and one 93-bit block. The public message contains $8(127-71)=448$ bits, or **45.62%** of the 982 bits. This bounds the additional disclosure through the syndrome before privacy amplification. Estimating Eve’s probability of guessing the final key requires a model of her side information. Parameter selection and verification used the same synthetic recording.

Dodis, Ostrovsky, Reyzin and Smith (2008), §5, Construction 3, describe the syndrome construction. Fossorier and Lin (1995) describe ordered-statistics decoding. [SIAM Journal on Computing](https://doi.org/10.1137/060651380) · [IEEE Transactions on Information Theory](https://doi.org/10.1109/18.412683).

### Applying the update to the original project

Extract the update ZIP into the parent directory of `PRBS_RSSI` and merge files that have the same relative path. Run the following commands from `PRBS_RSSI` in the project’s Python environment.

```shell
python -m pip install -e ".[dev]"
python -m rssi_skg -i "data/raw/dummy/Data 1.xlsx" --reconcile
```

The command recomputes the results from the workbook. The `public_transcript` field in `outputs/bch/Data_1_bch_config.json` contains the eight syndromes and the session total. In the CSV, the denominator for `helper_overhead_ratio` is the encoded output length of each path. The denominator for `session_syndrome_bound_percent` is the canonical input length. To regenerate the downstream results as well, use `--reconcile --pa --nist --kgr`.

### Reconciliation results for Data 1

| Path | Pair | Pre-BCH KAR | Post-BCH KAR | Blocks correct / detected failure / miscorrected | All bits identical |
| --- | --- | --- | --- | --- | --- |
| quant_2bit | Alice–Bob | 87.88% | 100.00% | 8 / 0 / 0 | True |
| quant_2bit | Alice–Eve1-Alice | 49.80% | 50.10% | 0 / 4 / 4 | False |
| quant_2bit | Bob–Eve1-Bob | 62.73% | 60.59% | 0 / 6 / 2 | False |
| quant_4bit | Alice–Bob | 93.94% | 100.00% | 8 / 0 / 0 | True |
| quant_4bit | Alice–Eve1-Alice | 74.90% | 75.05% | 0 / 4 / 4 | False |
| quant_4bit | Bob–Eve1-Bob | 81.36% | 80.30% | 0 / 6 / 2 | False |
| prbs_2bit | Alice–Bob | 83.43% | 100.00% | 8 / 0 / 0 | True |
| prbs_2bit | Alice–Eve1-Alice | 52.85% | 52.85% | 0 / 4 / 4 | False |
| prbs_2bit | Bob–Eve1-Bob | 62.12% | 59.11% | 0 / 6 / 2 | False |
| prbs_4bit | Alice–Bob | 91.01% | 100.00% | 8 / 0 / 0 | True |
| prbs_4bit | Alice–Eve1-Alice | 69.78% | 69.76% | 0 / 4 / 4 | False |
| prbs_4bit | Bob–Eve1-Bob | 76.63% | 75.03% | 0 / 6 / 2 | False |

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

### 5. Per-segment SHA-256 results after BCH(127,71,8)

| Path | Pair | Segments | Pre-PA KAR | Post-PA KAR | Matching segments |
| --- | --- | --- | --- | --- | --- |
| quant_2bit | Alice–Bob | 8 | 100.00% | 100.00% | 8/8 |
| quant_2bit | Alice–Eve1-Alice | 8 | 50.10% | 49.27% | 0/8 |
| quant_2bit | Bob–Eve1-Bob | 8 | 60.59% | 48.49% | 0/8 |
| quant_4bit | Alice–Bob | 15 | 100.00% | 100.00% | 15/15 |
| quant_4bit | Alice–Eve1-Alice | 15 | 75.05% | 50.62% | 0/15 |
| quant_4bit | Bob–Eve1-Bob | 15 | 80.30% | 49.74% | 0/15 |
| prbs_2bit | Alice–Bob | 30 | 100.00% | 100.00% | 30/30 |
| prbs_2bit | Alice–Eve1-Alice | 30 | 52.85% | 50.13% | 0/30 |
| prbs_2bit | Bob–Eve1-Bob | 30 | 59.11% | 49.95% | 0/30 |
| prbs_4bit | Alice–Bob | 30 | 100.00% | 100.00% | 30/30 |
| prbs_4bit | Alice–Eve1-Alice | 30 | 69.76% | 49.51% | 0/30 |
| prbs_4bit | Bob–Eve1-Bob | 30 | 75.03% | 50.23% | 0/30 |

## Statistical Randomness Testing Stage (NIST SP 800-22 Rev. 1a)

The first three tests follow `PA.pdf` §3.2.8.d, Equations (3.65)–(3.73), pp. 35–37. The four additional results follow NIST SP 800-22 Rev. 1a, §§2.2, 2.13 and 2.4.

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

#### 4. Block Frequency (§§2.2 and 3.2)

Divide the $n$ bits into $N=\lfloor n/M\rfloor$ disjoint, complete blocks. Discard the final $n-NM$ bits. For the proportion of ones $\pi_j$ in block $j$, compute

$$
\chi^2=4M\sum_{j=1}^{N}(\pi_j-1/2)^2,
\qquad p=Q(N/2,\chi^2/2).
$$

$Q$ is the regularized upper incomplete gamma function. With the project’s choice of $M=32$, a 256-bit key yields eight complete blocks. This satisfies the recommendations in §2.2.7 ($n\ge100$, $M\ge20$, $M>0.01n$, $N<100$). The Python setting is `NISTConfig(block_frequency_m=32)`. The CLI option `--nist-m` controls $m$ for Approximate Entropy.

#### 5–6. Cumulative Sums, forward and reverse (§§2.13 and 3.13)

Map each bit to $X_i=2\varepsilon_i-1$. For the forward direction, use $S_j=\sum_{i=1}^jX_i$. For the reverse direction, use $S_j=\sum_{i=n-j+1}^{n}X_i$. In each direction, set $z=\max_{1\le j\le n}|S_j|$ and $a=z/\sqrt n$. The export reports $z$ in steps. The recommended input length is $n\ge100$ bits.

Let $D(u,v)=\Phi(va)-\Phi(ua)$, where $\Phi$ is the standard normal cumulative distribution function. Compute one $p$-value per direction using §2.13.4.

$$
p=1-\sum_{k=L_1}^{U}D(4k-1,4k+1)
    +\sum_{k=L_2}^{U}D(4k+1,4k+3).
$$

The integer bounds are $U=\lfloor(n/z-1)/4\rfloor$, $L_1=-U$, and $L_2=\lceil(-n/z-3)/4\rceil$. Both directions use the entire key.

#### 7. Longest Run of Ones in a Block (§§2.4 and 3.4)

Measure the longest run of consecutive ones in each complete block, restarting the count at each block boundary. For $n=256$, §2.4.2 specifies $M=8$, giving 32 blocks. Each block contributes one observation to one of the categories below.

| Longest run | $\le 1$ | $2$ | $3$ | $\ge 4$ |
|---|---:|---:|---:|---:|
| Probability $\pi_j$ for $M=8$ | $55/256$ | $94/256$ | $59/256$ | $48/256$ |

Let $v_j$ be the number of observations in category $j$, $N$ the number of complete blocks, and $K$ the number of categories minus one. Compute

$$
\chi^2=\sum_{j=0}^{K}\frac{(v_j-N\pi_j)^2}{N\pi_j},
\qquad p=Q(K/2,\chi^2/2).
$$

For other input lengths, §2.4.2 specifies $M=8$ for $128\le n<6272$, $M=128$ for $6272\le n<750000$, and $M=10000$ for $n\ge750000$. The module uses the categories and probabilities for the selected block size. Inputs below 128 bits are marked `applicable=False`.

Rukhin et al. (2010), *A Statistical Test Suite for Random and Pseudorandom Number Generators for Cryptographic Applications*, NIST SP 800-22 Rev. 1a. Chapter 2 gives the procedures and examples. Chapter 3 gives the statistical basis. [Official NIST PDF](https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-22r1a.pdf)

### 2. Verification and acceptance criteria

| NIST example | Input | Test statistic | $p$-value (6 decimal places) |
|---|---|---:|---:|
| §2.2.8, *Block Frequency* | 100 bits, $M=10$ | $\chi^2=7.2$ | 0.706438 |
| §2.13.8, *Cumulative Sums Forward* | 100 bits | $z=16$ | 0.219194 |
| §2.13.8, *Cumulative Sums Reverse* | 100 bits | $z=19$ | 0.114866 |
| §2.4.8, *Longest Run* | 128 bits, $M=8$, category counts $(4,9,3,0)$ | $\chi^2=4.882457$ | 0.180609 |

To reproduce the teaching example in §2.2.8, call `block_frequency_test(bits, m=10, enforce_recommendations=False)`. The recommendations are always enforced when evaluating keys. In §2.4.8, the exact probabilities for $M=8$ give $p=0.180609$. All four results were also checked against examples 4 and 5 in Appendix B. For each one-million-bit sequence from the binary expansions of $\sqrt{2}$ and $\sqrt{3}$, the $p$-values agreed to six decimal places with the published settings ($M=128$ for Block Frequency).

The project accepts a key when all seven results have `applicable=True` and each unrounded $p$-value satisfies $p\ge\alpha$, with $\alpha=0.01$ by default. Six types of tests produce seven $p$-values because Cumulative Sums is evaluated in both directions.

After applying the ZIP update, run the following command from the directory containing `pyproject.toml`, using the project’s Python environment. It generates fresh CSV and JSON files from the example data.

```shell
python -m rssi_skg -i "data/raw/dummy/Data 1.xlsx" --nist
```

CSV and JSON exports identify the additional results as `block_frequency`, `cusum_forward`, `cusum_reverse`, and `longest_run_of_ones`. The JSON field `summary[].tests` contains the full-precision statistics and $p$-values. The terminal summarizes the number of accepted keys. The combined `--nist --kgr` command also writes all seven $p$-values and their decisions to the `NIST Randomness` worksheet. Columns T–AI, to the right of `Overall Accepted` (column S), give the statistics, $p$-values, status and reasons for the four additional results. `N/A` means the test conditions were not met. `NOT RUN` indicates that an older record has no result for that test.

### 3. Per-key evaluation on synthetic data

The CLI run produced 332 digest observations across four paths and four channels. The table gives the number passing each test at the 0.01 significance level.

| Path | Channel | Count | Monobit | Runs | ApEn | Block Freq. | Cusum forward | Cusum reverse | Longest Run | Passed all |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| quant_2bit | Alice | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_2bit | Bob | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 | 8 |
| quant_2bit | Eve1-Alice | 8 | 7 | 8 | 7 | 8 | 6 | 7 | 8 | 6 |
| quant_2bit | Eve1-Bob | 8 | 7 | 8 | 8 | 8 | 7 | 7 | 8 | 7 |
| quant_4bit | Alice | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| quant_4bit | Bob | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| quant_4bit | Eve1-Alice | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 | 15 |
| quant_4bit | Eve1-Bob | 15 | 15 | 15 | 14 | 14 | 15 | 15 | 15 | 13 |
| prbs_2bit | Alice | 30 | 28 | 30 | 30 | 30 | 27 | 28 | 30 | 27 |
| prbs_2bit | Bob | 30 | 28 | 30 | 30 | 30 | 27 | 28 | 30 | 27 |
| prbs_2bit | Eve1-Alice | 30 | 30 | 29 | 30 | 30 | 30 | 30 | 30 | 29 |
| prbs_2bit | Eve1-Bob | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Alice | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Bob | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 | 30 |
| prbs_4bit | Eve1-Alice | 30 | 29 | 29 | 30 | 29 | 29 | 30 | 30 | 27 |
| prbs_4bit | Eve1-Bob | 30 | 30 | 30 | 30 | 29 | 30 | 30 | 30 | 29 |
| Total |  | 332 | 325 | 330 | 330 | 329 | 322 | 326 | 332 | 316 |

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

These values came from one CLI run on synthetic data. Elapsed times and KGR vary by device.

| Path | Segments accepted for Alice | Accepted bits | Duration (ms) | Accepted KGR (bits/s) |
| --- | --- | --- | --- | --- |
| quant_2bit | 8/8 | 2048 | 27.268 | 75107.21 |
| quant_4bit | 15/15 | 3840 | 30.785 | 124735.96 |
| prbs_2bit | 27/30 | 6912 | 43.697 | 158181.93 |
| prbs_4bit | 30/30 | 7680 | 43.677 | 175834.40 |

---

<a id="environment-setup-and-execution"></a>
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
Run the tests from the project directory. The CLI output layout tests are in `tests/test_cli_outputs.py`.

```powershell
# Run all unit tests
.\.venv\Scripts\python.exe -m pytest -v
```

### 3. Running the CLI by stage

Open PowerShell in the project directory that contains `pyproject.toml`. Set the Python executable and input path once for the terminal session.

```powershell
$pythonRssi = ".\.venv\Scripts\python.exe"
$dataRssi = "data/raw/dummy/Data 1.xlsx"
```

Each row below is a complete command. The CLI creates directories when writing results. Default output names use the input filename with spaces replaced by underscores. For `Data 1.xlsx`, the output prefix is `Data_1_`.

| Stage | PowerShell command | Output directory |
|---|---|---|
| Pearson correlation on raw RSSI | `& $pythonRssi -m rssi_skg -i $dataRssi` | `outputs/correlation/` |
| MSHKF filtering | `& $pythonRssi -m rssi_skg -i $dataRssi --filter` | `outputs/filter/` |
| Modified ADQ quantization | `& $pythonRssi -m rssi_skg -i $dataRssi --quantize` | `outputs/quantization/` |
| PRBS expansion | `& $pythonRssi -m rssi_skg -i $dataRssi --prbs` | `outputs/prbs/` |
| BCH reconciliation | `& $pythonRssi -m rssi_skg -i $dataRssi --reconcile` | `outputs/bch/` |
| SHA-256 privacy amplification | `& $pythonRssi -m rssi_skg -i $dataRssi --pa` | `outputs/privacy_amplification/` |
| Seven NIST results per key | `& $pythonRssi -m rssi_skg -i $dataRssi --nist` | `outputs/evaluation/` |
| Key generation rate and evaluation workbook | `& $pythonRssi -m rssi_skg -i $dataRssi --kgr` | `outputs/evaluation/` |

The CLI also runs prerequisite stages. For example, `--quantize` runs the filter first and saves the quantization results. Use `--filter --quantize` to save results from both stages. You can specify numerical settings explicitly, for example `--quantize --quantize-window 50 --quantize-alpha 0.5`.

#### Saving results from several stages in one run

To generate the NIST and KGR results as CSV and JSON files, together with a workbook containing the `NIST Randomness` worksheet, run

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --nist --kgr
```

Open `outputs/evaluation/Data_1_evaluation.xlsx` to inspect all seven results per key. To save results from filtering through privacy amplification as well, specify each stage.

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --filter --quantize --prbs --reconcile --pa --nist --kgr
```

This command writes the correlation tables for the data before and after filtering to `outputs/filter/`. For a separate raw-correlation report in `outputs/correlation/`, run the first command in the table.

#### Choosing output files and using legacy filenames

If you supply export options, the CLI writes the selected files and retains explicit filenames. Legacy paths of the form `outputs/filename` are routed to the subdirectory for the corresponding stage. For example:

```powershell
& $pythonRssi -m rssi_skg -i $dataRssi --nist --kgr `
  --nist-metrics-output "outputs/dummy_rssi_nist_metrics.csv" `
  --nist-config-output "outputs/dummy_rssi_nist_config.json" `
  --kgr-metrics-output "outputs/dummy_rssi_kgr_metrics.csv" `
  --kgr-config-output "outputs/dummy_rssi_kgr_config.json" `
  --evaluation-xlsx-output "outputs/dummy_rssi_evaluation.xlsx"
```

All five files are saved in `outputs/evaluation/`. Legacy commands that direct results to `outputs/nist/` or `outputs/kgr/` also use the combined evaluation directory and retain their filenames. Give each file in a directory a distinct name. You can specify a custom location such as `reports/evaluation.xlsx`. Rerunning a command updates files of the same name. Files from earlier runs stay in their original locations.

The `--figure-prefix` option requests the main plot and supplies a base name for plots from active downstream stages. When the prefix points to a standard output directory, each generated plot goes to its stage directory. Use `--quantize-figure-prefix`, `--prbs-figure-prefix`, `--reconcile-figure-prefix`, or `--pa-figure-prefix` to choose individual plot locations.

### 4. Output file reference

The table lists filename suffixes after the prefix `Data_1_`. For example, `filtered_samples.csv` is written to `outputs/filter/Data_1_filtered_samples.csv`.

| Directory under `outputs/` | Tables and configuration | PNG and PDF plots |
|---|---|---|
| `correlation/` | `correlation.csv` | `correlation` |
| `filter/` | `filtered_samples.csv`, `filtered_correlation.csv`, `filter_config.json` | `filtered` |
| `quantization/` | `quantized_samples.csv`, `quantized_segments.csv`, `quantized_bitstreams.csv`, `quantize_metrics.csv`, `quantize_config.json`, `quantized.xlsx` | `quantization` |
| `prbs/` | `prbs_samples.csv`, `prbs_bitstreams.csv`, `prbs_metrics.csv`, `prbs_config.json`, `prbs.xlsx` | `prbs_kar` |
| `bch/` | `bch_metrics.csv`, `bch_blocks.csv`, `bch_config.json`, `bch.xlsx` | `bch_reconciliation` |
| `privacy_amplification/` | `pa_metrics.csv`, `pa_keys.csv`, `pa_config.json`, `pa.xlsx` | `pa_comparison` |
| `evaluation/` | `nist_metrics.csv`, `nist_config.json`, `kgr_metrics.csv`, `kgr_config.json`, `evaluation.xlsx` | — |

The BCH plots show KAR before and after reconciliation, exact block recovery, and summary statistics. The privacy amplification plots compare the quantization and PRBS paths and report matching derived keys. To preserve leading zeros in bitstreams and hexadecimal digests when using Excel, open the companion XLSX workbook. Use `--pa-keys-output` to export individual keys. The legacy alias `--reconcile-keys-output` is available when `--pa` or `--reconcile` is specified. Key export requires the PA stage.

---

## Methodological Limitations & Warnings

The results of this analysis are strictly for **software validation** using synthetic dummy data. The resulting correlation coefficients and Key Agreement Rates **must not be used to draw empirical security conclusions or characterize real physical channel propagation**, as physical channel probing is postponed, not replaced. Parameters such as $W=50$ and $\alpha=0.5$ are provisional software-validation settings, not optimized physical-channel parameters. Deterministic LFSR expansion does not add physical channel entropy. Public helper data reveals linear parity constraints and leaks up to $(n - k)$ bits per block.

The seven NIST SP 800-22 outcomes describe statistical properties of synthetic SHA-256 digests. Physical entropy and cryptographic unpredictability require separate evaluation. Key Generation Rate (KGR) measures pure software processing throughput on a local computer with precomputed BCH parity columns; it does **not** represent an empirical over-the-air channel probing rate. Matching keys from Bob are never double-counted to inflate generated bit counts.
