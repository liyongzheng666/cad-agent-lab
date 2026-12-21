#!/usr/bin/env python3
"""
CAD Geometry Modeling — Offline HTML Research Report Scaffolder
Generates zero-CDN, self-contained HTML report skeletons matching the unified
industrial precision design system across 5 standard archetypes:
  - probe      : White-box kernel probe / mechanism showcase
  - anatomy    : Single-case 2D/3D synchronized comparison & anatomy
  - benchmark  : Multi-kernel matrix benchmark / quantitative report
  - dashboard  : Industrial testbench acceptance dashboard
  - workbench  : Light/dark adaptive offline engineering workbench
"""

import argparse
import html
import os
import sys

COMMON_CSS = """
  :root {
    --bg: #f6f8fa;
    --surface: #ffffff;
    --surface-subtle: #f8fafc;
    --surface-muted: #f0f4f7;
    --surface-code: #0f172a;
    --ink: #0f172a;
    --ink-body: #334155;
    --ink-muted: #475467;
    --border: #d0d7de;
    --border-soft: #e2e8f0;
    --accent: #007377;
    --accent-strong: #00575a;
    --accent-soft: #e6f4f4;
    --eng-base: #334155;
    --eng-nx: #0284c7;
    --eng-brand: #1d4ed8;
    --eng-sw: #6d28d9;
    --eng-diff: #e11d48;
    --eng-gold: #d97706;
    --geom-dist: #ea580c;
    --geom-ang: #059669;
    --ok: #15803d;
    --ok-soft: #f0fdf4;
    --warn: #b45309;
    --warn-soft: #fffbeb;
    --fail: #b91c1c;
    --fail-soft: #fef2f2;
    --font-sans: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    --font-mono: "JetBrains Mono", "SF Mono", "Cascadia Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --radius: 10px;
    --radius-sm: 6px;
    --shadow-sm: 0 1px 3px rgba(15, 23, 42, 0.06);
  }
  *, *::before, *::after { box-sizing: border-box; }
  html {
    scroll-behavior: smooth;
    scroll-padding-top: 72px;
    background: var(--bg);
    color: var(--ink);
    font-family: var(--font-sans);
    font-size: 16px;
    line-height: 1.62;
    -webkit-font-smoothing: antialiased;
  }
  @media (prefers-reduced-motion: reduce) { html { scroll-behavior: auto; } }
  body { margin: 0; padding: 0 0 56px; font-size: 0.9375rem; color: var(--ink-body); }
  code, .mono { font-family: var(--font-mono); font-size: 0.88em; font-variant-numeric: tabular-nums; }
  :not(pre) > code { background: var(--surface-muted); color: var(--accent-strong); padding: 0.1em 0.36em; border-radius: 4px; }
  .tabular { font-variant-numeric: tabular-nums; }
  .wrap { max-width: __MAX_W__; margin: 0 auto; padding: 0 20px; }
  .panel {
    background: var(--surface); border: 1px solid var(--border);
    border-radius: var(--radius); padding: 18px 20px; margin-bottom: 18px;
    box-shadow: var(--shadow-sm);
  }
  .panel h2 { margin: 0 0 8px; font-size: 1.2rem; color: var(--ink); }
  .lead { margin: 0 0 14px; color: var(--ink-muted); max-width: 72ch; font-size: 0.9rem; }
  .kpi-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; margin: 18px 0; }
  @media (max-width: 1080px) { .kpi-row { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  @media (max-width: 620px) { .kpi-row { grid-template-columns: 1fr; } }
  .kpi {
    background: var(--surface); border: 1px solid var(--border); border-top: 4px solid var(--eng-base);
    border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow-sm);
  }
  .kpi.k-nx { border-top-color: var(--eng-nx); }
  .kpi.k-diff { border-top-color: var(--eng-diff); }
  .kpi.k-sw { border-top-color: var(--eng-sw); }
  .kpi.k-teal { border-top-color: var(--accent); }
  .kpi-title { font-size: 0.82rem; font-weight: 700; color: var(--ink-muted); }
  .kpi-val { font-size: 1.35rem; font-weight: 800; color: var(--ink); margin: 4px 0; font-variant-numeric: tabular-nums; }
  .kpi-sub { font-size: 0.8rem; color: var(--ink-muted); }
  .table-wrapper {
    overflow: auto; max-inline-size: 100%; container-type: inline-size;
    background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius);
  }
  table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 0.84rem; text-align: left; }
  thead th {
    position: sticky; inset-block-start: 0; z-index: 2;
    background: var(--surface-subtle); color: var(--ink); font-weight: 700;
    padding: 9px 12px; border-bottom: 1px solid var(--border); white-space: nowrap;
  }
  tbody td, tbody th { padding: 9px 12px; border-bottom: 1px solid var(--border-soft); vertical-align: top; }
  tbody tr:last-child td, tbody tr:last-child th { border-bottom: 0; }
  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.75rem; font-weight: 700; }
  .p-ok { background: var(--ok-soft); color: var(--ok); }
  .p-warn { background: var(--warn-soft); color: var(--warn); }
  .p-fail { background: var(--fail-soft); color: var(--fail); }
  .analogy-strip {
    margin: 16px 0; padding: 14px 18px; background: var(--surface);
    border: 1px solid var(--border-soft); border-left: 4px solid var(--accent);
    border-radius: 0 var(--radius) var(--radius) 0; box-shadow: var(--shadow-sm);
  }
  .insight-box {
    margin-top: 14px; padding: 14px 16px; border-radius: var(--radius);
    background: linear-gradient(90deg, #f0f9ff 0%, #f5f3ff 100%);
    border: 1px solid #bae6fd; font-size: 0.88rem; color: var(--ink);
  }
  button {
    font-family: inherit; font-size: 0.82rem; font-weight: 600; padding: 6px 12px;
    border-radius: var(--radius-sm); border: 1px solid var(--border);
    background: var(--surface); color: var(--ink); cursor: pointer;
  }
  button:focus-visible, a:focus-visible, summary:focus-visible {
    outline: 2px solid var(--accent); outline-offset: 2px;
  }
  button.active { background: var(--ink); color: #fff; border-color: var(--ink); }
  .controls {
    display: flex; flex-wrap: wrap; gap: 8px; align-items: center;
    background: var(--surface-subtle); border: 1px solid var(--border-soft);
    border-radius: var(--radius-sm); padding: 8px 12px; margin-bottom: 12px;
  }
  .site-footer {
    max-width: __MAX_W__; margin: 28px auto 0; padding: 16px 20px 0;
    border-top: 1px solid var(--border); font-size: 0.8rem; color: var(--ink-muted);
    display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px;
  }
"""


def build_probe(title: str, subtitle: str, badge: str) -> str:
    extra_css = """
  .site-header {
    position: sticky; top: 0; z-index: 40;
    background: rgba(246, 248, 250, 0.92); backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border-soft);
  }
  .header-inner {
    max-width: 1180px; margin: 0 auto; padding: 12px 20px;
    display: flex; justify-content: space-between; align-items: center; gap: 16px;
  }
  .brand { font-weight: 800; color: var(--ink); text-decoration: none; }
  .nav-links { display: flex; gap: 6px; overflow-x: auto; }
  .nav-links a {
    color: var(--ink-body); text-decoration: none; font-size: 0.84rem; font-weight: 500;
    padding: 5px 10px; border-radius: var(--radius-sm); white-space: nowrap;
  }
  .nav-links a:hover { background: var(--accent-soft); color: var(--accent-strong); }
  .opening { padding: 32px 0 22px; border-bottom: 1px solid var(--border); margin-bottom: 24px; }
  .opening h1 { margin: 0 0 10px; font-size: clamp(1.6rem, 2.8vw, 2.2rem); line-height: 1.22; }
  .arch-grid { display: grid; grid-template-columns: minmax(260px, 0.9fr) minmax(0, 1.4fr); gap: 16px; margin-top: 18px; }
  @media (max-width: 860px) { .arch-grid { grid-template-columns: 1fr; } }
  .layer-stack { display: flex; flex-direction: column; gap: 8px; }
  .layer-tab {
    text-align: left; padding: 12px 14px; border-radius: var(--radius);
    border: 1px solid var(--border); background: var(--surface);
  }
  .layer-tab[aria-selected="true"] { border-color: var(--accent); background: var(--accent-soft); }
  .kv-list { display: grid; grid-template-columns: 110px 1fr; gap: 8px 12px; padding-top: 10px; border-top: 1px solid var(--border-soft); }
  .kv-key { font-weight: 600; color: var(--ink-muted); font-size: 0.84rem; }
  .trace-console {
    background: var(--surface-code); color: #e2e8f0; border-radius: var(--radius);
    padding: 14px 16px; font-family: var(--font-mono); font-size: 0.82rem; overflow-x: auto;
  }
  details { border-bottom: 1px solid var(--border-soft); padding: 10px 0; }
  summary { font-weight: 600; color: var(--ink); cursor: pointer; }
"""
    css = COMMON_CSS.replace("__MAX_W__", "1180px") + extra_css
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <style>{css}</style>
</head>
<body>
  <header class="site-header">
    <div class="header-inner">
      <a class="brand" href="#top">{title} <span class="mono" style="font-weight:500;color:var(--ink-muted);font-size:0.8rem;">{badge}</span></a>
      <nav class="nav-links" aria-label="章节导航">
        <a href="#arch">架构总览</a>
        <a href="#evidence">实测拆解</a>
        <a href="#matrix">速查矩阵</a>
        <a href="#boundary">能力边界</a>
      </nav>
    </div>
  </header>

  <main id="top" class="wrap">
    <section class="opening" id="arch">
      <h1>{title}</h1>
      <p class="lead">{subtitle}</p>
      <div class="analogy-strip">
        <strong>一句话通俗理解：</strong>在此用工程类比直击核心机制，帮助读者在 15 秒内建立准确心智模型。
      </div>
      <div class="arch-grid">
        <div class="layer-stack" role="tablist" aria-label="分层观测架构">
          <button type="button" class="layer-tab" role="tab" aria-selected="true" data-target="layer-1">
            <div><strong>第一层 · 高层特征与参数层</strong></div>
            <div style="font-size:0.82rem;color:var(--ink-muted);">特征树、隐藏子特征与依赖图</div>
          </button>
          <button type="button" class="layer-tab" role="tab" aria-selected="false" data-target="layer-2">
            <div><strong>第二层 · 内核拓扑与白盒调用层</strong></div>
            <div style="font-size:0.82rem;color:var(--ink-muted);">原生 B-Rep、局部容差与调用轨迹</div>
          </button>
        </div>
        <div class="panel" style="margin:0;">
          <div id="layer-1" role="tabpanel">
            <h3 style="margin-top:0;">第一层 · 高层特征与参数层</h3>
            <p class="lead">替换为实测采集的接口、返回字段与工程验证价值。</p>
            <div class="kv-list">
              <div class="kv-key">接入方式</div><div class="mono">实测探针接口</div>
              <div class="kv-key">实测产出</div><div>特征时间戳、父子依赖与面归属映射</div>
            </div>
          </div>
          <div id="layer-2" role="tabpanel" hidden>
            <h3 style="margin-top:0;">第二层 · 内核拓扑与白盒调用层</h3>
            <p class="lead">替换为原生拓扑实测结果、容差读数与调用序。</p>
            <div class="kv-list">
              <div class="kv-key">接入方式</div><div class="mono">只读查询 / 调试轨迹</div>
              <div class="kv-key">实测产出</div><div>精确解析曲面参数、局部容差与回滚记录</div>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="panel" id="evidence">
      <h2>一、实测案例与内核调用轨迹</h2>
      <p class="lead">填写标准基准模型尺寸、输入参数与实测内核调用流。</p>
      <div class="trace-console">
        <div>#001  CREATE_BASE_BODY   -> ok (faces=6, edges=12, vol=240000.00 mm³)</div>
        <div>#002  APPLY_FEATURE_OP   -> ok (new_faces=2, delta_vol=-2146.40 mm³)</div>
      </div>
    </section>

    <section class="panel" id="matrix">
      <h2>二、核心维度速查矩阵</h2>
      <div class="table-wrapper">
        <table>
          <thead>
            <tr><th>观测层级</th><th>标识稳定度</th><th>实测精度</th><th>状态</th></tr>
          </thead>
          <tbody>
            <tr><td>特征级</td><td class="mono">跨重建稳定</td><td class="mono">结构级</td><td><span class="pill p-ok">已验证</span></td></tr>
            <tr><td>B-Rep 拓扑级</td><td class="mono">依赖实体句柄</td><td class="mono">1e-6 mm</td><td><span class="pill p-warn">需句柄映射</span></td></tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel" id="boundary">
      <h2>三、能力边界与适用前提</h2>
      <details open>
        <summary>只读观测与无损导出前提</summary>
        <p class="lead" style="margin-top:8px;">补充记录该调研方法的边界条件、版本依赖与已知限制。</p>
      </details>
    </section>
  </main>

  <footer class="site-footer">
    <span>离线单文件工程调研报告 · 零外部 CDN</span>
    <span class="mono">{badge}</span>
  </footer>

  <script>
    document.querySelectorAll('.layer-tab').forEach((btn) => {{
      btn.addEventListener('click', () => {{
        document.querySelectorAll('.layer-tab').forEach((b) => b.setAttribute('aria-selected', String(b === btn)));
        document.querySelectorAll('[role="tabpanel"]').forEach((p) => {{ p.hidden = p.id !== btn.dataset.target; }});
      }});
    }});
  </script>
</body>
</html>
"""


def build_hero_report(archetype: str, title: str, subtitle: str, badge: str) -> str:
    max_w = "1480px" if archetype == "anatomy" else "1440px"
    extra_css = """
  .hero {
    background: linear-gradient(135deg, #0f172a 0%, #1e293b 48%, #0c4a6e 82%, #3b0764 100%);
    color: #fff; padding: 30px 20px 26px;
  }
  .badge-row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
  .badge {
    font-size: 12px; font-weight: 600; padding: 3px 10px; border-radius: 999px;
    background: rgba(255,255,255,0.14); border: 1px solid rgba(255,255,255,0.2); color: #e2e8f0;
  }
  .hero h1 { margin: 4px 0 8px; font-size: clamp(1.45rem, 2.6vw, 1.8rem); color: #fff; }
  .hero p { margin: 0; color: #cbd5e1; max-width: 82ch; font-size: 0.9rem; }
  .vp-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
  @media (max-width: 860px) { .vp-grid { grid-template-columns: 1fr; } }
  .vp-box { border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; background: var(--surface-subtle); }
  .vp-head {
    padding: 8px 12px; background: var(--surface); border-bottom: 1px solid var(--border-soft);
    display: flex; justify-content: space-between; font-size: 0.85rem; font-weight: 700;
  }
  .vp-cv { width: 100%; height: 280px; display: block; cursor: grab; touch-action: none; }
  .vp-foot {
    padding: 7px 12px; background: var(--surface); border-top: 1px solid var(--border-soft);
    font-size: 0.78rem; color: var(--ink-muted); font-family: var(--font-mono);
  }
"""
    css = COMMON_CSS.replace("__MAX_W__", max_w) + extra_css
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <style>{css}</style>
</head>
<body>
  <header class="hero">
    <div class="wrap">
      <div class="badge-row">
        <span class="badge">{badge}</span>
        <span class="badge">100% 离线单文件交互报告</span>
      </div>
      <h1>{title}</h1>
      <p>{subtitle}</p>
    </div>
  </header>

  <main class="wrap">
    <section class="kpi-row" aria-label="核心对比指标">
      <div class="kpi">
        <div class="kpi-title">A. 基准原生内核</div>
        <div class="kpi-val">— mm</div>
        <div class="kpi-sub">替换为实测基准指标与误差说明</div>
      </div>
      <div class="kpi k-nx">
        <div class="kpi-title">B. 商业内核对照 A</div>
        <div class="kpi-val">— mm</div>
        <div class="kpi-sub">替换为实机商业内核实测值</div>
      </div>
      <div class="kpi k-diff">
        <div class="kpi-title">C. 历史中间方案</div>
        <div class="kpi-val">— mm</div>
        <div class="kpi-sub">替换为对比方案实测偏差</div>
      </div>
      <div class="kpi k-sw">
        <div class="kpi-title">D. 目标对齐方案</div>
        <div class="kpi-val">0.000000 mm</div>
        <div class="kpi-sub">与真值标杆误差及拓扑合法性结论</div>
      </div>
    </section>

    <section class="panel">
      <h2>一、多视口三维 B-Rep 实体模型同屏同步对比</h2>
      <p class="lead">按 references/html-report/canvas-3d-viewer.js 注入实测三角网格 JSON，左键拖拽任意视口同步旋转。</p>
      <div class="controls">
        <button type="button" class="active">默认斜视</button>
        <button type="button">正立面 (XZ)</button>
        <label style="font-size:0.82rem;"><input type="checkbox" checked> 显示特征棱边</label>
        <label style="font-size:0.82rem;"><input type="checkbox" checked> 高亮新增特征面</label>
      </div>
      <div class="vp-grid">
        <div class="vp-box">
          <div class="vp-head"><span>基准方案</span><span class="mono">Baseline</span></div>
          <canvas id="cv3d-a" class="vp-cv"></canvas>
          <div class="vp-foot">等待注入真实 BRepMesh 网格数据</div>
        </div>
        <div class="vp-box">
          <div class="vp-head"><span>对齐方案 / 真值</span><span class="mono">Parity</span></div>
          <canvas id="cv3d-b" class="vp-cv"></canvas>
          <div class="vp-foot">等待注入真实 BRepMesh 网格数据</div>
        </div>
      </div>
    </section>

    <section class="panel">
      <h2>二、全维度量化参数对照表</h2>
      <div class="table-wrapper">
        <table>
          <thead>
            <tr><th>对比指标</th><th>基准原生</th><th>对照方案</th><th>目标对齐</th><th>商业真值</th></tr>
          </thead>
          <tbody>
            <tr><td>特征几何定位</td><td class="mono">—</td><td class="mono">—</td><td class="mono">—</td><td class="mono">—</td></tr>
            <tr><td>相对真值最大误差</td><td class="mono">—</td><td class="mono">—</td><td class="mono">0.000000 mm</td><td class="mono">0 (基准)</td></tr>
          </tbody>
        </table>
      </div>
      <div class="insight-box">
        <strong>核心机理结论：</strong>在此写明几何定义差异与算法/拓扑分层归因，保证结论可复现、可证伪。
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <span>离线单文件几何调研报告 · 零外部 CDN</span>
    <span class="mono">{badge}</span>
  </footer>
</body>
</html>
"""


def build_dashboard(title: str, subtitle: str, badge: str) -> str:
    extra_css = """
  .topbar { background: #0f172a; color: #f8fafc; border-bottom: 1px solid #1e293b; padding: 18px 24px; }
  .topbar-row { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 14px; }
  .topbar h1 { margin: 0; font-size: 1.25rem; color: #fff; }
  .topbar p { margin: 4px 0 0; font-size: 0.82rem; color: #94a3b8; }
  .meta-pill {
    background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.16);
    color: #e2e8f0; padding: 3px 9px; border-radius: 4px; font-family: var(--font-mono); font-size: 0.75rem;
  }
  .filter-bar {
    position: sticky; top: 0; z-index: 30; background: rgba(255,255,255,0.96);
    backdrop-filter: blur(6px); border: 1px solid var(--border); border-radius: var(--radius);
    padding: 10px 14px; margin: 16px 0; display: flex; flex-wrap: wrap; gap: 10px; align-items: center;
  }
  .filter-bar input, .filter-bar select {
    font: inherit; font-size: 0.82rem; border: 1px solid var(--border);
    border-radius: var(--radius-sm); padding: 5px 9px; height: 32px; background: #fff;
  }
  dialog#detailDialog {
    width: min(960px, 94vw); max-height: 90vh; padding: 0;
    border: 1px solid var(--border); border-radius: var(--radius);
    box-shadow: 0 24px 60px rgba(15, 23, 42, 0.28);
  }
  dialog#detailDialog:modal { overscroll-behavior: contain; }
  dialog#detailDialog::backdrop { background: rgba(15, 23, 42, 0.56); backdrop-filter: blur(2px); }
"""
    css = COMMON_CSS.replace("__MAX_W__", "1560px") + extra_css
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{title}</title>
  <style>{css}</style>
</head>
<body>
  <header class="topbar">
    <div class="wrap topbar-row">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      <div><span class="meta-pill">{badge}</span></div>
    </div>
  </header>

  <main class="wrap">
    <div class="filter-bar" role="region" aria-label="多维筛选栏">
      <label for="qSearch" style="font-size:0.82rem;font-weight:600;">关键词</label>
      <input id="qSearch" type="search" placeholder="按用例编号 / 特征域筛选">
      <button type="button" id="btnOpenSample">打开 3D 详情弹窗示例</button>
    </div>

    <div class="table-wrapper">
      <table>
        <thead>
          <tr><th>用例编号</th><th>特征域</th><th>几何场景与操作</th><th>预期行为</th><th>引擎验收状态</th></tr>
        </thead>
        <tbody>
          <tr>
            <td class="mono"><strong>CASE-01</strong></td>
            <td>示例特征域</td>
            <td>替换为标准输入 STEP 场景描述与拓扑选择器参数</td>
            <td>替换为明确量化预期（ΔVol / 拓扑合法性 / 护栏拒算）</td>
            <td><span class="pill p-ok">PASS</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  </main>

  <dialog id="detailDialog" closedby="any" aria-labelledby="dlgTitle">
    <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border);background:var(--surface-subtle);">
      <strong id="dlgTitle">三维交互对比详情</strong>
      <button type="button" id="btnCloseDlg">关闭</button>
    </div>
    <div style="padding:16px;">
      <p class="lead">按 references/html-report/canvas-3d-viewer.js 接入离线 Before/After 同步双 3D 视口。</p>
    </div>
  </dialog>

  <footer class="site-footer">
    <span>工业测试基准看板 · 离线零外部依赖</span>
    <span class="mono">{badge}</span>
  </footer>

  <script>
    const dlg = document.getElementById('detailDialog');
    if (!('closedBy' in HTMLDialogElement.prototype)) {{
      dlg.addEventListener('click', (e) => {{
        if (e.target !== dlg) return;
        const r = dlg.getBoundingClientRect();
        if (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right) dlg.close();
      }});
    }}
    document.getElementById('btnOpenSample').addEventListener('click', () => dlg.showModal());
    document.getElementById('btnCloseDlg').addEventListener('click', () => dlg.close());
  </script>
</body>
</html>
"""


def build_workbench(title: str, subtitle: str, badge: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="light dark">
  <title>{title}</title>
  <style>
    :root {{
      color-scheme: light dark;
      --bg-page: #f5f7fb; --bg-surface: #ffffff; --bg-subtle: #eef2f9;
      --text-primary: #101828; --text-muted: #475467; --border: #d5dde8;
      --accent: #0b57d0; --ok: #137333;
      --font-sans: "PingFang SC", "Microsoft YaHei UI", system-ui, -apple-system, sans-serif;
      --font-mono: "JetBrains Mono", "Cascadia Mono", Consolas, ui-monospace, monospace;
    }}
    @media (prefers-color-scheme: dark) {{
      :root {{
        --bg-page: #0c1118; --bg-surface: #141b25; --bg-subtle: #1b2432;
        --text-primary: #e6edf6; --text-muted: #9aa7b8; --border: #283446;
        --accent: #66a3ff; --ok: #5bb974;
      }}
    }}
    @supports (color: light-dark(white, black)) {{
      :root {{
        --bg-page: light-dark(#f5f7fb, #0c1118);
        --bg-surface: light-dark(#ffffff, #141b25);
        --bg-subtle: light-dark(#eef2f9, #1b2432);
        --text-primary: light-dark(#101828, #e6edf6);
        --text-muted: light-dark(#475467, #9aa7b8);
        --border: light-dark(#d5dde8, #283446);
        --accent: light-dark(#0b57d0, #66a3ff);
        --ok: light-dark(#137333, #5bb974);
      }}
    }}
    html[data-theme="light"] {{ color-scheme: light; }}
    html[data-theme="dark"] {{ color-scheme: dark; }}
    *, *::before, *::after {{ box-sizing: border-box; }}
    body {{
      margin: 0; font-family: var(--font-sans); font-size: 0.9375rem; line-height: 1.65;
      color: var(--text-primary); background: var(--bg-page); font-variant-numeric: tabular-nums;
    }}
    .topbar {{ position: sticky; top: 0; z-index: 30; background: var(--bg-surface); border-bottom: 1px solid var(--border); }}
    .topbar-inner {{
      max-width: 1120px; margin: 0 auto; padding: 12px 20px;
      display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
    }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 26px 20px 64px; }}
    h1 {{ margin: 0 0 8px; font-size: clamp(1.6rem, 2.8vw, 2.2rem); line-height: 1.22; }}
    .sheet {{
      background: var(--bg-surface); border: 1px solid var(--border); border-radius: 10px;
      padding: 18px 20px; margin-top: 16px;
    }}
    pre {{
      margin: 10px 0 0; padding: 12px 14px; border-radius: 8px; overflow-x: auto;
      background: var(--bg-subtle); border: 1px solid var(--border);
      font-family: var(--font-mono); font-size: 0.84rem;
    }}
    button, select {{
      font: inherit; font-size: 0.84rem; padding: 5px 10px; border-radius: 6px;
      border: 1px solid var(--border); background: var(--bg-subtle); color: var(--text-primary); cursor: pointer;
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <strong>{title}</strong>
      <label style="font-size:0.84rem;color:var(--text-muted);">主题
        <select id="themeSelect" aria-label="切换配色主题">
          <option value="auto">跟随系统</option>
          <option value="light">浅色</option>
          <option value="dark">深色</option>
        </select>
      </label>
    </div>
  </header>
  <main>
    <h1>{title}</h1>
    <p style="color:var(--text-muted);max-width:66ch;margin:0 0 18px;">{subtitle}</p>
    <section class="sheet">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;">
        <strong>步骤 1 · 离线初始化与一键复制命令</strong>
        <button type="button" id="btnCopy">复制命令</button>
      </div>
      <pre id="cmdBlock">git pull &amp;&amp; ./scripts/install-skills.sh</pre>
    </section>
  </main>
  <script>
    const sel = document.getElementById('themeSelect');
    sel.addEventListener('change', () => {{
      if (sel.value === 'auto') document.documentElement.removeAttribute('data-theme');
      else document.documentElement.setAttribute('data-theme', sel.value);
    }});
    document.getElementById('btnCopy').addEventListener('click', async () => {{
      const txt = document.getElementById('cmdBlock').textContent;
      try {{
        await navigator.clipboard.writeText(txt);
        document.getElementById('btnCopy').textContent = '已复制';
        setTimeout(() => {{ document.getElementById('btnCopy').textContent = '复制命令'; }}, 1500);
      }} catch (_) {{}}
    }});
  </script>
</body>
</html>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold an offline CAD HTML research report.")
    parser.add_argument(
        "--archetype",
        choices=["probe", "anatomy", "benchmark", "dashboard", "workbench"],
        default="anatomy",
        help="Report archetype to generate (default: anatomy)",
    )
    parser.add_argument("--title", required=True, help="Report title")
    parser.add_argument(
        "--subtitle",
        default="基于真实几何内核采集数据生成的离线交互调研报告，可直接双击 file:// 打开查阅。",
        help="Short lead summary",
    )
    parser.add_argument("--badge", default="OCCT 8.0.2 / SW 2026 / NX 2606", help="Context metadata badge")
    parser.add_argument("--output", required=True, help="Output HTML file path")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite if output file already exists")
    args = parser.parse_args()

    if os.path.exists(args.output) and not args.overwrite:
        print(f"ERROR: output already exists (pass --overwrite to replace): {args.output}", file=sys.stderr)
        return 1

    t = html.escape(args.title)
    s = html.escape(args.subtitle)
    b = html.escape(args.badge)

    if args.archetype == "probe":
        content = build_probe(t, s, b)
    elif args.archetype in ("anatomy", "benchmark"):
        content = build_hero_report(args.archetype, t, s, b)
    elif args.archetype == "dashboard":
        content = build_dashboard(t, s, b)
    else:
        content = build_workbench(t, s, b)

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(content)
    print(f"OK: scaffolded [{args.archetype}] -> {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
