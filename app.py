"""Streamlit chat UI for TripAgent with approvals, route map, and timeline."""
from __future__ import annotations
import os
import folium
import pandas as pd
import streamlit as st
from streamlit_folium import st_folium
from trip_agent.config import Config
from trip_agent.harness.agent import TripAgent, RunResult
from trip_agent.harness.logger import StepLogger
from trip_agent.harness.permissions import StreamlitApprovalHandler
from trip_agent.harness.reviewer import ReviewerAgent
from trip_agent.harness.state import AgentState
from trip_agent.llm.factory import create_client
from trip_agent.memory.store import MemoryStore
from trip_agent.providers.fixtures import FixtureProviders
from trip_agent.providers.live import LiveProviderBundle

st.set_page_config(page_title="TripAgent",page_icon="🧭",layout="wide")
st.title("TripAgent")
st.caption("Plan multi-stop day trips with verified routes and times.")

with st.sidebar:
    st.header("Settings")
    backend=st.selectbox("LLM backend",["ollama","anthropic","scripted"],index=0)
    model=st.text_input("Model",value="qwen3" if backend=="ollama" else "")
    step_limit=st.slider("Step limit",4,30,12)
    traffic_buffer=st.slider("Traffic buffer",1.0,2.0,1.3,0.05)
    reviewer_enabled=st.toggle("Enable independent reviewer",value=False)
    map_backend=st.selectbox("Map services",["live","fixture"],index=0)

settings_key=(backend,model,step_limit,traffic_buffer,reviewer_enabled,map_backend)
if st.session_state.get("agent_settings") != settings_key:
    if backend=="anthropic" and not model.strip():
        st.error("Enter an Anthropic model name; LLM_MODEL is required for this backend.")
        st.stop()
    cfg=Config.from_env(); cfg.backend=backend; cfg.model=model or cfg.model; cfg.max_steps=step_limit; cfg.traffic_buffer=traffic_buffer; cfg.enable_reviewer=reviewer_enabled
    provider=FixtureProviders() if map_backend=="fixture" else LiveProviderBundle(expiry_s=cfg.cache_expiry_seconds)
    client=create_client(cfg)
    reviewer=ReviewerAgent(create_client(cfg),provider) if reviewer_enabled else None
    st.session_state.agent=TripAgent(client,provider=provider,max_steps=step_limit,context_budget=max(1000,cfg.num_ctx-512),approval_handler=StreamlitApprovalHandler(),memory=MemoryStore(),reviewer=reviewer)
    st.session_state.agent_settings=settings_key
    st.session_state.trip_state=AgentState(semantic={"traffic_buffer":traffic_buffer})
    st.session_state.chat=[]
    st.session_state.last_result=None

agent: TripAgent=st.session_state.agent
state: AgentState=st.session_state.trip_state

for entry in st.session_state.chat:
    with st.chat_message(entry["role"]): st.markdown(entry["content"])

prompt=st.chat_input("Describe your trip or a revision…")
if prompt:
    st.session_state.chat.append({"role":"user","content":prompt})
    with st.chat_message("user"): st.markdown(prompt)
    result=agent.run(prompt,state)
    st.session_state.last_result=result
    if result.final_answer:
        st.session_state.chat.append({"role":"assistant","content":result.final_answer})
        with st.chat_message("assistant"): st.markdown(result.final_answer)

result: RunResult | None=st.session_state.get("last_result")
if result and result.pending:
    pending=result.pending
    if pending.get("kind")=="ask_user":
        st.info(pending.get("question","TripAgent needs clarification."))
        options=pending.get("options",[])
        answer=st.radio("Choose an answer",options) if options else st.text_input("Your answer",key="clarification")
        if st.button("Send answer"):
            next_result=agent.resume(state,answer)
            st.session_state.last_result=next_result
            if next_result.final_answer:
                st.session_state.chat.append({"role":"assistant","content":next_result.final_answer})
            st.rerun()
    elif pending.get("kind")=="approval":
        st.warning(f"Approval required: {pending.get('tool_name')} {pending.get('arguments',{})}")
        yes,no=st.columns(2)
        if yes.button("Approve",type="primary"):
            next_result=agent.resume(state,True); st.session_state.last_result=next_result
            if next_result.final_answer: st.session_state.chat.append({"role":"assistant","content":next_result.final_answer})
            st.rerun()
        if no.button("Deny"):
            next_result=agent.resume(state,False); st.session_state.last_result=next_result
            if next_result.final_answer: st.session_state.chat.append({"role":"assistant","content":next_result.final_answer})
            st.rerun()
    elif pending.get("kind")=="step_limit":
        st.warning("Step limit reached. The current plan has not been presented as verified.")

if result:
    left,right=st.columns([3,2])
    with left:
        st.subheader("Timeline")
        plan=result.final_plan or state.plans.get(state.latest_plan_id or "")
        if plan:
            rows=[]
            for timing in plan.timings:
                rows.append({"Stop":timing.name,"Arrive":timing.arrive.strftime("%H:%M"),"Leave":timing.leave.strftime("%H:%M"),"Stay (min)":timing.stay_min,"Leg (min)":timing.leg_min,"Wait (min)":timing.wait_min})
            if rows: st.dataframe(pd.DataFrame(rows),use_container_width=True,hide_index=True)
            st.metric("Total duration",f"{plan.total_min} min")
            st.metric("Slack",f"{plan.slack_min} min")
            active_buffer=state.request.traffic_buffer if state.request else traffic_buffer
            st.caption(f"Traffic buffer ×{active_buffer:.2f}; driving mode")
        else:
            st.caption("A verified route timeline will appear here after planning.")
    with right:
        st.subheader("Route map")
        place_rows=[]
        if plan and state.request:
            route_labels=[state.request.start,*plan.order,state.request.end]
            resolved=[(key,value) for key,value in state.resolved_places.items()]
            for label in route_labels:
                candidate=next((value for key,value in resolved if key.casefold()==label.casefold() or str(value.get("name","")).casefold()==label.casefold()),None)
                if candidate and candidate.get("lat") is not None and candidate.get("lon") is not None:
                    place_rows.append((label,candidate))
        if not place_rows:
            for query,candidate in state.resolved_places.items():
                if candidate.get("lat") is not None and candidate.get("lon") is not None:
                    place_rows.append((query,candidate))
        if place_rows:
            center=[place_rows[0][1]["lat"],place_rows[0][1]["lon"]]
            route_map=folium.Map(location=center,zoom_start=11)
            for index,(name,candidate) in enumerate(place_rows,1):
                folium.Marker([candidate["lat"],candidate["lon"]],tooltip=f"{index}. {name}",popup=candidate.get("address",name),icon=folium.Icon(color="blue" if index==1 else "green",icon="map-marker")).add_to(route_map)
            st_folium(route_map,use_container_width=True,height=360)
        else:
            st.info("Map markers appear after places are resolved.")

with st.expander("Step trace",expanded=False):
    if result and result.log_path and os.path.exists(result.log_path):
        for line in StepLogger.render(result.log_path): st.code(line,language="text")
    else:
        st.caption("Tool calls and permission decisions will appear here.")
