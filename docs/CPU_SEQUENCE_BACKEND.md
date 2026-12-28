# Optional CPU sequence research backend

The canonical architecture catalogue already contains GRU, LSTM, CNN,
DQN and quantum_hybrid. The optional sequence backend implements only
the first three. Long-window GRU is the same GRU architecture with an
explicit bounded window (2–512). CNN uses unpadded 1D convolution and ReLU
on the historical prefix. The recurrent encoders are unidirectional.

Base models predict a scalar target in research, not positions, confidence,
or live orders. Inputs must already be derived from validated point-in-time
data; the backend verifies declared availability chronology, strict
decision chronology and label maturity, not the external source itself.
Only train-fitted scaling and development mean baseline are reused for
adapter tuning and later evaluation. Evaluation decisions must occur strictly
after the last training/adaptation label matured. An immutable registry card
records the dataset digest and a combined weights/scaler/baseline digest;
the stage is TRAINED, not VALIDATED or APPROVED.

LoRA freezes the base encoder, projection, head and normalization. It
adds a trainable low-rank A/B update to the hidden projection, zero-initialized
B, and records a challenger-of link in the existing registry when supplied.
The final holdout must be reserved independently and not used for candidate
selection.

CPU-only, lazy PyTorch import. The normal installation remains unchanged.
Use a separately approved, vulnerability-audited compatible CPU PyTorch
installation for this optional research path. Verification here used
2.9.1+cpu from the official CPU wheel index in a separate temporary target,
not the system Python environment. Resource checks run before importing
PyTorch, during epoch boundaries and on evaluation. Hard configuration
bounds and single-process exclusion are cooperative limits, not hardware
quota or global process controls.

DQN and QNN are outside this backend. Separate numerical prototypes in
quantum_dqn_research.py do not establish policy validation or a financial
classical-simulation benchmark; realistic simulator evidence remains required. No claims of quantum
computation. No automatic model deployment, position sizing or execution
authority is exposed.

Run sequence tests in an approved CPU torch environment:

```
python -m pytest -q tests/test_sequence_backend.py
```

Without torch, four non-runtime cases remain runnable, and the four
runtime-dependent model tests skip explicitly. Synthetic fixtures test
training functionality, not financial profitability or actual broker
integration.
