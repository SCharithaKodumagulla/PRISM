"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";
import { ScatterChart, Scatter, XAxis, YAxis, Tooltip, ResponsiveContainer, ZAxis } from "recharts";

export default function Faers() {
  const [drug, setDrug] = useState("methadone");
  const [rows, setRows] = useState<any[]>([]);
  const [err, setErr] = useState("");
  const load = (d: string) => get(`/api/faers/signals?drug=${encodeURIComponent(d)}&limit=60`).then(setRows).catch(e => setErr(String(e)));
  useEffect(() => { load("methadone"); }, []);
  if (err) return <Err msg={err} />;
  const pts = rows.map(r => ({ x: Math.log2(r.ror || 1), y: r.case_count, name: r.adverse_event }));
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>FAERS Explorer</h1>
      <div style={{ display: "flex", gap: ".5rem", marginBottom: "1rem" }}>
        <input value={drug} onChange={e => setDrug(e.target.value)}
          style={{ background: "#111a2e", border: "1px solid #1e2a44", color: "#e2e8f0", padding: ".5rem", borderRadius: 8, width: 240 }} />
        <button onClick={() => load(drug)} style={{ background: "#38bdf8", color: "#06121f", fontWeight: 700, padding: ".5rem 1rem", borderRadius: 8 }}>Explore</button>
      </div>
      <div className="card">
        <h3>{drug}: signal strength vs case volume</h3>
        <ResponsiveContainer width="100%" height={380}>
          <ScatterChart>
            <XAxis type="number" dataKey="x" name="log2(ROR)" stroke="#64748b" />
            <YAxis type="number" dataKey="y" name="cases" stroke="#64748b" />
            <ZAxis range={[40, 41]} />
            <Tooltip contentStyle={{ background: "#111a2e", border: "1px solid #1e2a44" }}
              formatter={(v: any, n: any) => [v, n]} labelFormatter={() => ""} />
            <Scatter data={pts} fill="#38bdf8" />
          </ScatterChart>
        </ResponsiveContainer>
        <small style={{ color: "#64748b" }}>{rows.length} signals (ROR ≥ 2). Hover for log2(ROR) and case count.</small>
      </div>
    </div>
  );
}
