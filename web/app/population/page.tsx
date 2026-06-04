"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

export default function Population() {
  const [rows, setRows] = useState<any[]>([]);
  const [outcome, setOutcome] = useState("AMI");
  const [err, setErr] = useState("");
  const load = (o: string) => get(`/api/nsduh/high_risk?outcome=${o}&top=12`).then(setRows).catch(e => setErr(String(e)));
  useEffect(() => { load("AMI"); }, []);
  if (err) return <Err msg={err} />;
  const data = rows.map(r => ({ name: `${r.profile_description.slice(0, 22)} (${r.age_group})`, p: +(r.predicted_probability * 100).toFixed(1) }));
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Population Risk (NSDUH 2020–2024)</h1>
      <div style={{ marginBottom: "1rem" }}>
        {["AMI", "SMI", "MDE"].map(o => <button key={o} onClick={() => { setOutcome(o); load(o); }}
          style={{ marginRight: ".5rem", background: outcome === o ? "#38bdf8" : "#111a2e", color: outcome === o ? "#06121f" : "#cbd5e1",
            border: "1px solid #1e2a44", padding: ".4rem .8rem", borderRadius: 8, fontWeight: 600 }}>{o}</button>)}
      </div>
      <div className="card">
        <h3>Highest predicted-{outcome} demographic × substance profiles (%)</h3>
        <ResponsiveContainer width="100%" height={420}>
          <BarChart data={data} layout="vertical" margin={{ left: 180 }}>
            <XAxis type="number" stroke="#64748b" /><YAxis type="category" dataKey="name" stroke="#94a3b8" width={180} fontSize={11} />
            <Tooltip contentStyle={{ background: "#111a2e", border: "1px solid #1e2a44" }} />
            <Bar dataKey="p" fill="#38bdf8" />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
