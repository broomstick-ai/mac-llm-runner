"""Tests that need no model, no engine and no network."""
import json
import os
import sys
import tempfile
import unittest

os.environ["MLR_HOME"] = tempfile.mkdtemp()
os.environ["MRM_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mlr import bench, checks, config, models, server, tasks  # noqa: E402


def fake_model(name, gb_tenths=1, used=0.0):
    d = models.MODELS / name.replace("/", "--")
    d.mkdir(parents=True, exist_ok=True)
    (d / "model.safetensors").write_bytes(b"0" * int(gb_tenths * 1e8))
    (d / ".done").write_text("x")
    (d / ".used").write_text(str(used))
    return d


class T(unittest.TestCase):
    def setUp(self):
        import shutil
        shutil.rmtree(models.MODELS, ignore_errors=True)
        (config.HOME / "config.json").unlink(missing_ok=True)
        c = tasks._db()
        c.execute("DELETE FROM tasks")
        c.close()
        (config.HOME / "run").mkdir(parents=True, exist_ok=True)
        server.STATE.unlink(missing_ok=True)
        tasks.kick = lambda: None  # never start a real worker in tests

    def test_config_round_trip(self):
        config.set_value("max_disk_gb", "250")
        config.set_value("auto_delete", "on")
        config.set_value("alias.q", "org/repo")
        cfg = config.load()
        self.assertEqual((cfg["max_disk_gb"], cfg["auto_delete"], cfg["aliases"]["q"]), (250, True, "org/repo"))
        self.assertEqual(models.resolve("q")[0], "org/repo")
        with self.assertRaises(SystemExit):
            config.set_value("no_such_setting", "1")

    def test_safe_defaults(self):
        cfg = config.DEFAULTS
        for k in ("auto_bench", "auto_download", "auto_delete", "allow_metered", "share_results", "show_uncensored"):
            self.assertFalse(cfg[k], k)

    def test_disk_limit_refuses_unless_auto_delete(self):
        fake_model("a/old", 3, used=1)
        fake_model("a/new", 3, used=2)
        config.set_value("max_disk_gb", "1")
        with self.assertRaises(SystemExit):
            models.make_room(0.6, config.load())
        self.assertEqual(len(models.local()), 2)
        config.set_value("auto_delete", "on")
        (models.MODELS / "a--old" / ".pinned").write_text("")
        models.make_room(0.6, config.load())               # deletes the unpinned one, although it is newer
        self.assertEqual([m["name"] for m in models.local()], ["a/old"])

    def test_uncensored_names_are_recognised(self):
        self.assertTrue(models.UNCENSORED.search("org/Model-27B-abliterated-4bit"))
        self.assertFalse(models.UNCENSORED.search("mlx-community/Qwen3.5-4B-4bit"))

    def test_queue_order(self):
        tasks.add("ask", "m/a", {"messages": []}, 5, "mlx-lm")
        tasks.add("ask", "m/b", {"messages": []}, 5, "mlx-lm")
        tasks.add("ask", "m/a", {"messages": []}, 5, "mlx-lm")
        tasks.add("ask", "m/c", {"messages": []}, 9, "mlx-lm")
        c = tasks._db()
        g = tasks._next_group(c)
        self.assertEqual([t["model"] for t in g], ["m/c"])                       # highest priority first
        c.execute("UPDATE tasks SET state='done' WHERE model='m/c'")
        self.assertEqual([t["model"] for t in tasks._next_group(c)], ["m/a", "m/a"])  # one model's tasks together
        server.STATE.write_text(json.dumps({"pid": os.getpid(), "phase": "ready", "model": "m/b", "engine": "mlx-lm", "pinned": False, "streams": 8}))
        self.assertEqual([t["model"] for t in tasks._next_group(c)], ["m/b"])    # the loaded model goes first
        server.STATE.write_text(json.dumps({"pid": os.getpid(), "phase": "ready", "model": "m/z", "engine": "mlx-lm", "pinned": True, "streams": 8}))
        self.assertEqual(tasks._next_group(c), [])                               # `mlr serve` holds another model
        c.close()

    def test_checks_are_well_formed(self):
        self.assertEqual((len(checks.CODING), len(checks.HARD), len(checks.JSON)), (24, 13, 6))
        ok = "def merge_intervals(x):\n    out=[]\n    for a,b in sorted(x):\n        if out and a<=out[-1][1]: out[-1][1]=max(out[-1][1],b)\n        else: out.append([a,b])\n    return out"
        test = dict((n, t) for n, _, t in checks.CODING)["merge_intervals"]
        self.assertTrue(bench._run_code("```python\n" + ok + "\n```", test))
        self.assertFalse(bench._run_code("def merge_intervals(x): return x", test))

    def test_results_table(self):
        bench.RESULTS.mkdir(parents=True, exist_ok=True)
        bench.result_path("m/a", "mlx-lm").write_text(json.dumps({"model": "m/a", "engine": "mlx-lm", "tok_s_single": 10, "tok_s_peak": 80, "peak_streams": 16,
                                                                 "sweep": [{"streams": 16, "tok_s": 80, "memory_gb": 9, "ok": 16}]}))
        self.assertIn("m/a", bench.table(bench.load_all()))


if __name__ == "__main__":
    unittest.main()
