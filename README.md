# QuantaVerse

**An AI-powered, interactive web platform for learning, designing, simulating and visualizing quantum algorithms.**
Theory, circuits, code, simulation, visualization, grading and a retrieval-grounded AI tutor, all in one browser tab.

![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Qiskit](https://img.shields.io/badge/Qiskit-Aer-6929C4?logo=qiskit&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)

| Smart India Hackathon 2026 | |
| --- | --- |
| Problem Statement ID | **SIH26140** |
| Title | AI-Based Interactive Quantum Algorithm Learning Platform |
| Theme | Smart Education |
| Category | Software |
| Team | **Bloch 'n roll_A0** (Team ID 177014) |

**Live prototype:** https://quantaverse-nu.vercel.app/
**Demo video:** https://www.youtube.com/watch?v=-_SifbaUqAA
**API reference:** [`backend/README.md`](backend/README.md)

---

## Contents

- [The problem](#the-problem)
- [At a glance](#at-a-glance)
- [What QuantaVerse does](#what-quantaverse-does)
- [Architecture](#architecture)
- [How the AI tutor works: retrieval-augmented generation](#how-the-ai-tutor-works-retrieval-augmented-generation)
- [The personalized learning path](#the-personalized-learning-path)
- [Quantum-native autograding](#quantum-native-autograding)
- [Tech stack](#tech-stack)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API overview](#api-overview)
- [Project layout](#project-layout)
- [Security](#security)
- [Deployment](#deployment)
- [Status](#status)
- [Research grounding](#research-grounding)
- [License](#license)

---

## The problem

Quantum computing is hard to learn. Qubits, superposition, entanglement and measurement are abstract. Most resources are static and theory-heavy, with little hands-on practice. Access to real quantum hardware is limited. Learners also have to piece together separate tools: a textbook, a circuit composer, an SDK, a simulator and a forum.

## At a glance

| | |
| --- | --- |
| **Curriculum** | 8 modules, from the qubit to Shor's algorithm · 53 lessons · 53 checkpoint quizzes · 6 graded circuit labs · 8 typeset theory PDFs |
| **Algorithms** | 5 step-by-step walkthroughs: Bernstein–Vazirani, Deutsch–Jozsa, Grover's search, superdense coding, quantum teleportation |
| **Simulation** | In-browser statevector simulator, plus Qiskit Aer, Cirq and PennyLane behind one canonical circuit IR (26 gates, up to 12 qubits, 512 operations) |
| **AI tutor** | GPT-OSS-120B via Groq, grounded in 142 retrievable course passages and the learner's own record, with numbered citations |
| **Assessment** | Graded on physics: state fidelity and unitary equivalence up to global phase |
| **Roles** | Students, professors (classes, own modules, notes) and a research hub that connects them |

## What QuantaVerse does

One platform that takes students, professors, researchers and working professionals from their first qubit to Shor's algorithm.

**Interactive circuit synthesis.** Learners build a circuit on a drag-and-drop canvas and edit its Qiskit code in an integrated Monaco editor. The two views stay in sync in both directions: change either one and the other follows.

**Real-time simulation and visualization.** A statevector simulator runs directly in the browser, so feedback is instant even when the API is offline. The platform shows statevectors, measurement probabilities and shot histograms, with 3D visuals built on Three.js. A step-through transport replays any circuit one time step at a time.

**Interactive algorithms.** Standard quantum algorithms are shown step by step at the gate level, so learners can watch the state evolve through superposition, interference and measurement.

**Multi-engine quantum execution.** Every circuit is stored in one canonical circuit IR, which framework adapters translate for **Qiskit Aer**, **Cirq** and **PennyLane**. All three return byte-identical statevectors, and qubit ordering is verified with an asymmetric test circuit. A **qBraid** adapter shares the same interface and is currently a stub (see [Status](#status)).

**Retrieval-grounded AI tutor and debugger.** Every answer is grounded twice: in the learner's actual circuit, and in the course itself.
- **The circuit.** The API rebuilds the circuit and computes its statevector, outcome probabilities and **per-qubit purity** before the model sees anything. A purity below 1 means that qubit is **entangled** with the rest of the register.
- **The course.** A retrieval engine finds the lessons, checkpoints, labs and walkthroughs that answer the question. The model must build its answer on them and cite them by number, and the cited lessons appear under the answer as links (see [How the AI tutor works](#how-the-ai-tutor-works-retrieval-augmented-generation)).
- **The learner.** For a signed-in learner, the tutor also reads their own record, so "what should I practise next?" gets a plan built from what they have actually done.

Answers stream in real time from **GPT-OSS-120B via Groq**. If no model key is configured, the tutor falls back to a clearly labelled local answer built from the circuit read-out and the retrieved lesson, so it never breaks. The tutor appears through a persistent conversational mascot that also flags provable mistakes on the board and gives a guided tour of the site.

**Quantum-native autograding.** Submissions are graded on physics rather than text matching (see [Quantum-native autograding](#quantum-native-autograding)).

**Personalized learning path.** The course has **eight structured modules, from the qubit to Shor's algorithm**. Each module has lessons with video and theory, a checkpoint quiz per lesson, a typeset theory PDF, a formula sheet and graded circuit labs. From each learner's own attempts, the platform works out mastery, eight skill axes, a recommended next module and a **retrieved reading list**: the specific lessons that address a failed lab or a lagging skill, each with its reason (see [The personalized learning path](#the-personalized-learning-path)). Finishing a module earns a badge.

**Instructor console.** Professors choose the modules they teach and accept or decline students who ask to join a class. For each module they see accepted students ranked by progress. They can upload their own notes, and write whole modules of their own (lessons, videos, practice tasks, checkpoint quizzes and a graded lab), which only their students can see. Their lessons are also searchable by their own students' tutor.

**Academic and research hub.** Students discover professors and join their classes, which connects learners with mentors.

## Architecture

```mermaid
flowchart LR
  U["Students · Professors"] --> FE["Next.js frontend<br/>circuit builder · Monaco editor · 3D views"]
  FE -->|"instant run"| JS["In-browser statevector simulator"]
  FE -->|"HTTPS / JSON · SSE"| API["FastAPI"]

  subgraph Quantum["Quantum execution"]
    IR["Canonical circuit IR"]
    IR --> Q["Qiskit Aer"]
    IR --> C["Cirq"]
    IR --> P["PennyLane"]
    IR -.-> QB["qBraid (stub)"]
  end

  subgraph AI["AI layer"]
    RAG["Retrieval engine<br/>BM25 over the course"]
    LP["Learning-path engine"]
    LLM["GPT-OSS-120B via Groq"]
  end

  API --> IR
  API --> G["Autograder<br/>state fidelity · unitary equivalence"]
  API --> RAG
  API --> LP
  LP --> RAG
  RAG --> LLM
  CORPUS[("Course corpus<br/>142 passages")] --> RAG
  API --> DB[("SQLite or PostgreSQL")]
```

In words: the Next.js site handles circuit building, code editing and 3D visualization, and runs small circuits in the browser. The FastAPI service has five jobs:
- convert circuits to the canonical IR and run them on Qiskit Aer, Cirq or PennyLane;
- grade submissions;
- retrieve course material and stream grounded tutor answers;
- build each learner's path;
- store accounts and progress.

The course content is written once, in TypeScript, for the site. A build script exports the same text into the API's retrieval corpus, so what the tutor cites is word for word what the learner read.

## How the AI tutor works: retrieval-augmented generation

The tutor is a **retrieval-augmented generation (RAG)** pipeline. Before the model writes anything, the API retrieves the passages of this course that answer the question, and the model is required to ground its answer in them and cite them.

```mermaid
flowchart TB
  subgraph Build["1 · Build (once, before deploy)"]
    TS["Lesson, quiz, lab and algorithm<br/>content in TypeScript"] -->|"npm run corpus"| JSON[("course_corpus.json<br/>142 passages")]
  end
  subgraph Index["2 · Index (on API start)"]
    JSON --> TOK["Quantum-aware tokenizer<br/>kets · gate letters · synonyms · stemming"]
    TOK --> BM["BM25 sparse vectors<br/>title ×3 · summary ×2 · body ×1"]
  end
  subgraph Ask["3 · Answer (every question)"]
    QQ["Question + page + lab + follow-up context"] --> RET["Score every passage<br/>page boost · relevance floor · top 4"]
    BM --> RET
    PRO["Learner record<br/>(signed in)"] --> CTX
    RET --> CTX["Prompt: circuit read-out +<br/>numbered course passages + learner profile"]
    CTX --> GEN["GPT-OSS-120B via Groq<br/>streams an answer citing [1], [2]"]
    GEN --> UI["Tutor panel<br/>answer + cited lessons as links"]
  end
```

**1. Build.** `npm run corpus` exports all 53 lessons, their checkpoint quizzes, the 6 lab briefs and every algorithm stage into [`backend/app/data/course_corpus.json`](backend/app/data/course_corpus.json): 142 passages, each with its title, text and the link to where it lives on the site. `npm run corpus:check` fails if the corpus has drifted from the lessons.

**2. Index.** When the API starts, every passage becomes a sparse vector of **BM25** term weights. The tokenizer knows the subject:
- kets such as `|+⟩` and `|−⟩` are kept as terms instead of being thrown away as punctuation;
- an upper-case `H` or `X` standing alone is a gate, while lower-case `x` stays a variable;
- the field's synonyms are folded together: CX and CNOT, Hadamard and H, QFT and Fourier;
- word families share one term: measure, measured, measuring and measurement.

**3. Answer.** The question is scored against every passage:
- **Related terms.** A question about a histogram also searches "shots" and "probability", at lower weight.
- **Page boost.** Passages from the module or algorithm the learner is reading get a modest lift.
- **Follow-ups.** A bare "why?" inherits the subject of the previous question.
- **Relevance floor.** Passages below 40% of the best match are dropped, and a question that matches nothing well (a greeting, say) retrieves nothing, rather than padding the prompt with noise.

The top passages, at most four and one per lesson, go into the prompt numbered `[1]`, `[2]`…, together with the circuit read-out and, for a signed-in learner, a short profile of their record. The model is instructed to base its answer on the passages, cite them by number, and never name a lesson that is not listed. The panel lists the passages the answer cites, each linking to its lesson.

**Planning questions.** "What should I practise next?" shares no vocabulary with the lesson that answers it, so keyword search is the wrong tool. These questions are recognised and answered from the learner's own path instead: the next lesson, then the reading list, each with the reason it was chosen.

**Professors' content.** The lessons professors write for their own modules are searchable by the professor and the students they have accepted, and by nobody else. They are scored against the same index per request and never added to the shared one.

**Why BM25 rather than neural embeddings.** The corpus is 142 passages written in one consistent, highly distinctive vocabulary, where keyword scoring performs well. An embedding model would add a model download and several hundred megabytes of memory to a service that already loads Qiskit, Cirq and PennyLane. The retriever is pure Python, needs no extra dependencies and answers in milliseconds.

**See it work.** `GET /api/tutor/retrieve?q=what is phase kickback` returns exactly what the tutor would retrieve for a question, with scores.

## The personalized learning path

The path is built from evidence, never from guesses.

```mermaid
flowchart LR
  REC[("Learner record<br/>lessons · lab attempts")] --> SK["Eight skill axes"]
  REC --> FAIL["Labs tried and not passed"]
  SK --> NEXT["Next module and lesson<br/>chosen by the weakest skill"]
  SK --> Q1["Query: the weak skill's topics"]
  FAIL --> Q2["Query: the lab's goal"]
  Q1 --> RAG["Retrieval engine"]
  Q2 --> RAG
  RAG --> LIST["Read alongside<br/>up to 3 lessons, each with its reason"]
```

- **Next step.** Mastery and eight skill axes are computed from lessons completed and labs passed. The next module is the open one that carries the most of the learner's weakest skill.
- **Reading list.** Each piece of evidence becomes a retrieval query against the course: a lab tried and not passed, or a measured skill that lags. The lesson that answers it best goes on the list with that evidence as its reason. For example, three failed attempts at the singlet lab bring up *Making a Bell pair*, with the reason "The singlet has not passed yet (3 attempts, best 62%)".
- **No evidence, no list.** A new learner is sent to the start and told nothing about weaknesses they have not shown. Answers to the two sign-up questions only open more of the track and steer the first recommendation; they never count as evidence of a weakness.

The list appears as **Read alongside** on the curriculum page and the dashboard, and the tutor plans from it.

## Quantum-native autograding

Submissions are graded on physics rather than text matching. The grader checks **state fidelity** against the target, then **unitary equivalence up to global phase**, scored with process fidelity so a near miss shows as a number. Each lab is marked the way its task asks:
- **State tasks** ("reach this state") accept any circuit that reaches the state.
- **Operation tasks** ("build this algorithm") compare the whole operation, input by input, so a shortcut that only lands on the answer from |0…0⟩ does not pass.

Each result comes with a hint naming the first difference: an extra gate, a depth mismatch, or correct gates on the wrong wires. Reference circuits live only on the server, so a client cannot choose what it is marked against.

## Tech stack

| Layer | Technologies |
| --- | --- |
| **Frontend** | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, Three.js via React Three Fiber, Monaco Editor, Framer Motion |
| **Backend** | FastAPI, Pydantic 2, SQLAlchemy 2, SQLite / PostgreSQL (psycopg 3) |
| **Quantum** | Qiskit, Qiskit Aer, Cirq, PennyLane, qBraid (stub), in-browser TypeScript statevector simulator |
| **AI** | GPT-OSS-120B via Groq (any OpenAI-compatible endpoint works), BM25 retrieval over the course corpus |
| **Auth** | JWT access tokens, rotating refresh tokens, bcrypt |
| **Deployment** | Vercel (site), Docker on Render (API), managed PostgreSQL |

## Quick start

**Prerequisites:** Node 20 or newer; Python 3.11 or 3.12. Qiskit, Cirq and PennyLane do not publish wheels for every newer Python release yet, so 3.13+ may fail to install.

```bash
npm install
```

```bash
python -m venv backend/.venv
backend/.venv/Scripts/pip install -r backend/requirements.txt
```

On macOS or Linux, the venv path is `backend/.venv/bin/pip`.

Run the site and the API in two terminals:

```bash
npm run dev
```

```bash
backend/.venv/Scripts/python -m uvicorn app.main:app --app-dir backend --reload
```

Open http://localhost:3000. To confirm the API is up, which quantum frameworks it found and how many course passages it can retrieve from, check http://localhost:8000/api/health.

The site works with no configuration at all: circuits simulate in the browser, and the API creates its own SQLite database on first run.

### Turn on the live AI tutor (free, about two minutes)

```bash
cp backend/.env.example backend/.env
```

On Windows: `copy backend\.env.example backend\.env`

Get a free key at console.groq.com (API Keys → Create API Key), then set:

```bash
OPENAI_API_KEY=<your groq key>
OPENAI_BASE_URL=https://api.groq.com/openai/v1
QUANTAVERSE_TUTOR_MODEL=openai/gpt-oss-120b
QUANTAVERSE_TUTOR_MAX_TOKENS=1200
```

Restart the API afterwards; settings are read once at startup. `http://localhost:8000/api/tutor/status` should then report `"live": true`.

The model name must match the provider. The default, `gpt-4o-mini`, is not served by Groq. Groq's model list also changes over time, so confirm the model still exists before a demo.

### Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` | Start the site in development mode |
| `npm run build` / `npm start` | Production build and server |
| `npm run lint` | ESLint |
| `npm run corpus` | Export the course into the tutor's retrieval corpus. Run after editing any lesson |
| `npm run corpus:check` | Fail if the committed corpus is out of date |
| `npm run notes` | Rebuild the theory PDFs |

## Configuration

| Variable | Why you would set it |
| --- | --- |
| `QUANTAVERSE_JWT_SECRET` | **Set this for any shared deployment.** If left empty, a new signing key is created on every boot. |
| `QUANTAVERSE_DATABASE_URL` | Point at PostgreSQL to share one record across machines, e.g. `postgresql+psycopg://USER:PASSWORD@HOST:5432/postgres` |
| `QUANTAVERSE_ALLOWED_ORIGINS` | Narrow CORS to your site's exact origin before deploying, comma-separated, no trailing slash. |
| `OPENAI_API_KEY` · `OPENAI_BASE_URL` · `QUANTAVERSE_TUTOR_MODEL` | The tutor's model. Leave the key empty to run the local fallback. |
| `NEXT_PUBLIC_API_URL` | The API's address, read when the site is built. In `.env.local` locally, or in Vercel's settings. |

The full list, including every endpoint, the circuit IR format and the account model, is in [`backend/README.md`](backend/README.md).

## API overview

| Area | Endpoints |
| --- | --- |
| **Simulation** | `POST /api/simulate` · `GET /api/backends` · `POST /api/introspect` |
| **Grading** | `POST /api/grade` |
| **AI tutor** | `POST /api/tutor/ask` (server-sent events) · `POST /api/tutor/explain` · `GET /api/tutor/retrieve` · `GET /api/tutor/status` |
| **Accounts** | `POST /api/auth/register` · `POST /api/auth/login` · `POST /api/auth/refresh` · `POST /api/auth/logout` · `GET /api/auth/me` |
| **Progress and path** | `GET /api/progress` · `POST /api/progress/lessons` · `GET /api/progress/exercises` · `GET /api/dashboard` · `GET /api/catalog` |
| **Teaching** | `/api/professor/…` · `/api/classes/…` · `/api/notes/…` · `/api/own-modules/…` |
| **Operations** | `GET /api/health` |

Interactive documentation is served at `/docs` on any running API.

## Project layout

```
src/                       Next.js site (App Router)
  app/                     curriculum, algorithms, sandbox, dashboard,
                           network (hub), professor, login, register
  components/              UI by area: ai, mascot, three, sandbox,
                           curriculum, algorithms, dashboard, ...
  lib/                     API client, auth, circuit IR, quantum maths,
                           lesson content (lessons.ts, modules/, quizzes.ts)
scripts/
  build-corpus.mjs         exports the course into the tutor's retrieval corpus
  notes/                   theory notes source and the script that prints them
public/notes/              printed theory PDFs, one per module
backend/                   FastAPI service
  app/api/routes/          simulate, grade, tutor, auth, progress, notes,
                           teaching, own modules, network
  app/services/            framework adapters, grader, sandbox, tutor,
                           rag (retrieval), learning_path, accounts
  app/data/                course_corpus.json, the generated retrieval corpus
  app/db/                  SQLAlchemy models and session
```

## Security

- **Passwords** are hashed with bcrypt.
- **Sessions** use short-lived JWT access tokens (30 minutes) and refresh tokens (30 days) that are stored hashed and **rotate on every use**. Presenting an already-used refresh token revokes all of that account's sessions. Each account is capped at 10 live sessions.
- **Grading references** live only on the server; a client cannot submit its own answer key.
- **Professors' content** (notes and own modules) is visible, and retrievable by the tutor, only to the professor and the students they have accepted.
- **CORS** is restricted to the origins in `QUANTAVERSE_ALLOWED_ORIGINS`.
- **Code execution.** `/api/introspect` runs learner code in a separate process with a 5-second hard kill, restricted built-ins and an import whitelist. These are layers of defence, not full isolation. Run it on localhost or behind an authenticated gateway, and do not expose it to the open internet.

## Deployment

The site deploys to **Vercel**. The API's dependencies are around 790 MB, which exceeds Vercel's serverless limit, so the API runs as a **Docker container on Render**, with **PostgreSQL** for accounts and progress. A `render.yaml` blueprint describes the API and its database. See [`DEPLOY.md`](DEPLOY.md) for the step-by-step.

The retrieval corpus ships inside the API image, so there is nothing extra to host. After editing lessons, run `npm run corpus`, commit the result and redeploy both services.

## Status

| Area | State |
| --- | --- |
| Curriculum, labs, algorithms, sandbox | Complete: 8 modules, 53 lessons, 6 graded labs, 5 walkthroughs |
| Simulation engines | Qiskit Aer, Cirq and PennyLane live; qBraid adapter is a stub behind the same interface |
| AI tutor | Live with a Groq key; local fallback answer otherwise |
| Retrieval | BM25 over the course and professors' own lessons. Uploaded PDF notes are not yet indexed |
| Personalized path | Next step, skill axes and retrieved reading list, from the learner's own record |
| Hosting | Free tiers sleep when idle, so the first request after a pause can take up to a minute; uploaded files need persistent storage on a paid plan |

## Research grounding

- McKagan, S. B., Perkins, K. K., Dubson, M., Malley, C., Reid, S., LeMaster, R., & Wieman, C. E. (2008). Developing and researching PhET simulations for teaching quantum mechanics. *American Journal of Physics*, 76, 406. https://doi.org/10.1119/1.2885199
- Schroeder, N. L., Adesope, O. O., & Gilbert, R. B. (2013). How effective are pedagogical agents for learning? A meta-analytic review. *Journal of Educational Computing Research*, 49(1), 1–39. https://doi.org/10.2190/EC.49.1.a
- Alkhatlan, A., & Kalita, J. K. (2018). Intelligent tutoring systems: A comprehensive historical survey with recent developments. https://arxiv.org/abs/1812.09628
- Kim, H., Jeng, M. J., & Smith, K. N. (2025). Toward Human-Quantum Computer Interaction: Interface techniques for usable quantum computing. *CHI 2025*. https://doi.org/10.1145/3706598.3713370
- The Quantum Education Ecosystem: A Review of Global Initiatives, Methods, and Challenges (2026). https://arxiv.org/abs/2604.06293

## License

Code is MIT licensed. Curriculum content is CC BY-SA.

Built by **Bloch 'n roll_A0** for Smart India Hackathon 2026.
