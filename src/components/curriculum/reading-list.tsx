import Link from "next/link";
import { BookOpen, RotateCcw } from "lucide-react";

import type { PathStep } from "@/lib/auth";
import { TONE, moduleTone } from "@/lib/tone";
import { cn } from "@/lib/utils";

/**
 * The lessons to read alongside the current quest.
 *
 * The quest names a module; this names the pages. Each one was retrieved by
 * the server from the course against something in the learner's record — a
 * lab that has not passed, a skill that lags — and the row says which, so the
 * list reads as advice with its reasons rather than as a list of links.
 */
export function ReadingList({
  steps,
  className,
}: {
  steps: PathStep[];
  className?: string;
}) {
  return (
    <section className={cn("panel rounded-2xl px-5 py-4", className)}>
      <p className="eyebrow flex items-center gap-2 text-photon">
        <BookOpen className="size-3.5" aria-hidden />
        Read alongside
      </p>
      <p className="mt-1.5 text-[12.5px] text-frost">
        Picked from the course for what your record shows, not the order of the
        syllabus.
      </p>
      <ol className="mt-3 space-y-2">
        {steps.map((step) => {
          const tone = TONE[moduleTone(step.module_slug)];
          return (
            <li key={`${step.module_slug}-${step.lesson_index}`}>
              <Link
                href={step.url}
                className={cn(
                  "group flex items-start gap-3.5 rounded-xl border border-edge bg-strata/60 px-4 py-3 transition-colors",
                  "hover:border-edge-hi focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-photon",
                )}
              >
                <span
                  className={cn(
                    "mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg text-[12px] font-semibold tabular-nums",
                    tone.soft,
                    tone.text,
                  )}
                >
                  {step.lesson_index + 1}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                    <span className="text-[14.5px] font-semibold text-paper group-hover:underline">
                      {step.title}
                    </span>
                    <span className={cn("text-[12px]", tone.text)}>
                      {step.module_title} · lesson {step.lesson_index + 1}
                    </span>
                  </span>
                  <span className="mt-1 block text-[12.5px] leading-relaxed text-frost first-letter:uppercase">
                    {step.reason}
                  </span>
                </span>
                <span
                  className={cn(
                    "pill shrink-0 text-[11.5px]",
                    step.completed ? "text-frost" : "text-photon",
                  )}
                >
                  {step.completed ? (
                    <>
                      <RotateCcw className="size-3" aria-hidden />
                      re-read
                    </>
                  ) : (
                    "new"
                  )}
                </span>
              </Link>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
