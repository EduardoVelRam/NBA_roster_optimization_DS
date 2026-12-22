import numpy as np
import pandas as pd
from .config import STATUS


def value_players(players, cap):
    p=players.copy()
    for col in ['salary_m','age','minutes','epm','prior_epm','bpm','vorp','ws','net_rating']:
        p[col]=pd.to_numeric(p[col],errors='coerce')
    # EPM actual se contrae hacia el EPM previo según minutos observados.
    epm=pd.to_numeric(p.epm,errors='coerce'); bpm=pd.to_numeric(p.bpm,errors='coerce')
    prior=pd.to_numeric(p.prior_epm,errors='coerce')
    current=epm.combine_first(bpm); prior=prior.fillna(0.)
    weight=p.minutes.fillna(0).clip(lower=0)/(p.minutes.fillna(0).clip(lower=0)+750)
    p['impact_basis']=np.select([epm.notna(),bpm.notna(),p.prior_epm.notna()],['EPM','BPM fallback','Prior EPM'],default='Replacement assumption')
    p['projected_impact']=current.fillna(prior)*weight + prior*(1-weight)
    # No se presenta como una predicción calibrada de victorias.
    p['availability']=p.status.map(STATUS).fillna(.5)
    p['expected_impact']=(p.projected_impact+2).clip(lower=0)*p.availability
    p['impact_per_m']=p.expected_impact/p.salary_m.where(p.salary_m>0)
    p['cap_pct']=100*p.salary_m/cap
    valid=p.salary_m.gt(0)&~p.two_way
    # Referencia descriptiva de mercado, no estimación causal ni valor contractual.
    p['market_salary_m']=np.nan
    if valid.sum()>=5:
        x=p.loc[valid,'projected_impact'].to_numpy(); y=p.loc[valid,'salary_m'].to_numpy()
        design=np.column_stack([np.ones(len(x)),x])
        coef=np.linalg.solve(design.T@design+np.diag([0.,10.]),design.T@y)
        p['market_salary_m']=np.maximum(0,coef[0]+coef[1]*p.projected_impact)
    p['salary_surplus_m']=p.market_salary_m-p.salary_m
    return p
