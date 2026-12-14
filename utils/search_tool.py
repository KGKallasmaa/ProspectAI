"""Choose the market-discovery search tool without changing the default Serper path."""

import os


def _truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def has_keenable_api_key() -> bool:
    """True when a non-empty ``KEENABLE_API_KEY`` is set (keyless mode does not count)."""
    return bool(os.getenv("KEENABLE_API_KEY", "").strip())


def keenable_keyless_enabled() -> bool:
    return _truthy("KEENABLE_KEYLESS")


def keenable_usable() -> bool:
    return has_keenable_api_key() or keenable_keyless_enabled()


def chosen_search_provider() -> str:
    explicit = os.getenv("SEARCH_PROVIDER", "").strip().lower()
    serper = bool(os.getenv("SERPER_API_KEY"))
    keenable = keenable_usable()
    if explicit in {"keenable", "serper"}:
        return explicit
    if serper:
        return "serper"
    if keenable:
        return "keenable"
    return "serper"


def build_search_tool():
    if chosen_search_provider() == "keenable":
        from utils.patient_keenable_tool import PatientKeenableTool
        return PatientKeenableTool()
    from utils.patient_serper_tool import PatientSerperDevTool
    return PatientSerperDevTool()
