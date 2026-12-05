import { useCallback, useEffect, useReducer, useRef } from "react";
import { ApiError, jobEventsUrl, startJob } from "../api/client";
import {
  applyJobEvent,
  attachJobStream,
  initialJobState,
  type JobState,
} from "../api/sse";
import type { IntakeRequest, JobEvent, LibraryCard, StepEvent } from "../api/types";

type Action = { type: "reset" } | { type: "begin" } | { type: "event"; event: JobEvent };

function reducer(state: JobState, action: Action): JobState {
  switch (action.type) {
    case "reset":
      return initialJobState;
    case "begin":
      return { ...initialJobState, status: "running" };
    case "event":
      return applyJobEvent(state, action.event);
  }
}

export interface UseJob {
  status: JobState["status"];
  steps: StepEvent[];
  card: LibraryCard | null;
  error: string | null;
  start(req: IntakeRequest): Promise<void>;
  reset(): void;
}

export function useJob(): UseJob {
  const [state, dispatch] = useReducer(reducer, initialJobState);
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
    dispatch({ type: "reset" });
  }, [stop]);

  const start = useCallback(
    async (req: IntakeRequest) => {
      stop();
      const id = runId.current;
      dispatch({ type: "begin" });
      try {
        const jobId = await startJob(req);
        if (id !== runId.current) return;
        const source = new EventSource(jobEventsUrl(jobId));
        detach.current = attachJobStream(source, (event) => dispatch({ type: "event", event }));
      } catch (err) {
        if (id !== runId.current) return;
        const message = err instanceof ApiError || err instanceof Error ? err.message : "Request failed";
        dispatch({ type: "event", event: { type: "error", data: { message } } });
      }
    },
    [stop],
  );

  return { ...state, start, reset };
}
