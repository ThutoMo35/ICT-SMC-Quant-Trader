"""Bounded numerical CPU research prototypes, not trading agents.

Exact two-qubit classical simulation does not imply quantum advantage.
DQN accepts explicit simulator-attested batches after numerical validation;
an attestation string is not independent provenance verification. No policy
dispatch, broker connection, order interface, sizing or live/replay training.
"""
from dataclasses import dataclass
from math import pi
import numpy as np

VERSION = "quantum-dqn-research-v1"
MAX_BATCH = 256
MAX_FEATURES = 32
MAX_HIDDEN = 64
MAX_ACTIONS = 8
_CNOT = np.array([[1,0,0,0],[0,1,0,0],[0,0,0,1],[0,0,1,0]], dtype=complex)
_OBSERVABLES = np.array([[1,1,-1,-1],[1,-1,1,-1],[1,-1,-1,1]], dtype=float)


def _real_array(values, shape, name, bound):
    raw = np.asarray(values)
    if raw.dtype.kind not in "iuf":
        raise ValueError(f"{name}: real numeric array required")
    a = np.asarray(raw, dtype=float)
    if (a.shape != shape or not np.isfinite(a).all()
            or np.max(np.abs(a), initial=0.) > bound):
        raise ValueError(f"{name}: invalid shape, nonfinite or outside bound")
    return a


def _ry(a):
    c, s = np.cos(a/2), np.sin(a/2)
    return np.array([[c,-s],[s,c]],complex)


def _rz(a):
    return np.diag([np.exp(-.5j*a), np.exp(.5j*a)])


def qnn_statevector(features, angles):
    """RY-encode two inputs, entangle with CNOT, apply trainable RZ/RY gates.
    Qubit ordering is |q0 q1> with q0 as most-significant bit.
    Inputs in [-2pi,2pi], angles in [-4pi,4pi]. Returned vector is exact
    small-state classical simulation (up to floating-point roundoff).
    """
    x = _real_array(features,(2,),"quantum features",2*pi)
    theta = _real_array(angles,(4,),"quantum angles",4*pi)
    zero = np.array([1,0,0,0],complex)
    state = np.kron(_ry(x[0]),_ry(x[1])) @ zero
    state = _CNOT @ state
    state = np.kron(_rz(theta[0]),_rz(theta[1])) @ state
    state = np.kron(_ry(theta[2]),_ry(theta[3])) @ state
    if not np.isclose(np.vdot(state,state).real,1.,atol=1e-12,rtol=0):
        raise ArithmeticError("state normalization failed")
    return state


def qnn_expectations(features, angles):
    """Three measured Pauli-Z expectations: Z0, Z1 and Z0Z1."""
    p = np.abs(qnn_statevector(features,angles))**2
    return np.clip(_OBSERVABLES @ p,-1.,1.)


def qnn_supervised_step(features, targets, angles, *, learning_rate=.01):
    """One parameter-shift MSE step, bounded to at most 128 samples.
    Intended solely for mathematical/simulator experiments; targets are
    bounded synthetic scalar values, not returns or trading recommendations.
    """
    x0 = np.asarray(features)
    if x0.ndim != 2 or not 1<=len(x0)<=128:
        raise ValueError("QNN requires 1–128 rows")
    x = _real_array(x0,(len(x0),2),"QNN batch features",2*pi)
    y = _real_array(targets,(len(x),),"QNN targets",1.)
    theta = _real_array(angles,(4,),"quantum angles",pi)
    if isinstance(learning_rate,(bool,np.bool_)) or not np.isfinite(learning_rate) or not 0<learning_rate<=.05:
        raise ValueError("learning rate outside bounded range")
    def pred(a):
        # Joint Z readout makes entanglement-dependent effects observable.
        return np.asarray([qnn_expectations(row,a)[2] for row in x])
    before = pred(theta)
    grad = np.zeros(4)
    for j in range(4):
        shift = np.zeros(4); shift[j]=pi/2
        dy = (pred(theta+shift)-pred(theta-shift))/2
        grad[j] = np.mean(2*(before-y)*dy)
    after_theta = (theta-learning_rate*grad+pi)%(2*pi)-pi
    after = pred(after_theta)
    return {"angles": after_theta, "gradient": grad,
            "loss_before": float(np.mean((before-y)**2)),
            "loss_after": float(np.mean((after-y)**2)),
            "execution_authorized":False,"promotion_allowed":False,
            "scope": "one mathematical supervised step; no quantum advantage or predictive claim"}


@dataclass(frozen=True)
class DQNWeights:
    input_hidden: np.ndarray
    hidden_bias: np.ndarray
    hidden_output: np.ndarray
    output_bias: np.ndarray


def _network(weights):
    if not isinstance(weights,DQNWeights):
        raise ValueError("explicit DQNWeights required")
    wi0, wo0 = np.asarray(weights.input_hidden),np.asarray(weights.hidden_output)
    if wi0.ndim != 2 or wo0.ndim != 2:
        raise ValueError("DQN weight dimensions")
    d,h = wi0.shape; h2,a = wo0.shape
    if not (1<=d<=MAX_FEATURES and 1<=h<=MAX_HIDDEN and h==h2 and 2<=a<=MAX_ACTIONS):
        raise ValueError("DQN dimensions outside CPU bounds")
    return (_real_array(wi0,(d,h),"input_hidden",1000.),
            _real_array(weights.hidden_bias,(h,),"hidden_bias",1000.),
            _real_array(wo0,(h,a),"hidden_output",1000.),
            _real_array(weights.output_bias,(a,),"output_bias",1000.))


def initial_dqn_weights(input_dim, hidden_dim, action_count, *, seed=17):
    dims=(input_dim,hidden_dim,action_count)
    if any(type(v) is not int for v in dims) or not (1<=input_dim<=MAX_FEATURES and
            1<=hidden_dim<=MAX_HIDDEN and 2<=action_count<=MAX_ACTIONS):
        raise ValueError("bounded integer DQN dimensions required")
    rng=np.random.default_rng(seed)
    return DQNWeights(rng.normal(0,.1,(input_dim,hidden_dim)),np.zeros(hidden_dim),
                      rng.normal(0,.1,(hidden_dim,action_count)),np.zeros(action_count))


@dataclass(frozen=True)
class SimulatorTransitionBatch:
    """Explicit already-produced simulator transition batch; no acquisition.
    The simulator and validation IDs are caller attestations, not proof of
    provenance. No validated market simulator transitions were supplied.
    """
    state: np.ndarray
    action: np.ndarray
    reward: np.ndarray
    next_state: np.ndarray
    done: np.ndarray
    simulator_id: str
    validation_id: str
    source: str = "validated_simulator"


def _transitions(batch, d, a):
    if not isinstance(batch,SimulatorTransitionBatch) or batch.source not in ("validated_simulator","synthetic_test_fixture"):
        raise ValueError("explicit attested simulator batch required")
    if any(not isinstance(v,str) or not v.strip() or len(v)>128 for v in (batch.simulator_id,batch.validation_id)):
        raise ValueError("simulator and validation identifiers required")
    s0=np.asarray(batch.state)
    if s0.ndim!=2 or not 1<=len(s0)<=MAX_BATCH:
        raise ValueError("transition batch outside bounds")
    n=len(s0)
    s=_real_array(s0,(n,d),"state",1000.)
    ns=_real_array(batch.next_state,(n,d),"next_state",1000.)
    r=_real_array(batch.reward,(n,),"reward",1000.)
    ac=np.asarray(batch.action)
    if ac.shape!=(n,) or ac.dtype.kind not in "iu" or (ac<0).any() or (ac>=a).any():
        raise ValueError("actions require valid integer indexes")
    done=np.asarray(batch.done)
    if done.shape!=(n,) or done.dtype.kind!="b":
        raise ValueError("terminal flags must be boolean")
    return s,ac,r,ns,done


def _forward(state,network):
    wi,bi,wo,bo=network
    z=state@wi+bi
    h=np.maximum(z,0.)
    return z,h,h@wo+bo


def dqn_td_step(online_weights,target_weights,batch,*,gamma=.95,learning_rate=.001):
    """One bounded online MLP Bellman TD/HUBER step against fixed target net.
    Targets: r + gamma * (not done) * max Q_target(next_state). Targets
    are never differentiated. Returned weights are for offline research only.
    No action selection, policy deployment, environment interaction, reward
    generation, scheduling or continuous learning activation.
    """
    if (isinstance(gamma,(bool,np.bool_)) or not np.isfinite(gamma) or not 0<=gamma<=1
            or isinstance(learning_rate,(bool,np.bool_)) or not np.isfinite(learning_rate)
            or not 0<learning_rate<=.01):
        raise ValueError("invalid bounded Bellman coefficients")
    on,tar=_network(online_weights),_network(target_weights)
    if any(u.shape!=v.shape for u,v in zip(on,tar)):
        raise ValueError("online/target architecture mismatch")
    d=on[0].shape[0];a=on[2].shape[1]
    s,ac,r,ns,done=_transitions(batch,d,a);n=len(s)
    z,h,q=_forward(s,on)
    _,_,nq=_forward(ns,tar)
    target=r+gamma*np.where(done,0.,nq.max(axis=1))
    predicted=q[np.arange(n),ac];error=predicted-target
    def huber(e):
        u=np.abs(e);return float(np.mean(np.where(u<=1,.5*u*u,u-.5)))
    dq=np.zeros_like(q);dq[np.arange(n),ac]=np.clip(error,-1,1)/n
    gh=dq@on[2].T*(z>0)
    grad=(s.T@gh,gh.sum(0),h.T@dq,dq.sum(0))
    norm=float(np.sqrt(sum(np.sum(g*g) for g in grad)))
    alpha=min(1.,10./norm) if norm else 1.
    updated=DQNWeights(*(np.clip(w-learning_rate*alpha*g,-1000.,1000.) for w,g in zip(on,grad)))
    _,_,newq=_forward(s,_network(updated))
    return {"weights":updated,"targets":target.copy(),"predicted_before":predicted.copy(),
            "loss_before":huber(error),"loss_after":huber(newq[np.arange(n),ac]-target),
            "gradient_norm":norm,"gradient_scale":alpha,"sample_count":n,
            "execution_authorized":False,"promotion_allowed":False,
            "source":batch.source,"simulator_id":batch.simulator_id,"validation_id":batch.validation_id,
            "scope":"simulator-attested numerical TD step; provenance not independently verified; no trading or predictive claim"}
