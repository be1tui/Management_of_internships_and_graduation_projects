from uuid import UUID

import pytest

from app.modules.ai import lexical
from app.modules.ai.document import Block, ParsedDocument
from app.modules.ai.lexical import CorpusIndex, Source, fingerprint, signed_fingerprint, winnow
from app.modules.ai.normalization import prepare


def doc(*blocks, exclude=False):
    return prepare(
        ParsedDocument(
            parser_revision="fixture",
            blocks=[Block(id=f"b{i}", text=value, page=i + 1) for i, value in enumerate(blocks)],
        ),
        exclude,
    )


def check(target, *sources):
    return CorpusIndex(
        UUID(int=100), [Source(UUID(int=i), 1, source) for i, source in enumerate(sources, 1)]
    ).check(target)


def test_fingerprints_have_stable_serialization_and_rightmost_tie(monkeypatch):
    assert fingerprint(["ab", "c"]) != fingerprint(["a", "bc"])
    assert signed_fingerprint(2**64 - 1) == -1
    monkeypatch.setattr(lexical, "fingerprint", lambda _: 1)
    assert winnow(tuple("abcdefghij"), 0, 10) == ((1, 3), (1, 4), (1, 5))
    assert winnow(tuple("abcdefg"), 0, 7) == ((1, 0), (1, 1), (1, 2))


def test_collision_and_same_topic_do_not_count_as_match(monkeypatch):
    monkeypatch.setattr(lexical, "fingerprint", lambda _: 1)
    target = doc("thuật toán đo vùng ngập từ ảnh vệ tinh trên sông")
    result = check(target, doc("cảm biến kiểm tra nhiệt độ hồ chứa nước trong mùa mưa"))
    assert result.pairs_checked > 0 and result.score.lexical_percent == 0
    assert not result.matches


def test_exact_crosses_chunk_boundary_unions_multiple_sources():
    words = [f"mục{i}" for i in range(385)]
    target = doc(" ".join(words))
    span = " ".join(words[185:224])
    result = check(target, doc(span), doc(" ".join(words[194:245])))
    assert result.score.lexical_matched == 60
    assert len(result.matches) == 2
    assert result.matches[0].target_span == (185, 224)
    assert result == check(target, doc(span), doc(" ".join(words[194:245])))


def test_unaccented_insert_delete_and_substitute_count_only_pairs():
    source = doc(
        "đề án thử mô hình đối chiếu ngôn ngữ văn bản tiếng việt với nhiều bản nộp tổng hợp"
    )
    changed = doc(
        "de an thu mo hinh doi chieu moi ngon ngu van ban tieng viet voi vai nop tong hop"
    )
    result = check(changed, source)
    assert result.score.lexical_matched == 17
    assert result.matches[0].kind == "NEAR_EXACT"
    assert 7 not in {p for m in result.matches for p, _ in m.positions}
    assert result.score.semantic_only_percent is None


def test_reordered_sections_and_short_exact():
    a = "bài toán xử lý ngôn ngữ tự nhiên"
    b = "điểm đo phải dùng đúng tập dữ liệu"
    target = doc(b + " / " + a)
    result = check(target, doc(a + " / " + b))
    assert result.score.lexical_matched == 16
    assert {m.kind for m in result.matches} == {"EXACT"}
    assert check(doc("một hai ba bốn năm"), doc("một hai ba bốn năm")).score.lexical_percent == 0


def test_no_artifacts_cross_exclusion_or_block_boundaries():
    target = doc("một hai ba bốn “bỏ đi” [1] năm sáu bảy tám", exclude=True)
    result = check(target, doc("một hai ba bốn năm sáu bảy tám"))
    assert result.score.lexical_matched == 0
    target = doc("một hai ba bốn", "năm sáu bảy tám")
    result = check(target, doc("một hai ba bốn năm sáu bảy tám"))
    assert not result.matches


@pytest.mark.parametrize(
    ("target", "sources", "code"),
    [
        (doc(""), [doc("có văn bản nguồn")], "NO_EXTRACTABLE_TEXT"),
        (
            doc("“bỏ đi”", exclude=False).model_copy(update={"eligible_tokens": 0, "chunks": []}),
            [doc("có văn bản nguồn")],
            "NO_ELIGIBLE_TEXT",
        ),
        (doc("văn bản đủ để làm đích"), [], "INSUFFICIENT_CORPUS"),
        (doc("văn bản đủ để làm đích"), [doc("ít chữ")], "INSUFFICIENT_CORPUS"),
    ],
)
def test_not_computed_is_null(target, sources, code):
    result = check(target, *sources)
    assert result.status == "PARTIAL" and result.warnings == (code,)
    assert result.score.lexical_percent is None


def test_budget_is_stable_and_marks_the_scope_partial(monkeypatch):
    monkeypatch.setattr(lexical, "CHUNK_LIMIT", 1)
    target = doc("đây là văn bản được dùng để đo thử số lượng nguồn")
    result = check(target, target, target)
    assert result.status == "PARTIAL" and "CANDIDATE_BUDGET" in result.warnings
    assert result.score.lexical_percent == 100
    assert result.retrieved_sources == {UUID(int=1)}
    assert result.pairs_total == 2 and result.pairs_checked == 1
