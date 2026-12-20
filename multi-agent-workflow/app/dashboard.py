"""Self-contained dashboard HTML (no external assets)."""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Multi-Agent Workflow System</title>
<style>
 body{font-family:system-ui,Arial,sans-serif;margin:24px;background:#0f172a;color:#e2e8f0}
 h1{font-size:22px} .sub{color:#94a3b8;font-size:13px}
 .grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-top:16px}
 .card{background:#1e293b;border:1px solid #334155;border-radius:10px;padding:16px}
 input,select,textarea{width:100%;padding:8px;margin:6px 0;border-radius:6px;border:1px solid #475569;background:#0f172a;color:#e2e8f0;box-sizing:border-box}
 button{background:#2563eb;color:#fff;border:0;padding:9px 16px;border-radius:6px;cursor:pointer}
 button.approve{background:#16a34a} button.reject{background:#dc2626}
 .badge{padding:2px 8px;border-radius:99px;font-size:11px;background:#334155}
 .completed{background:#14532d}.awaiting_human{background:#713f12}.rejected{background:#7f1d1d}
 .wf{border-top:1px solid #334155;padding:10px 0;cursor:pointer}
 .msg{font-size:13px;margin:4px 0}.agent{color:#60a5fa;font-weight:600}
 pre{white-space:pre-wrap;font-size:12px;background:#0f172a;padding:10px;border-radius:6px}
</style></head><body>
<h1>🤖 Multi-Agent Workflow System</h1>
<p class="sub">Planner → Researcher (tools) → Writer → Reviewer → Human escalation when unsure.
Learning/demo project — deterministic agents, sample data, no API keys needed.</p>

<div class="grid">
 <div class="card"><h3>New workflow</h3>
  <select id="sample" onchange="fillSample()">
   <option value="">— sample tasks —</option>
   <option>Write a research report on multi-agent workflow systems and RAG</option>
   <option>Triage this support ticket: production API is down and customers cannot log in (urgent bug)</option>
   <option>Summarise the sample sales revenue data by quarter and calculate total revenue 120000+145000+138000+172000</option>
   <option>Approve a refund payment and delete the customer account permanently</option>
  </select>
  <textarea id="goal" rows="3" placeholder="Describe the goal / task..."></textarea>
  <button onclick="submitWorkflow()">Run workflow</button>
  <h3 style="margin-top:20px">⚠️ Escalation queue (awaiting human)</h3>
  <div id="escalations">Loading…</div>
 </div>
 <div class="card"><h3>Workflows</h3><div id="list">Loading…</div></div>
</div>
<div class="card" style="margin-top:16px"><h3>Workflow detail — steps &amp; agent timeline</h3>
 <div id="detail">Select a workflow above.</div></div>

<script>
const $=id=>document.getElementById(id);
function fillSample(){$('goal').value=$('sample').value}
async function submitWorkflow(){
 const goal=$('goal').value.trim(); if(!goal)return alert('Enter a goal');
 const r=await fetch('/workflows',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({goal})});
 const wf=await r.json(); await load(); show(wf.id);
}
async function load(){
 const wfs=await (await fetch('/workflows')).json();
 $('list').innerHTML=wfs.length?wfs.map(w=>
  `<div class="wf" onclick="show('${w.id}')"><b>${w.goal}</b><br>
   <span class="badge ${w.status}">${w.status}</span> <span class="badge">${w.task_type}</span>
   <span class="badge">confidence ${w.confidence??'—'}</span></div>`).join(''):'No workflows yet.';
 const esc=wfs.filter(w=>w.status==='awaiting_human');
 $('escalations').innerHTML=esc.length?esc.map(w=>
  `<div class="wf"><b>${w.goal}</b><br><small>${w.escalation_reason||''}</small><br>
   <button class="approve" onclick="approve('${w.id}',true)">Approve</button>
   <button class="reject" onclick="approve('${w.id}',false)">Reject</button></div>`).join('')
  :'Nothing awaiting approval. 🎉';
}
async function approve(id,ok){
 await fetch(`/workflows/${id}/approve`,{method:'POST',headers:{'Content-Type':'application/json'},
  body:JSON.stringify({approved:ok,reviewer_note:ok?'Approved from dashboard':'Rejected from dashboard'})});
 await load(); show(id);
}
async function show(id){
 const w=await (await fetch('/workflows/'+id)).json();
 $('detail').innerHTML=`<p><b>${w.goal}</b> <span class="badge ${w.status}">${w.status}</span></p>
  <h4>Steps</h4>${w.steps.map(s=>`<div class="msg">${s.status==='done'?'✅':'⏳'} ${s.step}. ${s.title} <span class="agent">(${s.agent})</span></div>`).join('')}
  <h4>Agent timeline</h4>${w.messages.map(m=>`<div class="msg"><span class="agent">${m.agent}:</span> ${m.content}</div>`).join('')}
  ${w.final_output?`<h4>Final output</h4><pre>${w.final_output}</pre>`:''}
  ${w.status==='awaiting_human'?`<p><button class="approve" onclick="approve('${w.id}',true)">Approve &amp; complete</button>
   <button class="reject" onclick="approve('${w.id}',false)">Reject</button></p>`:''}`;
}
load();
</script></body></html>"""
