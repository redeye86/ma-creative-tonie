"""
Enable the server's test fixture, and make the provider importable as the server imports it.

`mass` gives a started server in dev mode with this repository as its local provider folder.
The other tests import the provider as `music_assistant.providers.creative_tonie`, the way the
server loads a community provider.
"""

from music_assistant import providers
from tests import REPOSITORY

pytest_plugins = ["music_assistant.testing"]

if str(REPOSITORY) not in providers.__path__:
    providers.__path__.append(str(REPOSITORY))
