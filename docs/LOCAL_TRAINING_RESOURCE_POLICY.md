# CPU-first optimization and fine-tuning on local workstations

For a typical 16 GiB RAM / 16-logical-thread Windows laptop with integrated
graphics, use an incremental CPU workflow rather than launching hundreds of
neural networks simultaneously. Shared graphics memory is system RAM, not
dedicated VRAM. The built-in scikit-learn models train on CPU; a GPU driver or
DirectX support does not establish a supported ML back end.

## Live, non-identifying resource preflight
Run from the installed Python environment:

```powershell
python -m ict_smc_quant.hardware_profile --workspace D:\
```

Choose an existing volume or workspace directory. The detector checks available
physical RAM, CPU affinity/cgroup limits where exposed, and minimum free disk
space across the workspace, temporary volume and configured persistent data/model
directories. It does not create a directory, gather hardware identifiers,
read user contents or transmit information. Use `--probe-accelerator` only
if an installed and trusted ML runtime is to be queried explicitly. The default
does not import torch and does not require GPU dependencies.

Example for 8 GiB currently **available** RAM and a 16-thread processor:
four worker ceiling, 2 GiB advisory training memory budget, 64-example batch
ceiling, one coordinator job. With less than 6 GiB available RAM, worker ceiling
drops to two. Below 3 GiB available RAM, training defers. Unknown RAM or disk
capacity defers rather than assuming it is safe. Scratch budget is at most
512 MiB and no more than one quarter of free disk above a 2 GiB reserve;
less than 64 MiB scratch defers. The 2 GiB reserve is an operational floor for
small diagnostics, not an adequate disk provisioning target for multi-year tick
archives. For large datasets, pre-allocate far more free space, and choose a
separate persistent data/model volume instead of filling the system drive.

Existing model factories use the worker cap; bounded MLP code now honors
batch allocation. Existing task manager serializes local diagnostic jobs;
SystemTrainer also rejects concurrent requests within each coordinator and
refreshes resource checks before optimization and validation. Multi-instrument
session ablation checks capacity again before each asset. These are cooperative
ceilings, not an operating-system-enforced memory quota or a cross-process
global lock. They do not pause market ingestion, alter risk policy, modify
account credentials, or authorize execution.

## Recommended training order
1. Keep data on the larger SSD volume selected in ICT-SMC setup. Preserve
   version-independent model/data directories and clean release rollback.
2. Start with the existing regularized logistic, tree/forest and small MLP
   baselines. Train one model/asset at a time; use closed-data feature caches,
   blocked/chronological validation and immutable configuration receipts.
3. Do not install a GPU stack or run all 158 catalogued architecture
   specifications. A catalogue entry is not a trained model. Select a small
   evidence-backed candidate and use a bounded independent trial budget.
4. Only after model validation passes, freeze the base model and tune the
   meta-combiner; then evaluate risk and friction independently. The
   end-to-end four-stage optimization, final untouched holdout and prospective
   demo gates are separate work and are not certified by this resource policy.
5. Actual sustained local CPU temperature, disk throughput, memory pressure,
   training duration and concurrent MT5/UI responsiveness must be observed
   on the real Windows workstation. A cloud benchmark is not a local
   commissioning test.

No risk-authority changes, live orders, automatic GPU installation, mass
parallel training or personal diagnostic report redistribution.

## Minimal training benchmark (2026-12-28)
Cloud CPU, same existing bundled BTC M15 historical development fixture,
11,136 bars, six chronological folds, two MLP epochs per fold. Batch ceiling
64, worker ceiling 4; measured 1.571 seconds end-to-end and 164.66 MiB
peak process RSS (Linux resource measurement). The trainer completed in
research-only mode. This demonstrates the lightweight path runs under the
new limiter; neither the laptop's speed, a full training workload, nor
profitability was established.
