import React from 'react';
import { ExternalLink, GitBranch, GitCommitHorizontal, GitPullRequest } from 'lucide-react';

export function toSafeExternalUrl(raw?: string | null): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (/^https?:\/\//i.test(trimmed)) {
    return trimmed;
  }
  return null;
}

function formatRepoLabel(url: string): string {
  try {
    const parsed = new URL(url);
    const parts = parsed.pathname.replace(/^\/+|\/+$/g, '').split('/');
    if (parts.length >= 2) {
      return `${parts[0]}/${parts[1]}`;
    }
    return parsed.hostname;
  } catch {
    return 'GitHub';
  }
}

export function GithubEvidenceItem({
  githubUrl,
  branch,
  commitSha,
  pullRequestUrl,
}: {
  githubUrl?: string | null;
  branch?: string | null;
  commitSha?: string | null;
  pullRequestUrl?: string | null;
}) {
  const safeRepoUrl = toSafeExternalUrl(githubUrl);
  const safePrUrl = toSafeExternalUrl(pullRequestUrl);
  const shortSha = commitSha?.trim() ? commitSha.trim().slice(0, 7) : null;
  const safeCommitUrl =
    safeRepoUrl && commitSha?.trim()
      ? `${safeRepoUrl.replace(/\/+$/, '')}/commit/${encodeURIComponent(commitSha.trim())}`
      : null;

  return (
    <div className="flex flex-wrap items-center gap-2 min-w-0 max-w-full overflow-hidden rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60 px-3 py-2 text-xs">
      {safeRepoUrl ? (
        <a
          href={safeRepoUrl}
          target="_blank"
          rel="noopener noreferrer"
          title={safeRepoUrl}
          className="inline-flex max-w-full min-w-0 items-center gap-1.5 rounded-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 px-2.5 py-1 font-medium text-indigo-600 hover:border-indigo-400 hover:bg-indigo-50/60 dark:text-indigo-400 dark:hover:bg-indigo-950/40 transition-colors"
        >
          <GitBranch className="h-3.5 w-3.5 shrink-0" />
          <span className="truncate">{formatRepoLabel(safeRepoUrl)}</span>
          <ExternalLink className="h-3 w-3 shrink-0 opacity-75" />
        </a>
      ) : (
        <span className="inline-flex items-center gap-1.5 font-medium text-slate-600 dark:text-slate-300">
          <GitBranch className="h-3.5 w-3.5 text-slate-400 shrink-0" />
          GitHub
        </span>
      )}

      {branch && (
        <span className="rounded-md bg-slate-200/70 dark:bg-slate-800 px-2 py-0.5 font-mono text-[11px] text-slate-600 dark:text-slate-300">
          {branch}
        </span>
      )}

      {shortSha &&
        (safeCommitUrl ? (
          <a
            href={safeCommitUrl}
            target="_blank"
            rel="noopener noreferrer"
            title={`Xem commit ${commitSha}`}
            className="inline-flex items-center gap-1 rounded-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 px-2 py-1 font-mono text-[11px] text-slate-700 hover:border-indigo-400 hover:text-indigo-600 dark:text-slate-200 dark:hover:text-indigo-400 transition-colors"
          >
            <GitCommitHorizontal className="h-3.5 w-3.5 shrink-0" />
            <span>{shortSha}</span>
            <ExternalLink className="h-2.5 w-2.5 shrink-0 opacity-70" />
          </a>
        ) : (
          <span className="inline-flex items-center gap-1 font-mono text-[11px] text-slate-500">
            <GitCommitHorizontal className="h-3.5 w-3.5 shrink-0" />
            {shortSha}
          </span>
        ))}

      {safePrUrl && (
        <a
          href={safePrUrl}
          target="_blank"
          rel="noopener noreferrer"
          title={safePrUrl}
          className="inline-flex items-center gap-1 rounded-md bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 px-2.5 py-1 font-medium text-emerald-700 hover:border-emerald-400 hover:bg-emerald-50/60 dark:text-emerald-400 dark:hover:bg-emerald-950/40 transition-colors"
        >
          <GitPullRequest className="h-3.5 w-3.5 shrink-0" />
          <span>Pull Request</span>
          <ExternalLink className="h-3 w-3 shrink-0 opacity-75" />
        </a>
      )}
    </div>
  );
}
