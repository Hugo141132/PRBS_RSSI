# Project Progress & Handoff: RSSI-based Secret Key Generation (SKG)

## Konfigurasi rekonsiliasi aktif

BCH(127,71,8) satu tahap memakai *interleaver* 44 kolom dan satu transkrip syndrome Alice. Uji `--reconcile --pa --nist --kgr` pada 491 sampel sintetis menghasilkan 448 bit publik untuk 982 bit masukan kanonis. Detail implementasi dan pemasangan tersedia di [README](../README.md#rekonsiliasi-bch-dengan-syndrome-publik).

| Jalur | Bit dipertahankan | KAR Alice–Bob | KAR Alice–Eve1-Alice | KAR Bob–Eve1-Bob |
| --- | --- | --- | --- | --- |
| quant_2bit | 982/982 | 100.00% | 50.10% | 60.59% |
| quant_4bit | 1964/1964 | 100.00% | 75.05% | 80.30% |
| prbs_2bit | 3928/3928 | 100.00% | 52.85% | 59.11% |
| prbs_4bit | 3928/3928 | 100.00% | 69.76% | 75.03% |

## 1. Project Purpose & Methodological Reference
This research project develops a physical-layer Secret Key Generation (SKG) pipeline based on Received Signal Strength Indicator (RSSI) measurements.

The project currently implements eight sequential pipeline stages:
1. **RSSI Filtering Stage**: Modified Sage–Husa Adaptive Kalman Filter (MSHKF) based on **`PA.pdf`, Section 3.2.2, Equations (3.10)–(3.20), pages 26–27**.
2. **Zero-Lag Pearson Correlation Analysis**: As defined in **`PA.pdf`, Equation (3.62), page 34**:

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

3. **Modified Adaptive Dual-Threshold Quantization (MADQ)**: As defined in **`PA.pdf`, Section 3.2.3, Equations (3.21)–(3.23), pages 27–28**, with performance evaluation via Key Agreement Rate (KAR) in **`PA.pdf`, Section 3.2.8.c, Equation (3.64), page 35**:

```math
q_i^+ = \mu_X + \alpha \sigma_X \qquad (3.21)
```

```math
q_i^- = \mu_X - \alpha \sigma_X \qquad (3.22)
```

```math
Q(X_i) = \begin{cases}
0, & X_i < q_i^- \\
1, & q_i^- \le X_i \le q_i^+ \\
2, & X_i > q_i^+
\end{cases} \qquad (3.23)
```

```math
\text{KAR} = \left(1 - \frac{N_{\text{mismatch}}}{N_{\text{total}}}\right) \times 100\% = \frac{N_{\text{total}} - N_{\text{mismatch}}}{N_{\text{total}}} \times 100\% \qquad (3.64)
```

4. **PRBS Expansion Stage (Galois XOR-LFSR)**: Citing LFSR principles in **`PA.pdf`, Section 3.2.4 (pages 28–29)** as background (with characteristic polynomial Equation 3.24, output recurrence Equation 3.25, and period Equation 3.26):

```math
f(x) = c_m x^m + c_{m-1} x^{m-1} + \dots + c_1 x + c_0 \qquad (3.24)
```

**Output Recurrence (Equation 3.25)**:
```math
S_{i+m} = \left(\sum_{j=0}^{m-1} C_j S_{i+j}\right) \bmod 2 \qquad (3.25)
```

5. **Rekonsiliasi BCH**. Alice memublikasikan $S_i=HA_i \bmod 2$ per blok. Bob menggunakan observasi lokal untuk dekode OSD orde 2. Rumus dan konvensi koefisien tersedia di [metodologi](methodology.md#rekonsiliasi-bch-dengan-syndrome-publik).

6. **Privacy Amplification (Bit-Level SHA-256)**: As defined in **`PA.pdf`, Section 3.2.6, Equations (3.37)–(3.53), pages 30–33** and **FIPS PUB 180-4**:
```math
M' = M \parallel 1 \parallel 0^p \parallel [L]_{64}, \qquad p = (448 - 1 - L) \bmod 512
```
```math
K = \text{SHA256}(M') \in \{0, 1\}^{256}
```
Final Secret Key Agreement Rate (KAR) is evaluated strictly per **`PA.pdf` Section 3.2.8.c, Equation (3.64)**:
```math
\text{KAR} = \frac{256 - N_{\text{mismatch}}}{256} \times 100\%
```
```math
\text{exact\_key\_match} = (K_{\text{source}} == K_{\text{receiver}})
```

7. **Statistical Randomness Testing (NIST SP 800-22 Rev. 1a)**. Persamaan (3.65)–(3.73) pada §3.2.8.d `PA.pdf` mendasari Monobit, Runs, dan Approximate Entropy. Block Frequency, kedua arah Cumulative Sums, dan Longest Run of Ones mengacu langsung pada NIST SP 800-22 Rev. 1a.
- **Frequency (Monobit) Test (Equations 3.65–3.66, NIST Sec 2.1)**:
  $$S_n = \sum_{i=1}^n (2\varepsilon_i - 1), \qquad s_{\text{obs}} = \frac{|S_n|}{\sqrt{n}}, \qquad P\text{-value} = \text{erfc}\left(\frac{s_{\text{obs}}}{\sqrt{2}}\right)$$
- **Runs Test (Equations 3.67–3.69, NIST Sec 2.3)**:
  $$\pi = \frac{1}{n}\sum_{i=1}^n \varepsilon_i, \qquad \tau = \frac{2}{\sqrt{n}}$$
  *Prerequisite Check*: If $|\pi - 0.5| \ge \tau$, the sequence is heavily unbalanced; test is marked not applicable, $P\text{-value} = 0.0$, and the explicit reason is recorded. If satisfied:
  $$V_n(\text{obs}) = 1 + \sum_{k=1}^{n-1} (\varepsilon_k \ne \varepsilon_{k+1}), \qquad P\text{-value} = \text{erfc}\left(\frac{|V_n(\text{obs}) - 2n\pi(1-\pi)|}{2\sqrt{2n}\pi(1-\pi)}\right)$$
- **Approximate Entropy Test (Equations 3.70–3.73, NIST Sec 2.12)**:
  $$C_i^{(k)} = \frac{\#i^{(k)}}{n}, \qquad \phi(k) = \sum_{i=0}^{2^k - 1} C_i^{(k)} \ln C_i^{(k)} \qquad (\text{with convention } 0 \ln 0 = 0)$$
  $$\text{ApEn}(m) = \phi(m) - \phi(m+1), \qquad \chi^2 = \max(0.0, 2n[\ln 2 - \text{ApEn}(m)])$$
  $$P\text{-value} = Q\left(2^{m-1}, \frac{\chi^2}{2}\right) = \text{gammaincc}\left(2^{m-1}, \frac{\chi^2}{2}\right)$$
  Constraint recommendation per NIST Sec 2.12.7: $m < \lfloor \log_2 n \rfloor - 5$. For 256-bit keys ($n=256$), $\lfloor \log_2 256 \rfloor - 5 = 3$, so default $m=2$ strictly satisfies $m < 3$.
- **Block Frequency** (§2.2 dan §3.2) mengukur deviasi proporsi bit satu dalam delapan blok 32 bit per kunci.
- **Cumulative Sums** (§2.13 dan §3.13) menghitung simpangan absolut maksimum dari jumlah parsial, dari bit awal dan dari bit akhir. Setiap arah menghasilkan satu nilai $p$.
- **Longest Run of Ones** (§2.4 dan §3.4) mengukur deretan bit satu terpanjang dalam masing-masing dari 32 blok 8 bit per kunci.
- **Significance Level & Acceptance**: $\alpha = 0.01$. A key is accepted if and only if all seven outcomes are applicable and pass ($P\text{-value} \ge \alpha$).

8. **Key Generation Rate (KGR) Measurement**: Governed by **`PA.pdf`, Section 3.2.8.b, Equation (3.63), page 35**:
```math
\text{KGR} = \frac{N_{\text{bit}}}{T} \qquad (\text{bps}) \qquad (3.63)
```
- **Bit Counting Policy**: Evaluated per path. Alice's generated keys are counted once ($N_{\text{bit}} = 256$ bits per chunk passing all seven NIST outcomes, $0$ bits if rejected). Bob's matching key is not duplicate-counted. Alice–Bob agreement is reported separately.
- **Timing Policy**: Elapsed software duration $T$ is measured using a monotonic high-resolution timer (`time.perf_counter()`) starting immediately before scalar MSHKF filtering and ending immediately after SHA-256 privacy amplification on that path (PRBS expansion is included on both PRBS paths). Dataset loading, plotting, exports, and NIST testing are strictly excluded.
- The timer can precompute the BCH parity columns before each path run.

**Methodological Boundary**: Physical channel probing is **postponed, not replaced**. All current calculations use synthetic dummy data strictly for **software validation** (pipeline integrity, parser correctness, mathematical accuracy), not for empirical claims regarding wireless channel reciprocity or eavesdropping resistance. Deterministic LFSR expansion does not add physical channel entropy. Public helper data leaks information up to $(n - k)$ bits per block.

## 2. Dataset & Semantics
- **File Path**: `data/raw/dummy/Data 1.xlsx` (491 observations).
- **SHA-256**: `49CDDCDD6F45875C58334EB750F3008481415EFE59F8A3E7385BF992842A096F`
- **Observations**: 491 rows. Row-wise pairing is strictly confirmed: row index $i$ corresponds to the exact same observation instance across all channels. Row order and sample alignment are strictly preserved throughout filtering, quantization, PRBS, and reconciliation.
- **Column Definitions**:
  - `Alice`: RSSI received by Alice from Bob's signal transmission.
  - `Bob`: RSSI received by Bob from Alice's signal transmission.
  - `Eve1-Alice`: RSSI overheard by eavesdropper Eve from Alice's transmission.
  - `Eve1-Bob`: RSSI overheard by eavesdropper Eve from Bob's transmission.

## 3. Implemented Modules & Validated Results
- **Workbook Loader (`src/rssi_skg/loader.py`)**: Uses `openpyxl` to read raw workbooks; validates presence of all 4 required headers; enforces numeric cell types; reports exact row and column upon encountering missing/invalid values; supports arbitrary sample sizes $N \ge 2$.
- **Modified Sage–Husa Adaptive Kalman Filter (`src/rssi_skg/filter.py`)**:
  - Implements scalar MSHKF with modeling assumptions $\Phi = 1.0$ and $H = 1.0$.
  - Adaptive memory parameter $b = 0.99$ is a selected value within the literature range $(0.95, 0.999)$ mentioned in `PA.pdf` Section 3.2.2. Initial weight $D_0 = 1.0$.
  - Parameters $P_0 = 1.0\ \text{dBm}^2, Q = 0.1\ \text{dBm}^2, R_0 = 1.0\ \text{dBm}^2$ are uncalibrated software-validation assumptions.
  - Process noise covariance $Q = 0.1\ \text{dBm}^2$ is held fixed based on `PA.pdf` Section 3.2.2's final modeling assumption (known prior). Consequently, online adaptation is performed on measurement noise covariance $\hat{R}_k$ while Equation (3.20) for adaptive $Q$ update is not executed.
  - Online adaptation of $\hat{R}_k$ and recursive updates for noise means $\hat{q}_k$ and $\hat{r}_k$ are retained.
  - Sample indexing policy: auto-initialization from first sample $x_0 = z_0$ sets output[0] = $z_0$ and starts recursion at sample $1$ ($k=1$), strictly avoiding double-counting $z_0$.
  - Enforces independent filter instances across Alice, Bob, Eve1-Alice, and Eve1-Bob for strict channel isolation.
- **Correlation Calculation (`src/rssi_skg/correlation.py`)**: Computes centered zero-lag Pearson correlation $\rho$ in `float64` precision; validates equal lengths; rejects $N < 2$, NaN, and Inf; raises explicit `ValueError` on constant sequences (zero variance).
- **Modified Adaptive Dual-Threshold Quantization (`src/rssi_skg/quantization.py`)**:
  - Segment-based adaptive threshold calculation: non-overlapping segments with configurable default window size $W = 50$, multiplier $\alpha = 0.5$, and population standard deviation ($\text{ddof} = 0$).
  - Full sample coverage: processes all samples, including any shorter final segment (10 segments for $N=491$: 9 of 50 samples, 1 of 41 samples).
  - Sample retention: all samples are retained; no sample in the intermediate zone is discarded. Constant segments ($\sigma = 0$) unconditionally produce level 1.
  - Channel isolation: each channel's mean, standard deviation, and thresholds are calculated independently with zero cross-channel contamination.
  - Dual binary encodings generated simultaneously in every run:
    - **2-bit Gray code**: $0 \rightarrow 00$, $1 \rightarrow 01$, $2 \rightarrow 11$ (implementation choice to minimize bit errors for adjacent state transitions).
    - **4-bit code**: $0 \rightarrow 1010$, $1 \rightarrow 1011$, $2 \rightarrow 1001$ (per `PA.pdf` Section 3.2.3, page 28).
  - Bitstreams preserve temporal sample order.
  - Evaluation: Bit-level Key Agreement Rate (KAR) per `PA.pdf` Equation (3.64), sample-level agreement rate, and per-channel level frequencies.
  - Companion XLSX Export (`export_quantized_workbook_xlsx`) with Text format (`@`) and >32k cell limit chunking.
  - Visualization (`plot_kar_comparison_figure`): 4-panel 300-dpi PNG and vector PDF.
- **PRBS Expansion Stage (Galois XOR-LFSR, `src/rssi_skg/prbs.py`)**:
  - Left-shift Galois LFSR with primitive polynomials $f(x) = x^2 + x + 1$ ($m=2$) and $f(x) = x^4 + x + 1$ ($m=4$).
  - Produces 3,928 bits/channel for either seed width (8 clocks per sample) across 491 samples.
  - Output recurrence strictly satisfied per `PA.pdf` Equation (3.25) within each sample block.
  - Explicit zero-seed handling: seed `00` locked up at state 0 with actual period 1.
  - Companion multi-sheet XLSX export and 2×2 PRBS KAR comparison figure (`plot_prbs_kar_comparison_figure`).
- **Rekonsiliasi BCH** memakai representasi dua bit per sampel, interleaving 44 kolom dan delapan syndrome publik pada Data 1. Ekspor mempertahankan semua posisi dan mencatat kegagalan atau kesalahan dekode per blok.

- **Privacy amplification** uses SHA-256 on successive segments of up to 131 bits. The last segment uses its actual bit length. Each channel produces 8, 15, 30 and 30 digests on the four paths respectively (83 per channel, 332 total).

  - **NIST SP 800-22 Randomness Testing (`src/rssi_skg/nist.py`)**:
    - Untuk setiap kunci 256 bit, modul menghitung Monobit, Runs, Approximate Entropy ($m=2$), Block Frequency ($M=32$), Cumulative Sums maju dan balik, serta Longest Run of Ones ($M=8$). Nilai bawaan $\alpha=0{,}01$.
    - `overall_accepted` dipakai dalam perhitungan KGR. CSV dan JSON mencatat ketujuh hasil per kunci. JSON menyimpan parameter blok, statistik, nilai $p$ dengan presisi penuh, dan status penerapan.
    - Lembar Excel `NIST Randomness` menampilkan tujuh hasil per kunci. Kolom T–AI memuat empat hasil tambahan dengan statistik, nilai $p$, keputusan, dan alasan. Kolom S menyimpan keputusan keseluruhan. Parameter aktual tersedia pada lembar `Config & Disclaimers`.

  - **Key Generation Rate (KGR) Measurement (`src/rssi_skg/kgr.py`)**:
    - Implements KGR per `PA.pdf` Section 3.2.8.b, Equation (3.63): $\text{KGR} = N_{\text{bit}} / T$ (bps).
    - Bit counting policy: Alice's 256-bit key is counted once ($N_{\text{bit}} = 256$ per accepted chunk, $0$ if rejected). Bob's key is not duplicate-counted. Alice–Bob exact key agreement is reported separately.
    - High-resolution timing: Independent per-path measurement using monotonic timer `time.perf_counter()` spanning immediately before MSHKF filtering through SHA-256 compression (PRBS expansion included on `prbs_2bit` and `prbs_4bit`). Excludes workbook loading, plotting, exports, and NIST testing.
    - The timing pipeline uses the same cached parity columns as the main reconciliation command.
    - Exporters: `export_kgr_metrics_csv`, `export_kgr_config_json`, and companion multi-sheet Excel workbook `export_evaluation_workbook_xlsx` with `@` (Text) format for key cells.

## 4. Key Source & Test File Responsibilities
- `src/rssi_skg/nist.py`: NIST SP 800-22 statistical test suite (`monobit_test`, `runs_test`, `approximate_entropy_test`, `block_frequency_test`, `cumulative_sums_test`, `longest_run_of_ones_test`), key validator (`evaluate_key_randomness`, `evaluate_pa_keys_randomness`), and artifact exporters (`export_nist_metrics_csv`, `export_nist_config_json`).
- `tests/test_nist.py` mencakup vektor resmi, batas panjang dan ukuran blok, dua arah *Cusum*, aturan penerimaan, serta ekspor CSV dan JSON.
- `src/rssi_skg/kgr.py`: High-resolution software KGR measurement (`measure_multipath_kgr`, `execute_timed_path_pipeline`), cache pre-warming (`warm_up_bch_cache`), injectable mock clock support, and companion Excel exporter (`export_evaluation_workbook_xlsx`).
- `src/rssi_skg/privacy_amplification.py`: Bit-level SHA-256 Privacy Amplification engine per FIPS 180-4 (`PA.pdf` Section 3.2.6), bit-level padding (`pad_bitstream`), 64-round compression (`sha256_bitstream`), `PrivacyAmplificationConfig`, `ChannelPrivacyAmplificationResult`, `PairPrivacyAmplificationResult`, `MultiPathPrivacyAmplificationResult`, `amplify_privacy_all_paths`, artifact exporters (`export_pa_metrics_csv`, `export_pa_keys_csv`, `export_pa_config_json`, `export_pa_workbook_xlsx`), and `verify_against_hashlib`.
- `src/rssi_skg/reconciliation.py` manages one Alice transcript, local receiver decoding and exports. `src/rssi_skg/syndrome.py` implements the binary syndrome and OSD kernel.
- `src/rssi_skg/prbs.py`: Galois XOR-LFSR engine (`GaloisLFSR`), primitive polynomial definitions, `PRBSConfig`, `expand_seed`, `expand_channel_prbs`, `expand_channels_prbs`, artifact CSV/JSON exporters, and `export_prbs_workbook_xlsx`.
- `src/rssi_skg/quantization.py`: Modified ADQ engine, `QuantizationConfig`, `SegmentThresholds`, `ChannelQuantizationResult`, `quantize_series`, `quantize_channels`, `encode_levels_to_bits`, `calculate_kar`, `calculate_level_agreement`, `calculate_level_frequencies`, CSV/JSON export functions, and `export_quantized_workbook_xlsx`.
- `src/rssi_skg/filter.py`: Scalar MSHKF engine, `FilterConfig`, `ModifiedSageHusaFilter`, `filter_rssi_channels`.
- `src/rssi_skg/correlation.py`: Pure mathematical Pearson implementation and input sanity checking.
- `src/rssi_skg/loader.py`: Excel workbook ingestion, column validation, and row pairing.
- `src/rssi_skg/plotting.py`: Bubble aggregation, raw figure rendering, filtered comparison figure, quantization KAR figure (`plot_kar_comparison_figure`), 2×2 PRBS KAR figure (`plot_prbs_kar_comparison_figure`), four-path reconciliation figure (`plot_reconciliation_figure`), and 2×2 Privacy Amplification comparison figure (`plot_privacy_amplification_figure`).
- `src/rssi_skg/cli.py`: Unified CLI parsing with prerequisite chaining, `--nist` and `--kgr` evaluation options, companion XLSX export dispatch, figure prefix routing, and stdout user guidance.

## 5. Verification records

Uji terintegrasi memakai workbook asli sintetis dan segmentasi SHA-256 maksimum 131 bit.

### BCH

| Jalur | Pasangan | KAR sebelum | KAR sesudah | Blok tepat / gagal terdeteksi / salah dekode | Semua bit identik |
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

### Privacy amplification

| Jalur | Pasangan | Segmen | KAR sebelum PA | KAR sesudah PA | Segmen identik |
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

### Hasil verifikasi NIST

Hasil NIST dari pengujian ulang empat jalur, tujuh hasil per *digest*.

| Jalur | Alice | Bob | Eve1-Alice | Eve1-Bob |
| --- | --- | --- | --- | --- |
| quant_2bit | 8/8 | 8/8 | 6/8 | 7/8 |
| quant_4bit | 15/15 | 15/15 | 15/15 | 13/15 |
| prbs_2bit | 27/30 | 27/30 | 29/30 | 30/30 |
| prbs_4bit | 30/30 | 30/30 | 27/30 | 29/30 |

### KGR

Pengukuran satu eksekusi CLI lokal.

| Jalur | Segmen diterima Alice | Bit diterima | Durasi (ms) | KGR diterima (bit/s) |
| --- | --- | --- | --- | --- |
| quant_2bit | 8/8 | 2048 | 27.268 | 75107.21 |
| quant_4bit | 15/15 | 3840 | 30.785 | 124735.96 |
| prbs_2bit | 27/30 | 6912 | 43.697 | 158181.93 |
| prbs_4bit | 30/30 | 7680 | 43.677 | 175834.40 |

## 6. Menjalankan CLI di PowerShell

Jalankan perintah dari direktori yang berisi `pyproject.toml`. Panduan CLI di README memuat perintah untuk setiap tahap serta daftar nama berkas. [Panduan CLI dan folder keluaran](../README.md#3-menjalankan-cli-per-tahap).

```powershell
$pythonRssi = ".\.venv\Scripts\python.exe"
$dataRssi = "data/raw/dummy/Data 1.xlsx"
& $pythonRssi -m pytest tests/test_cli_outputs.py -q
& $pythonRssi -m rssi_skg -i $dataRssi --filter
& $pythonRssi -m rssi_skg -i $dataRssi --nist --kgr
```

Filter menghasilkan berkas di `outputs/filter/`. Evaluasi NIST dan KGR pada baris terakhir menulis CSV dan JSON kedua tahap ke `outputs/evaluation/`, bersama *workbook* `Data_1_evaluation.xlsx`. Ekspor bawaan mengikuti tahap yang disebutkan pada perintah. Tujuan eksplisit langsung di bawah `outputs/` menggunakan nama lama di subfolder tahap yang sesuai. Tabel verifikasi historis di atas tetap merujuk ke berkas dari arsip asal.

Verifikasi ekspor gabungan menggunakan 332 kunci PA dan data waktu KGR dari arsip. CLI membuat dua CSV, dua JSON, dan satu XLSX di `outputs/evaluation/`. Lembar `NIST Randomness` memuat tujuh nilai $p$ per kunci dan lembar `KGR Metrics` memuat empat jalur.

## 7. Current Git State & Verification
- **Active Branch**: `main`.
- **Working Tree Policy**: All modified and untracked files remain strictly unstaged in the working tree awaiting user review. No commits or pushes have been performed.
- **Gitignore Status**: Inspected `.gitignore`. The existing rule `outputs/*` (with `!outputs/.gitkeep`) already covers all generated artifacts, candidate keys, and visualizations. No `.gitignore` modification was required.

## 8. Remaining Limitations & Proposed Next Steps
- **Limitations & Scientific Notice**:
  - Operates on synthetic indoor dummy data for software verification; cannot establish empirical secrecy.
  - Channel probing hardware is deferred to a subsequent physical testing phase.
  - Parameters $W=50$ and $\alpha=0.5$ are provisional software-validation settings, not optimized physical-channel parameters.
  - PRBS bit expansion is deterministic and does not add physical channel entropy.
  - Helper data reveals parity relations and leaks information; SHA-256 output length (256 bits) does not establish 256 bits of min-entropy.
  - **NIST Randomness & KGR Scope**:
    - Ketujuh hasil NIST mengukur karakteristik statistik kunci sintetis. Penilaian entropi sumber dan keamanan kunci memerlukan bukti terpisah.
    - Repeated software timing runs do NOT constitute independent randomness samples. Duplicate matching keys from Bob are never concatenated or double-counted to inflate bit counts.
    - KGR measures pure software processing throughput ($N_{\text{accepted\_bits}} / T$) on a local machine with a precomputed BCH parity matrix, NOT an empirical channel probing rate or over-the-air throughput.
- **Pipeline Roadmap**:
  1. *Completed*: Implemented Modified Sage–Husa Adaptive Kalman Filter (MSHKF) stage.
  2. *Completed*: Implemented Modified Adaptive Dual-Threshold Quantization (MADQ) stage (`PA.pdf` Section 3.2.3, Equations 3.21–3.23) and KAR evaluation (Equation 3.64).
  3. *Completed*: Implemented Bit Expansion with Galois XOR-LFSR PRBS generator (`PA.pdf` Section 3.2.4 as background) and before/after KAR evaluation.
  4. *Completed*: Implemented single-stage BCH syndrome reconciliation.
  5. Implemented shared BCH(127, 71, 8), 131-bit segmented SHA-256, per-digest NIST testing and per-path KGR reporting on all four paths.
  6. Physical-channel measurements remain future work.

### Earlier public-helper experiments

Prior experiments used different BCH codes, PRBS expansion lengths or padding patterns. The earlier four-bit BCH(255, 9, 62) experiment reported unique recovery from public information on its tested data. An earlier BCH(1023, 46, 200) experiment reported leakage from known padding. Neither result is a measurement of public-helper recovery for the current configuration.
