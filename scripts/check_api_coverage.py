"""Compare current TS requests to exported OpenAPI; existence is NOT acceptance."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
api = json.loads((ROOT / "docs/api/openapi.json").read_text(encoding="utf-8"))


def normalize(path):
    path = re.sub(r"\$\{[^}]+\}", "{}", path)
    return re.sub(r"\{[^}]*\}", "{}", path)


declared = {
    (method.upper(), normalize(path.removeprefix("/api/v1")))
    for path, methods in api["paths"].items()
    for method in methods
    if method in {"get", "post", "put", "patch", "delete"}
}
out = [
    "# Coverage contract hiện tại",
    "",
    "DECLARED chỉ là tồn tại method/path trong OpenAPI; không khẳng định DTO, permission hay workflow đã nghiệm thu. TODO là request FE chưa có backend, hiện lỗi thật và không fallback mock. Baseline ban đầu 89 calls; bảng này phản ánh source sau kết nối.",
    "",
    "| Module/function | Method/path FE | Backend |",
    "|---|---|---|",
]
total = matched = 0
for path in sorted((ROOT / "frontend/src/features").glob("*/api.ts")):
    text = path.read_text(encoding="utf-8")
    for chunk in re.split(r"\n  async ", text)[1:]:
        name = chunk.split("(", 1)[0]
        method = re.search(r"apiClient\.(get|post|patch|put|delete)", chunk)
        route = re.search(r"['`\"](/[^'`\"]+)['`\"]", chunk)
        if not method and name == "bytes" and path.parent.name == "files":
            # This helper fetches the signed content URL returned by ticket(),
            # rather than declaring another literal apiClient route.
            continue
        if not method or not route:
            raise RuntimeError(f"Cannot inventory {path}:{name}")
        exists = (method[1].upper(), normalize(route[1])) in declared
        total += 1
        matched += int(exists)
        out.append(
            f"| {path.parent.name}.{name} | {method[1].upper()} `{route[1]}` | {'DECLARED — xem test-results để biết phạm vi đã kiểm thử' if exists else 'TODO — chưa có API'} |"
        )
out += [
    "",
    f"Tổng: {matched}/{total} request frontend có method/path khai báo; {total - matched} còn thiếu. Không phải tỷ lệ nghiệm thu V1.",
    "",
    "## API backend bổ sung",
    "",
    "Xem openapi.json cho API danh mục/hồ sơ/eligibility/import và file metadata/list/content. Phase3A file/CV; Phase3B external request/placement; Phase3C placement page và hồ sơ TT EXTERNAL cuối kỳ/file_id/history/review với ACL FACULTY đúng entity đã có test API/Edge. Scope enterprise của placements vẫn bị từ chối tới khi có quyền DN thật; DECLARED không khẳng định tất cả scope hoạt động. Xác minh phiếu/điểm TT, tuyển dụng/quota, ĐATN, hội đồng/điểm và dashboard còn thiếu. Không dùng DECLARED làm nghiệm thu.",
]
(ROOT / "docs/api/coverage.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"Current FE methods declared: {matched}/{total}; missing: {total - matched}")
