import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import App from "./App.tsx";
import Landing from "./landing/Landing.tsx";
import { pickView } from "./pickView.ts";

const root = document.getElementById("root");
if (!root) {
  throw new Error("Root element #root not found");
}

createRoot(root).render(
  <StrictMode>{pickView(window.location.pathname) === "landing" ? <Landing /> : <App />}</StrictMode>,
);
