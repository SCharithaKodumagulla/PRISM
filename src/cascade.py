"""PRISM 7-level interaction cascade engine (Path 3 core).

Every interaction is evaluated through up to 7 evidence levels; multi-level confirmation
raises confidence. Three checks are run: drug-drug, substance-drug, and -- the Case-14 fix
-- substance-substance (which previously returned ZERO for the #1 overdose combination,
opioid+benzodiazepine). Curated/local levels (L1 KB, L3 CYP, L4 pharmacodynamic stacks,
L5 class combos, L6 FAERS) work offline; live levels (L2 OpenFDA label, L7 DrugBank/
RxNav) are pluggable hooks with graceful fallback so the engine is fully testable without
network or database.

Severity ranking: life_threatening > major > moderate > minor.
This engine surfaces evidence; it never prescribes or advises (clinician-facing only).
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from itertools import combinations
from typing import Callable

SEV_RANK = {"life_threatening": 4, "major": 3, "moderate": 2, "minor": 1, "none": 0}
CONF_BY_LEVELS = {0: "none", 1: "low", 2: "moderate", 3: "high", 4: "very_high"}


def _conf(n_levels: int) -> str:
    return CONF_BY_LEVELS.get(min(n_levels, 4), "very_high")


def worse(a: str, b: str) -> str:
    return a if SEV_RANK.get(a, 0) >= SEV_RANK.get(b, 0) else b


# ---------------------------------------------------------------------------
# Pharmacologic class membership (proxy matching: heroin->opioid, etc.)
# ---------------------------------------------------------------------------
DRUG_CLASS = {
    "opioid": {"buprenorphine", "methadone", "morphine", "oxycodone", "hydrocodone",
               "fentanyl", "codeine", "tramadol", "hydromorphone", "oxymorphone"},
    "benzodiazepine": {"alprazolam", "clonazepam", "diazepam", "lorazepam",
                       "temazepam", "midazolam", "chlordiazepoxide"},
    "ssri": {"sertraline", "fluoxetine", "paroxetine", "citalopram", "escitalopram"},
    "snri": {"venlafaxine", "duloxetine", "desvenlafaxine"},
    "gabapentinoid": {"gabapentin", "pregabalin"},
    "antipsychotic": {"quetiapine", "olanzapine", "risperidone", "aripiprazole",
                      "haloperidol", "ziprasidone"},
    "z_drug": {"zolpidem", "zaleplon", "eszopiclone"},
    "stimulant_rx": {"methylphenidate", "amphetamine", "lisdexamfetamine"},
    "maoi": {"phenelzine", "tranylcypromine", "selegiline", "isocarboxazid"},
    "beta_blocker": {"propranolol", "metoprolol", "atenolol", "carvedilol"},
    "tca": {"amitriptyline", "nortriptyline", "imipramine", "doxepin"},
    "mood_stabilizer": {"lithium", "valproate", "lamotrigine", "carbamazepine"},
    "other_sedative": {"trazodone", "mirtazapine", "hydroxyzine"},
}
# illicit/other substances -> proxy pharmacologic class
SUBSTANCE_CLASS = {
    "alcohol": {"cns_depressant"},
    "heroin": {"opioid", "cns_depressant"},
    "illicit_fentanyl": {"opioid", "cns_depressant"},
    "nitazenes": {"opioid", "cns_depressant"},
    "kratom": {"opioid"},
    "cocaine": {"stimulant"},
    "methamphetamine": {"stimulant"},
    "mdma": {"stimulant", "serotonergic"},
    "cannabis": {"cns_depressant_mild"},
    "ghb": {"cns_depressant"},
    "xylazine": {"cns_depressant"},
    "designer_benzodiazepines": {"benzodiazepine", "cns_depressant"},
    "tianeptine": {"opioid"},
    "phenibut": {"cns_depressant"},
    "pcp": {"dissociative"},
    # PRISM substance_use vocabulary (plural / category aliases)
    "opioids": {"opioid", "cns_depressant"},
    "benzodiazepines": {"benzodiazepine", "cns_depressant"},
    "unspecified_stimulant": {"stimulant"},
    "inhalants": {"cns_depressant"},
    "psilocybin": {"hallucinogen"},
    "nicotine": set(),
}
# pharmacodynamic stacks (L4): class -> which property it contributes
PD_PROPERTY = {
    "cns_depression": {"opioid", "benzodiazepine", "z_drug", "alcohol", "cns_depressant",
                       "gabapentinoid", "other_sedative", "barbiturate"},
    "serotonergic": {"ssri", "snri", "maoi", "tca", "tramadol", "serotonergic"},
    "qtc": {"antipsychotic", "methadone", "ssri", "tca"},
    "anticholinergic": {"tca", "antipsychotic", "other_sedative"},
    "seizure_threshold": {"bupropion", "tramadol", "antipsychotic"},
    "serotonergic_drugs": {"sertraline", "fluoxetine", "paroxetine", "citalopram",
                           "escitalopram", "venlafaxine", "duloxetine", "tramadol"},
}
CYP = {  # L3: strong inhibitors / substrates (illustrative, extensible)
    "2D6": {"inhibitors": {"bupropion", "fluoxetine", "paroxetine"},
            "substrates": {"metoprolol", "propranolol", "risperidone", "tramadol",
                           "codeine", "venlafaxine"}},
    "3A4": {"inhibitors": {"fluvoxamine", "ketoconazole", "clarithromycin"},
            "substrates": {"alprazolam", "midazolam", "buprenorphine", "methadone",
                           "quetiapine"}},
}


def classes_of(name: str) -> set[str]:
    n = (name or "").strip().lower()
    cls = set()
    for c, members in DRUG_CLASS.items():
        if n in members:
            cls.add(c)
    cls |= SUBSTANCE_CLASS.get(n, set())
    cls.add(n)  # the name itself, for direct matches
    return cls


def _props(name: str) -> set[str]:
    cls = classes_of(name)
    props = set()
    for prop, contributors in PD_PROPERTY.items():
        if cls & contributors or name.lower() in contributors:
            props.add(prop)
    return props


# ---------------------------------------------------------------------------
# Substance-substance knowledge base (L1 curated)  -- the Case-14 fix
# Keyed by frozenset of proxy classes/names.
# ---------------------------------------------------------------------------
@dataclass
class KBRule:
    severity: str
    mechanism: str
    clinical_effect: str
    black_box: bool = False
    syndrome: str = ""

SUBSTANCE_SUBSTANCE_KB = [
    (("opioid", "benzodiazepine"), KBRule("life_threatening",
        "Additive CNS/respiratory depression", "Respiratory depression, coma, death",
        True, "Opioid-benzodiazepine overdose")),
    (("opioid", "cns_depressant"), KBRule("life_threatening",
        "Additive CNS/respiratory depression", "Respiratory depression, coma, death",
        True)),
    (("alcohol", "opioid"), KBRule("life_threatening",
        "Additive respiratory depression", "Respiratory depression, coma, death", True)),
    (("alcohol", "benzodiazepine"), KBRule("major",
        "Additive CNS/respiratory depression", "Respiratory depression, oversedation")),
    (("cocaine", "alcohol"), KBRule("major",
        "Hepatic transesterification -> cocaethylene", "Cardiotoxicity, sudden cardiac death",
        False, "Cocaethylene formation")),
    (("cocaine", "opioid"), KBRule("major",
        "Mixed stimulant+depressant ('speedball')", "Cardiovascular collapse, "
        "respiratory depression on stimulant offset", False, "Speedball")),
    (("benzodiazepine", "benzodiazepine"), KBRule("major",
        "Compounded GABAergic depression", "Compounded respiratory depression")),
    (("opioid", "opioid"), KBRule("major",
        "Compounded mu-opioid agonism", "Compounded overdose risk")),
    (("stimulant", "cns_depressant"), KBRule("major",
        "Opposing cardiovascular effects", "Cardiovascular instability, arrhythmia")),
    (("alcohol", "ghb"), KBRule("life_threatening",
        "Additive CNS depression", "Respiratory arrest", True)),
    (("methamphetamine", "ghb"), KBRule("major",
        "Sympathetic surge + CNS depression", "Hyperthermia, cardiovascular instability")),
]


def _kb_match(props_a: set[str], props_b: set[str]) -> KBRule | None:
    best = None
    for (ka, kb), rule in SUBSTANCE_SUBSTANCE_KB:
        if (ka in props_a and kb in props_b) or (ka in props_b and kb in props_a):
            if best is None or SEV_RANK[rule.severity] > SEV_RANK[best.severity]:
                best = rule
    return best


@dataclass
class Interaction:
    drug_a: str
    drug_b: str
    type: str
    severity: str
    levels_triggered: list[int] = field(default_factory=list)
    sources: dict = field(default_factory=dict)
    confidence: str = "none"
    confidence_reason: str = ""

    def finalize(self):
        n = len(set(self.levels_triggered))
        self.confidence = _conf(n)
        self.confidence_reason = f"confirmed across {n} cascade level(s)"
        return self


# ---------------------------------------------------------------------------
# The cascade engine
# ---------------------------------------------------------------------------
class CascadeEngine:
    def __init__(self, faers_lookup: Callable[[str, str], dict] | None = None,
                 openfda_lookup: Callable[[str, str], dict] | None = None,
                 drugbank_lookup: Callable[[str, str], dict] | None = None,
                 known_interaction_lookup: Callable[[str, str], dict] | None = None):
        # pluggable hooks; default offline -> return None
        self.faers = faers_lookup or (lambda a, b: None)
        self.openfda = openfda_lookup or (lambda a, b: None)
        self.drugbank = drugbank_lookup or (lambda a, b: None)
        self.known = known_interaction_lookup or (lambda a, b: None)

    # ---- the three checks ----
    def _evaluate_pair(self, a: str, b: str, kind: str) -> Interaction | None:
        ix = Interaction(a, b, kind, "none")
        ca, cb = classes_of(a), classes_of(b)
        pa, pb = _props(a), _props(b)

        # L1 curated KB (substance-substance + class-level depressant/serotonergic rules)
        rule = _kb_match(ca | {a.lower()}, cb | {b.lower()})
        if rule:
            ix.severity = worse(ix.severity, rule.severity)
            ix.levels_triggered.append(1)
            ix.sources["L1_curated_kb"] = {"severity": rule.severity,
                "mechanism": rule.mechanism, "clinical_effect": rule.clinical_effect,
                "fda_black_box": rule.black_box, "named_syndrome": rule.syndrome}

        # L2 FDA label (pluggable)
        if (lbl := self.openfda(a, b)):
            ix.severity = worse(ix.severity, lbl.get("severity", "moderate"))
            ix.levels_triggered.append(2)
            ix.sources["L2_fda_label"] = lbl

        # L3 CYP enzyme interactions
        if (cyp := self._cyp_interaction(a, b)):
            ix.severity = worse(ix.severity, cyp["severity"])
            ix.levels_triggered.append(3)
            ix.sources["L3_cyp_table"] = cyp

        # L4 pharmacodynamic stacking
        shared = pa & pb
        if shared:
            sev = "major" if "cns_depression" in shared or "serotonergic" in shared else "moderate"
            ix.severity = worse(ix.severity, sev)
            ix.levels_triggered.append(4)
            ix.sources["L4_pharmacodynamic"] = {"severity": sev,
                "overlapping_properties": sorted(shared)}

        # L5 pharmacological class combinations
        if (cc := self._class_combo(ca, cb)):
            ix.severity = worse(ix.severity, cc["severity"])
            ix.levels_triggered.append(5)
            ix.sources["L5_class_combo"] = cc

        # L6 FAERS signal DB (Path 2 output, pluggable)
        if (f := self.faers(a, b)):
            ix.severity = worse(ix.severity, f.get("severity", "moderate"))
            ix.levels_triggered.append(6)
            ix.sources["L6_faers"] = f

        # L7 DrugBank DDI + transporters (pluggable)
        if (d := self.drugbank(a, b)):
            ix.severity = worse(ix.severity, d.get("severity", "moderate"))
            ix.levels_triggered.append(7)
            ix.sources["L7_drugbank"] = d

        return ix.finalize() if ix.levels_triggered else None

    def _cyp_interaction(self, a, b):
        for enz, d in CYP.items():
            for x, y in ((a, b), (b, a)):
                if x.lower() in d["inhibitors"] and y.lower() in d["substrates"]:
                    return {"severity": "major", "enzyme": f"CYP{enz}",
                            "detail": f"{x} inhibits CYP{enz}; {y} is a substrate"}
        return None

    def _class_combo(self, ca, cb):
        combos = [
            ({"maoi"}, {"ssri", "snri", "tca"}, "life_threatening",
             "MAOI + serotonergic -> serotonin syndrome"),
            ({"beta_blocker"}, {"stimulant", "stimulant_rx"}, "major",
             "Beta-blocker + stimulant -> unopposed alpha / hypertensive crisis"),
            ({"opioid"}, {"benzodiazepine"}, "life_threatening",
             "Opioid + benzodiazepine (FDA black box)"),
        ]
        for x, y, sev, detail in combos:
            if (ca & x and cb & y) or (cb & x and ca & y):
                return {"severity": sev, "detail": detail}
        return None

    @staticmethod
    def _unique(names: list[str]) -> list[str]:
        """Case-insensitively de-duplicate an agent list, preserving order.

        Real medication lists contain duplicates - the same drug recorded twice, or a
        generic and its brand resolving to one ingredient. Without this, combinations()
        emits self-pairs such as (haloperidol, haloperidol), which then match the
        pharmacodynamic-stacking rules at Level 4 and are reported as a genuine
        interaction. A drug does not interact with itself.
        """
        seen, out = set(), []
        for n in names:
            key = (n or "").strip().lower()
            if key and key not in seen:
                seen.add(key)
                out.append(n)
        return out

    def check_drug_drug(self, meds: list[str]) -> list[Interaction]:
        out = []
        for a, b in combinations(self._unique(meds), 2):
            if (ix := self._evaluate_pair(a, b, "drug-drug")):
                out.append(ix)
        return out

    def check_substance_drug(self, substances: list[str], meds: list[str]):
        out = []
        for s in self._unique(substances):
            for m in self._unique(meds):
                if (ix := self._evaluate_pair(s, m, "substance-drug")):
                    out.append(ix)
        return out

    def check_substance_substance(self, substances: list[str]):
        out = []
        for a, b in combinations(self._unique(substances), 2):
            if (ix := self._evaluate_pair(a, b, "substance-substance")):
                out.append(ix)
        return out

    # ---- compound risk synthesis ----
    def compound_risk(self, meds, substances, diagnosis="", age=None):
        alerts = []
        all_agents = [(m, "med") for m in meds] + [(s, "substance") for s in substances]
        depressants = [n for n, _ in all_agents if "cns_depression" in _props(n)]
        if len(depressants) >= 3:
            alerts.append(("triple_cns_depression", "critical",
                f"{len(depressants)} concurrent CNS depressants -> additive respiratory "
                f"depression", depressants))
        opioids = [n for n, _ in all_agents if "opioid" in classes_of(n)]
        if opioids:
            alerts.append(("naloxone_candidacy", "high",
                "Active opioid exposure -> naloxone co-prescription candidate", opioids))
            if len([n for n, _ in all_agents if "cns_depression" in _props(n)]) >= 2:
                alerts.append(("opioid_polysubstance_stack", "critical",
                    "Opioid + additional CNS depressant(s)", opioids + depressants))
        if "cocaine" in [s.lower() for s in substances] and \
           "alcohol" in [s.lower() for s in substances]:
            alerts.append(("cocaethylene_risk", "high",
                "Cocaine + alcohol -> cocaethylene (cardiotoxic metabolite)",
                ["cocaine", "alcohol"]))
        gaba = [n for n, _ in all_agents if "gabapentinoid" in classes_of(n)]
        if gaba and (opioids or any("benzodiazepine" in classes_of(s) for s in substances)):
            alerts.append(("abuse_potential_in_sud", "moderate",
                "Gabapentinoid in the context of opioid/benzo use disorder", gaba))
        if age is not None and age >= 65:
            beers = [n for n, _ in all_agents
                     if classes_of(n) & {"benzodiazepine", "z_drug", "tca"}
                     or "anticholinergic" in _props(n)]
            if beers:
                alerts.append(("beers_criteria", "high",
                    "Age >=65 with Beers-listed agent(s) (benzo/anticholinergic/sedative)",
                    beers))
        dx = (diagnosis or "").lower()
        if "pregnan" in dx:
            terat = [n for n, _ in all_agents
                     if n.lower() in {"valproate", "carbamazepine", "lithium"}]
            if terat:
                alerts.append(("teratogenicity", "critical",
                    "Pregnancy with known teratogen(s)", terat))
        return [{"pattern_name": p, "alert_level": lvl, "alert_text": txt,
                 "triggered_by": by} for p, lvl, txt, by in alerts]

    # ---- auto-screening triggers ----
    @staticmethod
    def auto_screening(substance: str, frequency: str = "", diagnosis: str = "",
                       age: int | None = None) -> list[dict]:
        s = substance.lower(); q = []
        def add(t, reason, urg="routine"):
            q.append({"screening_type": t, "trigger_reason": reason, "urgency": urg})
        if "alcohol" in s:
            add("AUDIT", "Alcohol use reported",
                "high" if frequency.lower() in {"daily", "heavy"} else "routine")
        if "cannabis" in s:
            add("CUDIT-R", "Cannabis use reported")
        if classes_of(s) & {"opioid"} or s in {"heroin", "kratom"}:
            add("DAST-10", "Opioid use reported"); add("naloxone_flag", "Opioid candidacy", "high")
        if s in {"cocaine", "methamphetamine"} or "stimulant" in classes_of(s):
            add("DAST-10", "Stimulant use reported")
        if "benzodiazepine" in classes_of(s):
            add("DAST-10", "Non-prescribed benzodiazepine use")
        dx = (diagnosis or "").lower()
        if "anxiet" in dx:
            add("GAD-7", "Anxiety diagnosis")
        if "depress" in dx:
            add("PHQ-9", "Depression diagnosis")
        if any(k in dx for k in ("dementia", "tbi", "cognitive")):
            add("MoCA", "Cognitive concern")
        if age is not None and age >= 65:
            add("Beers", "Age >=65")
        return q

    # ---- the comprehensive entry point ----
    def comprehensive(self, meds, substances, diagnosis="", age=None):
        dd = self.check_drug_drug(meds)
        sd = self.check_substance_drug(substances, meds)
        ss = self.check_substance_substance(substances)
        allix = dd + sd + ss
        screening = []
        for s in substances:
            screening += self.auto_screening(s, diagnosis=diagnosis, age=age)
        result = {
            "drug_drug": [asdict(i) for i in dd],
            "substance_drug": [asdict(i) for i in sd],
            "substance_substance": [asdict(i) for i in ss],
            "compound_risk_alerts": self.compound_risk(meds, substances, diagnosis, age),
            "screening_queue": screening,
            "highest_severity": max((i.severity for i in allix),
                                    key=lambda s: SEV_RANK[s], default="none"),
            "n_interactions": len(allix),
        }
        return result


if __name__ == "__main__":
    eng = CascadeEngine()
    print("=== CASE 14 REGRESSION: benzodiazepine + opioid ===")
    # old system returned ZERO; new must return LIFE-THREATENING
    r = eng.comprehensive(meds=["lorazepam"], substances=["heroin"],
                          diagnosis="anxiety", age=44)
    ss = r["substance_drug"] + r["substance_substance"]
    print(f"highest_severity = {r['highest_severity']}  (expected life_threatening)")
    for i in r["drug_drug"] + ss:
        print(f"  [{i['type']}] {i['drug_a']}+{i['drug_b']}: {i['severity']} "
              f"levels={sorted(set(i['levels_triggered']))} conf={i['confidence']}")
    print("compound alerts:", [a["pattern_name"] for a in r["compound_risk_alerts"]])
    print("screening queue:", [s["screening_type"] for s in r["screening_queue"]])
    assert r["highest_severity"] == "life_threatening", "CASE 14 FIX FAILED"
    print("\n=== triple CNS depressant stack ===")
    r2 = eng.comprehensive(meds=["alprazolam", "gabapentin"], substances=["alcohol", "heroin"], age=70)
    print("highest:", r2["highest_severity"], "| alerts:",
          [a["pattern_name"] for a in r2["compound_risk_alerts"]])
    print("\nCASE 14 FIX VERIFIED ✓")
