"""WMO weather interpretation codes (as used by Open-Meteo) mapped to Czech text and Phosphor icons."""

_SUN = "ph-sun"
_CLOUD_SUN = "ph-cloud-sun"
_CLOUD = "ph-cloud"
_FOG = "ph-cloud-fog"
_RAIN = "ph-cloud-rain"
_SNOW = "ph-cloud-snow"
_STORM = "ph-cloud-lightning"

_CODES: dict[int, tuple[str, str]] = {
    0: ("Jasno", _SUN),
    1: ("Skoro jasno", _CLOUD_SUN),
    2: ("Polojasno", _CLOUD_SUN),
    3: ("Zataženo", _CLOUD),
    45: ("Mlha", _FOG),
    48: ("Mrznoucí mlha", _FOG),
    51: ("Slabé mrholení", _RAIN),
    53: ("Mrholení", _RAIN),
    55: ("Silné mrholení", _RAIN),
    56: ("Mrznoucí mrholení", _RAIN),
    57: ("Silné mrznoucí mrholení", _RAIN),
    61: ("Slabý déšť", _RAIN),
    63: ("Déšť", _RAIN),
    65: ("Silný déšť", _RAIN),
    66: ("Mrznoucí déšť", _RAIN),
    67: ("Silný mrznoucí déšť", _RAIN),
    71: ("Slabé sněžení", _SNOW),
    73: ("Sněžení", _SNOW),
    75: ("Silné sněžení", _SNOW),
    77: ("Sněhová zrna", _SNOW),
    80: ("Slabé přeháňky", _RAIN),
    81: ("Přeháňky", _RAIN),
    82: ("Silné přeháňky", _RAIN),
    85: ("Sněhové přeháňky", _SNOW),
    86: ("Silné sněhové přeháňky", _SNOW),
    95: ("Bouřka", _STORM),
    96: ("Bouřka s kroupami", _STORM),
    99: ("Silná bouřka s kroupami", _STORM),
}

_SNOW_CODES = frozenset({71, 73, 75, 77, 85, 86})


def describe(code: int) -> tuple[str, str]:
    """Return (Czech description, Phosphor icon class without the 'ph' prefix)."""
    return _CODES.get(code, ("Neznámý stav", _CLOUD))


def is_snow(code: int) -> bool:
    return code in _SNOW_CODES
