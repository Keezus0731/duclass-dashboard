# data.json → 暗号化したダッシュボード（public/index.html）
# IDとパスワードから鍵を作り、本文をAES-GCMで暗号化する。正しいID・パスワードでしか開けない。
import json, os, html, base64, secrets, datetime as dt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, "data.json")))
CRED = ({"id": os.environ["DASH_ID"], "pw": os.environ["DASH_PW"]} if os.environ.get("DASH_PW")
        else json.load(open(os.path.join(HERE, ".login.json"))))   # ※ローカルは .login.json（gitに入れない）
V = json.load(open(os.path.join(HERE, "visits.json")))
VM = V["months"]
GA4_PAUSED = ("202605", "202610")   # GA4の予約完了が記録されていなかった月（FUWEL切替で修正）
def ga4_ok(m): return not (GA4_PAUSED[0] <= m <= GA4_PAUSED[1])
COMMENTS = json.load(open(os.path.join(HERE, "comments.json"))) if os.path.exists(os.path.join(HERE, "comments.json")) else {}
ITER = 250000

e = html.escape
def n(v, d=0):
    if v is None: return "—"
    return f"{v:,.{d}f}"
def yen(v): return "—" if v is None else f"¥{v:,.0f}"
def pct(a, b):
    if a is None or b in (None, 0): return "—"
    return f"{a / b * 100:,.0f}%"
def ratio(a, b, d=0):
    if a is None or not b: return "—"
    return f"{a / b:,.{d}f}"
def mlabel(m): return f"{int(m[4:])}月" if m[4:] != "01" else f"{m[:4]}年1月"
def dlabel(s): d = dt.date.fromisoformat(s); return f"{d.year}/{d.month}/{d.day}"
def comment(key):
    items = COMMENTS.get(key) or []
    if not items: return ""
    return '<div class="comment"><div class="clabel">コメント</div><ul>' + "".join(f"<li>{e(x)}</li>" for x in items) + "</ul></div>"

P = D["period"]; S = D["summary"]; T = D["trend"]
cur_lbl = f"{dlabel(P['cur'][0])}〜{dlabel(P['cur'][1])}"; py_lbl = f"{dlabel(P['py'][0])}〜{dlabel(P['py'][1])}"
cur_m = T[-1]
main_cur = S["cur"]["cv"]["フェア予約完了"] + S["cur"]["cv"]["見学予約完了"]
main_py = S["py"]["cv"]["フェア予約完了"] + S["py"]["cv"]["見学予約完了"]

def ads_cv_split(cv):
    done = sum(v for k, v in cv.items() if "完了" in k)
    form = sum(v for k, v in cv.items() if "フォーム" in k)
    view = sum(v for k, v in cv.items() if k == "フェア詳細")
    return done, form, view

# ---------- 数値サマリー ----------
g_cur, m_cur = cur_m.get("gads") or {}, cur_m.get("meta") or {}
cm = cur_m["month"]; pm = f"{int(cm[:4]) - 1}{cm[4:]}"
vc, vp = VM.get(cm, {}), VM.get(pm, {})
ga4_cv_cur = (n(main_cur), n(main_py), "—") if ga4_ok(cm) else ("計測調整中", n(main_py), "—")
rows = [
    ("サイト訪問ユーザー", n(S["cur"]["users"]), n(S["py"]["users"]), pct(S["cur"]["users"], S["py"]["users"])),
    ("セッション", n(S["cur"]["sessions"]), n(S["py"]["sessions"]), pct(S["cur"]["sessions"], S["py"]["sessions"])),
    ("HP経由来館（LINE含）※", n(vc.get("hp")), f"{n(vp.get('hp'))}（月間）", "—"),
    ("総来館数 ※", n(vc.get("total")), f"{n(vp.get('total'))}（月間）", "—"),
    ("Web予約（GA4・フェア＋見学）", *ga4_cv_cur),
    ("Google広告 費用", yen(g_cur.get("cost")), "—", "—"),
    ("Meta広告 費用", yen(m_cur.get("cost")), "—", "—"),
]
summary = "".join(f"<tr><th>{a}</th><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in rows)

# ---------- 月別の推移 ----------
trend_rows = ""
for t in T:
    g, m = t.get("gads") or {}, t.get("meta") or {}
    v = VM.get(t["month"], {}); vpy = VM.get(f"{int(t['month'][:4]) - 1}{t['month'][4:]}", {})
    web = n(t["cv_fair"] + t["cv_visit"]) if ga4_ok(t["month"]) else "<span class='muted'>計測調整中</span>"
    trend_rows += (f"<tr><th>{mlabel(t['month'])}</th><td>{n(t['users'])}</td><td class='sub'>{n(t['users_py'])}</td>"
                   f"<td>{n(v.get('hp'))}</td><td class='sub'>{n(vpy.get('hp'))}</td><td class='sub'>{n(v.get('hp_target'))}</td>"
                   f"<td>{n(v.get('total'))}</td><td>{web}</td>"
                   f"<td>{yen(g.get('cost')) if g.get('cost') else '—'}</td><td>{yen(m.get('cost')) if m else '—'}</td>"
                   f"<td>{n(t['gsc_clicks'])}</td></tr>")

# グラフ（ユーザー数の棒＋前年の線）
W, H, PAD = 1100, 260, 44
mx = max([t["users"] for t in T] + [t["users_py"] or 0 for t in T]) or 1
bw = (W - PAD * 2) / len(T)
bars = line = labels = ""
pts = []
for i, t in enumerate(T):
    x = PAD + i * bw; h = (t["users"] / mx) * (H - 60)
    bars += f'<rect x="{x + bw * .18:.1f}" y="{H - 30 - h:.1f}" width="{bw * .64:.1f}" height="{h:.1f}" rx="3" class="bar"/>'
    labels += f'<text x="{x + bw / 2:.1f}" y="{H - 10}" class="ax">{mlabel(t["month"])}</text>'
    if t["users_py"] is not None:
        pts.append(f'{x + bw / 2:.1f},{H - 30 - (t["users_py"] / mx) * (H - 60):.1f}')
if pts: line = f'<polyline points="{" ".join(pts)}" class="pyline"/>' + "".join(f'<circle cx="{p.split(",")[0]}" cy="{p.split(",")[1]}" r="3.5" class="pydot"/>' for p in pts)
chart = (f'<svg viewBox="0 0 {W} {H}" class="chart" role="img" aria-label="月別ユーザー数">{bars}{line}{labels}</svg>'
         '<div class="legend"><span class="lg bar"></span>今年のユーザー数<span class="lg line"></span>前年同月</div>')

# ---------- 流入元 ----------
sc, sp = D["sources"]["cur"], D["sources"]["py"]
src_rows = "".join(f"<tr><th>{e(k)}</th><td>{n(v)}</td><td class='sub'>{n(sp.get(k))}</td><td>{pct(v, sp.get(k))}</td></tr>"
                   for k, v in sorted(sc.items(), key=lambda x: -x[1])[:15])

# ---------- Google広告 ----------
gads_rows = ""
for t in T:
    g = t.get("gads") or {}
    if not g.get("cost"): continue
    done, form, view = ads_cv_split(t["gads_cv"])
    gads_rows += (f"<tr><th>{mlabel(t['month'])}</th><td>{yen(g['cost'])}</td><td>{n(g['impressions'])}</td><td>{n(g['clicks'])}</td>"
                  f"<td>{yen(g['cost'] / g['clicks']) if g['clicks'] else '—'}</td><td>{n(done, 1 if done % 1 else 0)}</td>"
                  f"<td>{n(form, 0)}</td><td>{n(view, 0)}</td></tr>")
gcamp = "".join(f"<tr><th>{e(c['name'])}</th><td>{yen(c['cost'])}</td><td>{n(c['impressions'])}</td><td>{n(c['clicks'])}</td>"
                f"<td>{yen(c['cost'] / c['clicks']) if c['clicks'] else '—'}</td></tr>" for c in D["gads_campaigns"])

# ---------- Meta広告 ----------
meta_rows = ""
for t in T:
    m = t.get("meta")
    if not m: continue
    meta_rows += (f"<tr><th>{mlabel(t['month'])}</th><td>{yen(m['cost'])}</td><td>{n(m['impressions'])}</td><td>{n(m['clicks'])}</td>"
                  f"<td>{yen(m['cost'] / m['clicks']) if m['clicks'] else '—'}</td><td>{n(m['lead'])}</td></tr>")
mcamp = "".join(f"<tr><th>{e(c['name'])}</th><td>{yen(c['cost'])}</td><td>{n(c['impressions'])}</td><td>{n(c['clicks'])}</td>"
                f"<td>{n(c['lead'])}</td></tr>" for c in D["meta_campaigns"])

# ---------- 検索キーワード ----------
qc, qp = D["gsc_queries"]["cur"], D["gsc_queries"]["py"]
q_rows = "".join(f"<tr><th>{e(k)}</th><td>{n(v['clicks'])}</td><td>{n(v['impressions'])}</td>"
                 f"<td>{v['clicks'] / v['impressions'] * 100:.1f}%</td><td>{v['position']}</td></tr>"
                 for k, v in sorted(qc.items(), key=lambda x: (-x[1]["clicks"], -x[1]["impressions"]))[:20])

body = f"""
<header class="top">
  <div><div class="client">デュクラス大阪様</div><h1>Web集客レポート</h1></div>
  <div class="meta">対象期間　{cur_lbl}（{P['days']}日間）<br>比較　前年同期 {py_lbl}<br>更新　{D['generated']}<br>株式会社アンドディファレンス</div>
</header>
<nav class="tabs">
  <a href="#summary">数値サマリー</a><a href="#trend">月別の推移</a><a href="#source">流入元</a>
  <a href="#gads">Google広告</a><a href="#meta">Meta広告</a><a href="#search">検索キーワード</a>
</nav>

<section id="summary"><h2>数値サマリー</h2>
<table class="t"><thead><tr><th></th><th>今年 {cur_lbl}</th><th>前年 {py_lbl}</th><th>前年比</th></tr></thead><tbody>{summary}</tbody></table>
<p class="note">※来館数は貴社「55期数値共有」の数字です（{V['meta']['file_modified']}時点）。今月分は途中の数字のため、前年は月間の数字を並べています。Web予約はGA4で計測した人数で、2026年5月〜10月は予約完了の計測が止まっていたため表示していません（FUWEL切替後から再開）。広告費は今年2月からの配信のため前年の数字はありません。</p>
{comment('summary')}</section>

<section id="trend"><h2>月別の推移</h2>{chart}
<table class="t"><thead><tr><th></th><th>ユーザー</th><th>前年</th><th>HP経由来館</th><th>前年</th><th>目標</th><th>総来館</th><th>Web予約(GA4)</th><th>Google広告費</th><th>Meta広告費</th><th>検索クリック</th></tr></thead><tbody>{trend_rows}</tbody></table>
<p class="note">{mlabel(cur_m['month'])}は{dlabel(P['cur'][1])}までの数字です。検索クリックは新サイトのサーチコンソール計測が始まった2026/10/5以降のみです。来館は貴社「55期数値共有」、Web予約はGA4のフェア予約＋見学予約の人数です。</p>
{comment('trend')}</section>

<section id="source"><h2>流入元（ユーザーの最初の参照元/メディア）</h2>
<table class="t"><thead><tr><th>参照元 / メディア</th><th>今年 {cur_lbl}</th><th>前年 {py_lbl}</th><th>前年比</th></tr></thead><tbody>{src_rows}</tbody></table>
{comment('source')}</section>

<section id="gads"><h2>Google広告</h2>
<table class="t"><thead><tr><th></th><th>費用</th><th>表示</th><th>クリック</th><th>クリック単価</th><th>完了CV</th><th>フォーム到達</th><th>フェア詳細閲覧</th></tr></thead><tbody>{gads_rows}</tbody></table>
<h3>{mlabel(cur_m['month'])}のキャンペーン別</h3>
<table class="t"><thead><tr><th>キャンペーン</th><th>費用</th><th>表示</th><th>クリック</th><th>クリック単価</th></tr></thead><tbody>{gcamp}</tbody></table>
<p class="note">完了CVは予約・資料請求・お問い合わせの完了ページ、フォーム到達は各フォームの表示、フェア詳細閲覧はフェアページの表示です（Google広告の管理画面の数字）。</p>
{comment('gads')}</section>

<section id="meta"><h2>Meta広告（Instagram・Facebook）</h2>
<table class="t"><thead><tr><th></th><th>費用</th><th>表示</th><th>リンククリック</th><th>クリック単価</th><th>予約（Lead）</th></tr></thead><tbody>{meta_rows}</tbody></table>
<h3>{mlabel(cur_m['month'])}のキャンペーン別</h3>
<table class="t"><thead><tr><th>キャンペーン</th><th>費用</th><th>表示</th><th>リンククリック</th><th>予約（Lead）</th></tr></thead><tbody>{mcamp}</tbody></table>
<p class="note">予約（Lead）は広告をクリックしてから7日以内の申込のみを数えています。広告を見ただけの人は含みません。</p>
{comment('meta')}</section>

<section id="search"><h2>検索キーワード（Google検索）</h2>
<table class="t"><thead><tr><th>検索された言葉</th><th>クリック</th><th>表示</th><th>クリック率</th><th>平均順位</th></tr></thead><tbody>{q_rows}</tbody></table>
<p class="note">新サイト（space.fivestar-wedding.com/duclass-osaka/）のサーチコンソール計測は2026/10/5から始まっています。前年との比較はできません。</p>
{comment('search')}</section>
<footer>データ：Google Analytics 4／Google Search Console／Google広告／Meta広告（毎朝自動で更新）</footer>
"""

# ---------- 暗号化 ----------
salt = secrets.token_bytes(16); iv = secrets.token_bytes(12)
kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER)
key = kdf.derive(f"{CRED['id'].strip()}:{CRED['pw']}".encode())
ct = AESGCM(key).encrypt(iv, body.encode(), None)
b64 = lambda b: base64.b64encode(b).decode()

tpl = open(os.path.join(HERE, "template.html"), encoding="utf-8").read()
out = tpl.replace("__SALT__", b64(salt)).replace("__IV__", b64(iv)).replace("__CT__", b64(ct)).replace("__ITER__", str(ITER))
os.makedirs(os.path.join(HERE, "public"), exist_ok=True)
open(os.path.join(HERE, "public", "index.html"), "w", encoding="utf-8").write(out)
open(os.path.join(HERE, "preview_平文.html"), "w", encoding="utf-8").write(tpl.split("<!--GATE-->")[0] + "<main>" + body + "</main></body></html>")
print("OK public/index.html", len(out), "bytes")
