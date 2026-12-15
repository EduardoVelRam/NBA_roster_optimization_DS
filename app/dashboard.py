from datetime import datetime, timezone
import pandas as pd
import plotly.express as px
import streamlit as st
from nba_roster.config import CAPS, current_season, STATUS
from nba_roster.demo import demo
from nba_roster.model import value_players, team_summary
from nba_roster.optimize import solve_roster, rotation_schedule

st.set_page_config(page_title='NBA Roster Optimization',layout='wide')
st.title('NBA Roster Optimization')
st.caption('Basketball operations · Contract analytics · Constrained optimization')
season=st.sidebar.number_input('Season ending year',2025,2040,current_season())
mode=st.sidebar.radio('Data source',['Real — PostgreSQL','Synthetic demo'])
if st.sidebar.button('Reload snapshots'):st.cache_data.clear()
@st.cache_data(ttl=300)
def real_data(year,ident):
    from nba_roster.storage import load
    return load(year,ident)
if mode.startswith('Real'):
    try:
        from nba_roster.storage import list_snapshots
        options=list_snapshots(season)
        if not options:raise RuntimeError('No real snapshots. Run nba-roster refresh.')
        ident=st.sidebar.selectbox('Snapshot',options,format_func=lambda x:f'{x[1]:%Y-%m-%d %H:%M UTC} | {x[0][:8]}')[0]
        data=real_data(season,ident)
    except Exception as e:
        st.error(f'Real data unavailable: {e}');st.info('Initialize PostgreSQL, then run nba-roster refresh. To explore offline, choose Synthetic demo.');st.stop()
else:
    data=demo(season);st.warning('SYNTHETIC DEMO — all player, team and contract data are fabricated for testing.')
meta=data['meta']; p=data['players'];contracts=data['contracts'];payroll=data['payroll'];teams=data['teams']
limits=CAPS.get(season)
if limits is None:st.warning('Official cap not configured for this season. Enter a verified cap; default is illustrative only.')
cap=st.sidebar.number_input('Salary cap ($M)',min_value=1.,value=float(limits[0] if limits else 165.),step=1.)
if limits:st.sidebar.caption(f'Floor ${limits[1]:.3f}M · Tax ${limits[2]:.3f}M · Aprons ${limits[3]:.3f}M / ${limits[4]:.3f}M')
st.caption(f'Season {season-1}-{str(season)[-2:]} | Snapshot: {meta["as_of"]} | USD millions')
if meta['mode']=='real':
    injury_ts=meta['sources'].get('injury_timestamp')
    if not injury_ts or (pd.Timestamp.now(tz='UTC')-pd.Timestamp(injury_ts)).total_seconds()>48*3600:
        st.warning('Injury feed missing or stale. Refresh and verify injury status before using rotations.')
        p=p.copy();p.loc[p.status.isin(['available','not_listed','probable','questionable','day_to_day','doubtful']),'status']='unknown'
p=value_players(p,cap)
for col in ['salary_m','bpm','vorp','ws','epm','age']:
    p[col]=pd.to_numeric(p[col],errors='coerce')
team_options=sorted(p.team.unique());tabs=st.tabs(['League overview','Player value','Contracts','Roster optimizer','Rotation lab','Data quality'])
with tabs[0]:
    cols=st.columns(4)
    cols[0].metric('Players',len(p));cols[1].metric('Teams',len(team_options));cols[2].metric('Salary coverage',f'{p.salary_m.notna().mean():.1%}');cols[3].metric('Unavailable players',int(p.availability.eq(0).sum()))
    summary=team_summary(p,payroll,teams)
    st.plotly_chart(px.scatter(summary,x='reported_payroll_m',y='win_pct',size='roster_size',hover_name='team',color='expected_impact',labels={'reported_payroll_m':'Reported payroll ($M)','win_pct':'Win percentage','expected_impact':'Impact index'},title='Payroll vs. team success'),use_container_width=True)
    valid=summary[['reported_payroll_m','win_pct']].dropna()
    if len(valid)>2:st.caption(f'Pearson correlation: {valid.corr().iloc[0,1]:.3f} (descriptive, not causal).')
    st.plotly_chart(px.bar(summary.sort_values('top3_share_pct',ascending=False),x='team',y='top3_share_pct',title='Share of roster salary held by top three earners',labels={'top3_share_pct':'Top 3 salary share (%)'}),use_container_width=True)
    st.dataframe(summary,use_container_width=True,hide_index=True);st.download_button('Export team analysis',summary.to_csv(index=False),'teams.csv')
with tabs[1]:
    t=st.multiselect('Filter teams',team_options);q=p[p.team.isin(t)] if t else p
    q=q[q.salary_m.notna() & ~q.two_way]
    st.plotly_chart(px.scatter(q,x='salary_m',y='projected_impact',color='status',hover_name='name',hover_data=['team','age','bpm','vorp','ws'],labels={'salary_m':'Salary ($M)','projected_impact':'Projected impact'},title='Salary vs. projected impact'),use_container_width=True)
    fields=['player_id','name','team','position','age','salary_m','cap_pct','epm','bpm','vorp','ws','net_rating','projected_impact','impact_basis','status','availability','impact_per_m','salary_surplus_m']
    st.dataframe(q[fields].sort_values('salary_surplus_m',ascending=False),hide_index=True,use_container_width=True)
    st.caption('Salary surplus = regularized cross-sectional salary benchmark − reported salary. It is not an offer or a causal measure.')
    st.download_button('Export player values',q[fields].to_csv(index=False),'players.csv')
with tabs[2]:
    t=st.selectbox('Contract team',team_options);ids=p[p.team==t][['player_id','name']]
    c=contracts.merge(ids,on='player_id');st.caption('Missing years are unknown, not zero. Option and guarantee status require verified inputs.')
    if not c.empty:
        st.plotly_chart(px.bar(c,x='year',y='salary_m',color='name',title='Known scheduled salaries by season',labels={'salary_m':'Reported salary ($M)','year':'Season ending year'}),use_container_width=True)
        st.dataframe(c.sort_values(['name','year']),hide_index=True,use_container_width=True)
        horizon=c.groupby('player_id').year.agg(['min','max','count']).reset_index().merge(ids,on='player_id');st.dataframe(horizon.rename(columns={'min':'First recorded year','max':'Last recorded year','count':'Recorded seasons'}),hide_index=True)
    else:st.info('No contract rows available.')
    st.download_button('Export contract schedule',c.to_csv(index=False),'contracts.csv')
with tabs[3]:
    st.subheader('Hypothetical roster construction')
    st.caption('Not a legal trade engine. Salary limits are scenario ceilings, not the full NBA CBA. Existing dead money and exceptions are not automatically carried into a new roster.')
    t=st.selectbox('Target franchise',team_options,key='opt_team');budget=st.number_input('Current budget ($M)',min_value=10.,value=float(cap),step=5.)
    size=st.selectbox('Standard roster size',[14,15],index=1);imports=st.slider('Maximum external players',0,size,size);min_active=st.slider('Minimum playable roster',5,12,8)
    available=p[p.salary_m.gt(0)&~p.two_way]; own=available[available.team==t];locked=st.multiselect('Retain contracted players',own.player_id.tolist(),format_func=lambda pid:own.set_index('player_id').name[pid])
    exclude=st.checkbox('Exclude players with unconfirmed availability (may make problem infeasible)')
    years=st.multiselect('Future salary ceilings',list(range(season+1,season+5)))
    future={year:st.number_input(f'{year-1}-{str(year)[-2:]} ceiling ($M, assumption)',min_value=1.,value=float(cap),key=f'future_{year}') for year in years}
    strategy=st.radio('Strategy',['contender','rebuild','compare'],horizontal=True)
    if st.button('Optimize roster',type='primary'):
        results={}
        for s in (['contender','rebuild'] if strategy=='compare' else [strategy]):
            results[s]=solve_roster(p,contracts,budget,size,future,locked,imports,t,s,min_available=min_active,exclude_unknown=exclude)
        st.session_state['opt_results']=results;st.session_state['opt_context']=(season,meta['as_of'],t,budget,size,imports,min_active,tuple(locked),exclude,tuple(future.items()),strategy,cap)
    ctx=(season,meta['as_of'],t,budget,size,imports,min_active,tuple(locked),exclude,tuple(future.items()),strategy,cap)
    if st.session_state.get('opt_context')==ctx:
        comparison=[]
        for label,res in st.session_state['opt_results'].items():
            st.markdown(f'#### {label.title()}')
            if not res['ok']:st.warning(res['message']);continue
            r=res['roster'];comparison.append({'Strategy':label,'Salary ($M)':r.salary_m.sum(),'Mean age':r.age.mean(),'Rotation impact index':res['rotation_impact'],'External players':int(r.team.ne(t).sum())})
            st.caption(f"Solver: {res['status']} | Relative MIP gap: {res['gap']}")
            st.dataframe(r[['name','team','age','salary_m','status','projected_impact','rotation_minutes','starter_position']],hide_index=True)
            for y,limit in future.items():st.write(f'{y}: ${contracts[(contracts.year==y)&contracts.player_id.isin(r.player_id)].salary_m.sum():.2f}M / ${limit:.2f}M')
            st.download_button(f'Export {label} roster',r.to_csv(index=False),f'{label}_roster.csv')
        if comparison:st.dataframe(pd.DataFrame(comparison),hide_index=True)
with tabs[4]:
    st.subheader('Current roster rotation')
    observed=data.get('lineups',pd.DataFrame())
    if not observed.empty:
        with st.expander('Observed five-player lineup performance'):
            obs_team=st.selectbox('Observed lineup team',team_options)
            minimum=st.slider('Minimum observed minutes',0,100,10)
            obs=observed[(observed.team==obs_team)&(observed.minutes>=minimum)]
            st.dataframe(obs.sort_values('net_rating',ascending=False),hide_index=True)
            st.caption('Historical group net rating is contextual and is not used as a causal synergy estimate for unseen rosters.')
    else:st.info('Observed lineup data not loaded. Run nba-roster refresh --lineups or import lineups.csv.')
    t=st.selectbox('Team',team_options,key='rotation_team');q=p[(p.team==t)&~p.two_way].copy()
    out=st.multiselect('Additional unavailable players',q.player_id.tolist(),format_func=lambda pid:q.set_index('player_id').name[pid]);q.loc[q.player_id.isin(out),'availability']=0.;q.loc[q.player_id.isin(out),'status']='out'
    strict=st.checkbox('Use only confirmed available players');
    if strict:q.loc[~q.status.eq('available'),'availability']=0.
    max_m=st.slider('Maximum minutes per player',24,48,36)
    if st.button('Build rotation'):
        st.session_state['rotation_result']=solve_roster(q,contracts,0,minutes_cap=max_m,min_available=5,fixed_roster=True)
        st.session_state['rotation_context']=(season,meta['as_of'],t,tuple(out),strict,max_m)
    if st.session_state.get('rotation_context')==(season,meta['as_of'],t,tuple(out),strict,max_m):
        res=st.session_state['rotation_result']
        if not res['ok']:st.warning(res['message'])
        else:
            r=res['roster'];st.metric('Total minutes',int(r.rotation_minutes.sum()));st.caption('Additive individual impact proxy; not observed lineup chemistry.')
            st.dataframe(r[['name','status','position','starter_position','rotation_minutes']+[f'min_{x}' for x in ['PG','SG','SF','PF','C']]],hide_index=True)
            st.plotly_chart(px.bar(r[r.rotation_minutes>0],x='name',y='rotation_minutes',color='status',title='Rotation minutes'),use_container_width=True)
            try:
                schedule=rotation_schedule(r);st.dataframe(schedule,hide_index=True);st.download_button('Export lineup timeline',schedule.to_csv(index=False),'rotation.csv')
            except RuntimeError as e:st.error(str(e))
with tabs[5]:
    st.json(meta);st.dataframe(pd.DataFrame({'Field':p.columns,'Missing fraction':p.isna().mean().values}),hide_index=True)
    st.write('Availability assumptions (not calibrated probabilities):',STATUS)
    st.caption('Check source timestamps, incomplete contracts, and injury report coverage before operational decisions.')
