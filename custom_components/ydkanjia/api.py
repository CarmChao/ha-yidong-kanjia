"""Run pinned official client request adapters in a JS runtime without DOM or I/O."""

import hashlib
import json
import secrets
import time
import uuid
from functools import lru_cache
from urllib.parse import parse_qs, urlsplit

import quickjs
import requests

ROOT = "https://video.komect.com"
ASSETS = {
    "main": (
        "main-029a2437917176246a97",
        "984ad4fec1c07c1494f0379cf011a7488955c9e22a8d201b866c10474fc37041",
    ),
    "Login": (
        "Login.bundle-029a2437",
        "689c755b79fd88561028d89a3a02e227a15bac688130fb330d322e5ee9a37c87",
    ),
    "vendor": (
        "vendors~main.bundle-029a2437",
        "bb5234f49b4a6b522a5bc570ac11ad4cb6e5cc8a21ef08ce6ebe60e4ab78a0d5",
    ),
}


@lru_cache(maxsize=3)
def asset(name):
    remote, digest = ASSETS[name]
    resp = requests.get(
        f"{ROOT}/ydkj/assets/{remote}.js", timeout=12, allow_redirects=False
    )
    resp.raise_for_status()
    raw = resp.content
    if hashlib.sha256(raw).hexdigest() != digest:
        raise Problem("Client components have changed")
    return raw.decode()


class Client:
    def __init__(self):
        self.device = str(uuid.uuid4())
        self.token = ""
        js = self.js = quickjs.Context()
        js.set_memory_limit(96 * 1024**2)
        js.set_time_limit(3)
        js.eval(
            "var window=globalThis, self=window,console={log(){},error(){},warn(){}};"
        )
        for name in ("vendor", "Login"):
            js.eval(asset(name))
        main = (
            asset("main")
            .split("a.push([764,20]),n()}(", 1)[1]
            .rstrip()
            .removesuffix(";")
        )
        js.eval("var modules=Object.assign({}, ...webpackJsonp.map(x=>x[1])," + main)
        js.eval("""
        var cache={}, auth='', device='', random=0, sessionStorage={getItem:k=>k==='token'?auth:device},
            crypto={getRandomValues:a=>{a[0]=random;return a}}, FormData=class {};
        function load(i){
            if(cache[i]) return cache[i].exports;
            if(!modules[i]) throw Error('missing module '+i);
            let m=cache[i]={exports:{}}; modules[i](m,m.exports,load);return m.exports
        }
        function adapter(){
            const fn=()=>{};
            fn.interceptors={request:{use:f=>fn.prepare=f},response:{use(){}}};
            fn.create=()=>vss;return fn
        }
        var http=adapter(),vss=adapter();
        for (const [i,v] of Object.entries({1653:http,377:{getUUID:()=>device},746:{},1674:{},284:{},376:{}}))
            cache[i]={exports:v};
        load(1710);
        function build(name,data,id,token,rand){
            auth=token;device=id;random=rand;
            const cfg=load(217).default;
            if(name==='queryLgToken') data={clientId:cfg.clientId,packageName:cfg.packageName,deviceUuid:id};
            if(name==='authByLgToken') data.deviceUuid=id;
            if(name==='queryLgToken'||name==='authByLgToken')
                return vss.prepare({url:'/vss/biz/gateway/auth/login/'+name,method:'POST',data,headers:{}});
            load(1703);
            return http.prepare({url:name,method:'GET',params:data,headers:{
                AppName:'ydkj',Version:'1.8.0',AuthorizationToken:token,DeviceId:id,DeviceType:'WEB',AppVersion:'8.0.0'}});
        }
        """)

    def prepare(self, name, data):
        args = [name, data, self.device, self.token, secrets.randbits(32)]
        return json.loads(
            self.js.eval("JSON.stringify(build(..." + json.dumps(args) + "))")
        )

    def call(self, name, **data):
        cfg = self.prepare(name, data)
        headers = {k: str(v) for k, v in cfg["headers"].items() if v != ""}
        body = None
        if "data" in cfg:
            body = json.dumps(cfg["data"], separators=(",", ":")).encode()
            headers["Content-Type"] = "application/json"
        r = requests.request(
            cfg["method"],
            ROOT + cfg["url"],
            headers=headers,
            data=body,
            params=cfg.get("params"),
            timeout=10,
            allow_redirects=False,
        )
        if r.status_code in (401, 403):
            raise Expired()
        if not r.ok:
            raise Problem("Cloud request failed")
        return r.json()


class Problem(Exception):
    pass


class Expired(Problem):
    pass


def data(r):
    if str(r.get("code")) in ("5000004", "2000004", "401", "403"):
        raise Expired()
    if str(r.get("code")) not in ("0", "200", "1000000"):
        raise Problem(f"平台返回错误码 {str(r.get('code'))[:12]}")
    return r.get("data")


def list_devices(c, phone):
    devices = data(
        c.call(
            "/camera/core/api/bind/queryList",
            user_id=phone,
            page=0,
            number=200,
        )
    )
    if not isinstance(devices, list):
        raise Problem("设备列表格式不兼容")
    result = []
    for d in devices:
        if not d.get("mac_id") or not d.get("baseUrl"):
            continue
        if not d.get("jwtoken"):
            result_token = c.call("/camera/auth/getToken", macId=d["mac_id"])
            d["jwtoken"] = result_token.get("jwtoken") or (
                result_token.get("data") or {}
            ).get("jwtoken")
        if d.get("jwtoken"):
            result.append(Camera(d))
    return result


def new_qr():
    client = Client()
    url = data(client.call("queryLgToken"))
    parsed = urlsplit(url)
    if parsed.hostname != "hsop.komect.com" or parsed.scheme not in {"http", "https"}:
        raise Problem("Unexpected QR host")
    return client.device, url, parse_qs(parsed.query)["token"][0]


def confirm(device, token):
    client = Client()
    client.device = device
    result = client.call("authByLgToken", token=token)
    if str(result.get("code")) in {"202006", "5209", "5211"}:
        return None
    user = data(result)
    if not user or not user.get("phone") or not user.get("token"):
        return None
    return {"device": device, "phone": user["phone"], "token": user["token"]}


def discover(session):
    client = Client()
    client.device = session["device"]
    client.token = session["token"]
    return list_devices(client, session["phone"])


def check_url(url, schemes):
    u = urlsplit(url)
    if (
        u.scheme not in schemes
        or not u.hostname
        or not u.hostname.endswith(".komect.com")
        or u.username
        or any(ch.isspace() for ch in url)
    ):
        raise Problem("地址协议或域名未受信任，已停止连接")
    return url


class Camera:
    def __init__(self, d):
        self.name = str(d.get("mac_name") or "摄像头")
        self.base = d["baseUrl"].rstrip("/")
        self.jwt = d["jwtoken"]
        self.mac = d["mac_id"]

    def request(self, op, post=False, **params):
        url = check_url(self.base + "/dcs/device/" + op, {"https"})
        params["macId"] = self.mac
        kw = (
            {"files": {k: (None, str(v)) for k, v in params.items()}}
            if post
            else {"params": params}
        )
        r = requests.request(
            "POST" if post else "GET",
            url,
            headers={"AuthorizationJwtoken": self.jwt},
            allow_redirects=False,
            timeout=6,
            **kw,
        )
        if r.status_code in (401, 403):
            raise Expired()
        if r.status_code != 200:
            raise Problem(f"{op} · HTTP {r.status_code}")
        try:
            return data(r.json())
        except Expired:
            raise
        except Problem as e:
            raise Problem(f"{op} · {e}") from None

    def live(self):
        addresses = self.request("getLiveAddress")
        if not isinstance(addresses, dict) or not addresses.get("flv"):
            raise Problem("该设备没有返回 FLV 直播地址")
        return check_url(addresses["flv"], {"https"})

    def move(self, direction):
        params = dict(ctrlType=0, speed=5, direction=direction)
        try:
            self.request("ptzControl", action="start", **params)
            time.sleep(0.18)
        finally:
            self.request("ptzControl", action="stop", **params)


CLIENT_ERRORS = (
    Problem,
    requests.RequestException,
    ValueError,
    KeyError,
    TypeError,
    AttributeError,
    quickjs.JSException,
)
