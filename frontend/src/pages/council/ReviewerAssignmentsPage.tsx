import React from 'react';
import { PageHeader } from '../../components/common/PageHeader';
import { EmptyState } from '../../components/common/EmptyState';

export function ReviewerAssignmentsPage() {
  return (
    <div className="space-y-6">
      <PageHeader
        title="Hồ sơ Phản biện"
        description="Chức năng Giảng viên phản biện đang được tạm ngưng để thiết kế lại quy trình."
      />
      <EmptyState title="Chức năng Giảng viên phản biện hiện đang tạm ngưng" />
    </div>
  );
}
