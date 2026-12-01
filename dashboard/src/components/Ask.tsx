import { useState } from "react";
import { post } from "../live";

interface Answer {
  answer: string;
  source: string;
  note?: string;
  rejected?: string;
  problems?: string[];
}

const EXAMPLES = ["Can you see me?", "Am I typing?", "Did anyone come in?", "Which sensors are working?"];

/** Ask Pramana a question; it answers only from its current facts. */
export function Ask() {
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);

  const submit = async (q: string) => {
    if (!q.trim()) return;
    setBusy(true);
    setError(null);
    try {
      setAnswer((await post("/api/ask", { question: q })) as Answer);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel ask">
      <h2>
        Ask Pramana <span className="sub">answers only from what it knows, and how</span>
      </h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(question);
        }}
      >
        <input value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask about the room…" aria-label="Question" />
        <button type="submit" className="primary" disabled={busy}>
          {busy ? "Thinking…" : "Ask"}
        </button>
      </form>
      <div className="examples">
        {EXAMPLES.map((q) => (
          <button key={q} type="button" className="break" onClick={() => { setQuestion(q); submit(q); }}>
            {q}
          </button>
        ))}
      </div>
      {error && <div className="error">{error}</div>}
      {answer && (
        <div className="answer">
          <p>{answer.answer}</p>
          <span className="tag">
            {answer.source === "facts" ? "from the facts' statements" : `from ${answer.source}, checked against the facts`}
          </span>
          {answer.rejected && (
            <details>
              <summary>A model answer was blocked</summary>
              <p className="muted">“{answer.rejected}”</p>
              <p className="muted">{answer.problems?.join("; ")}</p>
            </details>
          )}
          {answer.note && <span className="tag">{answer.note}</span>}
        </div>
      )}
    </section>
  );
}
