import { ReactNode, useState, useEffect, useRef } from "react";
import { NavLink, useLocation } from "react-router-dom";

import { Icon } from "./Icon";

const links = [
  ["/", "New research", "new"],
  ["/history", "Saved research", "history"],
  ["/watchlists", "Watchlists", "watch"],
  ["/calendar", "Calendar", "calendar"],
  ["/compare", "Compare", "compare"],
  ["/portfolio", "Portfolio context", "portfolio"],
  ["/settings", "Settings", "settings"],
] as const;

export function Navigation() {
  const { pathname } = useLocation();
  const [open, setOpen] = useState(false);
  const toggle = useRef<HTMLButtonElement>(null);
  const page =
    links.find(([to]) => pathname === to || pathname.startsWith(to + "/"))?.[1] ??
    (pathname.endsWith("/forecast")
      ? "Forecast"
      : pathname.endsWith("/changes")
        ? "Changes"
        : "Research run");
  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <nav
        aria-label="Primary navigation"
        onKeyDown={(e) => {
          if (e.key === "Escape" && open) {
            setOpen(false);
            toggle.current?.focus();
          }
        }}
      >
        <div className="brand-row">
          <NavLink to="/" end className="brand" onClick={() => setOpen(false)}>
            <svg width="32" height="32" viewBox="0 0 32 32" fill="currentColor" aria-hidden="true">
              <path d="M2 27V16l6-4v15zm10 0V10l6-4v21zm10 0V6l6-4v25z" />
            </svg>
            Financial AI
          </NavLink>
          <button
            ref={toggle}
            type="button"
            className="menu-toggle secondary"
            aria-label="Navigation menu"
            aria-expanded={open}
            aria-controls="workspace-links"
            onClick={() => setOpen(!open)}
          >
            <Icon name={open ? "close" : "menu"} />
          </button>
        </div>
        <div id="workspace-links" className={open ? "nav-links open" : "nav-links"}>
          <span className="eyebrow">Workspace</span>
          {links.map(([to, label, icon]) => (
            <NavLink key={to} to={to} onClick={() => setOpen(false)}>
              <Icon name={icon} />
              {label}
            </NavLink>
          ))}
          <a href="/docs">
            <Icon name="docs" />
            API docs <span aria-hidden="true">↗</span>
          </a>
        </div>
      </nav>
      <header className="workspace-bar">
        <span>
          <Icon name="panel" /> Workspace <span aria-hidden="true">/</span> <strong>{page}</strong>
        </span>
        <span>
          <Icon name="calendar" />
          {new Date().toLocaleDateString("en-US", {
            weekday: "short",
            month: "short",
            day: "numeric",
            year: "numeric",
          })}
        </span>
      </header>
    </>
  );
}

/** Announce client-side navigation without stealing focus on data refreshes. */
export function RouteAccessibility() {
  const { pathname } = useLocation();
  const previous = useRef(pathname);
  useEffect(() => {
    let focusPending = previous.current !== pathname;
    let focusedMain: HTMLElement | null = null;
    previous.current = pathname;
    const update = () => {
      const main = document.querySelector<HTMLElement>("main");
      const heading = main?.querySelector<HTMLElement>("h1");
      document.title = `${heading?.textContent ?? "Research"} · Financial AI`;
      const replacedLoadingMain =
        focusedMain && !focusedMain.isConnected && document.activeElement === document.body;
      if ((focusPending || replacedLoadingMain) && main) {
        // Focus the landmark immediately, including loading/error routes.
        main.focus();
        focusedMain = main;
        focusPending = false;
      }
    };
    update();
    const observer = new MutationObserver(update);
    observer.observe(document.getElementById("root") ?? document.body, {
      childList: true,
      subtree: true,
    });
    return () => observer.disconnect();
  }, [pathname]);
  return null;
}

export function EvidenceDialog({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const element = dialog.current!;
    const trigger = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    // jsdom has no dialog implementation; browsers use native modal inertness.
    if (element.showModal) element.showModal();
    else element.setAttribute("open", "");
    element.querySelector<HTMLButtonElement>("button")?.focus();
    return () => {
      if (element.close) element.close();
      document.body.style.overflow = overflow;
      if (trigger?.isConnected) trigger.focus();
    };
  }, []);
  return (
    <dialog
      ref={dialog}
      className="drawer"
      aria-label={title}
      aria-modal="true"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          onClose();
        }
        if (e.key !== "Tab") return;
        const controls = [
          ...e.currentTarget.querySelectorAll<HTMLElement>(
            'a[href], button:not(:disabled), [tabindex="0"]',
          ),
        ];
        const first = controls[0],
          last = controls.at(-1);
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }}
    >
      <button className="secondary close" onClick={onClose}>
        Close
      </button>
      <h2>{title}</h2>
      {children}
    </dialog>
  );
}
