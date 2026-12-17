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


