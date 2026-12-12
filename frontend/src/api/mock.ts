// In-memory stand-in for the backend, used when VITE_USE_MOCK_API=true. It makes no network calls.

import { STEP_KEYS, stepLabel } from "../lib/steps.ts";
import type {
  CardMode,
  FollowupRequest,
  FollowupResponse,
  HealthResponse,
  IntakeRequest,
  JobEvent,
  LibraryCard,
  LibraryCardDetail,
  LibraryFilters,
  NarrateResponse,
  ResearchDepth,
  SourceCitation,
  SourceType,
  TranscribeResponse,
} from "./types.ts";

export const MOCK_UNAVAILABLE_MESSAGE = "Not available in mock mode";

/** Total time a simulated job takes from the first step to the finished card. */
export const MOCK_JOB_DURATION_MS = 6000;

const MOCK_EVENTS_PREFIX = "mock://jobs/";

function citation(id: number, title: string, domain: string, snippet: string): SourceCitation {
  return { id, title, url: `https://${domain}/`, domain, snippet };
}

const SEED_CARDS: LibraryCard[] = [
  {
    id: "a1000000000000000000000000000001",
    call_number: "KAT-001",
    created_at: "2026-01-01T12:00:00+00:00",
    mode: "explain",
    source_type: "text",
    source_label: "Pasted text",
    title: "How mRNA vaccines teach your body to fight viruses",
    tags: ["vaccines", "mrna", "immune system", "science explained"],
    summary:
      "mRNA vaccines give cells temporary instructions to make a harmless piece of a virus. This trains the immune system without exposing the body to the actual virus, and the mRNA breaks down quickly without touching your DNA.",
    explanation_sections: {
      mental_model:
        "Imagine the vaccine as a temporary instruction note dropped into your cells. The note describes one harmless piece of a virus, your body learns to recognise it, and the note then dissolves.",
      deep_dive:
        "Lipid nanoparticles deliver synthetic mRNA into muscle cells. The cell's ribosomes read it and make the spike protein, which is shown on the cell surface. The immune system builds antibodies and T-cells against it [1][2].",
      nuances_and_misconceptions:
        "A common myth is that mRNA alters your DNA. It never enters the cell nucleus and is broken down within days [1][2].",
      curiosity_prompt:
        "If mRNA vaccines can be designed this quickly, could they one day target fast-mutating viruses such as influenza?",
    },
    citations: [
      citation(1, "What are mRNA vaccines and how do they work?", "medlineplus.gov", "mRNA vaccines do not enter the cell nucleus and do not alter DNA."),
      citation(2, "mRNA Explained", "modernatx.com", "Cells break down and remove the mRNA after the immune response starts."),
    ],
  },
  {
    id: "a1000000000000000000000000000002",
    call_number: "KAT-002",
    created_at: "2026-01-01T12:05:00+00:00",
    mode: "explain",
    source_type: "url",
    source_label: "en.wikipedia.org",
    title: "Why people with little skill think they're experts",
    tags: ["cognitive bias", "metacognition", "overconfidence", "psychology"],
    summary:
      "The Dunning-Kruger effect is a bias in which people with low skill in a domain overestimate their ability, while experts often underestimate theirs. Weak performers lack the metacognitive skill to spot their own mistakes.",
    explanation_sections: {
      mental_model:
        "To notice that you are bad at chess you need to know some chess. The skill that produces good moves is the same skill that judges them.",
      deep_dive:
        "People with little knowledge cannot reliably evaluate their own answers, so they rate themselves highly. As skill grows, so does the ability to see gaps, and self-estimates become more accurate [1].",
      nuances_and_misconceptions:
        "The effect is often drawn as a dramatic curve. Part of the pattern comes from statistical regression, and it does not mean unskilled people are foolish [1].",
      curiosity_prompt: "Which of your own skills could you test against an outside measure this week?",
    },
    citations: [citation(1, "Dunning-Kruger effect", "en.wikipedia.org", "A cognitive bias in which people with limited competence overestimate their ability.")],
  },
  {
    id: "a1000000000000000000000000000003",
    call_number: "KAT-003",
    created_at: "2026-01-01T12:10:00+00:00",
    mode: "verify",
    source_type: "text",
    source_label: "Pasted text",
    title: "The Great Wall of China: Visibility from Space",
    tags: ["space", "myth", "astronomy", "fact-checking"],
    summary:
      "The claim that the Great Wall is visible from space with the naked eye is widely believed but inaccurate. Astronauts and NASA report that its narrow width and natural colour make it invisible from low Earth orbit without magnification.",
    verification_report: {
      overall_verdict: "MISLEADING",
      confidence_note: "The sources agree and the evidence is strong.",
      claims: [
        {
          claim: "The Great Wall of China is visible from space with the naked eye.",
          verdict: "MISLEADING",
          explanation:
            "The wall is only 5 to 9 metres wide and blends into the terrain. Astronauts including Yang Liwei and Chris Hadfield confirm they could not see it unaided [1][2].",
          citation_ids: [1, 2],
        },
      ],
      missing_context: "Sources do not give the exact altitude at which the wall stops being visible.",
    },
    citations: [
      citation(1, "Great Wall of China", "nasa.gov", "The wall is not visible to the unaided eye from low Earth orbit."),
      citation(2, "Is the Great Wall visible from space?", "esa.int", "Astronauts report that it cannot be seen without aid."),
    ],
  },
  {
    id: "a1000000000000000000000000000004",
    call_number: "KAT-004",
    created_at: "2026-01-01T12:15:00+00:00",
    mode: "verify",
    source_type: "pdf",
    source_label: "brain-facts.pdf",
    title: "Debunking the 10% brain myth",
    tags: ["neuroscience", "mythbusting", "brain function"],
    summary:
      "The claim that humans use only 10% of their brains is a myth. Brain imaging shows that nearly all regions are active over a day and serve specific functions, even during sleep.",
    verification_report: {
      overall_verdict: "DISPUTED",
      confidence_note: "Imaging evidence is consistent, though the myth has no single origin.",
      claims: [
        {
          claim: "Humans only use 10% of their brains.",
          verdict: "DISPUTED",
          explanation: "fMRI and PET scans show activity across the whole brain, and damage to almost any area has effects [1].",
          citation_ids: [1],
        },
        {
          claim: "The brain is active during sleep.",
          verdict: "VERIFIED",
          explanation: "Several regions stay active while asleep and support memory and repair [2].",
          citation_ids: [2],
        },
      ],
      missing_context: "The source does not say where the 10% figure first appeared.",
    },
    citations: [
      citation(1, "Do we use only 10% of our brains?", "scientificamerican.com", "Imaging shows that we use virtually every part of the brain."),
      citation(2, "Brain basics: understanding sleep", "ninds.nih.gov", "The brain stays active throughout sleep."),
    ],
  },
];

interface MockJob {
  parent?: string;
  reuse?: LibraryCard;
  mode: CardMode;
  sourceType: SourceType;
  depth: ResearchDepth;
  label: string;
  content: string;
}

let cards: LibraryCard[] = [];
const children = new Map<string, LibraryCard[]>();
const jobs = new Map<string, MockJob>();
let jobCounter = 0;

/** Restores the four sample cards and forgets every simulated job. */
export function resetMockData(): void {
  cards = SEED_CARDS.map((card) => structuredClone(card));
  jobs.clear();
  children.clear();
  jobCounter = 0;
}

resetMockData();

function matches(card: LibraryCard, filters: LibraryFilters): boolean {
  if (filters.mode !== "all" && card.mode !== filters.mode) return false;
  if (filters.source !== "all" && card.source_type !== filters.source) return false;
  const q = filters.q.trim().toLowerCase();
  if (!q) return true;
  const haystack = [card.title, card.summary, card.source_label, ...card.tags].join(" ").toLowerCase();
  return haystack.includes(q);
}

export function mockListLibrary(filters: LibraryFilters, limit = cards.length, offset = 0): Promise<LibraryCard[]> {
  return Promise.resolve(cards.filter((card) => matches(card, filters)).slice(offset, offset + limit).map((card) => structuredClone(card)));
}

export async function mockListFollowups(parent: string, limit: number, offset: number) {
  return structuredClone((children.get(parent) ?? []).slice(offset, offset + limit));
}

export async function mockStartFollowup(parent: string, input: FollowupRequest): Promise<FollowupResponse> {
  const { card } = await mockGetCard(parent);
  const context = (children.get(parent) ?? []).find((child) => child.id === input.context_card_id) ?? card;
  const question = input.question.toLowerCase();
  const words = question.match(/[a-z]{4,}/g) ?? [];
  if (words.length < 2) return { decision: "clarify" };
  const topic = [card.title, ...card.tags, context.title].join(" ").toLowerCase();
  if (!words.some((word) => topic.includes(word)) && !/\b(this|that|these|those|it)\b/.test(question)) {
    return { decision: "new_book" };
  }
  const jobId = await mockStartJob({ kind: "json", mode: input.mode, source_type: "text",
    content: `Further reading on ${card.title}`, research_depth: input.research_depth });
  const job = jobs.get(jobId)!;
  job.parent = parent;
  if (job.depth === "standard") {
    job.reuse = (children.get(parent) ?? []).find((child) => child.mode === input.mode &&
      (child.research_depth ?? "standard") === "standard");
  }
  return { job_id: jobId };
}

export function mockGetCard(id: string): Promise<LibraryCardDetail> {
  const card = cards.find((item) => item.id === id);
  if (!card) return Promise.reject(new Error("Card not found"));
  const related = cards
    .filter((other) => other.id !== id && other.tags.some((tag) => card.tags.includes(tag)))
    .slice(0, 5)
    .map((other) => other.id);
  return Promise.resolve({ card: structuredClone(card), related_ids: related });
}

export function mockNarrateCard(): Promise<NarrateResponse> {
  return Promise.reject(new Error(MOCK_UNAVAILABLE_MESSAGE));
}

export function mockTranscribeAudio(): Promise<TranscribeResponse> {
  return Promise.reject(new Error(MOCK_UNAVAILABLE_MESSAGE));
}

export function mockGetHealth(): Promise<HealthResponse> {
  return Promise.resolve({
    status: "ok",
    library_count: cards.length,
    services: { nebius: false, tavily: false, elevenlabs: false },
  });
}

function fileSourceType(name: string): SourceType {
  const lower = name.toLowerCase();
  if (/\.(png|jpe?g|webp|gif)$/.test(lower)) return "image";
  return lower.endsWith(".docx") ? "docx" : "pdf";
}

/** Registers a simulated job and returns its id. */
export function mockStartJob(req: IntakeRequest): Promise<string> {
  jobCounter += 1;
  const jobId = `mock-job-${jobCounter}`;
  if (req.kind === "file") {
    jobs.set(jobId, {
      mode: req.mode,
      depth: req.research_depth ?? "standard",
      sourceType: fileSourceType(req.file.name),
      label: req.file.name,
      content: req.file.name.replace(/\.[^.]+$/, ""),
    });
  } else {
    const label =
      req.source_type === "text" ? "Pasted text" : req.source_type === "voice" ? "Voice note" : req.content.trim();
    jobs.set(jobId, { mode: req.mode, depth: req.research_depth ?? "standard", sourceType: req.source_type, label, content: req.content });
  }
  return Promise.resolve(jobId);
}

export function mockJobEventsUrl(jobId: string): string {
  return `${MOCK_EVENTS_PREFIX}${encodeURIComponent(jobId)}/events`;
}

function titleFrom(content: string): string {
  const words = content.trim().split(/\s+/).filter(Boolean);
  if (words.length === 0) return "Untitled specimen";
  const title = words.slice(0, 8).join(" ").replace(/[.,;:!?]+$/, "");
  return title.charAt(0).toUpperCase() + title.slice(1) + (words.length > 8 ? "..." : "");
}

function buildCard(job: MockJob): LibraryCard {
  const number = cards.length + 1;
  const title = titleFrom(job.content);
  const base = {
    id: `b${String(number).padStart(31, "0")}`,
    call_number: `KAT-${String(number).padStart(3, "0")}`,
    created_at: new Date().toISOString(),
    mode: job.mode,
    research_depth: job.depth,
    source_type: job.sourceType,
    source_label: job.label,
    title,
    tags: ["sample"],
    citations: [job.depth === "scholarly" ? {
      ...citation(1, "Sample academic work", "example.org", "Sample abstract shown in mock mode."),
      doi: "10.0000/mock-example",
      publication_year: 2024,
      publication_type: "preprint",
      venue: "Sample repository",
      evidence_level: "abstract" as const,
    } : citation(1, "Sample source", "example.org", "Sample data shown in mock mode.")],
  };
  const text = job.content.trim() || title;
  if (job.mode === "verify") {
    return {
      ...base,
      summary: `Sample fact-check of: ${text.slice(0, 160)}`,
      verification_report: {
        overall_verdict: "UNVERIFIED",
        confidence_note: "Generated in mock mode. No sources were consulted.",
        claims: [
          {
            claim: text.slice(0, 160),
            verdict: "UNVERIFIED",
            explanation: "Mock mode does not check claims against real sources.",
            citation_ids: [1],
          },
        ],
        missing_context: "Run the app against the backend to get a real verdict.",
      },
    };
  }
  return {
    ...base,
    summary: `Sample explanation of: ${text.slice(0, 160)}`,
    explanation_sections: {
      mental_model: "This card was generated in mock mode, so no model was asked to explain the source.",
      deep_dive: `Your source began: ${text.slice(0, 200)} [1]`,
      nuances_and_misconceptions: "Mock cards are placeholders and make no claims about the topic.",
      curiosity_prompt: "What would you like the real Archivist to explain next?",
    },
  };
}

/**
 * Plays a simulated job: numbered step events spread over about six seconds, then the
 * finished card. Returns a function that cancels any events not yet delivered.
 */
export function runMockJob(jobId: string, onEvent: (event: JobEvent) => void): () => void {
  const job = jobs.get(jobId);
  const timers: ReturnType<typeof setTimeout>[] = [];
  const cancel = () => timers.forEach((timer) => clearTimeout(timer));
  if (!job) {
    timers.push(setTimeout(() => onEvent({ type: "error", data: { message: "Job not found" } }), 0));
    return cancel;
  }
  const keys = STEP_KEYS[job.mode];
  const interval = MOCK_JOB_DURATION_MS / (keys.length + 1);
  keys.forEach((key, i) => {
    timers.push(
      setTimeout(
        () =>
          onEvent({
            type: "step",
            data: { index: i + 1, total: keys.length, key, label: stepLabel(key, key) },
          }),
        Math.round(i * interval),
      ),
    );
  });
  timers.push(
    setTimeout(() => {
      const card = job.reuse ?? buildCard(job);
      if (!job.reuse) cards = [card, ...cards];
      if (job.parent && !job.reuse) children.set(job.parent, [card, ...(children.get(job.parent) ?? [])]);
      onEvent({ type: "done", data: { card: structuredClone(card), ...(job.reuse && { reused: true }) } });
    }, MOCK_JOB_DURATION_MS),
  );
  return cancel;
}

type Listener = (event: Event) => void;

/** Minimal EventSource that replays a simulated job. Installed in place of the browser one in mock mode. */
export class MockEventSource {
  private readonly listeners = new Map<string, Listener[]>();
  private readonly cancel: () => void;

  constructor(url: string | URL) {
    const text = String(url);
    const jobId = decodeURIComponent(text.slice(MOCK_EVENTS_PREFIX.length).replace(/\/events$/, ""));
    this.cancel = runMockJob(jobId, (event) => {
      const message = new MessageEvent(event.type, { data: JSON.stringify(event.data) });
      this.listeners.get(event.type)?.forEach((listener) => listener(message));
    });
  }

  addEventListener(type: string, listener: Listener): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.cancel();
  }
}

/** Replaces the global EventSource with the mock. */
export function installMockEventSource(): void {
  (globalThis as { EventSource: unknown }).EventSource = MockEventSource;
}
