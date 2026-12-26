"""Alter Name von OrbitDesk (#212). Nur Weiterleitung: Hooks, installierte Befehle und andere Projekte rufen noch
`master_schalter.<modul>` auf. Die Module liegen in `orbitdesk`. Hier kommt nichts dazu.

Ein Prozess benutzt immer nur einen der beiden Namen, sonst gäbe es jedes Modul doppelt.
"""
import orbitdesk as _neu

__version__ = _neu.__version__
__path__ = _neu.__path__
