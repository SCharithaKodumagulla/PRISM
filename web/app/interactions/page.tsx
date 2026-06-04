"use client";
import { useEffect, useState } from "react";
import { get, post, sevColor } from "@/lib/api";
import { Err } from "@/components/Err";

export default function Interactions() {
  const [patients, setPatients] = useState<any[]>([]);
  const [pid, setPid] = useState(14);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { get("/api/patients").then(setPatients).catch(e => setErr(String(e))); }, []);
  const run = () => post(`/api/patients/${pid}/check`).then(setRes).catch(e => setErr(String(e)));
  if (err) return <Err msg={err} />;
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Interaction Checker — 7-level cascade</h1>
      <div style={{ display: "flex", gap: ".75rem", marginBottom: "1rem", alignItems: "center" }}>
        <select value={pid} onChange={e => setPid(+e.target.value)}
          style={{ background: "#111a2e", border: "1px solid #1e2a44", color: "#e2e8f0", padding: ".5rem", borderRadius: 8 }}>
          {patients.map(p => <option key={p.patient_id} value={p.patient_id}>
            #{p.patient_id} — {p.first_name} {p.last_name} ({p.primary_diagnosis})</option>)}
        </select>
        <button onClick={run} style={{ background: "#38bdf8", color: "#06121f", fontWeight: 700, padding: ".5rem 1rem", borderRadius: 8 }}>
          Run comprehensive check
        </button>
      </div>
      {res && <>
        <div className="card" style={{ marginBottom: "1rem", borderColor: sevColor(res.highest_severity) }}>
          Highest severity: <b style={{ color: sevColor(res.highest_severity) }}>{res.highest_severity}</b>
          {" · "}{res.n_interactions} interactions
        </div>
        <IxTable title="Substance ↔ Substance" rows={res.substance_substance} />
        <IxTable title="Substance ↔ Drug" rows={res.substance_drug} />
        <IxTable title="Drug ↔ Drug" rows={res.drug_drug} />
        <div className="card" style={{ marginTop: "1rem" }}>
          <h3>Compound-risk alerts</h3>
          {res.compound_risk_alerts.length === 0 ? <p style={{ color: "#64748b" }}>none</p> :
            res.compound_risk_alerts.map((a: any, i: number) =>
              <div key={i} style={{ marginTop: ".4rem" }}>
                <span className="chip" style={{ background: "#3b1722", color: "#f43f5e" }}>{a.alert_level}</span>{" "}
                <b>{a.pattern_name}</b> — {a.alert_text}</div>)}
        </div>
        <div className="card" style={{ marginTop: "1rem" }}>
          <h3>Auto-queued screenings</h3>
          {[...new Set(res.screening_queue.map((s: any) => s.screening_type))].join(", ") || "none"}
        </div>
      </>}
    </div>
  );
}
function IxTable({ title, rows }: { title: string; rows: any[] }) {
  if (!rows?.length) return null;
  return <div className="card" style={{ marginBottom: "1rem" }}>
    <h3 style={{ marginBottom: ".4rem" }}>{title} ({rows.length})</h3>
    <table className="tbl"><thead><tr><th>A</th><th>B</th><th>Severity</th><th>Levels</th><th>Confidence</th></tr></thead>
      <tbody>{rows.slice(0, 30).map((r, i) => <tr key={i}>
        <td>{r.drug_a}</td><td>{r.drug_b}</td>
        <td><span className="chip" style={{ background: "#1e2a44", color: sevColor(r.severity) }}>{r.severity}</span></td>
        <td>{[...new Set(r.levels_triggered)].join(",")}</td><td>{r.confidence}</td></tr>)}</tbody></table>
  </div>;
}
