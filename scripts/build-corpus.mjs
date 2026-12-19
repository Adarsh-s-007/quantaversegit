/**
 * Export the course into the API's retrieval corpus.
 *
 * The lessons, checkpoints, labs and algorithm walkthroughs are written once,
 * in TypeScript, for the site. The tutor and the learning path retrieve from
 * the same text on the server, so this script copies it into
 * backend/app/data/course_corpus.json — one passage per lesson, checkpoint,
 * lab and algorithm stage — rather than keeping a second copy by hand that
 * would drift from what learners actually read.
 *
 *   npm run corpus         rewrite the corpus from src/lib
 *   npm run corpus:check   fail if the committed corpus is out of date
 *
 * Node runs the .ts files directly (type stripping); the only help it needs is
 * resolving the site's "@/" import alias and extensionless imports.
 */
import { registerHooks } from "node:module";
import { existsSync, mkdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "src");
const out = join(root, "backend", "app", "data", "course_corpus.json");

function asFile(target) {
  for (const candidate of [target, `${target}.ts`, join(target, "index.ts")]) {
    if (existsSync(candidate) && statSync(candidate).isFile()) return candidate;
  }
  return null;
}

registerHooks({
  resolve(specifier, context, next) {
    let target = null;
    if (specifier.startsWith("@/")) target = join(src, specifier.slice(2));
    else if (
      (specifier.startsWith("./") || specifier.startsWith("../")) &&
      context.parentURL?.startsWith("file:")
    ) {
      target = resolve(dirname(fileURLToPath(context.parentURL)), specifier);
    }
    const file = target && asFile(target);
    if (file) {
      return {
        url: pathToFileURL(file).href,
        format: file.endsWith(".ts") ? "module-typescript" : undefined,
        shortCircuit: true,
      };
    }
    return next(specifier, context);
  },
});

const { LESSONS } = await import("@/lib/lessons");
const { LESSON_QUIZZES } = await import("@/lib/quizzes");
const { CHALLENGES } = await import("@/lib/challenges");
const { ALGORITHMS } = await import("@/lib/algorithms");

/** One paragraph per line, whitespace inside each one collapsed. */
const paragraphs = (...parts) =>
  parts
    .flat()
    .filter((part) => typeof part === "string" && part.trim())
    .map((part) => part.replace(/\s+/g, " ").trim())
    .join("\n");

const passages = [];

for (const [module, lessons] of Object.entries(LESSONS)) {
  lessons.forEach((lesson, index) => {
    const anchor = `/curriculum/${module}#lesson-${index + 1}`;
    passages.push({
      id: `${module}/lesson-${index + 1}`,
      kind: "lesson",
      module,
      lesson: index,
      title: lesson.title,
      summary: lesson.summary,
      text: paragraphs(
        lesson.body,
        lesson.notation ? lesson.notation.lines.filter(Boolean).join("   ") : null,
        lesson.notation?.caption,
        lesson.code,
        lesson.practice ? `Try it in the sandbox: ${lesson.practice}` : null,
      ),
      url: anchor,
    });

    const quiz = LESSON_QUIZZES[module]?.[index] ?? [];
    if (quiz.length) {
      passages.push({
        id: `${module}/lesson-${index + 1}/checkpoint`,
        kind: "checkpoint",
        module,
        lesson: index,
        title: `Checkpoint: ${lesson.title}`,
        summary: `The questions that close "${lesson.title}", with their answers.`,
        text: paragraphs(
          quiz.map(
            (question) =>
              `Q: ${question.prompt} A: ${question.options[question.answer]}. ${question.because}`,
          ),
        ),
        url: anchor,
      });
    }
  });
}

for (const lab of CHALLENGES) {
  if (lab.setBy) continue; // a professor's lab lives in their database, not the course
  passages.push({
    id: `${lab.slug}/lab`,
    kind: "lab",
    module: lab.slug,
    lesson: null,
    title: `Lab: ${lab.title}`,
    summary: lab.goal,
    text: paragraphs(
      lab.goal,
      lab.why,
      lab.mode === "state"
        ? "Marked on the state the circuit reaches from |0…0⟩: any route to that state passes."
        : "Marked on the whole operation, input by input: landing on the answer from |0…0⟩ alone does not pass.",
    ),
    url: `/sandbox/${lab.slug}`,
  });
}

for (const algorithm of ALGORITHMS) {
  const url = `/algorithms/${algorithm.slug}`;
  passages.push({
    id: `${algorithm.slug}/overview`,
    kind: "algorithm",
    algorithm: algorithm.slug,
    heading: algorithm.name,
    title: `${algorithm.name}: the problem`,
    summary: algorithm.tagline,
    text: paragraphs(
      algorithm.premise,
      `Classical cost: ${algorithm.classical}. This circuit: ${algorithm.quantum}.`,
      algorithm.outcome,
    ),
    url,
  });

  let step = 0;
  algorithm.stages.forEach((stage, index) => {
    const steps = algorithm.steps.slice(step, step + stage.steps);
    step += stage.steps;
    passages.push({
      id: `${algorithm.slug}/stage-${index + 1}`,
      kind: "algorithm",
      algorithm: algorithm.slug,
      heading: algorithm.name,
      title: `${algorithm.name}: ${stage.title}`,
      summary: stage.summary,
      text: paragraphs(
        stage.watch,
        steps.map((item) => item.say),
      ),
      url,
    });
  });
}

const document = {
  note: "Generated by `npm run corpus` from src/lib. Do not edit by hand.",
  passages,
};
const json = `${JSON.stringify(document, null, 1)}\n`;

if (process.argv.includes("--check")) {
  const current = existsSync(out) ? readFileSync(out, "utf8").replace(/\r\n/g, "\n") : "";
  if (current !== json) {
    console.error("backend/app/data/course_corpus.json is out of date — run `npm run corpus`.");
    process.exit(1);
  }
  console.log(`corpus up to date: ${passages.length} passages`);
} else {
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, json);
  const counts = passages.reduce((all, p) => ({ ...all, [p.kind]: (all[p.kind] ?? 0) + 1 }), {});
  console.log(`wrote ${passages.length} passages`, counts);
}
