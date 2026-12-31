# Softmax, entropy and uncertainty (research and paper review)

The existing sequence component's softmax and categorical cross-entropy
are now computed through a centered log-softmax. Finite extreme logits
remain stable; a mathematically nonrepresentable cross-entropy raises
rather than being silently clipped to a deceptively finite loss.
Shannon entropy H(p) = −Σ p log p (nats), and H/log(K) is a normalized
0–1 diagnostic. A high entropy indicates ambiguous distribution;
a low entropy can still mean a confidently wrong model. Temperature
does not prove calibration. SVM margins or gross expected return in bps
are never misrepresented as categorical logits.

The four-base-model stacked model and dependent meta-model report
predictive entropy for their genuine binary output probabilities, and the
equal-member mixture's normalized Jensen-Shannon disagreement (mixture
entropy less mean member entropy). Model-pool weighting reports weight
concentration entropy separately (not trading probability). The optional
unified paper runtime review only consumes explicitly supplied scope-bound
logits labelled (`nonpositive_net`, `positive_net`) for the exact
proposal. Existing numeric-forecast gates run first. Runtime temperature
remains exactly 1 until independently validated calibration is available.
The optional `require_entropy_review=True` veto rejects missing or partial
evidence, invalid semantics, high mixture entropy, disagreement or a
nonpositive predicted outcome. Example experimental ceilings are 0.8 and
0.1 respectively, **not tuned or validated thresholds**. It cannot
authorize execution or bypass independent risk, and the default protected
strategy does not adopt the optional gate. A high-confidence result never
increases position size or bypasses abstention.

## Fixed historical diagnostic

Replayed only the already selected logistic C=.01 model and its two
controls, preserving the pre-2016 training and same previously seen
2016–Dec27 2026 evaluation. 20,028 matched observations. No new model
or threshold selection. All original log-loss and Brier values unchanged.
Mean normalized entropy:
- Per-pair prior: 0.999698
- One-feature momentum: 0.998991
- Fixed logistic C=.01: 0.998898

The output distributions cluster near maximum binary uncertainty; the
fixed model still does not beat both baselines. No profitable strategy
or calibrated forecast is established. The packaged Command Center validation panel
shows the recorded mean entropy separately from the predictive evidence
gate, not as real-time model confidence.

Reproduce with the same private reference archive and frozen selection:
```
python -m scripts.entropy_diagnostics_reference --archive path/to/forex-intelligence-bot.zip --receipt docs/research/2026-12-29-fx-model-tuning-reference.json --output entropy.json
```
This is a diagnostic extension of an already seen historical reference,
not prospective data, independent new holdout or license to trade.

The Windows installer regression exposed a line-ending-dependent hash
mismatch in the packaged validation projection. Report source SHA-256 now
uses canonical LF repository text, including CRLF checkouts; a dedicated
Windows-style checkout regression fixture verifies invariant metadata.
