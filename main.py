"""
无障碍用药管理 APP - 后端 Demo

给广外小挑团队看的最小可跑版本：用户、用药、今日提醒、标记已服。
面向盲人、低视力人群及有长期用药需求的中老年人，
接口返回里带 voice_text，方便前端直接拿去语音播报。

运行：
    pip install -r requirements.txt
    uvicorn main:app --reload
    打开 http://127.0.0.1:8000/docs 看交互文档

技术栈：Python + FastAPI + SQLite（标准库 sqlite3，无 ORM，代码短、好讲）。
数据文件：第一次运行自动生成 meds.db，并写入一条示例数据。
"""

import json
import sqlite3
from datetime import date
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

DB_PATH = Path(__file__).parent / "meds.db"

app = FastAPI(
    title="无障碍用药管理后端 Demo",
    version="0.1.0",
)

# 状态的中文说明
STATUS_TEXT = {"pending": "待服用", "taken": "已服用", "missed": "漏服"}


# ---------- 数据库 ----------

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """建表 + 写入一条示例数据（仅当库是空的时候）。"""
    conn = get_db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            age INTEGER,
            vision_level TEXT DEFAULT 'low',  -- normal / low / blind
            voice_enabled INTEGER DEFAULT 1   -- 1=需要语音播报，0=不需要
        );
        CREATE TABLE IF NOT EXISTS medications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            dosage TEXT NOT NULL,              -- 如 "一片"、"1粒"
            times TEXT NOT NULL,               -- JSON 数组，如 ["08:00", "20:00"]
            note TEXT DEFAULT "",              -- 如 "饭后服用"
            FOREIGN KEY (user_id) REFERENCES users (id)
        );
        CREATE TABLE IF NOT EXISTS doses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medication_id INTEGER NOT NULL,
            scheduled_date TEXT NOT NULL,      -- YYYY-MM-DD
            scheduled_time TEXT NOT NULL,      -- HH:MM
            status TEXT DEFAULT 'pending',     -- pending / taken / missed
            taken_at TEXT,
            FOREIGN KEY (medication_id) REFERENCES medications (id)
        );
        """
    )
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        cur = conn.execute(
            "INSERT INTO users (name, age, vision_level, voice_enabled) "
            "VALUES (?, ?, ?, ?)",
            ("张奶奶", 72, "low", 1),
        )
        user_id = cur.lastrowid
        conn.execute(
            "INSERT INTO medications (user_id, name, dosage, times, note) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, "阿司匹林", "一片", json.dumps(["08:00"]), "饭后服用"),
        )
        conn.execute(
            "INSERT INTO medications (user_id, name, dosage, times, note) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, "降压药", "一粒", json.dumps(["08:00", "20:00"]), "每天两次"),
        )
    conn.commit()
    conn.close()


@app.on_event("startup")
def on_startup():
    init_db()


# ---------- 数据模型 ----------

class UserCreate(BaseModel):
    name: str
    age: int | None = None
    vision_level: str = "low"  # normal / low / blind
    voice_enabled: bool = True


class MedicationCreate(BaseModel):
    user_id: int
    name: str
    dosage: str = Field(examples=["一片"])
    times: list[str] = Field(examples=[["08:00", "20:00"]])
    note: str = ""


# ---------- 接口 ----------

@app.get("/", summary="健康检查")
def health():
    return {"ok": True, "service": "无障碍用药管理后端 Demo"}


# ---------- 中文演示页面 ----------
# 打开 http://127.0.0.1:8000/page 就能看到中文大字版今日提醒，
# 点“标记已服用”会调后端接口，点“语音播报”会用浏览器读出提醒。

PAGE_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>用药提醒</title>
<style>
  :root {
    --bg: #f2f2f7;
    --card: #ffffff;
    --text: #1d1d1f;
    --text-2: #6e6e73;
    --text-3: #aeaeb2;
    --blue: #007aff;
    --blue-soft: #eaf2ff;
    --green: #34c759;
    --green-soft: #e9f9ee;
    --orange: #ff9500;
    --orange-soft: #fff4e5;
    --line: rgba(0, 0, 0, 0.08);
    --shadow: 0 1px 2px rgba(0, 0, 0, 0.05), 0 10px 28px rgba(0, 0, 0, 0.07);
  }
  @media (prefers-color-scheme: dark) {
    :root {
      --bg: #000000;
      --card: #1c1c1e;
      --text: #f5f5f7;
      --text-2: #a1a1a6;
      --text-3: #6e6e73;
      --blue-soft: rgba(0, 122, 255, 0.18);
      --green-soft: rgba(52, 199, 89, 0.16);
      --orange-soft: rgba(255, 149, 0, 0.16);
      --line: rgba(255, 255, 255, 0.12);
      --shadow: 0 1px 2px rgba(0, 0, 0, 0.3), 0 10px 28px rgba(0, 0, 0, 0.4);
    }
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display",
      "SF Pro Text", "PingFang SC", "Helvetica Neue", sans-serif;
    background: var(--bg);
    color: var(--text);
    -webkit-font-smoothing: antialiased;
    -webkit-tap-highlight-color: transparent;
  }
  .wrap { max-width: 480px; margin: 0 auto; padding: 20px 18px 48px; }
  @keyframes rise { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: translateY(0); } }
  .rise { animation: rise 0.55s cubic-bezier(0.22, 1, 0.36, 1) both; }
  .rise:nth-child(2) { animation-delay: 0.06s; }
  .rise:nth-child(3) { animation-delay: 0.12s; }
  .rise:nth-child(4) { animation-delay: 0.18s; }
  .rise:nth-child(5) { animation-delay: 0.24s; }

  /* 顶部深色渐变卡片 */
  .hero {
    border-radius: 28px; padding: 24px 22px;
    background: linear-gradient(135deg, #1d1d1f 0%, #2d2a55 55%, #3b2d6e 100%);
    color: #fff; box-shadow: 0 12px 32px rgba(29, 29, 31, 0.28);
    display: flex; justify-content: space-between; align-items: center; gap: 16px;
  }
  .hero .eyebrow { font-size: 12px; font-weight: 600; letter-spacing: 0.08em; color: rgba(255,255,255,0.6); text-transform: uppercase; }
  .hero h1 { margin-top: 6px; font-size: 30px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.2; }
  .hero .date { margin-top: 6px; font-size: 14px; color: rgba(255,255,255,0.65); }
  .ring-wrap { position: relative; width: 92px; height: 92px; flex-shrink: 0; }
  .ring-wrap svg { transform: rotate(-90deg); }
  .ring-bg { stroke: rgba(255,255,255,0.18); }
  .ring-fg { stroke: url(#ringGrad); stroke-linecap: round; transition: stroke-dashoffset 0.6s ease; }
  .ring-text { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .ring-text b { font-size: 22px; font-weight: 700; letter-spacing: -0.01em; }
  .ring-text span { font-size: 11px; color: rgba(255,255,255,0.6); }

  /* 数据小卡 */
  .stats { display: flex; gap: 10px; margin-top: 14px; }
  .stat {
    flex: 1; background: var(--card); border-radius: 18px; padding: 14px 6px;
    text-align: center; box-shadow: var(--shadow);
  }
  .stat b { display: block; font-size: 24px; font-weight: 700; letter-spacing: -0.01em; font-variant-numeric: tabular-nums; }
  .stat span { font-size: 12px; color: var(--text-2); }
  .stat .n-pending { color: var(--orange); }
  .stat .n-done { color: var(--green); }

  .speak-all {
    width: 100%; margin-top: 14px; padding: 14px; border-radius: 999px; border: none;
    background: var(--card); color: var(--blue); font-family: inherit;
    font-size: 16px; font-weight: 600; box-shadow: var(--shadow); cursor: pointer;
    display: flex; align-items: center; justify-content: center; gap: 8px;
    transition: transform 0.05s ease, opacity 0.15s ease;
  }
  .speak-all:active { transform: scale(0.98); opacity: 0.8; }
  .speak-all svg { width: 18px; height: 18px; }

  .section { margin: 24px 4px 0; font-size: 13px; font-weight: 600; letter-spacing: 0.05em; color: var(--text-2); text-transform: uppercase; }

  /* 下一项：渐变高亮卡片 */
  .next-card {
    margin-top: 12px; border-radius: 24px; padding: 22px;
    background: linear-gradient(135deg, #007aff 0%, #5e5ce6 60%, #af52de 100%);
    color: #fff; box-shadow: 0 14px 32px rgba(0, 122, 255, 0.35);
  }
  .next-card .badge {
    display: inline-block; font-size: 12px; font-weight: 700; letter-spacing: 0.06em;
    background: rgba(255,255,255,0.22); padding: 5px 11px; border-radius: 999px;
  }
  .next-card .time { margin-top: 12px; font-size: 44px; font-weight: 700; letter-spacing: -0.02em; font-variant-numeric: tabular-nums; line-height: 1; }
  .next-card .med { margin-top: 8px; font-size: 21px; font-weight: 600; }
  .next-card .note { margin-top: 2px; font-size: 15px; color: rgba(255,255,255,0.75); }
  .next-card .actions { display: flex; gap: 10px; margin-top: 18px; }
  .next-card button {
    font-family: inherit; font-size: 16px; font-weight: 700; border: none;
    border-radius: 999px; padding: 12px 20px; cursor: pointer;
    transition: transform 0.05s ease, opacity 0.15s ease;
  }
  .next-card button:active { transform: scale(0.97); opacity: 0.85; }
  .next-card .primary { flex: 1; background: #fff; color: #007aff; }
  .next-card .ghost {
    background: rgba(255,255,255,0.18); color: #fff;
    display: inline-flex; align-items: center; gap: 6px;
  }
  .next-card .ghost svg { width: 16px; height: 16px; }

  /* 全部完成 */
  .all-done {
    margin-top: 12px; border-radius: 24px; padding: 26px 22px; text-align: center;
    background: linear-gradient(135deg, #30d158, #0a9d58);
    color: #fff; box-shadow: 0 14px 32px rgba(52, 199, 89, 0.35);
  }
  .all-done .big { font-size: 22px; font-weight: 700; }
  .all-done p { margin-top: 4px; font-size: 15px; color: rgba(255,255,255,0.85); }

  /* 普通提醒卡片 */
  .card {
    margin-top: 12px; background: var(--card); border-radius: 22px;
    padding: 20px; box-shadow: var(--shadow);
    transition: opacity 0.3s ease;
  }
  .card.done { opacity: 0.62; }
  .card .top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
  .time { font-size: 27px; font-weight: 700; letter-spacing: -0.01em; font-variant-numeric: tabular-nums; }
  .pill { flex-shrink: 0; font-size: 13px; font-weight: 600; padding: 5px 11px; border-radius: 999px; }
  .pill.pending { color: var(--orange); background: var(--orange-soft); }
  .pill.taken { color: var(--green); background: var(--green-soft); }
  .med { margin-top: 4px; font-size: 19px; font-weight: 600; display: flex; align-items: center; gap: 8px; }
  .med svg { width: 18px; height: 18px; color: var(--text-3); flex-shrink: 0; }
  .note { margin-top: 2px; font-size: 15px; color: var(--text-2); }
  .voice-line {
    margin-top: 12px; padding-top: 12px; border-top: 1px solid var(--line);
    font-size: 14px; color: var(--text-3); line-height: 1.5;
  }
  .actions { display: flex; gap: 10px; margin-top: 16px; }
  .actions button {
    font-family: inherit; font-size: 16px; font-weight: 600;
    border: none; border-radius: 999px; padding: 12px 18px;
    cursor: pointer; transition: opacity 0.15s ease, transform 0.05s ease;
  }
  .actions button:active { transform: scale(0.97); opacity: 0.8; }
  .actions .primary { flex: 1; background: var(--blue); color: #fff; }
  .actions .secondary {
    background: var(--blue-soft); color: var(--blue);
    display: inline-flex; align-items: center; gap: 6px;
  }
  .actions .secondary svg { width: 16px; height: 16px; }
  .foot { margin-top: 28px; text-align: center; font-size: 13px; color: var(--text-3); line-height: 1.6; }
  .reset {
    display: block; margin: 18px auto 0; padding: 8px 16px;
    background: transparent; border: 1px solid var(--line); border-radius: 999px;
    color: var(--text-3); font-family: inherit; font-size: 13px; cursor: pointer;
  }
  .reset:active { opacity: 0.6; }
  .loading { margin-top: 40px; text-align: center; color: var(--text-3); font-size: 15px; }
  .speaker-svg { width: 16px; height: 16px; }
  .capsule-svg { width: 18px; height: 18px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="hero rise">
    <div>
      <div class="eyebrow">无障碍用药管理</div>
      <h1 id="greet">你好</h1>
      <p class="date" id="date"></p>
    </div>
    <div class="ring-wrap">
      <svg width="92" height="92" viewBox="0 0 92 92">
        <defs>
          <linearGradient id="ringGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#30d158"/>
            <stop offset="100%" stop-color="#64d2ff"/>
          </linearGradient>
        </defs>
        <circle class="ring-bg" cx="46" cy="46" r="38" fill="none" stroke-width="8"/>
        <circle class="ring-fg" id="ring" cx="46" cy="46" r="38" fill="none" stroke-width="8"
          stroke-dasharray="238.76" stroke-dashoffset="238.76"/>
      </svg>
      <div class="ring-text"><b id="pct">0%</b><span>已完成</span></div>
    </div>
  </div>
  <div class="stats rise">
    <div class="stat"><b class="n-pending" id="statPending">–</b><span>待服用</span></div>
    <div class="stat"><b class="n-done" id="statDone">–</b><span>已服用</span></div>
    <div class="stat"><b id="statTotal">–</b><span>今日共计</span></div>
  </div>
  <button class="speak-all rise" id="speakAll">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>
    播报全部待服提醒
  </button>
  <div id="next"></div>
  <div class="section rise">今日全部提醒</div>
  <div id="list"><div class="loading">正在加载……</div></div>
  <button class="reset" id="resetBtn">重置今日状态</button>
  <p class="foot">演示数据 · 张奶奶<br>大字 · 高对比 · 支持语音播报</p>
</div>
<script>
const SPK = '<svg class="speaker-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>';
const CAP = '<svg class="capsule-svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2.5" y="8.5" width="19" height="7" rx="3.5"/><path d="M12 8.5v7"/></svg>';
function speak(text) {
  const u = new SpeechSynthesisUtterance(text);
  u.lang = 'zh-CN';
  speechSynthesis.speak(u);
}
async function load() {
  const r = await fetch('/users/1/reminders');
  const data = await r.json();
  const d = new Date(data.date + 'T00:00:00');
  const week = ['周日','周一','周二','周三','周四','周五','周六'][d.getDay()];
  const h = new Date().getHours();
  const greet = h < 6 ? '夜深了' : h < 9 ? '早上好' : h < 12 ? '上午好' : h < 14 ? '中午好' : h < 18 ? '下午好' : h < 22 ? '晚上好' : '夜深了';
  document.getElementById('greet').textContent = greet + '，张奶奶';
  document.getElementById('date').textContent =
    data.date.replace(/-/g, ' / ') + ' · ' + week;
  const done = data.reminders.filter(it => it.status === 'taken').length;
  const total = data.reminders.length;
  const pending = total - done;
  const pct = total ? Math.round(done / total * 100) : 0;
  document.getElementById('pct').textContent = pct + '%';
  document.getElementById('ring').style.strokeDashoffset = (238.76 * (1 - pct / 100)).toFixed(1);
  document.getElementById('statPending').textContent = pending;
  document.getElementById('statDone').textContent = done;
  document.getElementById('statTotal').textContent = total;
  document.getElementById('speakAll').onclick = () => {
    speechSynthesis.cancel();
    data.reminders.filter(it => it.status !== 'taken')
      .forEach(it => speak(it.voice_text));
  };
  document.getElementById('resetBtn').onclick = async () => {
    if (!confirm('确定要把今日的服药状态全部重置为待服用吗？')) return;
    await fetch('/reset', {method: 'POST'});
    load();
  };
  // 下一项高亮
  const next = data.reminders.find(it => it.status !== 'taken');
  const nextBox = document.getElementById('next');
  nextBox.innerHTML = '';
  if (next) {
    const div = document.createElement('div');
    div.className = 'next-card rise';
    div.innerHTML =
      '<span class="badge">下一项 · ' + next.scheduled_time + ' 前</span>' +
      '<div class="time">' + next.scheduled_time + '</div>' +
      '<div class="med">' + next.medication + ' · ' + next.dosage + '</div>' +
      '<div class="note">' + (next.note || '') + '</div>';
    const actions = document.createElement('div');
    actions.className = 'actions';
    const btn = document.createElement('button');
    btn.className = 'primary';
    btn.textContent = '标记已服用';
    btn.onclick = async () => {
      await fetch('/reminders/' + next.dose_id + '/taken', {method: 'POST'});
      load();
    };
    const spk = document.createElement('button');
    spk.className = 'ghost';
    spk.innerHTML = SPK + '播报';
    spk.onclick = () => speak(next.voice_text);
    actions.appendChild(btn);
    actions.appendChild(spk);
    div.appendChild(actions);
    nextBox.appendChild(div);
  } else if (total > 0) {
    const div = document.createElement('div');
    div.className = 'all-done rise';
    div.innerHTML = '<div class="big">今日用药全部完成</div><p>做得很好，明天继续保持</p>';
    nextBox.appendChild(div);
  }
  // 全部提醒列表
  const list = document.getElementById('list');
  list.innerHTML = '';
  data.reminders.forEach((it, i) => {
    const div = document.createElement('div');
    div.className = 'card rise' + (it.status === 'taken' ? ' done' : '');
    div.style.animationDelay = (0.05 * i) + 's';
    const pill = it.status === 'taken'
      ? '<span class="pill taken">已服用</span>'
      : '<span class="pill pending">待服用</span>';
    div.innerHTML =
      '<div class="top"><div class="time">' + it.scheduled_time + '</div>' + pill + '</div>' +
      '<div class="med">' + CAP + it.medication + ' · ' + it.dosage + '</div>' +
      '<div class="note">' + (it.note || '') + '</div>' +
      '<div class="voice-line">语音播报：“' + it.voice_text + '”</div>';
    const actions = document.createElement('div');
    actions.className = 'actions';
    const speakBtn = document.createElement('button');
    speakBtn.className = 'secondary';
    speakBtn.innerHTML = SPK + '语音播报';
    speakBtn.onclick = () => speak(it.voice_text);
    actions.appendChild(speakBtn);
    if (it.status !== 'taken') {
      const btn = document.createElement('button');
      btn.className = 'primary';
      btn.textContent = '标记已服用';
      btn.onclick = async () => {
        await fetch('/reminders/' + it.dose_id + '/taken', {method: 'POST'});
        load();
      };
      actions.appendChild(btn);
    }
    div.appendChild(actions);
    list.appendChild(div);
  });
}
load();
</script>
</body>
</html>
"""


@app.get("/page", response_class=HTMLResponse, summary="中文演示页面")
def demo_page():
    return PAGE_HTML


@app.post("/users", status_code=201, summary="新建用户")
def create_user(body: UserCreate):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO users (name, age, vision_level, voice_enabled) "
        "VALUES (?, ?, ?, ?)",
        (body.name, body.age, body.vision_level, 1 if body.voice_enabled else 0),
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()
    return {"id": user_id, **body.model_dump()}


@app.get("/users", summary="用户列表")
def list_users():
    conn = get_db()
    rows = conn.execute("SELECT * FROM users").fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/medications", status_code=201, summary="添加用药")
def create_medication(body: MedicationCreate):
    conn = get_db()
    user = conn.execute(
        "SELECT id FROM users WHERE id = ?", (body.user_id,)
    ).fetchone()
    if user is None:
        conn.close()
        raise HTTPException(status_code=404, detail="用户不存在")
    cur = conn.execute(
        "INSERT INTO medications (user_id, name, dosage, times, note) "
        "VALUES (?, ?, ?, ?, ?)",
        (body.user_id, body.name, body.dosage, json.dumps(body.times), body.note),
    )
    conn.commit()
    med_id = cur.lastrowid
    conn.close()
    return {"id": med_id, **body.model_dump()}


@app.get("/users/{user_id}/medications", summary="查看某用户的用药")
def list_medications(user_id: int):
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM medications WHERE user_id = ?", (user_id,)
    ).fetchall()
    conn.close()
    return [
        {**dict(r), "times": json.loads(r["times"])} for r in rows
    ]


@app.get("/users/{user_id}/reminders", summary="今日提醒")
def today_reminders(user_id: int, day: str | None = None):
    """今日提醒：按用药时间生成当天的服药项，并生成语音播报文案。

    day 不传默认今天，格式 YYYY-MM-DD。每次调用会补齐当天未生成的提醒，
    已标记 taken 的不会重复生成。
    """
    target = day or date.today().isoformat()
    conn = get_db()
    meds = conn.execute(
        "SELECT * FROM medications WHERE user_id = ?", (user_id,)
    ).fetchall()
    result = []
    for med in meds:
        for t in json.loads(med["times"]):
            row = conn.execute(
                "SELECT * FROM doses WHERE medication_id = ? "
                "AND scheduled_date = ? AND scheduled_time = ?",
                (med["id"], target, t),
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    "INSERT INTO doses (medication_id, scheduled_date, "
                    "scheduled_time) VALUES (?, ?, ?)",
                    (med["id"], target, t),
                )
                dose_id = cur.lastrowid
                status = "pending"
            else:
                dose_id = row["id"]
                status = row["status"]
            voice = f"该吃{med['name']}了，{med['dosage']}"
            if med["note"]:
                voice += f"，{med['note']}"
            result.append(
                {
                    "dose_id": dose_id,
                    "medication": med["name"],
                    "dosage": med["dosage"],
                    "scheduled_time": t,
                    "note": med["note"],
                    "status": status,
                    "status_text": STATUS_TEXT.get(status, status),  # 中文状态
                    "voice_text": voice,  # 前端直接播报这句
                }
            )
    conn.commit()
    conn.close()
    result.sort(key=lambda x: x["scheduled_time"])
    return {"user_id": user_id, "date": target, "reminders": result}


@app.post("/reminders/{dose_id}/taken", summary="标记已服用")
def mark_taken(dose_id: int):
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM doses WHERE id = ?", (dose_id,)
    ).fetchone()
    if row is None:
        conn.close()
        raise HTTPException(status_code=404, detail="这条提醒不存在")
    conn.execute(
        "UPDATE doses SET status = 'taken', taken_at = datetime('now', '+8 hours') "
        "WHERE id = ?",
        (dose_id,),
    )
    conn.commit()
    conn.close()
    return {"dose_id": dose_id, "status": "taken"}


@app.post("/reset", summary="重置今日状态")
def reset_today():
    """演示用：清空当天的服药记录，下次查提醒时会重新生成，全部回到待服用。"""
    conn = get_db()
    cur = conn.execute("DELETE FROM doses")
    conn.commit()
    conn.close()
    return {"deleted": cur.rowcount, "status": "reset"}
