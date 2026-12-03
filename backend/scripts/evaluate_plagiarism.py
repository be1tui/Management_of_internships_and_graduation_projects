"""Reproducible lexical evaluator using original synthetic Vietnamese fixtures only."""

import argparse
import hashlib
import json
import math
import random
import statistics
import time
import unicodedata
from collections import Counter
from dataclasses import dataclass
from uuid import UUID

from app.modules.ai.document import Block, ParsedDocument
from app.modules.ai.lexical import REVISION, CorpusIndex, Source
from app.modules.ai.normalization import prepare
from app.modules.ai.semantic import SEMANTIC_REVISION, analyze_semantic

FIXTURE_REVISION = "vi-synthetic-groups-v1"
SEED = 1701
GROUPS = ("exact", "near", "same_topic", "unrelated")
COMMON = """đề án hướng dẫn đánh giá nhóm nghiên cứu sử dụng dữ liệu kết quả mô hình kiểm tra
định lượng phân tích thiết kế điều kiện thực nghiệm quy trình chương trình phương pháp
tổng hợp triển khai khảo sát tài liệu báo cáo thuật toán đánh dấu phiên bản công cụ
đối chiếu giới hạn xác minh quan sát ghi nhận thay đổi học vụ truy xuất xử lý mô tả""".split()
TOPICS = (
    "mưa ngập sông hồ đập nước cống triều bão cát đá phù sa lũ trạm bờ dòng thoát bơm ẩm mực",
    "mạng máy kết nối cổng gói chuỗi nhật ký nút cụm luồng bộ nhớ đệm CPU RAM tải hàng đợi",
    "giáo trình bài giảng sinh viên đọc viết mẫu chữ văn phong trích dẫn nguồn bảng mục lục",
    "ảnh góc điểm sáng tối vùng màu kênh nhiệt độ cảm biến ánh bóng đường nét hình tọa độ",
)


@dataclass
class Fixture:
    group: str
    id: int
    source: tuple[str, ...]
    target: tuple[str, ...]
    truth: tuple[tuple[int, int], ...]


def words(rng, topic, count):
    vocabulary = COMMON + TOPICS[topic].split() * 2
    return tuple(rng.choices(vocabulary, k=count))


def unaccented(word):
    return "".join(
        c for c in unicodedata.normalize("NFD", word) if not unicodedata.combining(c)
    ).replace("đ", "d")


def fixtures(split):
    seed = SEED if split == "tuning" else SEED + 1
    offset = 1 if split == "tuning" else 10_001
    rng = random.Random(seed)
    count = 30 if split == "tuning" else 100
    for group_index, group in enumerate(GROUPS):
        for sample in range(count):
            topic = sample % len(TOPICS)
            source = words(rng, topic, 140)
            id_ = offset + group_index * count + sample
            if group in {"same_topic", "unrelated"}:
                # Same-topic negatives share the topic vocabulary plus a seven-token phrase.
                other_topic = topic if group == "same_topic" else (topic + 1) % len(TOPICS)
                prefix = source[:7] if group == "same_topic" and sample % 2 == 0 else ()
                yield Fixture(group, id_, source, prefix + words(rng, other_topic, 61), ())
                continue
            prefix = words(rng, topic, 188 if sample % 10 == 0 else 12)
            start = 17 + sample % 7
            length = (8 + sample % 49) if group == "exact" else 36 + sample % 23
            edited, truth = list(prefix), []
            for index in range(start, start + length):
                pos = index - start
                if group == "near" and pos in {12, 29}:
                    continue
                if group == "near" and pos in {7, 20}:
                    edited.append("chèn")
                if group == "near" and pos == 15:
                    edited.append("hiệu")
                    continue
                token = source[index]
                truth.append((len(edited), index))
                edited.append(unaccented(token) if group == "near" and sample % 2 == 0 else token)
            suffix = words(rng, topic, 205 if sample % 10 == 0 else 13)
            yield Fixture(group, id_, source, tuple(edited) + suffix, tuple(truth))


def document(*pages):
    return prepare(
        ParsedDocument(
            parser_revision="synthetic-blocks-v1",
            blocks=[
                Block(id=f"p{page}", page=page, text=" ".join(tokens))
                for page, tokens in enumerate(pages, 1)
            ],
        )
    )


def ratio(a, b):
    return a / b if b else None


def confidence(rows, measure):
    rng = random.Random(SEED)
    samples = sorted(measure(rng.choices(rows, k=len(rows))) for _ in range(1_000))
    return [samples[24], samples[974]]


def evaluate(split):
    items = list(fixtures(split))
    serialized = json.dumps([vars(item) for item in items], ensure_ascii=False, sort_keys=True)
    manifest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    index = CorpusIndex(
        UUID(int=0), [Source(UUID(int=item.id), 1, document(item.source)) for item in items]
    )
    metrics = {group: Counter() for group in GROUPS}
    rows = {group: [] for group in GROUPS}
    errors = []
    coverage = Counter()
    retrieval = Counter()
    attribution = Counter()
    for item in items:
        result = index.check(document(item.target))
        prediction = {a for match in result.matches for a, _ in match.positions}
        gold = {a for a, _ in item.truth}
        tp, fp, fn = len(gold & prediction), len(prediction - gold), len(gold - prediction)
        tn = len(item.target) - tp - fp - fn
        coverage[result.status] += 1
        metrics[item.group].update(
            tp=tp,
            fp=fp,
            fn=fn,
            tn=tn,
            samples=1,
            predicted_positive=bool(prediction),
            positive=bool(gold),
        )
        rows[item.group].append((tp, fp, fn, int(bool(prediction))))
        errors.append(abs(100 * len(gold) / len(item.target) - result.score.lexical_percent))
        if gold:
            correct_source = UUID(int=item.id)
            for k in (1, 5, 20):
                retrieval[str(k)] += correct_source in result.ranked_sources[:k]
            options = []
            for match in result.matches:
                matched_positions = {a for a, _ in match.positions}
                overlap = len(matched_positions & gold) / len(matched_positions | gold)
                if overlap >= 0.5:
                    options.append((overlap, match))
            if options:
                _, best_match = max(options, key=lambda option: option[0])
                attribution["evaluated"] += 1
                attribution["correct"] += best_match.document_id == correct_source
        coverage["segments_predicted"] += len(result.matches)
        coverage["segments_expected"] += bool(gold)
    for result in metrics.values():
        result["precision"] = ratio(result["tp"], result["tp"] + result["fp"])
        result["recall"] = ratio(result["tp"], result["tp"] + result["fn"])
        result["f1"] = ratio(2 * result["tp"], 2 * result["tp"] + result["fp"] + result["fn"])
        if not result["positive"]:
            result["pair_fpr"] = ratio(result["predicted_positive"], result["samples"])

    def micro(sample, *, f1=False):
        tp, fp, fn = (sum(row[i] for row in sample) for i in range(3))
        return 2 * tp / (2 * tp + fp + fn) if f1 else tp / (tp + fn)

    confidence_intervals = {
        "exact_recall": confidence(rows["exact"], micro),
        "near_f1": confidence(rows["near"], lambda values: micro(values, f1=True)),
        "same_topic_fpr": confidence(
            rows["same_topic"], lambda values: statistics.mean(x[3] for x in values)
        ),
    }
    gates = {
        "exact_recall": metrics["exact"]["recall"] >= 0.95,
        "near_f1": metrics["near"]["f1"] >= 0.85,
        "same_topic_fpr": metrics["same_topic"]["pair_fpr"] <= 0.05,
        "coverage": coverage["SUCCEEDED"] == len(items),
    }
    return dict(
        fixture_revision=FIXTURE_REVISION,
        manifest_sha256=manifest,
        engine_revision=REVISION,
        split=split,
        source_groups=len(items),
        per_group=metrics,
        coverage=coverage,
        retrieval_hits=retrieval,
        retrieval_denominator=sum(bool(i.truth) for i in items),
        source_attribution=attribution,
        segment_counts={
            "tp": attribution["correct"],
            "fp": coverage["segments_predicted"] - attribution["correct"],
            "fn": coverage["segments_expected"] - attribution["correct"],
        },
        mean_absolute_percent_error=statistics.mean(errors),
        confidence_intervals_95=confidence_intervals,
        gates=gates,
    )


def perf(size, repeats):
    rng = random.Random(SEED)
    sources = [words(rng, i % 4, 72) for i in range(size)]
    pages = []
    for i in range(100):
        index = i * size // 100
        page = words(rng, i % 4, 225) + sources[index][20:70] + words(rng, i % 4, 225)
        pages.append(page)
    target = document(*pages)
    build_start = time.perf_counter()
    index = CorpusIndex(
        UUID(int=0),
        [Source(UUID(int=i), 1, document(tokens)) for i, tokens in enumerate(sources, 1)],
    )
    build = time.perf_counter() - build_start
    samples = []
    cold = time.perf_counter()
    result = index.check(target)
    cold = time.perf_counter() - cold
    for _ in range(repeats):
        start = time.perf_counter()
        result = index.check(target)
        samples.append(time.perf_counter() - start)
    try:
        import sys
        from resource import RUSAGE_SELF, getrusage

        peak = getrusage(RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024)
    except ImportError:
        peak = None
    p95 = sorted(samples)[math.ceil(0.95 * repeats) - 1]
    return dict(
        size=size,
        source_tokens=size * 72,
        target_tokens=target.eligible_tokens,
        target_chunks=len(target.chunks),
        pages=100,
        repeats=repeats,
        cold_seconds=cold,
        index_build_seconds=build,
        p50_seconds=statistics.median(samples),
        p95_seconds=p95,
        max_seconds=max(samples),
        peak_process_bytes=peak,
        matches=len(result.matches),
        result=result.status,
        candidate_pairs=result.pairs_checked,
        engine_revision=REVISION,
        fixture_revision=FIXTURE_REVISION,
    )


def _paraphrase_fixtures():
    """Deterministic Vietnamese academic dataset comparing Lexical vs Hybrid on paraphrases."""
    items = [
        (
            1,
            "exact",
            "Hệ thống quản lý đồ án tốt nghiệp giúp sinh viên nộp quyển báo cáo trực tuyến và hỗ trợ giảng viên hướng dẫn theo dõi tiến độ hàng tuần một cách minh bạch và chính xác.",
            "Hệ thống quản lý đồ án tốt nghiệp giúp sinh viên nộp quyển báo cáo trực tuyến và hỗ trợ giảng viên hướng dẫn theo dõi tiến độ hàng tuần một cách minh bạch và chính xác.",
            True,
        ),
        (
            2,
            "exact",
            "Kho lưu trữ tài liệu cho phép hội đồng bảo vệ xem tóm tắt tỷ lệ tương đồng sau khi khoa gắn phiên bản bài nộp chính thức vào lịch bảo vệ.",
            "Kho lưu trữ tài liệu cho phép hội đồng bảo vệ xem tóm tắt tỷ lệ tương đồng sau khi khoa gắn phiên bản bài nộp chính thức vào lịch bảo vệ.",
            True,
        ),
        (
            3,
            "exact",
            "Quy trình kiểm tra bản nháp giới hạn tối đa hai lượt mỗi đề tài và tự động hoàn lại lượt nếu tệp PDF không trích xuất được văn bản.",
            "Quy trình kiểm tra bản nháp giới hạn tối đa hai lượt mỗi đề tài và tự động hoàn lại lượt nếu tệp PDF không trích xuất được văn bản.",
            True,
        ),
        (
            4,
            "near",
            "Nền tảng lưu trữ dữ liệu bảo mật cho phép cán bộ khoa kiểm tra tài liệu nguồn đối chiếu, đánh giá độ tin cậy của văn bản và phê duyệt hồ sơ trước khi bảo vệ.",
            "Nen tang luu tru du lieu an toan cho phep can bo khoa kiem tra tai lieu nguon doi chieu danh gia do tin cay cua van ban va phe duyet ho so truoc khi bao ve.",
            True,
        ),
        (
            5,
            "near",
            "Khi nguồn đối chiếu bị thu hồi khỏi kho lưu trữ, mọi báo cáo từng tham chiếu tới nguồn đó lập tức chuyển sang trạng thái cần kiểm tra lại.",
            "Khi nguon doi chieu bi thu hoi khoi kho luu tru thi moi bao cao tung tham chieu toi nguon do lap tuc chuyen sang trang thai can kiem tra lai.",
            True,
        ),
        (
            6,
            "near",
            "Cơ chế hàng đợi sử dụng khóa cập nhật từng dòng trong PostgreSQL để nhiều worker xử lý song song mà không nhận trùng cùng một tác vụ.",
            "Co che hang doi su dung khoa cap nhat tung dong trong PostgreSQL de nhieu worker xu ly song song ma khong nhan trung cung mot tac vu nay.",
            True,
        ),
        (
            7,
            "paraphrase",
            "Nhằm nâng cao hiệu quả quản lý hồ sơ, chúng tôi xây dựng hệ thống phần mềm tự động phát hiện nội dung tương đồng trong quyển đồ án của sinh viên trước khi giảng viên hướng dẫn đánh giá.",
            "Để cải thiện hiệu năng lưu trữ thông tin, nhóm phát triển nền tảng công cụ tự động hóa việc nhận diện văn bản trùng lặp đối với luận văn của người học trước lúc cán bộ hướng dẫn kiểm chứng.",
            True,
        ),
        (
            8,
            "paraphrase",
            "Thuật toán đối chiếu sử dụng cơ chế trích xuất dữ liệu từ tài liệu báo cáo và so sánh với kho dữ liệu lịch sử của nhà trường để tìm ra các đoạn sao chép có chỉnh sửa.",
            "Phương pháp kiểm tra áp dụng kỹ thuật bóc tách thông tin trong văn bản luận văn rồi rà soát cùng cơ sở dữ liệu khóa trước của trường đại học nhằm truy vết những phần diễn đạt lại.",
            True,
        ),
        (
            9,
            "paraphrase",
            "Quy trình phân quyền chặt chẽ bảo vệ quyền riêng tư người dùng, không lưu giữ bản nháp vào kho đối chiếu và chỉ cập nhật báo cáo đã được khoa phê duyệt vào cơ sở dữ liệu.",
            "Luồng xử lý kiểm soát truy cập nghiêm ngặt giúp an toàn thông tin tài khoản, tuyệt đối không ghi nhận thử nghiệm trước vào kho lưu trữ và chỉ bổ sung tài liệu sau khi khoa chấp thuận.",
            True,
        ),
        (
            10,
            "paraphrase",
            "Giao diện hiển thị kết quả đối chiếu rõ ràng cho phép cán bộ hướng dẫn và hội đồng xem chi tiết từng đoạn trùng lặp kèm giải trình của sinh viên để đưa ra kết luận chính xác.",
            "Màn hình trình bày đầu ra so sánh minh bạch hỗ trợ giáo viên và ban chấm điểm rà soát cụ thể từng vùng giống nhau cùng báo cáo của người học nhằm thẩm định mức độ tin cậy.",
            True,
        ),
        (
            11,
            "paraphrase",
            "Mô hình học máy trích xuất đặc trưng từ hình ảnh trang scan nhằm hỗ trợ phần mềm nhận diện văn bản tiếng Việt nhanh chóng và giảm thiểu sai sót khi phân tích tài liệu.",
            "Kiến trúc tự động bóc tách dữ liệu trong ảnh chụp giúp nền tảng phát hiện nội dung văn bản một cách kịp thời đồng thời hạn chế nhầm lẫn lúc đánh giá hồ sơ.",
            True,
        ),
        (
            12,
            "paraphrase",
            "Giải pháp tối ưu bộ nhớ giúp công cụ xử lý hàng loạt báo cáo với chi phí tài nguyên thấp mà vẫn bảo đảm tốc độ phản hồi và độ tin cậy cao cho người dùng.",
            "Phương pháp cải thiện tài nguyên hỗ trợ phần mềm vận hành nhiều tài liệu bằng ngân sách nhỏ nhưng giữ vững hiệu năng cùng chất lượng đầu ra đối với tài khoản.",
            True,
        ),
        (
            13,
            "same_topic_negative",
            "Trong chương trình đào tạo đại học, sinh viên năm cuối phải hoàn thành thực tập doanh nghiệp ít nhất tám tuần và nộp nhật ký công việc có xác nhận của người hướng dẫn tại công ty.",
            "Khi bảo vệ khóa luận trước hội đồng, mỗi thí sinh trình bày slide trong mười lăm phút và trả lời câu hỏi chuyên môn từ giảng viên phản biện về kiến trúc cơ sở dữ liệu.",
            False,
        ),
        (
            14,
            "same_topic_negative",
            "Hệ thống sử dụng Docker Compose để tách biệt máy chủ cơ sở dữ liệu PostgreSQL, kho lưu trữ đối tượng MinIO và dịch vụ quét mã độc ClamAV trên các mạng nội bộ riêng biệt.",
            "Giao diện người dùng được thiết kế bằng React và Tailwind CSS với chế độ tối, phân trang danh sách người dùng và biểu đồ thống kê số lượng sinh viên theo từng học kỳ.",
            False,
        ),
        (
            15,
            "same_topic_negative",
            "Mỗi đợt học phần mở đăng ký đề tài trong hai tuần đầu học kỳ và giới hạn số lượng sinh viên tối đa mà một giảng viên được phép hướng dẫn đồng thời.",
            "Bản xuất báo cáo định dạng CSV luôn chèn ký tự bảo vệ ở đầu ô bắt đầu bằng dấu bằng hoặc dấu cộng nhằm phòng tránh tấn công công thức Excel.",
            False,
        ),
        (
            16,
            "same_topic_negative",
            "Dịch vụ gửi thư điện tử sử dụng giao thức SMTP kết hợp hàng đợi bất đồng bộ để gửi mã xác thực đặt lại mật khẩu cho tài khoản bị khóa.",
            "Phòng đào tạo tổng hợp điểm phản biện, điểm hướng dẫn và điểm hội đồng theo trọng số cấu hình riêng của từng đợt tốt nghiệp trước khi khóa bảng điểm.",
            False,
        ),
    ]
    return items


def evaluate_paraphrase():
    items = _paraphrase_fixtures()
    sources = [Source(UUID(int=idx), 1, document(src.split())) for idx, _, src, _, _ in items]
    index = CorpusIndex(UUID(int=0), sources)
    source_chunks = []
    for idx, _, src, _, _ in items:
        doc = document(src.split())
        doc_id = UUID(int=idx)
        for c_idx, ch in enumerate(doc.chunks):
            toks = doc.tokens[ch.start : ch.end]
            source_chunks.append(
                {
                    "document_id": doc_id,
                    "index_revision": 1,
                    "chunk_index": c_idx,
                    "token_start": ch.start,
                    "token_end": ch.end,
                    "original_text": src,
                    "normalized_text": " ".join(t.normalized for t in toks),
                    "unaccented_text": " ".join(t.unaccented for t in toks),
                }
            )

    def summarize(mode: str):
        stats = {
            g: Counter() for g in ("exact", "near", "paraphrase", "same_topic_negative")
        }
        t0 = time.perf_counter()
        for _idx, group, _, tgt, expected in items:
            target_doc = document(tgt.split())
            lex = index.check(target_doc)
            lex_hit = bool(lex.matches)
            if mode == "lexical":
                hit = lex_hit
            else:
                lex_pos = {pos for m in lex.matches for pos, _ in m.positions}
                sem = analyze_semantic(target_doc, source_chunks, lex_pos, provider_name="local")
                hit = lex_hit or bool(sem.matches)
            stats[group].update(
                samples=1,
                tp=int(expected and hit),
                fp=int((not expected) and hit),
                fn=int(expected and (not hit)),
                tn=int((not expected) and (not hit)),
            )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
        tp = sum(s["tp"] for s in stats.values())
        fp = sum(s["fp"] for s in stats.values())
        fn = sum(s["fn"] for s in stats.values())
        prec = ratio(tp, tp + fp)
        rec = ratio(tp, tp + fn)
        f1 = ratio(2 * tp, 2 * tp + fp + fn)
        para = stats["paraphrase"]
        neg = stats["same_topic_negative"]
        return {
            "precision": prec,
            "recall": rec,
            "f1": f1,
            "paraphrase_recall": ratio(para["tp"], para["tp"] + para["fn"]),
            "same_topic_fpr": ratio(neg["fp"], neg["samples"]),
            "elapsed_ms": elapsed_ms,
            "per_group": {k: dict(v) for k, v in stats.items()},
        }

    baseline = summarize("lexical")
    hybrid = summarize("hybrid")
    gates = {
        "hybrid_improves_paraphrase_recall": (
            (hybrid["paraphrase_recall"] or 0) > (baseline["paraphrase_recall"] or 0)
        ),
        "hybrid_same_topic_fpr_bounded": (hybrid["same_topic_fpr"] or 0) <= 0.15,
    }
    return {
        "split": "paraphrase",
        "samples": len(items),
        "baseline_engine": REVISION,
        "hybrid_engine": f"{REVISION}+{SEMANTIC_REVISION}",
        "baseline_lexical": baseline,
        "hybrid_semantic": hybrid,
        "gates": gates,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("tuning", "held-out", "paraphrase"), default="tuning")
    parser.add_argument("--performance", type=int, choices=(100, 1000, 10000))
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    if args.performance:
        report = perf(args.performance, args.repeats)
    elif args.split == "paraphrase":
        report = evaluate_paraphrase()
    else:
        report = evaluate(args.split)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return int(not all(report.get("gates", {}).values()))


if __name__ == "__main__":
    raise SystemExit(main())
