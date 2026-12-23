import { NavLink, Outlet } from "react-router-dom";
import { setApiKey } from "../api/client";

const links = [
  { to: "/", label: "Overview" },
  { to: "/requests", label: "Requests" },
  { to: "/unmatched", label: "Catalog gaps" },
  { to: "/try", label: "Try it" },
];

export default function Layout({ onSignOut }: { onSignOut: () => void }) {
  return (
    <div className="layout">
      <header className="topbar">
        <div className="brand">
          Merchant Match<span>enrichment dashboard</span>
        </div>
        <nav className="nav">
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} end={l.to === "/"}>
              {l.label}
            </NavLink>
          ))}
        </nav>
        <button
          className="btn btn-sm"
          title="Forget the stored API key"
          onClick={() => {
            setApiKey(null);
            onSignOut();
          }}
        >
          Change key
        </button>
      </header>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
