from datetime import date, timedelta

import pytest
from sqlalchemy import text

from tests.test_academic import school as school_fixture  # noqa: F401
from tests.test_auth import login
from tests.test_external_requests import context as context_fixture  # noqa: F401
from tests.test_files import file_services as file_services_fixture  # noqa: F401
from tests.test_internship_submissions import placement_context as placement_context_fixture  # noqa: F401


@pytest.fixture
def school(request):
    return request.getfixturevalue("school_fixture")


@pytest.fixture
def file_services(request):
    return request.getfixturevalue("file_services_fixture")


@pytest.fixture
def context(request):
    return request.getfixturevalue("context_fixture")


@pytest.fixture
def placement_context(request):
    return request.getfixturevalue("placement_context_fixture")


def test_faculty_transfers_active_placement_and_blocks_old_or_foreign_scope(
    client, db, school, placement_context, create_user
):
    placement_id = placement_context["placement"]["id"]
    faculty = placement_context["faculty"]
    other_fac = school["faculties"][1]["id"]
    foreign_faculty = create_user("FACULTY", faculty=other_fac)

    # Tạo doanh nghiệp mới ACTIVE và request APPROVED tương ứng cho enrollment
    new_ent_id = db.scalar(
        text(
            """INSERT INTO enterprises(tax_code, legal_name, address, status)
               VALUES('0312345678', 'Công ty Chuyển Tiếp Mới', 'Hà Nội', 'ACTIVE')
               RETURNING id"""
        )
    )
    new_req_id = db.scalar(
        text(
            """INSERT INTO external_company_requests(
                   enrollment_id, enterprise_id, evidence_file_id,
                   position_name, start_date, end_date, status,
                   reviewed_by, reviewed_at, decision_reason
               )
               SELECT enrollment_id, :ent, evidence_file_id,
                      'Backend Intern', CURRENT_DATE, CURRENT_DATE + 45, 'APPROVED',
                      :fac, now(), 'Đã duyệt chuyển nơi thực tập'
               FROM external_company_requests
               WHERE id = (SELECT request_id FROM internship_placements WHERE id = :pid)
               RETURNING id"""
        ),
        {"ent": new_ent_id, "fac": faculty["id"], "pid": placement_id},
    )

    payload = {
        "new_enterprise_id": str(new_ent_id),
        "source": "EXTERNAL",
        "request_id": str(new_req_id),
        "start_date": str(date.today()),
        "end_date": str(date.today() + timedelta(days=45)),
        "supervisor_name": "Nguyễn Văn Quản Lý",
        "supervisor_email": "ql@chuyentiep.example.org",
        "reason": "Doanh nghiệp cũ tạm ngừng tiếp nhận sinh viên",
    }

    # Khoa khác không thể transfer -> 404
    tok_foreign = login(client, foreign_faculty)
    r_forbid = client.post(
        f"/api/v1/internship-placements/{placement_id}/transfer",
        json=payload,
        headers={"Authorization": f"Bearer {tok_foreign}"},
    )
    assert r_forbid.status_code == 404

    # Khoa đúng phạm vi transfer thành công -> placement cũ TRANSFERRED, mới ACTIVE
    tok_fac = login(client, faculty)
    r_ok = client.post(
        f"/api/v1/internship-placements/{placement_id}/transfer",
        json=payload,
        headers={"Authorization": f"Bearer {tok_fac}"},
    )
    assert r_ok.status_code == 201, r_ok.text
    new_placement = r_ok.json()["data"]
    assert new_placement["status"] == "ACTIVE"
    assert new_placement["enterprise_id"] == str(new_ent_id)
    assert new_placement["id"] != str(placement_id)

    old_status = db.scalar(
        text("SELECT status FROM internship_placements WHERE id=:id"),
        {"id": placement_id},
    )
    assert old_status == "TRANSFERRED"

    # Transfer lại placement cũ đã TRANSFERRED -> 409
    r_dup = client.post(
        f"/api/v1/internship-placements/{placement_id}/transfer",
        json=payload,
        headers={"Authorization": f"Bearer {tok_fac}"},
    )
    assert r_dup.status_code == 409
