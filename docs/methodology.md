# Methodology for RSSI filtering and correlation analysis

## Methodological references
- The primary reference is `PA.pdf`.
- **RSSI filtering** uses the Modified Sage–Husa Adaptive Kalman Filter (MSHKF) described in **Section 3.2.2, Equations (3.10)–(3.20), pp. 26–27**.
  - The scalar RSSI model uses $\Phi = 1.0$ for a slowly varying channel and $H = 1.0$ for direct RSSI observations in dBm.
  - The forgetting factor $b = 0.99$ is one choice within the literature range $0.95 \le b \le 0.999$ given in Section 3.2.2 of `PA.pdf`. The initial weight is $D_0 = 1.0$.
  - $P_0, Q, R_0$ are uncalibrated assumptions used for software validation. Empirical calibration would require transceiver or channel measurements.
  - The filter holds the process noise covariance $Q$ fixed at $0.1\ \text{dBm}^2$, estimates the measurement noise covariance $\hat{R}_k$ online, and recursively updates the noise means $\hat{q}_k$ and $\hat{r}_k$.
  - The final modeling assumption in Section 3.2.2 of `PA.pdf` (p. 27) treats $Q$ as a known constant. The filter therefore adapts $\hat{R}_k$ online and leaves the adaptive update for $Q$ in Equation (3.20) inactive.
  - Setting $x_0 = z_0$ initializes the filter directly from the first observation. Measurement updates begin with the next sample to avoid an initial transient bias and counting the first sample twice.
- **Correlation analysis** uses the zero-lag Pearson correlation coefficient from **Equation (3.62), p. 34**.

$$
\rho_{u,v} =
\frac{
\sum_{n=1}^{N}
\left(X_u(n)-\mu_u\right)
\left(X_v(n)-\mu_v\right)
}{
\sqrt{\sum_{n=1}^{N}\left(X_u(n)-\mu_u\right)^2}
\sqrt{\sum_{n=1}^{N}\left(X_v(n)-\mu_v\right)^2}
}
$$

Symbols in the equation
- $X_u(n)$ is the RSSI sample for channel $u$ at observation index $n$.
- $X_v(n)$ is the RSSI sample for channel $v$ at observation index $n$.
- $\mu_u$ is the sample mean for channel $u$, given by $\mu_u = \frac{1}{N}\sum_{n=1}^N X_u(n)$.
- $\mu_v$ is the sample mean for channel $v$, given by $\mu_v = \frac{1}{N}\sum_{n=1}^N X_v(n)$.
- $N$ is the number of paired observations. The synthetic validation dataset has $N = 491$.
*The channel indices $u, v$ are mathematically equivalent to the earlier $X, Y$ notation.*

- **Modified Adaptive Dual-Threshold Quantization (MADQ)** follows **Section 3.2.3, Equations (3.21)–(3.23), pp. 27–28**.
  - Split the filtered RSSI series into non-overlapping segments of $W$ samples. The default $W = 50$ is a provisional software-validation setting.
  - For each channel and segment, calculate the mean $\mu_X$ and the population standard deviation $\sigma_X$ using $\text{ddof} = 0$.
  - Calculate the upper and lower thresholds as follows.
    $$q_i^+ = \mu_X + \alpha \sigma_X \qquad (3.21)$$
    $$q_i^- = \mu_X - \alpha \sigma_X \qquad (3.22)$$
    The multiplier $\alpha = 0.5$ is a provisional software-validation setting.
  - Assign each sample a quantization level using Equation (3.23).
    $$Q(X_i) = \begin{cases} 0, & X_i < q_i^- \\ 1, & q_i^- \le X_i \le q_i^+ \\ 2, & X_i > q_i^+ \end{cases} \qquad (3.23)$$
  - Retain all samples, including those in the middle region. Every sample in a constant segment ($\sigma_X = 0$) receives level 1.
  - Encode the three levels in binary as follows.
    - **2-bit Gray code** maps $0 \rightarrow 00$, $1 \rightarrow 01$, and $2 \rightarrow 11$ to minimize bit errors between adjacent levels.
    - **4-bit encoding** maps $0 \rightarrow 1010$, $1 \rightarrow 1011$, and $2 \rightarrow 1001$, following Section 3.2.3 of `PA.pdf` (p. 28).
  - Calculate the key agreement rate (KAR) using **Section 3.2.8.c, Equation (3.64), p. 35**.
    $$\text{KAR} = \left(1 - \frac{N_{\text{mismatch}}}{N_{\text{total}}}\right) \times 100\% = \frac{N_{\text{total}} - N_{\text{mismatch}}}{N_{\text{total}}} \times 100\%$$

## Data sources and characteristics
1. **Synthetic data**
   - The file `data/raw/dummy/Data 1.xlsx` contains 491 samples.
   - The workbook has four RSSI columns.
     - `Alice`: RSSI received by Alice.
     - `Bob`: RSSI received by Bob.
     - `Eve1-Alice`: RSSI received by Eve from Alice.
     - `Eve1-Bob`: RSSI received by Eve from Bob.
   - These data validate the code and the processing pipeline. Generalizing to real wireless propagation requires physical channel measurements.
2. **Channel probing**
   - Physical channel probing is planned for a later phase. The project reserves `data/raw/measured/` for the empirical data.
3. **Implementation and validation**
   - *Row-wise sample alignment.* Each row represents the same observation time across all four columns. Filtering and quantization preserve the row order and alignment.
   - *Channel isolation.* Each channel has its own filter instance and its own quantization thresholds.
   - *Correlation results from the validation run*
     - `Alice–Bob`: $\rho_{\text{raw}} = +0.921667 \rightarrow \rho_{\text{filt}} = +0.970885$ ($\Delta\rho = +0.049218$)
     - `Alice–Eve1-Alice`: $\rho_{\text{raw}} = -0.040766 \rightarrow \rho_{\text{filt}} = -0.274311$ ($\Delta\rho = -0.233545$)
     - `Bob–Eve1-Bob`: $\rho_{\text{raw}} = +0.494804 \rightarrow \rho_{\text{filt}} = +0.502861$ ($\Delta\rho = +0.008057$)
   - *Quantization results from the validation run ($N=491, W=50, \alpha=0.5$)*
     - The run produced 10 segments.
     - Each bitstream contains 982 bits with 2-bit Gray encoding and 1,964 bits with 4-bit encoding.
     - `Alice–Bob` had 76.1711% level agreement, 87.8819% 2-bit Gray KAR, and 93.9409% 4-bit KAR.
     - `Alice–Eve1-Alice` had 29.3279% level agreement, 49.7963% 2-bit Gray KAR, and 74.8982% 4-bit KAR.
     - `Bob–Eve1-Bob` had 43.7882% level agreement, 62.7291% 2-bit Gray KAR, and 81.3646% 4-bit KAR.
     - All three 4-bit codewords share the prefix `10`. These two fixed bits guarantee at least 50% bit agreement regardless of level correlation. Expressed in percentages, 4-bit KAR equals 50% plus half the 2-bit KAR. Report level agreement alongside bit agreement to show this encoding effect.


## BCH reconciliation with public syndromes

All four paths use the same binary primitive narrow-sense BCH(127,71,8) code, with designed distance 17 and a 44-column rectangular interleaver. Single-stage reconciliation takes the output of quantization or PRBS expansion. Each encoded word maps back to one of three local levels, 0, 1, or 2, represented by 00, 01, or 11, respectively. This mapping is reversible with the standard settings. The two bits per sample are ordered by sample time.

Alice writes the sequence row by row into 44 columns and reads it column by column, skipping empty cells. She groups the result into blocks of up to 127 bits and sends **one 56-bit syndrome per block**.

$$ S_i = H A_i \pmod 2. $$

$A_i$ is a column vector. Column $j$ of $H$ contains the coefficients of $x^j \bmod g(x)$, starting at degree zero. The generator polynomial is represented by the hexadecimal integer `0x195A08E5AACAFEB`. The shortened final block uses only the leading columns of $H$ that correspond to its actual length. All four paths encode the same underlying levels, so Alice sends one public transcript per session.

Bob computes bit reliabilities from his local RSSI and quantization thresholds, applies a three-state model, and runs order-two ordered-statistics decoding on the coset identified by $S_i$. After reversing the permutation, he encodes the recovered levels in the output format of each path. If a receiver obtains the invalid pair 10, it retains its observed level for that sample and flags the affected blocks. All bits count toward the KAR denominator. The evaluator compares bits with the reference offline. Both Eve observations use Alice’s public transcript. For Bob–Eve1-Bob, the initial KAR uses Bob’s bits before correction and the final KAR uses Bob’s reconciled output.

In `Data 1.xlsx`, 491 samples produce 982 canonical input bits, seven full blocks and one 93-bit block. The public message contains $8(127-71)=448$ bits, or **45.62%** of the 982 bits. This bounds the additional disclosure through the syndrome before privacy amplification. Estimating Eve’s probability of guessing the final key requires a model of her side information. Parameter selection and verification used the same synthetic recording.

Dodis, Ostrovsky, Reyzin and Smith (2008), §5, Construction 3, describe the syndrome construction. Fossorier and Lin (1995) describe ordered-statistics decoding. [SIAM Journal on Computing](https://doi.org/10.1137/060651380) · [IEEE Transactions on Information Theory](https://doi.org/10.1109/18.412683).
