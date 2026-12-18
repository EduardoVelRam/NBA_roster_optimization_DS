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
