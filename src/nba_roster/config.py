from datetime import date

# Año de finalización de la temporada. Julio inicia el siguiente ciclo salarial.
def current_season(today=None):
    today = today or date.today()
    return today.year + int(today.month >= 7)

CAPS = {2025: (140.588, 126.529, 170.814, 178.132, 188.931),
        2026: (154.647, 139.182, 187.895, 195.945, 207.824),
        2027: (164.961, 148.465, 200.428, 209.015, 221.686)}
POSITIONS = ['PG', 'SG', 'SF', 'PF', 'C']
STATUS = {'available': 1., 'probable': .85, 'questionable': .5, 'day_to_day': .5,
          'doubtful': .15, 'out': 0., 'suspension': 0., 'not_listed': .9, 'unknown': .5}
