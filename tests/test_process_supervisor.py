from kasa_sr.platform_win.process_supervisor import FreezePolicy, _child_env, _names


def run(policy, start, end, tick, **kw):
    return [policy.observe(t, tick, **kw) for t in range(start, end + 1)]


def test_idle_and_unarmed_never_restart():
    p = FreezePolicy()
    assert not any(run(p, 0, 40, 1))
    assert not p.observe(41, 1, pulse=True)
    assert not any(run(p, 42, 100, 1))


def test_continuous_stall_after_input_recovers_only_after_deadline():
    p = FreezePolicy()
    p.observe(0, 1, pulse=True)
    assert not any(run(p, 1, 9, 1))
    assert not any(run(p, 10, 24, 2))
    assert p.observe(25, 2)


def test_fresh_pulse_and_late_user_input_have_grace():
    p = FreezePolicy()
    p.observe(0, 5, pulse=True)
    assert not any(run(p, 1, 24, 5))
    assert not any(run(p, 25, 29, 6))
    assert p.observe(30, 6)
    assert not p.observe(31, 6, pulse=True)
    assert not any(run(p, 32, 75, 6))


def test_secure_desktop_inhibit_and_suspend_disarm_until_new_pulse():
    for state in ("secure", "suspend", "unknown"):
        p = FreezePolicy()
        p.observe(0, 1, pulse=True)
        assert not any(run(p, 1, 20, 2))
        if state == "secure":
            assert not p.observe(21, 2, safe=False)
            start = 22
        elif state == "unknown":
            assert not p.observe(21, None)
            start = 22
        else:
            assert not p.observe(90, 2)
            start = 91
        assert not any(run(p, start, start + 60, 3))
        p.observe(start + 61, 3, pulse=True)
        assert not any(run(p, start + 62, start + 85, 4))
        assert p.observe(start + 86, 4)


def test_private_names_and_clean_child_environment(monkeypatch):
    monkeypatch.setenv("KASA_INSTANCE_HELD", "1")
    monkeypatch.setenv("KASA_CHIME_PLAYED", "1")
    env = _child_env()
    assert "KASA_INSTANCE_HELD" not in env and "KASA_CHIME_PLAYED" not in env
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert len(set(_names(123, "a" * 32))) == 3
    assert set(_names(123, "a" * 32)).isdisjoint(_names(123, "b" * 32))
