"""Refresh failures shared by all statistical adapters."""


class RefreshBusy(Exception):
    pass


class RefreshCooldown(Exception):
    pass


class RefreshFailed(Exception):
    pass
