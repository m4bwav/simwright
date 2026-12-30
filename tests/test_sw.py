import contextlib, io, json, math, os, pathlib, random, shutil, signal, struct, subprocess, sys, tempfile, time, unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "simwright" / "scripts"
sys.path[:0] = [str(SCRIPTS), str(ROOT / "tests")]
import sw  # noqa: E402
import rates  # noqa: E402

FIX = ROOT / "tests" / "fixtures"


def program(*args):
    """sw.py as a user starts it."""
    r = subprocess.run([sys.executable, str(SCRIPTS / "sw.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def cli(*args):
    """The same in this process, which saves starting Python each time."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = sw.main([*map(str, args)])
        except SystemExit as e:  # argparse
            code = e.code
    return code, out.getvalue(), err.getvalue()


class Known(unittest.TestCase):
    def test_published_values(self):
        for name, args, want in [("queue_wait", dict(lam=.5, mu=1), 1), ("queue_wait", dict(lam=1.5, mu=1, c=2), 1.285714), ("queue_length", dict(lam=2, mu=1, c=3), .888889),
                                 ("logistic", dict(r=.5, k=1000, n0=10, t=10), 599.8596), ("sir_final", dict(r0=2), .796812), ("lotka_period", dict(a=2 / 3, g=1), 7.695299),
                                 ("lotka_v", dict(a=2 / 3, b=4 / 3, g=1, d=1, x=1, y=1), 2.333333), ("extinct", dict(b=1, d=.5, n0=3), .125)]:
            self.assertAlmostEqual(sw.known_value(name, args), want, places=4, msg=name)

    def test_queue_with_many_servers(self):
        """Beyond about 150 of them the powers and factorials of the usual formula no longer fit in a number."""
        for lam, c in ((190, 200), (95, 100), (9900, 10000)):
            terms = [k * math.log(lam) - math.lgamma(k + 1) for k in range(c)]
            last, most = c * math.log(lam) - math.lgamma(c + 1) - math.log(1 - lam / c), max(terms)
            waits = math.exp(last - most) / (sum(math.exp(x - most) for x in terms) + math.exp(last - most))
            self.assertAlmostEqual(sw.known_value("queue_wait", dict(lam=lam, mu=1, c=c)) * (c - lam) / waits, 1, places=6, msg=c)

    def test_waiting_at_random_moments(self):
        self.assertEqual(sw.known_value("random_wait", dict(gap=10)), 5)
        self.assertEqual(sw.known_value("random_wait", dict(gap=10, cv=1)), 10)  # as in queues without memory: the whole gap
        # gaps of 2 and 18 in turn: nine riders of ten come in a long one, and wait 9 there
        self.assertAlmostEqual(sw.known_value("random_wait", dict(gap=10, cv=.8)), .9 * 9 + .1 * 1)

    def test_no_driver_gains_by_the_other_road(self):
        for n, a1, b1, a2, b2 in ((400, 10, .05, 14, .03), (90, 5, .2, 12, .1), (50, 5, 0, 1, .2)):
            x = sw.known_value("road_share", dict(n=n, a1=a1, b1=b1, a2=a2, b2=b2))
            self.assertTrue(0 < x < n)
            self.assertAlmostEqual(a1 + b1 * x, a2 + b2 * (n - x))
        self.assertEqual(sw.known_value("road_share", dict(n=100, a1=1, b1=.01, a2=9, b2=.01)), 100)  # nobody takes a road that is slower even when empty
        self.assertEqual(sw.known_value("road_share", dict(n=100, a1=9, b1=.01, a2=1, b2=.01)), 0)

    def test_nobody_gains_by_another_hour(self):
        """The line follows from the answer alone; then every moment in the rush must cost the same."""
        for n, cap, early, late, wait in ((2000, 40, .5, 2, 1), (300, 7, .9, .4, 1.1)):
            top = sw.known_value("rush_wait", dict(n=n, cap=cap, early=early, late=late, wait=wait))
            first, last = -top * wait / early, top * wait / late  # through the gate without a line, but early or late
            self.assertAlmostEqual((last - first) * cap, n)  # the gate is busy from the first to the last, and all get through
        self.assertEqual(sw.known_value("rush_wait", dict(n=0, cap=1, early=1, late=1, wait=2)), 0)

    def test_choices_refused(self):
        for name, bad in (("random_wait", dict(gap=0)), ("random_wait", dict(gap=1, cv=-1)), ("road_share", dict(n=1, a1=1, b1=0, a2=1, b2=0)), ("road_share", dict(n=-1, a1=1, b1=1, a2=1, b2=1)),
                          ("rush_wait", dict(n=1, cap=-1, early=1, late=1, wait=2)), ("rush_wait", dict(n=1, cap=1, early=2, late=1, wait=2)), ("random_wait", dict(gap="ten")), ("road_share", dict(n=1))):
            with self.subTest(name, **bad), self.assertRaises(sw.Bad):
                sw.known_value(name, bad)

    def test_a_value_without_end_is_refused(self):
        """min() dropped the NaN, and road_share answered: all of them take the first road."""
        for name, bad in (("road_share", dict(n=100, a1=1, b1=float("nan"), a2=1, b2=1)), ("road_share", dict(n=100, a1=float("inf"), b1=1, a2=float("inf"), b2=1)),
                          ("rush_wait", dict(n=100, cap=float("inf"), early=1, late=1, wait=2))):
            with self.subTest(name, **bad), self.assertRaises(sw.Bad):
                sw.known_value(name, bad)

    def test_an_answer_that_is_no_number_is_refused(self):
        """Every result agrees with NaN, so such an answer passed."""
        for name, args in (("queue_wait", dict(lam=math.nan, mu=1)), ("logistic", dict(r=1, k=math.inf, n0=1, t=1)), ("walk_var", dict(n=math.inf))):
            with self.subTest(name), self.assertRaises(sw.Bad):
                sw.known_value(name, args)

    def test_queue_refused(self):
        for bad in (dict(lam=2, mu=1), dict(lam=1, mu=1, c=2.5), dict(lam=2, mu=1, c=0), dict(lam=2, mu=1, c=1e300)):
            with self.subTest(bad), self.assertRaises(sw.Bad):
                sw.known_value("queue_wait", bad)


class Expressions(unittest.TestCase):
    def test_values(self):
        self.assertTrue(sw.evaluate("a >= 3 and not b", {"a": 3, "b": 0}))
        self.assertEqual(sw.evaluate("2*a - 1", {"a": 3}), 5)

    def test_a_number_too_big_is_refused(self):
        """As a whole number of any length, 9 ** 9 ** 9 would keep the computer busy for days."""
        with self.assertRaises(sw.Bad):
            sw.evaluate("a == 10 ** 400 % 7", {"a": 1})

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
                self.assertEqual(program("new", t, "--kind", kind)[0], 0)
                code, out, err = program("check", pathlib.Path(t) / "trust.json")
                self.assertEqual(code, 0, out + err)
                self.assertIn("PASSED THE CHECKS LISTED", out)
                self.assertEqual(program("new", t, "--kind", kind)[0], 2, "must not overwrite")
        with tempfile.TemporaryDirectory() as t:
            program("new", t, "--kind", "flows")
            self.assertEqual(program("check", pathlib.Path(t) / "trust.json", "--seeds", "2")[0], 1, "a draft is no pass")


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

    TOL = {"param": "tol", "value": 1e-3, "kind": "tol"}

    def test_tolerance_of_a_solver_that_picks_its_own_step(self):
        herds = dict(run="python solver.py herds --eat 2.1 --years 40 --tol {tol}", metric="prey", seeds="no randomness")
        halved = self.check("adaptive", **herds, steps=[{"param": "tol", "value": 1e-3}])[1]
        self.assertEqual(halved["failed"], [], "6% off, and halves do not show it")
        code, rep, _ = self.check("adaptive", **herds, steps=[self.TOL])
        self.assertEqual((code, rep["failed"], rep["checks"]["step"]["steps"][0]["tried"]), (1, ["step"], [1e-3, 1e-4, 1e-5]))
        self.assertAlmostEqual(rep["result_at_smaller_step"]["arms"]["null"]["mean"], .6073, delta=.001)

    def test_event_that_the_solver_steps_over(self):
        """The dose is missed at every tolerance, so only the total delivered shows it."""
        for split, failed in ((0, ["known"]), (1, [])):
            code, rep, _ = self.check("adaptive", run="python solver.py dose --split {split} --tol {tol}", metric="left", seeds="no randomness", params={"split": split},
                                      steps=[self.TOL], known=[{"metric": "delivered", "value": 100, "source": "the dose"}])
            self.assertEqual((code, rep["failed"]), (len(failed), failed))
            self.assertIn("a short event, such as a dose, may be stepped over at every size", rep["checks"]["step"]["says"])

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
            (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python -S m.py " + args, "metric": "x", "seeds": 20, **spec}))
            code, out, err = cli(verb[0], t / "trust.json", *verb[1:])
            rep = json.loads((t / "report.json").read_text(encoding="utf-8")) if (t / "report.json").exists() else {}
        self.assertNotIn("Traceback", err)
        return code, rep, out + err

    def test_collapsing_claim_fails_the_step(self):
        code, rep, _ = self.go("print(json.dumps({'x':50+dt/100,'ok':int(seed<19 and dt==1)}))", holds="ok == 1", steps=self.DT)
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

    def test_two_tolerances_get_one_note(self):
        body = "print(json.dumps({'x':1+dt+float(sys.argv[3])}))"
        code, rep, out = self.go(body, "{seed} {rtol} {atol}", seeds="no randomness", steps=[{"param": k, "value": v, "kind": "tol"} for k, v in (("rtol", 1e-3), ("atol", 1e-6))])
        self.assertEqual((code, out.count("a short event")), (0, 1), out)
        self.assertEqual([[f"{x:.9g}" for x in s["tried"]] for s in rep["checks"]["step"]["steps"]], [["0.001", "0.0001", "1e-05"], ["1e-06", "1e-07", "1e-08"]])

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
            flips += any("best goes" in w for w in sw.differs(v[0], v[1], spec)[0])
        self.assertLess(flips, 5)

    def test_leak_only_on_a_later_seed(self):
        head = "import sys,json\nseed=int(sys.argv[1])\n"
        body = ("f=10\nw=open(sys.argv[2],'w') if len(sys.argv)>2 else None\nif w: w.write('t,f,i\\n')\nfor k in range(9):\n"
                " f+=1+(seed==17 and k==4)\n if w: w.write(f'{k},{f},1\\n')\nprint(json.dumps({'x':f}))")
        code, _, out = self.go(body, "{seed}", head=head, trace_args=["{trace}"], ledgers=[{"stock": "f", "in": ["i"]}])
        self.assertEqual(code, 1, out)
        self.assertIn("seed 17: f is off by +1 first at row 5", out)

    def test_missing_start_is_said(self):
        head = "import sys,json\n"
        body = "if len(sys.argv)>2: open(sys.argv[2],'w').write('t,f,i\\n1,5,1\\n2,6,1\\n')\nprint(json.dumps({'x':1}))"
        self.assertIn("row 1 not checked", self.go(body, "{seed}", head=head, trace_args=["{trace}"], ledgers=[{"stock": "f", "in": ["i"]}])[2])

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
        for mean, failed in ((1, []), (60, ["known"])):  # noise is no fault, but a number far outside it is
            rep = self.go(f"print(json.dumps({{'x':rng.gauss({mean},20)}}))", "{seed}", known=[{"metric": "x", "value": 1, "source": "test"}], steps="none", ledgers="none")[1]
            self.assertEqual((rep["failed"], rep["verdict"]), (failed, sw.VERDICTS[not failed]))
        self.assertIn("too noisy to test", rep["checks"]["known"]["says"] if not failed else self.go("print(json.dumps({'x':rng.gauss(1,20)}))", "{seed}", known=[{"metric": "x", "value": 1}])[1]["not_run"]["known"])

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

    def test_the_script_finds_its_other_half(self):
        """Also where Python is told not to look beside a script (-I). Copied alone, it says so, and not with the exit code of a failed check."""
        with tempfile.TemporaryDirectory() as t:
            shutil.copy(SCRIPTS / "sw.py", t)
            r, alone = (subprocess.run([sys.executable, "-I", str(folder / "sw.py"), "known"], cwd=t, capture_output=True, text=True, encoding="utf-8") for folder in (SCRIPTS, pathlib.Path(t)))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("queue_wait", r.stdout)
        self.assertEqual((alone.returncode, alone.stdout), (2, ""))
        self.assertRegex(alone.stderr, "^sw.py: .*sw_model.py.*copy both")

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

    # writes a file again and again; it ends by itself after 40 s, or when told to, so that a failed test leaves nothing behind
    BEAT = """import pathlib, sys, time
here, end = pathlib.Path(__file__).parent, time.time() + 40
while time.time() < end and not (here / 'stop').exists():
    (here / 'beat').write_text(str(time.time()))
    time.sleep(.05)
"""

    @contextlib.contextmanager
    def beating(self, body=BEAT, start=""):
        """A folder with that model, and with start.py, another way to begin it."""
        with tempfile.TemporaryDirectory() as t:
            t = self.folder(t, body)
            (t / "start.py").write_text(start)
            try:
                yield t
            finally:
                (t / "bin" / "stop").touch()
                time.sleep(.5)

    def still(self, t):
        """Has the writing ended?"""
        time.sleep(.5)
        last = (t / "bin" / "beat").read_text()
        time.sleep(.5)
        return (t / "bin" / "beat").read_text() == last

    def test_endless_model_is_stopped_with_its_children(self):
        """Also when what started it has ended, for then nothing leads from the one to the other any more, or when it is in a session of its own."""
        for run, how in (("bin/model {seed}", ""), ("python start.py {seed}", "Popen([sys.executable, 'bin/m.py'])"),
                         ("python start.py {seed}", "run([sys.executable, 'bin/m.py'], start_new_session=True)")):
            with self.subTest(run, how=how), self.beating(start=f"import subprocess, sys\nsubprocess.{how}") as t:
                code, out, took = self.check(t, run, timeout=2)
                self.assertEqual(code, 2, out)
                self.assertIn("ran past 2 s", out)
                self.assertLess(took, 20)
                self.assertTrue(self.still(t), "the model is still running")

    def test_a_system_without_a_shell(self):
        """As the smallest containers are."""
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, PATH=""):
            code, out, _ = self.check(pathlib.Path(t), [sys.executable, "-c", "import sys; print('{\"x\": %s}' % sys.argv[1])", "{seed}"])
            self.assertEqual(code, 0, out)

    def test_models_end_with_the_script(self):
        """However it ends: by the key that stops a program, a polite request, or no warning at all."""
        for end in ("SIGINT", "SIGTERM", "SIGKILL") if os.name != "nt" else ("SIGTERM",):  # on Windows this is the end at once
            with self.subTest(end), self.beating() as t:
                (t / "trust.json").write_text(json.dumps({"question": "q", "run": "bin/model {seed}", "metric": "x"}))
                p = subprocess.Popen([sys.executable, str(SCRIPTS / "sw.py"), "check", str(t / "trust.json")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                while not (t / "bin" / "beat").exists() and p.poll() is None:
                    time.sleep(.05)
                p.send_signal(getattr(signal, end))
                p.wait(20)
                self.assertTrue(self.still(t), "the model is still running")

    def test_what_a_run_leaves_for_the_next_one_lives_on(self):
        """A build server, say: it does not hold the output of the run that started it."""
        start = """import pathlib, subprocess, sys
if not pathlib.Path('bin/beat').exists():
    subprocess.Popen([sys.executable, 'bin/m.py'], stdin=-3, stdout=-3, stderr=-3)
    while not pathlib.Path('bin/beat').exists():
        pass
print('{"x": %s}' % sys.argv[1])"""
        with self.beating(start=start) as t:
            (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python start.py {seed}", "metric": "x", "seeds": 3, "workers": 1}))
            code, out, err = program("check", t / "trust.json")
            self.assertNotEqual(code, 2, out + err)
            self.assertFalse(self.still(t), "the server was stopped")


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

    def test_the_example_in_the_readme(self):
        """The README shows this trust file and what comes out of it. The wiki goes on from there to the balance."""
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as t:
            shutil.copytree(FIX / "hens", t, dirs_exist_ok=True)
            printed = subprocess.run([shutil.which("node"), "hens.js", "2", "7"], cwd=t, capture_output=True, text=True).stdout
            self.assertIn("node hens.js 2 7\n" + printed, readme)
            for file, verdict in (("trust", "CHECKS INCOMPLETE"), ("balance", "PASSED THE CHECKS LISTED")):
                code, out, err = cli("check", pathlib.Path(t, f"{file}.json"))
                self.assertEqual((code, out.splitlines()[0]), (0, "# " + verdict), out + err)
                result = out.split("## Result as the model stands\n\n")[1].split("\n\n")[0]
                self.assertIn(f"```\n{result}\n```", readme)
        shown = json.loads(readme.split("```json\n")[1].split("```")[0])
        self.assertEqual(shown, json.loads((FIX / "hens/trust.json").read_text(encoding="utf-8")))


class Shape(unittest.TestCase):
    """A trust file of the wrong shape is exit 2 with the reason, never a crash that looks like a failed check."""

    def test_refused_with_a_reason(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "m.py").write_text("print('{\"x\": 1}')")
            for bad, word in (({"steps": {"param": "dt", "value": 1}}, "steps"), ({"steps": [{"param": "dt"}]}, "value"), ({"ledgers": ["food"]}, "stock"),
                              ({"extremes": [{"set": {}}]}, "expect"), ({"arms": "A"}, "arms"), ({"always": "store >= 0"}, "list of rules"), ({"run": []}, "run"),
                              ({"seeds": "30"}, "whole number"), ({"seeds": 0}, "1 or more"), ({"tol": "5%"}, "0.05"), ({"params": ["x"]}, "object")):
                with self.subTest(bad):
                    (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python m.py {seed}", "metric": "x", **bad}))
                    code, out, err = cli("check", t / "trust.json")
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(word, err)
                    self.assertNotIn("Traceback", err)

    def test_half_filled_entries_are_refused(self):
        dt = {"param": "dt", "value": 1}
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t) / "trust.json"
            for bad, word in (({"steps": ""}, "say in words"), ({"ledgers": " - "}, "say in words"), ({"seeds": ""}, "no randomness"), ({"need": 95}, "at most 1"), ({"need": 0}, "above 0"),
                              ({"steps": [{**dt, "kind": "count"}]}, "\"per\""), ({"steps": [{**dt, "value": 0}]}, "above 0"), ({"steps": [{**dt, "value": "1"}]}, "above 0"),
                              ({"steps": [{**dt, "same_OK": "why"}]}, "unknown keys"), ({"steps": [{**dt, "same_ok": True}]}, "reason in words"), ({"order": ["a", "b"]}, "an object"),
                              ({"order": {"param": "who", "values": "ab"}}, "list of"), ({"known": [{"metric": "x"}]}, "\"value\""), ({"known": [{"metric": "x", "value": 1, "sets": {}}]}, "unknown keys"),
                              ({"extremes": [{"set": ["q", 0], "expect": "x == 0"}]}, "an object"), ({"always": [{"rule": "x"}]}, "list of rules"), ({"arms": ["A", "A"]}, "different"),
                              ({"arms": [{"name": "A"}]}, "names or numbers"), ({"holds": True}, "is text"), ({"run": "python m.py"}, "no randomness"),
                              ({"seeds": 10 ** 30}, "100,000"), ({"workers": 1000}, "256"), ({"timeout": 0}, "above 0"), ({"timeout": 1e9}, "a million"),
                              ({"tol": 5}, "0.05"), ({"known": [{"metric": "x", "value": 1, "tol": 5}]}, "0.05"), ({"ledgers": [{"stock": "f", "tol": 1}]}, "0.05"),
                              ({"ledgers": [{"stock": "f", "in": "grown"}]}, "lists of columns"), ({"ledgers": [{"stock": "f", "start": "100"}]}, "number"),
                              ({"extremes": [{"set": {}, "expect": "x == 0"}]}, "what to change"), ({"extremes": [{"set": {"q": 0}, "expect": "x == 0", "arms": "A"}]}, "list")):
                with self.subTest(bad), self.assertRaisesRegex(sw.Bad, word):
                    t.write_text(json.dumps({"question": "q", "run": "python m.py {seed}", "metric": "x", **bad}))
                    sw.load_spec(t)
            t.write_text(json.dumps({"question": "q", "run": "python m.py {seed}", "metric": "x", "steps": [{**dt, "_unit": "days"}], "known": [], "holds": None, "seeds": None, "order": None}))
            self.assertEqual(set(sw.load_spec(t)[0]), {"question", "run", "metric", "steps", "known"}, "null is the same as leaving it out")
            t.write_text("[]")
            with self.assertRaisesRegex(sw.Bad, "one JSON object"):
                sw.load_spec(t)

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

    def test_too_many_settings_are_refused(self):
        """They are written out before the first run."""
        with tempfile.TemporaryDirectory() as t, mock.patch.object(sw.Model, "run", side_effect=AssertionError("a run was started")):
            (pathlib.Path(t) / "trust.json").write_text(json.dumps(dict(question="q", run="python m.py {a} {b} {c} {seed}", metric="x")))
            hundred = ",".join(map(str, range(100)))
            code, _, err = cli("sweep", pathlib.Path(t) / "trust.json", *(x for k in "abc" for x in ("--set", f"{k}={hundred}")))
            self.assertEqual(code, 2)
            self.assertIn("1,000,000 settings", err)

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
            self.assertIn("option large only", cli("sweep", self.options(t), "--set", "q=1,2", "--seeds", "3")[1])
            self.assertIn("option small only", cli("sweep", self.options(t), "--set", "q=1,2", "--arm", "small", "--seeds", "3")[1])
            self.assertNotIn("only", cli("sweep", self.options(t), "--set", "arm=large,small", "--seeds", "3")[1])


class Untested(unittest.TestCase):
    """What was never tested is refused or said. It never passes."""

    go, HEAD, DT = Critic.go, Critic.HEAD, Critic.DT
    PLAIN = "import sys,random,json\nseed=int(sys.argv[1])\nrng=random.Random(seed)\n"
    ANY = "print(json.dumps({'x':rng.random()}))"

    def refused(self, word, *args, **spec):
        code, _, out = self.go(*args, **spec)
        self.assertEqual(code, 2, out)
        self.assertIn(word, out)

    def test_an_input_is_not_a_result(self):
        body, run, people = "print(json.dumps({'alive':rng.randint(10,14)}))", "{seed} 1 {people}", {"people": 20}
        self.refused("metric 'people' is not in the output", body, run, params=people, metric="people")
        self.refused("metric 'people' is not in the output", body, run, params=people, metric="alive", known=[{"metric": "people", "value": 20}])
        self.refused("names nothing", body, run, params=people, metric="alive", holds="people >= 15")
        self.refused("names nothing", body, run, params=people, metric="alive", extremes=[{"set": {"people": 0}, "expect": "people == 0"}])
        code, _, out = self.go(body, run, params=people, metric="alive", holds="alive < people")
        self.assertEqual(code, 0, out)
        self.assertIn("read from the settings: people", out)
        _, rep, out = self.go("print(json.dumps({'cost':2*float(sys.argv[2])}))", "{seed} {arm}", arms=[1, 2], params=people, metric="cost", holds="cost < people", seeds=2)
        self.assertNotIn("options", rep["not_run"], "that the limit is the same for both says nothing")

    def test_what_never_reaches_the_model_is_refused(self):
        self.refused("{arm}", self.ANY, "{seed}", arms=["A", "B"])
        self.refused("{arm}", self.ANY, "{seed}", known=[{"metric": "x", "value": .5, "arm": "A"}])
        self.refused("{tax}", self.ANY, "{seed}", params={"tax": 50})
        code, _, out = self.go(self.ANY, "{seed}", params={"target": -1}, holds="x > target")
        self.assertEqual(code, 0, out)

    def test_options_with_one_output_are_named(self):
        spec = dict(steps="no step", ledgers="no store")
        code, rep, out = self.go(self.ANY, "{seed} 1 {arm}", arms=["A", "B"], **spec)
        self.assertEqual((code, rep["verdict"], rep["result"]["twins"]), (0, "CHECKS INCOMPLETE", {"B": "A"}), out)
        self.assertIn("tested nothing", rep["not_run"]["options"])
        code, rep, out = self.go("print(json.dumps({'x':rng.random(),'litres':float(sys.argv[3])}))", "{seed} 1 {arm}", arms=["8000", "9000"], **spec)
        self.assertEqual((code, rep["result"]["twins"]), (0, {"9000": "8000"}), "options written as text, printed back as numbers")
        code, rep, out = self.go("print(json.dumps({'x':rng.random()+(sys.argv[3]=='C')}))", "{seed} 1 {arm}", arms=["A", "B", "C"], **spec)
        self.assertEqual((code, rep["verdict"], "options" in rep["not_run"]), (0, "PASSED THE CHECKS LISTED", False), out)
        self.assertIn("B gives exactly the same output as A", out)

    def test_the_traced_run_is_the_run_that_counts(self):
        body = ("t=len(sys.argv)>2\nif t: open(sys.argv[2],'w').write('t,f,g\\n1,5,1\\n2,6,1\\n')\n"
                "print(json.dumps({'x':rng.random()+(9 if t and seed==4 and %s else 0)}))")
        spec = dict(head=self.PLAIN, trace_args=["{trace}"], ledgers=[{"stock": "f", "in": ["g"]}])
        code, rep, out = self.go(body % "True", "{seed}", **spec)
        self.assertEqual((code, rep["failed"]), (1, ["repeat"]), out)
        self.assertIn("seed 4 gives x", out)
        self.assertEqual(self.go(body % "False", "{seed}", **spec)[0], 0)

    def test_known_covers_every_option(self):
        body, known = "print(json.dumps({'x':rng.gauss(1 if sys.argv[2]=='A' else 2,.01)}))", {"metric": "x", "value": 1, "source": "test"}
        code, rep, out = self.go(body, "{seed} {arm}", head=self.PLAIN, arms=["A", "B"], known=[known])
        self.assertEqual((code, rep["failed"]), (1, ["known"]), out)
        self.assertIn("B: x ", rep["checks"]["known"]["says"])
        code, rep, out = self.go(body, "{seed} {arm}", head=self.PLAIN, arms=["A", "B"], known=[{**known, "arm": "A"}])
        self.assertEqual(code, 0, out)
        self.assertIn("A: x ", rep["checks"]["known"]["says"])

    def test_an_order_that_changes_nothing(self):
        spec, order = dict(params={"who": "listed"}, steps="no step", ledgers="no store"), {"param": "who", "values": ["listed", "reversed"]}
        code, rep, out = self.go(self.ANY, "{seed} 1 {who}", order=order, **spec)
        self.assertEqual((code, rep["verdict"]), (0, "CHECKS INCOMPLETE"), out)
        self.assertIn("with who=reversed every run gives exactly the same output", rep["not_run"]["order"])
        code, rep, out = self.go(self.ANY, "{seed} 1 {who}", order={**order, "same_ok": "all are alike"}, **spec)
        self.assertEqual((code, rep["verdict"]), (0, "PASSED THE CHECKS LISTED"), out)
        self.assertIn("says the model's author: all are alike", rep["checks"]["order"]["says"])
        self.refused("another value", self.ANY, "{seed} 1 {who}", order={**order, "values": ["listed"]}, **spec)
        code, rep, out = self.go("print(json.dumps({'x':1+rng.random()+(sys.argv[3]=='reversed')/1e6}))", "{seed} 1 {who}", order={**order, "values": ["revresed", "reversed"]}, **spec)
        self.assertEqual((code, rep["verdict"]), (0, "PASSED THE CHECKS LISTED"), out)
        self.assertIn("with who=revresed every run gives exactly the same output", rep["checks"]["order"]["says"])

    def test_an_extreme_that_changes_nothing(self):
        body, spec = "print(json.dumps({'x':rng.random(),'y':int(sys.argv[3])}))", dict(params={"q": 1, "deaf": 1}, steps="no step", ledgers="no store")
        deaf, wired = {"set": {"deaf": 0}, "expect": "x >= 0"}, {"set": {"q": 0}, "expect": "y == 0"}
        code, rep, out = self.go(body, "{seed} 1 {q} {deaf}", extremes=[deaf], **spec)
        self.assertEqual((code, rep["verdict"]), (0, "CHECKS INCOMPLETE"), out)
        self.assertIn("tested nothing", rep["not_run"]["extremes"])
        for extremes, word in (([deaf, wired], "with {'deaf': 0} every run gives exactly the same output"), ([{**deaf, "same_ok": "one is plenty"}], "says the model's author: one is plenty")):
            code, rep, out = self.go(body, "{seed} 1 {q} {deaf}", extremes=extremes, **spec)
            self.assertEqual((code, rep["verdict"]), (0, "PASSED THE CHECKS LISTED"), out)
            self.assertIn(word, rep["checks"]["extremes"]["says"])
        self.assertEqual(self.go(body, "{seed} 1 {q} {deaf}", extremes=[{**deaf, "expect": "x < 0"}], **spec)[0], 1)

    def test_a_total_that_never_moves(self):
        body = "if len(sys.argv)>2: open(sys.argv[2],'w').write('t,f,g,h\\n1,5,0,1\\n2,5,0,%s\\n')\nprint(json.dumps({'x':rng.random()}))"
        spec, still = dict(head=self.PLAIN, trace_args=["{trace}"], steps="no step"), {"stock": "f", "in": ["g"], "start": 5}
        code, rep, out = self.go(body % 1, "{seed}", ledgers=[still], **spec)
        self.assertEqual((code, rep["verdict"]), (0, "CHECKS INCOMPLETE"), out)
        self.assertIn("tested nothing: f never moves", rep["not_run"]["ledger"])
        code, rep, out = self.go(body % 2, "{seed}", ledgers=[still, {"stock": "t", "in": ["h"]}], **{**spec, "steps": "no step"})
        self.assertEqual(rep["failed"], ["ledger"], out)
        code, rep, out = self.go(body % 1, "{seed}", ledgers=[still, {"stock": "t", "in": ["h"]}], **spec)
        self.assertEqual((code, rep["verdict"]), (0, "PASSED THE CHECKS LISTED"), out)
        self.assertIn("f never moves in any run", rep["checks"]["ledger"]["says"])

    def test_a_setting_printed_back_is_no_output(self):
        body, run = "print(json.dumps({'x':2,'rng':seed,'step':dt,'boats':int(sys.argv[3])}))", "{seed} {dt} {arm}"
        _, rep, out = self.go(body, run, arms=[1, 2], steps=self.DT, extremes=[{"set": {"dt": 9}, "expect": "x == 2"}])
        self.assertEqual((rep["failed"], rep["result"]["twins"]), (["step", "seeds"], {"2": 1}), out)
        self.assertIn("tested nothing", rep["not_run"]["extremes"])
        code, _, out = self.go(body, run, arms=[1, 2], params={"dt": 1}, seeds="no randomness")
        self.assertEqual(code, 0, out)
        code, rep, out = self.go("print(json.dumps({'x':rng.random(),'boats':int(sys.argv[3])}))", "{seed} 1 {arm}", arms=[1, 2], metric="boats")
        self.assertEqual((code, rep["result"]["twins"]), (0, {}), "a number that a check asks for counts, whatever it equals")

    def test_the_step_in_another_unit_is_no_output(self):
        for echo in ("'minutes':dt*60", "'minutes':round(dt*60,1),'steps':int(24/dt+.4)"):
            _, rep, out = self.go("print(json.dumps({'x':rng.random(),%s}))" % echo, steps=self.DT)
            self.assertEqual(rep["failed"], ["step"], out)
            self.assertIn("same output apart from minutes", rep["checks"]["step"]["says"])
        self.assertEqual(self.go("print(json.dumps({'x':rng.random(),'steps':24/dt}))", steps=self.DT, metric="steps")[1]["failed"], ["step"], "asked for, so it moved")

    def test_an_answer_that_never_moves_is_said(self):
        for body, check, said in (("'x':rng.random(),'far':dt+seed", "step", "x is the same at every dt (what changes: far)"),
                                  ("'x':dt,'id':seed*7", "seeds", "x is the same with every seed (what changes: id)"), ("'x':dt+rng.random()/99", "seeds", "")):
            code, rep, out = self.go("print(json.dumps({%s}))" % body, steps=self.DT, tol_abs=9)
            self.assertEqual(code, 0, out)
            self.assertIn(said or "20 seeds per arm", rep["checks"][check]["says"])
            self.assertEqual("the same" in rep["checks"][check]["says"], bool(said), out)

    def test_a_number_in_the_command(self):
        got = self.go("print(json.dumps({'x':rng.random()+dt}))", run=["python", "-S", "m.py", "{seed}", 1])
        self.assertEqual(got[0], 0, got[2])
        self.refused("is a number", "print(json.dumps({'x':1}))", tol_abs=math.inf)

    def test_a_seed_column_in_the_trace_is_no_luck(self):
        body = "if len(sys.argv)>2: open(sys.argv[2],'w').write('seed,t,f\\n%s,1,1\\n%s,2,%s\\n' % (seed,seed,NEXT))\nprint(json.dumps({'x':7}))"
        for after, failed in (("2", ["seeds"]), ("2+seed%2", [])):
            _, rep, out = self.go(body.replace("NEXT", after), "{seed}", head=self.PLAIN, trace_args=["{trace}"], always=["f > 0"])
            self.assertEqual(rep["failed"], failed, out)

    def test_a_sweep_that_changes_nothing(self):
        for body, words, never in (("'x':rng.random(),'boats':q", ["every setting gives"], "every seed"), ("'x':q,'rng':seed", ["every seed gives"], "every setting"),
                                   ("'x':q*rng.random()", ["pick"], "gives exactly the same output")):
            _, _, out = self.go("q=int(sys.argv[2])\nprint(json.dumps({%s}))" % body, "{seed} {q}", ("sweep", "--set", "q=1,2"), self.PLAIN)
            self.assertNotIn(never, out)
            for word in words:
                self.assertIn(word, out)

    def test_the_output_that_does_not_repeat_is_named(self):
        _, rep, out = self.go("import time\nprint(json.dumps({'x':rng.random(),'took':time.time()}))", "{seed}")
        self.assertEqual(rep["failed"], ["repeat"], out)
        self.assertIn("different results for took:", out)

    def test_a_yes_or_no_that_never_changes(self):
        """A colony that lives in 97 of 100 runs often lives in all of them, at every step. So does one whose model ignores the step."""
        def check(prints, args="{seed} {dt} {people}", **spec):
            spec = {"metric": "alive", "params": {"people": "20"}, "steps": self.DT, "ledgers": "no store", **spec}
            code, rep, out = self.go("print(json.dumps({%s}))" % prints, args, **spec)
            self.assertEqual(code, int(rep["verdict"] == "DO NOT USE YET"), out)
            return rep["verdict"], rep["failed"], rep["not_run"], rep["checks"]
        for prints in ("'alive':1", "'alive':0", "'alive':100,'fed':1", "'alive':1,'seed':seed,'dt':dt,'minutes':dt*60,'people':20"):
            verdict, failed, unsure, _ = check(prints)
            self.assertEqual((verdict, failed), ("CHECKS INCOMPLETE", []), prints)
            for row, advice in (("step", "print a number that it should change"), ("seeds", "print one that it does change")):
                self.assertIn("prints only 0, 1 or 100, as for a yes or no", unsure[row])
                self.assertIn(advice, unsure[row])
        verdict, failed, _, _ = check("'dead':0", metric="dead", holds="dead <= allowed", params={"people": 20, "allowed": 5})  # a limit is not printed
        self.assertEqual((verdict, failed), ("CHECKS INCOMPLETE", []))
        self.assertEqual(sw.printed(10 ** 400), 10 ** 400, "too big for a number with a point")
        verdict, failed, unsure, checks = check("'alive':int(seed!=3)")  # another seed changes it, another step does not
        self.assertEqual((verdict, failed, "step" in unsure, "seeds" in checks), ("CHECKS INCOMPLETE", [], True, True))
        verdict, failed, _, checks = check("'alive':1", seeds=6)  # six that agree are no news, and a draft stays one
        self.assertEqual((verdict, failed), ("DO NOT USE YET", ["seeds"]))
        self.assertIn("a draft, use 20 or more", checks["seeds"]["says"])
        # a number beside it settles it, for a step and a seed that reach the model and for those that do not
        for beside, failed in (("rng.random()+dt/99", []), ("rng.random()", ["step"]), ("5+dt/99", ["seeds"]), ("7", ["step", "seeds"])):
            self.assertEqual(check("'alive':1,'food':" + beside)[1], failed, beside)
        self.assertEqual(check("'alive':20")[1], ["step", "seeds"], "how many live is no yes or no")
        # one step that changes nothing hides no other that does
        both = [*self.DT, {"param": "week", "value": 4, "whole": True}]
        _, failed, _, checks = check("'alive':int(int(sys.argv[4])==4)", "{seed} {dt} {people} {week}", steps=both, seeds="nothing is drawn")
        self.assertEqual(failed, ["step"])
        self.assertIn("week 4 to 1", checks["step"]["says"])

    def test_a_seed_that_changes_nothing(self):
        code, rep, out = self.go("print(json.dumps({'x':2}))", "{seed}")
        self.assertEqual((code, rep["failed"]), (1, ["seeds"]), out)

    def test_a_model_without_randomness(self):
        head, body = "import sys,json\n", "print(json.dumps({'x':2,'ok':int(float(sys.argv[1])==1)}))"
        code, rep, out = self.go(body, "{dt}", head=head, seeds="no randomness: fixed prices", params={"dt": 1.0})
        self.assertEqual(code, 0, out)
        self.assertIn("fixed prices", rep["checks"]["seeds"]["says"])
        self.assertLess(rep["runs"], 8)
        code, rep, out = self.go(body, "{dt}", head=head, seeds="no randomness", holds="ok == 1", steps=self.DT)
        self.assertEqual((code, rep["failed"]), (1, ["step"]), out)
        self.assertIn('"ok == 1" holds', out)
        one = rep["result"]["arms"]["null"]
        self.assertEqual((one["n"], one["holds"], "holds95" in one), (1, 1, False), "copies of one run are not 30 runs")
        self.refused("different results", self.ANY, "{seed}", seeds="no randomness")
        code, _, out = self.go("print(json.dumps({'x':3-abs(2-int(sys.argv[1]))}))", "{q}", ("sweep", "--set", "q=1,2,3"), head, seeds="no randomness")
        self.assertIn("pick {'q': 2}", out)
        self.assertNotIn("fresh", out)

    def test_an_outcome_that_never_varies_beside_a_trace_that_does(self):
        body = "if len(sys.argv)>2: open(sys.argv[2],'w').write('t,f\\n1,%s\\n' % rng.random())\nprint(json.dumps({'alive':20}))"
        code, _, out = self.go(body, "{seed}", head=self.PLAIN, metric="alive", trace_args=["{trace}"], always=["f >= 0"])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.go(body, "{seed}", head=self.PLAIN, metric="alive")[1]["failed"], ["seeds"])

    def test_a_trace_with_nothing_to_compare(self):
        body = ("n=%s\nif len(sys.argv)>2: open(sys.argv[2],'w').write('t,f\\n'+''.join(f'{i},5\\n' for i in range(n)))\n"
                "print(json.dumps({'x':rng.random()}))")
        led, start = {"stock": "f"}, {"stock": "f", "start": 5}
        for rows, spec, code in ((0, {"always": ["f >= 9"]}, 2), (0, {"ledgers": [start]}, 2), (1, {"ledgers": [led]}, 2), (1, {"ledgers": [start]}, 0),
                                 ("0 if seed==3 else 4", {"ledgers": [led], "always": ["f == 5"]}, 0), (4, {"always": ["1 >= 0"]}, 2)):
            with self.subTest(rows=rows, spec=spec):
                got, _, out = self.go(body % rows, "{seed}", head=self.PLAIN, trace_args=["{trace}"], **spec)
                self.assertEqual(got, code, out)
        with self.assertRaises(sw.Bad):
            sw.balance([{"t": "1", "f": "5"}], led)

    def test_a_refused_run_leaves_no_old_verdict(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t)
            (t / "m.py").write_text("import sys\nprint('{\"x\": %s}' % sys.argv[1])")
            (t / "trust.json").write_text(json.dumps({"question": "q", "run": "python m.py {seed}", "metric": "x"}))
            self.assertEqual(cli("check", t / "trust.json")[0], 0)
            self.assertEqual(cli("check", t / "trsut.json")[0], 2)
            self.assertTrue((t / "report.md").exists(), "a mistyped name must not cost the report")
            (t / "m.py").write_text("raise SystemExit('broken')")
            self.assertEqual(cli("check", t / "trust.json")[0], 2)
            self.assertFalse((t / "report.md").exists() or (t / "report.json").exists())
            (t / "report.md").write_text("# My own notes\n")
            code, _, err = cli("check", t / "trust.json")
            self.assertEqual(code, 2)
            self.assertIn("--out", err)
            self.assertEqual((t / "report.md").read_text(), "# My own notes\n")

    def test_infinity_nobody_asks_for(self):
        body = "print(json.dumps({'x':rng.random(),'first_death':float('inf')}))"
        code, _, out = self.go(body, "{seed}")
        self.assertEqual(code, 0, out)
        self.assertIn("first_death in 23 of 23 runs", out)
        self.refused("not a number for ['first_death']", body, "{seed}", holds="first_death > 9")

    def test_fewer_seeds_than_one(self):
        for verb in ("check",), ("sweep", "--set", "q=1"):
            for n in ("0", "-3"):
                self.refused("1 or more", "print('{\"x\": 1}')", "{seed} 1 {q}", (*verb, "--seeds", n), params={"q": 1})


class Honest(unittest.TestCase):
    """Honest models that were failed or refused, each beside a faulty twin that must not get away."""

    go, refused, PLAIN, ANY = Critic.go, Untested.refused, Untested.PLAIN, Untested.ANY
    ROWS = [{"day": "1", "food": "150", "need": "3", "unmet": "0"}, {"day": "2", "food": "-1.3e-15", "need": "3", "unmet": "-4.4e-16"},
            {"day": "3", "food": "7", "need": "3", "unmet": "0"}]

    def test_rounding_dust_breaks_no_row_rule(self):
        for rule in ("food >= 0", "0 <= food", "unmet >= 0", "food + need - need == food", "food <= 150", "day * 0.1 * 3 == day * 0.3"):
            self.assertIsNone(sw.breaks(self.ROWS, rule, {}), rule)
        for low in ("-0.01", "-1e-9"):
            rows = [*self.ROWS, {"day": "4", "food": low, "need": "3", "unmet": low}]
            for rule, name in (("food >= 0", "food"), ("unmet == 0", "unmet")):
                self.assertEqual(sw.breaks(rows, rule, {}), (3, {name: float(low)}))
        self.assertEqual(sw.breaks(self.ROWS, "food > 0", {})[0], 1, "above zero stays above zero")

    def test_dust_is_measured_by_the_stock(self):
        rows = [{"s": str(i), "mol": x, "made": "2e-13"} for i, x in enumerate(("3e-12", "1e-12", "-4e-13"))]
        self.assertEqual(sw.breaks(rows, "mol >= 0", {})[0], 2)
        late = [{"s": "1", "food": "-1e-9"}, {"s": "2", "food": "9e9"}]
        self.assertEqual(sw.breaks(late, "food >= 0", {})[0], 0, "a number that comes later left no dust yet")
        self.assertEqual(sw.breaks([{"s": "1", "x": "inf"}], "x >= 0", {})[0], 0)
        beside = [{"s": str(i), "mol": x, "people": "50"} for i, x in enumerate(("3e-12", "1e-12", "-4e-13"))]
        self.assertEqual(sw.breaks(beside, "mol >= 0", {})[0], 2, "a count beside it does not turn an amount into dust")
        self.assertEqual(sw.breaks(beside, "mol <= 2e-12", {})[0], 0, "nor does it widen a limit")

    def test_dust_in_a_claim(self):
        for rule, want in (("low >= 0", True), ("low == 0", True), ("low != 0", False), ("low > 0", False), ("low < 0", True), ("made - used >= 0", True),
                           ("made != used", False), ("peak <= 2e-12", False), ("peak <= 5e-13", False), ("peak <= cap", True), ("peak >= cap", False)):
            self.assertIs(sw.evaluate(rule, {"low": -1.3e-15, "made": 3e6, "used": 3e6 + 4.7e-10, "peak": 2.9e-12, "cap": math.inf}), want, rule)

    def test_dust_decides_no_claim_and_no_winner(self):
        body = "a=sys.argv[2]; print(json.dumps({'x':(.1+.2+.3 if a=='A' else .3+.2+.1)+GAP*(a=='A'),'luck':rng.random()}))"
        for gap, tie in (("0", True), ("1e-9", False)):
            _, rep, out = self.go(body.replace("GAP", gap), "{seed} {arm}", head=self.PLAIN, arms=["A", "B"], holds="x <= 0.6")
            self.assertEqual((len(rep["result"]["ties"]), rep["result"]["claim"]), (tie, {"A": tie, "B": True}), out)
        for made, code in (("1e-17", 0), ("1e-3", 1)):
            self.assertEqual(self.go("print(json.dumps({'x':%s,'luck':rng.random()}))" % made, "{seed}", head=self.PLAIN, known=[{"metric": "x", "value": 0}])[0], code)

    def test_a_term_can_guard_the_next(self):
        rule = "people == 0 or eaten / people <= 2"
        for people, eaten, want in ((0, 0, True), (2, 4, True), (2, 5, False)):
            self.assertIs(sw.evaluate(rule, {"people": people, "eaten": eaten}), want)
        self.assertIs(sw.evaluate("people > 0 and eaten / people <= 2", {"people": 0, "eaten": 1}), False)
        for bad in ("people == 0 or eaten / persons <= 2", "eaten / people <= 2", "eaten / people <= 2 or people == 0", "people is 0", "(0 - eaten) ** 0.5 >= 0"):
            with self.assertRaises(sw.Bad, msg=bad):
                sw.evaluate(bad, {"people": 0, "eaten": 1})

    def test_a_blank_stock_is_refused(self):
        led = {"stock": "food", "in": ["got"], "out": ["ate"], "start": 10}
        rows = [{"day": "1", "food": "13", "got": "5", "ate": "2"}, {"day": "2", "food": "", "got": "", "ate": ""}, {"day": "3", "food": "13", "got": "", "ate": ""}]
        with self.assertRaisesRegex(sw.Bad, "row 2 .*food"):
            sw.balance(rows, led)
        self.assertEqual(sw.balance([rows[0], rows[2]], led), [], "a blank flow is no flow")
        self.assertEqual(sw.balance([rows[0], {**rows[2], "food": "14"}], led)[0]["gap"], 1)

    def test_spaces_beside_the_commas(self):
        with tempfile.TemporaryDirectory() as t:
            trace = pathlib.Path(t, "t.csv")
            trace.write_text("day , food, got\t, ate \n1, 13.0 , 5, 2\n2, 12, 0, 2\n")
            rows = sw.read_csv(trace)
            trace.write_text("day ,food ,got ,ate \n1 ,0.00004 ,0.00014 ,0.00010 \n2 ,0.00007 ,0.00014 ,0.00010 \n")
            self.assertEqual(sw.balance(sw.read_csv(trace), {"stock": "food", "in": ["got"], "out": ["ate"], "start": 0}), [], "a last decimal may be off")
        self.assertEqual([b["row"] for b in sw.balance(rows, {"stock": "food", "in": ["got"], "out": ["ate"], "start": 10})], [2])
        self.assertEqual(sw.breaks(rows, "food > 12", {}), (1, {"food": 12}))

    def test_a_row_rule_may_name_a_setting(self):
        body = "v=rng.random()\nif len(sys.argv)>2: open(sys.argv[2],'w').write('t,f\\n1,%s\\n' % (9*v))\nprint(json.dumps({'x':v}))"
        for cap, failed in ((9, []), (1, ["always"])):
            _, rep, out = self.go(body, "{seed}", head=self.PLAIN, trace_args=["{trace}"], always=["f <= cap"], params={"cap": cap})
            self.assertEqual(rep["failed"], failed, out)
        self.assertRegex(rep["checks"]["always"]["says"], r"\(seed \d+\): cap 1, f \d\.\d+")
        self.refused("names no column", body, "{seed}", head=self.PLAIN, trace_args=["{trace}"], always=["cap >= 0"], params={"cap": 9})

    def test_a_model_that_writes_in_its_folder(self):
        shared = "import time\nopen('in.txt','w').write(str(seed)); time.sleep(.02)\nn=int(open('in.txt').read() or -1)\nprint(json.dumps({'x':n*7%5+rng.random()/9}))"
        code, rep, out = self.go(shared, "{seed}", head=self.PLAIN)
        self.assertEqual((code, round(rep["result"]["arms"]["null"]["mean"], 1)), (0, 2.1), out)
        self.assertIn("one at a time, because the model writes in.txt", out)
        out = self.go(shared.replace("str(seed)", "sys.argv[2]").replace("n*7%5", "n"), "{seed} {q}", ("sweep", "--set", "q=1,2", "--seeds", "3"), self.PLAIN)[2]
        self.assertIn("pick {'q': 2}", out)
        self.assertIn("one at a time", out)

    def test_what_one_run_leaves_for_the_next(self):
        kept = "import pathlib\np=pathlib.Path('n.txt'); n=int(p.read_text() if p.exists() else 0)+1; p.write_text(str(n))\nprint(json.dumps({'x':n+rng.random()}))"
        self.assertEqual(self.go(kept, "{seed}", head=self.PLAIN)[1]["failed"], ["repeat"])
        cache = "import os\nos.path.exists('c') or open('c','w').write('made once')\n" + self.ANY
        self.assertNotIn("one at a time", self.go(cache, "{seed}", head=self.PLAIN)[2])


def single(x):
    """The 32-bit number nearest to x."""
    return struct.unpack("f", struct.pack("f", x))[0]


def digits(n):
    return lambda x: f"{x:.{n}g}"


class Units(unittest.TestCase):
    """A stock in moles is the same stock as in nanomoles, and in every language that can write it. What its numbers cannot show is said."""

    go, PLAIN, LED = Critic.go, Untested.PLAIN, {"stock": "food", "in": ["got"], "out": ["ate"]}

    def store(self, unit=1.0, write=repr, lost=0.0, ticks=1, keep=float, flow=None, got=lambda r: r.uniform(.5, 1.5), ate=lambda r: r.uniform(.5, 1.5)):
        """300 days of a store of about 50 units that changes so many times a day. `keep` is how the model holds a number, `flow` how it holds what comes and
        goes, if that is another way; the share `lost` vanishes every day."""
        rng, food, flow = random.Random(1), keep(50 * unit), flow or keep
        start, rows = food, []
        for day in range(300):
            come, go, more, less = 0.0, 0.0, flow(got(rng) * unit / ticks), flow(ate(rng) * unit / ticks)
            for _ in range(ticks):
                food, come = keep(food + more), flow(come + more)
                food, go = keep(food - less), flow(go + less)
            food = keep(food - food * lost)
            rows.append({"day": str(day), "food": write(food), "got": write(come), "ate": write(go)})
        return rows, {**self.LED, "start": start}

    def test_a_ledger_in_any_unit_and_format(self):
        for name, write, keep, ticks in (("every digit", repr, float, 1), ("C", digits(6), float, 1), ("C#", digits(7), single, 60), ("32 bits", digits(9), single, 200)):
            for unit in (1e-18, 1e-9, 1, 1e6):
                with self.subTest(name, unit=unit):
                    self.assertEqual(sw.balance(*self.store(unit, write, 0, ticks, keep)), [])
                    self.assertNotIn("why", sw.balance(*self.store(unit, write, 1e-3, ticks, keep))[0])
        self.assertIn("write every digit", sw.balance(*self.store(1, digits(6), 0, 200, single))[0]["why"], "six digits do not show 32 bits")
        flows = dict(got=lambda r: r.uniform(1, 1.5), ate=lambda r: r.uniform(1, 1.5))
        self.assertEqual(sw.balance(*self.store(1, digits(7), 0, 60, single, **flows)), [], "seven digits in every column, whatever its size, are how C# writes 32 bits")
        self.assertTrue(sw.balance(*self.store(1800, lambda x: f"{x:.2f}", 5e-5, **flows)), "an account of 90,000.00 has seven digits too, but its flows have fewer")
        rows = [{**r, **{k: repr(float(r[k]) * 1e-15) for k in ("food", "got", "ate")}} for r in Ledger.rows(self, [(7, 5)])]
        self.assertEqual(sw.balance(rows, {**self.LED, "start": 1e-14}), [{"row": 7, "day": "7", "gap": 5e-15}])

    def test_a_stock_of_millions_in_32_bits(self):
        """150 million goes in steps of 16 there, and a hundred equal changes a day make that 1,600: few digits, though what comes and goes has many."""
        for flow, write in ((float, repr), (float, digits(9)), (single, digits(7))):
            for unit in (3e5, 3e6):
                with self.subTest(write(1 / 3), unit=unit):
                    self.assertEqual(sw.balance(*self.store(unit, write, 0, 100, single, flow)), [])
                    self.assertTrue(sw.balance(*self.store(unit, write, 1e-3, 100, single, flow)))
        full = [{"day": str(day), "food": "1000.0", "got": repr(12 + day / 7), "ate": repr(11.9 + day / 7)} for day in range(90)]
        self.assertTrue(sw.balance(full, {**self.LED, "start": 1000}), "a tank that is always full shows few digits too, and spills 0.1 a day")
        for name, purse in (("the cents are dropped", dict(unit=2000)), ("wages of 40/7 come as 5", dict(unit=200, got=lambda r: 1 / 35, ate=lambda r: 0))):
            with self.subTest(name):
                self.assertTrue(sw.balance(*self.store(keep=int, flow=float, **purse)), "whole numbers alone are no sign of 32 bits")

    def test_two_units_of_the_last_digit_are_no_leak(self):
        """Not even when they are missing only once: a row adds up four rounded numbers."""
        for gap, leaks in ((.1, 0), (.2, 0), (.3, 1)):
            food, rows, hazy = 50.0, [], {}
            for day in range(60):
                food += (.3 if day % 2 else -.3) - gap * (day == 30)
                rows.append({"day": str(day), "food": f"{food:.1f}", "got": "1.3" if day % 2 else "1.0", "ate": "1.0" if day % 2 else "1.3"})
            with self.subTest(gap):
                self.assertEqual(len(sw.balance(rows, {**self.LED, "start": 50}, hazy)), leaks)
                self.assertEqual("food" in hazy, not leaks)

    def test_a_flow_that_comes_back(self):
        """A third of a unit a day, written as 0.33, is wrong by as much every day. A tenth is right, and hides nothing."""
        for name, write, got, ate, small in (("a third", lambda x: f"{x:.2f}", lambda r: 1 / 3, lambda r: r.uniform(0, .6), 1e-3),
                                             ("tenths", repr, lambda r: r.randrange(5, 15) / 10, lambda r: 1.0, 1e-5)):
            with self.subTest(name):
                self.assertEqual(sw.balance(*self.store(1, write, 0, got=got, ate=ate)), [])
                self.assertTrue(sw.balance(*self.store(1, write, small, got=got, ate=ate)))
        rows, led = self.store()
        rounded = [{**r, "got": f"{float(r['got']):.1f}"} for r in rows]  # one column of three: these might be exact tenths, so it fails and says what to do
        self.assertIn("write every digit", sw.balance(rounded, led)[0]["why"])

    def test_what_few_digits_hide_is_said(self):
        body = ("w=open(sys.argv[4],'w') if len(sys.argv)>4 else None\nf=float(sys.argv[2])\nif w: w.write('t,f,a,b\\n')\nfor t in range(60):\n a,b=rng.uniform(.5,1.5),rng.uniform(.5,1.5)\n"
                " f+=a-b-float(sys.argv[3])\n if w: w.write('%d,%.1f,%.1f,%.1f\\n' % (t,f,a,b))\nif w: w.close()\nprint(json.dumps({'x':f}))")
        off = r"f is off by up to \d\.?\d* \(\d+(\.\d+)?% of the largest number in its ledger\)"
        for start, lost, word, says in ((500, 0, 2, rf"^every total balances at every row \(.*\); {off}, which few digits or 32-bit numbers explain$"),
                                        (9, 0, 1, rf"^cannot tell whether every total balances: {off}\. .* so would a small leak: write every digit"), (500, .5, 0, "^LEAK: seed 1: f is off by -0.")):
            code, rep, out = self.go(body, "{seed} {start} {lost}", head=self.PLAIN, params={"start": start, "lost": lost}, steps="none", trace_args=["{trace}"],
                                     ledgers=[{"stock": "f", "in": ["a"], "out": ["b"], "start": start}])
            self.assertEqual((code, rep["verdict"]), (word == 0, sw.VERDICTS[word]), out)
            self.assertRegex(rep["not_run"]["ledger"] if word == 1 else rep["checks"]["ledger"]["says"], says)

    def test_the_ledger_command_says_it_too(self):
        for unit, digits, lost, code, passed, note in ((1e-9, 17, 0, 0, True, None), (1, 6, 0, 0, True, "food is off by up to"), (1, 2, 0, 0, None, "so would a small leak"), (1e-9, 17, 1e-3, 1, False, None)):
            rows, led = self.store(unit, lambda x: f"{x:.{digits}g}", lost)
            with tempfile.TemporaryDirectory() as t:
                trace = pathlib.Path(t, "t.csv")
                trace.write_text("\n".join([",".join(rows[0]), *(",".join(r.values()) for r in rows)]))
                got, out, err = cli("ledger", trace, "--stock", "food", "--in", "got", "--out", "ate", "--start", led["start"])
            said = json.loads(out)
            self.assertEqual((got, said["pass"], said["total_gap"] < 0), (code, passed, passed is False), out + err)
            self.assertIn(note, said["note"]) if note else self.assertIsNone(said["note"])

    def test_an_answer_too_small_to_tell_from_dust(self):
        body, args, dust = "print(json.dumps({'x':float(sys.argv[3])*(1+(dt<1))*(1+rng.random()/9)}))", "{seed} {dt} {unit}", "too small to tell"
        for unit, twice, word in (("1", "2", 0), ("1e-9", "2e-9", 0), ("1e-15", "2e-15", 1)):  # x doubles at a smaller step
            code, rep, out = self.go(body, args, steps=Critic.DT, params={"unit": unit}, ledgers="none")
            self.assertEqual((code, rep["verdict"], dust in out), (word == 0, sw.VERDICTS[word], word == 1), out)
            out = self.go(body, args, ("sweep", "--set", f"unit={unit},{twice}"), params={"dt": 1})[2]
            self.assertEqual((dust in out, "not separable" in out), (word == 1, word == 1), out)
        for value, code in ((1.05e-15, 0), (3e-15, 1)):
            self.assertEqual(self.go(body, args, params={"unit": 1e-15, "dt": 1}, known=[{"metric": "x", "value": value, "tol": .05, "source": "test"}])[0], code)


class Comparing(unittest.TestCase):
    """What differs and what does not, on models of one line whose truth is known. `Model.run` is replaced, so no process starts."""

    DT, ORDER = [{"param": "dt", "value": 1.0}], {"param": "order", "values": ["listed"]}

    def go(self, model, *args, **spec):
        """model(r, seed, now): r draws new luck for every seed, option and setting; now holds the settings of the run."""
        def run(m, arm, seed, trace=None, over=None, asks=None):
            now = {**m.base, "arm": arm, **(over or {})}
            return {k: float(v) for k, v in model(random.Random(f"{seed}|{sorted(now.items(), key=str)}"), seed, now).items()}
        spec = {"question": "q", "run": "m {seed} {arm} {dt} {order} {k} {m}", "metric": "x", "ledgers": "no stock", **spec}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(sw.Model, "run", run):
            p, report = pathlib.Path(t, "trust.json"), pathlib.Path(t, "report.json")
            p.write_text(json.dumps(spec), encoding="utf-8")
            code, out, self.err = cli(args[0] if args else "check", p, *args[1:])
            self.assertNotIn("Traceback", self.err)
            rep = json.loads(report.read_text(encoding="utf-8"), parse_constant=self.fail) if report.is_file() else {}
        return code, rep, out

    def best(self, model, by, ties=(), **spec):
        _, rep, out = self.go(model, **{"arms": ["A", "B", "C"], "steps": "no step", **spec})
        self.assertIn(by, out)
        self.assertEqual(rep["result"]["ties"], list(ties), out)
        return rep["result"]["best"]

    def test_student_t(self):
        for n, miss, want in ((2, .05, 12.706), (3, .05, 4.303), (6, .05, 2.571), (30, .05, 2.045), (30, .01, 2.756), (31, .002, 3.385), (101, .05, 1.984), (1001, .01, 2.581)):
            self.assertAlmostEqual(sw.t_cut(n, miss), want, places=3)

    def test_the_metric_decides_among_those_that_meet_the_claim(self):
        x, among = {"A": 100, "B": 500, "C": 550}, "judged by x among the options that meet the claim"
        for fails, best, ties in ((15, "B", ()), (2, "B", ("C",)), (1, "C", ())):  # C breaks its claim in so many of 30 runs; 28 of 30 may be 95%
            self.assertEqual(self.best(lambda r, seed, now: {"x": x[now["arm"]] + r.gauss(0, 5), "ok": now["arm"] != "C" or seed > fails}, among, ties, holds="ok == 1"), best)

    def lucky(self, late, others=10 ** 6, **spec):
        """C earns most. It holds in 29 of its first 30 runs, and on seeds that nobody has used it fails in one of `late`. A and B fail in one
        of `others`."""
        x = {"A": 100, "B": 110, "C": 130}

        def model(r, seed, now):
            fails = seed % others == 0 if now["arm"] != "C" else seed == 7 if seed <= 30 else seed % late == 0
            return {"x": x[now["arm"]] + r.gauss(0, 5), "ok": not fails}
        _, rep, out = self.go(model, **{"arms": ["A", "B", "C"], "steps": "no step", "holds": "ok == 1", **spec})
        return rep["result"]["best"], rep["result"]["ties"], out

    def test_the_best_option_does_not_hold_its_claim_by_luck(self):
        for late, best, ties, says in (
                (5, "B", [], r"- C: .* in 8\d\.\d% of \d\d runs \(.*\), needs 95%"),
                (13, "B", ["C"], r"- Best: B, not separable from C \(if its claim holds\); judged by x among"),
                (10 ** 6, "C", [], r"- C: .* in 98\.7% of 82 runs \(9\d% to 100%\), needs 95%")):
            *got, out = self.lucky(late)
            self.assertEqual(got, [best, ties], out)
            self.assertRegex(out, says)
            self.assertIn("30 seeds per arm, and ", out)

    def test_what_failed_on_further_seeds_stays_out(self):
        """At a smaller step and in another order it has its first seeds only, and there the same luck."""
        best, ties, out = self.lucky(5, steps=self.DT, order=self.ORDER, params={"order": "shuffled"})
        self.assertEqual((best, ties), ("B", []), out)
        self.assertRegex(out, r"\| dt 1 \| B \|.*, holds 8\d\.\d% of \d\d runs \|\n\| dt 0\.5 \| B \|.*, holds 97% \|\n\| dt 0\.25 \| B \|")

    def test_no_option_meets_the_claim_although_one_looked_as_if(self):
        """Its further runs count then too, at every step: with them C holds more often than the others, or less often."""
        for late, others, best in ((5, 2, "C"), (2, 10, "B")):
            got, ties, out = self.lucky(late, others, steps=self.DT)
            self.assertEqual(got, best, out)
            self.assertRegex(out, rf"\| dt 1 \| {best} \|.*\n\| dt 0\.5 \| {best} \|.*\n\| dt 0\.25 \| {best} \|")
            self.assertIn("judged by how often it holds, then by x", out)

    def test_two_that_hold_equally_often_at_a_smaller_step(self):
        """The metric decides between them, not the rounding of 16/30 and 17/30 at the first step."""
        first = {"A": 16, "B": 17}

        def model(r, seed, now):
            return {"x": (130 if now["arm"] == "B" else 100) + r.gauss(0, 5), "ok": seed <= (first[now["arm"]] if now["dt"] == 1 else 18)}
        out = self.go(model, arms=["A", "B"], holds="ok == 1", steps=self.DT)[2]
        self.assertRegex(out, r"\| dt 1 \| B \|.*\n\| dt 0\.5 \| B \|.*\n\| dt 0\.25 \| B \|")

    def test_what_is_said_about_the_claim_is_true(self):
        """An option that holds in 28 of 30 runs may well hold in 95%. A smaller step keeps the yardstick of the first one, whatever the claims do there."""
        def model(r, seed, now):
            return {"x": 100 + r.gauss(0, 5), "ok": seed > fails or (now["dt"] < 1) == better}
        for fails, better, steps, says in (
                (2, True, "no step", "no option met the claim in these runs, but more seeds may show that one does; judged by how often it holds, then by x"),
                (15, True, "no step", "no option meets the claim, so judged by how often it holds, then by x"),
                (15, True, self.DT, "judged by how often the claim holds, then by x"),
                (15, False, self.DT, "judged by x, though no option met the claim here")):
            out = self.go(model, arms=["A", "B"], holds="ok == 1", steps=steps, **({} if steps == self.DT else {"params": {"dt": 1}}))[2]
            last = [line for line in out.splitlines() if line.startswith("- Best: ")][-1]
            self.assertEqual(last.split("; ", 1)[1], says, out)

    def test_a_needed_share_is_not_rounded(self):
        """99.5% are not 100%, and an option may hold in 99.7%."""
        self.assertIn("(83% to 99%), needs 99.5%", self.lucky(10 ** 6, need=.995)[2])
        out = self.sweep(lambda r, seed, now: {"x": now["k"] + r.gauss(0, 1), "ok": seed % 10 > 0}, "--set", "k=1,2", holds="ok == 1", need=.995)
        self.assertIn("no setting holds in 99.5% of runs", out)

    def test_a_clear_winner_takes_few_more_runs(self):
        for spec, more in (({}, 27), ({"seeds": 100}, 0), ({"need": .5}, 0), ({"seeds": 6}, 0), ({"holds": None}, 0), ({"arms": ["C"]}, 0)):
            spec = {"arms": ["A", "B", "C"], "holds": "ok == 1", "seeds": 30, "steps": "no step", **spec}
            _, rep, out = self.go(lambda r, seed, now: {"x": "ABC".index(now["arm"]) * 20 + r.gauss(0, 5), "ok": 1, "seen": seed}, **spec)
            c = rep["result"]["arms"]["C"]
            self.assertEqual((rep["result"]["best"], c.get("claim_runs", c["n"]) - c["n"]), ("C", more), out)
            self.assertIn(f"about {len(spec['arms']) * (spec['seeds'] + 2) + more} runs at", self.err)

    def test_a_model_with_a_limited_number_of_seeds(self):
        """A seed may be a year of the past, and there are no more of them than the trust file names, or not many."""
        def model(r, seed, now):
            if seed > last:
                raise sw.Bad(f"the model stopped with exit code 1: python model.py --year {seed}\nIndexError")
            return {"x": (120 if now["arm"] == "A" else 100) + r.gauss(0, 5), "ok": seed != 40}
        no_more = "; the claim of arm A may hold by luck, because it could not be tried on more seeds: the model stopped with exit code 1: python model.py --year "
        for last, more in ((30, ""), (60, ", and 19 more for arm A, because what looks best may hold its claim by luck")):
            code, rep, out = self.go(model, arms=["A", "B"], steps="no step", holds="ok == 1")
            self.assertEqual((code, rep["verdict"], rep["result"]["best"]), (0, "CHECKS INCOMPLETE", "A"), out)
            self.assertIn("| seeds | cannot tell | 30 seeds per arm" + more + no_more, out)

    def test_the_claim_decides_when_no_option_meets_it(self):
        x, none = {"A": 500, "B": 100, "C": 300}, "no option meets the claim, so judged by how often it holds, then by x"
        for tenths, best in (({"A": 2, "B": 8, "C": 2}, "B"), ({"A": 0, "B": 0, "C": 0}, "A")):
            self.assertEqual(self.best(lambda r, seed, now: {"x": x[now["arm"]] + r.gauss(0, 5), "ok": seed % 10 < tenths[now["arm"]]}, none, holds="ok == 1"), best)

    def test_a_claim_between_steps(self):
        for fails, code, says in ((0, 0, "same conclusion"), (2, 0, "same conclusion"), (4, 1, "CANNOT TELL at this step"), (15, 1, "UNRELIABLE at this step")):
            got, rep, out = self.go(lambda r, seed, now: {"x": 100 + r.gauss(0, 5), "ok": now["dt"] == 1 or seed > fails}, holds="ok == 1", steps=self.DT)
            self.assertEqual(got, code, out)
            self.assertIn(says, rep["checks"]["step"]["says"])
            self.assertEqual("use more seeds" in out, fails == 4)
            self.assertRegex(out, r"\| dt 0.25 \| \d+(\.\d+)? ± \d+(\.\d+)?, holds %d%% \|" % round((30 - fails) / .3))

    def test_noise_that_hides_a_change(self):
        for mean, more, code, step in ((100, {}, 0, "cannot tell"), (170, {}, 1, "**FAIL**"), (100, {"tol": 0}, 0, "cannot tell"), (100, {"tol_abs": 60}, 0, "pass"), (100, {"seeds": 400}, 0, "pass")):
            got, rep, out = self.go(lambda r, seed, now: {"x": r.gauss(100 if now["dt"] == 1 else mean, 60)}, steps=self.DT, **more)
            self.assertEqual(got, code, out)
            self.assertIn(f"| step | {step} |", out)
            self.assertEqual(rep["verdict"], sw.VERDICTS[["**FAIL**", "cannot tell", "pass"].index(step)])
        self.assertIn("a change in a mean below 11% would not show", out)
        for mean, advice in ((100, "Use more seeds, about 100, or set"), (5, 'of it. Set "tol_abs"')):
            self.assertIn(advice, self.go(lambda r, seed, now: {"x": r.gauss(mean, 60)}, steps=self.DT)[2])

    def test_a_lead_that_is_only_step_error(self):
        def model(sd, far=0):
            return lambda r, seed, now: {"x": 100 + (4 - far if now["arm"] == "A" else -4 - far) * now["dt"] + r.gauss(0, sd)}
        code, _, out = self.go(model(3), arms=["A", "B"], steps=self.DT)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"the lead of A over B goes from \d")
        code, rep, out = self.go(model(10), arms=["A", "B"], steps=self.DT)
        self.assertEqual((code, rep["result"]["best"], rep["result"]["ties"]), (0, "A", ["B"]), out)
        self.assertIn("Best: A, not separable from B (at dt 0.25); judged by x", out)
        for error, failed in ((4, ["step"]), (1, [])):  # equal but for the step, and without randomness: at some step the lead no longer matters
            code, rep, out = self.go(lambda r, seed, now: {"x": 100 + (error if now["arm"] == "A" else -error) * now["dt"]}, arms=["A", "B"], steps=self.DT, seeds="nothing is drawn")
            self.assertEqual((rep["failed"], rep["result"]["ties"]), (failed, ["B"][:not failed]), out)

    def test_a_lead_in_another_order(self):
        for shift, says in ((0, "| order | pass |"), (6, "the lead of A over B goes from"), (12, "best goes from A to B")):
            code, _, out = self.go(lambda r, seed, now: {"x": (103 if now["arm"] == "A" else 97) + r.gauss(0, 3) - shift * (now["arm"] == "A" and now["order"] == "listed")},
                                   arms=["A", "B"], order=self.ORDER, params={"order": "shuffled"}, steps="no step")
            self.assertEqual(code, shift > 0, out)
            self.assertIn(says, out)

    def test_an_option_that_joins_or_leaves_the_contest(self):
        """At the smaller step B may meet the claim it missed, or A may miss the one it met. Either can be luck, but A no longer leads for sure."""
        two = {"order": {"param": "order", "values": [1, 2]}, "params": {"order": 0}}
        for seeds, b, fails, more in ((30, 150, {"A": (0, 0), "B": (6, 2)}, {}), (60, 90, {"A": (0, 7), "B": (0, 0)}, two)):  # so many runs break the claim, at the big step and below it
            code, _, out = self.go(lambda r, seed, now: {"x": {"A": 100, "B": b}[now["arm"]] + r.gauss(0, 5), "ok": seed > fails[now["arm"]][now["dt"] < 1]},
                                   arms=["A", "B"], holds="ok == 1", steps=self.DT, seeds=seeds, **more)
            self.assertEqual(code, 0, out)
            self.assertIn("Best: A, not separable from B (at dt 0.25)", out)

    def test_a_spread_that_is_only_step_error(self):
        """The mean hardly moves, but how bad it can get comes from the big step."""
        def kept(big, small, mean=200):  # luck that is the same at every step, as in a model that draws its weather by the day
            return lambda r, seed, now: {"x": mean + random.Random(seed).gauss(0, 1) * (big if now["dt"] == 1 else small)}

        def fresh(big, small):
            return lambda r, seed, now: {"x": 200 + r.gauss(0, big if now["dt"] == 1 else small)}
        for name, model, more, code in (("herd", fresh(38, .3), {}, 1), ("honest", fresh(38, 38), {}, 0), ("allowed", fresh(38, .3), {"tol_abs": 150}, 0), ("halved", kept(40, 20), {}, 1),
                                        ("doubled", kept(20, 40), {}, 1), ("small beside the mean", kept(6, 3), {}, 0), ("small", kept(40, 39), {}, 0), ("small, mean 0", kept(10, 9.8, 0), {}, 0),
                                        ("halved, mean 0", kept(10, 5, 0), {"tol_abs": 2}, 1), ("allowed, mean 0", kept(10, 5, 0), {"tol_abs": 20}, 0)):
            got, rep, out = self.go(model, steps=self.DT, **more)
            self.assertEqual(got, code, name + out)
            self.assertRegex(rep["checks"]["step"]["says"], "UNRELIABLE.*: most runs lie between .* and .*, then between .* and " if code else "same conclusion", name)
        rep = self.go(lambda r, seed, now: {"x": 100 * (now["dt"] == 1 and seed % 2)}, steps=self.DT, seeds=6)[1]
        self.assertEqual(rep["failed"], ["seeds"])  # three of six runs give 100: seen from half way, all six would lie 50 away and nothing would be luck

    def test_a_fault_that_only_the_middle_step_shows(self):
        """abs(t % 1) < dt / 2 misses every second delivery at dt 0.1 and at 0.025, and three of four at 0.05."""
        for middle, code in ((1240, 1), (2420, 0)):
            got, rep, out = self.go(lambda r, seed, now: {"x": {1: 2440, .5: middle, .25: 2399}[now["dt"]] + r.gauss(0, 50)}, steps=self.DT)
            self.assertEqual(got, code, out)
            self.assertIn("UNRELIABLE at this step: dt 1 to 0.25: at 0.5 only: mean goes from 24" if code else "same conclusion", rep["checks"]["step"]["says"])
            self.assertNotIn("Result at the smaller step", out)
        got, _, out = self.go(lambda r, seed, now: {"x": (120 if (now["arm"] == "A") == (now["dt"] != .5) else 100) + r.gauss(0, 5)}, arms=["A", "B"], steps=self.DT)
        self.assertEqual(got, 1, out)
        self.assertIn("at 0.5 only: best goes from A to B", out)

    def test_a_whole_step_goes_to_sizes_that_divide_it(self):
        """No week ends on a step of 3 days, so there a weekly market is missed. That is no fault of a model that steps by the week."""
        for start, tried in ((7, [7, 1]), (14, [14, 7, 2]), (30, [30, 15, 6]), (4, [4, 2, 1]), (2, [2, 1]), (1, None), (7.5, None), (2_000_003, None)):
            got, rep, out = self.go(lambda r, seed, now: {"x": (300 if start % now["dt"] == 0 else 100) + r.gauss(0, 5)}, steps=[{"param": "dt", "value": start, "whole": True}])
            self.assertEqual((got, rep and rep["checks"]["step"]["steps"][0]["tried"]), (0, tried) if tried else (2, {}), out)

    def test_a_price_does_not_show_that_an_option_is_used(self):
        """It is worked out from the option, so a model that ignores the option prints it too."""
        def check(prints, twins, **spec):
            """prints(option, luck, dt): the luck of a seed is the same for every option."""
            spec = {"arms": [200, 300, 400], "better": "lower", "holds": "ok == 1", "steps": "no step", **spec}
            _, rep, out = self.go(lambda r, seed, now: prints(now["arm"], random.Random(seed).uniform(.5, .9), now.get("dt", 1)),
                                  **{k: v for k, v in spec.items() if v})
            self.assertEqual(rep["result"]["twins"], twins, out)
            self.assertEqual("options" in rep["not_run"], len(twins) == 2, "no option can be told from another")
            self.assertEqual(out.count("gives exactly the same output as"), len(twins) % 2, "a pair is named once, and not beside that row")
            self.assertNotIn("the same amount", out)
            return rep["verdict"], rep["not_run"].get("options"), out
        every = {"300": 200, "400": 200}
        verdict, says, _ = check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": 300 * luck, "lined": a == 200}, every)
        self.assertEqual(verdict, "CHECKS INCOMPLETE")
        self.assertRegex(says, "the same output in every run but for lined, x, which luck never changes, .* print another number that it should")
        self.assertEqual(check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": a * luck}, {})[0], "PASSED THE CHECKS LISTED")
        check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": 300 * luck}, every, holds="ok == 1 and x < 900")
        check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1}, every)
        check(lambda a, luck, dt: {"x": 1.5 * a, "alive": 20}, every, holds="alive == 20")
        verdict, _, out = check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": max(a, 300) * luck}, {"300": 200})
        self.assertEqual(verdict, "PASSED THE CHECKS LISTED", "one of three is ignored")
        self.assertIn("- 300 gives exactly the same output as 200 in every run but for x, which luck never changes: the model may ignore", out)
        _, _, out = check(lambda a, luck, dt: {"x": max(a, 300) * luck * dt}, {"300": 200}, holds=None, steps=self.DT)
        self.assertIn("## Result at the smaller step", out)
        # what the question asks for shows it, although luck never changes it
        check(lambda a, luck, dt: {"x": 1.5 * a, "ok": a > 200, "rain": luck}, {"400": 300})
        check(lambda a, luck, dt: {"x": 900 / a, "rain": luck}, {}, holds=None)
        check(lambda a, luck, dt: {"x": 900 / a}, {}, holds="x < 9")
        check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": a * luck}, {}, seeds=1)  # one seed does not tell what luck changes
        # without luck a smaller step can show it, and without a step nothing can. That the model prints the step is no help
        for steps, twins in ((self.DT, every), ("no step", {})):
            check(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": 120 - 5 * dt}, twins, steps=steps, seeds="no randomness")
        check(lambda a, luck, dt: {"x": 900 / a, "ok": 1, "minutes": 60 * dt}, {}, steps=[{**self.DT[0], "same_ok": "flows are constant"}], seeds="no randomness")

    def test_a_price_added_up_day_by_day_does_not_show_it_either(self):
        """A smaller step changes it by rounding dust, or by one step more, and luck by dust where a run goes from event to event."""
        def twins(prints, arms=(200, 300, 400), **spec):
            _, rep, out = self.go(lambda r, seed, now: prints(now["arm"], random.Random(seed).random(), now["dt"]),
                                  **{"arms": list(arms), "better": "lower", "holds": "ok == 1", "steps": self.DT, **spec})
            return rep["result"]["twins"], out
        for more in (1e-13, 0.0008):
            for arms in ((200, 300, 400), (0, 300, 400)):
                got, out = twins(lambda a, luck, dt: {"x": 1.5 * a * (1 + more * dt), "ok": 1, "low": 300 * luck - dt}, arms)
                self.assertEqual(got, {"300": arms[0], "400": arms[0]}, out)
            for less in (1, 0):  # without luck, another number has to change with the step, or nothing says that this one is a price
                got, out = twins(lambda a, luck, dt: {"x": 1.5 * a * (1 + more * dt), "ok": 1, "low": 300 - less * dt}, seeds="no randomness")
                self.assertEqual(got, {"300": 200, "400": 200} if less else {}, out)
        got, out = twins(lambda a, luck, dt: {"x": 1.5 * a * (1 + 1e-13 * luck), "ok": 1, "low": 300 * luck - dt})
        self.assertEqual(got, {"300": 200, "400": 200}, out)
        self.assertIn("output in every run but for x, which luck never changes", out)
        for digits in (2, 0):  # money is rounded, so the shares are not quite the same
            got, out = twins(lambda a, luck, dt: {"x": round(7.31 * a * (1 + 0.0008 * dt), digits), "ok": 1, "low": 300 * luck - dt})
            self.assertEqual(got, {"300": 200, "400": 200}, out)
        # What is left of three doses changes by the same share too. Without luck, a claim about it says that it is no price.
        for seeds, holds, same in (("no randomness", "x < 500", False), ("no randomness", "ok == 1", True), (30, "ok == 1 and x < 500", True)):
            got, out = twins(lambda a, luck, dt: {"x": 1.5 * a * (1 - 0.02 * dt), "ok": 1, "peak_hour": 2 + dt, "rain": luck * (seeds == 30)},
                             seeds=seeds, holds=holds)
            self.assertEqual(got, {"300": 200, "400": 200} if same else {}, out)
        # results: the step changes them by another share for each option, or only for one
        self.assertEqual(twins(lambda a, luck, dt: {"x": a * (3 - a * dt / 4000), "ok": 1, "rain": luck})[0], {})
        got, out = twins(lambda a, luck, dt: {"x": max(0, 350 - a) * (1 + 1e-13 * dt), "ok": 1, "rain": 80 + 1e-11 * dt}, seeds="no randomness")
        self.assertEqual((got, "| options |" in out), ({}, False), "constant flows are exact at every step size")
        # tanks with a fine step, a finer one and a coarse one, and one in whole litres; nothing else that is printed shows the option
        for low in (lambda a, dt: a - 100 - 1e-4 * dt, lambda a, dt: (a - 100) * (1 + 1e-11 * a * dt), lambda a, dt: a - 100 - dt, lambda a, dt: round(20 * a - 3800 - 3 * dt)):
            got, out = twins(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "low": low(a, dt), "rain": 80 + dt}, seeds="no randomness")
            self.assertEqual(got, {}, out)
        self.assertEqual(twins(lambda a, luck, dt: {"x": 900 * (a > 0), "ok": 1, "spoiled": (a == 0) * (40 - 3 * dt), "rain": luck}, (0, 1))[0], {})
        self.assertEqual(twins(lambda a, luck, dt: {"x": 1.5 * a, "ok": 1, "rain": luck, "late": (a == 300) * (9 + dt)})[0], {"400": 200})

    def test_options_that_differ_by_a_price_only(self):
        """Income less the price: the model may ignore the option all the same. A larger stock at the start looks like that too, so it is only said."""
        for income, said in ((lambda a, luck: 900 * luck, "- 300, 400 and 200 differ in x by"), (lambda a, luck: 3 * a * luck, ""),
                             (lambda a, luck: 3 * min(a, 300) * luck, "- 400 and 300 differ in x by"), (lambda a, luck: {200: 0, 300: 900 * luck, 400: 900}[a], "")):
            _, rep, out = self.go(lambda r, seed, now: {"x": income(now["arm"], random.Random(seed).random()) - 1.5 * now["arm"]},
                                  arms=[200, 300, 400], steps="no step")
            self.assertEqual((rep["verdict"], rep["result"]["twins"]), ("PASSED THE CHECKS LISTED", {}), out)
            self.assertEqual(out.count("by the same amount in every run"), int(bool(said)), out)
            self.assertIn(said, out)
        for grid, said in (("k=1,2,3", 1), ("k=1", 0)):
            out = self.sweep(lambda r, seed, now: {"x": 1.5 * now["k"] + 1e-13 * seed, "ok": 1, "low": random.Random(seed).random()}, "--set", grid, holds="ok == 1")
            for words in ("every setting gives exactly the same output", "output but for x, which luck never changes, so none of them may be wired"):
                self.assertEqual(out.count(words), said, out)

    def test_how_often_a_check_is_wrong(self):
        """`python tests/rates.py` measures every case with more runs."""
        for name, reps, low, high in (("honest: one number, noise 10%", 100, 0, 5), ("honest: three equal options, two steps, two orders", 40, 0, 2),
                                      ("honest: the same with a claim true in 50%", 40, 0, 2), ("faulty: claim falls from 100% to 80%", 100, 80, 100),
                                      ("faulty: runs spread by 40%, at a smaller step by 10%", 40, 38, 40)):
            _, spec, model = rates.CASES[name]
            with tempfile.TemporaryDirectory() as t, mock.patch.object(sw.Model, "run"), contextlib.redirect_stderr(io.StringIO()):
                got = [rates.outcome(sw, {**rates.SPEC, **spec}, model, rep, pathlib.Path(t))[0] for rep in range(reps)].count("fail")
            self.assertTrue(low <= got <= high, f"{name}: {got} of {reps} failed")

    def test_one_seed(self):
        code, rep, out = self.go(lambda r, seed, now: {"x": 100 + r.gauss(0, 5), "ok": 1}, "check", "--seeds", "1", arms=["A", "B"], holds="ok == 1", steps=self.DT, order=self.ORDER, params={"order": "shuffled"})
        self.assertEqual((code, rep["failed"]), (1, ["seeds"]), out)
        self.assertNotRegex(out, r"\b(inf|nan)")
        self.assertIn("even a doubled mean would not show", out)
        self.assertNotIn("with every seed", out)

    def test_numbers_near_zero_and_dust(self):
        for model, says in ((lambda r, seed, now: {"x": r.gauss(0, 5)}, "a change in a mean below 6 would not show |"),  # a share of nothing says nothing
                            (lambda r, seed, now: {"x": 2440 + r.choice((0, 5e-13))}, "- x 2440\n")):  # what rounding leaves behind is no spread
            code, _, out = self.go(model, steps=self.DT, tol_abs=6)
            self.assertEqual(code, 0, out)
            self.assertIn(says, out)

    # ---- sweep: r of seeds from 100001 on are the fresh ones

    def sweep(self, model, *args, **spec):
        return self.go(model, "sweep", *args, **{"params": {"k": 1, "m": "a"}, **spec})[2]

    def test_sweep_compares_on_fresh_seeds_with_a_claim_too(self):
        first, fresh = {1: 100, 2: 110, 3: 120}, {1: 100, 2: 110, 3: 90}
        out = self.sweep(lambda r, seed, now: {"x": (first if seed < 1000 else fresh)[now["k"]] + r.gauss(0, 3), "ok": 1}, "--set", "k=1,2,3", holds="ok == 1")
        self.assertRegex(out, r"\{'k': 3\} looked best first \(1\d\d.*\) but gave (8|9)\d.* on fresh seeds; 3 of 3 settings were tried on them\npick \{'k': 2\}: on 60 fresh seeds x 1\d\d.* ± .*, holds 100% \(94% to 100%\), needs 95%")
        out = self.sweep(lambda r, seed, now: {"x": first[now["k"]] + r.gauss(0, 3), "ok": now["k"] < 3 or seed < 1000}, "--set", "k=1,2,3", holds="ok == 1")
        self.assertRegex(out, r"\{'k': 3\} looked best first, but the claim held in only 0% of the runs on fresh seeds; 3 of 3 settings were tried on them\npick \{'k': 2\}")

    def test_sweep_looks_again_near_the_limit(self):
        for late, pick in ((30, 1), (2, 2)):  # k=2 fails in 3 of the first 60 fresh runs, then in `late` of the next 120
            out = self.sweep(lambda r, seed, now: {"x": now["k"], "luck": r.random(), "ok": now["k"] == 1 or seed < 1000 or seed > 100003 and not 100060 < seed <= 100060 + late},
                             "--set", "k=1,2", "--largest", "k", holds="ok == 1")
            self.assertIn(f"pick {{'k': {pick}}}", out)
        self.assertIn("on 180 fresh seeds", out)
        self.assertIn("k=2 is the largest value tried, so the limit may lie beyond it", out)

    def test_a_sweep_of_many_settings_is_not_won_by_luck(self):
        """Every setting but `good` meets its claim in 92% of the runs, and 95% are needed. The more there are, the surer it is that one looks good."""
        for good in (20, None):
            outs = [self.sweep(lambda r, seed, now: {"x": now["k"] + r.gauss(0, 3), "ok": r.random() < (.99 if now["k"] == good else .92)},
                               "--set", "k=" + ",".join(map(str, range(40))), holds="ok == 1", workers=1, params={"k": 1, "m": rep}) for rep in range(9)]
            self.assertGreaterEqual(sum((f"pick {{'k': {good}}}" if good else "no setting holds in 95% of runs") in out for out in outs), 8, "".join(outs))
        self.assertRegex(outs[0], r"no setting holds in 95% of runs: of 40 settings \d+ met the claim on the first 30 seeds, none of them on fresh ones")

    def test_sweep_picks_by_the_metric_beside_the_edge(self):
        for m in (["--set", "m=a,b"], ["--set", "m=b", "--set", "m=a"]):  # a name given twice adds its values
            out = self.sweep(lambda r, seed, now: {"x": (200 if now["m"] == "b" else 100) + r.gauss(0, 3), "ok": now["k"] < 3}, "--set", "k=1,2,3", *m, "--largest", "k", holds="ok == 1")
            self.assertIn("pick {'k': 2, 'm': 'b'}", out)
            self.assertNotIn("the limit may lie beyond", out)

    def test_sweep_names_what_it_cannot_separate(self):
        self.assertRegex(self.sweep(lambda r, seed, now: {"x": 100 * (now["k"] < 3) + r.gauss(0, 9)}, "--set", "k=1,2,3"), r"\nnot separable from \{'k': [12]\} on these seeds")


if __name__ == "__main__":
    unittest.main()
