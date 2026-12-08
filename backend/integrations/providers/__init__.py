"""Calendar providers behind one interface (mikairo-docs calendar-integration.md).

The core only knows the models; it never imports a provider module.
"""

from integrations.providers.google import GoogleCalendarProvider

PROVIDERS = {"google": GoogleCalendarProvider}


def get_provider(key: str = "google") -> GoogleCalendarProvider:
    return PROVIDERS[key]()
