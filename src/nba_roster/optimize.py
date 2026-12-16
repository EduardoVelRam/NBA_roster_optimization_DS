import numpy as np
import pandas as pd
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import lil_matrix
from .config import POSITIONS


def eligible(position):
    # Posiciones genéricas se expanden conservando el rol declarado.
    mapping={'G':{'PG','SG'},'F':{'SF','PF'},'C':{'C'},**{s:{s} for s in POSITIONS}}
    return set().union(*(mapping.get(s,set()) for s in str(position).upper().replace('/','-').split('-')))


def solve_roster(players, contracts, budget, size=15, future_budgets=None, locks=(),
                 max_imports=None, team=None, strategy='contender', minutes_cap=36,
                 min_available=8, exclude_unknown=False, fixed_roster=False):
    p=players.copy().reset_index(drop=True)
    if not fixed_roster:
        p=p[p.salary_m.gt(0)&~p.two_way].reset_index(drop=True)
    if exclude_unknown and not fixed_roster:
        p=p[~p.status.isin(['unknown','not_listed'])].reset_index(drop=True)
    n=len(p); future_budgets=future_budgets or {}; locks=set(locks)
    if not n or not locks.issubset(set(p.player_id)):
        return {'ok':False,'message':'No eligible candidates or locked players are missing.'}
    # Variables: selección binaria, minutos por posición (enteros), titular por posición (binaria).
    N=11*n; lower=np.zeros(N); upper=np.ones(N); upper[n:6*n]=minutes_cap
    integrality=np.ones(N); c=np.zeros(N); rows=[]; lo=[]; hi=[]
    def row(co, a=-np.inf,b=np.inf):
        rows.append(co);lo.append(a);hi.append(b)
    def m(i,j):return n+5*i+j
    def z(i,j):return 6*n+5*i+j
    score=p.projected_impact.to_numpy(float); avail=p.availability.to_numpy(float)
    age=p.age.fillna(27).to_numpy(float)
    for i,r in p.iterrows():
        # Los jugadores lesionados conservan su coste pero no pueden jugar.
        if fixed_roster or r.player_id in locks: lower[i]=1
        if strategy=='rebuild': c[i]=-.20*(score[i]+2)-.30*max(0,27-age[i])
        else: c[i]=-.15*(score[i]+2)*avail[i]
        for j,pos in enumerate(POSITIONS):
            if pos not in eligible(r.position) or avail[i]==0:
                upper[m(i,j)]=upper[z(i,j)]=0
            c[m(i,j)]=-((score[i]+2)*avail[i])/48
            c[z(i,j)]=-.02*score[i]*avail[i]
            row({z(i,j):1,m(i,j):-1},b=0)
        row({**{m(i,j):1 for j in range(5)},i:-minutes_cap},b=0)
        row({**{z(i,j):1 for j in range(5)},i:-1},b=0)
        # Si juega todo el partido debe estar en el quinteto inicial.
        row({**{m(i,j):1 for j in range(5)},**{z(i,j):-1 for j in range(5)}},b=47)
    row({i:1 for i in range(n)},a=n if fixed_roster else size,b=n if fixed_roster else size)
    if not fixed_roster:
        row({i:float(p.salary_m.iloc[i]) for i in range(n)},b=budget)
        for year, limit in future_budgets.items():
            f=contracts[contracts.year==year].set_index('player_id').salary_m
            values=p.player_id.map(f)
            for i in np.flatnonzero(values.isna()):upper[i]=0
            row({i:float(v) for i,v in enumerate(values.fillna(0))},b=limit)
        if max_imports is not None:row({i:1 for i in range(n) if p.team.iloc[i]!=team},b=max_imports)
    row({i:1 for i in range(n) if avail[i]>0},a=min_available)
    for j in range(5):
        row({m(i,j):1 for i in range(n)},a=48,b=48)
        row({z(i,j):1 for i in range(n)},a=1,b=1)
    if np.any(lower>upper):return {'ok':False,'message':'Locked player has incomplete future contracts.'}
    A=lil_matrix((len(rows),N))
    for k,co in enumerate(rows):
        for idx,v in co.items():A[k,idx]=v
    res=milp(c,integrality=integrality,bounds=Bounds(lower,upper),constraints=LinearConstraint(A.tocsr(),lo,hi),
             options={'time_limit':30,'mip_rel_gap':.01})
    if res.x is None:return {'ok':False,'message':f'No feasible solution: {res.message}'}
    x=np.rint(res.x).astype(int)
    # Verificación explícita de factibilidad antes de publicar una solución incumbente.
    ax=A@x
    if np.any(ax<np.array(lo)-1e-5) or np.any(ax>np.array(hi)+1e-5) or np.any(x<lower-1e-5) or np.any(x>upper+1e-5):
        return {'ok':False,'message':'Solver returned an invalid incumbent.'}
    p['rotation_minutes']=x[n:6*n].reshape(n,5).sum(axis=1)
    p['starter_position']=[' / '.join(POSITIONS[j] for j in range(5) if x[z(i,j)]) for i in range(n)]
    for j,pos in enumerate(POSITIONS):p[f'min_{pos}']=x[n:6*n].reshape(n,5)[:,j]
    selected=p[x[:n]==1].copy().sort_values('rotation_minutes',ascending=False)
    return {'ok':True,'roster':selected,'objective':float(-res.fun),'status':str(res.message),
            'gap':getattr(res,'mip_gap',None),'rotation_impact':float((selected.rotation_minutes*selected.projected_impact*selected.availability).sum()/48)}


def rotation_schedule(roster):
    """Descompone los minutos por posición en quintetos simultáneos factibles."""
    from scipy.optimize import linear_sum_assignment
    p=roster.reset_index(drop=True); remaining=p[[f'min_{s}' for s in POSITIONS]].to_numpy(int).copy()
    lineups=[]
    first=[int(np.flatnonzero(p.starter_position.eq(pos))[0]) for pos in POSITIONS]
    for minute in range(48):
        if minute==0: selected=first
        else:
            # Un jugador con tantos minutos pendientes como minutos de partido debe jugar ahora.
            mandatory=remaining.sum(axis=1)==48-minute
            weights=remaining.astype(float)+mandatory[:,None]*10000
            weights[remaining==0]=-1e9
            ii,jj=linear_sum_assignment(weights,maximize=True)
            selected=[int(ii[np.where(jj==j)[0][0]]) for j in range(5)]
        if len(set(selected))!=5 or any(remaining[i,j]<=0 for j,i in enumerate(selected)):
            raise RuntimeError('Unable to decompose rotation.')
        for j,i in enumerate(selected):remaining[i,j]-=1
        lineups.append(tuple(p.name.iloc[i] for i in selected))
    if remaining.any():raise RuntimeError('Rotation decomposition is incomplete.')
    out=[]
    for minute, lineup in enumerate(lineups):
        if out and out[-1]['lineup']==lineup:out[-1]['end']=minute+1
        else:out.append({'start':minute,'end':minute+1,'lineup':lineup})
    return pd.DataFrame([{'Start minute':r['start'],'End minute':r['end'],**dict(zip(POSITIONS,r['lineup']))} for r in out])
