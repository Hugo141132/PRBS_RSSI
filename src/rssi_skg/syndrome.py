"""Binary BCH syndrome operations. Column j of H is x**j mod g(x), low degree first."""
import itertools
import numpy as np
from scipy.special import ndtr

INTERLEAVER_COLUMNS = 44
TRANSITION = np.array([[.85, .14, .01], [.10, .80, .10], [.01, .14, .85]])


def block_indices(length, n):
    if length <= 0:
        raise ValueError("Empty reconciliation input.")
    order = np.concatenate([np.arange(i, length, INTERLEAVER_COLUMNS)
                            for i in range(min(length, INTERLEAVER_COLUMNS))])
    return tuple(order[i:i+n] for i in range(0, length, n))


def parity_columns(n, k, generator):
    if generator.bit_length() != n - k + 1:
        raise ValueError("BCH generator degree differs from n-k.")
    value = 1
    columns = []
    for _ in range(n):
        columns.append(value)
        value <<= 1
        if value >> (n-k):
            value ^= generator
    if value != 1:
        raise ValueError("BCH generator does not divide x**n + 1.")
    return tuple(columns)


def binary_input(bits):
    if isinstance(bits, str):
        bits = np.frombuffer(bits.encode("ascii"), np.uint8).astype(int) - ord("0")
    arr = np.asarray(bits)
    if arr.ndim != 1 or not arr.size or not np.all((arr == 0) | (arr == 1)):
        raise ValueError("Expected a nonempty binary vector.")
    return arr.astype(bool)


def canonical(levels):
    levels = np.asarray(levels)
    return np.column_stack((levels == 2, levels >= 1)).ravel()


def path_levels(stream, words, local_levels=None):
    width = len(words[0])
    if not stream or len(stream) % width:
        raise ValueError("Encoded path must consist of complete sample words.")
    lookup = {word: i for i, word in enumerate(words)}
    if len(lookup) != 3:
        # A short custom PRBS word may be ambiguous. Use only this terminal's
        # own quantizer result and verify that it actually produces its stream.
        if local_levels is None or "".join(words[i] for i in local_levels) != stream:
            raise ValueError("Ambiguous path requires matching local quantizer levels.")
        return np.asarray(local_levels)
    try:
        return np.array([lookup[stream[i:i+width]] for i in range(0,len(stream),width)])
    except KeyError as exc:
        raise ValueError("Unknown word in the encoded path.") from exc


def likelihood(observed, analog):
    if not np.array_equal(np.where(analog < 0, 0, np.where(analog > 1, 2, 1)), observed):
        raise ValueError("Receiver RSSI and encoded symbols are not aligned.")
    # Use the receiver's distance from its own quantization thresholds.
    low_margin = np.where(observed == 0, np.abs(analog), -np.abs(analog))
    high_margin = np.where(observed == 2, np.abs(analog - 1), -np.abs(analog - 1))
    low = ndtr(low_margin / .6)
    high = ndtr(high_margin / .6)
    return np.stack((low, 1 - low - high, high), axis=1).clip(1e-7, 1)


def joint_llr(observed, analog):
    """Bit log-likelihood ratios from the receiver’s three-level observation model."""
    emission = likelihood(observed, analog)
    forward = np.ones_like(emission)
    backward = np.ones_like(emission)
    for i in range(1, len(forward)):
        forward[i] = (forward[i - 1] * emission[i - 1]) @ TRANSITION
        forward[i] /= forward[i].sum()
    for i in range(len(backward) - 2, -1, -1):
        backward[i] = TRANSITION @ (emission[i + 1] * backward[i + 1])
        backward[i] /= backward[i].sum()
    posterior = forward * emission * backward
    posterior /= posterior.sum(axis=1, keepdims=True)
    one = np.column_stack((posterior[:, 2], posterior[:, 1:].sum(axis=1)))
    one = one.clip(1e-12, 1 - 1e-12)
    return np.log((1 - one) / one).ravel()


def syndrome(bits, cols):
    value = 0
    for i in np.flatnonzero(bits):
        value ^= cols[i]
    return value


def osd2(target, cols, llr):
    """Order-two ordered-statistics decoding for the given BCH coset."""
    hard = llr < 0
    costs = np.abs(llr)
    pivots = {}
    basis = []
    free = []
    representations = []

    def eliminate(value):
        mask = 0
        while value:
            pivot = pivots.get(value.bit_length())
            if pivot is None:
                break
            value ^= pivot[0]
            mask ^= pivot[1]
        return value, mask

    for index in np.argsort(costs, kind="stable"):
        residue, mask = eliminate(cols[index])
        if residue:
            pivots[residue.bit_length()] = (residue, mask ^ (1 << len(basis)))
            basis.append(index)
        else:
            free.append(index)
            representations.append(mask)

    residue, base = eliminate(target ^ syndrome(hard, cols))
    if residue:
        raise ValueError("Inconsistent syndrome on a shortened block.")
    # Enumerate zero, one or two flips outside the parity basis.
    pairs = np.array(list(itertools.combinations(range(len(free)), 2)), int).reshape(-1, 2)
    masks = [base] + [base ^ mask for mask in representations]
    masks.extend(base ^ representations[i] ^ representations[j] for i, j in pairs)
    width = (len(basis) + 7) // 8
    buf = b"".join(mask.to_bytes(width, "little") for mask in masks)
    packed = np.frombuffer(buf, np.uint8).reshape(-1, width)
    flips = np.unpackbits(packed, axis=1, bitorder="little")[:, :len(basis)]
    scores = np.einsum("ij,j->i", flips, costs[basis], optimize=False)
    free = np.asarray(free, dtype=int)
    offset = 1 + len(free)
    scores[1:offset] += costs[free]
    scores[offset:] += costs[free[pairs]].sum(axis=1)
    best = int(scores.argmin())
    estimate = hard.copy()
    estimate[basis] ^= flips[best].astype(bool)
    if 0 < best < offset:
        estimate[free[best - 1]] ^= True
    elif best >= offset:
        estimate[free[pairs[best - offset]]] ^= True
    if syndrome(estimate, cols) != target:
        raise RuntimeError("Recovered candidate failed its syndrome check.")
    return estimate


