"""Persistencia transaccional en PostgreSQL; no se requiere para la demo."""
import os, json
from datetime import datetime, timezone
from uuid import uuid4
import pandas as pd


def engine():
    from dotenv import load_dotenv
    from sqlalchemy import create_engine
    load_dotenv();url=os.getenv('DATABASE_URL')
    if not url or not url.startswith('postgresql'):raise RuntimeError('Configure DATABASE_URL in .env (PostgreSQL).')
    return create_engine(url,pool_pre_ping=True)


def init(conn):
    from sqlalchemy import text
    conn.execute(text('CREATE TABLE IF NOT EXISTS roster_snapshots (id TEXT PRIMARY KEY, season INTEGER NOT NULL, created_at TIMESTAMPTZ NOT NULL, payload JSONB NOT NULL)'))
    conn.execute(text('CREATE INDEX IF NOT EXISTS roster_snapshots_season_time ON roster_snapshots(season, created_at DESC)'))


def save(data):
    from sqlalchemy import text
    payload={k:json.loads(v.to_json(orient='records',date_format='iso')) if isinstance(v,pd.DataFrame) else v for k,v in data.items()}
    ident=str(uuid4());e=engine()
    with e.begin() as conn:
        init(conn);conn.execute(text('INSERT INTO roster_snapshots VALUES (:id,:season,:ts,CAST(:payload AS JSONB))'),dict(id=ident,season=data['meta']['season'],ts=datetime.now(timezone.utc),payload=json.dumps(payload)))
    e.dispose();return ident


def load(season, snapshot_id=None):
    from sqlalchemy import text
    e=engine()
    with e.begin() as conn:
        init(conn)
        result=conn.execute(text('SELECT payload FROM roster_snapshots WHERE season=:season AND (CAST(:id AS TEXT) IS NULL OR id=:id) ORDER BY created_at DESC LIMIT 1'),dict(season=season,id=snapshot_id)).scalar()
    e.dispose()
    if result is None:raise RuntimeError('No real snapshot for this season. Run nba-roster refresh.')
    columns={'players':None,'contracts':['player_id','year','salary_m','guarantee_m','kind','source'],'payroll':['team','player_id','salary_m'],'teams':['team','wins','losses'],'lineups':['team','lineup','minutes','off_rating','def_rating','net_rating']}
    return {k:pd.DataFrame(result.get(k,[]),columns=v) for k,v in columns.items()}|{'meta':result['meta']}


def list_snapshots(season):
    from sqlalchemy import text
    e=engine()
    with e.begin() as conn:
        init(conn);rows=conn.execute(text('SELECT id,created_at FROM roster_snapshots WHERE season=:season ORDER BY created_at DESC'),{'season':season}).all()
    e.dispose();return rows
