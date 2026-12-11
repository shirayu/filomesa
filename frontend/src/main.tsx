import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.tsx";
import "katex/dist/katex.min.css";
import "./index.css";
import { DOM_IDS } from "@/constants/cache";
import "@/lib/i18n";

ReactDOM.createRoot(document.getElementById(DOM_IDS.ROOT)!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
