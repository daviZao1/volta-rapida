"""
Identidade visual do Volta Rápida.

Conceito: tela de cronometragem à noite. Fundo quase preto, números em fonte
monoespaçada como num cronômetro, títulos condensados e itálicos (velocidade) e um
verde-limão "volta rápida" — na cronometragem, o verde marca o melhor tempo pessoal.
  verde-limão  = melhor volta / ganho / ação principal
  ciano        = volta comparada / dados de apoio
  vermelho     = tempo perdido
  âmbar        = atenção (volta anormal)
"""

# ------------------------------------------------------------------ tokens
BG = "#0B0D10"
SURFACE = "#12151A"
SURFACE_2 = "#181C23"
BORDER = "#252A33"
TEXT = "#ECEFF3"
MUTED = "#8A93A2"
DIM = "#5B6472"

LIME = "#C8F31D"        # marca (texto, botões, destaques)
LIME_DATA = "#A3CC1C"   # versão para linhas/barras de gráfico (menos ofuscante)
CYAN = "#22A6E0"
RED = "#EF4E3F"
AMBER = "#F0A422"

FONT_HEAD = "'Barlow Condensed', 'Arial Narrow', sans-serif"
FONT_BODY = "'Barlow', 'Segoe UI', sans-serif"
FONT_MONO = "'JetBrains Mono', 'Consolas', monospace"

FONTS_LINK = ("https://fonts.googleapis.com/css2?family=Barlow+Condensed:ital,wght@0,500;0,600;0,700;1,600;1,700"
              "&family=Barlow:wght@400;500;600&family=JetBrains+Mono:wght@400;500;700&display=swap")

LOGO_SVG = f"""<svg width="64" height="64" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <circle cx="30" cy="36" r="21" fill="none" stroke="{LIME}" stroke-width="5"/>
  <rect x="25" y="6" width="10" height="6" rx="2" fill="{LIME}"/>
  <path d="M30 36 L42 24" stroke="{TEXT}" stroke-width="5" stroke-linecap="round"/>
  <path d="M50 18 l8 -8 M54 26 l8 -8" stroke="{LIME}" stroke-width="4" stroke-linecap="round"/>
</svg>"""


def css() -> str:
    return f"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="{FONTS_LINK}" rel="stylesheet">
<style>
:root {{ --lime:{LIME}; --cyan:{CYAN}; --red:{RED}; --amber:{AMBER}; --muted:{MUTED}; }}
html, body, [data-testid="stAppViewContainer"], .stApp {{ background:{BG}; color:{TEXT}; font-family:{FONT_BODY}; }}
[data-testid="stHeader"] {{ background:transparent !important; pointer-events:none !important; }}
[data-testid="stHeader"] button, [data-testid="stHeader"] a {{ pointer-events:auto !important; }}
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] {{ display:none !important; }}
/* botão que abre o menu lateral: visível e fácil de tocar (no celular é por ele que se envia o arquivo) */
[data-testid="stExpandSidebarButton"] {{ background:{SURFACE} !important; border:1px solid {LIME} !important;
  border-radius:10px !important; color:{LIME} !important; }}
.block-container {{ padding-top:1.2rem; padding-bottom:3rem; max-width:1600px; }}
section[data-testid="stSidebar"] {{ background:{SURFACE}; border-right:1px solid {BORDER}; }}
section[data-testid="stSidebar"] .block-container {{ padding-top:1rem; }}
h1, h2, h3, h4 {{ font-family:{FONT_HEAD}; letter-spacing:.02em; }}
h2 {{ font-weight:700; font-style:italic; text-transform:uppercase; font-size:1.55rem !important; }}
h3 {{ font-weight:600; font-size:1.25rem !important; }}
p, li, label {{ font-family:{FONT_BODY}; }}

/* ---------- navegação principal (rádio virando abas grandes) ---------- */
.st-key-nav {{
  border-bottom:1px solid {BORDER}; padding-bottom:6px; margin-bottom:8px; }}
.st-key-nav div[role=radiogroup] {{ gap:4px 20px; flex-wrap:wrap; }}
.st-key-nav label[data-testid=stRadioOption] > div > div:first-child {{ display:none; }}
.st-key-nav label[data-testid=stRadioOption] {{ padding:4px 0 6px; border-bottom:2px solid transparent; }}
.st-key-nav label[data-testid=stRadioOption] p {{
  font-family:{FONT_MONO}; font-size:11px; color:{MUTED}; line-height:1.55; margin:0; white-space:nowrap; }}
.st-key-nav label[data-testid=stRadioOption] p strong {{
  font-family:{FONT_HEAD}; font-size:18px; font-weight:600; letter-spacing:.05em; color:#B9C0CC; }}
.st-key-nav label[data-selected=true] {{ border-bottom-color:{LIME}; }}
.st-key-nav label[data-selected=true] p strong {{ color:{LIME}; }}
.st-key-nav label[data-selected=true] p {{ color:{TEXT}; }}
.st-key-nav label:hover p strong {{ color:{TEXT}; }}

/* ---------- abas secundárias ---------- */
[role="tablist"] {{ gap:26px; border-bottom:1px solid {BORDER}; }}
[data-testid="stTab"] {{ padding:6px 0; }}
[data-testid="stTab"] p {{ font-family:{FONT_HEAD}; font-size:17px; font-weight:600; letter-spacing:.09em;
  text-transform:uppercase; color:{MUTED}; }}
[data-testid="stTab"][aria-selected="true"] p {{ color:{LIME} !important; }}
[data-testid="stTab"] .react-aria-SelectionIndicator {{ background:{LIME} !important; }}

/* ---------- chips (rádios com key começando por "zona") ---------- */
div[class*="st-key-zona"] div[role=radiogroup] {{ gap:8px; flex-wrap:wrap; }}
div[class*="st-key-zona"] div[role=radiogroup] label[data-testid=stRadioOption] > div > div:first-child {{ display:none; }}
div[class*="st-key-zona"] div[role=radiogroup] label[data-testid=stRadioOption] {{ background:{SURFACE}; border:1px solid {BORDER};
  border-radius:999px; padding:4px 12px; }}
div[class*="st-key-zona"] div[role=radiogroup] label[data-testid=stRadioOption] p {{ font-family:{FONT_MONO}; font-size:12px; color:{MUTED}; margin:0; }}
div[class*="st-key-zona"] div[role=radiogroup] label[data-selected=true] {{ border-color:{LIME}; background:rgba(200,243,29,.08); }}
div[class*="st-key-zona"] div[role=radiogroup] label[data-selected=true] p {{ color:{TEXT}; }}

/* ---------- widgets ---------- */
[data-testid="stMetricValue"] {{ font-family:{FONT_MONO}; font-weight:500; }}
[data-testid="stMetricLabel"] p {{ font-family:{FONT_HEAD}; text-transform:uppercase; letter-spacing:.08em; color:{MUTED}; font-size:13px; }}
.stButton > button, .stFormSubmitButton > button {{ background:{LIME}; color:#0B0D10; border:none; font-family:{FONT_HEAD};
  font-weight:700; letter-spacing:.06em; text-transform:uppercase; border-radius:8px; }}
.stButton > button:hover, .stFormSubmitButton > button:hover {{ background:#DAFF4A; color:#0B0D10; }}
section[data-testid="stSidebar"] .stButton > button {{ background:transparent; color:{TEXT}; border:1px solid {BORDER};
  font-weight:600; text-transform:none; letter-spacing:.02em; font-family:{FONT_BODY}; }}
section[data-testid="stSidebar"] .stButton > button:hover {{ border-color:{LIME}; color:{LIME}; background:transparent; }}
[data-testid="stExpander"] {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:12px; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ border-color:{BORDER} !important; border-radius:12px; }}
div[class*="st-key-card"] {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:14px; padding:14px 16px; }}
[data-testid="stDataFrame"] {{ border:1px solid {BORDER}; border-radius:10px; }}
[data-testid="stCaptionContainer"] p {{ color:{DIM}; }}


/* ---------- tela RESUMO ---------- */
.vr-hero-home .lbl0 {{ font-family:{FONT_HEAD}; font-size:13px; letter-spacing:.14em; text-transform:uppercase; color:{MUTED}; margin-bottom:4px; }}

/* ---------- tiles do coach ---------- */
.vr-tiles {{ display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin:4px 0 12px; }}
.vr-tile {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:12px; padding:14px 16px; }}
.vr-tile .lbl0 {{ font-family:{FONT_HEAD}; font-size:13px; letter-spacing:.14em; text-transform:uppercase; color:{MUTED}; }}
.vr-tile .v {{ font-family:{FONT_MONO}; font-size:30px; font-weight:700; margin-top:4px; }}
.vr-tile .v.big {{ color:{LIME}; font-size:34px; }}
.vr-tile .s {{ font-size:12.5px; color:{MUTED}; margin-top:2px; }}
.vr-meter {{ height:6px; background:#232831; border-radius:6px; margin:6px 0 2px; overflow:hidden; }}
.vr-meter i {{ display:block; height:100%; border-radius:6px; }}
.vr-legend {{ display:flex; flex-wrap:wrap; gap:6px 18px; font-size:13.5px; color:#C9CFD8; margin-top:-4px; }}
.vr-legend i {{ display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:6px; vertical-align:-1px; }}


/* ---------- versão final: sem menu lateral ---------- */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stExpandSidebarButton"] {{ display:none !important; }}
.block-container {{ padding-top:1.2rem !important; max-width:1240px; }}
/* barra do topo: logo e conta na mesma linha, também no celular */
.st-key-topbar [data-testid="stHorizontalBlock"] {{ flex-wrap:nowrap !important; align-items:center; }}
.st-key-topbar [data-testid="stColumn"] {{ min-width:0 !important; }}
/* faixa da sessão */
.vr-strip {{ display:flex; justify-content:space-between; align-items:center; gap:12px 20px; flex-wrap:wrap;
  background:linear-gradient(90deg, {SURFACE} 0%, #141821 100%); border:1px solid {BORDER}; border-left:3px solid {LIME};
  border-radius:12px; padding:12px 16px; margin:6px 0 10px; }}
.vr-strip .t {{ font-family:{FONT_HEAD}; font-size:24px; font-weight:700; font-style:italic; line-height:1.1; }}
.vr-strip .s {{ font-family:{FONT_MONO}; font-size:12px; color:{MUTED}; margin-top:3px; }}
.vr-strip .chips {{ display:flex; gap:8px; flex-wrap:wrap; }}
.vr-strip .c {{ background:#0E1116; border:1px solid {BORDER}; border-radius:10px; padding:6px 12px; display:flex; flex-direction:column; min-width:84px; }}
.vr-strip .c .k {{ font-family:{FONT_HEAD}; font-size:11px; letter-spacing:.14em; text-transform:uppercase; color:{MUTED}; }}
.vr-strip .c .v {{ font-family:{FONT_MONO}; font-size:17px; font-weight:700; }}
.vr-tag {{ display:inline-block; vertical-align:middle; font-family:{FONT_MONO}; font-style:normal; font-size:11px; font-weight:700;
  letter-spacing:.1em; color:{BG}; background:{LIME}; border-radius:6px; padding:2px 7px; margin-left:6px; }}
/* boas-vindas */
.vr-welcome {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:16px; padding:28px; margin-top:8px; }}
.vr-welcome .h {{ font-family:{FONT_HEAD}; font-size:38px; font-weight:700; font-style:italic; line-height:1.05; margin:6px 0 18px; }}
.vr-steps {{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }}
.vr-steps > div {{ background:#0E1116; border:1px solid {BORDER}; border-radius:12px; padding:14px; font-size:14.5px; color:#C9CFD8; }}
.vr-steps b {{ display:block; font-family:{FONT_MONO}; font-size:22px; color:{LIME}; margin-bottom:4px; }}
/* nova sessão */
[data-testid="stExpander"] details {{ border:1px solid {BORDER} !important; border-radius:12px !important; background:{SURFACE}; }}
[data-testid="stExpander"] summary p {{ font-family:{FONT_HEAD}; font-size:16px; font-weight:700; letter-spacing:.04em; }}
.st-key-fonte div[role=radiogroup] {{ gap:8px; flex-wrap:wrap; }}
.st-key-fonte label[data-testid=stRadioOption] {{ background:#0E1116; border:1px solid {BORDER}; border-radius:999px; padding:7px 14px; margin:0; }}
.st-key-fonte label[data-testid=stRadioOption]:has(input:checked) {{ border-color:{LIME}; }}
.st-key-fonte label[data-testid=stRadioOption]:has(input:checked) p {{ color:{LIME}; }}
.st-key-fonte label[data-testid=stRadioOption] > div > div:first-child {{ display:none; }}
.st-key-fonte label[data-testid=stRadioOption][data-selected=true] {{ border-color:{LIME}; }}
.st-key-fonte label[data-testid=stRadioOption][data-selected=true] p {{ color:{LIME}; }}
[data-testid="stPopover"] button {{ border-radius:10px; min-height:42px; }}

/* ---------- celular (iPhone / Android) ---------- */
@media (max-width: 640px) {{
  .block-container {{ padding:0.8rem 0.75rem 4rem !important; max-width:100vw; overflow-x:clip; }}
  [data-testid="stMain"], [data-testid="stAppViewContainer"] {{ overflow-x:clip; }}
  /* navegação: uma linha que rola com o dedo, sem subtítulo */
  .st-key-nav {{ margin:0 0 8px; padding:4px 0 0; }}
  .st-key-nav div[role=radiogroup] {{ flex-wrap:nowrap; overflow-x:auto; gap:0 18px; scrollbar-width:none;
    -webkit-overflow-scrolling:touch; }}
  .st-key-nav div[role=radiogroup]::-webkit-scrollbar {{ display:none; }}
  .st-key-nav label[data-testid=stRadioOption] {{ flex:0 0 auto; padding:8px 0 8px; }}
  .st-key-nav label[data-testid=stRadioOption] p {{ font-size:0; line-height:1.1; }}
  .st-key-nav label[data-testid=stRadioOption] p strong {{ font-size:17px; }}
  /* chips roláveis */
  div[class*="st-key-zona"] div[role=radiogroup] {{ flex-wrap:nowrap; overflow-x:auto; scrollbar-width:none; padding-bottom:4px; }}
  div[class*="st-key-zona"] div[role=radiogroup] label[data-testid=stRadioOption] {{ flex:0 0 auto; padding:7px 13px; }}
  div[class*="st-key-zona"] div[role=radiogroup] label[data-testid=stRadioOption] p {{ white-space:nowrap; }}
  /* números grandes menores */
  .vr-hero {{ gap:10px 22px; }}
  .vr-tiles {{ grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px; }}
  .vr-steps {{ grid-template-columns:1fr; }}
  .st-key-topbar .vr-brand .tag {{ display:none; }} .st-key-topbar .vr-brand .name {{ font-size:20px; }}
  .st-key-topbar [data-testid="stPopover"] button p {{ font-size:13px; }} .vr-welcome .h {{ font-size:28px; }} .vr-strip .t {{ font-size:20px; }}
  .vr-strip .c {{ min-width:0; padding:5px 9px; }} .vr-strip .c .v {{ font-size:15px; }}
  .vr-tile {{ padding:10px 12px; }}
  .vr-tile .v {{ font-size:22px; }} .vr-tile .v.big {{ font-size:24px; }}
  .vr-hero .big {{ font-size:40px; }}
  .vr-hero .mid {{ font-size:24px; }}
  .vr-focus {{ padding:14px; }}
  .vr-focus .tag {{ font-size:24px; }}
  h2 {{ font-size:1.3rem !important; }}
  .vr-section {{ font-size:20px !important; }}
  /* botões confortáveis para o dedo */
  .stButton > button {{ min-height:44px; }}
  [data-testid="stSelectbox"] div[data-baseweb="select"] {{ min-height:44px; }}
  iframe {{ max-width:100%; }}
}}

/* ---------- componentes próprios ---------- */
.vr-brand {{ display:flex; align-items:center; gap:10px; margin:2px 0 14px; }}
.vr-brand .name {{ font-family:{FONT_HEAD}; font-weight:700; font-style:italic; font-size:25px; letter-spacing:.03em; line-height:1; white-space:nowrap; }}
.vr-brand .name b {{ color:{LIME}; font-weight:700; }}
.vr-brand .tag {{ font-family:{FONT_MONO}; font-size:10.5px; color:{MUTED}; letter-spacing:.12em; text-transform:uppercase; }}
.vr-eyebrow {{ font-family:{FONT_HEAD}; font-size:13px; letter-spacing:.16em; text-transform:uppercase; color:{MUTED}; font-weight:600; }}
.vr-card {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:14px; padding:16px 18px; }}
.vr-banner {{ background:linear-gradient(100deg, rgba(200,243,29,.10), rgba(34,166,224,.06) 60%, rgba(18,21,26,1));
  border:1px solid rgba(200,243,29,.35); border-radius:14px; padding:14px 18px; margin-bottom:14px; }}
.vr-banner .eyebrow {{ font-family:{FONT_HEAD}; color:{LIME}; letter-spacing:.18em; font-size:13px; font-weight:700; }}
.vr-banner p {{ margin:6px 0 0; font-size:15px; }}
.vr-banner .meta {{ font-family:{FONT_MONO}; font-size:11.5px; color:{MUTED}; margin-top:8px; }}
.vr-focus {{ display:flex; justify-content:space-between; align-items:center; gap:18px;
  background:{SURFACE}; border:1px solid {BORDER}; border-left:3px solid {LIME}; border-radius:14px; padding:18px 20px; margin:6px 0 18px; }}
.vr-focus .tag {{ font-family:{FONT_HEAD}; font-size:30px; font-weight:700; font-style:italic; color:{LIME}; }}
.vr-focus .loss {{ font-family:{FONT_MONO}; color:{RED}; font-weight:700; margin:0 8px; }}
.vr-focus .range {{ font-family:{FONT_MONO}; color:{MUTED}; font-size:12px; }}
.vr-focus .txt {{ color:{MUTED}; margin-top:6px; }}
.vr-focus .txt b {{ color:{TEXT}; }}
.vr-pill {{ display:inline-block; font-family:{FONT_MONO}; font-size:11px; color:{MUTED}; border:1px solid {BORDER};
  border-radius:999px; padding:2px 9px; margin-left:8px; vertical-align:middle; }}
.vr-hero {{ display:flex; flex-wrap:wrap; align-items:baseline; gap:10px 34px; margin:6px 0 4px; }}
.vr-hero .big {{ font-family:{FONT_MONO}; font-size:58px; font-weight:700; color:{LIME}; line-height:1; letter-spacing:-.02em; }}
.vr-hero .mid {{ font-family:{FONT_MONO}; font-size:34px; font-weight:700; line-height:1; }}
.vr-hero .red {{ color:{RED}; }}
.vr-hero .lbl {{ color:{MUTED}; font-size:15px; margin-left:6px; }}
.vr-lead {{ font-size:19px; line-height:1.5; margin:12px 0 18px; max-width:980px; }}
.vr-lead b {{ color:{LIME}; font-weight:600; }}
.vr-kpi {{ background:{SURFACE}; border:1px solid {BORDER}; border-radius:14px; padding:14px 16px; height:100%; }}
.vr-kpi .k {{ font-family:{FONT_HEAD}; font-size:12.5px; letter-spacing:.14em; text-transform:uppercase; color:{MUTED}; font-weight:600; }}
.vr-kpi .v {{ font-family:{FONT_MONO}; font-size:26px; font-weight:700; margin:6px 0 4px; white-space:nowrap; }}
.vr-kpi .s {{ font-size:12px; color:{DIM}; }}
.vr-todo {{ display:flex; gap:14px; align-items:baseline; padding:10px 0; border-bottom:1px solid {BORDER}; }}
.vr-todo:last-child {{ border-bottom:none; }}
.vr-todo .n {{ font-family:{FONT_MONO}; font-size:26px; color:{DIM}; width:22px; }}
.vr-todo .gain {{ font-family:{FONT_MONO}; font-size:26px; font-weight:700; color:{AMBER}; min-width:96px; }}
.vr-todo .keep {{ font-family:{FONT_MONO}; font-size:24px; font-weight:700; color:{LIME}; min-width:96px; }}
.vr-todo .what {{ font-family:{FONT_HEAD}; font-size:21px; font-weight:700; font-style:italic; }}
.vr-todo .why {{ color:{MUTED}; font-size:15px; margin-top:2px; }}
.vr-section {{ font-family:{FONT_HEAD}; font-size:24px; font-weight:700; font-style:italic; text-transform:uppercase;
  letter-spacing:.03em; margin:22px 0 6px; }}
.vr-section .accent {{ color:{LIME}; }}
.vr-sub {{ color:{MUTED}; font-size:13.5px; margin:-2px 0 10px; }}
.vr-stat-row {{ display:flex; gap:28px; flex-wrap:wrap; margin:10px 0 4px; }}
.vr-stat .v {{ font-family:{FONT_MONO}; font-size:30px; font-weight:700; }}
.vr-stat .l {{ font-size:15px; }}
.vr-stat .s {{ font-size:12px; color:{MUTED}; }}
.vr-note {{ font-size:15px; margin:10px 0; }}
.vr-note b {{ color:{LIME}; }}
.mono {{ font-family:{FONT_MONO}; }}
.c-lime {{ color:{LIME}; }} .c-red {{ color:{RED}; }} .c-cyan {{ color:{CYAN}; }} .c-amber {{ color:{AMBER}; }} .c-muted {{ color:{MUTED}; }}
</style>
"""
