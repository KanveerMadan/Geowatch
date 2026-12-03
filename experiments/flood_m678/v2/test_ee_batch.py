import importlib.util, os, numpy as np
from affine import Affine
sp = importlib.util.spec_from_file_location("b", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ee_batch.py")); B = importlib.util.module_from_spec(sp); sp.loader.exec_module(B)
T = Affine(30, 0, 1000, 0, -30, 9000)
def world(t, s, limit):
    if s[0] * s[1] > limit: raise RuntimeError("User memory limit exceeded.")
    r, c = np.mgrid[:s[0], :s[1]]; x, y = t * (c + .5, r + .5); return {"a": x * 3 + y}
def test_split_same_cells():
    assert np.array_equal(B.split_pixels(lambda t, s: world(t, s, 20000), T, (267, 401))["a"], world(T, (267, 401), 1e9)["a"])
def test_other_errors_raise():
    def f(t, s): raise ValueError("no image")
    try: B.split_pixels(f, T, (400, 400)); assert False
    except ValueError: pass
def test_gate_when_round3_unscored(monkeypatch=None):
    B.R3_SCORED = "/nonexistent"; assert B.round3_active()
if __name__ == "__main__":
    test_split_same_cells(); test_other_errors_raise(); test_gate_when_round3_unscored(); print("3 passed")
