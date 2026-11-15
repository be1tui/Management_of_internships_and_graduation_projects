"""Tác vụ bảo trì định kỳ: hết hạn giữ chỗ 72h và nhắc hạn báo cáo tuần ĐATN."""

import json

from sqlalchemy import text


def expire_reserved_applications(db) -> int:
    rows = (
        db.execute(
            text(
                """UPDATE internship_applications ia
                   SET status = 'EXPIRED', updated_at = now()
                   FROM course_enrollments ce
                   WHERE ia.enrollment_id = ce.id
                     AND ia.status = 'RESERVED'
                     AND ia.reserved_until IS NOT NULL
                     AND ia.reserved_until <= now()
                   RETURNING ia.id, ia.posting_id, ce.student_id"""
            )
        )
        .mappings()
        .all()
    )
    for r in rows:
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                   VALUES(:uid, 'APPLICATION_RESERVATION_EXPIRED',
                          'Đề nghị giữ chỗ thực tập đã hết hạn 72 giờ',
                          CAST(:payload AS jsonb))"""
            ),
            {
                "uid": r["student_id"],
                "payload": json.dumps(
                    {"application_id": str(r["id"]), "posting_id": str(r["posting_id"])}
                ),
            },
        )
    return len(rows)


def send_weekly_deadline_reminders(db) -> int:
    rows = (
        db.execute(
            text(
                """SELECT wr.id, wr.assignment_id, wr.week_no, wr.due_at,
                          ce.student_id, ta.advisor_id,
                          (wr.due_at < now()) AS is_overdue
                   FROM weekly_reports wr
                   JOIN thesis_assignments ta ON ta.id = wr.assignment_id
                   JOIN course_enrollments ce ON ce.id = ta.enrollment_id
                   WHERE ta.status = 'ACTIVE'
                     AND wr.status IN ('DRAFT', 'NEEDS_REVISION')
                     AND wr.due_at <= now() + interval '48 hours'
                     AND NOT EXISTS (
                         SELECT 1 FROM notifications n
                         WHERE n.recipient_id = ce.student_id
                           AND n.type IN ('WEEKLY_DEADLINE_REMINDER', 'WEEKLY_OVERDUE_ALERT')
                           AND n.payload_json->>'report_id' = wr.id::text
                           AND n.created_at >= now() - interval '24 hours'
                     )"""
            )
        )
        .mappings()
        .all()
    )
    sent = 0
    for r in rows:
        ntype = "WEEKLY_OVERDUE_ALERT" if r["is_overdue"] else "WEEKLY_DEADLINE_REMINDER"
        subj = (
            f"Cảnh báo trễ hạn báo cáo tuần {r['week_no']} ĐATN"
            if r["is_overdue"]
            else f"Nhắc nhở sắp đến hạn nộp báo cáo tuần {r['week_no']} ĐATN"
        )
        payload = json.dumps(
            {
                "report_id": str(r["id"]),
                "assignment_id": str(r["assignment_id"]),
                "week_no": r["week_no"],
            }
        )
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                   VALUES(:uid, :ntype, :subj, CAST(:payload AS jsonb))"""
            ),
            {"uid": r["student_id"], "ntype": ntype, "subj": subj, "payload": payload},
        )
        sent += 1
    return sent


def run_all_maintenance(db) -> dict:
    expired = expire_reserved_applications(db)
    reminded = send_weekly_deadline_reminders(db)
    db.commit()
    return {"expired_reservations": expired, "weekly_reminders_sent": reminded}
