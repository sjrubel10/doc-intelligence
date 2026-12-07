import React from "react";
import { render } from "@testing-library/react";
import { ToastProvider } from "../ui.jsx";

/** Render with the app-wide providers. */
export const renderApp = (ui) => render(<ToastProvider>{ui}</ToastProvider>);
