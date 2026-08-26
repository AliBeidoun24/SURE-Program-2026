import streamlit as st
import pulp as pl
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ─────────────────────────────────────────────
# PAGE SETUP
# ─────────────────────────────────────────────
st.set_page_config(page_title="Microgrid MILP Optimizer", layout="wide")

# Default DTE time-of-use grid price ($/kWh) — used by the DAILY tab
DEFAULT_GRID_PRICE = [
    0.08,0.08,0.08,0.08,0.08,0.08,   # 12am–5am  off-peak
    0.10,0.10,                         # 6–7am     shoulder
    0.14,0.14,0.14,0.14,               # 8–11am    on-peak
    0.18,0.18,0.18,0.18,0.18,          # 12–4pm    peak
    0.14,0.14,                         # 5–6pm     shoulder
    0.10,0.10,0.10,0.08,0.08           # 7–11pm    off-peak
]

# ── Real DTE D6.2 Primary Educational Institution rate (from tariff PDF) ──
DTE_ENERGY_ONPEAK   = 0.04535   # $/kWh on-peak
DTE_ENERGY_OFFPEAK  = 0.04235   # $/kWh off-peak
DTE_DEMAND_CAPACITY = 10.34     # $/kW of on-peak billing demand
DTE_DEMAND_NONCAP   = 3.99      # $/kW of on-peak billing demand
DTE_DISTRIBUTION    = 7.15      # $/kW of max demand (primary <24kV)
DTE_SERVICE_CHARGE  = 70.0      # $/month primary service charge
DTE_ONPEAK_START    = 7         # on-peak hours: 7am
DTE_ONPEAK_END      = 22        # ...through 11pm (hour 22 = 10-11pm block)

T = range(24)
N = 24
HOURS = list(range(24))

# ─────────────────────────────────────────────
# SHARED SIDEBAR
# ─────────────────────────────────────────────
with st.sidebar:
    st.title("Toggleables")
    st.divider()

    st.markdown("### POWER IN/OUT")
    use_pv          = st.toggle("  Solar PV",         value=True)
    use_bess        = st.toggle("  Battery Storage",  value=True)

    st.divider()

    st.markdown("### LOADS")
    st.caption("Isolate to shiftable loads")
    dr_hvac   = st.toggle("  HVAC",        value=True)
    dr_lights = st.toggle("  Lighting",    value=True)

    st.divider()

    st.markdown("### Demand Response")
    use_dr = st.toggle("Enable Demand Response", value=False)
    if use_dr:
        st.success("DR is active")
    else:
        st.info("DR is inactive")

    st.divider()
    st.caption("Ali Beidoun SURE 2026")


# ═════════════════════════════════════════════
# TABS
# ═════════════════════════════════════════════
tab_day, tab_month = st.tabs(["📅  Daily Analysis", "📆  Monthly Bill (DTE D6.2)"])


# ═════════════════════════════════════════════════════════════════════
# TAB 1 — DAILY  (your existing tool, essentially unchanged)
# ═════════════════════════════════════════════════════════════════════
with tab_day:
    st.markdown("# Microgrid MILP Optimizer — Daily")
    st.divider()

    # ── Section 1: Load Data ──
    st.markdown("## 1: Load Data")
    col_upload, col_graph = st.columns([1, 2])

    with col_upload:
        st.markdown("**CSV of Load**")
        st.caption("Required columns: `hour`, `load`, `pv`")
        uploaded_file = st.file_uploader("", type=["csv"], label_visibility="collapsed", key="day_load")
        if uploaded_file is not None:
            df_input = pd.read_csv(uploaded_file)
            load_data = df_input["load"].tolist()
            pv_data   = df_input["pv"].tolist()
        else:
            st.info("No data uploaded")
            load_data = [0]
            pv_data   = [0]

    # PV capacity defined here so the graph reacts to it (moved up from Section 4)
    with col_upload:
        if use_pv:
            pv_capacity = 1
        else:
            pv_capacity = 0.0

    with col_graph:
        pvAvailable_disp = [p * pv_capacity for p in pv_data] if use_pv else [0]*len(load_data)
        fig_load = go.Figure()
        fig_load.add_trace(go.Scatter(x=list(range(len(load_data))), y=load_data, name="Total Load",
                                      fill="tozeroy", line=dict(color="#06B6D4", width=2)))
        if use_pv:
            fig_load.add_trace(go.Scatter(x=list(range(len(pv_data))), y=pvAvailable_disp,
                                          name="PV Available (kW)", fill="tozeroy",
                                          line=dict(color="#F59E0B", width=2),
                                          fillcolor="rgba(245,158,11,0.15)"))
        fig_load.update_layout(title="24-Hour Load & PV Profile", xaxis_title="Hour", yaxis_title="kW",
                               height=280, margin=dict(t=40,b=30,l=40,r=20),
                               legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig_load, use_container_width=True, key="day_chart_load")

    # ── Section 2: Grid Pricing ──
    st.markdown("## 2: Grid Pricing")

    if use_dr:
        st.markdown("**Demand Response Mode** — upload hourly rates or use defaults")
        dr_col1, dr_col2 = st.columns([1, 2])
        with dr_col1:
            price_file = st.file_uploader("Upload price CSV (columns: hour, price)", type=["csv"], key="day_price")
            if price_file is not None:
                df_price = pd.read_csv(price_file)
                gridPrice = df_price["price"].tolist()
                st.success("Custom price schedule loaded")
            else:
                st.info("No file — using DTE TOU defaults")
                gridPrice = DEFAULT_GRID_PRICE.copy()

            #st.markdown("**DR Event Window**")
            dr_start = 12 #st.slider("Event start hour", 0, 23, 12, key="day_drstart")
            dr_end   = 17 #st.slider("Event end hour",   0, 23, 17, key="day_drend")


        with dr_col2:
            fig_price = go.Figure()
            fig_price.add_trace(go.Bar(x=HOURS, y=gridPrice,
                                       marker_color=["#EF4444" if gridPrice[t] >= 0.15 else "#06B6D4" for t in T],
                                       name="Grid Price"))
            fig_price.update_layout(title="Hourly Grid Price Schedule", xaxis_title="Hour",
                                    yaxis_title="$/kWh", height=280, margin=dict(t=40,b=30,l=40,r=20))
            st.plotly_chart(fig_price, use_container_width=True, key="day_chart_price")
    else:
        flat_col1, flat_col2 = st.columns([1, 2])
        with flat_col1:
            flat_rate = st.number_input("Grid Price ($/kWh)", value=0.20, step=0.01, key="day_flat")
            gridPrice = [flat_rate] * N
            hvac_low = lights_low = 0.0
            dr_start, dr_end = 0, 23
        with flat_col2:
            fig_flat = go.Figure()
            fig_flat.add_trace(go.Bar(x=HOURS, y=gridPrice, marker_color="#06B6D4", name="Grid Price"))
            fig_flat.update_layout(title="Flat Rate Grid Price", xaxis_title="Hour",
                                   yaxis_title="$/kWh", height=280, margin=dict(t=40,b=30,l=40,r=20))
            st.plotly_chart(fig_flat, use_container_width=True, key="day_chart_flat")


    # ── Section 3: Battery & Grid ──
    st.markdown("## 3: Battery & Grid Parameters")
    m_feed_price = 0.04 #st.number_input("Feed-in Price ($/kWh)", value=0.04, step=0.01, key="month_feed")
    m_P_G2B_max  = 250 #st.number_input("Max Grid Import (kW)",  value=250.0, step=10.0, key="month_gimport")

    if use_bess:
            E_BESS_max     = st.number_input("Battery Capacity (kWh)", value=200.0, step=10.0, key="day_bcap")
            E_BESS_min     = st.number_input("Battery Min (kWh)",      value=20.0,  step=5.0, key="day_bmin")
            E_BESS_initial = E_BESS_max * 0.5
    else:
            E_BESS_max = E_BESS_min = E_BESS_initial = 0.0
            st.info("BESS disabled")

    pvAvailable = [p * pv_capacity for p in pv_data] if use_pv else [0.0] * len(load_data)

    st.divider()

    # ── SOLVE (Daily) ──
    if st.button("⚡  Run Daily Optimization", type="primary", use_container_width=True, key="day_solve"):
        if len(load_data) < 24:
            st.error("Please upload a load CSV with 24 hours of data before solving.")
            st.stop()

        with st.spinner("Solving daily MILP..."):
            P_BESS_charge_max    = E_BESS_max * 0.25 if use_bess else 0.0
            P_BESS_discharge_max = E_BESS_max * 0.25 if use_bess else 0.0
            eta_A2D = 0.92; eta_D2A = 0.92
            C_c = 0.01; C_dc = 0.01; DR_incentive = 0.05

            if use_dr:
                hvac_fraction = 0.45
                lighting_kw   = 35.0
                lighting_profile = [0.1,0.1,0.1,0.1,0.1,0.1,0.3,0.7,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,0.9,0.8,0.6,0.4,0.2,0.1,0.1,0.1]
                hvac_load_arr = [load_data[t] * hvac_fraction for t in T]
                lighting_load = [lighting_kw * lighting_profile[t] for t in T]
                hvac_low   = 0.30 if dr_hvac   else 0.0
                lights_low = 0.15 if dr_lights else 0.0
                max_shed = [hvac_load_arr[t]*hvac_low + lighting_load[t]*lights_low for t in T]
                for t in T:
                    if not (dr_start <= t <= dr_end):
                        max_shed[t] = 0.0
                max_shiftable = [hvac_load_arr[t]*hvac_low + lighting_load[t]*lights_low for t in T]
            else:
                max_shed = [0.0]*N
                max_shiftable = [0.0]*N

            prob = pl.LpProblem("Daily_MILP", pl.LpMinimize)
            pG2B = pl.LpVariable.dicts("pG2B", T, lowBound=0)
            pBC  = pl.LpVariable.dicts("pBC",  T, lowBound=0)
            pBD  = pl.LpVariable.dicts("pBD",  T, lowBound=0)
            pPV  = pl.LpVariable.dicts("pPV",  T, lowBound=0)
            pShed= pl.LpVariable.dicts("pShed",T, lowBound=0)
            pSo  = pl.LpVariable.dicts("pSo",  T, lowBound=0)
            pSi  = pl.LpVariable.dicts("pSi",  T, lowBound=0)
            if use_bess and E_BESS_max > 0:
                EB = pl.LpVariable.dicts("EB", T, lowBound=E_BESS_min, upBound=E_BESS_max)
            else:
                EB = {t: 0 for t in T}
            Ic = pl.LpVariable.dicts("Ic", T, cat="Binary")
            Id = pl.LpVariable.dicts("Id", T, cat="Binary")

            prob += pl.lpSum(pG2B[t]*gridPrice[t] + C_c*pBC[t] + C_dc*pBD[t]
                             - pShed[t]*(gridPrice[t]+DR_incentive) for t in T)

            for t in T:
                prob += pShed[t] <= max_shed[t]
                prob += pSo[t] <= max_shiftable[t]
                prob += pSi[t] <= max_shiftable[t] + load_data[t]*0.25
                prob += (pG2B[t] + pPV[t] + eta_D2A*pBD[t]
                         == (load_data[t]-pShed[t]-pSo[t]+pSi[t]) + pBC[t]/eta_A2D)
                prob += pPV[t] <= pvAvailable[t]
                if use_bess and E_BESS_max > 0:
                    prob += pBC[t] <= Ic[t]*P_BESS_charge_max
                    prob += pBD[t] <= Id[t]*P_BESS_discharge_max
                    prob += Ic[t] + Id[t] <= 1
                else:
                    prob += pBC[t] == 0
                    prob += pBD[t] == 0
                prob += pG2B[t] <= m_P_G2B_max

            prob += pl.lpSum(pSo[t] for t in T) == pl.lpSum(pSi[t] for t in T)
            if use_bess and E_BESS_max > 0:
                prob += EB[0] == E_BESS_initial + pBC[0]*eta_A2D - pBD[0]/eta_D2A
                for t in range(1, N):
                    prob += EB[t] == EB[t-1] + pBC[t]*eta_A2D - pBD[t]/eta_D2A
                prob += EB[0] == EB[N-1]

            prob.solve(pl.PULP_CBC_CMD(msg=0))
            status = pl.LpStatus[prob.status]

        if status in ("Optimal", "Infeasible") and pl.value(prob.objective) is not None:
            total_cost = pl.value(prob.objective)
            pG2B_v = [pG2B[t].varValue or 0 for t in T]
            pPV_v  = [pPV[t].varValue  or 0 for t in T]
            pDis_v = [pBD[t].varValue  or 0 for t in T]
            pShed_v= [pShed[t].varValue or 0 for t in T]
            pSout_v= [pSo[t].varValue  or 0 for t in T]
            pSin_v = [pSi[t].varValue  or 0 for t in T]
            EB_v   = [EB[t].varValue or 0 for t in T] if (use_bess and E_BESS_max>0) else [0.0]*N
            net_load = [load_data[t]-pShed_v[t]-pSout_v[t]+pSin_v[t] for t in T]

            if use_dr:
                st.success(f"✅ Solved with Demand Response — Total Cost: ${total_cost:.2f}")
            else:
                st.success(f"✅ Solved (flat rate, no DR) — Total Cost: ${total_cost:.2f}")

            k1,k2,k3,k4 = st.columns(4)
            k1.metric("Total Daily Cost", f"${total_cost:.2f}")
            k2.metric("Grid Bought", f"{sum(pG2B_v):.1f} kWh")
            k3.metric("PV Used", f"{sum(pPV_v):.1f} kWh")
            k4.metric("DR Shed", f"{sum(pShed_v):.1f} kWh")

            st.divider()
            fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                                subplot_titles=("Power Flows (kW)", "Battery SOC (kWh)"),
                                vertical_spacing=0.12, row_heights=[0.65, 0.35])
            fig.add_trace(go.Scatter(x=HOURS, y=load_data, name="Original Load",
                                     line=dict(color="#94A3B8", dash="dot")), row=1, col=1)
            fig.add_trace(go.Scatter(x=HOURS, y=net_load, name="Net Demand",
                                     line=dict(color="#F8FAFC", width=2)), row=1, col=1)
            fig.add_trace(go.Scatter(x=HOURS, y=pPV_v, name="PV Used", fill="tozeroy",
                                     line=dict(color="#F59E0B"), fillcolor="rgba(245,158,11,0.2)"), row=1, col=1)
            fig.add_trace(go.Scatter(x=HOURS, y=pG2B_v, name="Grid Import",
                                     line=dict(color="#06B6D4")), row=1, col=1)
            fig.add_trace(go.Scatter(x=HOURS, y=pDis_v, name="BESS Discharge",
                                     line=dict(color="#10B981")), row=1, col=1)
            if use_dr:
                fig.add_trace(go.Bar(x=HOURS, y=pShed_v, name="DR Shed",
                                     marker_color="rgba(239,68,68,0.6)"), row=1, col=1)
            if use_bess and E_BESS_max > 0:
                fig.add_trace(go.Scatter(x=HOURS, y=EB_v, name="Battery SOC", fill="tozeroy",
                                         line=dict(color="#10B981"), fillcolor="rgba(16,185,129,0.2)"), row=2, col=1)
            fig.update_layout(height=520, legend=dict(orientation="h", y=-0.08),
                              margin=dict(t=50, b=20, l=40, r=20))
            fig.update_xaxes(title_text="Hour", row=2, col=1)
            st.plotly_chart(fig, use_container_width=True, key="day_chart_dispatch")

            # Peak shaving summary
            st.divider()
            st.markdown("### Load Shifting & Peak Shaving")
            total_shifted = sum(pSout_v)
            peak_before = max(load_data)
            peak_after  = max(net_load)
            s1,s2,s3,s4 = st.columns(4)
            s1.metric("Total Load Shifted", f"{total_shifted:.1f} kWh")
            s2.metric("Peak Before", f"{peak_before:.0f} kW")
            s3.metric("Peak After", f"{peak_after:.0f} kW")
            s4.metric("Peak Reduction", f"{peak_before-peak_after:.0f} kW",
                      delta=f"-{((peak_before-peak_after)/peak_before*100):.1f}%" if peak_before>0 else None,
                      delta_color="inverse")

            results_df = pd.DataFrame({
                "Hour": HOURS,
                "Load (kW)": [round(load_data[t],2) for t in T],
                "DR Shed": [round(pShed_v[t],2) for t in T],
                "Shift Out": [round(pSout_v[t],2) for t in T],
                "Shift In": [round(pSin_v[t],2) for t in T],
                "Net Demand": [round(net_load[t],2) for t in T],
                "PV Used": [round(pPV_v[t],2) for t in T],
                "Grid Buy": [round(pG2B_v[t],2) for t in T],
                "BESS SOC": [round(EB_v[t],2) for t in T],
            })
            st.dataframe(results_df, hide_index=True, use_container_width=True, key="day_table")
            st.download_button("⬇️ Download Results CSV", results_df.to_csv(index=False),
                               "daily_results.csv", "text/csv", use_container_width=True, key="day_dl")
        else:
            st.error(f"Solver status: {status}. Try relaxing constraints.")


# ═════════════════════════════════════════════════════════════════════
# TAB 2 — MONTHLY  
# ═════════════════════════════════════════════════════════════════════
with tab_month:
    st.markdown("# Microgrid MILP Optimizer — Monthly")
    st.divider()

    # ── Section 1: Load Data ──
    st.markdown("## 1: Load Data")
    mcol_upload, mcol_graph = st.columns([1, 2])

    with mcol_upload:
        st.markdown("**CSV of Load (full month)**")
        st.caption("Required columns: `hour`, `load`, `pv`  (~720 rows, one per hour)")
        m_uploaded_file = st.file_uploader("", type=["csv"], label_visibility="collapsed", key="month_load")
        if m_uploaded_file is not None:
            m_df_input = pd.read_csv(m_uploaded_file)
            m_load_data = m_df_input["load"].tolist()
            m_pv_data   = m_df_input["pv"].tolist()
            # hour column sets on/off-peak; if absent, infer from row order
            if "hour" in m_df_input.columns:
                m_hour = m_df_input["hour"].tolist()
            else:
                m_hour = [i % 24 for i in range(len(m_load_data))]
        else:
            st.info("No data uploaded")
            m_load_data = [0]
            m_pv_data   = [0]
            m_hour      = [0]

    # length of the month, and index range (analogous to T/N/HOURS on Tab 1)
    m_len   = len(m_load_data)
    M       = range(m_len)
    M_HOURS = list(range(m_len))

    # PV capacity defined here so the graph reacts to it (moved up from Section 4)
    with mcol_upload:
        if use_pv:
            m_pv_capacity = 1
        else:
            m_pv_capacity = 0.0

    with mcol_graph:
        m_pvAvailable_disp = [p * m_pv_capacity for p in m_pv_data] if use_pv else [0]*m_len
        m_fig_load = go.Figure()
        m_fig_load.add_trace(go.Scatter(x=M_HOURS, y=m_load_data, name="Total Load",
                                        fill="tozeroy", line=dict(color="#06B6D4", width=1)))
        if use_pv:
            m_fig_load.add_trace(go.Scatter(x=M_HOURS, y=m_pvAvailable_disp,
                                            name="PV Available (kW)", fill="tozeroy",
                                            line=dict(color="#F59E0B", width=1),
                                            fillcolor="rgba(245,158,11,0.15)"))
        m_fig_load.update_layout(title="Monthly Load & PV Profile", xaxis_title="Hour of Month", yaxis_title="kW",
                                 height=280, margin=dict(t=40,b=30,l=40,r=20),
                                 legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(m_fig_load, use_container_width=True, key="month_chart_load")

    # ── Section 2: Grid Pricing ──
    st.markdown("## 2: Grid Pricing")

    if use_dr:
        st.markdown("**Demand Response Mode** — upload hourly rates or use defaults")
        m_dr_col1, m_dr_col2 = st.columns([1, 2])
        with m_dr_col1:
            m_price_file = st.file_uploader("Upload price CSV (columns: hour, price)", type=["csv"], key="month_price")
            if m_price_file is not None:
                m_df_price = pd.read_csv(m_price_file)
                m_price_24 = m_df_price["price"].tolist()
                st.success("Custom price schedule loaded")
            else:
                st.info("No file — using DTE TOU defaults")
                m_price_24 = DEFAULT_GRID_PRICE.copy()
            # tile the 24-hour price across the whole month by hour-of-day
            gridPrice_m = [m_price_24[m_hour[i] % 24] for i in M]

            m_dr_start = 12 #st.slider("Event start hour", 0, 23, 12, key="day_drstart")
            m_dr_end   = 17 #st.slider("Event end hour",   0, 23, 17, key="day_drend")

            m_hvac_low   = 0.30 if dr_hvac   else 0.0
            m_lights_low = 0.15 if dr_lights else 0.0

        with m_dr_col2:
            m_fig_price = go.Figure()
            m_fig_price.add_trace(go.Bar(x=HOURS, y=m_price_24,
                                         marker_color=["#EF4444" if m_price_24[t] >= 0.15 else "#06B6D4" for t in T],
                                         name="Grid Price"))
            m_fig_price.update_layout(title="Hourly Grid Price Schedule (one day, tiled all month)", xaxis_title="Hour",
                                      yaxis_title="$/kWh", height=280, margin=dict(t=40,b=30,l=40,r=20))
            st.plotly_chart(m_fig_price, use_container_width=True, key="month_chart_price")
    else:
        m_flat_col1, m_flat_col2 = st.columns([1, 2])
        with m_flat_col1:
            m_price_file = st.file_uploader("Upload price CSV (columns: hour, price)", type=["csv"], key="month_price_off")
            if m_price_file is not None:
                m_df_price = pd.read_csv(m_price_file)
                m_price_24 = m_df_price["price"].tolist()
                st.success("Custom price schedule loaded")
            else:
                m_flat_rate = st.number_input("Grid Price ($/kWh)", value=0.20, step=0.01, key="month_flat")
                m_price_24  = [m_flat_rate] * N
            # tile the 24-hour price across the whole month by hour-of-day
            gridPrice_m = [m_price_24[m_hour[i] % 24] for i in M]
            m_dr_start, m_dr_end = 0, 23
        with m_flat_col2:
            m_fig_flat = go.Figure()
            m_fig_flat.add_trace(go.Bar(x=HOURS, y=m_price_24, marker_color="#06B6D4", name="Grid Price"))
            m_fig_flat.update_layout(title="Grid Price Schedule", xaxis_title="Hour",
                                     yaxis_title="$/kWh", height=280, margin=dict(t=40,b=30,l=40,r=20))
            st.plotly_chart(m_fig_flat, use_container_width=True, key="month_chart_flat")

    # ── Section 3: Battery & Grid ──
    st.markdown("## 3: Battery & Grid Parameters")
    m_feed_price = 0.04 #st.number_input("Feed-in Price ($/kWh)", value=0.04, step=0.01, key="month_feed")
    m_P_G2B_max  = 250 #st.number_input("Max Grid Import (kW)",  value=250.0, step=10.0, key="month_gimport")

    if use_bess:
            m_E_BESS_max     = st.number_input("Battery Capacity (kWh)", value=200.0, step=10.0, key="month_bcap")
            m_E_BESS_min     = st.number_input("Battery Min (kWh)",      value=20.0,  step=5.0, key="month_bmin")
            m_E_BESS_initial = m_E_BESS_max * 0.5
    else:
            m_E_BESS_max = m_E_BESS_min = m_E_BESS_initial = 0.0
            st.info("BESS disabled")

    m_pvAvailable = [p * m_pv_capacity for p in m_pv_data] if use_pv else [0.0] * m_len

    st.divider()

    # ── SOLVE (Monthly) ──
    if st.button("⚡  Run Monthly Optimization", type="primary", use_container_width=True, key="month_solve"):
        if m_len < 24:
            st.error("Please upload a load CSV with at least 24 hours of data before solving.")
            st.stop()

        with st.spinner(f"Solving monthly MILP over {m_len} hours... this can take up to a minute."):
            m_P_BESS_charge_max    = m_E_BESS_max * 0.25 if use_bess else 0.0
            m_P_BESS_discharge_max = m_E_BESS_max * 0.25 if use_bess else 0.0
            eta_A2D = 0.92; eta_D2A = 0.92
            C_c = 0.01; C_dc = 0.01; DR_incentive = 0.05

            # on-peak mask (demand charge + DR only apply on-peak, by hour-of-day)
            m_onpeak = [DTE_ONPEAK_START <= (m_hour[i] % 24) <= DTE_ONPEAK_END for i in M]

            if use_dr:
                m_hvac_fraction = 0.45
                m_lighting_kw   = 35.0
                m_lighting_profile = [0.1,0.1,0.1,0.1,0.1,0.1,0.3,0.7,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,0.9,0.8,0.6,0.4,0.2,0.1,0.1,0.1]
                m_hvac_load_arr = [m_load_data[i] * m_hvac_fraction for i in M]
                m_lighting_load = [m_lighting_kw * m_lighting_profile[m_hour[i] % 24] for i in M]
                m_max_shed = [m_hvac_load_arr[i]*m_hvac_low + m_lighting_load[i]*m_lights_low for i in M]
                for i in M:
                    if not (m_dr_start <= (m_hour[i] % 24) <= m_dr_end):
                        m_max_shed[i] = 0.0
                m_max_shiftable = [m_hvac_load_arr[i]*m_hvac_low + m_lighting_load[i]*m_lights_low for i in M]
            else:
                m_max_shed = [0.0]*m_len
                m_max_shiftable = [0.0]*m_len

            prob = pl.LpProblem("Monthly_MILP", pl.LpMinimize)
            pG2B = pl.LpVariable.dicts("pG2B", M, lowBound=0)
            pBC  = pl.LpVariable.dicts("pBC",  M, lowBound=0)
            pBD  = pl.LpVariable.dicts("pBD",  M, lowBound=0)
            pPV  = pl.LpVariable.dicts("pPV",  M, lowBound=0)
            pShed= pl.LpVariable.dicts("pShed",M, lowBound=0)
            pSo  = pl.LpVariable.dicts("pSo",  M, lowBound=0)
            pSi  = pl.LpVariable.dicts("pSi",  M, lowBound=0)
            if use_bess and m_E_BESS_max > 0:
                EB = pl.LpVariable.dicts("EB", M, lowBound=m_E_BESS_min, upBound=m_E_BESS_max)
            else:
                EB = {i: 0 for i in M}
            Ic = pl.LpVariable.dicts("Ic", M, cat="Binary")
            Id = pl.LpVariable.dicts("Id", M, cat="Binary")

            # THE KEY EXTRA: one shared monthly peak across all on-peak hours
            m_peak = pl.LpVariable("monthly_peak", lowBound=0)
            m_demand_rate = DTE_DEMAND_CAPACITY + DTE_DEMAND_NONCAP + DTE_DISTRIBUTION

            # Objective = Tab 1 energy objective (summed over the month)
            #             + demand charge on the shared peak + fixed service charge
            prob += (pl.lpSum(pG2B[i]*gridPrice_m[i] + C_c*pBC[i] + C_dc*pBD[i]
                              - pShed[i]*(gridPrice_m[i]+DR_incentive) for i in M)
                     + m_demand_rate * m_peak
                     + DTE_SERVICE_CHARGE)

            for i in M:
                prob += pShed[i] <= m_max_shed[i]
                prob += pSo[i] <= m_max_shiftable[i]
                prob += pSi[i] <= m_max_shiftable[i] + m_load_data[i]*0.25
                prob += (pG2B[i] + pPV[i] + eta_D2A*pBD[i]
                         == (m_load_data[i]-pShed[i]-pSo[i]+pSi[i]) + pBC[i]/eta_A2D)
                prob += pPV[i] <= m_pvAvailable[i]
                if use_bess and m_E_BESS_max > 0:
                    prob += pBC[i] <= Ic[i]*m_P_BESS_charge_max
                    prob += pBD[i] <= Id[i]*m_P_BESS_discharge_max
                    prob += Ic[i] + Id[i] <= 1
                else:
                    prob += pBC[i] == 0
                    prob += pBD[i] == 0
                prob += pG2B[i] <= m_P_G2B_max
                # shared peak >= grid import in every on-peak hour
                if m_onpeak[i]:
                    prob += m_peak >= pG2B[i]

            prob += pl.lpSum(pSo[i] for i in M) == pl.lpSum(pSi[i] for i in M)
            if use_bess and m_E_BESS_max > 0:
                prob += EB[0] == m_E_BESS_initial + pBC[0]*eta_A2D - pBD[0]/eta_D2A
                for i in range(1, m_len):
                    prob += EB[i] == EB[i-1] + pBC[i]*eta_A2D - pBD[i]/eta_D2A
                prob += EB[0] == EB[m_len-1]

            prob.solve(pl.PULP_CBC_CMD(msg=0))
            status = pl.LpStatus[prob.status]

        if status in ("Optimal", "Infeasible") and pl.value(prob.objective) is not None:
            total_cost = pl.value(prob.objective)
            pG2B_v = [pG2B[i].varValue or 0 for i in M]
            pPV_v  = [pPV[i].varValue  or 0 for i in M]
            pDis_v = [pBD[i].varValue  or 0 for i in M]
            pShed_v= [pShed[i].varValue or 0 for i in M]
            pSout_v= [pSo[i].varValue  or 0 for i in M]
            pSin_v = [pSi[i].varValue  or 0 for i in M]
            EB_v   = [EB[i].varValue or 0 for i in M] if (use_bess and m_E_BESS_max>0) else [0.0]*m_len
            net_load = [m_load_data[i]-pShed_v[i]-pSout_v[i]+pSin_v[i] for i in M]

            # bill breakdown (demand charge is the new monthly piece)
            m_peak_v     = m_peak.varValue or 0
            m_energy_cost= sum(pG2B_v[i]*gridPrice_m[i] for i in M)
            m_demand_cost= m_demand_rate * m_peak_v

            if use_dr:
                st.success(f"✅ Solved with Demand Response — Monthly Bill: ${total_cost:,.2f}")
            else:
                st.success(f"✅ Solved (flat rate, no DR) — Monthly Bill: ${total_cost:,.2f}")

            k1,k2,k3,k4 = st.columns(4)
            k1.metric("Total Monthly Bill", f"${total_cost:,.2f}")
            k2.metric("Energy Charge", f"${m_energy_cost:,.2f}")
            k3.metric("Demand Charge", f"${m_demand_cost:,.2f}")
            k4.metric("Billed Peak", f"{m_peak_v:.1f} kW")

            st.divider()
            m_fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                                  subplot_titles=("Power Flows (kW)", "Battery SOC (kWh)"),
                                  vertical_spacing=0.12, row_heights=[0.65, 0.35])
            m_fig.add_trace(go.Scatter(x=M_HOURS, y=m_load_data, name="Original Load",
                                       line=dict(color="#94A3B8", dash="dot", width=1)), row=1, col=1)
            m_fig.add_trace(go.Scatter(x=M_HOURS, y=net_load, name="Net Demand",
                                       line=dict(color="#F8FAFC", width=1)), row=1, col=1)
            m_fig.add_trace(go.Scatter(x=M_HOURS, y=pPV_v, name="PV Used", fill="tozeroy",
                                       line=dict(color="#F59E0B", width=1), fillcolor="rgba(245,158,11,0.2)"), row=1, col=1)
            m_fig.add_trace(go.Scatter(x=M_HOURS, y=pG2B_v, name="Grid Import",
                                       line=dict(color="#06B6D4", width=1)), row=1, col=1)
            m_fig.add_trace(go.Scatter(x=M_HOURS, y=pDis_v, name="BESS Discharge",
                                       line=dict(color="#10B981", width=1)), row=1, col=1)
            if use_dr:
                m_fig.add_trace(go.Bar(x=M_HOURS, y=pShed_v, name="DR Shed",
                                       marker_color="rgba(239,68,68,0.6)"), row=1, col=1)
            m_fig.add_hline(y=m_peak_v, line_dash="dash", line_color="#EF4444",
                            annotation_text=f"Billed Peak {m_peak_v:.0f} kW", row=1, col=1)
            if use_bess and m_E_BESS_max > 0:
                m_fig.add_trace(go.Scatter(x=M_HOURS, y=EB_v, name="Battery SOC", fill="tozeroy",
                                           line=dict(color="#10B981", width=1), fillcolor="rgba(16,185,129,0.2)"), row=2, col=1)
            m_fig.update_layout(height=520, legend=dict(orientation="h", y=-0.08),
                                margin=dict(t=50, b=20, l=40, r=20))
            m_fig.update_xaxes(title_text="Hour of Month", row=2, col=1)
            st.plotly_chart(m_fig, use_container_width=True, key="month_chart_dispatch")

            # Peak shaving summary
            st.divider()
            st.markdown("### Load Shifting & Peak Shaving")
            total_shifted = sum(pSout_v)
            peak_before = max(m_load_data)
            peak_after  = max(net_load)
            s1,s2,s3,s4 = st.columns(4)
            s1.metric("Total Load Shifted", f"{total_shifted:,.1f} kWh")
            s2.metric("Peak Before", f"{peak_before:.0f} kW")
            s3.metric("Peak After", f"{peak_after:.0f} kW")
            s4.metric("Peak Reduction", f"{peak_before-peak_after:.0f} kW",
                      delta=f"-{((peak_before-peak_after)/peak_before*100):.1f}%" if peak_before>0 else None,
                      delta_color="inverse")

            m_results_df = pd.DataFrame({
                "Hour of Month": M_HOURS,
                "Hour of Day": [m_hour[i] % 24 for i in M],
                "Load (kW)": [round(m_load_data[i],2) for i in M],
                "DR Shed": [round(pShed_v[i],2) for i in M],
                "Shift Out": [round(pSout_v[i],2) for i in M],
                "Shift In": [round(pSin_v[i],2) for i in M],
                "Net Demand": [round(net_load[i],2) for i in M],
                "PV Used": [round(pPV_v[i],2) for i in M],
                "Grid Buy": [round(pG2B_v[i],2) for i in M],
                "BESS SOC": [round(EB_v[i],2) for i in M],
            })
            st.dataframe(m_results_df, hide_index=True, use_container_width=True, key="month_table")
            st.download_button("⬇️ Download Results CSV", m_results_df.to_csv(index=False),
                               "monthly_results.csv", "text/csv", use_container_width=True, key="month_dl")

            st.caption(f"Energy: ${m_energy_cost:,.2f}  ·  Demand ({m_demand_rate:.2f}/kW × {m_peak_v:.1f}kW): "
                       f"${m_demand_cost:,.2f}  ·  Service: ${DTE_SERVICE_CHARGE:.0f}  =  ${total_cost:,.2f}")
        else:
            st.error(f"Solver status: {status}. Try relaxing constraints.")