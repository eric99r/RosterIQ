"""Individual positions supported by NFL fantasy research."""

FANTASY_POSITIONS = ("QB", "RB", "FB", "WR", "TE", "K")


def position_group(value):
    return "RB" if value == "FB" else value


def matches_position(actual, requested):
    return not requested or actual == requested or (requested == "RB" and actual == "FB")
