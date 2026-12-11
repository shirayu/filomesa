import React from "react";
import ReactDOM from "react-dom/client";
import "@/lib/i18n";
import "./index.css";
import { consumeSetupClaimFromLocation } from "./setup/claim";
import { SetupApp } from "./setup/SetupApp";

const initialClaim = consumeSetupClaimFromLocation();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <SetupApp initialClaim={initialClaim} />
  </React.StrictMode>,
);
