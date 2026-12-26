#!/usr/bin/env python3
"""
PublicDefenses — local web dashboard (127.0.0.1 only).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import socket
import subprocess
import sys
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from aiohttp import WSMsgType, web

log = logging.getLogger("pd.web")

USER_RE = re.compile(r"^[a-z0-9._]{2,32}$")

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1"/>
<title>PublicDefenses — Discord Username Checker</title>
<style>
:root {
  --bg: #050b18;
  --bg2: #0a1428;
  --panel: #0d1a32;
  --panel2: #111f3a;
  --border: #1a3a6e;
  --cyan: #00d4ff;
  --blue: #3b82f6;
  --green: #22c55e;
  --red: #ef4444;
  --amber: #f59e0b;
  --purple: #a855f7;
  --text: #e2e8f0;
  --muted: #64748b;
  --glow: 0 0 20px rgba(0, 212, 255, 0.15);
}
* { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; background: var(--bg); color: var(--text);
  font-family: "Segoe UI", system-ui, -apple-system, sans-serif; font-size: 13px; overflow: hidden; }
body {
  background: radial-gradient(ellipse at 20% 0%, rgba(0,80,180,0.18), transparent 50%),
              radial-gradient(ellipse at 80% 100%, rgba(0,60,120,0.12), transparent 40%), var(--bg);
}
.app { display: grid; grid-template-columns: 220px 1fr; grid-template-rows: 72px 1fr 28px; height: 100vh; }
@media (max-width: 900px) {
  .app { grid-template-columns: 1fr; grid-template-rows: 56px auto 1fr 28px; }
  .sidebar { display: none; }
  .sidebar.open { display: flex; position: fixed; inset: 0; z-index: 50; background: #08101f; }
  .mobile-nav { display: flex !important; }
}
.header {
  grid-column: 1 / -1; display: flex; align-items: center; gap: 16px; padding: 0 20px;
  background: linear-gradient(180deg, #0c1a36 0%, #0a1428 100%);
  border-bottom: 1px solid var(--border); box-shadow: var(--glow);
}
.logo-wrap { display: flex; align-items: center; gap: 12px; min-width: 0; }
.logo-icon {
  width: 48px; height: 48px; border-radius: 50%;
  background: radial-gradient(circle at 30% 30%, #1e3a8a, #0a0f1e);
  border: 2px solid var(--cyan); box-shadow: 0 0 16px rgba(0,212,255,0.4);
  display: flex; align-items: center; justify-content: center; font-size: 22px; flex-shrink: 0;
}
.brand h1 {
  font-size: 18px; font-weight: 800; letter-spacing: 3px;
  background: linear-gradient(90deg, #fff, var(--cyan));
  -webkit-background-clip: text; background-clip: text; color: transparent; line-height: 1.1;
}
.brand .sub { font-size: 10px; letter-spacing: 4px; color: var(--cyan); opacity: 0.85; text-transform: uppercase; }
.tags { display: flex; gap: 8px; margin-left: 12px; font-size: 10px; letter-spacing: 1px; color: var(--muted); }
.tags span::before { content: "•"; color: var(--cyan); margin-right: 6px; }
.header-meta { margin-left: auto; display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
.meta-chip {
  background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
  padding: 6px 12px; text-align: center; min-width: 70px;
}
.meta-chip .lbl { font-size: 9px; color: var(--muted); text-transform: uppercase; letter-spacing: 1px; }
.meta-chip .val { font-size: 13px; font-weight: 700; color: var(--cyan); }
.online-badge {
  display: flex; align-items: center; gap: 8px;
  background: rgba(34,197,94,0.12); border: 1px solid rgba(34,197,94,0.4);
  border-radius: 20px; padding: 6px 14px; color: var(--green); font-weight: 600; font-size: 11px;
}
.online-badge .dot {
  width: 8px; height: 8px; border-radius: 50%; background: var(--green);
  box-shadow: 0 0 8px var(--green); animation: pulse 1.6s infinite;
}
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:0.4} }
.sidebar {
  background: linear-gradient(180deg, #0c1a36, #08101f); border-right: 1px solid var(--border);
  display: flex; flex-direction: column; padding: 12px 0; overflow-y: auto;
}
.nav-item {
  display: flex; align-items: center; gap: 10px; padding: 11px 18px; color: var(--muted);
  cursor: pointer; border-left: 3px solid transparent; transition: all 0.15s; user-select: none; font-size: 13px;
}
.nav-item:hover { background: rgba(0,212,255,0.06); color: var(--text); }
.nav-item.active {
  background: rgba(0,212,255,0.12); color: var(--cyan); border-left-color: var(--cyan); font-weight: 600;
}
.nav-item.danger { color: #f87171; margin-top: auto; }
.nav-item.danger:hover { background: rgba(239,68,68,0.12); }

.maintenance-card {
  background: linear-gradient(145deg, rgba(245,158,11,0.08), rgba(13,26,50,0.96));
  border: 1px solid rgba(245,158,11,0.38); border-radius: 12px; padding: 22px;
  box-shadow: 0 0 20px rgba(245,158,11,0.06);
}
.maintenance-card h3 { color: var(--amber); margin-bottom: 10px; font-size: 13px; letter-spacing: 1.4px; }
.maintenance-card p { color: var(--muted); line-height: 1.7; }
.maintenance-pill { display: inline-flex; align-items: center; gap: 6px; margin-top: 14px;
  border: 1px solid rgba(245,158,11,0.4); background: rgba(245,158,11,0.10);
  color: var(--amber); border-radius: 20px; padding: 5px 10px; font-size: 10px;
  font-weight: 700; letter-spacing: 1px; }
.nav-fixing { margin-left: auto; color: var(--amber); border: 1px solid rgba(245,158,11,0.35);
  background: rgba(245,158,11,0.08); border-radius: 10px; padding: 2px 6px;
  font-size: 9px; letter-spacing: .5px; font-weight: 800; }
.main { overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 14px; }
.page { display: none; }
.page.active { display: flex; flex-direction: column; gap: 14px; }
.stats-row { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; }
@media (max-width: 1100px) { .stats-row { grid-template-columns: repeat(3, 1fr); } }
@media (max-width: 600px) { .stats-row { grid-template-columns: repeat(2, 1fr); } }
.stat-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 14px 12px; text-align: center; position: relative; overflow: hidden;
}
.stat-card .icon { font-size: 18px; margin-bottom: 4px; }
.stat-card .num { font-size: 26px; font-weight: 800; line-height: 1.1; font-variant-numeric: tabular-nums; }
.stat-card .lbl { font-size: 10px; color: var(--muted); text-transform: uppercase; letter-spacing: 1px; margin-top: 4px; }
.stat-card.blue .num { color: var(--cyan); }
.stat-card.green .num { color: var(--green); }
.stat-card.red .num { color: var(--red); }
.stat-card.amber .num { color: var(--amber); }
.stat-card.purple .num { color: var(--purple); }
.grid-2 { display: grid; grid-template-columns: 1.6fr 1fr; gap: 12px; }
@media (max-width: 900px) { .grid-2 { grid-template-columns: 1fr; } }
.panel {
  background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
  padding: 16px; box-shadow: var(--glow);
}
.panel h3 {
  font-size: 12px; letter-spacing: 1.5px; text-transform: uppercase; color: var(--cyan);
  margin-bottom: 14px; display: flex; align-items: center; gap: 8px;
}
.panel h3 .right { margin-left: auto; color: var(--muted); font-weight: 400; font-size: 11px; }
.progress-bar-bg {
  height: 10px; background: #0a1224; border-radius: 6px; overflow: hidden;
  border: 1px solid var(--border); margin: 8px 0 12px;
}
.progress-bar-fill {
  height: 100%; width: 0%; background: linear-gradient(90deg, #0ea5e9, var(--cyan));
  border-radius: 6px; transition: width 0.35s ease; box-shadow: 0 0 12px rgba(0,212,255,0.5);
}
.metric-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-top: 8px; }
@media (max-width: 600px) { .metric-row { grid-template-columns: repeat(2, 1fr); } }
.metric {
  background: var(--panel2); border: 1px solid var(--border); border-radius: 8px;
  padding: 8px; text-align: center;
}
.metric .m-lbl { font-size: 9px; color: var(--muted); text-transform: uppercase; }
.metric .m-val { font-size: 14px; font-weight: 700; color: var(--text); margin-top: 2px; }
.chart-wrap { height: 120px; position: relative; margin-top: 8px; }
#rtChart { width: 100%; height: 100%; }
.status-list { display: flex; flex-direction: column; gap: 8px; }
.status-row {
  display: flex; align-items: center; justify-content: space-between;
  padding: 6px 0; border-bottom: 1px solid rgba(26,58,110,0.4);
}
.status-row:last-child { border-bottom: none; }
.badge {
  font-size: 10px; font-weight: 700; padding: 3px 10px; border-radius: 12px;
  text-transform: uppercase; letter-spacing: 0.5px;
}
.badge.ok { background: rgba(34,197,94,0.15); color: var(--green); border: 1px solid rgba(34,197,94,0.35); }
.badge.warn { background: rgba(245,158,11,0.15); color: var(--amber); border: 1px solid rgba(245,158,11,0.35); }
.badge.err { background: rgba(239,68,68,0.15); color: var(--red); border: 1px solid rgba(239,68,68,0.35); }
.badge.dim { background: rgba(100,116,139,0.15); color: var(--muted); border: 1px solid rgba(100,116,139,0.35); }
.controls { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
.btn {
  border: none; border-radius: 8px; padding: 10px 18px; font-weight: 700; font-size: 12px;
  cursor: pointer; letter-spacing: 0.5px; transition: transform 0.1s, opacity 0.15s;
}
.btn:active { transform: scale(0.97); }
.btn:disabled { opacity: 0.4; cursor: not-allowed; }
.btn-pause { background: #1e3a8a; color: #93c5fd; }
.btn-resume { background: #166534; color: #86efac; }
.btn-stop { background: #7f1d1d; color: #fca5a5; }
.btn-primary { background: linear-gradient(135deg, #0ea5e9, #2563eb); color: white; }
.btn-ghost { background: transparent; border: 1px solid var(--border); color: var(--text); }
.btn-danger { background: rgba(239,68,68,0.15); border: 1px solid rgba(239,68,68,0.4); color: #fca5a5; }
.table-wrap { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; }
th {
  text-align: left; font-size: 10px; color: var(--muted); text-transform: uppercase;
  letter-spacing: 1px; padding: 8px 6px; border-bottom: 1px solid var(--border);
}
td { padding: 8px 6px; border-bottom: 1px solid rgba(26,58,110,0.35); font-variant-numeric: tabular-nums; }
.pill {
  display: inline-block; padding: 2px 8px; border-radius: 10px; font-size: 10px; font-weight: 700;
}
.pill.available { background: rgba(34,197,94,0.2); color: var(--green); }
.pill.taken { background: rgba(239,68,68,0.2); color: var(--red); }
.pill.processing { background: rgba(59,130,246,0.2); color: var(--blue); }
.pill.error, .pill.invalid { background: rgba(245,158,11,0.2); color: var(--amber); }
.pill.rate_limited { background: rgba(168,85,247,0.2); color: var(--purple); }
.pill.unknown { background: rgba(100,116,139,0.2); color: var(--muted); }
.form-row { margin-bottom: 12px; }
.form-row label {
  display: block; font-size: 11px; color: var(--muted); margin-bottom: 4px;
  text-transform: uppercase; letter-spacing: 1px;
}
.form-row input, .form-row select, .form-row textarea {
  width: 100%; background: var(--bg2); border: 1px solid var(--border); border-radius: 8px;
  padding: 10px 12px; color: var(--text); font-size: 13px; outline: none;
}
.form-row input:focus, .form-row textarea:focus {
  border-color: var(--cyan); box-shadow: 0 0 0 2px rgba(0,212,255,0.15);
}
.form-row textarea { min-height: 120px; font-family: ui-monospace, monospace; resize: vertical; }
.msg { margin-top: 8px; font-size: 12px; line-height: 1.4; }
.msg.ok { color: var(--green); }
.msg.err { color: var(--red); }
.msg.info { color: var(--cyan); }
.footer {
  grid-column: 1 / -1; display: flex; align-items: center; justify-content: space-between;
  padding: 0 16px; background: #060d1c; border-top: 1px solid var(--border);
  font-size: 10px; color: var(--muted); letter-spacing: 1px;
}
.mobile-nav { display: none; gap: 8px; align-items: center; }
.hamburger {
  background: var(--panel); border: 1px solid var(--border); color: var(--cyan);
  border-radius: 8px; padding: 8px 12px; cursor: pointer;
}
.current-user { color: var(--cyan); font-weight: 600; font-family: ui-monospace, monospace; }
.result-box {
  margin-top: 14px; padding: 14px; border-radius: 10px; border: 1px solid var(--border);
  background: var(--panel2); display: none;
}
.result-box.show { display: block; }
.result-box .r-status { font-size: 20px; font-weight: 800; letter-spacing: 1px; margin-bottom: 6px; }
.result-box .r-meta { color: var(--muted); font-size: 12px; }
.notice {
  background: rgba(245,158,11,0.08); border: 1px solid rgba(245,158,11,0.35);
  border-radius: 8px; padding: 12px; color: #fcd34d; font-size: 12px; line-height: 1.5; margin-bottom: 12px;
}
.user-list {
  max-height: 220px; overflow-y: auto; background: var(--bg2);
  border: 1px solid var(--border); border-radius: 8px; padding: 8px;
}
.user-list-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 6px 8px; border-bottom: 1px solid rgba(26,58,110,0.3); font-family: ui-monospace, monospace;
}
.user-list-item:last-child { border-bottom: none; }
.user-list-item button {
  background: transparent; border: none; color: #f87171; cursor: pointer; font-size: 12px;
}
.input-with-toggle { display: flex; gap: 8px; }
.input-with-toggle input { flex: 1; }
.empty { color: var(--muted); text-align: center; padding: 20px; }
.spinner {
  display: inline-block; width: 14px; height: 14px; border: 2px solid var(--border);
  border-top-color: var(--cyan); border-radius: 50%; animation: spin 0.7s linear infinite;
  vertical-align: middle; margin-right: 6px;
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Startup update notes modal */
.update-overlay {
  position: fixed; inset: 0; z-index: 200; display: flex; align-items: center;
  justify-content: center; padding: 18px; background: rgba(2, 6, 18, 0.82);
  backdrop-filter: blur(8px);
}
.update-overlay.hidden { display: none; }
.update-window {
  width: min(620px, 100%); max-height: min(82vh, 760px); overflow-y: auto;
  background: linear-gradient(160deg, #102344 0%, #09152b 72%);
  border: 1px solid rgba(0, 212, 255, 0.48); border-radius: 16px;
  box-shadow: 0 24px 90px rgba(0,0,0,.65), 0 0 32px rgba(0,212,255,.12);
  padding: 22px;
}
.update-top { display:flex; align-items:flex-start; justify-content:space-between; gap:14px; margin-bottom:16px; }
.update-kicker { color:var(--cyan); font-size:10px; font-weight:800; letter-spacing:2px; margin-bottom:6px; }
.update-window h2 { font-size:21px; line-height:1.25; }
.update-version { color:var(--muted); font-size:11px; margin-top:5px; }
.update-close-x { border:1px solid var(--border); color:var(--text); background:var(--panel2); border-radius:8px; padding:6px 10px; cursor:pointer; }
.update-section { margin-top:15px; padding:13px 14px; background:rgba(5,11,24,.55); border:1px solid rgba(26,58,110,.8); border-radius:10px; }
.update-section h3 { font-size:12px; margin-bottom:8px; color:var(--cyan); letter-spacing:.4px; }
.update-section ul { padding-left:18px; color:var(--text); line-height:1.65; font-size:12px; }
.update-section li + li { margin-top:3px; }
.update-window .update-footer { display:flex; justify-content:flex-end; margin-top:18px; }
@media(max-width:520px) { .update-window { padding:17px; } .update-window h2 { font-size:18px; } }

</style>
</head>
<body>

<div class="update-overlay" id="updateOverlay" role="presentation">
  <section class="update-window" role="dialog" aria-modal="true" aria-labelledby="updateTitle">
    <div class="update-top">
      <div>
        <div class="update-kicker">PUBLICDEFENSES · STARTUP NOTES</div>
        <h2 id="updateTitle">What's New & What's Being Fixed</h2>
        <div class="update-version">Dashboard update · shown when the dashboard opens</div>
      </div>
      <button class="update-close-x" id="updateCloseX" type="button" aria-label="Close update notes">✕</button>
    </div>
    <div class="update-section">
      <h3>✓ CHANGED IN THIS UPDATE</h3>
      <ul>
        <li>Single Checker is temporarily disabled and marked <strong>FIXING</strong>.</li>
        <li>Webhook Center is temporarily disabled and marked <strong>FIXING</strong>.</li>
        <li>The two related web API actions are blocked while the features are under repair.</li>
      </ul>
    </div>
    <div class="update-section">
      <h3>＋ KEPT WORKING</h3>
      <ul>
        <li>Batch Operations and the existing queue/list tools.</li>
        <li>Monitor Mode, Results, and Database History.</li>
        <li>Existing settings and saved configuration are preserved.</li>
      </ul>
    </div>
    <div class="update-section">
      <h3>⚙ CURRENTLY BEING FIXED</h3>
      <ul>
        <li>Single username checking in the web dashboard.</li>
        <li>Webhook Center configuration and testing in the web dashboard.</li>
      </ul>
    </div>
    <div class="update-footer">
      <button class="btn btn-primary" id="updateCloseBtn" type="button">Continue to Dashboard</button>
    </div>
  </section>
</div>

<div class="app" id="app">
  <header class="header">
    <button class="hamburger mobile-nav" id="menuBtn">☰</button>
    <div class="logo-wrap">
      <div class="logo-icon">👤</div>
      <div class="brand">
        <h1>PUBLICDEFENSES</h1>
        <div class="sub">Discord Username Checker</div>
      </div>
      <div class="tags"><span>MONITOR</span><span>CHECK</span><span>ANALYZE</span><span>SECURE</span></div>
    </div>
    <div class="header-meta">
      <div class="meta-chip"><div class="lbl">Version</div><div class="val" id="hVersion">—</div></div>
      <div class="meta-chip"><div class="lbl">Session</div><div class="val" id="hSession">—</div></div>
      <div class="meta-chip"><div class="lbl">Uptime</div><div class="val" id="hUptime">00:00:00</div></div>
      <div class="online-badge"><span class="dot"></span><span id="hOnline">ONLINE</span></div>
    </div>
  </header>

  <aside class="sidebar" id="sidebar">
    <div class="nav-item active" data-page="dashboard">🏠 Dashboard</div>
    <div class="nav-item" data-page="single">🔍 Single Checker <span class="nav-fixing">FIXING</span></div>
    <div class="nav-item" data-page="batch">📦 Batch Operations</div>
    <div class="nav-item" data-page="lists">📝 Username Lists</div>
    <div class="nav-item" data-page="monitor">📡 Monitor Mode</div>
    <div class="nav-item" data-page="results">📊 Results</div>
    <div class="nav-item" data-page="history">📜 History</div>
    <div class="nav-item" data-page="webhook">🔔 Webhook Center <span class="nav-fixing">FIXING</span></div>
    <div class="nav-item" data-page="proxy">🔌 Proxy Settings</div>
    <div class="nav-item" data-page="vpn">🛡️ VPN Information</div>
    <div class="nav-item" data-page="settings">⚙️ Settings</div>
    <div class="nav-item" data-page="diagnostics">🔧 Diagnostics</div>
    <div class="nav-item" data-page="about">ℹ️ About</div>
    <div class="nav-item danger" data-page="exit">⏻ Exit</div>
  </aside>

  <main class="main">
    <section class="page active" id="page-dashboard">
      <div class="stats-row">
        <div class="stat-card blue"><div class="icon">👥</div><div class="num" id="sTotal">0</div><div class="lbl">Total Checked</div></div>
        <div class="stat-card green"><div class="icon">✓</div><div class="num" id="sAvail">0</div><div class="lbl">Available</div></div>
        <div class="stat-card red"><div class="icon">✕</div><div class="num" id="sTaken">0</div><div class="lbl">Taken</div></div>
        <div class="stat-card amber"><div class="icon">!</div><div class="num" id="sErrors">0</div><div class="lbl">Errors</div></div>
        <div class="stat-card purple"><div class="icon">⏱</div><div class="num" id="sRL">0</div><div class="lbl">Rate Limited</div></div>
        <div class="stat-card blue"><div class="icon">✈</div><div class="num" id="sWH">0</div><div class="lbl">Webhooks Sent</div></div>
      </div>
      <div class="grid-2">
        <div class="panel">
          <h3>📡 Live Progress <span class="right" id="progPct">0% Complete</span></h3>
          <div class="progress-bar-bg"><div class="progress-bar-fill" id="progFill"></div></div>
          <div>Current Username: <span class="current-user" id="curUser">—</span></div>
          <div class="metric-row">
            <div class="metric"><div class="m-lbl">Elapsed</div><div class="m-val" id="mElapsed">00:00:00</div></div>
            <div class="metric"><div class="m-lbl">ETA</div><div class="m-val" id="mEta">—</div></div>
            <div class="metric"><div class="m-lbl">Avg Response</div><div class="m-val" id="mAvg">—</div></div>
            <div class="metric"><div class="m-lbl">Requests/Min</div><div class="m-val" id="mCpm">0</div></div>
          </div>
          <div class="chart-wrap"><canvas id="rtChart"></canvas></div>
          <div class="controls">
            <button class="btn btn-pause" id="btnPause">⏸ Pause</button>
            <button class="btn btn-resume" id="btnResume">▶ Resume</button>
            <button class="btn btn-stop" id="btnStop">■ Stop</button>
          </div>
        </div>
        <div>
          <div class="panel" style="margin-bottom:12px">
            <h3>🛡️ System Status</h3>
            <div class="status-list">
              <div class="status-row"><span>Internet</span><span class="badge" id="stNet">—</span></div>
              <div class="status-row"><span>Proxy</span><span class="badge" id="stProxy">—</span></div>
              <div class="status-row"><span>VPN</span><span class="badge" id="stVpn">—</span></div>
              <div class="status-row"><span>Webhook</span><span class="badge" id="stWh">—</span></div>
              <div class="status-row"><span>Database</span><span class="badge" id="stDb">—</span></div>
              <div class="status-row"><span>Discord API</span><span class="badge" id="stApi">—</span></div>
            </div>
          </div>
          <div class="panel">
            <h3>🌐 Network Info</h3>
            <div class="status-list">
              <div class="status-row"><span>Mode</span><span id="nMode">idle</span></div>
              <div class="status-row"><span>Queue</span><span id="nQueue">0</span></div>
              <div class="status-row"><span>Cooldown limit cooldown</span><span id="nCd">0s</span></div>
              <div class="status-row"><span>Last error</span><span id="nErr" style="max-width:55%;text-align:right;color:var(--muted)">None</span></div>
            </div>
          </div>
        </div>
      </div>
      <div class="panel">
        <h3>📋 Recent Activity</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Username</th><th>Status</th><th>Response</th><th>Webhook</th><th>Time</th></tr></thead>
            <tbody id="recentBody"><tr><td colspan="5" class="empty">No activity yet</td></tr></tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="page" id="page-single">
      <div class="maintenance-card" role="status" aria-live="polite">
        <h3>SINGLE USERNAME CHECK — UNDER MAINTENANCE</h3>
        <p>This feature is temporarily unavailable while it is being repaired. The web dashboard cannot run a single username check right now.</p>
        <span class="maintenance-pill">● TEMPORARILY UNAVAILABLE · FIXING</span>
      </div>
      <div hidden aria-hidden="true">
      <div class="panel">
        <h3>🔍 Single Username Check</h3>
        <div class="form-row">
          <label>Discord username</label>
          <input id="singleUser" placeholder="example" maxlength="32" autocomplete="off" spellcheck="false"/>
        </div>
        <button class="btn btn-primary" id="btnSingle">Check Username</button>
        <div class="msg" id="singleMsg"></div>
        <div class="result-box" id="singleResult">
          <div class="r-status" id="srStatus">—</div>
          <div class="r-meta" id="srMeta"></div>
        </div>
      </div>
    </div>
</section>

    <section class="page" id="page-batch">
      <div class="panel">
        <h3>📦 One-Pass Batch Check</h3>
        <p style="color:var(--muted);margin-bottom:12px">Processes the queue exactly once. Does not auto-restart.</p>
        <div class="form-row">
          <label>Queue size</label>
          <div id="batchQueueInfo" style="font-size:18px;font-weight:700;color:var(--cyan)">0</div>
        </div>
        <div id="sessionBox" class="notice" style="display:none"></div>
        <div class="controls">
          <button class="btn btn-primary" id="btnBatchStart">Start / Resume Batch</button>
          <button class="btn btn-ghost" id="btnBatchNew">New Session (from start)</button>
          <button class="btn btn-stop" id="btnBatchStop">Stop</button>
        </div>
        <div class="msg" id="batchMsg"></div>
        <p style="color:var(--muted);font-size:11px;margin-top:8px">Progress is saved to the database. Resume continues from the next unchecked username.</p>
      </div>
    </section>

    <section class="page" id="page-lists">
      <div class="panel">
        <h3>📝 Username List Manager</h3>
        <div class="form-row">
          <label>Length mode (generates exact length only)</label>
          <select id="genMode">
            <option value="3c-letters">3-character letters</option>
            <option value="3c-alnum">3-character alphanumeric</option>
            <option value="4c-letters">4-character letters</option>
            <option value="4c-alnum">4-character alphanumeric</option>
          </select>
        </div>
        <div class="form-row">
          <label>Limit (0 = default safety cap for large sets)</label>
          <input id="genLimit" type="number" min="0" value="0"/>
        </div>
        <div class="controls" style="margin-bottom:14px">
          <button class="btn btn-primary" id="btnGenerate">Generate &amp; Load Queue</button>
        </div>
        <div class="msg" id="genMsg"></div>

        <div class="metric-row" style="margin-bottom:14px">
          <div class="metric"><div class="m-lbl">Total</div><div class="m-val" id="qTotal">0</div></div>
          <div class="metric"><div class="m-lbl">In queue</div><div class="m-val" id="qPending">0</div></div>
          <div class="metric"><div class="m-lbl">Session checked</div><div class="m-val" id="qChecked">0</div></div>
          <div class="metric"><div class="m-lbl">Available / Taken</div><div class="m-val" id="qAT">0 / 0</div></div>
        </div>

        <div class="form-row">
          <label>Option A — Upload .txt (one username per line)</label>
          <input type="file" id="fileUpload" accept=".txt,text/plain"/>
        </div>
        <div class="controls" style="margin-top:0;margin-bottom:14px">
          <button class="btn btn-primary" id="btnUpload">Import File</button>
        </div>

        <div class="form-row">
          <label>Option B — Paste usernames (one per line)</label>
          <textarea id="pasteList" placeholder="example&#10;username123&#10;another_name"></textarea>
        </div>
        <div class="controls" style="margin-top:0">
          <button class="btn btn-primary" id="btnPaste">Add Pasted Usernames</button>
          <button class="btn btn-danger" id="btnClearQueue">Clear Queue</button>
        </div>
        <div class="msg" id="listMsg"></div>

        <h3 style="margin-top:18px">Current queue</h3>
        <div class="user-list" id="userList"><div class="empty">Queue is empty</div></div>
      </div>
    </section>

    <section class="page" id="page-monitor">
      <div class="panel">
        <h3>📡 Continuous Monitor</h3>
        <p style="color:var(--muted);margin-bottom:12px">Re-checks the queue on an interval. Explicit start only.</p>
        <div class="form-row">
          <label>Interval (seconds)</label>
          <input id="monInterval" type="number" min="5" step="1" value="30"/>
        </div>
        <div class="controls">
          <button class="btn btn-primary" id="btnMonStart">Start Monitor</button>
          <button class="btn btn-stop" id="btnMonStop">Stop Monitor</button>
        </div>
        <div class="msg" id="monMsg"></div>
      </div>
    </section>

    <section class="page" id="page-results">
      <div class="panel">
        <h3>📊 Session Results</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Username</th><th>Status</th><th>ms</th><th>Webhook</th><th>Time</th></tr></thead>
            <tbody id="resultsBody"><tr><td colspan="5" class="empty">No results yet</td></tr></tbody>
          </table>
        </div>
      </div>
    </section>

    <section class="page" id="page-history">
      <div class="panel">
        <h3>📜 Database History</h3>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Username</th><th>Status</th><th>ms</th><th>Time</th></tr></thead>
            <tbody id="historyBody"><tr><td colspan="4" class="empty">Empty</td></tr></tbody>
          </table>
        </div>
        <button class="btn btn-ghost" id="btnHistRefresh" style="margin-top:10px">Refresh</button>
      </div>
    </section>

    <section class="page" id="page-webhook">
      <div class="maintenance-card" role="status" aria-live="polite">
        <h3>WEBHOOK CENTER — UNDER MAINTENANCE</h3>
        <p>Webhook settings and test controls are temporarily unavailable in the web dashboard while this feature is being repaired.</p>
        <span class="maintenance-pill">● TEMPORARILY UNAVAILABLE · FIXING</span>
      </div>
      <div hidden aria-hidden="true">
      <div class="panel">
        <h3>🔔 Webhook Center</h3>
        <div class="form-row">
          <label>Webhook URL</label>
          <div class="input-with-toggle">
            <input id="whUrl" type="password" placeholder="https://discord.com/api/webhooks/…"/>
            <button class="btn btn-ghost" id="btnWhToggle" type="button">Show</button>
          </div>
        </div>
        <div class="form-row">
          <label><input type="checkbox" id="whEnabled"/> Enable webhook notifications</label>
        </div>
        <div class="controls">
          <button class="btn btn-primary" id="btnWhSave">Save Webhook</button>
          <button class="btn btn-ghost" id="btnWhTest">Test Webhook</button>
        </div>
        <div class="msg" id="whMsg"></div>
        <div class="status-list" style="margin-top:14px">
          <div class="status-row"><span>Connection</span><span class="badge" id="whConn">—</span></div>
          <div class="status-row"><span>Masked URL</span><span id="whMasked">—</span></div>
          <div class="status-row"><span>Sent / Failed / Pending</span><span id="whCounts">0 / 0 / 0</span></div>
          <div class="status-row"><span>Last success</span><span id="whLastOk">—</span></div>
          <div class="status-row"><span>Last error</span><span id="whErr" style="max-width:60%;text-align:right;color:var(--muted)">—</span></div>
        </div>
        <p style="color:var(--muted);font-size:11px;margin-top:12px">
          Tokens are never shown in full after save. Permanent HTTP 400 errors are not retried.
          Delivery runs from the local Python process (not the browser) to avoid Discord origin blocks.
        </p>
      </div>
    </div>
</section>

    <section class="page" id="page-proxy">
      <div class="panel">
        <h3>🔌 Proxy Configuration</h3>
        <div class="notice" id="proxyNotice">
          Proxy configuration is optional. You are responsible for ensuring that any proxy you configure
          is authorized for your use and complies with applicable laws and the services’ terms.
          Proxy configuration does not guarantee access or availability. Do not use proxies to evade
          rate limits, access restrictions, or security controls. You are responsible for activity
          performed using your configured proxy.
        </div>
        <div class="form-row">
          <label><input type="checkbox" id="proxyAck"/> I understand and accept the notice above</label>
        </div>
        <div class="form-row">
          <label><input type="checkbox" id="proxyEnabled"/> Enable proxy</label>
        </div>
        <div class="form-row">
          <label>Proxy address (host or full URL)</label>
          <input id="proxyHost" placeholder="127.0.0.1 or http://127.0.0.1:8080"/>
        </div>
        <div class="form-row">
          <label>Port</label>
          <input id="proxyPort" type="number" placeholder="8080" min="1" max="65535"/>
        </div>
        <div class="form-row">
          <label>Username (optional)</label>
          <input id="proxyUser" autocomplete="off"/>
        </div>
        <div class="form-row">
          <label>Password (optional — never shown after save)</label>
          <input id="proxyPass" type="password" autocomplete="new-password"/>
        </div>
        <div class="controls">
          <button class="btn btn-primary" id="btnProxySave">Save Proxy</button>
          <button class="btn btn-ghost" id="btnProxyTest">Test Connection</button>
          <button class="btn btn-danger" id="btnProxyClear">Remove Proxy</button>
        </div>
        <div class="msg" id="proxyMsg"></div>
        <div class="status-list" style="margin-top:12px">
          <div class="status-row"><span>Status</span><span class="badge" id="proxyStatus">Disabled</span></div>
          <div class="status-row"><span>Configured</span><span id="proxyMasked">—</span></div>
        </div>
        <p style="color:var(--muted);font-size:11px;margin-top:10px">
          No automatic rotation. No rate-limit bypass. Discord Retry-After is always respected.
        </p>
      </div>
    </section>

    <section class="page" id="page-vpn">
      <div class="panel">
        <h3>🛡️ VPN Information</h3>
        <p style="color:var(--muted);margin-bottom:10px">
          Best-effort detection only. Termux cannot read Mullvad Android app state without privileged APIs.
        </p>
        <div class="status-list">
          <div class="status-row"><span>Provider</span><span id="vpnProv">Unknown</span></div>
          <div class="status-row"><span>Connection</span><span id="vpnConn">Unknown</span></div>
          <div class="status-row"><span>Detail</span><span id="vpnDet">—</span></div>
        </div>
        <button class="btn btn-ghost" id="btnVpnRefresh" style="margin-top:12px">Refresh Detection</button>
      </div>
    </section>

    <section class="page" id="page-settings">
      <div class="panel">
        <h3>⚙️ Application Settings</h3>
        <div class="form-row"><label>Concurrency</label><input id="setConc" type="number" min="1" max="8"/></div>
        <div class="form-row"><label>Request delay (s)</label><input id="setDelay" type="number" min="0.1" step="0.05"/></div>
        <div class="form-row"><label>Request timeout (s)</label><input id="setTimeout" type="number" min="3" step="1"/></div>
        <div class="form-row"><label>Monitor interval (s)</label><input id="setMon" type="number" min="5" step="1"/></div>
        <div class="form-row"><label>Preferred interface</label>
          <select id="setIface">
            <option value="ask">Ask every launch</option>
            <option value="terminal">Classic Terminal</option>
            <option value="web">Web Dashboard</option>
          </select>
        </div>
        <button class="btn btn-primary" id="btnSetSave">Save Settings</button>
        <div class="msg" id="setMsg"></div>
      </div>
    </section>

    <section class="page" id="page-diagnostics">
      <div class="panel">
        <h3>🔧 System Diagnostics</h3>
        <pre id="diagOut" style="background:var(--bg2);padding:12px;border-radius:8px;border:1px solid var(--border);white-space:pre-wrap;color:var(--muted);font-size:12px"></pre>
        <button class="btn btn-ghost" id="btnDiag" style="margin-top:10px">Run Diagnostics</button>
      </div>
    </section>

    <section class="page" id="page-about">
      <div class="panel">
        <h3>ℹ️ About</h3>
        <p><strong>PublicDefenses</strong> Discord Username Checker</p>
        <p style="color:var(--muted);margin-top:8px">Local utility. Binds to 127.0.0.1 only. Respects Discord rate limits. No claiming, no rotation, no remote control.</p>
        <p style="margin-top:12px" id="aboutVer"></p>
      </div>
    </section>
  </main>

  <footer class="footer">
    <span>PublicDefenses v<span id="fVer">1.3.2</span> · Advanced Discord Username Checker</span>
    <span>STAY SECURE · STAY ANONYMOUS · LOCAL ONLY</span>
  </footer>
</div>

<script>
const $ = (id) => document.getElementById(id);

function closeUpdateNotes() {
  const overlay = $('updateOverlay');
  if (overlay) overlay.classList.add('hidden');
}
$('updateCloseBtn')?.addEventListener('click', closeUpdateNotes);
$('updateCloseX')?.addEventListener('click', closeUpdateNotes);
$('updateOverlay')?.addEventListener('click', (event) => {
  if (event.target === $('updateOverlay')) closeUpdateNotes();
});
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape') closeUpdateNotes();
});

let ws = null;
let chartPts = [];
const MAX_PTS = 60;
let queueCache = [];

function fmtDur(s) {
  s = Math.max(0, Math.floor(s || 0));
  const h = String(Math.floor(s/3600)).padStart(2,'0');
  const m = String(Math.floor((s%3600)/60)).padStart(2,'0');
  const sec = String(s%60).padStart(2,'0');
  return `${h}:${m}:${sec}`;
}
function badge(el, text, kind) {
  el.textContent = text;
  el.className = 'badge ' + (kind || 'dim');
}
function pill(status) {
  const s = (status || '').toLowerCase();
  return `<span class="pill ${s}">${status || '—'}</span>`;
}
function esc(s) {
  return String(s||'').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function drawChart() {
  const c = $('rtChart');
  if (!c) return;
  const ctx = c.getContext('2d');
  const dpr = window.devicePixelRatio || 1;
  const w = c.clientWidth, h = c.clientHeight;
  c.width = w * dpr; c.height = h * dpr;
  ctx.scale(dpr, dpr);
  ctx.clearRect(0,0,w,h);
  ctx.strokeStyle = 'rgba(26,58,110,0.6)';
  ctx.lineWidth = 1;
  for (let i=0;i<5;i++) {
    const y = (h/4)*i;
    ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(w,y); ctx.stroke();
  }
  if (chartPts.length < 2) return;
  const max = Math.max(200, ...chartPts);
  ctx.strokeStyle = '#00d4ff';
  ctx.lineWidth = 2;
  ctx.beginPath();
  chartPts.forEach((v,i) => {
    const x = (i / (MAX_PTS-1)) * w;
    const y = h - (v / max) * (h-8) - 4;
    if (i===0) ctx.moveTo(x,y); else ctx.lineTo(x,y);
  });
  ctx.stroke();
  ctx.fillStyle = 'rgba(0,212,255,0.12)';
  ctx.lineTo(w, h); ctx.lineTo(0,h); ctx.closePath(); ctx.fill();
}

function applyState(st) {
  if (!st) return;
  $('hVersion').textContent = st.version || '—';
  $('hSession').textContent = '#' + (st.session_id || '—');
  $('hUptime').textContent = fmtDur(st.uptime);
  $('fVer').textContent = st.version || '1.3.2';
  $('aboutVer').textContent = 'Version ' + (st.version || '') + ' · Session ' + (st.session_id || '');

  $('sTotal').textContent = st.checks_performed ?? 0;
  $('sAvail').textContent = st.available ?? 0;
  $('sTaken').textContent = st.taken ?? 0;
  $('sErrors').textContent = st.failed ?? 0;
  $('sRL').textContent = st.rate_limited ?? 0;
  $('sWH').textContent = st.webhooks_sent ?? 0;

  const pct = st.progress_pct ?? 0;
  $('progPct').textContent = pct.toFixed(1) + '% Complete';
  $('progFill').style.width = Math.min(100, pct) + '%';
  $('curUser').textContent = st.last_username || '—';
  $('mElapsed').textContent = fmtDur(st.uptime);
  $('mEta').textContent = st.eta_seconds != null ? fmtDur(st.eta_seconds) : '—';
  $('mAvg').textContent = st.avg_ms != null ? Math.round(st.avg_ms) + 'ms' : '—';
  $('mCpm').textContent = st.cpm != null ? Math.round(st.cpm) : '0';

  if (Array.isArray(st.response_times)) {
    chartPts = st.response_times.slice(-MAX_PTS);
    drawChart();
  }

  badge($('stNet'), st.network_ok ? 'Online' : 'Offline', st.network_ok ? 'ok' : 'err');
  badge($('stProxy'), st.proxy_enabled ? 'Enabled' : 'Disabled', st.proxy_enabled ? 'ok' : 'dim');
  badge($('stVpn'), st.vpn_connected || 'Unknown', (st.vpn_connected||'').toLowerCase().includes('on') ? 'ok' : 'warn');
  badge($('stWh'), st.webhook_ready ? 'Ready' : 'Not set', st.webhook_ready ? 'ok' : 'dim');
  badge($('stDb'), st.db_ok ? 'Connected' : 'Missing', st.db_ok ? 'ok' : 'err');
  badge($('stApi'), st.endpoint_ok ? 'Operational' : 'Unreachable', st.endpoint_ok ? 'ok' : 'err');

  $('nMode').textContent = st.mode || 'idle';
  $('nQueue').textContent = st.queue_len ?? 0;
  $('nCd').textContent = (st.cooldown || 0).toFixed(1) + 's';
  $('nErr').textContent = st.last_error || 'None';
  $('batchQueueInfo').textContent = st.queue_len ?? 0;
  if (st.session_progress && st.session_progress.has_session) {
    const sp = st.session_progress;
    const box = $('sessionBox');
    if (box) {
      box.style.display = 'block';
      box.textContent = `Saved session ${sp.id} · ${sp.status} · cursor ${sp.cursor_idx}/${sp.total} · checked ${sp.checked}` + (sp.gen_mode ? ` · ${sp.gen_mode}` : '');
    }
  } else {
    const box = $('sessionBox');
    if (box) box.style.display = 'none';
  }
  if (st.gen_mode && $('genMode')) {
    // leave select unless matching option
  }

  $('qTotal').textContent = st.queue_len ?? 0;
  $('qPending').textContent = st.queue_len ?? 0;
  $('qChecked').textContent = st.checks_performed ?? 0;
  $('qAT').textContent = (st.available??0) + ' / ' + (st.taken??0);

  $('whMasked').textContent = st.webhook_masked || '—';
  $('whCounts').textContent = `${st.webhooks_sent||0} / ${st.webhooks_failed||0} / ${st.webhooks_pending||0}`;
  $('whErr').textContent = st.webhook_last_error || '—';
  $('whEnabled').checked = !!st.webhook_enabled;
  badge($('whConn'), st.webhook_ready ? (st.webhooks_sent > 0 ? 'Connected' : 'Configured') : 'Not set',
        st.webhook_ready ? 'ok' : 'dim');
  $('whLastOk').textContent = st.webhook_last_ok || '—';

  badge($('proxyStatus'), st.proxy_enabled ? 'Enabled' : 'Disabled', st.proxy_enabled ? 'ok' : 'dim');
  $('proxyMasked').textContent = st.proxy_url_masked || '—';
  $('proxyEnabled').checked = !!st.proxy_enabled;
  $('proxyAck').checked = !!st.proxy_ack;

  $('vpnProv').textContent = st.vpn_provider || 'Unknown';
  $('vpnConn').textContent = st.vpn_connected || 'Unknown';
  $('vpnDet').textContent = st.vpn_detail || '—';

  if (st.settings) {
    $('setConc').value = st.settings.concurrency ?? 2;
    $('setDelay').value = st.settings.request_delay ?? 0.75;
    $('setTimeout').value = st.settings.request_timeout ?? 12;
    $('setMon').value = st.settings.monitor_interval ?? 30;
    $('setIface').value = st.settings.preferred_interface || 'ask';
    $('monInterval').value = st.settings.monitor_interval ?? 30;
  }

  if (Array.isArray(st.queue)) {
    queueCache = st.queue;
    renderQueue();
  }

  const tb = $('recentBody');
  if (Array.isArray(st.recent)) {
    tb.innerHTML = st.recent.length ? st.recent.map(r => `<tr>
      <td>${esc(r.username)}</td>
      <td>${pill(r.status)}</td>
      <td>${Math.round(r.response_ms||0)}ms</td>
      <td>${r.webhook_ok === true ? '✓' : r.webhook_ok === false ? '✕' : '—'}</td>
      <td>${r.time || ''}</td>
    </tr>`).join('') : '<tr><td colspan="5" class="empty">No activity yet</td></tr>';
    $('resultsBody').innerHTML = tb.innerHTML;
  }
}

function renderQueue() {
  const el = $('userList');
  if (!queueCache.length) {
    el.innerHTML = '<div class="empty">Queue is empty</div>';
    return;
  }
  el.innerHTML = queueCache.slice(0, 200).map(u =>
    `<div class="user-list-item"><span>${esc(u)}</span><button data-u="${esc(u)}" class="rm">remove</button></div>`
  ).join('') + (queueCache.length > 200 ? `<div class="empty">…and ${queueCache.length-200} more</div>` : '');
  el.querySelectorAll('button.rm').forEach(btn => {
    btn.onclick = async () => {
      await api('/api/queue/remove', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({username: btn.dataset.u})});
      await refreshQueue();
    };
  });
}

async function refreshQueue() {
  const r = await api('/api/queue');
  if (r.ok) {
    queueCache = r.usernames || [];
    renderQueue();
    $('qTotal').textContent = queueCache.length;
    $('qPending').textContent = queueCache.length;
    $('batchQueueInfo').textContent = queueCache.length;
  }
}

function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onmessage = (ev) => { try { applyState(JSON.parse(ev.data)); } catch (e) {} };
  ws.onclose = () => setTimeout(connectWS, 1500);
  ws.onerror = () => ws.close();
}

async function api(path, opts) {
  const r = await fetch(path, opts);
  const ct = r.headers.get('content-type') || '';
  if (ct.includes('application/json')) return r.json();
  return { ok: r.ok, text: await r.text() };
}

document.querySelectorAll('.nav-item').forEach(el => {
  el.addEventListener('click', () => {
    const page = el.dataset.page;
    if (page === 'exit') {
      if (confirm('Shut down PublicDefenses web dashboard?')) {
        api('/api/shutdown', {method:'POST'});
        document.body.innerHTML = '<div style="display:flex;height:100vh;align-items:center;justify-content:center;background:#050b18;color:#00d4ff;font-family:sans-serif"><div>Server stopped. You can close this tab.</div></div>';
      }
      return;
    }
    document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
    el.classList.add('active');
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    const target = $('page-' + page);
    if (target) target.classList.add('active');
    $('sidebar').classList.remove('open');
    if (page === 'history') loadHistory();
    if (page === 'lists') refreshQueue();
  });
});
$('menuBtn')?.addEventListener('click', () => $('sidebar').classList.toggle('open'));

$('btnPause').onclick = () => api('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'pause'})});
$('btnResume').onclick = () => api('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'resume'})});
$('btnStop').onclick = () => api('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'stop'})});

$('btnSingle').onclick = async () => {
  const u = $('singleUser').value.trim();
  if (!u) {
    $('singleMsg').textContent = 'Enter a username.';
    $('singleMsg').className = 'msg err';
    return;
  }
  $('btnSingle').disabled = true;
  $('singleMsg').innerHTML = '<span class="spinner"></span>Checking…';
  $('singleMsg').className = 'msg info';
  $('singleResult').classList.remove('show');
  try {
    const r = await api('/api/check/single', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({username:u})});
    if (r.ok && r.result) {
      const st = (r.result.status || '').toUpperCase();
      const colors = {
        AVAILABLE: 'var(--green)', TAKEN: 'var(--red)', RATE_LIMITED: 'var(--purple)',
        ERROR: 'var(--amber)', INVALID: 'var(--amber)', UNKNOWN: 'var(--muted)'
      };
      $('srStatus').textContent = st;
      $('srStatus').style.color = colors[st] || 'var(--text)';
      $('srMeta').textContent = `${r.result.username} · ${Math.round(r.result.response_ms||0)} ms` +
        (r.result.error ? ` · ${r.result.error}` : '');
      $('singleResult').classList.add('show');
      $('singleMsg').textContent = 'Check complete.';
      $('singleMsg').className = 'msg ok';
    } else {
      $('singleMsg').textContent = r.error || 'Check failed';
      $('singleMsg').className = 'msg err';
      $('srStatus').textContent = 'ERROR';
      $('srStatus').style.color = 'var(--amber)';
      $('srMeta').textContent = r.error || 'Request failed — not treated as available';
      $('singleResult').classList.add('show');
    }
  } catch (e) {
    $('singleMsg').textContent = 'Connection error';
    $('singleMsg').className = 'msg err';
  } finally {
    $('btnSingle').disabled = false;
  }
};
$('singleUser').addEventListener('keydown', (e) => { if (e.key === 'Enter') $('btnSingle').click(); });

$('btnBatchStart').onclick = async () => {
  $('batchMsg').textContent = 'Starting…';
  const r = await api('/api/check/batch', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({resume:true})});
  if (r.ok) {
    $('batchMsg').textContent = r.resumed
      ? `Resumed at index ${r.start_index} (skipped ${r.skipped}).`
      : 'Batch running (new session, one pass).';
    $('batchMsg').className = 'msg ok';
  } else {
    $('batchMsg').textContent = r.error || 'Failed';
    $('batchMsg').className = 'msg err';
  }
};
$('btnBatchNew').onclick = async () => {
  if (!confirm('Start a NEW session from the beginning? Previous progress will be closed.')) return;
  $('batchMsg').textContent = 'Starting new session…';
  const r = await api('/api/check/batch', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({new_session:true})});
  $('batchMsg').textContent = r.ok ? 'New session batch running.' : (r.error || 'Failed');
  $('batchMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
};
$('btnBatchStop').onclick = () => api('/api/control', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({action:'stop'})});

$('btnGenerate') && ($('btnGenerate').onclick = async () => {
  $('genMsg').innerHTML = '<span class="spinner"></span>Generating…';
  const r = await api('/api/generate', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({
    mode: $('genMode').value,
    limit: parseInt($('genLimit').value || '0', 10),
    load: true
  })});
  $('genMsg').textContent = r.ok
    ? `Generated ${r.written} (${r.mode}) · queue ${r.queue}`
    : (r.error || 'Failed');
  $('genMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
  if (r.ok) await refreshQueue();
});

$('btnUpload').onclick = async () => {
  const f = $('fileUpload').files[0];
  if (!f) { $('listMsg').textContent = 'Choose a .txt file first.'; $('listMsg').className = 'msg err'; return; }
  const fd = new FormData();
  fd.append('file', f);
  $('listMsg').innerHTML = '<span class="spinner"></span>Importing…';
  const r = await fetch('/api/queue/upload', {method:'POST', body: fd}).then(x => x.json());
  $('listMsg').textContent = r.ok
    ? `Imported ${r.added} · skipped invalid ${r.invalid} · duplicates ${r.duplicates} · queue now ${r.total}`
    : (r.error || 'Import failed');
  $('listMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
  await refreshQueue();
};

$('btnPaste').onclick = async () => {
  const text = $('pasteList').value;
  const r = await api('/api/queue/import', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({text})});
  $('listMsg').textContent = r.ok
    ? `Added ${r.added} · skipped invalid ${r.invalid} · duplicates ${r.duplicates} · queue now ${r.total}`
    : (r.error || 'Failed');
  $('listMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
  if (r.ok) $('pasteList').value = '';
  await refreshQueue();
};

$('btnClearQueue').onclick = async () => {
  if (!confirm('Clear the entire username queue?')) return;
  await api('/api/queue/clear', {method:'POST'});
  await refreshQueue();
  $('listMsg').textContent = 'Queue cleared.';
  $('listMsg').className = 'msg ok';
};

$('btnMonStart').onclick = async () => {
  const interval = parseFloat($('monInterval').value) || 30;
  const r = await api('/api/monitor/start', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({interval})});
  $('monMsg').textContent = r.ok ? 'Monitor started.' : (r.error || 'Failed');
  $('monMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
};
$('btnMonStop').onclick = async () => {
  await api('/api/monitor/stop', {method:'POST'});
  $('monMsg').textContent = 'Monitor stop requested.';
};

$('btnWhToggle').onclick = () => {
  const inp = $('whUrl');
  if (inp.type === 'password') { inp.type = 'text'; $('btnWhToggle').textContent = 'Hide'; }
  else { inp.type = 'password'; $('btnWhToggle').textContent = 'Show'; }
};
$('btnWhSave').onclick = async () => {
  const r = await api('/api/webhook', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({url: $('whUrl').value, enabled: $('whEnabled').checked})});
  $('whMsg').textContent = r.ok ? 'Saved.' : (r.error || 'Failed');
  $('whMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
  if (r.ok) $('whUrl').value = '';
};
$('btnWhTest').onclick = async () => {
  $('whMsg').innerHTML = '<span class="spinner"></span>Testing from local Python process…';
  $('whMsg').className = 'msg info';
  const r = await api('/api/webhook/test', {method:'POST'});
  $('whMsg').textContent = r.ok ? ('OK: ' + r.message) : ('FAIL: ' + (r.message || r.error));
  $('whMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
};

$('btnProxySave').onclick = async () => {
  if ($('proxyEnabled').checked && !$('proxyAck').checked) {
    $('proxyMsg').textContent = 'Acknowledge the proxy notice before enabling.';
    $('proxyMsg').className = 'msg err';
    return;
  }
  const host = $('proxyHost').value.trim();
  const port = $('proxyPort').value.trim();
  let url = host;
  if (host && port && !host.includes('://')) url = `http://${host}:${port}`;
  else if (host && port && host.includes('://') && !/:\\d+$/.test(host.split('://')[1].split('/')[0])) {
    // leave full URL as-is
  }
  const r = await api('/api/proxy', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({
    url, enabled: $('proxyEnabled').checked, ack: $('proxyAck').checked,
    user: $('proxyUser').value, pass: $('proxyPass').value
  })});
  $('proxyMsg').textContent = r.ok ? 'Saved.' : (r.error || 'Failed');
  $('proxyMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
  if (r.ok) $('proxyPass').value = '';
};
$('btnProxyTest').onclick = async () => {
  $('proxyMsg').innerHTML = '<span class="spinner"></span>Testing…';
  const r = await api('/api/proxy/test', {method:'POST'});
  $('proxyMsg').textContent = r.ok ? ('OK: ' + r.message) : ('FAIL: ' + (r.message || r.error));
  $('proxyMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
};
$('btnProxyClear').onclick = async () => {
  await api('/api/proxy', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({url:'', enabled:false, ack:false, user:'', pass:''})});
  $('proxyHost').value = ''; $('proxyPort').value = ''; $('proxyUser').value = ''; $('proxyPass').value = '';
  $('proxyEnabled').checked = false;
  $('proxyMsg').textContent = 'Proxy removed.';
  $('proxyMsg').className = 'msg ok';
};

$('btnVpnRefresh').onclick = () => api('/api/vpn/refresh', {method:'POST'});
$('btnSetSave').onclick = async () => {
  const r = await api('/api/settings', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({
    concurrency: parseInt($('setConc').value,10),
    request_delay: parseFloat($('setDelay').value),
    request_timeout: parseFloat($('setTimeout').value),
    monitor_interval: parseFloat($('setMon').value),
    preferred_interface: $('setIface').value,
  })});
  $('setMsg').textContent = r.ok ? 'Settings saved.' : (r.error || 'Failed');
  $('setMsg').className = 'msg ' + (r.ok ? 'ok' : 'err');
};

async function loadHistory() {
  const r = await api('/api/history');
  const tb = $('historyBody');
  if (!r.ok || !r.rows) { tb.innerHTML = '<tr><td colspan="4" class="empty">Empty</td></tr>'; return; }
  tb.innerHTML = r.rows.length ? r.rows.map(row => `<tr>
    <td>${esc(row[0])}</td><td>${pill(row[1])}</td><td>${Math.round(row[2]||0)}</td><td>${esc(row[3]||'')}</td>
  </tr>`).join('') : '<tr><td colspan="4" class="empty">Empty</td></tr>';
}
$('btnHistRefresh').onclick = loadHistory;
$('btnDiag').onclick = async () => {
  const r = await api('/api/diagnostics');
  $('diagOut').textContent = r.text || JSON.stringify(r, null, 2);
};

window.addEventListener('resize', drawChart);
connectWS();
api('/api/state').then(applyState).catch(()=>{});
refreshQueue();
</script>
</body>
</html>
"""


def find_free_port(host: str = "127.0.0.1", start: int = 8765, span: int = 30) -> int:
    for port in range(start, start + span):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError("No free port found in range")


def open_browser(url: str) -> None:
    if os.environ.get("TERMUX_VERSION") or Path("/data/data/com.termux").exists():
        try:
            subprocess.Popen(
                ["termux-open-url", url],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return
        except Exception:
            pass
    try:
        webbrowser.open(url)
    except Exception:
        pass


def _import_sniper():
    try:
        import sniper as sn  # type: ignore
        return sn
    except Exception:
        import Sniper as sn  # type: ignore
        return sn


def _parse_usernames(text: str) -> tuple:
    """Return (valid_unique, invalid_count, duplicate_count)."""
    seen = set()
    valid: List[str] = []
    invalid = 0
    duplicates = 0
    for line in (text or "").splitlines():
        u = line.strip().lower()
        if not u or u.startswith("#"):
            continue
        if not USER_RE.match(u):
            invalid += 1
            continue
        if u in seen:
            duplicates += 1
            continue
        seen.add(u)
        valid.append(u)
    return valid, invalid, duplicates


class WebDashboard:
    def __init__(self, app_ref: Any):
        self.app_ref = app_ref
        self._websockets: Set[web.WebSocketResponse] = set()
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None
        self._broadcast_task: Optional[asyncio.Task] = None
        self._batch_task: Optional[asyncio.Task] = None
        self._shutdown_event = asyncio.Event()
        self.port = 8765

    def _session_progress(self) -> Dict[str, Any]:
        try:
            sn = _import_sniper()
            active = sn.db_session_get_active()
            if not active:
                return {"has_session": False}
            return {
                "has_session": True,
                "id": active["id"],
                "status": active["status"],
                "cursor_idx": active["cursor_idx"],
                "total": active["total"],
                "gen_mode": active.get("gen_mode") or "",
                "checked": len(sn.db_session_checked_set(active["id"])),
            }
        except Exception:
            return {"has_session": False}

    def snapshot(self) -> Dict[str, Any]:

        a = self.app_ref
        st = a.stats
        rl = a.rl
        wh = a.wh_stats
        cfg = a.cfg
        vpn = a.vpn
        sn = _import_sniper()

        recent = []
        for r in list(st.recent)[:15]:
            ts = datetime.fromtimestamp(r.timestamp, tz=timezone.utc).strftime("%H:%M:%S")
            recent.append(
                {
                    "username": r.username,
                    "status": r.status.value if hasattr(r.status, "value") else str(r.status),
                    "response_ms": r.response_ms,
                    "webhook_ok": r.webhook_ok,
                    "time": ts,
                }
            )

        last_ok = "—"
        if getattr(wh, "last_ok_ts", None):
            last_ok = datetime.fromtimestamp(wh.last_ok_ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

        return {
            "version": getattr(a, "version", None) or getattr(sn, "APP_VERSION", "1.3.2"),
            "session_id": st.session_id,
            "uptime": st.uptime() if callable(getattr(st, "uptime", None)) else time.time() - st.start_time,
            "checks_performed": st.checks_performed,
            "available": st.available,
            "taken": st.taken,
            "failed": st.failed,
            "rate_limited": st.rate_limited,
            "webhooks_sent": wh.sent,
            "webhooks_failed": wh.failed,
            "webhooks_pending": wh.pending,
            "webhook_last_error": wh.last_error or "",
            "webhook_last_ok": last_ok,
            "webhook_enabled": bool(cfg.get("webhook_enabled")),
            "webhook_ready": bool(cfg.get("webhook_url")),
            "webhook_masked": self._mask_wh(cfg.get("webhook_url", "")),
            "progress_pct": st.progress_pct() if callable(getattr(st, "progress_pct", None)) else 0.0,
            "last_username": st.last_username,
            "avg_ms": st.avg_ms() if callable(getattr(st, "avg_ms", None)) else 0.0,
            "cpm": st.cpm() if callable(getattr(st, "cpm", None)) else 0.0,
            "eta_seconds": st.eta_seconds() if callable(getattr(st, "eta_seconds", None)) else None,
            "response_times": list(st.response_times)[-60:],
            "network_ok": st.network_ok,
            "endpoint_ok": st.endpoint_ok,
            "proxy_enabled": bool(cfg.get("proxy_enabled")),
            "proxy_ack": bool(cfg.get("proxy_ack")),
            "proxy_url_masked": self._mask_proxy(cfg.get("proxy_url", "")),
            "vpn_provider": vpn.provider if vpn else "Unknown",
            "vpn_connected": vpn.connected if vpn else "Unknown",
            "vpn_detail": vpn.detail if vpn else "",
            "db_ok": Path(getattr(sn, "DB_PATH", Path("data/sniper.db"))).exists(),
            "mode": st.mode.value if hasattr(st.mode, "value") else str(st.mode),
            "queue_len": len(getattr(a, "usernames", []) or []),
            "gen_mode": getattr(a, "gen_mode", "") or "",
            "session_progress": self._session_progress(),
            "queue": list(getattr(a, "usernames", []) or [])[:500],
            "cooldown": rl.current_cooldown if rl else 0.0,
            "last_error": st.last_error or "",
            "settings": {
                "concurrency": cfg.get("concurrency", 2),
                "request_delay": cfg.get("request_delay", 0.75),
                "request_timeout": cfg.get("request_timeout", 12.0),
                "monitor_interval": cfg.get("monitor_interval", 30.0),
                "preferred_interface": cfg.get("preferred_interface", "ask"),
            },
            "recent": recent,
        }

    @staticmethod
    def _mask_wh(url: str) -> str:
        if not url:
            return "(not set)"
        try:
            parts = url.rstrip("/").split("/")
            if len(parts) >= 2:
                return f".../{parts[-2][:4]}…/{parts[-1][:4]}…"
        except Exception:
            pass
        return "(set)"

    @staticmethod
    def _mask_proxy(url: str) -> str:
        if not url:
            return "(not set)"
        try:
            from urllib.parse import urlparse
            p = urlparse(url)
            host = p.hostname or "?"
            port = f":{p.port}" if p.port else ""
            return f"{p.scheme or 'http'}://{host}{port}"
        except Exception:
            return "(set)"

    def _persist_queue(self) -> None:
        sn = _import_sniper()
        names = list(self.app_ref.usernames)
        sn.write_usernames(names)
        self.app_ref.stats.total_loaded = len(names)

    async def _broadcast_loop(self) -> None:
        while not self._shutdown_event.is_set():
            if self._websockets:
                payload = json.dumps(self.snapshot())
                dead = []
                for ws in list(self._websockets):
                    try:
                        await ws.send_str(payload)
                    except Exception:
                        dead.append(ws)
                for ws in dead:
                    self._websockets.discard(ws)
            try:
                await asyncio.wait_for(self._shutdown_event.wait(), timeout=0.5)
            except asyncio.TimeoutError:
                pass

    async def handle_index(self, request: web.Request) -> web.Response:
        return web.Response(text=DASHBOARD_HTML, content_type="text/html")

    async def handle_state(self, request: web.Request) -> web.Response:
        return web.json_response(self.snapshot())

    async def handle_ws(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self._websockets.add(ws)
        try:
            await ws.send_str(json.dumps(self.snapshot()))
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    try:
                        data = json.loads(msg.data)
                        if data.get("action") in ("pause", "resume", "stop"):
                            await self._control(data["action"])
                    except Exception:
                        pass
                elif msg.type in (WSMsgType.ERROR, WSMsgType.CLOSE):
                    break
        finally:
            self._websockets.discard(ws)
        return ws

    async def _control(self, action: str) -> Dict[str, Any]:
        eng = self.app_ref.engine
        if action == "pause":
            eng.pause()
            return {"ok": True}
        if action == "resume":
            eng.resume()
            return {"ok": True}
        if action == "stop":
            eng.request_stop()
            return {"ok": True}
        return {"ok": False, "error": "unknown action"}

    async def handle_control(self, request: web.Request) -> web.Response:
        body = await request.json()
        return web.json_response(await self._control(body.get("action", "")))

    async def handle_single(self, request: web.Request) -> web.Response:
        return web.json_response(
            {"ok": False, "error": "Single username checking is temporarily unavailable while this feature is being repaired."},
            status=503,
        )
        # Original implementation intentionally retained below for later repair/re-enabling.
        body = await request.json()
        username = (body.get("username") or "").strip().lower()
        if not username:
            return web.json_response({"ok": False, "error": "username required"})
        try:
            r = await self.app_ref.engine.check_one(username)
            status = r.status.value if hasattr(r.status, "value") else str(r.status)
            # Never promote errors to available
            if status == "available" and r.error:
                status = "error"
            return web.json_response(
                {
                    "ok": True,
                    "result": {
                        "username": r.username,
                        "status": status,
                        "response_ms": r.response_ms,
                        "error": r.error,
                        "http_code": r.http_code,
                    },
                }
            )
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)})

    async def handle_batch(self, request: web.Request) -> web.Response:
        names = list(self.app_ref.usernames or [])
        if not names:
            return web.json_response({"ok": False, "error": "queue empty — import usernames first"})
        if self._batch_task and not self._batch_task.done():
            return web.json_response({"ok": False, "error": "batch already running"})

        try:
            body = await request.json()
        except Exception:
            body = {}
        resume = bool(body.get("resume", True))
        force_new = bool(body.get("new_session", False))

        sn = _import_sniper()
        sid = None
        start_index = 0
        skip_set = set()
        gen_mode = getattr(self.app_ref, "gen_mode", "") or ""

        if resume and not force_new:
            active = sn.db_session_get_active()
            if active:
                sid = active["id"]
                start_index = int(active.get("cursor_idx") or 0)
                skip_set = sn.db_session_checked_set(sid)
                gen_mode = active.get("gen_mode") or gen_mode

        if force_new:
            active = sn.db_session_get_active()
            if active:
                try:
                    sn.db_session_update(active["id"], int(active.get("cursor_idx") or 0), "completed")
                except Exception:
                    pass
            sid = None
            start_index = 0
            skip_set = set()

        async def _run():
            try:
                await self.app_ref.engine.check_many_once(
                    names,
                    session_id=sid,
                    start_index=start_index,
                    skip_checked=skip_set,
                    gen_mode=gen_mode,
                )
            except Exception as e:
                log.exception("batch error: %s", e)

        self._batch_task = asyncio.create_task(_run())
        return web.json_response({
            "ok": True,
            "count": len(names),
            "resumed": bool(sid),
            "start_index": start_index,
            "skipped": len(skip_set),
            "session_id": sid,
            "gen_mode": gen_mode,
        })

    async def handle_queue(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True, "usernames": list(self.app_ref.usernames or []), "total": len(self.app_ref.usernames or [])})

    async def handle_queue_import(self, request: web.Request) -> web.Response:
        body = await request.json()
        valid, invalid, duplicates = _parse_usernames(body.get("text") or "")
        existing = set(self.app_ref.usernames or [])
        added = 0
        for u in valid:
            if u in existing:
                duplicates += 1
            else:
                self.app_ref.usernames.append(u)
                existing.add(u)
                added += 1
        self._persist_queue()
        return web.json_response({"ok": True, "added": added, "invalid": invalid, "duplicates": duplicates, "total": len(self.app_ref.usernames)})

    async def handle_queue_upload(self, request: web.Request) -> web.Response:
        reader = await request.multipart()
        field = await reader.next()
        if field is None:
            return web.json_response({"ok": False, "error": "no file"})
        filename = field.filename or ""
        if filename and not filename.lower().endswith(".txt"):
            return web.json_response({"ok": False, "error": "only .txt files accepted"})
        data = await field.read(decode=False)
        try:
            text = data.decode("utf-8", errors="ignore")
        except Exception:
            return web.json_response({"ok": False, "error": "could not decode file"})
        if len(text) > 5_000_000:
            return web.json_response({"ok": False, "error": "file too large"})
        valid, invalid, duplicates = _parse_usernames(text)
        existing = set(self.app_ref.usernames or [])
        added = 0
        for u in valid:
            if u in existing:
                duplicates += 1
            else:
                self.app_ref.usernames.append(u)
                existing.add(u)
                added += 1
        self._persist_queue()
        return web.json_response({"ok": True, "added": added, "invalid": invalid, "duplicates": duplicates, "total": len(self.app_ref.usernames)})

    async def handle_queue_remove(self, request: web.Request) -> web.Response:
        body = await request.json()
        u = (body.get("username") or "").strip().lower()
        self.app_ref.usernames = [x for x in (self.app_ref.usernames or []) if x != u]
        self._persist_queue()
        return web.json_response({"ok": True, "total": len(self.app_ref.usernames)})

    async def handle_queue_clear(self, request: web.Request) -> web.Response:
        self.app_ref.usernames = []
        self._persist_queue()
        return web.json_response({"ok": True, "total": 0})

    async def handle_monitor_start(self, request: web.Request) -> web.Response:
        body = await request.json()
        interval = float(body.get("interval") or self.app_ref.cfg.get("monitor_interval", 30))
        self.app_ref.cfg["monitor_interval"] = interval
        names = list(self.app_ref.usernames or [])
        if not names:
            return web.json_response({"ok": False, "error": "queue empty"})
        try:
            self.app_ref.engine.start_monitor(names)
            return web.json_response({"ok": True})
        except Exception as e:
            return web.json_response({"ok": False, "error": str(e)})

    async def handle_monitor_stop(self, request: web.Request) -> web.Response:
        try:
            self.app_ref.engine.stop_monitor()
            self.app_ref.engine.request_stop()
        except Exception:
            pass
        return web.json_response({"ok": True})

    async def handle_webhook(self, request: web.Request) -> web.Response:
        return web.json_response(
            {"ok": False, "error": "Webhook Center configuration is temporarily unavailable while this feature is being repaired."},
            status=503,
        )
        # Original implementation intentionally retained below for later repair/re-enabling.
        body = await request.json()
        url = (body.get("url") or "").strip()
        enabled = bool(body.get("enabled", True))
        cfg = self.app_ref.cfg
        sn = _import_sniper()
        if url:
            ok, msg = self.app_ref.webhook.validate_url(url)
            if not ok:
                return web.json_response({"ok": False, "error": msg})
            cfg["webhook_url"] = url
        cfg["webhook_enabled"] = enabled
        sn.save_config(cfg)
        self.app_ref.webhook.reload(cfg)
        return web.json_response({"ok": True})

    async def handle_webhook_test(self, request: web.Request) -> web.Response:
        return web.json_response(
            {"ok": False, "message": "Webhook testing is temporarily unavailable while this feature is being repaired."},
            status=503,
        )
        # Original implementation intentionally retained below for later repair/re-enabling.
        try:
            # Ensure URL loaded
            self.app_ref.webhook.reload(self.app_ref.cfg)
            ok, msg = await self.app_ref.webhook.test_connection()
            return web.json_response({"ok": ok, "message": msg})
        except Exception as e:
            return web.json_response({"ok": False, "message": str(e)})

    async def handle_proxy(self, request: web.Request) -> web.Response:
        body = await request.json()
        cfg = self.app_ref.cfg
        sn = _import_sniper()
        if "url" in body:
            cfg["proxy_url"] = (body.get("url") or "").strip()
        if "user" in body:
            cfg["proxy_user"] = (body.get("user") or "").strip()
        if "pass" in body and body.get("pass"):
            cfg["proxy_pass"] = str(body.get("pass") or "")
        cfg["proxy_ack"] = bool(body.get("ack", cfg.get("proxy_ack", False)))
        enabled = bool(body.get("enabled", False))
        if enabled and not cfg.get("proxy_ack"):
            return web.json_response({"ok": False, "error": "acknowledge the proxy notice first"})
        cfg["proxy_enabled"] = enabled
        sn.save_config(cfg)
        self.app_ref.engine.reload_cfg(cfg)
        return web.json_response({"ok": True})

    async def handle_proxy_test(self, request: web.Request) -> web.Response:
        cfg = self.app_ref.cfg
        if not cfg.get("proxy_enabled"):
            return web.json_response({"ok": False, "message": "proxy not enabled"})
        if not cfg.get("proxy_ack"):
            return web.json_response({"ok": False, "message": "proxy notice not acknowledged"})
        proxy = self.app_ref.engine._proxy_dict()
        if not proxy:
            return web.json_response({"ok": False, "message": "no proxy URL configured"})
        try:
            import aiohttp
            timeout = aiohttp.ClientTimeout(total=12)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get("https://discord.com/api/v9/gateway", proxy=proxy) as resp:
                    if resp.status == 200:
                        return web.json_response({"ok": True, "message": f"reachable (HTTP {resp.status})"})
                    return web.json_response({"ok": False, "message": f"HTTP {resp.status}"})
        except Exception as e:
            return web.json_response({"ok": False, "message": str(e)[:160]})

    async def handle_vpn_refresh(self, request: web.Request) -> web.Response:
        sn = _import_sniper()
        self.app_ref.vpn = sn.detect_vpn()
        return web.json_response({"ok": True})

    async def handle_settings(self, request: web.Request) -> web.Response:
        body = await request.json()
        cfg = self.app_ref.cfg
        sn = _import_sniper()
        for k in ("concurrency", "request_delay", "request_timeout", "monitor_interval", "preferred_interface"):
            if k in body and body[k] is not None:
                cfg[k] = body[k]
        sn.save_config(cfg)
        self.app_ref.engine.reload_cfg(cfg)
        return web.json_response({"ok": True})

    async def handle_history(self, request: web.Request) -> web.Response:
        sn = _import_sniper()
        rows = sn.db_recent_checks(40)
        out = []
        for row in rows:
            u, st, ms, ts = row[0], row[1], row[2], row[3] if len(row) > 3 else ""
            out.append([u, st, ms, str(ts)])
        return web.json_response({"ok": True, "rows": out})

    async def handle_diagnostics(self, request: web.Request) -> web.Response:
        a = self.app_ref
        lines = [
            f"PublicDefenses v{self.snapshot()['version']}",
            f"Python {sys.version.split()[0]}",
            f"Mode {a.stats.mode}",
            f"Network {a.stats.network_ok}  Endpoint {a.stats.endpoint_ok}",
            f"Queue {len(a.usernames)}  Session checks {a.stats.checks_performed}",
            f"Proxy enabled={a.cfg.get('proxy_enabled')} ack={a.cfg.get('proxy_ack')}",
            f"Webhook set={bool(a.cfg.get('webhook_url'))}",
            f"VPN {a.vpn.provider if a.vpn else '?'} / {a.vpn.connected if a.vpn else '?'}",
            f"Bind 127.0.0.1:{self.port}",
            "Webhook delivery uses DiscordBot UA (avoids 50067 Invalid request origin).",
        ]
        return web.json_response({"ok": True, "text": "\n".join(lines)})

    async def handle_shutdown(self, request: web.Request) -> web.Response:
        self._shutdown_event.set()
        asyncio.get_event_loop().call_later(0.3, lambda: asyncio.create_task(self.stop()))
        return web.json_response({"ok": True})


    async def handle_generate(self, request: web.Request) -> web.Response:
        """Generate 3c/4c wordlist and optionally load into queue."""
        body = await request.json()
        mode = (body.get("mode") or "").strip()
        limit = int(body.get("limit") or 0)
        load = bool(body.get("load", True))
        specs = {
            "3c-letters": (3, "abcdefghijklmnopqrstuvwxyz", "3char_letters.txt"),
            "3c-alnum": (3, "abcdefghijklmnopqrstuvwxyz0123456789", "3char_alnum.txt"),
            "4c-letters": (4, "abcdefghijklmnopqrstuvwxyz", "4char_letters.txt"),
            "4c-alnum": (4, "abcdefghijklmnopqrstuvwxyz0123456789", "4char_alnum.txt"),
        }
        if mode not in specs:
            return web.json_response({"ok": False, "error": "mode must be 3c-letters|3c-alnum|4c-letters|4c-alnum"})
        length, charset, fname = specs[mode]
        sn = _import_sniper()
        out = sn.WORDLISTS_DIR / fname
        # Cap huge gens in web UI unless limit set
        if limit <= 0 and length >= 4 and len(charset) >= 26:
            limit = 5000  # safety default for full 4c letters on mobile
        n = sn.generate_wordlist(out, length, charset, limit=limit)
        if load:
            names = sn.load_usernames(out)
            self.app_ref.usernames = names
            self.app_ref.gen_mode = mode
            self.app_ref.stats.total_loaded = len(names)
            sn.write_usernames(names)
        return web.json_response({"ok": True, "written": n, "path": str(out), "loaded": load, "queue": len(self.app_ref.usernames), "mode": mode})

    async def handle_session(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": True, **self._session_progress()})

    def make_app(self) -> web.Application:
        app = web.Application(client_max_size=6 * 1024 * 1024)
        app.router.add_get("/", self.handle_index)
        app.router.add_get("/api/state", self.handle_state)
        app.router.add_get("/ws", self.handle_ws)
        app.router.add_post("/api/control", self.handle_control)
        app.router.add_post("/api/check/single", self.handle_single)
        app.router.add_post("/api/check/batch", self.handle_batch)
        app.router.add_post("/api/generate", self.handle_generate)
        app.router.add_get("/api/session", self.handle_session)
        app.router.add_get("/api/queue", self.handle_queue)
        app.router.add_post("/api/queue/import", self.handle_queue_import)
        app.router.add_post("/api/queue/upload", self.handle_queue_upload)
        app.router.add_post("/api/queue/remove", self.handle_queue_remove)
        app.router.add_post("/api/queue/clear", self.handle_queue_clear)
        app.router.add_post("/api/monitor/start", self.handle_monitor_start)
        app.router.add_post("/api/monitor/stop", self.handle_monitor_stop)
        app.router.add_post("/api/webhook", self.handle_webhook)
        app.router.add_post("/api/webhook/test", self.handle_webhook_test)
        app.router.add_post("/api/proxy", self.handle_proxy)
        app.router.add_post("/api/proxy/test", self.handle_proxy_test)
        app.router.add_post("/api/vpn/refresh", self.handle_vpn_refresh)
        app.router.add_post("/api/settings", self.handle_settings)
        app.router.add_get("/api/history", self.handle_history)
        app.router.add_get("/api/diagnostics", self.handle_diagnostics)
        app.router.add_post("/api/shutdown", self.handle_shutdown)
        return app

    async def start(self) -> str:
        self.port = find_free_port()
        app = self.make_app()
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, "127.0.0.1", self.port)
        await self._site.start()
        self._broadcast_task = asyncio.create_task(self._broadcast_loop())
        url = f"http://127.0.0.1:{self.port}/"
        log.info("Web dashboard listening on %s", url)
        return url

    async def stop(self) -> None:
        self._shutdown_event.set()
        if self._broadcast_task:
            self._broadcast_task.cancel()
            try:
                await self._broadcast_task
            except Exception:
                pass
        for ws in list(self._websockets):
            try:
                await ws.close()
            except Exception:
                pass
        self._websockets.clear()
        if self._site:
            await self._site.stop()
        if self._runner:
            await self._runner.cleanup()

    async def run_until_shutdown(self) -> str:
        url = await self.start()
        open_browser(url)
        print(f"\n  PublicDefenses Web Dashboard")
        print(f"  Local only → {url}")
        print(f"  Press Ctrl+C to stop.\n")
        try:
            await self._shutdown_event.wait()
        except asyncio.CancelledError:
            pass
        await self.stop()
        return url
