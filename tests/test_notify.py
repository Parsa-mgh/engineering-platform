"""Network-free tests for notification configuration and dispatch."""
from core import notify


def test_load_config_from_env(monkeypatch):
    values = {
        "SMTP_HOST": "smtp.example.test",
        "SMTP_PORT": "2525",
        "SMTP_USER": "mailer",
        "SMTP_PASS": "env-only-secret",
        "MAIL_FROM": "scan@example.test",
        "MAIL_TO": "one@example.test, two@example.test ,,",
        "TELEGRAM_TOKEN": "fake-token",
        "TELEGRAM_CHAT_ID": "12345",
        "WEBHOOK_URL": "https://example.test/hook",
        "NOTIFY_DRY_RUN": "0",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    cfg = notify.load_config_from_env()
    assert cfg.smtp_host == "smtp.example.test"
    assert cfg.smtp_port == 2525
    assert cfg.smtp_user == "mailer"
    assert cfg.smtp_pass == "env-only-secret"
    assert cfg.mail_from == "scan@example.test"
    assert cfg.mail_to == ["one@example.test", "two@example.test"]
    assert cfg.telegram_token == "fake-token"
    assert cfg.telegram_chat_id == "12345"
    assert cfg.webhook_url == "https://example.test/hook"
    assert cfg.dry_run is False


def test_load_config_defaults_to_dry_run(monkeypatch):
    for key in (
        "SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASS", "MAIL_FROM",
        "MAIL_TO", "TELEGRAM_TOKEN", "TELEGRAM_CHAT_ID", "WEBHOOK_URL",
        "NOTIFY_DRY_RUN",
    ):
        monkeypatch.delenv(key, raising=False)
    assert notify.load_config_from_env().dry_run is True


def test_build_message_contains_counts_and_added_tag():
    subject, body = notify.build_message(
        {"added": 1, "removed": 2, "modified": 3},
        {"added": [{"tag": "PT-1001"}], "removed": [], "modified": []},
        "Unit 100", "B",
    )
    assert "[P&ID] Unit 100 rev B - 1 added / 2 removed / 3 modified" == subject
    assert "PT-1001" in body


def test_notify_all_with_empty_config_skips_all_channels():
    result = notify.notify_all(
        notify.NotifyConfig(), {}, {}, "Unit 100", "B"
    )
    assert result == {"email": False, "telegram": False, "webhook": False}


def test_notify_all_dry_run_never_connects():
    cfg = notify.NotifyConfig(
        smtp_host="smtp.invalid", mail_from="from@example.test",
        mail_to=["to@example.test"], telegram_token="fake-token",
        telegram_chat_id="123", webhook_url="https://invalid.example/hook",
        dry_run=True,
    )
    result = notify.notify_all(cfg, {}, {}, "Unit 100", "B")
    assert result == {"email": True, "telegram": True, "webhook": True}


def test_channel_failure_does_not_stop_other_channels(monkeypatch):
    cfg = notify.NotifyConfig(
        smtp_host="smtp.invalid", mail_from="from@example.test",
        mail_to=["to@example.test"], telegram_token="fake-token",
        telegram_chat_id="123", webhook_url="https://invalid.example/hook",
        dry_run=True,
    )

    def fail_email(*args, **kwargs):
        raise RuntimeError("simulated SMTP failure")

    monkeypatch.setattr(notify, "send_email", fail_email)
    result = notify.notify_all(cfg, {}, {}, "Unit 100", "B")
    assert result == {"email": False, "telegram": True, "webhook": True}
