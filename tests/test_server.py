"""Tests of the provider loaded by a real server."""

from music_assistant_models.enums import ProviderTier

from music_assistant.mass import MusicAssistant
from tests import DOMAIN


async def test_provider_loads_with_its_page_and_menu_action(mass: MusicAssistant) -> None:
    """The server loads the provider from this repository as a community provider."""
    manifest = mass.get_provider_manifest(DOMAIN)

    assert manifest.tier == ProviderTier.COMMUNITY
    assert manifest.page is not None
    assert [action.id for action in manifest.menu_actions] == ["add"]


async def test_the_texts_of_the_page_load_in_german(mass: MusicAssistant) -> None:
    """The server reads the texts of the page from strings.json and its translations."""
    await mass.translations.ensure_locale_loaded("de_DE")
    key = f"provider.{DOMAIN}.page_texts.title"

    assert mass.translations.get_translation(key, "de_DE") == "Kreativ-Tonies"
    assert mass.translations.get_translation(key, "en") == "Creative Tonies"
