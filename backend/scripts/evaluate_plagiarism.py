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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("tuning", "held-out"), default="tuning")
    parser.add_argument("--performance", type=int, choices=(100, 1000, 10000))
    parser.add_argument("--repeats", type=int, default=20)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    report = perf(args.performance, args.repeats) if args.performance else evaluate(args.split)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2))
    return int(not all(report.get("gates", {}).values()))


if __name__ == "__main__":
    raise SystemExit(main())
