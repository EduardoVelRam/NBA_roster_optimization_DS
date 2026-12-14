import numpy as np
import pandas as pd
from nba_roster.demo import demo
from nba_roster.model import value_players,team_summary
from nba_roster.optimize import solve_roster,rotation_schedule,eligible
from nba_roster.acquire import contract_rows,enrich_advanced
from nba_roster.config import current_season
from datetime import date


def test_roster_constraints():
    d=demo();p=value_players(d['players'],164.961);c=d['contracts'];locked=p.player_id.iloc[0]
    r=solve_roster(p,c,165,15,{2028:170},[locked],15,'DEMO-01')
    assert r['ok'],r
    x=r['roster'];assert len(x)==15 and locked in set(x.player_id)
    assert x.salary_m.sum()<=165.00001
    assert c[(c.year==2028)&c.player_id.isin(x.player_id)].salary_m.sum()<=170.00001
    assert x.rotation_minutes.sum()==240 and x.rotation_minutes.max()<=36
    assert x.loc[x.status=='out','rotation_minutes'].sum()==0
    assert x.starter_position.ne('').sum()==5
    for pos in ['PG','SG','SF','PF','C']:
        assert x[f'min_{pos}'].sum()==48
        assert all(pos in eligible(v) for v in x.loc[x[f'min_{pos}']>0,'position'])
    schedule=rotation_schedule(x);assert schedule['End minute'].iloc[-1]==48
    for _,row in schedule.iterrows():assert len(set(row[['PG','SG','SF','PF','C']]))==5


def test_missing_future_and_infeasible():
    d=demo();p=value_players(d['players'],165)
    assert not solve_roster(p,d['contracts'],1)['ok']
    assert not solve_roster(p,d['contracts'],165,future_budgets={2035:100})['ok']
    q=p[p.team=='DEMO-01'].copy();q['availability']=0
    assert not solve_roster(q,d['contracts'],0,fixed_roster=True)['ok']


def test_contract_parsing():
    p=demo()['players'].head(1);frame=pd.DataFrame({'Player':p.name,'2026-27':['$1,000,000'],'2027-28':[np.nan],'2028-29':['$0']})
    c=contract_rows(p,frame,2027);assert set(c.year)=={2027,2029};assert c.salary_m.tolist()==[1.,0.];assert c.guarantee_m.isna().all()
    assert current_season(date(2026,12,11))==2027


def test_team_metrics():
    d=demo();p=value_players(d['players'],165);t=team_summary(p,d['payroll'],d['teams']);assert len(t)==8
    assert t.win_pct.between(0,1).all();assert p.loc[p.status=='out','expected_impact'].eq(0).all()


def test_rotation_fixed_injury_and_max_minutes():
    d=demo();p=value_players(d['players'],165);q=p[p.team=='DEMO-01'].copy()
    q['availability']=1.;q.iloc[0,q.columns.get_loc('availability')]=0.
    r=solve_roster(q,d['contracts'],0,fixed_roster=True,minutes_cap=48,min_available=5)
    assert r['ok'],r
    x=r['roster'];assert len(x)==len(q);assert x.loc[x.availability.eq(0),'rotation_minutes'].eq(0).all()
    assert rotation_schedule(x)['End minute'].iloc[-1]==48
