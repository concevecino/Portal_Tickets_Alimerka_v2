"""Calendario comercial: campañas y festivos (mismas ventanas que la aplicación anterior)."""
from __future__ import annotations

from datetime import date, timedelta

CAMPAIGNS = {
    "black_friday": "Black Friday",
    "navidad": "Navidad",
    "rebajas_invierno": "Rebajas de invierno",
    "rebajas_verano": "Rebajas de verano",
    "proximos_30": "Sin campaña · próximos 30 días",
}

FESTIVOS = {(1, 1), (1, 6), (12, 25)}

# Tickets por día de la semana (lunes = 0) en el generador sintético
WEEKDAY_FACTOR = [1.25, 1.10, 1.0, 1.0, 1.05, 0.75, 0.25]


def black_friday(year: int) -> date:
    """Viernes siguiente al cuarto jueves de noviembre."""
    first = date(year, 11, 1)
    first_thursday = first + timedelta(days=(3 - first.weekday()) % 7)
    return first_thursday + timedelta(weeks=3, days=1)


def campaign_window(key: str, year: int) -> tuple[date, date]:
    """Primer y último día (incluidos) de la campaña en ese año."""
    if key == "black_friday":
        friday = black_friday(year)
        return friday - timedelta(days=10), friday + timedelta(days=7)
    if key == "navidad":
        return date(year, 12, 5), date(year, 12, 24)
    if key == "rebajas_invierno":
        return date(year, 1, 7), date(year, 2, 10)
    if key == "rebajas_verano":
        return date(year, 7, 1), date(year, 8, 31)
    raise KeyError(key)


def next_window(key: str, today: date) -> tuple[date, date]:
    """Edición en curso o la próxima de la campaña (la que aún no ha terminado)."""
    if key == "proximos_30":
        return today, today + timedelta(days=29)
    for year in (today.year, today.year + 1):
        start, end = campaign_window(key, year)
        if end >= today:
            return start, end
    raise ValueError(key)


def previous_window(key: str, start: date, end: date) -> tuple[date, date]:
    """Misma campaña un año antes (o los mismos días del año anterior)."""
    if key == "proximos_30":
        return start - timedelta(days=364), end - timedelta(days=364)  # mismo día de la semana
    return campaign_window(key, start.year - 1)


def demand_factor(day: date) -> float:
    """Multiplicador de demanda por campaña y festivo (lo usa el generador sintético)."""
    if (day.month, day.day) in FESTIVOS:
        return 0.3
    bf = black_friday(day.year)
    offset = (day - bf).days
    if -1 <= offset <= 3:
        return 1.7  # Black Friday y fin de semana hasta Cyber Monday
    if -10 <= offset <= 7:
        return 1.2
    if date(day.year, 12, 5) <= day <= date(day.year, 12, 24):
        return 1.45
    if day.month == 12 and day.day >= 26 or day.month == 1 and day.day <= 6:
        return 1.15
    if date(day.year, 1, 7) <= day <= date(day.year, 2, 10):
        return 1.25
    if day.month in (7, 8):
        return 1.15
    return 1.0


def expected_volume(day: date, progress: float, media: float) -> float:
    """Tickets esperados un día: media × día de la semana × tendencia × campaña/festivo.

    `progress` va de 0 (inicio del historial) a 1 (hoy): la demanda crece un 50 % en el periodo.
    """
    tendencia = 0.8 + 0.4 * progress
    return media * WEEKDAY_FACTOR[day.weekday()] * tendencia * demand_factor(day)
