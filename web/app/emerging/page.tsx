"use client";
import { useEffect, useState } from "react";
import { get } from "@/lib/api";
import { Err } from "@/components/Err";

export default function Emerging() {
  const [subs, setSubs] = useState<any[]>([]);
  const [ssi, setSsi] = useState<any[]>([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    get("/api/novel_substances").then(setSubs).catch(e => setErr(String(e)));
    get("/api/substance_interactions").then(setSsi).catch(() => {});
  }, []);
  if (err) return <Err msg={err} />;
  return (
    <div>
      <h1 style={{ fontSize: "1.6rem", fontWeight: 700, marginBottom: "1rem" }}>Emerging Substance Tracker</h1>
      <div className="card" style={{ marginBottom: "1.25rem" }}>
        <h3>Novel substances registry</h3>
        <table className="tbl"><thead><tr><th>Substance</th><th>Class</th><th>Known dangers</th><th>DEA</th><th>Status</th></tr></thead>
          <tbody>{subs.map((s, i) => <tr key={i}>
            <td>{s.substance_name}</td><td>{s.substance_class}</td><td>{s.known_dangers}</td>
            <td>{s.dea_schedule}</td><td>{s.status}</td></tr>)}</tbody></table>
        {subs.length === 0 && <p style={{ color: "#64748b" }}>Registry empty — populate novel_substances.</p>}
      </div>
      <div className="card">
        <h3>Curated substance-substance danger rules</h3>
        <table className="tbl"><thead><tr><th>A</th><th>B</th><th>Severity</th><th>Syndrome</th><th>Black box</th></tr></thead>
          <tbody>{ssi.map((s, i) => <tr key={i}>
            <td>{s.substance_a}</td><td>{s.substance_b}</td>
            <td style={{ color: s.severity === "life_threatening" ? "#f43f5e" : "#fb923c" }}>{s.severity}</td>
            <td>{s.named_syndrome || "—"}</td><td>{s.fda_black_box ? "⚠︎ yes" : "no"}</td></tr>)}</tbody></table>
      </div>
    </div>
  );
}
