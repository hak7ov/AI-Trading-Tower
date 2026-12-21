"""Research-only policy for versioned strategy review, not live changes."""
from datetime import date
WINDOWS=(30,60)

def decide(version, daily_net, used_versions, candidate_versions, window=30):
    """daily_net maps distinct completed trading date strings to net P&L USD.
    The input must be untouched validation days for this exact version.
    New version starts on future dates; never reuse this holdout as validation.
    """
    if window not in WINDOWS:raise ValueError("review window must be 30 or 60 trading dates")
    days=sorted((date.fromisoformat(k),float(v)) for k,v in daily_net.items())
    if len(days)<window:return {"state":"COLLECT_MORE","dates":len(days),"required":window}
    if len(days)>window:
        raise ValueError("review required at exact window boundary")
    total=sum(v for _,v in days)
    if total>0:return {"state":"CONTINUE_RESEARCH","net":total,"version":version}
    next_version=next((v for v in candidate_versions if v not in set(used_versions)|{version}),None)
    if next_version is None:return {"state":"RESEARCH_PROPOSAL_REQUIRED","net":total}
    return {"state":"NEW_RESEARCH_VERSION","retire":version,"candidate":next_version,"validation_strictly_after":days[-1][0].isoformat(),"net":total,"execution_enabled":False}

if __name__=="__main__":
    from datetime import timedelta
    data={(date(2026,1,1)+timedelta(days=i)).isoformat():-1 for i in range(30)}
    assert decide("v1",{},[],["v2"])["state"]=="COLLECT_MORE"
    assert decide("v1",data,["v1"],["v2"])["candidate"]=="v2"
    assert decide("v1",data,["v2"],["v2"])["state"]=="RESEARCH_PROPOSAL_REQUIRED"
    print("Review policy checks passed; no live changes or review schedule enabled.")
