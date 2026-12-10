# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Segreti dei dispositivi (modulo di base condiviso, ADR-0031)."""

from eduwisp_users.secrets import check_secret, hash_secret, new_secret


def test_new_secret_casuale_e_lungo():
    a, b = new_secret(), new_secret()
    assert a != b
    assert len(a) >= 32


def test_hash_deterministico_ed_esadecimale():
    h = hash_secret("prova")
    assert h == hash_secret("prova")
    assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)


def test_check_secret():
    s = new_secret()
    assert check_secret(s, hash_secret(s))
    assert not check_secret("sbagliato", hash_secret(s))
