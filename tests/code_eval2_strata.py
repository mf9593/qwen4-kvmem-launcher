import glob
import json
import os
import re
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
    ("regex_match", '''def is_match(s: str, p: str) -> bool:
    """Regular expression matching for the whole string: '.' matches any single character,
    '*' matches zero or more of the preceding element. Return True if s matches p."""
''', '''
assert is_match("aa", "a") == False
assert is_match("aa", "a*") == True
assert is_match("ab", ".*") == True
assert is_match("aab", "c*a*b") == True
assert is_match("mississippi", "mis*is*p*.") == False
assert is_match("", ".*") == True
assert is_match("aaa", "a*a") == True
'''),
    ("total_n_queens", '''def total_n_queens(n: int) -> int:
    """Return the number of distinct solutions to the n-queens puzzle."""
''', '''
assert total_n_queens(4) == 2
assert total_n_queens(8) == 92
assert total_n_queens(1) == 1
assert total_n_queens(9) == 352
'''),
    ("trap_rain_water", '''def trap(height: list[int]) -> int:
    """Trapping Rain Water: given an elevation map, return how much water it can trap after raining."""
''', '''
assert trap([0,1,0,2,1,0,1,3,2,1,2,1]) == 6
assert trap([]) == 0
assert trap([4,2,0,3,2,5]) == 9
assert trap([5,0,5]) == 5
'''),
    ("wildcard_match", '''def wildcard_match(s: str, p: str) -> bool:
    """"?" matches any single character; "*" matches any sequence of characters (including empty).
    Return True if the whole string s matches p."""
''', '''
assert wildcard_match("aa", "a") == False
assert wildcard_match("aa", "*") == True
assert wildcard_match("cb", "?a") == False
assert wildcard_match("adceb", "*a*b") == True
assert wildcard_match("acdcb", "a*c?b") == False
assert wildcard_match("", "****") == True
'''),
    ("longest_valid_parens", '''def longest_valid_parentheses(s: str) -> int:
    """Return the length of the longest valid (well-formed) parentheses substring."""
''', '''
assert longest_valid_parentheses("(()") == 2
assert longest_valid_parentheses(")()())") == 4
assert longest_valid_parentheses("") == 0
assert longest_valid_parentheses("()(()") == 2
assert longest_valid_parentheses("()(())") == 6
'''),
    ("min_window_substring", '''def min_window(s: str, t: str) -> str:
    """Return the minimum window substring of s that contains all characters of t (with multiplicity).
    If there is no such window, return ""."""
''', '''
assert min_window("ADOBECODEBANC", "ABC") == "BANC"
assert min_window("a", "a") == "a"
assert min_window("a", "aa") == ""
assert min_window("aa", "a") == "a"
assert min_window("bba", "ab") == "ba"
'''),
]


def ask(prompt, max_tokens=2500):
    ms = json.loads(urllib.request.urlopen(BASE + "/models", timeout=10).read())
    payload = {"model": ms["data"][0]["id"], "messages": [
        {"role": "system", "content": "You are a careful Python programmer. Reply with one ```python code block only, no explanation."},
        {"role": "user", "content": prompt}],
        "max_tokens": max_tokens, "stream": False, "temperature": 0,
        "reasoning_effort": "high"}
    body = json.dumps(payload).encode()
    hdrs = {"Content-Type": "application/json"}
    if KEY:
        hdrs["Authorization"] = "Bearer " + KEY
    req = urllib.request.Request(BASE + "/chat/completions", data=body, headers=hdrs)
    with urllib.request.urlopen(req, timeout=1500) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return ((d.get("choices") or [{}])[0].get("message", {}).get("content") or "")


def extract(text):
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    return m.group(1) if m else text


def run_one(code, tests):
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
            ok, why = run_one(extract(text), tests)
        except Exception as e:
            ok, why = False, "call:%s" % type(e).__name__
        passed += 1 if ok else 0
        print("%-22s %s %s" % (name, "PASS" if ok else "FAIL", "" if ok else why), flush=True)
    print("== %s : %d/%d ==" % (midd, passed, len(TASKS)), flush=True)


if __name__ == "__main__":
    main()
