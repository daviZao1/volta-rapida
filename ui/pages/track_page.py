"""PISTA — uma volta no mapa (desenho sincronizado ou satélite) e nomes das curvas."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core.compare import lap_profile
from core.laps import lap_data
from core.models import STATUS_LABEL
from core.track import detect_track_corners, load_track, save_track, track_key
from ui import theme as T
from ui.components import fmt_lap, html, n, section
from viz.charts import profile_chart
from viz.track_map import SPEED_SCALE, synced_panel_html


def satellite_figure(profile: pd.DataFrame, corners) -> go.Figure:
    """Traçado sobre imagem de satélite (Esri World Imagery; precisa de internet)."""
    dist = profile["dist_m"].to_numpy()
    fig = go.Figure()
    fig.add_trace(go.Scattermap(lat=profile["lat_ref"], lon=profile["lon_ref"], mode="markers",
                                marker=dict(size=6, color=profile["speed_ref"], colorscale=SPEED_SCALE,
                                            colorbar=dict(title="km/h", thickness=10, len=0.6,
                                                          tickfont=dict(color=T.MUTED))),
                                customdata=dist, hovertemplate="%{customdata:.0f} m · %{marker.color:.1f} km/h<extra></extra>",
                                showlegend=False))
    lat_c, lon_c, txt = [], [], []
    for c in corners:
        i = int(np.argmin(np.abs(dist - c.apex_m)))
        lat_c.append(profile["lat_ref"].iloc[i]); lon_c.append(profile["lon_ref"].iloc[i]); txt.append(f"C{c.number}")
    fig.add_trace(go.Scattermap(lat=lat_c, lon=lon_c, mode="markers+text", text=txt, textposition="top right",
                                textfont=dict(color="#FFFFFF", size=13), marker=dict(size=9, color=T.LIME),
                                hoverinfo="skip", showlegend=False))
    fig.update_layout(
        map=dict(style="white-bg", center=dict(lat=float(profile["lat_ref"].mean()), lon=float(profile["lon_ref"].mean())),
                 zoom=16.6, layers=[dict(below="traces", sourcetype="raster", sourceattribution="Esri World Imagery",
                                         source=["https://server.arcgisonline.com/ArcGIS/rest/services/"
                                                 "World_Imagery/MapServer/tile/{z}/{y}/{x}"])]),
        height=560, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=T.SURFACE)
    return fig


def render(ctx):
    laps, best = ctx.laps, ctx.best
    t_replay, t_names = st.tabs(["Replay", "Curvas da pista"])

    with t_replay:
        options = {f"V{l.number} · {fmt_lap(l.lap_time_s)} · {STATUS_LABEL[l.status]}"
                   + (" · 🏆" if l is best else ""): l for l in laps if l.status not in ("saida_box", "parcial")}
        labels = list(options)
        c1, c2 = st.columns([3, 1.2])
        default = next(i for i, k in enumerate(labels) if options[k] is best)
        chosen = options[c1.selectbox("Volta", labels, index=default)]
        view = c2.radio("Visual", ["Desenho", "Satélite"], horizontal=True,
                        help="Satélite precisa de internet.") if ctx.gps else "Desenho"

        prof = lap_profile(ctx.session, chosen)
        from core.track import corners_for_profile
        corners = corners_for_profile(ctx.session, prof, ctx.best_profile)
        d = lap_data(ctx.session, chosen)
        html(f"""<div class="vr-stat-row">
          <div class="vr-stat"><div class="v c-lime">{fmt_lap(chosen.lap_time_s)}</div><div class="s">tempo · V{chosen.number}</div></div>
          <div class="vr-stat"><div class="v">{n(d['speed_kmh'].max(), 1)}</div><div class="s">km/h máx.</div></div>
          <div class="vr-stat"><div class="v">{n(d['speed_kmh'].min(), 1)}</div><div class="s">km/h mín.</div></div>
          <div class="vr-stat"><div class="v">{n(d['speed_kmh'].mean(), 1)}</div><div class="s">km/h média</div></div>
          <div class="vr-stat"><div class="v">{chosen.distance_m:.0f}</div><div class="s">metros</div></div>
        </div>""")
        if not ctx.gps:
            st.info("Arquivo sem GPS: mapa indisponível.")
            st.plotly_chart(profile_chart(prof, corners, f"V{chosen.number}"), width="stretch", theme=None)
        elif view == "Satélite":
            st.plotly_chart(satellite_figure(prof, corners), width="stretch", theme=None)
            st.caption("Imagem: Esri World Imagery. Cores = velocidade (mais claro = mais rápido).")
        else:
            vid = ctx.extras.get("video")
            video = dict(vid, ref_t0=chosen.start_s) if vid else None
            panel, h = synced_panel_html(prof, corners, profile_chart(prof, corners, f"V{chosen.number}"),
                                         "speed", f"V{chosen.number}", video=video)
            st.iframe(panel, height=h)
            st.caption("Passe o mouse no gráfico para ver o ponto no mapa (e vice-versa). Clique numa curva para dar zoom.")

    with t_names:
        key = track_key(ctx.session)
        section(f"Curvas da pista · {key}", "A numeração vale para todas as sessões nesta pista.")
        if not ctx.gps:
            st.info("Sem GPS: as curvas são detectadas pela velocidade a cada análise e não ficam salvas.")
            return
        track = load_track(key) or []
        names = pd.DataFrame({"curva": [f"C{t.number}" for t in track], "nome": [t.name for t in track]})
        edited = st.data_editor(names, hide_index=True, disabled=["curva"], width="stretch", key="track_names")
        b1, b2 = st.columns(2)
        if b1.button("Salvar nomes"):
            for t, nm in zip(track, edited["nome"]):
                t.name = str(nm or "").strip()
            save_track(key, track)
            st.rerun()
        if b2.button("Redetectar curvas pela melhor volta",
                     help="Apaga a numeração atual e detecta de novo. Os nomes serão perdidos."):
            save_track(key, detect_track_corners(ctx.best_profile))
            st.rerun()
        st.caption(f"Arquivo: data/tracks/{key}.json")
