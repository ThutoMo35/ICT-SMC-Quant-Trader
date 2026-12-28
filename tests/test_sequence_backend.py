from datetime import datetime, timezone, timedelta
import math
import pytest
from ict_smc_quant import sequence_backend as sb
from ict_smc_quant.neural_ecosystem import NeuralModelRegistry, ModelStage, ARCHITECTURES

T=datetime(2026,12,28,tzinfo=timezone.utc)

def example(i, window):
    times=tuple(T+timedelta(minutes=i-window+j+1) for j in range(window))
    values=tuple((math.sin((i-window+j)/7), math.cos((i-window+j)/7)) for j in range(window))
    return sb.SequenceExample(values,times,math.sin(i/7),times[-1]+timedelta(minutes=1))

def cfg(architecture="gru",window=8):
    return sb.SequenceConfig(architecture, window, 2, 8, 2, 4, .001, 17, 2)

def fit(c, rows=None, registry=None):
    return sb.fit_sequence(rows or [example(i,c.window) for i in range(20,36)],
                           c, cutoff=T+timedelta(minutes=40), model_id=c.architecture+"-base",
                           version="v1", feature_schema_version="fixture-v1",registry=registry)

def test_canonical_configs():
    assert cfg("gated_recurrent_unit").architecture=="gru"
    assert sb.SequenceConfig(window=512).architecture in ARCHITECTURES
    for unsupported in ("dqn","quantum_hybrid"):
        with pytest.raises(ValueError,match="no implemented"):
            cfg(unsupported)
    for invalid in (0,513):
        with pytest.raises(ValueError):
            cfg(window=invalid)

def test_future_labels_fail_before_torch_import(monkeypatch):
    monkeypatch.setattr(sb,"_torch",lambda:pytest.fail("must reject invalid data first"))
    c=cfg()
    with pytest.raises(ValueError,match="unavailable"):
        fit(c,[example(20,c.window),example(42,c.window)])
    with pytest.raises(ValueError,match="chronological"):
        fit(c,[example(20,c.window),example(20,c.window)])

def test_resource_defers_before_import(monkeypatch):
    monkeypatch.setattr(sb,"budget",lambda p:dict(training_allowed=False,memory_bytes=0))
    monkeypatch.setattr(sb,"_torch",lambda:pytest.fail("must defer before runtime"))
    with pytest.raises(sb.SequenceBackendUnavailable,match="resource guard"):
        fit(cfg())

def test_optional_runtime_absent(monkeypatch):
    import builtins
    orig=builtins.__import__
    def imp(name,*args,**kw):
        if name=="torch":raise ImportError("simulated absence")
        return orig(name,*args,**kw)
    monkeypatch.setattr(builtins,"__import__",imp)
    with pytest.raises(sb.SequenceBackendUnavailable,match="not installed"):
        sb._torch()

@pytest.mark.parametrize("architecture,window",[("gru",128),("lstm",8),("cnn",8)])
def test_cpu_fit_and_chronological_eval(architecture,window):
    torch=pytest.importorskip("torch")
    c=cfg(architecture,window)
    reg=NeuralModelRegistry()
    model=fit(c,registry=reg)
    assert model.card.stage==ModelStage.TRAINED and reg.get(model.card.model_id)==model.card
    assert len(model.card.weights_digest)==64 and not model.execution_authorized
    assert all(p.device.type=="cpu" for p in model.model.parameters())
    with pytest.raises(ValueError,match="purge failed"):
        sb.evaluate_sequence(model,[example(i,window) for i in (35,36)],cutoff=T+timedelta(minutes=50))
    out=sb.evaluate_sequence(model,[example(i,window) for i in range(41,45)],cutoff=T+timedelta(minutes=50))
    assert out["n"]==4 and math.isfinite(out["mae"]) and not out["execution_authorized"]

def test_lora_freezes_base_and_links_challenger():
    torch=pytest.importorskip("torch")
    c=cfg()
    reg=NeuralModelRegistry()
    base=fit(c,registry=reg)
    base_state={k:v.clone() for k,v in base.model.state_dict().items()}
    adapt=sb.fit_lora(base,[example(i,c.window) for i in range(41,53)],
                      cutoff=T+timedelta(minutes=55),model_id="gru-lora",
                      version="v1",registry=reg)
    for name,param in adapt.model.named_parameters():
        assert param.requires_grad==name.startswith("adapter_")
    for k,v in base_state.items():
        assert torch.equal(base.model.state_dict()[k],v)
        assert torch.equal(adapt.model.state_dict()[k],v)
    assert adapt.card.weights_digest!=base.card.weights_digest
    assert reg.links("gru-lora")[0].relation=="challenger_of"
    assert torch.equal(base.center,adapt.center)
    out=sb.evaluate_sequence(adapt,[example(i,c.window) for i in range(56,60)],cutoff=T+timedelta(minutes=61))
    assert out["research_only"] and not out["execution_authorized"]
    adapt.center[0]+=1
    with pytest.raises(ValueError,match="digest mismatch"):
        sb.evaluate_sequence(adapt,[example(i,c.window) for i in range(56,60)],cutoff=T+timedelta(minutes=61))
