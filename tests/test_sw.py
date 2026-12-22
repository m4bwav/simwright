import json, math, os, pathlib, random, shutil, subprocess, sys, tempfile, time, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "simwright" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import sw  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def cli(*args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


class Known(unittest.TestCase):
    def test_published_values(self):
        for name, args, want in [("queue_wait", dict(lam=.5, mu=1), 1), ("queue_wait", dict(lam=1.5, mu=1, c=2), 1.285714), ("queue_length", dict(lam=2, mu=1, c=3), .888889),
                                 ("logistic", dict(r=.5, k=1000, n0=10, t=10), 599.8596), ("sir_final", dict(r0=2), .796812), ("lotka_period", dict(a=2 / 3, g=1), 7.695299),
                                 ("lotka_v", dict(a=2 / 3, b=4 / 3, g=1, d=1, x=1, y=1), 2.333333), ("extinct", dict(b=1, d=.5, n0=3), .125)]:
            self.assertAlmostEqual(sw.known_value(name, args), want, places=4, msg=name)

    def test_unstable_queue_refused(self):
        with self.assertRaises(sw.Bad):
            sw.known_value("queue_wait", dict(lam=2, mu=1))


class Expressions(unittest.TestCase):
    def test_values(self):
        self.assertTrue(sw.evaluate("a >= 3 and not b", {"a": 3, "b": 0}))
        self.assertEqual(sw.evaluate("2*a - 1", {"a": 3}), 5)

    def test_code_refused(self):
        for bad in ("__import__('os')", "a.b", "[1]", "(lambda: 1)()"):
            with self.assertRaises(sw.Bad):
                sw.evaluate(bad, {"a": 1})


class Ledger(unittest.TestCase):
    LED = {"stock": "food", "in": ["got"], "out": ["ate"], "start": 10}

    def rows(self, leaks=()):
        food, out = 10.0, []
        for i in range(1, 21):
            food += 3 - 2 + dict(leaks).get(i, 0)
            out.append({"day": str(i), "food": str(food), "got": "3", "ate": "2"})
        return out

    def test_clean(self):
        self.assertEqual(sw.balance(self.rows(), self.LED), [])

    def test_names_the_step(self):
        self.assertEqual(sw.balance(self.rows([(7, 5)]), self.LED), [{"row": 7, "day": "7", "gap": 5.0}])

    def test_leak_that_cancels_is_still_found(self):
        self.assertEqual([b["row"] for b in sw.balance(self.rows([(7, 5), (12, -5)]), self.LED)], [7, 12])

    def test_first_row_checked_only_with_a_start(self):
        led = {k: v for k, v in self.LED.items() if k != "start"}
        self.assertEqual(sw.balance(self.rows([(1, 5)]), led), [])
        self.assertEqual(len(sw.balance(self.rows([(1, 5)]), self.LED)), 1)


class Templates(unittest.TestCase):
    def test_each_kind_passes_its_own_checks(self):
        for kind in ("agents", "flows", "events"):
            with self.subTest(kind), tempfile.TemporaryDirectory() as t:
                self.assertEqual(cli("new", t, "--kind", kind)[0], 0)
                code, out, err = cli("check", pathlib.Path(t) / "trust.json")
                self.assertEqual(code, 0, out + err)
                self.assertIn("PASSED THE CHECKS LISTED", out)
                self.assertEqual(cli("new", t, "--kind", kind)[0], 2, "must not overwrite")


class Planted(unittest.TestCase):
    """The faults the plugin exists for."""

    def check(self, folder, **spec):
        with tempfile.TemporaryDirectory() as t:
            p = FIX / folder / "_trust_test.json"
            p.write_text(json.dumps({"question": "q", "seeds": 20, **spec}))
            try:
                code, out, err = cli("check", p, "--out", t)
                rep = json.loads((pathlib.Path(t) / "report.json").read_text(encoding="utf-8")) if code != 2 else {}
            finally:
                p.unlink()
        return code, rep, err

    def test_step_that_flips_the_answer(self):
        code, rep, _ = self.check("dt", run="python fishery.py --dt {dt} --years 60 --harvest {h} --floor {seed}", params={"h": .3}, first_seed=140, metric="fish", holds="survives == 1", steps=[{"param": "dt", "value": 1.0}])
        self.assertEqual((code, rep["failed"]), (1, ["step"]))
        self.assertIn("UNRELIABLE", rep["checks"]["step"]["says"])
        self.assertGreater(rep["result_at_smaller_step"]["arms"]["null"]["holds"], .99)

    def test_leak_is_named(self):
        code, rep, _ = self.check("leak", run="python colony.py --seed {seed}", metric="survivors", trace_args=["--trace", "{trace}"],
                                  ledgers=[{"stock": "store", "in": ["harvested"], "out": ["eaten", "spoiled"], "start": 120}])
        self.assertEqual((code, rep["failed"]), (1, ["ledger"]))
        self.assertEqual(rep["checks"]["ledger"]["leaks"][0]["first"], {"row": 51, "day": "51", "gap": 24.0})

    def test_lucky_seed_is_a_tie(self):
        code, rep, _ = self.check("seed", run="python outbreak.py --policy {arm} --seed {seed}", arms=["A", "B"], metric="infected", better="lower", steps="a step is a day", ledgers="no stock")
        self.assertEqual(code, 0)
        self.assertEqual(len(rep["result"]["ties"]), 1)

    def test_too_few_seeds(self):
        code, rep, _ = self.check("seed", run="python outbreak.py --policy A --seed {seed}", metric="infected", seeds=3)
        self.assertEqual((code, rep["failed"]), (1, ["seeds"]))

    def test_refusals(self):
        for spec, word in [(dict(run="python outbreak.py", metric="infected"), "seed"), (dict(run="python outbreak.py --seed {seed}", metric="nope"), "nope"),
                           (dict(run="python outbreak.py --seed {seed}", metric="infected", steps=[{"param": "dt", "value": 1}]), "dt"),
                           (dict(run="python outbreak.py --seed {seed}", metric="infected", ledger=[]), "unknown")]:
            code, _, err = self.check("seed", **spec)
            self.assertEqual(code, 2, err)
            self.assertIn(word, err)

    def test_incomplete_is_said(self):
        code, rep, _ = self.check("seed", run="python outbreak.py --policy A --seed {seed}", metric="infected")
        self.assertEqual((code, rep["verdict"]), (0, "CHECKS INCOMPLETE"))


class Critic(unittest.TestCase):
    """One test per fault an independent review found in the first version."""

    HEAD = "import sys,random,json\nseed=int(sys.argv[1]); dt=float(sys.argv[2]) if len(sys.argv)>2 else 1\nrng=random.Random(seed)\n"
    DT = [{"param": "dt", "value": 1.0}]

    def go(self, body, args="{seed} {dt}", verb=("check",), head=HEAD, **spec):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "m.py").write_text(head + body)
            (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python m.py " + args, "metric": "x", **spec}))
            code, out, err = cli(verb[0], t / "trust.json", *verb[1:])
            rep = json.loads((t / "report.json").read_text(encoding="utf-8")) if (t / "report.json").exists() else {}
        self.assertNotIn("Traceback", err)
        return code, rep, out + err

    def test_collapsing_claim_fails_the_step(self):
        code, rep, _ = self.go("print(json.dumps({'x':50+dt/100,'ok':int(seed<29 and dt==1)}))", holds="ok == 1", steps=self.DT)
        self.assertEqual((code, rep["failed"]), (1, ["step"]))

    def test_partial_collapse_fails_the_step(self):
        rep = self.go("print(json.dumps({'x':50+dt/100,'ok':int(dt==1 or seed>5)}))", holds="ok == 1", steps=self.DT)[1]
        self.assertEqual(rep["failed"], ["step"])

    def test_paired_shift_is_not_hidden_by_noise(self):
        rep = self.go("print(json.dumps({'x':117+rng.gauss(0,60)-(30 if dt<1 else 0)}))", steps=self.DT)[1]
        self.assertEqual(rep["failed"], ["step"])

    def test_step_given_twice_is_refused(self):
        self.assertEqual(self.go("print(json.dumps({'x':dt}))", steps=self.DT, params={"dt": .25})[0], 2)

    def test_ignored_step_is_flagged(self):
        body = "print(json.dumps({'x':rng.random()}))"
        self.assertEqual(self.go(body, steps=self.DT)[1]["failed"], ["step"])
        self.assertEqual(self.go(body, steps=[{"param": "dt", "value": 1.0, "same_ok": "events only"}])[0], 0)

    def test_nan_and_crash_are_refused(self):
        self.assertEqual(self.go("print(json.dumps({'x':float('nan') if seed>5 else 1}))", "{seed}")[0], 2)
        self.assertEqual(self.go("print(json.dumps({'x':1})); sys.exit(3)", "{seed}")[0], 2)

    def test_one_seed_is_not_enough(self):
        self.assertEqual(self.go("print(json.dumps({'x':rng.random()}))", "{seed}", ("check", "--seeds", "1"))[1]["failed"], ["seeds"])

    def test_yardstick_stays_the_same(self):
        body = "a=sys.argv[3]; print(json.dumps({'x':(100 if a=='A' else 90)+dt/100,'ok':int(not(a=='A' and dt<1 and seed==3))}))"
        code, _, out = self.go(body, "{seed} {dt} {arm}", arms=["A", "B"], holds="ok == 1", steps=self.DT)
        self.assertEqual(code, 0, out)

    def test_equal_arms_rarely_flip(self):
        rng, spec, flips = random.Random(5), {"metric": "x"}, 0
        for _ in range(200):
            v = [sw.verdict({a: [{"x": rng.gauss(0, 1)} for _ in range(30)] for a in "ABCDEFGH"}, spec) for _ in range(2)]
            flips += any("best goes" in w for w in sw.differs(v[0], v[1], spec, means=False))
        self.assertLess(flips, 16)

    def test_leak_only_on_a_later_seed(self):
        head = "import sys,json\nseed=int(sys.argv[1])\n"
        body = ("f=10\nw=open(sys.argv[2],'w') if len(sys.argv)>2 else None\nif w: w.write('t,f,i\\n')\nfor k in range(9):\n"
                " f+=1+(seed==17 and k==4)\n if w: w.write(f'{k},{f},1\\n')\nprint(json.dumps({'x':f}))")
        code, _, out = self.go(body, "{seed}", head=head, trace_args=["{trace}"], ledgers=[{"stock": "f", "in": ["i"]}])
        self.assertEqual(code, 1, out)
        self.assertIn("seed 17: f is off by +1 first at row 5", out)

    def test_missing_start_is_said(self):
        head = "import sys,json\n"
        body = "if len(sys.argv)>2: open(sys.argv[2],'w').write('t,f\\n1,5\\n2,5\\n')\nprint(json.dumps({'x':1}))"
        self.assertIn("row 1 not checked", self.go(body, "{seed}", head=head, trace_args=["{trace}"], ledgers=[{"stock": "f"}])[2])

    def test_slow_leak_on_a_large_stock(self):
        rows = [{"t": str(i), "f": str(1e9 + 900 * i)} for i in range(1, 1001)]
        self.assertIn("running total", sw.balance(rows, {"stock": "f", "start": 1e9})[0]["why"])

    def test_rounded_trace_is_not_a_slow_leak(self):
        led = {"stock": "f", "in": ["a"], "out": ["b"], "start": 1}

        def trace(seed, leak):
            rng, f, rows = random.Random(seed), 1.0, []
            for i in range(400):
                a, b = rng.random() * 0.01, rng.random() * 0.01
                f += a - b + leak
                rows.append({"t": str(i), "f": f"{f:.6f}", "a": f"{a:.6f}", "b": f"{b:.6f}"})
            return rows
        for seed in range(20):
            self.assertEqual(sw.balance(trace(seed, 0), led), [])
            self.assertTrue(sw.balance(trace(seed, 5e-7), led))

    def test_slow_leak_beside_whole_number_flows(self):
        rows = [{"t": str(i), "f": repr(1000 - 0.0009 * i), "a": "1.0", "b": "1.0"} for i in range(1, 10001)]
        self.assertTrue(sw.balance(rows, {"stock": "f", "in": ["a"], "out": ["b"], "start": 1000}))

    def test_rounding_with_seven_places_or_an_exponent(self):
        for size, places in ((0.01, 7), (0.00009, 6)):
            for seed in range(20):
                rng, f, rows = random.Random(seed), 1.0, []
                for i in range(2000):
                    a, b = rng.random() * size, rng.random() * size
                    f += a - b
                    rows.append({"t": str(i), **{k: str(round(v, places)) for k, v in (("f", f), ("a", a), ("b", b))}})
                self.assertEqual(sw.balance(rows, {"stock": "f", "in": ["a"], "out": ["b"], "start": 1}), [])

    def test_float_noise_is_not_a_leak(self):
        rng, f, rows = random.Random(1), 1000.0, []
        for i in range(20000):
            a, b = rng.random() * 50, rng.random() * 50
            f += a
            f -= b
            rows.append({"t": str(i), "f": repr(f), "a": repr(a), "b": repr(b)})
        self.assertEqual(sw.balance(rows, {"stock": "f", "in": ["a"], "out": ["b"], "start": 1000}), [])

    def test_nan_stock_does_not_balance(self):
        self.assertTrue(sw.balance([{"t": "1", "f": "nan"}], {"stock": "f", "start": 1}))

    def test_better_is_checked(self):
        self.assertEqual(self.go("print(json.dumps({'x':1}))", "{seed}", better="Lower")[0], 2)

    def test_noisy_known_answer_does_not_pass(self):
        rep = self.go("print(json.dumps({'x':rng.gauss(1,20)}))", "{seed}", known=[{"metric": "x", "value": 1, "source": "test"}])[1]
        self.assertEqual(rep["failed"], ["known"])

    def test_lucky_sweep_winner_is_dropped(self):
        body = "q=int(sys.argv[2]); print(json.dumps({'x':(99.7 if seed<1000 else 10) if q==3 else 49.7}))"
        out = self.go(body, "{seed} {q}", ("sweep", "--set", "q=1,2,3"), params={"q": 1})[2]
        self.assertIn("looked best first", out)
        self.assertNotIn("pick {'q': 3}", out)

    def test_largest_looks_past_five(self):
        body = "q=int(sys.argv[2]); print(json.dumps({'x':1 if seed<1000 or q<6 else 0}))"
        grid = "q=" + ",".join(map(str, range(1, 13)))
        out = self.go(body, "{seed} {q}", ("sweep", "--set", grid, "--largest", "q", "--seeds", "5"), params={"q": 1}, holds="x == 1")[2]
        self.assertIn("pick {'q': 5}", out)

    def test_bad_arithmetic_is_exit_2(self):
        self.assertEqual(self.go("print(json.dumps({'x':0}))", "{seed}", holds="1/x > 0")[0], 2)
        for args in (["logistic", "r=1", "k=1", "n0=0", "t=1"], ["queue_busy", "lam=5", "mu=1"], ["queue_wait", "lam=-1", "mu=1"], ["queue_wait", "lam"]):
            code, _, err = cli("known", *args)
            self.assertEqual(code, 2, args)
            self.assertNotIn("Traceback", err)


class Started(unittest.TestCase):
    """The model is any program, named the way its author would name it."""

    def folder(self, t, body):
        """A model that is started through a program of its own: a .cmd on Windows, a script with a #! line elsewhere."""
        t = pathlib.Path(t) / "my model"
        (t / "bin").mkdir(parents=True)
        (t / "bin" / "m.py").write_text(body)
        if os.name == "nt":
            (t / "bin" / "model.cmd").write_text(f'@"{sys.executable}" "%~dp0m.py" %*\n')
        else:
            (t / "bin" / "model").write_text(f'#!/bin/sh\n"{sys.executable}" "$(dirname "$0")/m.py" "$@"\n')
            (t / "bin" / "model").chmod(0o755)
        return t

    def check(self, t, run, **spec):
        (t / "trust.json").write_text(json.dumps({"question": "q", "run": run, "metric": "x", "seeds": 20, **spec}))
        began = time.time()
        code, out, err = cli("check", t / "trust.json")
        self.assertNotIn("Traceback", err)
        return code, out + err, time.time() - began

    def test_program_beside_the_trust_file(self):
        ways = ["bin/model {seed}", "./bin/model {seed}", ["bin/model", "{seed}"]]
        if os.name == "nt":
            ways += ["bin\\model {seed}", "bin\\model.cmd {seed}", ".\\bin\\model.cmd {seed}", "bin/model.cmd {seed}", ["bin\\model.cmd", "{seed}"]]
        with tempfile.TemporaryDirectory() as t:
            t = self.folder(t, "import sys, random\nprint('{\"x\": %f}' % random.Random(sys.argv[1]).random())")
            exact = t / "bin" / ("model.cmd" if os.name == "nt" else "model")
            for run in ways + [f'"{exact}" {{seed}}', f'"{exact.as_posix()}" {{seed}}']:
                with self.subTest(run):
                    code, out, _ = self.check(t, run)
                    self.assertEqual(code, 0, out)

    def test_what_cannot_start_is_exit_2(self):
        with tempfile.TemporaryDirectory() as t:
            t = self.folder(t, "")
            for run in ("bin/m.py {seed}", "nothere {seed}", "bin/nothere {seed}", "'open {seed}"):
                with self.subTest(run):
                    code, out, _ = self.check(t, run)
                    self.assertEqual(code, 2, out)
                    self.assertIn("cannot", out)

    def test_endless_model_is_stopped_with_its_children(self):
        with tempfile.TemporaryDirectory() as t:
            t = self.folder(t, "import pathlib, time\np = pathlib.Path(__file__).with_name('beat')\nwhile True:\n    p.write_text(str(time.time()))\n    time.sleep(.05)")
            code, out, took = self.check(t, "bin/model {seed}", timeout=2)
            self.assertEqual(code, 2, out)
            self.assertIn("ran past 2 s", out)
            self.assertLess(took, 20)
            time.sleep(.5)
            last = (t / "bin" / "beat").read_text()
            time.sleep(.5)
            self.assertEqual((t / "bin" / "beat").read_text(), last, "the model is still running")


@unittest.skipUnless(shutil.which("node"), "needs node")
class JavaScript(unittest.TestCase):
    """The flows template written in JavaScript, under the template's own checks."""

    def check(self, fault=None, **over):
        spec = json.loads((ROOT / "skills/simwright/templates/flows/trust.json").read_text(encoding="utf-8"))
        spec.update(run=spec["run"].replace("python model.py", "node model.mjs") + (f" --fault {fault}" if fault else ""), files=["model.mjs"], **over)
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            shutil.copy(FIX / "js" / "model.mjs", t)
            (t / "trust.json").write_text(json.dumps(spec))
            code, out, err = cli("check", t / "trust.json")
            rep = json.loads((t / "report.json").read_text(encoding="utf-8")) if code != 2 else {}
        self.assertNotIn("Traceback", err)
        return code, rep, out + err

    def test_passes_the_checks_the_python_one_passes(self):
        code, rep, out = self.check()
        self.assertEqual(code, 0, out)
        self.assertEqual(set(rep["not_run"]), {"order"})
        self.assertIn("model.mjs", rep["files"])

    def test_same_numbers_as_python_without_noise(self):
        got = []
        for run in ([shutil.which("node"), str(FIX / "js" / "model.mjs")], [sys.executable, str(ROOT / "skills/simwright/templates/flows/model.py")]):
            got.append(json.loads(subprocess.run([*run, "--noise", "0"], capture_output=True, text=True).stdout)["fish"])
        self.assertAlmostEqual(*got, places=4)

    def test_faults_are_found(self):
        for fault, failed in (("leak", "ledger"), ("unseeded", "repeat")):
            with self.subTest(fault):
                code, rep, out = self.check(fault)
                self.assertEqual(code, 1, out)
                self.assertIn(failed, rep["failed"])

    def test_nan_and_infinity_in_a_trace_break_the_row_rule(self):
        for fault in ("nan", "infinity"):
            with self.subTest(fault):
                code, rep, out = self.check(fault, ledgers="only the row rules here")
                self.assertEqual((code, rep.get("failed")), (1, ["always"]), out)
                self.assertIn("breaks at row 7", rep["checks"]["always"]["says"])

    def test_nan_printed_as_null(self):
        code, _, out = self.check("null")
        self.assertEqual(code, 2)
        self.assertIn("null", out)
        code, _, out = self.check("nullstore")
        self.assertEqual(code, 0, out)
        self.assertIn("Printed as null", out)

    def test_decimal_comma_is_named(self):
        code, _, out = self.check("comma")
        self.assertEqual(code, 2)
        self.assertIn("decimal comma", out)


class Shape(unittest.TestCase):
    """A trust file of the wrong shape is exit 2 with the reason, never a crash that looks like a failed check."""

    def test_refused_with_a_reason(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "m.py").write_text("print('{\"x\": 1}')")
            for bad, word in (({"steps": {"param": "dt", "value": 1}}, "steps"), ({"steps": [{"param": "dt"}]}, "value"), ({"ledgers": ["food"]}, "stock"),
                              ({"extremes": [{"set": {}}]}, "expect"), ({"arms": "A"}, "arms"), ({"always": "store >= 0"}, "list of rules"), ({"run": []}, "run"),
                              ({"seeds": "many"}, "whole number"), ({"seeds": 0}, "1 or more"), ({"tol": "5%"}, "number"), ({"params": ["x"]}, "object")):
                with self.subTest(bad):
                    (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python m.py {seed}", "metric": "x", **bad}))
                    code, out, err = cli("check", t / "trust.json")
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(word, err)
                    self.assertNotIn("Traceback", err)

    def test_a_reason_is_not_a_rule(self):
        for text in ("a step is a day", "nothing is negative", "no stock", "rows hold text -> no rule"):
            self.assertFalse(sw.is_rule(text), text)
        for text in ("store >= 0", "food == 1", "a > 0 and b < 3"):
            self.assertTrue(sw.is_rule(text), text)


class Sweep(unittest.TestCase):
    def test_every_template_can_be_swept(self):
        for kind, grid in (("agents", None), ("flows", "harvest=0.2,0.3"), ("events", "arrive=0.3,0.5")):
            with self.subTest(kind), tempfile.TemporaryDirectory() as t:
                self.assertEqual(cli("new", t, "--kind", kind)[0], 0)
                spec = json.loads((pathlib.Path(t) / "trust.json").read_text(encoding="utf-8"))
                grid = grid or "{}={}".format(*next(iter(spec["params"].items())))
                code, out, err = cli("sweep", pathlib.Path(t) / "trust.json", "--set", grid, "--seeds", "5")
                self.assertEqual(code, 0, out + err)
                self.assertIn("pick {", out)

    def test_largest_that_holds_on_fresh_seeds(self):
        with tempfile.TemporaryDirectory() as t:
            (pathlib.Path(t) / "m.py").write_text("import sys,random,json\nq,s=float(sys.argv[1]),sys.argv[2]\nprint(json.dumps({'left':100-q+random.Random(s).gauss(0,5)}))")
            (pathlib.Path(t) / "trust.json").write_text(json.dumps(dict(question="q", run="python m.py {q} {seed}", metric="left", holds="left > 0", params={"q": 1})))
            code, out, err = cli("sweep", pathlib.Path(t) / "trust.json", "--set", "q=50,80,100,110", "--largest", "q")
            self.assertEqual(code, 0, err)
            self.assertIn("pick {'q': 80}", out)
            self.assertEqual(cli("sweep", pathlib.Path(t) / "trust.json", "--set", "q=100,110", "--largest", "q")[0], 1)

    def feed(self, t, **spec):
        """A herd that lives on what is in store: `arm` or `store` units, `seeds` animals."""
        (pathlib.Path(t) / "m.py").write_text(
            "import sys,random,json\nstore,herd,s=float(sys.argv[1]),int(sys.argv[2]),sys.argv[3]\n"
            "days=store/herd+random.Random(s).gauss(0,.2)\n"
            "print(json.dumps({'days':days,'died_on':None if days>=14 else days}))")
        full = dict(question="q", run="python m.py {store} {seeds} {seed}", metric="days", holds="days >= 14", params={"store": 200, "seeds": 10}, **spec)
        (pathlib.Path(t) / "trust.json").write_text(json.dumps(full))
        return pathlib.Path(t) / "trust.json"

    def test_smallest_that_holds_on_fresh_seeds(self):
        with tempfile.TemporaryDirectory() as t:
            spec = self.feed(t)
            code, out, err = cli("sweep", spec, "--set", "store=100,130,150,200", "--smallest", "store")
            self.assertEqual(code, 0, err)
            self.assertIn("pick {'store': 150}", out)
            self.assertEqual(cli("sweep", spec, "--set", "store=100,130", "--smallest", "store")[0], 1)
            code, _, err = cli("sweep", spec, "--set", "store=100,130", "--smallest", "seeds")
            self.assertEqual(code, 2)
            self.assertIn("--smallest needs", err)

    def test_the_options_themselves_can_be_swept(self):
        with tempfile.TemporaryDirectory() as t:
            spec = self.feed(t)
            full = json.loads(spec.read_text())
            full.update(run="python m.py {arm} {seeds} {seed}", arms=["150", "200"], params={"seeds": 10})
            spec.write_text(json.dumps(full))
            code, out, err = cli("sweep", spec, "--set", "arm=100,150,200", "--smallest", "arm")
            self.assertEqual(code, 0, err)
            self.assertIn("pick {'arm': 150}", out)

    def test_a_setting_may_share_a_name_with_the_tool(self):
        with tempfile.TemporaryDirectory() as t:
            code, out, err = cli("check", self.feed(t, extremes=[{"set": {"seeds": 100}, "expect": "days < 3"}], steps="no step", ledgers="no store kept"))
            self.assertEqual(code, 0, out + err)
            code, out, err = cli("sweep", self.feed(t), "--set", "seeds=10,20,40", "--largest", "seeds")
            self.assertEqual(code, 0, err)
            self.assertIn("pick {'seeds': 10}", out)
            code, _, err = cli("sweep", self.feed(t), "--set", "seed=1,2")
            self.assertEqual(code, 2)
            self.assertIn("filled in for each run", err)
            self.assertNotIn("Traceback", err)

    def test_null_may_mean_none_except_where_a_number_is_due(self):
        known = [{"metric": "died_on", "value": 5, "tol": 0.05, "set": {"store": 50}}]
        with tempfile.TemporaryDirectory() as t:
            code, out, err = cli("check", self.feed(t, known=known, steps="no step", ledgers="no store kept"))
            self.assertEqual(code, 0, out + err)
            self.assertIn("Printed as null", out)
            known[0]["set"] = {"store": 200}
            code, out, err = cli("check", self.feed(t, known=known, steps="no step", ledgers="no store kept"))
            self.assertEqual(code, 2)
            self.assertIn("printed null for ['died_on']", err)
            for store, want in ((50, 0), (5000, 2)):  # an extreme case needs its number in its own runs only
                extremes = [{"set": {"store": store}, "expect": "died_on < 14"}]
                code, out, err = cli("check", self.feed(t, extremes=extremes, steps="no step", ledgers="no store kept"))
                self.assertEqual(code, want, out + err)
            self.assertIn("m.py 5000", err)
            spec = self.feed(t, extremes=[{"set": {"store": 5000}, "expect": "days > 400"}], steps="no step", ledgers="no store kept")
            full = json.loads(spec.read_text())
            full.update(metric="died_on", params={"store": 50, "seeds": 10}, known=[{"metric": "days", "value": 500, "tol": 0.05, "set": {"store": 5000}}])
            del full["holds"]
            spec.write_text(json.dumps(full))
            code, out, err = cli("check", spec)  # nobody dies in the rich cases, and neither asks for the day of a death
            self.assertEqual(code, 0, out + err)

    def options(self, t):
        """Two options that always meet the claim."""
        (pathlib.Path(t) / "m.py").write_text("print('{\"x\": 1}')")
        full = dict(question="q", run="python m.py {arm} {q} {seed}", metric="x", holds="x == 1", arms=["large", "small"], params={"q": 1})
        (pathlib.Path(t) / "trust.json").write_text(json.dumps(full))
        return pathlib.Path(t) / "trust.json"

    def test_the_largest_of_two_words_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            for edge in ("--largest", "--smallest"):
                code, out, err = cli("sweep", self.options(t), "--set", "arm=large,small", edge, "arm")
                self.assertEqual(code, 2, out)
                self.assertIn("'large' is not", err)

    def test_sweep_says_which_option_it_ran(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertIn("option large only", cli("sweep", self.options(t), "--set", "q=1,2")[1])
            self.assertIn("option small only", cli("sweep", self.options(t), "--set", "q=1,2", "--arm", "small")[1])
            self.assertNotIn("only", cli("sweep", self.options(t), "--set", "arm=large,small")[1])


if __name__ == "__main__":
    unittest.main()
