# PyTraffic -- package root.
#
# The original Python 2 code used Misc.normalize_path() against the
# directory holding the sources (/usr/share/pytraffic) as its runtime
# root. In this layout the same directory is this package directory:
# themes/, music/, doc/, libglade/, sound_test/, ttraffic.levels and
# config.db all sit next to the modules, so normalize_path() resolves
# the package root through importlib.resources and all data files
# ship inside the installed distribution (see pyproject.toml).

__version__ = "2.5.4.post3+epsilon"
