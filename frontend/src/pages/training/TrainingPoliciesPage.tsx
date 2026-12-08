import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Plus } from 'lucide-react';
import { gradesApi } from '../../features/grades/api';
import { useToast } from '../../hooks/use-toast';
import { PageHeader } from '../../components/common/PageHeader';
import { StatusBadge } from '../../components/common/StatusBadge';
import { Button } from '../../components/ui/button';
import { Card, CardContent, CardHeader } from '../../components/ui/card';
import { FormField, Input, Select } from '../../components/ui/input';

import { extractApiErrorMessage } from '../../lib/api-client';

export function TrainingPoliciesPage() {
  const { toast } = useToast();
  const queryClient = useQueryClient();
  const [offeringId, setOfferingId] = useState('');
  const [formulaMode, setFormulaMode] = useState<'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE'>('FOUR_COMPONENT');
  const [weightTt, setWeightTt] = useState('0.3');
  const [weightAdvisor, setWeightAdvisor] = useState('0.2');
  const [weightReviewer, setWeightReviewer] = useState('0.1');
  const [weightCouncil, setWeightCouncil] = useState('0.4');
  const [weightDatn, setWeightDatn] = useState('0.6');
  const [advisorWeight, setAdvisorWeight] = useState('0.4');
  const [councilWeight, setCouncilWeight] = useState('0.6');
  const [minPassTt, setMinPassTt] = useState('5.0');
  const [minPassDatn, setMinPassDatn] = useState('5.0');
  const [minPassCouncil, setMinPassCouncil] = useState('5.0');
  const [minPassFinal, setMinPassFinal] = useState('5.0');
  const [requiredPanelMembers, setRequiredPanelMembers] = useState('5');
  const [appealWindowDays, setAppealWindowDays] = useState('7');

  const { data } = useQuery({
    queryKey: ['academic-offerings'],
    queryFn: () => gradesApi.getAcademicOfferings(),
  });

  const policies = data?.policies ?? [];

  const createMutation = useMutation({
    mutationFn: () => {
      const commonPolicyJson = {
        min_pass_tt: Number(minPassTt),
        min_pass_datn: Number(minPassDatn),
        min_pass_council: Number(minPassCouncil),
        min_pass_final: Number(minPassFinal),
        round_mode: 'ROUND_HALF_UP' as const,
        digits: 1,
        required_panel_members: Math.max(3, Number(requiredPanelMembers) || 5),
        max_redefenses_in_offering: 1,
        max_weekly_revisions: 3,
        revision_days: 7,
        appeal_window_days: Math.max(1, Number(appealWindowDays) || 7),
        formula_mode: formulaMode,
      };
      if (formulaMode === 'FOUR_COMPONENT') {
        const wTt = Number(weightTt);
        const wAdv = Number(weightAdvisor);
        const wRev = Number(weightReviewer);
        const wCou = Number(weightCouncil);
        const wDatn = Number((wAdv + wRev + wCou).toFixed(4));
        return gradesApi.createPolicy({
          offering_id: offeringId,
          activate: true,
          weight_tt: wTt,
          weight_datn: wDatn,
          weight_advisor: wAdv,
          weight_reviewer: wRev,
          weight_council: wCou,
          advisor_weight: wDatn > 0 ? Number((wAdv / wDatn).toFixed(4)) : 0,
          council_weight: wDatn > 0 ? Number(((wRev + wCou) / wDatn).toFixed(4)) : 1,
          policy_json: commonPolicyJson,
        });
      }
      return gradesApi.createPolicy({
        offering_id: offeringId,
        activate: true,
        weight_tt: Number(weightTt),
        weight_datn: Number(weightDatn),
        advisor_weight: Number(advisorWeight),
        council_weight: Number(councilWeight),
        policy_json: commonPolicyJson,
      });
    },
    onSuccess: () => {
      toast({ title: 'Đã tạo phiên bản chính sách điểm mới', variant: 'success' });
      void queryClient.invalidateQueries({ queryKey: ['academic-offerings'] });
    },
    onError: (err) => toast({ title: extractApiErrorMessage(err), variant: 'error' }),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Chính sách tính điểm & Quy định bảo vệ (Versioned)"
        description="Mỗi bảng điểm lưu snapshot chính sách tại thời điểm tính. Thay đổi chính sách tạo phiên bản mới, không tự động sửa điểm đã khóa."
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-amber-200 dark:border-amber-900 bg-amber-50/70 dark:bg-amber-950/30 p-4 text-xs text-amber-900 dark:text-amber-200">
        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
        <span>
          Lưu ý: Mô hình chuẩn ĐH Vinh dùng 4 thành phần <strong>30% Thực tập (A1.1) + 20% GVHD (A1.2) + 10% GVPB (A2.1) + 40% Hội đồng (A2.2) = 1.0 (100%)</strong> (hoặc chế độ Legacy 2 giai đoạn TT + ĐATN). Làm tròn chuẩn học vụ <strong>ROUND_HALF_UP</strong> 1 chữ số thập phân ở bước hiển thị cuối cùng.
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Danh sách phiên bản chính sách ({policies.length})</h2>
          </CardHeader>
          <CardContent className="space-y-3">
            {policies.map((p) => (
              <div
                key={p.id}
                className="rounded-lg border border-slate-200 dark:border-slate-800 p-3.5 text-xs space-y-1.5"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-sm">Phiên bản v{p.version}</span>
                  <StatusBadge status={p.status} />
                </div>
                {p.policy_json.formula_mode === 'FOUR_COMPONENT' ||
                p.weight_reviewer !== undefined ||
                p.weight_advisor !== undefined ? (
                  <>
                    <p className="tabular-nums">
                      Chuẩn ĐH Vinh (4 thành phần): <strong>{Math.round(p.weight_tt * 100)}% TT</strong> +{' '}
                      <strong>{Math.round((p.weight_advisor ?? 0.2) * 100)}% GVHD</strong> +{' '}
                      <strong>{Math.round((p.weight_reviewer ?? 0.1) * 100)}% GVPB</strong> +{' '}
                      <strong>{Math.round((p.weight_council ?? 0.4) * 100)}% Hội đồng</strong>
                    </p>
                    <p className="text-slate-500 tabular-nums">
                      A1 = 60% TT + 40% GVHD · A2 = 20% GVPB + 80% HĐ · HP = 50% A1 + 50% A2
                    </p>
                  </>
                ) : (
                  <>
                    <p className="tabular-nums">
                      Tổng kết (Legacy): <strong>{Math.round(p.weight_tt * 100)}% TT</strong> ({p.credits_tt} TC) +{' '}
                      <strong>{Math.round(p.weight_datn * 100)}% ĐATN</strong> ({p.credits_datn} TC)
                    </p>
                    <p className="tabular-nums">
                      ĐATN: <strong>{Math.round(p.advisor_weight * 100)}% GVHD</strong> +{' '}
                      <strong>{Math.round(p.council_weight * 100)}% Hội đồng</strong>
                    </p>
                  </>
                )}
                <p className="text-slate-500 tabular-nums">
                  Ngưỡng đạt: TT ≥ {p.policy_json.min_pass_tt.toFixed(1)} · ĐATN ≥{' '}
                  {p.policy_json.min_pass_datn.toFixed(1)} · HĐ ≥{' '}
                  {p.policy_json.min_pass_council.toFixed(1)} · HP ≥{' '}
                  {p.policy_json.min_pass_final.toFixed(1)} · Hội đồng tối thiểu:{' '}
                  {p.policy_json.required_panel_members} TV · Phúc khảo:{' '}
                  {p.policy_json.appeal_window_days ?? 'Chưa mở'} ngày
                </p>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h2 className="text-sm font-semibold">Tạo phiên bản chính sách mới</h2>
          </CardHeader>
          <CardContent className="space-y-4">
            <FormField label="Đợt học phần" required><Select value={offeringId} onChange={(e) => setOfferingId(e.target.value)}><option value="">Chọn đợt học phần</option>{data?.offerings.filter(o => !['CLOSED', 'ARCHIVED'].includes(o.status)).map(o => <option key={o.id} value={o.id}>{o.name}</option>)}</Select></FormField>
            <FormField label="Chế độ công thức tính điểm">
              <Select
                value={formulaMode}
                onChange={(e) => {
                  const next = e.target.value as 'FOUR_COMPONENT' | 'LEGACY_TWO_STAGE';
                  setFormulaMode(next);
                  if (next === 'FOUR_COMPONENT') {
                    setWeightTt('0.3');
                    setWeightAdvisor('0.2');
                    setWeightReviewer('0.1');
                    setWeightCouncil('0.4');
                  } else {
                    setWeightTt('0.4');
                    setWeightDatn('0.6');
                    setAdvisorWeight('0.4');
                    setCouncilWeight('0.6');
                  }
                }}
              >
                <option value="FOUR_COMPONENT">Chuẩn ĐH Vinh — 4 thành phần (30% TT / 20% GVHD / 10% GVPB / 40% HĐ)</option>
                <option value="LEGACY_TWO_STAGE">Legacy — 2 giai đoạn (TT + ĐATN = GVHD + HĐ)</option>
              </Select>
            </FormField>
            {formulaMode === 'FOUR_COMPONENT' ? (
              <div className="grid grid-cols-2 gap-3">
                <FormField label="A1.1 — Thực tập (0–1)">
                  <Input type="number" step="0.05" value={weightTt} onChange={(e) => setWeightTt(e.target.value)} />
                </FormField>
                <FormField label="A1.2 — GVHD (0–1)">
                  <Input type="number" step="0.05" value={weightAdvisor} onChange={(e) => setWeightAdvisor(e.target.value)} />
                </FormField>
                <FormField label="A2.1 — GVPB (0–1)">
                  <Input type="number" step="0.05" value={weightReviewer} onChange={(e) => setWeightReviewer(e.target.value)} />
                </FormField>
                <FormField label="A2.2 — Hội đồng (0–1)">
                  <Input type="number" step="0.05" value={weightCouncil} onChange={(e) => setWeightCouncil(e.target.value)} />
                </FormField>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <FormField label="Trọng số Thực tập (0–1)">
                  <Input type="number" step="0.05" value={weightTt} onChange={(e) => setWeightTt(e.target.value)} />
                </FormField>
                <FormField label="Trọng số ĐATN (0–1)">
                  <Input type="number" step="0.05" value={weightDatn} onChange={(e) => setWeightDatn(e.target.value)} />
                </FormField>
                <FormField label="Trọng số GVHD (0–1)">
                  <Input
                    type="number"
                    step="0.05"
                    value={advisorWeight}
                    onChange={(e) => setAdvisorWeight(e.target.value)}
                  />
                </FormField>
                <FormField label="Trọng số Hội đồng (0–1)">
                  <Input
                    type="number"
                    step="0.05"
                    value={councilWeight}
                    onChange={(e) => setCouncilWeight(e.target.value)}
                  />
                </FormField>
              </div>
            )}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <FormField label="Ngưỡng đạt TT">
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={10}
                  value={minPassTt}
                  onChange={(e) => setMinPassTt(e.target.value)}
                />
              </FormField>
              <FormField label="Ngưỡng đạt ĐATN">
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={10}
                  value={minPassDatn}
                  onChange={(e) => setMinPassDatn(e.target.value)}
                />
              </FormField>
              <FormField label="Ngưỡng đạt HĐ">
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={10}
                  value={minPassCouncil}
                  onChange={(e) => setMinPassCouncil(e.target.value)}
                />
              </FormField>
              <FormField label="Ngưỡng đạt HP">
                <Input
                  type="number"
                  step="0.5"
                  min={0}
                  max={10}
                  value={minPassFinal}
                  onChange={(e) => setMinPassFinal(e.target.value)}
                />
              </FormField>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Số TV Hội đồng tối thiểu (≥ 3)">
                <Input
                  type="number"
                  min={3}
                  max={20}
                  value={requiredPanelMembers}
                  onChange={(e) => setRequiredPanelMembers(e.target.value)}
                />
              </FormField>
              <FormField label="Thời hạn phúc khảo (ngày)">
                <Input
                  type="number"
                  min={1}
                  max={365}
                  value={appealWindowDays}
                  onChange={(e) => setAppealWindowDays(e.target.value)}
                />
              </FormField>
            </div>
            <Button
              disabled={!offeringId}
              loading={createMutation.isPending}
              onClick={() => createMutation.mutate()}
            >
              <Plus className="h-4 w-4" />
              Ban hành phiên bản mới
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
