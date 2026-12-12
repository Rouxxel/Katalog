import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../index.css";
import "../theme.css";
import "../../../sidepanel_template/popup.css";
import SidePanel from "./SidePanel";

const root = document.getElementById("root");
if (!root) throw new Error("Missing side panel root");
createRoot(root).render(<StrictMode><SidePanel /></StrictMode>);
