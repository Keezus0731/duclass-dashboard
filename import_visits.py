# 先方の「55期数値共有」xlsx から、デュクラス大阪の来館数（総数・HP経由）と目標を読み、visits.json に書く
# 使い方: python import_visits.py <xlsxのパス>   （月1回、最新版を落としてから実行）
import sys, os, json, datetime as dt, openpyxl
HERE = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "source", "【アンドディファレンス様】55期数値共有.xlsx")
ws = openpyxl.load_workbook(src, data_only=True).worksheets[0]
MONTH_COLS = list(range(4, 16))            # E〜P列 = 2月〜1月
def months_for(fy_label):                  # "2026-2027" → 2026-02 … 2027-01
    y = int(fy_label[:4]); return [f"{y + (1 if i >= 11 else 0)}{(i + 1) % 12 + 1:02d}" for i in range(12)]
out = {}; store = fy = kind = None
for r in ws.iter_rows(min_row=2, values_only=True):
    if r[0]: store = str(r[0])
    if not store or "デュクラス大阪" not in store or store.startswith("合計"): continue
    if r[2]: fy = str(r[2])
    if r[1]: kind = str(r[1])
    label = str(r[3] or "")
    if not fy or not kind: continue
    key = None
    if "来館総数" in kind:   key = {"総来館数": "total", "┗HP通過（LINE含）": "hp"}.get(label)
    if "来館目標数" in kind: key = {"総来館目標数": "total_target", "┗HP通過（LINE含）": "hp_target"}.get(label)
    if not key: continue
    for m, c in zip(months_for(fy), MONTH_COLS):
        v = r[c]
        if isinstance(v, (int, float)): out.setdefault(m, {})[key] = float(v)
# まだ来ていない月（0が入っている未来の月）を落とす
today = dt.date.today(); ym_now = f"{today.year}{today.month:02d}"
for m in list(out):
    if m > ym_now: out[m].pop("total", None); out[m].pop("hp", None)
meta = {"source": os.path.basename(src), "imported": today.isoformat(),
        "file_modified": dt.datetime.fromtimestamp(os.path.getmtime(src)).strftime("%Y-%m-%d")}
json.dump({"meta": meta, "months": dict(sorted(out.items()))}, open(os.path.join(HERE, "visits.json"), "w"), ensure_ascii=False, indent=1)
print("OK", len(out), "months", meta)
for m in sorted(out)[-14:]: print(" ", m, out[m])
