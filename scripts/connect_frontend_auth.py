"""Apply the reviewed auth adapter changes to the original untracked UI.

Preserve originals locally and emit a patch containing only this session's changes.
Never stages or commits the user's originally untracked frontend source.
"""

import difflib
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT / "tests/.runtime/frontend-baseline"
MANIFEST = json.loads(
    (ROOT / "docs/architecture/baseline-sha256.json").read_text(encoding="utf-8")
)
changes = []


def change(name, transform):
    path = ROOT / name
    original = path.read_text(encoding="utf-8")
    saved = BACKUP / name
    if saved.exists():
        baseline = saved.read_text(encoding="utf-8")
        expected = transform(baseline)
        if original != expected:
            raise RuntimeError(f"Source đã đổi sau patch: {name}; cần merge thủ công")
        changes.append((name, baseline, expected))
        return
    if (
        name in MANIFEST
        and hashlib.sha256(path.read_bytes()).hexdigest() != MANIFEST[name]
    ):
        raise RuntimeError(f"Source không còn khớp baseline: {name}")
    updated = transform(original)
    if updated == original:
        raise RuntimeError(f"Không áp dụng được thay đổi dự kiến: {name}")
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(original, encoding="utf-8")
    path.write_text(updated, encoding="utf-8")
    changes.append((name, original, updated))


def client(text):
    text = re.sub(
        r"/\*\*\n \* Bật/tắt.*?export const USE_MOCK = .*?;",
        "// Runtime luôn dùng API thật; legacy mock không được import từ entry point.\nexport const USE_MOCK = false;",
        text,
        count=1,
        flags=re.DOTALL,
    )
    return text.replace(
        "'Content-Type': 'application/json',",
        "'Content-Type': 'application/json',\n    'X-DATN-CSRF': '1',",
    )


def login(text):
    text = text.replace(", KeyRound", "").replace(
        "import { USE_MOCK } from '../../lib/api-client';\n", ""
    )
    text = re.sub(
        r"const DEMO_ACCOUNTS = \[.*?\];\n\n", "", text, count=1, flags=re.DOTALL
    )
    text = text.replace("    setValue,\n", "")
    text = text.replace("/account/activate?token=demo-invite-2026", "/account/activate")
    text = re.sub(
        r"\n        \{USE_MOCK && \(.*?\n        \)\}",
        "",
        text,
        count=1,
        flags=re.DOTALL,
    )
    return text


def settings(text):
    text = re.sub(
        r"  const \[thesisDeadlineNotif, setThesisDeadlineNotif\] = useState\(.*?\n  \);\n",
        "",
        text,
        count=1,
        flags=re.DOTALL,
    )
    text = text.replace(
        "        thesis_deadline_notifications: thesisDeadlineNotif,\n", ""
    )
    text = text.replace(
        "checked={thesisDeadlineNotif}\n                onChange={(e) => setThesisDeadlineNotif(e.target.checked)}",
        'checked={false}\n                disabled\n                title="Chưa có cấu hình nhắc hạn trong schema; chưa hỗ trợ lưu tùy chọn này"',
    )
    text = text.replace(
        "Chỉ áp dụng cho Đồ án tốt nghiệp (Thực tập chỉ nộp một bộ hồ sơ cuối kỳ)",
        "Chưa hỗ trợ cấu hình nhắc hạn riêng; không lưu tùy chọn này vào hệ thống.",
    )
    # Restore the actual theme if the persistence call fails.
    text = text.replace(
        "toast({ title: 'Không thể lưu cài đặt giao diện'",
        "applyTheme(me?.settings.theme ?? 'SYSTEM');\n      toast({ title: 'Không thể lưu cài đặt giao diện'",
    )
    return text


def activation(text):
    text = text.replace(
        "params.get('token') || 'demo-invite-2026'", "params.get('token') || ''"
    )
    text = text.replace(
        "  const [errorMsg",
        "  const isEmailChange = params.get('mode') === 'change-email';\n  const [errorMsg",
        1,
    )
    text = text.replace(
        "      await authApi.acceptInvitation({ token, new_password: values.new_password });",
        "      if (!token) throw new Error('Thiếu mã xác thực');\n      if (isEmailChange) await authApi.confirmEmailChange(token);\n      else await authApi.acceptInvitation({ token, new_password: values.new_password });",
    )
    text = text.replace(
        "Kích hoạt tài khoản thành công",
        "{isEmailChange ? 'Đã xác minh email mới' : 'Kích hoạt tài khoản thành công'}",
    )
    text = text.replace(
        'Mã lời mời: <span className="font-mono font-semibold">{token}</span>',
        "{token ? 'Liên kết xác thực đã được cung cấp.' : 'Thiếu liên kết xác thực; hãy mở liên kết trong email.'}",
    )
    text = text.replace(
        "            ) : (\n              <form",
        "            ) : isEmailChange ? (\n              <Button disabled={!token} onClick={() => void onSubmit({ new_password: '', confirm_password: '', accept_terms: true })}>Xác minh email mới</Button>\n            ) : (\n              <form",
        1,
    )
    return text


def auth_api(text):
    return text.replace(
        "export const authApi = {",
        "export const authApi = {\n  async confirmEmailChange(token: string) {\n    const res = await apiClient.post<ApiResponse<{ message: string }>>('/auth/confirm-email-change', { token });\n    return res.data.data;\n  },\n",
    )


def security(text):
    text = text.replace(
        "const { logoutAll } = useAuth();", "const { logoutAll } = useAuth();"
    )
    text = text.replace(
        "      reset();\n      void queryClient.invalidateQueries({ queryKey: ['me-sessions'] });",
        "      reset();\n      await logoutAll().catch(() => undefined);\n      navigate('/login', { replace: true });",
    )
    return text


def admin_settings(text):
    text = re.sub(
        r"    toast\(\{\n      title: 'Đã lưu cấu hình tham số hệ thống'.*?\n    \}\);",
        "    toast({ title: 'Chưa có API lưu cấu hình hệ thống', description: 'Tham số triển khai hiện được quản lý qua môi trường máy chủ.', variant: 'error' });",
        text,
        count=1,
        flags=re.DOTALL,
    )
    text = text.replace(
        '<Button type="submit"',
        '<Button type="submit" disabled title="Chưa có API lưu cấu hình hệ thống"',
    )
    return text


change(
    "frontend/src/main.tsx",
    lambda t: t.replace(
        "import { installMockAdapterIfEnabled } from './mocks/install-mock';\n", ""
    ).replace("installMockAdapterIfEnabled();\n\n", ""),
)
change("frontend/src/lib/api-client.ts", client)
change("frontend/src/pages/auth/LoginPage.tsx", login)
change("frontend/src/pages/auth/ActivateAccountPage.tsx", activation)
change(
    "frontend/src/pages/auth/ForgotPasswordPage.tsx",
    lambda t: t.replace(
        "Nếu thông tin hợp lệ, hướng dẫn đã được gửi.",
        "Chưa xử lý được yêu cầu. Vui lòng thử lại sau.",
    ).replace("một lần trong 15 phút", "một lần trong 20 phút"),
)
change("frontend/src/features/auth/api.ts", auth_api)
change("frontend/src/pages/account/SettingsPage.tsx", settings)
change("frontend/src/pages/account/SecurityPage.tsx", security)
change("frontend/src/pages/admin/AdminSettingsPage.tsx", admin_settings)
change(
    "frontend/src/types/models.ts",
    lambda t: t.replace(
        "  thesis_deadline_notifications: boolean;",
        "  /** Legacy demo-only field; not accepted by the real settings API. */\n  thesis_deadline_notifications?: boolean;",
    ),
)
change(
    "frontend/vite.config.ts",
    lambda t: t.replace(
        "    server: {",
        "    server: {\n      proxy: {\n        '/api/v1': { target: process.env.API_PROXY_TARGET || 'http://localhost:8000', changeOrigin: false },\n      },",
    ),
)
change(
    ".gitignore",
    lambda t: t.rstrip() + "\n.env.*\n!.env.example\n!.env.docker.example\n",
)

patch = ROOT / "docs/changes/phase2-frontend.patch"
patch.parent.mkdir(parents=True, exist_ok=True)
with patch.open("w", encoding="utf-8", newline="\n") as output:
    for name, original, updated in changes:
        output.write(f"diff --git a/{name} b/{name}\n")
        output.writelines(
            difflib.unified_diff(
                original.splitlines(keepends=True),
                updated.splitlines(keepends=True),
                fromfile=f"a/{name}",
                tofile=f"b/{name}",
            )
        )
print(
    f"Applied {len(changes)} changes; original user sources remain untracked, patch saved"
)
