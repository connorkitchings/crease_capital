"""Team name mappings for data source normalization.

Different APIs use different naming conventions for NHL teams.
This module provides mappings to normalize team names across sources.
"""

from typing import Dict, Optional

# Mapping from various source formats to canonical internal name
# Internal format: City + Team Name (e.g., "New York Rangers")
TEAM_NAME_MAPPINGS: Dict[str, str] = {
    # Anaheim Ducks
    "Anaheim Ducks": "Anaheim Ducks",
    "Anaheim": "Anaheim Ducks",
    "Ducks": "Anaheim Ducks",
    "ANA": "Anaheim Ducks",
    # Arizona Coyotes / Utah Mammoth (team relocated 2024)
    "Arizona Coyotes": "Arizona Coyotes",
    "Arizona": "Arizona Coyotes",
    "Coyotes": "Arizona Coyotes",
    "ARI": "Arizona Coyotes",
    "Utah Mammoth": "Utah Mammoth",
    "Utah": "Utah Mammoth",
    "Mammoth": "Utah Mammoth",
    "UTA": "Utah Mammoth",
    # Boston Bruins
    "Boston Bruins": "Boston Bruins",
    "Boston": "Boston Bruins",
    "Bruins": "Boston Bruins",
    "BOS": "Boston Bruins",
    # Buffalo Sabres
    "Buffalo Sabres": "Buffalo Sabres",
    "Buffalo": "Buffalo Sabres",
    "Sabres": "Buffalo Sabres",
    "BUF": "Buffalo Sabres",
    # Calgary Flames
    "Calgary Flames": "Calgary Flames",
    "Calgary": "Calgary Flames",
    "Flames": "Calgary Flames",
    "CGY": "Calgary Flames",
    # Carolina Hurricanes
    "Carolina Hurricanes": "Carolina Hurricanes",
    "Carolina": "Carolina Hurricanes",
    "Hurricanes": "Carolina Hurricanes",
    "Canes": "Carolina Hurricanes",
    "CAR": "Carolina Hurricanes",
    # Chicago Blackhawks
    "Chicago Blackhawks": "Chicago Blackhawks",
    "Chicago": "Chicago Blackhawks",
    "Blackhawks": "Chicago Blackhawks",
    "Hawks": "Chicago Blackhawks",
    "CHI": "Chicago Blackhawks",
    # Colorado Avalanche
    "Colorado Avalanche": "Colorado Avalanche",
    "Colorado": "Colorado Avalanche",
    "Avalanche": "Colorado Avalanche",
    "Avs": "Colorado Avalanche",
    "COL": "Colorado Avalanche",
    # Columbus Blue Jackets
    "Columbus Blue Jackets": "Columbus Blue Jackets",
    "Columbus": "Columbus Blue Jackets",
    "Blue Jackets": "Columbus Blue Jackets",
    "CBJ": "Columbus Blue Jackets",
    # Dallas Stars
    "Dallas Stars": "Dallas Stars",
    "Dallas": "Dallas Stars",
    "Stars": "Dallas Stars",
    "DAL": "Dallas Stars",
    # Detroit Red Wings
    "Detroit Red Wings": "Detroit Red Wings",
    "Detroit": "Detroit Red Wings",
    "Red Wings": "Detroit Red Wings",
    "Wings": "Detroit Red Wings",
    "DET": "Detroit Red Wings",
    # Edmonton Oilers
    "Edmonton Oilers": "Edmonton Oilers",
    "Edmonton": "Edmonton Oilers",
    "Oilers": "Edmonton Oilers",
    "EDM": "Edmonton Oilers",
    # Florida Panthers
    "Florida Panthers": "Florida Panthers",
    "Florida": "Florida Panthers",
    "Panthers": "Florida Panthers",
    "FLA": "Florida Panthers",
    # Los Angeles Kings
    "Los Angeles Kings": "Los Angeles Kings",
    "Los Angeles": "Los Angeles Kings",
    "LA Kings": "Los Angeles Kings",
    "Kings": "Los Angeles Kings",
    "LAK": "Los Angeles Kings",
    "LA": "Los Angeles Kings",
    # Minnesota Wild
    "Minnesota Wild": "Minnesota Wild",
    "Minnesota": "Minnesota Wild",
    "Wild": "Minnesota Wild",
    "MIN": "Minnesota Wild",
    # Montreal Canadiens (note: accented é)
    "Montreal Canadiens": "Montreal Canadiens",
    "Montréal Canadiens": "Montreal Canadiens",  # NHL API uses this
    "Montreal": "Montreal Canadiens",
    "Montréal": "Montreal Canadiens",
    "Canadiens": "Montreal Canadiens",
    "Habs": "Montreal Canadiens",
    "MTL": "Montreal Canadiens",
    # Nashville Predators
    "Nashville Predators": "Nashville Predators",
    "Nashville": "Nashville Predators",
    "Predators": "Nashville Predators",
    "Preds": "Nashville Predators",
    "NSH": "Nashville Predators",
    # New Jersey Devils
    "New Jersey Devils": "New Jersey Devils",
    "New Jersey": "New Jersey Devils",
    "Devils": "New Jersey Devils",
    "NJD": "New Jersey Devils",
    # New York Islanders
    "New York Islanders": "New York Islanders",
    "NY Islanders": "New York Islanders",
    "Islanders": "New York Islanders",
    "Isles": "New York Islanders",
    "NYI": "New York Islanders",
    # New York Rangers
    "New York Rangers": "New York Rangers",
    "NY Rangers": "New York Rangers",
    "Rangers": "New York Rangers",
    "NYR": "New York Rangers",
    # Ottawa Senators
    "Ottawa Senators": "Ottawa Senators",
    "Ottawa": "Ottawa Senators",
    "Senators": "Ottawa Senators",
    "Sens": "Ottawa Senators",
    "OTT": "Ottawa Senators",
    # Philadelphia Flyers
    "Philadelphia Flyers": "Philadelphia Flyers",
    "Philadelphia": "Philadelphia Flyers",
    "Flyers": "Philadelphia Flyers",
    "PHI": "Philadelphia Flyers",
    # Pittsburgh Penguins
    "Pittsburgh Penguins": "Pittsburgh Penguins",
    "Pittsburgh": "Pittsburgh Penguins",
    "Penguins": "Pittsburgh Penguins",
    "Pens": "Pittsburgh Penguins",
    "PIT": "Pittsburgh Penguins",
    # San Jose Sharks
    "San Jose Sharks": "San Jose Sharks",
    "San Jose": "San Jose Sharks",
    "Sharks": "San Jose Sharks",
    "SJS": "San Jose Sharks",
    "SJ": "San Jose Sharks",
    # Seattle Kraken
    "Seattle Kraken": "Seattle Kraken",
    "Seattle": "Seattle Kraken",
    "Kraken": "Seattle Kraken",
    "SEA": "Seattle Kraken",
    # St. Louis Blues
    "St. Louis Blues": "St Louis Blues",
    "St Louis Blues": "St Louis Blues",
    "St. Louis": "St Louis Blues",
    "St Louis": "St Louis Blues",
    "Blues": "St Louis Blues",
    "STL": "St Louis Blues",
    # Tampa Bay Lightning
    "Tampa Bay Lightning": "Tampa Bay Lightning",
    "Tampa Bay": "Tampa Bay Lightning",
    "Tampa": "Tampa Bay Lightning",
    "Lightning": "Tampa Bay Lightning",
    "Bolts": "Tampa Bay Lightning",
    "TBL": "Tampa Bay Lightning",
    "TB": "Tampa Bay Lightning",
    # Toronto Maple Leafs
    "Toronto Maple Leafs": "Toronto Maple Leafs",
    "Toronto": "Toronto Maple Leafs",
    "Maple Leafs": "Toronto Maple Leafs",
    "Leafs": "Toronto Maple Leafs",
    "TOR": "Toronto Maple Leafs",
    # Vancouver Canucks
    "Vancouver Canucks": "Vancouver Canucks",
    "Vancouver": "Vancouver Canucks",
    "Canucks": "Vancouver Canucks",
    "VAN": "Vancouver Canucks",
    # Vegas Golden Knights
    "Vegas Golden Knights": "Vegas Golden Knights",
    "Vegas": "Vegas Golden Knights",
    "Golden Knights": "Vegas Golden Knights",
    "VGK": "Vegas Golden Knights",
    # Washington Capitals
    "Washington Capitals": "Washington Capitals",
    "Washington": "Washington Capitals",
    "Capitals": "Washington Capitals",
    "Caps": "Washington Capitals",
    "WSH": "Washington Capitals",
    "WAS": "Washington Capitals",
    # Winnipeg Jets
    "Winnipeg Jets": "Winnipeg Jets",
    "Winnipeg": "Winnipeg Jets",
    "Jets": "Winnipeg Jets",
    "WPG": "Winnipeg Jets",
}


def normalize_team_name(name: str) -> str:
    """
    Normalize a team name from any source format to internal standard.

    Args:
        name: Team name from any source (NHL API, Odds API, etc.)

    Returns:
        Normalized team name or original if not found

    Examples:
        >>> normalize_team_name("NY Rangers")
        "New York Rangers"
        >>> normalize_team_name("Montréal Canadiens")
        "Montreal Canadiens"
        >>> normalize_team_name("St. Louis Blues")
        "St Louis Blues"
    """
    if not name:
        return name

    # Strip whitespace
    name = name.strip()

    # Direct lookup
    if name in TEAM_NAME_MAPPINGS:
        return TEAM_NAME_MAPPINGS[name]

    # Case-insensitive lookup
    name_lower = name.lower()
    for key, value in TEAM_NAME_MAPPINGS.items():
        if key.lower() == name_lower:
            return value

    # If no match found, return original with warning
    # In production, you might want to log this
    return name


def get_team_abbreviation(team_name: str) -> Optional[str]:
    """
    Get 3-letter abbreviation for a team.

    Args:
        team_name: Normalized team name

    Returns:
        3-letter abbreviation or None
    """
    abbrev_map = {
        "Anaheim Ducks": "ANA",
        "Arizona Coyotes": "ARI",
        "Utah Mammoth": "UTA",
        "Boston Bruins": "BOS",
        "Buffalo Sabres": "BUF",
        "Calgary Flames": "CGY",
        "Carolina Hurricanes": "CAR",
        "Chicago Blackhawks": "CHI",
        "Colorado Avalanche": "COL",
        "Columbus Blue Jackets": "CBJ",
        "Dallas Stars": "DAL",
        "Detroit Red Wings": "DET",
        "Edmonton Oilers": "EDM",
        "Florida Panthers": "FLA",
        "Los Angeles Kings": "LAK",
        "Minnesota Wild": "MIN",
        "Montreal Canadiens": "MTL",
        "Nashville Predators": "NSH",
        "New Jersey Devils": "NJD",
        "New York Islanders": "NYI",
        "New York Rangers": "NYR",
        "Ottawa Senators": "OTT",
        "Philadelphia Flyers": "PHI",
        "Pittsburgh Penguins": "PIT",
        "San Jose Sharks": "SJS",
        "Seattle Kraken": "SEA",
        "St Louis Blues": "STL",
        "Tampa Bay Lightning": "TBL",
        "Toronto Maple Leafs": "TOR",
        "Vancouver Canucks": "VAN",
        "Vegas Golden Knights": "VGK",
        "Washington Capitals": "WSH",
        "Winnipeg Jets": "WPG",
    }

    # Normalize first, then look up
    normalized = normalize_team_name(team_name)
    return abbrev_map.get(normalized)


def fuzzy_match_team(partial_name: str) -> Optional[str]:
    """
    Fuzzy match a partial team name.

    Args:
        partial_name: Partial or misspelled team name

    Returns:
        Best matching team name or None
    """
    partial_lower = partial_name.lower().strip()

    # Direct substring match
    for key in TEAM_NAME_MAPPINGS.keys():
        if partial_lower in key.lower() or key.lower() in partial_lower:
            return TEAM_NAME_MAPPINGS[key]

    return None
