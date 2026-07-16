"""
Stage 6.9 — Automated Report Generator
==========================================
Assembles a professional battery engineering report covering:
    Battery Configuration, SOC Analysis, SOH Analysis, Balancing
    Analysis, Fault Summary, Temperature Analysis, Efficiency,
    Predicted Life — and exports it as PDF, CSV, and JSON.
"""
from __future__ import annotations
import csv, json, os
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from analytics.energy_analysis import analyze_energy, report_text as energy_text
from analytics.efficiency import instantaneous_efficiency_series


@dataclass
class ReportSection:
    title: str
    lines: List[str] = field(default_factory=list)


class ReportGenerator:
    """
    Builds a structured report from a completed Simulator instance
    (and optional diagnostics engine / RUL estimator) and exports it
    in multiple formats.
    """
    def __init__(self, sim, diagnostics_engine=None, rul_estimate=None, benchmark_results=None):
        self.sim = sim
        self.diag = diagnostics_engine
        self.rul = rul_estimate
        self.benchmark = benchmark_results
        self.sections: List[ReportSection] = []
        self._build()

    # ------------------------------------------------------------------
    def _build(self) -> None:
        sim = self.sim
        pack = sim.pack
        rows = sim._rows
        last = rows[-1] if rows else {}

        # Battery Configuration
        self.sections.append(ReportSection("Battery Configuration", [
            f"Chemistry            : {getattr(pack, 'model_type', 'n/a')} ECM, pack chemistry as configured",
            f"Configuration        : {pack.S}S{pack.P}P  ({pack.S * pack.P} total cells)",
            f"Pack Capacity        : {pack.pack_capacity:.2f} Ah",
            f"Pack Nominal Voltage : {pack.cell_vnom * pack.S:.2f} V",
            f"Simulated Duration   : {sim.elapsed_s:.0f} s",
            f"Stop Reason          : {sim.stop_reason}",
        ]))

        # SOC Analysis
        self.sections.append(ReportSection("SOC Analysis", [
            f"Final True SOC       : {last.get('true_soc_pct', 'n/a')}%",
            f"Final Hybrid SOC     : {last.get('hybrid_soc_pct', 'n/a')}%",
            f"Hybrid Estimator MAE : {sim.metrics_hybrid.mae()*100:.4f}%",
        ]))

        # SOH Analysis
        soh_lines = [
            f"Final SOH            : {last.get('soh_pct', 'n/a')}%",
            f"Health Label         : {last.get('health_label', 'n/a')}",
            f"Equivalent Cycles    : {last.get('cycle_count', 'n/a')}",
            f"Remaining Capacity   : {last.get('remaining_capacity_ah', 'n/a')} Ah",
            f"Internal Resistance  : {last.get('internal_resistance_mohm', 'n/a')} mΩ",
        ]
        self.sections.append(ReportSection("SOH Analysis", soh_lines))

        # Balancing Analysis
        bc = sim.balancing_controller
        dv = bc.delta_v_series()
        self.sections.append(ReportSection("Balancing Analysis", [
            f"Initial ΔV           : {dv[0]*1000:.1f} mV" if dv else "n/a",
            f"Final ΔV             : {dv[-1]*1000:.1f} mV" if dv else "n/a",
            f"Balancing Ticks      : {sum(bc.balancing_active_flags())}",
            f"Energy Wasted        : {bc.balancer.total_energy_j:.3f} J",
        ]))

        # Fault Summary
        fault_lines = [f"Safety Faults        : {len(sim.safety.fault_log)}"]
        if self.diag is not None:
            fault_lines.append(f"Diagnostic Faults    : {len(self.diag.fault_classifier.faults)}")
            fault_lines.append(f"Anomalies            : {len(self.diag.anomaly_detector.anomalies)}")
            fault_lines.append(f"Critical Events      : {self.diag.critical_count()}")
        self.sections.append(ReportSection("Fault Summary", fault_lines))

        # Temperature Analysis
        if rows:
            temps = [r["pack_temp_C"] for r in rows]
            self.sections.append(ReportSection("Temperature Analysis", [
                f"Average Temperature  : {sum(temps)/len(temps):.2f} °C",
                f"Peak Temperature     : {max(temps):.2f} °C",
            ]))

        # Efficiency
        energy_report = analyze_energy(rows) if rows else None
        eff_lines = [energy_text(energy_report)] if energy_report else ["No energy data."]
        self.sections.append(ReportSection("Efficiency", eff_lines))

        # Predicted Life
        rul_lines = [self.rul.estimated_replacement_note] if self.rul else ["RUL not computed for this run."]
        if self.rul:
            rul_lines.insert(0, f"Remaining Equivalent Cycles: {self.rul.remaining_cycles}")
        self.sections.append(ReportSection("Predicted Life", rul_lines))

    # ------------------------------------------------------------------
    def to_text(self) -> str:
        out = ["=" * 60, "  BATTERY MANAGEMENT SYSTEM — ENGINEERING REPORT", "=" * 60]
        for sec in self.sections:
            out.append(f"\n{sec.title}\n" + "-" * len(sec.title))
            out.extend(f"  {l}" for l in sec.lines)
        return "\n".join(out)

    def to_json(self, path: str) -> str:
        data = {sec.title: sec.lines for sec in self.sections}
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        return os.path.abspath(path)

    def to_csv(self, path: str) -> str:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["section", "line"])
            for sec in self.sections:
                for l in sec.lines:
                    w.writerow([sec.title, l])
        return os.path.abspath(path)

    def to_pdf(self, path: str) -> Optional[str]:
        """Renders the report as a formatted PDF using reportlab, if installed."""
        try:
            from reportlab.lib.pagesizes import LETTER
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
            from reportlab.lib import colors
        except ImportError:
            return None

        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        styles = getSampleStyleSheet()
        doc = SimpleDocTemplate(path, pagesize=LETTER)
        story = [Paragraph("Battery Management System — Engineering Report", styles["Title"]), Spacer(1, 12)]
        for sec in self.sections:
            story.append(Paragraph(sec.title, styles["Heading2"]))
            data = [[l] for l in sec.lines] or [["(no data)"]]
            table = Table(data, colWidths=[460])
            table.setStyle(TableStyle([
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
            ]))
            story.append(table)
            story.append(Spacer(1, 10))
        doc.build(story)
        return os.path.abspath(path)

    def export_all(self, base_path: str = "output/report") -> Dict[str, Optional[str]]:
        """Exports the report as PDF (if possible), CSV, and JSON in one call."""
        paths = {
            "json": self.to_json(f"{base_path}.json"),
            "csv":  self.to_csv(f"{base_path}.csv"),
        }
        pdf_path = self.to_pdf(f"{base_path}.pdf")
        paths["pdf"] = pdf_path
        if pdf_path is None:
            txt_path = f"{base_path}.txt"
            with open(txt_path, "w") as f:
                f.write(self.to_text())
            paths["pdf"] = None
            paths["txt"] = os.path.abspath(txt_path)
        return paths
