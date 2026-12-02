# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from eduwisp_users.models import Membership, Organization, Role


@pytest.mark.django_db
def test_vicepreside_e_come_il_dirigente():
    scuola = Organization.objects.create(name="Scuola fittizia", slug="fittizia")
    vice = get_user_model().objects.create_user("vice")
    m = Membership(user=vice, organization=scuola, role=Role.SCHOOL_ADMIN, is_deputy=True)
    m.full_clean()
    m.save()
    assert m.role == Role.SCHOOL_ADMIN and m.is_deputy_head and "vicepreside" in str(m)
    m.role = Role.TEACHER
    assert not m.is_deputy_head  # mai poteri in più dal solo titolo
    with pytest.raises(ValidationError):
        m.full_clean()
