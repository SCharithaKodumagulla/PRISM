"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";

export default function Signals() {
  const [drug, setDrug] = useState("gabapentin");
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const load = (d: string) => get(`/api/faers/signals?drug=${encodeURIComponent(d)}&limit=50`).then(setRows).catch(e => setErr(String(e)));
  useEffect(() => { load("gabapentin"); }, []);
  if (err) return <Err msg={err} />;
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Signal Database (FAERS disproportionality)</h1>
      <div style={{ display: "flex", gap: ".5rem", marginBottom: "1rem" }}>
        <input value={drug} onChange={e => setDrug(e.target.value)} placeholder="generic drug name"
          style={{ background: "#111a2e", border: "1px solid #1e2a44", color: "#e2e8f0", padding: ".5rem", borderRadius: 8, width: 240 }} />
        <button onClick={() => load(drug)} style={{ background: "#38bdf8", color: "#06121f", fontWeight: 700, padding: ".5rem 1rem", borderRadius: 8 }}>Search</button>
      </div>
      <div className="card">
        <table className="tbl"><thead><tr><th>Adverse event</th><th>ROR</th><th>95% CI</th><th>PRR</th><th>n</th><th>Evidence</th></tr></thead>
          <tbody>{rows.map((r, i) => <tr key={i}>
            <td>{r.adverse_event}</td><td>{r.ror}</td>
            <td>{r.ror_ci_lower}–{r.ror_ci_upper}</td><td>{r.prr}</td><td>{r.case_count}</td>
            <td><span className="chip" style={{ background: "#1e2a44", color: "#38bdf8" }}>{r.evidence_level}</span></td></tr>)}</tbody></table>
        {rows.length === 0 && <p style={{ color: "#64748b" }}>No signals for that drug.</p>}
      </div>
    </div>
  );
}
