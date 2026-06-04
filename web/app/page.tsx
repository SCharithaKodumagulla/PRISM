"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";

export default function Dashboard() {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { get("/api/dashboard").then(setD).catch(e => setErr(String(e))); }, []);
  if (err) return <Err msg={err} />;
  if (!d) return <p>Loading…</p>;
  const sev = Object.entries(d.severity_distribution || {}).map(([k, v]) => ({ name: k, v }));
  const COLORS: any = { life_threatening: "#f43f5e", major: "#fb923c", moderate: "#fbbf24", minor: "#34d399" };
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Dashboard</h1>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: "1rem", marginBottom: "1.5rem" }}>
        <Stat label="Patients" value={d.patients} />
        <Stat label="FAERS signals" value={d.faers_signals?.toLocaleString()} />
        <Stat label="Substance-substance rules" value={d.substance_substance_interactions} />
        <Stat label="Life-threatening flags" value={d.severity_distribution?.life_threatening ?? 0} accent="#f43f5e" />
      </div>
      <div className="card" style={{ marginBottom: "1.5rem" }}>
        <h3 style={{ marginBottom: ".5rem" }}>Cascade severity distribution</h3>
        <ResponsiveContainer width="100%" height={240}>
          <BarChart data={sev}>
            <XAxis dataKey="name" stroke="#64748b" /><YAxis stroke="#64748b" />
            <Tooltip contentStyle={{ background: "#111a2e", border: "1px solid #1e2a44" }} />
            <Bar dataKey="v">{sev.map((s: any, i) => <Cell key={i} fill={COLORS[s.name] || "#38bdf8"} />)}</Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="card">
        <h3 style={{ marginBottom: ".5rem" }}>Compound-risk alert patterns</h3>
        <table className="tbl"><thead><tr><th>Pattern</th><th>Count</th></tr></thead>
          <tbody>{(d.compound_alert_counts || []).map((a: any, i: number) =>
            <tr key={i}><td>{a.pattern_name}</td><td>{a.c}</td></tr>)}</tbody></table>
      </div>
    </div>
  );
}
function Stat({ label, value, accent }: any) {
  return <div className="card"><div style={{ color: "#94a3b8", fontSize: ".8rem" }}>{label}</div>
    <div style={{ fontSize: "1.8rem", fontWeight: 700, color: accent || "#e2e8f0" }}>{value}</div></div>;
}
