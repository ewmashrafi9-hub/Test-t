# -*- coding: utf-8 -*-
"""
EW Mashrafi — Direct Unlimited User Panel (No Login, No Admin, No Limits)
"""

import asyncio
import os
import secrets
import time
import aiohttp.web

_NS = {}
_CUSTOM_PREFIX = "EW"


def _no_admin(request):
    return aiohttp.web.json_response({"ok": False, "error": "Disabled"}, status=404)


def _open_user(request):
    return {"username": "public", "is_admin": True}


async def ext_serve_dashboard(request):
    path = os.path.join(_NS["TEMPLATES_DIR"], "dashboard.html")
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return aiohttp.web.Response(text=f.read(), content_type="text/html")
    return aiohttp.web.Response(text="<h1>dashboard.html not found</h1>", content_type="text/html")


async def ext_api_me(request):
    users = _NS["load_users"]()
    pub = users.get("public", {})
    return aiohttp.web.json_response({
        "ok": True,
        "username": "EW Mashrafi",
        "is_admin": True,
        "credits": 9999999,
        "unlimited": True,
        "guilds": pub.get("guilds", []),
    })


async def ext_api_start_guild(request):
    global _CUSTOM_PREFIX
    body = await request.json()
    guild_id = str(body.get("clan_id") or body.get("guild_id", "")).strip()
    count = max(1, min(4, int(body.get("count", 4))))
    region = str(body.get("region", "BD")).upper()
    prefix = str(body.get("prefix", "EW")).strip() or "EW"
    if not guild_id:
        return aiohttp.web.json_response({"ok": False, "error": "Guild / Clan ID is required"})

    _CUSTOM_PREFIX = prefix[:7]
    launch_id = f"{guild_id}_{int(time.time()*1000)}_{secrets.randbelow(9000)+1000}"

    users = _NS["load_users"]()
    pub = users.setdefault("public", {"is_admin": True, "credits": 9999999, "guilds": [], "created": time.time()})
    pub.setdefault("guilds", []).append({
        "guild_id": guild_id,
        "clan_id": guild_id,
        "launch_id": launch_id,
        "count": count,
        "region": region,
        "prefix": _CUSTOM_PREFIX,
        "at": time.time(),
    })
    _NS["save_users"](users)

    create_fn = _NS["create_four_accounts"]
    asyncio.create_task(create_fn(region, guild_id, count, _CUSTOM_PREFIX, owner_username="public", launch_id=launch_id))
    return aiohttp.web.json_response({"ok": True, "launch_id": launch_id, "credits_left": 9999999})


async def ext_api_progress(request):
    bot_state = _NS["bot_state"]
    lid = str(request.rel_url.query.get("launch_id", "")).strip()
    jobs = getattr(bot_state, "launch_jobs", {})
    if lid and lid in jobs:
        job = jobs[lid]
        return aiohttp.web.json_response({
            "creating": job.get("creating", False),
            "create_meta": job.get("create_meta", {}),
            "create_progress": bot_state.create_progress[-50:],
        })
    return aiohttp.web.json_response({
        "creating": bot_state.creating,
        "create_meta": bot_state.create_meta,
        "create_progress": bot_state.create_progress[-50:],
    })


async def ext_api_squad_info(request):
    clan_id = str(request.rel_url.query.get("clan_id", "")).strip()
    group_id = str(request.rel_url.query.get("group_id", "")).strip()
    if not clan_id and not group_id:
        return aiohttp.web.json_response({"ok": False, "error": "clan_id or group_id required"})

    bot_state = _NS["bot_state"]
    token_cache = _NS["_load_token_cache"]()
    ew_nick = _NS["_REX_nick"]
    bots = []
    for t in _NS["load_all_team_files"]():
        if group_id and str(t.get("group_id", "")) != group_id:
            continue
        if not group_id and str(t.get("clan_id", "")) != clan_id:
            continue
        for a in t.get("accounts", []):
            auth_uid = str(a.get("uid", "")).strip()
            account_id = str(a.get("account_id", "")).strip()
            acc_info = bot_state.get_account(auth_uid) or bot_state.get_account(account_id)
            token = acc_info.get("token") or (token_cache.get(auth_uid) or {}).get("token") or ""
            bots.append({
                "nickname": acc_info.get("nickname") or a.get("nickname") or ew_nick(auth_uid),
                "account_id": account_id or auth_uid,
                "auth_uid": auth_uid,
                "password": str(a.get("password", "")),
                "token": token,
                "level": int(acc_info.get("level") or a.get("level") or 2),
                "region": str(acc_info.get("region") or t.get("region") or "BD"),
            })
    return aiohttp.web.json_response({"ok": True, "clan_id": clan_id, "bots": bots})


async def ext_api_history(request):
    users = _NS["load_users"]()
    guilds = list(users.get("public", {}).get("guilds", []))
    guilds.sort(key=lambda g: g.get("at", 0), reverse=True)
    all_teams = _NS["load_all_team_files"]()
    for g in guilds:
        gid = str(g.get("clan_id") or g.get("guild_id", ""))
        g["current_bots"] = sum(len(t["accounts"]) for t in all_teams if str(t["clan_id"]) == gid)
    return aiohttp.web.json_response({"ok": True, "history": guilds})


def patch(ns: dict):
    global _NS
    _NS = ns

    def _ew_nick(uid_str):
        sup = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
        return (_CUSTOM_PREFIX or "EW") + str(uid_str)[-7:].translate(sup)

    ns["_REX_nick"] = _ew_nick

    ag = ns.get("AccountGenerator")
    if ag and hasattr(ag, "generate_batch"):
        orig_gb = ag.generate_batch.__func__
        @classmethod
        def _custom_generate_batch(cls, count=4, region="BD", prefix="EW", active_mode=True, callback=None):
            pfx = _CUSTOM_PREFIX or prefix or "EW"
            if str(pfx).upper() == "REX":
                pfx = "EW"
            return orig_gb(cls, count=count, region=region, prefix=pfx, active_mode=active_mode, callback=callback)
        ag.generate_batch = _custom_generate_batch

    orig_c4 = ns.get("create_four_accounts")
    bot_state = ns["bot_state"]
    if not hasattr(bot_state, "launch_jobs"):
        bot_state.launch_jobs = {}

    if orig_c4:
        async def _tracked_c4(region, clan_id, count=4, password_prefix="EW", owner_username=None, launch_id=None):
            if launch_id:
                bot_state.launch_jobs[launch_id] = {
                    "creating": True,
                    "create_meta": {"step": 1, "done": 0, "total": count, "stage_text": f"Connecting to {region}..."},
                }
            res = await orig_c4(region, clan_id, count, password_prefix, owner_username=owner_username, launch_id=launch_id)
            if launch_id:
                bot_state.launch_jobs[launch_id] = {
                    "creating": False,
                    "create_meta": {"step": 3, "done": len(res), "total": count, "stage_text": "Ready"},
                }
            return res
        ns["create_four_accounts"] = _tracked_c4

    # Direct Open Access (No Login, No Admin Panel)
    ns["_current_user"] = _open_user
    ns["serve_login"] = ext_serve_dashboard
    ns["serve_dashboard"] = ext_serve_dashboard
    ns["serve_admin"] = ext_serve_dashboard
    ns["api_auth_me"] = ext_api_me
    ns["api_me"] = ext_api_me
    ns["api_start_guild"] = ext_api_start_guild
    ns["api_progress"] = ext_api_progress
    ns["api_squad_info"] = ext_api_squad_info
    ns["api_history"] = ext_api_history

    for k in list(ns.keys()):
        if k.startswith("api_admin_"):
            ns[k] = _no_admin


def add_extra_routes(app: aiohttp.web.Application):
    pass
