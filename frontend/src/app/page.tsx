"use client";

import React, { useEffect, useRef, useState } from "react";

type SpeechLanguage = "en-IN" | "hi-IN";

interface SpeechRecognitionAlternativeLike {
  transcript: string;
}

interface SpeechRecognitionResultLike {
  isFinal: boolean;
  0: SpeechRecognitionAlternativeLike;
}

interface SpeechRecognitionEventLike {
  resultIndex: number;
  results: ArrayLike<SpeechRecognitionResultLike>;
}

interface SpeechRecognitionErrorEventLike {
  error: string;
}

interface SpeechRecognitionLike {
  continuous: boolean;
  interimResults: boolean;
  lang: string;
  onresult: ((event: SpeechRecognitionEventLike) => void) | null;
  onerror: ((event: SpeechRecognitionErrorEventLike) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

type SpeechRecognitionConstructor = new () => SpeechRecognitionLike;

type WindowWithSpeech = Window & {
  SpeechRecognition?: SpeechRecognitionConstructor;
  webkitSpeechRecognition?: SpeechRecognitionConstructor;
};

interface Ingredient {
  item: string;
  raw_phrase: string;
  estimated_amount: string;
  confidence_note: string;
}

interface RecipeStep {
  step_number: number;
  title: string;
  action: string;
  visual_cue: string;
  original_cue: string;
  duration_minutes: number;
}

interface RecipeResponse {
  dish_name: string;
  servings: number;
  prep_summary: string;
  ingredients: Ingredient[];
  steps: RecipeStep[];
  nani_tips: string[];
  engine_used: string;
  saved_s3_key?: string | null;
}

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"
).replace(/\/+$/, "");

const SERVINGS_OPTIONS = [2, 4, 8] as const;

const SAMPLE_GAJAR_HALWA = {
  dishName: "Gajar ka Halwa",
  transcript:
    "Beta, sardi mein ek kilo laal wali gajar lo aur haath se kaddukas kar lena, machine mein nahi warna halwa geela ho jayega. Kadhai mein thoda sa ghee daal ke gajar ko bhuno jab tak gajar shiny na ho jaye. Phir doodh ache se dubone bhar daal do aur dheemi aanch pe pakne do jab tak doodh poora jal ke rabdi jaisa na ban jaye. Ab cheeni andaza se daalna kyunki laal gajar waise hi meethi hoti hai. Cheeni ka paani sukha ke chamak aane tak chalao. Aakhir mein mutthi bhar khoya aur bacha hua ghee daal ke khushboo aane tak aur kinare se ghee chhodne tak pakao. Gas band karke chutki bhar elaichi aur upar se kaaju-badam daal dena!",
};

const SAMPLE_SARSON_SAAG = {
  dishName: "Sarson ka Saag",
  transcript:
    "Sarson ka saag banane ke liye do gaddi taza sarson, ek gaddi palak aur thoda bathua le kar saag ko teen baar ache se dho lena. Moti dandi kaat ke bhaari bartan mein aadha adrak-lahsun aur hari mirch andaza se aur namak swad anusaar daal ke dheemi aanch pe pakao jab tak dandi naram na ho jaye. Phir aanch kam karke do mutthi makki ka atta thoda-thoda chhidak kar wooden mathni se ghonto jab tak saag ekdum racha-basa aur gaadha ho jaye. Alag pan mein upar se khoob sara ghee garam karke baki adrak-lahsun aur pyaaz ko lahsun sunehra aur khushboo aane tak bhuno aur saag ke upar tadka laga do. Makki ki roti aur makkhan ke saath garma-garam parosna!",
};

function formatTime(totalSeconds: number): string {
  const safe = Math.max(0, totalSeconds);
  const mins = Math.floor(safe / 60);
  const secs = safe % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function buildMarkdownRecipe(recipe: RecipeResponse): string {
  const lines: string[] = [
    `# ${recipe.dish_name}`,
    `**Servings:** ${recipe.servings} | **Engine:** ${recipe.engine_used}`,
    "",
    recipe.prep_summary,
    "",
    "## Ingredients",
    "| Ingredient | Raw Spoken Phrase | Exact Quantity | Confidence Note |",
    "| --- | --- | --- | --- |",
    ...recipe.ingredients.map(
      (ing) =>
        `| ${ing.item} | "${ing.raw_phrase}" | **${ing.estimated_amount}** | ${ing.confidence_note} |`
    ),
    "",
    "## Step-by-Step Instructions",
    ...recipe.steps.flatMap((step) => [
      `### Step ${step.step_number}: ${step.title} (${step.duration_minutes} min)`,
      step.action,
      `- **Visual Cue:** ${step.visual_cue}`,
      `- **Nani's Cue:** "${step.original_cue}"`,
      "",
    ]),
    "## Nani's Winter Tips",
    ...recipe.nani_tips.map((tip) => `- ${tip}`),
  ];
  return lines.join("\n");
}

function StepCard({ step }: { step: RecipeStep }) {
  const initialSeconds = Math.max(1, step.duration_minutes) * 60;
  const [remainingSeconds, setRemainingSeconds] = useState(initialSeconds);
  const [isRunning, setIsRunning] = useState(false);

  useEffect(() => {
    setRemainingSeconds(Math.max(1, step.duration_minutes) * 60);
    setIsRunning(false);
  }, [step.step_number, step.duration_minutes]);

  useEffect(() => {
    if (!isRunning) return;
    const interval = window.setInterval(() => {
      setRemainingSeconds((prev) => {
        if (prev <= 1) {
          setIsRunning(false);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(interval);
  }, [isRunning]);

  const isStarted = remainingSeconds < initialSeconds;
  const isDone = remainingSeconds === 0;

  const handleToggleTimer = () => {
    if (isDone) {
      setRemainingSeconds(initialSeconds);
      setIsRunning(true);
      return;
    }
    setIsRunning((prev) => !prev);
  };

  const handleResetTimer = () => {
    setIsRunning(false);
    setRemainingSeconds(initialSeconds);
  };

  return (
    <article className="rounded-2xl border border-amber-200/80 bg-cream-50/95 p-5 shadow-sm transition-shadow hover:shadow-md sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3.5">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-spice-600 font-serif text-base font-semibold text-cream-50 shadow-sm">
            {step.step_number}
          </div>
          <div>
            <h4 className="font-serif text-lg font-semibold leading-snug text-stone-900 sm:text-xl">
              {step.title}
            </h4>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={handleToggleTimer}
            title={
              isDone
                ? "Click to restart timer"
                : isRunning
                  ? "Click to pause timer"
                  : "Click to start countdown timer"
            }
            className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold tabular-nums transition-colors ${
              isDone
                ? "border-emerald-300 bg-emerald-50 text-emerald-800 hover:bg-emerald-100"
                : isRunning
                  ? "border-spice-500 bg-spice-500 text-white shadow-sm hover:bg-spice-600"
                  : "border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100"
            }`}
          >
            <svg
              className="h-3.5 w-3.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <circle cx="12" cy="13" r="8" />
              <path d="M12 9v4l2.5 2.5" />
              <path d="M9 2h6" />
            </svg>
            {isDone
              ? "Done! Restart"
              : isRunning
                ? `${formatTime(remainingSeconds)} · Pause`
                : isStarted
                  ? `${formatTime(remainingSeconds)} · Resume`
                  : `${step.duration_minutes} min · Start Timer`}
          </button>

          {isStarted && !isDone && (
            <button
              type="button"
              onClick={handleResetTimer}
              aria-label="Reset step timer"
              title="Reset timer"
              className="rounded-full border border-amber-200 bg-white p-1.5 text-stone-500 transition-colors hover:border-amber-300 hover:text-stone-800"
            >
              <svg
                className="h-3.5 w-3.5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
                <path d="M3 3v5h5" />
              </svg>
            </button>
          )}
        </div>
      </div>

      <p className="mt-3.5 text-sm leading-relaxed text-stone-700 sm:text-[15px]">
        {step.action}
      </p>

      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div className="rounded-xl border border-amber-300/70 bg-amber-50/80 px-4 py-3">
          <div className="mb-1 flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-saffron-600">
            <svg
              className="h-3.5 w-3.5"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z" />
              <circle cx="12" cy="12" r="3" />
            </svg>
            Visual Cue
          </div>
          <p className="text-xs leading-relaxed text-stone-800 sm:text-sm">
            {step.visual_cue}
          </p>
        </div>

        <div className="flex flex-col justify-center rounded-xl border border-orange-200/80 bg-orange-50/60 px-4 py-3">
          <div className="mb-1 text-[11px] font-bold uppercase tracking-wider text-spice-600">
            Nani&apos;s Spoken Cue
          </div>
          <span className="inline-block w-fit rounded-full border border-orange-200 bg-white/90 px-3 py-1 text-xs font-medium italic text-spice-700 sm:text-sm">
            &ldquo;{step.original_cue}&rdquo;
          </span>
        </div>
      </div>
    </article>
  );
}

export default function HomePage() {
  const [dishName, setDishName] = useState("Gajar ka Halwa");
  const [servings, setServings] = useState<number>(4);
  const [transcript, setTranscript] = useState("");
  const [recipe, setRecipe] = useState<RecipeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [speechLang, setSpeechLang] = useState<SpeechLanguage>("en-IN");
  const [speechSupported, setSpeechSupported] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [interimTranscript, setInterimTranscript] = useState("");
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionLike | null>(null);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const win = window as WindowWithSpeech;
    setSpeechSupported(Boolean(win.SpeechRecognition || win.webkitSpeechRecognition));

    return () => {
      recognitionRef.current?.stop();
      recognitionRef.current = null;
    };
  }, []);

  const stopListening = () => {
    recognitionRef.current?.stop();
    recognitionRef.current = null;
    setIsListening(false);
    setInterimTranscript("");
  };

  const handleLanguageChange = (nextLang: SpeechLanguage) => {
    if (isListening) {
      stopListening();
    }
    setSpeechLang(nextLang);
    setVoiceError(null);
  };

  const handleToggleVoice = () => {
    if (!speechSupported || typeof window === "undefined") return;

    if (isListening) {
      stopListening();
      return;
    }

    setVoiceError(null);
    const win = window as WindowWithSpeech;
    const RecognitionCtor = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!RecognitionCtor) {
      setSpeechSupported(false);
      return;
    }

    try {
      const recognition = new RecognitionCtor();
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.lang = speechLang;

      recognition.onresult = (event: SpeechRecognitionEventLike) => {
        let finalChunk = "";
        let interimChunk = "";

        for (let i = event.resultIndex; i < event.results.length; i += 1) {
          const result = event.results[i];
          const text = result?.[0]?.transcript ?? "";
          if (result?.isFinal) {
            finalChunk += text;
          } else {
            interimChunk += text;
          }
        }

        if (finalChunk.trim()) {
          setTranscript((prev) => {
            const cleaned = finalChunk.trim();
            if (!prev.trim()) return cleaned;
            return `${prev.trimEnd()} ${cleaned}`;
          });
        }
        setInterimTranscript(interimChunk.trim());
      };

      recognition.onerror = (event: SpeechRecognitionErrorEventLike) => {
        const messageMap: Record<string, string> = {
          "not-allowed":
            "Microphone access was denied. Please allow mic permission in your browser.",
          "service-not-allowed":
            "Speech recognition permission was blocked by the browser.",
          "no-speech":
            "No speech detected. Try speaking closer to the microphone.",
          "audio-capture":
            "No microphone was found on this device. You can still type or paste.",
          network:
            "Speech recognition hit a network error. Please try again or paste text.",
        };
        setVoiceError(
          messageMap[event.error] ??
            `Voice input stopped (${event.error}). You can edit or try again.`
        );
        setIsListening(false);
        setInterimTranscript("");
        recognitionRef.current = null;
      };

      recognition.onend = () => {
        setIsListening(false);
        setInterimTranscript("");
        recognitionRef.current = null;
      };

      recognitionRef.current = recognition;
      recognition.start();
      setIsListening(true);
    } catch {
      setVoiceError(
        "Could not start voice recognition. You can still type or paste your recipe."
      );
      setIsListening(false);
      recognitionRef.current = null;
    }
  };

  const loadSample = (sample: { dishName: string; transcript: string }) => {
    if (isListening) {
      stopListening();
    }
    setDishName(sample.dishName);
    setTranscript(sample.transcript);
    setError(null);
    setVoiceError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isListening) {
      stopListening();
    }
    setError(null);

    const trimmedDish = dishName.trim();
    const trimmedTranscript = transcript.trim();

    if (!trimmedDish) {
      setError("Please enter a dish name before translating.");
      return;
    }
    if (trimmedTranscript.length < 10) {
      setError(
        "Please paste a short spoken recipe transcript (or click one of the sample buttons above)."
      );
      return;
    }

    setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/translate-recipe`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          dish_name: trimmedDish,
          servings,
          transcript: trimmedTranscript,
        }),
      });

      if (!response.ok) {
        const detail = await response.text();
        throw new Error(
          detail || `Backend returned status ${response.status}.`
        );
      }

      const data: RecipeResponse = await response.json();
      setRecipe(data);
      setCopied(false);
    } catch (err) {
      const message =
        err instanceof TypeError
          ? `Could not reach the backend API at ${API_BASE_URL}. Make sure FastAPI is running on port 8000.`
          : err instanceof Error
            ? err.message
            : "Something went wrong while translating the recipe.";
      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const handleCopyMarkdown = async () => {
    if (!recipe) return;
    try {
      await navigator.clipboard.writeText(buildMarkdownRecipe(recipe));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2500);
    } catch {
      setError("Clipboard permission was denied by the browser.");
    }
  };

  return (
    <main className="mx-auto max-w-4xl px-4 py-10 sm:px-6 sm:py-14">
      {/* Hero Header */}
      <header className="mb-9 text-center">
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-amber-300/80 bg-cream-50/90 px-4 py-1.5 text-xs font-medium text-spice-700 shadow-sm">
          <span className="h-2 w-2 rounded-full bg-spice-500" />
          Powered by AWS Strands Agents &middot; Team ColdStart
        </div>
        <h1 className="font-serif text-4xl font-bold tracking-tight text-stone-900 sm:text-5xl">
          Andaaz <span className="text-spice-600">Se</span>
        </h1>
        <p className="mx-auto mt-3 max-w-xl text-base leading-relaxed text-stone-600 sm:text-lg">
          Turn Nani&apos;s spoken winter recipes into step-by-step guides
        </p>
      </header>

      {/* Input Card */}
      <section className="rounded-3xl border border-amber-200/90 bg-cream-50/95 p-6 shadow-md shadow-amber-900/5 sm:p-8">
        <form onSubmit={handleSubmit} className="space-y-6">
          <div className="grid gap-5 sm:grid-cols-3">
            <div className="sm:col-span-2">
              <label
                htmlFor="dish-name"
                className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-stone-600"
              >
                Dish Name
              </label>
              <input
                id="dish-name"
                type="text"
                value={dishName}
                onChange={(e) => setDishName(e.target.value)}
                placeholder="e.g., Gajar ka Halwa"
                className="w-full rounded-xl border border-amber-200 bg-white px-4 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:border-spice-500 focus:outline-none focus:ring-2 focus:ring-amber-200"
              />
            </div>

            <div>
              <span className="mb-1.5 block text-xs font-bold uppercase tracking-wider text-stone-600">
                Servings
              </span>
              <div
                className="grid grid-cols-3 gap-2"
                role="group"
                aria-label="Servings selector"
              >
                {SERVINGS_OPTIONS.map((option) => {
                  const active = servings === option;
                  return (
                    <button
                      key={option}
                      type="button"
                      onClick={() => setServings(option)}
                      className={`rounded-xl border py-2.5 text-sm font-semibold transition-all ${
                        active
                          ? "border-spice-600 bg-spice-600 text-white shadow-sm"
                          : "border-amber-200 bg-white text-stone-700 hover:border-amber-300 hover:bg-amber-50"
                      }`}
                    >
                      {option}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <label
                  htmlFor="transcript"
                  className="block text-xs font-bold uppercase tracking-wider text-stone-600"
                >
                  Spoken Hinglish / English Transcript
                </label>

                <div
                  className="inline-flex items-center rounded-full border border-amber-200 bg-white p-0.5 text-[11px] font-semibold"
                  role="group"
                  aria-label="Voice input language"
                >
                  <button
                    type="button"
                    onClick={() => handleLanguageChange("en-IN")}
                    className={`rounded-full px-2.5 py-0.5 transition-colors ${
                      speechLang === "en-IN"
                        ? "bg-amber-100 text-spice-700"
                        : "text-stone-500 hover:text-stone-800"
                    }`}
                  >
                    EN/Hinglish
                  </button>
                  <button
                    type="button"
                    onClick={() => handleLanguageChange("hi-IN")}
                    className={`rounded-full px-2.5 py-0.5 transition-colors ${
                      speechLang === "hi-IN"
                        ? "bg-amber-100 text-spice-700"
                        : "text-stone-500 hover:text-stone-800"
                    }`}
                  >
                    हिंदी
                  </button>
                </div>

                <button
                  type="button"
                  onClick={handleToggleVoice}
                  disabled={!speechSupported}
                  title={
                    speechSupported
                      ? isListening
                        ? "Click to stop recording"
                        : "Speak your recipe using the microphone"
                      : "Voice input works in Chrome/Edge; you can still paste or type."
                  }
                  className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold transition-all ${
                    !speechSupported
                      ? "cursor-not-allowed border-stone-200 bg-stone-100 text-stone-400"
                      : isListening
                        ? "animate-pulse border-red-400 bg-red-600 text-white shadow-sm hover:bg-red-700"
                        : "border-amber-300 bg-cream-100 text-spice-700 hover:bg-amber-100"
                  }`}
                >
                  <svg
                    className="h-3.5 w-3.5"
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z" />
                    <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
                    <line x1="12" x2="12" y1="19" y2="22" />
                  </svg>
                  {isListening ? "Listening... (Stop)" : "Speak Recipe"}
                </button>
              </div>

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => loadSample(SAMPLE_GAJAR_HALWA)}
                  className="rounded-full border border-spice-500/40 bg-orange-50 px-3 py-1 text-xs font-semibold text-spice-700 transition-colors hover:bg-orange-100"
                >
                  Load Sample (Nani&apos;s Gajar ka Halwa)
                </button>
                <button
                  type="button"
                  onClick={() => loadSample(SAMPLE_SARSON_SAAG)}
                  className="rounded-full border border-amber-300 bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-900 transition-colors hover:bg-amber-100"
                >
                  Load Sample (Sarson ka Saag)
                </button>
              </div>
            </div>

            <textarea
              id="transcript"
              rows={5}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder='Paste Nani&apos;s spoken recipe here — e.g., "Thoda sa ghee daal ke gajar ko bhuno jab tak shiny na ho jaye..."'
              className="w-full resize-y rounded-xl border border-amber-200 bg-white px-4 py-3 text-sm leading-relaxed text-stone-900 placeholder:text-stone-400 focus:border-spice-500 focus:outline-none focus:ring-2 focus:ring-amber-200"
            />

            {!speechSupported && (
              <p className="mt-1.5 text-[11px] text-stone-500">
                Voice input works in Chrome/Edge; you can still paste or type.
              </p>
            )}

            {isListening && interimTranscript && (
              <p className="mt-1.5 rounded-lg border border-amber-200 bg-amber-50/70 px-3 py-1.5 text-xs italic text-stone-600">
                Hearing: {interimTranscript}
              </p>
            )}

            {voiceError && (
              <p
                role="alert"
                className="mt-1.5 text-xs font-medium text-red-700"
              >
                {voiceError}
              </p>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
            >
              <svg
                className="mt-0.5 h-4 w-4 shrink-0 text-red-600"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="10" />
                <line x1="12" y1="8" x2="12" y2="12" />
                <line x1="12" y1="16" x2="12.01" y2="16" />
              </svg>
              <span>{error}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
            <p className="text-xs text-stone-500">
              Scales quantities automatically via the Strands{" "}
              <code className="rounded bg-amber-100/80 px-1.5 py-0.5 font-mono text-[11px] text-spice-700">
                scale_portion_factor
              </code>{" "}
              tool.
            </p>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex min-w-[180px] items-center justify-center gap-2 rounded-xl bg-spice-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition-all hover:bg-spice-700 focus:outline-none focus:ring-2 focus:ring-amber-300 disabled:cursor-not-allowed disabled:opacity-70"
            >
              {loading ? (
                <>
                  <svg
                    className="h-4 w-4 animate-spin text-white"
                    viewBox="0 0 24 24"
                    fill="none"
                    aria-hidden="true"
                  >
                    <circle
                      className="opacity-25"
                      cx="12"
                      cy="12"
                      r="10"
                      stroke="currentColor"
                      strokeWidth="4"
                    />
                    <path
                      className="opacity-75"
                      fill="currentColor"
                      d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z"
                    />
                  </svg>
                  Translating...
                </>
              ) : (
                "Translate Recipe"
              )}
            </button>
          </div>
        </form>
      </section>

      {/* Output Section */}
      {recipe && (
        <section
          aria-live="polite"
          className="animate-fade-slide-up mt-10 space-y-8"
        >
          {/* Recipe Header Card */}
          <div className="rounded-3xl border border-amber-200/90 bg-gradient-to-br from-cream-50 to-amber-50/70 p-6 shadow-md shadow-amber-900/5 sm:p-8">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center rounded-full bg-spice-600 px-3 py-1 text-xs font-semibold text-white">
                    {recipe.servings} Servings
                  </span>
                  <span className="inline-flex items-center rounded-full border border-amber-300 bg-white/90 px-3 py-1 text-xs font-medium text-amber-900">
                    {recipe.engine_used}
                  </span>
                </div>
                <h2 className="font-serif text-3xl font-bold text-stone-900 sm:text-4xl">
                  {recipe.dish_name}
                </h2>
                <p className="max-w-2xl text-sm leading-relaxed text-stone-600 sm:text-[15px]">
                  {recipe.prep_summary}
                </p>
              </div>

              <button
                type="button"
                onClick={handleCopyMarkdown}
                className={`inline-flex shrink-0 items-center gap-2 rounded-xl border px-4 py-2.5 text-xs font-semibold transition-all sm:text-sm ${
                  copied
                    ? "border-emerald-300 bg-emerald-50 text-emerald-800"
                    : "border-amber-300 bg-white text-stone-800 shadow-sm hover:border-spice-500 hover:text-spice-700"
                }`}
              >
                {copied ? (
                  <>
                    <svg
                      className="h-4 w-4 text-emerald-600"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.5"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <polyline points="20 6 9 17 4 12" />
                    </svg>
                    Copied Markdown!
                  </>
                ) : (
                  <>
                    <svg
                      className="h-4 w-4"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <rect width="14" height="14" x="8" y="8" rx="2" ry="2" />
                      <path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2" />
                    </svg>
                    Copy Clean Recipe
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Ingredients Mapping Table */}
          <div className="overflow-hidden rounded-3xl border border-amber-200/90 bg-cream-50/95 shadow-sm">
            <div className="border-b border-amber-200/80 bg-cream-100/70 px-6 py-4">
              <h3 className="font-serif text-xl font-semibold text-stone-900">
                Measured Ingredients
              </h3>
              <p className="mt-0.5 text-xs text-stone-600">
                Every informal <em>andaaz</em> phrase mapped to a scaled,
                kitchen-ready measurement.
              </p>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-amber-200/70 bg-amber-50/50 text-[11px] font-bold uppercase tracking-wider text-stone-600">
                    <th className="px-6 py-3">Ingredient</th>
                    <th className="px-4 py-3">Raw Spoken Phrase</th>
                    <th className="px-4 py-3">Exact Quantity</th>
                    <th className="px-6 py-3">Confidence Note</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-amber-100">
                  {recipe.ingredients.map((ing, idx) => (
                    <tr
                      key={`${ing.item}-${idx}`}
                      className="transition-colors hover:bg-amber-50/40"
                    >
                      <td className="px-6 py-3.5 font-medium text-stone-900">
                        {ing.item}
                      </td>
                      <td className="px-4 py-3.5">
                        <span className="inline-block rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-xs italic text-spice-700">
                          &ldquo;{ing.raw_phrase}&rdquo;
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-4 py-3.5">
                        <span className="inline-flex items-center rounded-lg bg-amber-100 px-2.5 py-1 text-xs font-bold text-stone-900">
                          {ing.estimated_amount}
                        </span>
                      </td>
                      <td className="px-6 py-3.5 text-xs leading-relaxed text-stone-600">
                        {ing.confidence_note}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Step-by-Step Guide */}
          <div className="space-y-4">
            <div>
              <h3 className="font-serif text-2xl font-semibold text-stone-900">
                Step-by-Step Guide
              </h3>
              <p className="mt-0.5 text-xs text-stone-600">
                Tap any step&apos;s duration badge to start or pause its
                countdown timer.
              </p>
            </div>

            <div className="space-y-4">
              {recipe.steps.map((step) => (
                <StepCard key={step.step_number} step={step} />
              ))}
            </div>
          </div>

          {/* Nani's Winter Tips */}
          <div className="rounded-3xl border border-amber-300/90 bg-gradient-to-br from-amber-50 to-orange-50/80 p-6 shadow-sm sm:p-7">
            <h3 className="flex items-center gap-2 font-serif text-xl font-semibold text-spice-700">
              <span aria-hidden="true">🫖</span> Nani&apos;s Winter Tips
            </h3>
            <ul className="mt-4 space-y-2.5">
              {recipe.nani_tips.map((tip, idx) => (
                <li
                  key={idx}
                  className="flex items-start gap-2.5 text-sm leading-relaxed text-stone-800"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-spice-500" />
                  <span>{tip}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      )}

      {/* Footer */}
      <footer className="mt-12 border-t border-amber-200/70 pt-6 text-center text-xs text-stone-500">
        Built with warmth by <strong className="text-stone-700">Team ColdStart</strong>{" "}
        for WeMakeDevs &times; AWS Winter Hacks 2026 (Bharat Builds Tour).
      </footer>
    </main>
  );
}
