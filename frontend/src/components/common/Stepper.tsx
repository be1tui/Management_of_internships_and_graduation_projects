import React from 'react';
import { Check, CircleAlert } from 'lucide-react';

export interface StepItem {
  key: string;
  label: string;
  description?: string;
  state: 'done' | 'current' | 'upcoming' | 'error';
}

export function Stepper({ steps }: { steps: StepItem[] }) {
  return (
    <ol className="flex flex-col sm:flex-row sm:items-start gap-3 sm:gap-2">
      {steps.map((step, index) => {
        const isLast = index === steps.length - 1;
        const circleClasses =
          step.state === 'done'
            ? 'bg-emerald-600 text-white border-emerald-600 dark:bg-emerald-500 dark:border-emerald-500'
            : step.state === 'current'
              ? 'bg-indigo-600 text-white border-indigo-600 ring-4 ring-indigo-500/15'
              : step.state === 'error'
                ? 'bg-rose-600 text-white border-rose-600'
                : 'bg-white dark:bg-slate-900 text-slate-400 border-slate-300 dark:border-slate-700';

        const textClasses =
          step.state === 'current'
            ? 'text-slate-900 dark:text-slate-100 font-semibold'
            : step.state === 'done'
              ? 'text-slate-700 dark:text-slate-300 font-medium'
              : step.state === 'error'
                ? 'text-rose-700 dark:text-rose-300 font-medium'
                : 'text-slate-400 dark:text-slate-500';

        return (
          <li key={step.key} className="flex-1 flex sm:flex-col items-start gap-2.5 sm:gap-1.5 relative">
            <div className="flex items-center w-auto sm:w-full gap-2">
              <span
                className={`inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-full border text-xs font-semibold tabular-nums ${circleClasses}`}
              >
                {step.state === 'done' ? (
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                ) : step.state === 'error' ? (
                  <CircleAlert className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  index + 1
                )}
              </span>
              {!isLast && (
                <div
                  className={`hidden sm:block h-px flex-1 ${
                    step.state === 'done'
                      ? 'bg-emerald-500/70'
                      : 'bg-slate-200 dark:bg-slate-800'
                  }`}
                />
              )}
            </div>
            <div className="min-w-0 pr-2">
              <p className={`text-xs leading-4 ${textClasses}`}>{step.label}</p>
              {step.description && (
                <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400 leading-4">
                  {step.description}
                </p>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
