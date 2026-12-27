"""CLI wrapper for canonical synthetic execution diagnostic."""
import json
from ict_smc_quant.execution_diagnostic import run
if __name__ == "__main__": print(json.dumps(run(), indent=2))
