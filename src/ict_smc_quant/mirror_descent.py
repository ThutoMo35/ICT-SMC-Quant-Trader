"""Shadow-only online expert weighting on a probability simplex."""
from math import exp, log, isfinite, fsum

def update(weights, losses, *, eta=.1, exploration=.01, clip=1.0):
    w=list(weights); g=list(losses)
    if not w or len(w)!=len(g) or not all(isfinite(x) and x>0 for x in w):
        raise ValueError("positive aligned weights required")
    if not all(isfinite(x) for x in g) or not (0<eta<=1 and 0<=exploration<1 and 0<clip<=100):
        raise ValueError("invalid optimizer inputs")
    total=fsum(w)
    logits=[log(x/total)-eta*max(-clip,min(clip,y)) for x,y in zip(w,g)]
    m=max(logits); z=[exp(x-m) for x in logits]; s=fsum(z)
    return [(1-exploration)*x/s+exploration/len(w) for x in z]

def replay(loss_rows, *, eta=.1, exploration=.01):
    """Score each resolved round using weights fixed before its observation."""
    rows=[list(r) for r in loss_rows]
    if not rows or not rows[0]: raise ValueError("empty replay")
    n=len(rows[0]); w=[1/n]*n; history=[]; cumulative=[0.0]*n; loss=0.
    for row in rows:
        next_w=update(w,row,eta=eta,exploration=exploration)
        loss+=fsum(x*y for x,y in zip(w,row))
        cumulative=[x+y for x,y in zip(cumulative,row)]
        history.append(dict(weights_before=w,weights_after=next_w,cumulative_loss=loss))
        w=next_w
    return dict(weights=w,history=history,regret=loss-min(cumulative),
                execution_authorized=False)
