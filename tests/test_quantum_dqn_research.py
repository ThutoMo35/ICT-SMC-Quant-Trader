import unittest
import pytest
np=pytest.importorskip("numpy")
from ict_smc_quant.quantum_dqn_research import *

class ResearchTests(unittest.TestCase):
    def test_known_basis_and_bell_states(self):
        np.testing.assert_allclose(qnn_statevector([0,0],[0]*4),[1,0,0,0],atol=1e-12)
        np.testing.assert_allclose(qnn_expectations([0,0],[0]*4),[1,1,1],atol=1e-12)
        np.testing.assert_allclose(qnn_statevector([np.pi/2,0],[0]*4),
                                   np.array([1,0,0,1])/np.sqrt(2),atol=1e-12)
        np.testing.assert_allclose(qnn_expectations([np.pi/2,0],[0]*4),[0,0,1],atol=1e-12)
    def test_qnn_parameter_shift_and_loss(self):
        x=[[.3,.5],[.8,-.6]];y=np.array([.4,-.2]);theta=np.array([.2,.3,.7,-.3])
        def loss(a):return np.mean((np.array([qnn_expectations(v,a)[2] for v in x])-y)**2)
        r=qnn_supervised_step(x,y,theta)
        numerical=[]
        for i in range(4):
            shift=np.zeros(4);shift[i]=1e-5
            numerical.append((loss(theta+shift)-loss(theta-shift))/2e-5)
        np.testing.assert_allclose(r['gradient'],numerical,atol=1e-8)
        self.assertLess(r['loss_after'],r['loss_before'])
    def test_qnn_reject_invalid(self):
        for x in ([0,np.nan],[0,np.inf],[0,100],['1',0],[0]):
            with self.assertRaises(ValueError):qnn_statevector(x,[0]*4)
        with self.assertRaises(ValueError):qnn_supervised_step([[0,0]]*129,[0]*129,[0]*4)
    def fixture(self,done=None,actions=None,source="synthetic_test_fixture"):
        return SimulatorTransitionBatch(np.array([[1.],[2.]]),np.array([0,1] if actions is None else actions),
            np.array([1.,2.]),np.array([[3.],[4.]]),np.array([True,False] if done is None else done),
            "unit-test-simulator","fixture-v1",source)
    def test_dqn_terminal_mask_and_fixed_target(self):
        online=DQNWeights(np.array([[1.]]),np.array([0.]),np.array([[0.,0.]]),np.array([0.,0.]))
        target=DQNWeights(np.array([[1.]]),np.array([0.]),np.array([[1.,2.]]),np.array([0.,0.]))
        old=target.hidden_output.copy()
        r=dqn_td_step(online,target,self.fixture(),gamma=.5)
        np.testing.assert_allclose(r["targets"],[1.,6.]) # terminal first, nonterminal 2+.5*8
        np.testing.assert_allclose(target.hidden_output,old)
        np.testing.assert_allclose(online.hidden_output,[[0.,0.]])
        self.assertLess(r["loss_after"],r["loss_before"])
    def test_dqn_validation_and_determinism(self):
        w=initial_dqn_weights(1,8,2)
        t=initial_dqn_weights(1,8,2,seed=19)
        one=dqn_td_step(w,t,self.fixture());two=dqn_td_step(w,t,self.fixture())
        np.testing.assert_allclose(one["weights"].hidden_output,two["weights"].hidden_output)
        for b in [self.fixture(done=[0,1]),self.fixture(actions=[0,3]),self.fixture(actions=[0.,1.]),self.fixture(source="live")]:
            with self.assertRaises(ValueError):dqn_td_step(w,t,b)
        bad=self.fixture();object.__setattr__(bad,"reward",np.array([np.nan,2.]))
        with self.assertRaises(ValueError):dqn_td_step(w,t,bad)

if __name__=="__main__": unittest.main()
