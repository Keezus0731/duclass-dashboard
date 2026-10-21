# デュクラス大阪 ダッシュボード用データ取得（GA4・サーチコンソール・Google広告・Meta）
# 出力: data.json（同じフォルダ）
import json, os, sys, datetime as dt, urllib.request, urllib.parse
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
SA = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "/Users/nvf/Desktop/GA4_Claude/credentials/service-account.json")
_mt = "/Users/nvf/Desktop/Claude_日本セレモニー/デュクラス大阪_広告API/.meta_token"
META_TOKEN = os.environ.get("META_TOKEN") or (open(_mt).read().strip() if os.path.exists(_mt) else "")
GA4 = "properties/345216780"
GSC_SITE = "https://space.fivestar-wedding.com/"
GSC_PATH = "/duclass-osaka/"
GADS_CID, MCC = "2029709337", "5224896397"
META_ACT = "act_983402262593635"
META_START = dt.date(2026, 2, 2)          # このMeta広告アカウントでデュクラスの配信が始まった日
CV_MAIN = ["フェア予約完了", "見学予約完了"]
CV_SUB = ["資料請求完了"]

y = dt.date.today() - dt.timedelta(days=1)            # 昨日まで
cur_s = y.replace(day=1)                                 # 当月1日
def minus_year(d):
    try: return d.replace(year=d.year - 1)
    except ValueError: return d.replace(year=d.year - 1, day=28)
py_s, py_e = minus_year(cur_s), minus_year(y)            # 前年の同じ日数
trend_s = minus_year(minus_year(cur_s)).replace(day=1)   # 推移は2年分取って昨対を出す
iso = lambda d: d.isoformat()

# ---------- GA4 ----------
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (RunReportRequest, DateRange, Dimension, Metric,
    Filter, FilterExpression, FilterExpressionList, OrderBy)
ga = BetaAnalyticsDataClient()
def ga_run(dims, mets, s, e, flt=None, limit=1000, order=None):
    req = RunReportRequest(property=GA4, date_ranges=[DateRange(start_date=iso(s), end_date=iso(e))],
        dimensions=[Dimension(name=d) for d in dims], metrics=[Metric(name=m) for m in mets],
        dimension_filter=flt, limit=limit,
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name=order), desc=True)] if order else [])
    r = ga.run_report(req)
    return [dict(**{dims[i]: x.dimension_values[i].value for i in range(len(dims))},
                 **{mets[i]: float(x.metric_values[i].value) for i in range(len(mets))}) for x in r.rows]
ev_filter = lambda names: FilterExpression(filter=Filter(field_name="eventName",
    in_list_filter=Filter.InListFilter(values=names)))

ga_month = {r["yearMonth"]: r for r in ga_run(["yearMonth"], ["totalUsers", "sessions"], trend_s, y)}
cv_month = defaultdict(lambda: defaultdict(float))
for r in ga_run(["yearMonth", "eventName"], ["totalUsers"], trend_s, y, ev_filter(CV_MAIN + CV_SUB)):
    cv_month[r["yearMonth"]][r["eventName"]] += r["totalUsers"]

def period_totals(s, e):
    t = ga_run([], ["totalUsers", "sessions"], s, e)
    t = t[0] if t else {"totalUsers": 0, "sessions": 0}
    cv = {r["eventName"]: r["totalUsers"] for r in ga_run(["eventName"], ["totalUsers"], s, e, ev_filter(CV_MAIN + CV_SUB))}
    return {"users": t["totalUsers"], "sessions": t["sessions"], "cv": {n: cv.get(n, 0) for n in CV_MAIN + CV_SUB}}

def sources(s, e):
    return {r["firstUserSourceMedium"]: r["totalUsers"]
            for r in ga_run(["firstUserSourceMedium"], ["totalUsers"], s, e, limit=200)}

# ---------- サーチコンソール ----------
from google.oauth2 import service_account
from googleapiclient.discovery import build
gsc = build("searchconsole", "v1", cache_discovery=False, credentials=service_account.Credentials
            .from_service_account_file(SA, scopes=["https://www.googleapis.com/auth/webmasters.readonly"]))
def gsc_q(s, e, dims, limit=25000):
    body = {"startDate": iso(s), "endDate": iso(e), "dimensions": dims, "rowLimit": limit,
            "dimensionFilterGroups": [{"filters": [{"dimension": "page", "operator": "contains", "expression": GSC_PATH}]}]}
    return gsc.searchanalytics().query(siteUrl=GSC_SITE, body=body).execute().get("rows", [])
gsc_month = defaultdict(lambda: {"clicks": 0, "impressions": 0, "pos_w": 0})
gsc_start = max(trend_s, y - dt.timedelta(days=480))
for r in gsc_q(gsc_start, y, ["date"]):
    m = r["keys"][0][:7].replace("-", "")
    gsc_month[m]["clicks"] += r["clicks"]; gsc_month[m]["impressions"] += r["impressions"]
    gsc_month[m]["pos_w"] += r["position"] * r["impressions"]
def gsc_queries(s, e):
    return {r["keys"][0]: {"clicks": r["clicks"], "impressions": r["impressions"], "position": round(r["position"], 1)}
            for r in gsc_q(s, e, ["query"], 500)}

# ---------- Google広告 ----------
sys.path.insert(0, HERE)
os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", SA)
import gads_fetch
gads_fetch.SA = SA
ads_month = defaultdict(lambda: {"cost": 0, "impressions": 0, "clicks": 0})
for r in gads_fetch.search(GADS_CID, f"SELECT segments.month, metrics.cost_micros, metrics.impressions, metrics.clicks "
                                     f"FROM customer WHERE segments.date BETWEEN '{iso(trend_s)}' AND '{iso(y)}'"):
    m = r["segments"]["month"][:7].replace("-", ""); mt = r["metrics"]
    ads_month[m]["cost"] += int(mt.get("costMicros", 0)) / 1e6
    ads_month[m]["impressions"] += int(mt.get("impressions", 0)); ads_month[m]["clicks"] += int(mt.get("clicks", 0))
ads_cv = defaultdict(lambda: defaultdict(float))
for r in gads_fetch.search(GADS_CID, f"SELECT segments.month, segments.conversion_action_name, metrics.conversions "
                                     f"FROM customer WHERE segments.date BETWEEN '{iso(trend_s)}' AND '{iso(y)}'"):
    m = r["segments"]["month"][:7].replace("-", "")
    ads_cv[m][r["segments"]["conversionActionName"]] += float(r["metrics"].get("conversions", 0))
ads_camp = []
for r in gads_fetch.search(GADS_CID, f"SELECT campaign.name, metrics.cost_micros, metrics.impressions, metrics.clicks, metrics.conversions "
                                     f"FROM campaign WHERE segments.date BETWEEN '{iso(cur_s)}' AND '{iso(y)}' AND metrics.impressions > 0"):
    mt = r["metrics"]
    ads_camp.append({"name": r["campaign"]["name"], "cost": int(mt.get("costMicros", 0)) / 1e6,
                     "impressions": int(mt.get("impressions", 0)), "clicks": int(mt.get("clicks", 0))})

# ---------- Meta ----------
def meta_get(path, params):
    params["access_token"] = META_TOKEN
    url = f"https://graph.facebook.com/v21.0/{path}?" + urllib.parse.urlencode(params); out = []
    while url:
        d = json.load(urllib.request.urlopen(url)); out += d.get("data", []); url = d.get("paging", {}).get("next")
    return out
def lead_of(actions):
    for a in actions or []:
        if a.get("action_type") in ("lead", "offsite_conversion.fb_pixel_lead"): return float(a.get("value", 0))
    return 0.0
meta_month = {}
for r in meta_get(f"{META_ACT}/insights", {"level": "account", "time_increment": "monthly",
        "time_range": json.dumps({"since": iso(max(trend_s, META_START)), "until": iso(y)}),
        "fields": "spend,impressions,inline_link_clicks,actions",
        "action_attribution_windows": json.dumps(["7d_click"])}):
    m = r["date_start"][:7].replace("-", "")
    meta_month[m] = {"cost": float(r.get("spend", 0)), "impressions": int(r.get("impressions", 0)),
                     "clicks": int(r.get("inline_link_clicks", 0)), "lead": lead_of(r.get("actions"))}
meta_camp = [{"name": r["campaign_name"], "cost": float(r.get("spend", 0)), "impressions": int(r.get("impressions", 0)),
              "clicks": int(r.get("inline_link_clicks", 0)), "lead": lead_of(r.get("actions"))}
             for r in meta_get(f"{META_ACT}/insights", {"level": "campaign",
                "time_range": json.dumps({"since": iso(cur_s), "until": iso(y)}),
                "fields": "campaign_name,spend,impressions,inline_link_clicks,actions",
                "action_attribution_windows": json.dumps(["7d_click"])})]

# ---------- まとめ ----------
months = sorted(set(ga_month) | set(gsc_month) | set(ads_month) | set(meta_month))
months = [m for m in months if m >= f"{cur_s.year - 1}{cur_s.month:02d}"]   # 直近13ヶ月
def prev_year(m): return f"{int(m[:4]) - 1}{m[4:]}"
trend = []
for m in months:
    g, c, s = ga_month.get(m, {}), cv_month.get(m, {}), gsc_month.get(m)
    trend.append({
        "month": m,
        "users": g.get("totalUsers", 0), "users_py": ga_month.get(prev_year(m), {}).get("totalUsers"),
        "cv_fair": c.get("フェア予約完了", 0), "cv_visit": c.get("見学予約完了", 0), "cv_doc": c.get("資料請求完了", 0),
        "cv_main_py": sum(cv_month.get(prev_year(m), {}).get(n, 0) for n in CV_MAIN) if prev_year(m) in cv_month or prev_year(m) in ga_month else None,
        "gsc_clicks": s["clicks"] if s else None, "gsc_impr": s["impressions"] if s else None,
        "gsc_pos": round(s["pos_w"] / s["impressions"], 1) if s and s["impressions"] else None,
        "gads": dict(ads_month[m]) if m in ads_month else None,
        "gads_cv": dict(ads_cv.get(m, {})),
        "meta": meta_month.get(m),
    })

out = {
    "generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    "period": {"cur": [iso(cur_s), iso(y)], "py": [iso(py_s), iso(py_e)], "days": (y - cur_s).days + 1},
    "summary": {"cur": period_totals(cur_s, y), "py": period_totals(py_s, py_e)},
    "sources": {"cur": sources(cur_s, y), "py": sources(py_s, py_e)},
    "gsc_queries": {"cur": gsc_queries(cur_s, y), "py": gsc_queries(py_s, py_e)},
    "gads_campaigns": sorted(ads_camp, key=lambda x: -x["cost"]),
    "meta_campaigns": sorted(meta_camp, key=lambda x: -x["cost"]),
    "trend": trend,
    "notes": {"meta_start": iso(META_START), "ga4": GA4, "gsc": GSC_SITE.rstrip("/") + GSC_PATH,
              "gads": GADS_CID, "meta": META_ACT},
}
json.dump(out, open(os.path.join(HERE, "data.json"), "w"), ensure_ascii=False, indent=1)
print("OK", out["generated"], "当月", out["period"]["cur"], "前年", out["period"]["py"], "月数", len(trend))
