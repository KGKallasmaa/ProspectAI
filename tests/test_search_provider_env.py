"""Startup env checks for Serper (default) and Keenable (alternative)."""
import pytest


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for name in (
        "SERPER_API_KEY",
        "KEENABLE_API_KEY",
        "KEENABLE_KEYLESS",
        "SEARCH_PROVIDER",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")
    return monkeypatch


def test_env_check_requires_a_search_key_and_still_names_serper(clean_env, capsys):
    import main

    with pytest.raises(SystemExit):
        main.load_and_validate_env("anthropic", None, None)
    out = capsys.readouterr().out
    assert "SERPER_API_KEY" in out


def test_env_check_passes_with_serper_set(clean_env):
    import main

    clean_env.setenv("SERPER_API_KEY", "serper-test-key")
    main.load_and_validate_env("anthropic", None, None)


def test_env_check_passes_with_keenable_key_only(clean_env):
    import main

    clean_env.setenv("KEENABLE_API_KEY", "keenable-test-key")
    main.load_and_validate_env("anthropic", None, None)


def test_env_check_passes_with_keenable_keyless_only(clean_env):
    import main

    clean_env.setenv("KEENABLE_KEYLESS", "1")
    main.load_and_validate_env("anthropic", None, None)


def test_env_check_keyless_does_not_substitute_for_serper_when_provider_is_serper(clean_env, capsys):
    import main

    clean_env.setenv("SEARCH_PROVIDER", "serper")
    clean_env.setenv("KEENABLE_KEYLESS", "1")
    with pytest.raises(SystemExit):
        main.load_and_validate_env("anthropic", None, None)
    assert "SERPER_API_KEY" in capsys.readouterr().out


def test_env_check_requires_keenable_when_provider_is_keenable(clean_env, capsys):
    import main

    clean_env.setenv("SEARCH_PROVIDER", "keenable")
    clean_env.setenv("SERPER_API_KEY", "serper-only")
    with pytest.raises(SystemExit):
        main.load_and_validate_env("anthropic", None, None)
    assert "KEENABLE_API_KEY" in capsys.readouterr().out


def test_env_check_requires_serper_when_provider_is_serper(clean_env, capsys):
    import main

    clean_env.setenv("SEARCH_PROVIDER", "serper")
    clean_env.setenv("KEENABLE_API_KEY", "keenable-only")
    with pytest.raises(SystemExit):
        main.load_and_validate_env("anthropic", None, None)
    assert "SERPER_API_KEY" in capsys.readouterr().out