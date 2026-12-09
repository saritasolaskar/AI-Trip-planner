"""Probability calibration and the High-risk decision rule, shared by finalml.py (training)
and api.py (serving) so both always make the same decision."""
import numpy as np


def calibrate(P, temperature):
    """Temperature scaling: softens (T>1) or sharpens (T<1) probabilities. Keeps the ranking."""
    P = np.clip(np.asarray(P, dtype=float), 1e-9, 1.0)
    Q = P ** (1.0 / temperature)
    return Q / Q.sum(axis=1, keepdims=True)


def decide(P, classes, high_threshold):
    """Class index per row. 'High' is chosen whenever its calibrated probability reaches the
    threshold (so rare High months are not missed); otherwise the most likely other class."""
    classes = list(classes)
    hi = classes.index("High")
    out = []
    for row in np.asarray(P):
        if row[hi] >= high_threshold:
            out.append(hi)
        else:
            masked = row.copy()
            masked[hi] = -1.0
            out.append(int(masked.argmax()))
    return np.array(out)
