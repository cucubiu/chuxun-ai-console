# -*- coding: utf-8 -*-
"""控制台的最小测试集（只用标准库 unittest）。

设计要点：
- 用 `CONSOLE_SERVICES_JSON` 把探活目标指到桩服务上（config.py 里早就留了这个口子，
  注释写着「自动测试时用」，一直没有测试用过它）。
- 用 `CONSOLE_PROFILE=portable` + 临时 `CONSOLE_SETTINGS` / `CONSOLE_STATE_DIR`，
  模拟「陌生人的机器」，避免读到本机自用的路径与模型名。
- 环境变量必须在 import 业务模块之前设好：config / profile 在导入期就固化档位。

跑法：`python -m unittest discover -s tests -v`（仓库根目录）
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_TMP = tempfile.mkdtemp(prefix="console-test-")
_SETTINGS = Path(_TMP) / "settings.json"
_SETTINGS.write_text(json.dumps({"comfyui_output": str(Path(_TMP) / "output")},
                                ensure_ascii=False), encoding="utf-8")
(Path(_TMP) / "output").mkdir(parents=True, exist_ok=True)


class _StubHandler(BaseHTTPRequestHandler):
    """最小桩：/api/tags 回两个模型，/health 回 200，其它 404。"""

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 的命名
        if self.path == "/api/tags":
            body = json.dumps({"models": [
                {"name": "stub:7b", "size": 4 * 1024 ** 3},
                {"name": "bge-m3:latest", "size": 1024 ** 3},
            ]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *_args) -> None:  # 静音
        pass


_STUB = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
_STUB_PORT = _STUB.server_address[1]
threading.Thread(target=_STUB.serve_forever, daemon=True).start()

# 一个在线（桩）、一个离线（关闭的端口），外加一个「打包档不许启动」的服务
_CLOSED_PORT = 1
os.environ["CONSOLE_SERVICES_JSON"] = json.dumps([
    {
        # 让 config.OLLAMA_PORT 指向桩服务：这样"选默认模型"读的是桩的 /api/tags，
        # 不会去碰这台机器真实的 11434
        "key": "ollama", "name": "Ollama", "role": "模型底座", "port": _STUB_PORT,
        "health": "/api/tags", "ui": f"http://127.0.0.1:{_STUB_PORT}",
        "web_ui": False, "detail": None, "accent": "#000", "note": "桩",
        "models": [], "start": None,
    },
    {
        "key": "stub", "name": "Stub", "role": "测试", "port": _STUB_PORT,
        "health": "/health", "ui": f"http://127.0.0.1:{_STUB_PORT}",
        "web_ui": False, "detail": None, "accent": "#000", "note": "桩",
        "models": [], "start": None,
    },
    {
        "key": "dead", "name": "Dead", "role": "测试", "port": _CLOSED_PORT,
        "health": "/", "ui": f"http://127.0.0.1:{_CLOSED_PORT}",
        "web_ui": True, "detail": None, "accent": "#000", "note": "离线",
        "models": [], "start": None,
    },
    {
        "key": "startable", "name": "Startable", "role": "测试", "port": 39271,
        "health": "/", "ui": "http://127.0.0.1:39271",
        "web_ui": True, "detail": None, "accent": "#000", "note": "可启动",
        "models": ["stub:7b"],
        "start": {"kind": "exe", "path": "C:\\nope\\nope.exe", "cwd": "C:\\nope", "wait": 0},
    },
])
os.environ["CONSOLE_PROFILE"] = "portable"
os.environ["CONSOLE_SETTINGS"] = str(_SETTINGS)
os.environ["CONSOLE_STATE_DIR"] = _TMP

import actions  # noqa: E402
import config  # noqa: E402
import console_server  # noqa: E402
import envcheck  # noqa: E402
import imagegen  # noqa: E402
import ports  # noqa: E402
import profile  # noqa: E402


class TestProfile(unittest.TestCase):
    def test_portable_marker(self) -> None:
        self.assertEqual(profile.NAME, "portable")
        self.assertTrue(profile.IS_PORTABLE)

    def test_settings_path_and_value(self) -> None:
        self.assertEqual(str(profile.settings_path()), str(_SETTINGS))
        self.assertTrue(str(profile.get("comfyui_output")).endswith("output"))


class TestProbe(unittest.TestCase):
    def test_status_payload_mixes_up_and_down(self) -> None:
        payload = console_server.status_payload()
        states = {s["key"]: s["status"] for s in payload["services"]}
        self.assertEqual(states["stub"], console_server.STATUS_ONLINE)
        self.assertEqual(states["dead"], console_server.STATUS_OFFLINE)

    def test_health_detail_reaches_payload(self) -> None:
        payload = console_server.status_payload()
        stub = next(s for s in payload["services"] if s["key"] == "stub")
        self.assertEqual(stub["detail"].split(" · ")[-1], "接口正常")

    def test_status_payload_is_fast(self) -> None:
        """离线端口不该把整页拖慢（曾经 1.57 秒，靠监听表复用降到 ~0.2 秒）。"""
        import time
        console_server.status_payload()          # 预热
        started = time.perf_counter()
        console_server.status_payload()
        cost = time.perf_counter() - started
        self.assertLess(cost, 0.6, f"status_payload 用了 {cost * 1000:.0f} ms")


class TestPorts(unittest.TestCase):
    def test_listeners_reports_stub_and_skips_closed(self) -> None:
        table = ports.listeners()
        self.assertEqual(table.get(_STUB_PORT), os.getpid())
        self.assertNotIn(_CLOSED_PORT, table)


class TestUsageFit(unittest.TestCase):
    def test_gpu_partial_and_cpu_states(self) -> None:
        loaded = [
            {"name": "a:7b", "size": 8 * 1024 ** 3, "size_vram": 8 * 1024 ** 3,
             "context_length": 32768},
            {"name": "b:7b", "size": 8 * 1024 ** 3, "size_vram": 2 * 1024 ** 3},
            {"name": "c:7b", "size": 4 * 1024 ** 3, "size_vram": 0},
        ]
        # service_usage 只根据 key/models/port 决定归因，给一个 ollama 形状即可
        service = {"key": "ollama", "port": 1, "models": []}
        usage = actions.service_usage(service, {}, loaded, pid=1234)
        states = {m["name"]: m["state"] for m in usage["models"]}
        self.assertEqual(states["a:7b"], "gpu")
        self.assertEqual(states["b:7b"], "partial")
        self.assertEqual(states["c:7b"], "cpu")
        by_name = {m["name"]: m for m in usage["models"]}
        self.assertAlmostEqual(by_name["b:7b"]["gpu_ratio"], 0.25, places=2)
        self.assertEqual(by_name["a:7b"]["size"], 8 * 1024 ** 3)


class TestPortableRules(unittest.TestCase):
    def test_portable_refuses_to_start_services(self) -> None:
        result = actions.load_service("startable")
        self.assertFalse(result["ok"])
        self.assertIn("打包版", result["message"])

    def test_env_report_skips_self_only_components(self) -> None:
        report = envcheck.report()
        keys = {item["key"] for item in report["items"]}
        self.assertNotIn("workbench", keys)
        self.assertNotIn("vcclient", keys)
        self.assertEqual(report["summary"]["total"], len(report["items"]))

    def test_default_model_never_hardcodes_gemma(self) -> None:
        """打包档不许把自用模型名当成默认值（陌生机器上必然失败）。"""
        self.assertNotEqual(actions._pick_default_model(), "gemma4:long")

    def test_default_model_comes_from_stub_tags(self) -> None:
        """打包档应当拿到 /api/tags 里第一个非 embedding 模型。"""
        self.assertEqual(actions._pick_default_model(), "stub:7b")

    def test_vision_hint_prefers_vision_named_model(self) -> None:
        self.assertEqual(actions.pick_model(("vision", "vl", "llava")), "stub:7b")


class TestLoadable(unittest.TestCase):
    """卡片点下去到底该"加载"还是直接"打开界面"。"""

    def _by_key(self, payload: dict, key: str) -> dict:
        return next(s for s in payload["services"] if s["key"] == key)

    def test_flags(self) -> None:
        payload = console_server.status_payload()
        self.assertFalse(self._by_key(payload, "stub")["loadable"])         # 无 start → 点卡片直接开界面
        self.assertFalse(self._by_key(payload, "startable")["loadable"])    # 打包档不许拉起进程
        self.assertTrue(self._by_key(payload, "startable")["unloadable"])

    def test_remote_service_cannot_be_loaded_or_unloaded(self) -> None:
        remote = {"key": "custom-9", "host": "192.168.1.9", "port": 8642, "start": None}
        self.assertFalse(console_server._can_load(remote))
        self.assertFalse(console_server._can_unload(remote))
        remote_ollama = {"key": "ollama", "host": "192.168.1.9", "port": 11434}
        self.assertTrue(console_server._can_load(remote_ollama))
        self.assertTrue(console_server._can_unload(remote_ollama))


class TestCustomServices(unittest.TestCase):
    def test_parse_url_into_service_entry(self) -> None:
        items = config._custom_services([
            {"name": "我的 agent", "url": "http://192.168.1.9:8642"},
            {"name": "坏条目"},
            "不是对象",
        ])
        self.assertEqual(len(items), 1)
        entry = items[0]
        self.assertEqual(entry["host"], "192.168.1.9")
        self.assertEqual(entry["port"], 8642)
        self.assertTrue(entry["custom"])
        self.assertEqual(entry["ui"], "http://192.168.1.9:8642")

    def test_preset_fills_health_icon_and_role(self) -> None:
        entry = config._custom_services([
            {"name": "我的 ComfyUI", "type": "comfyui", "url": "http://127.0.0.1:8188"},
        ])[0]
        self.assertEqual(entry["health"], "/system_stats")
        self.assertEqual(entry["icon"], "🎨")
        self.assertEqual(entry["role"], "ComfyUI")

    def test_start_command_becomes_spawn_spec(self) -> None:
        entry = config._custom_services([
            {"name": "工作台", "url": "http://127.0.0.1:8642",
             "start": r"D:\AI\agent\start.bat", "cwd": r"D:\AI\agent"},
        ])[0]
        self.assertEqual(entry["start"]["kind"], "spawn")
        self.assertEqual(entry["start"]["cwd"], r"D:\AI\agent")

    def test_save_and_delete_roundtrip(self) -> None:
        saved = console_server._save_custom_service({"name": "演示用", "url": "127.0.0.1:9999"})
        self.assertTrue(saved["ok"])
        data = json.loads(_SETTINGS.read_text(encoding="utf-8"))
        self.assertEqual(data["services"][0]["url"], "http://127.0.0.1:9999")
        removed = console_server._delete_custom_service({"name": "演示用"})
        self.assertTrue(removed["ok"])
        data = json.loads(_SETTINGS.read_text(encoding="utf-8"))
        self.assertNotIn("services", data)

    def test_save_keeps_optional_fields(self) -> None:
        saved = console_server._save_custom_service({
            "name": "带启动", "url": "http://127.0.0.1:8642",
            "type": "generic", "health": "/api/health",
            "start": r"D:\x\run.bat", "cwd": r"D:\x",
        })
        self.assertTrue(saved["ok"])
        data = json.loads(_SETTINGS.read_text(encoding="utf-8"))
        entry = data["services"][0]
        self.assertEqual(entry["health"], "/api/health")
        self.assertEqual(entry["start"], r"D:\x\run.bat")
        console_server._delete_custom_service({"name": "带启动"})

    def test_rejects_bad_input(self) -> None:
        self.assertFalse(console_server._save_custom_service({"name": "", "url": "http://x"})["ok"])
        self.assertFalse(console_server._save_custom_service({"name": "x", "url": "ftp://x"})["ok"])


class TestPortableCustomStart(unittest.TestCase):
    """用户自己配的启动命令，在打包档也要照办（内置服务才拦）。"""

    def test_custom_with_start_is_loadable_in_portable(self) -> None:
        service = {"key": "custom-1", "host": "127.0.0.1", "port": 8642, "custom": True}
        definition = dict(service, start={"kind": "spawn", "path": r"D:\x\run.bat"})
        console_server.config.SERVICE_BY_KEY["custom-1"] = definition
        try:
            self.assertTrue(console_server._can_load(service))
        finally:
            console_server.config.SERVICE_BY_KEY.pop("custom-1", None)

    def test_builtin_still_blocked_in_portable(self) -> None:
        service = {"key": "startable", "host": "127.0.0.1", "port": 39271}
        self.assertFalse(console_server._can_load(service))


class TestDuplicateAccounting(unittest.TestCase):
    def test_second_card_with_same_pid_reports_shared(self) -> None:
        service = {"key": "ollama", "port": 1, "models": []}
        claimed: set[int] = set()
        first = actions.service_usage(service, {}, [], pid=4321, claimed=claimed)
        second = actions.service_usage({"key": "custom-1", "port": 1}, {}, [], pid=4321, claimed=claimed)
        self.assertFalse(first.get("shared", False))
        self.assertTrue(second["shared"])
        self.assertEqual(second["vram_bytes"], 0)


class TestUserPresets(unittest.TestCase):
    """settings.json 里的 presets 要能新增类型、也能逐字段覆盖内置类型。"""

    def tearDown(self) -> None:
        profile.set_value("presets", None)
        config._apply_user_presets()
        config.SERVICE_PRESETS.pop("myagent", None)

    def test_add_new_preset(self) -> None:
        profile.set_value("presets", {"myagent": {"label": "我的 Agent", "port": 8642,
                                                  "health": "/api/health", "icon": "🤖"}})
        config._apply_user_presets()
        preset = config.SERVICE_PRESETS.get("myagent")
        self.assertIsNotNone(preset)
        self.assertEqual(preset["port"], 8642)
        self.assertEqual(preset["icon"], "🤖")

    def test_override_builtin_keeps_other_fields(self) -> None:
        profile.set_value("presets", {"comfyui": {"health": "/custom/health"}})
        config._apply_user_presets()
        preset = config.SERVICE_PRESETS["comfyui"]
        self.assertEqual(preset["health"], "/custom/health")
        self.assertEqual(preset["port"], 8188)      # 没写的字段沿用内置
        self.assertEqual(preset["label"], "ComfyUI")

    def test_custom_service_uses_user_preset(self) -> None:
        profile.set_value("presets", {"myagent": {"label": "我的 Agent", "port": 8642,
                                                  "health": "/api/health", "icon": "🤖"}})
        config._apply_user_presets()
        entry = config._custom_services([
            {"name": "我的 Agent", "type": "myagent", "url": "http://127.0.0.1:8642"},
        ])[0]
        self.assertEqual(entry["health"], "/api/health")
        self.assertEqual(entry["icon"], "🤖")
        self.assertEqual(entry["role"], "我的 Agent")

    """停用 = 控制台不再碰它；启用后恢复。"""
class TestDisable(unittest.TestCase):
    """停用 = 控制台不再碰它；启用后恢复。"""

    def tearDown(self) -> None:
        console_server._set_disabled("startable", False)

    def test_disable_blocks_load_and_shows_in_status(self) -> None:
        result = console_server._set_disabled("startable", True)
        self.assertTrue(result["ok"])
        payload = console_server.status_payload()
        entry = next(s for s in payload["services"] if s["key"] == "startable")
        self.assertTrue(entry["disabled"])
        self.assertFalse(entry["loadable"])
        refused = actions.load_service("startable")
        self.assertFalse(refused["ok"])
        self.assertIn("已停用", refused["message"])

    def test_enable_restores(self) -> None:
        console_server._set_disabled("startable", True)
        console_server._set_disabled("startable", False)
        payload = console_server.status_payload()
        entry = next(s for s in payload["services"] if s["key"] == "startable")
        self.assertFalse(entry["disabled"])

    def test_ollama_cannot_be_disabled(self) -> None:
        # SERVICES 里的 ollama 是桩：没有 start 也不是 custom
        result = console_server._set_disabled("ollama", True)
        self.assertFalse(result["ok"])


class TestGallery(unittest.TestCase):
    def test_pagination_and_order(self) -> None:
        out = Path(profile.get("comfyui_output"))
        for index in range(5):
            (out / f"img{index}.png").write_bytes(b"x")
        first = imagegen.gallery(2, 0)
        second = imagegen.gallery(2, 2)
        self.assertEqual(len(first), 2)
        self.assertEqual(len(second), 2)
        names = [Path(item["name"]).stem for item in first + second]
        self.assertEqual(len(set(names)), 4)

    def test_limit_is_not_silently_capped_at_60(self) -> None:
        out = Path(profile.get("comfyui_output"))
        for index in range(5, 70):
            (out / f"img{index}.png").write_bytes(b"x")
        on_disk = len(list(out.glob("*.png")))
        self.assertGreater(on_disk, 60)
        self.assertEqual(len(imagegen.gallery(2000, 0)), on_disk)


if __name__ == "__main__":
    unittest.main(verbosity=2)



