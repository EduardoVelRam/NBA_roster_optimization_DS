import numpy as np
import pandas as pd
from .config import POSITIONS


def demo(season=2027):
    # Datos enteramente simulados: no representan jugadores ni equipos NBA.
    rng = np.random.default_rng(42)
    rows, contracts, payroll, teams = [], [], [], []
    for t in range(8):
        team = f'DEMO-{t+1:02}'
        for j in range(15):
            pid = f'D{t:02}{j:02}'
            age = int(rng.integers(20, 36)); epm = float(rng.normal(0, 2))
            salary = round(float(np.clip(8 + 5*epm + rng.normal(0, 4), 1.2, 55)), 3)
            status = rng.choice(['available','questionable','out'], p=[.88,.06,.06])
            gp = int(rng.integers(8, 26)); mpg = float(rng.uniform(12, 34))
            rows.append(dict(player_id=pid, name=f'Synthetic Player {t+1:02}-{j+1:02}', team=team,
                             position=POSITIONS[j%5], age=age, gp=gp, minutes=gp*mpg,
                             epm=epm, prior_epm=epm+rng.normal(0,1), bpm=epm+rng.normal(0,.5),
                             vorp=(epm+2)*gp*mpg/3500, ws=(epm+3)*gp*mpg/1600,
                             net_rating=epm+rng.normal(0,4), ts_pct=rng.uniform(.48,.68),
                             usg_pct=rng.uniform(.12,.30), o_epm=.6*epm,d_epm=.4*epm,
                             salary_m=salary, status=status, injury_detail='Synthetic absence' if status=='out' else '',
                             two_way=False))
            for year in range(season,season+4):
                amount=round(salary*1.05**(year-season),3) if year<season+2+j%3 else 0.
                contracts.append(dict(player_id=pid, year=year, salary_m=amount,
                                      guarantee_m=amount, kind='guaranteed' if amount else 'expired', source='synthetic'))
            payroll.append(dict(team=team, player_id=pid, salary_m=salary))
        teams.append(dict(team=team,wins=int(rng.integers(6,20)),losses=int(rng.integers(6,20))))
    return dict(players=pd.DataFrame(rows), contracts=pd.DataFrame(contracts), payroll=pd.DataFrame(payroll),
                teams=pd.DataFrame(teams), meta={'mode':'demo','season':season,'as_of':'synthetic','sources':{},'warnings':[]})
