import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api/client";
import type { Health } from "./api/types";
import { DraftList } from "./components/DraftList";
import { DraftView } from "./components/DraftView";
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

  useEffect(() => {
    api.health().then(setHealth, () => setHealth(null));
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
      <main>
        {route.name === "list" && <DraftList />}
        {route.name === "draft" && <DraftView key={route.id} id={route.id} />}
        {route.name === "settings" && <SettingsPage document={route.document} />}
        {route.name === "notFound" && (
          <div className="notice error" role="alert">
            <strong>Page not found.</strong> <a href="/">Back to drafts</a>
          </div>
        )}
      </main>
    </AppInfoContext.Provider>
  );
}
