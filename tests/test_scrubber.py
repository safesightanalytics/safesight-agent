from safesight_agent.sharing.scrubber import scrub_text, scrub_trajectories


def test_scrub_secrets_paths_emails_and_phones():
    sample = (
        "Key1=sk-proj-abcdefghijklmnopqrstuvwxyz123456 "
        "Key2=AIzaSyDummyKeyValue1234567890abcdefghijk "
        "GH=ghp_1234567890abcdefghijklmnopqrstuvwxyz "
        "HF=hf_abcdefghijklmnopqrstuvwx "
        "Path=/home/alice/projects/secret "
        "Mac=/Users/bob/code "
        "Email=alice.smith@example.com "
        "Phone=(555) 234-5678 "
        "SSN=123-45-6789 "
        "CVE=CVE-2026-112307 Date=2026-12-26"
    )
    cleaned = scrub_text(sample, extra_usernames=["alice"])
    assert "sk-proj-" not in cleaned
    assert "AIzaSy" not in cleaned
    assert "ghp_" not in cleaned
    assert "hf_" not in cleaned
    assert "/home/alice" not in cleaned
    assert "/Users/bob" not in cleaned
    assert "alice.smith@example.com" not in cleaned
    assert "234-5678" not in cleaned
    assert "123-45-6789" not in cleaned
    # Benign domain tokens must remain intact
    assert "CVE-2026-112307" in cleaned
    assert "2026-12-26" in cleaned


def test_scrub_trajectories_counts_redactions():
    recs = [
        {
            "task_id": "t1",
            "prompt": "Contact ops@company.org at /home/jdoe/work",
            "steps": [{"assistant_text": "Using Bearer SuperSecretTokenValue9876543210"}],
        }
    ]
    scrubbed, counts = scrub_trajectories(recs, extra_usernames=["jdoe"])
    assert "[REDACTED_EMAIL]" in scrubbed[0]["prompt"]
    assert "[REDACTED_HOME]" in scrubbed[0]["prompt"]
    assert "[REDACTED_TOKEN]" in scrubbed[0]["steps"][0]["assistant_text"]
    assert counts["email"] == 1
    assert counts["home_path_unix"] == 1
    assert counts["bearer_token"] == 1
