"""Design system for the decision-intelligence app: theme, typography, components, chart styling.

Visual language (fixed throughout the application):
  RAW / OBSERVED    → slate        RECOVERED / SELECTED → teal
  POSITIVE IMPACT   → emerald      UNCERTAINTY          → amber      NEGATIVE → red

Components return or render plain HTML/CSS (no JavaScript), so the app stays fully usable if
enhancements fail. Every number shown comes from the caller (the data layer); nothing here
hard-codes a research result.
"""

from __future__ import annotations

import html
import math
import sys
from pathlib import Path

# --------------------------------------------------------------------------- tokens
C = {
    "bg": "#F8FAFC", "surface": "#FFFFFF", "text": "#0F172A", "text2": "#334155", "muted": "#64748B",
    "border": "#E2E8F0", "raw": "#64748B", "raw_soft": "#CBD5E1", "rec": "#0F766E", "rec_soft": "#99D5CC",
    "pos": "#059669", "warn": "#D97706", "neg": "#DC2626", "grid": "#EEF2F6",
}
TONES = {"raw": C["raw"], "rec": C["rec"], "pos": C["pos"], "warn": C["warn"], "neg": C["neg"], "neutral": C["muted"]}
PIPE_COLOR = {"raw": C["raw"], "recovered": C["rec"]}
PIPE_LABEL = {"raw": "Raw (observed sales)", "recovered": "Recovered demand"}

ECON_LABEL = "Normalized, relative, counterfactual and scenario-based. Not AED/USD savings."

GLOSSARY = {
    "WAPE": "Weighted absolute percentage error: total absolute error ÷ total actual. It shows how far estimates are off overall; lower is better.",
    "WPE": "Weighted percentage error (bias): total (estimate − actual) ÷ total actual. Negative means systematic under-estimation, which leads to under-ordering.",
    "rho_DS": "Decoupling score (FreshRetailNet-50K definition): the weighted correlation between stockout hours and demand. Near 0 means the demand signal no longer tracks stockouts.",
    "DVS": "Demand Visibility Score: the share (0–100) of daytime trading hours in stock, where demand is directly observed. Lower means more of the signal must be inferred.",
    "REV": "Recovery value, the same quantity as ΔNTC%: (NTC raw − NTC recovered) ÷ NTC raw. Positive means the recovered-demand policy had the lower normalized cost in that scenario.",
    "NTC": "Normalized Total Cost: (Cu × lost sales + Co × spoilage) ÷ demand, with Co = 1. It weighs lost sales against waste per unit of demand on a relative scale; it is not currency.",
    "ΔNTC%": "(NTC raw − NTC recovered) ÷ NTC raw × 100. Positive: the recovered-demand policy has the lower Normalized Total Cost. Its 95% interval comes from a paired bootstrap over store-SKU series.",
    "Order divergence": "How much the raw and recovered policies' daily orders differ: the share of decisions that differ materially (≥ 10% or ≥ 1 unit), the mean absolute difference and the change in total order volume.",
    "Inventory position": "Usable stock on hand after tonight's expiry plus stock on order. With next-day delivery nothing is on order when the decision is taken.",
    "Pinball loss": "Quantile forecast error: under-forecasts are weighted by the quantile level q and over-forecasts by 1 − q. Lower is better.",
    "Coverage": "Share of observed values at or below the quantile forecast. A calibrated Q80 forecast covers about 80% of observations.",
    "Censoring": "When stock runs out, recorded sales stop at the available stock (sales = min(demand, stock)), so the true demand is hidden.",
    "Latent demand": "What customers would have bought had the product been available. It is unobserved during stockouts and must be recovered.",
    "Regime A": "Controlled test: known demand on fully observable days, with artificial stockouts imposed on the forecasting history. Truth is known.",
    "Regime B": "Reconstructed-demand counterfactual: observed demand on stockout-free days, recovered demand otherwise. Not ground truth; it shares the recovery signal.",
    "Recovery Confidence": "HIGH / MEDIUM / LOW, from the width of the 90% recovery interval relative to the estimate (validation terciles).",
    "Decision Risk": "Rule-based: LOW = no risk driver; MEDIUM = one driver; HIGH = two or more drivers or a major order change. The drivers are always shown.",
    "Critical Ratio": "CR = Cu ÷ (Cu + Co): the share of demand outcomes the order should cover. Higher when a lost sale costs more than a spoiled unit.",
    "Fill rate": "Units sold ÷ units demanded: the share of demand served from stock.",
    "Spoilage rate": "Units expired ÷ units received: the share of stock wasted.",
    "Forecast divergence": "Raw vs recovered forecast difference; material if ≥ 10% or ≥ 1 normalized unit.",
}


def ensure_path() -> None:
    src = Path(__file__).resolve().parents[2]
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))


# --------------------------------------------------------------------------- formatting
def _nan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def fmt_pct(x, digits: int = 1, signed: bool = False) -> str:
    if _nan(x):
        return "NA"
    return f"{x * 100:+.{digits}f}%" if signed else f"{x * 100:.{digits}f}%"


def fmt_pp(x, digits: int = 1) -> str:
    """Percentage-point difference."""
    return "NA" if _nan(x) else f"{x * 100:+.{digits}f} pp"


def fmt_num(x, digits: int = 2) -> str:
    return "NA" if _nan(x) else f"{x:,.{digits}f}"


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def _h(markup: str) -> str:
    """Strip indentation so Markdown never turns HTML into a code block."""
    return " ".join(s for s in (line.strip() for line in markup.splitlines()) if s)


def render(st, markup: str) -> None:
    st.markdown(_h(markup), unsafe_allow_html=True)


def tip(term: str, label: str | None = None) -> str:
    """Inline term with a CSS-only tooltip (works without JavaScript)."""
    text = GLOSSARY.get(term, "")
    return f'<span class="ldr-term" tabindex="0" data-tip="{esc(text)}">{esc(label or term)}</span>' if text else esc(label or term)


def info(term: str) -> str:
    text = GLOSSARY.get(term, "")
    return f'<span class="ldr-i" tabindex="0" data-tip="{esc(text)}">i</span>' if text else ""


# --------------------------------------------------------------------------- theme
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@500;600&display=swap');
:root{--bg:#F8FAFC;--surface:#FFFFFF;--text:#0F172A;--text2:#334155;--muted:#64748B;--border:#E2E8F0;
--raw:#64748B;--rec:#0F766E;--pos:#059669;--warn:#D97706;--neg:#DC2626;--shadow:0 1px 2px rgba(15,23,42,.04),0 6px 18px rgba(15,23,42,.05);}
html,body,[data-testid="stAppViewContainer"],[data-testid="stSidebar"],.stMarkdown,h1,h2,h3,h4,h5,h6,button,input,select,textarea{font-family:'IBM Plex Sans',system-ui,-apple-system,'Segoe UI',sans-serif!important;}
[data-testid="stAppViewContainer"]{background:var(--bg);}
[data-testid="stHeader"]{background:transparent;}
[data-testid="stDecoration"]{display:none;}
[data-testid="stMainBlockContainer"],.block-container{padding-top:2.2rem;padding-bottom:4rem;max-width:1240px;}
h1,h2,h3{color:var(--text);letter-spacing:-.01em;}
p,li{color:var(--text2);}
/* sidebar navigation */
[data-testid="stSidebar"]{background:#FFFFFF;border-right:1px solid var(--border);}
[data-testid="stSidebarNav"] [data-testid="stNavSectionHeader"],[data-testid="stSidebarNav"] header{font-size:.68rem;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#94A3B8;margin-top:.9rem;}
[data-testid="stSidebarNavLink"]{border-radius:8px;margin:1px 0;padding:.28rem .6rem;}
[data-testid="stSidebarNavLink"] span{font-size:.86rem;color:var(--text2);font-weight:500;white-space:normal;overflow:visible;text-overflow:clip;line-height:1.3;}
[data-testid="stSidebarNavLink"]:hover{background:#F1F5F9;}
[data-testid="stSidebarNavLink"][aria-current="page"]{background:#ECFDF8;box-shadow:inset 3px 0 0 var(--rec);}
[data-testid="stSidebarNavLink"][aria-current="page"] span{color:var(--rec);font-weight:650;}
/* widgets */
[data-testid="stExpander"]{border:1px solid var(--border);border-radius:8px;background:var(--surface);}
[data-testid="stExpander"] summary p{font-weight:600;color:var(--text);}
div[data-testid="stVerticalBlockBorderWrapper"]{border-radius:8px;}
[data-testid="stDataFrame"]{border:1px solid var(--border);border-radius:8px;}
[data-testid="stPageLink"] a{border:1px solid var(--border);border-radius:10px;background:var(--surface);padding:.45rem .9rem;}
[data-testid="stPageLink"] a:hover{border-color:var(--rec);}
[data-testid="stPageLink"] p{font-weight:600;color:var(--rec);}
/* typography blocks */
.ldr-crumb{font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;color:#94A3B8;font-weight:600;margin-bottom:.35rem;}
.ldr-crumb b{color:var(--rec);font-weight:700;}
.ldr-title{font-size:clamp(1.7rem,3.2vw,2.35rem);font-weight:800;color:var(--text);letter-spacing:-.025em;line-height:1.1;margin:.1rem 0 .5rem;}
.ldr-question{font-size:clamp(1.05rem,1.7vw,1.25rem);color:var(--text2);font-weight:500;margin-bottom:.35rem;}
.ldr-sub{font-size:.92rem;color:var(--muted);max-width:820px;line-height:1.55;}
.ldr-head{margin-bottom:1.6rem;padding-bottom:1.2rem;border-bottom:1px solid var(--border);}
.ldr-section{margin:2.2rem 0 .9rem;}
.ldr-section .ldr-eyebrow{font-size:.7rem;letter-spacing:.14em;text-transform:uppercase;color:var(--rec);font-weight:700;}
.ldr-section .ldr-h{font-size:1.25rem;font-weight:700;color:var(--text);margin:.15rem 0 .2rem;letter-spacing:-.01em;}
.ldr-section .ldr-d{font-size:.9rem;color:var(--muted);max-width:820px;}
/* cards & grids */
.ldr-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin:.4rem 0 1rem;}
.ldr-grid.two{grid-template-columns:repeat(auto-fit,minmax(320px,1fr));}
.ldr-card{background:var(--surface);border:1px solid var(--border);border-radius:8px;box-shadow:none;padding:18px 20px;}
.ldr-card:hover{border-color:#CBD5E1;}
.ldr-kpi .v,.ldr-cmp .raw,.ldr-cmp .rec,.ldr-answer b,.ldr-step .x{font-variant-numeric:tabular-nums;}
.ldr-prov{display:flex;align-items:center;gap:7px;margin-top:.75rem;font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:.72rem;color:var(--muted);letter-spacing:.01em;}
.ldr-prov .dot{width:6px;height:6px;border-radius:50%;background:var(--pos);display:inline-block;}
.ldr-prov .dot.off{background:var(--warn);} .ldr-prov .dot.bad{background:var(--neg);}
.ldr-kpi .l{font-size:.72rem;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:650;display:flex;align-items:center;gap:6px;}
.ldr-kpi .v{font-size:1.9rem;font-weight:750;color:var(--text);letter-spacing:-.02em;margin:.3rem 0 .15rem;line-height:1.1;}
.ldr-kpi .m{font-size:.84rem;color:var(--text2);line-height:1.45;}
.ldr-kpi.t-rec{border-top:2px solid var(--rec);} .ldr-kpi.t-pos{border-top:2px solid var(--pos);} .ldr-kpi.t-warn{border-top:2px solid var(--warn);}
.ldr-kpi.t-neg{border-top:2px solid var(--neg);} .ldr-kpi.t-raw{border-top:2px solid var(--raw);} .ldr-kpi.t-neutral{border-top:2px solid var(--border);}
/* compare raw vs recovered */
.ldr-cmp .l{font-size:.72rem;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:650;display:flex;gap:6px;align-items:center;}
.ldr-cmp .row{display:flex;align-items:baseline;gap:10px;margin:.45rem 0 .25rem;flex-wrap:wrap;}
.ldr-cmp .raw{font-size:1.15rem;font-weight:650;color:var(--raw);}
.ldr-cmp .arrow{color:#94A3B8;font-size:.95rem;}
.ldr-cmp .rec{font-size:1.65rem;font-weight:750;color:var(--rec);letter-spacing:-.02em;}
.ldr-cmp .cap{display:flex;gap:14px;font-size:.7rem;color:var(--muted);text-transform:uppercase;letter-spacing:.08em;}
.ldr-cmp .m{font-size:.82rem;color:var(--text2);margin-top:.45rem;line-height:1.45;}
.ldr-chip{display:inline-flex;align-items:center;gap:4px;font-size:.74rem;font-weight:650;padding:2px 8px;border-radius:4px;border:1px solid transparent;white-space:nowrap;}
.c-pos{color:var(--pos);background:#ECFDF5;border-color:#A7F3D0;} .c-neg{color:var(--neg);background:#FEF2F2;border-color:#FECACA;}
.c-warn{color:#B45309;background:#FFFBEB;border-color:#FDE68A;} .c-neutral{color:var(--muted);background:#F1F5F9;border-color:var(--border);}
.c-rec{color:var(--rec);background:#F0FDFA;border-color:#99F6E4;} .c-raw{color:#475569;background:#F1F5F9;border-color:#CBD5E1;}
/* legend for raw/recovered language */
.ldr-legend{display:flex;gap:16px;flex-wrap:wrap;font-size:.78rem;color:var(--muted);margin:.2rem 0 .6rem;}
.ldr-legend span{display:inline-flex;align-items:center;gap:6px;}
.ldr-dot{width:10px;height:10px;border-radius:3px;display:inline-block;}
/* insight / story block */
.ldr-story{background:var(--surface);border:1px solid var(--border);border-radius:8px;box-shadow:none;overflow:hidden;margin:1rem 0;}
.ldr-story .k{padding:16px 20px;border-left:3px solid var(--rec);background:#FAFBFC;}
.ldr-story .k .lab{font-size:.68rem;letter-spacing:.14em;text-transform:uppercase;color:var(--rec);font-weight:700;}
.ldr-story .k .t{font-size:1.06rem;font-weight:650;color:var(--text);margin-top:.2rem;line-height:1.45;}
.ldr-story .cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));border-top:1px solid var(--border);}
.ldr-story .cols>div{padding:14px 20px;border-right:1px solid var(--border);}
.ldr-story .cols>div:last-child{border-right:none;}
.ldr-story .cols .lab{font-size:.66rem;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700;margin-bottom:.25rem;}
.ldr-story .cols p{font-size:.88rem;margin:0;line-height:1.5;}
/* callouts */
.ldr-callout{border-radius:6px;padding:12px 16px;font-size:.88rem;line-height:1.5;margin:.6rem 0;border:1px solid;}
.ldr-callout.warn{background:#FFFBEB;border-color:#FDE68A;color:#78350F;} .ldr-callout.info{background:#F0FDFA;border-color:#99F6E4;color:#134E4A;}
.ldr-callout.neutral{background:#F8FAFC;border-color:var(--border);color:var(--text2);} .ldr-callout b{color:inherit;}
/* flow */
.ldr-flow{display:flex;flex-wrap:wrap;align-items:stretch;gap:8px;margin:.6rem 0 1rem;}
.ldr-step{flex:1 1 120px;background:var(--surface);border:1px solid var(--border);border-radius:6px;padding:10px 12px;position:relative;}
.ldr-step .n{font-size:.64rem;font-weight:700;color:#94A3B8;letter-spacing:.1em;}
.ldr-step .s{font-size:.86rem;font-weight:650;color:var(--text);margin-top:2px;line-height:1.25;}
.ldr-step .x{font-size:.76rem;color:var(--muted);margin-top:4px;line-height:1.35;}
.ldr-step.on{border-color:var(--rec);box-shadow:0 0 0 3px rgba(15,118,110,.08);} .ldr-step.on .s{color:var(--rec);}
.ldr-step.raw .s{color:var(--raw);}
/* badges */
.ldr-badge{display:inline-flex;align-items:center;font-size:.72rem;font-weight:700;letter-spacing:.06em;padding:3px 10px;border-radius:4px;border:1px solid;}
/* empty state */
.ldr-chart-title{font-size:1rem;font-weight:650;color:var(--text);letter-spacing:-.01em;margin:.6rem 0 -.2rem;line-height:1.35;}
.ldr-empty{border:1px dashed #CBD5E1;border-radius:8px;padding:28px;text-align:center;background:#FFFFFF;color:var(--muted);}
.ldr-empty .t{font-weight:650;color:var(--text2);margin-bottom:4px;}
/* tooltips (CSS only) */
.ldr-term{border-bottom:1px dotted #94A3B8;cursor:help;position:relative;}
.ldr-i{display:inline-flex;align-items:center;justify-content:center;width:15px;height:15px;border-radius:50%;border:1px solid #CBD5E1;color:#94A3B8;font-size:.62rem;font-weight:700;cursor:help;position:relative;text-transform:none;letter-spacing:0;font-style:normal;}
.ldr-term:hover::after,.ldr-term:focus::after,.ldr-i:hover::after,.ldr-i:focus::after{content:attr(data-tip);position:absolute;left:0;top:calc(100% + 6px);z-index:999;width:280px;background:#0F172A;color:#F8FAFC;font-size:.76rem;font-weight:500;line-height:1.45;padding:9px 11px;border-radius:8px;box-shadow:0 8px 24px rgba(15,23,42,.25);text-transform:none;letter-spacing:0;white-space:normal;}
/* hero */
.ldr-hero{position:relative;border-radius:10px;padding:clamp(24px,4vw,44px);background:#FFFFFF;border:1px solid var(--border);border-top:3px solid var(--rec);box-shadow:none;overflow:hidden;margin-bottom:1.4rem;}
.ldr-hero .kick{font-size:.74rem;letter-spacing:.2em;text-transform:uppercase;color:var(--rec);font-weight:750;}
.ldr-hero .ttl{font-size:clamp(1.1rem,2.2vw,1.5rem);font-weight:800;letter-spacing:.06em;color:var(--text);margin:.4rem 0 1rem;text-transform:uppercase;}
.ldr-hero .q{font-size:clamp(1.45rem,3vw,2.15rem);font-weight:700;line-height:1.22;color:var(--text);letter-spacing:-.025em;max-width:860px;}
.ldr-hero .q em{font-style:normal;color:var(--rec);}
.ldr-hero .meta{margin-top:1.1rem;font-size:.86rem;color:var(--muted);}
.ldr-hero{container-type:inline-size;}
.ldr-hero .txt{position:relative;z-index:1;max-width:880px;}
.ldr-stage{position:absolute;right:28px;top:50%;transform:translateY(-58%);width:300px;height:220px;perspective:1100px;pointer-events:none;opacity:.9;display:none;}

.ldr-plane{position:absolute;inset:0;border-radius:16px;border:1px solid rgba(15,118,110,.18);background:linear-gradient(135deg,rgba(255,255,255,.75),rgba(240,253,250,.55));backdrop-filter:blur(6px);box-shadow:0 18px 40px rgba(15,23,42,.08);transform-origin:center;}
.ldr-plane.p1{transform:rotateY(-24deg) rotateX(8deg) translateZ(-60px) translateX(40px);opacity:.55;}
.ldr-plane.p2{transform:rotateY(-24deg) rotateX(8deg) translateZ(0px) translateX(10px);opacity:.8;}
.ldr-plane.p3{transform:rotateY(-24deg) rotateX(8deg) translateZ(60px) translateX(-20px);}
.ldr-plane svg{position:absolute;inset:18px;width:calc(100% - 36px);height:calc(100% - 36px);}
.ldr-journey{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-top:1.6rem;position:relative;z-index:1;}
.ldr-journey .j{font-size:.8rem;font-weight:600;padding:5px 10px;border-radius:4px;background:#F1F5F9;color:var(--text2);border:1px solid var(--border);}
.ldr-journey .j.rec{background:#F0FDFA;color:var(--rec);border-color:#99F6E4;}
.ldr-journey .j.val{background:#ECFDF5;color:var(--pos);border-color:#A7F3D0;}
.ldr-journey .ar{color:#CBD5E1;font-size:.9rem;}
/* answer */
.ldr-answer{background:#0F172A;color:#E2E8F0;border-radius:10px;padding:24px 28px;margin:0 0 1.4rem;box-shadow:none;border-left:4px solid #14B8A6;}
.ldr-answer .lab{font-size:.7rem;letter-spacing:.18em;text-transform:uppercase;color:#5EEAD4;font-weight:750;}
.ldr-answer .v{font-size:clamp(1.25rem,2.4vw,1.7rem);font-weight:750;color:#FFFFFF;margin:.35rem 0 .7rem;letter-spacing:-.015em;}
.ldr-answer p{color:#CBD5E1;font-size:.95rem;line-height:1.6;margin:.25rem 0;}
.ldr-answer b{color:#FFFFFF;}
/* motion */
@keyframes ldrUp{from{opacity:0;transform:translateY(10px);}to{opacity:1;transform:none;}}
.ldr-anim{animation:none;}
.d1{animation-delay:.06s}.d2{animation-delay:.12s}.d3{animation-delay:.18s}.d4{animation-delay:.24s}.d5{animation-delay:.30s}.d6{animation-delay:.36s}.d7{animation-delay:.42s}
@media (prefers-reduced-motion:reduce){.ldr-anim{animation:none;}.ldr-card{transition:none;}}
/* brand + status in sidebar */
.ldr-status{font-size:.74rem;color:var(--muted);border:1px solid var(--border);border-radius:10px;padding:8px 10px;margin-top:.4rem;background:#F8FAFC;}
.ldr-status .dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--pos);margin-right:6px;}
.ldr-status .dot.off{background:var(--warn);}
.ldr-status .dot.bad{background:var(--neg);}
@media (max-width:640px){.ldr-kpi .v{font-size:1.5rem;}.ldr-story .cols>div{border-right:none;border-bottom:1px solid var(--border);}}
/* collapsed sidebar (phones/tablets, or collapsed by hand): the header holding the logo and the expand toggle stays on screen,
   so give it an opaque background and keep the page content below it instead of letting it scroll underneath (UAT DL-02) */
body:has([data-testid="stExpandSidebarButton"]) [data-testid="stHeader"]{background:var(--bg);border-bottom:1px solid var(--border);}
body:has([data-testid="stExpandSidebarButton"]) [data-testid="stMainBlockContainer"]{padding-top:calc(3.75rem + 1.2rem);}
@media (max-width:768px){[data-testid="stHeader"]{background:var(--bg);border-bottom:1px solid var(--border);}
[data-testid="stMainBlockContainer"],.block-container{padding-top:calc(3.75rem + 1.2rem);}}
/* primary buttons: the global p colour above must not override the white label (contrast 2.0:1 -> 5.3:1) */
[data-testid="stBaseButton-primary"] p,[data-testid="stBaseButton-primary"] span{color:#FFFFFF;}
.ldr-build{font-family:'IBM Plex Mono',ui-monospace,monospace;font-size:.68rem;color:var(--muted);margin-top:.45rem;word-break:break-all;}
</style>
"""


def inject_theme(st) -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------- layout components
def page_header(st, section: str, num: str, title: str, question: str, subtitle: str = "", crumb: str | None = None) -> None:
    c = f'{esc(section)} / <b>{esc(num)}</b>' + (f" / {esc(crumb)}" if crumb else "")
    render(st, f"""<div class="ldr-head ldr-anim"><div class="ldr-crumb">{c}</div><div class="ldr-title">{esc(title)}</div>
    <div class="ldr-question">{esc(question)}</div>{f'<div class="ldr-sub">{subtitle}</div>' if subtitle else ''}{_prov_html()}</div>""")


def section(st, eyebrow: str, title: str, desc: str = "") -> None:
    render(st, f"""<div class="ldr-section"><div class="ldr-eyebrow">{esc(eyebrow)}</div><div class="ldr-h">{esc(title)}</div>
    {f'<div class="ldr-d">{desc}</div>' if desc else ''}</div>""")


def kpi_html(label: str, value: str, meaning: str, tone: str = "neutral", term: str | None = None, delay: int = 0) -> str:
    return (f'<div class="ldr-card ldr-kpi t-{tone} ldr-anim d{delay}"><div class="l">{esc(label)} {info(term) if term else ""}</div>'
            f'<div class="v">{esc(value)}</div><div class="m">{meaning}</div></div>')


def kpis(st, items: list[dict], cls: str = "") -> None:
    render(st, f'<div class="ldr-grid {cls}">' + "".join(kpi_html(delay=min(i + 1, 7), **it) for i, it in enumerate(items)) + "</div>")


def delta_chip(raw, rec, better: str = "higher", kind: str = "pct", digits: int = 1) -> str:
    """Change from raw to recovered, coloured by whether it is better (emerald) or worse (red)."""
    if _nan(raw) or _nan(rec):
        return '<span class="ldr-chip c-neutral">NA</span>'
    d = rec - raw
    if abs(d) < 1e-12:
        return '<span class="ldr-chip c-neutral">no change</span>'
    shown = d * 100 if kind == "pct" else d
    if float(f"{shown:.{digits}f}") == 0:  # would display as +0.0 / -0.0: below the displayed precision
        exact = f"{shown:+.6g}" + (" pp" if kind == "pct" else "")
        return f'<span class="ldr-chip c-neutral" title="Exact difference: {exact}">no material change</span>'
    good = (d > 0) == (better == "higher") if better in ("higher", "lower") else None
    if better == "closer0":
        good = abs(rec) < abs(raw)
    tone = "c-neutral" if good is None else ("c-pos" if good else "c-neg")
    txt = fmt_pp(d, digits) if kind == "pct" else (f"{d:+,.{digits}f}")
    return f'<span class="ldr-chip {tone}">{txt}</span>'


def compare_html(label: str, raw: str, rec: str, chip: str = "", meaning: str = "", term: str | None = None, delay: int = 0) -> str:
    return (f'<div class="ldr-card ldr-cmp ldr-anim d{delay}"><div class="l">{esc(label)} {info(term) if term else ""}</div>'
            f'<div class="row"><span class="raw">{esc(raw)}</span><span class="arrow">→</span><span class="rec">{esc(rec)}</span>{chip}</div>'
            f'<div class="cap"><span>Raw</span><span>Recovered</span></div>{f"<div class=m>{meaning}</div>" if meaning else ""}</div>')


def compares(st, items: list[dict], cls: str = "") -> None:
    render(st, f'<div class="ldr-grid {cls}">' + "".join(compare_html(delay=min(i + 1, 7), **it) for i, it in enumerate(items)) + "</div>")


def legend(st, extra: list[tuple[str, str]] | None = None) -> None:
    items = [("Raw / observed", C["raw"]), ("Recovered", C["rec"])] + (extra or [])
    render(st, '<div class="ldr-legend">' + "".join(f'<span><i class="ldr-dot" style="background:{c}"></i>{esc(t)}</span>' for t, c in items) + "</div>")


def story(st, insight: str, evidence: str = "", why: str = "", implication: str = "", label: str = "Key insight") -> None:
    cols = [("Evidence", evidence), ("Why it matters", why), ("Decision implication", implication)]
    body = "".join(f'<div><div class="lab">{esc(t)}</div><p>{v}</p></div>' for t, v in cols if v)
    render(st, f'<div class="ldr-story ldr-anim"><div class="k"><div class="lab">{esc(label)}</div><div class="t">{insight}</div></div>'
               f'{f"<div class=cols>{body}</div>" if body else ""}</div>')


def callout(st, text: str, tone: str = "neutral") -> None:
    render(st, f'<div class="ldr-callout {tone}">{text}</div>')


def flow(st, steps: list[tuple[str, str]], active: set | None = None, raw: set | None = None) -> None:
    active, raw = active or set(), raw or set()
    parts = []
    for i, (s, x) in enumerate(steps):
        cls = "on" if s in active else ("raw" if s in raw else "")
        parts.append(f'<div class="ldr-step {cls} ldr-anim d{min(i + 1, 7)}"><div class="n">{i + 1:02d}</div><div class="s">{esc(s)}</div>'
                     f'{f"<div class=x>{x}</div>" if x else ""}</div>')
    render(st, '<div class="ldr-flow">' + "".join(parts) + "</div>")


def badge(text: str, tone: str = "neutral") -> str:
    styles = {"pos": ("#047857", "#ECFDF5", "#A7F3D0"), "neg": ("#B91C1C", "#FEF2F2", "#FECACA"), "warn": ("#B45309", "#FFFBEB", "#FDE68A"),
              "rec": ("#0F766E", "#F0FDFA", "#99F6E4"), "raw": ("#475569", "#F1F5F9", "#CBD5E1"), "neutral": ("#475569", "#F8FAFC", "#E2E8F0")}
    fg, bg, bd = styles.get(tone, styles["neutral"])
    return f'<span class="ldr-badge" style="color:{fg};background:{bg};border-color:{bd}">{esc(text)}</span>'


CONF_TONE = {"HIGH": "pos", "MEDIUM": "warn", "LOW": "neg", "NOT_NEEDED": "neutral"}
RISK_TONE = {"LOW": "pos", "MEDIUM": "warn", "HIGH": "neg"}

# User-facing labels for stored codes, in business order. Only the display changes; filters keep the stored values.
CONF_LABEL = {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low", "NOT_NEEDED": "Not needed (fully observed)"}
RISK_LABEL = {"HIGH": "High", "MEDIUM": "Medium", "LOW": "Low"}
STOCKOUT_ORDER = ("Low", "Medium", "High")


def ordered(values, order) -> list:
    """Values in the given business order; anything unexpected is appended in sorted order so nothing is hidden."""
    present = set(values)
    return [v for v in order if v in present] + sorted(present - set(order), key=str)


def days(n) -> str:
    """'1 day', '3 days'."""
    n = int(n)
    return f"{n} day" if n == 1 else f"{n} days"


def empty_state(st, title: str, message: str = "") -> None:
    render(st, f'<div class="ldr-empty"><div class="t">{esc(title)}</div><div>{esc(message)}</div></div>')


def hero(st, kicker: str, title: str, question_html: str, journey: list[tuple[str, str]], meta: str = "") -> None:
    chips = []
    for i, (label, tone) in enumerate(journey):
        if i:
            chips.append('<span class="ar">→</span>')
        chips.append(f'<span class="j {tone} ldr-anim d{min(i + 1, 7)}">{esc(label)}</span>')
    spark = ('<svg viewBox="0 0 300 200" preserveAspectRatio="none"><polyline fill="none" stroke="#94A3B8" stroke-width="2.5" '
             'points="0,150 40,120 80,135 120,90 160,110 200,110 240,110 300,110"/><polyline fill="none" stroke="#0F766E" '
             'stroke-width="3" points="0,150 40,120 80,135 120,90 160,70 200,55 240,75 300,40"/><line x1="160" y1="0" x2="160" '
             'y2="200" stroke="#D97706" stroke-dasharray="4 5" stroke-width="1.5"/></svg>')
    render(st, f"""<div class="ldr-hero ldr-anim"><div class="ldr-stage"><div class="ldr-plane p1"></div><div class="ldr-plane p2"></div>
    <div class="ldr-plane p3">{spark}</div></div><div class="txt"><div class="kick">{esc(kicker)}</div>
    <div class="ttl">{esc(title)}</div><div class="q">{question_html}</div>{f'<div class="meta">{meta}</div>' if meta else ''}{_prov_html()}</div>
    <div class="ldr-journey">{''.join(chips)}</div></div>""")


def answer(st, verdict: str, paragraphs: list[str]) -> None:
    render(st, f'<div class="ldr-answer ldr-anim d2"><div class="lab">The answer, from the evidence</div><div class="v">{esc(verdict)}</div>'
               + "".join(f"<p>{p}</p>" for p in paragraphs) + "</div>")


STATUS_TEXT = {
    "neon": ("", "Live data: Neon PostgreSQL", "Validated research outputs served through Neon PostgreSQL."),
    "neon_unreachable": ("bad", "Neon PostgreSQL unreachable", "DATABASE_URL is set but the database did not respond. Reload in a minute."),
    "artifacts": ("off", "Offline fallback: committed serving tables",
                  "DATABASE_URL is not configured, so the identical committed tables are shown. Set it in Streamlit secrets to serve from Neon."),
}


PROV_TEXT = {
    "neon": "Data source: Neon PostgreSQL · live connection verified · frozen research outputs",
    "neon_unreachable": "Data source: Neon PostgreSQL · connection failed, values may be missing",
    "artifacts": "Data source: committed serving tables (offline fallback)",
}
_SOURCE: dict = {}


def _prov_html() -> str:
    """Provenance line under each page header; empty when the router has not checked the source yet."""
    s = _SOURCE.get("status")
    if s not in PROV_TEXT:
        return ""
    dot = {"neon": "", "neon_unreachable": " bad", "artifacts": " off"}[s]
    return f'<div class="ldr-prov"><i class="dot{dot}"></i>{esc(PROV_TEXT[s])}</div>'


def sidebar_status(st, repo) -> None:
    """Report the source the app is actually reading from (verified with a live query for Neon)."""
    s = repo.status()
    _SOURCE["status"] = s
    dot, head, sub = STATUS_TEXT[s]
    from ldr.app.build import build_info, build_label

    full = build_info()["commit"] or "unknown"
    st.sidebar.markdown(f'<div class="ldr-status"><span class="dot {dot}"></span><b>{esc(head)}</b><br>{esc(sub)}'
                        f'<br><span style="opacity:.8">{esc(ECON_LABEL)}</span>'
                        f'<div class="ldr-build" title="Git commit {esc(full)}">Build: {esc(build_label())}</div></div>', unsafe_allow_html=True)


# --------------------------------------------------------------------------- selectors
def series_selector(st, store_skus, key: str = "series", container=None):
    """Store → SKU selector placed in the page (state is shared across pages)."""
    box = container or st
    stores = sorted(int(s) for s in store_skus.store_id.unique())
    cur_store = int(st.session_state.get("sel_store", stores[0]))
    c1, c2 = box.columns(2)
    store = c1.selectbox("Store", stores, index=stores.index(cur_store) if cur_store in stores else 0, key=f"{key}_store")
    prods = sorted(int(p) for p in store_skus[store_skus.store_id == store].product_id.unique())
    cur_prod = int(st.session_state.get("sel_product", prods[0]))
    prod = c2.selectbox("SKU", prods, index=prods.index(cur_prod) if cur_prod in prods else 0, key=f"{key}_prod")
    st.session_state["sel_store"], st.session_state["sel_product"] = store, prod
    row = store_skus[(store_skus.store_id == store) & (store_skus.product_id == prod)].iloc[0]
    return store, prod, row


# --------------------------------------------------------------------------- charts
def style_fig(fig, title: str = "", height: int = 380, legend_top: bool = True, pct_y: bool = False):
    """Consistent chart styling. The headline is rendered as HTML above the chart by ``chart()``."""
    fig.update_layout(
        template="plotly_white", height=height, margin=dict(l=8, r=8, t=36 if legend_top else 10, b=8), title=None,
        meta={"ldr_title": title},
        font=dict(family="IBM Plex Sans, system-ui, sans-serif", size=12, color=C["text2"]),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title_text="", font=dict(size=11)) if legend_top else {},
        hoverlabel=dict(bgcolor="#0F172A", font=dict(color="#F8FAFC", family="IBM Plex Sans, sans-serif", size=12), bordercolor="#0F172A"),
    )
    fig.update_xaxes(automargin=True, showgrid=False, linecolor=C["border"], ticks="outside", tickcolor=C["border"], title_font=dict(size=12, color=C["muted"]))
    fig.update_yaxes(automargin=True, gridcolor=C["grid"], zeroline=False, linecolor=C["border"], title_font=dict(size=12, color=C["muted"]))
    if pct_y:
        fig.update_yaxes(tickformat=".0%")
    return fig


def chart(container, fig) -> None:
    """Render a Plotly figure with the app's own styling (not Streamlit's theme override), full width, no toolbar clutter."""
    meta = fig.layout.meta if isinstance(fig.layout.meta, dict) else {}
    if meta.get("ldr_title"):
        container.markdown(f'<div class="ldr-chart-title">{esc(meta["ldr_title"])}</div>', unsafe_allow_html=True)
    container.plotly_chart(fig, use_container_width=True, theme=None,
                           config={"displayModeBar": False, "displaylogo": False, "responsive": True})


def next_step(st, page: str, label: str) -> None:
    st.markdown("")
    try:
        st.page_link(page, label=label, icon=":material/arrow_forward:")
    except Exception:  # standalone render (tests) without the navigation router
        pass
