import base64
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

sys.path.append("..")
try:
    from base.spider import Spider as _BaseSpider
except Exception:
    class _BaseSpider(object):
        def getProxyUrl(self):
            return ""

LINE_NAME = "南瓜"

SITE_DEFAULT = "https://nangua1.tv"
UA_DEFAULT = "Mozilla/5.0 (iPhone; CPU iPhone OS 16_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.1 Mobile/15E148 Safari/604.1"
NET_MSG = "南瓜请求失败，请检查网络后重试"
PAGE_SIZE = 30

CHANNELS = [
    ("home", "推荐"),
    ("movie", "电影"),
    ("drama", "电视剧"),
    ("variety", "综艺"),
    ("anime", "动漫"),
    ("short", "短剧"),
    ("doc", "纪录片"),
    ("sports", "体育"),
    ("chinese", "华人"),
    ("music", "音乐"),
    ("game", "游戏"),
]
REGIONS = ["大陆", "香港", "台湾", "美国", "日本", "韩国", "英国", "法国", "德国", "印度", "泰国", "丹麦", "瑞典", "巴西", "加拿大", "俄罗斯", "意大利", "比利时", "爱尔兰", "西班牙", "澳大利亚", "其他"]
LANGUAGES = ["国语", "粤语", "英语", "日语", "韩语", "法语", "其他"]
SORTS = [("最新", "new"), ("综合", "all"), ("最热", "hot"), ("评分", "rating")]
MEDIA_EXTS = ("m3u8", "mp4", "flv", "m4a", "ts")


def _text(value, maxlen=0):
    if not isinstance(value, str):
        return ""
    s = re.sub(r"<br\s*/?>|</(?:p|div)>", " ", value, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'").replace("&apos;", "'")
    if "&" in s:
        s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    if maxlen:
        s = s[:maxlen]
    return s


def _join_names(value, maxlen=400):
    if isinstance(value, (list, tuple)):
        names = []
        for item in value:
            if isinstance(item, dict):
                item = item.get("name") or item.get("title") or ""
            name = _text(item, 80)
            if name and name not in names:
                names.append(name)
        return ",".join(names)[:maxlen]
    return _text(value, maxlen)


def _valid_id(value):
    s = str(value if value is not None else "")
    if re.match(r"^[1-9][0-9]{0,15}$", s):
        return s
    return ""


def _opts(pairs):
    return [{"n": n, "v": v} for n, v in pairs]


class Spider(_BaseSpider):
    def __init__(self):
        self._site = SITE_DEFAULT
        self._types = None
        self._types_ts = 0.0

    def init(self, extend=""):
        cfg = {}
        if isinstance(extend, dict):
            cfg = extend
        elif isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                cfg = json.loads(extend)
            except Exception:
                cfg = {}
        site = str(cfg.get("site") or "").strip().rstrip("/")
        if site.startswith("http"):
            self._site = site

    def getName(self):
        return "南瓜"

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return any((("." + ext) in u) for ext in MEDIA_EXTS)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    def _headers(self):
        return {"User-Agent": UA_DEFAULT, "Accept": "application/json", "Referer": self._site + "/"}

    def _get(self, path, query=None):
        url = self._site + "/api" + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        req = urllib.request.Request(url, headers=self._headers())
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", "replace")
        body = json.loads(raw)
        if not isinstance(body, dict) or body.get("code") != 0 or not isinstance(body.get("data"), (dict, list)):
            raise ValueError("bad body")
        return body["data"]

    def _load_types(self):
        now = time.time()
        if self._types is not None and now - self._types_ts < 3600:
            return self._types
        types = {}
        try:
            data = self._get("/catalog/types")
            if isinstance(data, dict):
                types = data
        except Exception:
            types = {}
        self._types = types
        self._types_ts = now
        return types

    def _poster(self, value):
        if not isinstance(value, str) or not value.strip():
            return ""
        url = value.strip()
        if url.startswith("http://"):
            return self._site + "/api/img?u=" + urllib.parse.quote(url, safe="")
        if url.startswith("/"):
            url = self._site + url
        if not url.startswith("https://"):
            return ""
        host = urllib.parse.urlsplit(url).netloc
        site_host = urllib.parse.urlsplit(self._site).netloc
        if host == site_host or host.endswith(".aliyuncs.com") or host.endswith(".taihangtop.cn"):
            return url
        return self._site + "/api/img?u=" + urllib.parse.quote(url, safe="")

    def _card(self, video):
        vid = _valid_id(video.get("id") if isinstance(video, dict) else None)
        if not vid:
            return None
        title = _text(video.get("title"), 240)
        if not title:
            return None
        remarks = ""
        year = video.get("year")
        if isinstance(year, (int, float)) and year > 0:
            remarks = str(int(year))
        sub = _text(video.get("latest") or video.get("subtitle"), 200)
        if sub:
            remarks = (remarks + " · " + sub) if remarks else sub
        rating = video.get("rating")
        if isinstance(rating, (int, float)) and rating > 0 and not sub:
            remarks = (remarks + " · " if remarks else "") + "评分 %s" % rating
        return {"vod_id": vid, "vod_name": title, "vod_pic": self._poster(video.get("cover")), "vod_remarks": remarks}

    def _cards(self, rows):
        out = []
        seen = set()
        for row in rows or []:
            card = self._card(row)
            if card and card["vod_id"] not in seen:
                seen.add(card["vod_id"])
                out.append(card)
        return out

    def _page_result(self, items, pg, total=None, size=PAGE_SIZE):
        pg = int(pg or 1)
        if total is None:
            total = len(items)
            pagecount = 1
            limit = total if total > 0 else size
        else:
            limit = size
            pagecount = int((total + size - 1) / size) if total > 0 else 1
            if pagecount < 1:
                pagecount = 1
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": limit, "total": int(total)}

    def _api_page(self, path, pg, query):
        q = dict(query or {})
        q["page"] = str(int(pg or 1))
        q["size"] = str(PAGE_SIZE)
        data = self._get(path, q)
        items = self._cards(data.get("list") if isinstance(data, dict) else [])
        total = data.get("total") if isinstance(data, dict) else 0
        if not isinstance(total, int) or total < 0:
            total = len(items)
        return self._page_result(items, pg, total=total, size=PAGE_SIZE)

    def _filters(self):
        types = {}
        try:
            types = self._load_types()
        except Exception:
            types = {}
        years = [(str(y), str(y)) for y in range(time.localtime().tm_year, 2019, -1)]
        years += [("10年代", "2010s"), ("00年代", "2000s"), ("90年代", "1990s"), ("80年代", "1980s"), ("更早", "earlier")]
        filters = {}
        for tid, _name in CHANNELS:
            if tid == "home":
                continue
            rows = []
            tags = []
            raw = types.get(tid) if isinstance(types, dict) else None
            if isinstance(raw, list):
                seen = set()
                for v in raw:
                    t = _text(v, 80)
                    if t and t not in seen:
                        seen.add(t)
                        tags.append(t)
            if tags:
                rows.append({"key": "type_" + tid, "name": "类型", "value": [{"n": "全部", "v": ""}] + _opts([(t, t) for t in tags[:499]])})
            rows.append({"key": "region", "name": "地区", "value": [{"n": "全部", "v": ""}] + _opts([(r, r) for r in REGIONS])})
            rows.append({"key": "language", "name": "语言", "value": [{"n": "全部", "v": ""}] + _opts([(l, l) for l in LANGUAGES])})
            rows.append({"key": "year", "name": "年份", "value": [{"n": "全部", "v": ""}] + _opts(years)})
            rows.append({"key": "sort", "name": "排序", "value": _opts(SORTS)})
            filters[tid] = rows
        return filters

    def homeContent(self, filter=None):
        classes = [{"type_id": tid, "type_name": name} for tid, name in CHANNELS]
        filters = {}
        if filter:
            try:
                filters = self._filters()
            except Exception:
                filters = {}
        return {"class": classes, "filters": filters}

    def homeVideoContent(self):
        try:
            data = self._get("/home")
            rows = []
            if isinstance(data, dict):
                hero = data.get("hero")
                if isinstance(hero, list):
                    rows.extend(hero)
                for row in data.get("rows") or []:
                    if isinstance(row, dict) and isinstance(row.get("videos"), list):
                        rows.extend(row["videos"])
            items = self._cards(rows)
            return self._page_result(items, 1)
        except Exception:
            return {"list": [], "msg": NET_MSG}

    def categoryContent(self, tid, pg, filter=None, extend=None):
        pg = int(pg or 1)
        tid = str(tid or "home")
        if tid == "home":
            if pg > 1:
                return self._page_result([], pg)
            return self.homeVideoContent()
        ext = extend if isinstance(extend, dict) else {}
        query = {
            "catalog": "1",
            "sort": str(ext.get("sort") or "new"),
            "type": str(ext.get("type_" + tid) or ""),
            "region": str(ext.get("region") or ""),
            "language": str(ext.get("language") or ""),
            "year": str(ext.get("year") or ""),
        }
        try:
            return self._api_page("/channel/" + tid, pg, query)
        except Exception:
            out = self._page_result([], pg)
            out["msg"] = NET_MSG
            return out

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try:
            return self._api_page("/search", pg, {"q": str(key or "")})
        except Exception:
            out = self._page_result([], pg)
            out["msg"] = NET_MSG
            return out

    def searchContentPage(self, key, quick, pg):
        return self.searchContent(key, quick, pg)

    def _groups(self, video):
        groups = {}
        order = []
        for line in video.get("sources") or []:
            if not isinstance(line, dict) or not isinstance(line.get("episodes"), list):
                continue
            for entry in line["episodes"]:
                if not isinstance(entry, dict):
                    continue
                eid = _valid_id(entry.get("id"))
                gid = _text(entry.get("source"), 240)
                url = entry.get("url")
                if not isinstance(url, str):
                    continue
                url = url.strip()
                if url.startswith("/"):
                    url = self._site + url
                m = re.search(r"\.(m3u8|mp4|flv|m4a|ts)(?:[?#]|$)", url, re.I)
                if not eid or not gid or not url.startswith("https://") or not m:
                    continue
                if gid not in groups:
                    groups[gid] = {"name": _text(line.get("name"), 240) or gid, "episodes": {}}
                    order.append(gid)
                if eid not in groups[gid]["episodes"]:
                    num = entry.get("num")
                    groups[gid]["episodes"][eid] = {
                        "id": eid,
                        "name": _text(entry.get("name"), 240),
                        "num": num if isinstance(num, (int, float)) else 0,
                    }
        return [(gid, groups[gid]) for gid in order]

    def _ep_label(self, ep, is_movie):
        if is_movie:
            return "正片"
        name = ep.get("name") or ""
        m = re.match(r"^第\s*0*([1-9][0-9]*)\s*(集|话|期)$", name)
        if m:
            return "第%s%s" % (m.group(1), m.group(2))
        if name:
            return name
        if ep.get("num") and ep["num"] > 0:
            return "第%d集" % int(ep["num"])
        return "播放"

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) else ids
        vid = _valid_id(vid)
        if not vid:
            return {"list": []}
        try:
            video = self._get("/video/" + vid)
        except Exception:
            return {"list": [], "msg": NET_MSG}
        if not isinstance(video, dict) or _valid_id(video.get("id")) != vid:
            return {"list": []}
        title = _text(video.get("title"), 240)
        groups = self._groups(video)
        channel = str(video.get("channel") or "")
        is_movie = channel == "movie" and not any(len(g["episodes"]) > 1 for _gid, g in groups)
        content = _text(video.get("description"), 4000)
        actors = _join_names(video.get("actors"), 400)
        if not actors:
            actors = _join_names(video.get("actor"), 400)
        director = _join_names(video.get("director"), 240)
        area = _text(video.get("region"), 60)
        language = _text(video.get("language"), 60)
        year = video.get("year")
        remarks = _text(video.get("latest") or video.get("subtitle"), 200)
        vod = {
            "vod_id": vid,
            "vod_name": title or vid,
            "vod_pic": self._poster(video.get("cover")),
            "vod_year": str(int(year)) if isinstance(year, (int, float)) and year > 0 else "",
            "vod_area": area,
            "vod_lang": language,
            "vod_actor": actors,
            "vod_director": director,
            "vod_content": content,
            "vod_remarks": remarks,
        }
        froms = []
        urls = []
        for gid, group in groups:
            eps = []
            for eid, ep in group["episodes"].items():
                token = base64.urlsafe_b64encode(json.dumps([vid, gid, eid]).encode("utf-8")).decode("ascii").rstrip("=")
                eps.append("%s$%s" % (self._ep_label(ep, is_movie), token))
            if eps:
                froms.append(group["name"])
                urls.append("#".join(eps))
        if froms:
            vod["vod_play_from"] = "$$$".join(froms)
            vod["vod_play_url"] = "$$$".join(urls)
        else:
            vod["vod_play_from"] = LINE_NAME
            vod["vod_play_url"] = "暂无播放$__none__"
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags=None):
        raw = id[0] if isinstance(id, (list, tuple)) and id else id
        raw = str(raw or "").strip()
        if raw == "__none__":
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "msg": "该影片暂无可播放的分集"}
        if raw.startswith("http"):
            return {"parse": 0, "playUrl": "", "url": raw, "header": {"User-Agent": UA_DEFAULT, "Referer": self._site + "/", "Origin": self._site}}
        try:
            pad = "=" * (-len(raw) % 4)
            vid, gid, eid = json.loads(base64.urlsafe_b64decode(raw + pad).decode("utf-8"))
        except Exception:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "msg": "播放参数无效，请重新打开详情"}
        try:
            video = self._get("/video/" + _valid_id(vid))
        except Exception:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "msg": NET_MSG}
        url = ""
        for line in video.get("sources") or []:
            if not isinstance(line, dict):
                continue
            for entry in line.get("episodes") or []:
                if not isinstance(entry, dict):
                    continue
                if _valid_id(entry.get("id")) == str(eid) and _text(entry.get("source"), 240) == str(gid):
                    u = entry.get("url")
                    if isinstance(u, str):
                        url = u.strip()
                        if url.startswith("/"):
                            url = self._site + url
                    break
            if url:
                break
        if not url:
            return {"parse": 1, "jx": 0, "playUrl": "", "url": "", "msg": "南瓜的线路或分集已更新，请重新打开详情"}
        return {"parse": 0, "playUrl": "", "url": url, "header": {"User-Agent": UA_DEFAULT, "Referer": self._site + "/", "Origin": self._site}}
