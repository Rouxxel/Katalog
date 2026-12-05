export type View = "landing" | "app";

/** Chooses the top-level view: the landing page lives at "/", everything else is the app. */
export function pickView(pathname: string): View {
  return pathname === "/" || pathname === "" ? "landing" : "app";
}
