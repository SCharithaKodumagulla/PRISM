import "./globals.css";
import Link from "next/link";

export const metadata = { title: "PRISM", description: "Polysubstance Risk & Interaction Surveillance" };

const NAV = [
  ["/", "Dashboard"], ["/patients", "Patient View"], ["/interactions", "Interaction Checker"],
  ["/signals", "Signal Database"], ["/emerging", "Emerging Substances"],
  ["/population", "Population Risk"], ["/faers", "FAERS Explorer"], ["/reports", "Reports"],
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <div style={{ display: "flex", minHeight: "100vh" }}>
          <aside style={{ width: 230, background: "#0d1526", borderRight: "1px solid #1e2a44", padding: "1.25rem 1rem" }}>
            <div style={{ fontWeight: 800, fontSize: "1.3rem", color: "#38bdf8" }}>PRISM</div>
            <div style={{ fontSize: ".7rem", color: "#64748b", marginBottom: "1.5rem" }}>
              7-level interaction cascade
            </div>
            <nav style={{ display: "flex", flexDirection: "column", gap: ".25rem" }}>
              {NAV.map(([href, label]) => (
                <Link key={href} href={href}
                  style={{ padding: ".5rem .6rem", borderRadius: 8, color: "#cbd5e1", fontSize: ".9rem" }}>
                  {label}
                </Link>
              ))}
            </nav>
          </aside>
          <main style={{ flex: 1, padding: "1.75rem 2.25rem", maxWidth: 1200 }}>{children}</main>
        </div>
      </body>
    </html>
  );
}
