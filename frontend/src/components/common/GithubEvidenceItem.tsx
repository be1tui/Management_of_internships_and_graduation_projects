import React from 'react';
import { ExternalLink, GitBranch } from 'lucide-react';

export function toSafeExternalUrl(raw?: string | null): string | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (/^https?:\/\//i.test(trimmed)) {
    return trimmed;
  }
  return null;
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
  const safeCommitUrl =
    safeRepoUrl && commitSha?.trim()
      ? `${safeRepoUrl.replace(/\/+$/, '')}/commit/${encodeURIComponent(commitSha.trim())}`
      : null;

  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg bg-slate-50 dark:bg-slate-950/60 px-2.5 py-1.5 text-xs">
      <GitBranch className="h-3.5 w-3.5 text-indigo-500 shrink-0" />
      {safeRepoUrl ? (
        <a
          href={safeRepoUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-mono text-indigo-600 hover:underline dark:text-indigo-400 break-all"
        >
          <span>{safeRepoUrl}</span>
          <ExternalLink className="h-3 w-3 shrink-0" />
        </a>
      ) : (
        <span className="truncate font-mono text-slate-600 dark:text-slate-300">
          {githubUrl || 'GitHub'}
        </span>
      )}
      {branch && <span className="text-slate-400">({branch})</span>}
      {commitSha &&
        (safeCommitUrl ? (
          <a
            href={safeCommitUrl}
            target="_blank"
            rel="noopener noreferrer"
            className="font-mono text-indigo-600 hover:underline dark:text-indigo-400"
          >
            @{commitSha}
          </a>
        ) : (
          <span className="font-mono text-slate-400">@{commitSha}</span>
        ))}
      {safePrUrl && (
        <a
          href={safePrUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-indigo-600 hover:underline dark:text-indigo-400"
        >
          <span>PR</span>
          <ExternalLink className="h-3 w-3 shrink-0" />
        </a>
      )}
    </div>
  );
}
