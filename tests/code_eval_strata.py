import glob
import json
import os
import re
import sys
import urllib.request

BASE = "http://127.0.0.1:18301/v1"


def _keys():
    """Candidate API keys for the Strata engine (port 18301 runs lan -> key required)."""
    out = []
    env = os.environ.get("STRATA_API_KEY", "").strip()
    if env:
        out.append(env)
    base = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Strata", "launch")
    for p in glob.glob(os.path.join(base, "*.json")):
        try:
            k = json.load(open(p, encoding="utf-8")).get("api_key")
            if isinstance(k, str) and k:
                out.append(k)
        except Exception:
            pass
    return list(dict.fromkeys(k for k in out if k))


KEY = (_keys() or [None])[0]

TASKS = [
    ("is_palindrome", '''def is_palindrome(s: str) -> bool:
    """Return True if s is a palindrome, ignoring non-alphanumeric chars and case."""
''', '''
assert is_palindrome("A man, a plan, a canal: Panama") == True
assert is_palindrome("race a car") == False
assert is_palindrome("") == True
assert is_palindrome("0P") == False
'''),
    ("two_sum", '''def two_sum(nums: list[int], target: int) -> list[int]:
    """Return the indices of the two numbers that add up to target (exactly one solution exists)."""
''', '''
assert two_sum([2,7,11,15], 9) == [0,1]
assert two_sum([3,2,4], 6) == [1,2]
assert two_sum([3,3], 6) == [0,1]
'''),
    ("merge_intervals", '''def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    """Merge overlapping intervals; return them sorted by start."""
''', '''
assert merge_intervals([[1,3],[2,6],[8,10],[15,18]]) == [[1,6],[8,10],[15,18]]
assert merge_intervals([[1,4],[4,5]]) == [[1,5]]
assert merge_intervals([]) == []
'''),
    ("max_subarray", '''def max_subarray(nums: list[int]) -> int:
    """Return the sum of the contiguous subarray with the largest sum (Kadane)."""
''', '''
assert max_subarray([-2,1,-3,4,-1,2,1,-5,4]) == 6
assert max_subarray([1]) == 1
assert max_subarray([-5,-2,-8]) == -2
'''),
    ("lru_cache", '''class LRUCache:
    """Least-recently-used cache. __init__(self, capacity: int); get(key) -> int (-1 if missing, marks used);
    put(key, value) inserts/updates and evicts the least recently used when over capacity."""
''', '''
c = LRUCache(2)
c.put(1, 1); c.put(2, 2)
assert c.get(1) == 1
c.put(3, 3)
assert c.get(2) == -1
c.put(4, 4)
assert c.get(1) == -1
assert c.get(3) == 3
assert c.get(4) == 4
c2 = LRUCache(1)
c2.put(2, 1); assert c2.get(2) == 1
c2.put(3, 2); assert c2.get(2) == -1; assert c2.get(3) == 2
'''),
    ("median_two_sorted", '''def find_median_sorted_arrays(a: list[int], b: list[int]) -> float:
    """Return the median of two sorted arrays combined (O(log(m+n)) is ideal, any correct solution passes)."""
''', '''
assert abs(find_median_sorted_arrays([1,3],[2]) - 2.0) < 1e-9
assert abs(find_median_sorted_arrays([1,2],[3,4]) - 2.5) < 1e-9
assert abs(find_median_sorted_arrays([],[1]) - 1.0) < 1e-9
'''),
    ("edit_distance", '''def edit_distance(a: str, b: str) -> int:
    """Return the minimum number of single-character insert/delete/replace operations to turn a into b."""
''', '''
assert edit_distance("horse", "ros") == 3
assert edit_distance("intention", "execution") == 5
assert edit_distance("", "abc") == 3
'''),
    ("topo_sort_cycle", '''def topo_order(n: int, edges: list[tuple[int,int]]) -> list[int] | None:
    """Edges (u, v) mean u must come before v. Return a valid topological order of 0..n-1,
    or None if the graph has a cycle."""
''', '''
import itertools
def ok(order, n, edges):
    if order is None or sorted(order) != list(range(n)): return False
    pos = {x:i for i,x in enumerate(order)}
    return all(pos[u] < pos[v] for u,v in edges)
o = topo_order(4, [(0,1),(1,2),(2,3)])
assert ok(o, 4, [(0,1),(1,2),(2,3)])
o = topo_order(3, [(0,1),(1,0)])
assert o is None
o = topo_order(3, [])
assert ok(o, 3, [])
o = topo_order(4, [(0,1),(2,3)])
assert ok(o, 4, [(0,1),(2,3)])
'''),
]


def ask(prompt, max_tokens=2200):
    payload = {"model": None, "messages": [
        {"role": "system", "content": "You are a careful Python programmer. Reply with one ```python code block only, no explanation."},
        {"role": "user", "content": prompt}],
        "max_tokens": max_tokens, "stream": False, "temperature": 0,
        "reasoning_effort": "high"}
    ms = json.loads(urllib.request.urlopen(BASE + "/models", timeout=10).read())
    payload["model"] = ms["data"][0]["id"]
    body = json.dumps(payload).encode()
    hdrs = {"Content-Type": "application/json"}
    if KEY:
        hdrs["Authorization"] = "Bearer " + KEY
    req = urllib.request.Request(BASE + "/chat/completions", data=body, headers=hdrs)
    with urllib.request.urlopen(req, timeout=1200) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    msg = (d.get("choices") or [{}])[0].get("message", {})
    text = (msg.get("content") or "")
    return text


def extract(text):
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    return m.group(1) if m else text


def run_one(name, code, tests):
    ns = {}
    try:
        exec(code, ns)
    except Exception as e:
        return False, "exec:%s" % type(e).__name__
    try:
        exec(tests, ns)
    except AssertionError:
        return False, "assert"
    except Exception as e:
        return False, "test:%s" % type(e).__name__
    return True, "ok"


def main():
    ms = json.loads(urllib.request.urlopen(BASE + "/models", timeout=10).read())
    midd = ms["data"][0]["id"]
    passed = 0
    for name, sig, tests in TASKS:
        prompt = "Complete the following Python code:\n\n```python\n" + sig + "```\n"
        try:
            text = ask(prompt)
            code = extract(text)
            ok, why = run_one(name, code, tests)
        except Exception as e:
            ok, why = False, "call:%s" % type(e).__name__
        passed += 1 if ok else 0
        print("%-20s %s %s" % (name, "PASS" if ok else "FAIL", "" if ok else why), flush=True)
    print("== %s : %d/%d ==" % (midd, passed, len(TASKS)), flush=True)


if __name__ == "__main__":
    main()
