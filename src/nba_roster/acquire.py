"""Adquisición pública sin claves. Los errores no generan datos ficticios."""
from datetime import datetime, timezone
from io import BytesIO, StringIO
from pathlib import Path
import re, unicodedata
import numpy as np
import pandas as pd
import requests
from .config import current_season

BASE='https://basketball-data.billmill.org/nba'


def read_public(group,table,year):
    url=f'{BASE}/{group}/{table}/season={year}/data.parquet'
    r=requests.get(url,timeout=(10,90));r.raise_for_status()
    return pd.read_parquet(BytesIO(r.content))


def normal_name(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(s)).lower() if c.isascii() and c.isalnum())


def read_table(path, url, required):
    # Se permite exportar CSV o guardar la página HTML desde el navegador.
    if path and Path(path).exists():
        if str(path).lower().endswith('.csv'):return pd.read_csv(path)
        html=Path(path).read_text(encoding='utf-8')
    else:
        r=requests.get(url,timeout=30);r.raise_for_status();html=r.text
    for frame in pd.read_html(StringIO(html.replace('<!--','').replace('-->',''))):
        if isinstance(frame.columns,pd.MultiIndex):frame.columns=frame.columns.get_level_values(-1)
        if required.issubset(set(frame.columns)) and (required != {'Player'} or any(season_column(c) for c in frame.columns)):return frame
    raise ValueError(f'Required table not found: {required}')


def money(v):
    if pd.isna(v) or str(v).strip() in ('','—','-'):return np.nan
    return float(str(v).replace('$','').replace(',','').strip())/1e6


def season_column(col):
    m=re.fullmatch(r'(20\d\d)[-–](\d\d|20\d\d)',str(col).strip())
    return int(m.group(1))+1 if m else None


def enrich_advanced(p, frame):
    a=frame.copy();a['key']=a.Player.map(normal_name)
    # Preferir la fila de toda la temporada para jugadores traspasados.
    if 'MP' in a:a['_mp']=pd.to_numeric(a.MP,errors='coerce');a=a.sort_values('_mp',ascending=False)
    a=a.drop_duplicates('key').set_index('key')
    keys=p.name.map(normal_name)
    for src,dst in [('BPM','bpm'),('VORP','vorp'),('WS','ws'),('Age','age')]:
        if src in a:p[dst]=pd.to_numeric(keys.map(a[src]),errors='coerce').combine_first(p[dst])
    return p


def contract_rows(p, frame, year):
    # Los blancos no son cero: no se conoce la obligación futura ni su garantía.
    if 'Player' not in frame:raise ValueError('Contract table requires Player column')
    idmap=p.assign(key=p.name.map(normal_name)).drop_duplicates('key',keep=False).set_index('key').player_id
    records=[]
    for _,r in frame.iterrows():
        pid=idmap.get(normal_name(r.Player))
        if pid is None:continue
        for col in frame.columns:
            y=season_column(col)
            if not y or y<year:continue
            try:v=money(r[col])
            except (ValueError,TypeError):continue
            if pd.notna(v) and v>=0:records.append(dict(player_id=pid,year=y,salary_m=v,guarantee_m=np.nan,kind='reported_unverified',source='Basketball Reference contracts'))
    return pd.DataFrame(records,columns=['player_id','year','salary_m','guarantee_m','kind','source']).drop_duplicates(['player_id','year'],keep=False)


def acquire(year=None, input_dir='data/input', try_web=True, fetch_lineups=False):
    year=year or current_season(); directory=Path(input_dir); warnings=[]; sources={}
    def get(group,table,y=year,required=False):
        try:
            d=read_public(group,table,y);sources[f'{table}:{y}']=f'{BASE}/{group}/{table}/season={y}/data.parquet';return d
        except Exception as e:
            if required:raise RuntimeError(f'{table}: {e}') from e
            warnings.append(f'{table}: {e}');return pd.DataFrame()
    roster=get('stats','rosters_daily',required=True); roster=roster[roster.as_of_date==roster.as_of_date.max()].copy()
    sources['roster_date']=str(roster.as_of_date.max())
    names=get('stats','player_seasons',required=True); teams=get('stats','team_seasons',required=True)
    teams=teams[teams.is_nba==True]; teammap=teams.set_index('team_id').nba_abbrev
    p=roster.merge(names[['player_id','name']],on='player_id',validate='many_to_one');p['team']=p.team_id.map(teammap)
    p=p[p.team.notna()].copy();p=p[['player_id','name','team','team_id','position','two_way']]
    if p.player_id.duplicated().any():raise ValueError('Roster contains duplicate player IDs')
    s=get('stats','player_season_stats',required=True);s=s[s.season_type=='regular_season'].set_index('player_id')
    for src,dst in [('age','age'),('gp','gp'),('min','minutes'),('ts_pct','ts_pct'),('usg_pct','usg_pct')]:
        p[dst]=p.player_id.map(s[src]) if src in s else np.nan
    p['net_rating']=p.player_id.map(s.off_rating-s.def_rating) if {'off_rating','def_rating'}<=set(s.columns) else np.nan
    p[['bpm','vorp','ws','epm','prior_epm','o_epm','d_epm']]=np.nan
    for y in [year,year-1]:
        e=get('dunksandthrees','epm',y)
        if not e.empty:
            e=e[e.season_type=='regular_season'].set_index('player_id')
            for src,dst in ([('epm','epm'),('o_epm','o_epm'),('d_epm','d_epm'),('age','age')] if y==year else [('epm','prior_epm')]):
                if src in e:p[dst]=p.player_id.map(e[src]).combine_first(p[dst])
    pay=get('bbref','bbref_salaries',required=True);pay['salary_m']=pay.salary/1e6;pay['team']=pay.team_id.map(teammap)
    p=p.merge(pay[['player_id','team_id','salary_m']].dropna(subset=['player_id']),on=['player_id','team_id'],how='left',validate='one_to_one')
    p['status']='unknown';p['injury_detail']='';inj=get('espn','espn_injuries')
    if not inj.empty:
        stamp=pd.to_datetime(inj.fetched_at,utc=True);latest=inj[stamp==stamp.max()].drop_duplicates('player_id').set_index('player_id')
        sources['injury_timestamp']=str(stamp.max());fresh=(pd.Timestamp.now(tz='UTC')-stamp.max()).total_seconds()<48*3600
        p['status']=p.player_id.map(latest.status).fillna('not_listed' if fresh else 'unknown')
        if 'detail' in latest:p['injury_detail']=p.player_id.map(latest.detail).fillna('')
        if not fresh:warnings.append('Injury feed older than 48 hours; absent players marked unknown.')
    # Informe NBA oficial: se usa sólo un parte reciente por jugador, no se infiere salud por ausencia.
    official=get('stats','injury_report')
    if not official.empty:
        official['report_time']=pd.to_datetime(official.report_time,utc=True)
        recent=official[official.report_time>=pd.Timestamp.now(tz='UTC')-pd.Timedelta(hours=36)]
        latest=recent.sort_values('report_time').drop_duplicates('player_id',keep='last').set_index('player_id')
        official_status=p.player_id.map(latest.status).str.lower()
        p['status']=official_status.where(~(p.status.isin(['out','suspension']) & official_status.eq('available'))).combine_first(p.status)
        p['injury_detail']=p.player_id.map(latest.detail).combine_first(p.injury_detail)
        sources['official_injury_timestamp']=str(official.report_time.max())
    for file,url,required,kind in [('advanced.csv',f'https://www.basketball-reference.com/leagues/NBA_{year}_advanced.html',{'Player','BPM','VORP','WS'},'advanced'),('contracts.csv','https://www.basketball-reference.com/contracts/players.html',{'Player'},'contracts')]:
        try:
            path=directory/file
            if not path.exists() and path.with_suffix('.html').exists():path=path.with_suffix('.html')
            if not path.exists() and not try_web:raise FileNotFoundError(path)
            tab=read_table(path,url,required);sources[kind]=str(path) if path.exists() else url
            if kind=='advanced':p=enrich_advanced(p,tab)
            else: future=contract_rows(p,tab,year)
        except Exception as e:
            warnings.append(f'{kind}: {e}')
            if kind=='contracts':future=pd.DataFrame(columns=['player_id','year','salary_m','guarantee_m','kind','source'])
    current=p[p.salary_m.notna()][['player_id','salary_m']].assign(year=year,guarantee_m=np.nan,kind='reported_unverified',source='bbref_salaries')
    future=future[future.year!=year];contracts=pd.concat([current,future],ignore_index=True)
    override=directory/'contract_overrides.csv'
    if override.exists():
        o=pd.read_csv(override,dtype={'player_id':str}); cols=['player_id','year','salary_m','guarantee_m','kind','source']
        o=o[cols];o['year']=pd.to_numeric(o.year,errors='raise').astype(int)
        for col in ['salary_m','guarantee_m']:o[col]=pd.to_numeric(o[col],errors='raise')
        if o.duplicated(['player_id','year']).any() or (o.salary_m<0).any() or o.salary_m.isna().any() or (o.guarantee_m<0).any() or (o.guarantee_m>o.salary_m).any() or not set(o.player_id)<=set(p.player_id):raise ValueError('Invalid contract overrides')
        contracts=pd.concat([contracts,o]).drop_duplicates(['player_id','year'],keep='last')
        p['salary_m']=p.player_id.map(contracts[contracts.year==year].set_index('player_id').salary_m).combine_first(p.salary_m)
        sources['contract_overrides']=str(override)
    override=directory/'injury_overrides.csv'
    if override.exists():
        o=pd.read_csv(override,dtype={'player_id':str}).set_index('player_id');from .config import STATUS
        if not o.index.is_unique or not set(o.status)<=set(STATUS) or not set(o.index)<=set(p.player_id):raise ValueError('Invalid injury overrides')
        p['status']=p.player_id.map(o.status).combine_first(p.status);sources['injury_overrides']=str(override)
    ts=get('bbref','bbref_team_stats');ts['team']=ts.team_id.map(teammap) if 'team_id' in ts else None
    standings=ts[['team','wins','losses']].dropna(subset=['team']) if {'wins','losses'}<=set(ts.columns) else pd.DataFrame(columns=['team','wins','losses'])
    p['two_way']=p.two_way.fillna(True).astype(bool)
    if len(p)<100 or p.team.nunique()<25:raise ValueError('Unexpectedly incomplete roster snapshot')
    lineup_cols=['team','lineup','minutes','off_rating','def_rating','net_rating']
    lineups=pd.DataFrame(columns=lineup_cols)
    if fetch_lineups or (directory/'lineups.csv').exists():
        try:
            if (directory/'lineups.csv').exists():
                raw=pd.read_csv(directory/'lineups.csv');sources['lineups']=str(directory/'lineups.csv')
            else:
                from nba_api.stats.endpoints import leaguedashlineups
                raw=leaguedashlineups.LeagueDashLineups(season=f'{year-1}-{str(year)[-2:]}',season_type_all_star='Regular Season',measure_type_detailed_defense='Advanced',group_quantity=5,timeout=30).get_data_frames()[0]
                sources['lineups']='https://stats.nba.com/stats/leaguedashlineups'
            lineups=raw.rename(columns={'TEAM_ABBREVIATION':'team','GROUP_NAME':'lineup','MIN':'minutes','OFF_RATING':'off_rating','DEF_RATING':'def_rating','NET_RATING':'net_rating'})[lineup_cols]
            for col in lineup_cols[2:]:lineups[col]=pd.to_numeric(lineups[col],errors='coerce')
        except Exception as e:warnings.append(f'lineups: {e}')
    return dict(players=p.drop(columns='team_id'),contracts=contracts,payroll=pay[['team','player_id','salary_m']],teams=standings,lineups=lineups,
                meta={'mode':'real','season':year,'as_of':datetime.now(timezone.utc).isoformat(),'sources':sources,'warnings':warnings})

