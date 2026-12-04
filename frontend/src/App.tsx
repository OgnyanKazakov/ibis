import { createContext, useContext, useEffect, useState } from "react";
import { api, NetworkError } from "./api/client";
import type { Health } from "./api/types";
import { DraftList } from "./components/DraftList";
import { DraftView } from "./components/DraftView";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { SettingsPage } from "./components/SettingsPage";
import { navigate, parseRoute, settingsPath, usePath } from "./router";

interface AppInfo {
  /** null until loaded, or when the health check failed. */
  health: Health | null;
  jiraConfigured: boolean;
}

const AppInfoContext = createContext<AppInfo>({ health: null, jiraConfigured: false });
export const useAppInfo = () => useContext(AppInfoContext);

export function App() {
  const route = parseRoute(usePath());
  const [health, setHealth] = useState<Health | null>(null);
  const [unreachable, setUnreachable] = useState(false);

  const checkHealth = () =>
    api.health().then(
      (h) => {
        setHealth(h);
        setUnreachable(false);
      },
      (e: unknown) => {
        setHealth(null);
        setUnreachable(e instanceof NetworkError);
      },
    );

  useEffect(() => {
    void checkHealth();
  }, []);

  return (
    <AppInfoContext.Provider value={{ health, jiraConfigured: Boolean(health?.jira_flavor) }}>
      <header className="app-header">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            navigate("/");
          }}
        >
          <h1>Spec-to-Backlog</h1>
        </a>
        <nav aria-label="Main" className="main-nav">
          <a
            href="/"
            onClick={(e) => {
              e.preventDefault();
              navigate("/");
            }}
          >
            Drafts
          </a>
          <a
            href={settingsPath()}
            aria-current={route.name === "settings" ? "page" : undefined}
            onClick={(e) => {
              e.preventDefault();
              navigate(settingsPath());
            }}
          >
            Settings
          </a>
        </nav>
        {health && (
          <span className="env">
            Model: {health.model ?? health.llm_provider} · Jira: {health.jira_flavor ?? "not configured"}
          </span>
        )}
      </header>
      {unreachable && (
        <div className="notice error banner" role="alert" aria-label="Backend unreachable">
          <strong>Cannot reach the backend.</strong> Check that the service is running.{" "}
          <button type="button" onClick={() => void checkHealth()}>
            Retry
          </button>
        </div>
      )}
      <main>
        <ErrorBoundary key={`${route.name}-${"id" in route ? route.id : ""}`}>
        {route.name === "list" && <DraftList />}
        {route.name === "draft" && <DraftView key={route.id} id={route.id} />}
        {route.name === "settings" && <SettingsPage document={route.document} />}
        {route.name === "notFound" && (
          <div className="notice error" role="alert">
            <strong>Page not found.</strong> <a href="/">Back to drafts</a>
          </div>
        )}
        </ErrorBoundary>
      </main>
    </AppInfoContext.Provider>
  );
}
