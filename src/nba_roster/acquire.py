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

