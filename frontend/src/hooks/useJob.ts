import { useCallback, useEffect, useRef, useState } from "react";
import { jobEventsUrl, startFollowup, startJob } from "../api/client";
import { applyJobEvent, attachJobStream, initialJobState } from "../api/sse";
import type { FollowupRequest, FollowupResponse, IntakeRequest } from "../api/types";

export function useJob() {
  const [state, setState] = useState(initialJobState);
  const [decision, setDecision] = useState<"clarify" | "new_book" | null>(null);
  const detach = useRef<(() => void) | null>(null);
  const runId = useRef(0);
  const stop = useCallback(() => {
    runId.current += 1;
    detach.current?.();
    detach.current = null;
  }, []);
  useEffect(() => stop, [stop]);
  const reset = useCallback(() => {
    stop();
    setState(initialJobState);
    setDecision(null);
  }, [stop]);
  const run = useCallback(async (submit: () => Promise<FollowupResponse>) => {
    stop();
    const id = runId.current;
    setDecision(null);
    setState({ ...initialJobState, status: "running" });
    try {
      const response = await submit();
      if (id !== runId.current) return;
      if ("decision" in response) {
        setState(initialJobState);
        setDecision(response.decision);
        return;
      }
      const source = new EventSource(jobEventsUrl(response.job_id));
      detach.current = attachJobStream(source, (event) => {
        if (id === runId.current) setState((prev) => applyJobEvent(prev, event));
      });
    } catch (err) {
      if (id === runId.current) setState({ ...initialJobState, status: "error",
        error: err instanceof Error ? err.message : "Request failed" });
    }
  }, [stop]);

  const start = useCallback((req: IntakeRequest) =>
    run(async () => ({ job_id: await startJob(req) })), [run]);
  const followup = useCallback((parent: string, req: FollowupRequest) =>
    run(() => startFollowup(parent, req)), [run]);
  return { ...state, decision, start, followup, reset };
}
