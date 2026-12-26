"""Legacy import path for seat scripts. Share all graph objects and route caches."""
from cs2_map import *
import cs2_map as _active

B_WINDOW, XBOX = ENTRANCES.get("window"), ENTRANCES.get("xbox")


def __getattr__(name):
    if name == "window_route" and MAP == "dust2":
        import window_route
        return window_route
    return getattr(_active, name)
